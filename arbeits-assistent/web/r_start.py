"""
web/r_start.py – Start, Aufgaben («Was steht an»), PMs, Zuständigkeiten, KI, Gelerntes, Hintergrund,
Assistent («Frag mich etwas») und Chat.
"""

import datetime as dt
import json
import os
import re
import threading
from pathlib import Path

from fastapi import APIRouter, Body, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

import aufgaben_bilder
import assistent
import chat
import gedaechtnis
import hintergrund
import ki
import lernen
import mail_quelle
import pendenzen
import profil
import zustaendigkeit
from web.gemeinsam import (AUFTRAEGE, DATEIEN, DOWNLOADS, PPTX, XLSX, auftrag_starten, datei_antwort, download_merken, fehler,
                           im_outlook_thread, outlook, sauber)

router = APIRouter(prefix="/api")
ORDNER = Path(__file__).resolve().parent.parent
VORLAGEN = ORDNER / "vorlagen"
PM_FARBEN = ("#FF8A94", "#8FB0FF", "#F5B56B", "#6EE7A0", "#C4B5FD", "#7DD3FC", "#F9A8D4")
EINSTELLUNGEN_ERLAUBT = ("eigene_firma", "name")


def ki_info_text(info):
    if not info:
        return ""
    if "fehler" in info:
        return f"Regeln statt KI: {info['fehler']}"
    return f"{info.get('modell', '')} · {info.get('sekunden', 0):.0f} s · {info.get('hinweis', '')}"


def _fuer_mich(aufgaben):
    """Nur Aufgaben meiner PMs (Profil) und solche ohne PM. Ohne Auswahl im Profil: alle."""
    pms = profil.meine_pms()
    return [a for a in aufgaben if not pms or not a.get("pm") or a["pm"] in pms]


def pm_farben():
    return {p["name"]: PM_FARBEN[i % len(PM_FARBEN)] for i, p in enumerate(pendenzen.pms())}


# -----------------------------------------------------------------------------
#  Allgemein: Downloads, Aufträge, Outlook öffnen
# -----------------------------------------------------------------------------
@router.get("/download/{token}")
def download(token: str):
    d = DOWNLOADS.get(token)
    return datei_antwort(d["inhalt"], d["name"], d["mime"])


@router.get("/auftrag/{auftrag_id}")
def auftrag_stand(auftrag_id: str):
    return AUFTRAEGE.get(auftrag_id).json()


@router.post("/auftrag/{auftrag_id}/abbrechen")
def auftrag_abbrechen(auftrag_id: str):
    AUFTRAEGE.get(auftrag_id).abbruch = True
    return {"ok": True}


@router.post("/outlook/oeffnen")
def mail_in_outlook(d: dict = Body(...)):
    if not mail_quelle.outlook_vorhanden():
        fehler("Outlook ist auf diesem Rechner nicht verfügbar.")
    try:
        outlook("mail_oeffnen", d["mail_id"], d.get("store_id") or "", d.get("betreff"), d.get("datum"))
    except Exception as f:  # noqa: BLE001
        fehler(f"Konnte die Mail nicht öffnen: {f}")
    return {"ok": True}


@router.get("/app")
def app_info():
    """Was die Oberfläche beim Start braucht (auch für die Zahlen im Menü)."""
    offen = _fuer_mich(pendenzen.offene_aufgaben())
    return {"name": profil.name(), "outlook": mail_quelle.outlook_vorhanden(),
            "pms": pendenzen.pms(), "pm_farben": pm_farben(), "meine_pms": profil.meine_pms(),
            "dringend": sum(1 for a in offen if a["gruppe"] in ("Überfällig", "Heute")),
            "offen": len(offen), "erledigt_heute": pendenzen.heute_erledigt()}


# Beispieldateien zum Ausprobieren ohne eigene Datei (erfundene Daten, Ordner «beispiele»)
BEISPIELE = {"preisliste": "Preisliste_Linien.pdf", "preisliste_neu": "Preisliste_Linien_neu.xlsx",
             "datenblatt": "Datenblatt_Musterlicht_Panel.pdf", "datenblatt2": "Datenblatt_Musterlicht_Filament.pdf",
             "preisliste_artikel": "Preisliste_Musterlicht.xlsx", "praesentation": "Umsatz_2026_Beispiel.xlsx"}


@router.get("/beispiele/{key}")
def beispiel(key: str):
    pfad = ORDNER / "beispiele" / BEISPIELE.get(key, "gibt-es-nicht")
    if not pfad.exists():
        fehler("Dieses Beispiel ist nicht vorhanden.", 404)
    return FileResponse(pfad, filename=pfad.name, headers={"X-Dateiname": pfad.name})


# -----------------------------------------------------------------------------
#  Start
# -----------------------------------------------------------------------------
@router.get("/start")
def start():
    offen = _fuer_mich(pendenzen.offene_aufgaben())
    heute = dt.date.today()
    heute_faellig = [a for a in offen if a["gruppe"] in ("Überfällig", "Heute")]
    pro_mail = {}
    for a in offen:
        if a.get("mail_id"):
            pro_mail.setdefault(a["mail_id"], []).append(a)
    mails_dran = []
    for mid, liste in pro_mail.items():
        if liste[0].get("quelle") == "mail":
            mails_dran.append({**liste[0], "anzahl": len(liste)})
    woche, tag = [], heute                       # die nächsten 5 Arbeitstage (am Wochenende ab Montag)
    while len(woche) < 5:
        if tag.weekday() >= 5:
            tag += dt.timedelta(days=1)
            continue
        gruppen = {}
        for a in offen:
            if a.get("frist") == tag.isoformat():
                gruppen.setdefault(a.get("mail_id") or f"a{a['id']}", []).append(a)
        woche.append({"datum": tag.isoformat(), "heute": tag == heute,
                      "eintraege": [{**liste[0], "anzahl": len(liste)} for liste in gruppen.values()]})
        tag += dt.timedelta(days=1)
    from web import r_mail                       # erst hier: r_mail braucht selbst Teile aus diesem Modul
    return sauber({"name": profil.name(), "heute_faellig": heute_faellig,
                   "ueberfaellig": sum(1 for a in offen if a["gruppe"] == "Überfällig"),
                   "erledigt_heute": pendenzen.heute_erledigt(),
                   "mails_dran": mails_dran, "warten": pendenzen.warten_auf_antwort(anzahl=60), "woche": woche,
                   "pm_farben": pm_farben(), "hintergrund": hintergrund.status_text(), "offen": len(offen),
                   "pms": [p["name"] for p in pendenzen.pms()], "kacheln": pendenzen.KACHELN,
                   "outlook": mail_quelle.outlook_vorhanden(),
                   "einrichten": {"name": bool(profil.name()), "pms": bool(pendenzen.pms()),
                                  "outlook": mail_quelle.outlook_vorhanden(), "mails": r_mail.schon_geladen()}})


# -----------------------------------------------------------------------------
#  Aufgaben
# -----------------------------------------------------------------------------
@router.get("/aufgaben")
def aufgaben():
    for alt in pendenzen.aufraeumen():           # vor über einer Stunde gelöscht: jetzt endgültig weg, samt Bildern
        aufgaben_bilder.loeschen(alt)
    bilder = aufgaben_bilder.alle()
    liste = [dict(a, bilder=bilder.get(a["id"], [])) for a in pendenzen.offene_aufgaben()]
    return sauber({"aufgaben": liste, "erledigt_heute": pendenzen.heute_erledigt(), "pms": pendenzen.pms(), "pm_farben": pm_farben(),
                   "kacheln": pendenzen.KACHELN, "gruppen": pendenzen.GRUPPEN, "quellen": pendenzen.QUELLEN,
                   "pm_kategorien": {pm: [k for k, _ in kats] for pm, kats in zustaendigkeit.kategorien_pro_pm().items()},
                   "outlook": mail_quelle.outlook_vorhanden(), "meine_pms": profil.meine_pms()})


@router.post("/aufgaben/pdf")
def aufgaben_pdf(d: dict = Body(default={})):
    """Briefing als PDF: für einen PM, meine PMs oder alle."""
    import berichte
    from web.r_pdf import pdf_ablegen
    pm, quellen = d.get("pm"), set(d.get("quellen") or pendenzen.QUELLEN)
    liste = [a for a in pendenzen.offene_aufgaben() if a["quelle"] in quellen]
    liste = [a for a in liste if a.get("pm") == pm] if pm else _fuer_mich(liste)
    titel = f"Aufgaben für {pm}" if pm else "Was steht an"
    return pdf_ablegen(berichte.aufgaben(liste, titel, "", profil.stil()), f"{titel} {dt.date.today():%Y-%m-%d}")


@router.get("/aufgaben/der_mail")
def aufgaben_der_mail(mail_id: str):
    return sauber(pendenzen.aufgaben_der_mail(mail_id))


@router.post("/aufgaben")
def aufgabe_neu(d: dict = Body(...)):
    text = (d.get("text") or "").strip()
    if not text:
        fehler("Bitte einen Text eingeben.")
    neu_id = pendenzen.aufgabe_neu(text, d.get("frist") or None, d.get("pm") or None, bereich=d.get("kachel") or None)
    return {"ok": True, "id": neu_id}


@router.get("/aufgaben/erledigte")
def aufgaben_erledigte():
    bilder = aufgaben_bilder.alle()
    return sauber([dict(a, bilder=bilder.get(a["id"], [])) for a in pendenzen.erledigte_aufgaben()])


@router.post("/aufgaben/verstehen")
def aufgabe_verstehen(d: dict = Body(...)):
    """Frist und PM aus dem getippten Satz lesen («… bis Freitag für Ben») – füllt das Formular vor."""
    return pendenzen.aufgabe_verstehen(d.get("text") or "")


@router.post("/aufgaben/{aufgabe_id}/aendern")
def aufgabe_aendern(aufgabe_id: int, d: dict = Body(...)):
    """Alles auf einmal speichern: Text, Frist, PM, Bereich (nur was mitgeschickt wird)."""
    a = pendenzen.aufgabe(aufgabe_id)
    if not a:
        fehler("Diese Aufgabe gibt es nicht mehr.", 404)
    if "text" in d and not (d["text"] or "").strip():
        fehler("Bitte einen Text eingeben.")
    neu = {}
    if "text" in d and d["text"].strip() != a["text"]:
        neu["text"] = d["text"]
    if "frist" in d and (d["frist"] or None) != (a["frist"] or None):
        neu["frist"] = d["frist"] or None
        if a.get("quelle") == "mpt":             # Erinnerung 3 Arbeitstage vor der neuen Frist
            import mpt
            neu["erinnern"] = (mpt.arbeitstage_vorher(dt.date.fromisoformat(d["frist"])).isoformat()
                               if d["frist"] else None)
    if neu:
        pendenzen.aufgabe_aendern(aufgabe_id, **neu)
    if "pm" in d:
        pendenzen.aufgabe_pm_setzen(aufgabe_id, d["pm"] or None, lernen_von=d.get("lernen_von") or None)
    if d.get("kachel"):
        pendenzen.aufgabe_bereich_setzen(aufgabe_id, d["kachel"])
    return {"ok": True}


NICHT_DA = "Diese Aufgabe gibt es nicht mehr. Die Liste ist jetzt aktualisiert."


@router.post("/aufgaben/{aufgabe_id}/wiederherstellen")
def aufgabe_wiederherstellen(aufgabe_id: int):
    """«Rückgängig» nach Erledigt oder Löschen."""
    if not pendenzen.aufgabe(aufgabe_id):
        fehler("Das geht nicht mehr – die Aufgabe ist schon endgültig gelöscht.", 404)
    pendenzen.aufgabe_wiederherstellen(aufgabe_id)
    return {"ok": True}


@router.post("/warten_beenden")
def warten_beenden(d: dict = Body(...)):
    """«Nicht mehr nachfassen»: Mail aus «Wartet auf Antwort» nehmen (beenden=false holt sie zurück)."""
    pendenzen.warten_beenden(d["mail_id"], d.get("beenden", True))
    return {"ok": True}


@router.post("/aufgaben/{aufgabe_id}/erledigt")
def aufgabe_erledigt(aufgabe_id: int, d: dict = Body(default={})):
    if not pendenzen.aufgabe_erledigt(aufgabe_id, d.get("erledigt", True)):
        fehler(NICHT_DA, 404)
    return {"ok": True}


@router.post("/aufgaben/{aufgabe_id}/pm")
def aufgabe_pm(aufgabe_id: int, d: dict = Body(...)):
    pendenzen.aufgabe_pm_setzen(aufgabe_id, d.get("pm") or None, lernen_von=d.get("lernen_von") or None)
    return {"ok": True}


@router.post("/aufgaben/{aufgabe_id}/kachel")
def aufgabe_kachel(aufgabe_id: int, d: dict = Body(...)):
    pendenzen.aufgabe_bereich_setzen(aufgabe_id, d["kachel"])
    return {"ok": True}


@router.delete("/aufgaben/{aufgabe_id}")
def aufgabe_loeschen(aufgabe_id: int):
    """Sofort weg; Bilder und Eintrag werden erst nach einer Stunde endgültig entfernt (für «Rückgängig»)."""
    if not pendenzen.aufgabe_loeschen(aufgabe_id):
        fehler(NICHT_DA, 404)
    return {"ok": True}


# Screenshots an Aufgaben (nur auf diesem Laptop, daten/bilder)
@router.get("/aufgaben/{aufgabe_id}/bilder")
def bilder_liste(aufgabe_id: int):
    return aufgaben_bilder.liste(aufgabe_id)


@router.post("/aufgaben/{aufgabe_id}/bilder")
async def bilder_hochladen(aufgabe_id: int, dateien: list[UploadFile] = File(...)):
    for f in dateien:
        try:
            aufgaben_bilder.speichern(aufgabe_id, f.filename or "screenshot.png", await f.read())
        except ValueError as e:
            fehler(f"{f.filename}: {e}")
    return aufgaben_bilder.liste(aufgabe_id)


@router.get("/aufgaben/{aufgabe_id}/bilder/{name}")
def bild(aufgabe_id: int, name: str):
    p = aufgaben_bilder.pfad(aufgabe_id, name)
    if not p:
        fehler("Bild nicht gefunden.", 404)
    return FileResponse(p, media_type=aufgaben_bilder.ENDUNGEN[p.suffix.lower()],
                        headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/aufgaben/{aufgabe_id}/bilder/{name}")
def bild_loeschen(aufgabe_id: int, name: str):
    return {"ok": aufgaben_bilder.loeschen(aufgabe_id, name)}


@router.get("/aufgaben/export")
def aufgaben_export(format: str = "json", quellen: str = ""):
    gewaehlt = set(quellen.split(",")) if quellen else set(pendenzen.QUELLEN)
    liste = [a for a in pendenzen.offene_aufgaben() if a["quelle"] in gewaehlt]
    if format == "csv":
        return datei_antwort(pendenzen.export_csv(liste), "aufgaben.csv", "text/csv")
    if format == "xlsx":
        return datei_antwort(pendenzen.export_excel(liste), f"Offene Aufgaben {dt.date.today():%Y-%m-%d}.xlsx", XLSX)
    return datei_antwort(pendenzen.export_json(liste), "aufgaben.json", "application/json")


def _trends_neu():
    """Andere Zuständigkeiten: gespeicherte Trend-Meldungen im Hintergrund neu zuteilen."""
    import trends
    if trends.DB.exists():
        threading.Thread(target=trends.neu_einordnen, name="trends-einordnen", daemon=True).start()


@router.get("/pms")
def pms():
    return pendenzen.pms()


@router.post("/pms")
def pms_setzen(liste: list = Body(...)):
    pendenzen.pms_setzen([{"name": p.get("name", ""), "kurz": p.get("kurz", [])} for p in liste])
    _trends_neu()
    return pendenzen.pms()


# -----------------------------------------------------------------------------
#  Zuständigkeiten
# -----------------------------------------------------------------------------
@router.get("/zustaendigkeiten")
def zustaendigkeiten():
    n = zustaendigkeit.anzahl()
    return sauber({"anzahl": n, "uebersicht": zustaendigkeit.uebersicht() if n else [],
                   "unbekannt": zustaendigkeit.unbekannte_kuerzel() if n else []})


@router.post("/zustaendigkeiten/pruefen")
async def zustaendigkeiten_pruefen(datei: UploadFile = File(...)):
    """Liest die Liste (Excel, CSV oder PDF) im Hintergrund und zeigt, was darin steht – gespeichert wird erst mit «übernehmen»."""
    inhalt, name = await datei.read(), datei.filename or ""

    def lauf(auftrag):
        gelesen = zustaendigkeit.lesen(inhalt, name, lambda i, n: auftrag.melden(0.9 * i / max(1, n), f"Seite {i + 1} von {n}"))
        zeilen, token = gelesen["zeilen"], DATEIEN.neu({"zust": gelesen})
        ok = not gelesen["fehlende_spalten"]
        return {"token": token, "zeilen": len(zeilen), "fehlende_spalten": gelesen["fehlende_spalten"], "hinweis": gelesen["hinweis"],
                "erkannte_spalten": list(gelesen["erkannte_spalten"].values()), "unbekannt": zustaendigkeit.unbekannte_kuerzel(zeilen) if ok else {},
                "artikel": sum(z.get("artikel") or 0 for z in zeilen)}
    return auftrag_starten(lauf).json()


@router.post("/zustaendigkeiten/uebernehmen")
def zustaendigkeiten_uebernehmen(d: dict = Body(...)):
    zustaendigkeit.speichern(DATEIEN.get(d["token"])["zust"]["zeilen"])
    _trends_neu()
    return {"ok": True}


@router.post("/zustaendigkeiten/kuerzel")
def kuerzel_zuordnen(d: dict = Body(...)):
    zustaendigkeit.kuerzel_zuordnen(d["kuerzel"], d["pm"])
    _trends_neu()
    return {"ok": True}


@router.get("/zustaendigkeiten/test")
def zustaendigkeit_test(text: str):
    pm, hersteller = zustaendigkeit.pm_fuer_text(text)
    return {"pm": pm, "hersteller": hersteller}


@router.delete("/zustaendigkeiten")
def zustaendigkeiten_loeschen():
    zustaendigkeit.loeschen()
    _trends_neu()
    return {"ok": True}


# -----------------------------------------------------------------------------
#  KI
# -----------------------------------------------------------------------------
@router.get("/ki")
def ki_zustand():
    status = ki.status()
    return sauber({"status": status, "frei_gb": ki.freier_ram_gb(), "letzter": ki.letzter_aufruf(),
                   "letzter_text": ki_info_text(ki.letzter_aufruf()), "einstellungen": ki.einstellungen(),
                   "modelle": ki.MODELLE, "aufgaben": {k: v[0] for k, v in ki.AUFGABEN.items()},
                   "cpu_kerne": os.cpu_count() or 4})


@router.post("/ki/einstellungen")
def ki_einstellungen(d: dict = Body(...)):
    alt = ki.einstellungen()
    neu = dict(alt, **{k: v for k, v in d.items() if k in alt})
    ki.einstellungen_speichern(neu)
    return ki.einstellungen()


@router.post("/ki/entladen")
def ki_entladen():
    return {"entladen": ki.alle_entladen()}


# -----------------------------------------------------------------------------
#  Gelerntes und Einstellungen
# -----------------------------------------------------------------------------
@router.get("/gelerntes")
def gelerntes():
    mails = []
    for z in lernen.eintraege("mail"):
        mails.append({"id": z["id"], "Art": "Einordnung geändert" if z["art"] == "einordnung" else "Keine Aufgabe",
                      "Betreff": z["betreff"], "Absender": z["absender"],
                      "Änderung": (f"{z['kategorie_alt']}/{z['prio_alt']} → {z['kategorie_neu']}/{z['prio_neu']}"
                                   if z["art"] == "einordnung" else z["aufgabe"]), "Zeit": z["zeit"]})
    antworten = [{"id": z["id"], "Betreff": z["betreff"], "Kategorie": z["kategorie"], "Deine Fassung": z["entwurf"],
                  "Zeit": z["zeit"]} for z in lernen.eintraege("antwort")]
    return sauber({"anzahl": lernen.anzahl(), "profile": lernen.profile(), "mail": mails, "antwort": antworten,
                   "eigene_firma": lernen.wert("eigene_firma"), "name": profil.name()})


@router.post("/gelerntes/loeschen")
def gelerntes_loeschen(d: dict = Body(...)):
    lernen.loeschen(d["art"], [int(i) for i in d["ids"]])
    return {"ok": True}


@router.post("/gelerntes/zuruecksetzen")
def gelerntes_zuruecksetzen():
    lernen.alles_zuruecksetzen()
    return {"ok": True}


@router.get("/gedaechtnis")
def gedaechtnis_liste():
    return sauber({"notizen": gedaechtnis.alle("notiz"), "lieferanten": gedaechtnis.alle("lieferant"), "felder": gedaechtnis.ANGABEN})


@router.post("/gedaechtnis")
def gedaechtnis_neu(d: dict = Body(...)):
    if d.get("feld"):
        if not (d.get("name") or "").strip() or not (d.get("text") or "").strip():
            fehler("Bitte Lieferant und Wert ausfüllen.")
        gedaechtnis.angabe_setzen(d["name"], d["feld"], d["text"], d.get("zusatz") or "")
        return {"ok": True}
    if gedaechtnis.GEHEIM.search(d.get("text") or ""):
        fehler(gedaechtnis.GEHEIM_TEXT)
    e = gedaechtnis.merken(d.get("text") or "", d.get("immer"))
    if not e:
        fehler("Bitte einen Satz eingeben.")
    return sauber(e)


@router.post("/gedaechtnis/loeschen")
def gedaechtnis_loeschen(d: dict = Body(...)):
    if d.get("alles"):
        return sauber({"geloescht": gedaechtnis.vergessen([e["id"] for e in gedaechtnis.alle()])})
    return sauber({"geloescht": gedaechtnis.vergessen(d.get("ids") or [])})


@router.post("/gedaechtnis/wiederherstellen")
def gedaechtnis_wiederherstellen(d: dict = Body(...)):
    gedaechtnis.wiederherstellen(d.get("eintraege") or [])
    return {"ok": True}


@router.post("/gedaechtnis/{eintrag_id}")
def gedaechtnis_aendern(eintrag_id: int, d: dict = Body(...)):
    if gedaechtnis.GEHEIM.search(d.get("text") or ""):
        fehler(gedaechtnis.GEHEIM_TEXT)
    e = gedaechtnis.aendern(eintrag_id, d.get("text"), d.get("immer"))
    if not e:
        fehler("Bitte einen Text eingeben.")
    return sauber(e)


@router.post("/einstellung")
def einstellung(d: dict = Body(...)):
    if d.get("schluessel") not in EINSTELLUNGEN_ERLAUBT:
        fehler("Diese Einstellung gibt es nicht.")
    wert = (d.get("wert") or "").strip()
    lernen.wert_setzen(d["schluessel"], wert)
    if d["schluessel"] == "name" and wert:                        # der Name gehört zum Profil
        profil.aendern(profil.aktuell()["id"], name=wert)
    return {"ok": True}


# -----------------------------------------------------------------------------
#  Mails automatisch im Hintergrund
# -----------------------------------------------------------------------------
@router.get("/hintergrund")
def hintergrund_zustand():
    d = hintergrund.dienst()
    return sauber({"einstellungen": hintergrund.einstellungen(), "status": hintergrund.status_text(),
                   "laeuft": bool(d and d.laeuft), "fehler": d.fehler if d else None,
                   "neu": d.neu[:10] if d else [], "outlook": mail_quelle.outlook_vorhanden()})


@router.post("/hintergrund")
def hintergrund_setzen(d: dict = Body(...)):
    erlaubt = {k: v for k, v in d.items() if k in hintergrund.STANDARD}
    hintergrund.einstellungen_setzen(**erlaubt)
    return hintergrund_zustand()


@router.post("/hintergrund/jetzt")
def hintergrund_jetzt():
    d = hintergrund.dienst() or hintergrund.starten()
    d.jetzt_pruefen()
    return {"ok": True}


# -----------------------------------------------------------------------------
#  Assistent «Frag mich etwas»
# -----------------------------------------------------------------------------
ASSISTENT = {"letzte": None}


# In der neuen Oberfläche nimmt «Artikel eröffnen» auch Preislisten, und die Vorlage für PowerPoint steht im Profil
SCHRITTE = {**assistent.SCHRITTE, "praesentation": assistent.SCHRITTE["praesentation"][:1],
            "artikel": [("pdf", "Schick mir die **Preisliste** oder das **Datenblatt** (PDF, Excel oder CSV).", ["pdf", "xlsx", "xlsm", "csv"])]}
SEITEN = {"praesentation": "/praesentation", "vergleich": "/vergleich", "preisliste": "/preisliste", "artikel": "/artikel"}
HILFE = ("Das kannst du mich fragen oder mir auftragen:\n\n"
         "- **Aufgaben:** «Was ist heute dringend?», «Was ist für Ben offen?»\n"
         "- **Notieren:** «Notiere: Muster an Meier senden bis Freitag für Ben»\n"
         "- **Kalender:** «Termine heute», «Meetings diese Woche»\n"
         "- **Mails:** «Welche Mails habe ich übersehen?», «Suche Mails zu Lumina», danach «Fasse Nr. 2 zusammen» oder "
         "«Antwort auf Nr. 1 entwerfen»\n"
         "- **Dokumente:** «Welche Konditionen hat Lumina laut Vertrag?»\n"
         "- **Gedächtnis:** «Merk dir, Lumina gibt 2 % Skonto», «Was weisst du über Lumina?», «Vergiss das mit Lumina»\n"
         "- **Werkzeuge:** «Preisliste umwandeln», «Preislisten vergleichen», «Artikel eröffnen», «Erstelle eine PowerPoint»\n"
         "- **Trends:** «Was gibt es Neues bei den Trends?»")


@router.post("/assistent/frage")
def assistent_frage(d: dict = Body(...)):
    frage = (d.get("frage") or "").strip()
    if not frage:
        fehler("Bitte eine Frage eingeben.")
    im_chat = d.get("ort") == "chat"             # rechts am Rand: dort werden keine Dateien angenommen
    if re.match(r"(hilfe|was kannst du|was kann ich|was kann man)\b", frage, re.IGNORECASE):
        return {"text": HILFE}
    g = gedaechtnis.gespraech(frage, pendenzen.aufgabe_verstehen)      # «Merk dir …», «Was weisst du über …?», «Vergiss …»
    if g:
        return g
    if re.search(r"\?\s*$|^(was|wer|wie|wann|wo|welche\w*|wieviel)\b", frage, re.IGNORECASE) and not re.search(assistent.MAILFRAGE, frage.lower()):
        notiz = chat.gemerkt(frage, 0.85)        # fast die ganze Frage steht im Gedächtnis: das ist die Antwort
        if notiz:
            return {"text": notiz}
    key = assistent.erkennen(frage)
    if key in SCHRITTE:
        w = assistent.WERKZEUGE[key]
        if im_chat:
            return {"text": f"Das geht am besten auf der Seite **{w['name']}**. Dort ziehst du die Dateien einfach auf die Fläche.",
                    "seite": {"pfad": SEITEN[key], "name": w["name"]}}
        return {"text": f"Gern, ich helfe dir: **{w['name']}**. " + SCHRITTE[key][0][1],
                "werkzeug": {"key": key, "name": w["name"],
                             "schritte": [{"key": k, "frage": f, "typen": t} for k, f, t in SCHRITTE[key]]}}
    if key == "trends":
        import trends
        return {"text": trends.kurzfassung()}
    if key == "kalender":
        def termine_holen(von, tage, person):
            return outlook("termine", von, tage, person)
        return {"text": assistent.kalender_antwort(frage, termine_holen, pendenzen.pms())}
    von = re.search(r"\bvon\s+([A-ZÄÖÜ][\wäöü]+)", frage)      # «Aufgaben von Petra»: Auftraggeber, kein PM -> Chat
    if key == "aufgaben" and not (von and not any(von.group(1).lower() in p["name"].lower() for p in pendenzen.pms())):
        return {"text": assistent.aufgaben_antwort(frage, pendenzen.offene_aufgaben(), pendenzen.pms())}
    if key == "aufgabe_neu":
        a = pendenzen.aufgabe_verstehen(assistent.aufgabe_text(frage))
        if not a["text"]:
            return {"text": "Was soll ich notieren? Zum Beispiel: «Notiere: Muster an Meier senden bis Freitag für Ben»."}
        pendenzen.aufgabe_neu(a["text"], frist=a["frist"], pm=a["pm"], quelle="manuell")
        frist = f"bis {dt.date.fromisoformat(a['frist']):%d.%m.}" if a["frist"] else "ohne Frist"
        return {"text": f"Notiert: **{a['text']}** ({frist}, {a['pm'] or 'ohne PM'}). Du findest es unter «Was steht an» "
                        "– dort kannst du alles ändern.", "geaendert": True}
    return chat_antwort(frage, CHAT if im_chat else ASSISTENT)


@router.post("/assistent/ausfuehren")
async def assistent_ausfuehren(werkzeug: str = Form(...), dateien: list[UploadFile] = File(default=[]), schluessel: list[str] = Form(default=[])):
    """Letzter Schritt erledigt: Werkzeug laufen lassen. dateien[i] gehört zu schluessel[i] (z.B. «excel»)."""
    daten = {}
    for k, f in zip(schluessel, dateien):
        daten[k] = (f.filename, await f.read())
    if werkzeug not in SCHRITTE:
        fehler("Das Werkzeug kenne ich noch nicht.")
    if any(k not in daten for k, _, _ in SCHRITTE[werkzeug]):
        fehler("Es fehlt noch eine Datei.")
    return sauber(await run_in_threadpool(_werkzeug_ausfuehren, werkzeug, daten))     # lange PDFs blockieren so nicht den Rest


def _artikel_im_gespraech(r_werkzeuge, name, inhalt):
    """«Artikel eröffnen» auf der Startseite: Preisliste oder Datenblatt erkennen und zur Seite weitergeben."""
    pdf = name.lower().endswith(".pdf")
    liste = r_werkzeuge.liste_zusammenfassen(r_werkzeuge.liste_ablegen(name, inhalt))
    if liste["mit_preis"] or (liste["anzahl"] and not pdf):
        return {"text": f"Ich habe **{liste['anzahl']} Artikel** gelesen. Klick auf «Artikel eröffnen»: Dort ergänzt du Vorlage-Artikel "
                        "und Kreditorennummer, dann ist die Excel für Navision bereit.", "liste": liste["liste"], "nur_artikel": True}
    if not pdf:
        return liste
    blatt = r_werkzeuge.datenblatt_ablegen(name, inhalt)
    zeilen = assistent.artikel_daten(inhalt)
    if not zeilen:
        return {"text": "Im Datenblatt habe ich keine technischen Daten gefunden. Auf der Seite kannst du die Angaben selbst eintragen.",
                "blaetter": [blatt]}
    tabelle_md = "\n".join(f"| {f} | {str(v).replace('|', '/')} |" for f, v, _ in zeilen)
    return {"text": f"Diese Daten habe ich im Datenblatt gefunden:\n\n| Merkmal | Wert |\n|---|---|\n{tabelle_md}"
                    "\n\nMit «Artikel eröffnen» geht es weiter zur Excel für Navision.", "blaetter": [blatt]}


def _werkzeug_ausfuehren(werkzeug, daten):
    from web import r_werkzeuge          # erst hier: r_werkzeuge braucht seinerseits r_start
    try:
        if werkzeug == "praesentation":
            from web import r_folien
            vorlage = profil.aktuell()["einstellungen"]["ausgabe"]["vorlage"]
            vorlage = vorlage if vorlage in r_folien.vorlagen() else ""
            muster = VORLAGEN / "Jahresgespraech_Muster.pptx"
            plan = r_folien._plan(*daten["excel"], "", "")
            if plan["art"] == "jg" and not muster.exists():
                return {"text": "Das ist die Eingabe-Excel fürs **Jahresgespräch**. Dafür brauche ich einmal eure Muster-Präsentation: "
                                "Klick auf «Folien ansehen», dort kannst du sie hinterlegen.", "praesentation": plan}
            pptx, folien, hinweise, art = assistent.praesentation(
                *daten["excel"], (VORLAGEN / vorlage).read_bytes() if vorlage and plan["art"] != "jg" else None,
                muster.read_bytes() if muster.exists() else None, profil.stil())
            text = (f"Fertig: **{folien} Folien** ({'Jahresgespräch im Firmen-Design' if art == 'Jahresgespräch' else 'Diagramme und Tabellen aus deiner Excel'}"
                    f"{'' if art == 'Jahresgespräch' else ', Vorlage ' + Path(vorlage).stem if vorlage else ', in deinen Farben'}). Mit «Folien ansehen» kannst du sie noch ändern.")
            if hinweise:
                text += "\n\nHinweise:\n" + "\n".join(f"- {h}" for h in hinweise[:4])
            name = Path(daten["excel"][0]).stem + ".pptx"
            import folien_bild
            pdf, _ = folien_bild.pdf(pptx, titel=Path(name).stem, autor=profil.name())
            return {"text": text, "download": {"token": download_merken(pptx, name, PPTX), "name": name}, "praesentation": {**plan, "vorlage": vorlage},
                    "weitere": [{"token": download_merken(pdf, Path(name).stem + ".pdf", "application/pdf"), "name": Path(name).stem + ".pdf"}]}
        if werkzeug == "preisliste":
            return r_werkzeuge.liste_zusammenfassen(r_werkzeuge.liste_ablegen(*daten["pdf"]))
        if werkzeug == "vergleich":
            excel, k, erg = assistent.vergleichen(*daten["alt"], *daten["neu"], mit_ergebnis=True)
            text = (f"Fertig: **{k.get('gefunden', 0)}** Artikel verglichen – **{k.get('erhoehungen', 0)}** teurer, "
                    f"**{k.get('senkungen', 0)}** günstiger, **{k.get('neu', 0)}** neu, "
                    f"**{k.get('weggefallen', 0)}** weggefallen.")
            import berichte
            pdf = berichte.vergleich(erg, daten["alt"][0], daten["neu"][0], stil=profil.stil())["pdf"]
            return {"text": text, "download": {"token": download_merken(excel, "Preisvergleich.xlsx", XLSX), "name": "Preisvergleich.xlsx"},
                    "weitere": [{"token": download_merken(pdf, "Preisvergleich.pdf", "application/pdf"), "name": "Preisvergleich.pdf"}]}
        return _artikel_im_gespraech(r_werkzeuge, *daten["pdf"])
    except Exception as f:  # noqa: BLE001 – im Gespräch verständlich melden
        return {"text": f"Das hat nicht geklappt: {getattr(f, 'detail', None) or f}"}


# -----------------------------------------------------------------------------
#  Chat (schwebendes Fenster und Fragen, die kein Werkzeug sind)
# -----------------------------------------------------------------------------
CHAT = {"letzte": None}


class OutlookAnbieter:
    """Mail-Quelle für den Chat: Outlook, gewählte Postfächer, 2 Minuten zwischengespeichert."""
    _speicher = {}

    def __init__(self, postfaecher):
        self.postfaecher = postfaecher or None

    def mails(self, tage, stichwort=None):
        import time
        schluessel = (tage, stichwort, tuple(self.postfaecher or ()))
        if schluessel in self._speicher and time.time() - self._speicher[schluessel][0] < 120:
            return self._speicher[schluessel][1]
        mails = mail_quelle.outlook().mails_ueberall(tage, self.postfaecher, stichwort)
        self._speicher[schluessel] = (time.time(), mails)
        return mails


def chat_antwort(frage, zustand):
    def lauf():
        anbieter = OutlookAnbieter(json.loads(lernen.wert("chat_postfaecher") or "[]")) \
            if mail_quelle.outlook_vorhanden() else None
        return chat.beantworten(frage, anbieter, zustand.get("letzte"))
    try:
        antwort = im_outlook_thread(lauf)      # der Chat liest Mails aus Outlook
    except Exception as f:  # noqa: BLE001
        return {"text": f"Das konnte ich gerade nicht beantworten ({f})."}
    if antwort.get("treffer"):
        zustand["letzte"] = antwort["treffer"]
    erg = {"text": antwort.get("text") or "Dazu habe ich nichts gefunden.", "info": ki_info_text(antwort.get("ki"))}
    if antwort.get("entwurf"):
        mail, text = antwort["entwurf"]
        erg["entwurf"] = {"mail_id": mail.id, "store_id": getattr(mail, "store_id", ""), "quelle": mail.quelle,
                          "text": text}
    return erg


@router.post("/chat")
def chat_frage(d: dict = Body(...)):
    frage = (d.get("frage") or "").strip()
    if not frage:
        fehler("Bitte eine Frage eingeben.")
    return chat_antwort(frage, CHAT)


@router.post("/chat/leeren")
def chat_leeren():
    CHAT["letzte"] = None
    return {"ok": True}


@router.post("/chat/entwurf")
def chat_entwurf(d: dict = Body(...)):
    try:
        outlook("entwurf_anlegen", d["mail_id"], d["text"], d.get("store_id") or "")
    except Exception as f:  # noqa: BLE001
        fehler(f"Entwurf konnte nicht gespeichert werden: {f}")
    return {"ok": True}


@router.get("/chat/postfaecher")
def chat_postfaecher():
    gewaehlt = json.loads(lernen.wert("chat_postfaecher") or "[]")
    try:
        alle = [p["name"] for p in outlook("postfach_info")] if mail_quelle.outlook_vorhanden() else []
    except Exception:  # noqa: BLE001
        alle = []
    return {"alle": alle, "gewaehlt": gewaehlt}


@router.post("/chat/postfaecher")
def chat_postfaecher_setzen(liste: list = Body(...)):
    lernen.wert_setzen("chat_postfaecher", json.dumps(liste, ensure_ascii=False))
    return {"ok": True}
