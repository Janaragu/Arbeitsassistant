"""
web/r_pdf.py – PDF erstellen aus Text, Tabellen, Bildern und fertigen Dateien; Vorschau und Download für alle Werkzeuge,
die ein PDF anbieten (Preisvergleich, Preisliste, Aufgaben, Tabelle, Assistent).
"""

import re

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

import kern
import profil
import zeichnung
from web.gemeinsam import DATEIEN, Ablage, datei_antwort, fehler, sauber

router = APIRouter(prefix="/api/pdf")
PDFS = Ablage(20)


def pdf_ablegen(r, name):
    """Ergebnis eines Berichts merken: {"token", "name", "seiten", "pruefung", "hinweise"}"""
    name = " ".join(re.sub(r'[\\/:*?"<>|]+', " ", name).split())[:100].removesuffix(".pdf") + ".pdf"
    return sauber({"token": PDFS.neu({"pdf": r["pdf"], "name": name}), "name": name, "seiten": r["seiten"], "masse": zeichnung.masse(r["pdf"]), "hinweise": r.get("hinweise") or [], "pruefung": r.get("pruefung")})


@router.post("/baustein")
async def baustein(datei: UploadFile = File(...)):
    import pdf_bauen
    inhalt, name = await datei.read(), datei.filename or "datei"
    try:
        b = await run_in_threadpool(pdf_bauen.einlesen, name, inhalt)
    except kern.LeseFehler as f:
        fehler(str(f))
    return sauber({"id": DATEIEN.neu(b), "name": name, "art": b["art"], "info": b["info"], "seiten": b.get("seiten"), "genau": b.get("genau"), "hinweise": b.get("hinweise") or [],
                   "text": b.get("text") if b["art"] == "text" else None})


@router.post("/bauen")
def bauen(d: dict = Body(...)):
    import pdf_bauen
    teile = []
    for b in d.get("bausteine") or []:
        basis = DATEIEN.get(b["id"]) if b.get("id") else {}
        x = {**basis, **{k: v for k, v in b.items() if k in ("art", "titel", "text", "seitenwahl", "diagramm", "wie_excel")}}
        if x.get("art") == "text" and not (x.get("text") or "").strip():
            continue
        teile.append(x)
    o = d.get("optionen") or {}
    stil = {**profil.stil(), "quer": {"hoch": False, "quer": True}.get(o.get("format")), **{k: o[k] for k in ("groesse", "seitenzahl", "fusszeile") if o.get(k) not in (None, "")}}
    try:
        r = pdf_bauen.bauen(d.get("titel") or "", d.get("unter") or "", teile, stil)
    except ValueError as f:
        fehler(str(f))
    name = d.get("name") or d.get("titel") or (teile[0].get("name") if teile else "") or "Dokument"
    return pdf_ablegen(r, re.sub(r"\.(xls[xm]?|csv|pdf|docx?|pptx?|png|jpe?g|webp|txt|md)$", "", name, flags=re.I))


@router.post("/text")
def text(d: dict = Body(...)):
    """Antwort des Assistenten oder Notiz als PDF."""
    import berichte
    inhalt = re.sub(r":(gray|grey|orange|red|green|blue)(-badge)?\[([^\]]*)\]", r"\3", d.get("text") or "")
    if not inhalt.strip():
        fehler("Da steht noch nichts, das ins PDF kommt.")
    titel = (d.get("titel") or "").strip()
    return pdf_ablegen(berichte.text(inhalt, titel, d.get("unter") or "", profil.stil()), titel or "Notiz")


@router.get("/bild/{token}/{nr}")
def bild(token: str, nr: int, b: int = 700):
    e = PDFS.get(token)
    speicher = e.setdefault("png", {})
    b = max(160, min(2000, b))
    if (nr, b) not in speicher:
        liste = zeichnung.bilder(e["pdf"], b, [nr])
        if not liste:
            fehler("Diese Seite gibt es nicht.", 404)
        speicher[(nr, b)] = liste[0]
    return Response(speicher[(nr, b)], media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/datei/{token}")
def datei(token: str):
    e = PDFS.get(token)
    return datei_antwort(e["pdf"], e["name"], "application/pdf")
