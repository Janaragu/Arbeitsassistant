"""
web/r_tabelle.py – Tabelle aus einer Mail einfügen (Strg+V) und als Excel herunterladen.
"""

from fastapi import APIRouter, Body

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
    name = (d.get("dateiname") or "Tabelle aus Mail").strip().removesuffix(".xlsx") or "Tabelle aus Mail"
    return datei_antwort(tabelle_einfuegen.excel(tabellen), f"{name}.xlsx", XLSX)
