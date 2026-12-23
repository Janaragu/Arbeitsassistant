"""
web/r_mpt.py – MPT einlesen: Screenshot(s) oder kopierter Text -> Vorschau -> Aufgaben in «Was steht an».
Die Screenshots werden nur im Arbeitsspeicher gelesen und nicht gespeichert.
"""

from fastapi import APIRouter, Body, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool

import mpt
import pendenzen
from web.gemeinsam import fehler, sauber

router = APIRouter(prefix="/api/mpt")
MAX_BYTES = 15 * 1024 * 1024


@router.post("/lesen")
async def lesen(dateien: list[UploadFile] = File(default=[]), text: str = Form(default="")):
    bilder = []
    for f in dateien:
        inhalt = await f.read()
        if len(inhalt) > MAX_BYTES:
            fehler(f"{f.filename}: Bild ist grösser als 15 MB")
        if inhalt:
            bilder.append(inhalt)
    if not bilder and not text.strip():
        fehler("Bitte einen Screenshot einfügen oder kopierten MPT-Text einfügen.")
    try:
        ergebnis = await run_in_threadpool(mpt.lesen, bilder, text)
    except mpt.KeineTexterkennung as e:
        fehler("Die Texterkennung ist auf diesem Laptop nicht verfügbar "
               f"({e}). Tipp: Im MPT die Zeilen markieren, Strg+C, und hier als Text einfügen.")
    except OSError as e:                     # kein lesbares Bild
        fehler(f"Das Bild konnte nicht gelesen werden: {e}")
    ergebnis["pms"] = [p["name"] for p in pendenzen.pms()]
    return sauber(ergebnis)


@router.post("/uebernehmen")
def uebernehmen(zeilen: list[dict] = Body(..., embed=True)):
    return mpt.uebernehmen([z for z in zeilen if z.get("uebernehmen", True)])
