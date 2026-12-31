"""
wissen.py – eigene Dokumente lokal durchsuchen und Fragen dazu beantworten (ohne Oberfläche testbar)

Ablauf:
  1. Einlesen: Dateien aus dem Wissens-Ordner (daten/wissen/ oder ein eigener Ordner) werden gelesen
     (PDF, auch eingescannt, Word, Excel/CSV, PowerPoint, Text, HTML-Exporte z.B. aus Confluence). Tabellen bleiben Tabellen
     (Zeile für Zeile mit Spaltennamen), der übrige Text wird in Abschnitte von etwa 1000 Zeichen geteilt.
     Geänderte Dateien werden neu gelesen, gelöschte entfernt.
  2. Nachschlagen: Steht die Antwort als Zeile in einer Tabelle («Bachmann gehört zu welchem PM?»), kommt sie sofort und
     ohne KI (nachschlagen.py).
  3. Suchen: Schlagwortsuche (SQLite FTS5, mit verwandten Wörtern) und – wenn das Einbettungsmodell da ist – Bedeutungssuche
     (Vektoren über Ollama, z.B. bge-m3). Beide Trefferlisten werden zusammengeführt.
  4. Antworten: Die passenden Stellen gehen mit der Frage an die lokale KI. Sie antwortet nur aus diesen Stellen, Wort für Wort,
     und nennt die Quellen [1], [2] … Zahlen, die in keiner Stelle stehen, werden markiert. Ohne KI kommt die beste Stelle.

Alles bleibt auf diesem Laptop: Dateien, Abschnitte und Vektoren liegen in daten/ (nicht im Git),
Anfragen gehen nur an Ollama auf localhost.
"""

import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import threading
import zipfile
from contextlib import closing
from pathlib import Path

import datenbank
import ki
import lernen
import nachschlagen
import profil

DATEN = lernen.DATEN
DB = DATEN / "wissen.sqlite"
STANDARD_ORDNER = DATEN / "wissen"
BILDER = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
ENDUNGEN = {".pdf", ".docx", ".xlsx", ".xlsm", ".xls", ".csv", ".pptx", ".txt", ".md", ".html", ".htm"}
MAX_DATEI_MB = 60

ABSCHNITT_ZEICHEN = 1000      # Länge eines Abschnitts
UEBERLAPPUNG = 150            # so viel vom vorherigen Abschnitt wird wiederholt (Zusammenhang bleibt)
TREFFER = 6                   # so viele Stellen werden gezeigt
STELLEN_KI, STELLE_ZEICHEN = 4, 700     # so viele davon bekommt die KI, auf das Wichtige gekürzt (weniger lesen = schneller antworten)
LESER = 2                     # Stand des Lesers: Dokumente, die ein älterer gelesen hat, werden einmal neu eingelesen
KANDIDATEN = 40               # so viele Treffer je Suchart vor dem Zusammenführen

SCHEMA = """
CREATE TABLE IF NOT EXISTS dokumente (
    id INTEGER PRIMARY KEY, pfad TEXT UNIQUE NOT NULL, name TEXT NOT NULL, groesse INTEGER, geaendert REAL,
    pruefsumme TEXT, seiten INTEGER, abschnitte INTEGER, eingelesen TEXT, fehler TEXT);
CREATE TABLE IF NOT EXISTS abschnitte (
    id INTEGER PRIMARY KEY, dok_id INTEGER NOT NULL, seite INTEGER, nr INTEGER, text TEXT NOT NULL,
    vektor BLOB, modell TEXT);
CREATE INDEX IF NOT EXISTS abschnitte_dok ON abschnitte (dok_id);
CREATE TABLE IF NOT EXISTS tabellen (id INTEGER PRIMARY KEY, dok_id INTEGER NOT NULL, titel TEXT, spalten TEXT, zeilen TEXT, seiten TEXT);
"""

STOPPWOERTER = set("""
der die das den dem des ein eine einer eines einem einen und oder aber auch als am an auf aus bei bin bis
bist da dann darf dass du er es für hab habe hat hatte haben ich ihr im in ist ja kann kannst mir mit
muss nach nicht noch nur ob sich sie sind so soll sollte über um uns von vom vor war was wie wir wird wo
zu zum zur gibt welche welcher welches wann warum wer wieviel viel viele laut steht stehen mein meine
bitte sag sage zeig zeige find finde dokument dokumenten the and for with of to is
""".split())


# Wer so fragt, findet auch Stellen mit diesen Wörtern (ohne Zusatzmodell für die Bedeutungssuche)
VERWANDT = ("zahlungsfrist zahlungsziel zahlungsbedingungen zahlungskonditionen zahlbar skonto", "mindestbestellwert mindestbestellmenge mindermengenzuschlag mindestmenge moq",
            "lieferzeit lieferfrist liefertermin wiederbeschaffungszeit", "versandkosten lieferkosten porto fracht frachtkosten franko frei", "garantie gewährleistung garantiezeit",
            "kündigung kündigungsfrist kündbar vertragsdauer laufzeit", "rabatt rabatte bonus rückvergütung konditionen nachlass", "gültig gültigkeit gilt befristet ablauf",
            "retoure retouren rücksendung rückgabe rma", "reklamation beanstandung mangel mängel defekt", "ansprechperson ansprechpartner kontakt telefon",
            "preis preise kosten kostet betrag", "ablauf prozess vorgehen schritte anleitung", "eröffnen eröffnung artikeleröffnung neuanlage erfassen", "wareneingang wep wareneingangsproblem")


class WissenFehler(Exception):
    pass


# -----------------------------------------------------------------------------
#  Datenbank und Einstellungen
# -----------------------------------------------------------------------------

def _anlegen(con):
    con.executescript(SCHEMA)
    if "leser" not in {z["name"] for z in con.execute("PRAGMA table_info(dokumente)")}:
        con.execute("ALTER TABLE dokumente ADD COLUMN leser INTEGER DEFAULT 1")
        con.commit()


def _verbindung():
    return datenbank.verbinden(DB, "wissen", _anlegen)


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


def veraltet():
    """Gibt es Dokumente, die noch mit dem früheren Leser eingelesen sind?"""
    if not DB.exists():
        return False
    with closing(_verbindung()) as con:
        return con.execute("SELECT COUNT(*) FROM dokumente WHERE COALESCE(leser, 1) < ?", (LESER,)).fetchone()[0] > 0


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
    con.execute("DELETE FROM tabellen WHERE dok_id=?", (dok_id,))


# -----------------------------------------------------------------------------
#  1. Dateien lesen -> [(seite, text)]
# -----------------------------------------------------------------------------

def _sauber(text):
    text = text.replace("­", "").replace("\xa0", " ")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)            # Silbentrennung am Zeilenende
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _pdf(pfad, fortschritt=None):
    """(Seiten, Tabellen). Eingescannte Seiten liest die Texterkennung von Windows."""
    import kern
    texte, tabellen, _, ocr_fehler = nachschlagen.aus_pdf(Path(pfad).read_bytes(), kern._texterkennung, fortschritt)
    if not any(t.strip() for t in texte):
        raise WissenFehler("Das PDF ist eingescannt und die Texterkennung von Windows konnte es nicht lesen" + (f" ({ocr_fehler})" if ocr_fehler else ""))
    if not tabellen:
        tabellen = [t for t in [nachschlagen.merkmale(texte)] if t]
    return [(nr, t) for nr, t in enumerate(texte, 1)], tabellen


def _docx(pfad):
    from lxml import etree
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(pfad) as z:
        wurzel = etree.fromstring(z.read("word/document.xml"))
    teile, tabellen = [], []
    for block in wurzel.iter(f"{w}p", f"{w}tbl"):
        if block.tag == f"{w}tbl":
            reihen = [["".join(t.text or "" for t in zelle.iter(f"{w}t")) for zelle in reihe.iter(f"{w}tc")] for reihe in block.iter(f"{w}tr")]
            tab = nachschlagen._tabelle("", reihen[0], reihen[1:], None) if len(reihen) > 2 and len({len(r) for r in reihen}) == 1 else None
            if tab:
                tabellen.append(tab)
            teile += [" | ".join(r) for r in reihen]
        elif block.getparent() is not None and block.getparent().tag != f"{w}tc":
            teile.append("".join(t.text or "" for t in block.iter(f"{w}t")))
    return [(1, "\n".join(teile))], tabellen


def _altes_excel(pfad):
    """.xls: ohne Formate, dafür ohne Umweg."""
    import pandas as pd
    tabellen = []
    for name, df in pd.read_excel(pfad, sheet_name=None, dtype=str, header=None).items():
        df = df.dropna(how="all").dropna(axis=1, how="all").fillna("")
        if not len(df):
            continue
        voll = [sum(1 for v in reihe if str(v).strip()) for reihe in df.head(15).itertuples(index=False)]
        kopf = next((i for i, n in enumerate(voll) if n >= max(voll) * 0.8), 0)
        tab = nachschlagen._tabelle(str(name), list(df.iloc[kopf]), df.iloc[kopf + 1:].values.tolist(), None)
        if tab:
            tabellen.append(tab)
    return tabellen, []


def _tabelle(pfad):
    tabellen, texte = _altes_excel(pfad) if pfad.suffix.lower() == ".xls" else nachschlagen.aus_blaettern(pfad.name, pfad.read_bytes())
    for nr, t in enumerate(tabellen, 1):                         # Blatt als Seitennummer
        t["seiten"] = [nr] * len(t["zeilen"])
    return [(len(tabellen) + 1 + i, f"{b}\n{t}") for i, (b, t) in enumerate(texte)], tabellen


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
    """[(seite, text)] mit Tabellen als Zeilen «Spalte: Wert; …» – wirft WissenFehler bei nicht lesbaren Dateien."""
    seiten, tabellen = datei_inhalt(pfad)
    if Path(pfad).suffix.lower() in (".xlsx", ".xlsm", ".xls", ".csv"):
        seiten = [(t["seiten"][0], "\n".join([t["titel"], *(nachschlagen.zeile_text(t["spalten"], z) for z in t["zeilen"])]).strip()) for t in tabellen] + seiten
    return seiten


def _bild(pfad):
    """Screenshot oder Foto: Text und Tabellen aus der Texterkennung (nur für einzelne Dateien im Chat, nicht für den Wissensordner)."""
    import bild_tabelle
    import mpt
    try:
        r = bild_tabelle.lesen([Path(pfad).read_bytes()])
    except bild_tabelle.KeinBild as f:
        raise WissenFehler(str(f)) from f
    except mpt.KeineTexterkennung as f:
        raise WissenFehler(f"Die Texterkennung geht auf diesem Laptop nicht ({f})") from f
    if not r["text"].strip():
        raise WissenFehler("In diesem Bild habe ich keinen Text gefunden")
    return [(1, _sauber(r["text"]))], [t for x in r["tabellen"] if (t := nachschlagen._tabelle("", x["spalten"], x["zeilen"], None))]


def datei_inhalt(pfad, fortschritt=None):
    """([(seite, text)], [Tabellen aus nachschlagen.py])"""
    pfad = Path(pfad)
    endung = pfad.suffix.lower()
    if endung in BILDER:
        return _bild(pfad)
    if endung not in ENDUNGEN:
        raise WissenFehler(f"Dateityp {endung} wird nicht unterstützt")
    if pfad.stat().st_size > MAX_DATEI_MB * 1e6:
        raise WissenFehler(f"grösser als {MAX_DATEI_MB} MB")
    tabellen = []
    try:
        if endung == ".pdf":
            seiten, tabellen = _pdf(pfad, fortschritt)
        elif endung == ".docx":
            seiten, tabellen = _docx(pfad)
        elif endung in (".xlsx", ".xlsm", ".xls", ".csv"):
            seiten, tabellen = _tabelle(pfad)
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
        import kern
        raise WissenFehler(str(kern.lesefehler(pfad.name, pfad.read_bytes(), fehler))) from fehler
    seiten = [(nr, _sauber(t)) for nr, t in seiten]
    if not tabellen and not any(t for _, t in seiten):
        raise WissenFehler("kein Text gefunden")
    return seiten, tabellen


def abschnitte_bilden(seiten, tabellen, laenge=ABSCHNITT_ZEICHEN):
    """Text in Abschnitten, Tabellen Zeile für Zeile mit Spaltennamen. Was schon in einer Tabelle steht, kommt nicht doppelt."""
    woerter = {w for t in tabellen for z in [t["spalten"], *t["zeilen"]] for zelle in z for w in zelle.split()} if sum(len(t["zeilen"]) for t in tabellen) > 1 else set()

    def in_tabelle(zeile):
        w = zeile.replace("|", " ").split()
        return len(w) >= 2 and sum(1 for x in w if x in woerter) >= 0.85 * len(w)
    if woerter:
        seiten = [(nr, "\n".join(z for z in text.split("\n") if not in_tabelle(z)).strip()) for nr, text in seiten]
    erg = teilen(seiten)
    for t in tabellen:
        kopf, stueck, seite = (t["titel"] + "\n") if t["titel"] else "", "", None
        for z, nr in zip(t["zeilen"], t["seiten"]):
            zeile = nachschlagen.zeile_text(t["spalten"], z)
            if stueck and (len(stueck) + len(zeile) > laenge or nr != seite):
                erg.append((seite, kopf + stueck.strip()))
                stueck = ""
            stueck, seite = stueck + zeile + "\n", nr
        if stueck.strip():
            erg.append((seite, kopf + stueck.strip()))
    return erg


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
        bekannt = {z["pfad"]: dict(z) for z in con.execute("SELECT id, pfad, groesse, geaendert, leser FROM dokumente")}
    zu_lesen = []
    for p in dateien:
        alt = bekannt.get(str(p))
        st_ = p.stat()
        if not alt or alt["groesse"] != st_.st_size or abs((alt["geaendert"] or 0) - st_.st_mtime) > 1 or (alt["leser"] or 1) < LESER:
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
        alt = con.execute("SELECT id, pruefsumme, leser FROM dokumente WHERE pfad=?", (str(pfad),)).fetchone()
    summe = _pruefsumme(pfad)
    if alt and alt["pruefsumme"] == summe and (alt["leser"] or 1) >= LESER:                   # nur Zeitstempel geändert
        with closing(_verbindung()) as con, con:
            con.execute("UPDATE dokumente SET geaendert=?, groesse=? WHERE id=?", (st_.st_mtime, st_.st_size, alt["id"]))
        return None
    try:
        seiten, tabellen = datei_inhalt(pfad)
        abschnitte = abschnitte_bilden(seiten, tabellen)
        fehler = None
    except WissenFehler as e:
        seiten, tabellen, abschnitte, fehler = [], [], [], str(e)
    seitenzahl = max([nr for nr, _ in seiten] + [nr for t in tabellen for nr in t["seiten"]], default=0)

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
                        "eingelesen=?, fehler=?, leser=? WHERE id=?",
                        (pfad.name, st_.st_size, st_.st_mtime, summe, seitenzahl, len(abschnitte), jetzt, fehler, LESER,
                         dok_id))
        else:
            dok_id = con.execute("INSERT INTO dokumente (pfad, name, groesse, geaendert, pruefsumme, seiten, "
                                 "abschnitte, eingelesen, fehler, leser) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                 (str(pfad), pfad.name, st_.st_size, st_.st_mtime, summe, seitenzahl,
                                  len(abschnitte), jetzt, fehler, LESER)).lastrowid
        con.executemany("INSERT INTO tabellen (dok_id, titel, spalten, zeilen, seiten) VALUES (?, ?, ?, ?, ?)",
                        [(dok_id, t["titel"], *(json.dumps(t[k], ensure_ascii=False) for k in ("spalten", "zeilen", "seiten"))) for t in tabellen])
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


def _verwandte(woerter):
    """Weitere Wörter und Wortstämme zur Frage: «Zahlungsfrist» findet auch «Zahlungsbedingungen» und «Skonto»."""
    erg = []
    for w in woerter:
        for gruppe in VERWANDT:
            if w in gruppe.split() or len(w) >= 7 and any(g.startswith(w[:7]) for g in gruppe.split()):
                erg += gruppe.split()
        if len(w) >= 8 and w.isalpha():
            erg.append(w[:max(6, int(len(w) * 0.6))])
    return [x for x in dict.fromkeys(erg) if x not in woerter]


def _schlagwort_suche(con, frage, anzahl):
    woerter = _woerter(frage)
    if not woerter:
        return []
    if _fts_bereit(con):
        # Jedes Wort auch als Wortanfang (Preis -> Preisliste); Zahlen/Artikelnummern exakt
        def suche(liste):
            teile = [f'"{w}"*' if not re.fullmatch(r"[\d.\-/]+", w) else f'"{w}"' for w in liste]
            return [z[0] for z in con.execute(
                "SELECT rowid FROM abschnitte_fts WHERE abschnitte_fts MATCH ? ORDER BY bm25(abschnitte_fts) LIMIT ?",
                (" OR ".join(teile), anzahl))]
        try:
            direkt, verwandte = suche(woerter), _verwandte(woerter)
            if not verwandte:
                return direkt
            # Stellen, in denen sowohl der Name als auch ein verwandtes Wort steht, zuerst
            weitere = suche(verwandte)
            beide = [i for i in direkt if i in set(weitere)]
            return list(dict.fromkeys(beide + direkt[:anzahl // 2] + weitere))[:anzahl]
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
#  4. Antworten: nachschlagen, sonst die KI mit den passenden Stellen, sonst die beste Stelle
# -----------------------------------------------------------------------------

SYSTEM = ("Du beantwortest Fragen eines Product Manager Assistant (Licht und Haustechnik) mit Auszügen aus seinen Dokumenten.\n"
          "- Schreibe nur, was in den Auszügen steht. Zahlen, Preise, Fristen, Namen und Artikelnummern genau so übernehmen.\n"
          "- Beginne mit der Antwort in einem Satz, danach höchstens drei kurze Sätze.\n"
          "- Setze hinter jede Aussage die Nummer des Auszugs, zum Beispiel [1].\n"
          "- Steht die Antwort nicht in den Auszügen, schreibe nur: NICHT GEFUNDEN\n"
          "- Deutsch, mit ss statt ß.")
_TABELLEN = {"schluessel": None, "liste": []}


def verzeichnisse():
    """Alle Tabellen aus den Dokumenten und die Zuständigkeitsliste, bereit zum Nachschlagen."""
    import pendenzen
    import zustaendigkeit
    with closing(_verbindung()) as con:
        stand = tuple(con.execute("SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(SUM(dok_id), 0) FROM tabellen").fetchone())
        liste = zustaendigkeit.alle()
        schluessel = (stand, len(liste), sum(z["id"] or 0 for z in liste), json.dumps(pendenzen.pms(), ensure_ascii=False))
        if _TABELLEN["schluessel"] == schluessel:
            return _TABELLEN["liste"]
        namen, erg = nachschlagen._pm_namen(), []
        eigene = nachschlagen.zustaendigkeits_tabelle()
        if eigene:
            erg.append(nachschlagen.Verzeichnis(eigene, namen))
        for z in con.execute("SELECT t.*, d.name, d.pfad, d.seiten AS anzahl FROM tabellen t JOIN dokumente d ON d.id = t.dok_id ORDER BY d.name"):
            t = {"titel": z["titel"], "quelle": z["name"], "pfad": z["pfad"], "seiten_anzahl": z["anzahl"] or 1, **{k: json.loads(z[k]) for k in ("spalten", "zeilen", "seiten")}}
            erg.append(nachschlagen.Verzeichnis(t, namen))
    _TABELLEN.update(schluessel=schluessel, liste=erg)
    return erg


def beispiele():
    """Bis zu drei Fragen, auf die in den eigenen Dokumenten wirklich eine Antwort steht."""
    import zustaendigkeit
    erg = [f"Wer ist für {h} zuständig?"] if (h := zustaendigkeit.beispiel_hersteller()) else []
    for v in verzeichnisse():
        nr, preis = v.spalte("artikelnummer"), v.spalte("ek", "uvp")
        z = next((z for z in v.t["zeilen"] if nr is not None and preis is not None and z[nr] and z[preis]), None)
        if z:
            erg.append(f"Was kostet {z[nr]}?")
            break
    with closing(_verbindung()) as con:
        for muster, frage in (("%zahlungsfrist%", "Welche Zahlungsfrist steht"), ("%zahlungsbeding%", "Welche Zahlungsbedingungen stehen"), ("%lieferzeit%", "Welche Lieferzeit steht"), ("%garantie%", "Wie lange ist die Garantie")):
            z = con.execute("SELECT d.name FROM abschnitte a JOIN dokumente d ON d.id = a.dok_id WHERE a.text LIKE ? AND LENGTH(d.name) < 44 LIMIT 1", (muster,)).fetchone()
            if z:
                erg.append(f"{frage} in «{re.sub(r'[_]+', ' ', Path(z['name']).stem)}»?")
                break
    return erg[:3]


class Unterlage:
    """Eine einzelne Datei (Anhang, im Chat hineingezogen): dieselben Fragen, ohne sie zu speichern."""

    def __init__(self, name, inhalt, fortschritt=None):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            pfad = Path(tmp) / (re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name).name) or "datei")
            pfad.write_bytes(inhalt)
            self.seiten, tabellen = datei_inhalt(pfad, fortschritt)
        self.name = name
        self.anzahl = max([nr for nr, _ in self.seiten] + [nr for t in tabellen for nr in t["seiten"]], default=1)
        self.abschnitte = abschnitte_bilden(self.seiten, tabellen)
        self.verzeichnisse = [nachschlagen.Verzeichnis({**t, "quelle": name, "pfad": None, "seiten_anzahl": self.anzahl}, nachschlagen._pm_namen()) for t in tabellen]

    def text(self, zeichen=6000):
        return "\n".join(t for _, t in self.abschnitte)[:zeichen]

    def suchen(self, frage, anzahl=TREFFER):
        import math
        woerter = _woerter(frage)
        gewicht = [(w, 1.0) for w in woerter] + [(w, 0.45) for w in _verwandte(woerter)]
        klein = [t.lower() for _, t in self.abschnitte]
        punkte = [0.0] * len(klein)
        for w, g in gewicht:
            muster = re.compile(rf"(?<!\w){re.escape(w)}")
            zahl = [len(muster.findall(t)) for t in klein]
            n = sum(1 for z in zahl if z)
            for i, z in enumerate(zahl):
                if z:
                    punkte[i] += g * math.log(1 + len(klein) / n) * z / (z + 1)
        beste = sorted((i for i, p in enumerate(punkte) if p > 0), key=lambda i: -punkte[i])[:anzahl] or list(range(min(3, len(klein))))
        return [{"id": f"a{i}", "text": self.abschnitte[i][1], "seite": self.abschnitte[i][0], "seiten": self.anzahl, "name": self.name, "pfad": None, "dok_id": None, "art": "wort"} for i in beste]


SATZENDE = re.compile(r"(?<=[^\d\s][.!?])\s+(?=[A-ZÄÖÜ«\"(])")          # nicht nach «31.» oder «1.»


def _kernstelle(text, frage, laenge=STELLE_ZEICHEN):
    """Die Zeilen eines Abschnitts, die am besten zur Frage passen, mit ihren Nachbarn (kürzer = die KI antwortet schneller)."""
    if len(text) <= laenge:
        return text
    woerter = _woerter(frage)
    zeilen = [z for x in text.split("\n") for z in (SATZENDE.split(x) if len(x) > 260 else [x]) if z.strip()]
    wert = [sum((2 if w in z.lower() else 0) for w in woerter) + sum(1 for w in _verwandte(woerter) if w in z.lower()) for z in zeilen]
    drin, rest = set(), laenge
    for i in sorted(range(len(zeilen)), key=lambda i: -wert[i]):
        for j in (i, i - 1, i + 1):
            if 0 <= j < len(zeilen) and j not in drin and len(zeilen[j]) <= rest:
                drin.add(j)
                rest -= len(zeilen[j]) + 1
        if rest < 60:
            break
    erg, vorher = [], None
    for j in sorted(drin):
        erg.append(("… " if vorher is not None and j != vorher + 1 else "") + zeilen[j])
        vorher = j
    return "\n".join(erg)


def _zahlen(text):
    return {re.sub(r"['’\s]", "", z).replace(",", ".").rstrip(".") for z in re.findall(r"\d[\d'’.,]*", text)}


def zahlen_pruefen(antwort, stellen):
    """Zahlen in der Antwort, die in keiner Stelle vorkommen (kleine Modelle verschreiben sich gern)."""
    da = _zahlen(" ".join(stellen))
    ohne = re.sub(r"\[\d{1,2}\]", " ", antwort)
    return sorted(z for z in _zahlen(ohne) if z not in da and z.lstrip("0") not in {d.lstrip("0") for d in da} and len(z) > 1)


def bester_satz(treffer, frage):
    """Ohne KI: die Zeile, die am besten passt, als Zitat. Steht sie als Titel über einer Liste, kommt die Liste mit."""
    woerter, verwandte, bestes = _woerter(frage), _verwandte(_woerter(frage)), (0, "")
    zahl = re.search(r"wie ?(viel|hoch|lange|gross|schwer)|wann|frist|datum|kostet|preis|mindest", frage.lower())
    for t in treffer[:4]:
        alles = f"{t['name']} {t['text']}".lower()
        deckung = sum(1 for w in woerter if w in alles) / max(1, len(woerter))          # Dokumente, in denen auch der Name vorkommt, zuerst
        zeilen = [z.strip() for x in t["text"].split("\n") for z in SATZENDE.split(x) if z.strip()]
        for i, z in enumerate(zeilen):
            k = z.lower()
            direkt = [w for w in woerter if w in k]
            punkte = sum(1 if w in t["name"].lower() else 2 for w in direkt) + sum(1.2 for w in verwandte if w in k and not any(d.startswith(w) for d in direkt)) - (0.8 if len(z) < 25 else 0)
            punkte += (0.9 if zahl else 0.4) if punkte > 0 and re.search(r"\d", z) else 0
            punkte *= 0.3 + deckung
            if len(z) >= 12 and punkte > bestes[0]:
                if len(z) < 70 and not re.search(r"[.:;%]|\d", z.rstrip(" .")):
                    for weiter in zeilen[i + 1:i + 7]:
                        z = f"{z}\n{weiter}" if len(z) + len(weiter) < 330 else z
                bestes = (punkte, z)
    return bestes[1][:360].strip(" -•#")


_NUMMER = re.compile(r"(?<![\w.])[A-Za-z0-9][\w./-]{3,}[A-Za-z0-9]")
_MASS = re.compile(r"\d+([.,]\d+)?(k|v|w|a|mm|cm|m|kg|g|lm|chf|eur|ah|mah|kwh|kw|wh|hz|°)?|\d+x\d+\w*|\d{1,2}[./-]\d{1,2}([./-]\d{2,4})?|\d+-\w*[a-zäöü]{3,}|(kw|q|ip|jan|feb|mär|apr|mai|jun|jul|aug|sep|okt|nov|dez)\W?\d+", re.I)


def _eng(text):
    return re.sub(r"[\s.\-/_]+", "", text.lower())


def fremde_nummern(frage, unterlage=None):
    """Artikelnummern oder EAN in der Frage, die nirgends vorkommen: Dazu gibt es keine Antwort, auch nicht von der KI. -> [(Nummer, ähnliche)]"""
    nummern = [n for n in _NUMMER.findall(frage) if len(re.findall(r"\d", n)) >= (6 if n.isdigit() else 3) and (n.isdigit() or not _MASS.fullmatch(n))]
    if not nummern:
        return []
    import difflib
    fehlt = []
    for n in nummern:
        if unterlage:
            alles = "\n".join(t for _, t in unterlage.abschnitte)
            if _eng(n) in _eng(alles):
                return []
            da = {x for x in _NUMMER.findall(alles) if re.search(r"\d", x)}
        else:
            with closing(_verbindung()) as con:
                if con.execute("SELECT 1 FROM abschnitte WHERE REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(text), '-', ''), ' ', ''), '.', ''), '/', ''), '_', '') LIKE ? LIMIT 1", (f"%{_eng(n)}%",)).fetchone():
                    return []
            da = set()
        fehlt.append((n, difflib.get_close_matches(n, da, 3, 0.78)))
    return fehlt


def antworten(frage, treffer=None, beim_text=None, griff=None, unterlage=None):
    """Rückgabe: dict(art: tabelle | ki | stelle | nichts, antwort, gefunden, quellen [Treffer], treffer [Treffer], ki info oder None,
    hinweis, tabelle, zweifel [Zahlen, die in keiner Stelle stehen]). beim_text(bisher) kommt bei jedem neuen Wort."""
    ergebnis = {"art": "nichts", "antwort": "", "gefunden": False, "quellen": [], "treffer": [], "ki": None, "hinweis": "", "tabelle": None, "zweifel": []}
    direkt = nachschlagen.antwort(frage, unterlage.verzeichnisse if unterlage else verzeichnisse(), bool(unterlage)) if treffer is None else None
    if direkt:
        quellen = [{"id": f"t{i}", "text": "\n".join(nachschlagen.zeile_text(direkt["tabelle"]["spalten"], z) for z in direkt["tabelle"]["zeilen"][:6]) if not i else "", "seite": q["seite"],
                    "seiten": 2 if q["seite"] else 1, "name": q["quelle"], "pfad": q["pfad"], "dok_id": None, "art": "tabelle"} for i, q in enumerate(direkt["quellen"])]
        ergebnis.update(art="tabelle", antwort=direkt["text"], gefunden=True, quellen=quellen, treffer=quellen, tabelle={**direkt["tabelle"], "treffer": direkt["treffer"]})
        return ergebnis
    fremd = fremde_nummern(frage, unterlage) if treffer is None else []
    if fremd:
        nummer, aehnlich = fremd[0]
        ergebnis["antwort"] = (f"«{nummer}» kommt in {'«' + unterlage.name + '»' if unterlage else 'deinen Dokumenten'} nicht vor."
                               + (f" Meinst du {' oder '.join(f'«{x}»' for x in aehnlich)}?" if aehnlich else ""))
        return ergebnis
    treffer = (unterlage.suchen(frage) if unterlage else suchen(frage)) if treffer is None else treffer
    ergebnis["treffer"] = treffer
    if not treffer:
        ergebnis["antwort"] = (f"In «{unterlage.name}» steht dazu nichts." if unterlage else "In deinen Dokumenten steht dazu nichts." if kennzahlen()["dokumente"] else
                               "Es sind noch keine Dokumente da. Zieh sie in den Chat oder auf die Seite «Dokumente fragen».")
        return ergebnis
    if beim_text:
        beim_text("", treffer)                                  # die Stellen sind sofort da, die Antwort folgt
    stellen = [_kernstelle(t["text"], frage) for t in treffer[:STELLEN_KI]]
    prompt = "\n\n".join(f"[{i}] {quelle_text(t)}\n{x}" for i, (t, x) in enumerate(zip(treffer, stellen), 1)) + f"\n\nFrage: {frage}"
    try:
        text, info = ki.text_anfrage("wissen_antwort", SYSTEM + profil.ki_laenge(), "Auszüge:\n\n" + prompt,
                                     (lambda bisher: beim_text(bisher, treffer)) if beim_text else None, griff)
    except ki.KiNichtVerfuegbar as fehler:
        if fehler.art == "abbruch":
            raise
        satz = bester_satz(treffer, frage)
        ergebnis.update(art="stelle", antwort="Am besten passt diese Stelle:\n\n> " + satz.replace("\n", "\n> ") if satz else "Das sind die passendsten Stellen aus deinen Dokumenten.",
                        quellen=treffer[:3], gefunden=True, hinweis=str(fehler))
        return ergebnis
    text = text.replace("ß", "ss").strip()
    if re.search(r"nicht gefunden", text[:60], re.I) or not text:
        ergebnis.update(art="ki", antwort=f"Das steht so nicht in {'«' + unterlage.name + '»' if unterlage else 'deinen Dokumenten'}. Am nächsten kommen diese Stellen.", ki=info, quellen=treffer[:3])
        return ergebnis
    nummern = list(dict.fromkeys(int(n) for n in re.findall(r"\[(\d{1,2})\]", text) if 1 <= int(n) <= len(stellen)))
    ergebnis.update(art="ki", antwort=text, gefunden=True, ki=info, quellen=[treffer[n - 1] for n in nummern] or treffer[:2],
                    zweifel=zahlen_pruefen(text, stellen + [quelle_text(t) for t in treffer[:STELLEN_KI]] + [frage]))
    if nummern:                                                 # Nummern im Text so, wie die Quellen darunter gezählt sind
        neu = {n: i for i, n in enumerate(nummern, 1)}
        ergebnis["antwort"] = re.sub(r"\[(\d{1,2})\]", lambda m: f"[{neu[int(m.group(1))]}]" if int(m.group(1)) in neu else "", text)
    return ergebnis


def ausschnitt(text, frage, laenge=320):
    """Kurzer Ausschnitt um das erste Suchwort, Suchwörter fett (für die Anzeige, Markdown)."""
    woerter = _woerter(frage)
    text = _kernstelle(text, frage, max(laenge, 300)) if len(text) > laenge * 1.4 else text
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
