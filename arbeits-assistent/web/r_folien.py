"""
web/r_folien.py – Präsentation erstellen: Plan aus Excel, CSV oder Stichworten, Jahresgespräch im Formular, Vorschau als
Bild, PowerPoint und PDF herunterladen. Die Folien baut folien.py, das Jahresgespräch jahresgespraech_generator.py.
"""

import io
import re
from pathlib import Path

from fastapi import APIRouter, Body, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

import entwuerfe
import kern
import office
import profil
from web.gemeinsam import DATEIEN, PPTX, Ablage, datei_antwort, fehler, sauber

router = APIRouter(prefix="/api/praesentation")
VORLAGEN = Path(__file__).resolve().parent.parent / "vorlagen"
MUSTER = VORLAGEN / "Jahresgespraech_Muster.pptx"
FERTIG = Ablage(12)               # fertige Präsentationen {pptx, pdf, name, …} für Vorschau und Download
BILDFELDER = {"Logo": "Logo des Lieferanten", "LG_Bild_Wert": "Lagerwert und Reichweite", "LG_Bild_Mover": "Slow- und Nonmover", "WEP_Bild": "WEP-Auswertung", "MK_Bild": "Marketing"}
ERKENNEN = {"Logo": r"logo", "LG_Bild_Wert": r"lagerwert|reichweite|lager(?!liste)", "LG_Bild_Mover": r"mover|slow|lagerliste", "WEP_Bild": r"wep|wareneingang|reklam", "MK_Bild": r"market|partnerprogramm"}


def vorlagen():
    return [p.name for p in sorted([*VORLAGEN.glob("*.pptx"), *VORLAGEN.glob("*.potx")])] if VORLAGEN.exists() else []


@router.get("/info")
def info():
    return {"muster": MUSTER.name if MUSTER.exists() else None, "vorlagen": vorlagen(), "powerpoint": office.programm(".pptx"), "bildfelder": BILDFELDER}


def _pptx_pruefen(inhalt):
    import folien_vorlage
    try:
        return folien_vorlage.oeffnen(inhalt)
    except Exception as f:  # noqa: BLE001
        fehler("Das ist keine lesbare PowerPoint-Datei. Öffne sie in PowerPoint und speichere sie als .pptx." if inhalt else "Die Datei ist leer.")
        raise f


@router.post("/muster")
async def muster_speichern(datei: UploadFile = File(...)):
    inhalt = await datei.read()
    n = len(_pptx_pruefen(inhalt).slides)
    if n != 17:
        fehler(f"Die Muster-Präsentation braucht genau 17 Folien, diese hat {n}. Nimm ein fertiges Jahresgespräch als Muster.")
    VORLAGEN.mkdir(exist_ok=True)
    MUSTER.write_bytes(inhalt)
    return info()


@router.post("/vorlage")
async def vorlage_speichern(datei: UploadFile = File(...)):
    inhalt = await datei.read()
    _pptx_pruefen(inhalt)
    VORLAGEN.mkdir(exist_ok=True)
    name = re.sub(r"[^\w.() -]", "_", Path(datei.filename or "Vorlage.pptx").name)
    (VORLAGEN / name).write_bytes(inhalt)
    return {**info(), "neu": name}


@router.delete("/vorlage/{name}")
def vorlage_loeschen(name: str):
    pfad = VORLAGEN / Path(name).name
    if pfad == MUSTER:
        fehler("Die Muster-Präsentation fürs Jahresgespräch lässt sich nur ersetzen.")
    pfad.unlink(missing_ok=True)
    return info()


# -----------------------------------------------------------------------------
#  Plan aus Datei, eingefügter Tabelle oder Stichworten
# -----------------------------------------------------------------------------
def _teile_json(teile):
    import excel_lesen
    return [t.json() if isinstance(t, excel_lesen.Tabelle) else {"titel": t.titel, "text": True} for t in teile]


def _plan(name, inhalt, text, html):
    import assistent
    import excel_lesen
    import folien_plan
    import tabelle_einfuegen
    hinweise = []
    if inhalt is not None:
        if name.lower().endswith((".xlsx", ".xlsm")) and assistent.ist_jahresgespraech_excel(inhalt):
            import tempfile

            import jahresgespraech_generator as jg
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                pfad = Path(tmp) / "eingabe.xlsx"
                pfad.write_bytes(inhalt)
                try:
                    daten = jg.Eingabe(pfad).als_daten()
                except ValueError as f:
                    fehler(str(f))
            return {"art": "jg", "name": name, "daten": sauber(daten)}
        teile, hinweise = excel_lesen.lesen(name, inhalt)
    elif html or "\t" in (text or ""):
        t = tabelle_einfuegen.lesen(html or "", text or "")
        teile = [x for q in t["tabellen"] for x in excel_lesen.aus_zeilen(q["zeilen"])]
        name = "Eingefügte Tabelle"
    else:
        teile, name = folien_plan.aus_text(text or ""), ""
    if not teile:
        raise kern.LeseFehler("Ich habe nichts gefunden, das auf eine Folie passt.")
    plan = folien_plan.erstellen(teile, name if inhalt is not None else "", profil.name())
    if inhalt is None:
        plan["quelle"] = ""
        if not (html or "\t" in (text or "")):
            plan["titel"] = plan["folien"][0]["titel"] = teile[0].titel
            if len(teile) > 1 and not teile[0].punkte:            # erste Zeile allein: das ist der Titel der Präsentation
                plan["folien"] = [f for f in plan["folien"] if f.get("teil") != 0]
    return {"art": "plan", "id": DATEIEN.neu({"name": name, "inhalt": inhalt, "teile": teile}), "name": name, "plan": plan, "teile": _teile_json(teile), "hinweise": hinweise}


@router.post("/plan")
async def plan(datei: UploadFile | None = File(None), text: str = Form(""), html: str = Form("")):
    inhalt = await datei.read() if datei is not None else None
    try:
        return sauber(await run_in_threadpool(_plan, datei.filename if datei is not None else "", inhalt, text, html))
    except kern.LeseFehler as f:
        fehler(str(f))


def _vorlage_bytes(name):
    if not name:
        return None
    pfad = VORLAGEN / Path(name).name
    if not pfad.exists():
        fehler("Diese Vorlage gibt es nicht mehr. Bitte eine andere wählen.")
    return pfad.read_bytes()


def _ablegen(pptx, name, **mehr):
    """Fertige Präsentation zeichnen (Vorschau) und merken. Rückgabe für die Oberfläche."""
    import folien_bild
    pdf, meldungen = folien_bild.pdf(pptx, titel=Path(name).stem, autor=profil.name())
    warnungen = [f"Folie {nr}: {text}" for nr, art, text in meldungen if art in ("ueberlauf", "rand")]
    fehlt = any(art == "bild" for _, art, _ in meldungen)
    token = FERTIG.neu({"pptx": pptx, "pdf": pdf, "name": name, "bild_fehlt": fehlt, **mehr})
    return {"token": token, "name": name, "warnungen": warnungen, "bild_fehlt": fehlt}


@router.post("/bauen")
def bauen(d: dict = Body(...)):
    """Plan -> PowerPoint im Speicher mit Vorschau."""
    import folien
    import folien_plan
    e = DATEIEN.get(d["id"])
    p, teile = d["plan"], e["teile"]
    for f in p["folien"]:                                         # nach einer Änderung an der Darstellung: Satz neu rechnen
        if f["art"] == "diagramm" and f.get("unter_auto", True):
            x = folien_plan.daten(f, teile)
            f["grosse_zahlen"] = f.get("form") != "tabelle" and folien_plan.platz_fuer_zahlen(x, f.get("form")) and bool(folien_plan.seitenzahlen(f, teile))
            f["unter"] = folien_plan.aussage(f, teile)
    stil = {**profil.stil(), **{k: v for k, v in (d.get("stil") or {}).items() if k in ("zahlen", "fusszeile", "seitenzahl")}}
    bilder = {k: DATEIEN.get(v)["inhalt"] for k, v in (d.get("bilder") or {}).items()}
    try:
        r = folien.erstellen(p, teile, _vorlage_bytes(d.get("vorlage")), stil, bilder, e["inhalt"])
    except ValueError as f:
        fehler(str(f))
    name = _dateiname(p.get("titel") or e["name"] or "Präsentation") + ".pptx"
    return sauber({**_ablegen(r["pptx"], name, plan=p, teile=teile, stil=stil, bilder=bilder), "folien": r["folien"], "plan": p, "hinweise": r["hinweise"],
                   "pruefung": r["pruefung"], "schrift": r["schrift"]})


def _dateiname(titel):
    return " ".join(re.sub(r'[\\/:*?"<>|]+', " ", titel).split())[:90].strip(" .") or "Präsentation"


@router.post("/bild")
async def bild(datei: UploadFile = File(...)):
    """Eigenes Bild für eine Folie."""
    from PIL import Image
    inhalt = await datei.read()
    try:
        Image.open(io.BytesIO(inhalt)).verify()
    except Exception:  # noqa: BLE001
        fehler("Das Bild kann ich nicht lesen. Bitte PNG oder JPG nehmen.")
    return {"id": DATEIEN.neu({"name": datei.filename, "inhalt": inhalt}), "name": datei.filename}


@router.get("/bild/{token}/{nr}")
def folienbild(token: str, nr: int, b: int = 640):
    import zeichnung
    e = FERTIG.get(token)
    speicher = e.setdefault("bilder_png", {})
    b = max(160, min(2000, b))
    if (nr, b) not in speicher:
        liste = zeichnung.bilder(e["pdf"], b, [nr])
        if not liste:
            fehler("Diese Folie gibt es nicht.", 404)
        speicher[(nr, b)] = liste[0]
    return Response(speicher[(nr, b)], media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/datei")
def datei(d: dict = Body(...)):
    """Fertige Datei: art = pptx, pdf (die Folien) oder dokument (Bericht im Hochformat)."""
    e = FERTIG.get(d["token"])
    stamm = Path(e["name"]).stem
    if d.get("art") == "pdf":
        genau, womit = office.als_pdf(e["name"], e["pptx"], libre=e["bild_fehlt"])      # sonst ist die eigene Zeichnung genauer
        antwort = datei_antwort(genau or e["pdf"], f"{stamm}.pdf", "application/pdf")
        antwort.headers["X-Womit"] = womit if genau else "Arbeits-Assistent"
        return antwort
    if d.get("art") == "dokument":
        import dokument
        if "plan" not in e:
            fehler("Als Bericht geht das nur mit einer Excel oder mit Stichworten.")
        r = dokument.aus_plan(e["plan"], e["teile"], e["stil"], e["bilder"])
        return datei_antwort(r["pdf"], f"{stamm} Bericht.pdf", "application/pdf")
    return datei_antwort(e["pptx"], e["name"], PPTX)


# -----------------------------------------------------------------------------
#  Jahresgespräch: Formular statt Excel
# -----------------------------------------------------------------------------
@router.post("/jg/datei")
async def jg_datei(datei: UploadFile = File(...), feld: str = Form("")):
    """Bild oder Excel für eine Folie des Jahresgesprächs. Ohne Feld wird es am Dateinamen erkannt."""
    inhalt, name = await datei.read(), datei.filename or ""
    if not feld:
        feld = next((f for f, m in ERKENNEN.items() if re.search(m, name, re.IGNORECASE)), "")
    tabelle = name.lower().endswith((".xlsx", ".xlsm", ".csv"))
    if tabelle:
        import excel_lesen
        try:
            await run_in_threadpool(excel_lesen.lesen, name, inhalt)
        except kern.LeseFehler as f:
            fehler(str(f))
    return {"id": DATEIEN.neu({"name": name, "inhalt": inhalt}), "name": name, "feld": feld, "tabelle": tabelle}


@router.post("/jg/bauen")
def jg_bauen(d: dict = Body(...)):
    import tempfile

    import folien
    import jahresgespraech_generator as jg
    if not MUSTER.exists():
        fehler("Zuerst die Muster-Präsentation hinterlegen.")
    daten = dict(d.get("daten") or {})
    if not str(daten.get("Lieferant") or "").strip():
        fehler("Trag zuerst den Lieferanten ein.")
    if not re.fullmatch(r"\d{4}", str(daten.get("Jahr") or "").strip()):
        fehler("Das Gesprächsjahr muss vier Ziffern haben, zum Beispiel 2026.")
    stil = {**profil.stil(), **({"diagramme": d["diagramme"]} if d.get("diagramme") in ("genau", "muster") else {})}
    tabellen = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for feld, datei_id in (d.get("dateien") or {}).items():
            if feld not in BILDFELDER or not datei_id:
                continue
            f = DATEIEN.get(datei_id)
            if f["name"].lower().endswith((".xlsx", ".xlsm", ".csv")):
                tabellen[feld] = (f["name"], f["inhalt"])
            else:
                daten[feld] = f"{feld}{Path(f['name']).suffix.lower()}"
                (Path(tmp) / daten[feld]).write_bytes(f["inhalt"])
        try:
            gen = jg.Generator(MUSTER, jg.EingabeDaten(daten, tmp), False, stil, tabellen)
            prs = gen.erstellen()
        except (ValueError, KeyError) as f:
            fehler(f"Das Jahresgespräch lässt sich so nicht erstellen: {f}")
        puffer = io.BytesIO()
        prs.save(puffer)
    pptx = puffer.getvalue()
    name = _dateiname(f"{daten['Lieferant']} Jahresgespräch {daten['Jahr']}") + ".pptx"
    return sauber({**_ablegen(pptx, name), "folien": [{"titel": t, "art": "jg"} for t in folien_titel(pptx)], "hinweise": list(dict.fromkeys(gen.hinweise)),
                   "pruefung": folien.pruefen(pptx, gen.bau.belege)})


def folien_titel(pptx):
    from pptx import Presentation
    titel = []
    for i, folie in enumerate(Presentation(io.BytesIO(pptx)).slides):
        t = folie.shapes.title.text_frame.text if folie.shapes.title is not None else ""
        t = t if t.strip() else " ".join(s.text_frame.text for s in folie.shapes if s.has_text_frame and len(s.text_frame.text.strip()) > 1)
        titel.append(" ".join(t.split())[:70] or f"Folie {i + 1}")
    return titel


@router.get("/jg/entwuerfe")
def jg_entwuerfe():
    return sauber(entwuerfe.liste("jg"))


@router.get("/jg/entwurf/{key}")
def jg_entwurf(key: str):
    e = entwuerfe.holen("jg", key)
    if not e:
        fehler("Diesen Entwurf gibt es nicht mehr.", 404)
    return sauber(e)


@router.post("/jg/entwurf")
def jg_entwurf_speichern(d: dict = Body(...)):
    daten = d.get("daten") or {}
    lieferant, jahr = str(daten.get("Lieferant") or "").strip(), str(daten.get("Jahr") or "").strip()
    if not lieferant:
        return {"ok": False}
    entwuerfe.speichern("jg", f"{lieferant} {jahr}".strip(), daten, f"{lieferant}, {jahr}" if jahr else lieferant)
    return {"ok": True}


@router.delete("/jg/entwurf/{key}")
def jg_entwurf_loeschen(key: str):
    entwuerfe.loeschen("jg", key)
    return {"ok": True}
