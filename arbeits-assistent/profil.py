"""
profil.py – persönliche Profile: jede Person stellt das Tool für sich ein

Pro Person: Name, Rolle, Aussehen (Design, Farbe, Schrift …), Kästchen mit den Tools, Startseite, eigene PMs und wie PowerPoint
und PDF aussehen sollen (Vorlage, Farbe, Logo, Zahlen). Aufgaben, Mails, Preislisten und Gelerntes gehören weiterhin allen, die
diesen Arbeits-Assistenten nutzen. Ein Profil ist keine Anmeldung und schützt nichts – es richtet das Tool nur ein.
Welches Profil gilt, sagt der Browser bei jeder Anfrage (Kopfzeile X-Profil).
"""

import json
import re
import shutil
import uuid
from contextlib import closing
from contextvars import ContextVar

import datenbank
import lernen

ORDNER = lernen.DATEN / "profile"
AKTUELL = ContextVar("profil", default=None)
ROLLEN = {"pma": "Product Manager Assistant", "pm": "Product Manager", "spm": "Senior Product Manager", "andere": "Andere Aufgabe"}
FARBCODE = r"#[0-9a-fA-F]{6}"
FARBEN = ("#0E7490", "#1D4ED8", "#6D3FD1", "#B4236E", "#C2183C", "#B4530A", "#15803D", "#475569")
STILE = ("fluessig", "lichtraum", "tafel", "schaltplan", "papier", "plakat", "futur", "bluete", "effizient", "einfach", "produktiv")
STANDARD = {
    # je_stil: was diese Person bei einem Design zuletzt gewählt hatte ({"papier": {"akzent", "thema", "ecken"}}), damit es beim Zurückwechseln wieder da ist
    "aussehen": {"stil": "fluessig", "je_stil": {}, "thema": "auto", "akzent": "#0E7490", "hintergrund": "fluss", "effekte": "voll", "glas": 55, "ecken": "rund", "dichte": "normal",
                 "schriftart": "manrope", "schrift": "normal", "kontrast": "normal", "bewegung": "normal"},
    "menue": {"folge": [], "aus": []},
    "start": {"karten": ["aufgaben", "trends"], "seite": "/", "chips": []},
    "ausgabe": {"vorlage": "", "farbe": "", "schrift": "", "zahlen": "genau", "diagramme": "genau", "groesse": "normal", "seitenzahl": True, "fusszeile": "", "autor": "", "sofort": True},
    "arbeit": {"pms": [], "liste": "importtool"},
    "assistent": {"antwort": "normal", "gruss": ""},
}
WAHL = {("aussehen", "stil"): STILE, ("aussehen", "thema"): ("auto", "hell", "dunkel"), ("aussehen", "hintergrund"): ("fluss", "ruhig", "papier", "bild"), ("aussehen", "effekte"): ("voll", "leicht", "aus"),
        ("aussehen", "ecken"): ("rund", "weich", "klar"), ("aussehen", "dichte"): ("luftig", "normal", "kompakt"), ("aussehen", "schriftart"): ("manrope", "atkinson", "system"),
        ("aussehen", "schrift"): ("normal", "gross", "sehr-gross"), ("aussehen", "kontrast"): ("normal", "stark"), ("aussehen", "bewegung"): ("normal", "wenig"),
        ("ausgabe", "zahlen"): ("genau", "kurz"), ("ausgabe", "diagramme"): ("genau", "muster"), ("ausgabe", "groesse"): ("klein", "normal", "gross"),
        ("assistent", "antwort"): ("kurz", "normal", "ausfuehrlich")}
SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (id TEXT PRIMARY KEY, name TEXT NOT NULL, rolle TEXT, einstellungen TEXT, erstellt TEXT, zuletzt TEXT);
"""
BILDER = {"logo": 2_000_000, "hintergrund": 12_000_000}           # Name -> grösste erlaubte Datei


def _verbindung():
    lernen._verbindung()
    return datenbank.verbinden(lernen.DB, "profile", lambda con: con.executescript(SCHEMA))


def _voll(einstellungen):
    """Gespeicherte Einstellungen, ergänzt um alle Standardwerte."""
    e = json.loads(einstellungen or "{}") if isinstance(einstellungen, str) or einstellungen is None else einstellungen
    return {b: {**werte, **{k: v for k, v in (e.get(b) or {}).items() if k in werte}} for b, werte in STANDARD.items()}


def _pruefen(neu):
    """Nur bekannte Einstellungen mit gültigen Werten übernehmen."""
    aus = {}
    for b, werte in (neu or {}).items():
        for k, v in (werte or {}).items():
            std = STANDARD.get(b, {}).get(k)
            if std is None:
                continue
            if (b, k) in WAHL and v not in WAHL[(b, k)]:
                continue
            if isinstance(std, bool):
                v = bool(v)
            elif isinstance(std, int):
                try:
                    v = max(0, min(100, int(v)))
                except (TypeError, ValueError):
                    continue
            elif isinstance(std, dict):                            # je_stil: jede Angabe einzeln prüfen
                if not isinstance(v, dict):
                    continue
                v = {stil: {x: w for x, w in (angaben or {}).items() if x in ("thema", "ecken") and w in WAHL[(b, x)] or x == "akzent" and re.fullmatch(FARBCODE, str(w))}
                     for stil, angaben in v.items() if stil in STILE and isinstance(angaben, dict)}
            elif isinstance(std, list):
                if not isinstance(v, list):
                    continue
                v = [x if isinstance(x, (str, dict)) else str(x) for x in v][:40]
            else:
                v = str(v or "").strip()[:400]
                if k in ("akzent", "farbe") and v and not re.fullmatch(FARBCODE, v):
                    continue
            aus.setdefault(b, {})[k] = v
    return aus


def alle():
    with closing(_verbindung()) as con:
        zeilen = con.execute("SELECT * FROM profile ORDER BY erstellt").fetchall()
    if not zeilen:                                                # erstes Mal: Profil aus dem bisherigen Namen
        anlegen(lernen.wert("name").strip() or "Mein Profil")
        return alle()
    return [{"id": z["id"], "name": z["name"], "rolle": z["rolle"] or "pma", "einstellungen": _voll(z["einstellungen"]), "zuletzt": z["zuletzt"],
             "logo": bool(bild_pfad(z["id"], "logo")), "bild": bool(bild_pfad(z["id"], "hintergrund"))} for z in zeilen]


def aktuell():
    """Das Profil dieser Anfrage; ohne Angabe das erste."""
    liste = alle()
    return next((p for p in liste if p["id"] == AKTUELL.get()), liste[0])


def anlegen(name, rolle="pma", einstellungen=None):
    name = " ".join((name or "").split())[:60]
    if not name:
        raise ValueError("Bitte einen Namen eingeben.")
    pid = uuid.uuid4().hex[:10]
    with closing(_verbindung()) as con, con:
        n = con.execute("SELECT COUNT(*) FROM profile").fetchone()[0]
        e = _pruefen(einstellungen or {})
        if n and "akzent" not in e.get("aussehen", {}):           # jede neue Person startet mit einer eigenen Farbe
            e.setdefault("aussehen", {})["akzent"] = FARBEN[n % len(FARBEN)]
        con.execute("INSERT INTO profile VALUES (?, ?, ?, ?, ?, ?)", (pid, name, rolle if rolle in ROLLEN else "pma", json.dumps(e, ensure_ascii=False), lernen._jetzt(), lernen._jetzt()))
    return next(p for p in alle() if p["id"] == pid)


def aendern(pid, name=None, rolle=None, einstellungen=None, ersetzen=False):
    with closing(_verbindung()) as con, con:
        z = con.execute("SELECT * FROM profile WHERE id=?", (pid,)).fetchone()
        if not z:
            raise KeyError(pid)
        e = {} if ersetzen else json.loads(z["einstellungen"] or "{}")
        for b, werte in _pruefen(einstellungen or {}).items():
            e.setdefault(b, {}).update(werte)
        name = " ".join((name or "").split())[:60] or z["name"]
        con.execute("UPDATE profile SET name=?, rolle=?, einstellungen=?, zuletzt=? WHERE id=?",
                    (name, rolle if rolle in ROLLEN else z["rolle"], json.dumps(e, ensure_ascii=False), lernen._jetzt(), pid))
    return next(p for p in alle() if p["id"] == pid)


def loeschen(pid):
    if len(alle()) < 2:
        raise ValueError("Das letzte Profil bleibt – sonst wäre niemand mehr da.")
    with closing(_verbindung()) as con, con:
        con.execute("DELETE FROM profile WHERE id=?", (pid,))
    shutil.rmtree(ORDNER / re.sub(r"[^a-z0-9]", "", pid), ignore_errors=True)


# -----------------------------------------------------------------------------
#  Logo und eigenes Hintergrundbild
# -----------------------------------------------------------------------------
def bild_pfad(pid, art):
    ordner = ORDNER / re.sub(r"[^a-z0-9]", "", pid)
    return next((p for p in (ordner / f"{art}.png", ordner / f"{art}.jpg") if p.exists()), None) if art in BILDER else None


def bild_speichern(pid, art, inhalt):
    """Bild verkleinert speichern (Logo höchstens 800, Hintergrund 2560 Pixel breit)."""
    import io

    from PIL import Image
    if art not in BILDER or not any(p["id"] == pid for p in alle()):
        raise KeyError(pid)
    if len(inhalt) > BILDER[art]:
        raise ValueError(f"Das Bild ist zu gross (höchstens {BILDER[art] // 1_000_000} MB).")
    try:
        img = Image.open(io.BytesIO(inhalt))
        img.load()
    except Exception as f:  # noqa: BLE001
        raise ValueError("Das Bild kann ich nicht lesen. Bitte PNG oder JPG nehmen.") from f
    grenze = 800 if art == "logo" else 2560
    img.thumbnail((grenze, grenze))
    ordner = ORDNER / re.sub(r"[^a-z0-9]", "", pid)
    ordner.mkdir(parents=True, exist_ok=True)
    bild_loeschen(pid, art)
    if art == "logo":
        img.convert("RGBA").save(ordner / "logo.png")
    else:
        img.convert("RGB").save(ordner / "hintergrund.jpg", quality=86)


def bild_loeschen(pid, art):
    p = bild_pfad(pid, art)
    if p:
        p.unlink()


# -----------------------------------------------------------------------------
#  Was andere Module brauchen
# -----------------------------------------------------------------------------
def name(p=None):
    p = p or aktuell()
    return "" if p["name"] == "Mein Profil" else p["name"]


def stil(p=None):
    """Vorgaben für PowerPoint und PDF aus dem Profil."""
    p = p or aktuell()
    a, e = p["einstellungen"]["ausgabe"], p["einstellungen"]["aussehen"]
    logo = bild_pfad(p["id"], "logo")
    aus = {"akzent": (a["farbe"] or e["akzent"]).lstrip("#").upper(), "schrift": a["schrift"] or None, "zahlen": a["zahlen"], "diagramme": a["diagramme"], "groesse": a["groesse"],
           "seitenzahl": a["seitenzahl"], "autor": a["autor"] or name(p), "logo": logo.read_bytes() if logo else None}
    if a["fusszeile"]:
        aus["fusszeile"] = a["fusszeile"]
    return aus


def ki_laenge(p=None):
    """Zusatz für die lokale KI: wie ausführlich diese Person Antworten mag."""
    a = (p or aktuell())["einstellungen"]["assistent"]["antwort"]
    return {"kurz": " Antworte so kurz wie möglich, höchstens zwei Sätze oder eine kurze Liste.",
            "ausfuehrlich": " Antworte ausführlich: alle wichtigen Einzelheiten, klar gegliedert."}.get(a, "")


def grussformel(p=None):
    """Eigene Grussformel für Antwort-Entwürfe; leer = Standard."""
    return " ".join((p or aktuell())["einstellungen"]["assistent"]["gruss"].split())[:80]


def rolle(p=None):
    r = (p or aktuell())["rolle"]
    return ROLLEN[r] if r in ("pma", "pm", "spm") else "Mitarbeiters im Produktmanagement"


def meine_pms(p=None):
    """Namen der PMs, für die diese Person arbeitet; leer = alle."""
    import pendenzen
    da = {x["name"] for x in pendenzen.pms()}
    return [n for n in (p or aktuell())["einstellungen"]["arbeit"]["pms"] if n in da]
