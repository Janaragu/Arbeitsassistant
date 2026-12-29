"""
navision.py – Excel für das Artikelerfassungsjournal in Navision (Artikel eröffnen, ohne Oberfläche testbar)

Regeln des Erfassungsjournals (Artikel & Lager › Artikel erfassen/anlegen › Excel-Import):
  - Spalte A = Vorlage-Artikel; die Reihenfolge der übrigen Spalten ist egal, ihre Namen müssen genau stimmen
  - «Nummer» und «Nummer 2» bleiben immer leer, die vergibt Navision selbst
  - EAN-Code nur mit gültiger 13-stelliger EAN, sonst ganz leer
  - Einheit ist «Stk» oder «Pack»; die Menge pro Verkaufseinheit steht nur bei Pack
  - Einkaufspreis als Zahl in der Währung des Lieferanten, ohne Tausendertrennzeichen

Die Zeilen entstehen aus einer Preisliste (kern.umwandeln) und/oder Datenblättern (artikel.py). Was fehlt, wird gezeigt
und nicht erfunden. Hinterlegt man die leere Vorlage aus Navision, werden deren Spaltennamen und Reihenfolge übernommen.
"""

import io
import json
import re

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

import excel_stil
import importtool
import kern
import lernen

STK, PACK = "Stk", "Pack"

# Feld -> (Spaltenname, Pflicht, Erklärung) – Reihenfolge = Spalten in der Excel, zuerst immer der Vorlage-Artikel
FELDER = {
    "vorlage": ("Vorlage-Artikel", True, "Nummer eines aktiven, ähnlichen Artikels. Gibt Warengruppe und Klassifizierung vor."),
    "mpn": ("Hersteller-Artikelnr.", True, "Originalnummer des Herstellers (MPN), wie in der Preisliste oder im Datenblatt."),
    "bez1": ("Bezeichnung 1", True, "Marke, Modell und Produkttyp."),
    "bez2": ("Bezeichnung 2", False, "Zusatz wie Farbe, Grösse oder Ausführung."),
    "ean": ("EAN-Code", False, "13 Stellen. Hat der Artikel keine EAN, bleibt das Feld leer."),
    "einheit": ("Einheit", True, "Stk oder Pack."),
    "menge": ("Menge pro Verkaufseinheit", False, "Nur bei Pack, zum Beispiel 10."),
    "herstellercode": ("Herstellercode", False, "Nur, wenn der Hersteller ein anderer ist als beim Vorlage-Artikel."),
    "kreditor": ("Kreditorennr.", True, "Lieferantennummer, zum Beispiel A1234."),
    "liefnr": ("Lieferanten-Artikelnr.", False, "Nur, wenn der Lieferant eine eigene Bestellnummer hat."),
    "ek": ("Einkaufspreis", True, "In der Währung des Lieferanten."),
    "vorgaenger": ("Vorgänger", False, "Navision-Nummer des alten Artikels («Nummer», nicht «Nummer 2»)."),
}
IMMER_LEER = {"nummer", "nummer 2", "nr", "nr 2"}       # vergibt Navision beim Anlegen

# Überschriften, an denen die Spalten einer Navision-Vorlage erkannt werden (klein, ohne Sonderzeichen)
SYNONYME = {
    "vorlage": ["vorlage artikel", "vorlageartikel", "vorlage artikelnr", "vorlage artikelnummer", "vorlage nr", "vorlage", "referenzartikel"],
    "mpn": ["hersteller artikelnr", "herstellerartikelnr", "hersteller artikelnummer", "herstellerartikelnummer", "hersteller art nr", "mpn"],
    "bez1": ["bezeichnung 1", "bezeichnung", "beschreibung 1", "beschreibung"],
    "bez2": ["bezeichnung 2", "beschreibung 2"],
    "ean": ["ean code", "ean", "gtin", "ean gtin", "ean nr"],
    "einheit": ["einheit", "einheitencode", "basiseinheit", "basiseinheitencode"],
    "menge": ["menge pro verkaufseinheit", "menge pro einheit", "menge pro ve"],
    "herstellercode": ["herstellercode", "hersteller code"],
    "kreditor": ["kreditorennr", "kreditoren nr", "kreditorennummer", "kreditornr", "kreditor", "lieferantennr", "lieferantennummer"],
    "liefnr": ["lieferanten artikelnr", "lieferantenartikelnr", "lieferanten artikelnummer", "lieferantenartikelnummer", "kred artikelnr",
               "kreditoren artikelnr"],
    "ek": ["einkaufspreis", "einstandspreis", "ek", "ek preis", "einkaufspreis einstandspreis"],
    "vorgaenger": ["vorganger", "vorgaenger", "ersatzartikel", "vorgangerartikel", "vorganger artikel", "vorganger ersatzartikel"],
}

VORLAGE_DATEI = lernen.DATEN / "navision_vorlage.xlsx"


# -----------------------------------------------------------------------------
#  Spaltennamen und Vorlage aus Navision
# -----------------------------------------------------------------------------
def _feld_zu(name):
    n = kern._norm(name)
    return next((f for f, syn in SYNONYME.items() if n in syn), None)


def vorlage_lesen(xlsx_bytes):
    """Leere Vorlage aus Navision ansehen: {blatt, zeile, spalten [Name], felder [Feld oder None], fremd, fehlt, spalte_a_ok}.
    None, wenn keine passende Überschriftenzeile drin ist."""
    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    beste = None
    for ws in wb.worksheets:
        for nr, zeile in enumerate(ws.iter_rows(min_row=1, max_row=20, values_only=True), start=1):
            namen = [str(v).strip() if v is not None else "" for v in zeile]
            while namen and not namen[-1]:
                namen.pop()
            felder, benutzt = [], set()
            for n in namen:
                f = _feld_zu(n) if n else None
                felder.append(f if f not in benutzt else None)
                benutzt.add(f)
            treffer = sum(1 for f in felder if f)
            if treffer >= 3 and (beste is None or treffer > beste[0]):
                beste = (treffer, {"blatt": ws.title, "zeile": nr, "spalten": namen, "felder": felder})
    wb.close()
    if not beste:
        return None
    v = beste[1]
    v["fremd"] = [n for n, f in zip(v["spalten"], v["felder"]) if n and not f and kern._norm(n) not in IMMER_LEER]
    v["fehlt"] = [FELDER[f][0] for f in FELDER if FELDER[f][1] and f not in v["felder"]]
    v["spalte_a_ok"] = bool(v["felder"]) and v["felder"][0] == "vorlage"
    return v


def vorlage_speichern(xlsx_bytes, name=""):
    v = vorlage_lesen(xlsx_bytes)
    if not v:
        raise ValueError("In dieser Excel erkenne ich keine Spalten aus dem Erfassungsjournal (z.B. «Vorlage-Artikel», «Bezeichnung 1»).")
    lernen.DATEN.mkdir(exist_ok=True)
    VORLAGE_DATEI.write_bytes(xlsx_bytes)
    v["name"] = name
    lernen.wert_setzen("navision_vorlage", json.dumps(v, ensure_ascii=False))
    return v


def vorlage():
    """Hinterlegte Vorlage oder None."""
    try:
        v = json.loads(lernen.wert("navision_vorlage") or "null")
    except ValueError:
        v = None
    return v if v and VORLAGE_DATEI.exists() else None


def vorlage_loeschen():
    lernen.wert_setzen("navision_vorlage", "")
    VORLAGE_DATEI.unlink(missing_ok=True)


def spaltennamen():
    """{feld: Name}: aus der Vorlage, sonst selbst geändert, sonst Standard."""
    namen = {f: n for f, (n, _, _) in FELDER.items()}
    try:
        namen.update({f: n for f, n in json.loads(lernen.wert("navision_namen") or "{}").items() if f in FELDER and str(n).strip()})
    except ValueError:
        pass
    v = vorlage()
    if v:
        namen.update({f: n for n, f in zip(v["spalten"], v["felder"]) if f})
    return namen


def namen_setzen(namen):
    lernen.wert_setzen("navision_namen", json.dumps({f: str(n).strip() for f, n in namen.items()
                                                     if f in FELDER and str(n or "").strip() and str(n).strip() != FELDER[f][0]}, ensure_ascii=False))


# -----------------------------------------------------------------------------
#  Bezeichnung aufteilen: 1 = Marke, Modell, Typ · 2 = Farbe, Grösse, Ausführung
# -----------------------------------------------------------------------------
FARBEN = (r"weiss|weiß|schwarz|grau|silber|silbern|anthrazit|rot|blau|grün|gelb|orange|braun|beige|creme|gold|golden|kupfer|messing|chrom|nickel|"
          r"bronze|titan|aluminium|alu|edelstahl|transparent|klar|matt|glänzend|opal|bunt|natur|eiche|nussbaum|rosa|pink|violett|türkis|"
          r"white|black|grey|gray|silver|red|blue|green|yellow|brown")
AUSFUEHRUNG = re.compile(
    rf"(?i)^(?:(?:{FARBEN})(?:e[rsnm]?)?(?:[/-]\w+)?|(?:warm|kalt|neutral|tageslicht|ultrawarm|super)-?weiss|(?:hell|dunkel)(?:{FARBEN})|"
    r"\d{4}(?:[-/–]\d{4})?k|ip\d{2}|dimmbar|nicht|rgbw?|cct|dali|triac|inkl\.?|inklusive|exkl\.?|mit|ohne|links|rechts|"
    r"(?:ø|d=?)\d[\d.,]*(?:mm|cm|m)?|\d[\d.,]*(?:mm|cm|m)|\d+[\d.,]*x\d+[\d.,x]*(?:mm|cm|m)|grösse|gr\.|\d+er-?(?:set|pack)|"
    r"unterputz|aufputz|up|ap|eckig|rund|quadratisch)[,;.]?$")
EINHEIT_FOLGT = re.compile(r"(?i)^(?:mm|cm|m|k|kelvin)[,;.]?$")
TRENNER = re.compile(r"\s+[-–|]\s+|[,;]\s+|\s+/\s+")


def bezeichnung_teilen(text, marke="", teilen=True):
    """«Panel Aurora 36W 4000K weiss, IP44», «Lumina» -> («Lumina Panel Aurora 36W», «4000K weiss, IP44»). Kein Wort geht verloren."""
    text = re.sub(r"\s+", " ", str(text or "")).strip(" ,;")
    marke = re.sub(r"\s+", " ", str(marke or "")).strip()
    eins, zwei = text, ""
    if teilen and text:
        woerter = text.split(" ")
        # die Marke am Anfang zählt nicht als Produktname
        start = len(marke.split()) if marke and kern._norm(text).startswith(kern._norm(marke)) else 0
        schnitt = None
        for i, w in enumerate(woerter):
            folgt = woerter[i + 1] if i + 1 < len(woerter) else ""
            if i >= start + (1 if marke else 2) and (AUSFUEHRUNG.match(w) or re.fullmatch(r"[\d.,x]+", w) and EINHEIT_FOLGT.match(folgt)):
                schnitt = sum(len(x) + 1 for x in woerter[:i])
                break
        trenner = next((m for m in TRENNER.finditer(text) if len(text[:m.start()].split()) >= start + (1 if marke else 2)), None)
        if trenner and (schnitt is None or trenner.start() < schnitt):
            eins, zwei = text[:trenner.start()], text[trenner.end():]
        elif schnitt is not None:
            eins, zwei = text[:schnitt], text[schnitt:]
        eins, zwei = eins.strip(" ,;"), zwei.strip(" ,;")
    if marke and eins and kern._norm(marke) not in kern._norm(eins):
        eins = f"{marke} {eins}"
    return eins, zwei


# -----------------------------------------------------------------------------
#  Einheit
# -----------------------------------------------------------------------------
STUECK = {"stk", "st", "stuck", "stueck", "stck", "pcs", "pc", "pce", "piece", "pieces", "ea", "each", "set", "satz", "paar", "pair", "garnitur", "kit"}
PACKUNG = {"pack", "pck", "pak", "pkg", "packung", "packungen", "ve", "vpe", "karton", "ktn", "krt", "box", "schachtel", "beutel", "blister", "bund", "dose", "pkt", "paket"}


def einheit_lesen(text, ve=None):
    """«Stück» -> (Stk, None), «10er Pack» -> (Pack, 10), «m» -> ("", None). Rückgabe (einheit, menge, hinweis)."""
    roh = kern._zelle(text)
    if not roh:
        return "", None, ""
    zahl = re.search(r"\d+", roh)
    wort = kern._norm(re.sub(r"[\d.,]+(?:er)?", " ", roh)).split()
    menge = int(zahl.group()) if zahl and int(zahl.group()) > 1 else (int(ve) if ve and ve == ve and ve > 1 else None)
    if any(w in PACKUNG or w.startswith("pack") for w in wort):
        return PACK, menge, ""
    if any(w in STUECK for w in wort) or not wort and zahl and int(zahl.group()) == 1:
        besonders = next((w for w in wort if w in {"set", "satz", "paar", "pair", "garnitur", "kit"}), None)
        return STK, None, f"Einheit in der Liste: «{roh}»" if besonders else ""
    return "", None, f"Einheit «{roh}» gibt es im Journal nicht – bitte Stk oder Pack wählen"


# -----------------------------------------------------------------------------
#  Zeilen bilden
# -----------------------------------------------------------------------------
def _leer():
    return {f: "" for f in FELDER}


def _ean(text):
    """(EAN oder "", Hinweis)"""
    roh = importtool._text(text)
    if not roh:
        return "", ""
    ean, ok = kern.ean_bereinigen(roh)
    if ok and len(ean) == 13:
        return ean, ""
    grund = f"hat {len(ean)} statt 13 Stellen" if len(ean) != 13 else "hat eine falsche Prüfziffer"
    return "", f"EAN {ean or roh} {grund} und bleibt leer"


def zeile_aus_preisliste(z, nummer_art=importtool.HERSTELLER, teilen=True, marke=""):
    """Eine Zeile aus kern.umwandeln() -> (werte, hinweise, gruppe). `marke`: falls die Liste keine nennt."""
    w, hinweise = _leer(), []
    w["mpn"], w["liefnr"] = importtool.nummern(z, nummer_art)
    marke = importtool._text(z.get("Hersteller")) or marke
    w["bez1"], w["bez2"] = bezeichnung_teilen(importtool._text(z.get("Bezeichnung")), marke, teilen)
    w["ean"], h = _ean(z.get("EAN"))
    hinweise += [h] if h else []
    w["einheit"], menge, h = einheit_lesen(importtool._text(z.get("Einheit")), importtool._zahl(z.get("Verpackungsmenge")))
    hinweise += [h] if h else []
    w["menge"] = str(menge) if menge and w["einheit"] == PACK else ""
    ek = importtool._zahl(z.get("Einkaufspreis"))
    w["ek"] = importtool.preis_text(ek) if ek is not None else ""
    # Aus der Preisliste nur, was den Preis betrifft (der Rest wird hier selbst geprüft)
    hinweise += [h for h in importtool._text(z.get("Hinweis")).split("; ") if re.search(r"(?i)umgerechnet|unlesbar|ergibt|höher als", h)]
    return w, hinweise, importtool._text(z.get("Warengruppe"))


def zeile_aus_datenblatt(merkmale, teilen=True, marke=""):
    """Merkmale aus artikel.py -> (werte, hinweise)."""
    def wert(feld):
        return str((merkmale.get(feld) or {}).get("wert") or "").strip()
    w, hinweise = _leer(), []
    w["mpn"] = wert("Artikelnummer")
    name = " ".join(x for x in (wert("Typ"), "" if re.search(r"(?i)\d\s?W\b", wert("Typ")) else wert("Leistung")) if x)
    w["bez1"], w["bez2"] = bezeichnung_teilen(name, wert("Hersteller") or marke, teilen)
    zusatz = [x for x in (wert("Farbtemperatur"), wert("Sockel"), wert("Schutzart")) if x and kern._norm(x).replace(" ", "") not in
              kern._norm(f"{w['bez1']} {w['bez2']}").replace(" ", "")]
    w["bez2"] = ", ".join(x for x in [w["bez2"], *zusatz] if x)
    w["ean"], h = _ean(wert("EAN"))
    hinweise += [h] if h else []
    ek = kern.preis_lesen(wert("Einkaufspreis"))
    w["ek"] = importtool.preis_text(ek) if ek is not None else ""
    return w, hinweise


def ergaenzen(werte, andere):
    """Lücken aus dem Datenblatt füllen (Preisliste geht vor)."""
    return {f: werte[f] or andere[f] for f in FELDER}


def fuer_alle_einsetzen(zeile, alle, gruppen):
    """Angaben, die für alle gelten (Kreditor, Vorlage-Artikel …), wo die Zeile selbst nichts hat."""
    w = zeile["werte"]
    vorlage_gruppe = (gruppen or {}).get(zeile.get("gruppe") or "", "")
    w["vorlage"] = w["vorlage"] or vorlage_gruppe or alle.get("vorlage") or ""
    for f in ("kreditor", "herstellercode"):
        w[f] = w[f] or alle.get(f) or ""
    if alle.get("einheit") in (STK, PACK):
        w["einheit"] = alle["einheit"]
        zeile["hinweise"] = [h for h in zeile["hinweise"] if not h.startswith("Einheit")]
    w["einheit"] = w["einheit"] or (STK if not any(h.startswith("Einheit «") for h in zeile["hinweise"]) else "")
    if w["einheit"] == PACK and not w["menge"] and str(alle.get("menge") or "").isdigit():
        w["menge"] = str(alle["menge"])


def aufraeumen(w):
    """Werte so, wie das Journal sie verlangt (auch nach Änderungen von Hand)."""
    w = {f: re.sub(r"\s+", " ", str(w.get(f) or "")).strip() for f in FELDER}
    for f in ("vorlage", "kreditor", "herstellercode", "vorgaenger"):
        w[f] = w[f].replace(" ", "")
    n = kern._norm(w["einheit"])
    w["einheit"] = STK if n in STUECK else PACK if n in PACKUNG else w["einheit"]
    if w["einheit"] != PACK:
        w["menge"] = ""
    ek = kern.preis_lesen(w["ek"])
    w["ek"] = importtool.preis_text(ek) if ek is not None else w["ek"]
    return w


def pruefen(zeilen):
    """Ergänzt jede Zeile um `fehlt` (Pflichtangaben) und `hinweise`. Rückgabe: Anzahl bereiter Zeilen."""
    namen = spaltennamen()
    eans, nummern = {}, {}
    for z in zeilen:
        w = z["werte"] = aufraeumen(z["werte"])
        fehlt, hinweise = [], list(z["hinweise"])
        for f, (_, pflicht, _) in FELDER.items():
            if pflicht and not w[f]:
                fehlt.append(namen[f])
        if w["ean"]:
            ean, h = _ean(w["ean"])
            if h:
                hinweise.append(h)
            w["ean"] = ean
        if w["einheit"] and w["einheit"] not in (STK, PACK):
            fehlt.append(namen["einheit"])
            hinweise.append(f"Einheit «{w['einheit']}»: erlaubt sind nur Stk und Pack")
        if w["einheit"] == PACK and not (w["menge"].isdigit() and int(w["menge"]) > 0):
            fehlt.append(namen["menge"])
        ek = kern.preis_lesen(w["ek"])
        if w["ek"] and (ek is None or ek <= 0):
            fehlt.append(namen["ek"])
            hinweise.append(f"Preis «{w['ek']}» ist nicht brauchbar")
        for f, was in (("vorlage", "Vorlage-Artikel"), ("vorgaenger", "Vorgänger")):
            if w[f] and w[f] == w["mpn"]:
                hinweise.append(f"{was} ist gleich wie die Hersteller-Artikelnr. – gefragt ist die Navision-Nummer")
        if w["ean"]:
            eans.setdefault(w["ean"], []).append(z)
        if w["mpn"]:
            nummern.setdefault(w["mpn"].upper(), []).append(z)
        z["fehlt"], z["hinweise"] = list(dict.fromkeys(fehlt)), list(dict.fromkeys(hinweise))
    for gleiche in eans.values():
        if len(gleiche) > 1:
            for z in gleiche:
                z["hinweise"].append(f"EAN {z['werte']['ean']} kommt {len(gleiche)}-mal vor – sie muss eindeutig sein")
    for gleiche in nummern.values():
        if len(gleiche) > 1:
            for z in gleiche:
                z["hinweise"].append(f"Hersteller-Artikelnr. kommt {len(gleiche)}-mal vor")
    return sum(1 for z in zeilen if not z["fehlt"])


# -----------------------------------------------------------------------------
#  Excel
# -----------------------------------------------------------------------------
TEXTFELDER = ("vorlage", "mpn", "bez1", "bez2", "ean", "einheit", "herstellercode", "kreditor", "liefnr", "vorgaenger")
BREITEN = {"vorlage": 16, "mpn": 24, "bez1": 46, "bez2": 34, "ean": 17, "einheit": 10, "menge": 14, "herstellercode": 16, "kreditor": 15,
           "liefnr": 22, "ek": 14, "vorgaenger": 14}


def _zelle_setzen(c, feld, wert):
    if wert in (None, ""):
        c.value = None
        return
    if feld == "ek":
        c.value = kern.preis_lesen(wert)
        c.number_format = "0.00##"                  # kein Tausendertrennzeichen
    elif feld == "menge":
        c.value = int(wert)
        c.number_format = "0"
    else:
        c.value = str(wert)
        c.number_format = "@"                       # als Text: führende Nullen und 13-stellige EAN bleiben


def excel(zeilen):
    """Eine saubere Tabelle ohne Zusatzblätter; in die hinterlegte Navision-Vorlage gefüllt, falls vorhanden."""
    v, namen = vorlage(), spaltennamen()
    if v:
        wb = load_workbook(VORLAGE_DATEI)
        ws = wb[v["blatt"]] if v["blatt"] in wb.sheetnames else wb.worksheets[0]
        start = v["zeile"] + 1
        for alt in ws.iter_rows(min_row=start, max_row=max(start, ws.max_row)):       # Beispielzeilen der Vorlage leeren
            for c in alt:
                c.value = None
        for i, z in enumerate(zeilen):
            for spalte, feld in enumerate(v["felder"], start=1):
                if feld:
                    _zelle_setzen(ws.cell(start + i, spalte), feld, z["werte"].get(feld))
        for tabelle in ws.tables.values():                                            # Excel-Tabelle an die Zeilenzahl anpassen
            anfang, ende = tabelle.ref.split(":")
            tabelle.ref = f"{anfang}:{re.sub(r'[0-9]+', '', ende)}{max(start, start + len(zeilen) - 1)}"
            if tabelle.autoFilter:
                tabelle.autoFilter.ref = tabelle.ref
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "Artikel"
        # Spalten ohne Inhalt weglassen, ausser den Pflichtfeldern
        felder = [f for f, (_, pflicht, _) in FELDER.items() if pflicht or any(z["werte"].get(f) for z in zeilen) or f in ("bez2", "ean")]
        ws.append([namen[f] for f in felder])
        for i, z in enumerate(zeilen, start=2):
            for spalte, feld in enumerate(felder, start=1):
                _zelle_setzen(ws.cell(i, spalte), feld, z["werte"].get(feld))
        excel_stil.kopf(ws)
        excel_stil.zellen(ws)
        for spalte, feld in enumerate(felder, start=1):
            buchstabe = get_column_letter(spalte)
            ws.column_dimensions[buchstabe].width = max(BREITEN[feld], len(namen[feld]) + 3)
            if feld in ("ek", "menge"):
                excel_stil.zahlenspalte(ws, buchstabe)
        excel_stil.abschliessen(ws, filter_an=False)
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()
