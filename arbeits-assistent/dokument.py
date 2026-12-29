"""
dokument.py – saubere PDF-Dokumente aus Tabellen, Text, Diagrammen und Bildern

Jede Seite wird gerechnet, bevor sie gezeichnet wird: Spaltenbreiten nach Inhalt, Zahlen rechtsbündig mit gleich breiten
Ziffern, Überschriften nie allein am Seitenende, Tabellenkopf auf jeder Seite, Hoch- oder Querformat je nach Tabelle.
Schriften sind eingebettet, das PDF sieht überall gleich aus. Am Schluss wird es wieder gelesen und geprüft, ob jede
Zelle drinsteht. Alles läuft lokal.
"""

import datetime as dt
import io
import re

import schrift as s
import zeichnung
from excel_lesen import MONATE, Spalte, Tabelle, Zelle, _ist_zahl
from zeichnung import Blatt, dunkel_genug, mischen

A4 = (595.28, 841.89)
TEXT, LEISE, LINIE, FLAECHE = "161B26", "5A6577", "D8DEE7", "F3F6FA"
ROT, GRUEN = "B4233D", "12692F"


def datum_lang(d=None):
    d = d or dt.date.today()
    return f"{d.day}. {MONATE[d.month - 1]} {d.year}"


# -----------------------------------------------------------------------------
#  Text mit **fett**, [Verweis](Adresse) und einfachen Adressen
# -----------------------------------------------------------------------------
_MARKEN = re.compile(r"\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+|mailto:[^)\s]+)\)|(https?://[^\s<>()]+)|`([^`]+)`|(?<![\w*])\*([^*\s](?:[^*\n]*[^*\s])?)\*(?![\w*])")


def _laeufe(text):
    """Text -> [(Stück, fett, Verweis)]"""
    aus, pos = [], 0
    for m in _MARKEN.finditer(text):
        if m.start() > pos:
            aus.append((text[pos:m.start()], False, None))
        if m.group(1):
            aus += [(t, True, v) for t, _, v in _laeufe(m.group(1))]
        elif m.group(2):
            aus.append((m.group(2), False, m.group(3)))
        elif m.group(4):
            aus.append((m.group(4), False, m.group(4)))
        else:
            aus.append((m.group(5) or m.group(6), False, None))
        pos = m.end()
    if pos < len(text):
        aus.append((text[pos:], False, None))
    return aus


class Dokument:
    def __init__(self, titel, unter="", stil=None):
        stil = stil or {}
        self.titel, self.unter, self.stil = " ".join(str(titel or "Dokument").split()), unter or "", stil
        self.akzent = dunkel_genug((stil.get("akzent") or "0E7490").lstrip("#").upper())
        self.voll = (stil.get("akzent") or "0E7490").lstrip("#").upper()
        fam = stil.get("schrift") or ""
        einbettbar = fam and s.vorhanden(fam) and zeichnung._anmelden(s.schrift(fam)) and zeichnung._anmelden(s.schrift(fam, True))
        fam = fam if einbettbar else ""
        self.n, self.f, self.hf = s.schrift(fam), s.schrift(fam, True), s.schrift(fam, True) if fam else s.schrift("", halbfett=True)
        for x in (self.n, self.f, self.hf):
            x.faktor = 1.0 if not fam else x.faktor
        self.g = {"klein": 9.0, "normal": 10.0, "gross": 11.5}.get(stil.get("groesse"), 10.0)
        self.quer = stil.get("quer")
        self.protokoll = None                                     # für Tests: Lage aller Texte
        self.ohne_kopf = False                                    # True: ohne Titelblock (Teil eines grösseren PDFs)
        self.bausteine, self.hinweise, self.woerter = [], [], []

    # ---- Bausteine sammeln ---------------------------------------------------
    def ueberschrift(self, text, ebene=1):
        if str(text or "").strip():
            self.bausteine.append(("titel", " ".join(str(text).split()), ebene))
        return self

    def absatz(self, text, leise=False):
        for t in re.split(r"\n\s*\n", str(text or "").strip()):
            if t.strip():
                self.bausteine.append(("absatz", t.strip(), leise))
        return self

    def liste(self, punkte, nummeriert=False):
        punkte = [p for p in punkte if str(p).strip()]
        if punkte:
            self.bausteine.append(("liste", punkte, nummeriert))
        return self

    def kennzahlen(self, werte):
        """[(Zahl, Beschriftung[, Farbe])]"""
        if werte:
            self.bausteine.append(("kennzahlen", [tuple(w) + (None,) * (3 - len(w)) for w in werte], None))
        return self

    def tabelle(self, t, spalten=None, farben=None, breit=None):
        """t: excel_lesen.Tabelle. farben: {Spaltennummer: Funktion(Zelle) -> Farbe oder None}"""
        if t.zeilen:
            self.bausteine.append(("tabelle", t, {"spalten": spalten or list(range(len(t.spalten))), "farben": farben or {}, "breit": breit}))
        return self

    def diagramm(self, plan, teile, eintrag, hoehe=230):
        self.bausteine.append(("diagramm", (plan, teile, eintrag), hoehe))
        return self

    def bild(self, daten, text=""):
        self.bausteine.append(("bild", daten, text))
        return self

    def umbruch(self):
        self.bausteine.append(("umbruch", None, None))
        return self

    def markdown(self, text):
        """Text mit # Überschriften, - Listen, 1. Listen, | Tabellen | und Absätzen."""
        punkte, nummern, absatz, zeilen = [], False, [], str(text or "").replace("\r", "").split("\n")

        def zu():
            nonlocal punkte, absatz
            if punkte:
                self.liste(punkte, nummern)
                punkte = []
            if absatz:
                self.absatz(" ".join(absatz) if not any(a.endswith("  ") for a in absatz) else "\n".join(a.strip() for a in absatz))
                absatz = []
        i = 0
        while i < len(zeilen):
            z = zeilen[i]
            if re.match(r"^\s*\|.*\|\s*$", z):
                zu()
                block = []
                while i < len(zeilen) and re.match(r"^\s*\|.*\|\s*$", zeilen[i]):
                    zellen = [re.sub(r"\*\*(.+?)\*\*", r"\1", x.replace("\\|", "|").strip()) for x in re.split(r"(?<!\\)\|", zeilen[i].strip().strip("|"))]
                    if not all(re.fullmatch(r":?-{2,}:?", x) for x in zellen):
                        block.append(zellen)
                    i += 1
                self.tabelle(aus_texten(block[0], block[1:]))
                continue
            m = re.match(r"^\s*(#{1,4})\s+(.*)", z)
            p = re.match(r"^(\s*)([-•*–]|\d+[.)])\s+(.*)", z)
            if m:
                zu()
                self.ueberschrift(re.sub(r"\*\*(.+?)\*\*", r"\1", m.group(2)), min(3, len(m.group(1))))
            elif p:
                if absatz:
                    zu()
                num = p.group(2)[0].isdigit()
                if punkte and num != nummern and not p.group(1):
                    zu()
                nummern = num if not punkte else nummern
                punkte.append(("\t" if len(p.group(1)) >= 2 else "") + p.group(3))
            elif not z.strip():
                zu()
            elif z.lstrip().startswith(">"):                       # zitierte Zeilen: leise, ohne das Zeichen
                zu()
                self.absatz(z.lstrip(" >"), leise=True)
            elif punkte and z.startswith("  "):
                punkte[-1] += " " + z.strip()
            else:
                if punkte:
                    zu()
                absatz.append(z.strip() + ("  " if z.endswith("  ") else ""))
            i += 1
        zu()
        return self

    # ---- Masse ---------------------------------------------------------------
    def _seitenformat(self):
        rand = 51
        if self.quer is None:
            schmal = A4[0] - 2 * rand
            quer = False
            for art, t, o in self.bausteine:
                if art == "tabelle":
                    mini, nat = self._mass(t, o["spalten"], 9)
                    text = [n for n, c in zip(nat, o["spalten"]) if t.spalten[c].art == "text"]
                    if sum(mini) > schmal or len(o["spalten"]) > 9 or sum(nat) - sum(max(0, n - 120) for n in text) > schmal * 1.2:
                        quer = True
        else:
            quer = self.quer
        self.b, self.h = (A4[1], A4[0]) if quer else A4
        self.rand, self.oben, self.unten = rand, 50, 46
        self.breite = self.b - 2 * rand

    def _mass(self, t, cs, g):
        """(kleinste, natürliche) Spaltenbreiten bei dieser Schriftgrösse."""
        pad, mini, nat = 2 * g * 0.5, [], []
        for c in cs:
            kopf = t.spalten[c].name
            wort = max((self.hf.breite(w, g) for w in s._STUECKE.findall(kopf) if not w.isspace()), default=0)
            m, n = wort, min(self.hf.breite(kopf, g), max(wort, 80))
            fest = t.spalten[c].art != "text"
            for z, a in list(zip(t.zeilen, t.arten))[:600]:
                if a == "gruppe":
                    continue
                sch, text = self.f if a else self.n, z[c].text
                if fest:
                    m = max(m, sch.breite(text, g))
                    n = max(n, m)
                else:
                    n = max(n, *(sch.breite(x, g) for x in text.split("\n")))
                    m = max(m, min(150, max((sch.breite(w, g) for w in s._STUECKE.findall(text) if not w.isspace()), default=0)))
            mini.append(m + pad)
            nat.append(n + pad)
        return mini, nat

    def _breiten(self, t, cs, g, breit):
        mini, nat = self._mass(t, cs, g)
        if sum(mini) > self.breite:
            return None
        if sum(nat) <= self.breite:
            ziel = self.breite if breit or len(cs) > 4 else min(self.breite, max(sum(nat) * 1.2, self.breite * (0.6 if len(cs) < 4 else 0.8)))
            text = [i for i, c in enumerate(cs) if t.spalten[c].art == "text"] or list(range(len(cs)))
            mehr = ziel - sum(nat)
            return [n + (mehr * 0.6 * nat[i] / sum(nat[j] for j in text) if i in text else 0) + mehr * 0.4 / len(cs) for i, n in enumerate(nat)]
        return s.breiten_verteilen(mini, nat, self.breite)

    # ---- Seiten füllen -------------------------------------------------------
    def _neue_seite(self):
        self.seiten.append([])
        self.y = self.oben + (0 if len(self.seiten) == 1 else 18)

    @property
    def ende(self):
        return self.h - self.unten - 14

    def _zeichne(self, fn):
        self.seiten[-1].append(fn)

    def _platz(self, hoehe):
        if self.y + hoehe > self.ende and self.seiten[-1]:
            self._neue_seite()

    def _text_setzen(self, text, g, breite, sch=None, fett=None):
        """Text mit Formaten in Zeilen teilen: [[(x, Stück, Schrift, Verweis)]]"""
        zeilen = []
        for teil in str(text).split("\n"):
            zeile, x = [], 0
            stuecke = [(w, fett if f else sch, v) for t, f, v in _laeufe(teil) for w in re.findall(r"\s+|[^\s\-–/]*[\-–/]+|[^\s\-–/]+", t)]
            i = 0
            while i < len(stuecke):
                w, sc, v = stuecke[i]
                if w.isspace():
                    if zeile:
                        zeile.append((x, " ", sc, v))
                        x += sc.breite(" ", g)
                    i += 1
                    continue
                b = sc.breite(w, g)
                j = i + 1                                         # was ohne Leerzeichen dranhängt (Satzzeichen nach fettem Wort)
                while j < len(stuecke) and not stuecke[j][0].isspace() and not w.endswith(("-", "–", "/")):
                    b += stuecke[j][1].breite(stuecke[j][0], g)
                    j += 1
                if x + b > breite and zeile:
                    while zeile and zeile[-1][1].isspace():
                        zeile.pop()
                    zeilen.append(zeile)
                    zeile, x = [], 0
                for k in range(i, j):
                    w2, sc2, v2 = stuecke[k]
                    while sc2.breite(w2, g) > breite and len(w2) > 1:
                        n = max(1, next((m for m in range(len(w2), 0, -1) if sc2.breite(w2[:m], g) <= breite - x), 1))
                        zeile.append((x, w2[:n], sc2, v2))
                        zeilen.append(zeile)
                        zeile, x, w2 = [], 0, w2[n:]
                    zeile.append((x, w2, sc2, v2))
                    x += sc2.breite(w2, g)
                i = j
            zeilen.append(zeile)
        return zeilen

    def _zeilen_zeichnen(self, zeilen, x, g, abstand, farbe, behalten=2):
        """Zeilen untereinander, über Seiten hinweg; nie eine einzelne Zeile oben oder unten."""
        n = len(zeilen)
        for i, z in enumerate(zeilen):
            rest = n - i
            if self.y + abstand > self.ende or (i == 0 and n > 1 and self.y + min(n, behalten) * abstand > self.ende) or (rest == 2 and n > 2 and self.y + 2 * abstand > self.ende):
                self._neue_seite()
            y = self.y + g * 0.97

            def malen(b, z=z, y=y):
                for dx, t, sc, v in z:
                    w = b.text(x + dx, y, t, sc, g, self.akzent if v else farbe)
                    if v:
                        b.linie(x + dx, y + g * 0.14, x + dx + w, y + g * 0.14, self.akzent, 0.4)
                        b.verweis(x + dx, y - g, w, g * 1.3, v)
            self._zeichne(malen)
            self.y += abstand

    def _kopf(self):
        """Titelblock der ersten Seite: Titel gross, darunter die Angaben, Logo rechts."""
        logo, x = self.stil.get("logo"), self.rand
        lb = 0
        if logo:
            try:
                from PIL import Image
                bild = Image.open(io.BytesIO(logo))
                f = min(130 / bild.width, 40 / bild.height)
                lb, lh = bild.width * f, bild.height * f
                self._zeichne(lambda b: b.bild(self.b - self.rand - lb, self.oben - 6, lb, lh, logo))
            except Exception:  # noqa: BLE001 – Logo nicht lesbar: dann ohne
                lb = 0
        platz = self.breite - (lb + 24 if lb else 0)
        g, zeilen, passt = s.groesste(self.titel, self.f, platz, 40, 24, 18.5, 1.18, max_zeilen=1)
        if not passt:
            g, zeilen, _ = s.groesste(self.titel, self.f, platz, 70, 22, 14, 1.18, max_zeilen=2)
        for z in zeilen:
            y = self.y + g * 0.95
            self._zeichne(lambda b, z=z, y=y: b.text(x, y, z, self.f, g, TEXT))
            self.y += g * 1.18
        self.woerter.append(self.titel)
        if self.unter:
            self.y += 5
            self._zeilen_zeichnen(self._text_setzen(self.unter, 11, self.breite - (lb + 24 if lb else 0), self.n, self.f), x, 11, 15.5, LEISE)
        self.y = max(self.y, self.oben + (44 if lb else 0)) + 10
        y = self.y
        self._zeichne(lambda b: b.linie(x, y, self.b - self.rand, y, self.voll, 1.4))
        self.y += 16

    def _fuellen(self):
        self.seiten = []
        self._neue_seite()
        if not self.ohne_kopf:
            self._kopf()
        for nr, (art, a, o) in enumerate(self.bausteine):
            self._nr = nr
            danach = self.bausteine[nr + 1] if nr + 1 < len(self.bausteine) else None
            getattr(self, f"_b_{art}")(a, o, danach)

    def _b_umbruch(self, a, o, danach):
        if self.seiten[-1]:
            self._neue_seite()

    def _b_titel(self, text, ebene, danach):
        g = {1: 15, 2: 12.5, 3: 11}[ebene]
        zeilen = s.umbrechen(text, self.f, g, self.breite)
        vor = {1: 14, 2: 10, 3: 6}[ebene] if self.y > self.oben + 40 else 0
        halten = 0
        nr = next((i for i, x in enumerate(self.bausteine) if x[0] == "titel" and x[1] == text and x[2] == ebene and i >= self._nr), self._nr)
        for art, a, o in self.bausteine[nr + 1:nr + 3]:           # Überschrift, Satz und Diagramm bleiben auf einer Seite
            if art == "absatz" and o:
                halten += len(self._text_setzen(a, self.g, self.breite, self.n, self.f)) * self.g * 1.5 + 8
                continue
            halten += {"tabelle": 90, "diagramm": (o if art == "diagramm" else 0) + 10, "bild": 200, "kennzahlen": 80}.get(art, 44)
            break
        self._platz(vor + len(zeilen) * g * 1.25 + 6 + halten)
        self.y += vor
        self._zeichne(lambda b: b.lesezeichen(text, 0 if ebene == 1 else 1) if ebene == 1 else None)
        for z in zeilen:
            y = self.y + g * 0.95
            self._zeichne(lambda b, z=z, y=y: b.text(self.rand, y, z, self.f, g, TEXT))
            self.y += g * 1.25
        self.woerter.append(text)
        self.y += 5

    def _b_absatz(self, text, leise, danach):
        g = self.g if not leise else self.g - 0.5
        self._zeilen_zeichnen(self._text_setzen(text, g, min(self.breite, 72 * g * 0.92), self.n, self.f), self.rand, g, g * 1.5, LEISE if leise else TEXT)
        self.y += g * 0.75

    def _b_liste(self, punkte, nummeriert, danach):
        g, nr = self.g, 0
        for p in punkte:
            tief = p.startswith("\t")
            nr += not tief
            x = self.rand + (32 if tief else 0)
            zeilen = self._text_setzen(p.strip(), g, min(self.breite, 72 * g * 0.92) - (x - self.rand) - 16, self.n, self.f)
            if self.y + min(2, len(zeilen)) * g * 1.5 > self.ende:
                self._neue_seite()
            y, zeichen = self.y + g * 0.97, f"{nr}." if nummeriert and not tief else None
            if zeichen:
                self._zeichne(lambda b, y=y, z=zeichen, x=x: b.text(x, y, z, self.hf, g, self.akzent))
            else:
                self._zeichne(lambda b, y=y, x=x: b.ellipse(x + 2.5, y - g * 0.45, 3.6, 3.6, self.akzent))
            self._zeilen_zeichnen(zeilen, x + 16, g, g * 1.45, TEXT)
            self.y += g * 0.32
        self.y += g * 0.5

    def _b_kennzahlen(self, werte, o, danach):
        n = len(werte)
        spalten = min(n, 4 if self.b < 700 else 6)
        abstand = 14
        b = (self.breite - abstand * (spalten - 1)) / spalten
        g = min(20, min(s.groesste(str(w), self.f, b - 4, 30, 20, 11, max_zeilen=1)[0] for w, *_ in werte))
        for i in range(0, n, spalten):
            reihe = werte[i:i + spalten]
            zeilen = [s.umbrechen(str(t), self.n, 9, b - 4) for _, t, _ in reihe]
            h = g * 1.25 + max(len(z) for z in zeilen) * 12 + 8
            self._platz(h)
            for k, ((w, _, farbe), z) in enumerate(zip(reihe, zeilen)):
                x, y = self.rand + k * (b + abstand), self.y
                self._zeichne(lambda c, x=x, y=y, w=w, farbe=farbe, z=z: (c.text(x, y + g * 0.95, str(w), self.f, g, farbe or TEXT),
                                                                          [c.text(x, y + g * 1.25 + 9 + j * 12, q, self.n, 9, LEISE) for j, q in enumerate(z)]))
                self.woerter.append(str(w))
            self.y += h
        self.y += 8

    # ---- Tabellen ------------------------------------------------------------
    def _spaltengruppen(self, t, cs, g):
        mini, _ = self._mass(t, cs, g)
        gruppen, akt, frei = [], [0], self.breite - mini[0]
        for i in range(1, len(cs)):
            if mini[i] > frei and len(akt) > 1:
                gruppen.append(akt)
                akt, frei = [0], self.breite - mini[0]
            akt.append(i)
            frei -= mini[i]
        gruppen.append(akt)
        return [[cs[i] for i in q] for q in gruppen]

    def _b_tabelle(self, t, o, danach):
        cs = o["spalten"]
        groessen = [g for g in (self.g - 0.5, self.g - 1, self.g - 1.5) if g >= 8.5] or [8.5]
        g = next((g for g in groessen if sum(self._mass(t, cs, g)[1]) <= self.breite), None)      # am liebsten so, dass nichts umbricht
        breiten = self._breiten(t, cs, g, o["breit"]) if g else None
        for g in ([g] if g else [*groessen, 8, 7.5]):
            breiten = self._breiten(t, cs, g, o["breit"])
            if breiten and (g <= 8 or self._umbrueche(t, cs, breiten, g) < 0.55):
                break
        if breiten is None:
            for q in self._spaltengruppen(t, cs, 8):
                w = self._breiten(t, q, 8, True) or [self.breite / len(q)] * len(q)
                self._tabelle(t, q, w, 8, o["farben"])
            self.hinweise.append(f"«{t.titel or 'Tabelle'}» hat {len(cs)} Spalten und ist darum in Teilen untereinander gedruckt.")
            return
        self._tabelle(t, cs, breiten, g, o["farben"])

    def _umbrueche(self, t, cs, breiten, g):
        """Anteil der Zeilen, die mehr als zwei Zeilen hoch werden."""
        zeilen = t.zeilen[:200]
        hoch = sum(1 for z in zeilen if any(len(s.umbrechen(z[c].text, self.n, g, b - g)) > 2 for c, b in zip(cs, breiten) if len(z[c].text) > 20))
        return hoch / max(1, len(zeilen))

    def _tabelle(self, t, cs, breiten, g, farben):
        luft, zh = g * 0.42, g * 1.32
        pad = g * 0.5
        rechts = [t.spalten[c].art in ("zahl", "prozent") for c in cs]
        x0 = self.rand
        xs = [x0 + sum(breiten[:i]) for i in range(len(cs))]
        kopf = [s.umbrechen(t.spalten[c].name, self.hf, g, b - 2 * pad + 0.5) for c, b in zip(cs, breiten)]
        kh = max(len(k) for k in kopf) * zh + 2 * luft
        gesamt = sum(breiten)
        self.woerter += [t.spalten[c].name for c in cs]

        def kopf_malen():
            y = self.y
            self._zeichne(lambda b, y=y: b.rechteck(x0, y, gesamt, kh, FLAECHE))
            for i, k in enumerate(kopf):
                for j, q in enumerate(k):
                    yy = y + kh - luft - (len(k) - j - 1) * zh - g * 0.32
                    self._zeichne(lambda b, i=i, q=q, yy=yy: b.text(xs[i] + breiten[i] - pad if rechts[i] else xs[i] + pad, yy, q, self.hf, g, TEXT, "rechts" if rechts[i] else "links"))
            self._zeichne(lambda b, y=y: b.linie(x0, y + kh, x0 + gesamt, y + kh, self.voll, 1))
            self.y += kh
        zeilen = list(zip(t.zeilen, t.arten))
        gesetzt = []
        for z, a in zeilen:
            sch = self.f if a else self.n
            zellen = [[z[0].text]] if a == "gruppe" else [[q for teil in z[c].text.split("\n") for q in s.umbrechen(teil, sch, g, b - 2 * pad + 0.5)] for c, b in zip(cs, breiten)]
            gesetzt.append((zellen, max(1, max(len(q) for q in zellen)) * zh + 2 * luft))
        self._platz(kh + sum(h for _, h in gesetzt[:min(3, len(gesetzt))]))
        kopf_malen()
        for i, ((z, a), (zellen, h)) in enumerate(zip(zeilen, gesetzt)):
            halten = h + (gesetzt[i + 1][1] if a == "gruppe" and i + 1 < len(gesetzt) else 0)
            if i + 1 < len(zeilen) and zeilen[i + 1][1] == "summe" and i + 2 >= len(zeilen):      # Total nie allein auf der letzten Seite
                halten += gesetzt[i + 1][1]
            if self.y + halten > self.ende and self.y > self.oben + 60 + kh:
                self._neue_seite()
                kopf_malen()
            teile = [(zellen, h)]
            if h > self.ende - self.oben - kh - 40:                # eine riesige Zelle: über die Seite hinaus fortsetzen
                n = int((self.ende - self.y - 2 * luft) // zh)
                teile, rest = [], zellen
                while any(rest):
                    stueck = [q[:n] for q in rest]
                    teile.append((stueck, max(len(q) for q in stueck) * zh + 2 * luft))
                    rest = [q[n:] for q in rest]
                    n = int((self.ende - self.oben - 18 - kh - 2 * luft) // zh)
            for j, (stueck, hh) in enumerate(teile):
                if j:
                    self._neue_seite()
                    kopf_malen()
                self._zeile(t, z, a, cs, stueck, hh, xs, breiten, pad, luft, zh, g, rechts, gesamt, farben, i)
        self.woerter += [z[c].text for z, a in zeilen for c in (cs if a != "gruppe" else cs[:1]) if z[c].text]
        self.y += 12

    def _zeile(self, t, z, a, cs, zellen, h, xs, breiten, pad, luft, zh, g, rechts, gesamt, farben, i):
        y, x0 = self.y, self.rand
        if a == "summe":
            self._zeichne(lambda b: b.linie(x0, y, x0 + gesamt, y, TEXT, 0.9))
        elif i:
            self._zeichne(lambda b: b.linie(x0, y, x0 + gesamt, y, LINIE, 0.5))
        for k, q in enumerate(zellen):
            c = cs[k] if a != "gruppe" else cs[0]
            f = farben[c](z[c]) if c in farben and a != "gruppe" else None
            farbe = self.akzent if a == "gruppe" else f or TEXT
            sch = self.f if a or f else self.n
            for j, text in enumerate(q):
                r = rechts[k] and a != "gruppe"
                self._zeichne(lambda b, text=text, j=j, k=k, r=r, sch=sch, farbe=farbe: b.text(xs[k] + breiten[k] - pad if r else xs[k] + pad, y + luft + j * zh + g * 0.98, text, sch, g, farbe, "rechts" if r else "links"))
        self.y += h

    # ---- Diagramm und Bild ---------------------------------------------------
    def _b_diagramm(self, a, hoehe, danach):
        import diagramm_bild
        import folien
        import folien_bild
        import folien_plan
        from folien_vorlage import Vorlage
        plan, teile, e = a
        d = folien_plan.daten(e, teile)
        if not hasattr(self, "_buehne"):
            self._buehne = folien.Bauer(Vorlage(None, self.voll, self.stil.get("schrift") if self.n.genau else None), plan, teile, {**self.stil, "zahlen": self.stil.get("zahlen", "genau")})
        bau = self._buehne
        form = e.get("form") or folien_plan.form_waehlen(d)
        b, h = self.breite, hoehe + (max(0, len(d["kategorien"]) - 8) * 16 if form == "balken" else 0)
        h = min(h, self.ende - self.oben - 60)
        self._platz(h)
        # Diagramme in Dokumenten sind kleiner als auf Folien: grösser rechnen und verkleinert zeichnen
        f = 0.8
        folie = bau.folie(bau.v.inhalt, e)
        bau._diagramm(folie, d, form, d["tabelle"].spalten[d["reihen"][0]["spalte"]], (0, 0, b / f, h / f), dict(e, grosse_zahlen=False))
        self.hinweise += bau.hinweise
        rahmen = next(x for x in folie.shapes if x.has_chart)
        einheit = next((x for x in folie.shapes if x.name == "Einheit"), None)
        x, y = self.rand, self.y

        def malen(c):
            z = folien_bild.Zeichner.__new__(folien_bild.Zeichner)
            z.blatt, z.t, z.meldungen = c, bau.t, []
            notiert, c.texte = c.texte, [] if c.texte is not None else None
            c.c.saveState()
            c.c.translate(x, c.h - y)
            c.c.scale(f, f)
            c.c.translate(0, -c.h)
            diagramm_bild.zeichnen(z, rahmen.chart.part, (0, rahmen.top / 12700, b / f, rahmen.height / 12700))
            if einheit is not None:
                c.text(b / f, einheit.top / 12700 + 10, einheit.text_frame.text, self.n, 11, LEISE, "rechts")
            c.c.restoreState()
            if notiert is not None:
                notiert += [(q[0], x + q[1] * f, y + q[2] * f, q[3] * f, q[4] * f, q[5]) for q in c.texte]
            c.texte = notiert
        self._zeichne(malen)
        self.y += h + 10

    def _b_bild(self, daten, text, danach):
        from PIL import Image
        try:
            bild = Image.open(io.BytesIO(daten))
            b, h = bild.size
        except Exception:  # noqa: BLE001
            self.hinweise.append(f"Das Bild {text or ''} konnte nicht gelesen werden.")
            return
        f = min(self.breite / b, (self.ende - self.oben - (30 if text else 10)) * 0.92 / h, 0.75)      # nie über 96 dpi vergrössern
        b, h = b * f, h * f
        self._platz(h + (18 if text else 6))
        x, y = self.rand, self.y
        self._zeichne(lambda c: (c.bild(x, y, b, h, daten), c.rechteck(x, y, b, h, None, LINIE, 0.5)))
        self.y += h + 6
        if text:
            self._zeilen_zeichnen(self._text_setzen(text, 9, self.breite, self.n, self.f), x, 9, 12.5, LEISE)
        self.y += 10

    # ---- Fertigstellen -------------------------------------------------------
    def fertig(self, ab_seite=0, gesamt=None):
        """PDF erzeugen. ab_seite/gesamt: Seitenzahlen, wenn das Dokument Teil eines grösseren PDFs ist."""
        self._seitenformat()
        self._fuellen()
        while len(self.seiten) > 1 and not self.seiten[-1]:
            self.seiten.pop()
        n = gesamt or ab_seite + len(self.seiten)
        blatt = self.blatt = Blatt(self.b, self.h, titel=self.titel, autor=self.stil.get("autor") or "")
        blatt.texte = self.protokoll
        fuss = self.stil.get("fusszeile")
        fuss = f"{self.stil.get('autor') + ', ' if self.stil.get('autor') else ''}{self.stil.get('datum') or datum_lang()}" if fuss is None else fuss
        for i, seite in enumerate(self.seiten):
            if i:
                blatt.naechste()
                blatt.text(self.rand, self.oben - 10, s.kuerzen(self.titel, self.hf, 8.5, self.breite), self.hf, 8.5, LEISE)
            for fn in seite:
                fn(blatt)
            y = self.h - self.unten + 12
            blatt.linie(self.rand, y - 14, self.b - self.rand, y - 14, LINIE, 0.5)
            blatt.text(self.rand, y, s.kuerzen(fuss, self.n, 8.5, self.breite - 90), self.n, 8.5, LEISE)
            if self.stil.get("seitenzahl", True):
                blatt.text(self.b - self.rand, y, f"Seite {ab_seite + i + 1} von {n}", self.n, 8.5, LEISE, "rechts")
        return blatt.fertig()

    def pruefen(self, pdf):
        """Steht jedes Wort und jede Zahl wirklich im PDF? Rückgabe {"zellen", "fehlen": [...]}"""
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf)
        text = "".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
        doc.close()
        glatt = lambda x: re.sub(r"[\s\u00ad\ufffe\u0002-]+", "", x)  # noqa: E731 – Zeilenumbrüche und Trennstriche zählen nicht
        ganz = glatt(text)
        fehlen = [w for w in dict.fromkeys(self.woerter) if glatt(w) and glatt(w) not in ganz]
        # Umbrochene Zellen stehen im PDF nicht am Stück: dann Wort für Wort prüfen
        fehlen = [w for w in fehlen if not all(glatt(x) in ganz for x in w.split())]
        return {"zellen": len(self.woerter), "fehlen": fehlen}


# -----------------------------------------------------------------------------
#  Hilfen
# -----------------------------------------------------------------------------
def aus_texten(namen, zeilen, titel=""):
    """Kopf und Zeilen aus Texten -> Tabelle (Zahlen werden erkannt, der Text bleibt, wie er ist)."""
    from excel_lesen import _verstehen, zelle_aus_text
    t = Tabelle(titel, "")
    n = len(namen)
    t.zeilen = [[zelle_aus_text(x) for x in (list(z) + [""] * n)[:n]] for z in zeilen]
    roh = [[c.text for c in z] for z in t.zeilen]
    _verstehen(t, list(namen))
    for z, r in zip(t.zeilen, roh):
        for c, x in zip(z, r):
            c.text = x
    return t


def aus_werten(spalten, zeilen, titel="", arten=None):
    """Tabelle aus fertigen Werten. spalten: [(Name, Art, Zahlenformat)], zeilen: Listen von Werten."""
    from excel_lesen import zelle_text
    t = Tabelle(titel, "")
    t.spalten = [Spalte(n, art=a or "text", format=f or "General") for n, a, f in spalten]
    for z in zeilen:
        reihe = []
        for v, sp in zip(z, t.spalten):
            v = None if v is None or v != v else v
            c = Zelle(v, "", sp.format)
            c.text = zelle_text(c, sp) if v is not None else ""
            reihe.append(c)
        t.zeilen.append(reihe)
    t.arten = list(arten) if arten else [""] * len(t.zeilen)
    return t


def veraenderung(zelle):
    """Farbe für Preisänderungen: teurer rot, günstiger grün."""
    if not _ist_zahl(zelle.wert) or zelle.wert == 0:
        return None
    return ROT if zelle.wert > 0 else GRUEN


def zusammenfuegen(teile):
    """Mehrere PDFs (Bytes) zu einem."""
    import pypdfium2 as pdfium
    if len(teile) == 1:
        return teile[0]
    neu = pdfium.PdfDocument.new()
    for t in teile:
        quelle = pdfium.PdfDocument(t)
        neu.import_pages(quelle)
        quelle.close()
    puffer = io.BytesIO()
    neu.save(puffer)
    neu.close()
    return puffer.getvalue()


def aus_plan(plan, teile, stil=None, bilder=None):
    """Denselben Plan wie für PowerPoint als Dokument im Hochformat: Diagramm, Satz und vollständige Tabelle."""
    stil = stil or {}
    d = Dokument(plan.get("titel"), plan.get("untertitel") or (plan.get("fuss") or "").replace("  |  ", ", "), stil)
    for e in plan["folien"]:
        if e.get("aus") or e["art"] in ("titel", "schluss"):
            continue
        d.ueberschrift(e.get("titel"), 1 if e["art"] != "abschnitt" else 1)
        if e.get("unter"):
            d.absatz(e["unter"] + ("" if e["unter"].rstrip().endswith((".", "!", "?")) else "."), leise=True)
        if e["art"] == "diagramm" and e.get("form") != "tabelle":
            d.diagramm(plan, teile, e)
        elif e["art"] in ("tabelle", "diagramm"):
            t = teile[e["teil"]]
            cs = e.get("spalten") if e["art"] == "tabelle" else sorted({x for x in [e.get("achse"), *e["werte"]] if x is not None})
            grenze = None if e.get("zeilen") in (None, "alle") else int(e["zeilen"])
            if grenze and len(t.daten()) > grenze:
                k = Tabelle(t.titel, t.blatt, t.spalten)
                paare = [(z, a) for z, a in zip(t.zeilen, t.arten) if a != "summe"][:grenze] + [(z, a) for z, a in zip(t.zeilen, t.arten) if a == "summe"][-1:]
                k.zeilen, k.arten = [z for z, _ in paare], [a for _, a in paare]
                d.absatz(f"Die ersten {grenze} von {len(t.daten())} Einträgen.", leise=True)
                t = k
            d.tabelle(t, cs)
        elif e["art"] == "kennzahlen":
            d.kennzahlen([(z[1].text, z[0].text) for z in teile[e["teil"]].daten()])
        elif e["art"] == "text":
            d.liste(e.get("punkte") or [])
        elif e["art"] == "bild" and (bilder or {}).get(e.get("bild")):
            d.bild(bilder[e["bild"]])
    pdf = d.fertig()
    return {"pdf": pdf, "seiten": len(d.seiten), "hinweise": list(dict.fromkeys(d.hinweise)), "pruefung": d.pruefen(pdf)}


__all__ = ["Dokument", "aus_plan", "aus_texten", "aus_werten", "zusammenfuegen", "veraenderung", "datum_lang", "mischen"]
