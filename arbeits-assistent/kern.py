"""
kern.py – Logik des Preislisten-Assistenten (ohne Oberfläche)

Ablauf:
  1. tabellen_lesen()      PDF -> Rohtabelle (pdfplumber, ohne KI)
  2. zuordnung_*()         Welche PDF-Spalte gehört zu welcher Zielspalte?
                           (lokales LLM über Ollama, sonst Stichwort-Regeln)
  3. umwandeln()           Zielspalten füllen, Preise/EAN bereinigen, Zeilen prüfen
  4. excel_erstellen()     Saubere Excel mit Blättern «Artikel», «Ausgelassen», «Rohdaten»

Alles läuft lokal. Es werden keine Daten ins Internet geschickt.
"""

import io
import json
import re
import unicodedata

import pandas as pd
import pdfplumber
from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

import excel_stil

import ki

# -----------------------------------------------------------------------------
#  Einstellungen – hier Zielspalten anpassen (Modelle und KI-Einstellungen: ki.py)
# -----------------------------------------------------------------------------

# Zielspalte -> Beschreibung für das LLM (Reihenfolge = Spalten in der Excel)
ZIELSPALTEN = {
    "Pos": "Positionsnummer in Angebot/Rechnung (Pos, Position)",
    "Artikelnummer": "Artikel-/Bestellnummer des Lieferanten (z.B. Art.-Nr., Artikel-Nr, Ref., SKU). Nicht die E-Nr",
    "E-Nr": "Schweizer Elektro-Nummer (E-Nr, E-Nummer), meist 9 Ziffern wie 646 030 740",
    "EAN": "EAN/GTIN-Strichcode, 8 oder 13 Ziffern",
    "Bezeichnung": "Produktname bzw. Artikelbeschreibung",
    "Hersteller": "Marke oder Hersteller",
    "Warengruppe": "Warengruppe / Produktgruppe / Kategorie-Code (z.B. 14.20)",
    "Menge": "Bestellte bzw. angebotene Menge (Anzahl)",
    "Einheit": "Mengen- oder Verpackungseinheit (Stk, Stück, m, VE, Pack)",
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
ZAHLSPALTEN = ("Menge", "Preiseinheit")
PROZENTSPALTEN = ("Rabatt",)
TEXTSPALTEN = ("Pos", "Artikelnummer", "E-Nr", "EAN", "Warengruppe")   # nie als Zahl (14.20 bleibt 14.20)
ID_SPALTEN = ("Artikelnummer", "E-Nr", "EAN")
GRUNDSPALTEN = ("Artikelnummer", "EAN", "Bezeichnung", "Hersteller", "Einheit", "Einkaufspreis", "UVP")
KEINE = "(keine)"
WAEHRUNGEN = ("CHF", "EUR", "USD")

# Zeilen ohne Artikel-ID mit diesen Wörtern sind Summen/Fusszeilen -> «Ausgelassen»
SUMMEN_MUSTER = re.compile(r"(?i)\b(übertrag|uebertrag|zwischensumme|summe|total|warenwert|mwst|mehrwertsteuer|"
                           r"rundung\w*|versandkosten|porto|seite \d+)\b")

# Stichwörter für die Zuordnung ohne KI (kleingeschrieben, ohne Sonderzeichen)
STICHWOERTER = {
    "Pos": ["pos", "position", "pos nr"],
    "Artikelnummer": ["artikelnummer", "artikelnr", "artikel nr", "artnr", "art nr", "bestellnummer", "bestellnr",
                      "best nr", "sku", "referenz", "ref", "lieferantennr", "materialnummer", "item no",
                      "item number", "part number", "nr"],
    "E-Nr": ["e nr", "enr", "e nummer", "enummer", "e no"],
    "EAN": ["ean", "gtin", "barcode", "ean code", "ean13"],
    "Bezeichnung": ["bezeichnung", "beschreibung", "artikelbezeichnung", "produkt", "produktname",
                    "description", "artikel", "name", "text", "artikeltext"],
    "Hersteller": ["hersteller", "marke", "brand", "fabrikat", "manufacturer"],
    "Warengruppe": ["warengruppe", "wg", "warengr", "produktgruppe", "artikelgruppe", "kategorie"],
    "Menge": ["menge", "anzahl", "qty", "quantity", "anz"],
    "Einheit": ["einheit", "ve", "vpe", "me", "mengeneinheit", "verpackungseinheit", "unit", "pack"],
    "Bruttopreis": ["listenpreis brutto", "preis brutto", "brutto ek"],
    "Preiseinheit": ["preiseinheit", "pe", "preis pro"],
    "Rabatt": ["rabatt", "rab", "discount"],
    "Einkaufspreis": ["einkaufspreis", "ek", "ek preis", "nettopreis", "netto", "haendlerpreis",
                      "handlerpreis", "dealer price", "net price", "preis netto", "ihr preis", "preis"],
    "UVP": ["uvp", "vk", "vk preis", "verkaufspreis", "bruttopreis", "brutto", "listenpreis",
            "publikumspreis", "endkundenpreis", "retail price", "msrp", "empf vk", "rrp"],
    "Nettobetrag": ["nettobetrag", "betrag", "gesamtbetrag", "positionsbetrag", "total", "gesamt", "amount"],
}
# Steht eine Rabatt-Spalte daneben, ist «Preis»/«Brutto»/«Listenpreis» der Preis VOR Rabatt
BRUTTO_NAMEN = {"preis", "brutto", "bruttopreis", "listenpreis", "preis brutto", "vk", "vk preis"}
# Spaltennamen, die zu unklar sind, um die KI zu überstimmen
MEHRDEUTIG = {"nr", "artikel", "text", "name", "produkt", "netto", "total", "gesamt", "betrag", "ref",
              "kategorie", "anz", "description"}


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


def _stichwort_treffer(zellen):
    """Wie viele Zellen sehen wie eine Spaltenüberschrift aus?"""
    alle = {w for woerter in STICHWOERTER.values() for w in woerter}
    treffer = 0
    for z in zellen:
        n = _norm(z)
        kompakt = n.replace(" ", "")
        if n and (n in alle or kompakt in {w.replace(" ", "") for w in alle}
                  or any(n.startswith(w + " ") for w in alle if len(w) >= 2)):
            treffer += 1
    return treffer


def _kopfzeile_finden(zeilen):
    """Zeile mit den meisten Überschrift-Stichwörtern, sonst erste textlastige Zeile."""
    beste, punkte = None, 1
    for i, z in enumerate(zeilen):
        p = _stichwort_treffer(z)
        if p > punkte:
            beste, punkte = i, p
    if beste is not None:
        return beste
    return next((i for i, z in enumerate(zeilen) if _ist_kopfzeile(z)), None)


def _zeilen_gruppieren(woerter, toleranz=3):
    zeilen = []
    for w in sorted(woerter, key=lambda w: (round(w["top"]), w["x0"])):
        if zeilen and abs(zeilen[-1][0]["top"] - w["top"]) <= toleranz:
            zeilen[-1].append(w)
        else:
            zeilen.append([w])
    return [sorted(z, key=lambda w: w["x0"]) for z in zeilen]


def _zellen(woerter, luecke=8):
    """Wörter einer Zeile zu Zellen zusammenfassen (grosse Lücke = neue Zelle)."""
    zellen = []
    for w in woerter:
        if zellen and not w.get("geteilt") and w["x0"] - zellen[-1]["x1"] <= luecke:
            zellen[-1]["text"] += " " + w["text"]
            zellen[-1]["x1"] = w["x1"]
        else:
            zellen.append({"text": w["text"], "x0": w["x0"], "x1": w["x1"]})
    return zellen


KAMEL = re.compile(r"(?<=[a-zäöü])(?=[A-ZÄÖÜ])")              # «MengeEinheit» -> Menge | Einheit
ZAHL_TEXT = re.compile(r"(?<=\d)(?=[A-Za-zÄÖÜäöü])")          # «1Stück» -> 1 | Stück


def _wort_teilen(w, muster):
    """Teilt ein Wort an den Stellen, die `muster` findet (mit echten x-Positionen der Buchstaben)."""
    zeichen = w.get("chars")
    if not zeichen or len(zeichen) != len(w["text"]):
        return [w]
    stellen = [m.start() for m in muster.finditer(w["text"]) if m.start() > 0]
    if not stellen:
        return [w]
    teile, start = [], 0
    for ende in stellen + [len(w["text"])]:
        cs = zeichen[start:ende]
        teile.append({**w, "text": w["text"][start:ende], "x0": cs[0]["x0"], "x1": cs[-1]["x1"], "chars": cs,
                      "geteilt": start > 0})
        start = ende
    return teile


def _kopf_zellen(woerter):
    """Überschriften einer Zeile. Nur ein echtes Leerzeichen hält Wörter zusammen («VK brutto»),
    eine grössere Lücke oder ein Grossbuchstabe mitten im Wort trennt («Pos  MengeEinheit»)."""
    teile = [t for w in woerter for t in _wort_teilen(w, KAMEL)]
    return _zellen(teile, luecke=3.5)


def _ueberlappungen(w, kopf):
    return [(min(w["x1"], k["x1"]) - max(w["x0"], k["x0"]), i) for i, k in enumerate(kopf)]


def _spalte_fuer(w, kopf):
    """Spalte, unter deren Überschrift das Wort steht. Zuerst nach Überlappung (erfasst auch
    rechtsbündige Zahlen), sonst nach Startposition (lange Texte links unter der Überschrift)."""
    u, i = max(_ueberlappungen(w, kopf))
    if u > 0:
        return i
    return max([i for i, k in enumerate(kopf) if w["x0"] >= k["x0"] - 15] or [0])


def _unterkopf(woerter, kopf, kopf_unten):
    """Zweite Kopfzeile unter EINER Spalte, z.B. «E-Nr / Artikel-Nr / Warengruppe» unter «Bezeichnung».
    Rückgabe (spalte, [namen]) oder None."""
    if not woerter or woerter[0]["top"] - kopf_unten > 12:
        return None
    text = " ".join(w["text"] for w in woerter)
    namen = [t.strip() for t in re.split(r"\s*/\s*", text) if t.strip()]
    spalten = {_spalte_fuer(w, kopf) for w in woerter}
    if len(namen) < 2 or len(spalten) != 1 or re.search(r"\d", text) or _stichwort_treffer(namen) < 1:
        return None
    return spalten.pop(), namen


def _tabelle_aus_woertern(seite, zustand):
    """Für Tabellen ohne Linien: Kopfzeile über Stichwörter finden, dann jedes Wort der Spalte
    zuordnen, unter deren Überschrift es steht.

    Artikel über mehrere Zeilen (Angebote/Rechnungen) werden zu einer Zeile zusammengefasst:
      1 1Stück UP-Steckdose NEVO …   9’510.00 100 36% 60.86   <- neue Zeile
               87×87×32mm IP55 lgu                            <- Fortsetzung der Bezeichnung
               646 030 740 / 882299 / 14.20                   <- Werte zur Unterkopfzeile (E-Nr / …)
    `zustand` wird von Seite zu Seite weitergegeben (Spalten, offener Artikel)."""
    zeilen = _zeilen_gruppieren(seite.extract_words(return_chars=True))
    ergebnis, start = [], 0

    # Kopfzeile auf dieser Seite suchen; alles darüber (Briefkopf, «Übertrag») überspringen
    for i, woerter in enumerate(zeilen):
        zellen = _kopf_zellen(woerter)
        if _stichwort_treffer([z["text"] for z in zellen]) >= 2:
            unten = max(w["bottom"] for w in woerter)
            sub = _unterkopf(zeilen[i + 1] if i + 1 < len(zeilen) else [], zellen, unten)
            zustand.update(kopf=zellen, sub=sub)
            namen = [z["text"] for z in zellen]
            ergebnis.append(namen[:sub[0] + 1] + sub[1] + namen[sub[0] + 1:] if sub else namen)
            start = i + (2 if sub else 1)
            break
    if zustand.get("kopf") is None:
        return ergebnis
    kopf, sub = zustand["kopf"], zustand["sub"]
    n_sub = len(sub[1]) if sub else 0

    def erweitert(i):               # Spaltenindex inkl. eingefügter Unterkopf-Spalten
        return i + n_sub if sub and i > sub[0] else i

    letzte_top = None               # nur innerhalb derselben Seite Zeilen zusammenfügen
    for woerter in zeilen[start:]:
        zeile = [""] * len(kopf)
        for w in woerter:
            teile = [w]
            if sum(1 for u, _ in _ueberlappungen(w, kopf) if u > 0) >= 2:
                teile = _wort_teilen(w, ZAHL_TEXT)        # «1Stück» liegt unter Menge UND Einheit
            for t in teile:
                idx = _spalte_fuer(t, kopf)
                zeile[idx] = (zeile[idx] + " " + t["text"]).strip()
        gefuellt = [i for i, t in enumerate(zeile) if t]
        if not gefuellt:
            continue
        top, hoehe = woerter[0]["top"], max(w["bottom"] - w["top"] for w in woerter)
        nah = letzte_top is not None and top - letzte_top <= 1.8 * hoehe
        letzte_top = top
        offen = zustand.get("offen")

        # Zeile mit den Werten zur Unterkopfzeile, z.B. «646 030 740 / 882299 / 14.20»
        if sub and offen is not None and gefuellt == [sub[0]]:
            werte = [t.strip() for t in re.split(r"\s+/\s+", zeile[sub[0]])]
            if len(werte) == n_sub and not any(offen[sub[0] + 1:sub[0] + 1 + n_sub]):
                offen[sub[0] + 1:sub[0] + 1 + n_sub] = werte
                zustand["offen"] = None           # Artikel ist vollständig
                continue
        # Fortsetzung eines Textes (zweite Zeile der Bezeichnung)
        if (offen is not None and nah and len(gefuellt) == 1 and offen[erweitert(gefuellt[0])]
                and sum(1 for t in offen if t) >= 2):
            j = erweitert(gefuellt[0])
            offen[j] = f"{offen[j]} {zeile[gefuellt[0]]}"
            continue

        neu = zeile[:sub[0] + 1] + [""] * n_sub + zeile[sub[0] + 1:] if sub else zeile
        ergebnis.append(neu)
        zustand["offen"] = neu if len(gefuellt) >= 2 else None
    return ergebnis


PREIS_IN_ZEILE = re.compile(r"(?<![\d.,'’])\d{1,3}(?:['’ ]?\d{3})*[.,]\d{2}(?![\d])")


def _artikelartig(zeile):
    """Zeile sieht nach Artikel aus: mind. 2 gefüllte Zellen, davon eine mit Zahl (Preis, Nummer, Menge)."""
    gefuellt = [z for z in zeile if z]
    return len(gefuellt) >= 2 and any(re.search(r"\d", z) for z in gefuellt)


def _preiszeilen(texte):
    """Wie viele Textzeilen im PDF einen Preis enthalten – grobe Erwartung, wie viele Artikel drin sind."""
    return sum(1 for text in texte for zeile in text.splitlines() if PREIS_IN_ZEILE.search(zeile))


def tabellen_lesen(pdf_bytes):
    """Liest alle Tabellen aus allen Seiten des PDFs und fügt sie zu einer Rohtabelle zusammen.

    Pro Seite werden beide Wege versucht: Tabellen mit Linien UND Spalten über die Kopfzeile/Wortpositionen.
    Gewählt wird die Tabelle mit den meisten artikelartigen Zeilen – so verdrängt ein kleines Kästchen mit
    Linien (Kunde / Gültig ab / Währung) nicht die eigentliche Artikelliste ohne Linien.
    Rückgabe: (DataFrame, info-dict). DataFrame ist leer, wenn keine Tabelle gefunden wurde.
    """
    gruppen = {}               # ("Linien"|"Textausrichtung", Spaltenanzahl) -> {"zeilen": [...], "seiten": set()}
    seitentexte = []

    zustand = {}
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        seiten = len(pdf.pages)
        for nr, seite in enumerate(pdf.pages, start=1):
            seitentexte.append(seite.extract_text() or "")
            kandidaten = [("Linien", t) for t in (seite.extract_tables() or [])]
            woerter = _tabelle_aus_woertern(seite, zustand)      # immer, damit die Kopfzeile weitergereicht wird
            if woerter:
                kandidaten.append(("Textausrichtung", woerter))
            for methode, t in kandidaten:
                for roh in t:
                    zeile = [_zelle(z) for z in roh]
                    if any(zeile):
                        g = gruppen.setdefault((methode, len(zeile)), {"zeilen": [], "seiten": set()})
                        g["zeilen"].append(zeile)
                        if _artikelartig(zeile):
                            g["seiten"].add(nr)

    info = {"seiten": seiten, "methode": "Linien", "text": seitentexte}
    if not gruppen:
        return pd.DataFrame(), info

    # Die eigentliche Artikeltabelle: meiste artikelartige Zeilen (bei Gleichstand: Linien sind genauer)
    def wertung(schluessel):
        g = gruppen[schluessel]
        return (sum(1 for z in g["zeilen"] if _artikelartig(z)), schluessel[0] == "Linien", len(g["zeilen"]))
    gewaehlt = max(gruppen, key=wertung)
    methode, breite = gewaehlt
    zeilen = gruppen[gewaehlt]["zeilen"]
    info["methode"] = methode
    info["seiten_mit_artikeln"] = sorted(gruppen[gewaehlt]["seiten"])

    # Leere Spalten entfernen
    behalten = [i for i in range(breite) if any(z[i] for z in zeilen)]
    zeilen = [[z[i] for i in behalten] for z in zeilen]

    kopf_index = _kopfzeile_finden(zeilen[:15])
    if kopf_index is None:
        kopf = [f"Spalte {i + 1}" for i in range(len(zeilen[0]))]
        daten = zeilen
    else:
        kopf = zeilen[kopf_index]
        # wiederholte Kopfzeilen (auf Folgeseiten) entfernen
        daten = [z for i, z in enumerate(zeilen) if i > kopf_index and z != kopf]

    df = pd.DataFrame(daten, columns=_eindeutige_namen(kopf))
    info["zeilen"] = len(df)

    # Kontrolle: stehen im PDF deutlich mehr Preise, als Zeilen erkannt wurden?
    erwartet = _preiszeilen(seitentexte)
    info["preiszeilen"] = erwartet
    ohne = [s for s in range(1, seiten + 1) if s not in info["seiten_mit_artikeln"]
            and PREIS_IN_ZEILE.search(seitentexte[s - 1])]
    if erwartet >= 5 and len(df) < 0.7 * erwartet:
        info["hinweis"] = (f"Im PDF stehen etwa {erwartet} Zeilen mit Preisen, erkannt wurden {len(df)}"
                           + (f" (nichts gelesen auf Seite {', '.join(map(str, ohne))})" if ohne else "")
                           + ". Bitte prüfen – oder «Mit KI aus dem Text lesen» versuchen.")
    elif ohne:
        info["hinweis"] = (f"Auf Seite {', '.join(map(str, ohne))} stehen Preise, aber keine Artikel wurden "
                           "erkannt. Bitte prüfen.")
    return df, info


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


def datei_lesen(name, inhalt):
    """PDF, Excel oder CSV lesen, je nach Dateiendung."""
    if name.lower().endswith((".xlsx", ".xlsm")):
        return tabelle_aus_excel(inhalt)
    if name.lower().endswith(".csv"):
        return tabelle_aus_csv(inhalt)
    return tabellen_lesen(inhalt)


# -----------------------------------------------------------------------------
#  2a. Zuordnung ohne KI (Stichwörter)
# -----------------------------------------------------------------------------

def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def zuordnung_regeln(spalten):
    """Ordnet anhand von Stichwörtern zu. Exakte Treffer vor Teil-Treffern."""
    zuordnung = {z: None for z in ZIELSPALTEN}
    frei = list(spalten)
    norm = {s: _norm(s) for s in spalten}
    # Spalten, die genau wie eine Zielspalte heissen (z.B. eine Excel aus diesem Tool), immer direkt
    for ziel in ZIELSPALTEN:
        treffer = next((s for s in frei if norm[s] == _norm(ziel)), None)
        if treffer:
            zuordnung[ziel] = treffer
            frei.remove(treffer)
    for durchgang in ("exakt", "enthalten"):
        for ziel, woerter in STICHWOERTER.items():
            if zuordnung[ziel]:
                continue
            for wort in woerter:
                treffer = None
                for s in frei:
                    n = norm[s]
                    if durchgang == "exakt" and (n == wort or n.replace(" ", "") == wort.replace(" ", "")):
                        treffer = s
                    elif durchgang == "enthalten" and len(wort) >= 3 and re.search(rf"\b{re.escape(wort)}", n):
                        treffer = s
                    if treffer:
                        break
                if treffer:
                    zuordnung[ziel] = treffer
                    frei.remove(treffer)
                    break
    _brutto_korrigieren(zuordnung)
    return zuordnung


def _brutto_korrigieren(zuordnung):
    """Gibt es eine Rabatt-Spalte, ist eine Spalte «Preis»/«Brutto» der Preis VOR Rabatt."""
    if not zuordnung.get("Rabatt") or zuordnung.get("Bruttopreis"):
        return
    for ziel in ("Einkaufspreis", "UVP"):
        if zuordnung.get(ziel) and _norm(zuordnung[ziel]) in BRUTTO_NAMEN:
            zuordnung["Bruttopreis"], zuordnung[ziel] = zuordnung[ziel], None
            return


def waehrung_erkennen(texte):
    alles = " ".join(texte).upper()
    zaehler = {w: alles.count(w) for w in WAEHRUNGEN}
    zaehler["EUR"] += alles.count("€")
    zaehler["USD"] += alles.count("$")
    beste = max(zaehler, key=zaehler.get)
    return beste if zaehler[beste] else "CHF"


# -----------------------------------------------------------------------------
#  2b. Zuordnung mit lokalem LLM (Ollama)
# -----------------------------------------------------------------------------

# Alle KI-Aufrufe laufen über ki.py (Modellwahl, RAM-Prüfung, Rückfall). Hier nur die Aufgaben.


SYSTEM_PM = ("Du bist ein sorgfältiger Assistent im Produktmanagement eines Schweizer "
             "Elektronik-Händlers. Du verarbeitest Lieferanten-Preislisten. "
             "Antworte ausschliesslich mit gültigem JSON im verlangten Format. Erfinde nichts.")


E_NR_MUSTER = re.compile(r"\d{3} ?\d{3} ?\d{3}")
EINHEITEN = {"stk", "st", "stuck", "stueck", "m", "lfm", "m2", "m3", "pack", "pck", "pak", "ve", "vpe", "kg", "g",
             "l", "rolle", "rol", "karton", "ktn", "krt", "set", "paar", "satz", "pce", "pcs", "ea", "box", "beutel",
             "ring", "trommel", "pal", "palette", "eimer", "dose", "flasche", "tube"}
PROZENT_MUSTER = re.compile(r"-?\d+(?:[.,]\d+)? ?%")


def _passt(ziel, werte):
    """Sehen die Werte einer Spalte so aus, wie es die Zielspalte verlangt? (mind. 70 %)"""
    werte = [w for w in werte if w][:200]
    if not werte:
        return False
    verschieden = len(set(werte)) / len(werte)
    laenge = sum(len(w) for w in werte) / len(werte)
    if ziel == "Artikelnummer":          # kurzer Code mit Ziffern, fast immer eindeutig, kein Preis
        preisartig = sum(1 for w in werte if re.fullmatch(r"-?[\d'’.,]*\d[.,]\d{2}( ?[A-Z€]{1,3})?", w))
        return (verschieden >= 0.8 and laenge <= 25 and preisartig < 0.3 * len(werte)
                and sum(1 for w in werte if re.search(r"\d", w) and w.count(" ") <= 2) >= 0.7 * len(werte))
    if ziel == "Bezeichnung":            # längerer Text, meist mehrere Wörter
        return laenge >= 10 and sum(1 for w in werte if " " in w and re.search(r"[A-Za-zÄÖÜäöü]{2}", w)) \
            >= 0.6 * len(werte)
    if ziel == "Hersteller":             # wenige verschiedene Namen, Buchstaben
        return verschieden <= 0.5 and laenge >= 2 and \
            sum(1 for w in werte if re.fullmatch(r"[A-Za-zÄÖÜäöü&.\- ]+", w)) >= 0.8 * len(werte)
    if ziel == "Einheit":                # übliche Kürzel (Stk, Stück, m, Pack …)
        return sum(1 for w in werte if _norm(w) in EINHEITEN) >= 0.7 * len(werte)
    if ziel == "Pos":                    # fortlaufende kleine Ganzzahlen 1, 2, 3 …
        zahlen = [int(w) for w in werte if w.isdigit() and len(w) <= 4]
        steigend = sum(1 for a, b in zip(zahlen, zahlen[1:]) if b > a)
        return len(zahlen) >= 0.9 * len(werte) and len(zahlen) > 2 and steigend >= 0.8 * (len(zahlen) - 1)
    if ziel == "Warengruppe":            # wiederkehrende Codes
        return verschieden <= 0.5
    if ziel == "EAN":
        pruefung = lambda w: len(re.sub(r"\D", "", w)) in (8, 13) and ean_pruefen(w)[1]
    elif ziel == "E-Nr":
        pruefung = lambda w: bool(E_NR_MUSTER.fullmatch(w))
    elif ziel == "Rabatt":               # «36%» oder Zahl zwischen 0 und 100
        pruefung = lambda w: bool(PROZENT_MUSTER.fullmatch(w)) or (preis_lesen(w) is not None
                                                                   and 0 <= preis_lesen(w) <= 100)
    elif ziel in ZAHLSPALTEN:            # Menge, Preiseinheit: ganze Zahlen (1, 10, 100), keine Preise
        pruefung = lambda w: bool(re.fullmatch(r"\d{1,6}", w.replace("'", "").replace("’", "")))
    elif ziel in PREISSPALTEN:
        pruefung = lambda w: preis_lesen(w) is not None
    else:
        return True
    return sum(1 for w in werte if pruefung(w)) >= 0.7 * len(werte)


def _zuordnung_inhalt(df, zuordnung):
    """Erkennt Spalten am Inhalt, wenn der Name nichts sagt: EAN (Prüfziffer), E-Nr («000 000 000»),
    Rabatt («36%»), Artikelnummer (eindeutiger Code), Bezeichnung (längster Text), Einheit, Hersteller.
    Preise bleiben der KI überlassen (EK und UVP sehen gleich aus)."""
    # nur die vollständigen Zeilen ansehen (nicht Zwischentitel, Summen, Hinweistexte)
    voll = df.apply(lambda z: sum(1 for v in z if _zelle(v)), axis=1)
    daten = df[voll >= max(2, voll.max() - 2)] if len(df) else df
    for ziel, muster in (("EAN", None), ("E-Nr", None), ("Rabatt", PROZENT_MUSTER), ("Pos", None),
                         ("Artikelnummer", None),
                         ("Bezeichnung", None), ("Einheit", None), ("Hersteller", None)):
        if zuordnung[ziel]:
            continue
        kandidaten = []
        for s in df.columns:
            if s in zuordnung.values():
                continue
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
      ohne Rabatt: genau zwei Preisspalten -> die durchgehend kleinere ist EK, die grössere UVP"""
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
        if len(preise) == 2:
            a, b = preise
            if anteil(lambda i: None not in (zahlen[a][i], zahlen[b][i]) and zahlen[a][i] < zahlen[b][i]) >= 0.9:
                zuordnung.update(Einkaufspreis=a, UVP=b)
            elif anteil(lambda i: None not in (zahlen[a][i], zahlen[b][i]) and zahlen[b][i] < zahlen[a][i]) >= 0.9:
                zuordnung.update(Einkaufspreis=b, UVP=a)


def zuordnung_ki(df, texte):
    """Spaltenzuordnung: zuerst Stichwort-Regeln und Inhalte, die lokale KI nur für die Spalten,
    die danach noch unklar sind. So bekommt die KI wenige Optionen (genauer) und einen kurzen
    Prompt (schneller). Ist keine KI nutzbar, bleibt es bei den Regeln.

    Rückgabe: (zuordnung, waehrung, info)
      info = None (KI nicht nötig) · Aufruf-Info aus ki.py · {"fehler": text} (Regeln statt KI)"""
    spalten = list(df.columns)
    waehrung = waehrung_erkennen(texte)
    # sichere Regel-Treffer behalten; Treffer über unklare Namen («Nr», «Total» …) prüft die KI
    regeln = zuordnung_regeln(spalten)
    zuordnung = {z: (s if s and _norm(s) not in MEHRDEUTIG else None) for z, s in regeln.items()}
    _zuordnung_inhalt(df, zuordnung)
    offene_spalten = [s for s in spalten if s not in zuordnung.values()]
    offene_ziele = [z for z in ZIELSPALTEN if not zuordnung[z]]
    if not offene_spalten or not offene_ziele:
        return zuordnung, waehrung, None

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
    for z in offene_ziele:
        s = erg.get(z)
        # nichts doppelt vergeben, und die Werte müssen zur Zielspalte passen (Preis wie ein Preis …)
        if s in offene_spalten and s not in zuordnung.values() and _passt(z, [_zelle(v) for v in df[s]]):
            zuordnung[z] = s
    for z, s in regeln.items():         # KI unsicher -> Regel-Treffer mit unklarem Namen behalten
        if s and not zuordnung[z] and s not in zuordnung.values():
            zuordnung[z] = s
    if zuordnung.get("Bruttopreis") and not zuordnung.get("Rabatt") and not zuordnung.get("Einkaufspreis"):
        zuordnung["Einkaufspreis"], zuordnung["Bruttopreis"] = zuordnung["Bruttopreis"], None
    _brutto_korrigieren(zuordnung)
    return zuordnung, waehrung, info


def artikel_aus_text_ki(texte, fortschritt=None):
    """Für PDFs ohne erkennbare Tabelle: die KI liest die Artikel direkt aus dem Seitentext.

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
    for i, text in enumerate(texte):
        if fortschritt:
            fortschritt(i, len(texte))
        if not text.strip():
            continue
        prompt = (f"Lies alle Artikel aus diesem Seitentext einer Preisliste.\n\nFelder:\n{ziele}\n\n"
                  "Übernimm Werte genau so, wie sie im Text stehen (Preise als Text, z.B. \"1'249.00\"). "
                  "Leerer Text \"\", wenn ein Feld fehlt. Überschriften, Fusszeilen und Hinweise sind keine Artikel.\n\n"
                  f"Seitentext:\n{text[:6000]}")
        erg, info = ki.json_anfrage("text_aus_pdf", SYSTEM_PM, prompt, schema)
        alle += erg.get("artikel", [])
    df = pd.DataFrame(alle, columns=list(ZIELSPALTEN)).fillna("")
    return df, info


# -----------------------------------------------------------------------------
#  3. Umwandeln und bereinigen
# -----------------------------------------------------------------------------

def preis_lesen(s):
    """Versteht 1'234.50 · 1.234,50 · 1234,5 · CHF 12.90 · 12.– · € 9,99"""
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    t = re.sub(r"(?i)chf|eur|usd|sfr|fr\.|[€$]", "", t)
    t = t.replace("'", "").replace("’", "").replace(" ", "").replace(" ", "")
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
        if len(teile) == 2 and len(teile[1]) in (1, 2):
            t = t.replace(",", ".")                 # 12,5 / 12,50
        else:
            t = t.replace(",", "")                  # 1,234
    elif t.count(".") > 1:
        t = t.replace(".", "")                      # 1.234.567
    try:
        return round(float(t), 2)
    except ValueError:
        return None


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


def umwandeln(df, zuordnung, waehrung="CHF"):
    """Füllt die Zielspalten und prüft jede Zeile.

    Rückgabe: (artikel, ausgelassen)
      artikel     – Zielspalten + «Währung» + «Hinweis» (leer = alles in Ordnung)
      ausgelassen – Zeilen ohne Artikelnummer/EAN und ohne Preis (Überschriften, Summen …)
    """
    artikel, ausgelassen = [], []
    for _, roh in df.iterrows():
        z = {ziel: (_zelle(roh[q]) if q else "") for ziel, q in zuordnung.items()}
        z.update({ziel: "" for ziel in ZIELSPALTEN if ziel not in z})
        hinweise = []

        for p in PREISSPALTEN + ZAHLSPALTEN:
            if z[p]:
                wert = preis_lesen(z[p])
                if wert is None:
                    hinweise.append(f"{p} unlesbar: «{z[p]}»")
                z[p] = wert
            else:
                z[p] = None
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
            z["EAN"], ok = ean_pruefen(z["EAN"])
            if not ok:
                hinweise.append("EAN ungültig")

        hat_id = any(z[s] for s in ID_SPALTEN)
        hat_preis = any(z[p] is not None for p in PREISSPALTEN)
        inhalt = " | ".join(v for v in map(_zelle, roh.tolist()) if v)
        gefuellt = sum(1 for v in roh.tolist() if _zelle(v))
        zwischentitel = gefuellt == 1 and not hat_preis      # z.B. «Leuchten»
        summe = not hat_id and (not z["Bezeichnung"] or SUMMEN_MUSTER.search(inhalt.replace(" | ", " ")))
        if zwischentitel or summe or (not hat_id and not hat_preis):
            ausgelassen.append({"Inhalt": inhalt})
            continue

        # Einkaufspreis pro Stück berechnen, wenn er nicht direkt in der PDF steht
        pro_stueck = None
        if z["Bruttopreis"] is not None:
            pe = z["Preiseinheit"] or 1
            pro_stueck = z["Bruttopreis"] / pe * (1 - (z["Rabatt"] or 0))
        aus_betrag = z["Nettobetrag"] / z["Menge"] if z["Nettobetrag"] is not None and z["Menge"] else None
        if z["Einkaufspreis"] is None and not zuordnung.get("Einkaufspreis"):
            berechnet = aus_betrag if aus_betrag is not None else pro_stueck
            z["Einkaufspreis"] = None if berechnet is None else round(berechnet, 2)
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
                      else "#,##0.00" if name in preisspalten else "0.0%" if name in prozentspalten else None)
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
