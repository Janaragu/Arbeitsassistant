"""
excel_lesen.py – Excel, CSV und eingefügte Tabellen so lesen, wie sie in Excel aussehen

Grundlage für PowerPoint und PDF: Jede Zelle behält ihren genauen Wert UND den Text, den Excel anzeigt (Zahlenformat,
Währung, Prozent, Datum). Ausgeblendete Zeilen, Spalten und Blätter bleiben draussen. Mehrere Tabellen auf einem Blatt,
Titelzeilen, zweizeilige Überschriften, Zwischentitel, Summenzeilen und Fussnoten werden erkannt. Es wird nichts
geraten: Was unklar ist, steht in den Hinweisen.
"""

import csv
import datetime as dt
import io
import math
import re
from dataclasses import dataclass, field

import kern

APO, MINUS, STRICH = "’", "−", "–"
MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
TAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
SUMME = re.compile(r"^\s*(gesamt|zwischen)?(total|summe|gesamt|sub-?total|ergebnis|grand total|somme)(ergebnis|summe|betrag|wert)?\b", re.IGNORECASE)
NUMMER = re.compile(r"\b(nr|nummer|no|number|ean|gtin|plz|tel|telefon|sku|code|kreditor|debitor|id|e-?nr|art(ikel)?\.?-?nr|artikelnummer|"
                    r"bestellnummer|serien\w*|konto|barcode|zolltarif)\b|nummer$|-?nr\.?$", re.IGNORECASE)
KEIN_GELD = re.compile(r"preis|price|marge|rabatt|skonto|quote|anteil|durchschnitt|schnitt|mittel|avg|ø|%|kurs|faktor|rate\b|tage|reichweite|"
                       r"note|bewertung|rang|platz|index", re.IGNORECASE)
ADDIERBAR = re.compile(r"umsatz|menge|betrag|anzahl|volumen|bestand|wert|kosten|total|summe|stück|stk|absatz|verkäufe|verkauf|einkauf|"
                       r"bestell|budget|aufwand|ertrag|gewinn|artikel|klicks|besuche|fälle|stunden|lager|plan|ist|soll|y2d|ytd|aufgaben|mails|positionen|"
                       r"kunden|lieferungen|pakete|einheiten|tickets|aufträge", re.IGNORECASE)
EINHEIT = re.compile(r"(?:\(|\[|\bin\s+|\s)(T?CHF|T?EUR|T?USD|€|\$|Mio\.?(?: CHF| EUR)?|Stk\.?|Stück|Std\.?|Tage?n?|kg|m2|m²|kWh|kW|W|%)(?:\)|\]|$)", re.IGNORECASE)
JAHR = re.compile(r"\b(19[89]\d|20[0-9]\d)\b")
_MON = {**{m.lower(): i for i, m in enumerate(MONATE)}, **{m.lower()[:3]: i for i, m in enumerate(MONATE)}, "mrz": 2, "jän": 0, "mar": 2, "may": 4, "oct": 9,
        "dec": 11, "january": 0, "february": 1, "march": 2, "june": 5, "july": 6, "october": 9, "december": 11}


# -----------------------------------------------------------------------------
#  Zahlen und Daten schreiben – wie im Excel-Zahlenformat
# -----------------------------------------------------------------------------
def tausend(x, stellen=0):
    """1234567.5 -> 1’234’567.50 (gerundet wie in Excel, kaufmännisch)"""
    from decimal import ROUND_HALF_UP, Decimal
    d = Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-stellen), rounding=ROUND_HALF_UP)
    s = f"{abs(d):,.{stellen}f}".replace(",", APO)
    return (MINUS if d < 0 else "") + s


def _abschnitte(code):
    teile, teil, i, zitat = [], "", 0, False
    while i < len(code):
        c = code[i]
        if c == '"':
            zitat = not zitat
        if c == ";" and not zitat:
            teile.append(teil)
            teil = ""
        elif c == "\\" and i + 1 < len(code):
            teil += code[i:i + 2]
            i += 1
        else:
            teil += c
        i += 1
    return teile + [teil]


def _bausteine(teil):
    """Format in Stücke zerlegen: ('text', …) oder ('code', Zeichen)."""
    aus, i = [], 0
    while i < len(teil):
        c = teil[i]
        if c == '"':
            j = teil.find('"', i + 1)
            j = len(teil) if j < 0 else j
            aus.append(("text", teil[i + 1:j]))
            i = j
        elif c == "\\" and i + 1 < len(teil):
            aus.append(("text", teil[i + 1]))
            i += 1
        elif c == "[":
            j = teil.find("]", i)
            j = len(teil) if j < 0 else j
            m = re.match(r"\$([^\-\]]*)", teil[i + 1:j])
            if m and m.group(1):
                aus.append(("text", m.group(1)))
            elif re.fullmatch(r"h+|m+|s+", teil[i + 1:j].lower()):
                aus.append(("code", teil[i + 1:j]))
            i = j
        elif c == "_":                      # Platz in der Breite des nächsten Zeichens
            aus.append(("text", " "))
            i += 1
        elif c == "*":                      # auffüllen: hier ohne Bedeutung
            i += 1
        else:
            aus.append(("code", c))
        i += 1
    return aus


def ist_datumsformat(code):
    if not code or code.lower() in ("general", "standard", "@"):
        return False
    s = "".join(x for art, x in _bausteine(_abschnitte(code)[0]) if art == "code").lower()
    return bool(re.search(r"[dymhst]", re.sub(r"[e0#?]", "", s))) and not re.search(r"[0#?]", s.replace("s.0", ""))


def datum_text(v, code=""):
    """Datum wie in Excel; ohne eigenes Format 08.12.2026 (mit Uhrzeit, wenn eine drinsteht)."""
    if isinstance(v, dt.time):
        return f"{v:%H:%M}"
    if isinstance(v, dt.timedelta):
        m = round(v.total_seconds() / 60)
        return f"{m // 60}:{m % 60:02d}"
    ohne = not code or not ist_datumsformat(code)
    zeit = isinstance(v, dt.datetime) and (v.hour or v.minute) and (ohne or "h" in code.lower())
    if ohne or re.fullmatch(r"(mm-dd-yy|m/d/yy(yy)?|yyyy-mm-dd|dd?[./]mm?[./]yyyy)( h{1,2}:mm)?", code.strip().lower()):
        return f"{v:%d.%m.%Y}" + (f", {v:%H:%M}" if zeit else "")
    aus, stunde_davor = "", False
    muster = re.compile(r"y+|m+|d+|h+|s+|am/pm|a/p|.", re.IGNORECASE)
    stuecke = []
    for art, x in _bausteine(_abschnitte(code)[0]):
        if art == "text":
            stuecke.append((art, x))
        elif stuecke and stuecke[-1][0] == "code":
            stuecke[-1] = ("code", stuecke[-1][1] + x)
        else:
            stuecke.append((art, x))
    alle = [(art, t) for art, x in stuecke for t in (muster.findall(x) if art == "code" else [x])]
    for i, (art, t) in enumerate(alle):
        k = t.lower()
        if art == "text":
            aus += t
            continue
        danach = next((y.lower() for a, y in alle[i + 1:] if a == "code" and re.match(r"[ymdhs]", y.lower())), "")
        if k[0] == "y":
            aus += f"{v.year:04d}" if len(k) > 2 else f"{v.year % 100:02d}"
        elif k[0] == "m" and (stunde_davor or danach.startswith("s")):
            aus += f"{getattr(v, 'minute', 0):02d}"
        elif k[0] == "m":
            aus += {1: str(v.month), 2: f"{v.month:02d}", 3: "Mrz" if v.month == 3 else MONATE[v.month - 1][:3], 4: MONATE[v.month - 1], 5: MONATE[v.month - 1][0]}.get(len(k), MONATE[v.month - 1])
        elif k[0] == "d":
            aus += {1: str(v.day), 2: f"{v.day:02d}", 3: TAGE[v.weekday()][:2]}.get(len(k), TAGE[v.weekday()])
        elif k[0] == "h":
            aus += f"{getattr(v, 'hour', 0):0{min(2, len(k))}d}"
        elif k[0] == "s" and set(k) == {"s"}:
            aus += f"{getattr(v, 'second', 0):02d}"
        elif k not in ("am/pm", "a/p"):
            aus += t
        stunde_davor = k[0] == "h" or (stunde_davor and k in ":. ")
    return aus.strip()


def _stellen(werte):
    """So viele Nachkommastellen, wie die Werte wirklich haben – bei gerechneten Zahlen mit langem Schwanz zwei (kleine: vier)."""
    n = max((len(repr(round(float(v), 6)).split(".")[1]) if "e" not in repr(round(float(v), 6)) and not float(v).is_integer() else 0) for v in werte)
    return n if n <= 4 else 2 if any(abs(v) >= 1 for v in werte) else 4


def skala(tief, hoch, teile=5, ab_null=True, schritt=None):
    """Zahlenachse wie in PowerPoint: (von, bis, Schritt). 5 % Luft; liegen die Werte nahe beieinander, beginnen Linien über 0."""
    if tief == hoch:
        tief, hoch = min(0, tief), max(0, hoch) or 1
    spanne = hoch - tief
    if tief >= 0:
        unten, oben = 0 if ab_null or spanne > hoch / 6 else tief - spanne / 2, hoch + 0.05 * spanne
    elif hoch <= 0:
        unten, oben = tief - 0.05 * spanne, 0 if ab_null or spanne > -tief / 6 else hoch + spanne / 2
    else:
        unten, oben = tief - 0.05 * spanne, hoch + 0.05 * spanne
    if not schritt:
        roh = (oben - unten) / teile
        basis = 10 ** math.floor(math.log10(roh))
        schritt = next(m * basis for m in (1, 2, 5, 10) if m * basis >= roh * 0.999)
    return math.floor(unten / schritt + 1e-9) * schritt, math.ceil(oben / schritt - 1e-9) * schritt, schritt


def zahl_text(v, code="General", stellen=None, gruppen=True):
    """Zahl so schreiben, wie Excel sie mit diesem Zahlenformat zeigt (Tausender mit ’, echtes Minuszeichen)."""
    if v is None:
        return ""
    code = code or "General"
    if code.lower() in ("general", "standard", "@"):
        if stellen is None:
            stellen = _stellen([v])
        s = tausend(v, stellen)
        return s if gruppen else s.replace(APO, "")
    teile = _abschnitte(code)
    negativ_eigen = v < 0 and len(teile) > 1 and teile[1].strip()
    if v == 0 and len(teile) > 2:
        teil = teile[2]
        if not re.search(r"[0#]", "".join(x for a, x in _bausteine(teil) if a == "code")):
            return "".join(x for _, x in _bausteine(teil)).replace("?", "").replace("-", STRICH).strip() or STRICH
    else:
        teil = teile[1] if negativ_eigen else teile[0]
    b = _bausteine(teil)
    roh = "".join(x if a == "code" else "\0" for a, x in b)
    muster = re.search(r"[0#?](?:[0#?,.\0 ']*[0#?])?,*", roh)
    if not muster:
        return "".join(x for _, x in b).strip() or zahl_text(v)
    kern_code = muster.group(0).replace("\0", "").replace(" ", "")
    if re.search(r"[eE][+-]", roh):
        return f"{v:.2E}"
    prozent = "%" in roh
    ganz, _, nach = kern_code.partition(".")
    n = sum(c in "0#?" for c in nach)
    fest = nach.count("0")
    teiler = 1000 ** (len(ganz) - len(ganz.rstrip(","))) if not nach else 1000 ** (len(nach) - len(nach.rstrip(",")))
    x = abs(float(v)) * (100 if prozent else 1) / teiler
    s = tausend(x, n)
    if n > fest and "." in s:                                     # «0.##»: überflüssige Nullen weg
        k = len(s) - (n - fest)
        s = s[:k] + s[k:].rstrip("0")
        s = s.rstrip(".") if not fest else s
    if "," not in ganz.rstrip(",") and "'" not in ganz:
        s = s.replace(APO, "")
    if len(s.split(".")[0]) < ganz.count("0"):                    # führende Nullen «00000»
        a, p, c = s.partition(".")
        s = a.zfill(ganz.count("0")) + p + c
    davor, danach, gesehen, pos = "", "", False, 0
    for a, y in b:
        if pos < muster.start():
            davor += y
        elif pos >= muster.end():
            danach += y
        elif a == "text" and y.strip() and not gesehen:
            danach += y
        pos += 1 if a == "text" else len(y)
    text = f"{davor}{s}{danach}".replace("(", "").replace(")", "") if negativ_eigen and "(" in teil else f"{davor}{s}{danach}"
    text = re.sub(r"\s+", " ", text).strip()
    if v < 0 and re.search(r"[1-9]", s):
        text = re.sub(r"^-\s*|(?<=\s)-\s*(?=\d)", "", text)
        text = MINUS + text if re.match(r"\d", text) else re.sub(r"(?=\d)", MINUS, text, count=1)
    return text


# -----------------------------------------------------------------------------
#  Bausteine
# -----------------------------------------------------------------------------
@dataclass
class Zelle:
    wert: object = None               # genauer Wert (Zahl, Datum, Text) oder None
    text: str = ""                    # so steht es in Excel
    format: str = "General"
    fett: bool = False
    ort: str = ""                     # Adresse in Excel (B7), damit sich jede Zahl nachprüfen lässt


@dataclass
class Spalte:
    name: str
    art: str = "text"                 # text | zahl | prozent | datum | jahr | nummer
    einheit: str = ""                 # CHF, %, Stk …
    addierbar: bool = False           # Summe ist sinnvoll (Umsatz ja, Preis nein)
    format: str = "General"
    stellen: int = 0


@dataclass
class Tabelle:
    titel: str
    blatt: str
    spalten: list = field(default_factory=list)
    zeilen: list = field(default_factory=list)            # Listen von Zelle
    arten: list = field(default_factory=list)             # pro Zeile: "" | "summe" | "gruppe"
    notizen: list = field(default_factory=list)
    hinweise: list = field(default_factory=list)

    def daten(self):
        """Nur die eigentlichen Zeilen (ohne Summen und Zwischentitel)."""
        return [z for z, a in zip(self.zeilen, self.arten) if not a]

    def json(self, zeilen=6):
        return {"titel": self.titel, "blatt": self.blatt, "anzahl": len(self.daten()), "spalten": [vars(s) for s in self.spalten],
                "probe": [[c.text for c in z] for z in self.zeilen[:zeilen]], "hinweise": self.hinweise}


@dataclass
class Text:
    """Ein Blatt oder Abschnitt nur mit Text (Notizen)."""
    titel: str
    blatt: str
    punkte: list


# -----------------------------------------------------------------------------
#  Spalten verstehen
# -----------------------------------------------------------------------------
def periode(text):
    """Sortierschlüssel für Zeitangaben («Jan 26», «Q1 2026», «KW 12», «2026», «03.2026») oder None."""
    t = " ".join(str(text).lower().replace(".", " ").replace("'", " ").replace("/", " ").replace("-", " ").split())
    m = re.fullmatch(r"([a-zäöü]+)( (\d{2}|\d{4}))?", t)
    if m and m.group(1) in _MON:
        return (int(m.group(3) or 0) % 100, _MON[m.group(1)])
    m = re.fullmatch(r"(q|quartal )(\d)( (\d{2}|\d{4}))?|(\d)( quartal)( (\d{2}|\d{4}))?", t)
    if m:
        return (int(m.group(4) or m.group(8) or 0) % 100, int(m.group(2) or m.group(5)))
    m = re.fullmatch(r"(\d{4}) q ?(\d)", t)
    if m:
        return int(m.group(1)) % 100, int(m.group(2))
    m = re.fullmatch(r"(kw|woche|w) ?(\d{1,2})( (\d{2}|\d{4}))?", t)
    if m:
        return int(m.group(4) or 0) % 100, int(m.group(2))
    m = re.fullmatch(r"(\d{1,2}) (\d{4})", t)
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(2)) % 100, int(m.group(1))
    m = re.fullmatch(r"(\d{4}) (\d{1,2})", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return int(m.group(1)) % 100, int(m.group(2))
    m = re.fullmatch(r"(19[89]\d|20\d\d)( .{0,14})?", t)
    if m:
        return int(m.group(1)) % 100, 0
    return None


def _ist_zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _spalte_verstehen(name, zellen):
    """Art, Einheit und Zahlenformat einer Spalte aus Überschrift, Werten und Excel-Format."""
    voll = [z for z in zellen if z.wert not in (None, "")]
    s = Spalte(name)
    m = EINHEIT.search(name)
    s.einheit = m.group(1) if m else ""
    if not voll:
        return s
    if all(isinstance(z.wert, (dt.date, dt.time, dt.timedelta)) for z in voll):
        s.art = "datum"
        return s
    zahlen = [z for z in voll if _ist_zahl(z.wert)]
    if len(zahlen) < max(1, 0.75 * len(voll)):
        return s
    formate = {}
    for z in zahlen:
        formate[z.format] = formate.get(z.format, 0) + 1
    s.format = max(formate, key=formate.get)
    ganz = all(float(z.wert).is_integer() for z in zahlen)
    if "%" in s.format:
        s.art, s.einheit = "prozent", "%"
    elif NUMMER.search(name) and ganz:
        s.art = "nummer"
    elif ganz and s.format.lower() in ("general", "0", "standard") and all(1980 <= z.wert <= 2100 for z in zahlen) and (re.search(r"jahr|year", name, re.IGNORECASE) or len({z.wert for z in zahlen}) > 1):
        s.art = "jahr"
    elif ganz and len(zahlen) > 2 and s.format.lower() in ("general", "0", "standard") and all(len(str(int(abs(z.wert)))) >= 7 for z in zahlen) \
            and len({len(str(int(abs(z.wert)))) for z in zahlen}) <= 2 and len({z.wert for z in zahlen}) == len(zahlen) and not s.einheit and not ADDIERBAR.search(name):
        s.art = "nummer"
    else:
        s.art = "zahl"
        if not s.einheit:
            waehrung = re.search(r"CHF|EUR|USD|€|\$(?!\-)|Fr\.|Stk|kg|Std", "".join(x for a, x in _bausteine(_abschnitte(s.format)[0]) if a == "text"))
            s.einheit = waehrung.group(0) if waehrung else ""
        if s.einheit == "%":
            s.art = "prozent"
    if s.art in ("zahl", "prozent") and s.format.lower() in ("general", "standard", "@"):
        s.stellen = _stellen([z.wert for z in zahlen])
    s.addierbar = s.art == "zahl" and not KEIN_GELD.search(name) and bool(ADDIERBAR.search(name) or s.einheit or JAHR.search(name))
    return s


def zelle_text(z, s):
    """Angezeigter Text einer Zelle in ihrer Spalte (Format der Zelle, sonst einheitlich wie die Spalte)."""
    v = z.wert
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return "Ja" if v else "Nein"
    if isinstance(v, (dt.date, dt.time, dt.timedelta)):
        return datum_text(v, z.format)
    if not _ist_zahl(v):
        return " ".join(str(v).split()) if "\n" not in str(v) else "\n".join(" ".join(x.split()) for x in str(v).split("\n") if x.strip())
    if s.art in ("nummer", "jahr") and z.format.lower() in ("general", "standard", "@", "0"):
        return str(int(v)) if float(v).is_integer() else str(v)
    if z.format.lower() in ("general", "standard", "@"):
        t = tausend(v, s.stellen if s.art in ("zahl", "prozent") else (0 if float(v).is_integer() else 2))
        return t + "%" if s.art == "prozent" and s.einheit == "%" and "%" not in s.name else t
    return zahl_text(v, z.format)


# -----------------------------------------------------------------------------
#  Blatt -> Tabellen
# -----------------------------------------------------------------------------
def _leer(z):
    return z is None or z.wert is None or (isinstance(z.wert, str) and not z.wert.strip())


def _bloecke(raster):
    """Zeilenbereiche, getrennt durch leere Zeilen: [(von, bis)]"""
    aus, start = [], None
    for i, zeile in enumerate([*raster, []]):
        voll = any(not _leer(z) for z in zeile)
        if voll and start is None:
            start = i
        elif not voll and start is not None:
            aus.append((start, i))
            start = None
    return aus


def _kopf_moeglich(zeile, darunter):
    """Ist das eine Überschriftenzeile? Text (oder Jahreszahlen), alle verschieden, darunter sieht es anders aus."""
    voll = [z for z in zeile if not _leer(z)]
    if len(voll) < 2:
        return 0
    text = sum(1 for z in voll if isinstance(z.wert, str) or (_ist_zahl(z.wert) and 1980 <= z.wert <= 2100) or isinstance(z.wert, dt.date))
    if text < len(voll):
        return 0
    punkte = len(voll) + (2 if all(z.fett for z in voll) else 0)
    unten = [z for r in darunter[:6] for z in r if not _leer(z)]
    if any(_ist_zahl(z.wert) or isinstance(z.wert, dt.date) for z in unten) or (voll and all(z.fett for z in voll) and not all(z.fett for z in unten)):
        punkte += 3
    elif not unten:
        return 0
    if any(isinstance(z.wert, str) and len(z.wert) > 60 for z in voll):
        punkte -= 3
    return punkte


def _kopfzeile(zeilen):
    """Nummer der Überschriftenzeile oder None."""
    punkte = [_kopf_moeglich(r, zeilen[k + 1:]) for k, r in enumerate(zeilen[:8])]
    voll = [sum(not _leer(z) for z in r) for r in zeilen]
    if max(punkte) > 0:
        k = punkte.index(max(punkte))
        while k + 1 < len(punkte) and punkte[k + 1] > 0 and voll[k + 1] > voll[k]:       # darüber stehen nur Gruppen («2026», «2025»)
            k += 1
        return k
    erste = [z.wert for z in zeilen[0] if not _leer(z)]                                     # reine Texttabelle: erste Zeile, wenn sie passt
    if len(zeilen) > 2 and voll[0] == max(voll) and all(isinstance(w, str) and len(w) <= 40 for w in erste) and len(set(erste)) == len(erste) \
            and not any(str(z.wert).strip() in erste for r in zeilen[1:] for z in r if not _leer(z)):
        return 0
    return None


def _namen_eindeutig(namen):
    gesehen, aus = {}, []
    for i, n in enumerate(namen):
        n = " ".join(str(n).split()) or f"Spalte {i + 1}"
        gesehen[n] = gesehen.get(n, 0) + 1
        aus.append(n if gesehen[n] == 1 else f"{n} ({gesehen[n]})")
    return aus


def _kopftext(z):
    if _leer(z):
        return ""
    if isinstance(z.wert, dt.date):
        return datum_text(z.wert, z.format)
    return str(int(z.wert)) if _ist_zahl(z.wert) and float(z.wert).is_integer() else str(z.wert).strip()


def _block_lesen(blatt, zeilen, verbunden, versatz):
    """Einen Block (Liste von Zeilen mit Zelle) in Titel, Kopf, Daten und Notizen teilen."""
    titel, i = [], 0
    while i < len(zeilen) and sum(not _leer(z) for z in zeilen[i]) == 1 and len(zeilen) > i + 1:
        z = next(z for z in zeilen[i] if not _leer(z))
        if not isinstance(z.wert, str):
            break
        titel.append(z.wert.strip())
        i += 1
    rest = zeilen[i:]
    if not rest or max(sum(not _leer(z) for z in r) for r in rest) < 2:
        alles = [_kopftext(z) for r in zeilen for z in r if not _leer(z)]
        return Text(alles[0], blatt, alles[1:])
    breite = max(len(r) for r in rest)
    k = _kopfzeile(rest)
    rest = [r + [Zelle()] * (breite - len(r)) for r in rest]
    kopf = [""] * breite
    if k is not None:
        for r in range(k):                                       # was über dem Kopf steht: Gruppen («2026» über «Umsatz», «Menge») oder Titel
            oben = rest[r]
            if sum(not _leer(z) for z in oben) == 1:
                titel.append(_kopftext(next(z for z in oben if not _leer(z))))
                continue
            for c in range(breite):
                t = _kopftext(verbunden.get((versatz + i + r, c)) or oben[c])
                kopf[c] = f"{kopf[c]} {t}".strip()
        for c in range(breite):
            t = _kopftext(verbunden.get((versatz + i + k, c)) or rest[k][c])
            kopf[c] = t if not kopf[c] or kopf[c].lower() in t.lower() else (kopf[c] if t.lower() in kopf[c].lower() else f"{kopf[c]} {t}")
        daten = rest[k + 1:]
    else:
        daten = rest
    behalten = [c for c in range(breite) if kopf[c] or any(not _leer(r[c]) for r in daten)]
    behalten = [c for c in behalten if any(not _leer(r[c]) for r in daten)] or behalten
    notizen = []
    while len(daten) > 1 and sum(not _leer(z) for z in daten[-1]) == 1 and isinstance(next(z for z in daten[-1] if not _leer(z)).wert, str) \
            and len(behalten) > 1 and not SUMME.match(_kopftext(next(z for z in daten[-1] if not _leer(z)))):
        notizen.insert(0, _kopftext(next(z for z in daten.pop() if not _leer(z))))
    t = Tabelle(titel[0] if titel else "", blatt, notizen=[*titel[1:], *notizen])
    namen = _namen_eindeutig([kopf[c] for c in behalten])
    t.zeilen = [[r[c] for c in behalten] for r in daten]
    t.ohne_kopf = k is None
    _verstehen(t, namen)
    return t


def _verstehen(t, namen):
    """Spaltenarten, Summenzeilen und angezeigte Texte bestimmen."""
    t.arten = []
    for z in t.zeilen:
        voll = [x for x in z if not _leer(x)]
        erste = next((x for x in z if not _leer(x)), Zelle())
        if len(voll) == 1 and len(z) > 2 and isinstance(erste.wert, str) and not _leer(z[0]):
            t.arten.append("gruppe")
        elif isinstance(erste.wert, str) and SUMME.match(erste.wert) and len(voll) > 1:
            t.arten.append("summe")
        else:
            t.arten.append("")
    if t.arten and all(a == "gruppe" for a in t.arten):
        t.arten = [""] * len(t.arten)
    daten = t.daten()
    t.spalten = [_spalte_verstehen(n, [z[c] for z in daten]) for c, n in enumerate(namen)]
    # Letzte Zeile ohne Beschriftung, die genau die Summe ist
    if len(daten) > 2 and not t.arten[-1]:
        letzte, mass = t.zeilen[-1], [c for c, s in enumerate(t.spalten) if s.art == "zahl"]
        if mass and all(_leer(letzte[c]) for c, s in enumerate(t.spalten) if s.art not in ("zahl", "prozent")):
            if all(_ist_zahl(letzte[c].wert) and abs(sum(z[c].wert for z in daten[:-1] if _ist_zahl(z[c].wert)) - letzte[c].wert) < 0.02 + abs(letzte[c].wert) * 1e-6
                   for c in mass if not _leer(letzte[c])):
                t.arten[-1] = "summe"
                daten = t.daten()
                t.spalten = [_spalte_verstehen(n, [z[c] for z in daten]) for c, n in enumerate(namen)]
    fehler = 0
    for z in t.zeilen:
        for c, s in enumerate(t.spalten):
            if isinstance(z[c].wert, str) and re.fullmatch(r"#(DIV/0!|N/A|NV|NAME\?|REF!|BEZUG!|VALUE!|WERT!|NUM!|ZAHL!|NULL!)", z[c].wert):
                z[c] = Zelle(None, STRICH, z[c].format, ort=z[c].ort)
                fehler += 1
            else:
                z[c].text = zelle_text(z[c], s)
    if fehler:
        t.hinweise.append(f"{'1 Zelle enthält' if fehler == 1 else f'{fehler} Zellen enthalten'} einen Excel-Fehler (wie #DIV/0!) und {'steht' if fehler == 1 else 'stehen'} als «{STRICH}».")


def _fortsetzung(vorher, neu):
    """Gehört ein Block ohne eigene Überschrift noch zur Tabelle darüber (Leerzeile als Abstand)?"""
    return isinstance(vorher, Tabelle) and isinstance(neu, Tabelle) and getattr(neu, "ohne_kopf", False) and not neu.titel \
        and len(neu.spalten) == len(vorher.spalten) and all(a.art == b.art or "text" in (a.art, b.art) for a, b in zip(vorher.spalten, neu.spalten))


def _nebeneinander(zeilen):
    """Zwei Tabellen nebeneinander (leere Spalte dazwischen, beide mit Überschrift): Spaltenbereiche."""
    breite = max((len(r) for r in zeilen), default=0)
    voll = [any(c < len(r) and not _leer(r[c]) for r in zeilen) for c in range(breite)]
    teile, start = [], None
    for c in range(breite + 1):
        an = c < breite and voll[c]
        if an and start is None:
            start = c
        elif not an and start is not None:
            teile.append((start, c))
            start = None
    if len(teile) < 2 or any(b - a < 2 for a, b in teile):
        return [(0, breite)]
    for a, b in teile:
        stueck = [r[a:b] for r in zeilen if any(not _leer(z) for z in r[a:b])]
        if len(stueck) < 2 or not any(_kopf_moeglich(r, stueck[k + 1:]) > 4 for k, r in enumerate(stueck[:4])):
            return [(0, breite)]
    return teile


def _blatt_lesen(name, raster, verbunden):
    aus = []
    for von, bis in _bloecke(raster):
        for a, b in _nebeneinander(raster[von:bis]):
            zeilen = [r[a:b] for r in raster[von:bis]]
            zeilen_voll = [(i, r) for i, r in enumerate(zeilen) if any(not _leer(z) for z in r)]
            verb = {(i, c - a): z for (r, c), z in verbunden.items() for i in [r - von] if a <= c < b}
            teil = _block_lesen(name, [r for _, r in zeilen_voll], verb, 0)
            letzte = aus[-1] if aus else None
            if letzte is not None and _fortsetzung(letzte, teil):
                letzte.zeilen += teil.zeilen
                _verstehen(letzte, [s.name for s in letzte.spalten])
            elif isinstance(letzte, Text) and isinstance(teil, Tabelle) and len(letzte.punkte) <= 1:
                aus[-1] = teil                                  # Titelzeile, Leerzeile, Tabelle
                teil.notizen = [*letzte.punkte, *([teil.titel] if teil.titel else []), *teil.notizen]
                teil.titel = letzte.titel
            elif isinstance(letzte, Tabelle) and isinstance(teil, Text) and len(teil.punkte) <= 1:
                letzte.notizen += [teil.titel, *teil.punkte]
            else:
                aus.append(teil)
    return aus


def _raster_aus_excel(ws):
    """Sichtbare Zellen eines Blatts: (Zeilen mit Zelle, verbundene Zellen, Anzahl ausgeblendeter Zeilen/Spalten)."""
    from openpyxl.utils import get_column_letter
    spalten_weg = set()
    for buchstabe, d in ws.column_dimensions.items():
        if d.hidden:
            spalten_weg |= set(range(d.min or 0, (d.max or 0) + 1)) if d.min else {ws[f"{buchstabe}1"].column}
    zeilen_weg = {r for r, d in ws.row_dimensions.items() if d.hidden}
    spalten = [c for c in range(1, (ws.max_column or 0) + 1) if c not in spalten_weg]
    raster, nummer = [], {}
    n_weg = 0
    for r, zeile in enumerate(ws.iter_rows(), 1):
        if r in zeilen_weg:
            n_weg += any(z.value not in (None, "") for z in zeile)
            continue
        nummer[r] = len(raster)
        raster.append([Zelle(z.value if not isinstance(z.value, str) or z.value.strip() else None, "", z.number_format or "General",
                             bool(z.font and z.font.b), z.coordinate) if z.value is not None else Zelle() for z in (zeile[c - 1] for c in spalten if c <= len(zeile))])
    platz = {c: i for i, c in enumerate(spalten)}
    verbunden = {}
    for bereich in ws.merged_cells.ranges:
        if bereich.min_row not in nummer or bereich.min_col not in platz:
            continue
        haupt = raster[nummer[bereich.min_row]][platz[bereich.min_col]]
        for r in range(bereich.min_row, bereich.max_row + 1):
            for c in range(bereich.min_col, bereich.max_col + 1):
                if r in nummer and c in platz:
                    verbunden[(nummer[r], platz[c])] = haupt
    leer_weg = sum(1 for c in spalten_weg if c <= (ws.max_column or 0) and any(ws[f"{get_column_letter(c)}{r}"].value not in (None, "") for r in range(1, min(ws.max_row or 1, 40) + 1)))
    return raster, verbunden, n_weg, leer_weg


def _formeln_ohne_wert(inhalt, blatt):
    """Formeln, für die in der Datei kein Ergebnis gespeichert ist (Datei nie in Excel gespeichert)."""
    from openpyxl import load_workbook
    offen = 0
    f, w = load_workbook(io.BytesIO(inhalt), read_only=True), load_workbook(io.BytesIO(inhalt), read_only=True, data_only=True)
    if blatt in f.sheetnames:
        for a, b in zip(f[blatt].iter_rows(values_only=True), w[blatt].iter_rows(values_only=True)):
            offen += sum(1 for x, y in zip(a, b) if isinstance(x, str) and x.startswith("=") and y is None)
    f.close()
    w.close()
    return offen


def aus_excel(name, inhalt):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(inhalt), data_only=True)
    aus, hinweise = [], []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            hinweise.append(f"Das ausgeblendete Blatt «{ws.title}» habe ich weggelassen.")
            continue
        raster, verbunden, zeilen_weg, spalten_weg = _raster_aus_excel(ws)
        teile = _blatt_lesen(ws.title, raster, verbunden)
        if zeilen_weg:
            hinweise.append(f"Blatt «{ws.title}»: {'1 ausgeblendete Zeile' if zeilen_weg == 1 else f'{zeilen_weg} ausgeblendete Zeilen'} weggelassen.")
        if spalten_weg:
            hinweise.append(f"Blatt «{ws.title}»: {'1 ausgeblendete Spalte' if spalten_weg == 1 else f'{spalten_weg} ausgeblendete Spalten'} weggelassen.")
        if len(inhalt) < 4_000_000 and (not teile or any(isinstance(t, Tabelle) and any(_leer(c) for z in t.daten() for c in z) for t in teile)):
            offen = _formeln_ohne_wert(inhalt, ws.title)
            if offen:
                hinweise.append(f"Blatt «{ws.title}»: {'1 Formel hat' if offen == 1 else f'{offen} Formeln haben'} kein gespeichertes Ergebnis. Öffne die Datei einmal in Excel und speichere sie, dann stimmen die Zahlen.")
        aus += teile
    return aus, hinweise


# -----------------------------------------------------------------------------
#  Text -> Zellen (CSV, Zwischenablage)
# -----------------------------------------------------------------------------
_DATUM = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})$|(\d{4})-(\d{2})-(\d{2})$")
_GELD = re.compile(r"^(CHF|EUR|USD|Fr\.|€|\$)\s*|\s*(CHF|EUR|USD|Fr\.|€|\$|Stk\.?|kg)$", re.IGNORECASE)


def zelle_aus_text(t):
    """«1'234.50», «12,5 %», «CHF 80.–», «08.12.2026» -> Zelle mit genauem Wert; der Text bleibt, wie er war."""
    from tabelle_einfuegen import zahl
    t = " ".join((t or "").split())
    if not t:
        return Zelle()
    m = _DATUM.match(t)
    if m:
        try:
            if m.group(4):
                return Zelle(dt.date(int(m.group(4)), int(m.group(5)), int(m.group(6))), t, "dd.mm.yyyy")
            jahr = int(m.group(3))
            return Zelle(dt.date(jahr + 2000 if jahr < 100 else jahr, int(m.group(2)), int(m.group(1))), t, "dd.mm.yyyy")
        except ValueError:
            pass
    roh = t.replace(MINUS, "-").replace(STRICH, "-")
    prozent = roh.endswith("%")
    rest = re.sub(r"\.-+$", "", _GELD.sub("", roh.rstrip("% ")).strip())
    v = zahl(rest)
    if v is None:
        return Zelle(t, t)
    nach = len(re.split(r"[.,]", rest)[-1]) if re.search(r"[.,]\d+$", rest) and not re.search(r"[.,]\d{3}$", rest) else 0
    w = _GELD.search(roh)
    einheit = (w.group(1) or w.group(2)) if w else ""
    gruppen = re.search(r"\d['’ ]\d{3}", rest) or nach == 2
    code = ("#,##0" if gruppen else "0") + ("." + "0" * nach if nach else "") + ("%" if prozent else "")
    if not gruppen and not nach and not prozent and not einheit:
        code = "General"
    if einheit:
        code = f'"{einheit}" {code}' if w.group(1) else f'{code} "{einheit}"'
    v = v / 100 if prozent else v
    return Zelle(int(v) if not prozent and float(v).is_integer() and not nach else v, t, code)


def aus_zeilen(zeilen, titel="", blatt=""):
    """Zeilen aus Texten (CSV, eingefügt) -> Tabellen."""
    raster = [[zelle_aus_text(x) for x in z] for z in zeilen]
    teile = _blatt_lesen(blatt or titel or "Tabelle", raster, {})
    if titel and len(teile) == 1 and isinstance(teile[0], Tabelle) and not teile[0].titel:
        teile[0].titel = titel
    return teile


def aus_csv(name, inhalt):
    for kodierung in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = inhalt.decode(kodierung)
            break
        except UnicodeDecodeError:
            continue
    probe = "\n".join(text.splitlines()[:20])
    trenner = max(";\t,|", key=probe.count)
    return aus_zeilen(list(csv.reader(io.StringIO(text), delimiter=trenner)), blatt=re.sub(r"\.[^.]+$", "", name)), []


def lesen(name, inhalt):
    """-> (Liste von Tabelle/Text, Hinweise). Wirft kern.LeseFehler mit einem verständlichen Satz."""
    try:
        teile, hinweise = aus_csv(name, inhalt) if name.lower().endswith((".csv", ".txt")) else aus_excel(name, inhalt)
    except Exception as f:  # noqa: BLE001 – kaputt, geschützt oder altes Format
        raise kern.lesefehler(name, inhalt, f) from f
    if not teile:
        raise kern.LeseFehler("In der Datei stehen keine Daten.")
    for t in teile:
        if isinstance(t, Tabelle):
            hinweise += [f"«{t.titel or t.blatt}»: {h}" for h in t.hinweise]
            if getattr(t, "ohne_kopf", False):
                hinweise.append(f"Blatt «{t.blatt}»: Ich habe keine Überschriften gefunden, die Spalten heissen darum «Spalte 1», «Spalte 2» …")
    return teile, hinweise
