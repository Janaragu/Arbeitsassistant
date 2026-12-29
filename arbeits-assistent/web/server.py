"""
web/server.py – Arbeits-Assistent als Website (lokal)

Start:  start.bat  (oder: python -m uvicorn web.server:app --host 127.0.0.1 --port 8502)
Dann im Browser: http://localhost:8502

Läuft nur auf diesem Laptop (127.0.0.1) – von anderen Geräten nicht erreichbar. Die Oberfläche ist eine
fertig gebaute React-App (web/dist); die ganze Logik (Outlook, KI, Preislisten …) sind die bestehenden
Python-Module, genau wie im alten Streamlit-Tool.
"""

import sys
from pathlib import Path

ORDNER = Path(__file__).resolve().parent.parent
if str(ORDNER) not in sys.path:                 # damit «import pendenzen» usw. auch so gestartet klappt
    sys.path.insert(0, str(ORDNER))

from contextlib import asynccontextmanager  # noqa: E402

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import hintergrund  # noqa: E402
import trends  # noqa: E402
from web import r_mail, r_mpt, r_navision, r_start, r_tabelle, r_trends, r_werkzeuge, r_wissen  # noqa: E402

DIST = Path(__file__).resolve().parent / "dist"


@asynccontextmanager
async def lebenszyklus(app):
    if hintergrund.einstellungen()["an"]:        # Mails automatisch prüfen, falls eingeschaltet
        hintergrund.starten()
    if trends.einstellungen()["an"]:             # Trend-Radar täglich aktualisieren, falls eingeschaltet
        trends.dienst_starten()
    yield


app = FastAPI(title="Arbeits-Assistent", docs_url=None, redoc_url=None, lifespan=lebenszyklus)
for r in (r_start.router, r_mail.router, r_werkzeuge.router, r_navision.router, r_wissen.router, r_trends.router, r_mpt.router, r_tabelle.router):
    app.include_router(r)


@app.exception_handler(Exception)
async def unerwartet(request: Request, fehler: Exception):
    """Unerwartete Fehler als verständliche Meldung statt «Internal Server Error»."""
    return JSONResponse(status_code=500, content={"detail": f"Unerwarteter Fehler: {fehler}"})


if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{pfad:path}", include_in_schema=False)
def oberflaeche(pfad: str):
    """Alles, was nicht /api ist, ist die React-Oberfläche (eine Seite, das Menü wechselt im Browser)."""
    if pfad.startswith("api/"):
        return JSONResponse(status_code=404, content={"detail": "Unbekannte Adresse"})
    datei = (DIST / pfad).resolve()
    if pfad and datei.is_file() and DIST in datei.parents:
        return FileResponse(datei)
    index = DIST / "index.html"
    if not index.exists():
        return JSONResponse(status_code=503, content={"detail": "Die Oberfläche fehlt (web/dist). Bitte neu ziehen."})
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
