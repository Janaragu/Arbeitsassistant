"""
verstehen.py – was ist im Chat gemeint? Aus den Worten und den Dateien, ohne KI (ohne Oberfläche testbar)

  wunsch(text, dateien)       welches Werkzeug: «Mach daraus ein Excel» mit einer Preisliste -> preisliste
  satz(dateien), wahl(…)      nach dem Hineinziehen: «Das ist eine Preisliste mit 24 Artikeln.» und die passenden Knöpfe
  alt_und_neu(a, b)           welche Preisliste ist die alte? (Jahr, Datum, «alt/neu» im Namen)
  anhaenge_suchen(text, …)    «die Preisliste von Anna» -> der Anhang in ihrer Mail
  mail_suchen(text, …)        «Antworte Lumina, dass …» -> welche Mail, welcher Hinweis

dateien: [{"name", "art", "umfang", …}] wie aus anhang.erkennen()
"""

import re

LISTEN = ("Preisliste", "Angebot")
BELEGE = ("Rechnung", "Auftragsbestätigung", "Lieferschein")
ARTIKEL = {"Preisliste": "eine", "Datenblatt": "ein", "Angebot": "ein", "Auftragsbestätigung": "eine", "Rechnung": "eine", "Lieferschein": "ein", "Vertrag": "ein", "Protokoll": "ein",
           "Herstellerliste": "eine", "Jahresgespräch": "die Eingabe-Excel fürs", "Präsentation": "eine", "Tabelle": "eine", "Bild": "ein", "Dokument": "ein", "Mail": "eine"}
MEHRZAHL = {"Preisliste": "Preislisten", "Datenblatt": "Datenblätter", "Angebot": "Angebote", "Auftragsbestätigung": "Auftragsbestätigungen", "Rechnung": "Rechnungen",
            "Lieferschein": "Lieferscheine", "Vertrag": "Verträge", "Protokoll": "Protokolle", "Präsentation": "Präsentationen", "Tabelle": "Tabellen", "Bild": "Bilder",
            "Dokument": "Dokumente", "Mail": "Mails", "Herstellerliste": "Herstellerlisten", "Jahresgespräch": "Jahresgespräche"}

EXCEL_ZIEL = r"(zu|als|in|ins|ein\w*|die|das|saubere\w*|neue\w*|fertige\w*)\s+(saubere\w*\s+|neue\w*\s+|fertige\w*\s+)?(excel\w*|xlsx|csv|tabelle)\b|\bexcel\b.{0,30}(mach|erstell|gib|brauch|daraus|draus)|importtool|import-tool"
PDF_ZIEL = r"(?<!aus diesem )(?<!aus dem )(?<!aus einem )(?<!von diesem )(\b(zu|als|in|ins)\s+(ein\w*\s+|einzige\w*\s+|neue\w*\s+|sauberes\s+)*pdf\b|\bein\w*\s+(einzige\w*\s+|neue\w*\s+|sauberes\s+|gemeinsame\w*\s+)*pdf\b.{0,24}(mach|erstell|draus|daraus|zusammen)|\bpdf\s+(draus|daraus|erstell\w*|machen|zusammenfüg\w*)\b|(mach|erstell)\w*\b.{0,40}\bpdf\b)|zusammenfüg\w*|\bmerge\w*"
MUSTER = (
    ("vergleich", r"vergleich\w*|\bteurer\b|\bgünstiger\b|\bbilliger\b|unterschied\w*|preisänderung\w*|preisaenderung\w*|aufgeschlagen|weggefallen\w*|entfallen\w*|alt\w*\s+(und|mit|gegen)\s+(der\s+)?neu\w*|gegenüber (der|dem)"),
    ("praesentation", r"power ?point|präsentation\w*|praesentation\w*|\bpptx?\b|\bfolien?\b|\bslides?\b|jahresgespräch\w*"),
    ("artikel", r"artikel\w*\s+(?:\S+\s+){0,4}(?:er)?öffn\w*|eröffn\w*|artikel\w*\s+(?:\S+\s+){0,3}(?:anleg|erfass)\w*|(?:anleg|erfass)\w*\s+(?:\S+\s+){0,3}artikel|navision|erfassungsjournal|artikeleröffnung\w*|neuanlage"),
    ("wissen", r"(aufnehm|aufnahme|hinzufüg|ableg|speicher|merk)\w*\b.{0,40}\b(dokument|wissen|unterlagen)\w*|\b(dokumente?n?|wissen|unterlagen)\b.{0,40}\b(aufnehm|hinzufüg|ableg|speicher)\w*|"
               r"\b(nimm|leg|tu|pack|füg)\w*\b.{0,30}\b(in|zu)\b.{0,14}\b(dokument|wissen|unterlagen)\w*"),
    ("mpt", r"\bmpt\b|marketing-?tool"),
)
FRAGE = r"\?\s*$|^(was|wer|wie|wann|wo|wem|welche\w*|wieviel|bis wann|ab wann|seit wann|gibt es|hat|haben|ist|sind|steht|stehen|kostet|enthält|gilt|gelten|warum|wieso|zeig|such|find)\w*\b"
FASSEN = (r"fass\w*\b.{0,60}\bzusammen|zusammenfass\w*|worum geht|überblick|was steht (da |hier |dort )?(drin|darin)|kurz(e)? (inhalt|fassung)|"
          r"was steht (alles |so )?(in|im)\s+((der|dem|diese[rm]|meine[rm])\s+)?[\w-]+(\s+(von|vom|der|des)\s+[\w-]+)?\s*\??$")
NICHTS_SAGEND = r"^\W*(hier|da|das|bitte|danke|ok|okay|schau( mal)?|mach( mal| etwas)?( draus| daraus| damit)?|und jetzt|so|bearbeite( das)?|verarbeite( das)?)?\W*$"


# Sätze, die nur mit dem Schritt davor einen Sinn haben
NOCHMAL = (r"^\W*(ok\w*|gut|und|nein|bitte|also|danke|hm+|jetzt|dann)?\W*(kannst du |könntest du |du sollst |du musst )?(das |es |die |bitte )*((mach|machs|versuch|probier|versuche|probiere|lies|erstell|erstelle)\w*\s+)?"
           r"(das |es |die |mir |bitte |alles |jetzt |doch |ganze )*(noch\s?(ein)?mal\w*|nochmals|erneut|von vorne|neu)(\s+(machen|versuchen|probieren|lesen|erstellen|bitte|jetzt|von vorne|neu))*\W*$")
UNZUFRIEDEN = (r"\b(stimmt|passt|geht|klappt|funktioniert)\w*\b.{0,20}\b(nicht|nid|kein\w*)\b|\b(falsch|schlecht|unbrauchbar|durcheinander|chaos|fehlerhaft)\w*\b|\bnicht (richtig|gut|korrekt|brauchbar|schön|das|so)\b|"
               r"^\W*(nein|ne|nö)\b.{0,40}$|\bverstehst (du )?(mich |es |das )?nicht|\bso nicht\b")
ALLES_EINE = r"\b(nur|bloss|einzige\w*|gemeinsam\w*|zusammen\w*|gleiche\w*|selbe\w*)\b.{0,30}\b(excel\w*|tabelle\w*|blatt|liste|datei)|\b(in|auf)\s+(1|ein|eine|einem|einer)\s+(einzige\w*\s+)?(blatt|tabelle|liste)\b|zusammen(füg|führ|setz|häng)\w*|\balles in (ein|1)"
ZAHLWORT = {"zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10}
_BEILAEUFIG = set("""jetzt so nun hier sollte sollten müsste müssten dürfte könnte wäre ist sind war es das die der den dem diese dieser dieses diesen besser gut ok okay schön schöner deutlicher schärfer grösser grösserer klarer
sein gehen klappen funktionieren geht klappt funktioniert mal nochmal nochmals noch einmal neu neue neuen neuer versuch versuche probier probiere mit und auch bitte danke ja ich habe hab hast du sie ihn mir dir dich mich gemacht
gemeint meine meinte wollte will möchte mach machen mache tu tun einfach nur schau schauen schaue an ab doch halt eben denn dann also aber wieder weiter weitere rest restlichen fehlt fehlte noch teil teile hoffentlich vielleicht
bild bilder bildern screenshot screenshots foto fotos datei dateien von zu als wie vorhin vorher davor gerade letzte letzten letztes gleiche gleichen gleiches selbe selben was los nein nicht kein keine hm hmm ah aha richtig wirklich
kannst könntest verstehst verstehen kontext alles alle beide beiden ein eine einen auf aus in im bin für""".split())


def beilaeufig(text):
    """Der Satz nennt keinen Inhalt («jetzt sollte es besser sein»): Er bezieht sich auf das, was gerade gemacht wurde, und ist keine Frage an die Dokumente."""
    worte = re.findall(r"[\wäöüß]+", (text or "").lower())
    return 0 < len(worte) <= 14 and all(w in _BEILAEUFIG or w in ZAHLWORT or w.isdigit() for w in worte)


def anzahl_bilder(text):
    """«aus den 3 Bildern», «die zwei Screenshots» -> 3, 2 (sonst None)."""
    m = re.search(r"\b(\d{1,2}|" + "|".join(ZAHLWORT) + r")\s+(\w+\s+)?(bild\w*|screenshot\w*|foto\w*|datei\w*|ausschnitt\w*)", (text or "").lower())
    return (int(m.group(1)) if m.group(1).isdigit() else ZAHLWORT[m.group(1)]) or None if m else None


def _arten(dateien):
    return [d["art"] for d in dateien]


def wunsch(text, dateien, frisch=True):
    """Schlüssel des Werkzeugs oder None (dann fragen, was gemeint ist). frisch=False: Die Dateien liegen schon länger im Gespräch."""
    t, arten = " ".join((text or "").lower().split()), _arten(dateien)
    bild = "Bild" in arten
    listen = [a for a in arten if a in LISTEN]
    if re.match(NICHTS_SAGEND, t):
        return None
    for key, muster in MUSTER:
        if re.search(muster, t):
            if key == "mpt" and not bild:
                continue
            if key == "vergleich" and dateien and not listen and "Tabelle" not in arten and not bild:
                continue
            return key
    if len(listen) >= 2 and re.search(r"\bneu\w*\b|\bgeändert\w*|änder\w*", t) and (frisch or re.search(r"artikel|preis|liste", t)):
        return "vergleich"
    if "Herstellerliste" in arten and re.search(r"zuständigkeit\w*|übernehm\w*|einles\w*|aktualisier\w*", t):
        return "zustaendigkeit"
    pdf, excel = re.search(PDF_ZIEL, t), re.search(EXCEL_ZIEL, t)
    if bild and not listen and not pdf and re.search(r"importtool|import-tool|\bcsv\b", t):
        return "preisliste"
    if excel and not (pdf and pdf.start() > excel.start() and "aus" in t):
        return "preisliste" if listen and not (bild and re.search(r"screenshot|\b(bild|foto)\b", t)) or not arten and re.search(r"preisliste|preise\b", t) else "tabelle"
    if pdf:
        return "pdf"
    if re.search(FASSEN, t):
        return "zusammenfassen"
    if listen and re.search(r"umwandel\w*|wandle?\b|konvertier\w*|einles\w*|einzulesen|lies\b|bereinig\w*|aufbereit\w*|einspiel\w*", t):
        return "preisliste"
    if re.search(r"umwandel\w*|wandle?\b|konvertier\w*", t) and ("Tabelle" in arten or bild) or \
            bild and re.search(r"(aus|ab|ein)(zu)?les\w*|\blies\b|abtipp\w*|abschreib\w*|erfass\w*|übertrag\w*", t) and not re.search(FRAGE, t):
        return "tabelle"
    if re.search(FRAGE, t):
        return "frage"
    if listen and re.search(r"preisliste|preise\b|\bcsv\b|\bexcel\b", t):
        return "preisliste"
    if re.search(r"\bexcel\b|\bxlsx\b|\btabelle\b", t):
        return "tabelle"
    if re.search(r"\bpdf\b", t) and "aus" not in t.split():
        return "pdf"
    return None


def _zahl(n, eins, viele):
    return f"{n} {eins if n == 1 else viele}"


def satz(dateien):
    """«Das ist eine Preisliste mit 24 Artikeln, Preise in CHF.»"""
    if len(dateien) == 1:
        d = dateien[0]
        if d.get("fehler"):
            return f"«{d['name']}» kann ich nicht lesen: {d['fehler']}"
        if d["art"] == "Bild" and d.get("tabelle"):
            return f"Im Bild ist {'eine MPT-Liste' if d.get('mpt') else 'eine Tabelle'} mit {_zahl(d['tabelle'][0], 'Zeile', 'Zeilen')}."
        p = d.get("preisliste")
        rest = f" mit {_zahl(p['artikel'], 'Artikel', 'Artikeln')}" + (f", Preise in {p['waehrung']}" if p.get("waehrung") else "") if p else \
            f" mit {d['umfang']}" if d.get("umfang") and d["art"] in ("Tabelle", "Herstellerliste", "Präsentation") else ""
        return f"Das ist {ARTIKEL.get(d['art'], 'ein')} {d['art']}{rest}."
    if all(d.get("fehler") for d in dateien):
        return " ".join(f"«{d['name']}»: {d['fehler']}" for d in dateien[:4])
    zaehler = {}
    for d in dateien:
        zaehler[d["art"]] = zaehler.get(d["art"], 0) + 1
    teile = [_zahl(n, a, MEHRZAHL.get(a, a)) for a, n in zaehler.items()]
    text = f"Das sind {', '.join(teile[:-1]) + ' und ' + teile[-1] if len(teile) > 1 else teile[0]}."
    kaputt = [d["name"] for d in dateien if d.get("fehler")]
    return text + (f" Nicht lesen kann ich: {', '.join(kaputt)}." if kaputt else "")


# Welche Arten von Dateien ein Tool nimmt (ohne Eintrag: alle)
PASST_ZU = {"preisliste": LISTEN, "vergleich": LISTEN, "artikel": (*LISTEN, "Datenblatt"), "praesentation": ("Tabelle", "Jahresgespräch", *LISTEN),
            "tabelle": ("Tabelle", "Rechnung", "Auftragsbestätigung", "Lieferschein", "Angebot", "Preisliste", "Dokument", "Protokoll", "Vertrag", "Herstellerliste")}
TABELLE_AUS_BILD = ("tabelle", "preisliste", "vergleich", "artikel", "praesentation", "zustaendigkeit")          # nehmen auch einen Screenshot, wenn eine Tabelle drin ist


def wahl(dateien, frueher=()):
    """Passende Knöpfe zu den Dateien: [(Schlüssel, Name)], das Naheliegendste zuerst. frueher: Arten schon vorhandener Dateien im Gespräch."""
    gut = [d for d in dateien if not d.get("fehler")]
    arten = _arten(gut)
    if not gut:
        return []
    n = lambda *a: sum(1 for x in arten if x in a)          # noqa: E731
    listen, blaetter, bilder = n(*LISTEN), n("Datenblatt"), n("Bild")
    erg = []
    if "Jahresgespräch" in arten:
        erg.append(("praesentation", "Jahresgespräch erstellen"))
    if "Herstellerliste" in arten:
        erg.append(("zustaendigkeit", "Zuständigkeiten übernehmen"))
    if listen >= 2:
        erg += [("vergleich", "Vergleichen"), ("preisliste", "In Excel umwandeln")]
    elif listen:
        erg += [("artikel", "Artikel eröffnen"), ("preisliste", "In Excel umwandeln")] if blaetter else \
            [("preisliste", "In Excel umwandeln"), ("vergleich", "Mit der anderen vergleichen" if any(a in LISTEN for a in frueher) else "Mit einer anderen vergleichen"), ("artikel", "Artikel eröffnen")]
    elif blaetter:
        erg.append(("artikel", "Artikel eröffnen"))
    if n("Mail"):
        erg += [("antwort", "Antwort vorschlagen"), ("anhaenge", "Anhänge lesen")]
    if n("Tabelle"):
        erg += [("praesentation", "Folien daraus machen"), ("tabelle", "Als saubere Excel")]
    if bilder == len(gut):                                       # Screenshots: zuerst, was darin steht
        mpt = any(d.get("mpt") for d in gut)
        tabelle = [("tabelle", "In Excel umwandeln")] if any(d.get("tabelle") or d.get("lesefehler") for d in gut) or not any(d.get("text") for d in gut) else []
        erg += [("mpt", "MPT-Einträge übernehmen"), *tabelle] if mpt else [*tabelle, *([("bildtext", "Text herauslesen")] if len(gut) == 1 and gut[0].get("text") and not tabelle else []), ("mpt", "MPT-Einträge übernehmen")]
    if n(*BELEGE, "Vertrag", "Protokoll", "Dokument", "Präsentation") and len(gut) == 1:
        erg.append(("zusammenfassen", "Zusammenfassen"))
        if n(*BELEGE):
            erg.append(("tabelle", "Positionen als Excel"))
        else:
            erg.append(("wissen", "In «Dokumente fragen» aufnehmen"))
    if n("Herstellerliste"):
        erg.append(("wissen", "In «Dokumente fragen» aufnehmen"))
    if len(gut) >= 2 and not listen:
        erg.append(("pdf", "Zu einem PDF zusammenfügen"))
    elif bilder or n("Tabelle", "Präsentation", "Dokument") and not any(d["name"].lower().endswith(".pdf") for d in gut):
        erg.append(("pdf", "Als PDF"))
    return list(dict.fromkeys(erg))[:4]


# -----------------------------------------------------------------------------
#  Preislisten vergleichen: welche ist die alte?
# -----------------------------------------------------------------------------
def _jahr(text):
    jahre = [int(x) for x in re.findall(r"(?<!\d)(20[2-4]\d)(?!\d)", text)]
    return max(jahre) if jahre else None


def _datum(texte):
    for m in re.finditer(r"(?:gültig|ab|stand|per|vom)\D{0,12}(\d{1,2})\.(\d{1,2})\.(20\d\d)", texte.lower()):
        return int(m.group(3)), int(m.group(2)), int(m.group(1))
    return None


def alt_und_neu(a, b):
    """(alte, neue, Begründung). a und b sind Dateien mit name und text. Ohne Hinweis gilt die Reihenfolge."""
    def alter(d):
        n = d["name"].lower()
        return (-1 if re.search(r"(?<![a-zäöü])(alt\w*|bisher\w*|old|vorher\w*)(?![a-zäöü])", n.replace("_", " ")) else 1 if re.search(r"(?<![a-zäöü])(neu\w*|new|aktuell\w*)(?![a-zäöü])", n.replace("_", " ")) else 0,
                _jahr(n), _datum((d.get("text") or "")[:3000]) or ((_jahr((d.get("text") or "")[:1500]), 1, 1) if _jahr((d.get("text") or "")[:1500]) else None))
    x, y = alter(a), alter(b)
    for i, grund in enumerate(("nach dem Dateinamen", "nach dem Jahr im Dateinamen", "nach dem Datum in der Liste")):
        if x[i] is not None and y[i] is not None and x[i] != y[i]:
            return (a, b, grund) if x[i] < y[i] else (b, a, grund)
    return a, b, ""


# -----------------------------------------------------------------------------
#  Mails und ihre Anhänge finden
# -----------------------------------------------------------------------------
_FUELL = set("""der die das den dem des ein eine einer eines einem einen und oder von vom aus in im mit mir für zu zum zur an am auf bitte mach mache macht erstell erstelle wandle umwandeln
excel xlsx csv pdf mail mails email anhang anhänge anhangs datei liste preisliste preislisten datenblatt datenblätter angebot rechnung neue neuen neuer alte alten letzte letzten kannst du könntest ich
brauche möchte will hätte gern daraus draus als ins ist sind was wie dass antworte antwort antworten beantworte schreib schreibe entwurf entwirf fasse fass zusammen zusammenfassen geht worum steht
eröffne artikel vergleiche vergleich folien präsentation gib zeig zeige öffne lies herr frau firma nr nummer einen seine ihre meine unsere ihm ihr ihnen uns
eröffnen anlegen erfassen navision artikeln anhängen beilage datei dateien powerpoint zusammenfügen alles alle beide wandeln diese dieser dieses dieser""".split())


def _worte(text):
    return [w for w in re.findall(r"[\wäöüß]+", (text or "").lower()) if len(w) >= 3 and w not in _FUELL]


def _punkte(worte, text):
    t = (text or "").lower()
    return sum(1 for w in worte if re.search(rf"(?<!\w){re.escape(w)}", t))


ART_WORT = (("Preisliste", r"preisliste\w*|preise\b"), ("Datenblatt", r"datenbl\w+|technische\w* daten"), ("Angebot", r"\bangebot\w*|\boffert\w*"), ("Rechnung", r"\brechnung\w*"),
            ("Vertrag", r"\bvertr\w+|konditionen"), ("Auftragsbestätigung", r"auftragsbestätigung\w*"), ("Lieferschein", r"lieferschein\w*"), ("Protokoll", r"protokoll\w*"))


def anhaenge_suchen(text, mails, anhaenge_von, passend=()):
    """«Mach aus der Preisliste von Anna ein Excel» -> passende Anhänge: [(Mail, Nummer, Anhang)], der beste zuerst; nur echte Treffer.

    anhaenge_von(mail) -> Liste der Anhänge oder None. passend: Arten, die zum gewünschten Werkzeug passen («Eröffne die Artikel vom Wallbox-Set»)."""
    t = (text or "").lower()
    arten = [a for a, m in ART_WORT if re.search(m, t)]
    if passend and (not arten or not set(arten) & set(passend)):
        arten = list(passend)
    if not arten and not re.search(r"anhang|anhäng|beilage|datei", t):
        return []
    worte, treffer = _worte(text), []
    for m in mails:
        for nr, a in enumerate(anhaenge_von(m) or []):
            if a.get("fehler") or arten and a["art"] not in arten and not ("Preisliste" in arten and a["art"] == "Angebot"):
                continue
            p = 2 * _punkte(worte, m.absender) + 2 * _punkte(worte, a["name"].replace("_", " ").replace("-", " ")) + _punkte(worte, m.betreff)
            if p or not worte:
                treffer.append((p, m.datum, m, nr, a))
    treffer.sort(key=lambda x: (x[0], x[1]), reverse=True)
    beste = treffer[0][0] if treffer else 0
    return [(m, nr, a) for p, _, m, nr, a in treffer if p >= max(1, beste) or not worte][:6]


def mail_suchen(text, mails):
    """«Antworte Lumina, dass die Teillieferung passt» -> ([Mails, beste zuerst], Hinweis «dass die Teillieferung passt»)."""
    m = re.search(r"(?:,\s*|\s)(dass\b.+|und (?:sag|frag|schreib|bitte)\w*\b.+)$|:\s*(.+)$", text or "", re.I | re.S)
    hinweis = (m.group(1) or m.group(2)).strip() if m else ""
    kopf = text[:m.start()] if m else text
    worte = _worte(kopf)
    bewertet = [(2 * _punkte(worte, x.absender) + _punkte(worte, x.betreff), x.datum, i, x) for i, x in enumerate(mails)]
    beste = max((b[0] for b in bewertet), default=0)
    if not worte or not beste:
        return [], hinweis
    return [x for p, _, _, x in sorted(bewertet, key=lambda b: (b[0], b[1], -b[2]), reverse=True) if p == beste][:6], hinweis


# -----------------------------------------------------------------------------
#  Aussehen auf Zuruf («mach es dunkel», «Design Papier», «grössere Schrift»)
# -----------------------------------------------------------------------------
STILE = {"fluessig": r"flüssig\w*|glas|liquid|wasser", "lichtraum": r"lichtraum", "tafel": r"abfahrtstafel|bahnhof", "schaltplan": r"schaltplan", "papier": r"papier\w*|stempel",
         "plakat": r"plakat", "futur": r"futuristisch\w*|futur|zukunft", "bluete": r"ästhetisch\w*|blüte|blume", "effizient": r"effizient\w*|tastatur", "einfach": r"einfach\w*", "produktiv": r"produktiv\w*|zeitspur"}
FARBE = {"petrol": "#0E7490", "blau": "#1D4ED8", "violett": "#6D3FD1", "lila": "#6D3FD1", "magenta": "#B4236E", "pink": "#B4236E", "rot": "#C2183C", "kupfer": "#B4530A", "orange": "#B4530A",
         "grün": "#15803D", "schiefer": "#475569", "grau": "#475569"}


def aussehen(text):
    """Einstellungen fürs Aussehen aus einem Satz oder None: ({"thema": "dunkel"}, «Es ist jetzt dunkel.»)"""
    t = " ".join((text or "").lower().split())
    if len(t) > 90:
        return None
    thema = re.search(r"design|aussehen|\bstil\b|look|\bmodus\b|darstellung|oberfläche", t)
    werte, sagen = {}, []
    auftrag = re.search(r"\b(mach|stell|änder|wechsl|nimm|zeig|setz|schalt|gib)\w*|^(dunkel|hell|design|stil|farbe|schrift)|bitte", t)
    if thema:
        for key, muster in STILE.items():
            if re.search(rf"\b({muster})\b", t) and not (key == "einfach" and not re.search(r"(design|stil|aussehen|look)\W+(\w+\W+)?einfach|einfach\w*\W+(design|stil|look)", t)):
                werte["stil"] = key
                break
    if (thema or auftrag) and re.search(r"\bdunk\w+|dark", t):
        werte["thema"] = "dunkel"
        sagen.append("dunkel")
    elif (thema or auftrag) and re.search(r"\bhell\w*\b", t) and re.search(r"design|modus|aussehen|mach|stell|^hell", t):
        werte["thema"] = "hell"
        sagen.append("hell")
    if re.search(r"schrift\w*", t) and re.search(r"gr(ö|oe)ss|\bgross", t):
        werte["schrift"] = "sehr-gross" if re.search(r"\bsehr|riesig|noch gr", t) else "gross"
    elif re.search(r"schrift\w*", t) and re.search(r"klein|normal", t):
        werte["schrift"] = "normal"
    if re.search(r"\bfarbe\w*\b", t) and (f := next((x for x in FARBE if re.search(rf"\b{x}\w*\b", t)), None)):
        werte["akzent"] = FARBE[f]
    return werte or None
