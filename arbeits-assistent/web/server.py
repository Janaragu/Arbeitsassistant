"""
web/server.py – Arbeits-Assistent als Website (lokal)

Start:  start.bat  (oder: python -m uvicorn web.server:app --host 127.0.0.1 --port 8502)
Dann im Browser: http://localhost:8502

Läuft nur auf diesem Laptop (127.0.0.1) – von anderen Geräten nicht erreichbar. Die Oberfläche ist eine
fertig gebaute React-App (web/dist); die ganze Logik (Outlook, KI, Preislisten …) sind die bestehenden
Python-Module, genau wie im alten Streamlit-Tool.
"""

import mimetypes
import os
import sys
import threading
import time
from pathlib import Path

ORDNER = Path(__file__).resolve().parent.parent
if str(ORDNER) not in sys.path:                 # damit «import pendenzen» usw. auch so gestartet klappt
    sys.path.insert(0, str(ORDNER))

from contextlib import asynccontextmanager  # noqa: E402

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from starlette.middleware.gzip import GZipMiddleware  # noqa: E402

import faul  # noqa: E402
import hintergrund  # noqa: E402
import ki  # noqa: E402
import profil  # noqa: E402
import trends  # noqa: E402
from web import r_chat, r_folien, r_mail, r_mpt, r_navision, r_pdf, r_profil, r_start, r_tabelle, r_trends, r_werkzeuge, r_wissen  # noqa: E402

DIST = Path(__file__).resolve().parent / "dist"
mimetypes.add_type("text/javascript", ".js")                    # auf manchen Windows-Laptops falsch eingetragen
mimetypes.add_type("font/woff2", ".woff2")


def _browser_oeffnen():
    """Den Browser genau dann öffnen, wenn der Server antwortet (start.bat setzt dafür ARBEITS_ASSISTENT_BROWSER)."""
    import socket
    import webbrowser
    adresse = os.environ.get("ARBEITS_ASSISTENT_BROWSER") or ""
    if not adresse:
        return

    def lauf():
        for _ in range(150):
            with socket.socket() as s:
                s.settimeout(0.3)
                if s.connect_ex(("127.0.0.1", int(adresse.rsplit(":", 1)[-1]))) == 0:
                    webbrowser.open(adresse)
                    return
            time.sleep(0.1)
    threading.Thread(target=lauf, name="browser", daemon=True).start()


def _schriften():
    import schrift
    schrift.verzeichnis()


def _dokumente():
    """Dokumente, die noch mit dem alten Leser eingelesen sind (Tabellen gingen verloren), in Ruhe neu einlesen."""
    import wissen
    if wissen.veraltet():
        r_wissen.einlesen_starten()


def _fenster_zu():
    """Windows: Wer das schwarze Fenster schliesst, beendet das Tool ohne Vorwarnung. Dann bleiben noch wenige Sekunden, um den Speicher der KI freizugeben."""
    global _BEIM_SCHLIESSEN
    if os.name != "nt":
        return
    try:
        import ctypes

        @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
        def handler(ereignis):
            if ereignis in (2, 5, 6):                # Fenster zu, Abmelden, Herunterfahren
                ki.beenden()
            return 0                                 # danach wie gewohnt weiter
        if ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, 1):
            _BEIM_SCHLIESSEN = handler               # merken, sonst räumt Python ihn weg
    except Exception:  # noqa: BLE001 – nur eine Hilfe, das Tool läuft auch ohne
        pass


_BEIM_SCHLIESSEN = None


@asynccontextmanager
async def lebenszyklus(app):
    _browser_oeffnen()
    _fenster_zu()
    faul.vorwaermen(["numpy", "pandas", "pdfplumber", "pypdfium2", "pptx", "reportlab.pdfgen.canvas", "folien", "dokument", "jahresgespraech_generator"], [_schriften, _dokumente])
    if hintergrund.einstellungen()["an"]:        # Mails automatisch prüfen, falls eingeschaltet
        hintergrund.starten()
    if trends.einstellungen()["an"]:             # Trend-Radar täglich aktualisieren, falls eingeschaltet
        trends.dienst_starten()
    yield
    ki.beenden()                                 # Arbeitsspeicher freigeben


class ProfilMitgeben:
    """Kopfzeile X-Profil: welche Person fragt. Gilt nur für diese eine Anfrage."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        wert = next((v.decode("latin-1") for k, v in scope["headers"] if k == b"x-profil"), None)
        marke = profil.AKTUELL.set(wert)
        try:
            await self.app(scope, receive, send)
        finally:
            profil.AKTUELL.reset(marke)


class Dauerhaft(StaticFiles):
    """Dateien mit Prüfsumme im Namen ändern sich nie: Der Browser fragt nicht jedes Mal nach."""

    async def get_response(self, path, scope):
        antwort = await super().get_response(path, scope)
        if antwort.status_code == 200:
            antwort.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return antwort


app = FastAPI(title="Arbeits-Assistent", docs_url=None, redoc_url=None, lifespan=lebenszyklus)
app.add_middleware(ProfilMitgeben)
app.add_middleware(GZipMiddleware, minimum_size=1500, compresslevel=5)
for r in (r_start.router, r_chat.router, r_mail.router, r_werkzeuge.router, r_folien.router, r_pdf.router, r_profil.router, r_navision.router, r_wissen.router, r_trends.router, r_mpt.router, r_tabelle.router):
    app.include_router(r)


@app.exception_handler(Exception)
async def unerwartet(request: Request, fehler: Exception):
    """Unerwartete Fehler als verständliche Meldung statt «Internal Server Error»."""
    return JSONResponse(status_code=500, content={"detail": f"Unerwarteter Fehler: {fehler}"})


if (DIST / "assets").exists():
    app.mount("/assets", Dauerhaft(directory=DIST / "assets"), name="assets")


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
