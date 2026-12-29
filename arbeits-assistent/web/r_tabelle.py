"""
web/r_tabelle.py – Tabelle aus einer Mail einfügen (Strg+V) und als Excel herunterladen.
"""

from fastapi import APIRouter, Body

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
