"""
web/r_chat.py – der Chat auf der Startseite: ein Feld für alles, Dateien hinein, Ergebnis heraus

  POST /api/chat/dateien    Dateien erkennen («Das ist eine Preisliste mit 24 Artikeln. Was soll ich damit machen?») -> Auftrag
  POST /api/chat/senden     Text, Dateien, Anhänge aus Mails, eingefügte Tabelle oder ein gedrückter Knopf          -> Auftrag

Ergebnis eines Auftrags ist eine Nachricht (siehe nachricht()): Titel, Text, Knöpfe und «ergebnis» für die rechte Seite.
Was gemeint ist, entscheidet verstehen.py ohne KI; umwandeln, vergleichen, eröffnen, Folien und PDF gehen ebenfalls ohne KI.
Ein Gespräch (Dateien, offene Rückfrage, letztes Ergebnis) liegt nur im Arbeitsspeicher. Gesendet wird nie etwas.
"""

import datetime as dt
import hashlib
import json
import re
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile

import anhang
import assistent
import chat
import gedaechtnis
import kern
import ki
import lernen
import mail_anhaenge
import mail_logik
import mail_quelle
import pendenzen
import profil
import verstehen
import wissen
import zustaendigkeit
from web import r_folien, r_mail, r_navision, r_pdf, r_start, r_werkzeuge, r_wissen
from web.gemeinsam import DATEIEN, XLSX, Ablage, auftrag_starten, download_merken, fehler, im_outlook_thread, outlook, sauber

router = APIRouter(prefix="/api/chat")
GESPRAECHE, ERGEBNISSE = Ablage(24), Ablage(60)
MAX_ZEILEN, MAX_HOCHLADEN = 400, 200e6
BEISPIELE = {"preisliste": ["Preisliste_Linien.pdf"], "vergleich": ["Preisliste_Linien.pdf", "Preisliste_Linien_neu.xlsx"],
             "artikel": ["Preisliste_Musterlicht.xlsx", "Datenblatt_Musterlicht_Panel.pdf", "Datenblatt_Musterlicht_Filament.pdf"], "praesentation": ["Umsatz_2026_Beispiel.xlsx"]}


class ChatFehler(Exception):
    """Etwas fehlt oder ist nicht mehr da. Der Text ist für die Oberfläche gedacht."""


# -----------------------------------------------------------------------------
#  Gespräch, Nachricht, Ergebnis
# -----------------------------------------------------------------------------
def _gespraech(gid):
    """Bestehendes Gespräch oder ein neues (nach einem Neustart des Tools ist das alte weg)."""
    if gid:
        try:
            return GESPRAECHE.get(gid)
        except HTTPException:
            pass
    g = {"id": uuid.uuid4().hex[:12], "dateien": [], "offen": None, "mails": [], "letztes": None, "verlauf": [], "text": None, "schub": [], "zuletzt": None, "frage": "", "frisch": bool(gid)}
    GESPRAECHE.neu(g, g["id"])
    return g


def nachricht(text="", kopf="", **mehr):
    return {"kopf": kopf, "text": text, "marke": "", "knoepfe": [], "ergebnis": None, "mails": [], "aufgaben": [], "braucht": None, "aktion": None, "info": "", "geaendert": False, **mehr}


def knopf(name, werkzeug, dateien=(), haupt=False, **werte):
    """Knopf im Chat: Ein Klick schickt den Auftrag ab, der Name steht danach als deine Nachricht im Gespräch."""
    return {"name": name, "haupt": haupt, "aktion": {"werkzeug": werkzeug, "dateien": [d if isinstance(d, str) else d["id"] for d in dateien], "werte": werte}}


def zeigen(g, art, titel, unter="", werkzeug="", **mehr):
    """Ergebnis für die rechte Seite; bleibt abrufbar, solange das Tool läuft."""
    e = {"art": art, "titel": titel, "unter": unter, "werkzeug": werkzeug, "downloads": [], "seite": None, **mehr}
    e["id"] = uuid.uuid4().hex[:12]
    ERGEBNISSE.neu(sauber(e), e["id"])
    g["letztes"] = e
    return e


def _mal(n, eins, viele):
    return f"{n} {eins if n == 1 else viele}"


MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
ZAHLWORT = ("null", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf")


def _wort(n):
    return ZAHLWORT[n] if 0 <= n < len(ZAHLWORT) else f"{n:,}".replace(",", "’")


def _und(teile):
    teile = [t for t in teile if t]
    return ", ".join(teile[:-1]) + " und " + teile[-1] if len(teile) > 1 else "".join(teile)


# -----------------------------------------------------------------------------
#  Dateien
# -----------------------------------------------------------------------------
def _lesbarer_name(name, i=0):
    """Windows nennt eingefügte Screenshots «{EAF80A10-…}.png»: daraus wird «Screenshot.png»."""
    m = re.fullmatch(r"\{?[0-9A-Fa-f]{8}(-?[0-9A-Fa-f]{4}){3}-?[0-9A-Fa-f]{12}\}?(\.\w{3,4})", name)
    return f"Screenshot{f' {i + 1}' if i else ''}{m.group(2).lower()}" if m else name


def _aufnehmen(g, name, inhalt, fortschritt=None, analyse=None, herkunft=None):
    """Datei ins Gespräch legen und erkennen. Dieselbe Datei nochmals: die schon gelesene nehmen."""
    md5 = hashlib.md5(inhalt).hexdigest()
    alt = next((d for d in g["dateien"] if d["md5"] == md5 and d["name"] == name), None)
    if alt:
        g["dateien"].remove(alt)
        g["dateien"].append(alt)
        return alt
    if name.lower().endswith((".eml", ".msg")):
        try:
            m = im_outlook_thread(mail_quelle.datei_lesen, name, inhalt)
        except Exception as f:  # noqa: BLE001
            d = {"name": name, "art": "Mail", "umfang": "", "fehler": f"Die Mail lässt sich nicht lesen ({f})."}
        else:
            m.bereich = "dateien"
            r_mail.bekannt([m])
            mail_anhaenge.lesen(m, r_mail.anhaenge_holen)
            d = {"name": name, "art": "Mail", "umfang": f"von {mail_logik.absender_name(m.absender)}", "fehler": None, "mail_id": m.id}
    else:
        d = dict(analyse or anhang.erkennen(name, inhalt, fortschritt, behalten=True))
    d.update(id=uuid.uuid4().hex[:12], inhalt=inhalt, md5=md5, herkunft=herkunft)
    g["dateien"].append(d)
    del g["dateien"][:-24]
    return d


def _lesen(g, auftrag, roh):
    """[(Name, Bytes)] -> Dateien im Gespräch. ZIP-Dateien werden ausgepackt."""
    teile = [t for name, inhalt in roh for t in anhang.auspacken(name, inhalt)]
    neu = []
    for i, (name, inhalt) in enumerate(teile):
        auftrag.melden(i / len(teile), f"Ich lese {name}" + (f" ({i + 1} von {len(teile)})" if len(teile) > 1 else ""))
        neu.append(_aufnehmen(g, name, inhalt, lambda x, i=i: auftrag.melden((i + x) / len(teile))))
    return neu


def _dateien(g, ids):
    erg = [d for i in ids for d in g["dateien"] if d["id"] == i]
    if len(erg) < len(ids):
        raise ChatFehler("Die Datei von vorhin ist nicht mehr da, weil das Tool neu gestartet wurde. Zieh sie bitte nochmals hinein.")
    return erg


def _verweise(g, auftrag, liste):
    """Anhänge aus Mails ins Gespräch holen: [{"mail_id", "nr"}]."""
    erg = []
    for v in liste or []:
        herkunft = {"mail_id": v["mail_id"], "nr": int(v["nr"])}
        da = next((d for d in g["dateien"] if d["herkunft"] == herkunft), None)
        if da is None:
            auftrag.melden(0.1, "Ich hole den Anhang aus der Mail")
            a = r_mail.anhang_datei(v["mail_id"], v["nr"])
            da = _aufnehmen(g, a["name"], a["inhalt"], analyse={k: w for k, w in a.items() if k != "inhalt"}, herkunft=herkunft)
        erg.append(da)
    return erg


def _kurz(d):
    return {k: d.get(k) for k in ("id", "name", "art", "umfang", "fehler")}


def _unterlage(d):
    if d.get("unterlage") is None:
        d["unterlage"] = wissen.Unterlage(d["name"], d["inhalt"])
    return d["unterlage"]


def _endung(d):
    return d["name"].lower().rsplit(".", 1)[-1]


# -----------------------------------------------------------------------------
#  Schnittstellen
# -----------------------------------------------------------------------------
@router.post("/dateien")
async def dateien_lesen(gespraech: str = Form(""), dateien: list[UploadFile] = File(...)):
    """Hineingezogene Dateien erkennen und sagen, was damit geht."""
    roh = [(_lesbarer_name(f.filename or "datei", i), await f.read()) for i, f in enumerate(dateien)]
    if sum(len(b) for _, b in roh) > MAX_HOCHLADEN:
        fehler("Das ist zusammen mehr als 200 MB. Bitte weniger Dateien auf einmal.")
    g = _gespraech(gespraech)

    def lauf(auftrag):
        vorher = [d["art"] for d in g["dateien"]]
        neu = _lesen(g, auftrag, roh)
        offen = g["offen"] if g["offen"] and g["offen"].get("braucht") == "datei" else None
        return {"gespraech": g["id"], "dateien": [_kurz(d) for d in neu], "satz": verstehen.satz(neu), "wahl": [{"key": k, "name": n} for k, n in verstehen.wahl(neu, vorher)],
                "erwartet": bool(offen and any(not d.get("fehler") for d in neu))}
    return {**auftrag_starten(lauf).json(), "gespraech": g["id"]}


@router.post("/senden")
def senden(d: dict = Body(...)):
    """d: {gespraech, text, dateien: [Kennungen], verweise: [{mail_id, nr}], tabelle: {html, text}, aktion: {werkzeug, dateien, verweise, werte}}"""
    g, text = _gespraech(d.get("gespraech")), (d.get("text") or "").strip()
    if not (text or d.get("dateien") or d.get("verweise") or d.get("tabelle") or d.get("aktion")):
        fehler("Schreib etwas oder gib mir eine Datei.")

    def lauf(auftrag):
        vorher, vorfrage = g["zuletzt"], g["frage"]
        try:
            n = _antwort(g, auftrag, text, d)
        except ChatFehler as f:
            n = nachricht(str(f), "Da fehlt etwas.")
        except ki.KiNichtVerfuegbar as f:
            if f.art == "abbruch":
                n = nachricht("Abgebrochen.")
            else:
                n = nachricht(str(f) + ("" if "ohne KI" in str(f).replace("Ohne", "ohne") else " Dateien umwandeln, vergleichen und Listen gehen auch ohne KI."), "Dafür brauche ich die KI.", ki_fehlt=f.art,
                              knoepfe=[{"name": "Nochmals versuchen", "haupt": True, "nochmals": True}])
        except (kern.LeseFehler, wissen.WissenFehler) as f:
            n = nachricht(str(f)[:1].upper() + str(f)[1:], "Das konnte ich nicht lesen.")
        except HTTPException as f:
            n = nachricht(str(f.detail), "Das hat nicht geklappt.")
        if g["zuletzt"] is not vorher:                                 # eine Datei verarbeitet
            g["frage"] = ""
        elif text and not (d.get("dateien") or d.get("aktion") or n.get("rueckfrage")) and not re.search(verstehen.NOCHMAL, text.lower()):
            g["frage"] = text                                          # normale Frage: «nochmals» meint jetzt sie
        else:
            g["frage"] = vorfrage
        g["verlauf"] = (g["verlauf"] + [{"du": text or "(Datei)", "ich": re.sub(r"\s+", " ", f"{n['kopf']} {n['text']}")[:700]}])[-4:]
        return {**n, "gespraech": g["id"]}
    return {**auftrag_starten(lauf).json(), "gespraech": g["id"]}


@router.get("/ergebnis/{eid}")
def ergebnis(eid: str):
    try:
        return ERGEBNISSE.get(eid)
    except HTTPException:
        fehler("Dieses Ergebnis ist nicht mehr da, weil das Tool neu gestartet wurde.", 404)


@router.post("/neu")
def neues_gespraech():
    return {"gespraech": _gespraech(None)["id"]}


@router.get("/postfaecher")
def postfaecher():
    gewaehlt = json.loads(lernen.wert("chat_postfaecher") or "[]")
    try:
        alle = [p["name"] for p in outlook("postfach_info")] if mail_quelle.outlook_vorhanden() else []
    except Exception:  # noqa: BLE001
        alle = []
    return {"alle": alle, "gewaehlt": gewaehlt, "outlook": mail_quelle.outlook_vorhanden()}


@router.post("/postfaecher")
def postfaecher_setzen(liste: list = Body(...)):
    lernen.wert_setzen("chat_postfaecher", json.dumps(liste, ensure_ascii=False))
    return {"ok": True}


# -----------------------------------------------------------------------------
#  Was ist gemeint?
# -----------------------------------------------------------------------------
HILFE = ("**Dateien:** Zieh eine Preisliste, ein Datenblatt, eine Excel, ein PDF oder einen Screenshot hierher und sag, was daraus werden soll: Excel, CSV fürs ImportTool, Vergleich, "
         "Artikel für Navision, Folien oder PDF. Zu jeder Datei kannst du auch Fragen stellen.\n\n"
         "**Mails:** «Mach aus der Preisliste von Anna ein Excel», «Antworte Lumina, dass die Teillieferung passt», «Welche Mails habe ich übersehen?»\n\n"
         "**Aufgaben und Termine:** «Was ist heute dringend?», «Notiere: Muster an Meier senden bis Freitag für Ben», «Termine morgen»\n\n"
         "**Nachschlagen:** «Wer ist für Bachmann zuständig?», «Welche Zahlungsfrist hat Lumina?», «Was kostet LU-6060?»\n\n"
         "**Schreiben:** «Schreib einen kurzen Text zur LED-Lichterkette», «Übersetze das auf Französisch»\n\n"
         "**Merken:** «Merk dir, Lumina gibt 2 % Skonto», «Was weisst du über Lumina?»\n\n"
         "**Aussehen:** «Mach es dunkel», «Schrift grösser», «Design Papier»")
ABBRECHEN = re.compile(r"\W*(abbrechen|abbruch|stopp?|vergiss es|lass( es)?( sein)?|doch nicht|egal|nein,? danke|nein)\W*", re.I)
ANTWORTEN = re.compile(r"^(bitte\s+)?(kannst du (bitte )?)?(antworte\w*|beantworte\w*|antwort\s+(auf|an|für|entwerfen|schreiben)|entwirf|entwurf\b|schreib\w*\s+(\S+\s+){0,4}?(antwort|rückmeldung)|"
                       r"schreib\w*\s+(?!mir\b)[A-ZÄÖÜ]\S*,?\s+(dass|ob|wegen)|(schreib|sag|melde)\w*\s+(?!mir\b)(dem |der |herrn? |frau )?[A-ZÄÖÜ]\S*,?\s+dass)\b", re.I)
FREI = re.compile(r"^(bitte\s+)?(kannst du (mir )?(bitte )?|ich brauche |hilf mir,? )?(schreib\w*|formulier\w*|(ü|ue)bersetz\w*|verbesser\w*|korrigier\w*|kürz\w*|umformulier\w*|"
                  r"mach\w*\s+(mir\s+)?(einen|eine|ein paar|\d+)\s+(kurzen\s+|kurze\s+)?(text|titel|vorschl\w+|ideen|entwurf|mail)|gib mir (ein paar |einige |\d+ )?(ideen|vorschl\w+|titel|texte?)|"
                  r"ideen für|einen (kurzen )?text|(einen )?titel für)\b", re.I)
ERKLAEREN = re.compile(r"^(bitte\s+)?(erklär\w*|was (heisst|bedeutet|ist der unterschied)|wie (berechne|rechne|schreibt|sagt|funktionier)\w*)\b", re.I)
AUFGABEN = re.compile(r"\bwas (steht|liegt|muss|soll|habe|hab|gibt)\b.{0,30}\b(an|vor|tun|machen|erledigen|erledigt)\b|\b(to-?dos?|pendenzen)\b", re.I)
HIER = re.compile(r"\b(darin|drin|dar?aus|davon|hier|diese[rsmn]?|dem (dokument|vertrag|protokoll|pdf|anhang|datenblatt)|der (datei|liste|rechnung|preisliste|offerte)|im (dokument|vertrag|protokoll|pdf|anhang|datenblatt|angebot))\b", re.I)
WERKZEUG_NAME = {"preisliste": "Preisliste umwandeln", "vergleich": "Preislisten vergleichen", "artikel": "Artikel eröffnen", "praesentation": "Präsentation erstellen", "pdf": "PDF erstellen",
                 "tabelle": "Tabelle in Excel"}


def _antwort(g, auftrag, text, d):
    if d.get("aktion"):
        return _aktion(g, auftrag, d["aktion"], text)
    if d.get("tabelle"):
        import mpt
        kopiert = d["tabelle"].get("text") or ""
        if (not text or verstehen.wunsch(text, []) == "mpt" or re.search(r"\bmpt\b", text.lower())) and mpt.ist_mpt(kopiert):
            return _mpt(g, auftrag, [], text, {"kopiert": kopiert, "html": d["tabelle"].get("html") or ""})
        t = _tabelle_aufnehmen(g, d["tabelle"])
        w = verstehen.wunsch(text, [t]) if text else "tabelle"
        return WERKZEUGE[w if w in ("praesentation", "pdf", "frage", "zusammenfassen") else "tabelle"](g, auftrag, [t], text, {})
    neu = _dateien(g, d.get("dateien") or []) + _verweise(g, auftrag, d.get("verweise"))
    offen = g["offen"]
    if neu:
        g["schub"] = [x["id"] for x in neu]                            # «diese Bilder», «daraus» meinen die zuletzt gegebenen Dateien
        gut = [x for x in neu if not x.get("fehler")]
        if not gut:
            return nachricht(verstehen.satz(neu), "Das konnte ich nicht lesen.")
        if offen and offen["braucht"] == "datei" and not (verstehen.wunsch(text, gut) not in (None, offen["werkzeug"])):
            g["offen"] = None
            return WERKZEUGE[offen["werkzeug"]](g, auftrag, _dateien(g, offen.get("dateien") or []) + gut, text, dict(offen.get("werte") or {}))
        g["offen"] = None
        w = verstehen.wunsch(text, gut)
        if text and (w is None or w == "frage") and (weiter := _wie_vorhin(g, text, gut)):
            return weiter(auftrag)
        if w is None and re.match(verstehen.NICHTS_SAGEND, text.lower()) and all(d["art"] == "Bild" and d.get("tabelle") and not d.get("mpt") for d in gut):
            w = "tabelle"                                              # Screenshot einer Tabelle: wie eine eingefügte Tabelle gleich als Excel
        if w is None and text and not re.match(verstehen.NICHTS_SAGEND, text.lower()):
            w = "frage"
        if w:
            return WERKZEUGE[w](g, auftrag, gut, text, {})
        return nachricht(verstehen.satz(neu) + " Was soll ich damit machen?", knoepfe=_wahl(g, gut), dateien=[_kurz(x) for x in neu])
    if offen:
        if ABBRECHEN.fullmatch(text):
            g["offen"] = None
            return nachricht("In Ordnung.")
        if (n := _offen_beantworten(g, auftrag, offen, text)) is not None:
            return n
    return _ohne_datei(g, auftrag, text)


DATEI_WERKZEUGE = ("preisliste", "vergleich", "artikel", "praesentation", "tabelle", "pdf", "mpt", "zusammenfassen", "bildtext", "zustaendigkeit")


def _wie_vorhin(g, text, dateien):
    """Neue Dateien mit einem Satz wie «jetzt sollte es besser sein»: dasselbe machen wie vorhin. Rückgabe: Funktion oder None."""
    if not (verstehen.beilaeufig(text) or re.search(verstehen.NOCHMAL, text.lower())):
        return None
    z = g["zuletzt"]
    bilder = all(d["art"] == "Bild" for d in dateien)
    if z and z["werkzeug"] in DATEI_WERKZEUGE and z["bilder"] == bilder:
        werte = {k: v for k, v in z["werte"].items() if k in ("csv", "eine", "nummer_art")}
        return lambda auftrag: WERKZEUGE[z["werkzeug"]](g, auftrag, dateien, z["text"], werte)
    if bilder and all(d.get("tabelle") and not d.get("mpt") for d in dateien):
        return lambda auftrag: WERKZEUGE["tabelle"](g, auftrag, dateien, "", {})
    return lambda auftrag: nachricht(verstehen.satz(dateien) + " Was soll ich damit machen?", knoepfe=_wahl(g, dateien), dateien=[_kurz(x) for x in dateien])


def _nochmals(g, auftrag, t):
    """«mach nochmal», «das stimmt nicht», «jetzt besser?» ohne neue Datei: bezieht sich auf den letzten Schritt. None: etwas anderes ist gemeint."""
    z, k = g["zuletzt"], t.lower()
    nochmal, eine = re.search(verstehen.NOCHMAL, k), re.search(verstehen.ALLES_EINE, k)
    if nochmal and g["frage"]:
        return _ohne_datei(g, auftrag, g["frage"])
    if nochmal and z is None:
        return nachricht("Sag mir, was ich machen soll, oder zieh die Datei hierher.", "Was soll ich nochmals machen?", rueckfrage=True)
    if z is None or z["werkzeug"] not in (*DATEI_WERKZEUGE, "frage"):
        return None
    ids = [d["id"] for d in g["dateien"]]
    neuer = [i for i in g["schub"] if i in ids and i not in z["dateien"]]                # Dateien, die seit dem letzten Schritt dazukamen
    dateien = [d for d in g["dateien"] if d["id"] in (neuer or z["dateien"]) and not d.get("fehler")]
    if not dateien:
        return None
    if nochmal or eine and z["werkzeug"] == "tabelle":
        if neuer and z["werkzeug"] == "frage" and all(d["art"] == "Bild" and d.get("tabelle") for d in dateien):
            return WERKZEUGE["tabelle"](g, auftrag, dateien, t, {})
        return WERKZEUGE[z["werkzeug"]](g, auftrag, dateien, z["text"], {**z["werte"], **({"eine": True} if eine else {})})
    if z["werkzeug"] == "frage" and not g["frage"] and re.match(r"und\b.{2,60}$", k) and verstehen.wunsch(t, dateien) in (None, "frage") and not verstehen.beilaeufig(t):
        return WERKZEUGE["frage"](g, auftrag, dateien, t, {})          # «und Skonto?» nach einer Frage zur Datei
    if z["werkzeug"] == "frage" or g["frage"] or not (verstehen.beilaeufig(t) or re.search(verstehen.UNZUFRIEDEN, k) and len(k.split()) <= 12):
        return None
    knoepfe = [knopf("Nochmals versuchen", z["werkzeug"], dateien, haupt=True, **{**z["werte"], "text": z["text"]})]
    if all(d["art"] == "Bild" for d in dateien):
        if len(dateien) > 1 and not z["werte"].get("eine"):
            knoepfe.append(knopf("Alles in eine Tabelle", "tabelle", dateien, eine=True))
        return nachricht("Schreib mir kurz, was falsch ist, zum Beispiel «alles in eine Tabelle» oder «nochmal». Ist die Schrift im Bild klein, vergrössere vorher die Ansicht (Strg und Mausrad) und mach den Screenshot neu. Ich lese ihn dann gleich wie vorhin.",
                         "Was soll anders sein?", rueckfrage=True, knoepfe=[*knoepfe, knopf("Nur den Text zeigen", "bildtext", dateien)])
    return nachricht("Schreib mir kurz, was falsch ist oder was fehlt, dann mache ich es neu.", "Was soll anders sein?", rueckfrage=True, knoepfe=knoepfe)


def _wahl(g, dateien):
    vorher = [x["art"] for x in g["dateien"] if x not in dateien]
    return [knopf(n, k, dateien, haupt=i == 0) for i, (k, n) in enumerate(verstehen.wahl(dateien, vorher))]


def _aktion(g, auftrag, a, text):
    """Ein Knopf wurde gedrückt."""
    werte, key = dict(a.get("werte") or {}), a["werkzeug"]
    g["offen"] = None
    dateien = _dateien(g, a.get("dateien") or []) + _verweise(g, auftrag, a.get("verweise"))
    if werte.pop("beispiel", False):
        ordner = r_start.ORDNER / "beispiele"
        dateien = _lesen(g, auftrag, [(n, (ordner / n).read_bytes()) for n in BEISPIELE.get(key, []) if (ordner / n).exists()])
    if key not in WERKZEUGE:
        raise ChatFehler("Das kenne ich noch nicht.")
    return WERKZEUGE[key](g, auftrag, dateien, werte.pop("text", "") or "", werte)


def _offen_beantworten(g, auftrag, offen, text):
    """Antwort auf eine Rückfrage. None: Es ist etwas anderes gemeint."""
    if offen["braucht"] == "angaben":
        alle = _navision_angaben(text)
        if alle:
            g["offen"] = None
            werte = dict(offen.get("werte") or {})
            return _artikel(g, auftrag, _dateien(g, offen["dateien"]), "", {**werte, "alle": {**(werte.get("alle") or {}), **alle}})
    if offen["braucht"] == "stichworte" and ("\n" in text or len(text) > 60 or text.count(",") > 1) and not re.search(verstehen.FRAGE, text.lower()):
        g["offen"] = None
        return _folien(g, auftrag, [], text, {"stichworte": True})
    if offen["braucht"] == "text" and text:
        g["offen"] = None
        return _frei(g, auftrag, [], text, {"auftrag": offen["werte"]["auftrag"]})
    if offen["braucht"] == "datei":
        treffer = _in_mails(text)                                 # «die von Anna»
        if len(treffer) == 1:
            g["offen"] = None
            datei = _verweise(g, auftrag, [_verweis(treffer[0])])
            return WERKZEUGE[offen["werkzeug"]](g, auftrag, _dateien(g, offen.get("dateien") or []) + datei, "", dict(offen.get("werte") or {}))
    g["offen"] = None
    return None


def _ohne_datei(g, auftrag, text):
    """Nur Text. Reihenfolge: eindeutige Aufträge, Werkzeuge, Nachschlagen in Tabellen, Mails, Dokumente mit der KI."""
    t = " ".join(text.split())
    if re.match(r"(hilfe|was kannst du|was kann ich|was kann man|wie funktioniert (das|der chat))\b", t, re.I):
        return nachricht(HILFE, "Das kann ich für dich tun")
    if werte := verstehen.aussehen(t):
        return _aussehen(werte)
    if re.match(r"(danke|merci|vielen dank|super|perfekt|toll|gut gemacht)\b[\s!.]*$", t, re.I):
        return nachricht("Gern geschehen.")
    if re.match(r"(hallo|hoi|hi|hey|guten (tag|morgen|abend)|grüezi|sali)\b[\s\w!.]{0,14}$", t, re.I):
        name = profil.name().split(" ")[0]
        return nachricht(f"Hallo{' ' + name if name else ''}. Schreib, was du brauchst, oder zieh eine Datei hierher.")
    if re.search(assistent.WERKZEUGE["aufgabe_neu"]["muster"], t.lower()) and not gedaechtnis.gespraech(t, pendenzen.aufgabe_verstehen):
        return _notieren(t)
    if e := gedaechtnis.gespraech(t, pendenzen.aufgabe_verstehen):
        return nachricht(e["text"], marke="aus dem Gedächtnis")
    # Mails aus der letzten Liste: «Fasse Nr. 2 zusammen», «Antwort auf Nr. 1»
    regeln = chat.verstehen_regeln(t)
    if regeln["nummer"] and re.search(r"\bnr\b|nummer|mail|#|ersten?|zweiten?|dritten?|letzten?", t.lower()) and (regeln["absicht"] in ("zusammenfassen", "entwurf") or re.search(r"öffne|zeig|lies", t.lower())):
        if g["mails"]:
            return _mail_aus_liste(g, auftrag, regeln, t)
        if not g["dateien"]:
            return nachricht("Frag zuerst nach Mails, zum Beispiel «Suche Mails zu Lumina» oder «Welche Mails habe ich übersehen?».", "Welche Mail meinst du?")
    if ANTWORTEN.match(t):
        return _antworten(g, auftrag, t)
    if n := _nochmals(g, auftrag, t):
        return n
    # Weiter mit dem letzten Text: «kürzer», «per Du», «auf Französisch»
    if g["text"] and re.match(r"^(bitte\s+)?(noch\s+)?((viel |etwas |ein bisschen )?(kürzer|länger|formeller|lockerer|freundlicher|einfacher|direkter)|nochmals|anders|per (du|sie)|(das )?(auf|ins?) (deutsch|englisch|franz\w+|italien\w+)|mach (es|das|ihn) .{0,40})\W*$", t, re.I):
        return _frei(g, auftrag, [], g["text"], {"auftrag": f"Überarbeite den Text: {t}"})
    if FREI.match(t):
        return _frei(g, auftrag, _gemeinte(g, t), t, {})
    # Anhang einer Mail: «Mach aus der Preisliste von Anna ein Excel»
    werkzeug = _werkzeug_im_text(g, t)
    mails = [] if regeln["absicht"] in ("suche", "uebersehen", "antwort_erwartet") and re.search(r"\bmails?\b", t.lower()) else _in_mails(t, werkzeug)
    if mails and (werkzeug or re.search(verstehen.FRAGE, t.lower()) or re.search(verstehen.FASSEN, t.lower())):
        werkzeug = werkzeug or verstehen.wunsch(t, [mails[0][2]]) or "frage"
        zusammen = werkzeug in ("vergleich", "artikel", "pdf") and len({m.id for m, _, _ in mails}) == 1       # alle Anhänge derselben Mail
        if len(mails) > 1 and not zusammen:
            return _welcher_anhang(werkzeug, mails, t)
        return WERKZEUGE[werkzeug](g, auftrag, _verweise(g, auftrag, [_verweis(x) for x in (mails[:2] if werkzeug == "vergleich" else mails if zusammen else mails[:1])]), t, {})
    if n := _letztes_holen(g, auftrag, t):
        return n
    if werkzeug:
        dateien = _gemeinte(g, t, werkzeug)
        return WERKZEUGE[werkzeug](g, auftrag, dateien, t, {}) if dateien or werkzeug == "praesentation" else _braucht_datei(g, werkzeug, t)
    # Dateien im Gespräch: steht die Antwort in einer Tabelle?
    frage = re.search(verstehen.FRAGE, t.lower())
    if g["dateien"] and (direkt := _direkt_aus_dateien(g, t)):
        return direkt
    if g["dateien"] and (HIER.search(t) or re.search(verstehen.FASSEN, t.lower())):
        return WERKZEUGE["zusammenfassen" if re.search(verstehen.FASSEN, t.lower()) else "frage"](g, auftrag, _gemeinte(g, t), t, {})
    key = assistent.erkennen(t)
    if key == "kalender":
        return nachricht(assistent.kalender_antwort(t, lambda von, tage, person: outlook("termine", von, tage, person), pendenzen.pms()))
    if key == "trends":
        import trends
        return nachricht(trends.kurzfassung(), knoepfe=[{"name": "Trends ansehen", "seite": {"pfad": "/trends"}}])
    von = re.search(r"\bvon\s+([A-ZÄÖÜ][\wäöü]+)", t)               # «Aufgaben von Petra»: Auftraggeberin, kein PM
    if (key == "aufgaben" or AUFGABEN.search(t)) and regeln["absicht"] not in ("antwort_erwartet", "uebersehen"):
        return _aufgaben(t, von.group(1) if von and not any(von.group(1).lower() in p["name"].lower() for p in pendenzen.pms()) else None)
    if regeln["absicht"] in ("antwort_erwartet", "uebersehen", "suche"):
        return _mails(g, auftrag, t, regeln)
    if ERKLAEREN.match(t):
        return _nachschlagen(g, auftrag, t, sonst_frei=True)
    if frage or len(t.split()) <= 6 or chat.WISSEN.search(t):
        return _nachschlagen(g, auftrag, t)
    return _frei(g, auftrag, _gemeinte(g, t) if HIER.search(t) else [], t, {})


def _werkzeug_im_text(g, t):
    """Werkzeug, das ohne neue Datei gemeint ist, oder None."""
    letzte = [d for d in g["dateien"] if not d.get("fehler") and not d.get("aus_bild")][-4:]
    if assistent.erkennen(t) in ("trends", "kalender") or AUFGABEN.search(t) and not re.search(r"eröffn|vergleich|umwandel", t.lower()):
        return None
    w = verstehen.wunsch(t, letzte, frisch=False)
    if w in ("frage", "zusammenfassen") or w == "wissen" and not letzte:
        w = None
    if w == "tabelle" and not letzte and not re.search(r"(mach|erstell|wandel|brauch|umwandeln)", t.lower()):
        w = None
    if w is None or w in ("mpt", "zustaendigkeit") and not letzte:
        k = assistent.erkennen(t)
        w = k if k in ("praesentation", "vergleich", "preisliste", "artikel") else None
    # Auskunft oder Mail-Suche, kein Auftrag: «Was steht in der Preisliste?», «Suche Mails zu …»
    if w and (re.search(assistent.AUSKUNFT, t.lower()) and not re.match(r"was (ist|wird|sind) .{0,30}(teurer|günstiger|neu)", t.lower()) or re.search(r"\bmails?\b", t.lower()) and not re.search(r"\bmach|eröffne|umwandel|vergleich", t.lower())):
        return None
    return w


def _gemeinte(g, t, werkzeug=None):
    """Welche Dateien aus dem Gespräch gemeint sind: genannt, sonst die zuletzt verwendeten, die zum Werkzeug passen."""
    da = [d for d in g["dateien"] if not d.get("fehler") and not d.get("aus_bild")]
    genannt = [d for d in da if Path(d["name"]).stem.lower() in t.lower() or any(re.search(m, t.lower()) and d["art"] == a for a, m in verstehen.ART_WORT if a not in ("Preisliste",))]
    if not genannt and re.search(r"\b(screenshot|bild|foto)\w*", t.lower()):
        genannt = [d for d in da if d["art"] == "Bild"]
    passt = [d for d in genannt or da if werkzeug is None or werkzeug == "pdf" or d["art"] == "Bild" and (d.get("tabelle") or werkzeug == "tabelle") and werkzeug in verstehen.TABELLE_AUS_BILD or d["art"] in verstehen.PASST_ZU.get(werkzeug, (d["art"],)) or werkzeug == "praesentation" and _endung(d) in ("xlsx", "xlsm", "csv")]
    if not passt and werkzeug == "praesentation" and HIER.search(t):      # «Mach Folien daraus»: auch aus einem Vertrag oder Protokoll
        passt = [d for d in da if d["art"] not in ("Bild", "Mail")]
    if werkzeug in ("vergleich", "artikel"):
        return passt[-6:]
    if werkzeug == "pdf" and re.search(r"\balles?\b|zusammen|beide|einzig", t.lower()):
        return passt[-12:]
    bilder = [d for d in passt if d["art"] == "Bild"]
    if werkzeug != "pdf" and bilder and passt[-1]["art"] == "Bild":      # die zuletzt gegebenen Bilder gehören zusammen
        if anzahl := verstehen.anzahl_bilder(t):
            return bilder[-anzahl:]
        if re.search(r"\balle\w*\s+(\w+\s+)?(bilder|screenshots|fotos)", t.lower()):
            return bilder[-12:]
        return [d for d in bilder if d["id"] in g["schub"]] or bilder[-1:]
    return passt[-1:]


def _letztes_holen(g, auftrag, t):
    """Weiter mit dem Ergebnis rechts: «als PDF», «gib mir das CSV», «eröffne die neuen Artikel»."""
    e, k = g["letztes"], t.lower()
    if not e or re.search(assistent.AUSKUNFT, k):
        return None
    if e["art"] == "vergleich" and e.get("neu_zeilen") and re.search(r"(eröffn|anleg|erfass)", k) and re.search(r"neu", k):
        return _artikel(g, auftrag, _dateien(g, [e["neu_id"]]), "", {"nur": e["neu_zeilen"]})
    if re.search(r"\bcsv\b|import-?tool", k) and (x := next((x for x in e["downloads"] if x["name"].endswith(".csv")), None)):
        return nachricht(f"«{x['name']}» liegt jetzt in deinen Downloads.", aktion={"art": "laden", "download": x})
    if re.search(verstehen.PDF_ZIEL, k) and len(k.split()) <= 8 and not (re.search(r"\b(alles?|zusammen\w*|beide\w*)\b", k) and len(g["dateien"]) > 1):
        return _als_pdf(g, auftrag, e)
    if re.search(r"^(gib|lade?|speicher|schick|ich (brauche|will|möchte)|herunterladen|download)\b", k) and e["downloads"]:
        x = next((x for x in e["downloads"] if x["name"].rsplit(".", 1)[-1][:3] in k or {"xlsx": "excel", "pptx": "powerpoint", "pdf": "pdf", "csv": "csv"}.get(x["name"].rsplit(".", 1)[-1], "-") in k), None)
        if x is None and re.search(r"datei|herunter|download|runter", k):
            x = e["downloads"][0]
        if x:
            return nachricht(f"«{x['name']}» liegt jetzt in deinen Downloads.", aktion={"art": "laden", "download": x})
    return None


def _braucht_datei(g, werkzeug, text=""):
    """Nachfragen: Welche Datei? Passende Anhänge aus Mails gleich anbieten."""
    satz = {"preisliste": "Gern. Zieh die Preisliste hierher, als PDF, Excel oder CSV.", "vergleich": "Gern. Zieh die alte und die neue Preisliste hierher, am besten beide zusammen.",
            "artikel": "Gern. Zieh die Preisliste oder die Datenblätter der neuen Artikel hierher.", "praesentation": "Gern. Zieh die Excel mit den Zahlen hierher. Oder schreib mir Stichworte, jede Zeile ein Punkt.",
            "tabelle": "Gern. Kopier die Tabelle in der Mail und füge sie hier mit Strg + V ein, oder zieh die Datei hierher. Ein Screenshot geht auch.", "pdf": "Gern. Zieh die Dateien hierher, die ins PDF sollen: Word, Excel, PowerPoint, Bilder oder PDF."}
    g["offen"] = {"werkzeug": werkzeug, "braucht": "stichworte" if werkzeug == "praesentation" else "datei"}
    knoepfe = [_anhang_knopf(x, werkzeug) for x in _kandidaten(werkzeug)]
    text = satz.get(werkzeug, "Zieh die Datei hierher.") + (" Oder nimm eine aus deinen Mails:" if knoepfe else "")
    if werkzeug in BEISPIELE:
        knoepfe.append({**knopf("Mit einem Beispiel ausprobieren", werkzeug, beispiel=True), "leise": True})
    return nachricht(text, knoepfe=knoepfe, wartet_auf="datei")


# -----------------------------------------------------------------------------
#  Anhänge aus Mails finden
# -----------------------------------------------------------------------------
class _Mail:
    """Mail, von der nur Absender, Betreff und Datum gespeichert sind (Text und Anhänge holt r_mail.mail_holen)."""

    def __init__(self, z):
        self.id, self.betreff, self.absender, self.datum = z["id"], z["betreff"] or "", z["absender"] or "", dt.datetime.fromisoformat(z["datum"])
        self.quelle, self.store_id, self.gelesen = "outlook", z.get("store_id") or "", True


def _bekannte_mails():
    """Geladene Mails und die zu deinen offenen Aufgaben, neueste zuerst."""
    erg = list(r_mail.geladene())
    da = {m.id for m in erg}
    if mail_quelle.outlook_vorhanden():
        ids = dict.fromkeys(a["mail_id"] for a in pendenzen.offene_aufgaben() if a.get("mail_id") and a["mail_id"] not in da)
        erg += [_Mail(z) for i in ids if (z := pendenzen.mail(i))]
    return sorted(erg, key=lambda m: m.datum, reverse=True)


def _mails_mit_anhang():
    """[(Mail, Anhänge)] geladene und gespeicherte Mails, neueste zuerst."""
    gemerkt, erg, da = {z["id"]: z for z in pendenzen.mails_mit_anhang()}, [], set()
    for m in r_mail.geladene():
        liste = mail_anhaenge.fuer_anzeige(m.id, (gemerkt.get(m.id) or {}).get("anhaenge"))
        da.add(m.id)
        if liste:
            erg.append((m, liste))
    for m in list(r_mail.Z["weitere"].values()):                          # aus einer Suche oder als Datei hineingezogen
        if m.id not in da and (liste := mail_anhaenge.fuer_anzeige(m.id)):
            da.add(m.id)
            erg.append((m, liste))
    if mail_quelle.outlook_vorhanden():
        erg += [(_Mail(z), mail_anhaenge.fuer_anzeige(z["id"], z["anhaenge"])) for z in gemerkt.values() if z["id"] not in da and z["anhaenge"]]
    return sorted(erg, key=lambda x: x[0].datum, reverse=True)


def _in_mails(text, werkzeug=None):
    """Anhänge, die der Satz meint: [(Mail, Nummer, Anhang)]."""
    if not verstehen._worte(text):
        return []
    paare = _mails_mit_anhang()
    liste = {m.id: a for m, a in paare}
    return verstehen.anhaenge_suchen(text, [m for m, _ in paare], lambda m: liste[m.id], verstehen.PASST_ZU.get(werkzeug, ()))


def _verweis(x):
    return {"mail_id": x[0].id, "nr": x[1]}


def _kandidaten(werkzeug, hoechstens=4, ausser=()):
    arten = verstehen.PASST_ZU.get(werkzeug)
    return [(m, nr, a) for m, liste in _mails_mit_anhang() for nr, a in enumerate(liste) if not a.get("fehler") and (arten is None or a["art"] in arten) and a["name"] not in ausser][:hoechstens]


def _anhang_knopf(x, werkzeug, dateien=(), text=""):
    m, nr, a = x
    k = knopf(a["name"], werkzeug, dateien, **({"text": text} if text else {}))
    k["aktion"]["verweise"] = [_verweis(x)]
    return {**k, "unter": f"{mail_logik.absender_name(m.absender)}, {m.datum:%d.%m.}", "datei": a["name"]}


def _welcher_anhang(werkzeug, treffer, text):
    return nachricht("Welche Datei meinst du?", knoepfe=[_anhang_knopf(x, werkzeug, text=text) for x in treffer[:5]])


def _aus_mail(d):
    """«aus der Mail von Anna» für den Untertitel."""
    h = d.get("herkunft")
    if not h:
        return ""
    z = pendenzen.mail(h["mail_id"])
    return f"aus der Mail von {mail_logik.absender_name(z['absender'])}" if z else "aus einer Mail"


# -----------------------------------------------------------------------------
#  Preisliste -> Excel und CSV
# -----------------------------------------------------------------------------
SPALTEN_LISTE = ("Pos", "Artikelnummer", "Herstellernummer", "E-Nr", "Bezeichnung", "EAN", "Hersteller", "Menge", "Einheit", "Rabatt", "Einkaufspreis", "UVP")


def _liste_von(d, auftrag=None):
    """Preisliste gelesen ablegen (einmal pro Datei). Rückgabe: Angaben wie auf der Seite «Preisliste umwandeln»."""
    if d.get("liste"):
        try:
            DATEIEN.get(d["liste"]["id"])
            return d["liste"]
        except HTTPException:
            pass
    d["liste"] = r_werkzeuge.liste_ablegen(d["name"], d["inhalt"], (lambda i, n: auftrag.melden(0.9 * i / max(1, n), f"Ich lese Seite {i + 1} von {n}")) if auftrag else None)
    return d["liste"]


def artikel_tabelle(df):
    """Artikel für die Anzeige: Spalten mit Inhalt, Preise als Text, was fehlt oder unsicher ist, gelb."""
    import vergleich
    teil = df.head(MAX_ZEILEN)
    zellen = {c: [kern._zelle(v) if v is not None and v == v else "" for v in df[c]] for c in SPALTEN_LISTE if c in df}
    anteil = {c: sum(1 for x in w if x) / max(1, len(w)) for c, w in zellen.items()}
    spalten = [c for c in zellen if anteil[c] > 0]
    hinweise = [str(h or "") for h in teil["Hinweis"]] if "Hinweis" in teil else [""] * len(teil)
    zeilen, gelb = [], []
    for i in range(len(teil)):
        reihe = []
        for j, c in enumerate(spalten):
            x, v = zellen[c][i], teil[c].iloc[i]
            if x and c in kern.PREISSPALTEN:
                x = vergleich._preis_text(float(v))
            elif x and c in kern.PROZENTSPALTEN:
                x = f"{float(v) * 100:.4g} %" if abs(float(v)) <= 1 else f"{float(v):.4g} %"
            elif x and c in kern.ZAHLSPALTEN:
                x = f"{float(v):g}"
            h = hinweise[i]
            if not x and anteil[c] > 0.5 and c in ("Artikelnummer", "EAN", "Bezeichnung", "Einkaufspreis"):
                x = "fehlt"
                gelb.append([i, j])
            elif h and (c == "EAN" and "EAN ungültig" in h or c in h or c == "Artikelnummer" and "doppelt" in h):
                gelb.append([i, j])
            reihe.append(x)
        zeilen.append(reihe + [hinweise[i]] if any(hinweise) else reihe)
    arten = ["preis" if c in kern.PREISSPALTEN else "zahl" if c in (*kern.ZAHLSPALTEN, *kern.PROZENTSPALTEN) else "text" for c in spalten]
    namen = [{"Einkaufspreis": "Einkauf netto"}.get(c, c) for c in spalten]
    if any(hinweise):
        namen, arten = namen + ["Hinweis"], arten + ["hinweis"]
    return {"spalten": [{"name": n, "art": a} for n, a in zip(namen, arten)], "zeilen": zeilen, "gelb": gelb, "gesamt": len(df)}


def _hinweise_satz(df):
    """«Gelb sind 3 Zeilen: 2-mal EAN ungültig, 1-mal Einkaufspreis fehlt.»"""
    if "Hinweis" not in df:
        return ""
    zeilen = [h for h in df["Hinweis"] if h]
    if not zeilen:
        return ""
    zaehler = {}
    for h in zeilen:
        for teil in h.split("; "):
            t = re.split(r"[«\d]", teil)[0].strip(" :,")
            t = "Preis nicht pro Stück" if t.startswith("Preis gilt für") else "Preis und Betrag passen nicht zusammen" if t.startswith("Preis/Rabatt") else t
            zaehler[t] = zaehler.get(t, 0) + 1
    teile = sorted(zaehler.items(), key=lambda x: -x[1])
    if len(teile) == 1:
        return f"Schau {'eine Zeile' if len(zeilen) == 1 else f'{_wort(len(zeilen))} Zeilen'} kurz an, sie {'ist' if len(zeilen) == 1 else 'sind'} gelb: {teile[0][0]}."
    return f"Schau {_wort(len(zeilen))} Zeilen kurz an, sie sind gelb: {_und([f'{n}-mal {t}' for t, n in teile[:4]])}."


def _preisliste(g, auftrag, dateien, text, werte):
    listen = [d for d in dateien if d["art"] in verstehen.LISTEN] or [d for d in dateien if _endung(d) in ("pdf", "xlsx", "xlsm", "csv")]
    if not listen:
        return _braucht_datei(g, "preisliste")
    teile, leer = [], []
    for d in listen[:8]:
        auftrag.zwischen = {"datei": {"name": d["name"], "art": d["art"]}}
        info = _liste_von(d, auftrag)
        auftrag.melden(0.92, "Ich erstelle die Excel")
        f = r_werkzeuge.liste_fertig(info, werte.get("nummer_art"))
        (teile if f else leer).append((d, info, f))
    if not teile:
        d, info, _ = leer[0]
        n = nachricht("Vielleicht ist es eine andere Art Dokument. Du kannst nachsehen, was ich gelesen habe, und die Spalten selbst wählen." if not info["leer"]
                      else "Das PDF ist eingescannt und ich konnte den Text nicht lesen. Frag den Lieferanten nach dem Original-PDF oder einer Excel." if not info["hat_text"]
                      else "Im Text stehen vielleicht trotzdem Artikel. Auf der Seite «Preisliste umwandeln» kann die KI sie herauslesen.", "Darin habe ich keine Artikel gefunden.")
        n["knoepfe"] = [{"name": "Genauer ansehen", "seite": {"art": "preisliste", "liste": info}}, knopf("Eine Frage dazu stellen", "frage", [d])]
        return n
    ergebnisse = []
    # Was verlangt ist, steht vorne; ist es offen («lies die ein»), entscheidet die Einstellung «Aus Preislisten machst du meistens»
    csv_zuerst = werte.get("csv") or re.search(r"\bcsv\b|import-?tool|preise? (ein(lesen|pflegen)|anpassen)", text.lower()) or \
        text and not re.search(r"excel|xlsx", text.lower()) and profil.aktuell()["einstellungen"]["arbeit"].get("liste") == "importtool"
    for d, info, f in teile:
        if csv_zuerst:
            f["downloads"].sort(key=lambda x: not x["name"].endswith(".csv"))
        gueltig = next((w for w in d.get("wichtig") or [] if re.match(r"(gültig|preise? (gelten )?ab)", w, re.I)), "")
        unter = _und([_mal(len(f["artikel"]), "Artikel", "Artikel")]) + f", Preise in {f['auswahl']['waehrung'] or 'CHF'}" + (f", {gueltig[0].lower() + gueltig[1:]}" if gueltig and len(gueltig) < 60 else "")
        ergebnisse.append({"titel": f["downloads"][0]["name"] if f["downloads"][0]["name"].endswith("xlsx") else next(x["name"] for x in f["downloads"] if x["name"].endswith("xlsx")),
                           "unter": unter, **artikel_tabelle(f["artikel"]), "downloads": [*f["downloads"], {"art": "pdf_bauen", "titel": "Als PDF", "name": f"{Path(d['name']).stem} bereinigt.pdf",
                           "pfad": f"/tabelle/{info['id']}/pdf", "daten": f["auswahl"]}], "seite": {"art": "preisliste", "liste": info}, "datei_id": d["id"], "auswahl": f["auswahl"], "liste_id": info["id"]})
    d, info, f = teile[0]
    n_art, it, saetze = len(f["artikel"]), f["importtool"], []
    if info.get("hinweis"):
        saetze.append(info["hinweis"])
    elif info.get("preiszeilen") and _endung(d) == "pdf" and info["preiszeilen"] == n_art:
        saetze.append(f"Im PDF stehen auch {_wort(n_art) if n_art <= 12 else n_art} Preise, es fehlt also keiner.")
    if (info.get("seiten") or 1) > 1 and not info.get("hinweis"):
        saetze.append(f"Gelesen habe ich alle {_wort(info['seiten'])} Seiten.")
    tab = ergebnisse[0]
    ohne_ean = sum(1 for i, j in tab["gelb"] if tab["spalten"][j]["name"] == "EAN" and tab["zeilen"][i][j] == "fehlt")
    if ohne_ean:
        saetze.append(f"Bei {_wort(ohne_ean) if ohne_ean > 1 else 'einem'} Artikel{'n' if ohne_ean > 1 else ''} fehlt die EAN, {'die sind' if ohne_ean > 1 else 'der ist'} gelb.")
    if (h := _hinweise_satz(f["artikel"])):
        saetze.append(h)
    if it["anzahl"] and it["ausgelassen_anzahl"]:
        saetze.append(f"In die CSV fürs ImportTool {'kommt' if it['anzahl'] == 1 else 'kommen'} {it['anzahl']} davon, beim Rest fehlt Nummer oder Einkaufspreis.")
    elif not it["anzahl"]:
        saetze.append("Für die CSV fürs ImportTool fehlen Artikelnummer oder Einkaufspreis. Unter «Genauer ansehen» kannst du die Spalten wählen.")
    knoepfe = []
    andere = [x for x in g["dateien"] if x["art"] in verstehen.LISTEN and x is not d and x not in listen]
    if len(teile) == 1:
        gleich = [x for x in _kandidaten("vergleich", 6, ausser=[d["name"]]) if d.get("herkunft") and x[0].id == d["herkunft"]["mail_id"]]
        if andere:
            knoepfe.append(knopf(f"Mit {andere[-1]['name']} vergleichen", "vergleich", [andere[-1], d]))
        elif gleich:
            knoepfe.append({**_anhang_knopf(gleich[0], "vergleich", [d]), "name": f"Mit {gleich[0][2]['name']} vergleichen", "unter": "", "datei": None})
        else:
            knoepfe.append(knopf("Mit einer anderen vergleichen", "vergleich", [d]))
        knoepfe.append(knopf("Artikel eröffnen", "artikel", [d]))
        if it["anzahl"] and not it["zwei_nummern"] and it["beispiel"]:
            anders = "Lieferant" if it["nummer_art"] == "Hersteller" else "Hersteller"
            saetze.append(f"«{it['beispiel']}» habe ich als Nummer vom {it['nummer_art']}{'en' if it['nummer_art'] == 'Lieferant' else ''} genommen.")
            knoepfe.append({**knopf(f"Es ist die Nummer vom {anders}{'en' if anders == 'Lieferant' else ''}", "preisliste", [d], nummer_art=anders), "leise": True})
        kopf = f"{'Fertig' if f['downloads'][0]['name'].endswith('csv') else 'Deine Excel ist fertig'}: {_mal(n_art, 'Artikel', 'Artikel')}."
        e = zeigen(g, "tabelle", tab["titel"], tab["unter"], "preisliste", **{k: v for k, v in tab.items() if k not in ("titel", "unter")})
    else:
        kopf = f"{_wort(len(teile)).capitalize()} Listen umgewandelt: {_mal(sum(len(x[2]['artikel']) for x in teile), 'Artikel', 'Artikel')}."
        saetze = [f"{x[0]['name']}: {len(x[2]['artikel'])} Artikel." for x in teile] + saetze[:0]
        if len(teile) == 2:
            knoepfe.append(knopf("Die beiden vergleichen", "vergleich", [x[0] for x in teile]))
        e = zeigen(g, "mehrere", "Preislisten", _mal(len(teile), "Liste", "Listen"), "preisliste", teile=ergebnisse)
    if leer:
        saetze.append(f"Keine Artikel gefunden in {_und([x[0]['name'] for x in leer])}.")
    return nachricht(" ".join(saetze), kopf, marke="ohne KI", knoepfe=knoepfe, ergebnis=e)


# -----------------------------------------------------------------------------
#  Preislisten vergleichen
# -----------------------------------------------------------------------------
def _vergleich(g, auftrag, dateien, text, werte):
    import vergleich
    listen = [d for d in dateien if d["art"] in verstehen.LISTEN] or [d for d in dateien if _endung(d) in ("pdf", "xlsx", "xlsm", "csv")]
    if len(listen) < 2:                                                 # die andere liegt vielleicht schon im Gespräch
        listen += [d for d in reversed(g["dateien"]) if d["art"] in verstehen.LISTEN and d not in listen][:2 - len(listen)]
    if len(listen) < 2:
        g["offen"] = {"werkzeug": "vergleich", "braucht": "datei", "dateien": [d["id"] for d in listen]}
        if not listen:
            return _braucht_datei(g, "vergleich")
        knoepfe = [_anhang_knopf(x, "vergleich", listen) for x in _kandidaten("vergleich", 4, ausser=[listen[0]["name"]])]
        return nachricht(f"«{listen[0]['name']}» habe ich. Zieh die andere Preisliste hierher" + (", oder nimm eine aus deinen Mails:" if knoepfe else "."), "Womit soll ich vergleichen?",
                         knoepfe=knoepfe, wartet_auf="datei")
    if werte.get("umgekehrt"):
        alt, neu, grund = listen[0], listen[1], "so, wie du es willst"
    else:
        alt, neu, grund = verstehen.alt_und_neu(*listen[:2])
    fertig = {}
    for i, (art, d) in enumerate((("alt", alt), ("neu", neu))):
        auftrag.zwischen = {"datei": {"name": d["name"], "art": d["art"]}}
        auftrag.melden(0.1 + 0.4 * i, f"Ich lese {d['name']}")
        info = _liste_von(d, None)
        fertig[art] = (d, info, r_werkzeuge.liste_fertig(info))
    fehlt = [d for d, _, f in fertig.values() if not f]
    if fehlt:
        return nachricht(f"In «{fehlt[0]['name']}» habe ich keine Artikel gefunden.", "Der Vergleich geht so nicht.", knoepfe=[{"name": "Genauer ansehen", "seite": {"art": "preisliste", "liste": fehlt[0]["liste"]}}])
    auftrag.melden(0.9, "Ich vergleiche jeden Artikel")
    auswahl = {art: {"id": info["id"], **f["auswahl"]} for art, (_, info, f) in fertig.items()}
    erg = vergleich.abgleichen(fertig["alt"][2]["artikel"], fertig["neu"][2]["artikel"])
    k, feld = erg["kennzahlen"], erg["kennzahlen"]["preisfeld"]
    umkehren = {**knopf("Umgekehrt vergleichen", "vergleich", [neu, alt], umgekehrt=True), "leise": True}
    seite = {"art": "vergleich", "infos": {art: info for art, (_, info, _) in fertig.items()}, "auswahl": auswahl}
    if not k["gefunden"]:
        return nachricht("Vielleicht ist es nicht derselbe Lieferant, oder die Spalte mit der Artikelnummer ist falsch erkannt.", "Kein Artikel kommt in beiden Listen vor.",
                         knoepfe=[{"name": "Spalten ansehen", "seite": seite}])
    p = erg["preise"]
    p = p[p["Preisfeld"] == feld].sort_values("Differenz %", ascending=False)
    zeilen = [{"nr": str(z["Artikelnummer"] or z["EAN"] or ""), "bez": str(z["Bezeichnung"] or ""), "alt": vergleich._preis_text(z["Alt"]), "neu": vergleich._preis_text(z["Neu"]), "prozent": round(100 * z["Differenz %"], 1),
               "art": "teurer" if z["Differenz"] > 0 else "guenstiger"} for _, z in p.head(MAX_ZEILEN).iterrows()]

    def andere(df, art):
        preis = [x if x is not None and x == x else None for x in (df[feld] if feld in df else [None] * len(df))]
        return [{"nr": kern._zelle(z.get("Artikelnummer")) or kern._zelle(z.get("EAN")), "bez": kern._zelle(z.get("Bezeichnung")), "alt": vergleich._preis_text(x) if x is not None and art == "weg" else "",
                 "neu": vergleich._preis_text(x) if x is not None and art == "neu" else "", "prozent": None, "art": art} for (_, z), x in zip(df.head(200).iterrows(), preis)]
    zeilen += andere(erg["neu"], "neu") + andere(erg["weggefallen"], "weg")
    ja, jn = verstehen._jahr(alt["name"]), verstehen._jahr(neu["name"])
    namen = [str(ja), str(jn)] if ja and jn and ja != jn else ["Alt", "Neu"]
    waehrung, name = fertig["neu"][2]["auswahl"]["waehrung"] or "CHF", f"Vergleich_{Path(neu['name']).stem}.xlsx"
    downloads = [{"art": "datei", "titel": "Excel herunterladen", "name": name, "token": download_merken(vergleich.excel_erstellen(erg, alt["name"], neu["name"], waehrung), name, XLSX)},
                 {"art": "pdf_bauen", "titel": "Als PDF", "name": f"Preisvergleich {Path(neu['name']).stem}.pdf", "pfad": "/vergleich/pdf", "daten": auswahl}]
    e = zeigen(g, "vergleich", "Preisvergleich", f"{alt['name']} und {neu['name']}, {feld} in {waehrung}", "vergleich", zeilen=zeilen, spalten=namen, downloads=downloads, seite=seite,
               zahlen={"alle": len(zeilen), "teurer": k["erhoehungen"], "guenstiger": k["senkungen"], "neu": k["neu"], "weg": k["weggefallen"]}, neu_id=neu["id"], neu_zeilen=[int(x) for x in erg["neu_zeilen"]], auswahl=auswahl)
    teile = [f"{_wort(k['erhoehungen'])} teurer" if k["erhoehungen"] else "", f"{_wort(k['senkungen'])} günstiger" if k["senkungen"] else ""]
    kopf = f"{_und(teile)[0].upper() + _und(teile)[1:]}." if any(teile) else "Kein Preis hat sich geändert."
    if any(teile):
        kopf = f"{_wort(k['aenderungen']).capitalize() if k['aenderungen'] <= 12 else k['aenderungen']} {'Preis hat' if k['aenderungen'] == 1 else 'Preise haben'} sich geändert: {_und(teile)}."
    saetze = [f"Verglichen habe ich {_mal(k['gefunden'], 'Artikel', 'Artikel')}."]
    if k["durchschnitt"] is not None and k["aenderungen"] > 1:
        saetze.append(f"Im Schnitt {k['durchschnitt'] * 100:+.1f} %.".replace("-", "−"))
    if k["groesste_erhoehung"]:
        x = k["groesste_erhoehung"]
        saetze.append(f"Am meisten steigt {x['Artikelnummer']} {str(x['Bezeichnung'] or '')[:46]}".rstrip() + f" ({x['Differenz %'] * 100:+.1f} %).")
    nw = _und([f"{_wort(k['neu'])} {'ist' if k['neu'] == 1 else 'sind'} neu" if k["neu"] else "", f"{_wort(k['weggefallen'])} {'fällt' if k['weggefallen'] == 1 else 'fallen'} weg" if k["weggefallen"] else ""])
    if nw:
        saetze.append(f"{nw[0].upper() + nw[1:]}.")
    saetze.append(f"Als alte Liste habe ich «{alt['name']}» genommen" + (f", {grund}." if grund and grund != "so, wie du es willst" else ". Stimmt das nicht, dreh es um." if not grund else "."))
    knoepfe = [knopf(f"{'Den neuen' if k['neu'] == 1 else 'Die ' + _wort(k['neu']) + ' neuen'} Artikel eröffnen", "artikel", [neu], nur=[int(x) for x in erg["neu_zeilen"]])] if k["neu"] else []
    return nachricht(" ".join(saetze), kopf, marke="ohne KI", knoepfe=[*knoepfe, umkehren], ergebnis=e)


# -----------------------------------------------------------------------------
#  Artikel eröffnen (Excel für das Erfassungsjournal in Navision)
# -----------------------------------------------------------------------------
def _navision_angaben(text):
    """«Vorlage 1432567, Kreditor A1234» -> {"vorlage", "kreditor"}. Ohne Worte: A1234 ist der Kreditor, die längere Zahl die Vorlage."""
    erg = {}
    if m := re.search(r"vorlage\w*(?:[- ]?artikel)?(?:nummer|[- ]?nr\.?)?\s*(?:ist|=|:)?\s*(\d{4,10})", text, re.I):
        erg["vorlage"] = m.group(1)
    if m := re.search(r"(?:kreditor|lieferant)\w*(?:[- ]?(?:nummer|nr\.?))?\s*(?:ist|=|:)?\s*([A-Z]?\s?\d{3,8})\b", text, re.I):
        erg["kreditor"] = m.group(1).replace(" ", "").upper()
    rest = [x for x in re.findall(r"\b[A-Z]?\d{3,10}\b", text, re.I) if x.upper() not in erg.values()]
    if len(erg) < 2 and rest and len(text.split()) <= 12:
        for x in sorted(rest, key=len, reverse=True):
            if x[0].isalpha():
                erg.setdefault("kreditor", x.upper())
            elif "vorlage" not in erg:
                erg["vorlage"] = x
            else:
                erg.setdefault("kreditor", x)
    return erg


def _artikel(g, auftrag, dateien, text, werte):
    import navision
    blaetter = [d for d in dateien if d["art"] == "Datenblatt" and _endung(d) == "pdf"]
    listen = [d for d in dateien if d["art"] in verstehen.LISTEN] or [d for d in dateien if d not in blaetter and _endung(d) in ("xlsx", "xlsm", "csv")]
    if not blaetter and not listen:
        return _braucht_datei(g, "artikel")
    alle = {k: v for k, v in (werte.get("alle") or {}).items() if v not in (None, "")}
    alle.update({k: v for k, v in _navision_angaben(text).items() if k not in alle} if text else {})
    einzeln = {}
    for k, v in (werte.get("felder") or {}).items():                    # aus dem Formular im Chat: Vorlage und Kreditor gelten für alle, der Rest für den einen Artikel
        if str(v or "").strip():
            (alle if k in ("vorlage", "kreditor") else einzeln)[k] = str(v).strip()
    werte = {k: v for k, v in werte.items() if k != "felder"}
    einzeln = {**(werte.get("einzeln") or {}), **einzeln}
    d = {"alle": alle, "nur": werte.get("nur"), "datenblaetter": [], "preisliste": None}
    liste = listen[-1] if listen else None
    if liste:
        auftrag.zwischen = {"datei": {"name": liste["name"], "art": liste["art"]}}
        info = _liste_von(liste, auftrag)
        f = r_werkzeuge.liste_fertig(info)
        if f:
            d["preisliste"] = {"id": info["id"], **f["auswahl"]}
        elif not blaetter:
            return nachricht(f"In «{liste['name']}» habe ich keine Artikel gefunden.", "So geht es nicht weiter.", knoepfe=[{"name": "Genauer ansehen", "seite": {"art": "preisliste", "liste": info}}])
    for b in blaetter[:80]:
        auftrag.melden(0.7, f"Ich lese {b['name']}")
        if not b.get("blatt_id"):
            b["blatt_id"] = r_werkzeuge.datenblatt_ablegen(b["name"], b["inhalt"])["id"]
        d["datenblaetter"].append(b["blatt_id"])
    if blaetter and liste and d["nur"] is None:                         # Datenblätter dabei: nur die Artikel mit Datenblatt, wenn sie in der Liste stehen
        d["ohne_datenblatt"] = bool(werte.get("ganze_liste"))
    auftrag.melden(0.9, "Ich fülle das Erfassungsjournal aus")
    zeilen, vorschlag, gruppen = r_navision._zeilen(d)
    if len(zeilen) == 1 and einzeln:
        d["aenderungen"] = {zeilen[0]["id"]: einzeln}
        zeilen, vorschlag, gruppen = r_navision._zeilen(d)
    navision.pruefen(zeilen)
    if not zeilen:
        return nachricht("In den Datenblättern und in der Liste habe ich keinen Artikel gefunden.", "Hier gibt es nichts zu eröffnen.")
    namen = navision.spaltennamen()
    fehlt_allen = [f for f in ("vorlage", "kreditor") if sum(1 for z in zeilen if namen[f] in z["fehlt"]) == len(zeilen)]
    bereit = sum(1 for z in zeilen if not z["fehlt"])
    # Anzeige: Pflichtfelder und was sonst einen Wert hat; «Nummer» und «Nummer 2» bleiben leer
    felder = [f for f in navision.FELDER if f in ("vorlage", "mpn", "bez1", "ean", "einheit", "kreditor", "ek") or any(z["werte"].get(f) for z in zeilen)]
    gelb = [[i, j] for i, z in enumerate(zeilen[:MAX_ZEILEN]) for j, f in enumerate(felder) if namen[f] in z["fehlt"]]
    markiert = {(i, j) for i, j in gelb}
    tab = {"spalten": [{"name": namen[f], "art": "preis" if f == "ek" else "zahl" if f == "menge" else "text"} for f in felder], "gesamt": len(zeilen), "gelb": gelb,
           "zeilen": [[("fehlt" if (i, j) in markiert and not z["werte"].get(f) else str(z["werte"].get(f) or "")) for j, f in enumerate(felder)] for i, z in enumerate(zeilen[:MAX_ZEILEN])]}
    lieferant, name = vorschlag["lieferant"], "Artikelerfassung_Navision.xlsx"
    if alle:
        r_navision._merken(alle, vorschlag, gruppen)
    downloads = [{"art": "datei", "titel": "Excel für Navision", "name": name, "token": download_merken(navision.excel(zeilen), name, XLSX)}]
    seite = {"art": "artikel", "liste": liste["liste"] if liste else None, "auswahl": d["preisliste"], "nur": d["nur"], "alle": alle,
             "blaetter": [{"id": b["blatt_id"], "name": b["name"], "size": len(b["inhalt"])} for b in blaetter if b.get("blatt_id")]}
    e = zeigen(g, "tabelle", name, f"{_mal(len(zeilen), 'Artikel', 'Artikel')}" + (f", {lieferant}" if lieferant else "") + ", Nummer und Nummer 2 vergibt Navision", "artikel", **tab, downloads=downloads, seite=seite, unvollstaendig=bereit < len(zeilen))
    saetze, knoepfe, braucht = [], [], None
    if vorschlag["ohne_datenblatt"] and blaetter and liste and d["nur"] is None and not werte.get("ganze_liste"):
        saetze.append(f"In der Liste stehen {_mal(vorschlag['ohne_datenblatt'], 'weiterer Artikel', 'weitere Artikel')} ohne Datenblatt, die habe ich weggelassen.")
        knoepfe.append(knopf("Ganze Liste eröffnen", "artikel", [*blaetter, liste], ganze_liste=True, alle=alle))
    # Was noch fehlt, gleich hier erfragen: die Nummern für alle, bei einem einzelnen Artikel auch den Rest
    felder_offen = list(fehlt_allen)
    if len(zeilen) == 1:
        felder_offen += [f for f in navision.FELDER if namen[f] in zeilen[0]["fehlt"] and f not in felder_offen]
    n = len(zeilen)
    if felder_offen:
        was = {"vorlage": "der Vorlage-Artikel", "kreditor": "die Kreditorennummer" + (f" von {lieferant}" if lieferant else ""), "ek": "der Einkaufspreis", "mpn": "die Hersteller-Artikelnummer", "bez1": "die Bezeichnung", "einheit": "die Einheit", "menge": "die Menge pro Pack"}
        saetze.insert(0, f"Es {'fehlen' if len(felder_offen) > 1 else 'fehlt'} noch {_und([was.get(f, namen[f]) for f in felder_offen])}." + (" Die Nummern merke ich mir fürs nächste Mal." if len(fehlt_allen) > 1 else " Ich merke sie mir fürs nächste Mal." if fehlt_allen == ["kreditor"] else ""))
        ids = [x["id"] for x in dateien]
        rest = {**{k: v for k, v in werte.items() if k not in ("alle", "einzeln")}, "alle": alle, "einzeln": einzeln}
        hilfe = {"vorlage": "Nummer eines aktiven, ähnlichen Artikels in Navision", "kreditor": "Lieferantennummer, zum Beispiel A1234", "ek": "in der Währung des Lieferanten", "einheit": "Stk oder Pack"}
        braucht = {"felder": [{"key": f, "name": namen[f], "hilfe": hilfe.get(f, ""), "wert": vorschlag.get(f) or alle.get(f) or einzeln.get(f) or ""} for f in felder_offen],
                   "knopf": "Excel fertig machen", "aktion": {"werkzeug": "artikel", "dateien": ids, "werte": rest}}
        g["offen"] = {"werkzeug": "artikel", "braucht": "angaben", "dateien": ids, "werte": rest}
        kopf = "Der Artikel ist fast bereit." if n == 1 else f"{_wort(n).capitalize() if n <= 12 else n} Artikel sind vorbereitet."
    elif bereit == n:
        kopf = {1: "Der Artikel ist", 2: "Beide Artikel sind"}.get(n, f"Alle {_wort(n)} Artikel sind") + " bereit für Navision."
        if vorschlag["gemerkt"] and not alle:
            saetze.append(f"Vorlage-Artikel {zeilen[0]['werte']['vorlage']} und Kreditor {zeilen[0]['werte']['kreditor']} habe ich vom letzten Mal genommen.")
        saetze.append("Importieren kannst du die Datei in Navision unter Artikel erfassen, Excel-Import.")
    else:
        kopf = f"{bereit} von {n} Artikeln sind bereit für Navision." if bereit else f"{_wort(n).capitalize() if n <= 12 else n} Artikel sind fast bereit."
    if namen["mpn"] in zeilen[0]["fehlt"] and n > 1 and all(namen["mpn"] in z["fehlt"] for z in zeilen):
        saetze.append("Die Liste enthält nur die Nummer vom Lieferanten, Navision braucht aber die vom Hersteller.")
        knoepfe.append(knopf("Es ist die Nummer vom Hersteller", "artikel", dateien, **{**{k: v for k, v in werte.items() if k != "alle"}, "alle": {**alle, "nummer_art": "Hersteller"}}))
        fehlt_allen = [*fehlt_allen, "mpn"]
    luecken = {}
    for z in zeilen:
        for f in z["fehlt"]:
            if f not in [namen[x] for x in (*fehlt_allen, *felder_offen)]:
                luecken[f] = luecken.get(f, 0) + 1
    if luecken:
        saetze.append(f"Gelb ist, was in der Vorlage fehlt: {_und([f'{n}-mal {f}' for f, n in sorted(luecken.items(), key=lambda x: -x[1])[:4]]).rstrip('.')}. Ausfüllen kannst du es unter «Genauer ansehen».")
    hinweise = list(dict.fromkeys(h for z in zeilen for h in z["hinweise"]))
    if hinweise and not felder_offen:
        saetze.append(f"Hinweis: {hinweise[0]}." + (f" Dazu {_mal(len(hinweise) - 1, 'weiterer Hinweis', 'weitere Hinweise')} unter «Genauer ansehen»." if len(hinweise) > 1 else ""))
    return nachricht(" ".join(saetze), kopf, marke="ohne KI", knoepfe=knoepfe, ergebnis=e, braucht=braucht)


# -----------------------------------------------------------------------------
#  Präsentation
# -----------------------------------------------------------------------------
def _folien(g, auftrag, dateien, text, werte):
    d = next((x for x in dateien if x["art"] == "Jahresgespräch"), None) or next((x for x in dateien if _endung(x) in ("xlsx", "xlsm", "csv")), None) or (dateien[0] if dateien else None)
    vorlage = profil.aktuell()["einstellungen"]["ausgabe"]["vorlage"]
    vorlage = vorlage if vorlage in r_folien.vorlagen() else ""
    hinweise, marke = [], "ohne KI"
    if d is None:
        stichworte = text if werte.get("stichworte") or "\n" in text else ""
        if not stichworte:
            if re.search(r"jahresgespräch|jahresgespraech", text, re.I):
                return _jahresgespraech_anfangen(g, text)
            return _braucht_datei(g, "praesentation")
        plan = r_folien._plan("", None, stichworte, "")
    else:
        auftrag.zwischen = {"datei": {"name": d["name"], "art": d["art"]}}
        auftrag.melden(0.2, "Ich lese die Zahlen")
        if d["art"] == "Jahresgespräch":
            return _jahresgespraech(g, auftrag, d)
        if _endung(d) in ("xlsx", "xlsm", "csv"):
            plan = r_folien._plan(d["name"], d["inhalt"], "", "")
        else:
            tabellen = sorted((v.t for v in _unterlage(d).verzeichnisse), key=lambda t: -len(t["zeilen"]) * len(t["spalten"]))
            if tabellen and any(re.search(r"\d", z) for r in tabellen[0]["zeilen"][:5] for z in r) and len(tabellen[0]["zeilen"]) >= 2:
                t = tabellen[0]
                plan = r_folien._plan("", None, "\n".join("\t".join(" ".join(str(x).split()) for x in z) for z in [t["spalten"], *t["zeilen"]]), "")
            else:                                                      # Dokument ohne Tabelle: Die KI macht Stichworte daraus
                auftrag.melden(0.3, _ki_text("Ich mache aus dem Dokument Stichworte"))
                stichworte, _ = ki.text_anfrage("chat_frei", "Du bereitest eine kurze Präsentation vor. Antworte auf Deutsch (ss statt ß), nur mit den Stichworten. Erfinde nichts.",
                                                "Mach aus dem Dokument 4 bis 6 Folien. Pro Folie eine Zeile Titel, darunter 2 bis 4 kurze Stichworte, jede Zeile mit «- » am Anfang. Zwischen den Folien eine leere Zeile.\n\n"
                                                f"Dokument «{d['name']}»:\n{_unterlage(d).text(6000)}", griff=auftrag)
                plan, marke = r_folien._plan("", None, stichworte.replace("ß", "ss"), ""), "Stichworte von der KI, bitte prüfen"
    auftrag.melden(0.6, "Ich zeichne die Folien")
    r = r_folien.bauen({"id": plan["id"], "plan": plan["plan"], "vorlage": vorlage})
    return _folien_nachricht(g, r, plan, vorlage, hinweise + (plan.get("hinweise") or []), marke)


def _folien_nachricht(g, r, plan, vorlage, hinweise, marke):
    n, p = len(r["folien"]), r.get("pruefung") or {}
    stamm = Path(r["name"]).stem
    downloads = [{"art": "folien", "form": "pptx", "titel": "PowerPoint herunterladen", "name": r["name"], "token": r["token"]}, {"art": "folien", "form": "pdf", "titel": "Als PDF", "name": f"{stamm}.pdf", "token": r["token"]}]
    seite = {"art": "praesentation", "plan": {**plan, "plan": r.get("plan") or plan.get("plan"), "vorlage": vorlage}}
    e = zeigen(g, "folien", r["name"], f"{_mal(n, 'Folie', 'Folien')}" + (f", Vorlage {Path(vorlage).stem}" if vorlage else ""), "praesentation", token=r["token"], folien=[{"titel": f["titel"]} for f in r["folien"]], downloads=downloads, seite=seite)
    saetze = []
    if p.get("zahlen"):
        saetze.append(f"Ich habe {_wort(len(p['falsch']))} Abweichungen gefunden, bitte prüfen." if p.get("falsch") else f"Alle {p['zahlen']} Zahlen habe ich nachgeprüft, sie stimmen mit deiner Datei überein.")
    saetze += [f"{h.rstrip('.')}." for h in list(dict.fromkeys(hinweise + (r.get("hinweise") or [])))[:3]]
    return nachricht(" ".join(saetze), f"Deine Präsentation ist fertig: {_mal(n, 'Folie', 'Folien')}.", marke=marke, ergebnis=e)


def _jahresgespraech_anfangen(g, text):
    """Noch keine Datei: Das Jahresgespräch hat ein eigenes Formular, dort lassen sich die Zahlen direkt eintragen."""
    m = re.search(r"\b(?:für|mit|von|bei)\s+(?:de[rmn]\s+)?(?:firma\s+)?([A-ZÄÖÜ0-9][\w&.\-]*(?:\s+(?:[A-ZÄÖÜ][\w&.\-]*|&))*)", text)
    lieferant = m.group(1).strip(" .") if m else ""
    g["offen"] = {"werkzeug": "praesentation", "braucht": "datei"}
    return nachricht("Trag die Zahlen im Formular ein, die Folien entstehen daneben. Angefangenes bleibt gespeichert. Hast du die Eingabe-Excel schon ausgefüllt, zieh sie einfach hierher.",
                     f"Jahresgespräch{' mit ' + lieferant if lieferant else ''}", wartet_auf="datei",
                     knoepfe=[{"name": "Formular öffnen", "haupt": True, "seite": {"pfad": "/praesentation?art=jahresgespraech" + (f"&lieferant={quote(lieferant)}" if lieferant else "")}}])


def _jahresgespraech(g, auftrag, d):
    muster = r_folien.MUSTER
    plan = r_folien._plan(d["name"], d["inhalt"], "", "")
    if not muster.exists():
        return nachricht("Dafür brauche ich einmal eure Muster-Präsentation. Auf der Seite «Präsentation» kannst du sie hinterlegen, danach geht es hier im Chat.", "Das ist die Eingabe-Excel fürs Jahresgespräch.",
                         knoepfe=[{"name": "Muster hinterlegen", "haupt": True, "seite": {"art": "praesentation", "plan": plan}}])
    auftrag.melden(0.4, "Ich baue das Jahresgespräch im Firmen-Design")
    pptx, _, hinweise, _ = assistent.praesentation(d["name"], d["inhalt"], None, muster.read_bytes(), profil.stil())
    r = {**r_folien._ablegen(pptx, Path(d["name"]).stem + ".pptx"), "folien": [{"titel": t} for t in r_folien.folien_titel(pptx)], "hinweise": hinweise}
    return _folien_nachricht(g, r, plan, "", [], "ohne KI")


# -----------------------------------------------------------------------------
#  Tabelle -> Excel, Dateien -> PDF
# -----------------------------------------------------------------------------
def _tabelle_aufnehmen(g, t):
    """Eingefügte Tabelle (Strg + V) wie eine Datei ins Gespräch legen."""
    import tabelle_einfuegen
    gelesen = tabelle_einfuegen.lesen(t.get("html") or "", t.get("text") or "")["tabellen"]
    if not gelesen:
        raise ChatFehler("Darin habe ich keine Tabelle erkannt. Markier in der Mail die ganze Tabelle samt Überschriften, dann Strg + C und hier Strg + V.")
    fertig = []
    for x in gelesen:
        spalten = x["zeilen"][0] if x["kopf"] else [f"Spalte {i + 1}" for i in range(len(x["zeilen"][0]))]
        fertig.append({"titel": x["titel"], "spalten": [s or f"Spalte {i + 1}" for i, s in enumerate(spalten)], "zeilen": x["zeilen"][1:] if x["kopf"] else x["zeilen"]})
    d = _aufnehmen(g, "Tabelle aus Mail.xlsx", tabelle_einfuegen.excel(fertig))
    d.update(tabellen=fertig, eingefuegt=True)
    if d["art"] not in ("Tabelle", *verstehen.LISTEN):
        d["art"] = "Tabelle"
    return d


def _bilder_als_excel(g, auftrag, dateien, einzeln=False):
    """Screenshots, in denen eine Tabelle steht, als Excel: Preisliste, Artikel und Folien nehmen sie dann wie jede Excel.
    Mehrere Ausschnitte werden zusammengesetzt; einzeln=True (Vergleich): jedes Bild ist eine eigene Liste."""
    import tabelle_einfuegen
    bilder = [d for d in dateien if d["art"] == "Bild" and d.get("tabelle")]
    if not bilder:
        return dateien
    auftrag.melden(0.1, "Ich lese die Tabelle im Bild")
    erg = [d for d in dateien if d not in bilder]
    for gruppe in ([[d] for d in bilder] if einzeln else [bilder]):
        tabellen, _ = _tabellen_im_bild(gruppe)
        x = _aufnehmen(g, f"{Path(gruppe[0]['name']).stem}.xlsx", tabelle_einfuegen.excel(tabellen))
        x["aus_bild"] = True                                           # nur Zwischenschritt: «daraus» meint weiterhin die Bilder
        gruppe[0]["unsicher"] = sum(len(t["gelb"]) for t in tabellen)
        for d in gruppe[1:]:
            d["unsicher"] = 0
        erg.append(x)
    return erg


def _tabellen_im_bild(bilder, melden=None, eine=False):
    """(Tabellen mit «gelb», Text) aus Screenshots; mehrere Ausschnitte derselben Liste werden eine Tabelle."""
    import bild_tabelle
    import mpt
    try:
        r = bild_tabelle.lesen([d["inhalt"] for d in bilder], fortschritt=melden, eine=eine)
    except bild_tabelle.KeinBild as f:
        raise ChatFehler(str(f)) from f
    except mpt.KeineTexterkennung as f:
        raise ChatFehler(f"Die Texterkennung geht auf diesem Laptop nicht ({f}). Wenn es geht, kopier die Tabelle selbst (Strg + C) und füge sie hier mit Strg + V ein.") from f
    return r["tabellen"], r["text"]


def _tabellen_von(d):
    return d.get("tabellen") or [{"titel": v.t["titel"], "spalten": v.t["spalten"], "zeilen": v.t["zeilen"]} for v in _unterlage(d).verzeichnisse]


def _tabelle_json(t):
    import tabelle_einfuegen
    n, arten = len(t["spalten"]), []
    for j in range(n):
        werte = [str(z[j]) for z in t["zeilen"][:200] if j < len(z) and str(z[j]).strip()]
        arten.append("zahl" if werte and not tabelle_einfuegen.NUMMER_KOPF.search(str(t["spalten"][j])) and all(tabelle_einfuegen.zahl(w) is not None for w in werte) else "text")
    return {"spalten": [{"name": str(s), "art": a} for s, a in zip(t["spalten"], arten)], "zeilen": [[str(x) for x in z] for z in t["zeilen"][:MAX_ZEILEN]], "gelb": [[i, j] for i, j in t.get("gelb") or [] if i < MAX_ZEILEN], "gesamt": len(t["zeilen"])}


def _tabelle(g, auftrag, dateien, text, werte):
    import tabelle_einfuegen
    if not dateien:
        return _braucht_datei(g, "tabelle")
    d = dateien[0]
    if d["art"] in verstehen.LISTEN and not d.get("eingefuegt"):
        return _preisliste(g, auftrag, dateien, text, {})
    auftrag.zwischen = {"datei": {"name": d["name"], "art": d["art"]}}
    bilder = [x for x in dateien if x["art"] == "Bild"]
    auftrag.melden(0.3, "Ich lese die Tabelle im Bild" if bilder else "Ich suche die Tabellen")
    im_bild, bildtext = _tabellen_im_bild(bilder, lambda i, n: auftrag.melden(0.2 + 0.6 * i / n, f"Ich lese Bild {i + 1} von {n}" if n > 1 else "Ich lese die Tabelle im Bild"),
                                           bool(werte.get("eine") or re.search(verstehen.ALLES_EINE, text.lower()))) if bilder else ([], "")
    tabellen = im_bild + [t for x in dateien if x not in bilder for t in _tabellen_von(x)]
    if not tabellen and bilder:
        if bildtext.strip():
            e = zeigen(g, "text", f"Text aus {d['name']}", "aus dem Bild gelesen", "text", text=bildtext, bearbeiten=True, downloads=[])
            return nachricht("Ich finde darin keine Spalten. Den gelesenen Text siehst du rechts. Für eine Tabelle nimm einen Ausschnitt, auf dem nur sie zu sehen ist, am besten mit den Überschriften.",
                             "Das ist keine Tabelle, die ich erkenne.", ergebnis=e, marke="ohne KI")
        return nachricht("Vergrössere die Ansicht (Strg und Mausrad) und mach den Screenshot nochmals, dann wird die Schrift deutlicher.", "In diesem Bild kann ich keine Schrift lesen.", knoepfe=[knopf("Als PDF", "pdf", bilder)])
    if not tabellen:
        return nachricht("Falls es ein Bild oder ein Scan ist, hilft das Original vom Absender.", f"In «{d['name']}» habe ich keine Tabelle gefunden.", knoepfe=[knopf("Eine Frage dazu stellen", "frage", [d])] + ([] if d["name"].lower().endswith(".pdf") else [knopf("Als PDF", "pdf", [d])]))
    ausschnitt = d in bilder and re.match(r"(\{|screenshot|zwischenablage|image|bild|unbenannt|bildschirm)", d["name"], re.I)
    stamm = "Tabelle aus Mail" if d.get("eingefuegt") else "Tabelle aus Screenshot" if ausschnitt else Path(d["name"]).stem
    name = f"{stamm}.xlsx" if d.get("eingefuegt") or ausschnitt else f"{stamm} Tabelle.xlsx"
    pruefung = [h for t in tabellen[:3] for h in tabelle_einfuegen.pruefen(t["spalten"], t["zeilen"])]
    downloads = [{"art": "datei", "titel": "Excel herunterladen", "name": name, "token": download_merken(tabelle_einfuegen.excel(tabellen), name, XLSX)},
                 {"art": "pdf_bauen", "titel": "Als PDF", "name": f"{stamm}.pdf", "pfad": "/einfuegen/pdf", "daten": {"dateiname": stamm, "tabellen": tabellen}}]
    gross = [{**_tabelle_json(t), "titel": t["titel"] or f"Tabelle {i + 1}"} for i, t in enumerate(tabellen[:12])]
    masse = f"{_mal(gross[0]['gesamt'], 'Zeile', 'Zeilen')} und {_mal(len(gross[0]['spalten']), 'Spalte', 'Spalten')}"
    if len(gross) == 1:
        e = zeigen(g, "tabelle", name, masse, "tabelle", **{k: gross[0][k] for k in ("spalten", "zeilen", "gelb", "gesamt")}, downloads=downloads)
    else:
        e = zeigen(g, "mehrere", name, _mal(len(tabellen), "Tabelle", "Tabellen"), "tabelle", teile=[{**t, "unter": "", "downloads": []} for t in gross], downloads=downloads)
    text = f"{masse}." if len(tabellen) == 1 else f"{_wort(len(tabellen)).capitalize()} Tabellen, jede auf einem eigenen Blatt."
    knoepfe_eine = []
    if len(im_bild) > 1 and len(bilder) > 1:
        text += " Die Spalten der Bilder passen nicht zusammen, darum sind es einzelne Blätter."
        knoepfe_eine = [knopf("Alles in eine Tabelle", "tabelle", bilder, eine=True)]
    if len(bilder) > 1 and len(im_bild) == 1:
        k = im_bild[0].get("doppelt") or 0
        text += f" Die {_wort(len(bilder))} Bilder habe ich zu einer Tabelle zusammengesetzt" + (f" und {_mal(k, 'doppelte Zeile', 'doppelte Zeilen')} am Übergang weggelassen." if k else ".")
    if im_bild:
        gelb = sum(len(t["gelb"]) for t in im_bild)
        pruefung = [h for h in pruefung if "leere Zelle" not in h] if gelb else pruefung
        zellen = sum(len(t["zeilen"]) * len(t["spalten"]) for t in im_bild)
        if gelb > 15 and gelb > 0.12 * zellen:                         # ehrlich sagen, dass es so nicht zu brauchen ist
            text += f" Vieles war schlecht lesbar ({gelb} von {zellen} Zellen sind gelb). Besser wird es, wenn du die Ansicht vorher vergrösserst (Strg und Mausrad) und den Screenshot neu machst. Füg ihn einfach hier ein, ich mache dann dasselbe nochmals."
            gelb = 0
            pruefung = []
        text += (f" {'Eine Zelle ist' if gelb == 1 else f'{_wort(gelb).capitalize()} Zellen sind'} gelb, dort war die Schrift nicht sicher lesbar." if gelb else "") + " Vergleich die Zahlen kurz mit dem Bild, bevor du sie weitergibst."
    if pruefung:
        text += f" Bitte prüfen: {_und(pruefung[:3])}."
    knoepfe = [knopf("Folien daraus machen", "praesentation", [d])] if any(s["art"] == "zahl" for s in gross[0]["spalten"]) else []
    knoepfe = knoepfe_eine + knoepfe
    if d in bilder:
        if any(re.search(r"ean|gtin|art.*(nr|nummer)", s["name"], re.I) for s in gross[0]["spalten"]) and any(s["art"] == "zahl" for s in gross[0]["spalten"]):
            knoepfe.insert(0, knopf("CSV fürs ImportTool", "preisliste", [d], csv=True))
        if len(bilder) == 1:
            knoepfe.append({**knopf("Das sind MPT-Einträge", "mpt", [d]), "leise": True})
    if d.get("preisliste"):
        knoepfe.insert(0, knopf("CSV fürs ImportTool", "preisliste", [d], csv=True))
    return nachricht(text, "Deine Excel ist fertig.", marke="aus dem Bild gelesen" if im_bild else "ohne KI", knoepfe=knoepfe, ergebnis=e)


def _pdf_zeigen(g, r, text="", kopf="", **mehr):
    e = zeigen(g, "pdf", r["name"], _mal(r["seiten"], "Seite", "Seiten"), "pdf", token=r["token"], seiten=r["seiten"], masse=r["masse"], downloads=[{"art": "pdf", "titel": "PDF herunterladen", "name": r["name"], "token": r["token"]}])
    hinweise = [f"{h.rstrip('.')}." for h in (r.get("hinweise") or [])[:3]]
    return nachricht(" ".join([text, *hinweise]).strip(), kopf or f"Dein PDF ist fertig: {_mal(r['seiten'], 'Seite', 'Seiten')}.", ergebnis=e, marke="ohne KI", **mehr)


def _pdf(g, auftrag, dateien, text, werte):
    import pdf_bauen
    if not dateien:
        return _als_pdf(g, auftrag, g["letztes"]) if g["letztes"] else _braucht_datei(g, "pdf")
    teile = []
    for i, d in enumerate(dateien):
        auftrag.zwischen = {"datei": {"name": d["name"], "art": d["art"]}}
        auftrag.melden(0.7 * i / len(dateien), f"Ich lege {d['name']} hinein" if len(dateien) > 1 else f"Ich wandle {d['name']} um")
        teile.append(pdf_bauen.einlesen(d["name"], d["inhalt"]))
    genannt = re.search(r"[«\"„](.+?)[»\"“]", text or "")
    name = genannt.group(1) if genannt else Path(dateien[0]["name"]).stem if len(dateien) == 1 else f"Zusammengefügt {dt.date.today():%Y-%m-%d}"
    r = r_pdf.pdf_ablegen(pdf_bauen.bauen("", "", teile, profil.stil()), name)
    return _pdf_zeigen(g, r, f"In dieser Reihenfolge: {_und([d['name'] for d in dateien])}." if 1 < len(dateien) <= 6 else "",
                       knoepfe=[{**knopf("Umgekehrte Reihenfolge", "pdf", list(reversed(dateien)), text=text or ""), "leise": True}] if len(dateien) == 2 else [])


def _als_pdf(g, auftrag, e):
    """Das Ergebnis rechts als PDF."""
    if e["art"] == "folien":
        x = next(x for x in e["downloads"] if x.get("form") == "pdf")
        return nachricht(f"«{x['name']}» liegt jetzt in deinen Downloads.", aktion={"art": "laden", "download": x})
    from web import r_tabelle
    x = next((x for x in e["downloads"] if x["art"] == "pdf_bauen"), None)
    if x is None and e["art"] == "text":
        return _pdf_zeigen(g, r_pdf.text({"text": e["text"], "titel": "" if e.get("bearbeiten") else e["titel"]}))
    if x is None and e["art"] == "tabelle":
        stamm = re.sub(r"\.(xlsx|csv|pdf)$", "", e["titel"])
        return _pdf_zeigen(g, r_tabelle.pdf({"dateiname": stamm, "tabellen": [{"titel": "", "spalten": [s["name"] for s in e["spalten"]], "zeilen": e["zeilen"]}]}))
    if x is None:
        raise ChatFehler("Daraus kann ich kein PDF machen. Zieh die Datei hierher, die ein PDF werden soll.")
    bauen = {"/vergleich/pdf": r_werkzeuge.vergleich_pdf, "/einfuegen/pdf": r_tabelle.pdf}.get(x["pfad"])
    auftrag.melden(0.5, "Ich erstelle das PDF")
    r = bauen(x["daten"]) if bauen else r_werkzeuge.liste_pdf(e["liste_id"], x["daten"])
    return _pdf_zeigen(g, r)


# -----------------------------------------------------------------------------
#  Fragen zu Dateien, zusammenfassen, aufnehmen
# -----------------------------------------------------------------------------
def _ki_text(satz):
    """Was gerade passiert; schläft die KI noch, steht das auch da."""
    stand = ki.lage()["stand"]
    return satz if stand in ("wach", "arbeitet") else "Die KI wacht auf, das dauert beim ersten Mal bis zu einer Minute. Deine Frage ist angekommen"


def _antwort_zeigen(g, frage, erg, titel="", herkunft=""):
    """Antwort aus wissen.antworten -> Nachricht mit Tabelle oder Fundstellen rechts."""
    a = r_wissen.antwort_json(frage, erg)
    marke = {"tabelle": "ohne KI, direkt aus der Tabelle", "stelle": "ohne KI", "ki": ""}.get(a["art"], "")
    e = None
    if a["tabelle"]:
        t = a["tabelle"]
        e = zeigen(g, "tabelle", titel or a["quellen"][0]["quelle"], herkunft or f"{_mal(t['gesamt'], 'Zeile passt', 'Zeilen passen')} zu deiner Frage", "wissen", spalten=[{"name": s, "art": "text"} for s in t["spalten"]], zeilen=t["zeilen"][:MAX_ZEILEN],
                   gelb=[], gesamt=t["gesamt"], treffer=t["treffer"], pfad=a["quellen"][0].get("pfad"))
    elif a["quellen"]:
        e = zeigen(g, "stellen", titel or "Daher weiss ich das", herkunft or _mal(len(a["quellen"]), "Stelle", "Stellen"), "wissen", stellen=[*a["quellen"], *a["weitere"][:3]], gemeint=len(a["quellen"]))
    text = a["antwort"]
    if a["zweifel"]:
        text += f"\n\nBitte prüfen: {_und(a['zweifel'][:4])} {'steht' if len(a['zweifel']) == 1 else 'stehen'} so nicht in der Quelle."
    if a["hinweis"]:
        text += f"\n\n:gray[{a['hinweis']}]"
    return nachricht(text, marke=marke, ergebnis=e, info=r_start.ki_info_kurz(a["ki"]))


def _stellen_senden(auftrag, frage):
    """Während die KI liest und schreibt: Stellen und Text bisher."""
    weiter = r_wissen.mitlesen(auftrag, frage)

    def f(text, treffer):
        if not text:
            auftrag.melden(0.4, _ki_text("Ich habe passende Stellen gefunden und lese sie"))
        weiter(text, treffer)
    return f


def _direkt_aus_dateien(g, frage):
    """Steht die Antwort in einer Tabelle der Dateien im Gespräch? (ohne KI)"""
    import nachschlagen
    for d in reversed([d for d in g["dateien"] if not d.get("fehler") and not d.get("aus_bild") and d["art"] != "Mail" and (d["art"] != "Bild" or d.get("tabelle"))]):
        try:
            u = _unterlage(d)
        except wissen.WissenFehler:
            continue
        if nachschlagen.antwort(frage, u.verzeichnisse, True):
            return _antwort_zeigen(g, frage, wissen.antworten(frage, unterlage=u), d["name"], _aus_mail(d))
    return None


def _frage(g, auftrag, dateien, text, werte):
    """Frage zu einer oder mehreren Dateien."""
    lesbar = [d for d in dateien if d["art"] not in ("Bild", "Mail") or d["art"] == "Bild" and d.get("text")]
    if not lesbar:
        if dateien and dateien[0]["art"] == "Mail":
            return _mail_datei(g, auftrag, dateien[0], text)
        if grund := next((d["lesefehler"] for d in dateien if d.get("lesefehler")), None):
            raise ChatFehler(f"Die Texterkennung geht auf diesem Laptop nicht ({grund}).")
        raise ChatFehler("In diesem Bild finde ich keinen Text. Fotos ohne Schrift kann ich nicht beschreiben, Tabellen und Text in Screenshots lese ich.")
    if not text:
        return nachricht(f"Was möchtest du zu «{lesbar[0]['name']}» wissen?")
    auftrag.melden(0.1, "Ich suche die passenden Stellen")
    unterlagen = [_unterlage(d) for d in lesbar[:8]]
    if len(unterlagen) == 1:
        erg = wissen.antworten(text, beim_text=_stellen_senden(auftrag, text), griff=auftrag, unterlage=unterlagen[0])
        n = _antwort_zeigen(g, text, erg, lesbar[0]["name"], _aus_mail(lesbar[0]))
        fremd = not any(w in t["text"].lower() for w in wissen._woerter(text) for t in erg["treffer"])      # kein Wort der Frage kommt in der Datei vor
        if (not erg["gefunden"] or erg["zweifel"] or erg["treffer"] and fremd) and wissen.kennzahlen()["dokumente"]:
            n["knoepfe"] = [knopf("In allen Dokumenten suchen", "nachschlagen", text=text)]
        return n
    for u, d in zip(unterlagen, lesbar):
        import nachschlagen
        if nachschlagen.antwort(text, u.verzeichnisse, True):
            return _antwort_zeigen(g, text, wissen.antworten(text, unterlage=u), d["name"])
    treffer = [{**t, "id": f"{i}{t['id']}"} for i, u in enumerate(unterlagen) for t in u.suchen(text, 3)]
    woerter = wissen._woerter(text)
    treffer.sort(key=lambda t: -sum(1 for w in woerter if w in t["text"].lower()))
    return _antwort_zeigen(g, text, wissen.antworten(text, treffer=treffer[:6], beim_text=_stellen_senden(auftrag, text), griff=auftrag))


def _dokument_zeigen(g, d):
    """Die Datei selbst rechts zeigen: Seiten als Bild, sonst der Text."""
    if _endung(d) == "pdf":
        import zeichnung
        seiten = zeichnung.seitenzahl(d["inhalt"])
        token = r_pdf.PDFS.neu({"pdf": d["inhalt"], "name": d["name"]})
        return zeigen(g, "pdf", d["name"], f"{d['art']}, {_mal(seiten, 'Seite', 'Seiten')}", "wissen", token=token, seiten=min(seiten, 40), masse=zeichnung.masse(d["inhalt"])[:40])
    return zeigen(g, "text", d["name"], d["art"], "wissen", text=_unterlage(d).text(12000), roh=True)


def _zusammenfassen(g, auftrag, dateien, text, werte):
    d = next((x for x in dateien if x["art"] != "Bild" or x.get("text")), None)
    if d is None:
        raise ChatFehler("Zieh das Dokument hierher, das ich zusammenfassen soll.")
    if d["art"] == "Mail":
        return _mail_datei(g, auftrag, d, "Fasse zusammen")
    e, u = _dokument_zeigen(g, d), _unterlage(d)
    inhalt = u.text(9000)
    knoepfe = [knopf("In «Dokumente fragen» aufnehmen", "wissen", [d])]
    punkte = "\n".join(f"- {w}" for w in d.get("wichtig") or [])
    try:
        auftrag.melden(0.3, _ki_text("Ich lese das Dokument"))
        antwort, info = ki.text_anfrage("chat_frei", "Du fasst Geschäftsdokumente für einen Product Manager Assistant zusammen (Licht und Haustechnik, Schweiz). Sachlich, auf Deutsch, ss statt ß. "
                                        "Zahlen, Daten und Namen genau übernehmen, nichts erfinden." + profil.ki_laenge(),
                                        f"Fasse zusammen: zuerst ein Satz, worum es geht, dann drei bis sechs Stichpunkte mit dem Wichtigsten (Fristen, Preise, Bedingungen, wer was tun muss).\n\nDokument «{d['name']}»:\n{inhalt}",
                                        beim_text=lambda x: setattr(auftrag, "zwischen", {"text": x.replace("ß", "ss")}), griff=auftrag)
    except ki.KiNichtVerfuegbar as f:
        if f.art == "abbruch":
            raise
        satz = d.get("zusammenfassung") or ""
        return nachricht((f"{satz}\n\n" if satz else "") + (punkte or "Mehr kann ich ohne KI nicht herauslesen, das Dokument steht rechts.") + f"\n\n:gray[{f}]", f"Das Wichtigste aus «{d['name']}»", marke="ohne KI", ergebnis=e, knoepfe=knoepfe)
    antwort = antwort.replace("ß", "ss")
    falsch = wissen.zahlen_pruefen(antwort, [inhalt, d["name"]])
    if falsch:
        antwort += f"\n\nBitte prüfen: {_und(falsch[:4])} {'steht' if len(falsch) == 1 else 'stehen'} so nicht im Dokument."
    if len(u.text(9001)) > 9000:
        antwort += "\n\n:gray[Das Dokument ist lang, gelesen habe ich dafür den Anfang. Zu allem anderen kannst du einzeln fragen.]"
    return nachricht(antwort, ergebnis=e, info=r_start.ki_info_kurz(info), knoepfe=knoepfe)


def _wissen_aufnehmen(g, auftrag, dateien, text, werte):
    gut = [d for d in dateien if Path(d["name"]).suffix.lower() in wissen.ENDUNGEN]
    if not gut:
        raise ChatFehler("Aufnehmen kann ich PDF, Word, Excel, PowerPoint und Text.")
    for d in gut:
        wissen.datei_speichern(d["name"], d["inhalt"])
    r_wissen.einlesen_starten()
    return nachricht(f"Ab jetzt kannst du jederzeit danach fragen, zum Beispiel «{_beispielfrage(gut[0])}».", f"{_und([d['name'] for d in gut[:3]])}{' und weitere' if len(gut) > 3 else ''} {'ist' if len(gut) == 1 else 'sind'} in deinen Dokumenten.",
                     knoepfe=[{"name": "Alle Dokumente ansehen", "seite": {"pfad": "/wissen"}}])


def _beispielfrage(d):
    return {"Vertrag": "Welche Zahlungsfrist gilt?", "Preisliste": "Was kostet dieser Artikel?", "Datenblatt": "Welche Schutzart hat er?"}.get(d["art"], "Worum geht es in " + Path(d["name"]).stem[:40] + "?")


# -----------------------------------------------------------------------------
#  Zuständigkeitsliste und MPT
# -----------------------------------------------------------------------------
def _zustaendigkeiten(g, auftrag, dateien, text, werte):
    if not dateien:
        raise ChatFehler("Zieh die Herstellerliste hierher (Excel, CSV oder PDF).")
    d = next((x for x in dateien if x["art"] == "Herstellerliste"), dateien[0])
    auftrag.zwischen = {"datei": {"name": d["name"], "art": d["art"]}}
    gelesen = zustaendigkeit.lesen(d["inhalt"], d["name"], lambda i, n: auftrag.melden(0.9 * i / max(1, n), f"Ich lese Seite {i + 1} von {n}"))
    if gelesen["fehlende_spalten"]:
        return nachricht(f"Es fehlen die Spalten {_und(gelesen['fehlende_spalten'])}. Erkannt habe ich {_und(list(gelesen['erkannte_spalten'].values())) or 'keine'}.", "Das ist nicht die Zuständigkeitsliste.")
    if not werte.get("ja"):
        bisher = zustaendigkeit.anzahl()
        t = max(_unterlage(d).verzeichnisse, key=lambda v: len(v.t["zeilen"]), default=None)
        e = zeigen(g, "tabelle", d["name"], _mal(len(gelesen["zeilen"]), "Zeile", "Zeilen"), "wissen", **_tabelle_json(t.t)) if t else None
        return nachricht(f"Sie ersetzt die bisherige mit {bisher} Zeilen. Danach kommen Mails und Trends zum richtigen PM." if bisher else "Damit kommen Mails und Trends zum richtigen PM, und ich weiss, wer welchen Hersteller betreut.",
                         f"{_mal(len(gelesen['zeilen']), 'Hersteller-Zeile', 'Hersteller-Zeilen')} erkannt. Übernehmen?", ergebnis=e, knoepfe=[knopf("Übernehmen", "zustaendigkeit", [d], True, ja=True)])
    zustaendigkeit.speichern(gelesen["zeilen"])
    r_start._trends_neu()
    fremd = list(zustaendigkeit.unbekannte_kuerzel())
    text = "Frag mich zum Beispiel «Wer ist für " + next((z["hersteller"] for z in gelesen["zeilen"] if z.get("hersteller")), "Lumina") + " zuständig?»"
    if fremd:
        text = f"{'Zu wem gehört' if len(fremd) == 1 else 'Zu wem gehören'} {_und(fremd[:4])}{' und weitere' if len(fremd) > 4 else ''}? Das kannst du in den Einstellungen zuordnen. " + text
    return nachricht(text, "Die Zuständigkeiten sind gespeichert.", geaendert=True, knoepfe=[{"name": "Kürzel zuordnen", "seite": {"pfad": "/einstellungen?bereich=pms"}}] if fremd else [])


def _mpt(g, auftrag, dateien, text, werte):
    import mpt
    bilder, kopiert = [d["inhalt"] for d in dateien if d["art"] == "Bild"], werte.get("kopiert") or ""
    if not bilder and not kopiert:
        raise ChatFehler("Kopier die Zeilen im MPT und füge sie hier mit Strg + V ein. Ein Screenshot der Liste geht auch.")
    auftrag.melden(0.3, "Ich lese den Screenshot" if bilder else "Ich lese die Zeilen")
    try:
        r = mpt.lesen(bilder, kopiert)
    except mpt.KeineTexterkennung as f:
        raise ChatFehler(f"Die Texterkennung geht auf diesem Laptop nicht ({f}). Kopier stattdessen im MPT die Zeilen und füge sie hier mit Strg + V ein.") from f
    r["pms"] = [p["name"] for p in pendenzen.pms()]
    if not r["zeilen"]:
        return nachricht(" ".join(r["hinweise"]), "Darin habe ich keine MPT-Zeilen erkannt.")
    r["zeilen"].sort(key=lambda z: not z["uebernehmen"])               # was zu tun ist, zuoberst
    n = sum(1 for z in r["zeilen"] if z["uebernehmen"])
    knoepfe = []
    if kopiert:                                                        # doch lieber die Tabelle selbst?
        try:
            knoepfe = [{**knopf("Lieber als Excel", "tabelle", [_tabelle_aufnehmen(g, {"text": kopiert, "html": werte.get("html")})]), "leise": True}]
        except ChatFehler:
            pass
    e = zeigen(g, "mpt", "MPT-Einträge", f"{_mal(r['gelesen'], 'Zeile', 'Zeilen')} gelesen, daraus {_mal(len(r['zeilen']), 'Aufgabe', 'Aufgaben')}", "aufgaben", mpt=r)
    return nachricht(" ".join([f"Schau {'ihn' if n == 1 else 'sie'} rechts kurz an und übernimm {'ihn' if n == 1 else 'sie'} dann in «Was steht an»." if n else "Davon ist nichts mehr zu tun.", *r["hinweise"]]), f"{_mal(n, 'Eintrag', 'Einträge')} zum Übernehmen.", ergebnis=e, marke="ohne KI", knoepfe=knoepfe)


# -----------------------------------------------------------------------------
#  Mails
# -----------------------------------------------------------------------------
def _alter(datum, jetzt=None):
    tage = ((jetzt or dt.datetime.now()).date() - datum.date()).days
    return f"heute {datum:%H:%M}" if tage == 0 else f"gestern {datum:%H:%M}" if tage == 1 else f"{datum:%d.%m.}"


def _mail_karte(m):
    anh = mail_anhaenge.fuer_anzeige(m.id, (pendenzen.mail(m.id) or {}).get("anhaenge"))
    return {"id": m.id, "store_id": getattr(m, "store_id", ""), "datum": m.datum, "quelle": getattr(m, "quelle", "outlook"), "von": mail_logik.absender_name(m.absender), "betreff": m.betreff or "(ohne Betreff)", "wann": _alter(m.datum),
            "ungelesen": not getattr(m, "gelesen", True), "anhaenge": [a["name"] for a in anh or []]}


def _outlook_noetig():
    if not mail_quelle.outlook_vorhanden():
        raise ChatFehler("Für Fragen zu Mails brauche ich Outlook. Auf diesem Computer ist es nicht verfügbar. Du kannst eine Mail als Datei hierher ziehen.")


def _suchen(tage, stichwort=None, filtern=None):
    """Mails aus Outlook (gewählte Postfächer); alles im Outlook-Faden, auch das Lesen der Texte."""
    def lauf():
        liste = r_start.OutlookAnbieter(json.loads(lernen.wert("chat_postfaecher") or "[]")).mails(tage, stichwort=stichwort)
        return [m for m in liste if filtern is None or filtern(m)]
    treffer = im_outlook_thread(lauf)
    r_mail.bekannt(treffer)
    return treffer


def _mails(g, auftrag, t, v):
    """Übersehene Mails, offene Antworten, Suche."""
    _outlook_noetig()
    auftrag.melden(0.3, "Ich schaue in Outlook nach")
    absicht, tage = v["absicht"], v["tage"] or chat.ZEITRAUM.get(v["absicht"], 30)
    wort = v["stichwort"]
    if absicht == "uebersehen":
        treffer = _suchen(tage, filtern=chat.uebersehen)
        kopf = f"{_wort(len(treffer)).capitalize()} {'Mail ist' if len(treffer) == 1 else 'Mails sind'} liegen geblieben." if treffer else "Nichts übersehen."
        text = "Sie sind seit mindestens drei Tagen ungelesen oder unbeantwortet." if treffer else "Keine Mail ist seit drei Tagen ungelesen oder unbeantwortet."
    elif absicht == "antwort_erwartet":
        treffer = _suchen(tage, filtern=lambda m: chat.antwort_erwartet(m) and (not wort or wort.lower() in f"{m.absender} {m.betreff}".lower()))
        kopf = f"{_wort(len(treffer)).capitalize()} {'Mail wartet' if len(treffer) == 1 else 'Mails warten'} auf deine Antwort." if treffer else "Keine Mail wartet auf dich."
        text = f"Aus den letzten {tage} Tagen." if treffer else f"Nachgesehen habe ich in den letzten {tage} Tagen."
    else:
        wort = wort or t.strip(" ?")
        treffer = _suchen(tage, stichwort=wort)
        kopf = f"{_mal(len(treffer), 'Mail', 'Mails')} zu «{wort}»." if treffer else f"Keine Mail zu «{wort}»."
        text = "" if treffer else f"Gesucht habe ich in den letzten {tage} Tagen."
    g["mails"] = [m.id for m in treffer[:chat.MAX_LISTE]]
    if len(treffer) > chat.MAX_LISTE:
        text = f"{text} Das sind die neuesten {chat.MAX_LISTE}.".strip()
    return nachricht(text, kopf, mails=[_mail_karte(m) for m in treffer[:chat.MAX_LISTE]])


def _mail_aus_liste(g, auftrag, v, t):
    nr = v["nummer"]
    if not -len(g["mails"]) <= nr <= len(g["mails"]) or nr == 0:
        return nachricht(f"Welche Mail meinst du? Nummer 1 bis {len(g['mails'])}.")
    mail_id = g["mails"][nr - 1] if nr > 0 else g["mails"][nr]
    if v["absicht"] == "zusammenfassen":
        return _mail_zusammenfassen(g, auftrag, [], "", {"mail": mail_id})
    if v["absicht"] == "entwurf":
        hinweis = verstehen.mail_suchen(t, [])[1]
        return _antwort_vorschlagen(g, auftrag, [], hinweis, {"mail": mail_id})
    m = r_mail.mail_holen(mail_id)
    outlook("mail_oeffnen", m.id, m.store_id, m.betreff, m.datum)
    return nachricht(f"«{m.betreff}» ist in Outlook offen.")


def _mail_zusammenfassen(g, auftrag, dateien, text, werte):
    m = r_mail.mail_holen(werte["mail"])
    im_outlook_thread(lambda: m.text)                                  # Text lesen braucht Outlook, die KI nicht
    auftrag.melden(0.4, _ki_text("Ich lese die Mail"))
    inhalt, info = chat.zusammenfassen(m)
    return nachricht(inhalt, m.betreff or "(ohne Betreff)", info=r_start.ki_info_kurz(info), mails=[_mail_karte(m)], knoepfe=[knopf("Antwort vorschlagen", "antwort", mail=m.id)])


def _antworten(g, auftrag, t):
    """«Antworte Lumina, dass die Teillieferung passt»: Mail finden, Vorschläge machen."""
    treffer, hinweis = verstehen.mail_suchen(t, _bekannte_mails())
    kopf = re.split(r",|\bdass\b|:", t, maxsplit=1)[0]
    if not treffer and mail_quelle.outlook_vorhanden() and (worte := verstehen._worte(kopf)):
        auftrag.melden(0.2, "Ich suche die Mail in Outlook")
        for wort in sorted(worte, key=len, reverse=True)[:2]:
            gefunden = _suchen(30, stichwort=wort)
            treffer = verstehen.mail_suchen(t, gefunden)[0] or gefunden[:6]           # wer im Absender oder Betreff steht, zuerst
            if treffer:
                break
    if not treffer and g["mails"] and re.search(r"\b(ihm|ihr|ihnen|darauf|dieser mail|die mail)\b", t.lower()):
        treffer = [r_mail.mail_holen(g["mails"][0])]
    if not treffer:
        if re.search(r"\b(mail|e-mail|text|nachricht)\b", t.lower()) or len(t.split()) > 6:
            return _frei(g, auftrag, [], t, {})
        g["offen"] = None
        return nachricht("Schreib zum Beispiel «Antworte Lumina, dass die Teillieferung passt». Oder zieh die Mail als Datei hierher.", "Zu welcher Mail?")
    if len(treffer) > 1 and len({m.absender for m in treffer}) > 1 or len(treffer) > 1 and len({m.betreff for m in treffer}) > 1 and not hinweis:
        g["mails"] = [m.id for m in treffer[:6]]
        return nachricht("", "Welche Mail meinst du?", mails=[_mail_karte(m) for m in treffer[:6]], hinweis_fuer_antwort=hinweis)
    return _antwort_vorschlagen(g, auftrag, [], hinweis, {"mail": treffer[0].id})


def _antwort_vorschlagen(g, auftrag, dateien, text, werte):
    """2–3 Vorschläge für eine Antwort, rechts zum Anpassen. Gesendet wird nichts."""
    mail_id = werte.get("mail") or next((d["mail_id"] for d in dateien if d.get("mail_id")), None)
    if not mail_id:
        raise ChatFehler("Zu welcher Mail soll ich eine Antwort schreiben?")
    m = r_mail.mail_holen(mail_id)
    auftrag.melden(0.15, "Ich lese den Verlauf und die Anhänge")
    if mail_anhaenge.da(m.id) is None and getattr(m, "hat_anhang", None) is not False:
        try:
            mail_anhaenge.lesen(m, r_mail.anhaenge_holen)
        except Exception:  # noqa: BLE001 – dann eben ohne
            pass
    auftrag.melden(0.4, _ki_text("Ich schreibe Vorschläge"))
    r = r_mail.vorschlaege_machen(m, lernen.wert("stil_wahl") or r_mail.STIL_ICH, text, auftrag)
    if not r["liste"]:
        return nachricht("Die KI hat keinen brauchbaren Text geschrieben. Versuch es mit einem Hinweis, zum Beispiel «Antworte Lumina, dass die Lieferung passt».", "Das hat nicht geklappt.", mails=[_mail_karte(m)])
    anh = [a["name"] for a in mail_anhaenge.da(m.id) or [] if not a.get("fehler")]
    e = zeigen(g, "entwurf", f"Antwort an {mail_logik.absender_name(m.absender)}", m.betreff or "", "mail", mail={"id": m.id, "store_id": m.store_id, "quelle": m.quelle, "betreff": m.betreff, "datum": m.datum}, vorschlaege=r["liste"], hinweis=text)
    n = len(r["liste"])
    saetze = [f"Den ganzen Verlauf{' und ' + ('den Anhang ' + anh[0] if len(anh) == 1 else _wort(len(anh)) + ' Anhänge') if anh else ''} habe ich berücksichtigt.", "Rechts kannst du den Text anpassen. Gesendet wird erst, wenn du es in Outlook tust."]
    return nachricht(" ".join(saetze), f"{_wort(n).capitalize() if n > 1 else 'Ein'} {'Vorschlag' if n == 1 else 'Vorschläge'} für {mail_logik.absender_name(m.absender)}.", ergebnis=e, info=r["info_kurz"])


def _mail_datei(g, auftrag, d, text):
    """Als Datei hineingezogene Mail: zusammenfassen."""
    n = _mail_zusammenfassen(g, auftrag, [], text, {"mail": d["mail_id"]})
    if anh := mail_anhaenge.fuer_anzeige(d["mail_id"]):
        n["knoepfe"].append(knopf(f"{_mal(len(anh), 'Anhang', 'Anhänge')} ansehen", "anhaenge", mail=d["mail_id"]))
    return n


def _anhaenge(g, auftrag, dateien, text, werte):
    """Was in den Anhängen einer Mail steckt, mit dem passenden Knopf zu jedem."""
    mail_id = werte.get("mail") or next((d["mail_id"] for d in dateien if d.get("mail_id")), None)
    if not mail_id:
        raise ChatFehler("Zu welcher Mail?")
    m = r_mail.mail_holen(mail_id)
    auftrag.melden(0.2, "Ich lese die Anhänge")
    liste = mail_anhaenge.da(m.id)
    if liste is None:
        liste = mail_anhaenge.lesen(m, r_mail.anhaenge_holen)
    if not liste:
        return nachricht("Diese Mail hat keinen Anhang.")
    zeilen = [f"- **{a['name']}**: {a.get('fehler') or a.get('zusammenfassung') or a['art']}" + (f" {'; '.join(a['wichtig'][:3])}." if a.get("wichtig") else "") for a in liste]
    namen = [a["art"] for a in liste if not a.get("fehler")]
    wahl = verstehen.wahl([a for a in liste if not a.get("fehler")])
    knoepfe = []
    for i, (k, n) in enumerate(wahl):
        b = knopf(n, k, haupt=i == 0)
        b["aktion"]["verweise"] = [{"mail_id": m.id, "nr": nr} for nr, a in enumerate(liste) if not a.get("fehler")]
        knoepfe.append(b)
    return nachricht("\n".join(zeilen), f"{_mal(len(liste), 'Anhang', 'Anhänge')} von {mail_logik.absender_name(m.absender)}", knoepfe=knoepfe if namen else [])


# -----------------------------------------------------------------------------
#  Aufgaben, Aussehen
# -----------------------------------------------------------------------------
def _notieren(t):
    a = pendenzen.aufgabe_verstehen(t if re.match(r"(bitte\s+)?erinner", t, re.I) else assistent.aufgabe_text(t))
    if not a["text"]:
        return nachricht("Zum Beispiel «Notiere: Muster an Meier senden bis Freitag für Ben».", "Was soll ich notieren?")
    nummer = pendenzen.aufgabe_neu(a["text"], frist=a["frist"], pm=a["pm"], quelle="manuell")
    tag = dt.date.fromisoformat(a["frist"]) if a["frist"] else None
    teile = [f"**{a['text']}**", f"bis {assistent.WOCHENTAGE[tag.weekday()]}, {tag.day}. {MONATE[tag.month - 1]}" if tag else "ohne Frist", f"für {a['pm']}" if a["pm"] else ""]
    return nachricht(f"{', '.join(x for x in teile if x)}. Du findest es unter «Was steht an».", "Notiert.", geaendert=True,
                     knoepfe=[{**knopf("Rückgängig", "notiz_weg", id=nummer), "leise": True}, {"name": "Ansehen", "seite": {"pfad": f"/aufgaben?auf={nummer}"}}])


def _notiz_weg(g, auftrag, dateien, text, werte):
    pendenzen.aufgabe_loeschen(int(werte["id"]))
    return nachricht("Die Notiz ist wieder weg.", geaendert=True)


def _aufgaben(t, auftraggeber=None):
    """«Was ist heute dringend?», «Was ist für Ben offen?»"""
    k, offen, farben = t.lower(), pendenzen.offene_aufgaben(), r_start.pm_farben()
    pm = next((p["name"] for p in pendenzen.pms() if any(re.search(rf"(?<!\w){re.escape(w.lower())}(?!\w)", k) for w in [p["name"], p["name"].split()[0], *p.get("kurz", [])] if len(w) >= 2)), None)
    if not pm and not auftraggeber:
        offen = r_start._fuer_mich(offen)
    dringend = bool(re.search(r"dringend|heute|überfällig|jetzt", k))
    liste = [a for a in offen if (not pm or a.get("pm") == pm) and (not auftraggeber or auftraggeber.lower() in f"{a.get('auftraggeber') or ''} {a.get('absender') or ''}".lower()) and (not dringend or a["gruppe"] in ("Überfällig", "Heute"))]
    if "woche" in k and not dringend:
        ende = (dt.date.today() + dt.timedelta(days=6 - dt.date.today().weekday())).isoformat()
        liste = [a for a in liste if a.get("frist") and a["frist"] <= ende]
    wer = f" für {pm}" if pm else f" von {auftraggeber}" if auftraggeber else ""
    if not liste:
        return nachricht("", f"{'Nichts ist dringend' if dringend else 'Nichts ist offen'}{wer}.")
    spaet = sum(1 for a in liste if a["gruppe"] == "Überfällig")
    n = len(liste)
    kopf = f"{_wort(n).capitalize() if n > 1 else 'Eine'} {'Sache ist' if n == 1 else 'Dinge sind'} {'dringend' if dringend else 'offen'}{wer}."
    text = f"{'Sie ist' if n == 1 else 'Alle sind' if spaet == n else 'Eins davon ist' if spaet == 1 else _wort(spaet).capitalize() + ' davon sind'} schon überfällig." if spaet else ""
    zeilen = [{"id": a["id"], "titel": pendenzen.aufgabe_titel(a), "text": a["text"], "frist": a.get("frist"), "gruppe": a["gruppe"], "pm": a.get("pm"), "farbe": farben.get(a.get("pm")), "anhaenge": [x["name"] for x in a.get("anhaenge") or []]} for a in liste[:8]]
    return nachricht(text, kopf, aufgaben=zeilen, knoepfe=[{"name": f"Alle {n} ansehen" if n > 8 else "Was steht an öffnen", "seite": {"pfad": "/aufgaben" + (f"?pm={pm}" if pm else "")}}])


STILNAMEN = {"fluessig": "Flüssiges Glas", "lichtraum": "Lichtraum", "tafel": "Abfahrtstafel", "schaltplan": "Schaltplan", "papier": "Papier und Stempel", "plakat": "Plakat", "futur": "Futuristisch", "bluete": "Ästhetisch",
             "effizient": "Effizient", "einfach": "Einfach", "produktiv": "Produktiv"}


def _aussehen(werte):
    teile = [f"das Design «{STILNAMEN[werte['stil']]}»" if "stil" in werte else "", {"dunkel": "die dunkle Darstellung", "hell": "die helle Darstellung"}.get(werte.get("thema"), ""),
             {"gross": "eine grössere Schrift", "sehr-gross": "eine sehr grosse Schrift", "normal": "die normale Schriftgrösse"}.get(werte.get("schrift"), ""), "deine neue Farbe" if "akzent" in werte else ""]
    return nachricht(f"Du hast jetzt {_und(teile)}. Das gilt nur für dich.", aktion={"art": "aussehen", "werte": werte}, knoepfe=[{"name": "Alle Designs ansehen", "aussehen": True}])


# -----------------------------------------------------------------------------
#  Nachschlagen und frei schreiben
# -----------------------------------------------------------------------------
def _nachschlagen(g, auftrag, dateien_oder_frage, text=None, werte=None, sonst_frei=False):
    frage = dateien_oder_frage if isinstance(dateien_oder_frage, str) else text
    auftrag.melden(0.1, "Ich suche in deinen Dokumenten")
    notiz = chat.gemerkt(frage)
    try:
        erg = wissen.antworten(frage, beim_text=_stellen_senden(auftrag, frage), griff=auftrag)
    except wissen.WissenFehler:
        erg = {"art": "nichts", "gefunden": False, "antwort": "", "quellen": [], "treffer": []}
    if erg["art"] == "tabelle" or erg["art"] in ("ki", "stelle") and erg["gefunden"]:
        n = _antwort_zeigen(g, frage, erg)
        if notiz:
            n["text"] = f"{notiz}\n\nIn deinen Dokumenten: {n['text']}"
        return n
    if notiz:
        return nachricht(notiz, marke="aus dem Gedächtnis")
    if re.search(r"zuständig|betreut|gehört.{0,40}\bzu\b|\bwelcher pm\b", frage.lower()) and not zustaendigkeit.anzahl():
        return nachricht("Zieh einmal eure Liste «Herstellercode» hierher, als Excel, CSV oder PDF. Danach weiss ich es immer.", "Dafür brauche ich die Zuständigkeitsliste.")
    im_gespraech = [d for d in g["dateien"] if not d.get("fehler") and d["art"] not in ("Bild", "Mail") and not d.get("aus_bild")][-2:]
    if im_gespraech and erg["art"] == "nichts" and not isinstance(werte, dict):
        n = _frage(g, auftrag, im_gespraech[-1:], frage, {})
        if n["ergebnis"] and n["ergebnis"].get("gemeint", 1):
            return n
    if sonst_frei:
        return _frei(g, auftrag, [], frage, {})
    # Nichts in den Dokumenten: in den Mails nachsehen
    mails, worte = [], [w for w in verstehen._worte(frage) if len(w) > 3 and w not in ("welche", "welcher", "welches", "heute", "morgen", "gibt")]
    if worte and mail_quelle.outlook_vorhanden():
        auftrag.melden(0.7, "In den Dokumenten steht es nicht, ich schaue in deinen Mails nach")
        try:
            gross = [w for w in worte if re.search(rf"\b{re.escape(w[0].upper() + w[1:])}", frage)] or worte
            mails = _suchen(90, stichwort=max(gross, key=len))
            mails = [m for m in mails if sum(1 for w in worte if w in f"{m.betreff} {m.absender} {m.text}".lower()) >= max(1, 0.5 * len(worte))] if len(worte) > 1 else mails
        except Exception:  # noqa: BLE001 – Outlook zu oder beschäftigt
            mails = []
    frei = {**knopf("Ohne Quelle beantworten", "frei", text=frage), "leise": True}
    if mails:
        g["mails"] = [m.id for m in mails[:5]]
        return nachricht("In diesen Mails kommt es vor:", "Das steht nicht in deinen Dokumenten.", mails=[_mail_karte(m) for m in mails[:5]], knoepfe=[frei])
    e = zeigen(g, "stellen", "Am nächsten kommen diese Stellen", "Die Antwort steht nicht darin", "wissen", stellen=r_wissen.antwort_json(frage, erg)["quellen"][:3], gemeint=0) if erg.get("quellen") else None
    return nachricht(erg["antwort"] if erg["art"] == "nichts" and erg["antwort"] else "Zieh das passende Dokument hierher, dann finde ich es. Oder ich antworte ohne Quelle, das musst du dann prüfen.",
                     "Dazu habe ich nichts gefunden.", knoepfe=[frei], ergebnis=e)


def _nachschlagen_knopf(g, auftrag, dateien, text, werte):
    return _nachschlagen(g, auftrag, text, werte={})                   # in der Datei im Gespräch stand es nicht, dort nicht nochmals suchen


def _frei(g, auftrag, dateien, text, werte):
    """Schreiben, übersetzen, erklären. Ohne Quelle, darum mit Hinweis."""
    d = next((x for x in dateien if x["art"] != "Mail" and (x["art"] != "Bild" or x.get("text"))), None)
    name, wunsch = profil.name(), werte.get("auftrag") or text
    vorher = "" if werte.get("auftrag") else "\n".join(f"Frage: {v['du'][:300]}\nAntwort: {v['ich'][:400]}" for v in g["verlauf"][-2:] if v["ich"])
    gemerkt = gedaechtnis.fuer_ki(wunsch)
    if re.match(r"^(bitte\s+)?(kürz\w*|übersetz\w*|verbesser\w*|korrigier\w*|umformulier\w*)\b.{0,40}$", text, re.I) and not d and not werte.get("auftrag") and "\n" not in text and ":" not in text:
        if g["text"]:
            text, wunsch = g["text"], text
            werte = {"auftrag": wunsch}
        else:
            g["offen"] = {"werkzeug": "frei", "braucht": "text", "werte": {"auftrag": text}}
            return nachricht("Füge den Text hier ein.", wartet_auf="text")
    prompt = "\n\n".join(x for x in [
        f"Bisheriges Gespräch:\n{vorher}" if vorher else "", gemerkt,
        f"Dokument «{d['name']}»:\n{_unterlage(d).text(5000)}" if d else "",
        f"Auftrag: {wunsch}\n\nText:\n{text}" if werte.get("auftrag") else f"Auftrag: {text}"] if x)
    auftrag.melden(0.3, _ki_text("Ich schreibe"))
    antwort, info = ki.text_anfrage(
        "chat_frei", f"Du bist der Arbeits-Assistent von {name or 'einer Person'}, {profil.rolle()} bei einem Schweizer Elektronik-Händler (Licht und Haustechnik). Antworte auf Deutsch in Schweizer Rechtschreibung "
        "(ss statt ß), ausser es ist eine andere Sprache gewünscht. Klar, freundlich und kurz. Sollst du einen Text schreiben, gib nur den Text aus, ohne Einleitung und ohne Kommentar. "
        "Erfinde keine Preise, Termine, Namen oder technischen Angaben: Was du nicht weisst, schreibst du als [Platzhalter]. Bist du bei einer Sachfrage nicht sicher, sag es." + profil.ki_laenge(),
        prompt, beim_text=lambda x: setattr(auftrag, "zwischen", {"text": x.replace("ß", "ss")}), griff=auftrag)
    antwort = antwort.replace("ß", "ss").strip()
    g["text"] = antwort
    knoepfe = [{"name": "Kopieren", "kopieren": antwort}]
    e = None
    if len(antwort) > 420:
        e = zeigen(g, "text", "Text", "von der KI geschrieben", "text", text=antwort, bearbeiten=True, downloads=[])
    return nachricht(antwort if e is None else "Rechts kannst du ihn anpassen, kopieren oder als PDF speichern. Sag zum Beispiel «kürzer» oder «auf Französisch».", "" if e is None else "Der Text ist fertig.", marke="von der KI, bitte prüfen", knoepfe=knoepfe,
                     ergebnis=e, info=r_start.ki_info_kurz(info))


def _gemerkt(key, f):
    """Den letzten Schritt merken (Werkzeug, Dateien, Worte), damit «nochmal» und «jetzt besser» wissen, worum es geht."""
    def werkzeug(g, auftrag, dateien, text, werte):
        n = f(g, auftrag, dateien, text, werte)
        if dateien:
            g["zuletzt"] = {"werkzeug": key, "dateien": [d["id"] for d in dateien], "text": text or "", "werte": {k: v for k, v in (werte or {}).items() if k not in ("text", "ja")},
                            "bilder": all(d["art"] == "Bild" for d in dateien)}
        return n
    return werkzeug


def _auch_aus_bildern(f, einzeln=False):
    """Werkzeug, das Excel nimmt, auch mit einem Screenshot starten. In der Antwort steht dann, dass die Zahlen aus einem Bild kommen."""
    def werkzeug(g, auftrag, dateien, text, werte):
        aus_bild = [d for d in dateien if d["art"] == "Bild" and d.get("tabelle")]
        n = f(g, auftrag, _bilder_als_excel(g, auftrag, dateien, einzeln), text, werte)
        if aus_bild and n.get("ergebnis"):
            unsicher = sum(d.get("unsicher") or 0 for d in aus_bild)
            n["text"] = f"{n['text']} Gelesen aus einem Bild" + (f", {'eine Zelle war' if unsicher == 1 else f'{_wort(unsicher)} Zellen waren'} nicht sicher lesbar" if unsicher else "") + ": Vergleich Nummern und Zahlen kurz mit dem Original."
        return n
    return werkzeug


def _bildtext(g, auftrag, dateien, text, werte):
    """Text aus einem Screenshot zum Kopieren."""
    d = next((x for x in dateien if x.get("text")), None)
    if d is None:
        raise ChatFehler("In diesem Bild finde ich keinen Text.")
    e = zeigen(g, "text", f"Text aus {d['name']}", "aus dem Bild gelesen", "text", text=d["text"], bearbeiten=True, downloads=[])
    return nachricht("Rechts kannst du ihn anpassen und kopieren. Du kannst mich auch etwas dazu fragen.", "Das steht im Bild.", marke="aus dem Bild gelesen", ergebnis=e,
                     knoepfe=[knopf("Zusammenfassen", "zusammenfassen", [d])])


WERKZEUGE = {"preisliste": _preisliste, "vergleich": _vergleich, "artikel": _artikel, "praesentation": _folien, "tabelle": _tabelle, "pdf": _pdf, "frage": _frage, "bildtext": _bildtext, "zusammenfassen": _zusammenfassen,
             "wissen": _wissen_aufnehmen, "zustaendigkeit": _zustaendigkeiten, "mpt": _mpt, "antwort": _antwort_vorschlagen, "anhaenge": _anhaenge, "mail_zusammenfassen": _mail_zusammenfassen,
             "notiz_weg": _notiz_weg, "nachschlagen": _nachschlagen_knopf, "frei": _frei}
for _k in ("preisliste", "vergleich", "artikel", "praesentation", "zustaendigkeit"):              # nehmen Screenshots als Excel
    WERKZEUGE[_k] = _auch_aus_bildern(WERKZEUGE[_k], einzeln=_k == "vergleich")
for _k in (*DATEI_WERKZEUGE, "frage"):
    WERKZEUGE[_k] = _gemerkt(_k, WERKZEUGE[_k])
