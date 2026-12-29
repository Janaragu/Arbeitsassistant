"""
folien_vorlage.py – PowerPoint-Vorlagen verstehen oder ohne Vorlage ein eigenes Design bauen

Aus eurer Vorlage (.pptx/.potx) werden Layouts, Farben, Schriften und die nutzbare Fläche gelesen. Ohne Vorlage entsteht
ein sauberes 16:9-Design mit richtigem Master und Layouts in der Farbe und Schrift, die im Profil gewählt sind. So bleibt
in PowerPoint alles bearbeitbar: Farbe im Design ändern, und die ganze Präsentation zieht mit.
"""

import colorsys
import io
import re
import zipfile

from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER as PH
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from folien_bild import PT, Folie, Thema
from zeichnung import mischen, rgb

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
REIHEN = ("257DE0", "F47230", "00A184", "6A4CE2", "E4588F", "B7791F", "008A17", "EC4647")      # gut unterscheidbar, auch bei Farbenblindheit
STANDARD_AKZENT, STANDARD_SCHRIFT = "0E7490", "Segoe UI"
FUSS = {PH.DATE, PH.FOOTER, PH.SLIDE_NUMBER}


def _ton(farbe):
    return colorsys.rgb_to_hls(*rgb(farbe))[0]


def reihenfarben(akzent):
    """Farben für mehrere Datenreihen: zuerst der Akzent, dann nur Töne, die sich klar davon abheben."""
    t = _ton(akzent)
    andere = [f for f in REIHEN if min(abs(_ton(f) - t), 1 - abs(_ton(f) - t)) > 0.11]
    return [akzent, *andere][:6]


def oeffnen(inhalt):
    """Presentation aus Bytes – auch .potx (PowerPoint-Vorlage), das python-pptx sonst ablehnt."""
    try:
        return Presentation(io.BytesIO(inhalt))
    except ValueError:
        aus = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(inhalt)) as alt, zipfile.ZipFile(aus, "w", zipfile.ZIP_DEFLATED) as neu:
            for e in alt.infolist():
                daten = alt.read(e.filename)
                if e.filename == "[Content_Types].xml":
                    daten = re.sub(rb"presentationml\.template\.(macroEnabled\.)?main\+xml", b"presentationml.presentation.main+xml", daten)
                neu.writestr(e, daten)
        return Presentation(io.BytesIO(aus.getvalue()))


def folien_entfernen(prs):
    """Beispielfolien der Vorlage entfernen – Layouts und Design bleiben. Auch Abschnitte (Sections) aufräumen."""
    liste = prs.slides._sldIdLst
    for sld in list(liste):
        prs.part.drop_rel(sld.rId)
        liste.remove(sld)
    ext = prs.part._element.find(qn("p:extLst"))
    if ext is not None:
        for e in list(ext):
            if any(k.tag.endswith("}sectionLst") for k in e):
                ext.remove(e)


# -----------------------------------------------------------------------------
#  Vorlage lesen
# -----------------------------------------------------------------------------
def _rechteck(p):
    return tuple(x / PT for x in (p.left or 0, p.top or 0, p.width or 0, p.height or 0))


class Vorlage:
    """Eine geöffnete Vorlage mit gefundenen Layouts und Massen (alles in Punkt)."""

    def __init__(self, inhalt=None, akzent=None, schrift=None, prs=None):
        """inhalt: Vorlage als Bytes (ihre Beispielfolien fallen weg). prs: schon geöffnete Präsentation, bleibt wie sie ist."""
        self.eigen = not inhalt and prs is None
        self.prs = prs or (oeffnen(inhalt) if inhalt else eigenes_design(akzent or STANDARD_AKZENT, schrift or STANDARD_SCHRIFT))
        if inhalt:
            folien_entfernen(self.prs)
        self.b, self.h = self.prs.slide_width / PT, self.prs.slide_height / PT
        self.layouts = [l for m in self.prs.slide_masters for l in m.slide_layouts]
        self.titel = self._finden(("titelfolie", "title slide", "titelseite"), ("title",), {PH.CENTER_TITLE})
        self.inhalt = self._inhalt()
        self.zwischen = self._finden(("zwischentitel", "abschnitt", "section", "kapiteltitel", "kapitel"), ("secHead",))
        self.schluss = next((l for l in self.layouts if re.search(r"abschluss|schlussfolie|schluss|danke|thank|closing|ende\b", l.name, re.IGNORECASE)), None)
        self.thema = Thema(self.inhalt.slide_master)

    def _finden(self, worte, arten=(), platzhalter=None):
        for w in worte:
            for l in self.layouts:
                if l.name.lower().startswith(w) or w in l.name.lower().split():
                    return l
        for l in self.layouts:
            if l._element.get("type") in arten:
                return l
        if platzhalter:
            return next((l for l in self.layouts if platzhalter <= {p.placeholder_format.type for p in l.placeholders}), None)
        return None

    def _inhalt(self):
        """Layout mit Titel und einer grossen Inhaltsfläche; am liebsten mit Zeile für den Untertitel und ohne Zierrat."""
        beste = None
        for l in self.layouts:
            titel = [p for p in l.placeholders if p.placeholder_format.type == PH.TITLE]
            if not titel:
                continue
            uebrige = [p for p in l.placeholders if p.placeholder_format.type not in FUSS and p not in titel]
            gross = [p for p in uebrige if p.width and p.width / PT * p.height / PT > 0.3 * self.b * self.h]
            klein = [p for p in uebrige if p not in gross]
            unter = [p for p in klein if p.height and p.height / PT < 0.12 * self.h and (p.top or 0) >= (titel[0].top or 0)]
            punkte = 10 * (len(gross) == 1) + 4 * bool(unter) - 6 * len([p for p in klein if p not in unter]) - 8 * max(0, len(gross) - 1) \
                - 2 * sum(1 for s in l.shapes if not s.is_placeholder) + 2 * bool(re.fullmatch(r"titel und inhalt|title and content", l.name.strip(), re.IGNORECASE))
            punkte += 3 if l._element.get("type") in ("obj", "titleOnly") else 0
            if beste is None or punkte > beste[0]:
                beste = (punkte, l)
        return beste[1] if beste else self.layouts[min(1, len(self.layouts) - 1)]

    def flaechen(self, layout=None):
        """{"titel", "unter", "inhalt"}: Rechtecke (x, y, b, h). «unter» fehlt, wenn das Layout keine Zeile dafür hat."""
        layout = layout or self.inhalt
        phs = [p for p in layout.placeholders if p.placeholder_format.type not in FUSS]
        titel = next((p for p in phs if p.placeholder_format.type in (PH.TITLE, PH.CENTER_TITLE)), None)
        t = _rechteck(titel) if titel is not None else (0.058 * self.b, 0.06 * self.h, 0.88 * self.b, 0.09 * self.h)
        gross = [p for p in phs if p is not titel and p.width and p.width / PT * p.height / PT > 0.2 * self.b * self.h]
        unter = [p for p in phs if p is not titel and p not in gross and p.height and p.height / PT < 0.12 * self.h
                 and (t[1] - 4) <= p.top / PT <= t[1] + t[3] + 0.1 * self.h and p.width / PT > 0.4 * self.b]
        u = _rechteck(unter[0]) if unter else None
        fuss = [p.top / PT for p in layout.placeholders if p.placeholder_format.type in FUSS and p.top and p.top / PT > 0.75 * self.h]
        unten = min([*fuss, 0.94 * self.h]) - 8
        if gross:
            i = _rechteck(gross[0])
            if len(gross) > 1:
                x = min(_rechteck(p)[0] for p in gross)
                i = (x, i[1], max(_rechteck(p)[0] + _rechteck(p)[2] for p in gross) - x, i[3])
        else:
            y = (u[1] + u[3] if u else t[1] + t[3]) + 0.035 * self.h
            i = (t[0], y, t[2], unten - y)
        oben = (u[1] + u[3] if u else t[1] + t[3]) + 6                      # Inhalt nie über Titel oder Fusszeile
        y = max(i[1], oben)
        return {"titel": t, "unter": u, "inhalt": (i[0], y, i[2], min(i[1] + i[3], unten) - y), "ph_unter": unter[0].placeholder_format.idx if unter else None}

    def stil(self, layout, art):
        """Geerbtes Textformat eines Platzhalters im Layout: art = «titel» oder Nummer (idx)."""
        f = Folie(layout, self.thema if layout.slide_master is self.inhalt.slide_master else None)
        for p in layout.placeholders:
            if (art == "titel" and p.placeholder_format.type in (PH.TITLE, PH.CENTER_TITLE)) or p.placeholder_format.idx == art:
                return f.grundstil(p._element), f.koerper(p._element)
        return None, None

    def farbe(self, name):
        return self.thema.name(name)


# -----------------------------------------------------------------------------
#  Eigenes Design (ohne Vorlage)
# -----------------------------------------------------------------------------
def _ph(nr, name, art, idx, xywh, text, stil="", koerper="", ebenen=False):
    x, y, b, h = (round(v * PT) for v in xywh)
    p = f'type="{art}"' if art else ""
    i = f' idx="{idx}"' if idx is not None else ""
    if art == "sldNum":
        inhalt = '<a:p><a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum"><a:rPr lang="de-CH"/><a:t>‹Nr.›</a:t></a:fld><a:endParaRPr lang="de-CH"/></a:p>'
    else:
        namen = [text, "Zweite Ebene", "Dritte Ebene"] if ebenen else [text]
        inhalt = "".join(f'<a:p><a:pPr lvl="{e}"/><a:r><a:rPr lang="de-CH"/><a:t>{t}</a:t></a:r></a:p>' for e, t in enumerate(namen))
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{nr}" name="{name}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph {p}{i}/></p:nvPr></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{b}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr lIns="0" tIns="0" rIns="0" bIns="0" {koerper}><a:noAutofit/></a:bodyPr><a:lstStyle>{stil}</a:lstStyle>{inhalt}</p:txBody></p:sp>')


def _stil(g, farbe="tx1", fett=False, algn="l", abstand=100, extra=""):
    return (f'<a:lvl1pPr marL="0" indent="0" algn="{algn}"><a:lnSpc><a:spcPct val="{abstand * 1000}"/></a:lnSpc><a:buNone/><a:defRPr sz="{g * 100}" b="{int(fett)}">'
            f'<a:solidFill><a:schemeClr val="{farbe}">{extra}</a:schemeClr></a:solidFill></a:defRPr></a:lvl1pPr>')


def _form(nr, name, punkte, farbe, deck=100, extra=""):
    """Freie Form über die ganze Folie; punkte = Pfadbefehle in Punkt."""
    b, h = 960, 540
    p = ""
    for k in punkte:
        pts = "".join(f'<a:pt x="{round(k[i] * 100)}" y="{round(k[i + 1] * 100)}"/>' for i in range(1, len(k), 2))
        p += {"M": f"<a:moveTo>{pts}</a:moveTo>", "L": f"<a:lnTo>{pts}</a:lnTo>", "C": f"<a:cubicBezTo>{pts}</a:cubicBezTo>", "Z": "<a:close/>"}[k[0]]
    alpha = f'<a:alpha val="{deck * 1000}"/>' if deck < 100 else ""
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{nr}" name="{name}"/><p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr><a:xfrm><a:off x="0" y="0"/>'
            f'<a:ext cx="{b * PT}" cy="{h * PT}"/></a:xfrm><a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/>'
            f'<a:pathLst><a:path w="{b * 100}" h="{h * 100}">{p}</a:path></a:pathLst></a:custGeom><a:solidFill><a:schemeClr val="{farbe}">{extra}{alpha}</a:schemeClr></a:solidFill>'
            f'<a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="de-CH"/></a:p></p:txBody></p:sp>')


# Fliessende Form am rechten Rand (Titel und Schluss) und unten (Zwischentitel)
FLUSS = [([("M", 960, 0), ("L", 596, 0), ("C", 566, 96, 688, 150, 640, 262), ("C", 604, 346, 520, 400, 552, 540), ("L", 960, 540), ("Z",)], 16),
         ([("M", 960, 0), ("L", 668, 0), ("C", 612, 104, 742, 176, 694, 288), ("C", 660, 368, 590, 430, 624, 540), ("L", 960, 540), ("Z",)], 38),
         ([("M", 960, 0), ("L", 756, 0), ("C", 690, 110, 802, 206, 752, 318), ("C", 716, 398, 668, 452, 706, 540), ("L", 960, 540), ("Z",)], 100)]


def _kreis(x, y, r):
    k = r * 0.5523
    return [("M", x + r, y), ("C", x + r, y + k, x + k, y + r, x, y + r), ("C", x - k, y + r, x - r, y + k, x - r, y), ("C", x - r, y - k, x - k, y - r, x, y - r), ("C", x + k, y - r, x + r, y - k, x + r, y), ("Z",)]


TROPFEN = [(_kreis(588, 142, 19), 100), (_kreis(562, 190, 8), 38)]
WELLE = [("M", 0, 418), ("C", 150, 352, 270, 470, 440, 420), ("C", 620, 366, 730, 452, 960, 384), ("L", 960, 540), ("L", 0, 540), ("Z",)]
WELLE2 = [("M", 0, 466), ("C", 180, 416, 330, 512, 520, 462), ("C", 690, 418, 800, 500, 960, 452), ("L", 960, 540), ("L", 0, 540), ("Z",)]


def _fuss(ab, farbe="tx2"):
    return (_ph(ab, "Fusszeile", "ftr", 11, (56, 503, 560, 14), "Fusszeile", _stil(9, farbe))
            + _ph(ab + 1, "Datum", "dt", 10, (640, 503, 180, 14), "Datum", _stil(9, farbe, algn="r"))
            + _ph(ab + 2, "Foliennummer", "sldNum", 12, (864, 503, 40, 14), "", _stil(9, farbe, algn="r")))


def _baum(formen):
    return ('<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>{formen}</p:spTree>')


def _bg(farbe):
    return f'<p:bg><p:bgPr><a:solidFill><a:schemeClr val="{farbe}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'


def _layout_setzen(layout, name, art, formen, hintergrund=""):
    el = layout._element
    if art:
        el.set("type", art)
    elif "type" in el.attrib:
        del el.attrib["type"]
    neu = parse_xml(f'<p:cSld {NS} name="{name}">{hintergrund}{_baum(formen)}</p:cSld>')
    el.replace(el.find(qn("p:cSld")), neu)


def eigenes_design(akzent, schrift):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(960 * PT), Emu(540 * PT)
    master = prs.slide_master
    akzent = akzent.lstrip("#").upper()
    farben = [*reihenfarben(akzent), *REIHEN][:6]
    teil = next(r.target_part for r in master.part.rels.values() if r.reltype.endswith("/theme"))
    x = teil.blob.decode("utf-8")
    schema = {"dk1": "161B26", "lt1": "FFFFFF", "dk2": "5A6577", "lt2": "EEF2F6", **{f"accent{i + 1}": f for i, f in enumerate(farben)}, "hlink": akzent, "folHlink": mischen(akzent, "000000", 0.3)}
    x = re.sub(r"<a:clrScheme.*?</a:clrScheme>", '<a:clrScheme name="Arbeits-Assistent">' + "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in schema.items()) + "</a:clrScheme>", x, flags=re.DOTALL)
    x = re.sub(r"(<a:(?:major|minor)Font>\s*<a:latin typeface=\")[^\"]*(\")", lambda m: m.group(1) + schrift + m.group(2), x)
    teil._blob = x.encode("utf-8")
    # Master: Titel, Text, Fusszeile und die Textformate für alle Ebenen
    el = master._element
    el.replace(el.find(qn("p:cSld")), parse_xml(
        f'<p:cSld {NS}>{_bg("bg1")}' + _baum(
            _ph(2, "Titel", "title", None, (56, 34, 848, 40), "Titel", koerper='anchor="t"')
            + _ph(3, "Text", "body", 1, (56, 134, 848, 350), "Text", ebenen=True) + _fuss(4)) + "</p:cSld>"))
    punkt = lambda e, g: (f'<a:lvl{e}pPr marL="{e * 228600}" indent="-228600" algn="l"><a:lnSpc><a:spcPct val="105000"/></a:lnSpc><a:spcBef><a:spcPts val="{800 if e == 1 else 400}"/></a:spcBef>'  # noqa: E731
                          f'<a:buClr><a:schemeClr val="accent1"/></a:buClr><a:buFont typeface="Arial"/><a:buChar char="•"/><a:defRPr sz="{g}" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
                          f'<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl{e}pPr>')
    stile = parse_xml(f'<p:txStyles {NS}><p:titleStyle><a:lvl1pPr algn="l"><a:lnSpc><a:spcPct val="95000"/></a:lnSpc><a:spcBef><a:spcPts val="0"/></a:spcBef><a:buNone/><a:defRPr sz="2800" b="1" kern="1200">'
                      f'<a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mj-lt"/><a:ea typeface="+mj-ea"/><a:cs typeface="+mj-cs"/></a:defRPr></a:lvl1pPr></p:titleStyle>'
                      f'<p:bodyStyle>{"".join(punkt(e, g) for e, g in ((1, 1800), (2, 1600), (3, 1400), (4, 1400), (5, 1400)))}</p:bodyStyle><p:otherStyle><a:lvl1pPr algn="l"><a:defRPr sz="1200" kern="1200">'
                      f'<a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr></p:otherStyle></p:txStyles>')
    el.replace(el.find(qn("p:txStyles")), stile)
    fluss = "".join(_form(20 + i, f"Fluss {i + 1}", p, "accent1", deck) for i, (p, deck) in enumerate([*FLUSS, *TROPFEN]))
    unter = _ph(3, "Aussage", "body", 13, (56, 76, 848, 26), "Aussage in einem Satz", _stil(16, "tx2"))
    layouts = list(prs.slide_layouts)
    _layout_setzen(layouts[0], "Titelfolie", "title", fluss + _ph(2, "Titel", "ctrTitle", None, (56, 150, 470, 150), "Titel der Präsentation", _stil(40, "tx1", True, abstand=95), 'anchor="b"')
                   + _ph(3, "Untertitel", "subTitle", 1, (56, 316, 470, 60), "Untertitel", _stil(18, "tx2")) + _ph(4, "Datum und Name", "body", 13, (56, 474, 470, 20), "Datum, Name", _stil(12, "tx2")))
    _layout_setzen(layouts[1], "Titel und Inhalt", "obj", _ph(2, "Titel", "title", None, (56, 34, 848, 40), "Titel", koerper='anchor="t"') + unter
                   + _ph(4, "Inhalt", "", 1, (56, 128, 848, 358), "Inhalt", ebenen=True) + _fuss(5))
    _layout_setzen(layouts[2], "Zwischentitel", "secHead", _form(20, "Welle hinten", WELLE, "bg1", 14) + _form(21, "Welle vorne", WELLE2, "bg1", 20)
                   + _ph(2, "Titel", "title", None, (56, 150, 760, 130), "Zwischentitel", _stil(40, "bg1", True, abstand=95), 'anchor="b"')
                   + _ph(3, "Text", "body", 1, (56, 296, 760, 60), "Text", _stil(18, "bg1")), _bg("accent1"))
    _layout_setzen(layouts[5], "Nur Titel", "titleOnly", _ph(2, "Titel", "title", None, (56, 34, 848, 40), "Titel", koerper='anchor="t"') + unter + _fuss(5))
    _layout_setzen(layouts[6], "Leer", "blank", _fuss(5))
    _layout_setzen(layouts[3], "Abschluss", None, fluss + _ph(2, "Titel", "title", None, (56, 190, 470, 110), "Herzlichen Dank!", _stil(44, "tx1", True, abstand=95), 'anchor="b"')
                   + _ph(3, "Text", "body", 1, (56, 316, 470, 60), "Kontakt", _stil(18, "tx2")))
    for l in layouts[7:] + [layouts[4]]:
        prs.slide_layouts.remove(l)
    return prs


__all__ = ["Vorlage", "Pt", "oeffnen", "folien_entfernen", "eigenes_design", "reihenfarben", "STANDARD_AKZENT", "STANDARD_SCHRIFT"]
