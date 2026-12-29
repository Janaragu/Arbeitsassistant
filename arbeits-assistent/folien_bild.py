"""
folien_bild.py – PowerPoint-Folien ohne PowerPoint zeichnen (Vorschau und PDF) und prüfen, ob etwas überläuft

Liest die fertige .pptx und zeichnet Folie für Folie: Hintergrund, Formen aus Master und Layout, Texte mit den
Formaten der Vorlage, Tabellen, Diagramme, Bilder und SmartArt. Die Masse kommen aus der Datei, die Texte werden mit der
echten Schrift umbrochen. Dabei wird gemerkt, welcher Text höher ist als sein Feld oder über den Rand der Folie ragt.
Nicht gezeichnet werden Schatten, 3D und Animationen.
"""

import colorsys
import copy
import io
import math
import re

from pptx import Presentation
from pptx.oxml.ns import qn

import schrift as s
from excel_lesen import zahl_text
from zeichnung import Blatt, auf, mischen, rgb, tonen

PT = 12700
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
VORGABE = {"sz": 18.0, "b": False, "i": False, "u": False, "color": None, "latin": "+mn-lt", "cap": "", "baseline": 0, "spc": 0,
           "algn": "l", "marL": 0.0, "indent": 0.0, "lnSpc": ("pct", 1.0), "spcBef": ("pts", 0.0), "spcAft": ("pts", 0.0), "bu": None, "buFont": None,
           "buClr": None, "buSz": 1.0}
STANDARDFARBEN = {"dk1": "000000", "lt1": "FFFFFF", "dk2": "44546A", "lt2": "E7E6E6", "accent1": "4472C4", "accent2": "ED7D31", "accent3": "A5A5A5",
                  "accent4": "FFC000", "accent5": "5B9BD5", "accent6": "70AD47", "hlink": "0563C1", "folHlink": "954F72"}
PRST = {"black": "000000", "white": "FFFFFF", "red": "FF0000", "green": "008000", "blue": "0000FF", "yellow": "FFFF00", "gray": "808080", "grey": "808080"}


def _hls(farbe, fn):
    h, l, sat = colorsys.rgb_to_hls(*rgb(farbe))
    h, l, sat = fn(h, l, sat)
    return "".join(f"{round(255 * max(0, min(1, x))):02X}" for x in colorsys.hls_to_rgb(h, max(0, min(1, l)), max(0, min(1, sat))))


class Thema:
    """Farben und Schriften eines Folienmasters."""

    def __init__(self, master):
        from lxml import etree
        self.farben, self.major, self.minor = dict(STANDARDFARBEN), "Calibri", "Calibri"
        try:
            teil = next(r.target_part for r in master.part.rels.values() if r.reltype.endswith("/theme"))
            x = teil._element if hasattr(teil, "_element") else etree.fromstring(teil.blob)
            for el in x.iter(f"{A}clrScheme"):
                for f in el:
                    k = f[0]
                    self.farben[f.tag.replace(A, "")] = (k.get("val") if k.tag.endswith("srgbClr") else k.get("lastClr") or "000000").upper()
            for art, ziel in (("majorFont", "major"), ("minorFont", "minor")):
                el = next(x.iter(f"{A}{art}"), None)
                if el is not None and el.find(f"{A}latin") is not None:
                    setattr(self, ziel, el.find(f"{A}latin").get("typeface") or "Calibri")
        except StopIteration:
            pass
        m = master._element.find(qn("p:clrMap"))
        self.karte = dict(m.attrib) if m is not None else {}

    def name(self, schluessel):
        k = self.karte.get(schluessel, {"tx1": "dk1", "bg1": "lt1", "tx2": "dk2", "bg2": "lt2"}.get(schluessel, schluessel))
        return self.farben.get(k, "000000")

    def farbe(self, el, eigene=None):
        """(Farbe, Deckkraft) aus einem Element mit srgbClr/schemeClr …"""
        if el is None:
            return None, 1
        k = next((x for x in el if x.tag.endswith("Clr")), None)
        if k is None:
            return None, 1
        art = k.tag.replace(A, "")
        wert = k.get("val") or ""
        f = {"srgbClr": lambda: wert.upper(), "sysClr": lambda: k.get("lastClr") or "000000", "prstClr": lambda: PRST.get(wert, "808080"),
             "schemeClr": lambda: eigene if wert == "phClr" and eigene else self.name(wert)}.get(art, lambda: "808080")()
        deck = 1.0
        for m in k:
            t, v = m.tag.replace(A, ""), int(m.get("val") or 0) / 100000
            if t == "alpha":
                deck = v
            elif t == "lumMod":
                f = _hls(f, lambda h, l, q, v=v: (h, l * v, q))
            elif t == "lumOff":
                f = _hls(f, lambda h, l, q, v=v: (h, l + v, q))
            elif t == "satMod":
                f = _hls(f, lambda h, l, q, v=v: (h, l, q * v))
            elif t == "tint":
                f = tonen(f, v)
            elif t == "shade":
                f = tonen(f, v, dunkler=True)
        return f, deck

    def schriftname(self, typeface):
        t = typeface or "+mn-lt"
        return self.major if t.startswith("+mj") else self.minor if t.startswith("+mn") else t


# -----------------------------------------------------------------------------
#  Textformate mit Vererbung: Folie -> Layout -> Master
# -----------------------------------------------------------------------------
def _abstand(el):
    if el is None or not len(el):
        return None
    k = el[0]
    v = k.get("val") or "0"
    return ("pct", float(v.rstrip("%")) / (100 if v.endswith("%") else 100000)) if k.tag.endswith("spcPct") else ("pts", float(v) / 100)


def _ppr(stil, el, thema, eigene=None):
    """Absatzformat (a:pPr, a:lvlNpPr) in das Wörterbuch einarbeiten."""
    if el is None:
        return
    if el.get("algn"):
        stil["algn"] = el.get("algn")
    for k in ("marL", "indent"):
        if el.get(k) is not None:
            stil[k] = int(el.get(k)) / PT
    for k in ("lnSpc", "spcBef", "spcAft"):
        w = _abstand(el.find(f"{A}{k}"))
        if w:
            stil[k] = w
    for k in el:
        t = k.tag.replace(A, "")
        if t == "buNone":
            stil["bu"] = None
        elif t == "buChar":
            stil["bu"] = ("char", k.get("char"))
        elif t == "buAutoNum":
            stil["bu"] = ("num", k.get("type") or "arabicPeriod")
        elif t == "buFont":
            stil["buFont"] = k.get("typeface")
        elif t == "buClr":
            stil["buClr"] = thema.farbe(k, eigene)[0]
        elif t == "buSzPct":
            stil["buSz"] = int(k.get("val").rstrip("%")) / (100 if k.get("val").endswith("%") else 100000)
    _rpr(stil, el.find(f"{A}defRPr"), thema, eigene)


def _rpr(stil, el, thema, eigene=None):
    if el is None:
        return
    if el.get("sz"):
        stil["sz"] = int(el.get("sz")) / 100
    for k in ("b", "i"):
        if el.get(k) is not None:
            stil[k] = el.get(k) in ("1", "true")
    if el.get("u"):
        stil["u"] = el.get("u") != "none"
    if el.get("cap"):
        stil["cap"] = el.get("cap")
    if el.get("spc"):
        stil["spc"] = int(el.get("spc")) / 100
    if el.get("baseline"):
        stil["baseline"] = int(el.get("baseline").rstrip("%")) / 100000
    if el.find(f"{A}noFill") is not None:
        stil["color"] = ""
    f = el.find(f"{A}solidFill")
    if f is not None:
        stil["color"] = thema.farbe(f, eigene)[0]
    g = el.find(f"{A}gradFill")
    if g is not None and g.find(f"{A}gsLst") is not None:
        stil["color"] = thema.farbe(g.find(f"{A}gsLst")[0], eigene)[0]
    l = el.find(f"{A}latin")
    if l is not None and l.get("typeface"):
        stil["latin"] = l.get("typeface")


def ph_von(el):
    return next(el.iter(qn("p:ph")), None) if el.tag == qn("p:sp") or el.tag.endswith("}pic") or el.tag.endswith("}graphicFrame") else None


def _platzhalter(formen, ph, nur_art=False):
    """Passender Platzhalter in Layout (nach Nummer, sonst Art) oder Master (nach Art)."""
    art, idx = ph.get("type") or "obj", ph.get("idx")
    kandidaten = [(f, ph_von(f)) for f in formen if ph_von(f) is not None]
    if not nur_art and idx is not None:
        for f, p in kandidaten:
            if p.get("idx") == idx:
                return f
    gleich = {"ctrTitle": ("ctrTitle", "title"), "title": ("title", "ctrTitle"), "subTitle": ("subTitle", "body"), "obj": ("obj", "body")}.get(art, (art,))
    gleich = gleich if art in ("title", "ctrTitle", "subTitle", "dt", "ftr", "sldNum") or not nur_art else ("body",)
    for g in gleich:
        for f, p in kandidaten:
            if (p.get("type") or "obj") == g:
                return f
    return None


class Folie:
    """Eine Folie mit ihrem Layout und Master: löst geerbte Masse, Textformate und Farben auf."""

    def __init__(self, folie, thema=None):
        self.folie = folie
        self.layout = folie.slide_layout if hasattr(folie, "slide_layout") else folie
        self.master = self.layout.slide_master
        self.thema = thema or Thema(self.master)
        self._layoutformen = list(self.layout.shapes._spTree)
        self._masterformen = list(self.master.shapes._spTree)

    def kette(self, el):
        """Vererbung einer Form: [Master, Layout, Form selbst] – nur was es gibt."""
        ph = ph_von(el)
        if ph is None:
            return [el]
        lay = _platzhalter(self._layoutformen, ph) if el not in self._layoutformen else el
        mas = _platzhalter(self._masterformen, ph_von(lay) if lay is not None else ph, nur_art=True)
        return [x for x in (mas, lay, el) if x is not None]

    def grundstil(self, el, ebene=0, eigene=None):
        """Textformat eines Absatzes dieser Ebene, ohne die Angaben im Absatz selbst."""
        stil = dict(VORGABE)
        ph = ph_von(el)
        art = (ph.get("type") or "obj") if ph is not None else None
        eb = f"{A}lvl{ebene + 1}pPr"
        vorgabe = self.folie.part.package.presentation_part._element.find(qn("p:defaultTextStyle")) if ph is None else None
        if vorgabe is not None:
            _ppr(stil, vorgabe.find(eb), self.thema, eigene)
        arten = self.master._element.find(qn("p:txStyles"))
        if arten is not None and ph is not None:
            name = "p:titleStyle" if art in ("title", "ctrTitle") else "p:otherStyle" if art in ("dt", "ftr", "sldNum") else "p:bodyStyle"
            block = arten.find(qn(name))
            if block is not None:
                _ppr(stil, block.find(eb), self.thema, eigene)
        for x in self.kette(el):
            tx = next((k for k in x if k.tag.endswith("}txBody")), None)
            liste = tx.find(f"{A}lstStyle") if tx is not None else None
            if liste is not None:
                _ppr(stil, liste.find(eb), self.thema, eigene)
        return stil

    def koerper(self, el):
        """Innenabstände, Ausrichtung und Anpassung des Textfelds (geerbt)."""
        k = {"l": 7.2, "t": 3.6, "r": 7.2, "b": 3.6, "anchor": "t", "wrap": "square", "skala": 1.0, "abzug": 0.0, "vert": "horz"}
        for x in self.kette(el):
            bp = next((b for t in x if t.tag.endswith("}txBody") for b in [t.find(f"{A}bodyPr")] if b is not None), None)
            if bp is None:
                continue
            for a, z in (("lIns", "l"), ("tIns", "t"), ("rIns", "r"), ("bIns", "b")):
                if bp.get(a) is not None:
                    k[z] = int(bp.get(a)) / PT
            for a in ("anchor", "wrap", "vert"):
                if bp.get(a):
                    k[a] = bp.get(a)
            n = bp.find(f"{A}normAutofit")
            if n is not None:
                k["skala"] = int((n.get("fontScale") or "100000").rstrip("%")) / 100000
                k["abzug"] = int((n.get("lnSpcReduction") or "0").rstrip("%")) / 100000
        return k

    def lage(self, el):
        """(x, y, b, h, Drehung, spiegel_x, spiegel_y) in Punkt, geerbt vom Layout."""
        for x in reversed(self.kette(el)):
            sp = next((k for k in x if k.tag.endswith("}spPr") or k.tag.endswith("}grpSpPr")), None)
            xf = sp.find(f"{A}xfrm") if sp is not None else None
            if xf is None:
                xf = next((k for k in x if k.tag == qn("p:xfrm")), None)
            if xf is not None and xf.find(f"{A}off") is not None:
                o, e = xf.find(f"{A}off"), xf.find(f"{A}ext")
                return (int(o.get("x")) / PT, int(o.get("y")) / PT, int(e.get("cx")) / PT, int(e.get("cy")) / PT,
                        int(xf.get("rot") or 0) / 60000, xf.get("flipH") in ("1", "true"), xf.get("flipV") in ("1", "true"))
        return None


# -----------------------------------------------------------------------------
#  Text umbrechen
# -----------------------------------------------------------------------------
def _nummer(art, n):
    if art.startswith("alpha"):
        z = chr(96 + (n - 1) % 26 + 1)
        z = z.upper() if "Uc" in art else z
    elif art.startswith("roman"):
        z, r = "", n
        for w, t in ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
            while r >= w:
                z, r = z + t, r - w
        z = z.upper() if "Uc" in art else z
    else:
        z = str(n)
    return z + (")" if "Paren" in art else "" if "Plain" in art else ".")


def absaetze(tx, ebene_stil, thema, skala=1.0, abzug=0.0, folie_nr=None):
    """a:p-Elemente -> [(Stil, [(Text, Laufstil)], Aufzählungszeichen)]"""
    aus, zaehler = [], {}
    for p in tx.findall(f"{A}p"):
        ppr = p.find(f"{A}pPr")
        eb = int(ppr.get("lvl") or 0) if ppr is not None else 0
        stil = dict(ebene_stil(eb))
        _ppr(stil, ppr, thema)
        laeufe = []
        for r in p:
            t = r.tag.replace(A, "")
            if t in ("r", "fld", "br"):
                ls = dict(stil)
                _rpr(ls, r.find(f"{A}rPr"), thema)
                ls["sz"] = max(1, round(ls["sz"] * skala, 2))
                text = "\n" if t == "br" else (r.find(f"{A}t").text or "") if r.find(f"{A}t") is not None else ""
                if t == "fld" and "slidenum" in (r.get("type") or "") and folie_nr is not None:
                    text = str(folie_nr)
                if ls["cap"] == "all":
                    text = text.upper()
                if text:
                    laeufe.append((text.replace("\t", "    ").replace("\v", "\n"), ls))
        if not laeufe:
            ende = dict(stil)
            _rpr(ende, p.find(f"{A}endParaRPr"), thema)
            stil["sz"] = ende["sz"]
        stil["sz"] = max(1, round(stil["sz"] * skala, 2))
        if abzug and stil["lnSpc"][0] == "pct":
            stil["lnSpc"] = ("pct", stil["lnSpc"][1] - abzug)
        zeichen = None
        if stil["bu"] and any(t.strip() for t, _ in laeufe):
            if stil["bu"][0] == "num":
                zaehler[eb] = zaehler.get(eb, 0) + 1
                zeichen = _nummer(stil["bu"][1], zaehler[eb])
            else:
                zeichen = stil["bu"][1]
        else:
            zaehler.pop(eb, None)
        aus.append((stil, laeufe, zeichen))
    return aus


def zeilen_setzen(teile, thema, breite, umbruch=True):
    """Absätze in Zeilen setzen. Rückgabe: Liste von Zeilen {stuecke: [(x, Text, Schrift, Grösse, Laufstil)], h, auf, ab, ...}"""
    zeilen = []
    for nr, (stil, laeufe, zeichen) in enumerate(teile):
        platz = breite - stil["marL"]
        stuecke = []                                              # (Text, Schrift, Grösse, Stil) – einzelne Wörter
        for text, ls in laeufe:
            sch = s.schrift(thema.schriftname(ls["latin"]), ls["b"], ls["i"])
            g = ls["sz"] * (0.66 if ls["baseline"] else 1)
            for w in re.findall(r"\n|[^\S\n]+|[^\s\-–/]*[\-–/]+|[^\s\-–/]+", text):
                stuecke.append((w, sch, g, ls))
        aktuell, x, erste, fertig = [], 0 if zeichen else stil["indent"], True, []      # Einzug der ersten Zeile

        def zu(letzte=False):
            nonlocal aktuell, x, erste
            while aktuell and not aktuell[-1][1].strip():
                aktuell.pop()
            fertig.append((aktuell, erste, letzte))
            aktuell, x, erste = [], 0, False
        i = 0
        while i < len(stuecke):
            w, sch, g, ls = stuecke[i]
            if w == "\n":
                zu()
                i += 1
                continue
            j, wort_b = i, 0                                       # Wort über Formatwechsel hinweg zusammenhalten
            if not w.isspace():
                while j < len(stuecke) and not stuecke[j][0].isspace():
                    wort_b += stuecke[j][1].breite(stuecke[j][0], stuecke[j][2])
                    if re.search(r"[\-–/]$", stuecke[j][0]):
                        j += 1
                        break
                    j += 1
            else:
                j, wort_b = i + 1, sch.breite(w, g)
            if w.isspace() and not aktuell:
                i = j
                continue
            if umbruch and not w.isspace() and x + wort_b > platz + 0.5 and aktuell:
                zu()
            for k in range(i, j):
                w2, sch2, g2, ls2 = stuecke[k]
                b2 = sch2.breite(w2, g2)
                while umbruch and not aktuell and b2 > platz - x + 0.5 and len(w2) > 1:      # Wort länger als die Zeile
                    n = max(1, next((m for m in range(len(w2), 0, -1) if sch2.breite(w2[:m], g2) <= platz), 1))
                    if n >= len(w2):
                        break
                    aktuell.append((x, w2[:n], sch2, g2, ls2))
                    zu()
                    w2 = w2[n:]
                    b2 = sch2.breite(w2, g2)
                aktuell.append((x, w2, sch2, g2, ls2))
                x += b2
            i = j
        zu(True)
        for k, (st, erste_z, letzte) in enumerate(fertig):
            if st:
                auf_ = max(q[2].auf * q[3] for q in st)
                ab_ = max(q[2].ab * q[3] for q in st)
                g = max(q[3] for q in st)
            else:
                sch = s.schrift(thema.schriftname(stil["latin"]), stil["b"], stil["i"])
                g = stil["sz"]
                auf_, ab_ = sch.auf * g, sch.ab * g
            art, wert = stil["lnSpc"]
            h = (auf_ + ab_) * wert if art == "pct" else wert
            vor = 0
            if k == 0:
                a, w = stil["spcBef"]
                vor = w if a == "pts" else w * g * 1.2
            nach = 0
            if k == len(fertig) - 1:
                a, w = stil["spcAft"]
                nach = w if a == "pts" else w * g * 1.2
            zeilen.append({"stuecke": st, "h": h, "auf": auf_, "ab": ab_, "vor": vor if nr else 0, "nach": nach, "stil": stil,
                           "zeichen": zeichen if k == 0 else None, "breite": (st[-1][0] + st[-1][2].breite(st[-1][1], st[-1][3])) if st else 0})
    return zeilen


def text_hoehe(zeilen):
    return sum(z["vor"] + z["h"] + z["nach"] for z in zeilen)


# -----------------------------------------------------------------------------
#  Zeichnen
# -----------------------------------------------------------------------------
class Zeichner:
    def __init__(self, prs, titel="", autor=""):
        self.prs = prs
        self.b, self.h = prs.slide_width / PT, prs.slide_height / PT
        self.blatt = Blatt(self.b, self.h, titel=titel, autor=autor)
        self.meldungen = []                                       # (Foliennummer, Art, Text)
        self.tabellen = []                                        # (Foliennummer, Oberkante, Unterkante)
        self._themen = {}

    def pdf(self):
        folien = list(self.prs.slides)
        for i, folie in enumerate(folien, 1):
            self._folie(folie, i)
            if i < len(folien):
                self.blatt.naechste()
        return self.blatt.fertig()

    # ---- eine Folie ----------------------------------------------------------
    def _folie(self, folie, nr):
        master = folie.slide_layout.slide_master
        if id(master.part) not in self._themen:
            self._themen[id(master.part)] = Thema(master)
        self.f = Folie(folie, self._themen[id(master.part)])
        self.t, self.nr = self.f.thema, nr
        titel = next((x.text_frame.text for x in folie.placeholders if x.placeholder_format.type in (1, 3) and x.has_text_frame), "")
        self.blatt.lesezeichen(" ".join(titel.split()) or f"Folie {nr}")
        self._hintergrund(folie)
        zeigt = lambda x: x._element.get("showMasterSp") not in ("0", "false")  # noqa: E731
        if zeigt(folie):
            if zeigt(folie.slide_layout):
                self._baum(master.shapes._spTree, master.part, ohne_platzhalter=True)
            self._baum(folie.slide_layout.shapes._spTree, folie.slide_layout.part, ohne_platzhalter=True)
        self._baum(folie.shapes._spTree, folie.part)

    def _hintergrund(self, folie):
        self.blatt.rechteck(0, 0, self.b, self.h, self.t.name("bg1"))
        for x in (folie, folie.slide_layout, folie.slide_layout.slide_master):
            bg = x._element.find(qn("p:cSld")).find(qn("p:bg"))
            if bg is None:
                continue
            pr = bg.find(qn("p:bgPr"))
            if pr is not None:
                self._fuellen(pr, (0, 0, self.b, self.h), x.part, None)
            elif bg.find(qn("p:bgRef")) is not None:
                f, _ = self.t.farbe(bg.find(qn("p:bgRef")))
                if f:
                    self.blatt.rechteck(0, 0, self.b, self.h, f)
            return

    def _baum(self, baum, part, ohne_platzhalter=False):
        for el in baum:
            t = el.tag.rsplit("}", 1)[-1]
            if t not in ("sp", "pic", "graphicFrame", "grpSp", "cxnSp", "AlternateContent"):
                continue
            if t == "AlternateContent":
                wahl = next((k for k in el if k.tag.endswith("}Fallback")), None)
                if wahl is not None:
                    self._baum(wahl, part, ohne_platzhalter)
                continue
            nv = next(el.iter(qn("p:cNvPr")), None)
            if nv is not None and nv.get("hidden") in ("1", "true"):
                continue
            if ohne_platzhalter and ph_von(el) is not None:
                continue
            try:
                self._form(el, t, part)
            except Exception as f:  # noqa: BLE001 – eine einzelne Form soll die Vorschau nicht verhindern
                self.meldungen.append((self.nr, "form", f"{nv.get('name') if nv is not None else t}: {type(f).__name__}"))

    def _form(self, el, t, part):
        if t == "grpSp":
            return self._gruppe(el, part)
        lage = self.f.lage(el)
        if lage is None:
            return None
        x, y, b, h, dreh, sx, sy = lage
        gedreht = bool(dreh or sx or sy)
        if gedreht:
            self.blatt.drehen(dreh, x + b / 2, y + h / 2, sx, sy)
        if t == "pic":
            self._bild(el, (x, y, b, h), part)
        elif t == "graphicFrame":
            self._rahmen(el, (x, y, b, h), part)
        else:
            sp = el.find(qn("p:spPr"))
            self._umriss(el, sp, (x, y, b, h), part)
        if gedreht:
            self.blatt.zurueck()
        tx = el.find(qn("p:txBody"))
        if tx is not None:
            if dreh:
                self.blatt.drehen(dreh, x + b / 2, y + h / 2)
            eigene = None
            st = el.find(qn("p:style"))
            if st is not None and st.find(f"{A}fontRef") is not None:
                eigene = self.t.farbe(st.find(f"{A}fontRef"))[0]
            self._text(tx, (x, y, b, h), self.f.koerper(el), lambda e: self._mit_farbe(self.f.grundstil(el, e), eigene), el)
            if dreh:
                self.blatt.zurueck()
        return None

    @staticmethod
    def _mit_farbe(stil, farbe):
        return dict(stil, color=farbe) if farbe and stil["color"] is None else stil

    def _gruppe(self, el, part):
        g = el.find(qn("p:grpSpPr"))
        xf = g.find(f"{A}xfrm") if g is not None else None
        kinder = [k for k in el if k.tag.rsplit("}", 1)[-1] in ("sp", "pic", "graphicFrame", "grpSp", "cxnSp")]
        if xf is None or xf.find(f"{A}chOff") is None:
            self._baum(kinder, part)
            return
        o, e, co, ce = (xf.find(f"{A}{n}") for n in ("off", "ext", "chOff", "chExt"))
        fx = int(e.get("cx")) / max(1, int(ce.get("cx")))
        fy = int(e.get("cy")) / max(1, int(ce.get("cy")))
        for k in kinder:
            k = copy.deepcopy(k)
            for kx in [z for z in k.iter(f"{A}xfrm", qn("p:xfrm")) if z.getparent().getparent() is k or z.getparent() is k]:
                off, ext = kx.find(f"{A}off"), kx.find(f"{A}ext")
                if off is None:
                    continue
                off.set("x", str(round(int(o.get("x")) + (int(off.get("x")) - int(co.get("x"))) * fx)))
                off.set("y", str(round(int(o.get("y")) + (int(off.get("y")) - int(co.get("y"))) * fy)))
                ext.set("cx", str(round(int(ext.get("cx")) * fx)))
                ext.set("cy", str(round(int(ext.get("cy")) * fy)))
            self._baum([k], part)

    # ---- Füllung und Umriss --------------------------------------------------
    def _fuellung(self, sp, stil=None):
        """('farbe', Farbe, Deckkraft) | ('verlauf', …) | ('bild', …) | None"""
        if sp is not None:
            for k in sp:
                t = k.tag.replace(A, "")
                if t == "noFill":
                    return None
                if t == "solidFill":
                    f, d = self.t.farbe(k, stil)
                    return ("farbe", f, d) if f else None
                if t == "gradFill":
                    gs = [(int(g.get("pos").rstrip("%")) / 100000, *self.t.farbe(g, stil)) for g in k.iter(f"{A}gs")]
                    gs.sort()
                    lin = k.find(f"{A}lin")
                    return ("verlauf", [(p, f) for p, f, _ in gs], int(lin.get("ang") or 0) / 60000 if lin is not None else 90, min(d for *_, d in gs)) if gs else None
                if t == "blipFill":
                    return ("bild", k)
                if t == "pattFill":
                    f, d = self.t.farbe(k.find(f"{A}bgClr"), stil)
                    return ("farbe", f or "FFFFFF", d)
        return None

    def _fuellen(self, sp, r, part, befehle, stil=None, radius=0):
        f = self._fuellung(sp, stil)
        if f is None:
            return
        x, y, b, h = r
        if f[0] == "farbe":
            if befehle:
                self.blatt.pfad(befehle, f[1], deckkraft=f[2])
            else:
                self.blatt.rechteck(x, y, b, h, f[1], radius=radius, deckkraft=f[2])
        elif f[0] == "verlauf":
            self.blatt.verlauf(x, y, b, h, f[1], f[2], befehle)
        elif f[0] == "bild":
            self._blip(f[1], r, part)

    def _umriss(self, el, sp, r, part):
        x, y, b, h = r
        st = el.find(qn("p:style"))
        stil_f = stil_l = None
        kette = self.f.kette(el)
        quelle = sp
        for k in reversed(kette):                                 # Füllung kann vom Layout geerbt sein
            q = k.find(qn("p:spPr"))
            if q is not None and any(z.tag.replace(A, "") in ("noFill", "solidFill", "gradFill", "blipFill", "pattFill") for z in q):
                quelle = q
                break
        geo = next((z for k in reversed(kette) for q in [k.find(qn("p:spPr"))] if q is not None for z in q if z.tag in (f"{A}prstGeom", f"{A}custGeom")), None)
        befehle, radius = self._geometrie(geo, r)
        if self._fuellung(quelle) is None and st is not None and st.find(f"{A}fillRef") is not None and int(st.find(f"{A}fillRef").get("idx") or 0) \
                and (sp is None or sp.find(f"{A}noFill") is None):
            stil_f = self.t.farbe(st.find(f"{A}fillRef"))[0]
        if befehle != "linie":
            if stil_f:
                self.blatt.pfad(befehle, stil_f) if befehle else self.blatt.rechteck(x, y, b, h, stil_f, radius=radius)
            else:
                self._fuellen(quelle, r, part, befehle, radius=radius)
        ln = sp.find(f"{A}ln") if sp is not None else None
        farbe, breite, strich = None, 0, None
        if st is not None and st.find(f"{A}lnRef") is not None and int(st.find(f"{A}lnRef").get("idx") or 0):
            stil_l = self.t.farbe(st.find(f"{A}lnRef"))[0]
            farbe, breite = stil_l, 0.75
        if ln is not None:
            if ln.find(f"{A}noFill") is not None:
                farbe = None
            else:
                f = self.t.farbe(ln.find(f"{A}solidFill"))[0]
                farbe = f or farbe
                breite = int(ln.get("w") or 9525) / PT
                d = ln.find(f"{A}prstDash")
                if d is not None and d.get("val") != "solid":
                    strich = {"dash": [4 * breite, 3 * breite], "sysDash": [3 * breite, breite], "dot": [breite, 3 * breite], "sysDot": [breite, breite],
                              "lgDash": [8 * breite, 3 * breite]}.get(d.get("val"), [4 * breite, 3 * breite])
        if farbe and breite:
            if befehle == "linie":
                self.blatt.linie(x, y, x + b, y + h, farbe, breite, strich)
            elif befehle:
                self.blatt.pfad(befehle, None, farbe, breite, strich=strich)
            else:
                self.blatt.rechteck(x, y, b, h, None, farbe, breite, radius=radius, strich=strich)

    @staticmethod
    def _geometrie(geo, r):
        """(Pfadbefehle | 'linie' | None für Rechteck, Eckenradius)"""
        x, y, b, h = r
        if geo is None:
            return None, 0
        if geo.tag == f"{A}custGeom":
            aus = []
            for pfad in geo.iter(f"{A}path"):
                w, hh = int(pfad.get("w") or 0), int(pfad.get("h") or 0)
                fx, fy = (b / w if w else 1 / PT), (h / hh if hh else 1 / PT)
                p = lambda q: (x + float(q.get("x")) * fx, y + float(q.get("y")) * fy)  # noqa: E731,B023
                wo = (x, y)
                for k in pfad:
                    t = k.tag.replace(A, "")
                    pts = [p(q) for q in k.iter(f"{A}pt")]
                    if t == "moveTo":
                        aus.append(("M", *pts[0]))
                    elif t == "lnTo":
                        aus.append(("L", *pts[0]))
                    elif t == "cubicBezTo":
                        aus.append(("C", *pts[0], *pts[1], *pts[2]))
                    elif t == "quadBezTo":
                        aus.append(("Q", *pts[0], *pts[1]))
                    elif t == "close":
                        aus.append(("Z",))
                        continue
                    elif t == "arcTo":
                        rx, ry = float(k.get("wR")) * fx, float(k.get("hR")) * fy
                        a, da = math.radians(int(k.get("stAng")) / 60000), math.radians(int(k.get("swAng")) / 60000)
                        mx, my = wo[0] - rx * math.cos(a), wo[1] - ry * math.sin(a)
                        n = max(1, math.ceil(abs(da) / (math.pi / 2)))
                        for i in range(n):
                            a1, a2 = a + da * i / n, a + da * (i + 1) / n
                            kf = 4 / 3 * math.tan((a2 - a1) / 4)
                            q1 = (mx + rx * (math.cos(a1) - kf * math.sin(a1)), my + ry * (math.sin(a1) + kf * math.cos(a1)))
                            q2 = (mx + rx * (math.cos(a2) + kf * math.sin(a2)), my + ry * (math.sin(a2) - kf * math.cos(a2)))
                            q3 = (mx + rx * math.cos(a2), my + ry * math.sin(a2))
                            aus.append(("C", *q1, *q2, *q3))
                    if aus and len(aus[-1]) > 2:
                        wo = aus[-1][-2:]
            return aus or None, 0
        art = geo.get("prst")
        adj = {g.get("name"): int(g.get("fmla").split()[-1]) / 100000 for g in geo.iter(f"{A}gd") if (g.get("fmla") or "").startswith("val")}
        if art in ("roundRect", "round2SameRect", "round1Rect"):
            return None, adj.get("adj", adj.get("adj1", 0.16667)) * min(b, h)
        if art == "ellipse":
            k = 0.5522847498
            rx, ry, mx, my = b / 2, h / 2, x + b / 2, y + h / 2
            return [("M", mx - rx, my), ("C", mx - rx, my - k * ry, mx - k * rx, my - ry, mx, my - ry), ("C", mx + k * rx, my - ry, mx + rx, my - k * ry, mx + rx, my),
                    ("C", mx + rx, my + k * ry, mx + k * rx, my + ry, mx, my + ry), ("C", mx - k * rx, my + ry, mx - rx, my + k * ry, mx - rx, my), ("Z",)], 0
        if art in ("line", "straightConnector1"):
            return "linie", 0
        ecken = {"triangle": [(adj.get("adj", 0.5), 0), (1, 1), (0, 1)], "rtTriangle": [(0, 0), (1, 1), (0, 1)], "diamond": [(0.5, 0), (1, 0.5), (0.5, 1), (0, 0.5)]}
        if art in ("homePlate", "chevron"):
            a = adj.get("adj", 0.5) * min(b, h) / b
            ecken["homePlate"] = [(0, 0), (1 - a, 0), (1, 0.5), (1 - a, 1), (0, 1)]
            ecken["chevron"] = [(0, 0), (1 - a, 0), (1, 0.5), (1 - a, 1), (0, 1), (a, 0.5)]
        if art == "rightArrow":
            a, c = adj.get("adj1", 0.5), adj.get("adj2", 0.5) * h / b
            ecken["rightArrow"] = [(0, (1 - a) / 2), (1 - c, (1 - a) / 2), (1 - c, 0), (1, 0.5), (1 - c, 1), (1 - c, (1 + a) / 2), (0, (1 + a) / 2)]
        if art in ecken:
            p = [(x + b * u, y + h * v) for u, v in ecken[art]]
            return [("M", *p[0]), *[("L", *q) for q in p[1:]], ("Z",)], 0
        return None, 0

    # ---- Bilder --------------------------------------------------------------
    def _blip(self, fuell, r, part):
        blip = next(fuell.iter(f"{A}blip"), None)
        if blip is None:
            return
        rid = blip.get(qn("r:embed"))
        daten = part.related_part(rid).blob if rid and rid in part.rels else None
        aus = fuell.find(f"{A}srcRect")
        schnitt = tuple(int((aus.get(k) or "0").rstrip("%")) / 100000 for k in ("l", "t", "r", "b")) if aus is not None else None
        if daten is None or not self.blatt.bild(*r, daten, schnitt):
            x, y, b, h = r
            self.blatt.rechteck(x, y, b, h, "F1F3F6", "C3CAD5", 0.75)
            g = max(5, min(11, h / 4))
            if h > 12 and b > 40:
                self.blatt.text(x + b / 2, y + h / 2 + g * 0.35, "Bild (in PowerPoint sichtbar)" if b > 170 else "Bild", s.schrift("Inter"), g, "6B7585", "mitte")
            self.meldungen.append((self.nr, "bild", "Ein Bild (z.B. EMF) kann die Vorschau nicht zeigen, in PowerPoint ist es da."))

    def _bild(self, el, r, part):
        self._blip(el.find(qn("p:blipFill")), r, part)
        sp = el.find(qn("p:spPr"))
        ln = sp.find(f"{A}ln") if sp is not None else None
        if ln is not None and ln.find(f"{A}solidFill") is not None:
            self.blatt.rechteck(*r, None, self.t.farbe(ln.find(f"{A}solidFill"))[0], int(ln.get("w") or 9525) / PT)

    # ---- Text ----------------------------------------------------------------
    def _text(self, tx, r, k, ebene_stil, el=None, pruefen=True):
        x, y, b, h = r
        teile = absaetze(tx, ebene_stil, self.t, k["skala"], k["abzug"], self.nr)
        if not any(t.strip() for _, l, _ in teile for t, _ in l):
            return
        ib, ih = b - k["l"] - k["r"], h - k["t"] - k["b"]
        zeilen = zeilen_setzen(teile, self.t, ib, k["wrap"] != "none")
        hoch = text_hoehe(zeilen)
        ty = y + k["t"] + {"ctr": (ih - hoch) / 2, "b": ih - hoch}.get(k["anchor"], 0)
        unten = ty + hoch
        name = " ".join("".join(t for t, _ in teile[0][1]).split())[:60]
        if pruefen and any(ls["color"] != "" and ls["sz"] > 2 for _, l, _ in teile for _, ls in l):
            voll = [z for z in zeilen if z["stuecke"]]
            belegt = hoch - zeilen[-1]["nach"] - sum(z["h"] for z in zeilen[zeilen.index(voll[-1]) + 1:])
            if belegt - 0.25 * voll[-1]["h"] > ih and el is not None and (len(voll) > 1 or belegt > 1.6 * ih):
                self.meldungen.append((self.nr, "ueberlauf", f"«{name}» braucht mehr Platz, als das Feld hat ({round(belegt)} statt {round(ih)} Punkt)."))
            if unten > self.h + 1 or ty < -1:
                self.meldungen.append((self.nr, "rand", f"«{name}» ragt über den Rand der Folie."))
        for z in zeilen:
            ty += z["vor"]
            self._zeile(z, x + k["l"], ty, ib)
            ty += z["h"] + z["nach"]

    def _zeile(self, z, x, y, breite, farbe=None):
        stil = z["stil"]
        frei = breite - stil["marL"] - z["breite"]
        dx = {"ctr": frei / 2, "r": frei}.get(stil["algn"], 0)
        grund = y + (z["h"] - z["auf"] - z["ab"]) / 2 + z["auf"] if stil["lnSpc"][0] == "pts" else y + z["auf"] - (z["auf"] + z["ab"] - z["h"])
        links = x + stil["marL"] + dx
        schwarz = self.t.name("tx1")
        if z["zeichen"] and z["stuecke"]:
            erstes = z["stuecke"][0]
            sch, g = s.schrift(self.t.schriftname(stil["latin"]), False), erstes[3] * stil["buSz"]
            zeichen = "•" if (stil["buFont"] or "").lower().startswith(("wingdings", "symbol")) else z["zeichen"]
            f = stil["buClr"] or erstes[4]["color"] or schwarz
            if f:
                self.blatt.text(links + stil["indent"], grund, zeichen, sch, g, farbe or f)
        for dxs, text, sch, g, ls in z["stuecke"]:
            if ls["color"] == "":
                continue
            f = farbe or ls["color"] or schwarz
            gy = grund - ls["baseline"] * ls["sz"]
            w = self.blatt.text(links + dxs, gy, text, sch, g, f)
            if ls["u"]:
                self.blatt.linie(links + dxs, gy + g * 0.12, links + dxs + w, gy + g * 0.12, f, max(0.4, g * 0.05))

    # ---- Tabellen, Diagramme, SmartArt ---------------------------------------
    def _rahmen(self, el, r, part):
        gd = next(el.iter(f"{A}graphicData"), None)
        if gd is None:
            return
        tbl = gd.find(f"{A}tbl")
        if tbl is not None:
            self._tabelle(tbl, r, part)
            return
        ch = next((k for k in gd if k.tag.endswith("}chart")), None)
        if ch is not None:
            from diagramm_bild import zeichnen
            zeichnen(self, part.related_part(ch.get(qn("r:id"))), r)
            return
        if "diagram" in (gd.get("uri") or ""):
            self._smartart(gd, r, part)

    def _tabelle(self, tbl, r, part):
        x, y, *_ = r
        spalten = [int(g.get("w")) / PT for g in tbl.iter(f"{A}gridCol")]
        pr = tbl.find(f"{A}tblPr")
        stil_id = pr.find(f"{A}tableStyleId").text if pr is not None and pr.find(f"{A}tableStyleId") is not None else ""
        kopf_an, baender = pr is not None and pr.get("firstRow") == "1", pr is not None and pr.get("bandRow") == "1"
        mittel = (stil_id or "").upper() == "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"
        akz = self.t.name("accent1")
        reihen = tbl.findall(f"{A}tr")
        gesetzt, hoehen = [], []
        for ri, tr in enumerate(reihen):
            zellen, hoch = [], int(tr.get("h") or 0) / PT
            ci = 0
            for tc in tr.findall(f"{A}tc"):
                span = int(tc.get("gridSpan") or 1)
                if tc.get("hMerge") or tc.get("vMerge"):
                    ci += 1
                    continue
                tp = tc.find(f"{A}tcPr")
                m = {n: int(tp.get(a)) / PT if tp is not None and tp.get(a) is not None else d for n, a, d in (("l", "marL", 7.2), ("r", "marR", 7.2), ("t", "marT", 3.6), ("b", "marB", 3.6))}
                b = sum(spalten[ci:ci + span])
                grund = dict(VORGABE, color=("FFFFFF" if mittel and kopf_an and ri == 0 else None), b=bool(mittel and kopf_an and ri == 0))
                teile = absaetze(tc.find(f"{A}txBody"), lambda e, g=grund: g, self.t)
                zeilen = zeilen_setzen(teile, self.t, b - m["l"] - m["r"])
                hz = text_hoehe(zeilen)
                if int(tc.get("rowSpan") or 1) == 1:
                    hoch = max(hoch, hz + m["t"] + m["b"])
                zellen.append((ci, span, tc, tp, m, zeilen, hz, b))
                ci += span
            gesetzt.append(zellen)
            hoehen.append(hoch)
        ty = y
        for ri, zellen in enumerate(gesetzt):
            for ci, span, tc, tp, m, zeilen, hz, b in zellen:
                zx = x + sum(spalten[:ci])
                hh = sum(hoehen[ri:ri + int(tc.get("rowSpan") or 1)])
                f = self._fuellung(tp)
                if f and f[0] == "farbe":
                    self.blatt.rechteck(zx, ty, b, hh, f[1], deckkraft=f[2])
                elif mittel and (tp is None or tp.find(f"{A}noFill") is None):
                    self.blatt.rechteck(zx, ty, b, hh, akz if kopf_an and ri == 0 else mischen(akz, "FFFFFF", 0.8 if baender and ri % 2 else 0.9), "FFFFFF", 1)
            ty += hoehen[ri]
        ty = y
        for ri, zellen in enumerate(gesetzt):
            for ci, span, tc, tp, m, zeilen, hz, b in zellen:
                zx, hh = x + sum(spalten[:ci]), sum(hoehen[ri:ri + int(tc.get("rowSpan") or 1)])
                for a, (x1, y1, x2, y2) in {"lnL": (zx, ty, zx, ty + hh), "lnR": (zx + b, ty, zx + b, ty + hh), "lnT": (zx, ty, zx + b, ty), "lnB": (zx, ty + hh, zx + b, ty + hh)}.items():
                    ln = tp.find(f"{A}{a}") if tp is not None else None
                    if ln is not None and ln.find(f"{A}solidFill") is not None and int(ln.get("w") or 12700):
                        self.blatt.linie(x1, y1, x2, y2, self.t.farbe(ln.find(f"{A}solidFill"))[0], int(ln.get("w") or 12700) / PT)
                anker = tp.get("anchor") if tp is not None else "t"
                zy = ty + {"ctr": (hh - hz) / 2, "b": hh - hz - m["b"]}.get(anker, m["t"])
                for z in zeilen:
                    zy += z["vor"]
                    self._zeile(z, zx + m["l"], zy, b - m["l"] - m["r"])
                    zy += z["h"] + z["nach"]
            ty += hoehen[ri]
        self.tabellen.append((self.nr, y, ty))
        if ty > self.h + 1:
            self.meldungen.append((self.nr, "rand", "Die Tabelle ragt unten über die Folie."))

    def _smartart(self, gd, r, part):
        from lxml import etree
        teil = next((v.target_part for v in part.rels.values() if v.reltype.endswith("/diagramDrawing")), None)
        if teil is None:
            return
        x0, y0, *_ = r
        for sp in etree.fromstring(teil.blob).iter("{http://schemas.microsoft.com/office/drawing/2008/diagram}sp"):
            D = "{http://schemas.microsoft.com/office/drawing/2008/diagram}"
            pr = sp.find(f"{D}spPr")
            xf = pr.find(f"{A}xfrm")
            o, e = xf.find(f"{A}off"), xf.find(f"{A}ext")
            q = (x0 + int(o.get("x")) / PT, y0 + int(o.get("y")) / PT, int(e.get("cx")) / PT, int(e.get("cy")) / PT)
            geo = next((z for z in pr if z.tag in (f"{A}prstGeom", f"{A}custGeom")), None)
            befehle, radius = self._geometrie(geo, q)
            self._fuellen(pr, q, teil, befehle if befehle != "linie" else None, radius=radius)
            tx = sp.find(f"{D}txBody")
            if tx is None:
                continue
            xt = sp.find(f"{D}txXfrm")
            if xt is not None and xt.find(f"{A}off") is not None:
                o, e = xt.find(f"{A}off"), xt.find(f"{A}ext")
                q = (x0 + int(o.get("x")) / PT, y0 + int(o.get("y")) / PT, int(e.get("cx")) / PT, int(e.get("cy")) / PT)
            bp = tx.find(f"{A}bodyPr")
            k = {"l": 7.2, "t": 3.6, "r": 7.2, "b": 3.6, "anchor": "ctr", "wrap": "square", "skala": 1.0, "abzug": 0.0}
            for a, z in (("lIns", "l"), ("tIns", "t"), ("rIns", "r"), ("bIns", "b")):
                if bp is not None and bp.get(a):
                    k[z] = int(bp.get(a)) / PT
            if bp is not None and bp.get("anchor"):
                k["anchor"] = bp.get("anchor")
            self._text(tx, q, k, lambda e: dict(VORGABE), sp)


# -----------------------------------------------------------------------------
#  Von aussen
# -----------------------------------------------------------------------------
def pdf(pptx, titel="", autor=""):
    """PowerPoint (Bytes oder Presentation) -> (PDF-Bytes, Meldungen [(Folie, Art, Text)])"""
    prs = Presentation(io.BytesIO(pptx)) if isinstance(pptx, bytes) else pptx
    z = Zeichner(prs, titel, autor)
    daten = z.pdf()
    return daten, list(dict.fromkeys(z.meldungen))


def zahl(v, code):
    """Zahl für Diagrammbeschriftungen nach ihrem Zahlenformat."""
    return zahl_text(v, code or "General")


__all__ = ["pdf", "Zeichner", "Folie", "Thema", "zahl", "auf"]
