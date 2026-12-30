"""
web/r_mail.py – Mail-Assistent: Mails laden (Outlook oder Dateien), sofort mit Regeln einordnen, KI im
Hintergrund, Verlauf, Korrekturen, Anhänge, Antwort-Vorschläge, Outlook-Fenster öffnen.

Gesendet wird nie etwas. Gespeichert wird wie bisher nur die Einordnung und die Aufgaben (pendenzen).
Alle Outlook-Aufrufe laufen über den einen Outlook-Thread (web.gemeinsam.im_outlook_thread).
"""

import datetime as dt
import json
import threading
import time
from collections import OrderedDict

from fastapi import APIRouter, Body, File, Form, UploadFile
from fastapi.responses import Response

import anhang
import hintergrund
import ki
import lernen
import mail_anhaenge
import mail_arbeit
import mail_logik
import mail_quelle
import pendenzen
import wissen
from web.gemeinsam import auftrag_starten, datei_antwort, fehler, im_outlook_thread, outlook, sauber
from web.r_start import ki_info_kurz, ki_info_text
from web import mail_stand, r_wissen

router = APIRouter(prefix="/api/mail")

PRIO_RANG = {"hoch": 0, "mittel": 1, "niedrig": 2}
STATUS_RANG = {"offen": 0, "weitergeleitet": 1, "beantwortet": 2}
WER_RANG = {"ich": 0, "andere": 1, "erledigt": 2}
BEREICH_NAME = {"mein": "Mein Postfach", "team": "Team-Postfach", "dateien": "Dateien"}
STIL_ICH = "Wie ich (meine gesendeten Mails)"
STIL_NEUTRAL = "Neutral"

Z = {"bereiche": {}, "einordnung": {}, "auftrag": None, "uebernommen": set(), "dauer": {}, "team_name": "",
     "postfaecher": None, "entwuerfe": {}, "warnung": None,
     "stand_zeit": None, "einstellungen": {}, "versucht": False, "weitere": OrderedDict()}


def _wiederherstellen():
    """Nach einem Neustart: zuletzt synchronisierte Mail-Liste zeigen, statt neu zu laden."""
    if Z["bereiche"] or Z["versucht"]:
        return
    Z["versucht"] = True
    stand = mail_stand.laden()
    if stand:
        Z.update(stand, auftrag=None, uebernommen=set())


def schon_geladen():
    """Wurden schon einmal Mails geladen? (für «Erste Schritte» auf der Startseite)"""
    _wiederherstellen()
    return bool(Z["bereiche"])


def _merken():
    try:
        mail_stand.speichern(Z)
    except Exception:  # noqa: BLE001 – Merken ist Komfort, darf nie stören
        pass


def _alle():
    return [m for liste in Z["bereiche"].values() for m in liste]


def _mail(mail_id):
    m = next((x for x in _alle() if x.id == mail_id), None)
    if m is None:
        fehler("Diese Mail ist nicht mehr geladen. Bitte die Mails neu laden.", 404)
    return m


def geladene():
    """Die Mails auf der Seite «Mails» (auch vom letzten Mal)."""
    _wiederherstellen()
    return _alle()


def bekannt(mails):
    """Mails aus einer Suche im Chat merken, damit man sie öffnen und beantworten kann."""
    for m in mails:
        Z["weitere"][m.id] = m
        Z["weitere"].move_to_end(m.id)
    while len(Z["weitere"]) > 300:
        Z["weitere"].popitem(last=False)


def mail_holen(mail_id):
    """Geladene Mail, sonst aus einer Suche oder aus den gespeicherten Angaben (Aufgabe aus einer älteren Mail). Fehler 404, wenn es sie nicht gibt."""
    m = next((x for x in _alle() for x in [x, *x.aeltere] if x.id == mail_id), None) or Z["weitere"].get(mail_id)
    if m is None and (z := pendenzen.mail(mail_id)) and mail_quelle.outlook_vorhanden() and not str(mail_id).startswith("datei:"):
        m = mail_quelle.Mail(z["id"], z["betreff"] or "", z["absender"] or "", dt.datetime.fromisoformat(z["datum"]), quelle="outlook", store_id=z["store_id"] or "",
                             lader=lambda: outlook("text_lesen", z["id"], z["store_id"] or ""))
    if m is None:
        fehler("Diese Mail ist nicht mehr geladen. Bitte die Mails neu laden.", 404)
    return m


def anhaenge_holen(m):
    """[(Name, Bytes)] aus Outlook oder aus der hineingezogenen Mail-Datei."""
    return (m.dateien or []) if m.quelle != "outlook" else outlook("anhaenge", m.id, m.store_id, m.betreff, m.datum)


def _dran(m, e):
    return e.get("wer", "ich") == "ich" and e["kategorie"] != "Info" and m.status == "offen"


def _team_einstellung():
    try:
        return json.loads(lernen.wert("team_postfach") or "{}")
    except ValueError:
        return {}


def stil_optionen():
    return [STIL_ICH] + [f"Wie {p['name']} (seine/ihre Mails an mich)" for p in pendenzen.pms()] + [STIL_NEUTRAL]


# -----------------------------------------------------------------------------
#  Einstellungen und Verbindung
# -----------------------------------------------------------------------------
@router.get("/info")
def info():
    _wiederherstellen()
    return sauber({"outlook": mail_quelle.outlook_vorhanden(), "postfaecher": Z["postfaecher"],
                   "team": _team_einstellung(), "kategorien": mail_logik.KATEGORIEN, "prios": mail_logik.PRIOS,
                   "stil_optionen": stil_optionen(), "stil_wahl": lernen.wert("stil_wahl") or STIL_ICH,
                   "geladen": bool(Z["bereiche"])})


@router.post("/verbinden")
def verbinden():
    try:
        Z["postfaecher"] = outlook("postfach_info")
    except Exception as f:  # noqa: BLE001
        fehler(f"Outlook nicht erreichbar: {f}")
    if Z["bereiche"]:
        _merken()
    return sauber(Z["postfaecher"])


@router.post("/team")
def team_setzen(d: dict = Body(...)):
    lernen.wert_setzen("team_postfach", json.dumps({"name": d.get("name", ""), "adresse": d.get("adresse", "")},
                                                   ensure_ascii=False))
    return {"ok": True}


# -----------------------------------------------------------------------------
#  Laden: sofort mit Regeln, KI im Hintergrund
# -----------------------------------------------------------------------------
def _sortierschluessel(m):
    return (m.gelesen, not m.wichtig, -m.datum.timestamp())


def _einordnen_und_merken(bereiche, neu_einordnen, dauer, team_name):
    """Im Outlook-Thread: Texte lesen, Regeln anwenden, KI-Auftrag vorbereiten."""
    start = time.time()
    einordnung, auftraege = {}, []
    for bereich, liste in bereiche.items():
        bereiche[bereich] = mail_quelle.verlauf_gruppieren(liste)
        for m in bereiche[bereich]:
            bekannt = pendenzen.mail_bekannt(m.id)
            if bekannt and not neu_einordnen:
                einordnung[m.id] = {"kategorie": bekannt["kategorie"], "prio": bekannt["prio"], "zusammenfassung": "",
                                    "quelle": "bereits eingeordnet", "ki": None,
                                    "wer": "andere" if m.status != "offen"
                                    else "erledigt" if bekannt["kategorie"] == "Info" else "ich"}
                continue
            e = mail_logik.einordnen_regeln(m)
            mit_ki, grund = mail_logik.braucht_ki(m)
            if mit_ki:
                e.update(quelle="Regeln – KI folgt", wartet=True)
                auftraege.append((m, mail_logik.verlauf_fuer_ki(m)))
            else:
                e["quelle"] = f"Regeln ({grund})"
            pendenzen.mail_speichern(m, e["kategorie"], e["prio"], e["aufgaben"], e.get("wer"), e.get("stichworte"))
            einordnung[m.id] = e
    dauer["Text lesen und Regeln"] = round(time.time() - start, 2)
    auftraege.sort(key=lambda a: _sortierschluessel(a[0]))
    alt = Z.get("auftrag")
    if alt:
        alt.abbrechen = True
    Z.update(bereiche=bereiche, einordnung=einordnung, uebernommen=set(), dauer=dauer, entwuerfe={},
             team_name=team_name, stand_zeit=dt.datetime.now(), auftrag=None)
    if hintergrund.einstellungen()["anhaenge"]:                 # Anhänge gleich mitlesen: zuerst dort, wo du dran bist
        alle = [m for liste in bereiche.values() for m in liste]
        mail_anhaenge.starten(sorted(alle, key=lambda m: (not _dran(m, einordnung[m.id]), PRIO_RANG.get(einordnung[m.id]["prio"], 1), -m.datum.timestamp())), anhaenge_holen)
    Z["auftrag"] = mail_arbeit.KiAuftrag(auftraege).starten()
    _merken()


@router.post("/laden")
def laden(d: dict = Body(...)):
    tage, anzahl = int(d.get("tage", 3)), int(d.get("anzahl", 30))
    unterordner, neu_einordnen = bool(d.get("unterordner")), bool(d.get("neu_einordnen"))
    Z["einstellungen"] = {"tage": tage, "anzahl": anzahl, "unterordner": unterordner}
    team = _team_einstellung()
    team_name, team_adresse = team.get("name", ""), team.get("adresse", "")
    Z["warnung"] = None

    def lauf():
        q = mail_quelle.outlook()
        dauer, bereiche = {}, {}
        bereiche["mein"] = q.mails(tage=tage, max_anzahl=anzahl, unterordner=unterordner, bereich="mein")
        dauer.update({f"Mein Postfach {k}": v for k, v in q.dauer.items()})
        if team_name or team_adresse:
            try:
                bereiche["team"] = q.mails(tage=tage, max_anzahl=anzahl, postfach=team_name or None,
                                           adresse=team_adresse or None, unterordner=unterordner, bereich="team")
                dauer.update({f"Team-Postfach {k}": v for k, v in q.dauer.items()})
            except Exception as f:  # noqa: BLE001 – eigenes Postfach trotzdem zeigen
                Z["warnung"] = f"Team-Postfach konnte nicht gelesen werden: {f}"
        _einordnen_und_merken(bereiche, neu_einordnen, dauer, team_name or team_adresse)
    try:
        im_outlook_thread(lauf)
    except Exception as f:  # noqa: BLE001
        fehler(f"Mails konnten nicht gelesen werden: {f}")
    return liste()


@router.post("/laden_dateien")
async def laden_dateien(dateien: list[UploadFile] = File(...), neu_einordnen: bool = Form(False)):
    mails = []
    for f in dateien:
        m = mail_quelle.datei_lesen(f.filename, await f.read())
        m.bereich = "dateien"
        mails.append(m)
    Z["warnung"] = None
    im_outlook_thread(_einordnen_und_merken, {"dateien": mails}, neu_einordnen, {}, "")
    return liste()


@router.post("/aktualisieren")
def aktualisieren():
    """Mit den Einstellungen vom letzten Mal neu abgleichen (bekannte Mails gehen nicht nochmals an die KI)."""
    e = {"tage": 3, "anzahl": 30, "unterordner": False, **(Z.get("einstellungen") or {})}
    return laden({**e, "neu_einordnen": False})


@router.post("/ki_anhalten")
def ki_anhalten():
    if Z["auftrag"]:
        Z["auftrag"].abbrechen = True
    return {"ok": True}


# -----------------------------------------------------------------------------
#  Liste (wird abgefragt, solange die KI im Hintergrund arbeitet)
# -----------------------------------------------------------------------------
def _status(m):
    if m.status == "offen":
        return None
    wann = ""
    if m.gesendet_danach and m.gesendet_danach[-1].get("zeit"):
        wann = f" {m.gesendet_danach[-1]['zeit']:%d.%m. %H:%M}"
    elif m.beantwortet_am:
        wann = f" {m.beantwortet_am:%d.%m. %H:%M}"
    von = {"dir": " von dir", "Team": " vom Team"}.get(m.antwort_von, f" von {m.antwort_von}" if m.antwort_von else "")
    return ("Beantwortet" if m.status == "beantwortet" else "Weitergeleitet") + wann + von


def _mail_json(m, e, auftrag, gemerkt):
    anh = mail_anhaenge.fuer_anzeige(m.id, gemerkt.get(m.id))
    return {"id": m.id, "betreff": m.betreff or "(ohne Betreff)", "absender": m.absender, "datum": m.datum,
            "postfach": m.postfach if m.bereich == "team" else "", "quelle": m.quelle, "store_id": m.store_id,
            "gelesen": m.gelesen, "status": m.status, "status_text": _status(m), "verlauf_anzahl": len(m.aeltere) + 1,
            "kategorie": e["kategorie"], "prio": e["prio"], "wer": e.get("wer", "ich"),
            "zusammenfassung": e.get("zusammenfassung", ""),
            "stichworte": e.get("stichworte") or mail_logik.stichworte(m.betreff),
            "eingeordnet_mit": e.get("quelle", "") + (f" · {ki_info_text(e['ki'])}" if e.get("ki") and "modell" in e["ki"]
                                                     else "") + (f" · {e['sekunden']} s" if e.get("sekunden") else ""),
            "nur_regeln": e.get("quelle", "").startswith("Regeln") and not e.get("wartet"),
            "wartet": bool(e.get("wartet") and m.id not in (auftrag.ergebnisse if auftrag else {})),
            "aufgaben": pendenzen.aufgaben_der_mail(m.id), "dran": _dran(m, e), "hat_anhang": m.hat_anhang,
            "anhaenge": anh, "aktionen": mail_anhaenge.aktionen(anh)}


@router.get("/liste")
def liste():
    _wiederherstellen()
    auftrag, einordnung = Z["auftrag"], Z["einordnung"]
    if auftrag:
        neu = False
        for mail_id, e in list(auftrag.ergebnisse.items()):
            if mail_id not in Z["uebernommen"]:
                einordnung[mail_id] = e
                Z["uebernommen"].add(mail_id)
                neu = True
        if neu:
            _merken()
    neu_seit = 0
    d_hg = hintergrund.dienst()
    if d_hg and Z.get("stand_zeit"):
        bekannt = {m.id for m in _alle()}
        neu_seit = sum(1 for x in d_hg.neu if x["zeit"] > Z["stand_zeit"] and x["id"] not in bekannt)
    bereiche, gemerkt = [], pendenzen.anhaenge_aller([m.id for m in _alle()])
    for b, mails in Z["bereiche"].items():
        sortiert = sorted(mails, key=lambda m: (WER_RANG.get(einordnung[m.id].get("wer", "ich"), 0),
                                                STATUS_RANG.get(m.status, 0), PRIO_RANG.get(einordnung[m.id]["prio"], 1),
                                                -m.datum.timestamp()))
        bereiche.append({"key": b, "name": BEREICH_NAME.get(b, b) + (f": {Z['team_name']}" if b == "team" and
                                                                     Z.get("team_name") else ""),
                         "mails": [_mail_json(m, einordnung[m.id], auftrag, gemerkt) for m in sortiert]})
    alle = _alle()
    ki_fehler = next((e["ki"]["fehler"] for e in einordnung.values() if e.get("ki") and "fehler" in e["ki"]), None)
    dauer = [f"{n} {s} s" for n, s in Z["dauer"].items()]
    if auftrag and auftrag.schnitt:
        dauer.append(f"KI Ø {auftrag.schnitt} s pro Mail ({len(auftrag.sekunden)} Mails)")
    return sauber({
        "geladen": bool(Z["bereiche"]), "bereiche": bereiche,
        "stand": {"zeit": Z.get("stand_zeit"), **(Z.get("einstellungen") or {})} if Z.get("stand_zeit") else None,
        "neu_seit_stand": neu_seit, "nur_gemerkt": Z["auftrag"] is None and bool(Z["bereiche"]), "warnung": Z["warnung"], "ki_fehler": ki_fehler,
        "dauer": " · ".join(dauer), "anhaenge": mail_anhaenge.stand(), "anhaenge_lesen": hintergrund.einstellungen()["anhaenge"],
        "ki": {"laeuft": bool(auftrag and auftrag.laeuft), "erledigt": auftrag.erledigt if auftrag else 0,
               "gesamt": auftrag.gesamt if auftrag else 0, "aktuell": auftrag.aktuell if auftrag else "",
               "schnitt": auftrag.schnitt if auftrag else None, "fehler": auftrag.fehler if auftrag else None},
        "kennzahlen": {"verlaeufe": len(alle), "dran": sum(1 for m in alle if _dran(m, einordnung[m.id])),
                       "hoch": sum(1 for m in alle if einordnung[m.id]["prio"] == "hoch"),
                       "aufgaben": sum(len(pendenzen.aufgaben_der_mail(m.id)) for m in alle)}})


# -----------------------------------------------------------------------------
#  Eine Mail
# -----------------------------------------------------------------------------
@router.post("/verlauf")
def verlauf(d: dict = Body(...)):
    m = _mail(d["id"])

    def lauf():
        zeilen = [(x.datum, f"Eingang von {x.absender}", x) for x in m.aeltere]
        zeilen += [(g["zeit"], ("Weitergeleitet" if g.get("weiterleitung") else "Antwort")
                    + (" von dir" if g["postfach"] == "dir" else f" aus {g['postfach']}")
                    + (f" an {g['an']}" if g.get("an") else ""), g) for g in m.gesendet_thema if g.get("zeit")]
        zeilen.append((m.datum, f"Eingang von {m.absender} (neueste)", m))
        erg = []
        for zeit, titel, q in sorted(zeilen, key=lambda z: z[0]):
            text = (mail_logik.teilen(q.text)[0] if hasattr(q, "text")
                    else mail_logik.teilen(mail_quelle.gesendet_text(q))[0])
            erg.append({"zeit": zeit, "titel": titel, "text": " ".join(text.split())[:1200]})
        return erg
    return sauber(im_outlook_thread(lauf))


@router.post("/ki_einordnen")
def ki_einordnen(d: dict = Body(...)):
    m = _mail(d["id"])
    kontext = im_outlook_thread(mail_logik.verlauf_fuer_ki, m)             # nur das Lesen braucht Outlook, die KI nicht
    anh = anhang.fuer_ki(mail_anhaenge.da(m.id))
    neu = mail_logik.einordnen(m, kontext + ("\n\n" + anh if anh else ""))
    if (neu.get("ki") or {}).get("fehler"):
        fehler(neu["ki"]["fehler"])
    pendenzen.mail_speichern(m, neu["kategorie"], neu["prio"], neu["aufgaben"], neu.get("wer"), neu.get("stichworte"))
    Z["einordnung"][m.id] = neu
    _merken()
    return {"ok": True}


@router.post("/einordnung")
def einordnung_aendern(d: dict = Body(...)):
    m = _mail(d["id"])
    e = Z["einordnung"][m.id]
    kat, prio = d.get("kategorie", e["kategorie"]), d.get("prio", e["prio"])
    if (kat, prio) != (e["kategorie"], e["prio"]):
        lernen.mail_korrektur(m.betreff, m.absender, e["kategorie"], kat, e["prio"], prio)
        pendenzen.einordnung_aendern(m.id, kat, prio)
        e.update(kategorie=kat, prio=prio)
        _merken()
    return {"ok": True}


@router.post("/aufgaben_erledigt")
def aufgaben_erledigt(d: dict = Body(...)):
    for a in pendenzen.aufgaben_der_mail(d["id"]):
        if not a.get("erledigt"):
            pendenzen.aufgabe_erledigt(a["id"])
    return {"ok": True}


@router.post("/aufgabe_loeschen")
def aufgabe_loeschen(d: dict = Body(...)):
    """«Keine Aufgabe» – wird gelernt."""
    m = _mail(d["id"])
    a = next((x for x in pendenzen.aufgaben_der_mail(m.id) if x["id"] == d["aufgabe_id"]), None)
    if not a:
        fehler("Diese Aufgabe gibt es nicht mehr. Die Liste ist jetzt aktualisiert.", 404)
    lernen.aufgabe_geloescht(m.betreff, m.absender, a["text"])
    pendenzen.aufgabe_loeschen(a["id"])
    return {"ok": True}


@router.post("/oeffnen")
def oeffnen(d: dict = Body(...)):
    m = _mail(d["id"])
    try:
        wie = outlook("oeffnen", m.id, m.store_id, m.betreff, m.datum)
    except Exception as f:  # noqa: BLE001
        fehler(f"Konnte die Mail nicht öffnen: {f}")
    return {"wie": wie}


# -----------------------------------------------------------------------------
#  Anhänge
# -----------------------------------------------------------------------------
@router.post("/anhaenge")
def anhaenge(d: dict = Body(...)):
    """Schon gelesene Anhänge zeigen, mit lesen=true jetzt lesen (auch bei Aufgaben aus älteren Mails). Die KI fasst sie danach zusammen."""
    m = mail_holen(d["id"])
    if d.get("lesen") and mail_anhaenge.da(m.id) is None:
        try:
            mail_anhaenge.lesen(m, anhaenge_holen)
        except Exception as f:  # noqa: BLE001
            fehler(f"Anhänge konnten nicht gelesen werden: {f}")

        def nachher():
            with ki.im_hintergrund():
                mail_anhaenge.zusammenfassen(m)
        if mail_anhaenge.da(m.id):
            threading.Thread(target=nachher, name="anhang-ki", daemon=True).start()
    return sauber(mail_anhaenge.fuer_anzeige(m.id, (pendenzen.mail(m.id) or {}).get("anhaenge")))


@router.post("/anhaenge_lesen")
def anhaenge_lesen(d: dict = Body(...)):
    """Schalter «Anhänge von selbst lesen»."""
    hintergrund.einstellungen_setzen(anhaenge=bool(d.get("an")))
    return {"ok": True}


def anhang_datei(mail_id, nr):
    """Ein Anhang mit Inhalt (bei Bedarf nochmals aus der Mail geholt)."""
    try:
        a = mail_anhaenge.inhalt(mail_holen(mail_id), int(nr), anhaenge_holen)
    except LookupError as f:
        fehler(str(f), 404)
    except RuntimeError as f:
        fehler(f"Der Anhang konnte nicht gelesen werden: {f}")
    if a.get("inhalt") is None:
        fehler(a.get("fehler") or "Der Anhang konnte nicht gelesen werden.")
    return a


@router.post("/anhang/oeffnen")
def anhang_oeffnen(d: dict = Body(...)):
    """Anhang auf der passenden Seite weiterbearbeiten: Datenblatt oder Preisliste (Hintergrund-Auftrag)."""
    from web import r_werkzeuge
    a = anhang_datei(d["id"], d["nr"])
    if d.get("als") == "datenblatt":
        return r_werkzeuge.datenblatt_ablegen(a["name"], a["inhalt"])
    return r_werkzeuge.liste_auftrag(a["name"], a["inhalt"])


@router.post("/anhang/laden")
def anhang_laden(d: dict = Body(...)):
    """Anhang im Original herunterladen."""
    a = anhang_datei(d["id"], d["nr"])
    return datei_antwort(a["inhalt"], a["name"], "application/octet-stream")


@router.get("/anhang/bild")
def anhang_bild(id: str, nr: int, b: int = 900):  # noqa: A002 – so heisst es in der Adresse
    """Bild aus einer Mail oder die erste Seite eines PDF als Vorschau."""
    import io
    a = anhang_datei(id, nr)
    b = max(120, min(2000, b))
    if a["name"].lower().endswith(".pdf"):
        import zeichnung
        bilder = zeichnung.bilder(a["inhalt"], b, [0])
        if not bilder:
            fehler("Keine Vorschau.", 404)
        return Response(bilder[0], media_type="image/png", headers={"Cache-Control": "private, max-age=600"})
    from PIL import Image
    try:
        with Image.open(io.BytesIO(a["inhalt"])) as bild:
            bild = bild.convert("RGB")
            bild.thumbnail((b, b * 2))
            puffer = io.BytesIO()
            bild.save(puffer, "JPEG", quality=88)
    except Exception:  # noqa: BLE001
        fehler("Keine Vorschau.", 404)
    return Response(puffer.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})


@router.post("/anhang/wissen")
def anhang_wissen(d: dict = Body(...)):
    a = anhang_datei(d["id"], d["nr"])
    wissen.datei_speichern(a["name"], a["inhalt"])
    r_wissen.einlesen_starten()
    return {"ok": True}


@router.post("/anhang/frage")
def anhang_frage(d: dict = Body(...)):
    """Frage zu einem Anhang, Antwort Wort für Wort (Auftrag). Steht sie in einer Tabelle, kommt sie ohne KI."""
    a, frage = anhang_datei(d["id"], d["nr"]), (d.get("frage") or "").strip()
    if not frage:
        fehler("Bitte eine Frage eingeben.")

    def lauf(auftrag):
        if a.get("unterlage") is None:
            try:
                a["unterlage"] = wissen.Unterlage(a["name"], a["inhalt"])
            except wissen.WissenFehler as f:
                raise RuntimeError(str(f)) from f
        return r_wissen.antwort_json(frage, wissen.antworten(frage, beim_text=r_wissen.mitlesen(auftrag, frage), griff=auftrag, unterlage=a["unterlage"]))
    return auftrag_starten(lauf).json()


# -----------------------------------------------------------------------------
#  Antwort-Vorschläge und Outlook-Fenster
# -----------------------------------------------------------------------------
def _kategorie(m):
    return (Z["einordnung"].get(m.id) or pendenzen.mail(m.id) or {}).get("kategorie") or "Info"


def _stil_texte(wahl, mail):
    if wahl == STIL_ICH and mail.quelle == "outlook":
        gesendet = [g for g in mail_quelle.outlook().gesendete(60) if not g["weiterleitung"]]
        nachname = (mail.absender or "").split()[-1].lower() if mail.absender else ""
        gesendet.sort(key=lambda g: (not (nachname and nachname in g["an"].lower()),
                                     g["thema"] != getattr(mail, "thema", None)))
        return [mail_quelle.gesendet_text(g) for g in gesendet[:8]], "ich"
    for p in pendenzen.pms():
        if wahl.startswith(f"Wie {p['name']} "):
            vom_pm = [x for x in _alle() if x.id != mail.id and pendenzen._passt(x.absender, p)]
            return [x.text for x in vom_pm[:8]], p["name"]
    return [], ""


def vorschlaege_machen(m, stil_wahl, hinweis="", griff=None):
    """2–3 Antwort-Vorschläge mit ganzem Verlauf und Anhängen. Rückgabe {"liste", "info"}. Wirft KiNichtVerfuegbar."""
    kat = _kategorie(m)

    def lesen():                                                           # alles, was Outlook braucht, auf einmal
        text = mail_logik.verlauf_fuer_ki(m)
        try:
            vorbilder, name = _stil_texte(stil_wahl, m)
        except Exception:  # noqa: BLE001
            vorbilder, name = [], ""
        return text, vorbilder, name, m.text
    verlauf_text, vorbilder, stil_name, _ = im_outlook_thread(lesen)
    anh = anhang.fuer_ki(mail_anhaenge.da(m.id))
    liste_, info_ = mail_logik.antwort_vorschlaege(m, kat, verlauf_text + ("\n\n" + anh if anh else ""), hinweis, vorbilder, stil_name)
    zahl = len(mail_logik.stil_beispiele(vorbilder)) if vorbilder else 0
    stil = f"{zahl} deiner Mails" if zahl > 1 and stil_name == "ich" else f"{zahl} Vorbild-Mails" if zahl > 1 else ""
    erg = {"liste": liste_, "info": ki_info_text(info_) + (f" · Stil aus {stil}" if stil else ""), "info_kurz": ki_info_kurz(info_) + (f" Im Stil von {stil}." if stil else "")}
    Z["entwuerfe"][m.id] = erg
    return erg


@router.post("/vorschlaege")
def vorschlaege(d: dict = Body(...)):
    m, stil_wahl = mail_holen(d["id"]), d.get("stil") or STIL_ICH
    if stil_wahl in stil_optionen():
        lernen.wert_setzen("stil_wahl", stil_wahl)
    try:
        return sauber(vorschlaege_machen(m, stil_wahl, d.get("hinweis") or ""))
    except ki.KiNichtVerfuegbar as f:
        fehler(f"Keine Vorschläge möglich. {f}")


@router.post("/fenster")
def fenster(d: dict = Body(...)):
    m = mail_holen(d["id"])
    try:
        outlook("antwort_fenster", m.id, d["text"], d["art"], m.store_id,
                d.get("an", "") if d["art"] == "weiterleiten" else "", m.betreff, m.datum)
    except Exception as f:  # noqa: BLE001
        fehler(f"Outlook-Fenster konnte nicht geöffnet werden: {f}")
    gelernt = lernen.antwort_merken(m.betreff, _kategorie(m), d.get("original", ""), d["text"])
    return {"gelernt": bool(gelernt)}


@router.post("/entwurf")
def entwurf(d: dict = Body(...)):
    m = mail_holen(d["id"])
    try:
        outlook("entwurf_anlegen", m.id, d["text"], m.store_id)
    except Exception as f:  # noqa: BLE001
        fehler(f"Entwurf konnte nicht gespeichert werden: {f}")
    lernen.antwort_merken(m.betreff, _kategorie(m), d.get("original", ""), d["text"])
    return {"ok": True}
