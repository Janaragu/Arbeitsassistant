"""
web/r_profil.py – persönliche Profile: auswählen, anlegen, einstellen, Logo und Hintergrundbild
"""

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

import profil
import schrift
from web.gemeinsam import fehler, sauber

router = APIRouter(prefix="/api/profile")


def _antwort():
    p = profil.aktuell()
    return sauber({"aktiv": p["id"], "profile": [{"id": x["id"], "name": x["name"], "rolle": x["rolle"], "akzent": x["einstellungen"]["aussehen"]["akzent"], "zuletzt": x["zuletzt"]} for x in profil.alle()],
                   "einstellungen": p["einstellungen"], "name": p["name"], "rolle": p["rolle"], "logo": p["logo"], "bild": p["bild"], "rollen": profil.ROLLEN, "farben": profil.FARBEN,
                   "standard": profil.STANDARD, "geaendert": p["zuletzt"]})


@router.get("")
def zustand():
    return _antwort()


@router.get("/schriften")
def schriften():
    """Schriften für PowerPoint: gängige und die Firmenschrift, sofern sie auf diesem Laptop installiert sind."""
    return [f for f in ("Segoe UI", "Fellix", "Aptos", "Calibri", "Arial", "Verdana", "Tahoma", "Inter", "Carlito") if schrift.vorhanden(f)]


@router.post("")
def anlegen(d: dict = Body(...)):
    try:
        p = profil.anlegen(d.get("name"), d.get("rolle") or "pma", d.get("einstellungen"))
    except ValueError as f:
        fehler(str(f))
    return {"id": p["id"]}


@router.post("/{pid}")
def aendern(pid: str, d: dict = Body(...)):
    try:
        profil.aendern(pid, d.get("name"), d.get("rolle"), d.get("einstellungen"), bool(d.get("ersetzen")))
    except KeyError:
        fehler("Dieses Profil gibt es nicht mehr.", 404)
    return _antwort()


@router.delete("/{pid}")
def loeschen(pid: str):
    try:
        profil.loeschen(pid)
    except ValueError as f:
        fehler(str(f))
    return {"ok": True}


@router.post("/{pid}/bild/{art}")
async def bild_speichern(pid: str, art: str, datei: UploadFile = File(...)):
    try:
        await run_in_threadpool(profil.bild_speichern, pid, art, await datei.read())
    except ValueError as f:
        fehler(str(f))
    except KeyError:
        fehler("Dieses Profil gibt es nicht mehr.", 404)
    return {"ok": True}


@router.delete("/{pid}/bild/{art}")
def bild_loeschen(pid: str, art: str):
    profil.bild_loeschen(pid, art)
    return {"ok": True}


@router.get("/{pid}/bild/{art}")
def bild(pid: str, art: str):
    p = profil.bild_pfad(pid, art)
    if not p:
        fehler("Hier ist kein Bild hinterlegt.", 404)
    return FileResponse(p, headers={"Cache-Control": "private, max-age=60"})
