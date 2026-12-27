"""
lernen.py – was das Tool aus deinen Korrekturen lernt (kein Fine-Tuning, nur Beispiele)

  - Lieferanten-Profile: Spaltenzuordnung pro Lieferant, wird beim nächsten PDF automatisch angewendet
  - Mail-Beispiele: geänderte Kategorie/Priorität, gelöschte Aufgaben (ohne Mailtext)
  - Antwort-Beispiele: deine bearbeiteten Entwürfe als Stilvorlage für künftige Prompts (Few-Shot)

Alles in daten/gelernt.sqlite (nur lokal, nicht im Git). Gespeichert wird nur das Nötigste.
"""

import datetime as dt
import json
import os
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path

# Für Tests kann ein anderer Ordner gesetzt werden (ARBEITS_ASSISTENT_DATEN), sonst daten/ im App-Ordner
DATEN = Path(os.environ.get("ARBEITS_ASSISTENT_DATEN") or Path(__file__).resolve().parent / "daten")
DB = DATEN / "gelernt.sqlite"
ANTWORT_MAX_ZEICHEN = 800        # Entwürfe werden gekürzt gespeichert

SCHEMA = """
CREATE TABLE IF NOT EXISTS lieferanten_profile (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, signatur TEXT NOT NULL, spalten TEXT NOT NULL,
    zuordnung TEXT NOT NULL, waehrung TEXT, erstellt TEXT, geaendert TEXT, genutzt INTEGER DEFAULT 0,
    UNIQUE(name, signatur));
CREATE TABLE IF NOT EXISTS mail_beispiele (
    id INTEGER PRIMARY KEY, art TEXT NOT NULL, betreff TEXT, absender TEXT,
    kategorie_alt TEXT, kategorie_neu TEXT, prio_alt TEXT, prio_neu TEXT, aufgabe TEXT, zeit TEXT);
CREATE TABLE IF NOT EXISTS antwort_beispiele (
    id INTEGER PRIMARY KEY, betreff TEXT, kategorie TEXT, entwurf TEXT NOT NULL, zeit TEXT);
CREATE TABLE IF NOT EXISTS einstellungen (schluessel TEXT PRIMARY KEY, wert TEXT);
"""


def _verbindung():
    DATEN.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def _jetzt():
    return dt.datetime.now().isoformat(timespec="seconds")


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


# -----------------------------------------------------------------------------
#  Einfache Einstellungen (z.B. eigene Firma)
# -----------------------------------------------------------------------------

def wert(schluessel, standard=""):
    with closing(_verbindung()) as con:
        zeile = con.execute("SELECT wert FROM einstellungen WHERE schluessel=?", (schluessel,)).fetchone()
    return zeile["wert"] if zeile else standard


def wert_setzen(schluessel, inhalt):
    with closing(_verbindung()) as con, con:
        con.execute("INSERT OR REPLACE INTO einstellungen VALUES (?, ?)", (schluessel, inhalt))


# -----------------------------------------------------------------------------
#  Lieferanten-Profile
# -----------------------------------------------------------------------------

def signatur(spalten):
    """Fingerabdruck einer Tabelle: die normalisierten Spaltennamen (Reihenfolge egal)."""
    return "|".join(sorted(_norm(s) for s in spalten if not re.fullmatch(r"spalte \d+", _norm(s))))


def lieferant_raten(texte):
    """Vorschlag für den Lieferantennamen aus dem PDF-Text: Firmenzeile, die am häufigsten vorkommt
    (ohne die eigene Firma). Gibt "" zurück, wenn nichts Passendes gefunden wird."""
    eigene = _norm(wert("eigene_firma"))
    zaehler = {}
    for text in texte:
        for zeile in text.splitlines():
            m = re.search(r"([A-ZÄÖÜ][\w&.\-’' ]{1,40}?\b(?:AG|GmbH|SA|Sàrl|S\.A\.|Ltd|KG|Inc))\b", zeile)
            if m:
                name = m.group(1).strip()
                if eigene and eigene in _norm(name):
                    continue
                zaehler[name] = zaehler.get(name, 0) + 1
    return max(zaehler, key=zaehler.get) if zaehler else ""


def profil_finden(spalten, texte=()):
    """Passendes Profil zu einer Tabelle: gleiche Spalten, oder Name im PDF und ≥ 70 % gleiche Spalten."""
    sig = signatur(spalten)
    eigene = set(sig.split("|"))
    alltext = _norm(" ".join(texte))
    with closing(_verbindung()) as con:
        profile = con.execute("SELECT * FROM lieferanten_profile ORDER BY geaendert DESC").fetchall()
    beste = None
    for p in profile:
        andere = set(p["signatur"].split("|"))
        gleich = len(eigene & andere) / max(1, len(eigene | andere))
        name_im_text = bool(_norm(p["name"])) and _norm(p["name"]) in alltext
        punkte = (p["signatur"] == sig) * 2 + name_im_text
        if (p["signatur"] == sig or (name_im_text and gleich >= 0.7)) and (beste is None or punkte > beste[0]):
            beste = (punkte, p)
    if not beste:
        return None
    p = beste[1]
    return {"id": p["id"], "name": p["name"], "zuordnung": json.loads(p["zuordnung"]),
            "waehrung": p["waehrung"], "genutzt": p["genutzt"]}


def profil_genutzt(profil_id):
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE lieferanten_profile SET genutzt = genutzt + 1 WHERE id=?", (profil_id,))


def profil_speichern(name, spalten, zuordnung, waehrung):
    """Legt das Profil an oder aktualisiert es (gleicher Name + gleiche Spalten)."""
    name = name.strip()
    if not name:
        return None
    sig = signatur(spalten)
    daten = json.dumps({z: s for z, s in zuordnung.items() if s}, ensure_ascii=False)
    with closing(_verbindung()) as con, con:
        con.execute(
            "INSERT INTO lieferanten_profile (name, signatur, spalten, zuordnung, waehrung, erstellt, geaendert) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(name, signatur) DO UPDATE SET "
            "zuordnung=excluded.zuordnung, waehrung=excluded.waehrung, spalten=excluded.spalten, "
            "geaendert=excluded.geaendert",
            (name, sig, json.dumps(list(spalten), ensure_ascii=False), daten, waehrung, _jetzt(), _jetzt()))
        return con.execute("SELECT id FROM lieferanten_profile WHERE name=? AND signatur=?",
                           (name, sig)).fetchone()["id"]


def profile():
    with closing(_verbindung()) as con:
        zeilen = con.execute("SELECT * FROM lieferanten_profile ORDER BY name").fetchall()
    return [{"id": z["id"], "Lieferant": z["name"], "Spalten": len(json.loads(z["spalten"])),
             "Zuordnung": ", ".join(f"{k} ← {v}" for k, v in json.loads(z["zuordnung"]).items() if v),
             "Währung": z["waehrung"], "Genutzt": z["genutzt"], "Geändert": z["geaendert"]} for z in zeilen]


# -----------------------------------------------------------------------------
#  Mail-Einordnung (Beispiele aus deinen Korrekturen)
# -----------------------------------------------------------------------------

def mail_korrektur(betreff, absender, kategorie_alt, kategorie_neu, prio_alt, prio_neu):
    if kategorie_alt == kategorie_neu and prio_alt == prio_neu:
        return
    with closing(_verbindung()) as con, con:
        con.execute("INSERT INTO mail_beispiele (art, betreff, absender, kategorie_alt, kategorie_neu, "
                    "prio_alt, prio_neu, zeit) VALUES ('einordnung', ?, ?, ?, ?, ?, ?, ?)",
                    (betreff[:200], absender[:120], kategorie_alt, kategorie_neu, prio_alt, prio_neu, _jetzt()))


def aufgabe_geloescht(betreff, absender, aufgabe):
    """Eine erkannte Aufgabe war keine: als Gegenbeispiel merken."""
    with closing(_verbindung()) as con, con:
        con.execute("INSERT INTO mail_beispiele (art, betreff, absender, aufgabe, zeit) "
                    "VALUES ('aufgabe_geloescht', ?, ?, ?, ?)", (betreff[:200], absender[:120], aufgabe[:300], _jetzt()))


def mail_beispiele(anzahl=8):
    with closing(_verbindung()) as con:
        return [dict(z) for z in con.execute("SELECT * FROM mail_beispiele ORDER BY id DESC LIMIT ?", (anzahl,))]


def mail_beispiele_prompt(anzahl=8):
    """Text für den Prompt: «So hat die Nutzerin/der Nutzer früher korrigiert»."""
    zeilen = []
    for b in mail_beispiele(anzahl):
        if b["art"] == "einordnung":
            zeilen.append(f"- Betreff «{b['betreff']}» von {b['absender']}: Kategorie {b['kategorie_neu']}, "
                          f"Priorität {b['prio_neu']} (nicht {b['kategorie_alt']}/{b['prio_alt']})")
        else:
            zeilen.append(f"- Betreff «{b['betreff']}»: «{b['aufgabe']}» ist KEINE Aufgabe")
    return "\n".join(zeilen)


# -----------------------------------------------------------------------------
#  Antwortentwürfe (Stil)
# -----------------------------------------------------------------------------

def antwort_merken(betreff, kategorie, ki_entwurf, endfassung):
    """Speichert deine Endfassung, wenn du den KI-Entwurf geändert hast."""
    if not endfassung.strip() or endfassung.strip() == (ki_entwurf or "").strip():
        return False
    with closing(_verbindung()) as con, con:
        con.execute("INSERT INTO antwort_beispiele (betreff, kategorie, entwurf, zeit) VALUES (?, ?, ?, ?)",
                    (betreff[:200], kategorie, endfassung.strip()[:ANTWORT_MAX_ZEICHEN], _jetzt()))
    return True


def antwort_beispiele(kategorie=None, anzahl=3):
    """Die neuesten Beispiele, bevorzugt aus derselben Kategorie."""
    with closing(_verbindung()) as con:
        zeilen = [dict(z) for z in con.execute("SELECT * FROM antwort_beispiele ORDER BY id DESC LIMIT 30")]
    zeilen.sort(key=lambda z: z["kategorie"] != kategorie)      # gleiche Kategorie zuerst (stabil)
    return zeilen[:anzahl]


# -----------------------------------------------------------------------------
#  Verwaltung (Seite «Gelerntes»)
# -----------------------------------------------------------------------------

TABELLEN = {"profile": "lieferanten_profile", "mail": "mail_beispiele", "antwort": "antwort_beispiele"}


def eintraege(art):
    with closing(_verbindung()) as con:
        return [dict(z) for z in con.execute(f"SELECT * FROM {TABELLEN[art]} ORDER BY id DESC")]


def loeschen(art, ids):
    with closing(_verbindung()) as con, con:
        con.executemany(f"DELETE FROM {TABELLEN[art]} WHERE id=?", [(i,) for i in ids])


def alles_zuruecksetzen():
    with closing(_verbindung()) as con, con:
        for tabelle in TABELLEN.values():
            con.execute(f"DELETE FROM {tabelle}")


def anzahl():
    with closing(_verbindung()) as con:
        return {art: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for art, t in TABELLEN.items()}
