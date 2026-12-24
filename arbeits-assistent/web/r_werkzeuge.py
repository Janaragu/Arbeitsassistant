"""
web/r_werkzeuge.py – Werkzeuge: Preisliste umwandeln, Preislisten vergleichen, Artikel eröffnen,
Präsentation erstellen. Hochgeladene Dateien bleiben im Arbeitsspeicher (web.gemeinsam.DATEIEN).
"""

import hashlib
import io
import json
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, Body, File, Form, UploadFile

import artikel
import assistent
import jahresgespraech_generator as jg
import kern
import ki
import lernen
import vergleich
from web.gemeinsam import (DATEIEN, PPTX, XLSX, auftrag_starten, datei_antwort, download_merken, fehler, sauber,
                           tabelle)
from web.r_start import ki_info_text

router = APIRouter(prefix="/api")
ORDNER = Path(__file__).resolve().parent.parent
VORLAGEN = ORDNER / "vorlagen"
MUSTER = VORLAGEN / jg.MUSTER_STANDARD
WICHTIG = ["Pos", "Artikelnummer", "E-Nr", "EAN", "Bezeichnung", "Einkaufspreis", "Hinweis"]
BILDFELDER = {"Logo": "Logo Lieferant", "LG_Bild_Wert": "Lagerwert & -reichweite", "LG_Bild_Mover": "Slow- & Nonmover",
              "WEP_Bild": "WEP-Auswertung", "MK_Bild": "Marketing-Bild"}


def _formate():
    return {"preis": list(kern.PREISSPALTEN), "zahl": list(kern.ZAHLSPALTEN), "prozent": list(kern.PROZENTSPALTEN)}


# -----------------------------------------------------------------------------
#  Tabellen lesen (PDF oder Excel) und Spaltenzuordnung
# -----------------------------------------------------------------------------
@router.post("/tabelle/lesen")
async def tabelle_lesen(datei: UploadFile = File(...)):
    inhalt = await datei.read()
    name = datei.filename or "datei"
    try:
        roh, info = kern.tabellen_lesen(inhalt) if name.lower().endswith(".pdf") else kern.datei_lesen(name, inhalt)
    except Exception as f:  # noqa: BLE001
        fehler(f"Die Datei kann nicht gelesen werden: {f}")
    info = dict(info)
    eintrag = {"name": name, "inhalt": inhalt, "roh": roh, "info": info, "textmodus": False,
               "md5": hashlib.md5(inhalt).hexdigest()}
    datei_id = DATEIEN.neu(eintrag)
    return sauber({"id": datei_id, "name": name, "seiten": info.get("seiten", 1), "zeilen": len(roh),
                   "leer": roh.empty, "hat_text": any(t.strip() for t in info.get("text", [])),
                   "roh": tabelle(roh, 200), "ki_bereit": _ki_bereit(), "hinweis": info.get("hinweis"),
                   "preiszeilen": info.get("preiszeilen")})


def _ki_bereit():
    s = ki.status()
    return bool(s["laeuft"] and any(m in s["installiert"] for m in ki.MODELLE.values()))


@router.post("/tabelle/{datei_id}/text_ki")
def tabelle_text_ki(datei_id: str):
    e = DATEIEN.get(datei_id)

    def lauf(auftrag):
        roh, info = kern.artikel_aus_text_ki(e["info"]["text"],
                                             lambda i, n: auftrag.melden(i / n, f"Seite {i + 1} von {n} …"))
        e.update(roh=roh, textmodus=True, ki_info=info)
        e.pop("vorschlag", None)
        return {"zeilen": len(roh), "roh": tabelle(roh, 200)}
    return auftrag_starten(lauf).json()


def _vorschlag(e):
    roh, info = e["roh"], e["info"]
    spalten = list(roh.columns)
    if e["textmodus"]:
        return ({z: z for z in kern.ZIELSPALTEN}, kern.waehrung_erkennen(info["text"]),
                "KI (Textmodus) · " + ki_info_text(e.get("ki_info")), None)
    profil = lernen.profil_finden(spalten, info["text"])
    if profil:
        lernen.profil_genutzt(profil["id"])
        vorschlag = {z: (s if s in spalten else None) for z, s in profil["zuordnung"].items()}
        return (vorschlag, profil["waehrung"] or kern.waehrung_erkennen(info["text"]),
                f"Lieferanten-Profil «{profil['name']}» (von dir gelernt)", profil)
    vorschlag, waehrung, ki_info = kern.zuordnung_ki(roh, info["text"])
    if ki_info is None:
        quelle = "Stichwort-Regeln und Inhalt (KI nicht nötig)"
    elif "fehler" in ki_info:
        quelle = f"Stichwort-Regeln (KI nicht genutzt: {ki_info['fehler']})"
    else:
        quelle = f"Regeln + KI für unklare Spalten · {ki_info_text(ki_info)}"
    return vorschlag, waehrung, quelle, None


@router.get("/tabelle/{datei_id}/zuordnung")
def zuordnung(datei_id: str):
    e = DATEIEN.get(datei_id)
    if "vorschlag" not in e:
        vorschlag, waehrung, quelle, profil = _vorschlag(e)
        e["vorschlag"] = {"zuordnung": {z: vorschlag.get(z) for z in kern.ZIELSPALTEN}, "waehrung": waehrung,
                          "quelle": quelle, "profil": profil["name"] if profil else None,
                          "lieferant": profil["name"] if profil else lernen.lieferant_raten(e["info"]["text"])}
    return sauber({**e["vorschlag"], "spalten": [str(c) for c in e["roh"].columns], "textmodus": e["textmodus"],
                   "ziel": [{"name": z, "hilfe": h, "grund": z in kern.GRUNDSPALTEN} for z, h in kern.ZIELSPALTEN.items()],
                   "waehrungen": kern.WAEHRUNGEN})


def _umwandeln(e, d):
    zuo = {z: (d["zuordnung"].get(z) or None) for z in kern.ZIELSPALTEN}
    return kern.umwandeln(e["roh"], zuo, d.get("waehrung") or "CHF")


def _profil_lernen(e, d):
    """Korrektur als Lieferanten-Profil speichern (beim Herunterladen oder per Knopf)."""
    lieferant = (d.get("lieferant") or "").strip()
    if lieferant and not e["textmodus"]:
        zuo = {z: (d["zuordnung"].get(z) or None) for z in kern.ZIELSPALTEN}
        lernen.profil_speichern(lieferant, list(e["roh"].columns), zuo, d.get("waehrung") or "CHF")
        e["vorschlag"] = dict(e.get("vorschlag", {}), zuordnung=zuo, waehrung=d.get("waehrung"), profil=lieferant,
                              lieferant=lieferant)
        return True
    return False


@router.post("/tabelle/{datei_id}/profil")
def profil_merken(datei_id: str, d: dict = Body(...)):
    return {"ok": _profil_lernen(DATEIEN.get(datei_id), d)}


@router.post("/tabelle/{datei_id}/ergebnis")
def ergebnis(datei_id: str, d: dict = Body(...)):
    e = DATEIEN.get(datei_id)
    artikel_df, ausgelassen = _umwandeln(e, d)
    mit_hinweis = artikel_df[artikel_df["Hinweis"] != ""]
    arten = (mit_hinweis["Hinweis"].str.split("; ").explode()
             .map(lambda h: re.split(r"[«\d]", h)[0].strip(" :,")).value_counts()) if len(mit_hinweis) else {}
    waehrung = d.get("waehrung") or "CHF"
    schnitt = None
    if "Einkaufspreis" in artikel_df and artikel_df["Einkaufspreis"].notna().any():
        schnitt = float(artikel_df["Einkaufspreis"].mean())
    spalten = [c for c in WICHTIG if c in artikel_df.columns] + [c for c in artikel_df.columns if c not in WICHTIG]
    return sauber({"artikel": tabelle(artikel_df[spalten]), "wichtig": [c for c in WICHTIG if c in artikel_df.columns],
                   "ausgelassen": tabelle(ausgelassen), "mit_hinweis": int(len(mit_hinweis)),
                   "hinweis_arten": [[k, int(v)] for k, v in dict(arten).items()], "schnitt": schnitt,
                   "waehrung": waehrung, "formate": _formate()})


@router.post("/tabelle/{datei_id}/excel")
def excel(datei_id: str, d: dict = Body(...)):
    e = DATEIEN.get(datei_id)
    artikel_df, ausgelassen = _umwandeln(e, d)
    if d.get("geaendert"):
        _profil_lernen(e, d)
    inhalt = kern.excel_erstellen(artikel_df, ausgelassen, e["roh"])
    return datei_antwort(inhalt, f"{Path(e['name']).stem}_bereinigt.xlsx", XLSX)


# -----------------------------------------------------------------------------
#  Preislisten vergleichen
# -----------------------------------------------------------------------------
def _vergleich(d):
    listen = {}
    for art in ("alt", "neu"):
        e = DATEIEN.get(d[art]["id"])
        listen[art], _ = _umwandeln(e, d[art])
    return vergleich.abgleichen(listen["alt"], listen["neu"])


@router.post("/vergleich")
def vergleichen(d: dict = Body(...)):
    erg = _vergleich(d)
    k = erg["kennzahlen"]
    felder = sorted(erg["preise"]["Preisfeld"].unique(), key=lambda p: vergleich.PREISFELDER.index(p)) \
        if len(erg["preise"]) else []
    return sauber({"kennzahlen": k, "felder": felder, "waehrung": d["neu"].get("waehrung") or "CHF",
                   "preise": tabelle(erg["preise"].sort_values("Differenz %", ascending=False)),
                   "neu": tabelle(erg["neu"]), "weggefallen": tabelle(erg["weggefallen"]),
                   "daten": tabelle(erg["daten"]), "zu_aendern": tabelle(erg["zu_aendern"])})


@router.post("/vergleich/excel")
def vergleich_excel(d: dict = Body(...)):
    erg = _vergleich(d)
    for art in ("alt", "neu"):
        if d[art].get("geaendert"):
            _profil_lernen(DATEIEN.get(d[art]["id"]), d[art])
    name_alt, name_neu = DATEIEN.get(d["alt"]["id"])["name"], DATEIEN.get(d["neu"]["id"])["name"]
    inhalt = vergleich.excel_erstellen(erg, name_alt, name_neu, d["neu"].get("waehrung") or "CHF")
    return datei_antwort(inhalt, f"Vergleich_{Path(name_neu).stem}.xlsx", XLSX)


# -----------------------------------------------------------------------------
#  Artikel eröffnen
# -----------------------------------------------------------------------------
KI_ERGAENZT = {}           # Datenblatt-Name -> {feld: merkmal} (von der KI gefunden, diese Sitzung)


@router.post("/artikel/datenblatt")
async def datenblatt(datei: UploadFile = File(...)):
    inhalt = await datei.read()
    text = artikel.datenblatt_text(inhalt)
    datei_id = DATEIEN.neu({"name": datei.filename, "inhalt": inhalt, "text": text})
    return {"id": datei_id, "name": datei.filename, "zeichen": len(text)}


@router.get("/artikel/zielformat")
def zielformat():
    gespeichert = json.loads(lernen.wert("artikel_vorlage") or "null")
    if gespeichert:
        spalten, zuo = gespeichert["spalten"], gespeichert["zuordnung"]
    else:
        spalten = list(artikel.ZIELFELDER)
        zuo = {s: s for s in spalten}
    return sauber({"gespeichert": bool(gespeichert), "spalten": spalten, "zuordnung": zuo,
                   "zielfelder": artikel.ZIELFELDER,
                   "titel": lernen.wert("titel_vorlage", artikel.TITEL_VORLAGE),
                   "beschreibung": lernen.wert("beschreibung_vorlage", artikel.BESCHREIBUNG_VORLAGE)})


@router.post("/artikel/vorlage")
async def artikel_vorlage(datei: UploadFile = File(...)):
    spalten = artikel.vorlage_spalten(await datei.read())
    return sauber({"spalten": spalten, "zuordnung": artikel.spalten_zuordnen(spalten)})


@router.post("/artikel/zielformat")
def zielformat_speichern(d: dict = Body(...)):
    lernen.wert_setzen("artikel_vorlage", artikel.vorlage_als_json(d["spalten"], d["zuordnung"]))
    return {"ok": True}


@router.delete("/artikel/zielformat")
def zielformat_loeschen():
    lernen.wert_setzen("artikel_vorlage", "")
    return {"ok": True}


@router.post("/artikel/regeln")
def regeln(d: dict = Body(...)):
    if d.get("zuruecksetzen"):
        lernen.wert_setzen("titel_vorlage", artikel.TITEL_VORLAGE)
        lernen.wert_setzen("beschreibung_vorlage", artikel.BESCHREIBUNG_VORLAGE)
    else:
        lernen.wert_setzen("titel_vorlage", d.get("titel", artikel.TITEL_VORLAGE))
        lernen.wert_setzen("beschreibung_vorlage", d.get("beschreibung", artikel.BESCHREIBUNG_VORLAGE))
    return {"titel": lernen.wert("titel_vorlage", artikel.TITEL_VORLAGE),
            "beschreibung": lernen.wert("beschreibung_vorlage", artikel.BESCHREIBUNG_VORLAGE)}


def _artikel_liste(d):
    """Artikel aus Datenblättern (+ Preisliste) mit Korrekturen. Rückgabe (liste, ohne_datenblatt)."""
    preise = None
    if d.get("preisliste"):
        e = DATEIEN.get(d["preisliste"]["id"])
        if not e["roh"].empty:
            preise, _ = _umwandeln(e, d["preisliste"])
    liste, verwendet = [], set()
    for datei_id in d.get("datenblaetter", []):
        e = DATEIEN.get(datei_id)
        m = artikel.merkmale_regeln(e["text"])
        m.update(KI_ERGAENZT.get(e["name"], {}))
        zeile = artikel.preiszeile_finden(m, e["text"], preise)
        if zeile is not None:
            verwendet.add(zeile.name)
        liste.append({"name": e["name"], "text": e["text"], "merkmale": artikel.mit_preisliste(m, zeile)})
    ohne = [] if preise is None else [i for i in preise.index if i not in verwendet]
    if ohne and d.get("ohne_datenblatt"):
        for i in ohne:
            z = preise.loc[i]
            liste.append({"name": f"{z.get('Artikelnummer') or ''} {z.get('Bezeichnung') or ''}".strip(),
                          "text": "", "merkmale": artikel.mit_preisliste({}, z)})
    korrekturen = d.get("korrekturen") or {}
    for a in liste:
        for feld, neu in (korrekturen.get(a["name"]) or {}).items():
            m = a["merkmale"]
            alt = m.get(feld, {}).get("wert", "")
            neu = str(neu or "").strip()
            if neu != alt:
                if neu:
                    m[feld] = artikel.merkmal(neu, artikel.MANUELL, "manuell", "", f"vorher: {alt}" if alt else "")
                else:
                    m.pop(feld, None)
    titel_v = lernen.wert("titel_vorlage", artikel.TITEL_VORLAGE)
    beschr_v = lernen.wert("beschreibung_vorlage", artikel.BESCHREIBUNG_VORLAGE)
    texte = d.get("texte") or {}
    for a in liste:
        t, tu = artikel.vorlage_fuellen(titel_v, a["merkmale"])
        b, bu = artikel.vorlage_fuellen(beschr_v, a["merkmale"])
        eigene = texte.get(a["name"]) or {}
        a["titel"] = (eigene.get("titel") or t, tu)
        a["beschreibung"] = (eigene.get("beschreibung") or b, bu)
        a["vorschlag"] = {"titel": t, "beschreibung": b}
    return liste, len(ohne)


@router.post("/artikel/zusammenstellen")
def zusammenstellen(d: dict = Body(...)):
    liste, ohne = _artikel_liste(d)
    anzeige = {artikel.SICHER: "sicher", artikel.UNSICHER: "unsicher", artikel.MANUELL: "manuell"}
    erg = []
    for a in liste:
        m = a["merkmale"]
        erg.append({"name": a["name"], "hat_text": bool(a["text"]),
                    "fehlend": bool(a["text"]) and any(f not in m for f in artikel.FELDER),
                    "felder": [{"feld": f, "wert": m[f]["wert"] if f in m else "",
                                "sicherheit": anzeige.get(m[f]["sicherheit"], "") if f in m else "",
                                "herkunft": m[f]["herkunft"] if f in m else "",
                                "hinweis": " · ".join(x for x in (m[f]["quelle"], m[f]["hinweis"]) if x) if f in m else ""}
                               for f in artikel.ALLE_FELDER],
                    "titel": a["titel"][0], "titel_unsicher": bool(a["titel"][1]),
                    "beschreibung": a["beschreibung"][0], "beschreibung_unsicher": bool(a["beschreibung"][1]),
                    "vorschlag": a["vorschlag"]})
    return sauber({"artikel": erg, "ohne_datenblatt": ohne,
                   "unsicher": sum(1 for a in liste for x in a["merkmale"].values()
                                   if x["sicherheit"] == artikel.UNSICHER),
                   "felder_gefunden": sum(len(a["merkmale"]) for a in liste)})


@router.post("/artikel/ki")
def artikel_ki(d: dict = Body(...)):
    liste, _ = _artikel_liste(d)
    offen = [a for a in liste if a["text"] and any(f not in a["merkmale"] for f in artikel.FELDER)]

    def lauf(auftrag):
        meldungen = []
        for i, a in enumerate(offen):
            if auftrag.abbruch:
                break
            auftrag.melden(i / max(1, len(offen)), f"{a['name']} …")
            neu, info = artikel.merkmale_ki(a["text"], a["merkmale"])
            KI_ERGAENZT[a["name"]] = {f: v for f, v in neu.items() if v["herkunft"] == "KI"}
            meldungen.append(f"{a['name']}: {ki_info_text(info)} · {len(KI_ERGAENZT[a['name']])} Feld(er) gefunden")
        return {"meldungen": meldungen}
    return auftrag_starten(lauf).json()


@router.post("/artikel/excel")
def artikel_excel(d: dict = Body(...)):
    liste, _ = _artikel_liste(d)
    ziel = d.get("zielformat") or zielformat()
    zuo = {s: (ziel["zuordnung"].get(s) or None) for s in ziel["spalten"]}
    inhalt = artikel.excel_erstellen(liste, ziel["spalten"], zuo)
    return datei_antwort(inhalt, "Artikeleroeffnung.xlsx", XLSX)


# -----------------------------------------------------------------------------
#  Präsentation erstellen
# -----------------------------------------------------------------------------
def folien_titel(pptx_bytes):
    from pptx import Presentation
    titel = []
    for i, folie in enumerate(Presentation(io.BytesIO(pptx_bytes)).slides):
        t = ""
        try:
            if folie.shapes.title is not None:
                t = folie.shapes.title.text_frame.text
        except Exception:  # noqa: BLE001
            t = ""
        if not t.strip():
            t = next((s.text_frame.text for s in folie.shapes if s.has_text_frame and s.text_frame.text.strip()), "")
        titel.append(" ".join(t.split())[:70] or f"Folie {i + 1}")
    return titel


def tabellen_info(name, inhalt):
    import pandas as pd
    try:
        if name.lower().endswith(".csv"):
            df = pd.read_csv(io.BytesIO(inhalt), sep=None, engine="python")
            return [(Path(name).stem, len(df), len(df.columns))]
        blaetter = pd.read_excel(io.BytesIO(inhalt), sheet_name=None)
        return [(b, len(df), len(df.columns)) for b, df in blaetter.items() if not df.empty]
    except Exception:  # noqa: BLE001
        return []


@router.get("/praesentation/info")
def praesentation_info():
    return {"muster": MUSTER.name if MUSTER.exists() else None,
            "vorlagen": [p.name for p in sorted(VORLAGEN.glob("*.pptx"))] if VORLAGEN.exists() else []}


@router.post("/praesentation/muster")
async def muster_speichern(datei: UploadFile = File(...)):
    VORLAGEN.mkdir(exist_ok=True)
    MUSTER.write_bytes(await datei.read())
    return praesentation_info()


@router.post("/praesentation/pruefen")
async def pruefen(datei: UploadFile = File(...), art: str = Form("jg")):
    inhalt = await datei.read()
    datei_id = DATEIEN.neu({"name": datei.filename, "inhalt": inhalt})
    if art == "jg":
        if not assistent.ist_jahresgespraech_excel(inhalt):
            return {"id": datei_id, "name": datei.filename, "ist_jg": False}
        with tempfile.TemporaryDirectory() as tmp:
            pfad = Path(tmp) / Path(datei.filename).name
            pfad.write_bytes(inhalt)
            try:
                eingabe = jg.Eingabe(pfad)
            except Exception as f:  # noqa: BLE001
                fehler(f"Die Excel kann nicht gelesen werden: {f}")
            bilder = []
            for feld, beschriftung in BILDFELDER.items():
                try:
                    wert = eingabe.txt(feld)
                except KeyError:
                    continue
                if wert:
                    bilder.append({"feld": feld, "beschriftung": beschriftung, "datei": Path(wert).name})
            return {"id": datei_id, "name": datei.filename, "ist_jg": True, "lieferant": eingabe.txt("Lieferant") or "?",
                    "jahr": eingabe.txt("Jahr") or "?", "bilder": bilder}
    info = tabellen_info(datei.filename, inhalt)
    return {"id": datei_id, "name": datei.filename, "tabellen": [{"blatt": str(b), "zeilen": z, "spalten": s}
                                                                  for b, z, s in info[:8]],
            "folien": 1 + len(info)}


@router.post("/praesentation/erstellen")
async def erstellen(excel_id: str = Form(...), art: str = Form("jg"), ohne_bilder: bool = Form(False),
                    vorlage_name: str = Form(""), vorlage_merken: bool = Form(False),
                    vorlage: UploadFile | None = File(None), bilder: list[UploadFile] = File(default=[])):
    e = DATEIEN.get(excel_id)
    try:
        if art == "jg":
            if not MUSTER.exists():
                fehler("Zuerst die Muster-Präsentation hinterlegen.")
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                (tmp / Path(e["name"]).name).write_bytes(e["inhalt"])
                for b in bilder:
                    (tmp / Path(b.filename).name).write_bytes(await b.read())
                gen = jg.Generator(MUSTER, jg.Eingabe(tmp / Path(e["name"]).name), ohne_bilder)
                prs = gen.erstellen()
                puffer = io.BytesIO()
                prs.save(puffer)
                daten, hinweise = puffer.getvalue(), list(dict.fromkeys(gen.hinweise))
        else:
            vorlage_bytes = None
            if vorlage is not None:
                vorlage_bytes = await vorlage.read()
                if vorlage_merken:
                    VORLAGEN.mkdir(exist_ok=True)
                    (VORLAGEN / Path(vorlage.filename).name).write_bytes(vorlage_bytes)
            elif vorlage_name:
                pfad = VORLAGEN / Path(vorlage_name).name
                if pfad.exists():
                    vorlage_bytes = pfad.read_bytes()
            daten, _, hinweise, _ = assistent.praesentation(e["name"], e["inhalt"], vorlage_bytes)
    except Exception as f:  # noqa: BLE001
        if getattr(f, "status_code", None):
            raise
        fehler(f"Fehler beim Erstellen: {f}")
    name = Path(e["name"]).stem + ".pptx"
    return {"token": download_merken(daten, name, PPTX), "name": name, "titel": folien_titel(daten),
            "hinweise": hinweise}
