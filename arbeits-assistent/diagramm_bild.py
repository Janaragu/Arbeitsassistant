"""
diagramm_bild.py – die Diagramme einer PowerPoint-Folie zeichnen (für Vorschau und PDF ohne PowerPoint)

Säulen, Balken, Linien, Flächen und Kreise aus dem echten Diagramm der Folie: gleiche Zahlen, Farben, Beschriftungen und
Zahlenformate. Die Anordnung folgt PowerPoint so nah wie nötig; massgebend ist immer die .pptx.
"""

import math

import schrift as s
from excel_lesen import skala, zahl_text
from zeichnung import auf, mischen

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
AKZENTE = ("accent1", "accent2", "accent3", "accent4", "accent5", "accent6")


def _val(el, name, standard=None):
    k = el.find(f"{C}{name}") if el is not None else None
    return k.get("val", "1") if k is not None else standard


def _an(el, name, standard=False):
    w = _val(el, name)
    return standard if w is None else w in ("1", "true")


def _werte(el):
    """Zwischengespeicherte Werte (numCache/strCache) als Liste, Lücken als None."""
    if el is None:
        return []
    c = next((k for k in el.iter() if k.tag in (f"{C}numCache", f"{C}strCache", f"{C}numLit", f"{C}strLit")), None)
    if c is None:
        return []
    n = int(_val(c, "ptCount", "0"))
    aus = [None] * n
    zahl = c.tag in (f"{C}numCache", f"{C}numLit")
    for p in c.findall(f"{C}pt"):
        v = p.find(f"{C}v")
        if v is not None and v.text is not None and int(p.get("idx")) < n:
            aus[int(p.get("idx"))] = float(v.text) if zahl else v.text
    return aus


class _Text:
    """Schrift einer Diagrammbeschriftung (txPr)."""

    def __init__(self, z, *ketten):
        self.g, self.fett, self.farbe, self.familie = 10.0, False, z.t.name("tx1"), z.t.minor
        for el in ketten:
            tx = el.find(f"{C}txPr") if el is not None and el.tag != f"{C}rich" else el
            d = next(tx.iter(f"{A}defRPr", f"{A}rPr"), None) if tx is not None else None
            if d is None:
                continue
            if d.get("sz"):
                self.g = int(d.get("sz")) / 100
            if d.get("b"):
                self.fett = d.get("b") in ("1", "true")
            f = z.t.farbe(d.find(f"{A}solidFill"))[0] if d.find(f"{A}solidFill") is not None else None
            self.farbe = f or self.farbe
            l = d.find(f"{A}latin")
            if l is not None:
                self.familie = z.t.schriftname(l.get("typeface"))
        self.sch = s.schrift(self.familie, self.fett)

    def breite(self, t):
        return max((self.sch.breite(x, self.g) for x in str(t).split("\n")), default=0)

    @property
    def zeile(self):
        return self.g * 1.2


def _farbe(z, sp, ersatz):
    """Füllfarbe einer Reihe oder eines Punkts."""
    f = z._fuellung(sp) if sp is not None else None
    if f is None:
        if sp is not None and sp.find(f"{A}noFill") is not None:
            return None
        return ersatz
    if f[0] == "farbe" and f[2] < 1:
        return mischen(f[1], "FFFFFF", 1 - f[2])
    return f[1] if f[0] == "farbe" else f[1][0][1] if f[0] == "verlauf" else ersatz


def _strichfarbe(z, sp, ersatz):
    ln = sp.find(f"{A}ln") if sp is not None else None
    if ln is None:
        return ersatz, 2.25
    if ln.find(f"{A}noFill") is not None:
        return None, 0
    return z.t.farbe(ln.find(f"{A}solidFill"))[0] or ersatz, int(ln.get("w") or 28575) / 12700


def _reihen(z, gruppe, versatz):
    aus, linie = [], gruppe.tag in (f"{C}lineChart", f"{C}line3DChart")
    for i, ser in enumerate(gruppe.findall(f"{C}ser")):
        nr = int(_val(ser, "idx", str(versatz + i)))
        sp = ser.find(f"{C}spPr")
        name = "".join(x or "" for x in _werte(ser.find(f"{C}tx"))) if ser.find(f"{C}tx") is not None else f"Reihe {nr + 1}"
        val = ser.find(f"{C}val")
        code = next((k.text for k in val.iter(f"{C}formatCode")), "General") if val is not None else "General"
        farbe = _farbe(z, sp, z.t.name(AKZENTE[nr % 6]))
        if linie:                                                 # bei Linien zählt die Strichfarbe
            farbe = _strichfarbe(z, sp, farbe)[0] or farbe
        aus.append({"name": name, "werte": _werte(val), "kat": _werte(ser.find(f"{C}cat")), "farbe": farbe, "linie": linie, "sp": sp, "el": ser, "code": code,
                    "punkte": {int(_val(p, "idx", "0")): _farbe(z, p.find(f"{C}spPr"), None) for p in ser.findall(f"{C}dPt")},
                    "raender": {int(_val(p, "idx", "0")): _strichfarbe(z, p.find(f"{C}spPr"), None) for p in ser.findall(f"{C}dPt")}})
    return aus


def _beschriftung(z, gruppe, reihe, wurzel):
    """(zeigen?, Zahlenformat, Schrift, Lage)"""
    d = reihe["el"].find(f"{C}dLbls")
    d = d if d is not None else gruppe.find(f"{C}dLbls")
    if d is None or not (_an(d, "showVal") or _an(d, "showPercent")):
        return None
    nf = d.find(f"{C}numFmt")
    return {"code": nf.get("formatCode") if nf is not None and nf.get("sourceLinked") not in ("1", "true") else reihe["code"], "schrift": _Text(z, wurzel, d),
            "lage": _val(d, "dLblPos"), "prozent": _an(d, "showPercent"), "eigen": d.find(f"{C}txPr") is not None}


def zeichnen(z, part, r):
    x, y, b, h = z.r_diagramm = r
    wurzel = part._element
    chart = wurzel.find(f"{C}chart")
    plot = chart.find(f"{C}plotArea")
    blatt = z.blatt
    sp = wurzel.find(f"{C}spPr")
    if sp is not None:
        z._fuellen(sp, r, part, None)
    rand = 4
    x, y, b, h = x + rand, y + rand, b - 2 * rand, h - 2 * rand
    gruppen, alle = [], []
    for g in plot:
        art = g.tag.replace(C, "")
        if art in ("barChart", "bar3DChart", "lineChart", "pieChart", "doughnutChart", "areaChart", "pie3DChart"):
            reihen = _reihen(z, g, len(alle))
            gruppen.append((art, g, reihen))
            alle += reihen
    if not alle:
        return
    # Titel
    titel = chart.find(f"{C}title")
    if titel is not None and not _an(chart, "autoTitleDeleted"):
        rich = titel.find(f"{C}tx/{C}rich")
        text = "\n".join("".join(t.text or "" for t in p.iter(f"{A}t")) for p in rich.findall(f"{A}p")) if rich is not None else alle[0]["name"]
        t = _Text(z, wurzel, rich)
        for zeile in text.split("\n"):
            blatt.text(x + b / 2, y + t.g, zeile, t.sch, t.g, t.farbe, "mitte")
            y, h = y + t.zeile, h - t.zeile
        y, h = y + 6, h - 6
    # Legende
    leg = chart.find(f"{C}legend")
    kreis = gruppen[0][0] in ("pieChart", "doughnutChart", "pie3DChart")
    kat = next((q["kat"] for q in alle if q["kat"]), [])
    if leg is not None:
        t = _Text(z, wurzel, leg)
        if kreis:
            eintraege = [(k, gruppen[0][2][0]["punkte"].get(i) or z.t.name(AKZENTE[i % 6])) for i, k in enumerate(kat)]
        else:
            eintraege = [(q["name"], q["farbe"] or _strichfarbe(z, q["sp"], "808080")[0]) for q in alle]
        linie = not kreis and all(q["linie"] for q in alle)

        def zeichen(lx, ly, f):                                   # Linie: kurzer Strich, sonst ein Kästchen
            if linie:
                blatt.linie(lx - 3, ly - kast * 0.45, lx + kast + 1, ly - kast * 0.45, f or "808080", 2.25)
            else:
                blatt.rechteck(lx, ly - kast, kast, kast, f or "808080", radius=1.5)
        pos = _val(leg, "legendPos", "r")
        kast = t.g * 0.75
        if pos in ("b", "t"):
            weit = lambda l: sum(kast + 5 + t.breite(n) for n, _ in l) + 16 * (len(l) - 1)  # noqa: E731
            zeilen = [[]]
            for q in eintraege:
                if zeilen[-1] and weit([*zeilen[-1], q]) > b:
                    zeilen.append([])
                zeilen[-1].append(q)
            hoch = len(zeilen) * t.zeile + 8
            ly = (y + h - hoch + 8 + t.g * 0.95) if pos == "b" else y + t.g
            for reihe in zeilen:
                lx = x + (b - weit(reihe)) / 2
                for n, f in reihe:
                    zeichen(lx, ly, f)
                    blatt.text(lx + kast + 5, ly, n, t.sch, t.g, t.farbe)
                    lx += kast + 5 + t.breite(n) + 16
                ly += t.zeile
            h -= hoch
            if pos == "t":
                y += hoch
        else:
            lb = kast + 5 + max(t.breite(n) for n, _ in eintraege) + 10
            ly = y + (h - t.zeile * 1.25 * len(eintraege)) / 2 + t.g
            for n, f in eintraege:
                zeichen(x + b - lb + 10, ly, f)
                blatt.text(x + b - lb + 15 + kast, ly, n, t.sch, t.g, t.farbe)
                ly += t.zeile * 1.25
            b -= lb
    if kreis:
        _kreis(z, gruppen[0], wurzel, (x, y, b, h), kat)
        return
    _achsendiagramm(z, plot, gruppen, alle, kat, wurzel, (x, y, b, h))


def _kreis(z, gruppe, wurzel, r, kat):
    x, y, b, h = r
    art, g, reihen = gruppe
    q = reihen[0]
    werte = [max(0, v or 0) for v in q["werte"]]
    summe = sum(werte) or 1
    rad = min(b, h) / 2 - 6
    mx, my = x + b / 2, y + h / 2
    loch = rad * int(_val(g, "holeSize", "50")) / 100 if art == "doughnutChart" else 0
    d = _beschriftung(z, g, q, wurzel)
    a = math.radians(int(_val(g, "firstSliceAng", "0")) - 90)
    for i, v in enumerate(werte):
        da = 2 * math.pi * v / summe
        f = q["punkte"].get(i) or z.t.name(AKZENTE[i % 6])
        n = max(1, math.ceil(da / (math.pi / 2)))
        punkte = [("M", mx + loch * math.cos(a), my + loch * math.sin(a)), ("L", mx + rad * math.cos(a), my + rad * math.sin(a))]
        for radius, richtung in ((rad, 1), (loch, -1)):
            start = a if richtung == 1 else a + da
            if radius == 0:
                break
            if richtung == -1:
                punkte.append(("L", mx + loch * math.cos(start), my + loch * math.sin(start)))
            for k in range(n):
                a1, a2 = start + richtung * da * k / n, start + richtung * da * (k + 1) / n
                kf = 4 / 3 * math.tan((a2 - a1) / 4)
                punkte.append(("C", mx + radius * (math.cos(a1) - kf * math.sin(a1)), my + radius * (math.sin(a1) + kf * math.cos(a1)),
                               mx + radius * (math.cos(a2) + kf * math.sin(a2)), my + radius * (math.sin(a2) - kf * math.cos(a2)), mx + radius * math.cos(a2), my + radius * math.sin(a2)))
        punkte.append(("Z",))
        z.blatt.pfad(punkte, f, "FFFFFF", 1.5)
        if d and da > 0.25:
            t = d["schrift"]
            text = zahl_text(v / summe, "0%") if d["prozent"] else zahl_text(q["werte"][i], d["code"])
            w, ab = a + da / 2, (rad + loch) / 2 if loch else rad * 0.66
            z.blatt.text(mx + ab * math.cos(w), my + ab * math.sin(w) + t.g * 0.35, text, t.sch, t.g, t.farbe if d["eigen"] else auf(f), "mitte")
        a += da


def _achsendiagramm(z, plot, gruppen, alle, kat, wurzel, r):
    x, y, b, h = r
    blatt = z.blatt
    cat = next((k for k in plot if k.tag in (f"{C}catAx", f"{C}dateAx")), None)
    val = plot.find(f"{C}valAx")
    n = max([len(kat), *[len(q["werte"]) for q in alle]])
    kat = [str(k) if k is not None else "" for k in (kat or range(1, n + 1))] + [""] * (n - len(kat or range(n)))
    liegend = any(a in ("barChart", "bar3DChart") and _val(g, "barDir") == "bar" for a, g, _ in gruppen)
    grp = _val(gruppen[0][1], "grouping", "clustered")
    gestapelt, hundert = grp in ("stacked", "percentStacked"), grp == "percentStacked"
    summen = [sum(abs(q["werte"][i] or 0) for q in alle if i < len(q["werte"])) or 1 for i in range(n)]

    def wert(q, i):
        v = q["werte"][i] if i < len(q["werte"]) else None
        return v / summen[i] if hundert and v is not None else v
    if gestapelt:
        hoch = max(sum(max(0, wert(q, i) or 0) for q in alle) for i in range(n))
        tief = min(sum(min(0, wert(q, i) or 0) for q in alle) for i in range(n))
    else:
        w = [v for q in alle for v in q["werte"] if v is not None] or [0]
        hoch, tief = max(w), min(w)
    skal = val.find(f"{C}scaling") if val is not None else None
    ab_null = _val(skal, "min") is not None or any(a not in ("lineChart", "line3DChart") for a, _, _ in gruppen)
    fest_schritt = float(_val(val, "majorUnit")) if val is not None and _val(val, "majorUnit") is not None else None
    von, bis, schritt = skala(tief, hoch if not hundert else 1, 5, ab_null, fest_schritt)
    if hundert:
        von, bis, schritt = min(0, von), 1.0, 0.1
    if _val(skal, "max") is not None:
        bis = float(_val(skal, "max"))
    if _val(skal, "min") is not None:
        von = float(_val(skal, "min"))
    if bis <= von:
        bis = von + 1
    tk, tv = _Text(z, wurzel, cat), _Text(z, wurzel, val)
    kat_zeigen = cat is not None and not _an(cat, "delete") and _val(cat, "tickLblPos", "nextTo") != "none"
    val_zeigen = val is not None and not _an(val, "delete") and _val(val, "tickLblPos", "nextTo") != "none"
    umgekehrt = cat is not None and _val(cat.find(f"{C}scaling"), "orientation", "minMax") == "maxMin"
    nf = val.find(f"{C}numFmt") if val is not None else None
    vcode = nf.get("formatCode") if nf is not None and nf.get("sourceLinked") not in ("1", "true") else "0%" if hundert else alle[0]["code"]
    marken = [von + schritt * i for i in range(int(round((bis - von) / schritt)) + 1)] if (bis - von) / schritt < 60 else [von, bis]
    labels = {q["name"]: _beschriftung(z, g, q, wurzel) for _, g, rr in gruppen for q in rr}
    platz_l = max((d["schrift"].zeile for d in labels.values() if d), default=0)
    if liegend:
        kb = 0
        if kat_zeigen:
            kb = min(b * 0.45, max(tk.breite(k) for k in kat) + 10)
        rechts = max([0, *[d["schrift"].breite(zahl_text(v, d["code"])) + 8 for q in alle for d in [labels[q["name"]]] if d and not gestapelt for v in q["werte"] if v is not None]])
        px, pw = x + kb, b - kb - (rechts if not gestapelt else 6)
        py, ph = y, h - (tv.zeile + 6 if val_zeigen else 0)
    else:
        vb = max(tv.breite(zahl_text(m, vcode)) for m in marken) + 8 if val_zeigen else 0
        px, pw = x + vb, b - vb
        zeilen_k = [_umbruch(k, tk, pw / n * 0.96) for k in kat]
        kh = max((len(q) for q in zeilen_k), default=0) * tk.zeile + 8 if kat_zeigen else 4
        oben = platz_l + 4 if not gestapelt else 4
        py, ph = y + oben, h - oben - kh
    fest = plot.find(f"{C}layout/{C}manualLayout")
    if fest is not None and _val(fest, "layoutTarget") == "inner":
        gx, gy, gb, gh = z.r_diagramm
        px, py = gx + float(_val(fest, "x", "0")) * gb, gy + float(_val(fest, "y", "0")) * gh
        pw, ph = float(_val(fest, "w", "1")) * gb, float(_val(fest, "h", "1")) * gh
        kb = px - gx if liegend else 0
    pos = (lambda v: px + pw * (v - von) / (bis - von)) if liegend else (lambda v: py + ph * (1 - (v - von) / (bis - von)))
    # Gitter und Werteachse
    gitter = val.find(f"{C}majorGridlines") if val is not None else None
    if gitter is not None:
        f, w = _strichfarbe(z, gitter.find(f"{C}spPr"), "D9D9D9")
        for m in marken:
            p = pos(m)
            if f:
                blatt.linie(p, py, p, py + ph, f, min(w, 0.75)) if liegend else blatt.linie(px, p, px + pw, p, f, min(w, 0.75))
    if val_zeigen:
        for m in marken:
            if liegend:
                blatt.text(pos(m), py + ph + tv.zeile, zahl_text(m, vcode), tv.sch, tv.g, tv.farbe, "mitte")
            else:
                blatt.text(px - 6, pos(m) + tv.g * 0.35, zahl_text(m, vcode), tv.sch, tv.g, tv.farbe, "rechts")
    band = (ph if liegend else pw) / n
    mitte = lambda i: (py if liegend else px) + band * ((n - 1 - i if liegend and not umgekehrt else i) + 0.5)  # noqa: E731
    for art, g, reihen in gruppen:
        if art in ("barChart", "bar3DChart"):
            luecke, ueber = float(_val(g, "gapWidth", "150")) / 100, float(_val(g, "overlap", "100" if gestapelt else "0")) / 100
            k = 1 if gestapelt else len(reihen)
            dicke = band / (k - (k - 1) * ueber + luecke) if k > 1 else band / (1 + luecke)
            for i in range(n):
                plus = minus = 0.0
                for j, q in enumerate(reihen):
                    v = wert(q, i)
                    if v is None:
                        continue
                    f = q["punkte"].get(i) or q["farbe"]
                    if gestapelt:
                        a, e = (plus, plus + v) if v >= 0 else (minus, minus + v)
                        plus, minus = (e, minus) if v >= 0 else (plus, e)
                        ab = -dicke / 2
                    else:
                        a, e = max(von, 0) if von <= 0 <= bis else von, v
                        spanne = dicke * (k - (k - 1) * ueber)
                        jj = (len(reihen) - 1 - j) if liegend and not umgekehrt else j
                        ab = -spanne / 2 + jj * dicke * (1 - ueber)
                    p1, p2 = sorted((pos(a), pos(e)))
                    q0 = mitte(i) + ab
                    if f:
                        rf, rb = q["raender"].get(i, (None, 0))
                        blatt.rechteck(*((p1, q0, p2 - p1, dicke) if liegend else (q0, p1, dicke, p2 - p1)), f, rf, rb)
                    d = labels[q["name"]]
                    if d:
                        t, text = d["schrift"], zahl_text(q["werte"][i], d["code"])
                        lage = d["lage"] or ("ctr" if gestapelt else "outEnd")
                        innen = lage in ("ctr", "inEnd", "inBase")
                        if liegend:
                            if innen and p2 - p1 > t.breite(text) + 4:
                                blatt.text((p1 + p2) / 2 if lage == "ctr" else p2 - 5, q0 + dicke / 2 + t.g * 0.35, text, t.sch, t.g, t.farbe if d["eigen"] else auf(f or "FFFFFF"), "mitte" if lage == "ctr" else "rechts")
                            elif not innen:
                                blatt.text(p2 + 4 if v >= 0 else p1 - 4, q0 + dicke / 2 + t.g * 0.35, text, t.sch, t.g, t.farbe, "links" if v >= 0 else "rechts")
                        elif innen and p2 - p1 > t.g * 1.3:
                            blatt.text(q0 + dicke / 2, {"ctr": (p1 + p2) / 2 + t.g * 0.35, "inEnd": p1 + t.g * 1.15}.get(lage, p2 - 4), text, t.sch, t.g, t.farbe if d["eigen"] else auf(f or "FFFFFF"), "mitte")
                        elif not innen:
                            blatt.text(q0 + dicke / 2, p1 - 4 if v >= 0 else p2 + t.g + 2, text, t.sch, t.g, t.farbe, "mitte")
        else:
            for q in reihen:
                f, w = _strichfarbe(z, q["sp"], q["farbe"])
                pts = [(mitte(i), pos(wert(q, i))) if i < len(q["werte"]) and q["werte"][i] is not None else None for i in range(n)]
                if art == "areaChart":
                    voll = [p for p in pts if p]
                    if voll:
                        blatt.pfad([("M", voll[0][0], pos(max(von, 0))), *[("L", *p) for p in voll], ("L", voll[-1][0], pos(max(von, 0))), ("Z",)], q["farbe"], deckkraft=0.85)
                    continue
                zug, offen = [], True
                for p in pts:
                    if p is None:
                        offen = True
                        continue
                    zug.append(("M" if offen else "L", *p))
                    offen = False
                if f and len(zug) > 1:
                    blatt.pfad(zug, None, f, w, rund=True)
                m = q["el"].find(f"{C}marker")
                if m is None or _val(m, "symbol") != "none":
                    rad = float(_val(m, "size", "5")) / 2 if m is not None else 2.5
                    mf = _farbe(z, m.find(f"{C}spPr") if m is not None else None, f or q["farbe"])
                    for p in pts:
                        if p:
                            blatt.ellipse(p[0] - rad, p[1] - rad, 2 * rad, 2 * rad, mf, "FFFFFF", 1)
                d = labels[q["name"]]
                einzeln = {int(_val(e, "idx", "0")): e for e in q["el"].findall(f"{C}dLbls/{C}dLbl")}
                for i, p in enumerate(pts):
                    if p is None or not (d or (i in einzeln and _an(einzeln[i], "showVal"))) or (i in einzeln and _an(einzeln[i], "delete")):
                        continue
                    t = _Text(z, wurzel, q["el"].find(f"{C}dLbls"), einzeln.get(i))
                    nf_e = (einzeln[i] if i in einzeln else q["el"].find(f"{C}dLbls"))
                    nf_e = nf_e.find(f"{C}numFmt") if nf_e is not None else None
                    code = nf_e.get("formatCode") if nf_e is not None else q["code"]
                    lage = _val(einzeln.get(i), "dLblPos") or (d or {}).get("lage") or "r"
                    hand = einzeln[i].find(f"{C}layout/{C}manualLayout") if i in einzeln else None
                    if hand is not None:                          # von Hand verschoben: Anteil der Diagrammgrösse
                        p = (p[0] + float(_val(hand, "x", "0")) * z.r_diagramm[2], p[1] + float(_val(hand, "y", "0")) * z.r_diagramm[3])
                    if lage == "r":
                        blatt.text(p[0] + 6, p[1] + t.g * 0.35, zahl_text(q["werte"][i], code), t.sch, t.g, t.farbe)
                    elif lage == "l":
                        blatt.text(p[0] - 6, p[1] + t.g * 0.35, zahl_text(q["werte"][i], code), t.sch, t.g, t.farbe, "rechts")
                    else:
                        blatt.text(p[0], p[1] - 7 if lage == "t" else p[1] + t.g + 5, zahl_text(q["werte"][i], code), t.sch, t.g, t.farbe, "mitte")
    # Grundlinie und Kategorien
    if cat is not None and not _an(cat, "delete"):
        f, w = _strichfarbe(z, cat.find(f"{C}spPr"), "BFBFBF")
        null = pos(min(max(0, von), bis))
        if f:
            blatt.linie(null, py, null, py + ph, f, min(w, 1)) if liegend else blatt.linie(px, null, px + pw, null, f, min(w, 1))
    if kat_zeigen:
        weit = max(1, int(_val(cat, "tickLblSkip", "1")))
        tief_lage = _val(cat, "tickLblPos", "nextTo") == "low"
        for i, k in enumerate(kat):
            if i % weit:
                continue
            if liegend:
                q = _umbruch(k, tk, kb - 10)
                ty = mitte(i) - len(q) * tk.zeile / 2 + tk.g * 0.95
                for zeile in q:
                    blatt.text(px - 8, ty, zeile, tk.sch, tk.g, tk.farbe, "rechts")
                    ty += tk.zeile
            else:
                ty = (py + ph if tief_lage or von >= 0 else pos(0)) + tk.g + 6
                for zeile in _umbruch(k, tk, band * weit * 0.96):
                    blatt.text(mitte(i), ty, zeile, tk.sch, tk.g, tk.farbe, "mitte")
                    ty += tk.zeile


def _umbruch(text, t, breite):
    return [q for teil in str(text).split("\n") for q in s.umbrechen(teil, t.sch, t.g, max(10, breite))]
