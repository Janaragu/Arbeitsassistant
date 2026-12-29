"""
schrift.py – Schriften finden und Text ausmessen (für PowerPoint, Vorschau und PDF)

Damit auf Folien und im PDF nichts überläuft, wird jeder Text mit der echten Schrift gemessen, bevor er gesetzt wird.
Gesucht wird die Schrift auf diesem Laptop (Windows-Schriften, auch die nur für dich installierten). Fehlt sie, wird mit
der mitgelieferten Schrift Inter gemessen – mit etwas Reserve, damit es trotzdem passt.
"""

import os
import re
import sys
from functools import lru_cache
from pathlib import Path

EIGENE = Path(__file__).resolve().parent / "assets" / "schriften"
ERSATZ = {(False, False): "Inter-Regular.ttf", (True, False): "Inter-Bold.ttf", "halbfett": "Inter-SemiBold.ttf"}
RESERVE = 1.05            # Zuschlag, wenn nicht mit der echten Schrift gemessen werden kann
MASS = 1000               # gemessen wird in dieser Grösse, danach umgerechnet
ZEILEN = {"segoe ui": 1.33, "segoe ui semibold": 1.33, "aptos": 1.27, "calibri": 1.22, "arial": 1.15, "verdana": 1.22, "tahoma": 1.21}      # Zeilenhöhe, falls hier nicht installiert
FETT = ("bold", "fett", "bd")
KURSIV = ("italic", "kursiv", "oblique")


# -----------------------------------------------------------------------------
#  Schriften auf diesem Rechner
# -----------------------------------------------------------------------------
def _windows():
    import winreg
    gefunden = {}
    orte = ((winreg.HKEY_LOCAL_MACHINE, Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"),
            (winreg.HKEY_CURRENT_USER, Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"))
    for wurzel, ordner in orte:
        try:
            with winreg.OpenKey(wurzel, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as k:
                eintraege = [winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1])]
        except OSError:
            continue
        for name, datei, _ in eintraege:
            pfad = Path(str(datei))
            pfad = pfad if pfad.is_absolute() else ordner / pfad
            name = re.sub(r"\s*\((TrueType|OpenType)\)\s*$", "", name, flags=re.IGNORECASE)
            for i, teil in enumerate(name.split(" & ")):
                gefunden.setdefault(teil.strip().lower(), (str(pfad), i if pfad.suffix.lower() == ".ttc" else 0))
    return gefunden


def _andere():
    """Linux und Mac: Schriftordner durchgehen."""
    from PIL import ImageFont
    gefunden = {}
    for ordner in ("/usr/share/fonts", "/usr/local/share/fonts", str(Path.home() / ".fonts"),
                   str(Path.home() / ".local/share/fonts"), "/System/Library/Fonts", "/Library/Fonts"):
        for pfad in Path(ordner).rglob("*.[to]tf") if Path(ordner).exists() else ():
            try:
                familie, stil = ImageFont.truetype(str(pfad), 10).getname()
            except OSError:
                continue
            name = f"{familie} {stil}".lower().removesuffix(" regular")
            gefunden.setdefault(name, (str(pfad), 0))
    return gefunden


@lru_cache(maxsize=1)
def verzeichnis():
    """{«name stil» klein geschrieben: (Datei, Nummer)}"""
    try:
        return _windows() if sys.platform == "win32" else _andere()
    except Exception:  # noqa: BLE001 – ohne Verzeichnis wird mit der mitgelieferten Schrift gemessen
        return {}


def datei(familie, fett=False, kursiv=False):
    """(Pfad, Nummer) der Schriftdatei oder None."""
    alle, f = verzeichnis(), (familie or "").strip().lower()
    if not f:
        return None
    if not fett and not kursiv:
        stile = ("", " regular", "-regular", " normal", " standard", " book")
    elif fett and kursiv:
        stile = tuple(f" {a} {b}" for a in FETT for b in KURSIV)
    else:
        stile = tuple(f"{t}{a}" for a in (FETT if fett else KURSIV) for t in (" ", "-"))
    return next((alle[f + s] for s in stile if f + s in alle), None)


def vorhanden(familie):
    return datei(familie) is not None or datei(familie, fett=True) is not None


# -----------------------------------------------------------------------------
#  Messen
# -----------------------------------------------------------------------------
class Schrift:
    def __init__(self, familie, fett=False, kursiv=False, halbfett=False):
        from PIL import ImageFont
        self.familie, self.fett, self.kursiv = familie, fett, kursiv
        ort = datei(familie, fett, kursiv) or datei(familie, fett)
        self.genau, self.faktor = ort is not None, 1.0
        if ort is None:
            ort = datei(familie)                                  # nur die normale da: Fett ist rund 6 % breiter
            self.faktor = 1.06 if ort and fett else RESERVE
        if ort is None:
            self.pfad = str(EIGENE / (ERSATZ["halbfett"] if halbfett else ERSATZ[(bool(fett), False)]))
            ort = (self.pfad, 0)
        self.pfad = ort[0]
        try:
            self._f = ImageFont.truetype(ort[0], MASS, index=ort[1], layout_engine=ImageFont.Layout.BASIC)
        except OSError:                                           # Schriftdatei nicht lesbar
            self.pfad, self.genau, self.faktor = str(EIGENE / ERSATZ[(bool(fett), False)]), False, RESERVE
            self._f = ImageFont.truetype(self.pfad, MASS, layout_engine=ImageFont.Layout.BASIC)
        auf, ab = self._f.getmetrics()
        self.auf, self.ab = auf / MASS, ab / MASS                 # Ober- und Unterlänge für Grösse 1
        if not self.genau:
            f = ZEILEN.get((familie or "").lower(), 1.21) / (self.auf + self.ab)
            self.auf, self.ab = self.auf * f, self.ab * f
        self.zeile = self.auf + self.ab                           # Zeilenhöhe für Grösse 1
        self._breiten = {}

    def breite(self, text, groesse=1.0):
        """Breite in derselben Einheit wie die Grösse (z.B. Punkt)."""
        b = self._breiten.get(text)
        if b is None:
            b = self._f.getlength(text) / MASS * self.faktor
            if len(self._breiten) < 20000:
                self._breiten[text] = b
        return b * groesse


@lru_cache(maxsize=64)
def schrift(familie, fett=False, kursiv=False, halbfett=False):
    return Schrift(familie, fett, kursiv, halbfett)


# Trennstellen: nach Leerzeichen, Bindestrich, Schrägstrich
_STUECKE = re.compile(r"[^\s\-–/]*[\-–/]+|[^\s\-–/]+|\s+")


def umbrechen(text, s, groesse, breite, max_zeilen=None):
    """Text in Zeilen teilen, die in die Breite passen. Zu lange Wörter werden getrennt (letzter Ausweg)."""
    zeilen = []
    for absatz in str(text).split("\n"):
        zeile = ""
        for stueck in _STUECKE.findall(absatz):
            if stueck.isspace():
                if zeile:
                    zeile += " "
                continue
            if s.breite((zeile + stueck).rstrip(), groesse) <= breite:
                zeile += stueck
                continue
            if zeile.strip():
                zeilen.append(zeile.rstrip())
                zeile = ""
            while s.breite(stueck, groesse) > breite and len(stueck) > 1:
                n = max(1, next((i for i in range(len(stueck), 0, -1) if s.breite(stueck[:i], groesse) <= breite), 1))
                zeilen.append(stueck[:n])
                stueck = stueck[n:]
            zeile = stueck
        zeilen.append(zeile.rstrip())
    if max_zeilen and len(zeilen) > max_zeilen:
        zeilen = zeilen[:max_zeilen]
        letzte = zeilen[-1]
        while letzte and s.breite(letzte + " …", groesse) > breite:
            letzte = letzte[:-1].rstrip()
        zeilen[-1] = letzte + " …"
    return zeilen


def wort_passt(text, s, groesse, breite):
    """Passt jedes einzelne Wort in die Breite (kein Trennen mitten im Wort)?"""
    return all(s.breite(w, groesse) <= breite for w in _STUECKE.findall(str(text)) if not w.isspace())


def kuerzen(text, s, groesse, breite):
    """Einzeilig mit «…», wenn es nicht ganz passt."""
    text = " ".join(str(text).split())
    if s.breite(text, groesse) <= breite:
        return text
    while text and s.breite(text + "…", groesse) > breite:
        text = text[:-1].rstrip()
    return text + "…"


def groesste(text, s, breite, hoehe, von, bis, zeilenabstand=1.2, max_zeilen=None, schritt=0.5):
    """Grösste Schriftgrösse (bis…von), bei der der Text in die Fläche passt, ohne Wörter zu trennen.
    Rückgabe (Grösse, Zeilen, passt)."""
    g = von
    while g > bis:
        zeilen = umbrechen(text, s, g, breite)
        if len(zeilen) * g * zeilenabstand <= hoehe and (not max_zeilen or len(zeilen) <= max_zeilen) and wort_passt(text, s, g, breite):
            return g, zeilen, True
        g = max(bis, round(g - schritt, 2))
    zeilen = umbrechen(text, s, bis, breite)
    return bis, zeilen, len(zeilen) * bis * zeilenabstand <= hoehe and (not max_zeilen or len(zeilen) <= max_zeilen)


def breiten_verteilen(mini, natuerlich, breite):
    """Platz auf Spalten verteilen, wenn nicht alles auf eine Zeile passt: Kurze Spalten (Namen, Nummern) bekommen zuerst, was
    sie brauchen, damit nur die langen Texte umbrechen."""
    aus, frei = list(mini), breite - sum(mini)
    offen = sorted(range(len(mini)), key=lambda i: natuerlich[i] - mini[i])
    while offen:
        i = offen.pop(0)
        mehr = min(natuerlich[i] - mini[i], frei / (len(offen) + 1))
        aus[i] += mehr
        frei -= mehr
    return aus
