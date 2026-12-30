"""
web/r_start.py – Start, Aufgaben («Was steht an»), PMs, Zuständigkeiten, KI, Gelerntes und Hintergrund.
Der Chat steht in r_chat.py.
"""

import datetime as dt
import os
import threading
from pathlib import Path

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.responses import FileResponse

import aufgaben_bilder
import gedaechtnis
import hintergrund
import ki
import lernen
import mail_anhaenge
import mail_quelle
import pendenzen
import profil
import trends
import zustaendigkeit
from web.gemeinsam import AUFTRAEGE, DATEIEN, DOWNLOADS, XLSX, auftrag_starten, datei_antwort, fehler, outlook, sauber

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


def ki_info_kurz(info):
    """Eine Zeile unter der Antwort im Chat, ohne Fachwörter."""
    if not info or "modell" not in info:
        return ""
    return f"Von der KI geschrieben, {max(1, round(info.get('sekunden', 0)))} s." + (" Fürs gründliche Modell war zu wenig Speicher frei." if "passt nicht" in info.get("hinweis", "") else "")


def _fuer_mich(aufgaben):
    """Nur Aufgaben meiner PMs (Profil) und solche ohne PM. Ohne Auswahl im Profil: alle."""
    pms = profil.meine_pms()
    return [a for a in aufgaben if not pms or not a.get("pm") or a["pm"] in pms]


# Bereiche, bei denen zuerst eine Antwort gefragt ist – sonst kommt zuerst, was mit den Anhängen zu tun ist
ANTWORT_ZUERST = ("Mails beantworten", "WEP", "Reklamation", "Bestellung")
BEREICH_TOOL = {"Artikel eröffnen": ("artikel", "Artikel eröffnen"), "Preise einlesen / ändern": ("preisliste", "Preisliste umwandeln"), "Präsentation": ("praesentation", "Präsentation erstellen")}


def _abnehmen(a, aus_anhaengen):
    """«Das kann ich dir abnehmen»: Knöpfe zu einer Aufgabe, das Naheliegendste zuerst. Der Chat führt sie aus: [{name, werkzeug, nrs | werte}]"""
    erg, kachel = list(aus_anhaengen), a.get("kachel")
    if not erg and kachel in BEREICH_TOOL:
        key, name = BEREICH_TOOL[kachel]
        erg.append({"werkzeug": key, "name": name, "werte": {}})
    if a.get("mail_id"):
        antwort = {"werkzeug": "antwort", "name": "Antwort vorschlagen", "werte": {"mail": a["mail_id"]}}
        erg = [antwort, *erg[:2]] if kachel in ANTWORT_ZUERST else [*erg[:3], antwort]
    if a.get("quelle") == "mpt" and a.get("pm"):
        d, vorname = a.get("details") or {}, a["pm"].split()[0]
        frist = f", fällig am {dt.date.fromisoformat(a['frist']):%d.%m.%Y}" if a.get("frist") else ""
        was = " ".join(x for x in (f"«{d['name']}»" if d.get("name") else a["text"], f"({d['budget']})" if d.get("budget") else "") if x)
        erg.append({"werkzeug": "frei", "name": f"Erinnerung an {vorname} schreiben",
                    "werte": {"text": f"Schreib {vorname} (Product Manager in meinem Team, per Du) eine kurze, freundliche Nachricht: Im MPT muss {was} noch ausgefüllt werden{frist}."}})
    return erg


def _mit_anhaengen(aufgaben):
    """Zu jeder Aufgabe: Anhänge der Mail (frisch gelesen mit Zusammenfassung, sonst was gespeichert ist), worum es in der Mail geht, und was der Chat abnehmen kann."""
    from web import r_mail                       # erst hier: r_mail braucht selbst Teile aus diesem Modul
    for a in aufgaben:
        aus_anhaengen = []
        if a.get("mail_id"):
            a["anhaenge"] = mail_anhaenge.fuer_anzeige(a["mail_id"], a.get("anhaenge"))
            a["inhalt"] = (r_mail.Z["einordnung"].get(a["mail_id"]) or {}).get("zusammenfassung") or ""
            aus_anhaengen = mail_anhaenge.aktionen(a["anhaenge"])
        a["aktionen"] = _abnehmen(a, aus_anhaengen)
    return aufgaben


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
    AUFTRAEGE.get(auftrag_id).abbrechen()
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
    """Was die Oberfläche beim Start braucht (auch für die Zahlen in der Kopfzeile)."""
    offen, p = _fuer_mich(pendenzen.offene_aufgaben()), profil.aktuell()
    neues = trends.fuer_start(p["id"], profil.meine_pms(p), 0)
    return {"trends": {"an": neues["an"], "neu": neues["neu"]}, "name": profil.name(p), "outlook": mail_quelle.outlook_vorhanden(),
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
    offen = _mit_anhaengen(_fuer_mich(pendenzen.offene_aufgaben()))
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
    from web import r_mail
    p = profil.aktuell()
    return sauber({"trends": trends.fuer_start(p["id"], profil.meine_pms(p)), "name": profil.name(p), "heute_faellig": heute_faellig,
                   "ueberfaellig": sum(1 for a in offen if a["gruppe"] == "Überfällig"),
                   "erledigt_heute": pendenzen.heute_erledigt(),
                   "mails_dran": mails_dran, "warten": pendenzen.warten_auf_antwort(anzahl=60), "woche": woche,
                   "pm_farben": pm_farben(), "hintergrund": hintergrund.status_text(), "offen": len(offen),
                   "pms": [p["name"] for p in pendenzen.pms()], "kacheln": pendenzen.KACHELN,
                   "outlook": mail_quelle.outlook_vorhanden(), "beispiel_hersteller": zustaendigkeit.beispiel_hersteller(),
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
    liste = trends.zu_aufgaben(_mit_anhaengen([dict(a, bilder=bilder.get(a["id"], [])) for a in pendenzen.offene_aufgaben()]))
    return sauber({"aufgaben": liste, "anhaenge_stand": mail_anhaenge.stand(), "erledigt_heute": pendenzen.heute_erledigt(), "pms": pendenzen.pms(), "pm_farben": pm_farben(),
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
    return sauber(trends.zu_aufgaben([dict(a, bilder=bilder.get(a["id"], [])) for a in pendenzen.erledigte_aufgaben()]))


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
    return sauber({"status": status, "frei_gb": ki.freier_ram_gb(), "letzter": ki.letzter_aufruf(), "lage": ki.lage(),
                   "letzter_text": ki_info_text(ki.letzter_aufruf()), "einstellungen": ki.einstellungen(),
                   "modelle": ki.modelle(status), "empfohlen": ki.MODELLE, "alle": [{"name": m, "gb": gb} for m, gb in ki.chat_modelle(status)],
                   "aufgaben": {k: v[0] for k, v in ki.AUFGABEN.items()}, "cpu_kerne": os.cpu_count() or 4})


@router.get("/ki/stand")
def ki_stand():
    """Für die Anzeige oben rechts. Sagt der KI zugleich, dass das Tool offen ist: Sie bleibt dann wach."""
    ki.herzschlag()
    return sauber(ki.lage())


@router.post("/ki/wecken")
def ki_wecken():
    ki.herzschlag()
    ki.wecken()
    return sauber(ki.lage())


@router.post("/ki/schlafen")
def ki_schlafen():
    ki.schlafen()
    ki.status(frisch=True)
    return sauber(ki.lage())


@router.post("/ki/einstellungen")
def ki_einstellungen(d: dict = Body(...)):
    alt = ki.einstellungen()
    neu = dict(alt, **{k: v for k, v in d.items() if k in alt})
    ki.einstellungen_speichern(neu)
    if neu["wach"] and not alt["wach"]:
        ki.herzschlag()
        ki.wecken()
    elif alt["wach"] and not neu["wach"]:
        ki.schlafen()
    return ki.einstellungen()


@router.post("/ki/entladen")
def ki_entladen():
    return {"entladen": ki.schlafen()}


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
#  Mails für den Chat (web/r_chat.py)
# -----------------------------------------------------------------------------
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
