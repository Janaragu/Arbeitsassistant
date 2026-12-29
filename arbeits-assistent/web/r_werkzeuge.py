"""
web/r_werkzeuge.py – Werkzeuge: Preisliste umwandeln (Excel, PDF und CSV fürs ImportTool), Preislisten vergleichen,
Produktdaten aus Datenblättern. Die Excel für Navision steht in r_navision.py, Präsentationen in r_folien.py.
Hochgeladene Dateien bleiben im Arbeitsspeicher (web.gemeinsam.DATEIEN).
"""

import hashlib
import json
import re
from pathlib import Path

from fastapi import APIRouter, Body, File, UploadFile

import artikel
import gedaechtnis
import importtool
import kern
import ki
import lernen
import profil
import vergleich
from web.gemeinsam import (DATEIEN, XLSX, auftrag_starten, datei_antwort, download_merken, fehler, sauber,
                           tabelle)
from web.r_start import ki_info_text

router = APIRouter(prefix="/api")
WICHTIG = ["Pos", "Artikelnummer", "Herstellernummer", "E-Nr", "EAN", "Bezeichnung", "Einkaufspreis", "Hinweis"]


def _formate():
    return {"preis": list(kern.PREISSPALTEN), "zahl": list(kern.ZAHLSPALTEN), "prozent": list(kern.PROZENTSPALTEN)}


# -----------------------------------------------------------------------------
#  Tabellen lesen (PDF oder Excel) und Spaltenzuordnung
# -----------------------------------------------------------------------------
def liste_ablegen(name, inhalt, melden=None):
    """Preisliste lesen und im Arbeitsspeicher ablegen. Rückgabe: Angaben für die Seiten «Preisliste» und «Artikel»."""
    roh, info = kern.datei_lesen(name, inhalt, melden)          # wirft bei Problemen einen verständlichen Satz
    info = dict(info)
    datei_id = DATEIEN.neu({"name": name, "inhalt": inhalt, "roh": roh, "info": info, "textmodus": False,
                            "md5": hashlib.md5(inhalt).hexdigest()})
    return {"id": datei_id, "name": name, "seiten": info.get("seiten", 1), "zeilen": len(roh), "artikel": info.get("artikelzeilen"),
            "leer": roh.empty, "hat_text": any(t.strip() for t in info.get("text", [])), "roh": tabelle(roh, 200),
            "ki_bereit": _ki_bereit(), "hinweis": info.get("hinweis"), "preiszeilen": info.get("preiszeilen"),
            "seiten_info": info.get("seiten_info") or [], "nebeneinander": info.get("nebeneinander", 1),
            "bildseiten": len(info.get("bildseiten") or []), "ocr_seiten": len(info.get("ocr_seiten") or []),
            "ocr_fehler": info.get("ocr_fehler"), "methode": info.get("methode")}


def liste_auftrag(name, inhalt):
    """Liest im Hintergrund (lange PDFs brauchen einige Sekunden) und meldet den Fortschritt Seite für Seite."""
    return auftrag_starten(lambda auftrag: liste_ablegen(
        name, inhalt, lambda i, n: auftrag.melden(0.9 * i / max(1, n), f"Seite {i + 1} von {n}"))).json()


@router.post("/tabelle/lesen")
async def tabelle_lesen(datei: UploadFile = File(...)):
    return liste_auftrag(datei.filename or "datei", await datei.read())


def _ki_bereit():
    s = ki.status()
    return bool(s["laeuft"] and any(m in s["installiert"] for m in ki.MODELLE.values()))


@router.post("/tabelle/{datei_id}/text_ki")
def tabelle_text_ki(datei_id: str):
    e = DATEIEN.get(datei_id)

    def lauf(auftrag):
        roh, info = kern.artikel_aus_text_ki(e["info"]["text"],
                                             lambda i, n, anteil: auftrag.melden(anteil, f"Seite {i + 1} von {n} …"))
        e.update(roh=roh, textmodus=True, ki_info=info)
        e.pop("vorschlag", None)
        e.pop("umgewandelt", None)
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
    """Bereinigte Artikel zu einer Datei und Spaltenzuordnung (gemerkt, bis sich die Zuordnung ändert)."""
    zuo = {z: (d["zuordnung"].get(z) or None) for z in kern.ZIELSPALTEN}
    waehrung = d.get("waehrung") or "CHF"
    schluessel = json.dumps([zuo, waehrung], ensure_ascii=False, sort_keys=True)
    if e.get("umgewandelt", (None,))[0] != schluessel:
        e["umgewandelt"] = (schluessel, *kern.umwandeln(e["roh"], zuo, waehrung))
    return e["umgewandelt"][1].copy(), e["umgewandelt"][2].copy()


def nummer_vorschlag(e, d, artikel_df):
    """Von wem ist die Artikelnummer der Liste? Gemerkt pro Lieferant; sonst «Lieferant» nur, wenn die Überschrift danach
    aussieht UND die Liste mehrere Marken enthält (Grosshändler)."""
    gemerkt = gedaechtnis.angabe(d.get("lieferant") or "", gedaechtnis.NUMMER)
    if gemerkt in (importtool.HERSTELLER, importtool.HAENDLER):
        return gemerkt
    marken = artikel_df["Hersteller"].replace("", None).nunique() if "Hersteller" in artikel_df else 0
    return importtool.HAENDLER if marken > 1 and kern.nummer_art(d["zuordnung"].get("Artikelnummer")) == "Lieferant" else importtool.HERSTELLER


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
                   "waehrung": waehrung, "formate": _formate(), "importtool": _importtool(e, d, artikel_df)})


def _importtool(e, d, artikel_df):
    """Vorschau auf die CSV fürs ImportTool."""
    zwei = bool(d["zuordnung"].get("Herstellernummer")) and bool(d["zuordnung"].get("Artikelnummer"))
    art = d.get("nummer_art") or nummer_vorschlag(e, d, artikel_df)
    spalten, fertig, weg, hinweise = importtool.zeilen(artikel_df, art)
    beispiel = next((importtool._text(x) for x in artikel_df.get("Artikelnummer", []) if importtool._text(x)), "")
    return {"spalten": spalten, "zeilen": [[f[s] for s in spalten] for f in fertig[:50]], "anzahl": len(fertig), "ausgelassen": weg[:200],
            "ausgelassen_anzahl": len(weg), "hinweise": hinweise, "nummer_art": art, "zwei_nummern": zwei, "beispiel": beispiel}


KEINE_TABELLE = ("In der Datei habe ich keine Tabelle mit Artikeln erkannt. Klick auf «Genauer ansehen»: Dort siehst du, was ich "
                 "gelesen habe, und kannst die Spalten wählen.")


def liste_zusammenfassen(info):
    """Für das Gespräch auf der Startseite: was gelesen wurde, mit der CSV fürs ImportTool und der sauberen Excel."""
    if info["leer"]:
        return {"text": KEINE_TABELLE, "liste": info, "anzahl": 0, "mit_preis": 0}
    e, z = DATEIEN.get(info["id"]), zuordnung(info["id"])
    d = {"zuordnung": z["zuordnung"], "waehrung": z["waehrung"], "lieferant": z["lieferant"]}
    artikel_df, ausgelassen = _umwandeln(e, d)
    it, stamm = _importtool(e, d, artikel_df), Path(e["name"]).stem
    if not len(artikel_df):
        return {"text": KEINE_TABELLE, "liste": info, "anzahl": 0, "mit_preis": 0}
    pruefen = int((artikel_df["Hinweis"] != "").sum())
    preis = artikel_df["Einkaufspreis"].notna() if "Einkaufspreis" in artikel_df else None
    seiten = f" auf {info['seiten']} Seiten" if (info["seiten"] or 1) > 1 else ""
    text = f"Fertig: **{len(artikel_df)} Artikel**{seiten} gelesen ({d['waehrung'] or 'CHF'})"
    text += f", **{pruefen}** davon bitte kurz prüfen (in der Excel gelb)." if pruefen else "."
    if info.get("hinweis"):
        text += f"\n\n⚠️ {info['hinweis']}"
    downloads = []
    if it["anzahl"]:
        name = f"{stamm}_ImportTool.csv"
        spalten, fertig, _, _ = importtool.zeilen(artikel_df, it["nummer_art"])
        downloads.append({"titel": "CSV für das ImportTool", "name": name,
                          "token": download_merken(importtool.csv_datei(spalten, fertig), name, "text/csv; charset=utf-8")})
        if it["ausgelassen_anzahl"]:
            fehlt = it["ausgelassen_anzahl"]
            text += (f"\n\nIn die CSV {'kommt' if it['anzahl'] == 1 else 'kommen'} {it['anzahl']} davon. "
                     f"{'Einem' if fehlt == 1 else str(fehlt)} {'fehlt' if fehlt == 1 else 'fehlen'} Nummer oder Einkaufspreis.")
        if not it["zwei_nummern"] and it["beispiel"]:
            text += (f"\n\nIch nehme an, «{it['beispiel']}» ist die Nummer vom {it['nummer_art']}. "
                     "Stimmt das nicht, klick auf «Genauer ansehen».")
    else:
        text += "\n\nFür die CSV fehlen Artikelnummer oder Einkaufspreis. Klick auf «Genauer ansehen» und wähle die Spalten."
    name = f"{stamm}_bereinigt.xlsx"
    downloads.append({"titel": "Saubere Excel", "name": name,
                      "token": download_merken(kern.excel_erstellen(artikel_df, ausgelassen, e["roh"]), name, XLSX)})
    return {"text": text, "downloads": downloads, "liste": info, "anzahl": len(artikel_df),
            "mit_preis": int(preis.sum()) if preis is not None else 0}


@router.post("/tabelle/{datei_id}/importtool")
def importtool_csv(datei_id: str, d: dict = Body(...)):
    e = DATEIEN.get(datei_id)
    artikel_df, _ = _umwandeln(e, d)
    art = d.get("nummer_art") or nummer_vorschlag(e, d, artikel_df)
    if d.get("geaendert"):
        _profil_lernen(e, d)
    if d.get("nummer_art") and (d.get("lieferant") or "").strip():     # selbst gewählt: für das nächste Mal merken
        gedaechtnis.angabe_setzen(d["lieferant"], gedaechtnis.NUMMER, art)
    spalten, fertig, _, _ = importtool.zeilen(artikel_df, art)
    if not fertig:
        fehler("Es gibt keinen Artikel mit Nummer und Einkaufspreis.")
    return datei_antwort(importtool.csv_datei(spalten, fertig), f"{Path(e['name']).stem}_ImportTool.csv", "text/csv; charset=utf-8")


@router.post("/tabelle/{datei_id}/excel")
def excel(datei_id: str, d: dict = Body(...)):
    e = DATEIEN.get(datei_id)
    artikel_df, ausgelassen = _umwandeln(e, d)
    if d.get("geaendert"):
        _profil_lernen(e, d)
    inhalt = kern.excel_erstellen(artikel_df, ausgelassen, e["roh"])
    return datei_antwort(inhalt, f"{Path(e['name']).stem}_bereinigt.xlsx", XLSX)


@router.post("/tabelle/{datei_id}/pdf")
def liste_pdf(datei_id: str, d: dict = Body(...)):
    """Bereinigte Preisliste als PDF (mit Vorschau)."""
    import berichte
    from web.r_pdf import pdf_ablegen
    e = DATEIEN.get(datei_id)
    artikel_df, _ = _umwandeln(e, d)
    spalten = [c for c in WICHTIG if c in artikel_df.columns] + [c for c in artikel_df.columns if c not in WICHTIG]
    r = berichte.preisliste(artikel_df[spalten], e["name"], d.get("waehrung") or "CHF", profil.stil(), (d.get("lieferant") or "").strip())
    return pdf_ablegen(r, f"{Path(e['name']).stem} bereinigt")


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
                   "daten": tabelle(erg["daten"]), "zu_aendern": tabelle(erg["zu_aendern"]), "neu_zeilen": erg["neu_zeilen"]})


@router.post("/vergleich/excel")
def vergleich_excel(d: dict = Body(...)):
    erg = _vergleich(d)
    for art in ("alt", "neu"):
        if d[art].get("geaendert"):
            _profil_lernen(DATEIEN.get(d[art]["id"]), d[art])
    name_alt, name_neu = DATEIEN.get(d["alt"]["id"])["name"], DATEIEN.get(d["neu"]["id"])["name"]
    inhalt = vergleich.excel_erstellen(erg, name_alt, name_neu, d["neu"].get("waehrung") or "CHF")
    return datei_antwort(inhalt, f"Vergleich_{Path(name_neu).stem}.xlsx", XLSX)


@router.post("/vergleich/pdf")
def vergleich_pdf(d: dict = Body(...)):
    import berichte
    from web.r_pdf import pdf_ablegen
    name_alt, name_neu = DATEIEN.get(d["alt"]["id"])["name"], DATEIEN.get(d["neu"]["id"])["name"]
    r = berichte.vergleich(_vergleich(d), name_alt, name_neu, d["neu"].get("waehrung") or "CHF", profil.stil(), (d["neu"].get("lieferant") or "").strip())
    return pdf_ablegen(r, f"Preisvergleich {Path(name_neu).stem}")


# -----------------------------------------------------------------------------
#  Artikel eröffnen
# -----------------------------------------------------------------------------
KI_ERGAENZT = {}           # Datenblatt-Name -> {feld: merkmal} (von der KI gefunden, diese Sitzung)


def datenblatt_ablegen(name, inhalt):
    try:
        text = artikel.datenblatt_text(inhalt)
    except Exception as f:  # noqa: BLE001 – kaputte oder geschützte Datei
        fehler(str(kern.lesefehler(name, inhalt, f)))
    return {"id": DATEIEN.neu({"name": name, "inhalt": inhalt, "text": text}), "name": name, "zeichen": len(text), "size": len(inhalt)}


@router.post("/artikel/datenblatt")
async def datenblatt(datei: UploadFile = File(...)):
    return datenblatt_ablegen(datei.filename, await datei.read())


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
    return datei_antwort(inhalt, "Produktdaten.xlsx", XLSX)
