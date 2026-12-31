"""
kern.py – Logik des Preislisten-Assistenten (ohne Oberfläche)

Ablauf:
  1. tabellen_lesen()      PDF -> Rohtabelle (pdf_tabelle.py, ohne KI, alle Seiten)
  2. zuordnung_*()         Welche PDF-Spalte gehört zu welcher Zielspalte?
                           (Stichwörter und Inhalt; lokales LLM über Ollama nur, wenn etwas Wichtiges fehlt)
  3. umwandeln()           Zielspalten füllen, Preise/EAN bereinigen, Zeilen prüfen
  4. excel_erstellen()     Saubere Excel mit Blättern «Artikel», «Ausgelassen», «Rohdaten»
Danach: importtool.py (CSV für das ImportTool) und navision.py (Excel für das Artikelerfassungsjournal)

Alles läuft lokal. Es werden keine Daten ins Internet geschickt.
"""

import hashlib
import io
import json
import re
import threading
import unicodedata
from collections import OrderedDict
from functools import lru_cache

from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

import excel_stil
import ki
import pdf_tabelle
from faul import Faul

pd = Faul("pandas")

# -----------------------------------------------------------------------------
#  Einstellungen – hier Zielspalten anpassen (Modelle und KI-Einstellungen: ki.py)
# -----------------------------------------------------------------------------

# Zielspalte -> Beschreibung für das LLM (Reihenfolge = Spalten in der Excel)
ZIELSPALTEN = {
    "Pos": "Positionsnummer in Angebot/Rechnung (Pos, Position)",
    "Artikelnummer": "Artikel-/Bestellnummer in der Liste (z.B. Art.-Nr., Artikel-Nr, Ref., SKU). Nicht die E-Nr",
    "Herstellernummer": "Artikelnummer des Herstellers (MPN, Hersteller-Nr.), wenn die Liste zusätzlich eine eigene "
                        "Nummer des Lieferanten hat",
    "E-Nr": "Schweizer Elektro-Nummer (E-Nr, E-Nummer), meist 9 Ziffern wie 646 030 740",
    "EAN": "EAN/GTIN-Strichcode, 8 oder 13 Ziffern",
    "Bezeichnung": "Produktname bzw. Artikelbeschreibung",
    "Hersteller": "Marke oder Hersteller",
    "Warengruppe": "Warengruppe / Produktgruppe / Kategorie-Code (z.B. 14.20)",
    "Menge": "Bestellte bzw. angebotene Menge (Anzahl)",
    "Einheit": "Mengeneinheit als Wort (Stk, Stück, m, Pack)",
    "Verpackungsmenge": "Stück pro Verpackung (VE, VPE, Verpackungseinheit) als Zahl, z.B. 10",
    "Mindestmenge": "Mindestbestellmenge oder Staffelmenge (MOQ, Mindestmenge) als Zahl",
    "Lagerbestand": "Bestand beim Lieferanten (Lager, Bestand, Stock) als Zahl",
    "Bruttopreis": "Listen-/Bruttopreis VOR Rabatt, oft pro Preiseinheit (z.B. pro 100 Stk). "
                   "Heisst oft nur «Preis», wenn daneben eine Rabatt-Spalte steht",
    "Preiseinheit": "Auf wie viele Einheiten sich der Preis bezieht (PE, Preiseinheit, z.B. 1 oder 100)",
    "Rabatt": "Rabatt in Prozent",
    "Einkaufspreis": "Netto-Einkaufspreis PRO STÜCK für den Händler (EK, Nettopreis, Händlerpreis). "
                     "Nicht der Nettobetrag (Positionstotal) und nicht der Preis vor Rabatt",
    "UVP": "Unverbindlicher Verkaufspreis / Listenpreis / Endkundenpreis (VK, Brutto)",
    "Nettobetrag": "Gesamtbetrag der Position nach Rabatt (Nettobetrag, Betrag, Total) = Menge × Nettopreis",
}
PREISSPALTEN = ("Bruttopreis", "Einkaufspreis", "UVP", "Nettobetrag")
ZAHLSPALTEN = ("Menge", "Preiseinheit", "Verpackungsmenge", "Mindestmenge", "Lagerbestand")
PROZENTSPALTEN = ("Rabatt",)
TEXTSPALTEN = ("Pos", "Artikelnummer", "Herstellernummer", "E-Nr", "EAN", "Warengruppe")   # nie als Zahl (14.20 bleibt 14.20)
ID_SPALTEN = ("Artikelnummer", "Herstellernummer", "E-Nr", "EAN")
GRUNDSPALTEN = ("Artikelnummer", "EAN", "Bezeichnung", "Hersteller", "Einheit", "Einkaufspreis", "UVP")
KEINE = "(keine)"
WAEHRUNGEN = ("CHF", "EUR", "USD")

# Zeilen ohne Artikel-ID mit diesen Wörtern sind Summen/Fusszeilen -> «Ausgelassen»
SUMMEN_MUSTER = re.compile(r"(?i)\b(übertrag|uebertrag|zwischensumme|summe|total|warenwert|mwst|mehrwertsteuer|"
                           r"rundung\w*|versandkosten|porto|seite \d+)\b")

# Stichwörter für die Zuordnung ohne KI (kleingeschrieben, ohne Sonderzeichen; das Eindeutigste zuerst)
STICHWOERTER = {
    "Pos": ["pos", "position", "pos nr", "lfd nr", "zeile"],
    "Artikelnummer": ["artikelnummer", "artikelnr", "artikel nr", "artnr", "art nr", "artikel no", "art no", "bestellnummer",
                      "bestellnr", "best nr", "bestell nr", "lieferantenartikelnummer", "lieferanten artikelnr",
                      "lieferantennr", "lief art nr", "sku", "referenz", "ref", "ref nr", "materialnummer", "material nr",
                      "produktnummer", "produkt nr", "artikelcode", "item no", "item number", "item code", "item", "code", "nr"],
    "Herstellernummer": ["herstellerartikelnummer", "hersteller artikelnummer", "hersteller artikelnr", "hersteller art nr",
                         "herstellernummer", "herstellernr", "hersteller nr", "herst art nr", "herst nr", "mpn",
                         "manufacturer part number", "manufacturer no", "part number", "part no", "typennummer", "werksnummer"],
    "E-Nr": ["e nr", "enr", "e nummer", "enummer", "e no", "eldas nr", "eldas", "elektronummer"],
    "EAN": ["ean", "gtin", "barcode", "ean code", "ean13", "ean 13", "ean nr", "ean nummer", "ean gtin", "gtin ean", "strichcode"],
    "Bezeichnung": ["bezeichnung", "beschreibung", "artikelbezeichnung", "produktbezeichnung", "artikelbeschreibung",
                    "produktbeschreibung", "produktname", "artikelname", "artikeltext", "description", "produkt", "artikel",
                    "name", "text", "product", "typ", "modell", "model"],
    "Hersteller": ["hersteller", "marke", "brand", "fabrikat", "manufacturer"],
    "Warengruppe": ["warengruppe", "wg", "warengr", "produktgruppe", "artikelgruppe", "kategorie", "abschnitt", "sortiment",
                    "category", "product group", "gruppe"],
    "Menge": ["menge", "anzahl", "qty", "quantity", "anz", "bestellmenge"],
    "Einheit": ["einheit", "me", "mengeneinheit", "unit", "uom", "einh"],
    "Verpackungsmenge": ["verpackungseinheit", "ve", "vpe", "verpackungsmenge", "verpackung", "packung", "pack", "gebinde",
                         "stk ve", "stk pro ve", "menge pro ve", "inhalt ve", "pcs box", "box qty", "packing"],
    "Mindestmenge": ["mindestmenge", "mindestbestellmenge", "moq", "min menge", "min bestellmenge", "mbm", "staffelmenge",
                     "ab menge", "min order", "min qty", "minimum order quantity"],
    "Lagerbestand": ["lagerbestand", "bestand", "lager", "stock", "verfugbar", "verfuegbar", "lagermenge", "on stock"],
    "Bruttopreis": ["listenpreis brutto", "preis brutto", "brutto ek"],
    "Preiseinheit": ["preiseinheit", "pe", "preis pro"],
    "Rabatt": ["rabatt", "rab", "discount"],
    "Einkaufspreis": ["einkaufspreis", "einstandspreis", "ek", "ek netto", "netto ek", "ek preis", "handler ek", "haendler ek",
                      "hek", "ihr nettopreis", "nettopreis", "netto", "handlerpreis", "haendlerpreis", "handler netto",
                      "fachhandelspreis", "wiederverkaufspreis", "dealer price", "dealer net", "net price", "preis netto",
                      "einkauf", "ihr preis", "ihr netto", "kundenpreis", "preis stk", "stuckpreis", "stueckpreis", "unit price",
                      "einzelpreis", "preis", "price"],
    "UVP": ["uvp", "vk", "vk preis", "verkaufspreis", "empf verkaufspreis", "empf vk", "unverbindliche preisempfehlung", "bvp",
            "publikumspreis", "endkundenpreis", "ladenpreis", "richtpreis", "katalogpreis", "listenpreis", "bruttopreis",
            "brutto", "vk brutto", "retail price", "msrp", "rrp", "srp", "list price", "verkauf"],
    "Nettobetrag": ["nettobetrag", "betrag", "gesamtbetrag", "positionsbetrag", "gesamtpreis", "total", "gesamt", "summe", "amount"],
}
# Steht eine Rabatt-Spalte daneben, ist «Preis»/«Brutto»/«Listenpreis» der Preis VOR Rabatt
BRUTTO_NAMEN = {"preis", "brutto", "bruttopreis", "listenpreis", "preis brutto", "vk", "vk preis", "einzelpreis", "price"}
# Spaltennamen, die zu unklar sind, um dem Inhalt oder der KI zu widersprechen
MEHRDEUTIG = {"nr", "artikel", "text", "name", "produkt", "netto", "total", "gesamt", "betrag", "ref", "code", "item", "typ",
              "modell", "model", "product", "kategorie", "gruppe", "anz", "description", "pack", "summe"}
# Zusätze in Überschriften, die nichts über die Spalte sagen («UVP inkl. MwSt. CHF» -> «uvp»)
ZUSATZ = {"chf", "eur", "euro", "usd", "exkl", "inkl", "excl", "incl", "mwst", "ust", "vat", "vrg", "zzgl", "ohne", "in", "ab", "werk"}


# -----------------------------------------------------------------------------
#  Überschrift -> Zielspalte
# -----------------------------------------------------------------------------

def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


@lru_cache(maxsize=8192)
def _raenge(name):
    """{Zielspalte: Punkte} zu einer Überschrift. Ganz gleich vor «beginnt mit» vor «enthält»."""
    n = _norm(name)
    kurz = " ".join(w for w in n.split() if w not in ZUSATZ) or n
    kompakt = kurz.replace(" ", "")
    if not n or len(n) > 60 or re.match(r"ihre? (art|artikel|best|sku|material)", n):      # «Ihre Artikel-Nr.» ist unsere Nummer
        return {}
    erg = {}
    for ziel, woerter in STICHWOERTER.items():
        beste = 0
        for i, wort in enumerate(woerter):
            abzug = 0.012 * i
            if kurz == wort or n == wort or kompakt == wort.replace(" ", ""):
                p = 3 - abzug
            elif kurz.startswith(wort + " ") and len(wort) >= 2:
                p = 2 - abzug + 0.02 * len(wort)
            elif len(wort) >= 3 and len(kurz.split()) <= 4 and re.search(rf"\b{re.escape(wort)}\b", kurz):
                p = 1 - abzug + 0.02 * len(wort)
            else:
                continue
            beste = max(beste, p)
        if beste:
            erg[ziel] = beste
    return erg


def ziel_fuer(name, genau=False):
    """Zielspalte zu einer Überschrift («Ihr Preis netto CHF» -> Einkaufspreis) oder None.
    `genau`: nur, wenn die Überschrift ganz so heisst (nicht «beginnt mit»)."""
    r = _raenge(str(name or ""))
    if not r:
        return None
    ziel = max(r, key=r.get)
    return ziel if not genau or r[ziel] > 2.3 else None


# -----------------------------------------------------------------------------
#  1. PDF lesen
# -----------------------------------------------------------------------------

def _zelle(v):
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def _ist_kopfzeile(zeile):
    """Kopfzeile = überwiegend Text, kaum Zahlen."""
    gefuellt = [z for z in zeile if z]
    if len(gefuellt) < 2:
        return False
    zahlen = sum(1 for z in gefuellt if re.fullmatch(r"[\d'’.,\s\-–CHFEUR€$]+", z))
    return zahlen <= len(gefuellt) * 0.25


def _eindeutige_namen(kopf):
    namen, gesehen = [], {}
    for i, k in enumerate(kopf):
        k = k or f"Spalte {i + 1}"
        if k in gesehen:
            gesehen[k] += 1
            k = f"{k} ({gesehen[k]})"
        else:
            gesehen[k] = 1
        namen.append(k)
    return namen


def _kopfzeile_finden(zeilen):
    """Zeile mit den meisten Überschrift-Stichwörtern, sonst erste textlastige Zeile."""
    beste, punkte = None, 1
    for i, z in enumerate(zeilen):
        p = sum(1 for zelle in z if zelle and ziel_fuer(zelle))
        if p > punkte:
            beste, punkte = i, p
    if beste is not None:
        return beste
    return next((i for i, z in enumerate(zeilen) if _ist_kopfzeile(z)), None)


PREIS_IN_ZEILE = re.compile(r"(?<![\d.,'’])\d{1,3}(?:['’ ]?\d{3})*[.,]\d{2,4}(?![\d%])(?! ?(?:%|mm|cm|m\b|kg|V\b|W\b|A\b))")


def _preiszeilen(text):
    """Wie viele Textzeilen einer Seite einen Preis enthalten – grobe Erwartung, wie viele Artikel drin sind."""
    return sum(1 for zeile in text.splitlines() if PREIS_IN_ZEILE.search(zeile) and not SUMMEN_MUSTER.search(zeile))


def _texterkennung(png):
    """Eingescannte Seite lesen – mit der Texterkennung, die in Windows eingebaut ist (lokal, siehe mpt.py)."""
    import mpt
    return mpt.texterkennung(png)[0]


def _tabellen_waehlen(tabellen):
    """Welche Tabellen des PDFs enthalten Artikel? (Kunde/Datum-Kästchen und Konditionen fallen weg)"""
    def wert(t):
        nr = [i for i, a in enumerate(t["arten"]) if a == "nummer"]
        pr = [i for i, a in enumerate(t["arten"]) if a == "preis"]
        return sum(1 for z in t["zeilen"] if z["art"] == "artikel" and any(z["zellen"][i] for i in nr) and any(z["zellen"][i] for i in pr))
    def zeilen(t):
        return sum(1 for z in t["zeilen"] if z["art"] == "artikel")
    if not tabellen:
        return []
    punkte = [wert(t) for t in tabellen]
    if max(punkte) > 0:
        return [t for t, p in zip(tabellen, punkte) if p > 0]
    return [max(tabellen, key=zeilen)]


def _zusammenfuehren(tabellen):
    """Tabellen mit verschiedenen Überschriften («Art.-Nr.» / «Artikelnummer») zu EINER Rohtabelle. Rückgabe
    (DataFrame, Seite pro Zeile, Art pro Zeile)."""
    spalten, schluessel_zu_name, reihen, seiten, arten = [], {}, [], [], []
    mit_gruppe = 0
    for t in tabellen:
        namen, benutzt = [], set()
        for i, name in enumerate(_eindeutige_namen(t["namen"])):
            k = ziel_fuer(t["namen"][i]) or _norm(name) or name
            if k in benutzt:
                k = f"{k}|{name}"
            benutzt.add(k)
            if k not in schluessel_zu_name:
                frei = name
                while frei in spalten:
                    frei += " "
                schluessel_zu_name[k] = frei
                spalten.append(frei)
            namen.append(schluessel_zu_name[k])
        for z in t["zeilen"]:
            if z["art"] == "artikel":
                reihe = dict(zip(namen, z["zellen"]))
                if z["gruppe"]:
                    reihe["__gruppe"] = z["gruppe"]
                    mit_gruppe += 1
            else:                                    # Zwischentitel, Summen, Hinweise: ganzer Text in eine Zelle
                reihe = {namen[0]: z.get("text") or " ".join(x for x in z["zellen"] if x)}
            reihen.append(reihe)
            seiten.append(z["seite"])
            arten.append(z["art"])
    df = pd.DataFrame(reihen)
    for s in spalten:
        if s not in df:
            df[s] = ""
    df = df.reindex(columns=spalten + (["__gruppe"] if "__gruppe" in df else [])).fillna("")
    if "__gruppe" in df:
        gruppen = df["__gruppe"][[a == "artikel" for a in arten]]
        if mit_gruppe >= 0.3 * max(1, arten.count("artikel")) and not any(ziel_fuer(s) == "Warengruppe" for s in spalten) and gruppen.nunique() >= 2:
            df = df.rename(columns={"__gruppe": "Abschnitt"})
        else:
            df = df.drop(columns="__gruppe")
    df = df[[c for c in df.columns if (df[c] != "").any()]]
    df.columns = _eindeutige_namen([c.strip() for c in df.columns])
    return df, seiten, arten


EAN_IM_TEXT = re.compile(r"(?i)(?:\b(?:ean|gtin)(?:[- ]?(?:code|nr\.?|13))?\s*[:.]?\s*)?(?<![\d.\-])(\d{13})(?![\d\-])")


def _ean_herausziehen(df, arten):
    """EAN steht unter der Artikelnummer oder im Text («EAN 7612…»): in eine eigene Spalte."""
    if any(ziel_fuer(s) == "EAN" for s in df.columns) or df.empty:
        return df
    artikel = [i for i, a in enumerate(arten) if a == "artikel"]
    def suchen(t):
        for m in EAN_IM_TEXT.finditer(t):
            if ean_pruefen(m.group(1))[1] and m.group(1) != t.strip():
                return m
        return None
    for s in df.columns:
        treffer = {i: m for i in artikel if (m := suchen(df.at[i, s]))}
        if len(treffer) >= max(2, 0.4 * len(artikel)):
            df = df.copy()
            werte = [""] * len(df)
            for i, m in treffer.items():
                t = df.at[i, s]
                werte[i] = m.group(1)
                df.at[i, s] = re.sub(r"\s+", " ", (t[:m.start()] + " " + t[m.end():])).strip(" ,;/|-")
            df.insert(list(df.columns).index(s) + 1, "EAN (aus dem Text)", werte)
            neu = re.sub(r"(?i)[\s/|,]*\b(ean|gtin)\b(-?code)?", "", s).strip(" /|,-")
            return df.rename(columns={s: neu}) if neu and neu not in df.columns else df
    return df


def _bezeichnung_bauen(df, arten):
    """Kataloge nennen das Produkt oft nur im Zwischentitel («LED Panel Aurora») und darunter die Varianten («36 W | weiss»).
    Dann aus Titel und Eigenschaften eine Bezeichnung zusammensetzen."""
    if "Abschnitt" not in df or any(ziel_fuer(s) == "Bezeichnung" for s in df.columns):
        return df
    artikel = [i for i, a in enumerate(arten) if a == "artikel"]
    if any(_passt("Bezeichnung", [df.at[i, s] for i in artikel]) for s in df.columns if s != "Abschnitt" and not ziel_fuer(s)):
        return df
    eigenschaften = [s for s in df.columns if s != "Abschnitt" and not ziel_fuer(s)
                     and not _passt("Artikelnummer", [df.at[i, s] for i in artikel]) and max((len(df.at[i, s]) for i in artikel), default=0) <= 40]
    werte = [""] * len(df)
    for i in artikel:
        werte[i] = " ".join(x for x in [df.at[i, "Abschnitt"]] + [df.at[i, s] for s in eigenschaften] if x)
    df = df.copy()
    df.insert(1, "Bezeichnung (zusammengesetzt)", werte)
    return df


def tabellen_lesen(pdf_bytes, fortschritt=None):
    """Liest alle Tabellen aus allen Seiten des PDFs und fügt sie zu einer Rohtabelle zusammen (pdf_tabelle.py).

    Rückgabe: (DataFrame, info-dict). DataFrame ist leer, wenn keine Tabelle gefunden wurde.
    info: seiten, methode, text (pro Seite), hinweis, seiten_info [{seite, artikel, bild}], bildseiten, ocr_seiten …"""
    erg = pdf_tabelle.lesen(pdf_bytes, ziel_fuer, fortschritt, _texterkennung)
    info = {k: erg[k] for k in ("seiten", "text", "bildseiten", "ocr_seiten", "ocr_fehler", "nebeneinander")}
    gute = _tabellen_waehlen(erg["tabellen"])
    info["methode"] = "Texterkennung" if erg["ocr_seiten"] else gute[0]["methode"] if gute else "Text"
    if not gute:
        return pd.DataFrame(), info
    df, seite_pro_zeile, arten = _zusammenfuehren(gute)
    df = _bezeichnung_bauen(_ean_herausziehen(df, arten), arten)
    pro_seite = {}
    for s, a in zip(seite_pro_zeile, arten):
        if a == "artikel":
            pro_seite[s] = pro_seite.get(s, 0) + 1
    artikel = sum(pro_seite.values())
    info.update(zeilen=len(df), artikelzeilen=artikel, seiten_mit_artikeln=sorted(pro_seite))
    info["seiten_info"] = [{"seite": i + 1, "artikel": pro_seite.get(i + 1, 0), "bild": (i + 1) in erg["ocr_seiten"]}
                           for i in range(erg["seiten"])]
    info["hinweis"] = _lesehinweis(info, pro_seite)
    return df, info


def _seitenliste(seiten):
    """[3, 4, 5, 9] -> «3–5, 9»"""
    teile, start = [], None
    for i, s in enumerate(seiten):
        if start is None:
            start = s
        if i + 1 == len(seiten) or seiten[i + 1] != s + 1:
            teile.append(str(start) if start == s else f"{start}–{s}" if s > start + 1 else f"{start}, {s}")
            start = None
    return ", ".join(teile)


def _lesehinweis(info, pro_seite):
    """Kontrolle: Stehen auf einer Seite deutlich mehr Preise, als Artikel gelesen wurden? Fehlt eine Bildseite?"""
    hinweise = []
    bild = [s for s in info["bildseiten"] if s not in info["ocr_seiten"]]
    if bild:
        hinweise.append(f"{'Seite' if len(bild) == 1 else 'Die Seiten'} {_seitenliste(bild)} {'ist' if len(bild) == 1 else 'sind'} "
                        "eingescannt und konnte" + ("" if len(bild) == 1 else "n") + " nicht gelesen werden.")
    if info["nebeneinander"] == 1:
        erwartet = {i + 1: _preiszeilen(t) for i, t in enumerate(info["text"])}
        info["preiszeilen"] = sum(erwartet.values())
        # Angebote haben oft auch in den Textzeilen Zahlen – erst ein deutlicher Unterschied zählt
        wenig = [s for s, n in erwartet.items() if n >= 4 and pro_seite.get(s, 0) < 0.6 * n]
        if wenig:
            fehlen = sum(erwartet[s] - pro_seite.get(s, 0) for s in wenig)
            hinweise.append(f"Auf Seite {_seitenliste(wenig)} stehen mehr Preise, als Artikel erkannt wurden (etwa {fehlen} Zeilen). "
                            "Bitte dort kurz vergleichen.")
    if info["ocr_seiten"]:
        hinweise.append("Das PDF ist eingescannt. Der Text wurde aus dem Bild gelesen, bitte Nummern und Preise genau prüfen.")
    return " ".join(hinweise) or None


def _excel_wert(v):
    """Excel-Zelle als Text, ohne «.0» bei ganzen Zahlen (EAN 7619190748338.0 -> 7619190748338)."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return _zelle(v)


def tabelle_aus_excel(xlsx_bytes):
    """Liest eine Excel-Preisliste (Blatt mit den meisten gefüllten Zeilen) wie tabellen_lesen().

    Rückgabe: (DataFrame, info-dict) – gleiche Form wie bei PDFs, damit Zuordnung/Umwandeln gleich laufen."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    beste = []
    for ws in wb.worksheets:
        zeilen = [[_excel_wert(v) for v in z] for z in ws.iter_rows(values_only=True)]
        zeilen = [z for z in zeilen if any(z)]
        if len(zeilen) > len(beste):
            beste = zeilen
    wb.close()
    return _tabelle_aus_zeilen(beste, "Excel")


def _tabelle_aus_zeilen(beste, methode):
    """Gefüllte Zeilen (Listen von Texten) -> (DataFrame, info): Kopfzeile suchen, leere Spalten weglassen."""
    info = {"seiten": 1, "methode": methode, "text": ["\n".join(" ".join(z) for z in beste[:40])]}
    if not beste:
        return pd.DataFrame(), info
    breite = max(len(z) for z in beste)
    beste = [z + [""] * (breite - len(z)) for z in beste]
    behalten = [i for i in range(breite) if any(z[i] for z in beste)]
    beste = [[z[i] for i in behalten] for z in beste]
    kopf_index = _kopfzeile_finden(beste[:15])
    if kopf_index is None:
        kopf, daten = [f"Spalte {i + 1}" for i in range(len(beste[0]))], beste
    else:
        kopf, daten = beste[kopf_index], beste[kopf_index + 1:]
    df = pd.DataFrame(daten, columns=_eindeutige_namen(kopf))
    info["zeilen"] = len(df)
    return df, info


def tabelle_aus_bild(inhalt):
    """Screenshot einer Preisliste wie eine Excel-Liste lesen (bild_tabelle.py)."""
    import bild_tabelle
    import mpt
    try:
        r = bild_tabelle.lesen([inhalt])
    except bild_tabelle.KeinBild as f:
        raise LeseFehler(str(f)) from f
    except mpt.KeineTexterkennung as f:
        raise LeseFehler(f"Die Texterkennung geht auf diesem Laptop nicht ({f}).") from f
    t = max(r["tabellen"], key=lambda t: len(t["zeilen"]), default=None)
    kopf = [] if t is None or not t["kopf"] else [t["spalten"]]
    df, info = _tabelle_aus_zeilen([*kopf, *t["zeilen"]] if t else [], "Texterkennung")
    info.update(text=[r["text"]], hinweis="Aus einem Bild gelesen, bitte Nummern und Preise kurz prüfen." if t else None)
    return df, info


def tabelle_aus_csv(roh):
    """CSV-Preisliste (Trennzeichen und Zeichensatz werden erkannt) wie eine Excel-Liste lesen."""
    import csv
    for kodierung in ("utf-8-sig", "cp1252"):
        try:
            text = roh.decode(kodierung)
            break
        except UnicodeDecodeError:
            continue
    probe = "\n".join(text.splitlines()[:20])
    trenner = max(";\t,|", key=probe.count)
    zeilen = [[_zelle(v) for v in z] for z in csv.reader(io.StringIO(text), delimiter=trenner)]
    return _tabelle_aus_zeilen([z for z in zeilen if any(z)], "CSV")


class LeseFehler(ValueError):
    """Die Datei ist leer, kaputt oder geschützt. Der Text ist für die Anzeige gedacht."""


def lesefehler(name, inhalt, fehler):
    """Ausnahme mit einem verständlichen Satz statt der technischen Meldung der Bibliothek."""
    if isinstance(fehler, LeseFehler):
        return fehler
    if not inhalt:
        return LeseFehler("Die Datei ist leer.")
    technisch = f"{type(fehler).__name__} {fehler!r} {fehler.args!r} {fehler.__cause__!r} {fehler.__context__!r}"
    if name.lower().endswith(".pdf"):
        if re.search("password|encrypt", technisch, re.IGNORECASE):
            return LeseFehler("Das PDF ist mit einem Passwort geschützt. Öffne es mit dem Passwort, speichere es über «Drucken» als "
                              "neues PDF und nimm dieses.")
        if not inhalt[:1024].lstrip().startswith(b"%PDF") or re.search("pdf|EOF|PSSyntax", technisch, re.IGNORECASE):
            return LeseFehler("Das PDF ist beschädigt oder keine richtige PDF-Datei. Öffne es kurz zur Kontrolle und lade es sonst "
                              "nochmals herunter.")
    elif inhalt[:4] == b"\xd0\xcf\x11\xe0":                    # altes .xls oder verschlüsselte .xlsx
        return LeseFehler("Die Excel-Datei ist mit einem Passwort geschützt oder im alten Format. Öffne sie in Excel und speichere "
                          "sie ohne Passwort als .xlsx.")
    elif name.lower().endswith((".xlsx", ".xlsm")) and (inhalt[:2] != b"PK" or re.search("zip|no item", technisch, re.IGNORECASE)):
        return LeseFehler("Die Datei ist beschädigt oder keine richtige Excel-Datei. Öffne sie in Excel und speichere sie als .xlsx.")
    return RuntimeError(f"Beim Lesen ist etwas schiefgegangen ({type(fehler).__name__}: {fehler}).")


_GELESEN = OrderedDict()          # Prüfsumme -> (Tabelle, info): Erkennen und Umwandeln lesen dieselbe Datei nur einmal
_GELESEN_SCHLOSS = threading.Lock()


def datei_lesen(name, inhalt, fortschritt=None):
    """PDF, Excel oder CSV lesen, je nach Dateiendung. `fortschritt(seite, anzahl)` wird bei PDFs pro Seite aufgerufen.
    Wirft LeseFehler mit einem verständlichen Satz, wenn die Datei kaputt oder geschützt ist."""
    endung = name.lower().rsplit(".", 1)[-1]
    schluessel = (hashlib.md5(inhalt).hexdigest(), endung)
    with _GELESEN_SCHLOSS:
        if schluessel in _GELESEN:
            _GELESEN.move_to_end(schluessel)
            roh, info = _GELESEN[schluessel]
            return roh.copy(), dict(info)
    try:
        if endung in ("xlsx", "xlsm"):
            roh, info = tabelle_aus_excel(inhalt)
        elif endung == "csv":
            roh, info = tabelle_aus_csv(inhalt)
        elif endung in ("png", "jpg", "jpeg", "webp", "gif", "bmp"):
            roh, info = tabelle_aus_bild(inhalt)
        else:
            roh, info = tabellen_lesen(inhalt, fortschritt)
    except Exception as f:  # noqa: BLE001
        raise lesefehler(name, inhalt, f) from f
    if not info.get("ocr_fehler"):
        with _GELESEN_SCHLOSS:
            _GELESEN[schluessel] = (roh.copy(), dict(info))
            while len(_GELESEN) > 8:
                _GELESEN.popitem(last=False)
    return roh, info


# -----------------------------------------------------------------------------
#  2a. Zuordnung ohne KI (Überschriften und Inhalt)
# -----------------------------------------------------------------------------

E_NR_MUSTER = re.compile(r"\d{3} ?\d{3} ?\d{3}")
EINHEITEN = {"stk", "st", "stuck", "stueck", "m", "lfm", "m2", "m3", "pack", "pck", "pak", "ve", "vpe", "kg", "g",
             "l", "rolle", "rol", "karton", "ktn", "krt", "set", "paar", "satz", "pce", "pcs", "ea", "box", "beutel",
             "ring", "trommel", "pal", "palette", "eimer", "dose", "flasche", "tube"}
PROZENT_MUSTER = re.compile(r"-?\d+(?:[.,]\d+)? ?%")


def _kurzname(name):
    """Überschrift ohne Währung und MwSt.-Zusatz, normalisiert."""
    n = _norm(name)
    return " ".join(w for w in n.split() if w not in ZUSATZ) or n


def _artikelzeilen(df):
    """Nur die gut gefüllten Zeilen ansehen (nicht Zwischentitel, Summen, Hinweistexte)."""
    voll = df.apply(lambda z: sum(1 for v in z if _zelle(v)), axis=1)
    mehrere = voll[voll >= 2]
    return df[voll >= max(2, 0.5 * mehrere.median())] if len(mehrere) else df


def _passt(ziel, werte):
    """Sehen die Werte einer Spalte so aus, wie es die Zielspalte verlangt? (mind. 70 %)"""
    werte = [w for w in werte if w][:200]
    if not werte:
        return False
    verschieden = len(set(werte)) / len(werte)
    laenge = sum(len(w) for w in werte) / len(werte)
    if ziel in ("Artikelnummer", "Herstellernummer"):   # kurzer Code mit Ziffern, fast immer eindeutig, kein Preis
        preisartig = sum(1 for w in werte if re.fullmatch(r"-?[\d'’.,]*\d[.,]\d{2}( ?[A-Z€]{1,3})?", w))
        return (verschieden >= 0.8 and laenge <= 25 and preisartig < 0.3 * len(werte)
                and sum(1 for w in werte if re.search(r"\d", w) and w.count(" ") <= 2) >= 0.7 * len(werte))
    if ziel == "Bezeichnung":            # längerer Text, meist mehrere Wörter
        return laenge >= 10 and sum(1 for w in werte if " " in w and re.search(r"[A-Za-zÄÖÜäöü]{2}", w)) \
            >= 0.6 * len(werte)
    if ziel == "Hersteller":             # wenige verschiedene Namen, Buchstaben
        return verschieden <= 0.5 and laenge >= 2 and \
            sum(1 for w in werte if re.fullmatch(r"[A-Za-zÄÖÜäöü&.\- ]+", w)) >= 0.8 * len(werte)
    if ziel == "Einheit":                # übliche Kürzel (Stk, Stück, m, Pack …), auch «10 Stk»
        return sum(1 for w in werte if _norm(re.sub(r"\d+", "", w)) in EINHEITEN) >= 0.7 * len(werte)
    if ziel == "Pos":                    # fortlaufende kleine Ganzzahlen 1, 2, 3 …
        zahlen = [int(w) for w in werte if w.isdigit() and len(w) <= 4]
        steigend = sum(1 for a, b in zip(zahlen, zahlen[1:]) if b > a)
        return len(zahlen) >= 0.9 * len(werte) and len(zahlen) > 2 and steigend >= 0.8 * (len(zahlen) - 1)
    if ziel == "Warengruppe":            # wiederkehrende Codes
        return verschieden <= 0.5
    if ziel == "EAN":
        pruefung = lambda w: len(re.sub(r"\D", "", w)) in (8, 12, 13) and ean_pruefen(w)[1]
    elif ziel == "E-Nr":
        pruefung = lambda w: bool(E_NR_MUSTER.fullmatch(w))
    elif ziel == "Rabatt":               # «36%» oder Zahl zwischen 0 und 100
        pruefung = lambda w: bool(PROZENT_MUSTER.fullmatch(w)) or (preis_lesen(w) is not None
                                                                   and 0 <= preis_lesen(w) <= 100)
    elif ziel in ZAHLSPALTEN:            # Menge, Preiseinheit: ganze Zahlen (1, 10, 100), keine Preise
        pruefung = lambda w: bool(re.fullmatch(r"[>≥]?\s?\d{1,7}(?:\s?(?:stk|stück|st|pcs|pce)\.?)?", re.sub(r"['’](?=\d{3})", "", w.lower())))
    elif ziel in PREISSPALTEN:
        pruefung = lambda w: preis_lesen(w) is not None
    else:
        return True
    return sum(1 for w in werte if pruefung(w)) >= 0.7 * len(werte)


def zuordnung_regeln(spalten, df=None):
    """Ordnet anhand der Überschriften zu: die deutlichste Übereinstimmung zuerst, jede Spalte höchstens einmal.
    Mit `df` zählt auch der Inhalt (eine Spalte «VE» mit Zahlen ist eine Menge, mit «Stk» eine Einheit)."""
    zuordnung = {z: None for z in ZIELSPALTEN}
    frei = list(spalten)
    # Spalten, die genau wie eine Zielspalte heissen (z.B. eine Excel aus diesem Tool), immer direkt
    for ziel in ZIELSPALTEN:
        treffer = next((s for s in frei if _norm(s) == _norm(ziel)), None)
        if treffer:
            zuordnung[ziel] = treffer
            frei.remove(treffer)
    werte = {}
    if df is not None and len(df):
        gut = _artikelzeilen(df)
        werte = {s: [_zelle(v) for v in gut[s]] for s in spalten if s in gut}
    paare = []
    for i, s in enumerate(frei):
        punkte = dict(_raenge(s))
        if "Verpackungsmenge" in punkte:                 # «VE»: Zahl oder Einheit?
            punkte.setdefault("Einheit", punkte["Verpackungsmenge"] - 0.4)
        for ziel, p in punkte.items():
            if s in werte:
                if not any(werte[s]):
                    continue
                if not _passt(ziel, werte[s]):
                    p -= 0.6 if ziel in ("Artikelnummer", "Bezeichnung", "Hersteller", "Warengruppe") and _norm(s) not in MEHRDEUTIG else 1.9
            if p > 0.45:
                paare.append((p, -i, s, ziel))
    for p, _, s, ziel in sorted(paare, key=lambda x: (-x[0], -x[1])):
        if not zuordnung[ziel] and s in frei:
            zuordnung[ziel] = s
            frei.remove(s)
    if zuordnung["Herstellernummer"] and not zuordnung["Artikelnummer"]:      # nur eine Nummer: das ist DIE Artikelnummer
        zuordnung["Artikelnummer"], zuordnung["Herstellernummer"] = zuordnung["Herstellernummer"], None
    _brutto_korrigieren(zuordnung, spalten)
    return zuordnung


def _brutto_korrigieren(zuordnung, spalten=()):
    """Gibt es eine Rabatt-Spalte, ist eine Spalte «Preis»/«Brutto» der Preis VOR Rabatt. Ohne Rabatt ist ein
    «Bruttopreis» der Verkaufspreis (UVP)."""
    if not zuordnung.get("Rabatt") and zuordnung.get("Bruttopreis") and not zuordnung.get("UVP") and not zuordnung.get("Nettobetrag"):
        zuordnung["UVP"], zuordnung["Bruttopreis"] = zuordnung["Bruttopreis"], None
        return
    if not zuordnung.get("Rabatt") or zuordnung.get("Bruttopreis"):
        return
    for s in spalten:                                    # neben «Netto» steht noch ein «Preis»
        if s not in zuordnung.values() and _kurzname(s) in BRUTTO_NAMEN:
            zuordnung["Bruttopreis"] = s
            return
    for ziel in ("Einkaufspreis", "UVP"):
        if zuordnung.get(ziel) and _kurzname(zuordnung[ziel]) in BRUTTO_NAMEN:
            zuordnung["Bruttopreis"], zuordnung[ziel] = zuordnung[ziel], None
            return


def nummer_art(spalte):
    """Ist die Artikelnummer dieser Spalte vom «Hersteller» oder vom «Lieferant»? None, wenn der Name nichts verrät."""
    n = _norm(spalte or "")
    if re.search(r"herst|mpn|manufact|part n|typennummer|werksnummer", n):
        return "Hersteller"
    if re.search(r"unsere|lieferant|\blief\b|bestell|\bbest\b|\bsku\b", n):
        return "Lieferant"
    return None


def waehrung_erkennen(texte):
    alles = " ".join(texte).upper()
    zaehler = {w: alles.count(w) for w in WAEHRUNGEN}
    zaehler["EUR"] += alles.count("€")
    zaehler["USD"] += alles.count("$")
    beste = max(zaehler, key=zaehler.get)
    return beste if zaehler[beste] else "CHF"


def _zuordnung_inhalt(df, zuordnung):
    """Erkennt Spalten am Inhalt, wenn der Name nichts sagt: EAN (Prüfziffer), E-Nr («000 000 000»),
    Rabatt («36%»), Artikelnummer (eindeutiger Code), Bezeichnung (längster Text), Einheit, Hersteller.
    Preise bleiben der KI überlassen (EK und UVP sehen gleich aus)."""
    daten = _artikelzeilen(df)
    for ziel, muster in (("EAN", None), ("E-Nr", None), ("Rabatt", PROZENT_MUSTER), ("Pos", None),
                         ("Artikelnummer", None),
                         ("Bezeichnung", None), ("Einheit", None), ("Hersteller", None)):
        if zuordnung[ziel] or ziel == "Artikelnummer" and zuordnung["Herstellernummer"]:
            continue
        kandidaten = []
        for s in df.columns:
            if s in zuordnung.values():
                continue
            if ziel in ("Einheit", "Hersteller") and not re.match(r"spalte \d+$", _norm(s)) and _norm(s) not in MEHRDEUTIG:
                continue                    # «Farbe» oder «Leistung» hat eine eigene Bedeutung
            werte = [_zelle(v) for v in daten[s]]
            if muster is not None and not any(muster.fullmatch(w) for w in werte if w):
                continue                    # Rabatt nur, wenn wirklich «%» vorkommt
            if _passt(ziel, werte):
                kandidaten.append((sum(len(w) for w in werte), s))
        if kandidaten:
            # Bezeichnung: die Spalte mit dem meisten Text; sonst die erste passende (links)
            zuordnung[ziel] = max(kandidaten)[1] if ziel == "Bezeichnung" else kandidaten[0][1]
    _preise_inhalt(daten, zuordnung)


def _preise_inhalt(daten, zuordnung):
    """Preisrollen über Rechenbeziehungen erkennen statt raten:
      mit Rabatt:  Bruttopreis ÷ Preiseinheit × (1 − Rabatt) × Menge ≈ Nettobetrag
      ohne Rabatt: genau zwei Preisspalten -> die durchgehend kleinere ist EK, die grössere UVP; genau eine -> EK"""
    frei = [s for s in daten.columns if s not in zuordnung.values()]
    zahlen = {}
    for s in frei:
        werte = [preis_lesen(_zelle(v)) for v in daten[s]]
        if sum(1 for w in werte if w is not None) >= 0.7 * max(1, len(werte)):
            zahlen[s] = werte
    if not zahlen:
        return

    def anteil(bedingung):
        n = len(daten)
        return sum(1 for i in range(n) if bedingung(i)) / max(1, n)

    if zuordnung.get("Rabatt") and not (zuordnung["Bruttopreis"] or zuordnung["Nettobetrag"]):
        rabatt = []
        for v in daten[zuordnung["Rabatt"]]:
            r = preis_lesen(_zelle(v).replace("%", ""))
            rabatt.append(None if r is None else (r / 100 if r > 1 or "%" in _zelle(v) else r))
        ganz = [s for s, w in zahlen.items() if all(x is None or float(x).is_integer() for x in w)]
        beste = (0.8, -1, None)      # (Trefferquote, Anzahl Spalten, Kombination) – mind. 80 %
        for brutto in zahlen:
            for netto in zahlen:
                for pe in [None] + ganz:
                    for menge in [None] + ganz:
                        if len({brutto, netto, pe, menge} - {None}) < 2 + (pe is not None) + (menge is not None):
                            continue

                        def stimmt(i):
                            b, n, r = zahlen[brutto][i], zahlen[netto][i], rabatt[i]
                            p = zahlen[pe][i] if pe else 1
                            m = zahlen[menge][i] if menge else 1
                            if None in (b, n, r, p, m) or not p:
                                return False
                            return abs(b / p * (1 - r) * m - n) <= max(0.02, 0.005 * n)
                        wert = (anteil(stimmt), (pe is not None) + (menge is not None))
                        if wert >= beste[:2]:
                            beste = (*wert, (brutto, netto, pe, menge))
        if beste[2]:
            brutto, netto, pe, menge = beste[2]
            zuordnung.update(Bruttopreis=brutto, Nettobetrag=netto)
            if pe:
                zuordnung["Preiseinheit"] = pe
            if menge:
                zuordnung["Menge"] = menge
            return
    if not zuordnung.get("Rabatt") and not (zuordnung["Einkaufspreis"] or zuordnung["UVP"]):
        preise = [s for s, w in zahlen.items() if any(x is not None and not float(x).is_integer() for x in w)]
        if len(preise) == 1:
            zuordnung["Einkaufspreis"] = preise[0]
        elif len(preise) == 2:
            a, b = preise
            if anteil(lambda i: None not in (zahlen[a][i], zahlen[b][i]) and zahlen[a][i] < zahlen[b][i]) >= 0.9:
                zuordnung.update(Einkaufspreis=a, UVP=b)
            elif anteil(lambda i: None not in (zahlen[a][i], zahlen[b][i]) and zahlen[b][i] < zahlen[a][i]) >= 0.9:
                zuordnung.update(Einkaufspreis=b, UVP=a)


def zuordnung_schnell(df):
    """Zuordnung aus Überschriften und Inhalt, ohne KI (für den Assistenten, Mail-Anhänge und als erster Schritt)."""
    zuordnung = zuordnung_regeln(list(df.columns), df)
    if len(df):
        _zuordnung_inhalt(df, zuordnung)
    _brutto_korrigieren(zuordnung, df.columns)
    return zuordnung


def fehlt_wichtiges(zuordnung):
    """Zielspalten, ohne die eine Preisliste nicht brauchbar ist: Nummer, Bezeichnung, Preis."""
    offen = []
    if not any(zuordnung.get(z) for z in ID_SPALTEN):
        offen.append("Artikelnummer")
    if not zuordnung.get("Bezeichnung"):
        offen.append("Bezeichnung")
    if not any(zuordnung.get(z) for z in ("Einkaufspreis", "Bruttopreis", "Nettobetrag")):
        offen.append("Einkaufspreis")
    return offen


# -----------------------------------------------------------------------------
#  2b. Zuordnung mit lokalem LLM (Ollama) – nur, wenn etwas Wichtiges fehlt
# -----------------------------------------------------------------------------

# Alle KI-Aufrufe laufen über ki.py (Modellwahl, RAM-Prüfung, Rückfall). Hier nur die Aufgaben.


SYSTEM_PM = ("Du bist ein sorgfältiger Assistent im Produktmanagement eines Schweizer "
             "Elektronik-Händlers. Du verarbeitest Lieferanten-Preislisten. "
             "Antworte ausschliesslich mit gültigem JSON im verlangten Format. Erfinde nichts.")


def zuordnung_ki(df, texte):
    """Spaltenzuordnung: zuerst Überschriften und Inhalte. Die lokale KI kommt nur dazu, wenn danach Nummer,
    Bezeichnung oder Preis fehlen. So geht es meistens sofort, und die KI hat wenige Möglichkeiten (genauer).

    Rückgabe: (zuordnung, waehrung, info)
      info = None (KI nicht nötig) · Aufruf-Info aus ki.py · {"fehler": text} (Regeln statt KI)"""
    waehrung = waehrung_erkennen(texte)
    zuordnung = zuordnung_schnell(df)
    fehlend = fehlt_wichtiges(zuordnung)
    offene_spalten = [s for s in df.columns if s not in zuordnung.values() and any(_zelle(v) for v in df[s])]
    if not fehlend or not offene_spalten:
        return zuordnung, waehrung, None
    offene_ziele = [z for z in ZIELSPALTEN if z in fehlend or "Einkaufspreis" in fehlend and z in PREISSPALTEN and not zuordnung[z]]

    # die 5 vollständigsten Zeilen als Beispiel (nicht Hinweistexte am Anfang), lange Texte gekürzt
    voll = df.apply(lambda z: sum(1 for v in z if _zelle(v)), axis=1)
    auswahl = df.loc[sorted(voll.sort_values(ascending=False, kind="stable").index[:5])]
    beispiel = [{s: _zelle(z[s])[:40] for s in offene_spalten} for z in auswahl.to_dict(orient="records")]
    schema = {
        "type": "object",
        "properties": {z: {"enum": offene_spalten + [KEINE]} for z in offene_ziele},
        "required": offene_ziele,
    }
    ziele = "\n".join(f"- {z}: {ZIELSPALTEN[z]}" for z in offene_ziele)
    schon = ", ".join(f"{s} = {z}" for z, s in zuordnung.items() if s) or "nichts"
    prompt = (
        f"Ordne die Spalten einer Preisliste den Zielspalten zu.\n\nNoch offene Zielspalten:\n{ziele}\n\n"
        f"Bereits zugeordnet (nicht mehr verwenden): {schon}\n\n"
        f"Noch offene Spalten der Preisliste mit Beispielwerten:\n{json.dumps(beispiel, ensure_ascii=False)}\n\n"
        f"Regeln: Jede Spalte höchstens einmal verwenden. «{KEINE}», wenn keine Spalte wirklich passt. "
        "Gibt es nur EINEN Preis, ist es meistens der Einkaufspreis, ausser er ist klar als UVP/VK bezeichnet. "
        "Bruttopreis nur, wenn es auch eine Rabatt-Spalte gibt. Ein Positionstotal ist nie der Einkaufspreis. "
        "Achte auf die Werte, nicht nur auf die Namen (13-stellige Zahlen sind EAN, "
        "9-stellige wie «646 030 740» sind E-Nr)."
    )
    try:
        erg, info = ki.json_anfrage("spalten_zuordnen", SYSTEM_PM, prompt, schema)
    except ki.KiNichtVerfuegbar as fehler:
        erg, info = {}, {"fehler": str(fehler)}
    daten = _artikelzeilen(df)
    for z in offene_ziele:
        s = erg.get(z)
        # nichts doppelt vergeben, und die Werte müssen zur Zielspalte passen (Preis wie ein Preis …)
        if s in offene_spalten and s not in zuordnung.values() and _passt(z, [_zelle(v) for v in daten[s]]):
            zuordnung[z] = s
    if zuordnung.get("Bruttopreis") and not zuordnung.get("Rabatt") and not zuordnung.get("Einkaufspreis"):
        zuordnung["Einkaufspreis"], zuordnung["Bruttopreis"] = zuordnung["Bruttopreis"], None
    _brutto_korrigieren(zuordnung, df.columns)
    return zuordnung, waehrung, info


def _textstuecke(text, laenge=2600):
    """Seitentext in Stücke teilen, die das Modell ganz lesen und beantworten kann (immer am Zeilenende)."""
    stuecke, zeilen, n = [], [], 0
    for zeile in text.splitlines():
        if zeilen and n + len(zeile) > laenge:
            stuecke.append("\n".join(zeilen))
            zeilen, n = [], 0
        zeilen.append(zeile)
        n += len(zeile) + 1
    if "".join(zeilen).strip():
        stuecke.append("\n".join(zeilen))
    return stuecke


def artikel_aus_text_ki(texte, fortschritt=None):
    """Für PDFs ohne erkennbare Tabelle: die KI liest die Artikel direkt aus dem Seitentext, lange Seiten in Stücken.
    `fortschritt(seite, anzahl, anteil)`.

    Rückgabe: (DataFrame, info des letzten Aufrufs). Wirft ki.KiNichtVerfuegbar."""
    schema = {
        "type": "object",
        "properties": {
            "artikel": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {z: {"type": "string"} for z in ZIELSPALTEN},
                    "required": list(ZIELSPALTEN),
                },
            }
        },
        "required": ["artikel"],
    }
    ziele = "\n".join(f"- {z}: {b}" for z, b in ZIELSPALTEN.items())
    alle, info = [], None
    stuecke = [(i, t) for i, text in enumerate(texte) for t in _textstuecke(text)]
    for nr, (seite, text) in enumerate(stuecke):
        if fortschritt:
            fortschritt(seite, len(texte), nr / len(stuecke))
        prompt = (f"Lies alle Artikel aus diesem Seitentext einer Preisliste.\n\nFelder:\n{ziele}\n\n"
                  "Übernimm Werte genau so, wie sie im Text stehen (Preise als Text, z.B. \"1'249.00\"). "
                  "Leerer Text \"\", wenn ein Feld fehlt. Überschriften, Fusszeilen und Hinweise sind keine Artikel.\n\n"
                  f"Seitentext:\n{text}")
        erg, info = ki.json_anfrage("text_aus_pdf", SYSTEM_PM, prompt, schema)
        # Übernommen wird nur, was wirklich im Text steht (kleine Modelle ergänzen gern etwas)
        for a in erg.get("artikel", []):
            if any(a.get(z) and str(a[z]).strip() in text for z in ID_SPALTEN + ("Bezeichnung",)):
                alle.append(a)
    df = pd.DataFrame(alle, columns=list(ZIELSPALTEN)).fillna("")
    return df, info


# -----------------------------------------------------------------------------
#  3. Umwandeln und bereinigen
# -----------------------------------------------------------------------------

def dezimalzeichen(werte):
    """«.» oder «,» – so, wie die Spalte die Kommastellen schreibt («1.234,50» / «1'234.50»). None = nicht erkennbar."""
    punkt = komma = 0
    for w in werte:
        t = re.sub(r"[^\d.,]", "", str(w or ""))
        if "." in t and "," in t:
            if t.rfind(",") > t.rfind("."):
                komma += 3
            else:
                punkt += 3
        elif re.search(r"\d\.\d{1,2}$|^0\.\d+$|\.\d{4,}$", t):
            punkt += 1
        elif re.search(r"\d,\d{1,2}$|^0,\d+$|,\d{4,}$", t):
            komma += 1
    return None if punkt == komma else "." if punkt > komma else ","


def preis_lesen(s, dezimal=None):
    """Versteht 1'234.50 · 1.234,50 · 1234,5 · CHF 12.90 · 12.– · € 9,99 · 0.0345 (bis 4 Stellen).
    `dezimal`: Komma-Zeichen der Spalte (dezimalzeichen()), für mehrdeutige Werte wie «1.234»."""
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    t = re.sub(r"(?i)chf|eur|usd|sfr|fr\.|[€$]", "", t)
    t = re.sub(r"['’´` \u00a0\u2009\u202f]", "", t)
    t = re.sub(r"[.,][-–—]+$", "", t)          # 12.– oder 12,-
    t = t.replace("–", "-").replace("—", "-")
    if not re.fullmatch(r"-?[\d.,]+", t) or not re.search(r"\d", t):
        return None
    if "." in t and "," in t:
        if t.rfind(",") > t.rfind("."):            # 1.234,50
            t = t.replace(".", "").replace(",", ".")
        else:                                       # 1,234.50
            t = t.replace(",", "")
    elif "," in t:
        teile = t.split(",")
        if len(teile) == 2 and (len(teile[1]) != 3 or dezimal == "," or teile[0] in ("0", "-0")):
            t = t.replace(",", ".")                 # 12,5 / 12,50 / 0,034
        else:
            t = t.replace(",", "")                  # 1,234
    elif t.count(".") > 1 or (dezimal == "," and re.fullmatch(r"-?\d{1,3}\.\d{3}", t)):
        t = t.replace(".", "")                      # 1.234.567 · 1.234 in einer Liste mit «12,50»
    try:
        return round(float(t), 4)
    except ValueError:
        return None


def zahl_lesen(s):
    """Ganze Zahl aus Mengen- und Lagerspalten: «10», «1'250», «10 Stk», «> 100» -> 100. Sonst None."""
    t = re.sub(r"(?<=\d)['’ .,](?=\d{3}\b)", "", str(s or "").strip())
    m = re.match(r"^[>≥~]?\s*(-?\d+)(?:[.,]0+)?(?!\d)(?![.,]\d)", t)
    return int(m.group(1)) if m else None


def _preis_runden(x):
    """Berechnete Preise: ab 1 Franken auf Rappen, darunter (Kleinteile) auf 4 Stellen."""
    return round(x, 2) if abs(x) >= 1 else round(x, 4)


def ean_pruefen(s):
    """Gibt (ziffern, ist_gueltig) zurück."""
    z = re.sub(r"\D", "", str(s or ""))
    if not z:
        return "", True
    if len(z) not in (8, 12, 13, 14):
        return z, False
    # von rechts gezählt: Gewicht 3, 1, 3, 1 … (Prüfziffer nicht mitgezählt)
    summe = sum(int(c) * (1 if i % 2 else 3) for i, c in enumerate(reversed(z[:-1])))
    return z, (10 - summe % 10) % 10 == int(z[-1])


def ean_bereinigen(s):
    """Wie ean_pruefen, ergänzt aber verlorene führende Nullen (Excel macht aus 0076… eine Zahl; US-Codes haben
    12 Stellen und entsprechen einer EAN mit 0 davor)."""
    z, ok = ean_pruefen(s)
    if 9 <= len(z) <= 12 and ean_pruefen(z.zfill(13))[1]:
        return z.zfill(13), True
    return z, ok


def umwandeln(df, zuordnung, waehrung="CHF"):
    """Füllt die Zielspalten und prüft jede Zeile.

    Rückgabe: (artikel, ausgelassen)
      artikel     – Zielspalten + «Währung» + «Hinweis» (leer = alles in Ordnung)
      ausgelassen – Zeilen ohne Artikelnummer/EAN und ohne Preis (Überschriften, Summen …)
    """
    artikel, ausgelassen = [], []
    komma = {p: dezimalzeichen([_zelle(v) for v in df[zuordnung[p]]]) if zuordnung.get(p) in df else None for p in PREISSPALTEN}
    for _, roh in df.iterrows():
        z = {ziel: (_zelle(roh[q]) if q else "") for ziel, q in zuordnung.items()}
        z.update({ziel: "" for ziel in ZIELSPALTEN if ziel not in z})
        hinweise = []

        for p in PREISSPALTEN:
            if z[p]:
                wert = preis_lesen(z[p], komma.get(p))
                if wert is None:
                    hinweise.append(f"{p} unlesbar: «{z[p]}»")
                z[p] = wert
            else:
                z[p] = None
        for p in ZAHLSPALTEN:
            text = z[p]
            z[p] = zahl_lesen(text) if text else None
            if text and z[p] is None and p in ("Menge", "Preiseinheit"):
                if p == "Preiseinheit" and text in ("%", "‰"):
                    z[p] = 100 if text == "%" else 1000
                else:
                    hinweise.append(f"{p} unlesbar: «{text}»")
        if z["Rabatt"]:
            text = z["Rabatt"]
            wert = preis_lesen(text.replace("%", ""))
            if wert is None:
                hinweise.append(f"Rabatt unlesbar: «{text}»")
            elif "%" in text or wert > 1:
                wert = round(wert / 100, 4)          # 36% -> 0.36
            z["Rabatt"] = wert
        else:
            z["Rabatt"] = None

        if z["EAN"]:
            z["EAN"], ok = ean_bereinigen(z["EAN"])
            if not ok:
                hinweise.append("EAN ungültig")

        hat_id = any(z[s] for s in ID_SPALTEN)
        hat_preis = any(z[p] is not None for p in PREISSPALTEN)
        inhalt = " | ".join(v for v in map(_zelle, roh.tolist()) if v)
        gefuellt = sum(1 for v in roh.tolist() if _zelle(v))
        zwischentitel = gefuellt == 1 and not hat_preis      # z.B. «Leuchten»
        summe = not hat_id and (not z["Bezeichnung"] or SUMMEN_MUSTER.search(inhalt.replace(" | ", " ")))
        if not inhalt:
            continue
        if zwischentitel or summe or (not hat_id and not hat_preis):
            ausgelassen.append({"Inhalt": inhalt})
            continue

        # Einkaufspreis pro Stück berechnen, wenn er nicht direkt in der PDF steht
        pro_stueck, pe = None, z["Preiseinheit"] or 1
        if z["Bruttopreis"] is not None:
            pro_stueck = z["Bruttopreis"] / pe * (1 - (z["Rabatt"] or 0))
        aus_betrag = z["Nettobetrag"] / z["Menge"] if z["Nettobetrag"] is not None and z["Menge"] else None
        if z["Einkaufspreis"] is None and not zuordnung.get("Einkaufspreis"):
            berechnet = aus_betrag if aus_betrag is not None else pro_stueck
            z["Einkaufspreis"] = None if berechnet is None else _preis_runden(berechnet)
        elif pe > 1 and z["Einkaufspreis"] and not (pro_stueck is not None and abs(z["Einkaufspreis"] - pro_stueck) <= max(0.02, pro_stueck * 0.01)):
            hinweise.append(f"Preis gilt für {pe} Stück, umgerechnet auf 1 Stück")
            z["Einkaufspreis"] = _preis_runden(z["Einkaufspreis"] / pe)
            if z["UVP"]:
                z["UVP"] = _preis_runden(z["UVP"] / pe)
        if pro_stueck is not None and aus_betrag is not None and abs(pro_stueck - aus_betrag) > max(0.02, aus_betrag * 0.005):
            hinweise.append(f"Preis/Rabatt ergibt {pro_stueck:.2f}, Nettobetrag/Menge {aus_betrag:.2f}")

        if not hat_id:
            hinweise.append("keine Artikelnummer/EAN")
        if not z["Bezeichnung"]:
            hinweise.append("keine Bezeichnung")
        if (zuordnung.get("Einkaufspreis") or zuordnung.get("Bruttopreis") or zuordnung.get("Nettobetrag")) \
                and z["Einkaufspreis"] is None and not any(h.startswith("Einkaufspreis unlesbar") for h in hinweise):
            hinweise.append("Einkaufspreis fehlt")
        if z["Einkaufspreis"] and z["UVP"] and z["Einkaufspreis"] > z["UVP"]:
            hinweise.append("Einkaufspreis höher als UVP")

        z["Währung"] = waehrung
        z["Hinweis"] = "; ".join(hinweise)
        artikel.append(z)

    # die bisherigen Grundspalten immer, die übrigen nur, wenn sie zugeordnet sind
    spalten = [z for z in ZIELSPALTEN if z in GRUNDSPALTEN or zuordnung.get(z)] + ["Währung", "Hinweis"]
    art = pd.DataFrame(artikel, columns=spalten)
    if not art.empty:
        doppelt = art["Artikelnummer"].ne("") & art.duplicated("Artikelnummer", keep=False)
        art.loc[doppelt, "Hinweis"] = art.loc[doppelt, "Hinweis"].apply(
            lambda h: "; ".join(filter(None, [h, "Artikelnummer doppelt"])))
    return art, pd.DataFrame(ausgelassen, columns=["Inhalt"])


# -----------------------------------------------------------------------------
#  4. Excel erstellen
# -----------------------------------------------------------------------------



def _blatt(wb, titel, df, textspalten=(), preisspalten=(), markieren=None, prozentspalten=()):
    ws = wb.create_sheet(titel)
    ws.append(list(df.columns))
    excel_stil.kopf(ws)
    for zeile in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in zeile])
    excel_stil.zellen(ws)
    for i, name in enumerate(df.columns, start=1):
        buchstabe = get_column_letter(i)
        zahlformat = ("@" if name in textspalten           # EAN/Artikelnr. nicht als Zahl (sonst 4.01E+12)
                      else "#,##0.00##" if name in preisspalten else "0.0%" if name in prozentspalten else None)
        ws.column_dimensions[buchstabe].width = excel_stil.breite(df[name].head(500), name, zahlformat)
        for c in ws[buchstabe][1:]:
            if len(str(c.value or "")) > 58:
                c.alignment = Alignment(wrap_text=True, vertical="top")
            if zahlformat:
                c.number_format = zahlformat
        if name in preisspalten or name in prozentspalten or (len(df) and pd.api.types.is_numeric_dtype(df[name])):
            excel_stil.zahlenspalte(ws, buchstabe)
    if markieren and markieren in df.columns:
        spalte = list(df.columns).index(markieren)
        for zeile in ws.iter_rows(min_row=2):
            if zeile[spalte].value:
                for c in zeile:
                    c.fill = excel_stil.HINWEIS_FUELLUNG
                zeile[spalte].font = excel_stil.HINWEIS_SCHRIFT
    excel_stil.abschliessen(ws)
    return ws


def excel_erstellen(artikel, ausgelassen, rohdaten):
    wb = Workbook()
    wb.remove(wb.active)
    _blatt(wb, "Artikel", artikel, textspalten=TEXTSPALTEN,
           preisspalten=PREISSPALTEN, markieren="Hinweis", prozentspalten=PROZENTSPALTEN)
    _blatt(wb, "Ausgelassen", ausgelassen)
    if rohdaten is not None and not rohdaten.empty:
        _blatt(wb, "Rohdaten", rohdaten, textspalten=tuple(rohdaten.columns))
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()
