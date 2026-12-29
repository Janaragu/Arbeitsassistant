"""
folien_plan.py – aus Tabellen und Text einen Folienplan machen

Für jede Tabelle wird überlegt, was sie zeigt: Vergleich zweier Jahre, Verlauf über die Zeit, Rangliste, lange Liste oder
einzelne Kennzahlen. Daraus entstehen Diagramme und Tabellen mit einem Satz, der die wichtigste Zahl nennt. Alles ist
gerechnet, nichts ist geraten oder von einer KI formuliert. Der Plan ist ein einfaches Wörterbuch: Die Oberfläche zeigt
ihn an, und man kann Titel, Darstellung und Reihenfolge ändern, bevor PowerPoint oder PDF entsteht.
"""

import datetime as dt
import re

from excel_lesen import APO, JAHR, MINUS, MONATE, NUMMER, Tabelle, Text, _ist_zahl, periode, tausend, zahl_text

PAARE = ((r"alt|bisher|vorher|vorjahr|vj|plan|soll|budget|ziel", r"neu|aktuell|nachher|jahr|akt|ist|effektiv|heute"),)
DELTA = re.compile(r"^\s*(Δ|delta|diff|differenz|veränderung|abweichung|wachstum|zuwachs|\+/-|%|in %)", re.IGNORECASE)
NAME = re.compile(r"bezeichnung|name|artikel|produkt|gruppe|kategorie|lieferant|hersteller|marke|kunde|pm\b|monat|quartal|woche|jahr|region|filiale|abteilung|thema|kanal", re.IGNORECASE)
AUSBLICK = re.compile(r"forecast|\bfc\b|hochrechnung|\bhr\b|prognose|plan|budget|ziel|erwartet|schätzung", re.IGNORECASE)
ALLGEMEIN = re.compile(r"^(tabelle|sheet|blatt|table|feuil)\s*\d*$", re.IGNORECASE)
MAX_BALKEN = 14
FORMEN = {"saeulen": "Säulen", "balken": "Balken", "linie": "Linie", "gestapelt": "Gestapelt", "tabelle": "Tabelle"}


# -----------------------------------------------------------------------------
#  Was zeigt die Tabelle?
# -----------------------------------------------------------------------------
def _basis(name):
    """«Umsatz 2026 Y2D (CHF)» -> «umsatz»: gleiche Grösse in verschiedenen Zeiträumen erkennen."""
    n = JAHR.sub(" ", name.lower())
    n = re.sub(r"\(.*?\)|\[.*?\]|\by2d\b|\bytd\b|\bhr\b|\bfc\b|\bchf\b|\beur\b|\bin\b|\balt\b|\bneu\b|\bbisher\b|\baktuell\b|\bvorjahr\b|\bvj\b|\bplan\b|\bist\b|\bsoll\b|\bbudget\b|%", " ", n)
    return " ".join(re.sub(r"[^a-zäöüéè0-9 ]", " ", n).split())


def _eindeutig(t, c):
    w = [z[c].text for z in t.daten() if z[c].text]
    return len(set(w)) / len(w) if w else 0


def zeitachse(t, c):
    """Ist diese Spalte eine Zeit (Monate, Quartale, Jahre, Daten) in richtiger Reihenfolge?"""
    s, zeilen = t.spalten[c], t.daten()
    if len(zeilen) < 2:
        return False
    if s.art == "datum":
        w = [z[c].wert for z in zeilen]
    elif s.art == "jahr":
        w = [z[c].wert for z in zeilen]
    else:
        w = [periode(z[c].text) for z in zeilen]
    if any(x is None for x in w):
        return False
    try:
        return all(a < b for a, b in zip(w, w[1:])) or all(a > b for a, b in zip(w, w[1:]))
    except TypeError:
        return False


def achse(t):
    """Spalte mit den Beschriftungen (oder None)."""
    beste = None
    for c, s in enumerate(t.spalten):
        if s.art in ("zahl", "prozent"):
            continue
        zeit = zeitachse(t, c)
        voll = sum(1 for z in t.daten() if z[c].text) / max(1, len(t.daten()))
        p = 5 * voll + 6 * _eindeutig(t, c) + (5 if zeit else 0) + (2 if NAME.search(s.name) else 0) - c * 0.6 - (6 if s.art == "nummer" else 0)
        p -= 4 if s.art == "datum" and not zeit else 0
        if voll > 0.5 and (beste is None or p > beste[0]):
            beste = (p, c)
    return beste[1] if beste else None


def masse(t):
    """Zahlenspalten, nach Grösse gruppiert: [[Spalten], …] – die wichtigste Gruppe zuerst."""
    gruppen = {}
    for c, s in enumerate(t.spalten):
        if s.art not in ("zahl", "prozent") or DELTA.search(s.name):
            continue
        b = _basis(s.name)
        k = (s.art, b if b else "", s.einheit if not b else "")
        gruppen.setdefault(k, []).append(c)
    if len(gruppen) > 1:                                          # «Umsatz CHF» und «Kosten CHF»: gleiche Einheit, zusammen vergleichbar
        nach_einheit = {}
        for k, l in gruppen.items():
            e = t.spalten[l[0]].einheit
            nach_einheit.setdefault((k[0], e) if e and all(len(x) == 1 for x in gruppen.values()) and t.spalten[l[0]].addierbar else k, []).extend(l)
        gruppen = nach_einheit
    return sorted(gruppen.values(), key=lambda l: (not t.spalten[l[0]].addierbar, -min(len(l), 2), l[0]))


def paar(t, spalten):
    """(alt, neu), wenn genau zwei Spalten denselben Wert zu zwei Zeitpunkten zeigen."""
    if len(spalten) != 2:
        return None
    a, b = (t.spalten[c].name for c in spalten)
    ja, jb = JAHR.search(a), JAHR.search(b)
    if ja and jb and ja.group(1) != jb.group(1):
        return tuple(spalten) if ja.group(1) < jb.group(1) else tuple(reversed(spalten))
    for alt, neu in PAARE:
        x, y = re.compile(rf"\b({alt})\b", re.IGNORECASE), re.compile(rf"\b({neu})\b", re.IGNORECASE)
        if x.search(a) and y.search(b) and not x.search(b):
            return tuple(spalten)
        if x.search(b) and y.search(a) and not x.search(a):
            return tuple(reversed(spalten))
    return None


def quer(t):
    """Zeit steht in den Überschriften (Jan, Feb, März …) und jede Zeile ist eine Reihe: Liste der Spalten oder None."""
    cs = [c for c, s in enumerate(t.spalten) if s.art in ("zahl", "prozent") and periode(s.name) is not None and not DELTA.search(s.name)]
    if len(cs) < 4:
        return None
    w = [periode(t.spalten[c].name) for c in cs]
    return cs if all(a < b for a, b in zip(w, w[1:])) else None


def _kennzahlen_blatt(t):
    """Wenige Zeilen «Name | Wert» mit verschiedenen Einheiten: als grosse Zahlen zeigen."""
    zeilen = t.daten()
    if len(t.spalten) != 2 or not 1 <= len(zeilen) <= 6 or t.spalten[0].art != "text" or not all(z[0].text and z[1].text for z in zeilen):
        return False
    formate = {z[1].format for z in zeilen}
    return (len(formate) > 1 or t.spalten[1].art == "text") and any(re.search(r"\d", z[1].text) for z in zeilen) and all(len(z[1].text) <= 14 for z in zeilen)


# -----------------------------------------------------------------------------
#  Zahlen für ein Diagramm zusammenstellen
# -----------------------------------------------------------------------------
def _summe(werte):
    w = [x for x in werte if _ist_zahl(x)]
    return sum(w) if w else None


def daten(eintrag, teile):
    """Kategorien und Reihen für einen Diagramm-Eintrag. Jede Reihe: {name, werte, format, orte, spalte}."""
    t = teile[eintrag["teil"]]
    werte, a = eintrag["werte"], eintrag["achse"]
    zeilen = [z for z in t.daten() if a is None or z[a].text]
    if eintrag.get("quer"):
        kat = [t.spalten[c].name for c in werte]
        reihen = [{"name": z[a].text if a is not None else f"Zeile {i + 1}", "werte": [z[c].wert if _ist_zahl(z[c].wert) else None for c in werte],
                   "orte": [z[c].ort for c in werte], "format": _format(t.spalten[werte[0]]), "spalte": werte[0]} for i, z in enumerate(zeilen)]
        return {"kategorien": kat, "reihen": reihen[:6], "zeit": True, "paar": None, "rest": max(0, len(reihen) - 6), "tabelle": t}
    if eintrag.get("gruppe") is not None:                          # lange Liste: Summe je Kategorie
        g, c, topf = eintrag["gruppe"], werte[0], {}
        for z in t.daten():
            if _ist_zahl(z[c].wert):
                topf.setdefault(z[g].text or "ohne Angabe", []).append(z[c])
        punkte = [(k, _summe(x.wert for x in l), "+".join(x.ort for x in l)) for k, l in topf.items()]
        punkte.sort(key=lambda p: -p[1])
        reihen = [{"name": t.spalten[c].name, "werte": [p[1] for p in punkte], "orte": [p[2] for p in punkte], "format": _format(t.spalten[c]), "spalte": c}]
        d = {"kategorien": [p[0] for p in punkte], "reihen": reihen, "zeit": False, "paar": None, "rest": 0, "tabelle": t}
        return kuerzen(d, eintrag.get("top") or MAX_BALKEN, True)
    d = {"kategorien": [z[a].text if a is not None else str(i + 1) for i, z in enumerate(zeilen)], "zeit": a is not None and zeitachse(t, a), "rest": 0, "tabelle": t,
         "reihen": [{"name": n, "werte": [z[c].wert if _ist_zahl(z[c].wert) else None for z in zeilen], "orte": [z[c].ort for z in zeilen],
                     "format": _format(t.spalten[c]), "spalte": c} for c, n in zip(werte, reihennamen(t, werte))]}
    p = paar(t, werte)
    d["paar"] = p
    if p:
        d["reihen"].sort(key=lambda r: p.index(r["spalte"]))
    if d["zeit"] and len(zeilen) > 1 and a is not None:             # neueste zuerst in der Liste: im Diagramm von links nach rechts
        w = [z[a].wert if t.spalten[a].art in ("datum", "jahr") else periode(z[a].text) for z in zeilen]
        if w[0] > w[-1]:
            d["kategorien"].reverse()
            for r in d["reihen"]:
                r["werte"].reverse()
                r["orte"].reverse()
    elif eintrag.get("sortieren") or (eintrag.get("top") and len(zeilen) > eintrag["top"]):
        sortieren(d)
        if eintrag.get("top"):
            d = kuerzen(d, eintrag["top"], all(t.spalten[c].addierbar for c in werte))
    return d


def sortieren(d):
    """Grösste zuerst (bei zwei Jahren zählt das neue)."""
    haupt = d["reihen"][-1]["werte"] if d["paar"] else d["reihen"][0]["werte"]
    folge = sorted(range(len(haupt)), key=lambda i: (haupt[i] is None, -(haupt[i] or 0)))
    d["kategorien"] = [d["kategorien"][i] for i in folge]
    for r in d["reihen"]:
        r["werte"], r["orte"] = [r["werte"][i] for i in folge], [r["orte"][i] for i in folge]
    return d


def kuerzen(d, n, mit_rest):
    """Nur die n grössten; der Rest als eine Säule «Übrige», wenn man die Werte zusammenzählen darf."""
    m = len(d["kategorien"])
    if m <= n:
        return d
    k = n - 1 if mit_rest else n
    d["rest"] = m - k
    for r in d["reihen"]:
        rest, orte = r["werte"][k:], r["orte"][k:]
        r["werte"], r["orte"] = r["werte"][:k], r["orte"][:k]
        if mit_rest:
            r["werte"].append(_summe(rest))
            r["orte"].append("+".join(o for o in orte if o))
    d["kategorien"] = d["kategorien"][:k] + ([f"Übrige ({m - k})"] if mit_rest else [])
    return d


def _format(s):
    """Zahlenformat für Beschriftungen: das aus Excel, sonst mit Tausendertrennung und so vielen Stellen wie nötig."""
    if s.format.lower() in ("general", "standard", "@"):
        return "#,##0" + ("." + "0" * s.stellen if s.stellen else "") + ('"%"' if s.art == "prozent" else "")
    return re.sub(r"\[(Red|Rot|Black|Schwarz|Blue|Blau|Color\d+)\]", "", s.format, flags=re.IGNORECASE)


# -----------------------------------------------------------------------------
#  Ein Satz zur Folie – gerechnet aus denselben Zahlen
# -----------------------------------------------------------------------------
def _mit(v, code, einheit="", zeichen=False):
    """«+91’200 CHF» – ab 10’000 ohne Rappen"""
    if abs(v) >= 10_000 and "%" not in code:
        code = re.sub(r"\.0+", "", code)
    t = zahl_text(abs(v) if zeichen else v, code)
    if einheit and einheit not in ("%",) and einheit.lower() not in t.lower():
        t = f"{t} {einheit}"
    return (("+" if v > 0 else MINUS if v < 0 else "±") + t) if zeichen else t


def prozent(x):
    """0.0866 -> «+8.7%», 0.1037 -> «+10%» (gleich wie im Jahresgespräch)"""
    p = abs(x) * 100
    s = tausend(p, 0) if p >= 9.95 else tausend(p, 1)
    return ("+" if x > 0 else MINUS if x < 0 else "") + s + "%"


def wachstum(a, b):
    """Veränderung in Prozent – nur, wenn sie etwas aussagt (nicht bei negativen Werten oder null)."""
    return prozent(b / a - 1) if a and a > 0 and b is not None and b >= 0 else ""


def anteil(x):
    return tausend(x * 100, 0 if x >= 0.0995 else 1) + "%"


def _jahr_oder_name(name):
    m = JAHR.search(name)
    rest = " ".join(re.sub(r"\(.*?\)|\bCHF\b|\bEUR\b", "", name).split())
    return m.group(1) if m and len(rest) > 18 else rest


def platz_fuer_zahlen(d, form):
    """Ist das Diagramm so klein, dass rechts daneben grosse Zahlen Platz haben?"""
    n, k = len(d["kategorien"]), len(d["reihen"])
    if form == "balken":
        return n <= 8 and k == 1
    return form in ("saeulen", "gestapelt") and not d["zeit"] and n * max(74, k * 44 + 34) <= 570


def aussage(eintrag, teile):
    """Die wichtigste Zahl in einem Satz. Leer, wenn es nichts Eindeutiges zu sagen gibt.
    Stehen die Totale schon gross neben dem Diagramm, nennt der Satz das Auffälligste."""
    if eintrag["art"] != "diagramm":
        return ""
    d = daten(eintrag, teile)
    t = d["tabelle"]
    r = d["reihen"]
    if not r:
        return ""
    s = t.spalten[r[0]["spalte"]]
    code, einheit, kat = r[0]["format"], s.einheit, d["kategorien"]
    if d["paar"] and len(r) == 2:
        alt, neu = r
        beide = [(k, a, b) for k, a, b in zip(kat, alt["werte"], neu["werte"]) if a is not None and b is not None and not k.startswith("Übrige (")]
        if not beide:
            return ""
        na = _jahr_oder_name(alt["name"])
        if s.addierbar:
            fehlt = sum(1 for a, b in zip(alt["werte"], neu["werte"]) if (a is None) != (b is None))
            sa, sb = _summe(alt["werte"]), _summe(neu["werte"])
            if eintrag.get("grosse_zahlen") and len(beide) > 1 and not fehlt:
                k, a, b = max(beide, key=lambda x: x[2] - x[1])
                k2, a2, b2 = min(beide, key=lambda x: x[2] - x[1])
                plus = f"{k} wächst am stärksten: {_mit(b - a, code, einheit, True)}" + (f" ({wachstum(a, b)})" if wachstum(a, b) else "") if b > a else ""
                minus = f"{k2} geht zurück: {_mit(b2 - a2, code, einheit, True)}" + (f" ({wachstum(a2, b2)})" if wachstum(a2, b2) else "") if b2 < a2 else ""
                return ". ".join(x for x in (plus, minus) if x) or f"Alles unverändert gegenüber {na}"
            text = f"Total {_mit(sb, code, einheit)}, {_mit(sb - sa, code, einheit, True)}" + (f" ({wachstum(sa, sb)})" if wachstum(sa, sb) else "") + f" gegenüber {na}"
            if fehlt:
                text += f" (bei {fehlt} {'fehlt' if fehlt == 1 else 'fehlen'} ein Wert)"
            if len(beide) > 2:
                k, a, b = max(beide, key=lambda x: x[2] - x[1]) if sb >= sa else min(beide, key=lambda x: x[2] - x[1])
                if (b - a) * (sb - sa) > 0:
                    text += f". {'Stärkstes Plus' if sb > sa else 'Grösster Rückgang'}: {k} ({_mit(b - a, code, einheit, True)})"
            return text
        hoch = sum(1 for _, a, b in beide if b > a)
        tief = sum(1 for _, a, b in beide if b < a)
        k, a, b = max(beide, key=lambda x: abs(x[2] / x[1] - 1) if wachstum(x[1], x[2]) else 0)
        return f"{hoch} höher und {tief} tiefer als {na}" + (f". Grösste Änderung: {k} ({wachstum(a, b)})" if wachstum(a, b) and b != a else "")
    w = [(k, v) for k, v in zip(kat, r[0]["werte"]) if v is not None]
    if len(w) < 2:
        return ""
    if eintrag.get("quer") or len(r) > 1:
        if not s.addierbar or eintrag.get("quer") and len(r) == 1:
            return ""
        summen = [(q["name"], _summe(q["werte"])) for q in r if _summe(q["werte"]) is not None]
        if len(summen) < 2 or d["rest"] and eintrag.get("quer"):
            return ""
        return "Total: " + ", ".join(f"{_jahr_oder_name(n)} {_mit(v, code, einheit)}" for n, v in summen[:4])
    if d["zeit"]:
        k, v = max(w, key=lambda x: x[1])
        text = f"Höchster Wert: {k} mit {_mit(v, code, einheit)}"
        if s.addierbar:
            text = f"Total {_mit(_summe(x for _, x in w), code, einheit)}. " + text
        if w[-1][0] != k and wachstum(w[-2][1], w[-1][1]):
            text += f"; {w[-1][0]} {wachstum(w[-2][1], w[-1][1])} gegenüber {w[-2][0]}"
        return text
    echte = [x for x in w if not x[0].startswith("Übrige (")]
    k, v = max(echte, key=lambda x: x[1])
    if s.addierbar and all(x >= 0 for _, x in w):
        summe = _summe(x for _, x in w)
        if not summe:
            return ""
        return ("" if eintrag.get("grosse_zahlen") else f"Total {_mit(summe, code, einheit)}. ") + f"{k} ist mit {anteil(v / summe)} am grössten"
    k2, v2 = min(echte, key=lambda x: x[1])
    return f"Am höchsten: {k} ({_mit(v, code, einheit)}), am tiefsten: {k2} ({_mit(v2, code, einheit)})"


def seitenzahlen(eintrag, teile):
    """Zwei bis drei grosse Zahlen neben ein kleines Diagramm: [(Zahl, Beschriftung)]"""
    d = daten(eintrag, teile)
    t, r = d["tabelle"], d["reihen"]
    if not r or not t.spalten[r[0]["spalte"]].addierbar or eintrag.get("quer"):
        return []
    s, code = t.spalten[r[0]["spalte"]], r[0]["format"]
    if d["paar"] and len(r) == 2:
        a, b = _summe(r[0]["werte"]), _summe(r[1]["werte"])
        if a is None or b is None:
            return []
        return [(_mit(b, code, s.einheit), f"Total {_jahr_oder_name(r[1]['name'])}"),
                (wachstum(a, b) or _mit(b - a, code, s.einheit, True), f"gegenüber {_jahr_oder_name(r[0]['name'])}" + (f": {_mit(b - a, code, s.einheit, True)}" if wachstum(a, b) else ""))]
    if len(r) == 1 and _summe(r[0]["werte"]) is not None:
        return [(_mit(_summe(r[0]["werte"]), code, s.einheit), "Total")]
    return []


# -----------------------------------------------------------------------------
#  Plan
# -----------------------------------------------------------------------------
def form_waehlen(d):
    """Passende Darstellung: Zeit -> Linie oder Säulen, sonst Säulen bei kurzen Namen und Balken bei langen."""
    n, k = len(d["kategorien"]), len(d["reihen"])
    lang = max((len(max(x.split(), key=len, default="")) for x in d["kategorien"]), default=0)
    if d["zeit"]:
        return "linie" if n > 12 or (k > 1 and n * k > 16) else "saeulen"
    if n * k > 16 or n > 7 or lang > 15 or (n > 4 and max(len(x) for x in d["kategorien"]) > 24):
        return "balken"
    return "saeulen"


def titel_von(t, zusatz=""):
    if t.titel:
        return t.titel
    if t.blatt and not ALLGEMEIN.match(t.blatt):
        return t.blatt.replace("_", " ").strip()
    return zusatz or "Übersicht"


def messname(s):
    """Name einer Zahlenspalte ohne Einheit: «Umsatz 2026 (CHF)» -> «Umsatz 2026»"""
    n = re.sub(r"\((?:in )?(?:T?CHF|T?EUR|T?USD|€|\$|%|Stk\.?|Mio\.?.*?)\)|\[.*?\]|\bin (?:T?CHF|T?EUR|T?USD|%)|\b(?:T?CHF|T?EUR|T?USD)\b|%", " ", s.name)
    return " ".join(n.split()).strip(" ,;:-") or s.name


def reihennamen(t, werte):
    """Kurze Namen für die Legende: «Umsatz 2025 CHF», «Umsatz 2026 CHF» -> «2025», «2026» (die Grösse steht im Titel)."""
    namen = [messname(t.spalten[c]) for c in werte]
    if len(namen) < 2 or len({_basis(t.spalten[c].name) for c in werte}) > 1:
        return namen if len(set(namen)) == len(namen) else [t.spalten[c].name for c in werte]
    worte = [n.split() for n in namen]
    gleich = set(worte[0]).intersection(*worte[1:])
    kurz = [" ".join(w for w in ws if w not in gleich) for ws in worte]
    return kurz if all(re.match(r"\d{4}|[QK]W?\d", k) for k in kurz) and len(set(kurz)) == len(kurz) else namen


def _mit_groesse(titel, t, werte):
    """Titel um die gezeigte Grösse ergänzen, wenn sie sonst nirgends steht («Lieferanten: Umsatz 2026»)."""
    namen = list(dict.fromkeys(messname(t.spalten[c]) for c in werte))
    basis = _basis(t.spalten[werte[0]].name)
    if not basis or basis.split()[0][:5] in titel.lower() or len(namen) > 1 and len({_basis(t.spalten[c].name) for c in werte}) > 1:
        return titel
    gross = re.search(re.escape(basis.split()[0]), t.spalten[werte[0]].name, re.IGNORECASE)
    zusatz = namen[0] if len(namen) == 1 else (gross.group(0) if gross else basis.capitalize())
    return zusatz if titel == "Übersicht" else f"{titel}: {zusatz}"


def _name_schoen(name):
    s = re.sub(r"\.[^.]+$", "", name)
    s = " ".join(re.sub(r"[_]+", " ", s).split())
    return s[:1].upper() + s[1:]


def eintraege(teile):
    """Ein Eintrag pro Folie (Tabellen über mehrere Folien zählen als ein Eintrag)."""
    aus = []

    def neu(**k):
        aus.append({"id": f"f{len(aus) + 1}", "aus": False, "titel": "", "unter": "", "unter_auto": True, **k})
        return aus[-1]
    for i, t in enumerate(teile):
        if isinstance(t, Text):
            if t.punkte or t.titel:
                neu(art="text", teil=i, titel=t.titel if t.punkte else titel_von(Tabelle("", t.blatt)), punkte=list(t.punkte or [t.titel]))
            continue
        zeilen = t.daten()
        if not zeilen:
            continue
        name = titel_von(t)
        if _kennzahlen_blatt(t):
            neu(art="kennzahlen", teil=i, titel=name if name != "Übersicht" else "Kennzahlen")
            continue
        a, gruppen, w, n = achse(t), masse(t), quer(t), len(zeilen)
        gezeigt = set()
        if w and a is not None and n >= 1:
            e = neu(art="diagramm", teil=i, titel=name, achse=a, werte=w, quer=True, sortieren=False, top=None, gruppe=None)
            d = daten(e, teile)
            e["form"] = form_waehlen(d)
            gezeigt = {a, *w} if n <= 6 else set()
        elif gruppen and a is not None and n >= 2:
            haupt = gruppen[0][:4]
            zeit = zeitachse(t, a)
            if n <= MAX_BALKEN or (zeit and n <= 60):
                e = neu(art="diagramm", teil=i, titel=_mit_groesse(name, t, haupt), achse=a, werte=haupt, quer=False, sortieren=False, top=None, gruppe=None)
                gezeigt = {a, *haupt} if n <= 14 else set()
            else:
                s = t.spalten[haupt[0]]
                kat = next((c for c, x in enumerate(t.spalten) if x.art == "text" and c != a and 2 <= len({z[c].text for z in zeilen}) <= max(12, n // 4) and not NUMMER.search(x.name)), None)
                if kat is not None and s.addierbar:
                    e = neu(art="diagramm", teil=i, titel=f"{messname(s)} nach {t.spalten[kat].name}", achse=kat, werte=[haupt[0]], quer=False, sortieren=True, top=10, gruppe=kat)
                elif s.addierbar or t.spalten[haupt[0]].art == "zahl":
                    e = neu(art="diagramm", teil=i, titel=f"Die 10 grössten nach {messname(s)}", achse=a, werte=haupt, quer=False, sortieren=True, top=10 if not s.addierbar else 11, gruppe=None)
                else:
                    e = None
            if e:
                d = daten(e, teile)
                e["form"] = form_waehlen(d)
                e["grosse_zahlen"] = platz_fuer_zahlen(d, e["form"]) and bool(seitenzahlen(e, teile))
        if set(range(len(t.spalten))) - gezeigt or n > MAX_BALKEN:
            hat_bild = bool(aus) and aus[-1]["art"] == "diagramm" and aus[-1].get("teil") == i
            rest = [c for c in range(len(t.spalten)) if c not in gezeigt]
            nur_delta = hat_bild and gezeigt and all(DELTA.search(t.spalten[c].name) for c in rest)
            neu(art="tabelle", teil=i, titel=f"{name}: Zahlen im Detail" if hat_bild else name, spalten=list(range(len(t.spalten))), zeilen="alle" if n <= 60 else "15",
                aus=bool(nur_delta))
    for e in aus:
        if e["art"] == "diagramm":
            e["unter"] = aussage(e, teile)
    return aus


def erstellen(teile, name="", person="", heute=None):
    """Vollständiger Plan aus gelesenen Teilen."""
    heute = heute or dt.date.today()
    liste = eintraege(teile)
    titel = _name_schoen(name) if name else (liste[0]["titel"] if liste else "Präsentation")
    fuss = f"{heute.day}. {MONATE[heute.month - 1]} {heute.year}" + (f"  |  {person}" if person else "")
    return {"titel": titel, "untertitel": "", "fuss": fuss, "quelle": name, "folien": [{"id": "titel", "art": "titel", "titel": titel, "unter": "", "aus": False}, *liste,
                                                                                         {"id": "schluss", "art": "schluss", "titel": "Herzlichen Dank!", "unter": "", "aus": True}]}


def aus_text(text):
    """Stichworte -> Teile. Leerzeile oder «#» beginnt eine neue Folie, die erste Zeile ist ihr Titel, «-» sind Punkte."""
    teile, block = [], []

    def zu():
        zeilen = [z for z in block if z.strip()]
        block.clear()
        if not zeilen:
            return
        kopf = re.sub(r"^\s*(#+|\*\*)\s*|\*\*\s*$|:\s*$", "", zeilen[0]).strip()
        punkte = []
        for z in zeilen[1:]:
            tief = len(z) - len(z.lstrip(" \t"))
            sauber = re.sub(r"^\s*(?:[-–•*·▪o]|\d+[.)])\s+", "", z).strip()
            punkte.append(("\t" if tief >= 2 or z.startswith("\t") else "") + re.sub(r"\*\*(.+?)\*\*", r"\1", sauber))
        if not punkte and (len(kopf) > 90 or re.match(r"^\s*[-–•*]\s", zeilen[0])):
            sauber = re.sub(r"^\s*[-–•*]\s+", "", zeilen[0]).strip()
            if teile:
                teile[-1].punkte.append(sauber)
                return
            kopf, punkte = "Übersicht", [sauber]
        if re.match(r"^\s*[-–•*]\s", zeilen[0]) and punkte:
            erste = re.sub(r"^\s*[-–•*]\s+", "", zeilen[0]).strip()
            if teile and not teile[-1].punkte:
                teile[-1].punkte = [erste, *punkte]
                return
            kopf, punkte = "Übersicht", [erste, *punkte]
        teile.append(Text(kopf, "", punkte))
    for z in text.replace("\r", "").split("\n"):
        if not z.strip() or re.match(r"^\s*#", z):
            zu()
        if z.strip():
            block.append(z)
    zu()
    return teile


__all__ = ["erstellen", "eintraege", "daten", "aussage", "aus_text", "seitenzahlen", "FORMEN", "APO", "AUSBLICK"]
