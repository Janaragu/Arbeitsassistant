"""
artikel.py – Artikeleröffnung: technische Daten aus Datenblättern lesen, Titel/Kurzbeschreibung vorschlagen

Grundsatz: nichts erfinden. Jeder Wert hat eine Herkunft (Datenblatt, Preisliste, KI, manuell), eine
Sicherheit (sicher/unsicher/manuell) und die Textstelle, aus der er stammt.
  sicher   = Wert steht in einer Zeile mit passender Beschriftung («Lichtstrom: 4'300 lm»), eindeutig
  unsicher = Wert nur irgendwo im Text, mehrere verschiedene Werte, oder von der KI gefunden
"""

import io
import json
import re
import unicodedata

import pdfplumber
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font

import ki
import kern

SICHER, UNSICHER, MANUELL = "sicher", "unsicher", "manuell"

SOCKEL = r"\b(E27|E14|E40|GU10|GU5[.,]3|GX5[.,]3|G9|G4|GY6[.,]35|R7s|G13|G5|2G11|GX53|GX24q|G24q|B22d?|B15d?|MR16|AR111|S14[sd])\b"

# Feld -> (Beschriftung, Wert-Muster, in anderen Zeilen nach abweichenden Werten suchen?)
FELDER = {
    "Leistung": (r"(nenn)?leistung|leistungsaufnahme|\bpower\b|wattage", r"(\d+(?:[.,]\d+)?)\s?W\b", True),
    "Lichtstrom": (r"lichtstrom|luminous flux|\blumen\b", r"(\d[\d'’ ]*\d|\d)\s?lm\b(?!\s*/\s*W)", True),
    "Farbtemperatur": (r"farbtemperatur|lichtfarbe|\bcct\b|colou?r temperature",
                       r"(\d{4})\s?(?:[-–]\s?(\d{4})\s?)?K\b", True),
    "CRI": (r"\bcri\b|\bra\b|farbwiedergabe", r"((?:>|≥|>=)\s?)?(\d{2})\b(?!\s?(?:W|K|lm|mm|h|%))", False),
    "Schutzart": (r"schutzart|\bip\b|protection", r"\bIP\s?([0-6X][0-9X])\b", True),
    "Sockel": (r"sockel|fassung|\bbase\b|\bcap\b", SOCKEL, True),
    "Dimmbar": (r"dimm", None, False),
    "Lebensdauer": (r"lebensdauer|lifetime|life time",
                    r"(L\d{2}(?:B\d{2})?\s)?(\d[\d'’ .]*\d|\d)\s?(?:h|std\.?|stunden|hours)\b", False),
    "Abmessungen": (r"abmessung|\bmasse\b|maße|dimension|grösse|größe|durchmesser",
                    r"(?:Ø\s?)?\d+(?:[.,]\d+)?(?:\s?[x×]\s?\d+(?:[.,]\d+)?){0,2}\s?mm", False),
    "Gewicht": (r"gewicht|weight", r"(\d+(?:[.,]\d+)?)\s?(kg|g)\b", False),
    "Energieeffizienzklasse": (r"energieeffizienz|effizienzklasse|\beek\b|energy (efficiency )?class",
                               r"(?:klasse|eek|class)\s*[:\-]?\s*([A-G])\b", False),
}
STAMMFELDER = ("Artikelnummer", "EAN", "Hersteller", "Typ")
PREISFELDER = ("Einkaufspreis", "UVP")
ALLE_FELDER = STAMMFELDER + tuple(FELDER) + PREISFELDER

TITEL_VORLAGE = ("{Hersteller} {Typ}[ {Sockel}][ {Leistung}][ {Lichtstrom}][ {Farbtemperatur}][ {Schutzart}]")
BESCHREIBUNG_VORLAGE = ("{Typ} von {Hersteller}[ mit {Leistung}][ und {Lichtstrom}].[ Farbtemperatur "
                        "{Farbtemperatur}][, Farbwiedergabe CRI {CRI}].[ Sockel {Sockel}.][ Schutzart {Schutzart}.]"
                        "[ Dimmbar: {Dimmbar}.][ Lebensdauer {Lebensdauer}.]")

PRODUKTWOERTER = r"LED|Lampe|Leuchte|Panel|Spot|Downlight|Strahler|Röhre|Band|Treiber|Schalter|Steckdose|Leiste|Filament"


def merkmal(wert, sicherheit, herkunft, quelle="", hinweis=""):
    return {"wert": wert, "sicherheit": sicherheit, "herkunft": herkunft, "quelle": quelle[:160], "hinweis": hinweis}


# -----------------------------------------------------------------------------
#  Datenblatt lesen
# -----------------------------------------------------------------------------

def datenblatt_text(pdf_bytes):
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return "\n".join(seite.extract_text() or "" for seite in pdf.pages)


def _zahl(t):
    return re.sub(r"[’' ]", "", t).replace(",", ".")


def _normalisieren(feld, m):
    if feld == "Leistung":
        return f"{_zahl(m.group(1))} W"
    if feld == "Lichtstrom":
        return f"{_zahl(m.group(1))} lm"
    if feld == "Farbtemperatur":
        return f"{m.group(1)}–{m.group(2)} K" if m.group(2) else f"{m.group(1)} K"
    if feld == "CRI":
        vergleich = (m.group(1) or "").strip().replace(">=", "≥")
        return f"{vergleich} {m.group(2)}".strip()
    if feld == "Schutzart":
        return f"IP{m.group(1)}"
    if feld == "Sockel":
        return m.group(1).replace(",", ".")
    if feld == "Lebensdauer":
        return f"{(m.group(1) or '').strip()} {int(float(_zahl(m.group(2))))} h".strip()
    if feld == "Abmessungen":
        return re.sub(r"\s?[x×]\s?", " × ", m.group(0)).replace(",", ".")
    if feld == "Gewicht":
        return f"{_zahl(m.group(1))} {m.group(2)}"
    if feld == "Energieeffizienzklasse":
        return m.group(1)
    return m.group(0)


def _dimmbar(zeile):
    z = zeile.lower()
    if re.search(r"nicht dimmbar|non[- ]?dimmable|not dimmable|dimmbar:\s*nein", z):
        return "nein"
    if re.search(r"dimmbar|dimmable|dali|1-10\s?v|phasen(an|ab)schnitt|push", z):
        details = [d for d in ("DALI", "1-10 V", "Phasenabschnitt", "Phasenanschnitt", "Push") if d.lower() in z]
        return "ja" + (f" ({', '.join(details)})" if details else "")
    return None


def merkmale_regeln(text):
    """Technische Daten und Stammdaten aus dem Datenblatt-Text (ohne KI)."""
    zeilen = [z.strip() for z in text.splitlines() if z.strip()]
    ergebnis = {}
    for feld, (beschriftung, muster, rest_pruefen) in FELDER.items():
        mit_label = [z for z in zeilen if re.search(beschriftung, z, re.IGNORECASE)]
        if feld == "Dimmbar":
            werte = [(w, z) for z in mit_label if (w := _dimmbar(z))]
            if werte:
                ergebnis[feld] = merkmal(werte[0][0], SICHER if len({w for w, _ in werte}) == 1 else UNSICHER,
                                         "Datenblatt", werte[0][1])
            continue
        gefunden = []
        for z in mit_label:
            label = re.search(beschriftung, z, re.IGNORECASE)
            m = re.search(muster, z[label.start():], re.IGNORECASE)    # Wert nach der Beschriftung
            if m:
                gefunden.append((_normalisieren(feld, m), z))
        if gefunden:
            wert, quelle = gefunden[0]
            andere = {w for w, _ in gefunden} - {wert}
            if rest_pruefen:
                for z in zeilen:
                    if z in mit_label:
                        continue
                    andere |= {_normalisieren(feld, m) for m in re.finditer(muster, z, re.IGNORECASE)} - {wert}
            ergebnis[feld] = merkmal(wert, UNSICHER if andere else SICHER, "Datenblatt", quelle,
                                     f"weitere Werte im Datenblatt: {', '.join(sorted(andere))}" if andere else "")
            continue
        # ohne Beschriftung: irgendwo im Text -> unsicher
        for z in zeilen:
            m = re.search(muster, z, re.IGNORECASE)
            if m and feld not in ("CRI", "Energieeffizienzklasse", "Gewicht", "Lebensdauer"):
                ergebnis[feld] = merkmal(_normalisieren(feld, m), UNSICHER, "Datenblatt", z, "ohne Beschriftung gefunden")
                break

    # Stammdaten
    for z in zeilen:
        m = re.search(r"(?:art(?:ikel)?\.?\s?-?\s?nr\.?|artikelnummer|bestellnummer|bestell-?nr\.?|item no\.?)"
                      r"\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-./]{2,})", z, re.IGNORECASE)
        if m and "Artikelnummer" not in ergebnis:
            ergebnis["Artikelnummer"] = merkmal(m.group(1).rstrip(".)"), SICHER, "Datenblatt", z)
        for kandidat in re.findall(r"\b\d{13}\b", z):
            if "EAN" not in ergebnis and kern.ean_pruefen(kandidat)[1]:
                ergebnis["EAN"] = merkmal(kandidat, SICHER if re.search(r"ean|gtin", z, re.IGNORECASE) else UNSICHER,
                                          "Datenblatt", z)
        m = re.search(r"(?:hersteller|marke|brand|manufacturer)\s*[:\-]\s*(.+)", z, re.IGNORECASE)
        if m and "Hersteller" not in ergebnis:
            ergebnis["Hersteller"] = merkmal(m.group(1).strip(), SICHER, "Datenblatt", z)
    if "Hersteller" not in ergebnis:
        firma = next((z for z in zeilen[:5] if re.search(r"\b(AG|GmbH|SA|Ltd|Inc|KG)\b", z)), None)
        if firma:
            ergebnis["Hersteller"] = merkmal(re.sub(r"\s*\b(AG|GmbH|SA|Ltd|Inc|KG)\b.*", "", firma).strip(),
                                             UNSICHER, "Datenblatt", firma, "aus dem Firmennamen")
    typ = next((z for z in zeilen[:8] if re.search(PRODUKTWOERTER, z, re.IGNORECASE) and ":" not in z), None)
    if typ:
        sauber = re.sub(r"^(Datenblatt|Produktdatenblatt|Data ?sheet)\s*", "", typ, flags=re.IGNORECASE)
        sauber = re.sub(r"\s*\((Fantasiedaten|.*?Muster.*?)\)", "", sauber).strip()
        ergebnis["Typ"] = merkmal(sauber, UNSICHER, "Datenblatt", typ, "aus der Überschrift")
    return ergebnis


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def merkmale_ki(text, merkmale):
    """Sucht fehlende Felder mit der lokalen KI. Übernommen wird nur, was nachweislich im Text steht
    (Zitat und Zahl müssen vorkommen). KI-Werte sind immer «unsicher». Rückgabe: (merkmale, info)."""
    fehlend = [f for f in FELDER if f not in merkmale]
    if not fehlend:
        return merkmale, None
    schema = {"type": "object", "properties": {
        f: {"type": "object", "properties": {"wert": {"type": "string"}, "zitat": {"type": "string"}},
            "required": ["wert", "zitat"]} for f in fehlend}, "required": fehlend}
    prompt = ("Lies aus diesem Datenblatt (Licht & Haustechnik) die folgenden technischen Daten: "
              f"{', '.join(fehlend)}. Für jedes Feld: «wert» mit Einheit und «zitat» = die Textstelle wörtlich. "
              "Steht ein Wert NICHT im Text, wert und zitat leer lassen. Nichts schätzen oder erfinden.\n\n"
              f"Datenblatt:\n{text[:5000]}")
    erg, info = ki.json_anfrage("datenblatt", "Du liest technische Datenblätter genau. Nur JSON. Erfinde nichts.",
                                prompt, schema)
    text_norm = _norm(text)
    neu = dict(merkmale)
    for f in fehlend:
        e = erg.get(f) or {}
        wert, zitat = (e.get("wert") or "").strip(), (e.get("zitat") or "").strip()
        if not wert or not zitat or _norm(zitat) not in text_norm:
            continue
        zahlen = re.findall(r"\d+", wert)
        if zahlen and not all(z in re.sub(r"[’' ]", "", zitat) for z in zahlen):
            continue
        neu[f] = merkmal(wert, UNSICHER, "KI", zitat, "von der KI gefunden, bitte prüfen")
    return neu, info


# -----------------------------------------------------------------------------
#  Preisliste dazunehmen
# -----------------------------------------------------------------------------

def preiszeile_finden(merkmale, text, preise):
    """Passende Zeile der Preisliste: gleiche Artikelnummer/EAN, sonst Artikelnummer kommt im Datenblatt vor."""
    if preise is None or preise.empty:
        return None
    artnr = (merkmale.get("Artikelnummer") or {}).get("wert", "").upper()
    ean = (merkmale.get("EAN") or {}).get("wert", "")
    for i, z in preise.iterrows():
        if (artnr and str(z.get("Artikelnummer", "")).upper() == artnr) or (ean and str(z.get("EAN", "")) == ean):
            return z
    for i, z in preise.iterrows():
        nr = str(z.get("Artikelnummer", "")).strip()
        if nr and re.search(rf"(?<![\w-]){re.escape(nr)}(?![\w-])", text):
            return z
    return None


def mit_preisliste(merkmale, zeile):
    neu = dict(merkmale)
    if zeile is None:
        return neu
    for feld, spalte in (("Artikelnummer", "Artikelnummer"), ("EAN", "EAN"), ("Hersteller", "Hersteller"),
                         ("Typ", "Bezeichnung"), ("Einkaufspreis", "Einkaufspreis"), ("UVP", "UVP")):
        wert = zeile.get(spalte)
        if wert is None or (isinstance(wert, float) and wert != wert) or str(wert).strip() == "":
            continue
        wert = f"{wert:.2f}" if isinstance(wert, float) else str(wert).strip()
        alt = neu.get(feld)
        hinweis = f"Datenblatt: {alt['wert']}" if alt and alt["wert"] != wert and feld not in ("Typ", "Hersteller") else ""
        neu[feld] = merkmal(wert, UNSICHER if hinweis else SICHER, "Preisliste", f"{spalte}: {wert}", hinweis)
    return neu


# -----------------------------------------------------------------------------
#  Titel und Kurzbeschreibung nach festen Regeln
# -----------------------------------------------------------------------------

def vorlage_fuellen(vorlage, merkmale):
    """{Feld} = Wert; Teile in [ ] fallen weg, wenn ein Feld darin fehlt. Rückgabe: (text, unsicher?)"""
    werte = {f: m["wert"] for f, m in merkmale.items() if m and m.get("wert")}
    verwendet = set()

    def gruppe(m):
        felder = re.findall(r"\{(\w[\w-]*)\}", m.group(1))
        if all(f in werte for f in felder):
            verwendet.update(felder)
            return re.sub(r"\{(\w[\w-]*)\}", lambda x: werte[x.group(1)], m.group(1))
        return ""

    text = re.sub(r"\[([^\[\]]*)\]", gruppe, vorlage)

    def einzel(m):
        verwendet.add(m.group(1))
        return werte.get(m.group(1), "")

    text = re.sub(r"\{(\w[\w-]*)\}", einzel, text)
    text = re.sub(r"\s+([.,])", r"\1", text)            # « ." -> «.»
    text = re.sub(r"([.,])\1+", r"\1", text)            # «..» -> «.»
    text = re.sub(r"^\s*[.,]\s*|(?<=\.)\s*,", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    unsicher = any(merkmale.get(f, {}).get("sicherheit") == UNSICHER for f in verwendet if merkmale.get(f))
    return text, unsicher


# -----------------------------------------------------------------------------
#  Zielformat (Vorlagen-Excel) und Export
# -----------------------------------------------------------------------------

SYNONYME = {
    "Artikelnummer": ["artikelnr", "artikelnummer", "art nr", "lieferantennr", "bestellnr", "bestellnummer", "sku"],
    "EAN": ["ean", "gtin", "barcode"],
    "Titel": ["titel", "produktname", "artikelname", "name"],
    "Kurzbeschreibung": ["kurzbeschreibung", "beschreibung", "kurztext", "text"],
    "Hersteller": ["hersteller", "marke", "brand"],
    "Typ": ["typ", "produkttyp", "bezeichnung"],
    "Leistung": ["leistung", "watt"], "Lichtstrom": ["lichtstrom", "lumen"],
    "Farbtemperatur": ["farbtemperatur", "lichtfarbe", "kelvin"], "CRI": ["cri", "ra", "farbwiedergabe"],
    "Schutzart": ["schutzart", "ip"], "Sockel": ["sockel", "fassung"], "Dimmbar": ["dimmbar", "dimmbarkeit"],
    "Lebensdauer": ["lebensdauer"], "Abmessungen": ["abmessungen", "abmessung", "masse", "dimension"],
    "Gewicht": ["gewicht"], "Energieeffizienzklasse": ["eek", "energieeffizienzklasse", "effizienzklasse"],
    "Einkaufspreis": ["ek", "einkaufspreis", "nettopreis"], "UVP": ["uvp", "vk", "verkaufspreis"],
}
ZIELFELDER = ("Titel", "Kurzbeschreibung") + ALLE_FELDER


def vorlage_spalten(xlsx_bytes):
    """Spaltenüberschriften der Vorlagen-Excel (erste gefüllte Zeile)."""
    wb = load_workbook(io.BytesIO(xlsx_bytes), read_only=True)
    for zeile in wb.worksheets[0].iter_rows(values_only=True):
        werte = [str(v).strip() for v in zeile if v is not None and str(v).strip()]
        if werte:
            wb.close()
            return werte
    wb.close()
    return []


def _ohne_einheit(spalte):
    return re.sub(r"[\[(].*?[\])]", "", spalte).strip()


def spalten_zuordnen(spalten):
    """Vorlagen-Spalte -> Feld (oder None), über Namen und Synonyme."""
    zuordnung, benutzt = {}, set()
    for s in spalten:
        n = _norm(_ohne_einheit(s))
        treffer = next((f for f, syn in SYNONYME.items() if f not in benutzt and (n == _norm(f) or n in syn)), None)
        if not treffer:
            treffer = next((f for f, syn in SYNONYME.items()
                            if f not in benutzt and any(n.startswith(w) for w in syn if len(w) > 3)), None)
        zuordnung[s] = treffer
        if treffer:
            benutzt.add(treffer)
    return zuordnung


def _zellwert(spalte, wert):
    """Mit Einheit in der Überschrift («Leistung [W]») nur die Zahl eintragen."""
    if re.search(r"[\[(].+[\])]", spalte):
        m = (re.search(r"(\d+(?:\.\d+)?)\s?(?:W|lm|K|h|kg|g|mm)\b", str(wert))
             or re.match(r"^\s*(\d+(?:\.\d+)?)", str(wert)))
        if m:
            zahl = float(m.group(1))
            return int(zahl) if zahl.is_integer() else zahl
    return wert


GELB = "FFF2CC"


def excel_erstellen(artikel_liste, spalten, zuordnung):
    """artikel_liste: [{"merkmale": {...}, "titel": (text, unsicher), "beschreibung": (text, unsicher), "name": …}]"""
    from openpyxl.styles import PatternFill
    gelb = PatternFill("solid", fgColor=GELB)
    wb = Workbook()
    ws = wb.active
    ws.title = "Artikel"
    ws.append(spalten)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = kern.KOPF_FUELLUNG
    for a in artikel_liste:
        werte, unsicher = [], []
        for s in spalten:
            feld = zuordnung.get(s)
            if feld == "Titel":
                wert, u = a["titel"]
            elif feld == "Kurzbeschreibung":
                wert, u = a["beschreibung"]
            elif feld and a["merkmale"].get(feld):
                m = a["merkmale"][feld]
                wert, u = m["wert"], m["sicherheit"] == UNSICHER
                if feld in PREISFELDER:
                    wert = kern.preis_lesen(wert) if kern.preis_lesen(wert) is not None else wert
            else:
                wert, u = None, False
            werte.append(_zellwert(s, wert) if wert not in (None, "") else None)
            unsicher.append(u)
        ws.append(werte)
        for c, u in zip(ws[ws.max_row], unsicher):
            c.number_format = "@" if isinstance(c.value, str) else "General"
            if u:
                c.fill = gelb
    for i, s in enumerate(spalten, start=1):
        breite = 50 if zuordnung.get(s) in ("Titel", "Kurzbeschreibung") else max(12, len(s) + 2)
        ws.column_dimensions[ws.cell(1, i).column_letter].width = breite
        for c in list(ws.iter_cols(min_col=i, max_col=i, min_row=2))[0]:
            c.alignment = Alignment(wrap_text=breite == 50, vertical="top")
    ws.freeze_panes = "A2"

    q = wb.create_sheet("Quellen")
    q.append(["Artikel", "Feld", "Wert", "Sicherheit", "Herkunft", "Textstelle", "Hinweis"])
    for c in q[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = kern.KOPF_FUELLUNG
    for a in artikel_liste:
        for feld in ALLE_FELDER:
            m = a["merkmale"].get(feld)
            if m:
                q.append([a["name"], feld, m["wert"], m["sicherheit"], m["herkunft"], m["quelle"], m["hinweis"]])
                if m["sicherheit"] == UNSICHER:
                    for c in q[q.max_row]:
                        c.fill = gelb
    for buchstabe, breite in zip("ABCDEFG", (28, 22, 26, 11, 12, 60, 40)):
        q.column_dimensions[buchstabe].width = breite
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def vorlage_als_json(spalten, zuordnung):
    return json.dumps({"spalten": spalten, "zuordnung": zuordnung}, ensure_ascii=False)
