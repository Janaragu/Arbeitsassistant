"""
web/r_navision.py – Artikel eröffnen: Excel für das Artikelerfassungsjournal in Navision (Logik in navision.py).
Die Zeilen kommen aus einer Preisliste und/oder Datenblättern; Änderungen aus der Tabelle schickt die Seite mit.
"""

from fastapi import APIRouter, Body, File, UploadFile

import artikel
import gedaechtnis
import importtool
import navision
import zustaendigkeit
from web.gemeinsam import DATEIEN, XLSX, datei_antwort, fehler, sauber
from web.r_werkzeuge import KI_ERGAENZT, _umwandeln, nummer_vorschlag

router = APIRouter(prefix="/api/navision")
MAX_ZEILEN = 20000


def _hauefigster(werte):
    zaehler = {}
    for w in werte:
        if w:
            zaehler[w] = zaehler.get(w, 0) + 1
    return max(zaehler, key=zaehler.get) if zaehler else ""


def _aus_liste(name):
    """Herstellercode und PM aus deiner Zuständigkeitsliste."""
    k = gedaechtnis.schluessel(name)
    for z in zustaendigkeit.alle() if len(k) >= 2 else []:
        if k in (gedaechtnis.schluessel(z["hersteller"]), gedaechtnis.schluessel(z["shop"])):
            return {"code": z.get("code") or "", "pm": zustaendigkeit.pm_zu_kuerzel(z["pm_kurz"]) or z["pm_kurz"]}
    return {"code": "", "pm": ""}


def _zeilen(d):
    """Alle Zeilen mit Vorgaben und Änderungen. Rückgabe (zeilen, vorschlag, gruppen); vorschlag["ohne_datenblatt"] = so viele
    Artikel der Preisliste haben kein Datenblatt."""
    alle, aenderungen = dict(d.get("alle") or {}), d.get("aenderungen") or {}
    teilen = alle.get("teilen", True)
    zeilen, preise, nummer_art, marken = [], None, importtool.HERSTELLER, []
    lieferant = (alle.get("lieferant") or "").strip()
    if d.get("preisliste"):
        e = DATEIEN.get(d["preisliste"]["id"])
        if not e["roh"].empty:
            preise, _ = _umwandeln(e, d["preisliste"])
            lieferant = lieferant or (d["preisliste"].get("lieferant") or "").strip()
            marken = [importtool._text(x) for x in preise.get("Hersteller", [])]
            nummer_art = alle.get("nummer_art") or nummer_vorschlag(e, {**d["preisliste"], "lieferant": lieferant}, preise)
    # Marke für die Bezeichnung 1, wo die Liste keine nennt (Preislisten eines Herstellers haben oft keine Spalte dafür)
    marke_vorgabe = alle["marke"] if alle.get("marke") is not None else gedaechtnis.angabe(lieferant, gedaechtnis.MARKE)

    blaetter = {}                                               # Zeile der Preisliste -> Merkmale aus dem Datenblatt
    for datei_id in d.get("datenblaetter") or []:
        e = DATEIEN.get(datei_id)
        m = {**artikel.merkmale_regeln(e["text"]), **KI_ERGAENZT.get(e["name"], {})}
        marken.append(str((m.get("Hersteller") or {}).get("wert") or ""))
        z = artikel.preiszeile_finden(m, e["text"], preise)
        if z is not None:
            blaetter[z.name] = m
        else:
            werte, hinweise = navision.zeile_aus_datenblatt(m, teilen, marke_vorgabe)
            zeilen.append({"id": f"d{datei_id}", "quelle": "Datenblatt", "name": e["name"], "werte": werte, "hinweise": hinweise, "gruppe": ""})
    if preise is not None:
        nur = set(d["nur"]) if d.get("nur") is not None else None
        ohne = d.get("ohne_datenblatt", True) or not d.get("datenblaetter")
        for i, z in preise.head(MAX_ZEILEN).iterrows():
            if i in blaetter or (ohne and (nur is None or i in nur)):
                werte, hinweise, gruppe = navision.zeile_aus_preisliste(z, nummer_art, teilen, marke_vorgabe)
                if i in blaetter:
                    werte = navision.ergaenzen(werte, navision.zeile_aus_datenblatt(blaetter[i], teilen)[0])
                zeilen.append({"id": f"p{i}", "quelle": "Preisliste und Datenblatt" if i in blaetter else "Preisliste",
                               "name": werte["mpn"] or werte["bez1"], "werte": werte, "hinweise": hinweise, "gruppe": gruppe})
    lieferant = lieferant or _hauefigster(marken)

    # Vorschläge: zuerst, was für diesen Lieferanten gemerkt ist
    gruppen_zahl = {}
    for z in zeilen:
        if z["gruppe"]:
            gruppen_zahl[z["gruppe"]] = gruppen_zahl.get(z["gruppe"], 0) + 1
    gruppen = [{"name": g, "anzahl": n, "vorlage": gedaechtnis.angabe(lieferant, gedaechtnis.VORLAGE, g, genau=True)} for g, n in gruppen_zahl.items()] \
        if 2 <= len(gruppen_zahl) <= 40 else []
    marke = _hauefigster(marken) or lieferant
    vorschlag = {"lieferant": lieferant, "kreditor": gedaechtnis.angabe(lieferant, gedaechtnis.KREDITOR),
                 "vorlage": gedaechtnis.angabe(lieferant, gedaechtnis.VORLAGE), "herstellercode": gedaechtnis.angabe(lieferant, gedaechtnis.HERSTELLERCODE),
                 "nummer_art": nummer_art, "marke": marke_vorgabe, "ohne_marke": sum(1 for m in marken if not m) if marken else len(zeilen),
                 "marken": sorted({m for m in marken if m})[:12], "ohne_datenblatt": len(preise) - len(blaetter) if preise is not None else 0,
                 "abgeschnitten": max(0, len(preise) - MAX_ZEILEN) if preise is not None else 0, **{f"liste_{k}": v for k, v in _aus_liste(marke).items()}}
    vorschlag["gemerkt"] = bool(vorschlag["kreditor"] or vorschlag["vorlage"] or vorschlag["herstellercode"] or any(g["vorlage"] for g in gruppen))
    # Solange die Seite nichts anderes schickt, gelten die Vorschläge
    gilt = {f: alle[f] if alle.get(f) is not None else vorschlag[f] for f in ("kreditor", "vorlage", "herstellercode")}
    gilt.update(einheit=alle.get("einheit"), menge=alle.get("menge"))
    pro_gruppe = {g["name"]: g["vorlage"] for g in gruppen if g["vorlage"]}
    pro_gruppe.update({k: v for k, v in (alle.get("gruppen") or {}).items() if v is not None})
    for z in zeilen:
        for f, wert in (aenderungen.get(z["id"]) or {}).items():
            if f in navision.FELDER:
                z["werte"][f] = wert
        navision.fuer_alle_einsetzen(z, gilt, pro_gruppe)
        for f, wert in (aenderungen.get(z["id"]) or {}).items():       # von Hand geleert bleibt leer
            if f in navision.FELDER:
                z["werte"][f] = wert
    return zeilen, vorschlag, gruppen


def _format():
    v = navision.vorlage()
    namen = navision.spaltennamen()
    return {"spalten": [{"feld": f, "name": namen[f], "standard": n, "pflicht": p, "hilfe": h} for f, (n, p, h) in navision.FELDER.items()],
            "vorlage": {k: v[k] for k in ("name", "spalten", "fremd", "fehlt", "spalte_a_ok")} if v else None}


@router.get("/format")
def format_():
    return sauber(_format())


@router.post("/format/vorlage")
async def format_vorlage(datei: UploadFile = File(...)):
    inhalt = await datei.read()
    try:
        navision.vorlage_speichern(inhalt, datei.filename or "")
    except ValueError as f:
        fehler(str(f))
    except Exception as f:  # noqa: BLE001
        fehler(f"Diese Excel kann nicht gelesen werden: {f}")
    return sauber(_format())


@router.delete("/format/vorlage")
def format_vorlage_loeschen():
    navision.vorlage_loeschen()
    return sauber(_format())


@router.post("/format/namen")
def format_namen(d: dict = Body(...)):
    navision.namen_setzen(d.get("namen") or {})
    return sauber(_format())


@router.post("/zeilen")
def zeilen(d: dict = Body(...)):
    liste, vorschlag, gruppen = _zeilen(d)
    bereit = navision.pruefen(liste)
    fehlt = {}
    for z in liste:
        for f in z["fehlt"]:
            fehlt[f] = fehlt.get(f, 0) + 1
    return sauber({"zeilen": [{k: z[k] for k in ("id", "quelle", "name", "gruppe", "werte", "fehlt", "hinweise")} for z in liste],
                   "bereit": bereit, "gesamt": len(liste), "fehlt": sorted(fehlt.items(), key=lambda x: -x[1]),
                   "vorschlag": vorschlag, "gruppen": gruppen, "format": _format()})


@router.post("/excel")
def excel(d: dict = Body(...)):
    liste, vorschlag, gruppen = _zeilen(d)
    navision.pruefen(liste)
    auswahl = d.get("auswahl")
    if auswahl is not None:
        gewaehlt = set(auswahl)
        liste = [z for z in liste if z["id"] in gewaehlt]
    if not liste:
        fehler("Es ist kein Artikel ausgewählt.")
    _merken(d.get("alle") or {}, vorschlag, gruppen)
    return datei_antwort(navision.excel(liste), "Artikelerfassung_Navision.xlsx", XLSX)


def _merken(alle, vorschlag, gruppen):
    """Kreditorennummer, Vorlage-Artikel usw. für diesen Lieferanten merken – beim nächsten Mal sind sie schon ausgefüllt."""
    lieferant = (alle.get("lieferant") or vorschlag["lieferant"] or "").strip()
    if not lieferant:
        return
    for f, feld in (("kreditor", gedaechtnis.KREDITOR), ("vorlage", gedaechtnis.VORLAGE), ("herstellercode", gedaechtnis.HERSTELLERCODE),
                    ("nummer_art", gedaechtnis.NUMMER), ("marke", gedaechtnis.MARKE)):
        if alle.get(f):
            gedaechtnis.angabe_setzen(lieferant, feld, alle[f] if f in ("nummer_art", "marke") else str(alle[f]).replace(" ", ""))
    bekannt = {g["name"] for g in gruppen}
    for gruppe, wert in (alle.get("gruppen") or {}).items():
        if wert and gruppe in bekannt:
            gedaechtnis.angabe_setzen(lieferant, gedaechtnis.VORLAGE, str(wert).replace(" ", ""), gruppe)
