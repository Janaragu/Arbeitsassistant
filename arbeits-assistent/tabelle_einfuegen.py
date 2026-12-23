"""
tabelle_einfuegen.py – Tabelle aus einer Mail (kopiert mit Strg+C) in eine Excel-Datei umwandeln

Beim Kopieren einer Tabelle aus Outlook liegt sie zweimal in der Zwischenablage:
  - als HTML (mit echten Zeilen und Zellen, auch verbundene Zellen)  -> wird bevorzugt gelesen
  - als Text (Spalten mit Tabulator getrennt)                        -> Ersatz, z.B. aus anderen Programmen
Ohne Trennzeichen (nur Leerzeichen) werden Spalten an grossen Abständen erkannt.

Zahlen werden in Excel als Zahlen gespeichert (1'234.50, 12,50, CHF 12.50 …). Artikelnummern, EAN und Werte mit
führender Null bleiben Text – sonst würde Excel sie verändern (z.B. 7.61E+12 oder 0815 -> 815).
Zusätzlich eine kurze Prüfung: leere Zellen, doppelte Zeilen, Spalten mit gemischten Werten.
Alles lokal, nichts wird gespeichert.
"""

import io
import re

ZAHL = re.compile(r"^[-+]?(\d{1,3}(['’ ]\d{3})+|\d+)([.,]\d+)?$")
WAEHRUNG = re.compile(r"^(chf|eur|usd|fr\.?|€|\$)\s*|\s*(chf|eur|usd|fr\.?|€|\$|\.-|-)$", re.I)


# -----------------------------------------------------------------------------
#  Lesen
# -----------------------------------------------------------------------------
def _sauber(text):
    text = (text or "").replace("\xa0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", text).strip()


def _aus_html(html):
    """Alle Tabellen ohne verschachtelte Tabellen -> [[[zelle, …], …], …]."""
    try:
        import lxml.html
    except ImportError:
        return []
    try:
        doc = lxml.html.fromstring(html)
    except Exception:  # noqa: BLE001 – kaputtes HTML: Text-Weg nehmen
        return []
    tabellen = []
    for t in doc.iter("table"):
        if any(True for _ in t.iter("table") if _ is not t):     # Layout-Tabelle mit Tabellen drin
            continue
        zeilen, offen = [], {}                                   # offen: rowspan {spalte: (rest, text)}
        for tr in t.iter("tr"):
            zeile, sp = [], 0
            for zelle in tr:
                if zelle.tag not in ("td", "th"):
                    continue
                while sp in offen:                               # Zelle von oben (rowspan) einsetzen
                    rest, text = offen[sp]
                    zeile.append(text)
                    offen[sp] = (rest - 1, text)
                    if rest - 1 <= 0:
                        del offen[sp]
                    sp += 1
                text = _sauber(zelle.text_content())
                breite = int(zelle.get("colspan", "1") or 1) if str(zelle.get("colspan", "1")).isdigit() else 1
                hoehe = int(zelle.get("rowspan", "1") or 1) if str(zelle.get("rowspan", "1")).isdigit() else 1
                for k in range(max(1, min(breite, 50))):
                    zeile.append(text if k == 0 else "")
                    if hoehe > 1:
                        offen[sp] = (hoehe - 1, text)
                    sp += 1
            while sp in offen:
                rest, text = offen[sp]
                zeile.append(text)
                offen[sp] = (rest - 1, text)
                if rest - 1 <= 0:
                    del offen[sp]
                sp += 1
            if any(zeile):
                zeilen.append(zeile)
        if len(zeilen) >= 2 and max(len(z) for z in zeilen) >= 2:
            tabellen.append(zeilen)
    return tabellen


def _aus_text(text):
    zeilen = [z for z in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n") if z.strip()]
    if not zeilen:
        return []
    if any("\t" in z for z in zeilen):
        teile = [[_sauber(x) for x in z.split("\t")] for z in zeilen]
    elif sum(z.count(";") for z in zeilen) >= len(zeilen):
        teile = [[_sauber(x) for x in z.split(";")] for z in zeilen]
    elif all(z.strip().startswith("|") for z in zeilen):         # Markdown-Tabelle
        teile = [[_sauber(x) for x in z.strip().strip("|").split("|")] for z in zeilen
                 if not re.fullmatch(r"[\s|:\-]+", z)]
    else:                                                        # Spalten an 2+ Leerzeichen
        teile = [[_sauber(x) for x in re.split(r"\s{2,}", z.strip())] for z in zeilen]
    if max(len(z) for z in teile) < 2:
        return []
    return [teile]


def _rechteckig(zeilen):
    breite = max(len(z) for z in zeilen)
    zeilen = [z + [""] * (breite - len(z)) for z in zeilen]
    leer = [i for i in range(breite) if not any(z[i] for z in zeilen)]          # leere Spalten weg
    return [[x for i, x in enumerate(z) if i not in leer] for z in zeilen]


def zahl(text):
    """'1'234.50' / '12,50' / 'CHF 12.50' -> float; Artikelnummern/EAN/führende Null -> None (bleibt Text)."""
    t = WAEHRUNG.sub("", (text or "").strip()).strip()
    if not t or not ZAHL.match(t):
        return None
    ziffern = re.sub(r"\D", "", t)
    if (len(ziffern) > 1 and ziffern.startswith("0") and not re.match(r"^0[.,]", t)) or len(ziffern) >= 10:
        return None
    t = re.sub(r"['’ ]", "", t)
    if "," in t and "." not in t:
        t = t.replace(",", ".")
    elif "," in t and "." in t:
        t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def _hat_kopf(zeilen):
    """Erste Zeile ist eine Überschrift, wenn sie nur Text hat und darunter Zahlen vorkommen oder sie sich abhebt."""
    if len(zeilen) < 2:
        return False
    erste = zeilen[0]
    if not all(erste) or any(zahl(x) is not None for x in erste):
        return False
    if len(set(erste)) < len(erste):
        return False
    darunter = [x for z in zeilen[1:] for x in z if x]
    return any(zahl(x) is not None for x in darunter) or len(zeilen) > 2


def pruefen(spalten, zeilen):
    """Kurze Prüfung für die Vorschau."""
    hinweise = []
    leer = sum(1 for z in zeilen for x in z if not str(x).strip())
    if leer:
        hinweise.append(f"{leer} leere Zelle(n)")
    gesehen, doppelt = set(), 0
    for z in zeilen:
        k = tuple(z)
        doppelt += k in gesehen
        gesehen.add(k)
    if doppelt:
        hinweise.append(f"{doppelt} doppelte Zeile(n)")
    for i, s in enumerate(spalten):
        werte = [z[i] for z in zeilen if i < len(z) and str(z[i]).strip()]
        zahlen = sum(1 for w in werte if zahl(w) is not None)
        # Nummern wie «0815» oder EAN sind absichtlich Text – nur echte Ausreisser melden (z.B. «ca. 12», «n/a»)
        fremd = [w for w in werte if zahl(w) is None and not re.fullmatch(r"[\d'’ .,\-]+", str(w))]
        if werte and zahlen / len(werte) >= 0.5 and fremd:
            hinweise.append(f"Spalte «{s}»: {len(fremd)} Wert(e) sind keine Zahl (z.B. «{fremd[0]}»)")
    return hinweise


def lesen(html="", text=""):
    """-> {"tabellen": [{"titel", "zeilen" (inkl. möglicher Kopfzeile), "kopf": bool}], "quelle"}"""
    roh, quelle = _aus_html(html) if html else [], "Tabelle aus der Zwischenablage (HTML)"
    if not roh:
        roh, quelle = _aus_text(text), "Text aus der Zwischenablage"
    tabellen = []
    for i, t in enumerate(roh):
        z = _rechteckig(t)
        tabellen.append({"titel": f"Tabelle {i + 1}", "zeilen": z, "kopf": _hat_kopf(z)})
    tabellen.sort(key=lambda t: -len(t["zeilen"]) * len(t["zeilen"][0]))        # grösste zuerst
    for i, t in enumerate(tabellen):
        t["titel"] = f"Tabelle {i + 1}"
    return {"tabellen": tabellen, "quelle": quelle if tabellen else None}


# -----------------------------------------------------------------------------
#  Excel
# -----------------------------------------------------------------------------
def excel(tabellen):
    """tabellen: [{"titel", "spalten", "zeilen"}] -> Bytes einer .xlsx (ein Blatt pro Tabelle)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    namen = set()
    for t in tabellen:
        name = re.sub(r"[\\/*?:\[\]]", " ", t.get("titel") or "Tabelle")[:31] or "Tabelle"
        while name in namen:
            name = (name[:28] + "_" + str(len(namen)))[:31]
        namen.add(name)
        ws = wb.create_sheet(name)
        spalten = [str(s) for s in t["spalten"]]
        zeilen = t["zeilen"]
        ws.append(spalten)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F4E79")
            c.alignment = Alignment(vertical="center", wrap_text=True)
        # Spalten, die (fast) nur Zahlen enthalten, als Zahlen schreiben
        als_zahl = []
        for i in range(len(spalten)):
            werte = [z[i] for z in zeilen if i < len(z) and str(z[i]).strip()]
            als_zahl.append(bool(werte) and all(zahl(w) is not None for w in werte))
        for z in zeilen:
            ws.append([(zahl(x) if als_zahl[i] and str(x).strip() else x) if i < len(als_zahl) else x
                       for i, x in enumerate(z)])
        for i, ist_zahl in enumerate(als_zahl, start=1):
            if ist_zahl:
                mit_komma = any(isinstance(c.value, float) and c.value % 1 for c in ws[get_column_letter(i)][1:])
                for c in ws[get_column_letter(i)][1:]:
                    c.number_format = "#,##0.00" if mit_komma else "#,##0"
            breite = max([len(str(spalten[i - 1]))] + [len(str(z[i - 1])) for z in zeilen if i - 1 < len(z)])
            ws.column_dimensions[get_column_letter(i)].width = min(max(10, breite + 2), 60)
        ws.freeze_panes = "A2"
        if zeilen:
            ws.auto_filter.ref = ws.dimensions
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()
