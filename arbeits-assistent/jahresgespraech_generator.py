"""
jahresgespraech_generator.py
Erstellt aus einer ausgefüllten Jahresgespräch-Eingabevorlage (Excel)
eine fertige PowerPoint-Präsentation auf Basis der Muster-Präsentation.

Aufruf:
    python jahresgespraech_generator.py Steffen_Jahresgespraech_2025.xlsx
    python jahresgespraech_generator.py <Ordner>          (alle Excel im Ordner)
    python jahresgespraech_generator.py datei.xlsx --muster pfad/zur/Muster.pptx
    python jahresgespraech_generator.py datei.xlsx --ohne-bilder

Bilder:
    Fehlt ein Bild (oder mit --ohne-bilder), wird ein gestrichelter Platzhalter
    gesetzt. Das Bild kann danach in PowerPoint eingefügt werden.

Muster-Präsentation:
    Standardmässig wird «Jahresgespraech_Muster.pptx» im selben Ordner wie
    dieses Script verwendet (eine fertige Jahresgespräch-Präsentation, einfach umbenennen).

Ergebnis:
    Die PPTX liegt danach im selben Ordner wie die Excel, mit gleichem Namen.
    Bilder (Logo, Screenshots) müssen im selben Ordner wie die Excel liegen.

Voraussetzung (einmalig):
    pip install -r requirements.txt
"""

import argparse
import copy
import datetime as dt
import re
import sys
from pathlib import Path

from lxml import etree
from openpyxl import load_workbook
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.parts.chart import ChartPart
from pptx.util import Pt

import excel_lesen
import folien_plan
import kern
from folien import Bauer
from folien_vorlage import Vorlage

MUSTER_STANDARD = "Jahresgespraech_Muster.pptx"
ANZAHL_FOLIEN_MUSTER = 17

APO = "’"   # typografischer Apostroph als Tausendertrennzeichen
MINUS = "−"
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]

# Inhaltsbereich für Screenshots (EMU)
BOX_INHALT = (709613, 1800225, 10752136, 4332760)


# =============================================================================
#  Zahlen formatieren (Schreibweise wie im Muster)
# =============================================================================

def tsd(x):
    """1234567 -> 1’234’567"""
    return f"{round(abs(x)):,}".replace(",", APO)


def vz(x):
    return MINUS if x < 0 else "+"


def pct(x):
    """0.0866 -> +8.7%, 0.1037 -> +10%"""
    p = abs(x * 100)
    s = f"{round(p):d}" if p >= 9.95 else f"{p:.1f}"
    return f"{vz(x)}{s}%"


def delta_kompakt(akt, vj):
    """«+73’252 CHF | +8.7%»"""
    t = f"{vz(akt - vj)}{tsd(akt - vj)} CHF"
    if vj:
        t += f" | {pct(akt / vj - 1)}"
    return t


def delta_klammer(akt, vj):
    """«+138’719 CHF (+8.3%)»"""
    t = f"{vz(akt - vj)}{tsd(akt - vj)} CHF"
    if vj:
        t += f" ({pct(akt / vj - 1)})"
    return t


def zahl2(x):
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return s or "0"


def kurz(x):
    """800000 -> 800K, 1250000 -> 1.25M; ginge dabei etwas verloren, die ganze Zahl: 1234500 -> 1’234’500"""
    for teiler, zeichen in ((1_000_000, "M"), (1_000, "K")):
        if x >= teiler:
            s = zahl2(x / teiler)
            return s + zeichen if abs(float(s) * teiler - x) < 0.5 else tsd(x)
    return zahl2(x)


def prozent(v):
    """0.0225 -> 2.25%"""
    if not ist_zahl(v):
        return text(v)
    d = float(v)
    if abs(d) <= 1:
        d *= 100
    return (f"{d:.4f}".rstrip("0").rstrip(".") or "0") + "%"


def datum_text(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return f"{v.day}. {MONATE[v.month - 1]} {v.year}"
    return text(v)


def ist_zahl(v):
    if v is None or isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    try:
        float(str(v).strip())
        return str(v).strip() != ""
    except ValueError:
        return False


def text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


# =============================================================================
#  Excel lesen
# =============================================================================

# Alle Felder der Eingabe: Name -> Form ("wert", "liste" oder Anzahl Spalten einer Tabelle)
FELDER = {"Lieferant": "wert", "Jahr": "wert", "Datum": "wert", "Teilnehmende": "wert", "Logo": "wert", "EV_Werte": "liste", "EV_Treiber": "liste", "UG_Tabelle": 3,
          **{f"HL{k}_{f}": a for k in (1, 2, 3) for f, a in (("Aktiv", "wert"), ("Titel", "wert"), ("Untertitel", "wert"), ("Tabelle", 3))},
          "DA_Aktiv": "wert", "DA_Untertitel": "wert", "DA_T1_Titel": "wert", "DA_T1_Text": "wert", "DA_T2_Titel": "wert", "DA_T2_Text": "wert",
          "LG_Aktiv": "wert", "LG_Bild_Wert": "wert", "LG_Bild_Mover": "wert", "WEP_Bild": "wert", "WEP_Negativ": "liste", "WEP_Positiv": "liste", "MK_Aktiv": "wert", "MK_Bild": "wert",
          "RB_Konditionen": "liste", "RB_BonusAJ_Grund": "wert", "RB_BonusAJ_Staffel": 2, "RB_BonusFJ_Grund": "wert", "RB_BonusFJ_Staffel": 2, "RB_Ziel": "wert", "RB_Marketing": 2}


class Eingabe:
    def __init__(self, pfad):
        self.pfad = Path(pfad)
        self.wb = load_workbook(self.pfad, data_only=True)
        self.namen = {}
        for name, dn in self.wb.defined_names.items():
            for blatt, ref in dn.destinations:
                self.namen[name] = (blatt, ref.replace("$", ""))
        if "Jahr" not in self.namen or "UG_Tabelle" not in self.namen:
            raise ValueError("Keine Jahresgespräch-Eingabevorlage (Feldnamen fehlen).")

    def bereich(self, name):
        blatt, ref = self.namen[name]
        ws = self.wb[blatt]
        zellen = ws[ref]
        if not isinstance(zellen, tuple):
            return [[zellen.value]]
        if not isinstance(zellen[0], tuple):
            zellen = (zellen,)
        return [[z.value for z in zeile] for zeile in zellen]

    def wert(self, name):
        return self.bereich(name)[0][0]

    def txt(self, name):
        return text(self.wert(name))

    def liste(self, name):
        return [text(z[0]) for z in self.bereich(name) if text(z[0])]

    def aktiv(self, name):
        return self.txt(name).lower() != "nein"

    def als_daten(self):
        """Alle Felder als Wörterbuch (für das Formular im Tool)."""
        aus = {}
        for name, form in FELDER.items():
            if name not in self.namen:
                continue
            zeilen = self.bereich(name)
            if form == "wert":
                v = zeilen[0][0]
                aus[name] = v.date().isoformat() if isinstance(v, dt.datetime) else v.isoformat() if isinstance(v, dt.date) else v
            elif form == "liste":
                aus[name] = [z[0] for z in zeilen]
            else:
                aus[name] = [z for z in zeilen if any(text(v) for v in z)]
        return aus

    def tabelle(self, name):
        """Bezeichnung | aktuelles Jahr | Vorjahr -> Liste von Zeilen"""
        zeilen = []
        for z in self.bereich(name):
            if text(z[0]):
                c = float(z[1]) if ist_zahl(z[1]) else None
                d = float(z[2]) if ist_zahl(z[2]) else None
                zeilen.append((text(z[0]), c, d))
        return zeilen


class EingabeDaten(Eingabe):
    """Dieselbe Eingabe, aber direkt im Tool ausgefüllt statt in der Excel. daten = {Feldname: Wert, Liste oder Zeilen}"""

    def __init__(self, daten, ordner="."):
        self.pfad = Path(ordner) / "eingabe"
        self.daten = daten
        self.namen = dict.fromkeys(FELDER, None)

    def bereich(self, name):
        v, form = self.daten.get(name), FELDER[name]
        if form == "wert":
            if name == "Datum" and isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                v = dt.date.fromisoformat(v)
            return [[v]]
        if form == "liste":
            return [[x] for x in (v or [])] or [[None]]
        return [(list(z) + [None] * form)[:form] for z in (v or [])] or [[None] * form]


# =============================================================================
#  PowerPoint-Hilfen
# =============================================================================

class Generator:
    def __init__(self, muster, eingabe, ohne_bilder=False, stil=None, tabellen=None):
        """stil["diagramme"]: «genau» (Säulen nebeneinander mit Zahlen) oder «muster» (100-%-Säulen wie in der Muster-Präsentation).
        tabellen: {Bildfeld: (Dateiname, Inhalt)} – Excel statt Screenshot, wird als echte Tabelle eingesetzt."""
        self.prs = Presentation(muster)
        self.e = eingabe
        self.ohne_bilder = ohne_bilder
        self.hinweise = []
        self.stil, self.tabellen = stil or {}, tabellen or {}
        self.bau = Bauer(Vorlage(prs=self.prs), {"titel": "", "quelle": eingabe.pfad.name if eingabe.pfad.suffix else ""}, [], self.stil)
        if len(self.prs.slides) != ANZAHL_FOLIEN_MUSTER:
            raise ValueError(f"Muster hat {len(self.prs.slides)} statt {ANZAHL_FOLIEN_MUSTER} Folien.")
        self.s = {i + 1: sl for i, sl in enumerate(self.prs.slides)}
        self.loeschen = []

    # ---- Formen finden -------------------------------------------------------
    def form(self, sld, name):
        for shp in sld.shapes:
            if shp.name == name:
                return shp
        self.hinweise.append(f"Element «{name}» nicht gefunden")
        return None

    def diagramm(self, sld):
        for shp in sld.shapes:
            if shp.has_chart:
                return shp
        return None

    # ---- Text ----------------------------------------------------------------
    @staticmethod
    def _run_text(r, t):
        r.find(qn("a:t")).text = t

    def setze_text(self, sld, name, t):
        """Ersetzt den Text, behält die Formatierung des ersten Abschnitts."""
        shp = self.form(sld, name) if isinstance(name, str) else name
        if shp is None:
            return
        tb = shp.text_frame._txBody
        absaetze = tb.findall(qn("a:p"))
        erster = absaetze[0]
        for p in absaetze[1:]:
            tb.remove(p)
        runs = erster.findall(qn("a:r"))
        for el in list(erster):
            if el.tag in (qn("a:r"), qn("a:br"), qn("a:fld")) and (not runs or el is not runs[0]):
                erster.remove(el)
        if runs:
            self._run_text(runs[0], t)
        else:
            shp.text_frame.paragraphs[0].add_run().text = t

    def absaetze_setzen(self, shp, zeilen):
        """zeilen: Liste von (Vorlage-Absatz-Nr (0-basiert), Text, fett)
        fett: None | 'alle' | Anzahl Zeichen am Anfang.
        Jeder neue Absatz ist eine Kopie des Vorlage-Absatzes (Aufzählung, Einzug)."""
        tb = shp.text_frame._txBody
        vorlagen = [copy.deepcopy(p) for p in tb.findall(qn("a:p"))]
        for p in tb.findall(qn("a:p")):
            tb.remove(p)
        if not zeilen:
            zeilen = [(0, "", None)]
        for idx, t, fett in zeilen:
            p = copy.deepcopy(vorlagen[idx])
            runs = p.findall(qn("a:r"))
            muster_run = copy.deepcopy(runs[0]) if runs else None
            for el in list(p):
                if el.tag in (qn("a:r"), qn("a:br"), qn("a:fld")):
                    p.remove(el)
            if t:
                if muster_run is None:
                    muster_run = etree.SubElement(etree.Element(qn("a:p")), qn("a:r"))
                    etree.SubElement(muster_run, qn("a:rPr"), lang="de-CH")
                    etree.SubElement(muster_run, qn("a:t"))
                teile = [(t, fett == "alle")]
                if isinstance(fett, int) and 0 < fett < len(t):
                    teile = [(t[:fett], True), (t[fett:], False)]
                elif isinstance(fett, int) and fett >= len(t):
                    teile = [(t, True)]
                end = p.find(qn("a:endParaRPr"))
                for teil, b in teile:
                    r = copy.deepcopy(muster_run)
                    rpr = r.find(qn("a:rPr"))
                    if rpr is None:
                        rpr = etree.Element(qn("a:rPr"))
                        r.insert(0, rpr)
                    if b:
                        rpr.set("b", "1")
                    elif "b" in rpr.attrib:
                        del rpr.attrib["b"]
                    self._run_text(r, teil)
                    if end is not None:
                        end.addprevious(r)
                    else:
                        p.append(r)
            tb.append(p)

    # ---- Bilder --------------------------------------------------------------
    def bild_pfad(self, datei):
        if not datei or self.ohne_bilder:
            return None
        p = Path(datei)
        if not p.is_absolute():
            p = self.e.pfad.parent / datei
        if p.exists():
            return p
        self.hinweise.append(f"Bild «{datei}» nicht gefunden – Platzhalter gesetzt, "
                             f"Bild später in PowerPoint einfügen")
        return None

    def tabelle_einsetzen(self, sld, feld, box):
        """Excel oder CSV statt Screenshot: echte Tabelle in den Farben des Musters, bei Gründen mit Anzahl ein Balkendiagramm."""
        name, inhalt = self.tabellen[feld]
        try:
            teile, _ = excel_lesen.lesen(name, inhalt)
            t = max((x for x in teile if isinstance(x, excel_lesen.Tabelle)), key=lambda x: len(x.zeilen) * len(x.spalten))
        except (kern.LeseFehler, ValueError) as f:
            self.hinweise.append(f"«{name}» konnte ich nicht lesen ({f}) – Platzhalter gesetzt.")
            return False
        b, r = self.bau, tuple(v / 12700 for v in box)
        nr = next(i for i, x in enumerate(self.prs.slides, 1) if x.slide_id == sld.slide_id)
        b.folien = [None] * nr                                    # Foliennummer für die Belege
        zeilen, a, masse = t.daten(), folien_plan.achse(t), folien_plan.masse(t)
        if feld == "WEP_Bild" and a is not None and masse and len(zeilen) >= 2:
            e = {"art": "diagramm", "teil": 0, "achse": a, "werte": [masse[0][0]], "sortieren": True, "top": 14, "titel": "Wareneingangsprobleme nach Grund"}
            b._diagramm(sld, folien_plan.daten(e, [t]), "balken", t.spalten[masse[0][0]], r, e)
            return True
        paare, cs = list(zip(t.zeilen, t.arten)), list(range(len(t.spalten)))
        while True:                                               # so viele Zeilen, wie bei gut lesbarer Schrift Platz haben
            seiten, g, breiten = b._seiten(t, cs, paare, r)
            if len(seiten) == 1 or len(paare) < 4:
                break
            schluss = [p for p in paare if p[1] == "summe"][-1:]
            paare = [p for p in paare if p[1] != "summe"][:max(3, min(len(seiten[0]), len(paare) - 1) - len(schluss))] + schluss
        if len(paare) < len(t.zeilen):
            self.hinweise.append(f"Aus «{name}» stehen die ersten {len([p for p in paare if not p[1]])} von {len(zeilen)} Zeilen auf der Folie.")
        b._tabelle(sld, t, cs, paare, r, g, breiten)
        return True

    def bild_ersetzen(self, sld, alt, datei, platzhalter="", loeschen_wenn_leer=True, box=None, feld=None):
        if alt is None:
            return
        box = box or (alt.left, alt.top, alt.width, alt.height)
        if feld in self.tabellen and self.tabelle_einsetzen(sld, feld, box):
            alt._element.getparent().remove(alt._element)
            return
        pfad = self.bild_pfad(datei)
        if pfad is None and not platzhalter and not loeschen_wenn_leer:
            return  # Bild bleibt (z.B. Standardbild Marketing)
        alt._element.getparent().remove(alt._element)
        l, t, w, h = box
        if pfad:
            pic = sld.shapes.add_picture(str(pfad), l, t)
            f = min(w / pic.width, h / pic.height)
            pic.width, pic.height = int(pic.width * f), int(pic.height * f)
            pic.left = int(l + (w - pic.width) / 2)
            pic.top = int(t + (h - pic.height) / 2)
        elif platzhalter:
            r = sld.shapes.add_shape(MSO_SHAPE.RECTANGLE, l, t, w, h)
            r.fill.background()
            r.line.color.rgb = RGBColor(0xA0, 0xA0, 0xA0)
            r.line.width = Pt(1.5)
            r.line.dash_style = MSO_LINE_DASH_STYLE.DASH
            r.shadow.inherit = False
            tf = r.text_frame
            tf.text = platzhalter
            ppr = tf.paragraphs[0]._p.get_or_add_pPr()
            ppr.set("marL", "0")
            ppr.set("indent", "0")
            ppr.set("algn", "ctr")
            etree.SubElement(ppr, qn("a:buNone"))
            f = tf.paragraphs[0].runs[0].font
            f.size = Pt(16)
            f.color.rgb = RGBColor(0x82, 0x82, 0x82)

    # ---- Diagramme -----------------------------------------------------------
    def diagramm_fuellen(self, shp, kategorien, reihen, viele_ab=6):
        cd = CategoryChartData(number_format="#,##0")
        cd.categories = kategorien
        for name, werte in reihen:
            cd.add_series(name, werte)
        chart = shp.chart
        chart.replace_data(cd)
        # jede Achsenbeschriftung anzeigen
        cat_ax = chart._chartSpace.find(".//" + qn("c:catAx"))
        if cat_ax is not None:
            for alt in cat_ax.findall(qn("c:tickLblSkip")):
                cat_ax.remove(alt)
            skip = etree.Element(qn("c:tickLblSkip"))
            skip.set("val", "1")
            # Reihenfolge laut Schema: vor tickMarkSkip / noMultiLvlLbl / extLst
            danach = [cat_ax.find(qn(t)) for t in ("c:tickMarkSkip", "c:noMultiLvlLbl", "c:extLst")]
            danach = [d for d in danach if d is not None]
            if danach:
                danach[0].addprevious(skip)
            else:
                cat_ax.append(skip)
        # Beschriftungen waagrecht lassen (umbrechen statt drehen)
        if cat_ax is not None:
            tx = cat_ax.find(qn("c:txPr"))
            if tx is not None:
                bp = tx.find(qn("a:bodyPr"))
                if bp is not None:
                    bp.set("rot", "0")
                    bp.set("vert", "horz")
        n = len(kategorien)
        if n > viele_ab:
            groesse = max(8, round(14 * viele_ab / n))
            chart.category_axis.tick_labels.font.size = Pt(groesse)

    # ---- Folien kopieren / löschen -------------------------------------------
    def folie_duplizieren(self, quelle):
        prs = self.prs
        neu = prs.slides.add_slide(quelle.slide_layout)
        for shp in list(neu.shapes):
            shp._element.getparent().remove(shp._element)
        for el in quelle.shapes._spTree.iterchildren():
            if el.tag in (qn("p:nvGrpSpPr"), qn("p:grpSpPr")):
                continue
            neu.shapes._spTree.append(copy.deepcopy(el))
        # Beziehungen (Bilder, Diagramme) übernehmen
        for el in neu.shapes._spTree.iter():
            for attr in (qn("r:embed"), qn("r:id"), qn("r:link")):
                rid = el.get(attr)
                if not rid or rid not in quelle.part.rels:
                    continue
                rel = quelle.part.rels[rid]
                if rel.is_external:
                    continue
                ziel = rel.target_part
                if rel.reltype == RT.CHART:
                    ziel = self._diagramm_klonen(ziel)
                el.set(attr, neu.part.relate_to(ziel, rel.reltype))
        # hinter die Quelle verschieben
        ids = prs.slides._sldIdLst
        neu_id = ids[-1]
        q_index = list(prs.slides).index(quelle)
        ids.remove(neu_id)
        ids.insert(q_index + 1, neu_id)
        return neu

    def _diagramm_klonen(self, part):
        package = part.package
        name = package.next_partname("/ppt/charts/chart%d.xml")
        blob = etree.tostring(part._element)
        neu = ChartPart.load(PackURI(name), part.content_type, package, blob)
        ext = neu._element.find(qn("c:externalData"))
        if ext is not None:
            neu._element.remove(ext)
        xlsx = part.chart_workbook.xlsx_part
        if xlsx is not None:
            neu.chart_workbook.update_from_xlsx_blob(xlsx.blob)
        return neu

    def folien_loeschen(self):
        ids = self.prs.slides._sldIdLst
        for sld in self.loeschen:
            for sid in list(ids):
                if self.prs.part.related_part(sid.rId) is sld.part:
                    self.prs.part.drop_rel(sid.rId)
                    ids.remove(sid)

    # =========================================================================
    #  Folien füllen
    # =========================================================================
    def erstellen(self):
        e = self.e
        self.J = J = int(float(e.wert("Jahr")))
        self.LF = e.txt("Lieferant")
        if not self.LF:
            raise ValueError("Lieferant (Zelle C3) ist leer.")

        self.bau.plan["titel"] = f"Alltron x {self.LF} Jahresgespräch {J}"
        self.titel()
        self.fusszeilen()
        self.setze_text(self.s[2], "Textplatzhalter 3", f"{J} {J + 1}")
        self.einkaufsvolumen()
        self.umsatzentwicklung()
        self.highlights()
        self.datenanbindungen()
        self.lager()
        self.marketing()
        self.rahmenbedingungen()
        for nr in (2, 5, 9, 13, 15):                              # Zwischentitel: lange Wörter nicht trennen
            felder = [f for f in self.s[nr].shapes if f.name == "Textplatzhalter 2" and f.has_text_frame]
            if felder:
                self.bau.gemeinsam_einpassen(self.s[nr], felder, 24)
        for f in self.s[10].shapes:
            if f.has_text_frame and f.text_frame.text.strip() == "Lagerwert und - reichweite":
                self.setze_text(self.s[10], f, "Lagerwert und -reichweite")
        self.folien_loeschen()
        self.hinweise += self.bau.hinweise
        k = self.prs.core_properties
        k.title, k.author, k.last_modified_by = self.bau.plan["titel"], self.stil.get("autor") or e.txt("Teilnehmende").split("|")[0].strip(), self.stil.get("autor") or ""
        return self.prs

    def _reihen(self, spalten, zeilen):
        """Zahlen fürs Diagramm in der Form von folien_plan. spalten: [Jahr alt, Jahr neu] oder [Name]."""
        t = excel_lesen.Tabelle("", "Eingabe")
        t.spalten = [excel_lesen.Spalte("Bezeichnung"), *[excel_lesen.Spalte(str(n), "zahl", "CHF", True, "#,##0") for n in spalten]]
        t.zeilen = [[excel_lesen.Zelle(z[0], z[0]), *[excel_lesen.Zelle(v, "" if v is None else tsd(v), "#,##0") for v in z[1:]]] for z in zeilen]
        t.arten = [""] * len(zeilen)
        return {"kategorien": [z[0] for z in zeilen], "zeit": False, "paar": (1, 2) if len(spalten) == 2 else None, "rest": 0, "tabelle": t,
                "reihen": [{"name": str(n), "werte": [z[i] for z in zeilen], "orte": [""] * len(zeilen), "format": "#,##0", "spalte": i} for i, n in enumerate(spalten, 1)]}

    def _diagramm_neu(self, sld, shp, d, titel, form=None):
        """Diagramm des Musters durch ein gut ablesbares ersetzen (gleiche Stelle, Farben und Schrift der Vorlage)."""
        r = tuple(v / 12700 for v in (shp.left, shp.top, shp.width, shp.height))
        shp._element.getparent().remove(shp._element)
        self.bau.folien = [None] * next(i for i, x in enumerate(self.prs.slides, 1) if x.slide_id == sld.slide_id)
        self.bau._diagramm(sld, d, form or folien_plan.form_waehlen(d), d["tabelle"].spalten[1], r, {"titel": titel, "veraenderung": True})

    @property
    def genau(self):
        return self.stil.get("diagramme", "genau") != "muster"

    def titel(self):
        e, s1, s17 = self.e, self.s[1], self.s[17]
        shp = self.form(s1, "Titel 1")
        if shp is not None:
            p = shp.text_frame.paragraphs[0]
            runs = p.runs
            if len(runs) >= 2:
                runs[0].text = f"Alltron x {self.LF}"
                runs[1].text = f"Jahresgespräch {self.J}"
            else:
                self.setze_text(s1, shp, f"Alltron x {self.LF} Jahresgespräch {self.J}")
            self.bau.gemeinsam_einpassen(s1, [shp], 28)
        self.setze_text(s1, "Untertitel 2", datum_text(e.wert("Datum")))
        teiln = " | ".join(t.strip() for t in e.txt("Teilnehmende").split("|") if t.strip())
        self.setze_text(s1, "Textplatzhalter 3", teiln)
        if teiln:
            self.bau.gemeinsam_einpassen(s1, [f for f in s1.shapes if f.name == "Textplatzhalter 3"], 10)
        # Logo: leer = kein Logo; Name eingetragen aber Bild fehlt = Platzhalter
        logo_platz = "Logo hier einfügen" if e.txt("Logo") else ""
        self.bild_ersetzen(s1, self.form(s1, "Picture 6"), e.txt("Logo"), logo_platz)
        self.bild_ersetzen(s17, self.form(s17, "Picture 6"), e.txt("Logo"), logo_platz)

    def fusszeilen(self):
        for sld in self.prs.slides:
            for shp in sld.placeholders:
                if shp.placeholder_format.type == 15 and shp.has_text_frame and shp.text_frame.text.strip():
                    self.setze_text(sld, shp, f"Alltron x {self.LF} | Jahresgespräch {self.J}")

    def einkaufsvolumen(self):
        e, sld, J = self.e, self.s[3], self.J
        v = [z[0] for z in e.bereich("EV_Werte")]
        v = [float(x) if ist_zahl(x) else None for x in v] + [None] * (5 - len(v))
        if not any(x is not None for x in v):                     # sonst blieben die Zahlen aus dem Muster stehen
            self.hinweise.append("Einkaufsvolumen: keine Zahlen erfasst, die Folie fehlt darum.")
            self.loeschen.append(sld)
            return

        t = "In CHF"
        if v[3] is not None and v[1]:
            t += f"  |  {J} vs. {J - 1}: {pct(v[3] / v[1] - 1)}"
        if v[4] is not None and v[3]:
            t += f"  |  Forecast {J + 1}: {pct(v[4] / v[3] - 1)}"
        self.setze_text(sld, "Text Placeholder 6", t)

        shp = self.form(sld, "Content Placeholder 2")
        if shp is not None:
            zeilen = [(0, f"Wachstum {J + 1}:", None)]
            zeilen += [(1, t, None) for t in e.liste("EV_Treiber")]
            self.absaetze_setzen(shp, zeilen)
            self.bau.gemeinsam_einpassen(sld, [shp], 11)

        shp = self.form(sld, "Inhaltsplatzhalter 7")
        if shp is not None and self.genau:
            namen = [str(J - 2), str(J - 1), f"{J} bis heute", f"{J} Hochrechnung", f"{J + 1} Forecast"]
            zeilen = [(n, w) for n, w in zip(namen, v) if w is not None]
            if len(zeilen) < 5:
                self.hinweise.append(f"Einkaufsvolumen: {5 - len(zeilen)} von 5 Werten {'fehlt' if len(zeilen) == 4 else 'fehlen'}, das Diagramm zeigt nur die vorhandenen.")
            if zeilen:
                self._diagramm_neu(sld, shp, self._reihen(["Einkaufsvolumen"], zeilen), "Einkaufsvolumen in CHF", "saeulen")
        elif shp is not None:
            namen = [str(J - 2), str(J - 1), f"{J} Y2D", f"{J} HR", f"{J + 1} FC"]
            self.diagramm_fuellen(shp, [self.LF], [(n, [w]) for n, w in zip(namen, v)])

    def _tabellen_diagramm(self, sld, shp, zeilen):
        fehlt = [name for name, c, d in zeilen if c is None or d is None]
        if fehlt:
            self.hinweise.append(f"Ohne Wert für beide Jahre: {', '.join(fehlt[:4])}{' …' if len(fehlt) > 4 else ''}.")
        if self.genau:
            self._diagramm_neu(sld, shp, self._reihen([self.J - 1, self.J], [(n, d, c) for n, c, d in zeilen]), f"Umsatz {self.J} und {self.J - 1}")
            return
        kat = []
        for name, c, d in zeilen:
            kat.append(f"{name}\n{delta_kompakt(c, d)}" if c is not None and d is not None else name)
        self.diagramm_fuellen(shp, kat, [
            (str(self.J), [z[1] for z in zeilen]),
            (str(self.J - 1), [z[2] for z in zeilen]),
        ])

    @staticmethod
    def _summen(zeilen):
        return sum(z[1] or 0 for z in zeilen), sum(z[2] or 0 for z in zeilen)

    def umsatzentwicklung(self):
        sld, J = self.s[4], self.J
        zeilen = self.e.tabelle("UG_Tabelle")
        if not zeilen:
            self.hinweise.append("Umsatzentwicklung: keine Statistikgruppen erfasst – Folie weggelassen")
            self.loeschen.append(sld)
            return
        c, d = self._summen(zeilen)
        titel = next((x for x in sld.placeholders if x.placeholder_format.type == 1), None)
        if titel is not None:                                     # im Muster steht hier eine leere zweite Zeile, die den Titel verkleinert
            self.setze_text(sld, titel, " ".join(titel.text_frame.text.split()) or "Umsatzentwicklung")
        self.setze_text(sld, "Text Placeholder 5", f"{J} Y2D vs. {J - 1} Y2D  |  Total {delta_klammer(c, d)}")
        shp = self.form(sld, "Inhaltsplatzhalter 7")
        if shp is not None:
            self._tabellen_diagramm(sld, shp, zeilen)

    def highlights(self):
        e = self.e
        s_zt, s_hl1, s_hl2 = self.s[5], self.s[6], self.s[7]
        aktiv = []
        for k in (1, 2, 3):
            p = f"HL{k}_"
            if e.txt(p + "Aktiv").lower() != "ja":
                continue
            if any(z[1] is not None or z[2] is not None for z in e.tabelle(p + "Tabelle")):
                aktiv.append(k)
            elif e.txt(p + "Titel"):                              # ohne eigene Zahlen stünden dort die aus dem Muster
                self.hinweise.append(f"Highlight «{e.txt(p + 'Titel')}»: noch keine Zahlen erfasst, die Folie fehlt darum.")
        if not aktiv:
            self.loeschen += [s_zt, s_hl1, s_hl2]
            return
        self.setze_text(s_zt, "Textplatzhalter 3", str(self.J))
        folien = [s_hl1, s_hl2]
        if len(aktiv) == 3:
            folien.append(self.folie_duplizieren(s_hl2))
        if len(aktiv) == 1:
            self.loeschen.append(s_hl2)

        for sld, k in zip(folien, aktiv):
            p = f"HL{k}_"
            zeilen = e.tabelle(p + "Tabelle")
            self.setze_text(sld, "Titel 1", e.txt(p + "Titel"))
            mehr = self.bau.titel(sld, sld.slide_layout, e.txt(p + "Titel")) or 0
            ut = e.txt(p + "Untertitel")
            if not ut and zeilen:
                c, d = self._summen(zeilen)
                ut = f"{vz(c - d)}{tsd(c - d)} CHF {'Umsatzwachstum' if c > d else 'Umsatzrückgang'} Y2D" if c != d else "Umsatz Y2D unverändert"
                if d and c != d:
                    ut += f" ({pct(c / d - 1)})"
            self.setze_text(sld, "Textplatzhalter 5", ut)
            if mehr:                                              # Titel braucht zwei Zeilen: Untertitel rutscht nach
                feld = next(x for x in sld.shapes if x.name == "Textplatzhalter 5")
                feld.left, feld.top, feld.width, feld.height = feld.left, feld.top + round(mehr * 12700), feld.width, feld.height
            shp = self.diagramm(sld)
            if zeilen and shp is not None:
                self._tabellen_diagramm(sld, shp, zeilen)

    def datenanbindungen(self):
        e, sld = self.e, self.s[8]
        if not e.aktiv("DA_Aktiv") or not any(e.txt(f"DA_T{k}_{f}") for k in (1, 2) for f in ("Titel", "Text")):
            self.loeschen.append(sld)
            return
        self.setze_text(sld, "Textplatzhalter 5", e.txt("DA_Untertitel"))

        # SmartArt: Daten- und Zeichnungsteil anpassen
        alt = {
            "Preisliste": e.txt("DA_T1_Titel"),
            "Wir haben eine vollständige": e.txt("DA_T1_Text"),
            "Produktdatenanbindung:": e.txt("DA_T2_Titel"),
            "Durch die Anbindung aller": e.txt("DA_T2_Text"),
        }
        teile = [r.target_part for r in sld.part.rels.values()
                 if r.reltype.endswith(("/diagramData", "/diagramDrawing"))]
        for part in teile:
            xml = etree.fromstring(part.blob)
            for absatz in xml.iter(qn("a:p")):
                ts = absatz.findall(".//" + qn("a:t"))
                if not ts:
                    continue
                ganz = "".join(t.text or "" for t in ts)
                for start, neu in alt.items():
                    if ganz.startswith(start):
                        ist_titel = start in ("Preisliste", "Produktdatenanbindung:")
                        ts[0].text = neu
                        for t in ts[1:]:
                            t.text = ""
                        if ist_titel and neu and len(ts) > 1:
                            ts[-1].text = ":"     # Doppelpunkt nicht fett, wie im Muster
                        elif ist_titel and neu and not neu.endswith(":"):
                            ts[0].text = neu + ":"
                        break
            part._blob = etree.tostring(xml, xml_declaration=True, encoding="UTF-8", standalone=True)
        if not e.txt("DA_T2_Titel") and not e.txt("DA_T2_Text"):
            self.hinweise.append("Datenanbindungen: Thema 2 leer – leeres Feld auf der Folie bitte löschen")

    def lager(self):
        e = self.e
        s_zt, s_wert, s_mover, s_wep = self.s[9], self.s[10], self.s[11], self.s[12]
        if not e.aktiv("LG_Aktiv"):
            self.loeschen += [s_zt, s_wert, s_mover, s_wep]
            return
        self.setze_text(s_zt, "Textplatzhalter 3", str(self.J))
        self.bild_ersetzen(s_wert, self.form(s_wert, "Picture 6"), e.txt("LG_Bild_Wert"),
                           "Screenshot Lagerwert & -reichweite hier einfügen", box=BOX_INHALT, feld="LG_Bild_Wert")
        self.bild_ersetzen(s_mover, self.form(s_mover, "Picture 6"), e.txt("LG_Bild_Mover"),
                           "Screenshot Slow- & Nonmover hier einfügen", box=BOX_INHALT, feld="LG_Bild_Mover")

        self.setze_text(s_wep, "Textplatzhalter 5", str(self.J))
        shp = self.form(s_wep, "Content Placeholder 2")
        if shp is not None:
            neg, pos = e.liste("WEP_Negativ"), e.liste("WEP_Positiv")
            zeilen = []
            if neg:
                zeilen += [(0, "Negativ:", None)] + [(1, t, None) for t in neg]
            if neg and pos:
                zeilen.append((3, "", None))
            if pos:
                zeilen += [(4, "Positiv:", None)] + [(5, t, None) for t in pos]
            self.absaetze_setzen(shp, zeilen)
            self.bau.gemeinsam_einpassen(s_wep, [shp], 11)
        self.bild_ersetzen(s_wep, self.form(s_wep, "Picture 18"), e.txt("WEP_Bild"),
                           "Screenshot WEP-Auswertung hier einfügen", feld="WEP_Bild")

    def marketing(self):
        e, s_zt, s_mk = self.e, self.s[13], self.s[14]
        if not e.aktiv("MK_Aktiv"):
            self.loeschen += [s_zt, s_mk]
            return
        jahr_muster = "".join(f.text_frame.text for f in s_zt.shapes if f.name == "Textplatzhalter 3").strip()
        self.setze_text(s_zt, "Textplatzhalter 3", str(self.J + 1))
        if not e.txt("MK_Bild") and "MK_Bild" not in self.tabellen and jahr_muster != str(self.J + 1):
            self.hinweise.append(f"Marketing: Das Bild kommt aus dem Muster ({jahr_muster}). Für {self.J + 1} bitte ein neues Bild dazulegen oder in PowerPoint ersetzen.")
        if e.txt("MK_Bild"):
            self.bild_ersetzen(s_mk, self.form(s_mk, "Picture 4"), e.txt("MK_Bild"), loeschen_wenn_leer=False)

    def rahmenbedingungen(self):
        e, J = self.e, self.J
        s_zt, sld = self.s[15], self.s[16]
        if not (e.liste("RB_Konditionen") or any(text(e.wert(f)) for f in ("RB_BonusAJ_Grund", "RB_BonusFJ_Grund", "RB_Ziel"))
                or any(text(v) for f in ("RB_BonusAJ_Staffel", "RB_BonusFJ_Staffel", "RB_Marketing") for z in e.bereich(f) for v in z[1:])):
            self.hinweise.append("Rahmenbedingungen: noch nichts erfasst, die Folie fehlt darum.")
            self.loeschen += [s_zt, sld]
            return
        self.setze_text(s_zt, "Textplatzhalter 3", str(J + 1))
        self.setze_text(sld, "Textplatzhalter 16", str(J + 1))
        self.setze_text(sld, "Textplatzhalter 7", f"Bonus {J}")
        self.setze_text(sld, "Textplatzhalter 9", f"Bonus {J + 1}")

        shp = self.form(sld, "Textplatzhalter 5")
        if shp is not None:
            zeilen = []
            for i, t in enumerate(e.liste("RB_Konditionen")):
                if i:
                    zeilen.append((1, "", None))
                zeilen.append((0, t, None))
            self.absaetze_setzen(shp, zeilen)

        for name, grund, staffel, ziel in (("Textplatzhalter 13", "RB_BonusAJ_Grund", "RB_BonusAJ_Staffel", False),
                                           ("Textplatzhalter 14", "RB_BonusFJ_Grund", "RB_BonusFJ_Staffel", True)):
            shp = self.form(sld, name)
            if shp is None:
                continue
            zeilen = [(0, "Bonusrückvergütung", None)]
            if text(e.wert(grund)):
                zeilen.append((1, f"Ab CHF 0 = {prozent(e.wert(grund))}", None))
            stufen = [(z[0], z[1]) for z in e.bereich(staffel) if ist_zahl(z[0]) and text(z[1])]
            if stufen:
                zeilen.append((2, "Zusätzlich Staffelung", None))
                zeilen += [(1, f"Ab CHF {kurz(float(a))} = {prozent(b)}", None) for a, b in stufen]
            if ziel and ist_zahl(e.wert("RB_Ziel")):
                zeilen.append((0, f"Ziel {J + 1}: CHF {kurz(float(e.wert('RB_Ziel')))}", "alle"))
            self.absaetze_setzen(shp, zeilen)

        shp = self.form(sld, "Textplatzhalter 15")
        if shp is not None:
            zeilen = []
            for z in e.bereich("RB_Marketing"):
                bez, wert = text(z[0]), text(z[1])
                if bez and wert:
                    zeilen.append((0, f"{bez}: {wert}", len(bez)))
                elif bez or wert:
                    zeilen.append((0, bez or wert, len(bez) if bez else None))
            self.absaetze_setzen(shp, zeilen)
        felder = [f for f in sld.shapes if f.name in ("Textplatzhalter 5", "Textplatzhalter 13", "Textplatzhalter 14", "Textplatzhalter 15") and f.has_text_frame]
        if not self.bau.gemeinsam_einpassen(sld, felder, 9):       # alle vier Spalten gleich gross
            self.hinweise.append("Rahmenbedingungen: Es ist mehr Text eingetragen, als auf die Folie passt. Bitte kürzen.")
        koepfe = [f for f in sld.shapes if f.name in ("Textplatzhalter 4", "Textplatzhalter 7", "Textplatzhalter 9", "Textplatzhalter 11") and f.has_text_frame]
        self.bau.gemeinsam_einpassen(sld, koepfe, 10)


# =============================================================================
#  Start
# =============================================================================

def verarbeite(excel, muster, ohne_bilder=False):
    e = Eingabe(excel)
    gen = Generator(muster, e, ohne_bilder)
    prs = gen.erstellen()
    ziel = e.pfad.with_suffix(".pptx")
    prs.save(ziel)
    print(f"✓ {ziel}")
    for h in dict.fromkeys(gen.hinweise):   # doppelte Hinweise nur einmal
        print(f"   ⚠ {h}")
    return ziel


def main():
    ap = argparse.ArgumentParser(description="Jahresgespräch-Präsentation aus Excel erzeugen")
    ap.add_argument("eingabe", help="Ausgefüllte Excel oder Ordner mit mehreren Excel")
    ap.add_argument("--muster", help=f"Muster-Präsentation (Standard: {MUSTER_STANDARD} neben dem Script)")
    ap.add_argument("--ohne-bilder", action="store_true",
                    help="Bilder ignorieren und überall Platzhalter setzen (Bilder später in PowerPoint einfügen)")
    args = ap.parse_args()

    muster = Path(args.muster) if args.muster else Path(__file__).resolve().parent / MUSTER_STANDARD
    if not muster.exists():
        sys.exit(f"Muster-Präsentation nicht gefunden: {muster}\n"
                 f"Lege eine fertige Jahresgespräch-Präsentation als «{MUSTER_STANDARD}» neben das Script "
                 f"oder gib sie mit --muster an.")

    ziel = Path(args.eingabe)
    dateien = sorted(p for p in ziel.glob("*.xlsx") if not p.name.startswith("~$")) if ziel.is_dir() else [ziel]
    if not dateien:
        sys.exit("Keine Excel-Dateien gefunden.")

    fehler = 0
    for f in dateien:
        try:
            verarbeite(f, muster, args.ohne_bilder)
        except Exception as ex:  # eine fehlerhafte Datei soll den Rest nicht stoppen
            fehler += 1
            print(f"✗ {f.name}: {ex}")
    if fehler:
        sys.exit(1)


if __name__ == "__main__":
    main()
