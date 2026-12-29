"""
excel_stil.py – einheitliches Aussehen aller Excel-Dateien aus dem Tool

Kopfzeile dunkel mit weisser Schrift, fixiert und mit Filter; feine Linien; Spalten passend breit;
beim Drucken: Querformat, alle Spalten auf einer Seite breit, Kopfzeile auf jeder Seite, Seitenzahlen.
Am Inhalt und an der Reihenfolge der Zeilen/Spalten ändert sich nichts (wichtig für Importe).
"""

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

SCHRIFT = "Calibri"
KOPF_FUELLUNG = PatternFill("solid", fgColor="17465A")
KOPF_SCHRIFT = Font(name=SCHRIFT, size=11, bold=True, color="FFFFFF")
NORMAL = Font(name=SCHRIFT, size=11)
FETT = Font(name=SCHRIFT, size=11, bold=True)
TITEL = Font(name=SCHRIFT, size=16, bold=True, color="17465A")
LEISE = Font(name=SCHRIFT, size=11, color="5B6577")
ROT = Font(name=SCHRIFT, size=11, bold=True, color="B4233D")
GRUEN = Font(name=SCHRIFT, size=11, bold=True, color="12692F")
HINWEIS_FUELLUNG = PatternFill("solid", fgColor="FFF2CC")
HINWEIS_SCHRIFT = Font(name=SCHRIFT, size=11, bold=True, color="8A4B00")
LINIE = Border(bottom=Side(style="thin", color="E1E6ED"))


def kopf(ws, zeile=1):
    """Kopfzeile gestalten."""
    for c in ws[zeile]:
        c.font = KOPF_SCHRIFT
        c.fill = KOPF_FUELLUNG
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[zeile].height = 24


def zahlenspalte(ws, buchstabe):
    """Zahlen rechtsbündig mit etwas Luft zur nächsten Spalte, Überschrift ebenso."""
    for i, c in enumerate(ws[buchstabe]):
        c.alignment = Alignment(horizontal="right", vertical="center" if i == 0 else None, indent=1, wrap_text=i == 0)


def breite(werte, titel, zahlformat=None):
    """Spaltenbreite nach dem längsten Inhalt – Zahlen so, wie sie angezeigt werden (nicht 0.11999999)."""
    def laenge(v):
        if v is None or v != v:                    # leer / NaN
            return 0
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return len(f"{v:.1%}") if zahlformat and "%" in zahlformat else max(len(f"{v:,.2f}"), len(f"{v:,.4f}".rstrip("0")))
        return len(str(v))
    return min(60, max(11, len(str(titel)) + 5, max([laenge(v) for v in werte], default=0) + 3))


def zellen(ws, ab_zeile=2):
    """Schrift und feine Linien für die Daten (bestehende Füllungen und Zahlenformate bleiben)."""
    for zeile in ws.iter_rows(min_row=ab_zeile):
        for c in zeile:
            if c.font == Font() or c.font.name is None:
                c.font = NORMAL
            c.border = LINIE


def abschliessen(ws, filter_an=True, querformat=True):
    """Kopfzeile fixieren, Filter, Druck-Einstellungen."""
    ws.freeze_panes = "A2"
    if filter_an and ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions
    drucken(ws, querformat)
    ws.print_title_rows = "1:1"


def drucken(ws, querformat=True):
    ws.page_setup.orientation = "landscape" if querformat else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top, ws.page_margins.bottom = 0.6, 0.8
    ws.page_margins.header = ws.page_margins.footer = 0.35
    ws.oddFooter.left.text = "&F – &A"
    ws.oddFooter.right.text = "Seite &P von &N"
