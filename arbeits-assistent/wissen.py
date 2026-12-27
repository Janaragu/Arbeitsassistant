"""
wissen.py – eigene Dokumente lokal durchsuchen und Fragen dazu beantworten (RAG, ohne Oberfläche testbar)

Ablauf:
  1. Einlesen: Dateien aus dem Wissens-Ordner (daten/wissen/ oder ein eigener Ordner) werden gelesen
     (PDF, Word, Excel/CSV, PowerPoint, Text, HTML-Exporte z.B. aus Confluence), in Abschnitte von etwa
     1000 Zeichen geteilt und gespeichert. Geänderte Dateien werden neu gelesen, gelöschte entfernt.
  2. Suchen: Schlagwortsuche (SQLite FTS5) und – wenn das Einbettungsmodell da ist – Bedeutungssuche
     (Vektoren über Ollama, z.B. bge-m3). Beide Trefferlisten werden zusammengeführt.
  3. Antworten: Die besten Abschnitte gehen mit der Frage an die lokale KI. Sie antwortet nur aus diesen
     Abschnitten und nennt die Quellen [1], [2] … Steht es nicht drin, sagt sie das.

Alles bleibt auf diesem Laptop: Dateien, Abschnitte und Vektoren liegen in daten/ (nicht im Git),
Anfragen gehen nur an Ollama auf localhost.
"""

import datetime as dt
import hashlib
import io
import os
import re
import sqlite3
import threading
import zipfile
from contextlib import closing
from pathlib import Path

import ki
import lernen

DATEN = lernen.DATEN
DB = DATEN / "wissen.sqlite"
STANDARD_ORDNER = DATEN / "wissen"
ENDUNGEN = {".pdf", ".docx", ".xlsx", ".xlsm", ".xls", ".csv", ".pptx", ".txt", ".md", ".html", ".htm"}
MAX_DATEI_MB = 60

ABSCHNITT_ZEICHEN = 1000      # Länge eines Abschnitts
UEBERLAPPUNG = 150            # so viel vom vorherigen Abschnitt wird wiederholt (Zusammenhang bleibt)
TREFFER = 6                   # so viele Abschnitte bekommt die KI
KANDIDATEN = 40               # so viele Treffer je Suchart vor dem Zusammenführen

SCHEMA = """
CREATE TABLE IF NOT EXISTS dokumente (
    id INTEGER PRIMARY KEY, pfad TEXT UNIQUE NOT NULL, name TEXT NOT NULL, groesse INTEGER, geaendert REAL,
    pruefsumme TEXT, seiten INTEGER, abschnitte INTEGER, eingelesen TEXT, fehler TEXT);
CREATE TABLE IF NOT EXISTS abschnitte (
    id INTEGER PRIMARY KEY, dok_id INTEGER NOT NULL, seite INTEGER, nr INTEGER, text TEXT NOT NULL,
    vektor BLOB, modell TEXT);
CREATE INDEX IF NOT EXISTS abschnitte_dok ON abschnitte (dok_id);
"""

STOPPWOERTER = set("""
der die das den dem des ein eine einer eines einem einen und oder aber auch als am an auf aus bei bin bis
bist da dann darf dass du er es für hab habe hat hatte haben ich ihr im in ist ja kann kannst mir mit
muss nach nicht noch nur ob sich sie sind so soll sollte über um uns von vom vor war was wie wir wird wo
zu zum zur gibt welche welcher welches wann warum wer wieviel viel viele laut steht stehen mein meine
bitte sag sage zeig zeige find finde dokument dokumenten the and for with of to is
""".split())


class WissenFehler(Exception):
    pass


# -----------------------------------------------------------------------------
#  Datenbank und Einstellungen
# -----------------------------------------------------------------------------

def _verbindung():
    DATEN.mkdir(exist_ok=True)
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def _fts_bereit(con):
    """Volltext-Index (FTS5) anlegen; False, wenn diese SQLite-Version kein FTS5 hat (dann einfache Suche)."""
    try:
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS abschnitte_fts USING fts5(text, "
                    "tokenize='unicode61 remove_diacritics 2')")
        return True
    except sqlite3.OperationalError:
        return False


def ordner():
    """Wissens-Ordner: eigener Ordner aus den Einstellungen, sonst daten/wissen/."""
    eigener = lernen.wert("wissen_ordner").strip()
    pfad = Path(eigener) if eigener else STANDARD_ORDNER
    if not eigener:
        pfad.mkdir(parents=True, exist_ok=True)
    return pfad


def ordner_setzen(pfad):
    lernen.wert_setzen("wissen_ordner", str(pfad or "").strip())


def einbettungsmodell():
    return lernen.wert("wissen_einbettung").strip() or ki.EINBETTUNG_STANDARD


def kennzahlen():
    with closing(_verbindung()) as con:
        d = con.execute("SELECT COUNT(*) n, COALESCE(SUM(abschnitte), 0) a FROM dokumente WHERE fehler IS NULL").fetchone()
        v = con.execute("SELECT COUNT(*) FROM abschnitte WHERE vektor IS NOT NULL").fetchone()[0]
        f = con.execute("SELECT COUNT(*) FROM dokumente WHERE fehler IS NOT NULL").fetchone()[0]
    return {"dokumente": d["n"], "abschnitte": d["a"], "mit_vektor": v, "fehler": f}


def dokumente():
    with closing(_verbindung()) as con:
        return [dict(z) for z in con.execute("SELECT * FROM dokumente ORDER BY name COLLATE NOCASE")]


def dokument_entfernen(dok_id, nur_index=False):
    """Aus der Suche entfernen. Die Datei wird nur gelöscht, wenn sie im Standardordner daten/wissen/ liegt
    (eigene Ordner, z.B. auf OneDrive, werden nie verändert). Rückgabe: True, wenn die Datei gelöscht wurde."""
    with closing(_verbindung()) as con, con:
        z = con.execute("SELECT pfad FROM dokumente WHERE id=?", (dok_id,)).fetchone()
        _abschnitte_loeschen(con, dok_id)
        con.execute("DELETE FROM dokumente WHERE id=?", (dok_id,))
    _VEKTOREN.clear()
    if not z or nur_index:
        return False
    pfad = Path(z["pfad"])
    if STANDARD_ORDNER.resolve() in pfad.resolve().parents:
        try:
            pfad.unlink()
            return True
        except OSError:
            return False
    return False


def _abschnitte_loeschen(con, dok_id):
    if _fts_bereit(con):
        con.execute("DELETE FROM abschnitte_fts WHERE rowid IN (SELECT id FROM abschnitte WHERE dok_id=?)", (dok_id,))
    con.execute("DELETE FROM abschnitte WHERE dok_id=?", (dok_id,))


# -----------------------------------------------------------------------------
#  1. Dateien lesen -> [(seite, text)]
# -----------------------------------------------------------------------------

def _sauber(text):
    text = text.replace("­", "").replace("\xa0", " ")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)            # Silbentrennung am Zeilenende
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _pdf(pfad):
    import pdfplumber
    seiten = []
    with pdfplumber.open(pfad) as pdf:
        for nr, seite in enumerate(pdf.pages, 1):
            text = seite.extract_text() or ""
            try:                                             # Tabellen zusätzlich zeilenweise («a | b | c»)
                for tabelle in seite.extract_tables()[:5]:
                    zeilen = [" | ".join((z or "").replace("\n", " ") for z in reihe) for reihe in tabelle if reihe]
                    if zeilen:
                        text += "\n\nTabelle:\n" + "\n".join(zeilen)
            except Exception:  # noqa: BLE001 – Tabellen sind ein Zusatz
                pass
            seiten.append((nr, text))
    if not any(t.strip() for _, t in seiten):
        raise WissenFehler("kein Text gefunden (gescanntes PDF? Dann zuerst mit Texterkennung speichern)")
    return seiten


def _docx(pfad):
    from lxml import etree
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(pfad) as z:
        wurzel = etree.fromstring(z.read("word/document.xml"))
    teile = []
    for block in wurzel.iter(f"{w}p", f"{w}tbl"):
        if block.tag == f"{w}tbl":
            for reihe in block.iter(f"{w}tr"):
                zellen = ["".join(t.text or "" for t in zelle.iter(f"{w}t")) for zelle in reihe.iter(f"{w}tc")]
                teile.append(" | ".join(zellen))
        elif block.getparent() is not None and block.getparent().tag != f"{w}tc":
            teile.append("".join(t.text or "" for t in block.iter(f"{w}t")))
    return [(1, "\n".join(teile))]


def _tabelle(pfad):
    import pandas as pd
    if pfad.suffix.lower() == ".csv":
        roh = pfad.read_bytes()
        for kodierung in ("utf-8-sig", "cp1252"):
            try:
                blaetter = {"CSV": pd.read_csv(io.BytesIO(roh), sep=None, engine="python", encoding=kodierung,
                                               dtype=str)}
                break
            except (UnicodeDecodeError, ValueError):
                continue
        else:
            raise WissenFehler("CSV nicht lesbar")
    else:
        blaetter = pd.read_excel(pfad, sheet_name=None, dtype=str, header=None)
    seiten = []
    for nr, (name, df) in enumerate(blaetter.items(), 1):
        df = df.dropna(how="all").dropna(axis=1, how="all").fillna("")
        if pfad.suffix.lower() == ".csv":
            spalten = [str(s) for s in df.columns]
            titel = ""
        else:
            # Kopfzeile suchen: Titelzeilen oben überspringen, die erste Zeile mit (fast) allen Spalten nehmen
            voll = [sum(1 for v in reihe if str(v).strip()) for reihe in df.head(15).itertuples(index=False)]
            kopf = next((i for i, n in enumerate(voll) if n >= max(voll or [0]) * 0.8), 0)
            titel = " ".join(str(v).strip() for v in df.iloc[:kopf].to_numpy().ravel() if str(v).strip())
            spalten = [str(v).strip() or f"Spalte {j + 1}" for j, v in enumerate(df.iloc[kopf])] if len(df) else []
            df = df.iloc[kopf + 1:]
        zeilen = []
        for _, reihe in df.iterrows():                       # jede Zeile mit Spaltennamen (findet «Preis: 12.50»)
            werte = [f"{s}: {str(v).strip()}" for s, v in zip(spalten, reihe) if str(v).strip()]
            if werte:
                zeilen.append("; ".join(werte))
        seiten.append((nr, f"Blatt {name}" + (f" – {titel}" if titel else "") + "\n" + "\n".join(zeilen)))
    return seiten


def _pptx(pfad):
    from pptx import Presentation
    seiten = []
    for nr, folie in enumerate(Presentation(pfad).slides, 1):
        texte = [f.text_frame.text for f in folie.shapes if f.has_text_frame and f.text_frame.text.strip()]
        seiten.append((nr, "\n".join(texte)))
    return seiten


def _html(pfad):
    import lxml.html
    dok = lxml.html.fromstring(pfad.read_bytes())
    for weg in dok.xpath("//script|//style|//nav|//header|//footer"):
        weg.drop_tree()
    for el in dok.xpath("//p|//li|//tr|//h1|//h2|//h3|//h4|//br|//div"):
        el.tail = "\n" + (el.tail or "")
    for zelle in dok.xpath("//td|//th"):
        zelle.tail = " | " + (zelle.tail or "")
    return [(1, dok.text_content())]


def datei_lesen(pfad):
    """[(seite, text)] – wirft WissenFehler bei nicht lesbaren Dateien."""
    pfad = Path(pfad)
    endung = pfad.suffix.lower()
    if endung not in ENDUNGEN:
        raise WissenFehler(f"Dateityp {endung} wird nicht unterstützt")
    if pfad.stat().st_size > MAX_DATEI_MB * 1e6:
        raise WissenFehler(f"grösser als {MAX_DATEI_MB} MB")
    try:
        if endung == ".pdf":
            seiten = _pdf(pfad)
        elif endung == ".docx":
            seiten = _docx(pfad)
        elif endung in (".xlsx", ".xlsm", ".xls", ".csv"):
            seiten = _tabelle(pfad)
        elif endung == ".pptx":
            seiten = _pptx(pfad)
        elif endung in (".html", ".htm"):
            seiten = _html(pfad)
        else:
            roh = pfad.read_bytes()
            try:
                seiten = [(1, roh.decode("utf-8-sig"))]
            except UnicodeDecodeError:
                seiten = [(1, roh.decode("cp1252", errors="replace"))]
    except WissenFehler:
        raise
    except Exception as fehler:  # noqa: BLE001 – beschädigte oder gesperrte Dateien
        raise WissenFehler(f"nicht lesbar ({type(fehler).__name__}: {fehler})") from fehler
    seiten = [(nr, _sauber(t)) for nr, t in seiten]
    if not any(t for _, t in seiten):
        raise WissenFehler("kein Text gefunden")
    return seiten


def teilen(seiten, laenge=ABSCHNITT_ZEICHEN, ueberlappung=UEBERLAPPUNG):
    """Seiten in Abschnitte teilen, möglichst an Absätzen/Zeilen/Sätzen. [(seite, text)]"""
    abschnitte = []
    for nr, text in seiten:
        rest = text.strip()
        while rest:
            if len(rest) <= laenge:
                stueck, rest = rest, ""
            else:
                fenster = rest[:laenge]
                schnitt = max(fenster.rfind("\n\n"), fenster.rfind("\n"), fenster.rfind(". "))
                if schnitt < laenge * 0.5:
                    schnitt = fenster.rfind(" ")
                if schnitt < laenge * 0.5:
                    schnitt = laenge
                stueck = rest[:schnitt + 1].strip()
                naechster = max(schnitt + 1 - ueberlappung, 1)
                leer = rest.find(" ", naechster)              # Überlappung an Wortgrenze beginnen
                rest = rest[leer + 1 if 0 <= leer < schnitt else naechster:].strip()
            if len(stueck) >= 20:
                abschnitte.append((nr, stueck))
    return abschnitte


# -----------------------------------------------------------------------------
#  2. Einlesen (Ordner abgleichen)
# -----------------------------------------------------------------------------

def _pruefsumme(pfad):
    h = hashlib.sha1()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def dateien_im_ordner(pfad=None):
    pfad = Path(pfad) if pfad else ordner()
    if not pfad.is_dir():
        raise WissenFehler(f"Ordner nicht gefunden: {pfad}")
    return sorted(p for p in pfad.rglob("*") if p.is_file() and p.suffix.lower() in ENDUNGEN
                  and not p.name.startswith(("~$", ".")))


def plan(pfad=None):
    """Was beim Abgleich zu tun ist: (neu_oder_geaendert [Path], entfernt [dok_id])."""
    dateien = dateien_im_ordner(pfad)
    with closing(_verbindung()) as con:
        bekannt = {z["pfad"]: dict(z) for z in con.execute("SELECT id, pfad, groesse, geaendert FROM dokumente")}
    zu_lesen = []
    for p in dateien:
        alt = bekannt.get(str(p))
        st_ = p.stat()
        if not alt or alt["groesse"] != st_.st_size or abs((alt["geaendert"] or 0) - st_.st_mtime) > 1:
            zu_lesen.append(p)
    vorhanden = {str(p) for p in dateien}
    basis = str(Path(pfad) if pfad else ordner())
    entfernt = [a["id"] for k, a in bekannt.items() if k.startswith(basis) and k not in vorhanden]
    return zu_lesen, entfernt


def vektoren(texte, modell=None):
    """Vektoren über Ollama (normiert, float32) oder None, wenn kein Einbettungsmodell nutzbar ist."""
    import numpy as np
    try:
        roh = ki.einbetten(texte, modell or einbettungsmodell())
    except ki.KiNichtVerfuegbar:
        return None
    v = np.asarray(roh, dtype=np.float32)
    v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return v


def datei_einlesen(pfad, mit_vektoren=True, fortschritt=None):
    """Eine Datei lesen, teilen, (optional) einbetten und speichern. Gibt die Anzahl Abschnitte zurück."""
    pfad = Path(pfad)
    st_ = pfad.stat()
    jetzt = dt.datetime.now().isoformat(timespec="seconds")
    with closing(_verbindung()) as con:
        alt = con.execute("SELECT id, pruefsumme FROM dokumente WHERE pfad=?", (str(pfad),)).fetchone()
    summe = _pruefsumme(pfad)
    if alt and alt["pruefsumme"] == summe:                   # nur Zeitstempel geändert
        with closing(_verbindung()) as con, con:
            con.execute("UPDATE dokumente SET geaendert=?, groesse=? WHERE id=?", (st_.st_mtime, st_.st_size, alt["id"]))
        return None
    try:
        seiten = datei_lesen(pfad)
        abschnitte = teilen(seiten)
        fehler = None
    except WissenFehler as e:
        seiten, abschnitte, fehler = [], [], str(e)

    matrix, modell = None, None
    if abschnitte and mit_vektoren:
        modell = einbettungsmodell()
        teile = []
        for start in range(0, len(abschnitte), 16):            # in kleinen Paketen, mit Fortschritt
            v = vektoren([f"{pfad.stem}: {t}" for _, t in abschnitte[start:start + 16]], modell)
            if v is None:
                teile = None
                break
            teile.append(v)
            if fortschritt:
                fortschritt(min(start + 16, len(abschnitte)), len(abschnitte))
        if teile:
            import numpy as np
            matrix = np.vstack(teile)

    with closing(_verbindung()) as con, con:
        fts = _fts_bereit(con)
        if alt:
            _abschnitte_loeschen(con, alt["id"])
            dok_id = alt["id"]
            con.execute("UPDATE dokumente SET name=?, groesse=?, geaendert=?, pruefsumme=?, seiten=?, abschnitte=?, "
                        "eingelesen=?, fehler=? WHERE id=?",
                        (pfad.name, st_.st_size, st_.st_mtime, summe, len(seiten), len(abschnitte), jetzt, fehler,
                         dok_id))
        else:
            dok_id = con.execute("INSERT INTO dokumente (pfad, name, groesse, geaendert, pruefsumme, seiten, "
                                 "abschnitte, eingelesen, fehler) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                 (str(pfad), pfad.name, st_.st_size, st_.st_mtime, summe, len(seiten),
                                  len(abschnitte), jetzt, fehler)).lastrowid
        for i, (seite, text) in enumerate(abschnitte):
            blob = matrix[i].tobytes() if matrix is not None else None
            aid = con.execute("INSERT INTO abschnitte (dok_id, seite, nr, text, vektor, modell) VALUES (?, ?, ?, ?, ?, ?)",
                              (dok_id, seite, i, text, blob, modell if blob else None)).lastrowid
            if fts:
                con.execute("INSERT INTO abschnitte_fts (rowid, text) VALUES (?, ?)", (aid, f"{pfad.stem}\n{text}"))
    _VEKTOREN.clear()
    if fehler:
        raise WissenFehler(fehler)
    return len(abschnitte)


def vektoren_nachholen(fortschritt=None, abbrechen=None):
    """Abschnitte ohne Vektor nachträglich einbetten (z.B. nachdem bge-m3 installiert wurde)."""
    modell = einbettungsmodell()
    with closing(_verbindung()) as con:
        offen = [(z["id"], z["name"], z["text"]) for z in con.execute(
            "SELECT a.id, d.name, a.text FROM abschnitte a JOIN dokumente d ON d.id=a.dok_id "
            "WHERE a.vektor IS NULL OR a.modell IS NOT ?", (modell,))]
    for start in range(0, len(offen), 16):
        if abbrechen and abbrechen():
            break
        paket = offen[start:start + 16]
        v = vektoren([f"{Path(n).stem}: {t}" for _, n, t in paket], modell)
        if v is None:
            raise WissenFehler(f"Einbettungsmodell {modell} nicht verfügbar (ollama pull {modell})")
        with closing(_verbindung()) as con, con:
            for (aid, _, _), vek in zip(paket, v):
                con.execute("UPDATE abschnitte SET vektor=?, modell=? WHERE id=?", (vek.tobytes(), modell, aid))
        if fortschritt:
            fortschritt(min(start + 16, len(offen)), len(offen))
    _VEKTOREN.clear()
    return len(offen)


class EinleseAuftrag:
    """Ordner im Hintergrund abgleichen (für die Oberfläche: .laeuft, .stand, .ergebnis, .abbrechen())."""

    def __init__(self, pfad=None, mit_vektoren=True):
        self.pfad = Path(pfad) if pfad else None
        self.mit_vektoren = mit_vektoren
        self.stand = {"datei": "", "nr": 0, "von": 0, "teil": ""}
        self.ergebnis = {"neu": 0, "abschnitte": 0, "entfernt": 0, "fehler": [], "ohne_vektor": False, "nachgeholt": 0}
        self.fehler = None
        self._stopp = threading.Event()
        self._faden = threading.Thread(target=self._laufen, daemon=True)

    def starten(self):
        self._faden.start()
        return self

    @property
    def laeuft(self):
        return self._faden.is_alive()

    def abbrechen(self):
        self._stopp.set()

    def _laufen(self):
        try:
            zu_lesen, entfernt = plan(self.pfad)
            for dok_id in entfernt:
                dokument_entfernen(dok_id, nur_index=True)
            self.ergebnis["entfernt"] = len(entfernt)
            self.stand["von"] = len(zu_lesen)
            mit_vektoren = self.mit_vektoren and ki.einbettung_verfuegbar(einbettungsmodell())
            self.ergebnis["ohne_vektor"] = self.mit_vektoren and not mit_vektoren
            for i, p in enumerate(zu_lesen, 1):
                if self._stopp.is_set():
                    break
                self.stand.update(datei=p.name, nr=i, teil="")
                try:
                    n = datei_einlesen(p, mit_vektoren, lambda a, b: self.stand.update(teil=f"{a}/{b} Abschnitte"))
                    if n is not None:
                        self.ergebnis["neu"] += 1
                        self.ergebnis["abschnitte"] += n
                except WissenFehler as e:
                    self.ergebnis["fehler"].append(f"{p.name}: {e}")
                except OSError as e:
                    self.ergebnis["fehler"].append(f"{p.name}: {e}")
            if mit_vektoren and not self._stopp.is_set():       # ältere Abschnitte ohne Vektor nachholen
                self.stand.update(datei="Bedeutungssuche nachholen", teil="")
                self.ergebnis["nachgeholt"] = vektoren_nachholen(
                    lambda a, b: self.stand.update(teil=f"{a}/{b} Abschnitte"), self._stopp.is_set)
        except Exception as e:  # noqa: BLE001 – im Hintergrund nichts verschlucken, sondern anzeigen
            self.fehler = str(e)


# -----------------------------------------------------------------------------
#  3. Suchen
# -----------------------------------------------------------------------------

_VEKTOREN = {}        # Zwischenspeicher: {"ids", "matrix", "modell"}


def _woerter(frage):
    woerter = re.findall(r"[\wÄÖÜäöüß][\w.\-/ÄÖÜäöüß]*", frage.lower())
    return [w.strip(".-/") for w in woerter if len(w.strip(".-/")) >= 2 and w not in STOPPWOERTER]


def _schlagwort_suche(con, frage, anzahl):
    woerter = _woerter(frage)
    if not woerter:
        return []
    if _fts_bereit(con):
        # Jedes Wort auch als Wortanfang (Preis -> Preisliste); Zahlen/Artikelnummern exakt
        teile = [f'"{w}"*' if not re.fullmatch(r"[\d.\-/]+", w) else f'"{w}"' for w in woerter]
        try:
            return [z[0] for z in con.execute(
                "SELECT rowid FROM abschnitte_fts WHERE abschnitte_fts MATCH ? ORDER BY bm25(abschnitte_fts) LIMIT ?",
                (" OR ".join(teile), anzahl))]
        except sqlite3.OperationalError:
            pass
    # Ohne FTS5: zählen, wie viele Wörter vorkommen
    zeilen = con.execute("SELECT id, lower(text) t FROM abschnitte").fetchall()
    bewertet = sorted(((sum(z["t"].count(w) for w in woerter), z["id"]) for z in zeilen), reverse=True)
    return [i for s, i in bewertet[:anzahl] if s > 0]


def _vektor_matrix(con, modell):
    import numpy as np
    stand = con.execute("SELECT COUNT(*), MAX(id) FROM abschnitte WHERE vektor IS NOT NULL AND modell=?",
                        (modell,)).fetchone()
    schluessel = (modell, stand[0], stand[1])
    if _VEKTOREN.get("schluessel") != schluessel:
        zeilen = con.execute("SELECT id, vektor FROM abschnitte WHERE vektor IS NOT NULL AND modell=?",
                             (modell,)).fetchall()
        _VEKTOREN.update(schluessel=schluessel, ids=[z["id"] for z in zeilen],
                         matrix=np.vstack([np.frombuffer(z["vektor"], dtype=np.float32) for z in zeilen])
                         if zeilen else None)
    return _VEKTOREN["ids"], _VEKTOREN["matrix"]


def _bedeutungs_suche(con, frage, anzahl):
    import numpy as np
    modell = einbettungsmodell()
    ids, matrix = _vektor_matrix(con, modell)
    if matrix is None:
        return []
    v = vektoren([frage], modell)
    if v is None:
        return []
    werte = matrix @ v[0]
    beste = np.argsort(-werte)[:anzahl]
    return [ids[i] for i in beste if werte[i] > 0.25]


def suchen(frage, anzahl=TREFFER):
    """Beste Abschnitte zur Frage: [{id, text, seite, name, pfad, dok_id, art}] (art: beide/wort/bedeutung)."""
    with closing(_verbindung()) as con:
        wort = _schlagwort_suche(con, frage, KANDIDATEN)
        bedeutung = _bedeutungs_suche(con, frage, KANDIDATEN)
        # Zusammenführen (Reciprocal Rank Fusion): wer in beiden Listen weit oben ist, gewinnt
        punkte = {}
        for liste in (wort, bedeutung):
            for rang, aid in enumerate(liste):
                punkte[aid] = punkte.get(aid, 0) + 1 / (60 + rang)
        beste = sorted(punkte, key=punkte.get, reverse=True)[:anzahl]
        if not beste:
            return []
        zeilen = {z["id"]: dict(z) for z in con.execute(
            f"SELECT a.id, a.text, a.seite, a.dok_id, d.name, d.pfad, d.seiten FROM abschnitte a "
            f"JOIN dokumente d ON d.id = a.dok_id WHERE a.id IN ({','.join('?' * len(beste))})", beste)}
    treffer = []
    for aid in beste:
        if aid in zeilen:
            z = zeilen[aid]
            z["art"] = "beide" if aid in wort and aid in bedeutung else "wort" if aid in wort else "bedeutung"
            treffer.append(z)
    return treffer


def quelle_text(t):
    seite = f", S. {t['seite']}" if t.get("seiten", 1) and t.get("seiten", 1) > 1 else ""
    return f"{t['name']}{seite}"


# -----------------------------------------------------------------------------
#  4. Antworten
# -----------------------------------------------------------------------------

SYSTEM = ("Du beantwortest Fragen eines Product Manager Assistant (Licht & Haustechnik) nur mit den gegebenen "
          "Auszügen aus seinen Dokumenten. Erfinde nichts. Wenn die Antwort nicht in den Auszügen steht, setze "
          "gefunden=false und sage das kurz. Antworte auf Deutsch (Schweiz, ohne ß), knapp und konkret; Zahlen, "
          "Preise, Artikelnummern und Fristen genau übernehmen. Gib in der Antwort die Quellen als [1], [2] an. "
          "Nur JSON.")
SCHEMA_ANTWORT = {"type": "object", "properties": {
    "antwort": {"type": "string"}, "quellen": {"type": "array", "items": {"type": "integer"}},
    "gefunden": {"type": "boolean"}}, "required": ["antwort", "quellen", "gefunden"]}


def antworten(frage, treffer=None):
    """Rückgabe: dict(antwort, gefunden, quellen [Treffer], treffer [Treffer], ki info oder None, hinweis)."""
    treffer = suchen(frage) if treffer is None else treffer
    ergebnis = {"antwort": "", "gefunden": False, "quellen": [], "treffer": treffer, "ki": None, "hinweis": ""}
    if not treffer:
        n = kennzahlen()["dokumente"]
        ergebnis["antwort"] = ("In deinen Dokumenten habe ich dazu nichts gefunden." if n else
                               "Es sind noch keine Dokumente eingelesen. Füge sie auf der Seite "
                               "«Dokumente fragen» hinzu.")
        return ergebnis
    auszuege = "\n\n".join(f"[{i}] Quelle: {quelle_text(t)}\n{t['text']}" for i, t in enumerate(treffer, 1))
    prompt = f"Auszüge:\n\n{auszuege}\n\nFrage: {frage}"
    try:
        k, info = ki.json_anfrage("wissen_antwort", SYSTEM, prompt, SCHEMA_ANTWORT)
    except ki.KiNichtVerfuegbar as fehler:
        ergebnis.update(antwort="Die KI ist gerade nicht verfügbar – hier die passendsten Stellen aus deinen "
                                "Dokumenten:", quellen=treffer[:3], gefunden=True, hinweis=str(fehler))
        return ergebnis
    nummern = [n for n in (k.get("quellen") or []) if isinstance(n, int) and 1 <= n <= len(treffer)]
    nummern += [int(n) for n in re.findall(r"\[(\d{1,2})\]", k.get("antwort", "")) if 1 <= int(n) <= len(treffer)]
    nummern = list(dict.fromkeys(nummern))
    ergebnis.update(antwort=(k.get("antwort") or "").strip(), gefunden=bool(k.get("gefunden")), ki=info,
                    quellen=[treffer[n - 1] for n in nummern] or (treffer[:3] if k.get("gefunden") else []))
    return ergebnis


def ausschnitt(text, frage, laenge=320):
    """Kurzer Ausschnitt um das erste Suchwort, Suchwörter fett (für die Anzeige, Markdown)."""
    woerter = _woerter(frage)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", text)           # Überschriften-Zeichen aus Markdown-Dateien
    klein = text.lower()
    pos = min((klein.find(w) for w in woerter if w in klein), default=0)
    start = max(0, pos - laenge // 3)
    stueck = text[start:start + laenge].replace("\n", " ")
    stueck = ("…" if start else "") + stueck + ("…" if start + laenge < len(text) else "")
    stueck = re.sub(r"([*_`#\[\]<>$~|])", r"\\\1", stueck)    # Markdown-Zeichen entschärfen
    for w in sorted(set(woerter), key=len, reverse=True)[:6]:
        stueck = re.sub(rf"(?i)(?<![\w*])({re.escape(w)}\w*)", r"**\1**", stueck)
    return stueck


def datei_speichern(name, inhalt):
    """Hochgeladene Datei in den Wissens-Ordner kopieren (gleicher Name -> ersetzen). Gibt den Pfad zurück."""
    sicher = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name).name).strip() or "dokument"
    ziel = ordner() / sicher
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_bytes(inhalt)
    return ziel


def ordner_oeffnen():
    """Wissens-Ordner im Windows-Explorer öffnen."""
    if hasattr(os, "startfile"):
        os.startfile(ordner())  # noqa: S606 – nur lokaler Ordner
        return True
    return False
