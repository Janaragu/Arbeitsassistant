"""
folien.py – aus einem Folienplan eine präzise PowerPoint bauen

Alles entsteht mit echten PowerPoint-Diagrammen und -Tabellen, in den Farben und Schriften der Vorlage und auf ihren
Layouts – man kann danach jede Zahl und jede Farbe in PowerPoint weiterbearbeiten. Texte werden vorher ausgemessen:
Lange Titel werden kleiner oder zweizeilig, lange Tabellen gehen auf der nächsten Folie weiter. Zum Schluss wird die
fertige Datei wieder geöffnet und jede Zahl mit der Quelle verglichen (pruefen).
"""

import copy
import io
import math
import re

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_AXIS_CROSSES, XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE, XL_TICK_LABEL_POSITION, XL_TICK_MARK
from pptx.enum.dml import MSO_THEME_COLOR as TF
from pptx.enum.shapes import PP_PLACEHOLDER as PH
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

import folien_bild
import folien_plan as fp
import schrift as s
from excel_lesen import MINUS, _ist_zahl, skala, zahl_text
from folien_vorlage import FUSS, NS, Vorlage
from zeichnung import dunkel_genug, kontrast

AKZENTE = (TF.ACCENT_1, TF.ACCENT_2, TF.ACCENT_3, TF.ACCENT_4, TF.ACCENT_5, TF.ACCENT_6)
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _emu(x):
    return Emu(round(x * 12700))


class Bauer:
    def __init__(self, vorlage, plan, teile, stil=None, bilder=None):
        self.v, self.plan, self.teile = vorlage, plan, teile
        self.stil, self.bilder = stil or {}, bilder or {}
        self.prs = vorlage.prs
        self.t = vorlage.thema
        self.normal, self.fett = s.schrift(self.t.minor), s.schrift(self.t.minor, True)
        self.zh = max(self.normal.zeile, self.fett.zeile) + 0.01    # Zeilenhöhe der Vorlagenschrift
        self.folien, self.hinweise, self.belege = [], [], []
        self.gr_titel = self.gr_aussage = None
        self.akzent_text = dunkel_genug(self.t.name("accent1"))

    # ---- Grundlagen ----------------------------------------------------------
    def folie(self, layout, eintrag):
        f = self.prs.slides.add_slide(layout)
        self.folien.append({"eintrag": eintrag["id"], "titel": eintrag.get("titel") or "", "art": eintrag["art"]})
        return f

    @staticmethod
    def _ph(folie, *arten):
        return next((p for p in folie.placeholders if p.placeholder_format.type in arten), None)

    @staticmethod
    def weg(form):
        form._element.getparent().remove(form._element)

    def aufraeumen(self, folie, behalten=()):
        """Leere Platzhalter entfernen (sonst steht in PowerPoint «Text hinzufügen»)."""
        for p in list(folie.placeholders):
            if p.placeholder_format.type in FUSS or p in behalten:
                continue
            if not (p.has_text_frame and p.text_frame.text.strip()):
                self.weg(p)

    def fusszeile(self, folie, layout):
        """Seitenzahl, Fusszeile und Datum aus dem Layout übernehmen (python-pptx lässt sie weg)."""
        nr = max([int(x.get("id")) for x in folie._element.iter(qn("p:cNvPr"))] + [1])
        da = {p.placeholder_format.type for p in folie.placeholders}
        texte = {PH.FOOTER: self.stil.get("fusszeile", self.plan.get("titel") or ""), PH.DATE: self.stil.get("datum") or ""}
        for p in layout.placeholders:
            art = p.placeholder_format.type
            if art not in FUSS or art in da:
                continue
            if art == PH.SLIDE_NUMBER and self.stil.get("seitenzahl", True):
                inhalt = '<a:p><a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum"><a:rPr lang="de-CH"/><a:t>%d</a:t></a:fld></a:p>' % len(self.folien)
            elif art in texte and texte[art].strip():
                inhalt = f'<a:p><a:r><a:rPr lang="de-CH"/><a:t>{_xml(self._fuss_kurz(layout, p, texte[art]))}</a:t></a:r></a:p>'
            else:
                continue
            ph = next(p._element.iter(qn("p:ph")))
            nr += 1
            attr = " ".join(f'{k}="{v}"' for k, v in ph.attrib.items() if k in ("type", "idx", "sz"))
            folie.shapes._spTree.append(parse_xml(
                f'<p:sp {NS}><p:nvSpPr><p:cNvPr id="{nr}" name="{_xml(p.name)}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph {attr}/></p:nvPr></p:nvSpPr>'
                f'<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>{inhalt}</p:txBody></p:sp>'))

    def _fuss_kurz(self, layout, p, text):
        """Fusszeile auf die Zeilen kürzen, die in ihr Feld passen."""
        text = " ".join(text.split())
        stil, k = self.v.stil(layout, p.placeholder_format.idx)
        if not stil:
            return text
        sch = s.schrift(self.t.schriftname(stil["latin"]), stil["b"], stil["i"])
        b, h = p.width / 12700 - k["l"] - k["r"], p.height / 12700 - k["t"] - k["b"]
        zeilen = max(1, int(h / (stil["sz"] * 1.2)))
        if len(s.umbrechen(text, sch, stil["sz"], b)) <= zeilen:
            return text
        self.hinweise.append("Die Fusszeile ist zu lang und wurde gekürzt.")
        while len(s.umbrechen(text + " …", sch, stil["sz"], b)) > zeilen and len(text) > 4:
            text = text[:-1].rstrip(" ,;:–-")
        return text + " …"

    def titel(self, folie, layout, text, ein_zeilig=True):
        """Titel setzen und so verkleinern, dass er in sein Feld passt. Rückgabe: zusätzliche Höhe, falls er zwei Zeilen braucht."""
        p = self._ph(folie, PH.TITLE, PH.CENTER_TITLE)
        text = " ".join((text or "").split())
        if p is None:                                             # Layout ohne Titelfeld (z.B. Zwischentitel mit zwei Textfeldern)
            return None
        p.text_frame.text = text
        x, y, b, h = (v / 12700 for v in (p.left, p.top, p.width, p.height))
        g, mehr, stil = self._titelmass(layout, text, b, h, ein_zeilig)
        if g < stil["sz"] - 0.1:
            for r in p.text_frame.paragraphs[0].runs:
                r.font.size = Pt(int(g * 2) / 2)
        if mehr:
            p.left, p.top, p.width, p.height = _emu(x), _emu(y), _emu(b), _emu(h + mehr)
        return mehr

    def _titelmass(self, layout, text, b, h, ein_zeilig=True):
        """(Schriftgrösse, zusätzliche Höhe, Format) für einen Titel in seinem Feld."""
        stil, k = self.v.stil(layout, "titel")
        sch = s.schrift(self.t.schriftname(stil["latin"]), stil["b"], stil["i"])
        abstand = (sch.auf + sch.ab) * (stil["lnSpc"][1] if stil["lnSpc"][0] == "pct" else 1)
        ib, ih = b - k["l"] - k["r"], h - k["t"] - k["b"]
        gross = stil["sz"] if not ein_zeilig else min(stil["sz"], self.gr_titel or 999)
        erlaubt = 1 if ein_zeilig and ih < 1.8 * stil["sz"] * abstand else None
        g, zeilen, passt = s.groesste(text, sch, ib, max(ih, gross * abstand) + gross * 0.12, gross, max(12, gross * (0.72 if ein_zeilig else 0.5)), abstand, max_zeilen=erlaubt)
        mehr = 0
        if not passt and not ein_zeilig:                          # sehr langer Titel auf Titel- oder Schlussfolie: noch kleiner statt über den Rand
            g, zeilen, passt = s.groesste(text, sch, ib, ih, gross * 0.5, 11, abstand)
        if not passt and ein_zeilig:
            g, zeilen, _ = s.groesste(text, sch, ib, gross * abstand * 1.7, gross * 0.78, max(12, gross * 0.55), abstand, max_zeilen=2)
            mehr = max(0, len(zeilen) * g * abstand - ih)
        return g, mehr, stil

    def frei(self, titel, unter):
        """Fläche, die unter Titel und Aussage übrig bleibt – ohne eine Folie anzulegen."""
        layout = self.v.inhalt
        fl = self.v.flaechen(layout)
        t = fl["titel"]
        _, mehr, _ = self._titelmass(layout, " ".join((titel or "").split()), t[2], t[3])
        u = fl["unter"]
        unten = (u[1] + u[3] if u else t[1] + t[3]) + mehr
        unter = " ".join((unter or "").split())
        if unter:
            u = u or (t[0], t[1] + t[3] + 2, t[2], 24)
            stil = self.v.stil(layout, fl["ph_unter"])[0] if fl["ph_unter"] is not None else None
            sch = s.schrift(self.t.schriftname(stil["latin"]), stil["b"], stil["i"]) if stil else self.normal
            n = min(stil["sz"] if stil else 16, self.gr_aussage or 16)
            unten = u[1] + mehr + max(u[3], len(s.umbrechen(unter, sch, n, u[2])) * n * _zeilenhoehe(sch, stil))
        x, y, b, h = fl["inhalt"]
        oben = max(y, unten + 12)
        return x, oben, b, y + h - oben

    def aussage(self, folie, layout, text, flaechen, mehr):
        """Die Zeile unter dem Titel. Rückgabe: Unterkante."""
        text = " ".join((text or "").split())
        u = flaechen["unter"]
        t = flaechen["titel"]
        if not text:
            return (u[1] + u[3] if u else t[1] + t[3]) + mehr
        idx = flaechen["ph_unter"]
        p = next((q for q in folie.placeholders if q.placeholder_format.idx == idx), None) if idx is not None else None
        if p is None:
            u = u or (t[0], t[1] + t[3] + 2, t[2], 24)
            p = folie.shapes.add_textbox(*(_emu(v) for v in u))
            p.name = "Aussage"
            tf = p.text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.text = text
            g, sch, stil = 16, self.normal, None
            tf.paragraphs[0].runs[0].font.size = Pt(g)
            tf.paragraphs[0].runs[0].font.color.theme_color = TF.TEXT_1
            tf.paragraphs[0].runs[0].font.color.brightness = 0.35
        else:
            p.text_frame.text = text
            stil, _ = self.v.stil(layout, idx)
            g, sch = stil["sz"], s.schrift(self.t.schriftname(stil["latin"]), stil["b"], stil["i"])
        x, y, b, h = u
        n = min(g, self.gr_aussage or 16)
        zeilen = s.umbrechen(text, sch, n, b)
        hoch = max(h, len(zeilen) * n * _zeilenhoehe(sch, stil))
        if n < g - 0.1:
            for r in p.text_frame.paragraphs[0].runs:
                r.font.size = Pt(int(n * 2) / 2)
        if mehr or hoch > h:
            p.left, p.top, p.width, p.height = _emu(x), _emu(y + mehr), _emu(b), _emu(hoch)
        return y + mehr + hoch

    def inhaltsfolie(self, eintrag, titel=None, unter=None):
        """Folie mit Titel und Aussage; Rückgabe (Folie, freie Fläche x, y, b, h)."""
        layout = self.v.inhalt
        fl = self.v.flaechen(layout)
        folie = self.folie(layout, dict(eintrag, titel=titel or eintrag.get("titel")))
        mehr = self.titel(folie, layout, titel or eintrag.get("titel") or "") or 0
        unten = self.aussage(folie, layout, unter if unter is not None else eintrag.get("unter"), fl, mehr)
        x, y, b, h = fl["inhalt"]
        oben = max(y, unten + 12)
        return folie, layout, (x, oben, b, y + h - oben)

    @staticmethod
    def _schlicht(p):
        """Absatz ohne Aufzählungszeichen, Einzug und Abstand (manche Vorlagen geben das jedem Textfeld und jeder Zelle mit)."""
        ppr = p._p.get_or_add_pPr()
        ppr.set("marL", "0")
        ppr.set("indent", "0")
        for x in ('<a:lnSpc xmlns:a="%s"><a:spcPct val="100000"/></a:lnSpc>', '<a:spcBef xmlns:a="%s"><a:spcPts val="0"/></a:spcBef>', '<a:spcAft xmlns:a="%s"><a:spcPts val="0"/></a:spcAft>',
                  '<a:buNone xmlns:a="%s"/>'):
            ppr.append(parse_xml(x % A[1:-1]))

    def textfeld(self, folie, x, y, b, h, text, g, farbe=TF.TEXT_1, hell=0, fett=False, ausrichtung=None, name="Text", anker=MSO_ANCHOR.TOP):
        f = folie.shapes.add_textbox(_emu(x), _emu(y), _emu(b), _emu(h))
        f.name = name
        tf = f.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anker
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.text = text
        for p in tf.paragraphs:
            self._schlicht(p)
            if ausrichtung:
                p.alignment = ausrichtung
            for r in p.runs:
                r.font.size, r.font.bold = Pt(g), fett
                r.font.color.theme_color = farbe
                if hell:
                    r.font.color.brightness = hell
        return f

    def notiz(self, folie, text):
        try:
            folie.notes_slide.notes_text_frame.text = text
        except Exception:  # noqa: BLE001 – Notizen sind eine Zugabe
            pass

    def quelle(self, t):
        name = self.plan.get("quelle") or ""
        teile = [x for x in (name, f"Blatt «{t.blatt}»" if t.blatt and t.blatt not in name else "") if x]
        orte = [z.ort for zeile in t.zeilen for z in zeile if z.ort]
        if orte:
            teile.append(f"{orte[0]} bis {orte[-1]}")
        return "Quelle: " + ", ".join(teile) if teile else ""

    # ---- Titel, Zwischentitel, Schluss, Text, Bild ---------------------------
    def titelfolie(self, e):
        layout = self.v.titel or self.v.inhalt
        folie = self.folie(layout, e)
        self.titel(folie, layout, e.get("titel") or self.plan["titel"], ein_zeilig=False)
        unter, fuss = e.get("unter") or self.plan.get("untertitel") or "", self.plan.get("fuss") or ""
        sub = self._ph(folie, PH.SUBTITLE)
        klein = [p for p in folie.placeholders if p.placeholder_format.type == PH.BODY and p.height < 0.2 * self.prs.slide_height]
        if sub is not None:
            sub.text_frame.text = unter or fuss
            fuss = fuss if unter else ""
        elif unter:
            klein and klein.pop(0).text_frame.__setattr__("text", unter)
        if klein and fuss:
            klein[-1].text_frame.text = fuss
        for p in [sub, *klein]:
            self._einpassen(folie, layout, p)
        logo = self.stil.get("logo")
        if logo and self.v.eigen:
            self._bild_setzen(folie, logo, (56, 56, 170, 56), "Logo", links=True)
        self.aufraeumen(folie)

    def _einpassen(self, folie, layout, p):
        """Text eines Platzhalters verkleinern, bis er in sein Feld passt."""
        if p is None or not p.text_frame.text.strip():
            return
        stil, k = self.v.stil(layout, p.placeholder_format.idx)
        if not stil:
            return
        sch = s.schrift(self.t.schriftname(stil["latin"]), stil["b"], stil["i"])
        b, h = p.width / 12700 - k["l"] - k["r"], p.height / 12700 - k["t"] - k["b"]
        g, _, passt = s.groesste(p.text_frame.text, sch, b, max(h, stil["sz"] * 1.25), stil["sz"], max(9, stil["sz"] * 0.55), 1.25)
        if not passt:
            g = s.groesste(p.text_frame.text, sch, b * 0.98, h, 9, 6, 1.32)[0]
            self.hinweise.append(f"«{' '.join(p.text_frame.text.split())[:40]} …» ist sehr lang und steht darum klein. Kürzer ist besser lesbar.")
        if g < stil["sz"] - 0.1:
            for r in p.text_frame.paragraphs[0].runs:
                r.font.size = Pt(int(g * 2) / 2)

    def abschnitt(self, e):
        layout = self.v.zwischen or self.v.titel or self.v.inhalt
        folie = self.folie(layout, e)
        if self.titel(folie, layout, e.get("titel"), ein_zeilig=False) is None:
            felder = [p for p in folie.placeholders if p.placeholder_format.type in (PH.BODY, PH.OBJECT)]
            for p, text in zip(felder, (e.get("titel") or "", e.get("unter") or "")):
                p.text_frame.text = text
                self._einpassen(folie, layout, p)
        else:
            p = self._ph(folie, PH.BODY, PH.SUBTITLE, PH.OBJECT)
            if p is not None and e.get("unter"):
                p.text_frame.text = e["unter"]
                self._einpassen(folie, layout, p)
        self.aufraeumen(folie)
        self.fusszeile(folie, layout)

    def schlussfolie(self, e):
        layout = self.v.schluss or self.v.titel or self.v.inhalt
        folie = self.folie(layout, e)
        self.titel(folie, layout, e.get("titel") or "Herzlichen Dank!", ein_zeilig=False)
        p = self._ph(folie, PH.SUBTITLE, PH.BODY)
        if p is not None and e.get("unter"):
            p.text_frame.text = e["unter"]
            self._einpassen(folie, layout, p)
        self.aufraeumen(folie)
        self.fusszeile(folie, layout)

    def text(self, e):
        """Stichworte. Zu viel Text geht auf der nächsten Folie weiter."""
        rest, nr = [p for p in e.get("punkte") or [] if p.strip()], 1
        layout = self.v.inhalt
        gross = max(layout.placeholders, key=lambda p: (p.width or 0) * (p.height or 0) if p.placeholder_format.type not in (PH.TITLE, *FUSS) else -1, default=None)
        while rest or nr == 1:
            titel = e.get("titel") if nr == 1 else f"{e.get('titel')} (Fortsetzung)"
            folie, layout, (x, y, b, h) = self.inhaltsfolie(e, titel, e.get("unter") if nr == 1 else "")
            feld = next((p for p in folie.placeholders if gross is not None and p.placeholder_format.idx == gross.placeholder_format.idx), None)
            if feld is None:
                feld = folie.shapes.add_textbox(_emu(x), _emu(y), _emu(b), _emu(h))
                feld.text_frame.word_wrap = True
            else:
                feld.left, feld.top, feld.width, feld.height = _emu(x), _emu(y), _emu(b), _emu(h)
            g, n = self._punkte_messen(layout, gross, rest, b, h)
            tf = feld.text_frame
            for i, p in enumerate(rest[:n]):
                a = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                tief = p.startswith("\t")
                a.level = 1 if tief else 0
                a.text = p.strip()
                if g:
                    for r in a.runs:
                        r.font.size = Pt(g - (2 if tief else 0))
            rest, nr = rest[n:], nr + 1
            self.aufraeumen(folie, (feld,))
            self.fusszeile(folie, layout)

    def _punkte_messen(self, layout, ph, punkte, b, h):
        """(Schriftgrösse oder None, Anzahl Punkte, die auf die Folie passen)"""
        if ph is None:
            return 18, min(len(punkte), 10)
        stile = [folien_bild.Folie(layout, self.t).grundstil(ph._element, i) for i in (0, 1)]
        basis = stile[0]["sz"]

        def hoehe(liste, g):
            hoch = 0
            for i, p in enumerate(liste):
                st = stile[1 if p.startswith("\t") else 0]
                gr = g - (2 if p.startswith("\t") else 0) if g else st["sz"]
                sch = s.schrift(self.t.schriftname(st["latin"]), st["b"])
                zeilen = s.umbrechen(p.strip(), sch, gr, b - st["marL"])
                vor = st["spcBef"][1] if st["spcBef"][0] == "pts" else st["spcBef"][1] * gr * 1.2
                hoch += (vor if i else 0) + len(zeilen) * gr * (sch.auf + sch.ab) * (st["lnSpc"][1] if st["lnSpc"][0] == "pct" else 1)
            return hoch
        ziel = [basis, *[g for g in (20, 18, 16, 14) if g < basis]]
        if len(punkte) <= 6 and basis < 20 and hoehe(punkte, 20) <= h * 0.75:
            return 20, len(punkte)
        for g in ziel:
            if hoehe(punkte, g if g != basis else None) <= h:
                return (None if g == basis else g), len(punkte)
        g = max(14, min(ziel))
        n = len(punkte)
        while n > 1 and hoehe(punkte[:n], g) > h:
            n -= 1
        return g, n

    def _bild_setzen(self, folie, daten, r, name="Bild", links=False):
        x, y, b, h = r
        try:
            bild = folie.shapes.add_picture(io.BytesIO(daten), _emu(x), _emu(y))
        except Exception:  # noqa: BLE001 – Format, das PowerPoint so nicht nimmt
            from PIL import Image
            puffer = io.BytesIO()
            Image.open(io.BytesIO(daten)).convert("RGBA").save(puffer, "PNG")
            bild = folie.shapes.add_picture(io.BytesIO(puffer.getvalue()), _emu(x), _emu(y))
        f = min(b * 12700 / bild.width, h * 12700 / bild.height)
        bild.width, bild.height = round(bild.width * f), round(bild.height * f)
        bild.left = _emu(x) if links else _emu(x + (b - bild.width / 12700) / 2)
        bild.top = _emu(y + (h - bild.height / 12700) / 2)
        bild.name = name
        return bild

    def bild(self, e):
        folie, layout, r = self.inhaltsfolie(e)
        daten = self.bilder.get(e.get("bild"))
        if daten:
            b = self._bild_setzen(folie, daten, r, e.get("titel") or "Bild")
            b._element.nvPicPr.cNvPr.set("descr", e.get("titel") or "Bild")
        else:
            self.hinweise.append(f"«{e.get('titel')}»: Das Bild fehlt.")
        self.aufraeumen(folie)
        self.fusszeile(folie, layout)

    def gemeinsam_einpassen(self, folie, formen, tief=9):
        """Mehrere Textfelder nebeneinander gleich stark verkleinern, bis alle in ihr Feld passen. Rückgabe: passt es?"""
        f = folien_bild.Folie(folie, self.t)

        def passt(skala):
            for form in formen:
                el, k = form._element, f.koerper(form._element)
                tx = el.find(qn("p:txBody"))
                teile = folien_bild.absaetze(tx, lambda e, el=el: f.grundstil(el, e), self.t, skala)
                zeilen = folien_bild.zeilen_setzen(teile, self.t, form.width / 12700 - k["l"] - k["r"])
                while zeilen and not zeilen[-1]["stuecke"]:
                    zeilen.pop()
                platz = form.width / 12700 - k["l"] - k["r"]
                if skala > 0.72 and any(sch.breite(w, g) > platz - st["marL"] for st, l, _ in teile for t, ls in l for sch, g in [(s.schrift(self.t.schriftname(ls["latin"]), ls["b"]), ls["sz"])]
                                        for w in t.split()):       # kein Wort mitten durchtrennen
                    return False
                if folien_bild.text_hoehe(zeilen) > form.height / 12700 - k["t"] - k["b"] + 1:
                    return False
            return True
        gross = max((ls["sz"] for form in formen for _, l, _ in folien_bild.absaetze(form._element.find(qn("p:txBody")), lambda e, el=form._element: f.grundstil(el, e), self.t) for _, ls in l), default=0)
        if not gross or passt(1):
            return True
        g = int(gross * 2) / 2
        while g > tief and not passt(g / gross):
            g -= 0.5
        skala = g / gross
        for form in formen:
            el = form._element
            for p in el.iter(qn("a:p")):
                ppr = p.find(qn("a:pPr"))
                stil = f.grundstil(el, int(ppr.get("lvl") or 0) if ppr is not None else 0)
                ende = p.find(qn("a:endParaRPr"))
                for r in p.iter(qn("a:rPr"), qn("a:endParaRPr")):
                    r.set("sz", str(round(int(r.get("sz") or stil["sz"] * 100) * skala / 50) * 50))
                if ende is None and p.find(qn("a:r")) is None:      # leere Zeile als Abstand: mitverkleinern
                    p.append(parse_xml(f'<a:endParaRPr xmlns:a="{A[1:-1]}" lang="de-CH" sz="{round(stil["sz"] * skala * 2) * 50}"/>'))
        return passt(1)

    # ---- Kennzahlen ----------------------------------------------------------
    def kennzahlen(self, e):
        t = self.teile[e["teil"]]
        folie, layout, (x, y, b, h) = self.inhaltsfolie(e)
        werte = [(z[1], z[0].text) for z in t.daten()]
        n = len(werte)
        spalten = n if n <= 3 else 2 if n == 4 else 3
        reihen = -(-n // spalten)
        abstand = 28
        bb = (b - abstand * (spalten - 1)) / spalten
        hh = min(170, (h - 18 * (reihen - 1)) / reihen)
        g = min(s.groesste(w.text, self.fett, bb * 0.86, 70, 52, 24, max_zeilen=1)[0] for w, _ in werte)
        oben = y + max(0, (h - reihen * hh) * 0.28)
        for i, (w, name) in enumerate(werte):
            zx, zy = x + (i % spalten) * (bb + abstand), oben + (i // spalten) * (hh + 18)
            self.textfeld(folie, zx, zy, bb, g * self.zh, w.text, g, TF.ACCENT_1 if kontrast(self.t.name("accent1"), "FFFFFF") > 3 else TF.TEXT_1, fett=True, name=f"Zahl {i + 1}")
            gl, zeilen, _ = s.groesste(name, self.normal, bb, 48, 16, 11, self.zh)
            self.textfeld(folie, zx, zy + g * self.zh + 4, bb, len(zeilen) * gl * self.zh, name, gl, TF.TEXT_1, 0.35, name=f"Beschriftung {i + 1}")
            self.belege.append(("text", len(self.folien), t, w, w.text))
        self.notiz(folie, self.quelle(t))
        self.aufraeumen(folie)
        self.fusszeile(folie, layout)

    # ---- Diagramme -----------------------------------------------------------
    def diagramm(self, e):
        if e.get("form") == "tabelle":
            return self.tabelle(dict(e, spalten=sorted({x for x in [e.get("achse"), *e["werte"]] if x is not None}), zeilen="alle"))
        d = fp.daten(e, self.teile)
        if not d["kategorien"] or all(v is None for r in d["reihen"] for v in r["werte"]):
            self.hinweise.append(f"«{e.get('titel') or 'Diagramm'}»: In dieser Auswahl stehen keine Zahlen. Wähle andere Spalten.")
            return self.text(dict(e, punkte=["In dieser Auswahl stehen keine Zahlen."]))
        t, form = d["tabelle"], e.get("form") or fp.form_waehlen(d)
        spalte = t.spalten[d["reihen"][0]["spalte"]]
        unter = e.get("unter")
        folie, layout, (x, y, b, h) = self.inhaltsfolie(e, None, unter)
        seite = fp.seitenzahlen(e, self.teile) if e.get("grosse_zahlen") else []
        bb = b
        if seite:
            bb = b * 0.68
            self._grosse_zahlen(folie, seite, (x + bb + 36, y, b - bb - 36, h))
        self._diagramm(folie, d, form, spalte, (x, y, bb, h), e)
        self.notiz(folie, self.quelle(t) + (f"\nZusammengezählt nach «{t.spalten[e['gruppe']].name}»." if e.get("gruppe") is not None else "")
                   + (f"\n{d['rest']} kleinere Einträge sind als «Übrige» zusammengefasst." if d["rest"] and any(x.startswith("Übrige (") for x in d["kategorien"]) else ""))
        self.aufraeumen(folie)
        self.fusszeile(folie, layout)
        return None

    def _grosse_zahlen(self, folie, zahlen, r):
        x, y, b, h = r
        hoehen = []
        for i, (wert, text) in enumerate(zahlen):
            g = s.groesste(wert, self.fett, b, 60, 40 if i == 0 else 30, 16, max_zeilen=1)[0]
            gl, z, _ = s.groesste(text, self.normal, b, 60, 14, 11, self.zh)
            hoehen.append((g, gl, len(z)))
        gesamt = sum(g * self.zh + 2 + n * gl * self.zh for g, gl, n in hoehen) + 26 * (len(zahlen) - 1)
        zy = y + max(0, (h - gesamt) * 0.36)
        for i, ((wert, text), (g, gl, n)) in enumerate(zip(zahlen, hoehen)):
            self.textfeld(folie, x, zy, b, g * self.zh, wert, g, TF.TEXT_1, fett=True, name=f"Zahl {i + 1}")
            zy += g * self.zh + 2
            self.textfeld(folie, x, zy, b, n * gl * self.zh, text, gl, TF.TEXT_1, 0.35, name=f"Beschriftung {i + 1}")
            zy += n * gl * self.zh + 26

    def _beschriftungen(self, d, form, b, h, spalte):
        """Zahlenformat und Grösse der Beschriftungen: genau, wenn Platz ist, sonst in Tausend oder Millionen.
        Rückgabe (Format, Grösse, Zusatz) oder None, wenn Beschriftungen nicht lesbar wären."""
        werte = [v for r in d["reihen"] for v in r["werte"] if v is not None]
        n, k = len(d["kategorien"]), len(d["reihen"])
        code = d["reihen"][0]["format"]
        gross = max((abs(v) for v in werte), default=0)
        kurz = []
        if spalte.art == "zahl" and gross >= 10_000:
            if gross >= 2_000_000:
                kurz.append(("#,##0.00,,", "in Mio. " + (spalte.einheit or "")))
            kurz.append(("#,##0,", "in 1000 " + (spalte.einheit or "")))
        ohne_einheit = re.sub(r'\s*"?(?:CHF|EUR|USD|€)"?\s*|\[\$[^\]]*\]\s*', "", code) or code
        wahl = [(ohne_einheit, ""), *kurz] if self.stil.get("zahlen", "genau") == "genau" else [*kurz, (ohne_einheit, "")]
        if spalte.art == "zahl" and gross >= 1000 and "." in ohne_einheit:          # Rappen sind im Diagramm nicht ablesbar
            wahl.insert(1, (re.sub(r"\.0+", "", ohne_einheit), ""))
        for c, zusatz in wahl:
            for g in (14, 13, 12, 11, 10):
                breit = max(self.normal.breite(zahl_text(v, c), g) for v in werte) if werte else 0
                if form == "balken":
                    if h / n >= k * g * self.zh + 4 and breit < b * 0.3:
                        return c, g, zusatz
                elif breit + 2 <= (b / n * 0.98 if k == 1 or form == "gestapelt" else saeulenbreite((b - 12) / n, k) * 1.06):
                    return c, g, zusatz
        return None

    def _diagramm(self, folie, d, form, spalte, r, e):
        x, y, b, h = r
        platz = int(h // (12 * self.zh)) if form == "balken" else 24 if form != "linie" else 400
        if len(d["kategorien"]) > platz:                          # mehr Einträge, als nebeneinander lesbar sind
            if d["zeit"]:
                if form in ("saeulen", "gestapelt") and e.get("form"):
                    self.hinweise.append(f"«{e.get('titel')}»: {len(d['kategorien'])} Einträge haben als Säulen keinen Platz nebeneinander, darum ist es eine Linie.")
                form = "linie"
            else:
                fp.sortieren(d)
                fp.kuerzen(d, platz, all(d["tabelle"].spalten[q["spalte"]].addierbar for q in d["reihen"]))
                self.hinweise.append(f"«{e.get('titel')}»: Das Diagramm zeigt die {platz} grössten Einträge.")
        n, k = len(d["kategorien"]), len(d["reihen"])
        kat = list(d["kategorien"])
        beschriftung = self._beschriftungen(d, form, b, h, spalte) if form != "linie" and n * k <= 60 else None
        if beschriftung is None and form == "saeulen" and not d["zeit"] and n * k <= 40:      # zu eng für Zahlen: liegend hat es Platz
            form, beschriftung = "balken", self._beschriftungen(d, "balken", b, h, spalte)
        if d["paar"] and e.get("veraenderung", True) and form in ("saeulen", "balken") and n <= 10:
            zusatz = [self._veraenderung(d, i, spalte) for i in range(n)]
            kat = [f"{name}\n{z}" if z else name for name, z in zip(kat, zusatz)]
        if beschriftung and beschriftung[2]:                      # gerundete Zahlen: Einheit in eine eigene Zeile über dem Diagramm
            g = 11
            self.textfeld(folie, x + b - 220, y, 220, g * self.zh, "Zahlen " + beschriftung[2].strip(), g, TF.TEXT_1, 0.4, ausrichtung=PP_ALIGN.RIGHT, name="Einheit")
            y, h = y + g * self.zh + 2, h - g * self.zh - 2
        cd = CategoryChartData(number_format=d["reihen"][0]["format"])
        if not (d["zeit"] and n > 8 and form != "balken"):         # lange Zeitachsen lassen Beschriftungen aus, statt sie zu kürzen
            kat = self._kurz(kat, form, b, h / n)
        cd.categories = kat
        for q in d["reihen"]:
            cd.add_series(q["name"], q["werte"], q["format"])
        typ = {"saeulen": XL_CHART_TYPE.COLUMN_CLUSTERED, "balken": XL_CHART_TYPE.BAR_CLUSTERED, "gestapelt": XL_CHART_TYPE.COLUMN_STACKED,
               "linie": XL_CHART_TYPE.LINE_MARKERS if n <= 24 else XL_CHART_TYPE.LINE}[form]
        gf = folie.shapes.add_chart(typ, _emu(x), _emu(y), _emu(b), _emu(h), cd)
        gf.name = "Diagramm"
        gf._element.nvGraphicFramePr.cNvPr.set("descr", (e.get("titel") or "") + ". " + (e.get("unter") or ""))
        ch = gf.chart
        diagramm_stil(ch, self, d, form, (b, h), beschriftung, e)
        self.belege.append(("diagramm", len(self.folien), d["tabelle"], d, e))

    def _kurz(self, kat, form, b, band):
        """Sehr lange Namen am Diagramm mit «…» kürzen, damit sie sich nicht in die Quere kommen (die Tabelle zeigt sie ganz)."""
        if form == "balken":
            zeilen, breite = max(1, int((band - 2) // (10 * self.zh))), b * 0.36
        else:
            zeilen, breite = 4, (b - 60) / len(kat) * 0.92
        aus = []
        for x in kat:
            teile = str(x).split("\n")
            platz = max(1, min(zeilen, 3) - (len(teile) - 1))
            if len(s.umbrechen(teile[0], self.normal, 10, breite)) > platz:
                teile[0] = " ".join(s.umbrechen(teile[0], self.normal, 10, breite, max_zeilen=platz))
            aus.append("\n".join(teile[:max(1, zeilen)]))
        return aus

    @staticmethod
    def _veraenderung(d, i, spalte):
        a, b = d["reihen"][0]["werte"][i], d["reihen"][1]["werte"][i]
        if b is None:
            return "kein Wert"
        if not a:
            return "neu" if a is None or (a == 0 and b) else ""
        if a == b:
            return "unverändert"
        p = fp.wachstum(a, b)
        if (not spalte.addierbar or spalte.art == "prozent") and p:
            return p
        return fp._mit(b - a, d["reihen"][0]["format"], spalte.einheit, True) + (f" ({p})" if p else "")

    # ---- Tabellen ------------------------------------------------------------
    def tabelle(self, e):
        t = self.teile[e["teil"]]
        cs = [c for c in (e.get("spalten") or range(len(t.spalten))) if c < len(t.spalten)]
        zeilen = list(zip(t.zeilen, t.arten))
        grenze = None if e.get("zeilen") in (None, "alle") else int(e["zeilen"])
        weg = 0
        if grenze and sum(not a for _, a in zeilen) > grenze:
            weg = sum(not a for _, a in zeilen) - grenze
            schluss = [z for z in zeilen if z[1] == "summe"][-1:]
            zeilen = [z for z in zeilen if z[1] != "summe"][:grenze] + schluss
        unter = e.get("unter") or (f"Die ersten {grenze} von {grenze + weg} Einträgen" if weg else "")
        flaeche = self.frei((e.get("titel") or "") + " (10/10)", unter)
        for gruppe in self._spaltengruppen(t, cs, zeilen, flaeche[2]):
            seiten, g, breiten = self._seiten(t, gruppe, zeilen, flaeche)
            for i, seite in enumerate(seiten, 1):
                zusatz = f" ({i}/{len(seiten)})" if len(seiten) > 1 else ""
                folie, layout, r = self.inhaltsfolie(e, (e.get("titel") or "") + zusatz, unter)
                self._tabelle(folie, t, gruppe, seite, r, g, breiten)
                self.notiz(folie, self.quelle(t))
                self.aufraeumen(folie)
                self.fusszeile(folie, layout)
        if weg:
            self.hinweise.append(f"«{e.get('titel')}» zeigt {grenze} von {grenze + weg} Einträgen. Mit «Alle Zeilen» kommen alle auf die Folien.")

    def _spaltenmass(self, t, c, zeilen, g):
        """(kleinste, natürliche) Breite einer Spalte bei dieser Schriftgrösse."""
        pad = 2 * g * 0.55
        kopf = t.spalten[c].name
        wort = max((self.fett.breite(w, g) for w in re.findall(r"[^\s\-–/]*[\-–/]+|[^\s\-–/]+", kopf)), default=0)
        nat, mini = min(self.fett.breite(kopf, g), max(wort, 90)), wort
        zahl = t.spalten[c].art in ("zahl", "prozent", "datum", "nummer", "jahr")
        for z, a in zeilen:
            if a == "gruppe" and c == 0:
                continue
            sch = self.fett if a else self.normal
            text = z[c].text
            if zahl:
                b = sch.breite(text, g)
                nat, mini = max(nat, b), max(mini, b)
            else:
                nat = max(nat, *(sch.breite(x, g) for x in text.split("\n")))
                mini = max(mini, min(170, max((sch.breite(w, g) for w in re.findall(r"[^\s\-–/]*[\-–/]+|[^\s\-–/]+", text)), default=0)))
        return mini + pad, nat + pad

    def _spaltengruppen(self, t, cs, zeilen, breite):
        """Passen alle Spalten nebeneinander? Sonst mehrere Gruppen, jede beginnt wieder mit der ersten Spalte."""
        masse = {c: self._spaltenmass(t, c, zeilen[:400], 10)[0] for c in cs}
        if sum(masse.values()) <= breite or len(cs) < 3:
            return [cs]
        gruppen, aktuell, platz = [], [cs[0]], breite - masse[cs[0]]
        for c in cs[1:]:
            if masse[c] > platz and len(aktuell) > 1:
                gruppen.append(aktuell)
                aktuell, platz = [cs[0]], breite - masse[cs[0]]
            aktuell.append(c)
            platz -= masse[c]
        gruppen.append(aktuell)
        self.hinweise.append(f"«{t.titel or t.blatt}» hat {len(cs)} Spalten. Damit alles lesbar bleibt, sind sie auf {len(gruppen)} Folien verteilt.")
        return gruppen

    def _breiten(self, t, cs, zeilen, g, breite):
        masse = [self._spaltenmass(t, c, zeilen[:400], g) for c in cs]
        mini, nat = [m[0] for m in masse], [m[1] for m in masse]
        if sum(mini) > breite:
            return None
        if sum(nat) <= breite:
            ziel = min(breite, max(sum(nat) * 1.25, breite * (0.62 if len(cs) <= 3 else 0.8 if len(cs) == 4 else 1)))
            mehr = ziel - sum(nat)
            text = [i for i, c in enumerate(cs) if t.spalten[c].art == "text"] or list(range(len(cs)))
            teile = [n + (mehr * 0.55 * nat[i] / sum(nat[j] for j in text) if i in text else 0) + mehr * (0.45 if text else 1) / len(cs) for i, n in enumerate(nat)]
            return teile
        return s.breiten_verteilen(mini, nat, breite)

    def _hoehen(self, t, cs, zeilen, g, breiten):
        pad, luft = 2 * g * 0.55, self._luft(g)
        zh = lambda n: n * g * self.zh + 2 * luft + 0.5  # noqa: E731
        kopf = zh(max(len(s.umbrechen(t.spalten[c].name, self.fett, g, b - pad + 0.5)) for c, b in zip(cs, breiten)))
        aus = []
        for z, a in zeilen:
            if a == "gruppe":
                aus.append(zh(1))
                continue
            sch = self.fett if a else self.normal
            aus.append(zh(max(sum(len(s.umbrechen(x, sch, g, b - pad + 0.5)) for x in z[c].text.split("\n")) if z[c].text else 1 for c, b in zip(cs, breiten))))
        return kopf, aus

    @staticmethod
    def _luft(g):
        return max(2.5, g * 0.36)

    def _seiten(self, t, cs, zeilen, inhalt):
        """Schriftgrösse und Aufteilung auf Folien: möglichst eine Folie, sonst gleichmässig verteilt."""
        _, _, b, h = inhalt
        beste = None
        for g in (14, 13, 12, 11, 10.5, 10):
            breiten = self._breiten(t, cs, zeilen, g, b)
            if breiten is None:
                continue
            kopf, hoehen = self._hoehen(t, cs, zeilen, g, breiten)
            if kopf + sum(hoehen) <= h:
                return [zeilen], g, breiten
            if beste is None or g >= 12:
                beste = (g, breiten, kopf, hoehen)
        if beste is None:                                         # selbst bei 10 Punkt zu breit: Wörter dürfen getrennt werden
            g = 10
            masse = [self._spaltenmass(t, c, zeilen[:400], g)[0] for c in cs]
            breiten = [m * b / sum(masse) for m in masse]
            kopf, hoehen = self._hoehen(t, cs, zeilen, g, breiten)
            beste = (g, breiten, kopf, hoehen)
        g, breiten, kopf, hoehen = beste
        platz = h - kopf
        n = max(1, -(-sum(hoehen) // platz))
        ziel = max(sum(hoehen) / n * 1.02, max(hoehen))
        while True:
            seiten, akt, summe = [], [], 0
            for i, (z, hz) in enumerate(zip(zeilen, hoehen)):
                rest = sum(hoehen[i:])
                if akt and (summe + hz > platz or (summe + hz > ziel and rest > platz * 0.12 and z[1] != "summe" and len(seiten) < n - 1)):
                    if akt[-1][1] == "gruppe":                    # Zwischentitel nie allein unten stehen lassen
                        seiten.append(akt[:-1])
                        akt, summe = [akt[-1]], hoehen[i - 1]
                    else:
                        seiten.append(akt)
                        akt, summe = [], 0
                akt.append(z)
                summe += hz
            seiten.append(akt)
            seiten = [q for q in seiten if q]
            return seiten, g, breiten

    def _tabelle(self, folie, t, cs, zeilen, r, g, breiten):
        x, y, b, h = r
        kopf, hoehen = self._hoehen(t, cs, zeilen, g, breiten)
        gf = folie.shapes.add_table(len(zeilen) + 1, len(cs), _emu(x), _emu(y), _emu(sum(breiten)), _emu(kopf + sum(hoehen)))
        gf.name = "Tabelle"
        gf._element.nvGraphicFramePr.cNvPr.set("descr", f"Tabelle {t.titel or t.blatt}")
        tab = gf.table
        pr = tab._tbl.tblPr
        pr.set("bandRow", "0")
        pr.set("firstRow", "1")
        sid = pr.find(qn("a:tableStyleId"))
        if sid is not None:
            sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"        # «Keine Formatvorlage, kein Raster»
        for i, w in enumerate(breiten):
            tab.columns[i].width = _emu(w)
        tab.rows[0].height = _emu(kopf)
        rechts = [t.spalten[c].art in ("zahl", "prozent") for c in cs]
        for i, c in enumerate(cs):
            self._zelle(tab.cell(0, i), t.spalten[c].name, g, True, rechts[i], unten=(1.25, "accent1", 0), unten_buendig=True)
        letzte = len(zeilen)
        for ri, ((z, a), hz) in enumerate(zip(zeilen, hoehen), 1):
            tab.rows[ri].height = _emu(hz)
            if a == "gruppe":
                zelle = tab.cell(ri, 0)
                if len(cs) > 1:
                    zelle.merge(tab.cell(ri, len(cs) - 1))
                self._zelle(zelle, z[0].text, g, True, False, farbe=TF.ACCENT_1 if kontrast(self.t.name("accent1"), "FFFFFF") > 4 else TF.TEXT_1, unten=(0.5, "tx1", 0.8))
                continue
            for i, c in enumerate(cs):
                self._zelle(tab.cell(ri, i), z[c].text, g, a == "summe", rechts[i], oben=(1, "tx1", 0.45) if a == "summe" else None,
                            unten=(0.5, "tx1", 0.85) if ri < letzte and not (ri < letzte and zeilen[ri][1] == "summe") else None, negativ=_ist_zahl(z[c].wert) and z[c].wert < 0)
                if z[c].text:
                    self.belege.append(("tabelle", len(self.folien), t, z[c], (ri, i)))

    def _zelle(self, zelle, text, g, fett, rechts, oben=None, unten=None, farbe=TF.TEXT_1, unten_buendig=False, negativ=False):
        zelle.margin_left = zelle.margin_right = _emu(g * 0.55)
        zelle.margin_top = zelle.margin_bottom = _emu(self._luft(g))
        zelle.vertical_anchor = MSO_ANCHOR.BOTTOM if unten_buendig else MSO_ANCHOR.TOP
        tf = zelle.text_frame
        tf.word_wrap = True
        zeilen = str(text).split("\n")
        for i, z in enumerate(zeilen):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            self._schlicht(p)
            p.alignment = PP_ALIGN.RIGHT if rechts else PP_ALIGN.LEFT
            if not z:                                              # leere Zelle: Schriftgrösse trotzdem setzen, sonst wird die Zeile höher
                p._p.append(parse_xml(f'<a:endParaRPr xmlns:a="{A[1:-1]}" lang="de-CH" sz="{round(g * 100)}"/>'))
                continue
            lauf = p.add_run()
            lauf.text = z
            lauf.font.size, lauf.font.bold = Pt(g), bool(fett)
            lauf.font.color.theme_color = farbe
        pr = zelle._tc.get_or_add_tcPr()
        for k in list(pr):
            pr.remove(k)
        for name, linie in (("lnL", None), ("lnR", None), ("lnT", oben), ("lnB", unten)):
            if linie is None:
                pr.append(parse_xml(f'<a:{name} xmlns:a="{A[1:-1]}" w="0"><a:noFill/></a:{name}>'))
            else:
                w, f, hell = linie
                mod = f'<a:lumMod val="{round((1 - hell) * 100000)}"/><a:lumOff val="{round(hell * 100000)}"/>' if hell else ""
                pr.append(parse_xml(f'<a:{name} xmlns:a="{A[1:-1]}" w="{round(w * 12700)}" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="{f}">{mod}</a:schemeClr></a:solidFill><a:prstDash val="solid"/></a:{name}>'))
        pr.append(parse_xml(f'<a:noFill xmlns:a="{A[1:-1]}"/>'))

    # ---- alles ---------------------------------------------------------------
    def _einheitlich(self, liste):
        """Titel und Aussagen haben auf allen Inhaltsfolien dieselbe Grösse: die grösste, bei der alle auf eine Zeile passen
        (höchstens ein Fünftel kleiner als in der Vorlage – was dann nicht passt, bekommt zwei Zeilen)."""
        layout = self.v.inhalt
        fl = self.v.flaechen(layout)

        def gross(texte, stil, breite, tief):
            if not stil or not texte:
                return None
            sch = s.schrift(self.t.schriftname(stil["latin"]), stil["b"], stil["i"])
            return min(s.groesste(x, sch, breite, stil["sz"] * 1.4, stil["sz"], stil["sz"] * tief, 1.25, max_zeilen=1)[0] for x in texte)
        self.gr_titel = gross([" ".join((e.get("titel") or "").split()) for e in liste if e.get("titel")], self.v.stil(layout, "titel")[0], fl["titel"][2], 0.8)
        unter = [" ".join(e["unter"].split()) for e in liste if e.get("unter")]
        stil = self.v.stil(layout, fl["ph_unter"])[0] if fl["ph_unter"] is not None else None
        self.gr_aussage = gross(unter, stil, fl["unter"][2] if fl["unter"] else 0, 0.75) if stil else None

    def bauen(self):
        arten = {"titel": self.titelfolie, "abschnitt": self.abschnitt, "schluss": self.schlussfolie, "text": self.text, "bild": self.bild, "kennzahlen": self.kennzahlen,
                 "diagramm": self.diagramm, "tabelle": self.tabelle}
        dabei = [e for e in self.plan["folien"] if not e.get("aus") and e["art"] in arten]
        self._einheitlich([e for e in dabei if e["art"] not in ("titel", "abschnitt", "schluss")])
        for e in dabei:
            arten[e["art"]](e)
        k = self.prs.core_properties
        k.title, k.author, k.subject, k.comments = self.plan.get("titel") or "", self.stil.get("autor") or "", "", "Erstellt mit dem Arbeits-Assistenten"
        k.last_modified_by = self.stil.get("autor") or ""
        puffer = io.BytesIO()
        self.prs.save(puffer)
        return puffer.getvalue()


def _zeilenhoehe(sch, stil=None):
    """Zeilenhöhe für Grösse 1 mit dem Zeilenabstand der Vorlage."""
    ab = stil["lnSpc"][1] if stil and stil["lnSpc"][0] == "pct" else 1
    return sch.zeile * ab + 0.04


def _xml(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# -----------------------------------------------------------------------------
#  Aussehen der Diagramme (auch vom Jahresgespräch genutzt)
# -----------------------------------------------------------------------------
def _farbe(fuellung, name, hell=0):
    fuellung.solid()
    fuellung.fore_color.theme_color = name
    if hell:
        fuellung.fore_color.brightness = hell


def _achsentext(achse, g, hell=0.25):
    f = achse.tick_labels.font
    f.size, f.bold = Pt(g), False
    f.color.theme_color = TF.TEXT_1
    if hell:
        f.color.brightness = hell


def _waagrecht(achse):
    """Beschriftungen nie schräg stellen, lieber umbrechen."""
    tx = achse._element.find(qn("c:txPr"))
    if tx is not None and tx.find(qn("a:bodyPr")) is not None:
        tx.find(qn("a:bodyPr")).set("rot", "0")
        tx.find(qn("a:bodyPr")).set("vert", "horz")


def saeulenbreite(band, reihen, hoechstens=58):
    """Breite einer Säule: füllt den Platz angenehm, wird aber nie zum Klotz."""
    return min(hoechstens, band * (0.66 if reihen < 3 else 0.8) / reihen)


def luecke(band, reihen, hoechstens=58):
    """Abstand zwischen den Säulengruppen in Prozent der Säulenbreite (gapWidth)."""
    return max(20, min(500, round((band / saeulenbreite(band, reihen, hoechstens) - reihen - 0.06 * (reihen - 1)) * 100)))


def diagramm_stil(ch, bauer, d, form, masse, beschriftung, e=None):
    b, h = masse
    n, k = len(d["kategorien"]), len(d["reihen"])
    normal = bauer.normal
    ch.has_title = False
    ch._chartSpace.chart.get_or_add_autoTitleDeleted().set("val", "1")
    ch.font.size = Pt(12)
    ch.font.color.theme_color = TF.TEXT_1
    ch.has_legend = k > 1
    if k > 1:
        ch.legend.position = XL_LEGEND_POSITION.TOP
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(12)
        ch.legend.font.color.theme_color = TF.TEXT_1
    plot, cat, val = ch.plots[0], ch.category_axis, ch.value_axis
    negativ = any(v is not None and v < 0 for r in d["reihen"] for v in r["werte"])
    zeigen = beschriftung is not None
    werte = [v for r in d["reihen"] for v in r["werte"] if v is not None] or [0]
    vcode, links, rand, enden = d["reihen"][0]["format"], 0, 8, False      # Werteachse: Zahlenformat und Platz links davon
    if not zeigen:
        summen = [sum(r["werte"][i] or 0 for r in d["reihen"]) for i in range(n)] if form == "gestapelt" else werte
        skala_ = skala(min(summen), max(summen), 5, form != "linie")
        if skala_[2] < 1 and all(float(v).is_integer() for v in werte):      # Stückzahlen: keine halben Striche
            skala_ = skala(min(summen), max(summen), 5, form != "linie", 1)
        prozent = "%" in vcode
        stellen = max(0, -math.floor(math.log10(skala_[2] * (100 if prozent else 1)) + 1e-9))      # so viele, dass jeder Strich eine andere Zahl hat
        vcode = ("0" if prozent else "#,##0") + ("." + "0" * stellen if stellen else "") + ("%" if prozent else "")
        links = max(normal.breite(zahl_text(v, vcode), 11) for v in skala_[:2]) + 12
        if form == "linie" and 1 < k <= 3:                        # mehrere Linien: letzter Wert rechts neben jeder Linie
            letzte = sorted(x for x in (next((v for v in reversed(r["werte"]) if v is not None), None) for r in d["reihen"]) if x is not None)
            enden = all((q - p) * (h - 76) / (skala_[1] - skala_[0]) > 15 for p, q in zip(letzte, letzte[1:]))
            if enden:
                rand = max(normal.breite(zahl_text(v, _kurz_format(d["reihen"][0]["format"], v)), 12.6) for v in letzte) + 16
    # Achsen
    cat.has_major_gridlines = False
    cat.major_tick_mark = cat.minor_tick_mark = XL_TICK_MARK.NONE
    cat.format.line.color.theme_color = TF.TEXT_1
    cat.format.line.color.brightness = 0.7
    cat.format.line.width = Pt(0.75)
    if negativ:
        cat.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    platz = (b - (16 if beschriftung else links + rand)) / n * 0.92 if form != "balken" else b * 0.36
    texte = ch.plots[0].categories
    texte = [str(x) for x in texte]
    g = 13
    zeilen = lambda gr: max(sum(len(s.umbrechen(q, normal, gr, platz)) for q in x.split("\n")) for x in texte)  # noqa: E731
    while g > 9.5 and (any(not s.wort_passt(x, normal, g, platz) for x in texte) or (zeilen(g) * g * bauer.zh > h / n - 2 if form == "balken" else zeilen(g) > 3)):
        g -= 0.5
    skip = 1
    if form != "balken" and d["zeit"] and n > 8:                 # lange Zeitachse: nur so viele Beschriftungen, wie Platz haben
        breit, je = max(normal.breite(x, 1) for x in texte), (b - links - rand) / n
        g = next((gr for gr in (13, 12, 11, 10) if breit * gr + 6 <= je), 0)
        if not g:
            g, skip = 11, max(1, -(-(breit * 11 + 10) // je))
            ueber = max(0, (breit * 11 - je) / 2)                 # erste und letzte Beschriftung ragen über ihren Punkt hinaus
            links, rand = max(links, ueber), max(rand, ueber if (n - 1) % skip == 0 else 8)
    _achsentext(cat, g)
    _waagrecht(cat)
    el = cat._element
    for alt in el.findall(qn("c:tickLblSkip")):
        el.remove(alt)
    neu = parse_xml(f'<c:tickLblSkip xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" val="{int(skip)}"/>')
    danach = next((el.find(qn(x)) for x in ("c:tickMarkSkip", "c:noMultiLvlLbl", "c:extLst") if el.find(qn(x)) is not None), None)
    danach.addprevious(neu) if danach is not None else el.append(neu)
    val.has_major_gridlines = not zeigen
    val.major_tick_mark = val.minor_tick_mark = XL_TICK_MARK.NONE
    val.visible = not zeigen
    if not zeigen:
        val.format.line.fill.background()
        gl = val.major_gridlines.format.line
        gl.color.theme_color, gl.width = TF.TEXT_1, Pt(0.5)
        gl.color.brightness = 0.85
        _achsentext(val, 11, 0.4)
        val.tick_labels.number_format, val.tick_labels.number_format_is_linked = vcode, False
        val.major_unit = skala_[2]                                # Anfang und Ende rechnet PowerPoint, auch wenn man später Zahlen ändert
        if form != "balken":                                      # Zeichenfläche genau setzen: in PowerPoint und in der Vorschau gleich
            kopf = (26 if k > 1 else 0) + (18 if form == "linie" else 6)
            fuss = (1 if skip > 1 else min(4, zeilen(g))) * g * bauer.zh + 10
            ph = max(0.3 * h, h - kopf - fuss)
            _innen(plot._element.getparent(), links / b, kopf / h, (b - links - rand) / b, ph / h)
    if form in ("saeulen", "balken", "gestapelt"):
        if min(werte) >= 0:
            val.minimum_scale = 0
        if zeigen and form == "saeulen":                          # Platz für die Zahlen über und unter den Säulen
            spanne = (max(max(werte), 0) - min(min(werte), 0)) or 1
            luft = 1.6 * beschriftung[1] / h * spanne
            val.maximum_scale = max(werte) + luft if max(werte) > 0 else (0 if min(werte) < 0 else 1)
            if min(werte) < 0:
                val.minimum_scale = min(werte) - luft
        band = (h - 20) / n if form == "balken" else b / n
        plot.gap_width = luecke(band, 1 if form == "gestapelt" else k, 30 if form == "balken" else 58)
        plot.overlap = 100 if form == "gestapelt" else (-6 if k > 1 else 0)
        plot.vary_by_categories = False
    if form == "balken":
        cat.reverse_order = True
        lb = min(b * 0.42, max(normal.breite(z, g) for x in texte for q in x.split("\n") for z in s.umbrechen(q, normal, g, platz)) + 16)
        kopf = 26 if k > 1 else 4
        pb = b - lb - 6
        _innen(plot._element.getparent(), lb / b, kopf / h, pb / b, (h - kopf - (4 if zeigen else 24)) / h)
        if zeigen:                                                # Platz für die Zahlen links und rechts der Balken genau ausrechnen
            weit = lambda liste: (max((normal.breite(zahl_text(v, beschriftung[0]), beschriftung[1]) for v in liste), default=-9) + 9) / pb  # noqa: E731
            links, rechts = weit([v for v in werte if v < 0]), weit([v for v in werte if v >= 0])
            hoch, tief = max(max(werte), 0), min(min(werte), 0)
            ganz = ((hoch - tief) or 1) / max(0.2, 1 - links - rechts)
            val.minimum_scale, val.maximum_scale = tief - links * ganz, hoch + rechts * ganz
        cat.crosses = XL_AXIS_CROSSES.MAXIMUM if not zeigen else XL_AXIS_CROSSES.AUTOMATIC
    # Farben: Vergleich = grau (alt) und Akzent (neu), sonst Akzente der Vorlage
    for i, reihe in enumerate(plot.series):
        name = d["reihen"][i]["name"]
        if d["paar"] and k == 2:
            farbe, hell = (TF.TEXT_1, 0.68) if i == 0 else (TF.ACCENT_1, 0)
        else:
            farbe, hell = AKZENTE[i % 6], 0
        if k > 1 and not d["paar"] and fp.AUSBLICK.search(name):
            hell = 0.5
        if form == "linie":
            reihe.smooth = False
            reihe.format.line.width = Pt(2.5)
            reihe.format.line.color.theme_color = farbe
            if hell:
                reihe.format.line.color.brightness = hell
            m = reihe.marker
            if n <= 24:
                m.style, m.size = XL_MARKER_STYLE.CIRCLE, 7
                _farbe(m.format.fill, farbe, hell)
                m.format.line.color.theme_color = TF.BACKGROUND_1
            else:
                m.style = XL_MARKER_STYLE.NONE
            if k == 1 or enden:
                _linienzahlen(reihe, d["reihen"][i], n, k, normal, b - links - rand, ph / (skala_[1] - skala_[0]), rand, (b, h), skala_[0])
            continue
        reihe.invert_if_negative = False
        _farbe(reihe.format.fill, farbe, hell)
        if k == 1:
            for j, q in enumerate(d["kategorien"]):
                if q.startswith("Übrige ("):
                    _farbe(reihe.points[j].format.fill, TF.TEXT_1, 0.68)
                elif fp.AUSBLICK.search(q):                       # Ausblick: helle Säule mit Rand, klar anders als echte Zahlen
                    p = reihe.points[j]
                    _farbe(p.format.fill, farbe, 0.82)
                    p.format.line.color.theme_color = farbe
                    p.format.line.width = Pt(1.25)
    if zeigen:
        code, gr, _ = beschriftung
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.show_value = True
        dl.number_format, dl.number_format_is_linked = code, False
        dl.font.size = Pt(gr)
        if form == "gestapelt":
            dl.position = XL_LABEL_POSITION.CENTER
        else:
            dl.position = XL_LABEL_POSITION.OUTSIDE_END
            dl.font.color.theme_color = TF.TEXT_1


def _innen(plotarea, x, y, b, h):
    """Zeichenfläche des Diagramms fest setzen (Anteile), damit lange Beschriftungen genug Platz haben."""
    alt = plotarea.find(qn("c:layout"))
    neu = parse_xml('<c:layout xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:manualLayout><c:layoutTarget val="inner"/><c:xMode val="edge"/><c:yMode val="edge"/>'
                    f'<c:x val="{x:.5f}"/><c:y val="{y:.5f}"/><c:w val="{b:.5f}"/><c:h val="{h:.5f}"/></c:manualLayout></c:layout>')
    if alt is not None:
        plotarea.replace(alt, neu)
    else:
        plotarea.insert(0, neu)


def _kurz_format(code, groesster):
    """Ab 1000 ohne Rappen."""
    return re.sub(r"\.0+", "", code) if abs(groesster) >= 1000 else code


def _linienzahlen(reihe, daten, n, k, normal, b, hoch, rand, ganz, unten):
    """Bei Linien nur die wichtigen Zahlen anschreiben: alle, wenn wenig Punkte; sonst höchster und letzter Wert.
    Die Zahl steht dort, wo die Linie nicht durchgeht: über Spitzen, unter Tälern, an Hängen seitlich versetzt.
    hoch: Punkt pro Einheit, rand: freier Platz rechts der Zeichenfläche, ganz: Grösse des Diagramms, unten: Anfang der Achse."""
    werte = daten["werte"]
    voll = [i for i, v in enumerate(werte) if v is not None]
    if not voll or k > 3:
        return
    code = _kurz_format(daten["format"], max((werte[i] for i in voll), key=abs) if k == 1 else werte[voll[-1]])
    breit = max(normal.breite(zahl_text(werte[i], code), 12) for i in voll) + 8
    zeigen = voll if k == 1 and breit <= b / n else sorted({voll[-1], max(voll, key=lambda i: werte[i])}) if k == 1 else [voll[-1]]
    for i in zeigen:
        dl = reihe.points[i].data_label
        dl.has_text_frame = False
        halb, je, versatz, hinauf = normal.breite(zahl_text(werte[i], code), 12) * 0.54, b / n, 0, 0
        vor, nach = (((werte[j] - werte[i]) * hoch / je if 0 <= j < n and werte[j] is not None else None) for j in (i - 1, i + 1))      # Steigung zu den Nachbarn
        if k > 1 or (i + 0.5) * je < halb:                        # mehrere Linien: rechts daneben. Am Rand nicht über die Achse oder die Folie hinaus
            lage = XL_LABEL_POSITION.RIGHT
        elif (n - i - 0.5) * je + rand < halb:
            lage = XL_LABEL_POSITION.LEFT
        elif min(vor if vor is not None else 1, nach if nach is not None else 1) > 0.12 and (vor is not None or nach is not None):
            lage = XL_LABEL_POSITION.BELOW
            if (werte[i] - unten) * hoch < 23:                    # Tal knapp über der Achse: darunter stehen schon die Kategorien
                steil = max(vor or 0, nach or 0)
                lage = XL_LABEL_POSITION.RIGHT if (nach or 0) > 1 else XL_LABEL_POSITION.LEFT if (vor or 0) > 1 else XL_LABEL_POSITION.ABOVE
                hinauf = max(0, steil * halb - 4) if lage == XL_LABEL_POSITION.ABOVE else 0
        else:
            lage = XL_LABEL_POSITION.ABOVE
            steil = max(vor or 0, nach or 0)                      # die Linie kommt von oben: ausweichen, je steiler, desto weiter
            if steil > 0.1:
                frei = max(0, je - breit) if len(zeigen) > 2 else halb      # höchstens bis zur Zahl daneben, den Rest nach oben
                versatz = min(frei, max(0, halb - 4 / steil)) * (1 if (vor or 0) >= (nach or 0) else -1)
                versatz = max(halb - (i + 0.5) * je, min((n - i - 0.5) * je + rand - halb, versatz))
                hinauf = min(26, max(0, steil * (halb - abs(versatz)) - 5))
        dl.position = lage
        dl.font.size, dl.font.bold = Pt(12), True
        dl.font.color.theme_color = TF.TEXT_1
        el = dl._dLbl
        for x in ("c:showLegendKey", "c:showVal", "c:showCatName", "c:showSerName", "c:showPercent", "c:showBubbleSize"):
            y = el.find(qn(x))
            if y is not None:
                y.set("val", "1" if x == "c:showVal" else "0")
        nf = el.find(qn("c:numFmt"))
        if nf is None:
            nf = parse_xml('<c:numFmt xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" formatCode="General" sourceLinked="0"/>')
            idx = el.find(qn("c:idx"))
            for vor in ("c:tx", "c:layout"):
                if el.find(qn(vor)) is not None:
                    idx = el.find(qn(vor))
                    break
            idx.addnext(nf)
        nf.set("formatCode", code)
        nf.set("sourceLinked", "0")
        if abs(versatz) > 1 or hinauf > 1:
            el.find(qn("c:idx")).addnext(parse_xml('<c:layout xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:manualLayout>'
                                                   f'<c:x val="{versatz / ganz[0]:.5f}"/><c:y val="{-hinauf / ganz[1]:.5f}"/></c:manualLayout></c:layout>'))


# -----------------------------------------------------------------------------
#  Kontrolle: stimmt jede Zahl mit der Quelle überein?
# -----------------------------------------------------------------------------
def _quelle_lesen(inhalt, name):
    """Die Excel ein zweites Mal, unabhängig vom ersten Lesen: {(Blatt, Zelle): Wert}"""
    if not inhalt or not name.lower().endswith((".xlsx", ".xlsm")):
        return None
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(inhalt), data_only=True, read_only=True)
    aus = {}
    for ws in wb.worksheets:
        for zeile in ws.iter_rows():
            for z in zeile:
                if z.value is not None:
                    aus[(ws.title, z.coordinate)] = z.value
    wb.close()
    return aus


def _gelesen(text):
    """Angezeigte Zahl zurück in einen Wert: (Zahl, Rundung) – «8.7%» -> (0.087, 0.0005)"""
    t = str(text).replace(MINUS, "-").replace("’", "").replace("'", "")
    m = re.search(r"-?\d+(?:\.(\d+))?", t)
    if not m:
        return None
    stellen = len(m.group(1) or "")
    f = 100 if "%" in t else 1
    return float(m.group(0)) / f, 0.5000001 * 10 ** -stellen / f


def pruefen(pptx, belege, inhalt=None, name=""):
    """Öffnet die fertige Präsentation und vergleicht jede Zahl mit der Quelle.
    Rückgabe {"zahlen", "falsch": [...], "quelle": bool}"""
    prs = Presentation(io.BytesIO(pptx))
    folien = list(prs.slides)
    roh = _quelle_lesen(inhalt, name)
    zahlen, falsch = 0, []

    def quellwert(t, ort, ersatz):
        if roh is None or not ort:
            return ersatz
        teile = [roh.get((t.blatt, o)) for o in ort.split("+")]
        w = [x for x in teile if _ist_zahl(x)]
        return sum(w) if w else (teile[0] if teile else None)
    for art, nr, t, a, b in belege:
        folie = folien[nr - 1]
        if art == "diagramm":
            ch = next((x.chart for x in folie.shapes if x.has_chart), None)
            for reihe, soll in zip(ch.plots[0].series, a["reihen"]) if ch is not None else ():
                for i, v in enumerate(soll["werte"]):
                    ist = reihe.values[i] if i < len(reihe.values) else None
                    q = quellwert(t, soll["orte"][i], v)
                    if v is None and ist is None:
                        continue
                    zahlen += 1
                    if ist is None or not _ist_zahl(q) or abs(ist - q) > max(1e-9, abs(q) * 1e-9):
                        falsch.append((nr, f"{soll['name']}, {a['kategorien'][i]}: {ist} statt {q}"))
        elif art == "tabelle":
            tab = next((x.table for x in folie.shapes if x.has_table), None)
            ist = tab.cell(*b).text_frame.text if tab is not None else ""
            if _ist_zahl(a.wert):
                q, g = quellwert(t, a.ort, a.wert), _gelesen(ist)
                zahlen += 1
                skala = 1000 if re.search(r",\s*(\"|$|;|\\)", a.format) else 1
                if q == 0 and ist.strip() in ("–", "-", ""):       # Buchhaltungsformat: Null als Strich
                    continue
                if g is None or not _ist_zahl(q) or (abs(g[0] - q) > g[1] + abs(q) * 1e-9 and abs(g[0] - q * 100) > g[1] and skala == 1):
                    falsch.append((nr, f"{ist} statt {q}"))
            elif ist != a.text:
                falsch.append((nr, f"«{ist[:40]}» statt «{a.text[:40]}»"))
        elif art == "text":
            if not any(x.has_text_frame and x.text_frame.text == b for x in folie.shapes):
                falsch.append((nr, f"«{b}» fehlt"))
            zahlen += 1
    return {"zahlen": zahlen, "falsch": falsch, "quelle": roh is not None}


def erstellen(plan, teile, vorlage=None, stil=None, bilder=None, inhalt=None):
    """Plan + Daten -> {"pptx", "folien", "hinweise", "pruefung"}. vorlage: Bytes oder None (eigenes Design)."""
    stil = stil or {}
    v = Vorlage(vorlage, stil.get("akzent"), stil.get("schrift"))
    b = Bauer(v, plan, teile, stil, bilder)
    pptx = b.bauen()
    if not b.folien:
        raise ValueError("Es ist keine Folie ausgewählt.")
    return {"pptx": pptx, "folien": b.folien, "hinweise": list(dict.fromkeys(b.hinweise)), "pruefung": pruefen(pptx, b.belege, inhalt, plan.get("quelle") or ""),
            "schrift": None if v.eigen or s.vorhanden(v.thema.minor) else v.thema.minor}


__all__ = ["erstellen", "Bauer", "diagramm_stil", "luecke", "pruefen", "RGBColor", "copy"]
