"""
web/r_tabelle.py – Tabelle aus einer Mail oder einem Screenshot einfügen (Strg+V) und als Excel herunterladen.
"""

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.concurrency import run_in_threadpool

import profil
import tabelle_einfuegen
from web.gemeinsam import XLSX, datei_antwort, fehler

router = APIRouter(prefix="/api/einfuegen")


@router.post("/lesen")
def lesen(d: dict = Body(...)):
    html, text = d.get("html") or "", d.get("text") or ""
    if len(html) + len(text) > 20_000_000:
        fehler("Die eingefügte Tabelle ist zu gross.")
    ergebnis = tabelle_einfuegen.lesen(html, text)
    if not ergebnis["tabellen"]:
        fehler("Keine Tabelle erkannt. Tipp: In der Mail die ganze Tabelle markieren (inkl. Überschriften), "
               "Strg + C und hier Strg + V.")
    return ergebnis


@router.post("/bild")
async def bild(dateien: list[UploadFile] = File(...)):
    """Screenshots einer Tabelle lesen. Gleiche Form wie /lesen, dazu «gelb»: [Zeile, Spalte] unsicher gelesener Zellen (Zeile 0 = erste Zeile im Bild)."""
    import bild_tabelle
    import mpt
    inhalte = [x for f in dateien[:12] if (x := await f.read())]
    if sum(map(len, inhalte)) > 60_000_000:
        fehler("Die Bilder sind zusammen zu gross.")
    try:
        r = await run_in_threadpool(bild_tabelle.lesen, inhalte)
    except bild_tabelle.KeinBild as f:
        fehler(str(f))
    except mpt.KeineTexterkennung as f:
        fehler(f"Die Texterkennung geht auf diesem Laptop nicht ({f}). Kopier stattdessen die Tabelle selbst und füge sie hier ein.")
    if not r["tabellen"]:
        fehler("In diesem Bild erkenne ich keine Tabelle. Nimm einen Ausschnitt, auf dem nur die Tabelle zu sehen ist, am besten mit den Überschriften." if r["text"].strip()
               else "In diesem Bild kann ich keine Schrift lesen. Vergrössere die Ansicht und mach den Screenshot nochmals.")
    return {"quelle": "Screenshot", "bild": True, "tabellen": [{"titel": t["titel"], "zeilen": [t["spalten"], *t["zeilen"]] if t["kopf"] else t["zeilen"], "kopf": t["kopf"],
                                                               "gelb": [[i + t["kopf"], j] for i, j in t["gelb"]]} for t in r["tabellen"]]}


@router.post("/pruefen")
def pruefen(d: dict = Body(...)):
    return tabelle_einfuegen.pruefen(d.get("spalten") or [], d.get("zeilen") or [])


@router.post("/excel")
def excel(d: dict = Body(...)):
    tabellen = [t for t in d.get("tabellen") or [] if t.get("spalten")]
    if not tabellen:
        fehler("Keine Tabelle zum Speichern.")
    return datei_antwort(tabelle_einfuegen.excel(tabellen), f"{_name(d)}.xlsx", XLSX)


def _name(d):
    return (d.get("dateiname") or "Tabelle aus Mail").strip().removesuffix(".xlsx").removesuffix(".pdf") or "Tabelle aus Mail"


@router.post("/pdf")
def pdf(d: dict = Body(...)):
    import berichte
    from web.r_pdf import pdf_ablegen
    tabellen = [t for t in d.get("tabellen") or [] if t.get("spalten")]
    if not tabellen:
        fehler("Keine Tabelle zum Speichern.")
    return pdf_ablegen(berichte.tabellen([(t.get("titel") or "", t["spalten"], t["zeilen"]) for t in tabellen], _name(d), profil.stil()), _name(d))
