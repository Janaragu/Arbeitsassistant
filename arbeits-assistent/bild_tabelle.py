"""
bild_tabelle.py – Tabelle aus einem Screenshot oder Foto lesen (ohne KI, ohne Oberfläche testbar)

Ablauf:  Bild -> Linien suchen und für die Texterkennung wegmalen -> Wörter mit Position (Windows-Texterkennung, siehe mpt.py)
         -> Zeilen und Spalten: aus den Linien, sonst aus den Lücken zwischen den Wörtern
         -> kleine Lesefehler in Zahlenspalten beheben, alles Unsichere gelb markieren
Mehrere Screenshots derselben Liste (weitergescrollt) werden zu einer Tabelle, doppelte Zeilen am Übergang fallen weg.
Alles lokal, das Bild wird nicht gespeichert.
"""

import hashlib
import io
import re
import statistics
import threading
from collections import OrderedDict

import tabelle_einfuegen

ENDUNGEN = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
UNLESBAR = "\ufffd"             # hier steht etwas, die Texterkennung konnte es aber nicht lesen
ZIFFERNARTIG = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "’": "'", "‘": "'", "`": "'", "´": "'"})
KOPF_WORT = re.compile(r"(nr|nummer|ean|gtin|name|bezeichnung|artikel|beschreibung|menge|anzahl|preis|betrag|total|datum|status|lager|bestand|einheit|hersteller|marke|kategorie|typ|"
                       r"farbe|leistung|rabatt|marge|umsatz|lieferant|kunde|termin|pos|price|qty|description|brand|date|chf|eur|uvp|ek|vk|pm)\b", re.I)


class KeinBild(ValueError):
    """Das Bild lässt sich nicht öffnen. Der Text ist für die Anzeige gedacht."""


# -----------------------------------------------------------------------------
#  Bild vorbereiten und Linien finden
# -----------------------------------------------------------------------------
def _oeffnen(inhalt):
    """Graustufen-Bild, dunkle Schrift auf hellem Grund (dunkle Ansicht wird umgekehrt)."""
    import numpy as np
    from PIL import Image, ImageOps
    try:
        bild = Image.open(io.BytesIO(inhalt))
        bild = ImageOps.exif_transpose(bild)
        if bild.mode in ("RGBA", "LA", "P"):
            bild = bild.convert("RGBA")
            bild = Image.alpha_composite(Image.new("RGBA", bild.size, "white"), bild)
        g = np.asarray(bild.convert("L")).astype("int16")
    except Exception as f:  # noqa: BLE001
        raise KeinBild("Das Bild ist beschädigt oder in einem Format, das ich nicht öffnen kann.") from f
    return 255 - g if np.median(g) < 110 else g


def _schliessen(maske, hoechstens):
    """Lücken bis zur angegebenen Länge zwischen zwei True (von oben nach unten) füllen."""
    import numpy as np
    maske, zuletzt = maske.copy(), np.full(maske.shape[1], -10 ** 6)
    for y in range(maske.shape[0]):
        da = maske[y]
        for x in np.nonzero(da & (y - zuletzt > 1) & (y - zuletzt <= hoechstens + 1))[0]:
            maske[zuletzt[x] + 1:y, x] = True
        zuletzt[da] = y
    return maske


def _mittel(a, hoch, breit):
    """Mittelwert in einem Fenster um jeden Bildpunkt."""
    import numpy as np
    s = np.pad(a.astype("float64"), ((hoch + 1, hoch), (breit + 1, breit)), mode="edge").cumsum(axis=0).cumsum(axis=1)
    h, b = 2 * hoch + 1, 2 * breit + 1
    return (s[h:, b:] - s[:-h, b:] - s[h:, :-b] + s[:-h, :-b]) / (h * b)


def _dunkle_streifen(g):
    """Farbige Kopfzeilen und Felder mit heller Schrift werden zu dunkler Schrift auf Weiss: Die Texterkennung überspringt sie sonst."""
    import numpy as np
    dunkel = g < 145
    # Sichere Farbe: 15 breite und 3 hohe dunkle Stücke, das schafft kein Buchstabe
    flaeche = _mittel(_mittel(dunkel, 1, 7) > 0.999, 1, 7) > 0.001
    if flaeche.mean() < 0.0005:
        return g
    gebiet = flaeche | (_mittel(dunkel, 6, 10) >= 0.36)
    # Von oben nach unten muss ein Stück mit sicherer Farbe beginnen und enden und mindestens so hoch wie eine Textzeile sein
    ok = np.zeros_like(gebiet)
    start = np.full(g.shape[1], -1)
    for y in range(g.shape[0] + 1):
        an = gebiet[y] if y < g.shape[0] else np.zeros(g.shape[1], bool)
        for x in np.nonzero(~an & (start >= 0))[0]:
            sicher = np.nonzero(flaeche[start[x]:y, x])[0]
            if len(sicher) and sicher[-1] - sicher[0] >= 12 and len(sicher) > 0.12 * (sicher[-1] - sicher[0]):
                ok[start[x] + sicher[0]:start[x] + sicher[-1] + 1, x] = True
        start = np.where(an, np.where(start < 0, y, start), -1)
    if not ok.any():
        return g
    ok = _schliessen(ok.T, 14).T                                   # schmale Lücken bei fetten Buchstaben
    menge = _mittel(dunkel & ok, 12, 20)
    farbe = np.where(menge > 0.02, _mittel(np.where(dunkel & ok, g, 0), 12, 20) / np.maximum(menge, 0.02), g)
    return np.where(ok, 255 - np.clip(1.3 * np.abs(g - farbe), 0, 255), g).astype("int16")


def _laeufe(maske, mindestens):
    """Pro Spalte der Maske die längste Folge von True: [(Spalte, Länge, Anfang, Ende)] ab der Mindestlänge."""
    import numpy as np
    echt, maske = maske.cumsum(axis=0), _schliessen(maske, 6)      # Kreuzungen mit anderen Linien unterbrechen den Strich kurz
    lauf, beste, ende = np.zeros(maske.shape[1], "int32"), np.zeros(maske.shape[1], "int32"), np.zeros(maske.shape[1], "int32")
    for y in range(maske.shape[0]):
        lauf = np.where(maske[y], lauf + 1, 0)
        neu = lauf > beste
        beste, ende = np.where(neu, lauf, beste), np.where(neu, y, ende)
    return [(int(x), int(beste[x]), int(ende[x] - beste[x] + 1), int(ende[x])) for x in np.nonzero(beste >= mindestens)[0]
            if echt[ende[x], x] - echt[ende[x] - beste[x] + 1, x] >= 0.86 * beste[x] - 1]      # sonst sind es Buchstaben untereinander


def _striche(g, mindestens):
    """Dünne senkrechte Striche (1–4 Bildpunkte): [(x, oben, unten)]. Kanten von Flächen zählen nicht."""
    import numpy as np
    funde = []
    for dicke in (1, 2, 3):
        r = np.pad(g, ((0, 0), (dicke + 1, dicke + 1)), mode="edge")
        n = g.shape[1]
        links, rechts = r[:, :n], r[:, 2 * (dicke + 1):]
        maske = (np.abs(links - g) >= 9) & (np.abs(rechts - g) >= 9) & (np.sign(links - g) == np.sign(rechts - g))
        funde += [(x, a, b) for x, _, a, b in _laeufe(maske, mindestens)]
    erg = []
    for x, a, b in sorted(funde):
        if erg and x - erg[-1][3] <= 3 and min(b, erg[-1][2]) - max(a, erg[-1][1]) > 0:
            erg[-1][1:] = [min(a, erg[-1][1]), max(b, erg[-1][2]), x]
        else:
            erg.append([x, a, b, x])
    return [((x + x2) / 2, a, b, x, x2) for x, a, b, x2 in erg]


def _linien_weg(g, senkrecht, waagrecht):
    """Linien mit der Farbe daneben übermalen: Die Texterkennung liest sie sonst als «|» oder «l»."""
    import numpy as np
    g = g.copy()
    for _, a, b, x, x2 in senkrecht:
        links, rechts = max(0, x - 3), min(g.shape[1] - 1, x2 + 3)
        g[a:b + 1, max(0, x - 1):x2 + 2] = np.maximum(g[a:b + 1, links:links + 1], g[a:b + 1, rechts:rechts + 1])
    for _, a, b, y, y2 in waagrecht:
        oben, unten = max(0, y - 3), min(g.shape[0] - 1, y2 + 3)
        g[max(0, y - 1):y2 + 2, a:b + 1] = np.maximum(g[oben:oben + 1, a:b + 1], g[unten:unten + 1, a:b + 1])
    return g


def _woerter(inhalt, ocr=None):
    """(Wörter [(text, x0, y0, x1, y1)], senkrechte, waagrechte Linien, Masse)"""
    import mpt
    from PIL import Image
    g = _oeffnen(inhalt)
    h, b = g.shape
    senkrecht = _striche(g, max(40, 0.12 * h) if h > 120 else 0.6 * h)
    waagrecht = _striche(g.T, max(80, 0.25 * b))
    puffer = io.BytesIO()
    ocr = ocr or (lambda png: mpt.texterkennung(png)[0])
    rein = _dunkle_streifen(_linien_weg(g, senkrecht, waagrecht)).clip(0, 255).astype("uint8")
    Image.fromarray(rein).save(puffer, "PNG")
    woerter = ocr(puffer.getvalue())
    sauber = []
    for t, x0, y0, x1, y1 in woerter:
        t = t.strip("|_[]{}¦") if len(t) > 1 else t
        if t and t not in "|_[]{}¦~" and x1 > x0 and y1 > y0:
            sauber.append((t, x0, y0, x1, y1))
    if sauber:                                                     # Symbole, die als riesiges Zeichen gelesen wurden
        mitte = statistics.median(w[4] - w[2] for w in sauber)
        sauber = [w for w in sauber if w[4] - w[2] < 2.4 * mitte and not (len(w[0]) == 1 and not w[0].isalnum() and w[0] not in "-–%€$*x")]
        sauber += _uebersehenes(rein, sauber, ocr)
    return sauber, senkrecht, waagrecht, (b, h)


def _uebersehenes(g, woerter, ocr):
    """Kurze Zahlen («40», «8») überspringt die Texterkennung gern. Wo auf der Höhe einer Textzeile noch etwas steht, zweimal hinschauen:
    Die Stellen kommen neben ein schon gelesenes Wort derselben Zeile in ein neues Bild und werden nochmals gelesen."""
    import numpy as np
    from PIL import Image
    zeilen, hoehe = _textzeilen(woerter)
    grund = np.median(g, axis=1)                                   # Farbe der Bildzeile ohne Schrift
    stellen = []
    for z in zeilen:
        if len(z["w"]) < 2:
            continue
        oben, unten = int(max(0, z["m"] - 0.75 * hoehe)), int(min(g.shape[0], z["m"] + 0.75 * hoehe + 1))
        tinte = (np.abs(g[oben:unten].astype("int16") - grund[oben:unten, None]) > 70).sum(axis=0)
        for w in woerter:
            if w[4] < oben or w[2] > unten:
                continue
            tinte[max(0, int(w[1]) - 3):int(w[3]) + 4] = 0
        x = np.nonzero(tinte)[0]
        if not len(x):
            continue
        for teil in np.split(x, np.nonzero(np.diff(x) > 0.7 * hoehe)[0] + 1):
            a, b = int(teil[0]), int(teil[-1]) + 1
            streifen = np.abs(g[oben:unten, a:b].astype("int16") - grund[oben:unten, None]) > 70
            hoch = np.nonzero(streifen.any(axis=1))[0]
            if 2 <= b - a <= 30 * hoehe and 0.45 * hoehe <= hoch[-1] - hoch[0] + 1 and hoch[0] > 0 and hoch[-1] < unten - oben - 1 and streifen.mean() < 0.65:
                anker = min((w for w in z["w"] if len(w[0]) >= 3), key=lambda w: abs(w[3] - w[1] - 5 * hoehe), default=None) or max(z["w"], key=lambda w: w[3] - w[1])
                if anker:
                    stellen.append((oben, unten, a, b, anker))
    if not stellen or len(stellen) > 900:
        return []
    gefunden = _nachlesen(g, grund, stellen, range(len(stellen)), hoehe, ocr)
    if rest := [i for i in range(len(stellen)) if i not in gefunden]:
        gefunden.update(_nachlesen(g, grund, stellen, rest, hoehe, ocr, 1.8))
    return [(gefunden.get(i, UNLESBAR), a, k[2], b, k[4]) for i, (_, _, a, b, k) in enumerate(stellen)]


def _nachlesen(g, grund, stellen, welche, hoehe, ocr, gross=1):
    """Die Stellen untereinander in ein neues Bild setzen, jede neben ein bekanntes Wort (beim zweiten Mal grösser und dazwischen). Rückgabe {Nummer: Text}"""
    import numpy as np
    from PIL import Image
    erg, welche = {}, list(welche)
    for teil in (welche[i:i + 60] for i in range(0, len(welche), 60)):
        abstand, rand = int(1.2 * hoehe), int(hoehe)
        zeilenhoehe = max(stellen[i][1] - stellen[i][0] for i in teil) + rand
        links = max(int(stellen[i][4][3] - stellen[i][4][1]) for i in teil) + 2 * rand
        breite = max(stellen[i][3] - stellen[i][2] for i in teil)
        neu = np.full((zeilenhoehe * len(teil) + rand, 2 * links + 2 * abstand + breite), 255, "uint8")
        rechts = {}
        for n, i in enumerate(teil):
            o, u, a, b, k = stellen[i]
            y, a0, a1 = rand + n * zeilenhoehe, max(0, int(k[1]) - 2), min(g.shape[1], int(k[3]) + 3)
            stuecke = [(links - (a1 - a0), a0, a1), (links + abstand, max(0, a - 2), min(g.shape[1], b + 2))]
            rechts[n] = links + abstand + b - a + 0.6 * abstand
            if gross > 1:
                stuecke.append((links + 2 * abstand + b - a, a0, a1))
            for x, von, bis in stuecke:
                neu[y:y + u - o, x:x + bis - von] = 255 - np.abs(g[o:u, von:bis].astype("int16") - grund[o:u, None]).clip(0, 255)
        bild = Image.fromarray(neu)
        if gross > 1:
            bild = bild.resize((round(bild.width * gross), round(bild.height * gross)), Image.LANCZOS)
        puffer = io.BytesIO()
        bild.save(puffer, "PNG")
        gefunden = {}
        for t, x0, y0, x1, y1 in ocr(puffer.getvalue()):
            n, x0 = int(((y0 + y1) / 2 / gross - rand / 2) // zeilenhoehe), x0 / gross
            if 0 <= n < len(teil) and links + 0.4 * abstand < x0 < rechts[n] and (t := t.strip("|_[]{}¦")) and any(c.isalnum() for c in t):
                gefunden.setdefault(n, []).append((x0, t))
        erg.update({teil[n]: " ".join(t for _, t in sorted(w)) for n, w in gefunden.items()})
    return erg


# -----------------------------------------------------------------------------
#  Wörter -> Textzeilen -> Zellen
# -----------------------------------------------------------------------------
def _textzeilen(woerter):
    if not woerter:
        return [], 10
    hoehe = statistics.median(w[4] - w[2] for w in woerter)
    zeilen = []
    for w in sorted(woerter, key=lambda w: (w[2] + w[4]) / 2):
        m = (w[2] + w[4]) / 2
        z = next((z for z in zeilen[-3:] if abs(z["m"] - m) < 0.55 * hoehe), None)
        if z:
            z["w"].append(w)
            z["m"] = statistics.median((v[2] + v[4]) / 2 for v in z["w"])
        else:
            zeilen.append({"m": m, "w": [w]})
    for z in zeilen:
        z["w"].sort(key=lambda w: w[1])
    return sorted(zeilen, key=lambda z: z["m"]), hoehe


def _stuecke(zeile, luecke):
    """Wörter mit kleinem Abstand gehören zusammen: [[x0, x1, [Wörter]]]"""
    erg = []
    for w in zeile["w"]:
        if erg and w[1] - erg[-1][1] <= luecke:
            erg[-1][1] = max(erg[-1][1], w[3])
            erg[-1][2].append(w)
        else:
            erg.append([w[1], w[3], [w]])
    return erg


def _text(woerter):
    """Wörter einer Zelle, auch über mehrere Textzeilen."""
    zeilen, _ = _textzeilen(woerter)
    return " ".join(w[0] for z in zeilen for w in z["w"])


def _ohne_marke(text):
    """Die Marke für Unlesbares zählt nur, wenn sonst nichts in der Zelle steht (sonst ist es ein Symbol oder ein Pfeil)."""
    rest = " ".join(text.replace(UNLESBAR, " ").split())
    return rest or (UNLESBAR if UNLESBAR in text else "")


def _gitter(woerter, senkrecht, waagrecht, hoehe_bild):
    """Tabelle mit gezeichneten Linien -> (Zellen, benutzte Wörter) oder None."""
    if len(senkrecht) < 2 or len(waagrecht) < 3:
        return None
    # Linien, die zusammengehören: gemeinsamer Bereich in der Höhe
    gross = max(senkrecht, key=lambda s: s[2] - s[1])
    oben, unten = gross[1], gross[2]
    xs = [s[0] for s in senkrecht if min(s[2], unten) - max(s[1], oben) > 0.5 * (unten - oben)]
    if len(xs) < 2:
        return None
    links, rechts = min(xs), max(xs)
    quer = [q for q in waagrecht if oben - 6 <= q[0] <= unten + 6 and min(q[2], rechts) - max(q[1], links) > 0.6 * (rechts - links)]
    if len(quer) < 3:
        return None
    ys = [q[0] for q in quer]
    b0, b1 = min(q[1] for q in quer), max(q[2] for q in quer)
    if links - b0 > 20:                                            # aussen fehlt der Rand
        xs = [b0, *xs]
    if b1 - rechts > 20:
        xs = [*xs, b1]
    xs, ys = sorted(xs), sorted(ys)
    drin = [w for w in woerter if xs[0] - 4 <= (w[1] + w[3]) / 2 <= xs[-1] + 4]
    mass = statistics.median(b - a for a, b in zip(ys, ys[1:]))
    for neu in (-1, -1, 1, 1):                                     # am Bildrand angeschnitten, oder farbige Kopfzeile ohne eigene Linie
        grenze = ys[0] if neu < 0 else ys[-1]
        rest = sorted((w for w in drin if 0 < neu * ((w[2] + w[4]) / 2 - grenze) < 0.95 * mass), key=lambda w: w[1])
        spalten = {sum(x < (w[1] + w[3]) / 2 for x in xs) for w in rest}
        fliesst = any(b[1] - a[3] < 0.8 * (a[4] - a[2]) and any(a[1] < x < b[3] for x in xs) for a, b in zip(rest, rest[1:]))      # Satz über die Spalten hinweg
        am_rand = (grenze if neu < 0 else hoehe_bild - grenze) < 1.2 * mass
        if len(spalten) >= max(2, (0.5 if am_rand else 0.75) * (len(xs) - 1)) and not fliesst:
            ys = [grenze - mass, *ys] if neu < 0 else [*ys, grenze + mass]
    felder, benutzt = {}, []
    for w in drin:
        x, y = (w[1] + w[3]) / 2, (w[2] + w[4]) / 2
        i, j = sum(k < y for k in ys) - 1, sum(k < x for k in xs) - 1
        if 0 <= i < len(ys) - 1 and 0 <= j < len(xs) - 1:
            felder.setdefault((i, j), []).append(w)
            benutzt.append(w)
    zellen = [[_text(felder.get((i, j), [])) for j in range(len(xs) - 1)] for i in range(len(ys) - 1)]
    zellen = [z for z in zellen if any(z)]
    if len(zellen) < 2 or len(benutzt) < 0.4 * len(woerter):
        return None
    return (zellen, benutzt, list(zip(xs, xs[1:]))) if sum(1 for j in range(len(xs) - 1) if any(z[j] for z in zellen)) >= 2 else None


def _luecken(zeilen, hoehe, senkrecht, waagrecht=()):
    """Tabelle ohne vollständiges Gitter: Spalten sind dort, wo in (fast) allen Zeilen nichts steht."""
    eng = 0.95 * hoehe
    teile = [_stuecke(z, eng) for z in zeilen]
    mehr = [i for i, t in enumerate(teile) if len(t) >= 2]
    if len(mehr) < 2:
        return None
    # Der grösste zusammenhängende Block von Zeilen mit mehreren Stücken (dazwischen höchstens zwei Zeilen Fortsetzung)
    bloecke = [[mehr[0]]]
    for i in mehr[1:]:
        (bloecke[-1].append(i) if i - bloecke[-1][-1] <= 3 and zeilen[i]["m"] - zeilen[bloecke[-1][-1]]["m"] < 7 * hoehe else bloecke.append([i]))
    block = max(bloecke, key=lambda b: sum(len(teile[i]) for i in b))
    if len(block) < 2:
        return None
    voll = statistics.quantiles([len(teile[i]) for i in block], n=4)[2] if len(block) > 2 else max(len(teile[i]) for i in block)
    while len(block) > 2 and len(teile[block[0]]) < 0.5 * voll and len(teile[block[0]]) < 3:        # Menüzeile oder Titel darüber
        block = block[1:]
    while len(block) > 2 and len(teile[block[-1]]) < 0.34 * voll:
        block = block[:-1]
    mess = [i for i in block if len(teile[i]) >= 0.6 * voll] or block
    x0, x1 = min(t[0] for i in block for t in teile[i]), max(t[1] for i in block for t in teile[i])
    breite = int(x1 - x0) + 2
    belegt = [0] * (breite + 1)
    spanne = range(block[0], block[-1] + 1)
    for i in spanne:
        for a, b, _ in teile[i]:
            for x in range(max(0, int(a - x0)), min(breite, int(b - x0)) + 1):
                belegt[x] += 1
    erlaubt = 0 if len(spanne) < 8 else max(1, round(0.07 * len(spanne)))
    grenzen, start = [], None
    for x in range(breite + 1):
        if belegt[x] <= erlaubt:
            start = x if start is None else start
        elif start is not None:
            if start > 0 and x - start >= 0.45 * hoehe:
                grenzen.append(x0 + (start + x) / 2)
            start = None
    for s in senkrecht:                                            # einzelne gezeichnete Trennlinien helfen mit
        if x0 < s[0] < x1 and all(abs(s[0] - k) > 1.2 * hoehe for k in grenzen) and not any(a < s[0] - 2 and b > s[0] + 2 for i in mess for a, b, _ in teile[i]):
            grenzen.append(s[0])
    grenzen.sort()
    if not grenzen:
        return None
    spalte = lambda x: sum(k < x for k in grenzen)                 # noqa: E731
    reihen, benutzt = [], []
    for i in range(block[0], len(zeilen)):
        if i > block[-1] and (len(teile[i]) > 1 or zeilen[i]["m"] - reihen[-1]["unten"] > 1.9 * hoehe or spalte(teile[i][0][0]) == 0):
            break
        felder = {}
        for a, b, ws in teile[i]:
            ganz = spalte(a + 1) == spalte(b - 1)
            for w in ws:
                felder.setdefault(spalte((a + b) / 2 if ganz else (w[1] + w[3]) / 2), []).append(w)
        reihen.append({"f": felder, "oben": zeilen[i]["m"], "unten": zeilen[i]["m"], "w": zeilen[i]["w"]})
        benutzt += zeilen[i]["w"]
    quer = sorted(q[0] for q in waagrecht if min(q[2], x1) - max(q[1], x0) > 0.7 * (x1 - x0))
    zellen = _umbrueche(reihen, len(grenzen) + 1, hoehe, quer)
    alle = [(w, spalte((w[1] + w[3]) / 2)) for w in benutzt]
    lagen = [(min((w[1] for w, k in alle if k == j), default=0), max((w[3] for w, k in alle if k == j), default=0)) for j in range(len(grenzen) + 1)]
    return zellen, benutzt, lagen


def _umbrueche(reihen, n, hoehe, quer=()):
    """Zellen mit Zeilenumbruch: enge Textzeilen gehören zur selben Tabellenzeile, wenn es daneben deutlich grössere Abstände gibt."""
    abst = [b["oben"] - a["unten"] for a, b in zip(reihen, reihen[1:])]
    text = lambda f: [" ".join(w[0] for w in f.get(j, [])) for j in range(n)]             # noqa: E731
    if len(quer) >= 2:                                             # waagrechte Linie zwischen den Tabellenzeilen: alles dazwischen gehört zusammen
        baender = {}
        for r in reihen:
            baender.setdefault(sum(q < r["oben"] for q in quer), []).append(r)
        haupt = [sum(1 for r in b if len(r["f"]) >= 0.6 * n) for b in baender.values()]
        if len(baender) >= 3 and max(haupt) <= 1:
            erg = []
            for b in baender.values():
                erg.append([" ".join(t for r in b if (t := " ".join(w[0] for w in r["f"].get(j, [])))) for j in range(n)])
            return erg
    luecken_da = any(len(r["f"]) < 0.7 * n for r in reihen)
    grenze = None
    if len(abst) >= 2 and luecken_da:
        s = sorted(abst)
        sprung, k = max((s[i + 1] / max(1, s[i]), i) for i in range(len(s) - 1))
        if sprung >= 1.35 and s[k] < 2.3 * hoehe:
            grenze = (s[k] + s[k + 1]) / 2
    erg = []
    for i, r in enumerate(reihen):
        zeile = text(r["f"])
        zusammen = grenze is not None and i and abst[i - 1] < grenze and not all(zeile)
        einzeln = i > 0 and len(r["f"]) == 1 and not zeile[0] and abst[i - 1] < 1.9 * hoehe and n > 2      # nur eine Zelle, ganz links leer
        if erg and (zusammen or einzeln):
            erg[-1] = [f"{a} {b}".strip() for a, b in zip(erg[-1], zeile)]
        else:
            erg.append(zeile)
    return erg


# -----------------------------------------------------------------------------
#  Aufräumen
# -----------------------------------------------------------------------------
def _ohne_excel_rand(zellen):
    """Screenshot aus Excel: die Buchstaben A, B, C oben und die Zeilennummern links gehören nicht zur Tabelle."""
    if len(zellen) > 2:
        kopf = [x.strip()[:1] if len(x.strip()) == 2 and x.strip()[1].islower() else x.strip() for x in zellen[0] if x.replace(UNLESBAR, "").strip()]      # «Cc» ist C
        if len(kopf) >= 2 and all(re.fullmatch(r"[A-Z]{1,2}", x) for x in kopf) and all((len(a), a) < (len(b), b) for a, b in zip(kopf, kopf[1:])):
            ecke = zellen[0][0].replace(UNLESBAR, "").strip()      # über den Zeilennummern steht kein Buchstabe
            zellen = zellen[1:]
            erste = [z[0].replace(UNLESBAR, "").strip() for z in zellen]
            if not ecke and sum(x == "" or len(x) <= 5 and x.translate(ZIFFERNARTIG).isdigit() for x in erste) >= 0.8 * len(erste):      # Zeilennummern, auch wenn einzelne fehlen
                zellen = [z[1:] for z in zellen]
    return zellen


def _nur_kaestchen(werte):
    """Spalte mit Kästchen zum Ankreuzen: überall dasselbe einzelne Zeichen wie «O», «Ü» oder «D», auch in der Überschrift."""
    da = [w for w in werte if w and w != UNLESBAR]
    return len(da) >= 3 and all(len(w) == 1 and w in "OoCDUÜüQ0©®¢" for w in da) and (werte[0] in da or not werte[0] or werte[0] == UNLESBAR)


def _zahl_sauber(x):
    """«1 '234 . 5O» -> «1'234.50»; None, wenn es keine Zahl ist."""
    t = re.sub(r"\s*([.,'])\s*", r"\1", x.strip().translate(ZIFFERNARTIG))
    t = re.sub(r"(?<=\d) (?=\d{3}(\D|$))", "'", t)
    return t if tabelle_einfuegen.zahl(t.rstrip("% ")) is not None else None


def _nummern_sauber(x):
    return re.sub(r"(?<=\d)\s+(?=\d)", "", x.translate(ZIFFERNARTIG))


def _bereinigen(spalten, zeilen):
    """Lesefehler in Zahlenspalten beheben. Rückgabe: (Zeilen, gelb {(Zeile, Spalte)})"""
    import kern
    zeilen = [[re.sub(r"(?<=\d )Im\b", "lm", x) for x in z] for z in zeilen]              # Lumen, nicht «Im»
    gelb = {(i, j) for i, z in enumerate(zeilen) for j, x in enumerate(z) if x == UNLESBAR}
    for j in range(len(spalten)):                                  # fast nur Unlesbares ohne Überschrift: Symbole (Ampel, Haken, Pfeil), kein Text
        marken, voll = sum(1 for z in zeilen if z[j] == UNLESBAR), sum(1 for z in zeilen if z[j])
        if marken > 3 and marken >= 0.9 * voll and re.fullmatch(r"Spalte \d+", spalten[j]):      # mit Überschrift sind es Werte, die fehlen: gelb lassen
            gelb -= {(i, j) for i in range(len(zeilen))}
    zeilen = [["" if x == UNLESBAR else x for x in z] for z in zeilen]
    for j, name in enumerate(spalten):
        werte = [(i, z[j]) for i, z in enumerate(zeilen) if z[j].strip()]
        if not werte:
            continue
        ziffern = [re.sub(r"\D", "", _nummern_sauber(x)) for _, x in werte]
        rein = [bool(re.fullmatch(r"[\d ]+", _nummern_sauber(x))) for _, x in werte]
        if re.search(r"\bean\b|gtin|barcode", name, re.I) or sum(r and len(z) == 13 for r, z in zip(rein, ziffern)) >= 0.6 * len(werte):
            for (i, x), z in zip(werte, ziffern):
                zeilen[i][j] = _nummern_sauber(x)
                if not kern.ean_pruefen(z):                         # Prüfziffer stimmt nicht: eine Ziffer ist falsch gelesen
                    gelb.add((i, j))
            continue
        if tabelle_einfuegen.NUMMER_KOPF.search(name):
            continue
        neu = [_zahl_sauber(x) for _, x in werte]
        if sum(n is not None for n in neu) < 0.7 * len(werte) or not any(re.search(r"\d", x) for _, x in werte):
            continue
        stellen = [len(m.group(1)) if n and (m := re.search(r"[.,](\d{1,2})\D*$", n)) else 0 for n in neu]
        mit_komma = sum(s == 2 for s in stellen) >= 0.7 * len(werte) and len(werte) > 2
        for (i, x), n, s in zip(werte, neu, stellen):
            if n is None:
                if re.search(r"\d", x):
                    gelb.add((i, j))
                continue
            zeilen[i][j] = n
            if re.search(r"[OolI|]", re.sub(r"CHF|EUR|USD|Fr\.?", "", x)) or mit_komma and s != 2:              # Buchstabe statt Ziffer, Komma verloren
                gelb.add((i, j))
    return zeilen, gelb


VERWECHSELT = str.maketrans({"1": "I", "L": "I", "!": "I", "|": "I", "0": "O", "5": "S", "$": "S", "8": "B"})


def _codes_angleichen(spalten, zeilen):
    """Kurze Codes, die sich in einer Spalte wiederholen: «os», «1E+OS» heissen wie die häufigste gleich aussehende Schreibweise («OS», «IE+OS»)."""
    from collections import Counter
    for j in range(len(spalten)):
        werte = Counter(z[j] for z in zeilen if z[j])
        if sum(werte.values()) < 6 or len(werte) > 0.6 * sum(werte.values()) or sum(n for w, n in werte.items() if tabelle_einfuegen.zahl(w) is not None) > 0.5 * sum(werte.values()):
            continue
        gruppen = {}
        for w, n in werte.items():
            gruppen.setdefault(re.sub(r"\s", "", w).upper().translate(VERWECHSELT), []).append((n if re.search(r"\d", w) else 2 * n, w))
        ersatz = {w: max(g)[1] for g in gruppen.values() if len(g) > 1 and max(g)[0] >= 2 and re.search(r"[A-Za-z]", max(g)[1]) for n, w in g if n < max(g)[0]}
        for z in zeilen:
            z[j] = ersatz.get(z[j], z[j])


def _kopf_da(zellen):
    if len(zellen[0]) == 2 and re.search(r"\d", zellen[0][1]):       # «Schutzart | IP65»: Merkmal und Wert, keine Überschrift
        return False
    if tabelle_einfuegen._hat_kopf(zellen):
        return True
    erste = [x for x in zellen[0] if x]
    return len(zellen) > 1 and len(erste) >= 2 and not any(tabelle_einfuegen.zahl(x) is not None for x in erste) and sum(1 for x in erste if KOPF_WORT.search(x)) >= 0.5 * len(erste)


def _eindeutig(namen):
    erg = []
    for i, n in enumerate(namen):
        n = re.sub(r"^(EK|VK|UVP|Preis)(CHF|EUR)$", r"\1 \2", n.replace(UNLESBAR, "").strip()) or f"Spalte {i + 1}"
        erg.append(n if n not in erg else f"{n} ({i + 1})")
    return erg


# -----------------------------------------------------------------------------
#  Hauptfunktionen
# -----------------------------------------------------------------------------
_GELESEN, _SCHLOSS = OrderedDict(), threading.Lock()             # Prüfsumme -> Ergebnis: dasselbe Bild nur einmal lesen


def ein_bild(inhalt, ocr=None):
    """Wie _ein_bild; das zuletzt Gelesene ist sofort da."""
    key = hashlib.md5(inhalt).hexdigest()
    with _SCHLOSS:
        if ocr is None and key in _GELESEN:
            return _GELESEN[key]
    erg = _ein_bild(inhalt, ocr)
    if ocr is None:
        with _SCHLOSS:
            _GELESEN[key] = erg
            while len(_GELESEN) > 30:
                _GELESEN.popitem(last=False)
    return erg


def _ein_bild(inhalt, ocr=None):
    """-> {"zellen": [[…]] oder None, "text": alles Gelesene, "daneben": Text ausserhalb der Tabelle}. Wirft KeinBild, mpt.KeineTexterkennung."""
    woerter, senkrecht, waagrecht, masse = _woerter(inhalt, ocr)
    zeilen, hoehe = _textzeilen(woerter)
    ab = [z for z in zeilen if z["m"] < 0.5 * hoehe or z["m"] > masse[1] - 0.5 * hoehe]      # am Bildrand durchgeschnittene Schrift ist nur Buchstabensalat
    if ab and len(zeilen) > 4:
        weg = {id(w) for z in ab for w in z["w"]}
        zeilen, woerter = [z for z in zeilen if z not in ab], [w for w in woerter if id(w) not in weg]
    text = "\n".join("   ".join(" ".join(w[0] for w in t[2]) for t in _stuecke(z, 1.5 * hoehe)) for z in zeilen).replace(UNLESBAR, "")
    fund = _gitter(woerter, senkrecht, waagrecht, masse[1]) or _luecken(zeilen, hoehe, senkrecht, waagrecht)
    if not fund:
        return {"zellen": None, "text": text, "daneben": text, "lagen": []}
    zellen, benutzt, lagen = fund
    drin = {id(w) for w in benutzt}
    daneben = "\n".join(t for z in zeilen if (t := " ".join(w[0] for w in z["w"] if id(w) not in drin).replace(UNLESBAR, "").strip()))
    vorher = len(zellen[0])
    zellen = _ohne_excel_rand(zellen)
    lagen = lagen[vorher - len(zellen[0]):] if zellen else []
    voll = [j for j in range(len(zellen[0])) if any(z[j].replace(UNLESBAR, "").strip() for z in zellen)] if zellen else []
    voll = [j for j in voll if not _nur_kaestchen([z[j].strip() for z in zellen])]
    zellen = [[_ohne_marke(z[j]) for j in voll] for z in zellen]
    zellen = [z for z in zellen if any(x and x != UNLESBAR for x in z)]
    zellen = [z for z in zellen if any(z)]
    return {"zellen": zellen if len(zellen) >= 2 and len(voll) >= 2 else None, "text": text, "daneben": daneben, "lagen": [lagen[j] for j in voll]}


def _gleich(a, b):
    a, b = (re.sub(r"\W", "", " ".join(x)).lower() for x in (a, b))
    return a == b and a != ""


def _ueberschneidung(alt, neu):
    """Wie viele der ersten neuen Zeilen schon unten in der Tabelle stehen. Einzelne Lesefehler stören nicht, die erste Spalte muss aber stimmen."""
    for k in range(min(len(alt), len(neu)), 0, -1):
        paare = list(zip(alt[-k:], neu[:k]))
        spalte = next((j for j in range(len(neu[0])) if sum(1 for a, _ in paare if a[j]) >= 0.8 * k and (k < 3 or len({a[j] for a, _ in paare}) > 0.6 * k)), None)
        if spalte is None or sum(_gleich([a[spalte]], [b[spalte]]) for a, b in paare) < (0.6 * k if k > 1 else 1):
            continue
        zellen = [(x, y) for a, b in paare for x, y in zip(a, b) if x or y]
        if sum(_gleich([x], [y]) for x, y in zellen) >= 0.7 * len(zellen):
            return k
    return 0


def _zuordnen(alt, neu):
    """Welche Spalte des zweiten Ausschnitts gehört zu welcher des ersten? Nach der Lage im Bild, auch wenn von Hand etwas versetzt ausgeschnitten wurde.
    -> [Nummer der alten Spalte oder None] oder None, wenn die Tabellen nicht zusammenpassen."""
    mitte = lambda s: [(a + b) / 2 for a, b in s]                  # noqa: E731
    versatz = {0.0} | {x - y for x in mitte(alt) for y in mitte(neu)} | {a[0] - b[0] for a in alt for b in neu} | {a[1] - b[1] for a in alt for b in neu}
    beste, wahl = 0, None
    for v in versatz:
        ziel, punkte, letzte = [], 0.0, -1
        for a, b in neu:
            a, b = a + v, b + v
            deckung = [(min(b, d) - max(a, c)) / max(1, min(b - a, d - c)) for c, d in alt]
            j = max(range(len(alt)), key=lambda j: deckung[j])
            if deckung[j] > 0.5 and j > letzte:
                ziel.append(j)
                letzte, punkte = j, punkte + min(1, deckung[j])
            else:
                ziel.append(None)
        punkte -= abs(v) / 5000
        if punkte > beste:
            beste, wahl = punkte, ziel
    treffer = sum(j is not None for j in wahl or [])
    return wahl if treffer >= 2 and treffer >= 0.7 * max(len(alt), len(neu)) else None


def _anfuegen(t, zellen, ziel, lagen):
    """Zeilen unten anfügen; Spalten, die es bisher nicht gab, kommen an ihrer Stelle dazu."""
    letzte = -1
    for k in range(len(ziel)):
        if ziel[k] is None:
            letzte += 1
            for z in [t["kopfzeile"] or [], *t["zeilen"]]:
                if z:
                    z.insert(letzte, "")
            t["breite"] += 1
            t["lagen"].insert(letzte, lagen[k])
            ziel = [letzte if n == k else x + 1 if x is not None and x >= letzte else x for n, x in enumerate(ziel)]
        else:
            letzte = ziel[k]
    neu = []
    for z in zellen:
        reihe = [""] * t["breite"]
        for x, j in zip(z, ziel):
            reihe[j] = x
        neu.append(reihe)
    k = _ueberschneidung(t["zeilen"], neu)
    t["doppelt"] = t.get("doppelt", 0) + k
    t["zeilen"] += neu[k:]


def _daneben(t, kopf, zeilen):
    """Nach rechts gescrollt: gleiche Zeilen, andere Spalten, eine Spalte (z.B. die Artikelnummer) steht in beiden Bildern. True = angefügt."""
    n = len(t["zeilen"])
    if n < 3 or n != len(zeilen) or not t["kopfzeile"] or not kopf:
        return False
    for i in range(t["breite"]):
        for j in range(len(kopf)):
            werte = [_gleich([a[i]], [b[j]]) for a, b in zip(t["zeilen"], zeilen)]
            if sum(werte) >= 0.8 * n and len({z[i] for z in t["zeilen"]}) > 0.6 * n:
                frisch = [k for k in range(len(kopf)) if kopf[k] not in t["kopfzeile"]]
                t["kopfzeile"] += [kopf[k] for k in frisch]
                for a, b in zip(t["zeilen"], zeilen):
                    a += [b[k] for k in frisch]
                t["breite"] += len(frisch)
                t["lagen"] = []
                return True
    return False


def lesen(bilder, ocr=None, fortschritt=None, eine=False):
    """Ein oder mehrere Bilder -> {"tabellen": [{titel, spalten, zeilen, gelb, kopf, doppelt}], "text", "daneben", "ohne": Bilder ohne Tabelle}

    Ausschnitte derselben Liste werden eine Tabelle: untereinander nach der Lage der Spalten, nebeneinander über eine gemeinsame Spalte.
    eine=True: auf jeden Fall alles in eine Tabelle («nur eine Excel»)."""
    fertig, texte, daneben, ohne = [], [], [], 0
    for nr, inhalt in enumerate(bilder):
        if fortschritt:
            fortschritt(nr, len(bilder))
        r = ein_bild(inhalt, ocr)
        texte.append(r["text"])
        daneben.append(r["daneben"])
        if not r["zellen"]:
            ohne += 1
            continue
        zellen, lagen = [list(z) for z in r["zellen"]], list(r["lagen"])
        kopf = zellen[0] if _kopf_da(zellen) else None
        sicher = kopf and sum(1 for x in kopf if KOPF_WORT.search(x)) >= 0.4 * len(kopf)
        passt = False
        for t in reversed(fertig):
            ziel = _zuordnen(t["lagen"], lagen) if t["lagen"] else None
            gleich = kopf and t["kopfzeile"] and _gleich(t["kopfzeile"], kopf)
            if gleich or not kopf and not t["lagen"] and t["breite"] == len(zellen[0]):
                ziel = list(range(len(zellen[0])))
            elif sicher and t["kopfzeile"] and _daneben(t, kopf, zellen[1:]):
                passt = True
                break
            elif sicher and t["kopfzeile"] and ziel:                # zwei verschiedene Überschriften: nur dieselbe Liste, wenn die Namen meistens stimmen
                stimmt = sum(1 for x, j in zip(kopf, ziel) if j is not None and _gleich([x], [t["kopfzeile"][j]]))
                ziel = ziel if stimmt >= 0.5 * len(kopf) else None
                gleich = bool(ziel)
            if ziel is None and eine:
                namen = [next((j for j, y in enumerate(t["kopfzeile"] or []) if _gleich([x], [y])), None) for x in kopf or []]
                da = [j for j in namen if j is not None]
                ziel = namen if len(da) >= 2 and da == sorted(set(da)) else [j if j < t["breite"] else None for j in range(len(zellen[0]))]
                gleich = gleich or ziel is namen
            if ziel is None:
                continue
            if sicher and not t["kopfzeile"]:                       # der Ausschnitt mit der Überschrift kam erst später: er gehört nach oben
                oben = {"kopfzeile": kopf, "zeilen": zellen[1:], "lagen": lagen, "breite": len(kopf)}
                zurueck = _zuordnen(lagen, t["lagen"]) if t["lagen"] else None
                _anfuegen(oben, t["zeilen"], zurueck or [j if j < len(kopf) else None for j in range(t["breite"])], t["lagen"] or [(0, 0)] * t["breite"])
                t.clear()
                t.update(oben)
            else:
                _anfuegen(t, zellen[1:] if gleich else zellen, ziel, lagen)
            passt = True
            break
        if not passt:
            fertig.append({"kopfzeile": kopf, "zeilen": zellen[1:] if kopf else zellen, "lagen": lagen, "breite": len(zellen[0])})
    erg = []
    for i, t in enumerate(fertig):
        spalten = _eindeutig(t["kopfzeile"] or [""] * t["breite"])
        zeilen, gelb = _bereinigen(spalten, t["zeilen"])
        _codes_angleichen(spalten, zeilen)
        voll = [j for j in range(len(spalten)) if any(z[j] for z in zeilen) or t["kopfzeile"] and t["kopfzeile"][j].replace(UNLESBAR, "") or any(k == j for _, k in gelb)]
        if len(voll) < len(spalten):                               # angeschnittene Spalte ohne Inhalt
            spalten, zeilen, gelb = [spalten[j] for j in voll], [[z[j] for j in voll] for z in zeilen], {(i, voll.index(j)) for i, j in gelb if j in voll}
        erg.append({"titel": f"Tabelle {i + 1}" if len(fertig) > 1 else "Tabelle", "spalten": spalten, "zeilen": zeilen, "kopf": bool(t["kopfzeile"]), "doppelt": t.get("doppelt", 0),
                    "gelb": sorted([a, b] for a, b in gelb)})
    return {"tabellen": erg, "text": "\n\n".join(t for t in texte if t.strip()), "daneben": "\n".join(t for t in daneben if t.strip()), "ohne": ohne}
