"""
auswerten.py – Fragen, für die man eine ganze Tabelle durchgehen muss (ohne KI, ohne Oberfläche testbar)

  «Welche Artikel haben keine EAN?»   «Was ist am teuersten?»   «Welche Panels kosten über 100?»
  «Wie viele Artikel sind drin?»      «Durchschnittspreis von Hager»

Kleine KI-Modelle zählen und vergleichen unzuverlässig; hier wird gerechnet. nachschlagen.antwort() ruft das für die Dateien im Gespräch auf.
"""

import re

import nachschlagen as ns

MEHR = r"teuerste\w*|höchste\w*|grösste\w*|schwerste\w*|stärkste\w*|hellste\w*|am (?:teuersten|höchsten|grössten|meisten|schwersten|stärksten|hellsten)"
WENIGER = r"billigste\w*|günstigste\w*|tiefste\w*|niedrigste\w*|kleinste\w*|leichteste\w*|schwächste\w*|am (?:billigsten|günstigsten|tiefsten|niedrigsten|kleinsten|wenigsten|leichtesten)"
UEBER = r"über|mehr als|teurer als|höher als|grösser als|schwerer als|ab|mindestens"
UNTER = r"unter|weniger als|günstiger als|billiger als|tiefer als|kleiner als|leichter als|bis(?: zu)?|höchstens|maximal"
GRENZE = re.compile(rf"\b({UEBER}|{UNTER})\s*(?:chf|eur|fr\.?|€)?\s*(\d[\d'’.,]*)", re.I)
ZWISCHEN = re.compile(r"\bzwischen\s*(?:chf|eur|fr\.?)?\s*(\d[\d'’.,]*)\s*und\s*(?:chf|eur|fr\.?)?\s*(\d[\d'’.,]*)", re.I)
FEHLT = re.compile(r"\b(ohne|keine?[nmr]?|fehl\w*|leer\w*)\b", re.I)
ANZAHL = re.compile(r"\bwie ?viele?\b|\banzahl\b", re.I)
MITTEL = re.compile(r"durchschnitt\w*|im schnitt|mittelwert", re.I)
SUMME = re.compile(r"\b(summe|total|gesamt\w*|zusammengezählt|insgesamt)\b", re.I)
FUELL = set("""artikel artikeln produkte produkten positionen liste preisliste datei tabelle drin darin haben hat kosten kostet preis preise preisen teuer billig günstig stück chf eur franken gibt davon alle
welche welcher welches welchen zeig zeige mir nenne sind stehen steht sollen soll was wie viele wieviele ist das die der den dem ein eine und oder mit von für in im als am an auf ohne keine kein keinen
fehlt fehlen fehlende leer leere über unter ab bis mehr weniger mindestens höchstens zwischen durchschnitt durchschnittspreis durchschnittlich schnitt summe total insgesamt gesamt enthält enthalten dieser diese
diesem dieses hier es noch bitte sag such suche finde irgendwo irgendein irgendeine irgendwas irgendwelche hatte hatten war waren wurde wurden hoch gross klein tief schwer viel viel meisten wenigsten alles
überall jeweils beim bei dort dazu nur auch dann""".split())


def _zahl(text):
    z = ns._zahl(text)
    if z is None and (m := re.match(r"\s*(?:CHF|EUR|USD|Fr\.?|€)?\s*(-?\d[\d'’]*(?:[.,]\d+)?)", str(text or ""))):
        z = ns._zahl(m.group(1))
    return z


def _zahlenspalte(v, j):
    werte = [z[j] for z in v.t["zeilen"][:300] if z[j]]
    return len(werte) >= 2 and v.arten[j] not in ("artikelnummer", "ean", "enr", "code", "hersteller_id", "bezeichnung") and sum(1 for w in werte if _zahl(w) is not None) >= 0.7 * len(werte)


def _stamm(w):
    return re.sub(r"(en|er|es|e|s|n)$", "", w) if len(w) > 4 else w


def _auswahl(v, frage, spaltenworte):
    """Zeilen, um die es geht («Panels», «von Hager»), und die Wörter dazu. None: Ein Wort der Frage kommt in der Tabelle nicht vor."""
    alle, worte = range(len(v.t["zeilen"])), []
    f = re.sub(rf"\b(?:{MEHR}|{WENIGER})\b", " ", ZWISCHEN.sub(" ", GRENZE.sub(" ", frage)), flags=re.I)
    for w in re.findall(r"[\wÄÖÜäöüß&+-]+", f):
        n = ns._norm(w)
        if len(n) < 3 or n in FUELL or n in spaltenworte or MITTEL.fullmatch(n) or re.fullmatch(r"\d+", n) or n in ("eans", "ean", "uvp", "gtin"):
            continue
        worte.append((w, n))
    zeilen = list(alle)
    for w, n in worte:
        s = _stamm(n.split()[0])
        treffer = [i for i in zeilen if re.search(rf"(?<!\w){re.escape(s)}", ns._norm(" ".join(v.t["zeilen"][i])))]
        if not treffer:
            return None, w
        zeilen = treffer
    return zeilen, " ".join(w for w, _ in worte)


def _name(v, i):
    z = v.t["zeilen"][i]
    nr, bez = next((z[j] for j, a in enumerate(v.arten) if a == "artikelnummer" and z[j]), ""), next((z[j] for j, a in enumerate(v.arten) if a == "bezeichnung" and z[j]), "")
    return f"**{nr}** {bez}".strip() if nr else f"**{bez or z[0]}**"


def _tabelle(tabellen, frage):
    """Die Tabelle, deren Spalten oder Einträge in der Frage vorkommen; sonst die grösste."""
    worte = {_stamm(w) for w in ns._norm(frage).split() if len(w) >= 4 and w not in FUELL}

    def passt(v):
        spalten = {_stamm(w) for s in v.t["spalten"] for w in ns._norm(s).split()}
        titel = {_stamm(w) for w in ns._norm(v.t.get("titel") or "").split()}
        return len(worte & spalten) * 2 + len(worte & titel), len(v.t["zeilen"])
    return max(tabellen, key=passt)


def auflisten(frage, verzeichnisse):
    """«Welche Bewegungsmelder gibt es?», «Zeig alle Dimmer»: passende Zeilen. Nur, wenn jedes Hauptwort in der Tabelle vorkommt."""
    f = " ".join((frage or "").split())
    if not re.match(r"(bitte )?(welche\w*|zeig\w*|alle|liste|gibt es|was für|hat es|sind)\b", f, re.I) or len(f) > 120:
        return None
    tabellen = [v for v in verzeichnisse if len(v.t["zeilen"]) >= 3]
    if not tabellen:
        return None
    v = _tabelle(tabellen, f)
    zeilen, worte = _auswahl(v, f, set())
    if not zeilen or not worte or len(zeilen) == len(v.t["zeilen"]):
        return None
    ziel = next((j for a in ("ek", "uvp") for j, x in enumerate(v.arten) if x == a), None)
    zeige = (lambda i: ns._wert(v.t["zeilen"][i][ziel], v.arten[ziel], v.t["spalten"][ziel])) if ziel is not None else None
    return _fertig(v, f"Zu «{worte}» {'steht ein Eintrag' if len(zeilen) == 1 else f'stehen **{len(zeilen)}** Einträge'} darin:\n\n" + _liste(v, zeilen, zeige), zeilen, [])


def antwort(frage, verzeichnisse):
    """Rückgabe wie nachschlagen.antwort oder None, wenn es keine solche Frage ist."""
    f = " ".join((frage or "").split())
    mehr, weniger = re.search(rf"\b(?:{MEHR})\b", f, re.I), re.search(rf"\b(?:{WENIGER})\b", f, re.I)
    grenze, zwischen, fehlt = GRENZE.search(f), ZWISCHEN.search(f), FEHLT.search(f)
    anzahl, mittel, summe = ANZAHL.search(f), MITTEL.search(f), SUMME.search(f)
    if not (mehr or weniger or grenze or zwischen or fehlt or anzahl or mittel or summe) or len(f) > 160:
        return None
    tabellen = [v for v in verzeichnisse if len(v.t["zeilen"]) >= 2]
    if not tabellen:
        return None
    v = _tabelle(tabellen, f)
    spalten = v.t["spalten"]
    arten, _, woertlich = ns._wuensche(f, spalten)
    ziel = next((j for a in arten if a != "anzahl" for j, x in enumerate(v.arten) if x == a), None)
    ziel = woertlich[0] if ziel is None and woertlich else ziel
    zahlen = [j for j in range(len(spalten)) if _zahlenspalte(v, j)]
    spaltenworte = {w for s in spalten for w in ns._norm(s).split()}
    spaltenworte |= {w for w in ns._norm(f).split() for _, muster in ns.WUNSCH if re.fullmatch(muster, w)}
    if fehlt and ziel is not None and not grenze:
        zeilen, worte = _auswahl(v, FEHLT.sub(" ", f), spaltenworte)
        if zeilen is None:
            return None
        leer = [i for i in zeilen if not v.t["zeilen"][i][ziel]]
        ohne_zahl = [i for i in zeilen if v.t["zeilen"][i][ziel] and _zahl(v.t["zeilen"][i][ziel]) is None] if ziel in zahlen else []
        was = f"{worte} " if worte else ""
        if ohne_zahl and not leer:
            text = f"Bei {'einem Eintrag' if len(ohne_zahl) == 1 else f'**{len(ohne_zahl)}** Einträgen'} steht unter «{spalten[ziel]}» keine Zahl:\n\n" + _liste(v, ohne_zahl, lambda i: f"«{v.t['zeilen'][i][ziel]}»")
            return _fertig(v, text, ohne_zahl, [ziel])
        if not leer:
            text = f"Bei {'allen' if len(zeilen) > 1 else 'dem einen'} {len(zeilen)} {'Einträgen' if len(zeilen) > 1 else 'Eintrag'}{' zu ' + worte if worte else ''} steht etwas unter «{spalten[ziel]}», es fehlt nichts."
            return _fertig(v, text, [], [ziel])
        text = f"Bei **{len(leer)}** von {len(zeilen)} {was}{'Artikeln' if not worte else 'Einträgen'} fehlt «{spalten[ziel]}»:\n\n" + _liste(v, leer, None)
        return _fertig(v, text, leer, [ziel])
    if not zahlen and not anzahl:
        return None
    if ziel is None or ziel not in zahlen:
        ziel = next((j for a in ("ek", "uvp") for j, x in enumerate(v.arten) if x == a and j in zahlen), zahlen[0] if zahlen else None)
    zeilen, worte = _auswahl(v, f, spaltenworte)
    if zeilen is None:
        return None
    art, titel = (v.arten[ziel], spalten[ziel]) if ziel is not None else ("", "")
    zu = f" zu «{worte}»" if worte else ""
    mit = [(z, i) for i in zeilen if ziel is not None and (z := _zahl(v.t["zeilen"][i][ziel])) is not None]
    zeige = lambda i: ns._wert(v.t["zeilen"][i][ziel], art, titel)               # noqa: E731

    def rund(x):
        return ns._wert(f"{x:.2f}", art, titel) if art in ("ek", "uvp") else f"{x:,.2f}".replace(",", "’").rstrip("0").rstrip(".")
    if (grenze or zwischen) and mit:
        if zwischen:
            a, b = _zahl(zwischen.group(1)), _zahl(zwischen.group(2))
            passt, satz = [(z, i) for z, i in mit if a <= z <= b], f"zwischen {rund(a)} und {rund(b)}"
        else:
            wort, x = grenze.group(1).lower(), _zahl(grenze.group(2))
            if x is None:
                return None
            ueber = re.fullmatch(UEBER, wort, re.I)
            genau = wort in ("ab", "mindestens", "bis", "bis zu", "höchstens", "maximal")
            passt = [(z, i) for z, i in mit if (z > x or genau and z == x if ueber else z < x or genau and z == x)]
            satz = f"{wort} {rund(x)}"
        passt.sort(reverse=not re.search(rf"\b(?:{UNTER})\b", satz, re.I))
        treffer = [i for _, i in passt]
        if not treffer:
            return _fertig(v, f"Kein Eintrag{zu} liegt bei «{titel}» {satz}.", [], [ziel])
        text = f"**{len(treffer)}** von {len(mit)} Einträgen{zu} {'liegt' if len(treffer) == 1 else 'liegen'} bei «{titel}» {satz}" + (":\n\n" + _liste(v, treffer, zeige) if not anzahl or len(treffer) <= 8 else ".")
        return _fertig(v, text, treffer, [ziel])
    if (mehr or weniger) and mit:
        mit.sort(reverse=bool(mehr))
        beste = [i for z, i in mit if z == mit[0][0]]
        folge = [i for _, i in mit[:5]]
        text = f"{'Am höchsten' if mehr else 'Am tiefsten'} ist «{titel}»{zu} bei {ns._aufzaehlen([_name(v, i) for i in beste], 4)}: **{zeige(beste[0])}**."
        if len(mit) > len(beste):
            text += "\n\nDanach kommen:\n\n" + "\n".join(f"- {_name(v, i)}: {zeige(i)}" for i in [i for i in folge if i not in beste][:4])
        return _fertig(v, text, [i for _, i in mit[:30]], [ziel])
    if (mittel or summe) and mit:
        s = sum(z for z, _ in mit)
        text = f"Im Durchschnitt liegt «{titel}»{zu} bei **{rund(s / len(mit))}** ({len(mit)} Einträge)." if mittel else f"«{titel}»{zu} ergibt zusammen **{rund(s)}** ({len(mit)} Einträge)."
        return _fertig(v, text, [i for _, i in mit], [ziel])
    if anzahl and not (mehr or weniger):
        gezaehlt = next((j for a in arten if a in ("hersteller", "kategorie", "pm") for j, x in enumerate(v.arten) if x == a), None)
        if gezaehlt is not None and not worte:
            werte = sorted({v.t["zeilen"][i][gezaehlt] for i in zeilen if v.t["zeilen"][i][gezaehlt]})
            return _fertig(v, f"Es sind **{len(werte)}** verschiedene unter «{spalten[gezaehlt]}»: {ns._aufzaehlen(werte)}.", zeilen, [gezaehlt])
        return _fertig(v, f"{f'Zu «{worte}» stehen' if worte else 'Es stehen'} **{ns._tausend(len(zeilen))}** Artikel darin.", zeilen, [])
    return None


def _liste(v, nummern, zeige, hoechstens=8):
    return "\n".join(f"- {_name(v, i)}" + (f": {zeige(i)}" if zeige else "") for i in nummern[:hoechstens]) + (f"\n- … und {len(nummern) - hoechstens} weitere, rechts siehst du alle" if len(nummern) > hoechstens else "")


def _fertig(v, text, nummern, treffer):
    seiten = sorted({v.t["seiten"][i] for i in nummern}) or [1]
    return {"text": text, "tabelle": {"spalten": v.t["spalten"], "zeilen": [v.t["zeilen"][i] for i in nummern[:400]], "gesamt": len(nummern)}, "treffer": treffer,
            "quellen": [{"quelle": v.t.get("quelle") or "Tabelle", "seite": seiten[0] if v.t.get("seiten_anzahl", 1) > 1 and len(seiten) == 1 else None, "pfad": v.t.get("pfad")}]}
