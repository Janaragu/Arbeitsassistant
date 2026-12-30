"""
web/r_trends.py – Trends: Einträge, Themen im Aufwind, Quellen, Aktualisieren, Vormerken beim PM.
"""

import datetime as dt
import json
import threading

from fastapi import APIRouter, Body
from fastapi.responses import FileResponse

import pendenzen
import profil
import trend_bilder
import trend_regeln
import trends
import zustaendigkeit
from web.gemeinsam import fehler, sauber
from web.r_start import pm_farben

router = APIRouter(prefix="/api/trends")


@router.get("")
def zustand(tage: int = 60):
    e = trends.einstellungen()
    if e["an"]:
        trends.bereit()
    alle = trends.eintraege(tage, alle_status=True) if e["an"] else []           # auch ausgeblendete, die stehen in einem eigenen Reiter
    liste = [x for x in alle if x["status"] != "verworfen"]
    letzte = trends.letzter_lauf()
    woche = (dt.datetime.now() - dt.timedelta(days=7)).isoformat()
    pro_pm = {}
    for x in liste:
        if x["status"] == "neu" and x["pm"]:
            pro_pm[x["pm"]] = pro_pm.get(x["pm"], 0) + 1
    unsere = [x for x in liste if x["pm"]]
    return sauber({
        "einstellungen": e, "laeuft": trends.STAND["laeuft"], "stand_text": trends.STAND["text"], "bilder_offen": trends.bilder_starten(),
        "fehler": trends.STAND["fehler"] or (json.loads(letzte["fehler"]) if letzte and letzte["fehler"] else {}),
        "letzte": letzte["zeit"] if letzte else None, "eintraege": alle, "gesehen": trends.zuletzt_gesehen(profil.aktuell()["id"]), "meine_pms": profil.meine_pms(),
        "themen": [{"thema": t, "jetzt": n, "vorher": v, "prozent": p} for t, n, v, p in trends.themen_im_aufwind()] if e["an"] else [],
        "kennzahlen": {"neu_woche": sum(1 for x in unsere if x["datum"] >= woche),
                       "bei_uns": sum(1 for x in unsere if x["bei_uns"]),
                       "neue_hersteller": sum(1 for x in unsere if not x["bei_uns"]),
                       "vorgemerkt": sum(1 for x in liste if x["status"] == "vorgemerkt")},
        "pro_pm": pro_pm, "ohne_pm": len(liste) - len(unsere), "pms": [p["name"] for p in pendenzen.pms()], "pm_farben": pm_farben(),
        "zustaendigkeiten": zustaendigkeit.anzahl(), "themen_liste": list(trends.THEMEN),
        "themen_pm": trend_regeln.thema_pms(), "unbekannte_kuerzel": list(zustaendigkeit.unbekannte_kuerzel()) if zustaendigkeit.anzahl() else []})


@router.get("/bild/{eintrag_id}")
def bild(eintrag_id: str, klein: bool = False):
    """Das Bild zum Artikel, von diesem Laptop. Die Adresse enthält eine Prüfzahl, darum darf der Browser es behalten."""
    p = trend_bilder.datei(eintrag_id, klein)
    if p is None:
        trends.bild_vergessen(eintrag_id)
        fehler("Dieses Bild ist nicht mehr da.", 404)
    return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.post("/gesehen")
def gesehen():
    """Die Seite ist offen: Die Zahl in der Kopfzeile zählt ab jetzt neu."""
    trends.gesehen_merken(profil.aktuell()["id"])
    return {"ok": True}


@router.post("/thema")
def thema(d: dict = Body(...)):
    """Wer betreut dieses Thema? pm "" = automatisch nach deiner Liste, "-" = niemand."""
    if d.get("thema") not in trends.THEMEN:
        fehler("Dieses Thema gibt es nicht.")
    trends.thema_pm_setzen(d["thema"], d.get("pm") or None)
    return sauber(trend_regeln.thema_pms())


@router.post("/einstellungen")
def einstellungen(d: dict = Body(...)):
    if "feeds" in d:
        feeds = []
        for f in d["feeds"]:
            url = (f.get("url") or "").strip()
            if not url:
                continue
            if not url.startswith("https://"):
                fehler(f"Bitte nur https-Adressen verwenden: {url}")
            feeds.append({"name": (f.get("name") or url.split('/')[2]).strip()[:60], "url": url,
                          "region": f.get("region") if f.get("region") in ("Schweiz", "Europa", "Welt") else "Welt",
                          "an": bool(f.get("an", True))})
        d["feeds"] = feeds
    if "ausblenden" in d:
        d["ausblenden"] = list(dict.fromkeys(w.strip() for w in d["ausblenden"] if len(w.strip()) >= 3))[:100]
    e = trends.einstellungen_setzen(**d)
    if "ausblenden" in d:
        trends.neu_einordnen()
    if d.get("an") and not trends.letzter_lauf():          # beim ersten Einschalten gleich einmal lesen
        aktualisieren()
    return sauber(e)


@router.post("/aktualisieren")
def aktualisieren():
    if not trends.STAND["laeuft"]:
        trends.STAND["laeuft"] = True
        threading.Thread(target=trends.aktualisieren, name="trends-jetzt", daemon=True).start()
    return {"ok": True}


@router.post("/standard_feeds")
def standard_feeds():
    return sauber(trends.einstellungen_setzen(feeds=trends.FEEDS_STANDARD))


@router.post("/{eintrag_id}/pm")
def pm(eintrag_id: str, d: dict = Body(...)):
    return {"thema": trends.pm_setzen(eintrag_id, d.get("pm") or None)}


@router.post("/{eintrag_id}/vormerken")
def vormerken(eintrag_id: str, d: dict = Body(default={})):
    return {"pm": trends.vormerken(eintrag_id, d.get("pm"))}


@router.post("/{eintrag_id}/status")
def status(eintrag_id: str, d: dict = Body(...)):
    if d.get("status") not in ("neu", "verworfen", "vorgemerkt"):
        fehler("Unbekannter Status.")
    trends.status_setzen(eintrag_id, d["status"])
    return {"ok": True}
