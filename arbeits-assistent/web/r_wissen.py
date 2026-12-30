"""
web/r_wissen.py – «Dokumente fragen»: eigene Dokumente lokal durchsuchen und fragen (RAG), Dokumente
hinzufügen, einlesen (im Hintergrund), Ordner wählen, entfernen.
"""

import os
import re
from pathlib import Path

from fastapi import APIRouter, Body, File, UploadFile

import ki
import lernen
import wissen
from web.gemeinsam import auftrag_starten, fehler, sauber

router = APIRouter(prefix="/api/wissen")
W = {"auftrag": None}


def einlesen_starten():
    a = W["auftrag"]
    if not (a and a.laeuft):
        W["auftrag"] = wissen.EinleseAuftrag().starten()
    return W["auftrag"]


def _auftrag_json():
    a = W["auftrag"]
    if not a:
        return None
    if a.laeuft:
        s = a.stand
        return {"laeuft": True, "anteil": ((s["nr"] - 1) / s["von"]) if s["von"] else 0,
                "text": f"Lese ein: {s['datei']} ({s['nr']}/{s['von']}) {s['teil']}"}
    return {"laeuft": False, "fehler": a.fehler, "ergebnis": a.ergebnis}


def _treffer_json(t, frage, laenge=600):
    return {"id": t.get("id"), "quelle": wissen.quelle_text(t), "art": t.get("art"), "pfad": t.get("pfad"),
            "ausschnitt": wissen.ausschnitt(t["text"], frage, laenge)}


@router.get("")
def zustand():
    modell = wissen.einbettungsmodell()
    try:
        ordner = str(wissen.ordner())
    except OSError as f:
        ordner = f"Ordner nicht verfügbar: {f}"
    zahlen = wissen.kennzahlen()
    mit_bedeutung = ki.einbettung_verfuegbar(modell)
    return sauber({"kennzahlen": zahlen, "modell": modell, "mit_bedeutung": mit_bedeutung,
                   "suche": "Wort + Sinn" if mit_bedeutung and zahlen["mit_vektor"] else "Wortsuche",
                   "ordner": ordner, "eigener_ordner": lernen.wert("wissen_ordner"),
                   "standard_ordner": str(wissen.STANDARD_ORDNER), "endungen": sorted(wissen.ENDUNGEN),
                   "dokumente": wissen.dokumente(), "beispiele": wissen.beispiele(), "auftrag": _auftrag_json()})


def antwort_json(frage, erg):
    """Antwort aus wissen.antworten für die Oberfläche (Seite «Dokumente fragen» und Chat)."""
    quellen_ids = [q.get("id") for q in erg["quellen"]]
    antwort = erg["antwort"] if len(erg["quellen"]) > 1 else re.sub(r"\s*\[\d{1,2}\]", "", erg["antwort"])          # nur eine Quelle: Die Nummer sagt nichts
    return {"frage": frage, "nur_suchen": False, "art": erg["art"], "antwort": antwort, "gefunden": erg["gefunden"], "ki": erg["ki"], "hinweis": erg["hinweis"],
            "zweifel": erg["zweifel"], "tabelle": erg["tabelle"], "quellen": [_treffer_json(t, frage) for t in erg["quellen"]],
            "weitere": [_treffer_json(t, frage, 300) for t in erg["treffer"] if t.get("id") not in quellen_ids]}


def mitlesen(auftrag, frage):
    """beim_text für wissen.antworten: Stellen und Text bisher in den Auftrag legen."""
    stand = {}

    def f(text, treffer):
        if "stellen" not in stand:
            stand["stellen"] = [_treffer_json(t, frage) for t in treffer[:3]]
        auftrag.zwischen = {"text": text.replace("ß", "ss"), "stellen": stand["stellen"]}
    return f


@router.post("/fragen")
def fragen(d: dict = Body(...)):
    frage = (d.get("frage") or "").strip()
    if not frage:
        fehler("Bitte eine Frage eingeben.")
    if d.get("nur_suchen"):
        return sauber({"laeuft": False, "ergebnis": {"frage": frage, "nur_suchen": True, "treffer": [_treffer_json(t, frage) for t in wissen.suchen(frage, 8)]}})
    return auftrag_starten(lambda auftrag: antwort_json(frage, wissen.antworten(frage, beim_text=mitlesen(auftrag, frage), griff=auftrag))).json()


@router.post("/hochladen")
async def hochladen(dateien: list[UploadFile] = File(...)):
    for f in dateien:
        wissen.datei_speichern(f.filename, await f.read())
    einlesen_starten()
    return {"ok": True}


@router.post("/einlesen")
def einlesen():
    einlesen_starten()
    return _auftrag_json()


@router.get("/auftrag")
def auftrag():
    return sauber(_auftrag_json())


@router.post("/abbrechen")
def abbrechen():
    if W["auftrag"]:
        W["auftrag"].abbrechen()
    return {"ok": True}


@router.post("/ordner")
def ordner_setzen(d: dict = Body(...)):
    pfad = (d.get("pfad") or "").strip()
    if pfad and not Path(pfad).is_dir():
        fehler("Diesen Ordner gibt es nicht.")
    wissen.ordner_setzen(pfad)
    return {"ok": True}


@router.post("/ordner_oeffnen")
def ordner_oeffnen():
    return {"ok": bool(wissen.ordner_oeffnen())}


@router.post("/datei_oeffnen")
def datei_oeffnen(d: dict = Body(...)):
    pfad = d.get("pfad") or ""
    bekannt = {x["pfad"] for x in wissen.dokumente()}
    if pfad not in bekannt:                       # nur eingelesene Dokumente öffnen
        fehler("Unbekannte Datei.")
    try:
        os.startfile(pfad)  # noqa: S606 – lokale Datei im Wissens-Ordner
    except (AttributeError, OSError) as f:
        fehler(f"Datei nicht zu öffnen: {f}")
    return {"ok": True}


@router.delete("/dokument/{dok_id}")
def entfernen(dok_id: int):
    return {"geloescht": bool(wissen.dokument_entfernen(dok_id))}
