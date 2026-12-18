"""
web/r_trends.py – Trend-Radar: Einträge, Themen im Aufwind, Quellen, Aktualisieren, Vormerken beim PM.
"""

import datetime as dt
import json
import threading

from fastapi import APIRouter, Body

import pendenzen
import trends
import zustaendigkeit
from web.gemeinsam import fehler, sauber
from web.r_start import pm_farben

router = APIRouter(prefix="/api/trends")


@router.get("")
def zustand(tage: int = 60):
    e = trends.einstellungen()
    liste = trends.eintraege(tage) if e["an"] else []
    letzte = trends.letzter_lauf()
    woche = (dt.datetime.now() - dt.timedelta(days=7)).isoformat()
    pro_pm = {}
    for x in liste:
        if x["status"] == "neu" and x["pm"]:
            pro_pm[x["pm"]] = pro_pm.get(x["pm"], 0) + 1
    return sauber({
        "einstellungen": e, "laeuft": trends.STAND["laeuft"], "stand_text": trends.STAND["text"],
        "fehler": trends.STAND["fehler"] or (json.loads(letzte["fehler"]) if letzte and letzte["fehler"] else {}),
        "letzte": letzte["zeit"] if letzte else None, "eintraege": liste,
        "themen": [{"thema": t, "jetzt": n, "vorher": v, "prozent": p} for t, n, v, p in trends.themen_im_aufwind()] if e["an"] else [],
        "kennzahlen": {"neu_woche": sum(1 for x in liste if x["datum"] >= woche),
                       "matter": sum(1 for x in liste if x["quelle"] == "matter"),
                       "neue_hersteller": sum(1 for x in liste if not x["bei_uns"] and x["hersteller"]),
                       "vorgemerkt": sum(1 for x in liste if x["status"] == "vorgemerkt")},
        "pro_pm": pro_pm, "pms": [p["name"] for p in pendenzen.pms()], "pm_farben": pm_farben(),
        "zustaendigkeiten": zustaendigkeit.anzahl(), "themen_liste": list(trends.THEMEN)})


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
    e = trends.einstellungen_setzen(**d)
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


@router.post("/{eintrag_id}/vormerken")
def vormerken(eintrag_id: str, d: dict = Body(default={})):
    pm = trends.vormerken(eintrag_id, d.get("pm"))
    if pm is None and not d.get("pm"):
        return {"pm": None}
    return {"pm": pm}


@router.post("/{eintrag_id}/status")
def status(eintrag_id: str, d: dict = Body(...)):
    if d.get("status") not in ("neu", "verworfen", "vorgemerkt"):
        fehler("Unbekannter Status.")
    trends.status_setzen(eintrag_id, d["status"])
    return {"ok": True}
