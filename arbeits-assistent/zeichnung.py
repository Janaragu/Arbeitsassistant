"""
zeichnung.py – genaue Zeichenfläche für PDF (Dokumente und Folien)

Dünne Hülle um reportlab: Ursprung oben links, Masse in Punkt, Farben als «RRGGBB». Schriften werden eingebettet, damit
das PDF überall gleich aussieht. Fehlt ein Zeichen in der Schrift (z.B. ✓ oder →), kommt es aus der Ersatzschrift.
bilder() macht aus einem fertigen PDF Bilder für die Vorschau – was man sieht, ist genau das, was man bekommt.
"""

import io
import math
import threading

import pdfium
import schrift as s

_NAMEN = {}                 # Datei -> Name in reportlab (None = nicht einbettbar)
_SCHLOSS = threading.RLock()  # Schriften nur einmal laden, auch wenn zwei Dokumente gleichzeitig entstehen


def _anmelden(sch):
    """Schrift einbetten. Rückgabe: (Name, Zeichenvorrat) oder None, wenn das mit dieser Datei nicht geht (OpenType mit Kurven)."""
    if sch.pfad not in _NAMEN:
        with _SCHLOSS:
            if sch.pfad not in _NAMEN:
                from reportlab.pdfbase import pdfmetrics
                from reportlab.pdfbase.ttfonts import TTFError, TTFont
                name = f"S{len(_NAMEN)}"
                try:
                    f = TTFont(name, sch.pfad)
                    pdfmetrics.registerFont(f)
                    _NAMEN[sch.pfad] = (name, f.face.charToGlyph)
                except (TTFError, OSError, KeyError, ValueError, NotImplementedError):
                    _NAMEN[sch.pfad] = None
    return _NAMEN[sch.pfad]


class _Umriss:
    """Schriften mit PostScript-Kurven kann reportlab nicht einbetten: Buchstaben als Kurven zeichnen."""
    _da = {}

    @classmethod
    def von(cls, pfad):
        if pfad not in cls._da:
            with _SCHLOSS:
                try:
                    from fontTools.ttLib import TTFont
                    f = TTFont(pfad, fontNumber=0, lazy=True)
                    cls._da[pfad] = (f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm, {})
                except Exception:  # noqa: BLE001 – fontTools fehlt oder Schrift defekt
                    cls._da[pfad] = None
        return cls._da[pfad]

    @staticmethod
    def zeichen(quelle, z):
        """Kurven und Breite eines Zeichens; jedes wird nur einmal aus der Datei gelesen."""
        glyphen, cmap, _, gemerkt = quelle
        if z not in gemerkt:
            from fontTools.pens.recordingPen import RecordingPen
            with _SCHLOSS:
                g, stift = glyphen[cmap.get(ord(z), ".notdef")], RecordingPen()
                g.draw(stift)
                gemerkt[z] = (stift, g.width)
        return gemerkt[z]


def rgb(farbe):
    farbe = farbe.lstrip("#")
    return tuple(int(farbe[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def tonen(farbe, anteil, dunkler=False):
    """Heller (tint) oder dunkler (shade) wie in Office: gemischt wird im linearen Licht."""
    k = [_linear(c) * anteil + (0 if dunkler else 1 - anteil) for c in rgb(farbe)]
    k = [12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in k]
    return "".join(f"{round(255 * max(0, min(1, c))):02X}" for c in k)


def mischen(farbe, mit="FFFFFF", anteil=0.5):
    """Farbe mit einer anderen mischen (anteil = wie viel von der anderen)."""
    a, b = rgb(farbe), rgb(mit)
    return "".join(f"{round(255 * (x * (1 - anteil) + y * anteil)):02X}" for x, y in zip(a, b))


def helligkeit(farbe):
    """Relative Leuchtdichte (0 dunkel … 1 hell)."""
    k = [_linear(c) for c in rgb(farbe)]
    return 0.2126 * k[0] + 0.7152 * k[1] + 0.0722 * k[2]


def kontrast(a, b):
    x, y = sorted((helligkeit(a), helligkeit(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def auf(farbe):
    """Schriftfarbe, die auf dieser Fläche gut lesbar ist."""
    return "FFFFFF" if kontrast("FFFFFF", farbe) >= kontrast("14161A", farbe) or kontrast("FFFFFF", farbe) >= 4.5 else "14161A"


def dunkel_genug(farbe, mindestens=4.5):
    """Farbe so weit abdunkeln, bis sie als Text auf Weiss gut lesbar ist."""
    for i in range(20):
        if kontrast(farbe, "FFFFFF") >= mindestens:
            return farbe
        farbe = mischen(farbe, "000000", 0.08)
    return farbe


class Blatt:
    def __init__(self, breite, hoehe, titel="", autor="", thema="", sprache="de-CH"):
        from reportlab.pdfgen import canvas
        self.b, self.h = breite, hoehe
        self._puffer = io.BytesIO()
        self.c = canvas.Canvas(self._puffer, pagesize=(breite, hoehe), pageCompression=1, lang=sprache)
        self.c.setTitle(titel or "Dokument")
        self.c.setAuthor(autor or "")
        self.c.setSubject(thema or "")
        self.c.setCreator("Arbeits-Assistent")
        self.seiten = 0
        self.texte = None                 # Liste setzen, dann wird jeder Text mit seiner Lage notiert (Kontrolle auf Überlappung)
        self._bilder = {}

    # ---- Seiten --------------------------------------------------------------
    def naechste(self, breite=None, hoehe=None):
        self.c.showPage()
        self.seiten += 1
        if breite:
            self.b, self.h = breite, hoehe
            self.c.setPageSize((breite, hoehe))

    def lesezeichen(self, text, ebene=0):
        key = f"l{self.seiten}_{abs(hash((text, self.seiten, ebene))) % 10 ** 8}"
        self.c.bookmarkPage(key)
        self.c.addOutlineEntry(text[:120], key, ebene, 0)

    def fertig(self):
        self.c.showPage()
        self.c.save()
        return self._puffer.getvalue()

    # ---- Formen --------------------------------------------------------------
    def _farben(self, fuellung, rand, randbreite, deckkraft=1, strich=None):
        c = self.c
        if fuellung:
            c.setFillColorRGB(*rgb(fuellung), alpha=deckkraft)
        if rand:
            c.setStrokeColorRGB(*rgb(rand), alpha=deckkraft)
            c.setLineWidth(randbreite)
            c.setDash(strich or [])
        return int(bool(rand and randbreite)), int(bool(fuellung))

    def rechteck(self, x, y, b, h, fuellung=None, rand=None, randbreite=0.75, radius=0, deckkraft=1, strich=None):
        st, fi = self._farben(fuellung, rand, randbreite, deckkraft, strich)
        if not (st or fi):
            return
        if radius > 0:
            self.c.roundRect(x, self.h - y - h, b, h, min(radius, b / 2, h / 2), stroke=st, fill=fi)
        else:
            self.c.rect(x, self.h - y - h, b, h, stroke=st, fill=fi)

    def verlauf(self, x, y, b, h, farben, winkel=0, befehle=None):
        """Linearer Verlauf (Winkel in Grad, 0 = von links nach rechts, 90 = von oben nach unten)."""
        from reportlab.lib.colors import Color
        c = self.c
        c.saveState()
        if befehle:
            c.clipPath(self._pfad(befehle), stroke=0, fill=0)
        else:
            p = c.beginPath()
            p.rect(x, self.h - y - h, b, h)
            c.clipPath(p, stroke=0, fill=0)
        w = math.radians(winkel)
        lx, ly = math.cos(w), math.sin(w)
        l = (abs(b * lx) + abs(h * ly)) / 2
        mx, my = x + b / 2, y + h / 2
        c.linearGradient(mx - lx * l, self.h - (my - ly * l), mx + lx * l, self.h - (my + ly * l),
                         [Color(*rgb(f)) for _, f in farben], [p for p, _ in farben])
        c.restoreState()

    def _pfad(self, befehle):
        p, h = self.c.beginPath(), self.h
        x0 = y0 = 0
        for b in befehle:
            if b[0] == "M":
                p.moveTo(b[1], h - b[2])
            elif b[0] == "L":
                p.lineTo(b[1], h - b[2])
            elif b[0] == "C":
                p.curveTo(b[1], h - b[2], b[3], h - b[4], b[5], h - b[6])
            elif b[0] == "Q":
                p.curveTo(x0 + 2 / 3 * (b[1] - x0), h - (y0 + 2 / 3 * (b[2] - y0)), b[3] + 2 / 3 * (b[1] - b[3]), h - (b[4] + 2 / 3 * (b[2] - b[4])), b[3], h - b[4])
            elif b[0] == "Z":
                p.close()
                continue
            x0, y0 = b[-2], b[-1]
        return p

    def pfad(self, befehle, fuellung=None, rand=None, randbreite=0.75, deckkraft=1, strich=None, rund=False):
        st, fi = self._farben(fuellung, rand, randbreite, deckkraft, strich)
        if st or fi:
            if rund:
                self.c.setLineCap(1)
                self.c.setLineJoin(1)
            self.c.drawPath(self._pfad(befehle), stroke=st, fill=fi, fillMode=0)
            if rund:
                self.c.setLineCap(0)
                self.c.setLineJoin(0)

    def linie(self, x1, y1, x2, y2, farbe, breite=0.75, strich=None):
        self._farben(None, farbe, breite, 1, strich)
        self.c.line(x1, self.h - y1, x2, self.h - y2)

    def ellipse(self, x, y, b, h, fuellung=None, rand=None, randbreite=0.75, deckkraft=1):
        st, fi = self._farben(fuellung, rand, randbreite, deckkraft)
        if st or fi:
            self.c.ellipse(x, self.h - y - h, x + b, self.h - y, stroke=st, fill=fi)

    def drehen(self, winkel, mx, my, spiegel_x=False, spiegel_y=False):
        """Ab jetzt um den Punkt (mx, my) gedreht zeichnen – mit zurueck() beenden."""
        c = self.c
        c.saveState()
        c.translate(mx, self.h - my)
        c.rotate(-winkel)
        c.scale(-1 if spiegel_x else 1, -1 if spiegel_y else 1)
        c.translate(-mx, -(self.h - my))

    def zurueck(self):
        self.c.restoreState()

    # ---- Text ----------------------------------------------------------------
    def text(self, x, y, text, sch, groesse, farbe="14161A", anker="links", deckkraft=1, sperrung=0):
        """Eine Zeile; y ist die Grundlinie. Rückgabe: Breite."""
        if not text:
            return 0
        breite = sch.breite(text, groesse) + sperrung * max(0, len(text) - 1)
        if anker == "rechts":
            x -= breite
        elif anker == "mitte":
            x -= breite / 2
        if self.texte is not None:
            self.texte.append((self.seiten, x, y - sch.auf * groesse * 0.78, breite, groesse * 0.78, text))
        c = self.c
        c.setFillColorRGB(*rgb(farbe), alpha=deckkraft)
        pos = x
        for name, stueck, quelle in self._stuecke(text, sch):
            if name is None:
                pos += self._umriss(pos, y, stueck, quelle, groesse)
                continue
            t = c.beginText(pos, self.h - y)
            t.setFont(name, groesse)
            if sperrung:
                t.setCharSpace(sperrung)
            faktor = quelle.faktor if quelle.faktor != 1 and not quelle.genau else 1
            if faktor != 1:                                       # Ersatzschrift: auf die gerechnete Breite bringen
                t.setHorizScale(100 * faktor)
            t.textOut(stueck)
            c.drawText(t)
            pos += quelle.breite(stueck, groesse) + sperrung * len(stueck)
        return breite

    def _stuecke(self, text, sch):
        """Text nach Schrift aufteilen: fehlende Zeichen kommen aus der mitgelieferten Schrift."""
        eigen = _anmelden(sch)
        if eigen is None:
            u = _Umriss.von(sch.pfad)
            if u:
                return [(None, text, u)]
        ersatz = s.schrift("", fett=sch.fett)
        e_name, e_vorrat = _anmelden(ersatz)
        if eigen is None:
            return [(e_name, "".join(z if ord(z) in e_vorrat else " " for z in text), ersatz)]
        name, vorrat = eigen
        aus = []
        for z in text:
            if ord(z) in vorrat:
                n, q = name, sch
            elif ord(z) in e_vorrat:
                n, q = e_name, ersatz
            elif z in "\u00ad\u200b\ufeff":
                continue
            else:
                n, q, z = name, sch, " " if ord(z) > 0xFFFF or z.isspace() else "?"
            if aus and aus[-1][0] == n:
                aus[-1][1] += z
            else:
                aus.append([n, z, q])
        return aus

    def _umriss(self, x, y, text, quelle, groesse):
        from fontTools.pens.basePen import BasePen
        from fontTools.pens.transformPen import TransformPen
        glyphen, _, em, _ = quelle
        f, pos, c = groesse / em, x, self.c
        p = c.beginPath()

        class Stift(BasePen):
            def _moveTo(self, pt):
                p.moveTo(*pt)

            def _lineTo(self, pt):
                p.lineTo(*pt)

            def _curveToOne(self, a, b, d):
                p.curveTo(*a, *b, *d)

            def _closePath(self):
                p.close()
        stift = Stift(glyphen)
        for z in text:
            kurven, breite = _Umriss.zeichen(quelle, z)
            kurven.replay(TransformPen(stift, (f, 0, 0, f, pos, self.h - y)))
            pos += breite * f
        c.drawPath(p, stroke=0, fill=1, fillMode=1)
        return pos - x

    def verweis(self, x, y, b, h, ziel):
        self.c.linkURL(ziel, (x, self.h - y - h, x + b, self.h - y), relative=0)

    # ---- Bilder --------------------------------------------------------------
    def bild(self, x, y, b, h, daten, ausschnitt=None):
        """Bild (Bytes) in die Fläche zeichnen. ausschnitt = (links, oben, rechts, unten) als Anteile. Rückgabe: geklappt?"""
        from PIL import Image
        from reportlab.lib.utils import ImageReader
        key = (hash(daten), ausschnitt)
        if key not in self._bilder:
            try:
                img = Image.open(io.BytesIO(daten))
                if img.format in ("WMF", "EMF"):
                    img.load(dpi=288)                              # nur unter Windows möglich
                if ausschnitt and any(ausschnitt):
                    l, o, r, u = ausschnitt
                    img = img.crop((round(img.width * l), round(img.height * o), round(img.width * (1 - r)), round(img.height * (1 - u))))
                if max(img.size) > 2600:
                    img.thumbnail((2600, 2600))
                if img.mode not in ("RGB", "RGBA", "L"):
                    img = img.convert("RGBA" if "transparency" in img.info or img.mode in ("LA", "PA") else "RGB")
                self._bilder[key] = ImageReader(img)
            except Exception:  # noqa: BLE001 – Format nicht lesbar
                self._bilder[key] = None
        if self._bilder[key] is None:
            return False
        self.c.drawImage(self._bilder[key], x, self.h - y - h, b, h, mask="auto")
        return True


# -----------------------------------------------------------------------------
#  Vorschau: PDF -> Bilder
# -----------------------------------------------------------------------------
def bilder(pdf, breite=1200, seiten=None, art="PNG"):
    """Seiten eines PDFs als Bilder (Bytes). seiten: Liste von Nummern ab 0 oder None für alle."""
    gezeichnet = []
    with pdfium.dokument(pdf) as doc:
        for i in range(len(doc)) if seiten is None else [n for n in seiten if 0 <= n < len(doc)]:
            seite = doc[i]
            bild = seite.render(scale=breite / seite.get_width())
            gezeichnet.append(bild.to_pil().convert("RGB"))
            bild.close()
            seite.close()
    aus = []
    for img in gezeichnet:                                        # das Packen als PNG braucht das Schloss nicht mehr
        puffer = io.BytesIO()
        img.save(puffer, art, **({"quality": 90} if art == "JPEG" else {"optimize": False, "compress_level": 3}))
        aus.append(puffer.getvalue())
    return aus


def ueberlappungen(texte):
    """Texte derselben Seite, die sich überdecken: [(Seite, Text, Text)]"""
    aus = []
    seiten = {}
    for t in texte:
        if t[5].strip():
            seiten.setdefault(t[0], []).append(t)
    for nr, liste in seiten.items():
        liste.sort(key=lambda t: t[2])
        for i, a in enumerate(liste):
            for b in liste[i + 1:]:
                if b[2] >= a[2] + a[4]:
                    break
                w = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
                h = min(a[2] + a[4], b[2] + b[4]) - b[2]
                if w > 1.5 and h > 1.5:
                    aus.append((nr, a[5], b[5]))
    return aus


def masse(pdf):
    """Seitenverhältnis (Breite durch Höhe) jeder Seite, für die Vorschau."""
    with pdfium.dokument(pdf) as doc:
        return [round(b / h, 4) if h else 1 for b, h in (doc.get_page_size(i) for i in range(len(doc)))]


def seitenzahl(pdf):
    with pdfium.dokument(pdf) as doc:
        return len(doc)
