"""
pdf_tabelle.py – Tabellen aus PDFs lesen, über beliebig viele Seiten (ohne KI, ohne Oberfläche testbar)

Versteht
  - Tabellen mit und ohne Linien; Kopfzeile auf jeder Seite oder nur auf der ersten; auch ganz ohne Kopfzeile
  - mehrzeilige Kopfzeilen («Ihr Preis / netto CHF») und mehrzeilige Artikel (oben oder mittig ausgerichtet)
  - breite Tabellen, die beim Drucken auf mehrere Seiten nebeneinander verteilt wurden (Seiten 1–6 links, 7–12 rechts)
  - zwei Artikelblöcke nebeneinander auf einer Seite; mehrere Tabellen mit verschiedenen Spalten im gleichen PDF
  - quer gedruckte und eingescannte Seiten (Texterkennung von Windows, siehe mpt.py)

So geht es: Wörter mit ihren Positionen -> Zeilen -> Kopfzeile(n) -> Spaltengrenzen (Linien, leere Streifen, Kanten)
-> Artikelzeilen. Gerechnet wird immer über alle Seiten einer Tabelle zusammen, nicht Seite für Seite.
Was eine Überschrift bedeutet, weiss dieses Modul nicht: dafür gibt der Aufrufer die Funktion `kennt` mit
(Überschrift -> Zielspalte oder None).
"""

import hashlib
import io
import logging
import pickle
import re
import statistics
import threading
from collections import Counter, OrderedDict

import pdfium
from faul import Faul

np, pdfplumber, extract_words = Faul("numpy"), Faul("pdfplumber"), Faul("pdfplumber.utils", "extract_words")

logging.getLogger("pdfminer").setLevel(logging.ERROR)          # sonst Warnungen zu Schriften im schwarzen Fenster

PREIS_ARTEN = {"Einkaufspreis", "UVP", "Bruttopreis", "Nettobetrag"}
NUMMER_ARTEN = {"Artikelnummer", "Herstellernummer", "EAN", "E-Nr"}
WAEHRUNG = r"(?:CHF|EUR|USD|SFr\.?|Fr\.?|€|\$)"
PREIS = re.compile(rf"^{WAEHRUNG}?\s*-?\d{{1,3}}(?:['’  .,]?\d{{3}})*(?:[.,]\d{{1,4}}|[.,]\s?[-–—]{{1,2}})?\s*{WAEHRUNG}?$", re.I)
PREIS_SICHER = re.compile(rf"(?:\d[.,]\d{{2,4}}\s*{WAEHRUNG}?$)|(?:[.,]\s?[-–—]{{1,2}}$)|{WAEHRUNG}", re.I)
SUMME = re.compile(r"(?i)\b(übertrag|uebertrag|zwischensumme|summe|total|gesamtbetrag|warenwert|mwst|mehrwertsteuer|"
                   r"rundung\w*|versandkosten|porto)\b")


def ist_preis(t):
    """«1'234.50», «CHF 12.90», «12.–» – nicht «125» oder «2026»."""
    t = (t or "").strip()
    return bool(PREIS.match(t) and PREIS_SICHER.search(t))


def ist_ean(t):
    z = re.sub(r"[ \-]", "", t or "")
    if not re.fullmatch(r"\d{8}|\d{12,14}", z):
        return False
    return sum(int(c) * (1 if i % 2 else 3) for i, c in enumerate(reversed(z[:-1]))) % 10 == (10 - int(z[-1])) % 10


def ist_nummer(t):
    """Sieht aus wie eine Artikelnummer: ein Wort mit mindestens zwei Ziffern, kein Preis."""
    t = (t or "").strip()
    return 3 <= len(t) <= 30 and t.count(" ") <= 1 and len(re.findall(r"\d", t)) >= 2 and not ist_preis(t) \
        and not re.fullmatch(r"\d{1,2}[.:]\d{1,2}([.:]\d{2,4})?", t)


# -----------------------------------------------------------------------------
#  1. Seiten -> Wörter mit Position
# -----------------------------------------------------------------------------
def _drehen(zeichen, kanten, breite, hoehe):
    """Quer gezeichneter Text: Seite im Kopf drehen, damit Zeilen wieder waagrecht sind."""
    hoch = sum(1 for c in zeichen if not c.get("upright", True) and c["matrix"][1] > 0)
    runter = sum(1 for c in zeichen if not c.get("upright", True) and c["matrix"][1] < 0)
    nach_oben = hoch >= runter

    def punkt(o):
        if nach_oben:                      # Text läuft von unten nach oben
            return hoehe - o["bottom"], hoehe - o["top"], o["x0"], o["x1"]
        return o["top"], o["bottom"], breite - o["x1"], breite - o["x0"]
    neu = []
    for c in zeichen:
        if c.get("upright", True):
            continue
        x0, x1, oben, unten = punkt(c)
        neu.append({**c, "x0": x0, "x1": x1, "top": oben, "bottom": unten, "doctop": oben, "upright": True})
    kanten = [{"x0": a, "x1": b, "top": c, "bottom": d} for a, b, c, d in map(punkt, kanten)]
    return neu, kanten, hoehe, breite


def _leerzeichen(zeichen):
    """Breite eines Leerzeichens pro Schrift, im Verhältnis zur Schriftgrösse (Helvetica 0.28, Courier 0.6)."""
    breiten = {}
    for c in zeichen:
        g = c.get("size") or 0
        if g > 1:
            b = breiten.setdefault(c["fontname"], ([], []))
            (b[0] if c["text"] == " " else b[1]).append(round((c["x1"] - c["x0"]) / g, 3))
    erg = {}
    for schrift, (leer, rest) in breiten.items():
        if leer:
            erg[schrift] = min(0.7, max(0.2, statistics.median(leer)))
        elif len(rest) >= 20 and max(rest) - min(rest) < 0.02:      # alle Zeichen gleich breit
            erg[schrift] = min(0.7, statistics.median(rest))
    return erg


def _woerter(zeichen):
    """Zeichen -> Wörter. Trennt an Leerzeichen und an Lücken ab 0.15 em (manche PDFs haben keine Leerzeichen)."""
    if not zeichen:
        return []
    leer = _leerzeichen(zeichen)
    wahl = dict(x_tolerance_ratio=0.15, y_tolerance=2, keep_blank_chars=False, return_chars=True)
    ws = extract_words(zeichen, **wahl)
    # In der Reihenfolge des PDFs gelesen mischen sich überlappende Texte (abgeschnittene Zellen) nicht
    fluss = extract_words(zeichen, use_text_flow=True, **wahl)
    if len(fluss) <= 1.25 * len(ws):
        ws = fluss
    einzeln = sum(1 for w in ws if len(w["text"]) == 1)
    if len(ws) > 20 and einzeln > 0.6 * len(ws):               # gesperrt gesetzt: «A r t i k e l»
        ws = extract_words(zeichen, x_tolerance=3, y_tolerance=2, keep_blank_chars=False, return_chars=True)
    erg = []
    for nr, w in enumerate(ws):
        if re.fullmatch(r"[.…_]{4,}", w["text"]):               # Punkte zum Preis hin ……
            continue
        c = w["chars"]
        erg.append({"text": w["text"], "nr": nr, "x0": w["x0"], "x1": w["x1"], "top": w["top"], "bottom": w["bottom"],
                    # nur das Nötige: die vollen Angaben zu jedem Zeichen brauchen bei langen Listen sehr viel Speicher
                    "chars": [{"text": x["text"], "x0": x["x0"], "x1": x["x1"]} for x in c] if len(c) == len(w["text"]) else None,
                    "fett": "bold" in c[0]["fontname"].lower(),
                    "gr": c[0].get("size") or w["bottom"] - w["top"],
                    "leer": leer.get(c[0]["fontname"], 0.28) * (c[0].get("size") or w["bottom"] - w["top"])})
    return erg


def _seite_lesen(seite):
    zeichen = seite.chars
    if len(zeichen) > 40:                                       # doppelt gezeichneter Text («fett» durch Versatz)
        doppelt = Counter((c["text"], round(c["x0"]), round(c["top"])) for c in zeichen if c["text"].strip())
        if sum(1 for n in doppelt.values() if n > 1) > 0.2 * len(doppelt):
            zeichen = seite.dedupe_chars(tolerance=1.5).chars
    breite, hoehe = float(seite.width), float(seite.height)
    kanten = [{k: e[k] for k in ("x0", "x1", "top", "bottom")} for e in seite.edges]
    sichtbar = [c for c in zeichen if c["text"].strip()]
    # Schrift ohne Zuordnung zu Buchstaben: «(cid:12)(cid:7)» – das kann nur die Texterkennung lesen
    unlesbar = sum(1 for c in sichtbar if c["text"].startswith("(cid:")) > 0.3 * max(1, len(sichtbar))
    if sum(1 for c in sichtbar if not c.get("upright", True)) > 0.6 * max(1, len(sichtbar)):
        zeichen, kanten, breite, hoehe = _drehen(zeichen, kanten, breite, hoehe)
    else:
        zeichen = [c for c in zeichen if c.get("upright", True)]
    return {"woerter": _woerter(zeichen), "kanten": kanten, "breite": breite, "hoehe": hoehe,
            "zeichen": 0 if unlesbar else len(sichtbar), "bilder": len(seite.images) + unlesbar}


def _seite_erkennen(pdf_bytes, nr, ocr):
    """Eingescannte Seite: als Bild zeichnen und die Texterkennung lesen lassen."""
    with pdfium.dokument(pdf_bytes) as dok:
        s = dok[nr]
        breite, hoehe = s.get_size()
        massstab = min(300 / 72, 4000 / max(breite, hoehe))
        bild = s.render(scale=massstab).to_pil().convert("L")
    puffer = io.BytesIO()
    bild.save(puffer, "PNG")
    woerter = []
    for text, x0, y0, x1, y1 in ocr(puffer.getvalue()):
        text = text.strip("|_[]{}") if len(text) > 1 else ("" if text in "|_[]{}" else text)
        if text:
            woerter.append({"text": text, "x0": x0 / massstab, "x1": x1 / massstab, "top": y0 / massstab,
                            "bottom": y1 / massstab, "chars": None, "fett": False, "gr": 1.35 * (y1 - y0) / massstab})
    return {"woerter": woerter, "kanten": [], "breite": breite, "hoehe": hoehe, "zeichen": 0, "bilder": 1, "ocr": True}


_GELESEN = OrderedDict()                                         # Prüfsumme -> gelesene Seiten (gepackt): dieselbe Datei nicht zweimal zerlegen
_GELESEN_SCHLOSS = threading.Lock()


def seiten_lesen(pdf_bytes, fortschritt=None, ocr=None):
    """Alle Seiten: [{woerter, kanten, breite, hoehe, text, ocr}]. `ocr(png) -> [(text, x0, y0, x1, y1)]`. Zuletzt gelesene PDFs sind sofort da."""
    schluessel = (hashlib.md5(pdf_bytes).hexdigest(), ocr is not None)
    with _GELESEN_SCHLOSS:
        gepackt = _GELESEN.get(schluessel)
    if gepackt is not None:
        return pickle.loads(gepackt), None
    seiten, fehler = _seiten_lesen(pdf_bytes, fortschritt, ocr)
    if not fehler:
        with _GELESEN_SCHLOSS:
            _GELESEN[schluessel] = pickle.dumps(seiten, pickle.HIGHEST_PROTOCOL)
            while len(_GELESEN) > 6 or len(_GELESEN) > 1 and sum(map(len, _GELESEN.values())) > 80e6:
                _GELESEN.popitem(last=False)
    return seiten, fehler


def _seiten_lesen(pdf_bytes, fortschritt, ocr):
    seiten, fehler = [], None
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        n = len(pdf.pages)
        for i, p in enumerate(pdf.pages):
            if fortschritt:
                fortschritt(i, n)
            s = _seite_lesen(p)
            if s["zeichen"] < 15 and s["bilder"]:
                s["bildseite"] = True
                if ocr and not fehler:
                    try:
                        s = {**_seite_erkennen(pdf_bytes, i, ocr), "bildseite": True}
                    except Exception as f:  # noqa: BLE001 – keine Texterkennung: Seite bleibt leer, Aufrufer meldet es
                        fehler = str(f)
            s["nr"] = i + 1
            s["zeilen"] = _zeilen(s["woerter"], i + 1)
            s["text"] = "\n".join(" ".join(w["text"] for w in z["woerter"]) for z in s["zeilen"])
            seiten.append(s)
            p.close()
    return seiten, fehler


def _zeilen(woerter, seite):
    """Wörter auf gleicher Höhe -> Textzeilen."""
    zeilen = []
    for nr, w in enumerate(woerter):
        w.setdefault("nr", nr)
    for w in sorted(woerter, key=lambda w: (w["top"] + w["bottom"]) / 2):
        mitte, h = (w["top"] + w["bottom"]) / 2, w["bottom"] - w["top"]
        passt = None
        for z in reversed(zeilen[-3:]):
            if abs(z["mitte"] - mitte) <= 0.38 * min(h, z["h"]):
                passt = z
                break
        if passt:
            passt["woerter"].append(w)
        else:
            zeilen.append({"mitte": mitte, "h": h, "woerter": [w], "seite": seite})
    for z in zeilen:
        z["woerter"].sort(key=lambda w: w["x0"])
        z["top"], z["bottom"] = min(w["top"] for w in z["woerter"]), max(w["bottom"] for w in z["woerter"])
        z["h"] = statistics.median(w["bottom"] - w["top"] for w in z["woerter"])
        z["mitte"] = statistics.median((w["top"] + w["bottom"]) / 2 for w in z["woerter"])
    zeilen.sort(key=lambda z: z["mitte"])
    return zeilen


def _text(zeile):
    return " ".join(w["text"] for w in zeile["woerter"])


# -----------------------------------------------------------------------------
#  2. Seitenköpfe und Fusszeilen weglassen
# -----------------------------------------------------------------------------
FUSSZEILE = re.compile(r"(?i)\b(?:seite|page|pagina|blatt)\s*\d{1,4}\b|\bwww\.|[\w.-]+@[\w-]+\.\w|\b(?:tel|telefon|phone|fax)\b\.?\s*[:+\d(]|\biban\b|"
                       r"\bche-\d|\b(?:mwst|uid)[- ]?nr")


def _fussblock_weg(s):
    """Fusszeile an ihrem Inhalt erkennen («Muster AG, www.muster.ch   Seite 1») – nötig bei Listen mit nur einer Seite.
    Nur der unterste Block, der durch einen Abstand von der Tabelle getrennt ist und weder Preis noch EAN enthält."""
    zeilen = s["zeilen"]
    k = len(zeilen) - 1
    while k > 0 and zeilen[k]["mitte"] - zeilen[k - 1]["mitte"] <= 1.6 * zeilen[k]["h"]:
        k -= 1
    block = zeilen[k:]
    if k > 2 and len(block) <= 5 and block[0]["mitte"] > 0.8 * s["hoehe"] and any(FUSSZEILE.search(_text(z)) for z in block) \
            and not any(ist_ean(w["text"]) or ist_preis(w["text"]) for z in block for w in z["woerter"]):
        s["zeilen"] = zeilen[:k]


def _raender_weg(seiten, kennt):
    """Zeilen, die auf den meisten Seiten am Rand gleich vorkommen (Firmenadresse, «Seite 3 von 9»).
    Geht von aussen nach innen; was nah an der Tabelle steht und kurz ist, bleibt (zweite Zeile einer Bezeichnung)."""
    if len(seiten) < 2:
        for s in seiten:
            _fussblock_weg(s)
        return

    def schluessel(z):
        return re.sub(r"\d+", "#", re.sub(r"\s+", " ", _text(z))).strip().lower()
    vorkommen, genau = Counter(), Counter()                     # grob (12 Punkte) und auf den Punkt genaue Höhe
    for s in seiten:
        genau.update({(schluessel(z), round(z["mitte"])) for z in s["zeilen"]})
        s["_kopf"] = {i for k in _koepfe(s["zeilen"][:25], kennt) for i in range(k["von"], k["bis"] + 1)}
        vorkommen.update({(schluessel(z), round(z["mitte"] / 12)) for i, z in enumerate(s["zeilen"]) if i not in s["_kopf"]
                          and (z["mitte"] < 0.2 * s["hoehe"] or z["mitte"] > 0.82 * s["hoehe"])})
    grenze = max(2, 0.5 * len(seiten))
    for s in seiten:
        zeilen, kopf = s["zeilen"], s.pop("_kopf")

        def weg(i):
            z, k = zeilen[i], schluessel(zeilen[i])
            if i in kopf or any(ist_ean(w["text"]) for w in z["woerter"]) or all(kennt(c["name"], True) for c in _zellen(z["woerter"])):
                return False                                    # auch eine einzelne Überschrift («Bezeichnung») bleibt
            if re.fullmatch(r"(seite |page |s\. ?)?#( ?(/|von|of) ?#)?", k) and max((len(x) for x in re.findall(r"\d+", _text(z))), default=0) <= 4:
                return True
            return (len(re.findall(r"[a-zäöü]", k)) >= 3 or re.search(r"#[./:]", k)) and max(vorkommen.get((k, round(z["mitte"] / 12) + d), 0) for d in (-1, 0, 1)) >= grenze

        def rand(reihenfolge):
            block = []
            for i in reihenfolge:
                if not weg(i):
                    break
                block.append(i)
            while block:                                        # ganz innen: Abstand oder genug Text, sonst gehört es zur Tabelle
                i = block[-1]
                innen = i + (1 if reihenfolge[0] == 0 else -1)
                if not 0 <= innen < len(zeilen):
                    break
                abstand, k = abs(zeilen[innen]["mitte"] - zeilen[i]["mitte"]), schluessel(zeilen[i])
                gleich_hoch = max(genau.get((k, round(zeilen[i]["mitte"]) + d), 0) for d in (-1, 0, 1)) >= grenze
                if abstand >= 1.45 * zeilen[i]["h"] or gleich_hoch and len(re.sub(r"[^A-Za-zÄÖÜäöü]", "", k)) >= 15:
                    break
                block.pop()
            return block
        n = len(zeilen)
        fort = set(rand(range(n)) + rand(range(n - 1, -1, -1))) if n > 3 else set()
        s["zeilen"] = [z for i, z in enumerate(zeilen) if i not in fort]
        _fussblock_weg(s)


# -----------------------------------------------------------------------------
#  3. Breite Tabellen: Seiten nebeneinander legen
# -----------------------------------------------------------------------------
def _kanten_profil(zeilen):
    """Häufige linke und rechte Textkanten einer Seite (Fingerabdruck der Spalten): {(art, x): Anteil der Zeilen}."""
    links, rechts = Counter(), Counter()
    for z in zeilen:
        links.update({round(w["x0"]) for w in z["woerter"]})
        rechts.update({round(w["x1"]) for w in z["woerter"]})
    ab, n = max(2, 0.25 * len(zeilen)), max(1, len(zeilen))
    return {(art, x): m / n for art, kanten in (("l", links), ("r", rechts)) for x, m in kanten.items() if m >= ab}


def _aehnlich(a, b):
    if not a or not b:
        return 0
    treffer = sum(1 for art, x in a if any((art, x + d) in b for d in (-1, 0, 1)))
    return min(1, 2 * treffer / (len(a) + len(b)))


def _anteil(a, b):
    """Anteil der Kanten von a, die auch b hat."""
    return sum(1 for art, x in a if any((art, x + d) in b for d in (-1, 0, 1))) / len(a) if a else 0


def _ab_zweiter_spalte(profil):
    """Kanten ohne die erste Spalte: Jede Seite beginnt am gleichen linken Rand, das beweist nichts."""
    links = sorted(x for art, x in profil if art == "l")
    zweite = next((x for x in links if x > links[0] + 3), None)
    return {(art, x): v for (art, x), v in profil.items() if x >= zweite - 1} if zweite is not None else {}


def _gleiche_spalten(a, b):
    """Zwei Seiten derselben Liste? Verglichen werden die Kanten, die in den meisten Zeilen vorkommen (Anfang der Nummern, Ende der
    Preise); die Wortanfänge in den Texten sind auf jeder Seite andere."""
    a2, b2 = _ab_zweiter_spalte(a), _ab_zweiter_spalte(b)
    if min(len(a2), len(b2)) >= 2:
        a, b = a2, b2
    sa, sb = ({k for k, v in p.items() if v >= 0.8} or {k for k, v in p.items() if v >= 0.6} or set(p) for p in (a, b))
    x, y = _anteil(sa, b), _anteil(sb, a)
    if min(len(sa), len(sb)) < 2:                               # nur eine Spalte («Bemerkung»): sagt wenig aus
        return x == y == 1
    return min(x, y) >= 0.6


def _hoehen(seite):
    return np.sort([_wortmitte(w) for z in seite["zeilen"] for w in z["woerter"]])


def _auf_hoehe(zeile, hoehen, versatz=0):
    """Hat die Zeile ein Wort genau auf einer dieser Höhen?"""
    def passt(m):
        i = int(np.searchsorted(hoehen, m))
        return any(0 <= j < len(hoehen) and abs(hoehen[j] - m) <= 1.3 for j in (i - 1, i))
    return any(passt(_wortmitte(w) - versatz) for w in zeile["woerter"])


def _treffer_hoehen(a, b):
    """Wie viele Zeilen der kürzeren Seite haben ein Wort genau auf der Höhe eines Wortes der anderen? Rückgabe
    (treffer, anzahl, versatz): Sind die Zellen anders ausgerichtet (oben statt unten), stehen einzeilige um `versatz` tiefer."""
    tausch = len(b["zeilen"]) > len(a["zeilen"])
    if tausch:
        a, b = b, a
    hoehen = _hoehen(a)
    if not len(hoehen):
        return 0, 0, 0
    genau = [_auf_hoehe(z, hoehen) for z in b["zeilen"]]
    n, t, v = len(genau), sum(genau), 0
    if n >= 4 and t < 0.7 * n and n >= 0.7 * len(a["zeilen"]):
        # umbrochene Zellen passen ohne Versatz, einzeilige mit
        t2, v2 = max(((sum(g or _auf_hoehe(z, hoehen, x) for g, z in zip(genau, b["zeilen"])), x) for x in (2, -2, 3, -3, 4, -4)),
                     key=lambda p: (p[0], -abs(p[1])))
        if t2 >= 0.9 * n:                                       # nur wenn es dann wirklich fast überall passt
            t, v = t2, v2
    return t, n, -v if tausch else v


def _wortmitte(w):
    return (w["top"] + w["bottom"]) / 2


def _gleicher_kopf(a, b):
    """Beide Seiten beginnen mit denselben Überschriften: Sie gehören untereinander, nicht nebeneinander."""
    x, y = ([(w["text"], round(w["x0"])) for w in s["zeilen"][0]["woerter"]] if s["zeilen"] else [] for s in (a, b))
    return len(x) >= 2 and x == y and not any(re.search(r"\d", t) for t, _ in x)


def _gleiche_titelspalte(a, b):
    """Excel wiederholt auf Wunsch die erste Spalte auf jeder Seite: gleiche Texte links auf gleicher Höhe."""
    links = {round(_wortmitte(z["woerter"][0])): z["woerter"][0] for z in a["zeilen"]}
    gleich = gesamt = 0
    for z in b["zeilen"]:
        w = next((links[m] for m in (round(_wortmitte(z["woerter"][0])) + d for d in (0, -1, 1)) if m in links), None)
        if w is not None:
            gesamt += 1
            gleich += w["text"] == z["woerter"][0]["text"] and abs(w["x0"] - z["woerter"][0]["x0"]) <= 1.5
    return gesamt >= 4 and gleich >= 0.7 * gesamt


def _nebeneinander(seiten, kennt):
    """Druckt Excel eine breite Tabelle, kommen zuerst alle Zeilen mit den linken Spalten und danach die Seiten mit den
    rechten (oder abwechselnd). Erkennt das und setzt die Seiten wieder zusammen. Rückgabe: (seiten, teile)."""
    n = len(seiten)
    if n < 2:
        return seiten, 1
    # Kanten der Artikelzeilen; umbrochene Texte dazwischen würden sie sonst verdecken
    profile = [_kanten_profil(m if len(m := [z for z in s["zeilen"] if _artikelartig(z)]) >= 2 else s["zeilen"]) for s in seiten]
    ueblich = statistics.median(len(s["zeilen"]) for s in seiten)

    def arten(s):
        k = _kopf_beste(s["zeilen"][:14], kennt)
        return {kennt(z["name"]) or z["name"] for z in k["zellen"]} if k else set()

    def pruefen(gruppen):
        """Güte einer Anordnung (0 = passt nicht)."""
        treffer = gesamt = ungleich = 0
        gleich = {}
        for g in gruppen:
            for q in g[1:]:
                t, m, _ = _treffer_hoehen(seiten[g[0]], seiten[q])
                if m >= 4 and t < 0.7 * m:
                    return 0
                treffer, gesamt = treffer + t, gesamt + m
                ungleich += min(len(seiten[g[0]]["zeilen"]), len(seiten[q]["zeilen"])) < 0.5 * max(len(seiten[g[0]]["zeilen"]), len(seiten[q]["zeilen"]))
            for i, p in enumerate(g):                           # gleiche Spalten: normale Fortsetzung der Liste
                for j, q in enumerate(g[i + 1:], i + 1):
                    if _gleicher_kopf(seiten[p], seiten[q]):
                        return 0
                    zeilen = min(len(seiten[p]["zeilen"]), len(seiten[q]["zeilen"]))
                    if zeilen >= 4:
                        e = gleich.setdefault((i, j), [0, 0])
                        e[1] += zeilen
                        e[0] += zeilen * (_gleiche_spalten(profile[p], profile[q]) and not _gleiche_titelspalte(seiten[p], seiten[q]))
        if any(g >= 0.5 * n for g, n in gleich.values()):       # volle Seiten zählen mehr als die letzte, halb leere
            return 0
        if gesamt < 6 or treffer < 0.88 * gesamt:
            return 0
        for j in range(len(gruppen[0])):                        # untereinander müssen die Spalten gleich bleiben
            for g, h in zip(gruppen, gruppen[1:]):
                if j < min(len(g), len(h)) and min(len(seiten[g[j]]["zeilen"]), len(seiten[h[j]]["zeilen"])) >= 4 \
                        and max(_anteil(profile[g[j]], profile[h[j]]), _anteil(profile[h[j]], profile[g[j]])) < 0.5:
                    return 0
        erste = gruppen[0]
        titel = _gleiche_titelspalte(seiten[erste[0]], seiten[erste[1]])
        links, rechts = arten(seiten[erste[0]]), arten(seiten[erste[1]])
        if not titel and links & NUMMER_ARTEN and rechts & (NUMMER_ARTEN - {"EAN"}) and links & PREIS_ARTEN and rechts & PREIS_ARTEN:
            return 0                                            # zwei eigenständige Tabellen
        # nebeneinander liegende Seiten haben gleich viele Zeilen (ausser bei einer fast leeren Spalte)
        return treffer / gesamt + 0.001 * treffer - 0.1 * ungleich / sum(len(g) - 1 for g in gruppen)

    beste = (0, None, None, None)
    for vorne in range(0, min(3, n - 1)):
        for hinten in range(0, min(4, n - vorne - 1)):
            if hinten and any(len(s["zeilen"]) > 0.35 * ueblich for s in seiten[n - hinten:]) and hinten > 1:
                continue                                        # nur eine Schlussseite oder fast leere Seiten auslassen
            m = n - vorne - hinten
            for w in range(2, min(8, m) + 1):
                k = -(-m // w)                                  # ganz leere Seiten druckt Excel nicht: Die letzte kann fehlen
                fehlt = k * w - m
                if fehlt > 1 or fehlt and k < 3:                # dann aber nur, wenn zwei ganze Reihen es belegen
                    continue
                for gruppen in ([[vorne + i + j * k for j in range(w) if i + j * k < m] for i in range(k)],
                                [[vorne + i * w + j for j in range(w) if i * w + j < m] for i in range(k)]):
                    g = pruefen(gruppen)
                    if g and (g := g - 0.02 * (vorne + hinten) - 0.03 * fehlt) > beste[0]:
                        beste = (g, gruppen, vorne, hinten)
    if not beste[1]:
        return seiten, 1
    _, gruppen, vorne, hinten = beste
    # Wiederholte erste Spalte: Die erste Gruppe zeigt es am sichersten, die letzte hat oft nur wenige Zeilen
    titel = [_gleiche_titelspalte(seiten[gruppen[0][0]], seiten[q]) for q in gruppen[0]]
    neu = [_zusammensetzen([seiten[q] for q in g], titel) for g in gruppen]
    return seiten[:vorne] + neu + (seiten[n - hinten:] if hinten else []), len(gruppen[0])


def _zusammensetzen(teile, titel):
    """Seiten nebeneinander legen: Wörter der rechten Seiten nach rechts schieben, dann neu in Zeilen ordnen.
    titel[i]: Seite i der Gruppe wiederholt die erste Spalte."""
    basis = teile[0]
    woerter = [w for z in basis["zeilen"] for w in z["woerter"]]
    kanten, breite = list(basis["kanten"]), basis["breite"]
    for t, wiederholt in zip(teile[1:], titel[1:]):
        doppelt = 0                                             # wiederholte erste Spalte nicht zweimal übernehmen
        if wiederholt or _gleiche_titelspalte(basis, t):
            texte = {(round(_wortmitte(w)) + d, w["text"], round(w["x0"])) for z in basis["zeilen"] for w in z["woerter"] for d in (-2, -1, 0, 1, 2)}
            gleich = [w["x1"] for z in t["zeilen"] for w in z["woerter"] if (round(_wortmitte(w)), w["text"], round(w["x0"])) in texte]
            doppelt = max(gleich, default=0) + 0.5
        tiefer, hoehen = _treffer_hoehen(basis, t)[2], _hoehen(basis)
        for z in t["zeilen"]:
            dy = tiefer if tiefer and not _auf_hoehe(z, hoehen) and _auf_hoehe(z, hoehen, tiefer) else 0
            woerter += [_verschoben(w, breite, 100000 * t["nr"], dy) for w in z["woerter"] if w["x1"] > doppelt]
        kanten += [{**k, "x0": k["x0"] + breite, "x1": k["x1"] + breite} for k in t["kanten"]]
        breite += t["breite"]
    return {**basis, "zeilen": _zeilen(woerter, basis["nr"]), "kanten": kanten, "breite": breite, "teile": [t["nr"] for t in teile]}


def _verschoben(w, dx, nr_plus=0, tiefer=0):
    if not dx:
        return w
    return {**w, "x0": w["x0"] + dx, "x1": w["x1"] + dx, "top": w["top"] - tiefer, "bottom": w["bottom"] - tiefer, "nr": w.get("nr", 0) + nr_plus,
            "chars": [{"text": c["text"], "x0": c["x0"] + dx, "x1": c["x1"] + dx} for c in w["chars"]] if w["chars"] else None}


# -----------------------------------------------------------------------------
#  4. Kopfzeile finden
# -----------------------------------------------------------------------------
# Zweite Kopfzeile, die nur eine Einheit oder einen Zusatz nennt
ZUSATZ_ZEILE = {"chf", "eur", "usd", "€", "$", "netto", "brutto", "exkl", "inkl", "stk", "stück", "inchf", "chfstk", "exklmwst", "inklmwst", "mm",
                "cm", "kg", "w", "lm", "k", "nettochf", "bruttochf", "chfnetto", "chfbrutto", "chfexkl", "chfinkl", "prostk", "prostück", "nr", "code"}
KAMEL = re.compile(r"(?<=[a-zäöü.])(?=[A-ZÄÖÜ][a-zäöü])")        # «MengeEinheit» -> Menge | Einheit


def _zellen(woerter, faktor=1.8):
    """Wörter mit normalem Abstand gehören zusammen («VK brutto»), eine grössere Lücke trennt.
    `faktor`: wie viele Leerzeichen breit die Lücke höchstens sein darf."""
    zellen = []
    for w in woerter:
        if zellen and w["x0"] - zellen[-1]["x1"] <= faktor * max(w.get("leer") or 0.28 * w["gr"], 1.4):
            z = zellen[-1]
            z["name"] += " " + w["text"]
            z["x1"] = max(z["x1"], w["x1"])
            z["woerter"].append(w)
        else:
            zellen.append({"name": w["text"], "x0": w["x0"], "x1": w["x1"], "woerter": [w]})
    return zellen


EIGENE_WOERTER = {"in", "pro", "je", "ab", "und", "exkl", "inkl", "per", "zu", "von", "mm", "cm", "kg", "excl", "incl", "of", "netto", "brutto",
                  "nicht", "mit", "ohne", "für", "bei", "auf", "max", "min", "alt", "neu", "oder", "am", "im", "to", "net", "price"}


def _namen_verbinden(oben, unten, kennt):
    """«Artikel-» + «nummer» -> Artikelnummer; «Herstell» + «erID» -> HerstellerID; «Ihr Preis» + «netto»."""
    if not oben:
        return unten
    if oben.endswith("-"):
        return oben[:-1] + unten if unten[:1].islower() else oben + unten
    ohne, mit = oben + unten, f"{oben} {unten}"
    if oben.isupper() and unten.isupper() and kennt(ohne, True) and not (kennt(oben) and kennt(unten)):
        return ohne                                              # «MENGENEI» + «NHEIT»
    if not unten[:1].islower() or not re.search(r"[a-zäöü]$", oben):
        return mit
    eigenes_wort = kennt(unten) or unten.split()[0].strip(".") in EIGENE_WOERTER
    if re.fullmatch(r"[a-zäöü]{1,3}-", unten) or kennt(ohne, True) and not (eigenes_wort and kennt(oben)):
        return ohne
    if len(oben.split()[-1]) <= 9 and len(unten.split()[0]) <= 4 and not eigenes_wort:
        return ohne                                              # mitten im Wort umbrochen («gesper» + «rt»)
    return mit


def _aufteilen(zelle, spalten):
    """«Einkaufspreis UVP inkl.» steht über zwei Spalten: trennen, wenn die Wörter an deren Kanten ausgerichtet sind.
    Sonst ist es ein Gruppentitel («Preise in CHF»)."""
    stuecke, passend = {}, 0
    for w in zelle["woerter"]:
        i = min(range(len(spalten)), key=lambda i: max(spalten[i]["x0"] - (w["x0"] + w["x1"]) / 2, (w["x0"] + w["x1"]) / 2 - spalten[i]["x1"], 0))
        stuecke.setdefault(i, []).append(w)
    for i, ws in stuecke.items():
        passend += abs(ws[0]["x0"] - spalten[i]["x0"]) <= 1.5 or abs(ws[-1]["x1"] - spalten[i]["x1"]) <= 1.5
    return {i: " ".join(w["text"] for w in ws) for i, ws in stuecke.items()} if len(stuecke) >= 2 and passend == len(stuecke) else {}


def _an_nachbarn_trennen(zeilen_zellen, kennt):
    """«Einheit is», und in der Zeile darüber beginnt «Einkaufspre» genau über «is»: Das sind zwei Spalten, nicht ein Name.
    Getrennt wird nur, wenn dabei eine bekannte Überschrift herauskommt (Einkaufspre + is)."""
    erg = []
    for i, zellen in enumerate(zeilen_zellen):
        andere = [(j, c) for j, zz in enumerate(zeilen_zellen) if j != i for c in zz]

        def ergibt_name(j, c, text):                            # darunter kann auch schon die erste Artikelzeile stehen
            if re.search(r"\d", c["name"]) or j > i and kennt(text) and re.sub(r"[^a-zäöü€$]", "", c["name"].lower()) not in ZUSATZ_ZEILE:
                return False
            return kennt(_namen_verbinden(c["name"], text, kennt) if j < i else _namen_verbinden(text, c["name"], kennt), True)

        def eigene_spalte(ws, von, bis):
            """Stehen die Wörter ws bündig unter oder über einer Überschrift, die ganz im Bereich von–bis liegt?"""
            text = " ".join(w["text"] for w in ws)
            return any(von <= c["x0"] and c["x1"] <= bis and (abs(c["x0"] - ws[0]["x0"]) <= 0.75 or abs(c["x1"] - ws[-1]["x1"]) <= 0.75)
                       and ergibt_name(j, c, text) for j, c in andere)
        neu = []
        for z in zellen:
            ws, start = z["woerter"], 0
            for k in range(1, len(ws) + 1):
                trennen = k == len(ws)
                if not trennen and ws[k]["x0"] - ws[k - 1]["x1"] >= 1.15 * (ws[k].get("leer") or 0.28 * ws[k]["gr"]):
                    trennen = any(eigene_spalte(ws[k:m], ws[k - 1]["x1"] - 0.3, 1e9) for m in range(k + 1, len(ws) + 1)) \
                        or eigene_spalte(ws[start:k], -1e9, ws[k]["x0"] + 0.3)
                if trennen:
                    t = ws[start:k]
                    neu.append({"name": " ".join(w["text"] for w in t), "x0": t[0]["x0"], "x1": max(w["x1"] for w in t), "woerter": t})
                    start = k
        erg.append(neu)
    return erg


def _kopf_zusammen(zeilen, kennt):
    """Eine oder mehrere Zeilen -> Überschriften pro Spalte (was untereinander steht, gehört zusammen)."""
    zeilen_zellen = _an_nachbarn_trennen([_zellen(z["woerter"]) for z in zeilen], kennt)
    spalten = []                                                 # {x0, x1, teile: {zeile: text}}
    for i in sorted(range(len(zeilen)), key=lambda i: -len(zeilen_zellen[i])):
        for z in zeilen_zellen[i]:
            treffer = [s for s in spalten if min(s["x1"], z["x1"]) - max(s["x0"], z["x0"]) > 0.15 * min(s["x1"] - s["x0"], z["x1"] - z["x0"])]
            if len(treffer) > 1:
                for j, text in _aufteilen(z, treffer).items():
                    treffer[j]["teile"].setdefault(i, text)
                continue
            if treffer and i not in treffer[0]["teile"]:
                s = treffer[0]
                s["teile"][i] = z["name"]
                s["x0"], s["x1"] = min(s["x0"], z["x0"]), max(s["x1"], z["x1"])
            elif not treffer:
                spalten.append({"x0": z["x0"], "x1": z["x1"], "teile": {i: z["name"]}, "woerter": z["woerter"]})
    erg = []
    for s in sorted(spalten, key=lambda s: s["x0"]):
        name, unter = _name_aus_zeilen([s["teile"][i] for i in sorted(s["teile"])], kennt)
        erg.append({"name": name, "x0": s["x0"], "x1": s["x1"], "einzeln": len(s["teile"]) == 1, "woerter": s["woerter"], "unter": unter})
    return _kopf_trennen(erg, kennt)


def _name_aus_zeilen(texte, kennt):
    """Untereinander stehende Teile einer Überschrift -> (Name, [Namen einer Unterkopfzeile])."""
    name, unter = "", []
    alles = "".join(texte)                                       # «Verpack» «ungsein» «heit», «Unverbindlich» «e Preisempfeh» «lung»
    if len(texte) >= 2 and all(t[:1].islower() for t in texte[1:]) and kennt(alles, True) and not all(kennt(t) for t in texte):
        return alles, unter
    for t in texte:
        teile = [x.strip() for x in re.split(r"\s+/\s+", t)]
        if name and len(teile) >= 2 and sum(1 for x in teile if kennt(x)) >= 1 and not re.search(r"\d", t):
            unter = teile                                        # «E-Nr / Artikel-Nr / Warengruppe» unter «Bezeichnung»
            continue
        name = _namen_verbinden(name, t, kennt)
    return name, unter


def _kopf_trennen(zellen, kennt):
    """Zusammengeklebte Überschriften trennen: «MengeEinheit», «Preis Rabatt»."""
    erg = []
    for z in zellen:
        teile = KAMEL.split(z["name"]) if " " not in z["name"] else []
        if len(teile) == 2 and all(kennt(t) for t in teile) and not kennt(z["name"]):
            mitte = z["x0"] + (z["x1"] - z["x0"]) * len(teile[0]) / len(z["name"])
            w = z["woerter"][0]
            if w["chars"]:
                mitte = w["chars"][len(teile[0])]["x0"]
            erg += [{**z, "name": teile[0], "x1": mitte - .2}, {**z, "name": teile[1], "x0": mitte}]
            continue
        erg.append(z)
    return erg


def _kopf_punkte(zeilen, zellen, kennt):
    if len(zellen) < 2 or len(zellen) > 40:
        return 0, 0
    treffer = [kennt(z["name"]) for z in zellen]
    n = sum(1 for t in treffer if t)
    lang = sum(1 for z in zellen if len(z["name"]) > 45)
    return n, 2 * n + 0.5 * len({t for t in treffer if t}) - 0.45 * (len(zellen) - n) - 2 * lang - 0.3 * (len(zeilen) - 1)


def _kopf_an(zeilen, i, kennt):
    """Beste Kopfzeile, die bei Zeile i beginnt (meist 1–4 Zeilen hoch): {von, bis, zellen, treffer, punkte} oder None."""
    beste = None
    for k in range(1, 8):
        teil = zeilen[i:i + k]
        if len(teil) < k:
            break
        letzte = teil[-1]
        # Ab der vierten Zeile nur, wenn die Zeilen ineinander greifen (verschieden hohe Zellen, mittig ausgerichtet)
        if k > 1 and letzte["top"] - teil[-2]["bottom"] > (1.1 if k <= 3 else 0.35) * letzte["h"]:
            break
        texte = [z["name"] for z in _zellen(letzte["woerter"])]
        if any(ist_preis(t) or ist_ean(t) for t in texte) or sum(1 for t in texte if ist_nummer(t)) >= 2:
            break
        zellen = _kopf_zusammen(teil, kennt)
        n, p = _kopf_punkte(teil, zellen, kennt)
        fett = all(w["fett"] for z in teil for w in z["woerter"])
        if (n >= 2 or (n >= 1 and fett and len(zellen) >= 3)) and (beste is None or p > beste["punkte"] + 0.01):
            beste = {"von": i, "bis": i + k - 1, "zellen": zellen, "treffer": n, "punkte": p, "fett": fett}
    return beste


def _kopf_beste(zeilen, kennt):
    alle = [k for k in (_kopf_an(zeilen, i, kennt) for i in range(len(zeilen))) if k]
    return max(alle, key=lambda k: k["punkte"]) if alle else None


def _koepfe(zeilen, kennt):
    """Alle Kopfzeilen einer Seite (z.B. eine pro Abschnitt), ohne Überschneidung, von oben nach unten."""
    alle = sorted((k for k in (_kopf_an(zeilen, i, kennt) for i in range(len(zeilen))) if k), key=lambda k: -k["punkte"])
    erg = []
    for k in alle:
        if all(k["bis"] < e["von"] or k["von"] > e["bis"] for e in erg) and (not erg or k["treffer"] >= 2):
            erg.append(k)
    for k in erg:
        for richtung in (1, -1):                                # Zeilen direkt darunter («CHF», «einheit») und darüber («Mengen»)
            while True:
                j = k["bis"] + 1 if richtung > 0 else k["von"] - 1
                if not 0 <= j < len(zeilen) or any(e is not k and e["von"] <= j <= e["bis"] for e in erg):
                    break
                z, nachbar = zeilen[j], zeilen[k["bis"] if richtung > 0 else k["von"]]
                luecke = z["top"] - nachbar["bottom"] if richtung > 0 else nachbar["top"] - z["bottom"]
                if abs(z["woerter"][0]["gr"] - nachbar["woerter"][0]["gr"]) > 0.15 * nachbar["woerter"][0]["gr"]:
                    break
                zellen = _zellen(z["woerter"])
                if luecke > 0.8 * z["h"] or any(re.search(r"\d", c["name"]) for c in zellen) \
                        or not all(any(min(s["x1"], c["x1"]) > max(s["x0"], c["x0"]) for s in k["zellen"]) for c in zellen):
                    break
                verzahnt = luecke < 0.12 * z["h"] or luecke < 0.4 * z["h"] and k["fett"] and richtung < 0 \
                    or luecke < 0.4 * z["h"] and k["fett"] and zellen[0]["x0"] > k["zellen"][0]["x1"]     # umbrochene Köpfe
                zusatz = all(re.sub(r"[^a-zäöü€$]", "", c["name"].lower()) in ZUSATZ_ZEILE for c in zellen)
                stil = k["fett"] and all(w["fett"] for w in z["woerter"])
                kurz = len(zellen) >= 2 and all(len(c["name"]) <= 16 for c in zellen)
                if not (verzahnt and (stil or not k["fett"]) or zusatz or stil and kurz):
                    break
                neu = _kopf_zusammen(zeilen[min(j, k["von"]):max(j, k["bis"]) + 1], kennt)
                if _kopf_punkte([], neu, kennt)[0] < k["treffer"]:
                    if not (verzahnt and stil):
                        break
                    neu = k["zellen"]                           # nur breiter machen; aufgeteilt wird nach den Daten darunter
                    for c in zellen:
                        for h in neu:
                            if min(h["x1"], c["x1"]) > max(h["x0"], c["x0"]):
                                h["x0"], h["x1"] = min(h["x0"], c["x0"]), max(h["x1"], c["x1"])
                k["von"], k["bis"], k["zellen"] = min(j, k["von"]), max(j, k["bis"]), neu
    return sorted(erg, key=lambda k: k["von"])


# -----------------------------------------------------------------------------
#  5. Spaltengrenzen
# -----------------------------------------------------------------------------
RASTER = 2                                                        # Schritte pro Punkt


def _artikelartig(z):
    """Zeile mit mindestens zwei Zellen und einer Ziffer: taugt, um Spalten zu messen."""
    zellen = _zellen(z["woerter"], 2.1)
    return len(zellen) >= 2 and any(re.search(r"\d", c["name"]) for c in zellen)


def _belegung(zeilen, breite):
    """Pro x-Position: in wie vielen Zeilen steht dort Text (kleine Lücken in einem Satz zählen als Text)?"""
    n = int(breite * RASTER) + 4
    voll = np.zeros(n + 1)
    for z in zeilen:
        for c in _zellen(z["woerter"], 1.5):
            a, b = int(c["x0"] * RASTER) + 1, int(c["x1"] * RASTER)
            if b > a and a < n:
                voll[max(0, a)] += 1
                voll[min(n, b)] -= 1
    return np.cumsum(voll)[:n]


def _streifen(belegung, grenze):
    """Bereiche mit Text zwischen den leeren Streifen: [(x0, x1)]."""
    bereiche, start = [], None
    for i, v in enumerate(belegung):
        if v > grenze and start is None:
            start = i
        elif v <= grenze and start is not None:
            bereiche.append([start / RASTER, i / RASTER])
            start = None
    if start is not None:
        bereiche.append([start / RASTER, len(belegung) / RASTER])
    return bereiche


def _senkrechte(seite, oben, unten):
    """Durchgehende senkrechte Linien im Bereich der Tabelle."""
    if unten - oben < 10:
        return []
    gruppen = []
    for k in sorted((k for k in seite["kanten"] if abs(k["x1"] - k["x0"]) < 1.5 and k["bottom"] - k["top"] > 3), key=lambda k: k["x0"]):
        if gruppen and k["x0"] - gruppen[-1][0] <= 2.5:
            gruppen[-1][1].append((k["top"], k["bottom"]))
        else:
            gruppen.append([k["x0"], [(k["top"], k["bottom"])]])
    erg = []
    for x, stuecke in gruppen:
        summe, ende = 0, oben
        for a, b in sorted(stuecke):
            a, b = max(a, ende), min(b, unten)
            if b > a:
                summe += b - a
                ende = b
        if summe >= 0.65 * (unten - oben):
            erg.append(x)
    return erg


def _waagrechte(seite, x0, x1):
    """Höhen, auf denen eine Linie (oder der Rand einer Hintergrundfarbe) über den grössten Teil der Tabelle läuft."""
    hoehen = {}
    for k in seite["kanten"]:
        if k["bottom"] - k["top"] < 1.5 and k["x1"] - k["x0"] > 5:
            hoehen.setdefault(round(k["top"]), []).append((max(k["x0"], x0), min(k["x1"], x1)))
    erg = []
    for y in sorted(hoehen):
        ende, summe = x0, 0
        for a, b in sorted(hoehen[y] + hoehen.get(y + 1, [])):
            a = max(a, ende)
            if b > a:
                summe, ende = summe + b - a, b
        if summe >= 0.55 * (x1 - x0) and (not erg or y - erg[-1] > 1.5):
            erg.append(y)
    return erg


def _kante_waehlen(zeilen, von, bis, luecke=None):
    """Zwei Spalten berühren sich («ABCD|LICHT»): die x-Position suchen, an der in fast allen Zeilen ein neues Wort
    (oder Zeichen) beginnt bzw. endet. `luecke` = Bereich zwischen den Überschriften, dort gilt eine Kante mehr.
    Rückgabe (x, güte)."""
    links, rechts = Counter(), Counter()
    for z in zeilen:
        for w in z["woerter"]:
            if von <= w["x0"] <= bis:
                links[round(w["x0"] * 2) / 2] += 1
            if von <= w["x1"] <= bis:
                rechts[round(w["x1"] * 2) / 2] += 1
            for a, b in zip(w["chars"] or [], (w["chars"] or [])[1:]):      # «1Stück», «ABCDLicht»
                if von <= b["x0"] <= bis and (a["text"].isdigit() and b["text"].isalpha() or a["text"].isupper() and b["text"].isupper()
                                              and abs(b["x0"] - a["x1"]) > 0.12):
                    links[round(b["x0"] * 2) / 2] += 1
    n = max(1, len(zeilen))
    kandidaten = [(x, "l") for x, _ in links.most_common(6)] + [(x, "r") for x, _ in rechts.most_common(6)]
    beste = (None, 0)
    for x, art in kandidaten:
        gut = 0
        for z in zeilen:
            quer = [w for w in z["woerter"] if w["x0"] < x - 0.8 and w["x1"] > x + 0.8]
            if not quer:
                gut += 1
            elif quer[0]["chars"] and art == "l":
                gut += any(abs(c["x0"] - x) <= 0.6 for c in quer[0]["chars"][1:]) * 0.95
        haeufig = (links if art == "l" else rechts)[x] + (links if art == "l" else rechts).get(x + .5, 0) + (links if art == "l" else rechts).get(x - .5, 0)
        punkte = gut / n + 0.25 * min(1, haeufig / n) + (0.05 if art == "l" else 0) \
            + (0.3 if luecke and luecke[0] - 1.5 <= x <= luecke[1] + 1.5 else 0)
        if punkte > beste[1]:
            beste = (x - 0.4 if art == "l" else x + 0.4, punkte)
    return beste


def _mitte_der_luecke(belegung, ende, anfang, zeilen):
    """Grenze im leeren Streifen zwischen zwei Spalten: dort, wo wirklich in keiner Zeile Text steht. Beginnt die rechte
    Spalte linksbündig, liegt die Grenze direkt davor (lange Texte links dürfen so bis dorthin reichen)."""
    von, bis = int(ende * RASTER), max(int(anfang * RASTER), int(ende * RASTER) + 1)
    stueck = belegung[von:bis]
    if not len(stueck):
        return (ende + anfang) / 2
    leer = stueck <= stueck.min()
    laeufe, start = [], None
    for i, x in enumerate(list(leer) + [False]):
        if x and start is None:
            start = i
        elif not x and start is not None:
            laeufe.append((i - start, start, i))
            start = None
    _, a, b = max(laeufe)
    links = [w["x0"] for z in zeilen for w in z["woerter"] if anfang - 2.5 <= w["x0"] <= anfang + 1.5]
    if b == len(leer) and len(links) >= 0.6 * len(zeilen):
        return min(links) - 0.8
    return (von + (a + b) / 2) / RASTER


def _kopf_am_rand(kopf, mess):
    """Excel-Ausdruck: Jede Überschrift steht am linken Rand ihrer Spalte, Zahlen stehen darin rechts. Dann sind die Überschriften
    die Grenzen – auch bei fast leeren Spalten und wenn sich zwei Spalten berühren («83|7617096120272»). Rückgabe: Grenzen oder None."""
    if len(mess) < 5 or len(kopf) < 3:
        return None

    def geklebt(zeichen, x):
        """Beginnt mitten im Wort genau bei x eine neue Zelle («dimmbBeleuchtung»)?"""
        return any(abs(b["x0"] - x) <= 0.6 and (abs(b["x0"] - a["x1"]) >= 0.12 or a["text"].isdigit() != b["text"].isdigit()
                                                or a["text"].islower() and b["text"].isupper()) for a, b in zip(zeichen, zeichen[1:]))

    def lage(z, x):
        """An der Stelle x: "quer" = ein Text läuft darüber, "zahl" = eine Zahl, "neu" = nach einer Lücke beginnt genau dort etwas."""
        ws, davor = z["woerter"], None
        for w in ws:
            weit = davor is None or w["x0"] - davor["x1"] > 1.6 * (w.get("leer") or 0.28 * w["gr"])
            if abs(w["x0"] - x) <= 0.6:
                return "neu" if weit else ""
            if w["x0"] < x - 1.4 and w["x1"] > x + 0.6:
                return "zahl" if ZAHL.fullmatch(w["text"]) else "" if geklebt(w["chars"] or [], x) else "quer"
            if w["x0"] > x and davor is not None and davor["x1"] <= x + 0.6:      # «CHF 41.16», die Grenze läge im Leerzeichen
                return "" if weit else "zahl" if ZAHL.fullmatch(w["text"]) else "quer"
            davor = w
        return ""
    gleich = 0
    for i, k in enumerate(kopf):
        if i:
            lagen = Counter(lage(z, k["x0"]) for z in mess)
            # Lange Texte dürfen in eine leere Zelle hinauslaufen, wenn dort sonst wirklich Einträge beginnen; Zahlen tun das nie
            if lagen["zahl"] > 0.03 * len(mess) or lagen["quer"] > 0.03 * len(mess) and lagen["neu"] < max(2, 0.03 * len(mess)):
                return None
        bis = kopf[i + 1]["x0"] - 0.8 if i + 1 < len(kopf) else 1e9
        erste = [min(ws) for z in mess if (ws := [w["x0"] for w in z["woerter"] if k["x0"] - 1.4 <= w["x0"] < bis])]
        gleich += bool(erste) and sum(1 for x in erste if abs(x - k["x0"]) <= 0.8) >= 0.8 * len(erste)
    return [k["x0"] - 0.8 for k in kopf[1:]] if gleich >= max(2, 0.4 * len(kopf)) else None


def _grenzen(kopf, zeilen, linien, breite):
    """x-Positionen zwischen den Spalten. kopf = [{name, x0, x1}] von links nach rechts."""
    mess = [z for z in zeilen if _artikelartig(z)] or zeilen
    if not linien and (rand := _kopf_am_rand(kopf, mess)):
        return rand
    belegung = _belegung(mess, breite)
    schwelle = 0 if len(mess) < 8 else max(1, 0.035 * len(mess))
    bereiche = [b for b in _streifen(belegung, schwelle) if b[1] - b[0] >= 1]
    hart = sorted(linien)
    n = len(kopf)

    # Textbereiche der Reihe nach auf die Überschriften verteilen (jede Überschrift möglichst mit eigenem Bereich)
    INF = 1e9

    def kosten(b, k):
        ueber = min(b[1], k["x1"]) - max(b[0], k["x0"])
        if ueber > 0:
            return -0.5 * min(1, ueber / max(1, min(b[1] - b[0], k["x1"] - k["x0"])))
        dazwischen = [x for x in hart if min(b[1], k["x1"]) - 1 <= x <= max(b[0], k["x0"]) + 1]
        return -ueber / 12 + 6 * len(dazwischen)
    m = len(bereiche)
    tab = [[INF] * n for _ in range(m)]
    zurueck = [[0] * n for _ in range(m)]
    for j in range(m):
        for i in range(n):
            c = kosten(bereiche[j], kopf[i])
            if j == 0:
                tab[j][i] = c + 1.6 * i
                continue
            for vor in range(i + 1):
                strafe = 1.2 if vor == i else 1.6 * (i - vor - 1)
                if tab[j - 1][vor] + c + strafe < tab[j][i]:
                    tab[j][i] = tab[j - 1][vor] + c + strafe
                    zurueck[j][i] = vor
    inhalt = [[] for _ in range(n)]
    if m:
        i = min(range(n), key=lambda i: tab[m - 1][i] + 1.6 * (n - 1 - i))
        for j in range(m - 1, -1, -1):
            inhalt[i].insert(0, bereiche[j])
            i = zurueck[j][i]

    grenzen = []
    for i in range(n - 1):
        a, b = kopf[i], kopf[i + 1]
        mitte_a, mitte_b = (a["x0"] + a["x1"]) / 2, (b["x0"] + b["x1"]) / 2
        linie = [x for x in hart if mitte_a < x < mitte_b]
        if linie:
            grenzen.append(min(linie, key=lambda x: abs(x - (a["x1"] + b["x0"]) / 2)))
            continue
        # Kein leerer Streifen in der Lücke, oder eine Überschrift ohne eigenen Bereich («VE» direkt vor der Bezeichnung):
        # dann die Kante suchen, an der in fast jeder Zeile ein Text beginnt oder endet
        von, bis = int((a["x1"] - 1) * RASTER), int((b["x0"] + 1) * RASTER)
        streifen = bis > von and belegung[max(0, von):bis].min(initial=1e9) <= schwelle
        in_b = not inhalt[i] and bool(inhalt[i + 1]) and inhalt[i + 1][0][0] < b["x0"] - 2       # Werte von a stecken im Bereich von b
        in_a = not inhalt[i + 1] and bool(inhalt[i]) and inhalt[i][-1][1] > b["x0"] - 2
        if len(mess) >= 5 and (not streifen or in_a or in_b):
            x, guete = _kante_waehlen(mess, a["x0"] + 3 if not inhalt[i] else a["x1"] - 1.5, b["x1"] - 3 if not inhalt[i + 1] else b["x0"] + 1.5,
                                      (a["x1"], b["x0"]))
            if x is not None and guete >= 1.1 and (guete >= 1.35 or streifen or a["x1"] - 2 <= x <= b["x0"] + 2):
                grenzen.append(x)
                continue
        # liegt ein gemeinsamer Bereich unter beiden Überschriften, berühren sich die Spalten (ausser jede hat ihren eigenen Bereich)
        getrennt = inhalt[i] and inhalt[i + 1] and inhalt[i][-1][1] < inhalt[i + 1][0][0]
        gemeinsam = [] if getrennt else [r for r in inhalt[i] + inhalt[i + 1] if r[0] < a["x1"] - 1 and r[1] > b["x0"] + 1]
        if gemeinsam:
            r = gemeinsam[0]
            x, guete = _kante_waehlen(mess, max(r[0], a["x0"]) + 1, min(r[1], b["x1"]) - 1)
            if x is None or guete < 0.75:
                von, bis = int(min(a["x1"], b["x0"]) * RASTER) - 1, int(max(a["x1"], b["x0"]) * RASTER) + 2
                x = (von + int(np.argmin(belegung[von:bis]))) / RASTER
            grenzen.append(x)
            continue
        ende = max([r[1] for r in inhalt[i]], default=None)
        anfang = min([r[0] for r in inhalt[i + 1]], default=None)
        if ende is not None and anfang is not None:
            grenzen.append(_mitte_der_luecke(belegung, ende, anfang, mess) if anfang > ende else (a["x1"] + b["x0"]) / 2)
        elif ende is not None:                                   # nächste Spalte leer
            e, f = max(ende, min(a["x1"], b["x0"])), max(b["x0"], ende)
            grenzen.append(_mitte_der_luecke(belegung, e, f, mess) if f > e else (e + f) / 2)
        elif anfang is not None:
            e, f = min(a["x1"], anfang), min(anfang, max(b["x0"], a["x1"]))
            grenzen.append(_mitte_der_luecke(belegung, e, f, mess) if f > e else (e + f) / 2)
        else:
            grenzen.append((a["x1"] + b["x0"]) / 2)
    for i in range(1, len(grenzen)):                             # immer aufsteigend
        grenzen[i] = max(grenzen[i], grenzen[i - 1] + 0.5)
    return grenzen


def _kopf_aus_linien(kopf, kopfzeilen, linien, kennt):
    """Senkrechte Linien trennen die Spalten eindeutig: Überschriften genau nach den Feldern lesen."""
    erg = []
    for z in kopf:                                              # Überschrift läuft über eine Linie: Gruppentitel oder andere Aufteilung
        if any(z["x0"] + 2 < x < z["x1"] - 2 for x in linien) and len(z["name"].split()) == 1 and not any(
                w["x0"] + 2 < x < w["x1"] - 2 for x in linien for w in z["woerter"]) is False:
            return kopf
    rand = [linien[0] - 1e6] + linien + [linien[-1] + 1e6]
    for a, b in zip(rand, rand[1:]):
        texte, x0, x1, ws0 = [], None, None, []
        for zeile in kopfzeilen:
            ws = [w for w in zeile["woerter"] if a <= (w["x0"] + w["x1"]) / 2 < b]
            if ws:
                texte.append(" ".join(w["text"] for w in ws))
                x0, x1 = min([w["x0"] for w in ws] + ([x0] if x0 is not None else [])), max([w["x1"] for w in ws] + ([x1] if x1 is not None else []))
                ws0 = ws0 or ws
        if texte:
            name, unter = _name_aus_zeilen(texte, kennt)
            erg.append({"name": name, "x0": max(x0, a + 0.5), "x1": min(x1, b - 0.5), "einzeln": len(texte) == 1, "woerter": ws0, "unter": unter})
    treffer = lambda k: sum(1 for z in k if kennt(z["name"]))   # noqa: E731
    return erg if treffer(erg) >= treffer(kopf) else kopf


def _gleiches_wort(zeilen, a, b):
    """Steht im Bereich a–b (fast) überall nur die Währung («CHF»)? Das ist keine eigene Spalte."""
    texte = Counter(" ".join(w["text"] for w in z["woerter"] if a - 1 <= (w["x0"] + w["x1"]) / 2 <= b + 1) for z in zeilen)
    texte.pop("", None)
    n = sum(texte.values())
    return bool(n) and texte.most_common(1)[0][1] >= 0.8 * n and re.fullmatch(WAEHRUNG, texte.most_common(1)[0][0], re.I) is not None


def _kopf_nach_wissen(z, kopfzeilen, zeilen, mess, bis, kennt):
    """«Lagerbestand Bezeichnung» mit nur einem Leerzeichen Abstand: beide Teile sind bekannte, verschiedene Überschriften,
    und darunter beginnt oder endet in fast jeder Zeile an dieser Stelle ein Text. Steht die Bezeichnung auf einer eigenen
    Textzeile, genügt es, wenn viele Zeilen genau unter der zweiten Überschrift beginnen."""
    worte = [[w for w in zeile["woerter"] if z["x0"] - 1 <= (w["x0"] + w["x1"]) / 2 <= z["x1"] + 1] for zeile in kopfzeilen]
    worte = [ws for ws in worte if ws]
    stellen = sorted({round((a["x1"] + b["x0"]) / 2, 1) for ws in worte for a, b in zip(ws, ws[1:])})
    for x in stellen:
        teile = []
        for seite in (lambda w: (w["x0"] + w["x1"]) / 2 < x, lambda w: (w["x0"] + w["x1"]) / 2 >= x):
            f = [t for ws in worte if (t := [w for w in ws if seite(w)])]
            teile.append((f, _name_aus_zeilen([" ".join(w["text"] for w in t) for t in f], kennt)[0]))
        (fa, na), (fb, nb) = teile
        if not fa or not fb or not kennt(na) or not kennt(nb) or kennt(na) == kennt(nb):
            continue
        # Werte dürfen etwas neben der Überschrift stehen (rechtsbündige Zahlen)
        kante, guete = _kante_waehlen(mess, z["x0"] + 3, max(w["x1"] for t in fb for w in t) - 3)
        anfang = min(w["x0"] for t in fb for w in t)
        if sum(1 for m in zeilen if abs(m["woerter"][0]["x0"] - anfang) <= 0.8) >= max(3, 0.3 * len(mess)):
            return [{**z, "name": n, "x0": min(w["x0"] for t in f for w in t), "x1": max(w["x1"] for t in f for w in t), "woerter": f[0]} for f, n in teile]
        if kante is None or guete < 1.2:
            continue
        voll = [sum(1 for m in mess if any(a <= (w["x0"] + w["x1"]) / 2 < b for w in m["woerter"])) for a, b in ((z["x0"] - 30, kante), (kante, bis))]
        if min(voll) < 0.3 * len(mess):
            continue
        return [{**z, "name": n, "x0": min(w["x0"] for t in f for w in t), "x1": max(w["x1"] for t in f for w in t), "woerter": f[0]} for f, n in teile]
    return [z]


def _nach_schnitten(z, kopfzeilen, schnitte, kennt):
    """Eine Überschrift an den x-Positionen `schnitte` in mehrere teilen; [z], wenn alle Wörter auf einer Seite liegen."""
    felder = [[] for _ in range(len(schnitte) + 1)]
    for zeile in kopfzeilen:
        ws = [w for w in zeile["woerter"] if z["x0"] - 1 <= (w["x0"] + w["x1"]) / 2 <= z["x1"] + 1]
        for nr in range(len(felder)):
            t = [w for w in ws if _spalte((w["x0"] + w["x1"]) / 2, schnitte) == nr]
            if t:
                felder[nr].append(t)
    if sum(1 for f in felder if f) < 2:
        return [z]
    stuecke = []
    for f in felder:
        if f:
            name, unter = _name_aus_zeilen([" ".join(w["text"] for w in t) for t in f], kennt)
            stuecke.append({**z, "name": name, "unter": unter, "x0": min(w["x0"] for t in f for w in t),
                            "x1": max(w["x1"] for t in f for w in t), "woerter": f[0]})
    return stuecke


def _kopf_nach_daten(kopf, kopfzeilen, zeilen, breite, kennt):
    """Überschriften stehen manchmal so nah, dass sie wie eine aussehen («Artikelnummer Hersteller», «EK UVP»). Liegen
    darunter klar mehrere Spalten, werden die Wörter der Überschrift danach aufgeteilt."""
    mess = [z for z in zeilen if _artikelartig(z)]
    if len(mess) < 4:
        return kopf
    belegung = _belegung(mess, breite)
    bereiche = [b for b in _streifen(belegung, max(0, 0.035 * len(mess)) if len(mess) >= 8 else 0) if b[1] - b[0] >= 1]
    voll = [sum(1 for z in mess if any(b[0] - 1 <= (w["x0"] + w["x1"]) / 2 <= b[1] + 1 for w in z["woerter"])) / len(mess) for b in bereiche]
    bereiche = [b for b, v in zip(bereiche, voll) if v >= 0.3 and not _gleiches_wort(mess, *b)]
    erg = []
    for i, z in enumerate(kopf):
        links = (kopf[i - 1]["x1"] + z["x0"]) / 2 if i else -1e9
        rechts = (z["x1"] + kopf[i + 1]["x0"]) / 2 if i + 1 < len(kopf) else 1e9
        eigene = [b for b in bereiche if b[1] > max(z["x0"], links) - 1 and b[0] < min(z["x1"], rechts) + 1
                  or links < (b[0] + b[1]) / 2 < rechts and (i + 1 == len(kopf) or b[1] <= kopf[i + 1]["x0"])
                  and not any(k is not z and min(b[1], k["x1"]) > max(b[0], k["x0"]) for k in kopf)]
        stuecke = [z]
        if len(eigene) < 2 and not z.get("unter"):
            stuecke = _kopf_nach_wissen(z, kopfzeilen, zeilen, mess, rechts, kennt)
        if len(eigene) >= 2 and not z.get("unter"):
            kanten = []
            for a, b in zip(eigene, eigene[1:]):
                x, guete = _kante_waehlen(mess, a[1] - 1, b[0] + 1)
                kanten.append((x if x is not None and guete >= 1 else None, (a[1] + b[0]) / 2))
            stuecke = _nach_schnitten(z, kopfzeilen, [m if x is None else x for x, m in kanten], kennt)
            if len(stuecke) < 2:                                # «Einheit | UVP» über rechtsbündigen Preisen: Mitte der Lücke
                mitten = _nach_schnitten(z, kopfzeilen, [m for _, m in kanten], kennt)
                stuecke = mitten if len(mitten) > 1 and all(kennt(t["name"]) for t in mitten) else [z]
        erg += stuecke
    return erg


def _spalten_ohne_kopf(zeilen, linien, breite):
    """Keine Kopfzeile: Spalten nur aus Linien oder leeren Streifen."""
    mess = [z for z in zeilen if _artikelartig(z) and any(ist_preis(c["name"]) or ist_ean(c["name"]) or ist_nummer(c["name"]) for c in _zellen(z["woerter"]))]
    if len(mess) < 2:
        return None
    if len(linien) >= 3:
        bereiche = [[a, b] for a, b in zip(linien, linien[1:]) if b - a > 4]
    else:
        gruende = _belegung(mess, breite)
        bereiche = [b for b in _streifen(gruende, 0 if len(mess) < 12 else 0.04 * len(mess)) if b[1] - b[0] >= 2]
        fertig = []                                             # Streifen unter 4 Punkten Breite trennen nicht
        for b in bereiche:
            if fertig and b[0] - fertig[-1][1] < 3:
                fertig[-1][1] = b[1]
            else:
                fertig.append(b)
        bereiche = fertig
    if len(bereiche) < 2:
        return None
    return [{"name": "", "x0": a, "x1": b, "einzeln": True, "woerter": []} for a, b in bereiche]


# -----------------------------------------------------------------------------
#  6. Wörter in Spalten legen
# -----------------------------------------------------------------------------
def _spalte(x, grenzen):
    return int(np.searchsorted(grenzen, x))


def _linke_kanten(zeilen, grenzen):
    """Pro Spalte (x-Position, an der die Texte beginnen – None, wenn nicht linksbündig –, Anteil gefüllter Zeilen)."""
    anfang = [Counter() for _ in range(len(grenzen) + 1)]
    artikel = [z for z in zeilen if _artikelartig(z)] or zeilen
    for z in zeilen:
        gesehen = set()
        for w in z["woerter"]:
            sp = _spalte(w["x0"] + 0.3, grenzen)
            if sp not in gesehen:
                gesehen.add(sp)
                anfang[sp][round(w["x0"])] += 1
    erg = []
    for c in anfang:
        x, n = c.most_common(1)[0] if c else (None, 0)
        genau = n + c.get((x or 0) + 1, 0) + c.get((x or 0) - 1, 0) >= max(2, 0.5 * sum(c.values()))
        erg.append((x if genau else None, min(1, sum(c.values()) / max(1, len(artikel)))))
    return erg


ZAHL = re.compile(r"[\d.,'’%€$–\-]+")
WAEHRUNG_WORT = re.compile(WAEHRUNG, re.I)


def _in_spalten(zeile, grenzen, kanten=()):
    """Zellen einer Textzeile. Klebt ein Wort über zwei Spalten («ABCDLICHT»), wird es an der Grenze geteilt;
    läuft ein Text in die leere Nachbarspalte hinaus, bleibt er ganz."""
    zellen = [[] for _ in range(len(grenzen) + 1)]

    def teilen(w, a, b):
        """Wort an den Spaltengrenzen a..b trennen, wo wirklich eine neue Zelle beginnt."""
        stuecke, rest = [], w["chars"]
        for sp in range(a, b):
            g = grenzen[sp]
            kante, voll = kanten[sp + 1] if kanten else (None, 0)

            def neue_zelle(i):
                links, rechts = rest[i - 1], rest[i]
                sprung = abs(rechts["x0"] - links["x1"]) >= 0.12 or links["text"].isdigit() != rechts["text"].isdigit()
                # genau an der Kante einer sonst gefüllten Spalte, die in dieser Zeile leer wäre
                # («MontagesAuslauf»: beginnt mitten im Wort ein Grossbuchstabe, genügt auch eine spärlich gefüllte Spalte)
                neues_wort = links["text"].islower() and rechts["text"].isupper()
                an_kante = kante is not None and abs(rechts["x0"] - kante) <= 0.75 and voll >= (0.05 if neues_wort else 0.3) \
                    and not (links["text"].islower() and rechts["text"].islower()) \
                    and not any(abs(x["x0"] - kante) <= 1.2 for x in zeile["woerter"])
                return sprung or an_kante
            abstand = lambda i: abs(rest[i]["x0"] - g)
            nah = [i for i in range(1, len(rest)) if abstand(i) <= 1.6 or kante is not None and abs(rest[i]["x0"] - kante) <= 0.75] \
                or [i for i in range(1, len(rest)) if abstand(i) <= 1.3 * w["gr"] and rest[i - 1]["text"].isalpha()      # «GARTEN2E+05»: Zahl
                    and rest[i]["text"].isdigit() and rest[i - 1]["text"].isupper()]                                      # beginnt neben der Grenze
            stelle = next((i for i in sorted(nah, key=abstand) if neue_zelle(i)), None)
            if stelle is not None:
                stuecke.append(rest[:stelle])
                rest = rest[stelle:]
        return [{**w, "text": "".join(c["text"] for c in s), "x0": s[0]["x0"], "x1": s[-1]["x1"]} for s in stuecke + [rest] if s]

    vorher = None                                               # letztes Wort im Textfluss: (Spalte, x1, lief über, nr)
    fluss = sorted(zeile["woerter"], key=lambda w: w.get("nr", 0))
    for w, danach in zip(fluss, fluss[1:] + [None]):
        a, b = _spalte(w["x0"] + 0.3, grenzen), _spalte(w["x1"] - 0.3, grenzen)
        if danach and WAEHRUNG_WORT.fullmatch(w["text"]) and ZAHL.fullmatch(danach["text"]) and _spalte(danach["x1"] - 0.3, grenzen) > a \
                and -0.5 <= danach["x0"] - w["x1"] <= 1.6 * (w.get("leer") or 0.28 * w["gr"]):
            # «Stk | CHF 1'181.52»: Lange Beträge reichen nach links über die Grenze, die Währung gehört trotzdem zum Preis
            zellen[_spalte(danach["x1"] - 0.3, grenzen)].append((w["x0"], w["text"]))
            vorher = None
            continue
        for s in teilen(w, a, b) if b > a and w["chars"] else [w]:
            a, b = _spalte(s["x0"] + 0.3, grenzen), _spalte(s["x1"] - 0.3, grenzen)
            zahl = ZAHL.fullmatch(s["text"])
            sp = a if a == b else b if zahl else a
            # Rest eines Satzes, der über die Grenze hinausläuft (und nicht dort beginnt, wo die nächste Zelle anfängt)
            kante = kanten[sp][0] if kanten else None
            if vorher and sp > vorher[0] and w.get("nr", 0) == vorher[3] + 1 and -0.5 <= s["x0"] - vorher[1] <= 1.6 * (s.get("leer") or 0.28 * s["gr"]) \
                    and (vorher[2] or kante is not None and not zahl) and not (kante is not None and abs(s["x0"] - kante) <= 1.2):
                sp = vorher[0]
            zellen[sp].append((s["x0"], s["text"]))
            vorher = (sp, s["x1"], _spalte(s["x1"] - 0.3, grenzen) > sp, w.get("nr", 0))
    return [" ".join(t for _, t in sorted(z, key=lambda x: x[0])) for z in zellen]


# -----------------------------------------------------------------------------
#  7. Textzeilen -> Artikelzeilen
# -----------------------------------------------------------------------------
def _spalten_art(zellen, namen, kennt):
    """Was steht in welcher Spalte? «preis», «nummer», «text» … – nach Überschrift und Inhalt."""
    arten = []
    for i, name in enumerate(namen):
        werte = [z[i] for z in zellen if z[i]]
        ziel = kennt(name) if name else None
        voll = len(werte)
        # «Artikel» kann die Nummer oder der Name sein: kurze Codes ohne Leerzeichen («LX-», «10004») sind Nummern
        if ziel == "Bezeichnung" and voll >= 3 and sum(1 for w in werte if re.fullmatch(r"[A-Z0-9][\w./\-]{1,17}", w)
                                                       and (re.search(r"\d", w) or w.endswith("-"))) >= 0.75 * voll:
            ziel = "Artikelnummer"
        if voll and sum(1 for w in werte if ist_preis(w)) >= 0.5 * voll or (ziel in PREIS_ARTEN and voll):
            arten.append("preis")
        elif ziel in NUMMER_ARTEN or ziel is None and voll >= 3 and sum(1 for w in werte if ist_nummer(w) or ist_ean(w)) >= 0.6 * voll \
                and len(set(werte)) >= 0.7 * voll:
            arten.append("nummer")
        elif ziel == "Bezeichnung" or voll and statistics.mean(len(w) for w in werte) > 14:
            arten.append("text")
        else:
            arten.append("sonst")
    return arten


def _satz(zeile, grenzen, text_kante, ganz_links):
    """Fliesstext quer über die Spalten (Hinweise, AGB)? Dann ist es keine Tabellenzeile. Beginnt der Satz genau dort,
    wo die Bezeichnungen beginnen, ist es eine lange zweite Zeile der Bezeichnung."""
    ws = zeile["woerter"]
    if len(ws) < 5 or len(_zellen(ws, 2.6)) > 1:
        return False
    spalten = _spalte(ws[-1]["x1"] - 0.3, grenzen) - _spalte(ws[0]["x0"] + 0.3, grenzen)
    if text_kante is not None and abs(ws[0]["x0"] - text_kante) <= 1.5:
        return ganz_links and spalten >= 1 and ws[-1]["x1"] > grenzen[0] + 25     # Bezeichnung in der ersten Spalte
    return spalten >= 1


def _zellen_verbinden(reihen, arten):
    """Mehrere Textzeilen eines Artikels -> eine Zeile. «LX-» + «10004» -> LX-10004, «Montage-» + «set» -> Montageset."""
    zellen = [""] * len(arten)
    for r in reihen:
        for j, t in enumerate(r):
            if not t:
                continue
            alt = zellen[j]
            if alt.endswith(("-", "/")) and arten[j] == "nummer":
                zellen[j] = alt + t
            elif re.search(r"[a-zäöü]-$", alt) and t[:1].islower() and not re.match(r"(und|oder|bzw)\b", t):
                zellen[j] = alt[:-1] + t
            else:
                zellen[j] = f"{alt} {t}".strip()
    return zellen


def _fremder_text(artikel, zellen, arten):
    """Text in der Nummernspalte einer neuen Seite, die Nummer ist aber schon fertig: Excel druckt zu lange Texte der letzten Spalte
    auf einer Zusatzseite weiter. Das gehört nicht zur Artikelnummer."""
    return any(art == "nummer" and a and not a.endswith(("-", "/")) and re.search(r"[a-zäöü]{3}", t) for a, t, art in zip(artikel, zellen, arten))


def _ohne_wiederholung(t):
    """«… und Anschlussbox für Hohldecken ox für Hohldecken»: Excel druckt das Ende langer Texte auf der nächsten Seite nochmals."""
    for m in re.finditer(" ", t):
        if len(t) - m.end() < 8:
            break
        if t[:m.start()].endswith(t[m.end():]):
            return t[:m.start()]
    return t


DEZIMAL = re.compile(r"\d[.,]\d{2,4}(?![\d.,])|[.,]\s?[-–—]{1,2}(?!\d)")


def _artikel_guete(zellen, arten):
    """+1: genau ein Artikel (mit Preis, wenn die Tabelle Preise hat). 0: unvollständig, z.B. nur die zweite Textzeile.
    -1: zwei Preise oder zwei Nummern in einer Spalte (zu viel zusammengefasst)."""
    preis = nummer = False
    for t, art in zip(zellen, arten):
        if not t or art not in ("preis", "nummer"):
            continue
        t = re.sub(r"(?<!\d)(\d{3}) (\d{3}) (\d{3})(?!\d)", r"\1\2\3", t)     # E-Nr «646 030 740» ist EINE Nummer
        teile = t.split()
        if art == "preis":
            n = len(DEZIMAL.findall(t)) or (1 if re.search(r"\d", t) else 0)
            preis = preis or n > 0
        else:
            ean = 1 if ist_ean(t) else sum(1 for x in teile if ist_ean(x))
            n = 1 if ist_ean(t) else max(ean, sum(1 for x in teile if ist_nummer(x) and not ist_ean(x)))
            nummer = nummer or n > 0
        if n > 1:
            return -1
    return 1 if preis or nummer and "preis" not in arten else 0


def _artikelbloecke(zeilen, roh, arten, trenner, waag):
    """Welche Textzeilen gehören zum gleichen Artikel? Probiert Trennlinien und verschiedene Zeilenabstände und nimmt,
    was am häufigsten genau einen Artikel ergibt. Rückgabe: Liste von Index-Listen."""
    def teilen(gleich):
        bloecke = []
        for i in range(len(zeilen)):
            if bloecke and not trenner[i] and not trenner[bloecke[-1][-1]] and zeilen[i]["seite"] == zeilen[bloecke[-1][-1]]["seite"] \
                    and gleich(zeilen[bloecke[-1][-1]], zeilen[i]):
                bloecke[-1].append(i)
            else:
                bloecke.append([i])
        return bloecke

    voll = [sum(1 for x in r if x) for r in roh]
    typisch = statistics.median([v for v in voll if v >= 2] or [2])
    ohne_merkmal = "preis" not in arten and "nummer" not in arten       # z.B. eine Zuständigkeitsliste: volle Zeilen zählen

    def punkte(bloecke):
        p = 0
        for b in bloecke:
            if trenner[b[0]]:
                continue
            if ohne_merkmal:
                n = sum(1 for i in b if voll[i] >= max(2, 0.6 * typisch))
                p += 1 if n == 1 else -n if n else -0.1
                continue
            g = _artikel_guete(_zellen_verbinden([roh[i] for i in b], arten), arten)
            p += 1 if g > 0 else -1 - 0.3 * len(b) if g < 0 else -0.1
        return p
    varianten = [teilen(lambda a, b: False)]
    paare = [(a, b) for a, b in zip(zeilen, zeilen[1:]) if a["seite"] == b["seite"]]
    abstaende = sorted({round((b["mitte"] - a["mitte"]) * 2) / 2 for a, b in paare if b["mitte"] - a["mitte"] <= 2.2 * max(a["h"], b["h"])})
    for x, y in zip(abstaende, abstaende[1:] + [1e9]):
        if y - x >= 0.9:
            grenze = min(x + 0.45 * (y - x), x + 3)
            varianten.append(teilen(lambda a, b, g=grenze: b["mitte"] - a["mitte"] <= g))
    if any(waag.values()):
        varianten.append(teilen(lambda a, b: b["mitte"] - a["mitte"] <= 6 * max(a["h"], b["h"])
                                and not any(a["mitte"] < y < b["mitte"] for y in waag.get(a["seite"], ()))))
    beste = max(range(len(varianten)), key=lambda i: (punkte(varianten[i]), i == len(varianten) - 1 and i > 0, -i))

    # Seitenwechsel mitten im Artikel: letzter Block einer Seite + erster der nächsten ergeben zusammen genau einen Artikel
    erg = []
    pflicht = {a for a in arten if a in ("preis", "nummer")}

    def ganz(b):
        z = _zellen_verbinden([roh[i] for i in b], arten)
        da = {a for t, a in zip(z, arten) if t and re.search(r"\d", t)}
        return pflicht <= da and not any(t.endswith("-") for t, a in zip(z, arten) if a == "nummer")
    for b in varianten[beste]:
        a = erg[-1] if erg else None
        if a and zeilen[a[-1]]["seite"] != zeilen[b[0]]["seite"] and not trenner[a[-1]] and not trenner[b[0]] \
                and not _fremder_text(_zellen_verbinden([roh[i] for i in a], arten), _zellen_verbinden([roh[i] for i in b], arten), arten) \
                and not (ganz(a) and ganz(b)) and _artikel_guete(_zellen_verbinden([roh[i] for i in a + b], arten), arten) > 0 \
                and (ganz(a) or _artikel_guete(_zellen_verbinden([roh[i] for i in a], arten), arten) <= 0 or not ganz(b)):
            erg[-1] = a + b
        else:
            erg.append(b)
    return erg


def _zeilen_bilden(zeilen, spalten, seiten_nach_nr, kennt):
    """Textzeilen einer Tabelle (alle Seiten) -> [{zellen, seite, art}]; mehrzeilige Artikel werden zusammengesetzt."""
    grenzen, namen = spalten["grenzen"], list(spalten["namen"])
    kanten = _linke_kanten(zeilen, grenzen)
    roh = [_in_spalten(z, grenzen, kanten) for z in zeilen]
    unter = spalten.get("unter") or []
    if unter:                                                   # Werte zur Unterkopfzeile: «646 030 740 / 882299 / 14.20»
        j, teilnamen = unter
        namen += teilnamen
        for i, r in enumerate(roh):
            werte = [t.strip() for t in re.split(r"\s+/\s+", r[j])]
            passt = len(werte) == len(teilnamen) and sum(1 for x in r if x) == 1
            roh[i] = (r[:j] + [""] + r[j + 1:] + werte) if passt else r + [""] * len(teilnamen)
    arten = _spalten_art([r for z, r in zip(zeilen, roh) if _artikelartig(z)] or roh, namen, kennt)
    preis, nummer = [i for i, a in enumerate(arten) if a == "preis"], [i for i, a in enumerate(arten) if a == "nummer"]
    raender = sorted(z["woerter"][0]["x0"] for z in zeilen if _artikelartig(z)) or [zeilen[0]["woerter"][0]["x0"]]
    links = raender[len(raender) // 20]                         # linker Rand der Tabelle (nicht der Fusszeile)
    koerper = statistics.median([w["gr"] for z in zeilen for w in z["woerter"]] or [8])
    text_spalte = next((i for i, a in enumerate(arten) if a == "text"), None)
    fett_ueblich = sum(1 for z in zeilen if all(w["fett"] for w in z["woerter"])) > 0.4 * len(zeilen)

    def titel(z, r):
        """Zwischentitel: ein einzelner Text («Neuheiten 2027»), fett oder grösser oder ganz links."""
        if len(_zellen(z["woerter"])) != 1:
            return False
        i, text, w = next(i for i, x in enumerate(r) if x), _text(z), z["woerter"][0]
        if not re.search(r"[A-Za-zÄÖÜäöü]{3}", text) or len(text) > 70 or text.endswith(("-", "/", ",")):
            return False
        hervor = all(x["fett"] for x in z["woerter"]) and not fett_ueblich or w["gr"] > 1.12 * koerper
        if hervor:
            return i != text_spalte or w["x0"] <= links + 12
        # normale Schrift: Text aus mehreren Wörtern beginnt in der Nummernspalte und läuft darüber hinaus
        return arten[0] == "nummer" and i == 0 and len(z["woerter"]) >= 2 and sum(1 for x in r if x) >= 2 and not re.search(r"\d", w["text"])

    def summe(z, r):
        return SUMME.search(_text(z)) and sum(1 for x in r if x) <= 4 and not any(re.search(r"\d", r[i]) for i in nummer if r[i])
    text_kante = kanten[text_spalte][0] if text_spalte is not None else None
    saetze = [_satz(z, grenzen, text_kante, text_spalte == 0) for z in zeilen]
    for i in range(1, len(zeilen)):                             # restliche Zeilen des gleichen Absatzes
        a, b = zeilen[i - 1], zeilen[i]
        if saetze[i - 1] and a["seite"] == b["seite"] and b["mitte"] - a["mitte"] <= 1.6 * b["h"] \
                and abs(a["woerter"][0]["x0"] - b["woerter"][0]["x0"]) <= 1.5 and len(_zellen(b["woerter"], 2.6)) == 1:
            saetze[i] = True
    trenner = [bool(satz or summe(z, r) or titel(z, r)) for satz, z, r in zip(saetze, zeilen, roh)]

    x0, x1 = links, max((w["x1"] for z in zeilen for w in z["woerter"]), default=0)
    waag = {nr: _waagrechte(s, x0, x1) for nr, s in seiten_nach_nr.items()}
    bloecke = _artikelbloecke(zeilen, roh, arten, trenner, waag)
    typisch = statistics.median([sum(1 for x in _zellen_verbinden([roh[i] for i in b], arten) if x) for b in bloecke if not trenner[b[0]]] or [2])

    eintraege = []
    for b in bloecke:
        zellen = _zellen_verbinden([roh[i] for i in b], arten)
        v = sum(1 for x in zellen if x)
        z = zeilen[b[0]]
        if trenner[b[0]]:
            art = "satz" if saetze[b[0]] else "titel" if titel(z, roh[b[0]]) else "summe"
        else:
            hat_preis = any(PREIS.match(zellen[i]) or DEZIMAL.search(zellen[i]) for i in preis if zellen[i])
            hat_nummer = any(re.search(r"\d", " ".join(zellen[i].split()[:2])) for i in nummer if zellen[i])
            if hat_preis and (v >= 2 or not nummer) or hat_nummer and v >= max(2, 0.5 * typisch) \
                    or not preis and not nummer and v >= max(2, 0.6 * typisch):
                art = "haupt"
            elif v == 1 and zellen[0] and arten[0] != "text" and re.search(r"[A-Za-zÄÖÜäöü]{3}", zellen[0]) and not re.search(r"\d{3}", zellen[0]) \
                    and len(zellen[0]) <= 60:
                art = "titel"                                   # steht allein ganz links, in der Nummernspalte
            else:
                art = "teil"
        eintraege.append({"erste": z, "letzte": zeilen[b[-1]], "zellen": zellen, "art": art, "seite": z["seite"],
                          "h": statistics.median(zeilen[i]["h"] for i in b), "text": " ".join(_text(zeilen[i]) for i in b)})
    haupt = [i for i, e in enumerate(eintraege) if e["art"] == "haupt"]
    if not haupt:
        return [], arten, namen

    def abstand(a, b):
        return b["erste"]["mitte"] - a["letzte"]["mitte"] if a["seite"] == b["seite"] else None

    # Übrig gebliebene Textzeilen (gleichmässiger Zeilenabstand, Seitenwechsel) dem richtigen Artikel zuteilen
    zu = {}
    ecken = [-1] + haupt + [len(eintraege)]
    for vor, nach in zip(ecken, ecken[1:]):
        a = eintraege[vor] if vor >= 0 else None
        b = eintraege[nach] if nach < len(eintraege) else None
        lauf = []
        letzter = a
        for i in range(vor + 1, nach):                          # vom Artikel oberhalb weg, solange nichts dazwischen steht
            e = eintraege[i]
            if e["art"] != "teil" or letzter is None or a["seite"] != e["seite"] and _fremder_text(a["zellen"], e["zellen"], arten):
                break
            d = abstand(letzter, e)
            if d is not None and d > 2.6 * max(e["h"], letzter["h"]):
                break
            lauf.append(i)
            letzter = e
        for i in lauf:
            zu[i] = vor
        if b is not None:                                       # vor dem ersten Artikel einer Seite: mittig ausgerichtet
            unten = b
            for i in range(nach - 1, vor, -1):
                e = eintraege[i]
                if e["art"] != "teil" or i in zu:
                    break
                d = abstand(e, unten)
                if d is None or d > 1.5 * e["h"]:
                    break
                zu[i] = nach
                unten = e

    teile, ergebnis, gruppe = {}, [], ""
    for i, ziel in zu.items():
        teile.setdefault(ziel, []).append(i)
    for i, e in enumerate(eintraege):
        if e["art"] == "haupt":
            zellen = _zellen_verbinden([eintraege[k]["zellen"] for k in sorted(teile.get(i, []) + [i])], arten)
            zellen = [_ohne_wiederholung(t) if art == "text" else t for t, art in zip(zellen, arten)]
            ergebnis.append({"zellen": zellen, "seite": e["seite"], "art": "artikel", "gruppe": gruppe})
            continue
        if e["art"] == "titel":
            gruppe = e["text"]
        if i not in zu:
            ergebnis.append({"zellen": e["zellen"], "seite": e["seite"], "art": e["art"], "gruppe": gruppe, "text": e["text"]})
    return ergebnis, arten, namen


# -----------------------------------------------------------------------------
#  8. Alles zusammen
# -----------------------------------------------------------------------------
def _namen_gleich(a, b):
    na, nb = [re.sub(r"\W+", "", z["name"].lower()) for z in a], [re.sub(r"\W+", "", z["name"].lower()) for z in b]
    gleich = len(set(na) & set(nb))
    return gleich >= 0.7 * max(len(set(na)), len(set(nb)))


def _bloecke(kopf):
    """«Art.-Nr. | Bezeichnung | Preis | Art.-Nr. | Bezeichnung | Preis» -> 3 Spalten pro Block (sonst alle)."""
    namen = [re.sub(r"\W+", "", z["name"].lower()) for z in kopf]
    for k in range(2, len(namen) // 2 + 1):
        if len(namen) % k == 0 and all(namen[i] == namen[i % k] for i in range(len(namen))):
            return k
    return len(namen)


def _passt_zu(zeilen, layout):
    """Wie gut passen die Zeilen einer Seite ohne Kopfzeile zu einem Spaltenaufbau?"""
    mess = [z for z in zeilen if _artikelartig(z)]
    if not mess:
        return 0
    profil = layout.setdefault("profil", _kanten_profil([z for z in layout["zeilen"] if _artikelartig(z)] or layout["zeilen"]))
    return _aehnlich(_kanten_profil(mess), profil)


def lesen(pdf_bytes, kennt, fortschritt=None, ocr=None):
    """Hauptfunktion. Rückgabe dict:
      tabellen  [{namen, arten, zeilen: [{zellen, seite, art, gruppe}], methode}]
      seiten, text [pro Seite], bildseiten, ocr_seiten, ocr_fehler, nebeneinander (1 = normal)"""
    seiten, ocr_fehler = seiten_lesen(pdf_bytes, fortschritt, ocr)
    info = {"seiten": len(seiten), "text": [s["text"] for s in seiten], "ocr_fehler": ocr_fehler,
            "bildseiten": [s["nr"] for s in seiten if s.get("bildseite")],
            "ocr_seiten": [s["nr"] for s in seiten if s.get("ocr")]}
    _raender_weg(seiten, kennt)
    seiten, info["nebeneinander"] = _nebeneinander(seiten, kennt)
    nach_nr = {s["nr"]: s for s in seiten}

    # Kopfzeilen suchen und die Zeilen ihrem Spaltenaufbau («layout») zuteilen
    layouts, offen, aktuell = [], [], None
    for s in seiten:
        koepfe = _koepfe(s["zeilen"], kennt)
        start = 0
        for k in koepfe + [None]:
            ende = k["von"] if k else len(s["zeilen"])
            stueck = s["zeilen"][start:ende]
            if stueck:
                if aktuell is None:
                    offen.append((s["nr"], stueck))
                elif start == 0 and len(layouts) > 1:           # Seite ohne Kopfzeile: bester bekannter Aufbau
                    ziel = max(layouts, key=lambda la: (_passt_zu(stueck, la), la is aktuell))
                    ziel["zeilen"] += stueck
                    aktuell = ziel
                else:
                    aktuell["zeilen"] += stueck
            if k:
                gleich = next((la for la in layouts if _namen_gleich(la["kopf"], k["zellen"])), None)
                if gleich is None:
                    gleich = {"kopf": k["zellen"], "kopfzeilen": s["zeilen"][k["von"]:k["bis"] + 1], "zeilen": [], "seite0": s["nr"]}
                    layouts.append(gleich)
                else:                                           # gleiche Tabelle, Seite evtl. seitlich verschoben
                    versatz = statistics.median(a["x0"] - b["x0"] for a, b in zip(k["zellen"], gleich["kopf"])) if len(k["zellen"]) == len(gleich["kopf"]) else 0
                    if 3 < abs(versatz) < 80:
                        for z in s["zeilen"][k["bis"] + 1:]:
                            z["woerter"] = [_verschoben(w, -versatz) for w in z["woerter"]]
                aktuell = gleich
                start = k["bis"] + 1
    if not layouts and offen:
        layouts = [{"kopf": None, "zeilen": [z for _, st in offen for z in st], "seite0": offen[0][0]}]

    tabellen = []
    for la in layouts:
        zeilen = la["zeilen"]
        if not zeilen:
            continue
        breite = max([w["x1"] for z in zeilen for w in z["woerter"]] + [z["x1"] for z in la["kopf"] or []]) + 5
        linien = _linien_der_tabelle(zeilen, nach_nr)
        kopf = la["kopf"]
        if kopf:
            if len(linien) >= 3:
                kopf = _kopf_aus_linien(kopf, la["kopfzeilen"], linien, kennt)
            else:
                kopf = _kopf_nach_daten(kopf, la["kopfzeilen"], zeilen, breite, kennt)
            kopf = _spalten_ohne_namen(kopf, zeilen, linien, breite)
        else:
            kopf = _spalten_ohne_kopf(zeilen, linien, breite)
            if not kopf:
                continue
        grenzen = _grenzen(kopf, zeilen, linien, breite)
        k = _bloecke(kopf) if la["kopf"] else len(kopf)
        teile = []
        for von in range(0, len(kopf), k):                      # Blöcke nebeneinander einzeln auswerten
            x_von = grenzen[von - 1] if von else -1e9
            x_bis = grenzen[von + k - 1] if von + k - 1 < len(grenzen) else 1e9
            zs = zeilen
            if k < len(kopf):
                zs = [{**z, "woerter": ws} for z in zeilen if (ws := [w for w in z["woerter"] if x_von <= (w["x0"] + w["x1"]) / 2 < x_bis])]
            unter = next(((i, z["unter"]) for i, z in enumerate(kopf[von:von + k]) if z.get("unter")), None)
            sp = {"grenzen": grenzen[von:von + k - 1], "namen": [z["name"] for z in kopf[von:von + k]], "unter": unter}
            teile.append(_zeilen_bilden(zs, sp, nach_nr, kennt))
        reihen = [r for t, *_ in teile for r in t]
        if len(teile) > 1:                                      # Seite für Seite: zuerst der linke, dann der rechte Block
            reihen = [r for nr in sorted({r["seite"] for r in reihen}) for t, *_ in teile for r in t if r["seite"] == nr]
        if any(r["art"] == "artikel" for r in reihen):
            tabellen.append({"namen": teile[0][2], "arten": teile[0][1], "zeilen": reihen,
                             "methode": "Linien" if len(linien) >= 3 else "Text", "mit_kopf": bool(la["kopf"])})
    info["tabellen"] = tabellen
    return info


def _linien_der_tabelle(zeilen, nach_nr):
    """Senkrechte Linien, die auf den meisten Seiten dieser Tabelle vorkommen."""
    pro_seite = {}
    for z in zeilen:
        a = pro_seite.setdefault(z["seite"], [z["top"], z["bottom"]])
        a[0], a[1] = min(a[0], z["top"]), max(a[1], z["bottom"])
    gruppen = []
    for nr, (oben, unten) in pro_seite.items():
        for x in _senkrechte(nach_nr[nr], oben, unten):
            g = next((g for g in gruppen if abs(g[0] - x) <= 3), None)
            if g:
                g[1] += 1
            else:
                gruppen.append([x, 1])
    return sorted(x for x, n in gruppen if n >= 0.5 * len(pro_seite))


def _spalten_ohne_namen(kopf, zeilen, linien, breite):
    """Spalten, über denen keine Überschrift steht (bei Linien: jedes Feld zwischen zwei Linien ist eine Spalte)."""
    if len(linien) < 3:
        return kopf
    mess = [z for z in zeilen if _artikelartig(z)] or zeilen
    erg = list(kopf)
    for a, b in zip(linien, linien[1:]):
        if b - a < 6 or any(a - 1 < (z["x0"] + z["x1"]) / 2 < b + 1 for z in kopf) or any(z["x0"] < a and z["x1"] > b for z in kopf):
            continue
        voll = sum(1 for z in mess if any(a < (w["x0"] + w["x1"]) / 2 < b for w in z["woerter"]))
        if voll >= 0.15 * len(mess):
            erg.append({"name": "", "x0": a + 1, "x1": b - 1, "einzeln": True, "woerter": []})
    return sorted(erg, key=lambda z: z["x0"])
