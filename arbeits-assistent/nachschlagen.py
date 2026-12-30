"""
nachschlagen.py – Fragen, deren Antwort als Zeile in einer Tabelle steht, sofort und ohne KI beantworten

  «Bachmann gehört zu welchem PM?»   «Was kostet LU-6060-40?»   «Welche Hersteller betreut Anna?»   «Wie viele Artikel hat Lumina?»

Die Tabellen kommen aus eigenen Dokumenten (Preislisten, Herstellerlisten als PDF, Excel, CSV, Word) und aus der Zuständigkeitsliste.
Gesucht wird, was in einer Zelle steht (Hersteller, Artikelnummer, Kategorie …) und nach welcher Spalte gefragt ist. Bleibt in der
Frage etwas übrig, das keine Spalte erklärt («Welche Zahlungsfrist hat Bachmann?»), gibt es hier keine Antwort: Dann ist die KI dran.
"""

import re
from functools import lru_cache

import kern
import zustaendigkeit

# Art der Spalte -> woran man in der Frage erkennt, dass sie gemeint ist
WUNSCH = (
    ("anzahl", r"wie ?viele? (artikel|produkte|positionen)|anzahl (der )?(artikel|produkte)|artikelanzahl"),
    ("hersteller_id", r"hersteller-?\s?id\b"),
    ("code", r"hersteller-?code\w*|\bcodes?\b"),
    ("pm", r"\bpms?\b|product[- ]?manager\w*|produktmanager\w*|zuständig\w*|verantwort\w*|betreu\w*|gehör\w*|wer (hat|macht|kümmert)|kümmert|wem\b|wessen"),
    ("uvp", r"\buvps?\b|verkaufspreis\w*|\bvk\b|bruttopreis\w*|\bbrutto\b|ladenpreis\w*|publikumspreis\w*|endkundenpreis\w*"),
    ("ek", r"\bkoste\w*|\bpreise?s?\b|\bek\b|einkaufspreis\w*|einkauf\b|nettopreis\w*|\bnetto\b|\bteuer\w*"),
    ("ean", r"\beans?\b|ean-code|\bgtin\b|barcode\w*|strichcode\w*"),
    ("enr", r"\be-?nr\b|e-nummer\w*|eldas\w*"),
    ("artikelnummer", r"artikel-?nummern?|artikel-?nr\b|art\.?\s?-?nr\b|bestell-?nummern?|bestell-?nr\b"),
    ("kategorie", r"kategorien?\b|warengruppen?\b|produktgruppen?\b|sortiment\w*|\bbereiche?\b"),
    ("hersteller", r"\bhersteller\w*|\bmarken?\b|\blieferant\w*|\bfabrikate?\b"),
    ("shop", r"\bshop\w*"),
    ("lager", r"\blager\w*|\bbestand\b|vorrätig|\bverfügbar\w*"),
    ("ve", r"verpackungseinheit\w*|\bvp?e\b|mindest(bestell)?menge\w*|\bmoq\b"),
    ("rabatt", r"\brabatt\w*"),
    ("einheit", r"\beinheit\b"),
    ("bezeichnung", r"bezeichnung\w*|beschreibung\w*|was (ist|für ein)"),
)
ARTEN = {"pm_kurz": "pm", "kategorie": "kategorie", "hersteller": "hersteller", "shop": "shop", "artikel": "anzahl", "code": "code", "hersteller_id": "hersteller_id",
         "Artikelnummer": "artikelnummer", "Herstellernummer": "artikelnummer", "E-Nr": "enr", "EAN": "ean", "Bezeichnung": "bezeichnung", "Hersteller": "hersteller",
         "Warengruppe": "kategorie", "Einkaufspreis": "ek", "Bruttopreis": "uvp", "UVP": "uvp", "Lagerbestand": "lager", "Verpackungsmenge": "ve",
         "Mindestmenge": "ve", "Rabatt": "rabatt", "Einheit": "einheit"}
SUCHBAR = ("artikelnummer", "ean", "enr", "hersteller", "shop", "bezeichnung", "kategorie", "pm", "code", "hersteller_id", "sonst")      # in dieser Reihenfolge bevorzugt
WORTLOS = set("""
der die das den dem des ein eine einer eines einem einen und oder aber auch als am an auf aus bei beim bin bis da dann du er es für gegen hab habe haben hat ich ihr
ihre im in ins ist sind ja kann kannst könntest mal mir mich mit nach nicht noch nur ob schon sie so soll über um uns unser unsere von vom vor war was wie wir wird wo zu zum
zur gibt welche welcher welches welchen welchem wann warum wer wem wen wieviel viel viele laut steht stehen stand dein deine mein meine bitte sag sage zeig zeige find finde
suche such nenne nenn alle alles liste info infos information informationen weisst weiss denn eigentlich genau jetzt aktuell aktuelle heute hoch dieser diese dieses diesem
artikel artikeln produkt produkte zeile zeilen tabelle dokument datei chf eur franken stück stk heisst name namen
""".split())


# So fragt man nach einem Merkmal im Datenblatt -> so heisst die Zeile dort
SINN = ((r"\bwie schwer\b|\bwiegt\b|\bwiegen\b", r"gewicht"), (r"\bwie (gross|breit|lang|dick)\b|\bmasse\b|\bgrösse\b", r"abmess|masse|grösse|dimension"),
        (r"\bwie hell\b|\blumen\b", r"lichtstrom"), (r"\bwatt\b|\bverbrauch\w*|\bverbraucht\b", r"leistung|verbrauch"), (r"\blichtfarbe\b|\bkelvin\b", r"farbtemperatur|lichtfarbe"),
        (r"\bwasserdicht\b|\bfür (aussen|draussen)\b|\bip\b", r"schutzart"), (r"\bwie lange hält\b", r"lebensdauer"), (r"\bdimmen\b", r"dimmbar"), (r"\bstromklasse\b|\benergieklasse\b|\benergielabel\b", r"energie"))


def _norm(text):
    """Zum Vergleichen: klein, Satzzeichen weg. «LU-6060/40» -> «lu 6060 40»"""
    return " ".join(re.sub(r"[^\w&+]+", " ", str(text or "").lower().replace("ß", "ss")).split())


def kennt(name, genau=False):
    """Bekannte Spaltennamen – hilft dem PDF-Leser, die Kopfzeile zu finden."""
    k = zustaendigkeit._schluessel(name)
    return zustaendigkeit.SPALTEN.get(k) or ("bereich" if k in zustaendigkeit.WEITERE else None) or kern.ziel_fuer(name, genau)


@lru_cache(maxsize=4096)
def _art(name):
    k = zustaendigkeit._schluessel(name)
    if k in zustaendigkeit.WEITERE:                               # «Business Category» neben «Kategorie»
        return "sonst"
    return ARTEN.get(zustaendigkeit.SPALTEN.get(k) or kern.ziel_fuer(name) or "", "sonst")


# -----------------------------------------------------------------------------
#  Tabellen aus Dateien
# -----------------------------------------------------------------------------
def aus_pdf(inhalt, ocr=None, fortschritt=None):
    """(Text pro Seite, Tabellen, gelesene Bildseiten). Tabelle: {"titel", "spalten", "zeilen", "seiten"}"""
    import pdf_tabelle
    info = pdf_tabelle.lesen(inhalt, kennt, fortschritt, ocr)
    tabellen = []
    for t in info["tabellen"]:
        zeilen = [z for z in t["zeilen"] if z["art"] == "artikel"]
        if t["mit_kopf"] and len(zeilen) >= 2:
            tabellen.append(_tabelle("", t["namen"], [z["zellen"] for z in zeilen], [z["seite"] for z in zeilen]))
    return info["text"], [t for t in tabellen if t], info["ocr_seiten"], info["ocr_fehler"]


def aus_blaettern(name, inhalt):
    """Excel oder CSV -> (Tabellen, Texte): jedes Blatt, jede Tabelle darauf; Texte sind Blätter mit Notizen [(Blatt, Text)]."""
    import excel_lesen
    teile, _ = excel_lesen.lesen(name, inhalt)
    tabellen, texte = [], []
    for t in teile:
        if isinstance(t, excel_lesen.Tabelle):
            zeilen = [[excel_lesen.zelle_text(z, s) for z, s in zip(reihe, t.spalten)] for reihe in t.daten()]
            fertig = _tabelle(" ".join(dict.fromkeys(x for x in (t.blatt, t.titel) if x)), [s.name for s in t.spalten], zeilen, None)
            if fertig:
                tabellen.append(fertig)
            texte += [(t.blatt, str(x)) for x in t.notizen if str(x).strip()]
        else:
            texte.append((t.blatt, "\n".join([t.titel, *map(str, t.punkte)]).strip()))
    return tabellen, texte


def _tabelle(titel, spalten, zeilen, seiten):
    """Leere Spalten weg, Namen ergänzen. None, wenn keine brauchbare Tabelle übrig bleibt."""
    zeilen = [["" if v is None else str(v).strip() for v in z] for z in zeilen]
    voll = [j for j in range(len(spalten)) if any(j < len(z) and z[j] for z in zeilen)]
    if len(voll) < 2 or not zeilen:
        return None
    namen, gezaehlt = [], {}
    for j in voll:
        n = " ".join(str(spalten[j] or "").split()) or f"Spalte {j + 1}"
        gezaehlt[n] = gezaehlt.get(n, 0) + 1
        namen.append(n if gezaehlt[n] == 1 else f"{n} ({gezaehlt[n]})")
    return {"titel": titel, "spalten": namen, "zeilen": [[z[j] if j < len(z) else "" for j in voll] for z in zeilen], "seiten": seiten or [1] * len(zeilen)}


def merkmale(texte):
    """Datenblatt mit Zeilen wie «Schutzart: IP20» -> Tabelle mit einer Zeile, dazu der Titel als Bezeichnung. None, wenn es keines ist."""
    paare, titel = {}, []
    for text in texte[:3]:
        for z in text.splitlines():
            m = re.fullmatch(r"\s*([A-ZÄÖÜa-zäöü][\w\-./ ()ÄÖÜäöüß]{1,34}?)\s*[:=]\s+(\S.{0,110}?)\s*", z)
            if m and len(m.group(1).split()) <= 4 and not re.match(r"https?$", m.group(1)):
                paare.setdefault(" ".join(m.group(1).split()), m.group(2))
            elif len(titel) < 2 and 4 <= len(z.strip()) <= 90 and not paare:
                titel.append(z.strip())
    if len(paare) < 5 or not any(_art(k) in ("artikelnummer", "ean", "enr", "hersteller") for k in paare):
        return None
    titel = [x for t in titel if len(x := " ".join(re.sub(r"\([^)]*\)|\b(technisches )?datenblatt\b|\bdata ?sheet\b|\bproduktblatt\b", " ", t, flags=re.I).split())) >= 4]
    if titel and not any(_art(k) == "bezeichnung" for k in paare):
        paare = {"Bezeichnung": next((t for t in titel if re.search(r"\d", t)), titel[-1]), **paare}
    return _tabelle("Merkmale", list(paare), [list(paare.values())], [1])


def zeile_text(spalten, zeile):
    """«Hersteller: Lumina; PM: ABE; Kategorie: Deckenleuchten»"""
    return "; ".join(f"{s}: {v}" for s, v in zip(spalten, zeile) if v)


def zustaendigkeits_tabelle():
    """Die gespeicherte Zuständigkeitsliste als Tabelle (oder None)."""
    z = zustaendigkeit.alle()
    if not z:
        return None
    felder = [("hersteller", "Hersteller"), ("shop", "Shop Bezeichnung"), ("pm_kurz", "PM"), ("kategorie", "Kategorie"), ("artikel", "Artikel"), ("code", "Code"), ("hersteller_id", "HerstellerID")]
    t = _tabelle("Zuständigkeitsliste", [n for _, n in felder], [[r.get(f) for f, _ in felder] for r in z], None)
    return t and {**t, "quelle": "Zuständigkeitsliste", "seiten_anzahl": 1, "pfad": None}


# -----------------------------------------------------------------------------
#  Verzeichnis: Welche Zellen kommen in der Frage vor?
# -----------------------------------------------------------------------------
class Verzeichnis:
    """Schneller Zugriff auf alle Zellen einer Tabelle."""

    def __init__(self, tabelle, pm_namen=None):
        self.t = tabelle
        self.arten = [_art(s) for s in tabelle["spalten"]]
        self.ganz, self.anfang, self.worte = {}, {}, {}           # Zellwert | erstes Wort | einzelne Wörter -> {(Spalte, Zeile)}
        for i, z in enumerate(tabelle["zeilen"]):
            for j, wert in enumerate(z):
                art = self.arten[j]
                if art not in SUCHBAR or not wert or (art == "sonst" and not re.search(r"[A-Za-zÄÖÜäöü]{2}", wert)):
                    continue
                n = _norm(wert)
                if not n or len(n) > 120:
                    continue
                for schluessel in {n, zustaendigkeit._norm(wert) if art in ("hersteller", "shop") else n}:
                    if len(schluessel) >= 2:
                        self.ganz.setdefault(schluessel, set()).add((j, i))
                teile = n.split()
                if len(teile) > 1 and art in ("hersteller", "shop", "kategorie", "sonst") and len(teile[0]) >= 3:
                    self.anfang.setdefault(teile[0], set()).add((j, i))
                if art in ("bezeichnung", "kategorie"):
                    for w in set(teile):
                        if len(w) >= 2:
                            self.worte.setdefault(w, set()).add((j, i))
        for name, kuerzel in (pm_namen or {}).items():              # «Anna» meint das Kürzel in der Liste
            stellen = {(j, i) for k in kuerzel for (j, i) in self.ganz.get(_norm(k), ()) if self.arten[j] == "pm"}
            for schluessel in {_norm(name), _norm(name).split()[0] if name.split() else ""}:
                if stellen and len(schluessel) >= 2:
                    self.ganz.setdefault(schluessel, set()).update(stellen)

    def spalte(self, *arten):
        return next((j for a in arten for j, x in enumerate(self.arten) if x == a), None)


def _pm_namen():
    """{PM-Name: [Kürzel in der Liste]}"""
    import pendenzen
    erg = {}
    for k in {z["pm_kurz"] for z in zustaendigkeit.alle()}:
        name = zustaendigkeit.pm_zu_kuerzel(k)
        if name:
            erg.setdefault(name, []).append(k)
    for p in pendenzen.pms():
        erg.setdefault(p["name"], []).extend(k for k in p.get("kurz", []) if k not in erg.get(p["name"], []))
    return erg


def _pm_text(kuerzel, fett=True):
    name = zustaendigkeit.pm_zu_kuerzel(kuerzel)
    b = "**" if fett else ""
    return f"{b}{name}{b} ({kuerzel})" if name and _norm(name) != _norm(kuerzel) else f"{b}{kuerzel}{b}"


# -----------------------------------------------------------------------------
#  Frage verstehen
# -----------------------------------------------------------------------------
def _wuensche(frage, spalten):
    """(Arten der gefragten Spalten, erklärte Stellen in der Frage, wörtlich genannte Spalten)"""
    f, arten, erklaert = frage.lower(), [], []
    for art, muster in WUNSCH:
        for m in re.finditer(muster, f):
            if art not in arten:
                arten.append(art)
            erklaert.append(m.span())
    woertlich = []
    for j, s in enumerate(spalten):
        n = _norm(s)
        m = len(n) >= 3 and n not in ("artikel", "name", "text", "total") and re.search(rf"(?<!\w){re.escape(n)}(e|en|s|n)?(?!\w)", _norm(frage))
        if m:
            woertlich.append(j)
    return arten, erklaert, woertlich


def _uebrig(frage, erklaert, gefunden, spalten):
    """Hauptwörter der Frage, die weder Stelle noch Spalte erklären – dann ist es keine reine Nachschlage-Frage."""
    rest = "".join(" " if any(a <= i < b for a, b in erklaert) else c for i, c in enumerate(frage))
    bekannt = set(gefunden) | {w for s in spalten for w in _norm(s).split()}
    woerter = re.findall(r"[\wÄÖÜäöüß&+][\w\-/.&+ÄÖÜäöüß]*", rest)
    offen = []
    for i, w in enumerate(woerter):
        teile = _norm(w).split()
        if all(t in bekannt or t in WORTLOS or len(t) < 3 for t in teile):
            continue
        if w[0].isupper() and i > 0 or re.search(r"\d", w) or len(teile[0]) >= 7:
            offen.append(w)
    return offen


def _stellen(v, frage):
    """Längste Übereinstimmung zuerst: [(Punkte, Wortfolge, {(Spalte, Zeile)}, genau)]"""
    w, erg = _norm(frage).split(), []
    for laenge in range(min(8, len(w)), 0, -1):
        for a in range(len(w) - laenge + 1):
            folge = w[a:a + laenge]
            if all(x in WORTLOS for x in folge):
                continue
            s = " ".join(folge)
            if s in v.ganz and (len(s) >= 3 or re.search(r"(?<!\w)" + re.escape(s.upper()) + r"(?!\w)", frage)):      # zwei Buchstaben («AB») nur gross geschrieben
                erg.append((100 + 10 * laenge + len(s) / 100, folge, v.ganz[s], True))
            elif laenge == 1 and len(s) >= 4 and s in v.anfang:
                erg.append((50 + len(s) / 100, folge, v.anfang[s], False))
            elif laenge == 1 and len(s) >= 5 and s in v.worte and any(v.arten[j] == "kategorie" for j, _ in v.worte[s]):
                erg.append((30 + len(s) / 100, folge, {(j, i) for j, i in v.worte[s] if v.arten[j] == "kategorie"}, False))
    return sorted(erg, key=lambda x: -x[0])


def _zahl(text):
    t = re.sub(r"['’\s]", "", str(text or ""))
    try:
        return float(t.replace(",", ".")) if re.fullmatch(r"-?\d+(?:[.,]\d+)?", t) else None
    except ValueError:
        return None


def _tausend(x):
    return f"{x:,.0f}".replace(",", "’")


MEHRZAHL = {"hersteller": "Hersteller", "kategorie": "Kategorien", "pm": "PMs", "shop": "Shop-Bezeichnungen", "code": "Codes", "artikelnummer": "Artikelnummern", "ean": "EANs"}


def _wert(text, art, titel):
    """Preise einheitlich mit Währung und zwei Stellen: «120» -> «CHF 120.00», «49,90 €» bleibt."""
    x = _zahl(text) if art in ("ek", "uvp") else None
    if x is None:
        return text or "–"
    waehrung = re.search(r"\b(CHF|EUR|USD)\b", titel)
    ganz, _, rest = f"{x:.4f}".rstrip("0").partition(".")
    return f"{waehrung.group(1) + ' ' if waehrung else ''}{_tausend(float(ganz))}.{rest.ljust(2, '0')}"


def _spaltenname(titel, art):
    return re.sub(r"\s*\b(in )?(CHF|EUR|USD)\b\.?", "", titel).strip() or titel if art in ("ek", "uvp") else titel


def _aufzaehlen(werte, hoechstens=12):
    mehr = f" und {len(werte) - hoechstens} weitere" if len(werte) > hoechstens else ""
    return ", ".join(werte[:hoechstens]) + mehr


def _beste_schreibweise(v, stellen, folge):
    """So steht der gesuchte Name in der Liste (häufigste Schreibweise)."""
    zaehler = {}
    for j, i in stellen:
        if v.arten[j] != "pm":
            zaehler[v.t["zeilen"][i][j]] = zaehler.get(v.t["zeilen"][i][j], 0) + 1
    return max(zaehler, key=zaehler.get) if zaehler else " ".join(folge)


def _in_tabelle(v, frage):
    """Antwort aus einer Tabelle: {"punkte", "text", "zeilen": [Nummern], "spalten"} oder None."""
    t = v.t
    arten, erklaert, woertlich = _wuensche(frage, t["spalten"])
    treffer = _stellen(v, frage)
    if not treffer:
        return None
    punkte, folge, stellen, genau = treffer[0]
    # Bei mehreren möglichen Spalten die mit der grössten Aussage (Hersteller vor Shop vor Kategorie)
    spalte = min({j for j, _ in stellen}, key=lambda j: (SUCHBAR.index(v.arten[j]), j))
    if v.arten[spalte] == "shop" and v.spalte("hersteller") is not None and any(v.arten[j] == "hersteller" for j, _ in stellen):
        spalte = v.spalte("hersteller")
    zeilen = sorted({i for j, i in stellen if j == spalte or v.arten[j] == v.arten[spalte] or {v.arten[j], v.arten[spalte]} == {"hersteller", "shop"}})
    gefunden, ja_nein = list(folge), ""
    for p2, folge2, stellen2, g2 in treffer[1:]:                    # zweite Angabe schränkt ein («Lumina bei Anna»)
        if set(folge2) & set(gefunden) or not g2:
            continue
        gemeinsam = [i for i in zeilen if any(i == i2 for _, i2 in stellen2)]
        frageform = re.match(r"(ist|sind|gehör\w*|hat|betreut)\b", frage.lower())
        if gemeinsam:
            zeilen, gefunden = gemeinsam, gefunden + folge2
            ja_nein = "Ja. " if frageform else ""
        elif frageform and any(v.arten[j] == "pm" for j, _ in stellen2):          # «Gehört Bachmann zu Anna?» – nein, zu jemand anderem
            gefunden, ja_nein = gefunden + folge2, "Nein. "
    eigene = v.arten[spalte]
    ziele = [j for a in arten if a != eigene for j, x in enumerate(v.arten) if x == a]
    ziele += [j for j in woertlich if j not in ziele and v.arten[j] != eigene]
    if "anzahl" in arten:                                           # «Wie viele Artikel …» meint die Zahl, nicht die Bezeichnung
        ziele = [j for j in ziele if v.arten[j] == "anzahl"] or ["zaehlen"]
    offen = _uebrig(frage, erklaert, gefunden, t["spalten"])
    if offen:
        return None
    wieviele = re.search(r"wie ?viele?\s+(\w+)", frage.lower())
    if ja_nein and eigene != "pm" and v.spalte("pm") is not None:
        ziele, arten = [v.spalte("pm")], ["pm"]
    wort = next((w for w in re.findall(r"[\wÄÖÜäöüß\-/.&+]+", frage) if _norm(w).split()[:1] == folge[:1]), folge[0])
    name = _pm_text(t["zeilen"][zeilen[0]][spalte]) if eigene == "pm" else f"**{_beste_schreibweise(v, stellen, folge) if genau else wort.strip('.,;:')}**"
    if arten == ["bezeichnung"] and re.search(r"\bwas (ist|für)\b", frage.lower()):
        ziele, arten = [], []                                       # «Was ist LU-6060?» – alles zeigen, was in der Zeile steht
    if arten and not ziele:
        return None                                                 # gefragt ist etwas, das in dieser Tabelle nicht steht
    basis = {"punkte": punkte + (20 if ziele else 0), "zeilen": zeilen, "spalte": spalte}
    if not ziele:
        if not genau and len(zeilen) > 40:
            return None
        return {**basis, "text": _zeile_erzaehlen(v, name, zeilen, spalte), "ziele": []}
    if ziele[0] == "zaehlen":
        return {**basis, "text": f"{name} hat hier **{_tausend(len(zeilen))} Artikel**.", "ziele": []}
    j = ziele[0]
    art, titel = v.arten[j], t["spalten"][j]
    mengen = v.spalte("anzahl")

    def menge(nummern):
        return sum(_zahl(t["zeilen"][i][mengen]) or 0 for i in nummern) if mengen is not None else 0
    if art == "anzahl":
        summe = menge(zeilen)
        return {**basis, "ziele": [j], "text": f"{name} hat **{_tausend(summe)} Artikel**" + (f", verteilt auf {len(zeilen)} Zeilen der Liste." if len(zeilen) > 1 else ".")}
    gruppen = {}
    for i in zeilen:
        wert = t["zeilen"][i][j]
        if wert:
            gruppen.setdefault(wert, []).append(i)
    if not gruppen:
        return {**basis, "ziele": [j], "text": f"Bei {name} ist «{titel}» leer."}
    folge_ = sorted(gruppen, key=lambda w: (-menge(gruppen[w]), -len(gruppen[w]), str(w)))
    if wieviele and len(folge_) >= 1 and _art(wieviele.group(1)) == art:
        return {**basis, "ziele": [j], "text": f"{name} hat **{len(folge_)} {MEHRZAHL.get(art, titel) if len(folge_) != 1 else titel}**: {_aufzaehlen(folge_)}."}
    kat = v.spalte("kategorie")

    def dazu(nummern):
        """«120 Artikel, Deckenleuchten»"""
        teile = [f"{_tausend(menge(nummern))} Artikel"] if menge(nummern) else []
        if kat is not None and kat != j and kat != spalte:
            k = list(dict.fromkeys(t["zeilen"][i][kat] for i in nummern if t["zeilen"][i][kat]))
            teile += [_aufzaehlen(k, 3)] if k else []
        return ", ".join(teile)
    if art == "pm":
        if len(folge_) == 1:
            text = f"{ja_nein}{name} gehört zu {_pm_text(folge_[0])}." + (f" {dazu(zeilen)}." if dazu(zeilen) else "")
        else:
            text = f"Für {name} sind {len(folge_)} PMs zuständig:\n\n" + "\n".join(f"- {_pm_text(w)}" + (f": {dazu(gruppen[w])}" if dazu(gruppen[w]) else "") for w in folge_[:8])
    elif len(zeilen) == 1 or len(folge_) == 1:
        einzel = t["zeilen"][zeilen[0]]
        bez = v.spalte("bezeichnung")
        was = f"{name} ({einzel[bez]})" if len(zeilen) == 1 and bez is not None and einzel[bez] and bez != spalte else name
        text = f"{name}: **{folge_[0]}**." if eigene == "pm" else f"{_spaltenname(titel, art)} von {was}: **{_wert(folge_[0], art, titel)}**."
    elif art in ("ek", "uvp", "ean", "artikelnummer", "enr"):
        text = f"{name} steht {len(zeilen)}-mal in der Liste:\n\n" + "\n".join(f"- {_kurz(v, i, spalte, j)}: **{_wert(t['zeilen'][i][j], art, titel)}**" for i in zeilen[:8]) \
            + (f"\n- … und {len(zeilen) - 8} weitere" if len(zeilen) > 8 else "")
    else:
        text = f"{name} {'betreut' if eigene == 'pm' else 'hat'} **{len(folge_)} {MEHRZAHL.get(art, titel)}**: {_aufzaehlen(folge_)}."
    return {**basis, "ziele": ziele, "text": text}


def _kurz(v, i, spalte, ziel):
    z = v.t["zeilen"][i]
    teile = [z[j] for a in ("artikelnummer", "bezeichnung") for j, x in enumerate(v.arten) if x == a and j not in (spalte, ziel) and z[j]]
    return ", ".join(teile[:2]) or zeile_text(v.t["spalten"][:3], z[:3])


def _zeile_erzaehlen(v, name, zeilen, spalte):
    t = v.t
    if len(zeilen) == 1:
        z = t["zeilen"][zeilen[0]]
        return f"{name}: " + ", ".join(f"{s} {_pm_text(x) if v.arten[j] == 'pm' else '**' + x + '**'}" for j, (s, x) in enumerate(zip(t["spalten"], z)) if x and j != spalte) + "."
    return f"{name} steht in **{len(zeilen)} Zeilen** der Liste."


def _nach_worten(v, frage):
    """«Was kostet das LED-Panel 60x60?» – alle Artikel, deren Bezeichnung alle Wörter enthält."""
    arten, erklaert, woertlich = _wuensche(frage, v.t["spalten"])
    ziel = next((j for a in arten for j, x in enumerate(v.arten) if x == a and a != "bezeichnung"), next((j for j in woertlich if v.arten[j] != "bezeichnung"), None))
    bez = v.spalte("bezeichnung")
    if ziel is None or bez is None:
        return None
    rest = "".join(" " if any(a <= i < b for a, b in erklaert) else c for i, c in enumerate(frage))
    name_der_spalte = set(_norm(v.t["spalten"][ziel]).split())
    worte = [w for w in _norm(rest).split() if w not in WORTLOS and len(w) >= 2 and w not in name_der_spalte]
    if not worte:
        return None
    mengen = [{i for w2, st in v.worte.items() if (w2 == w or len(w) >= 4 and w2.startswith(w)) for j, i in st if j == bez} for w in worte]
    zeilen = sorted(set.intersection(*mengen)) if mengen else []
    if not zeilen or len(zeilen) > 60:
        return None
    t = v.t
    if len(zeilen) == 1:
        i = zeilen[0]
        return {"punkte": 60, "zeilen": zeilen, "spalte": bez, "ziele": [ziel], "text": f"{_spaltenname(t['spalten'][ziel], v.arten[ziel])} von **{t['zeilen'][i][bez]}**: **{_wert(t['zeilen'][i][ziel], v.arten[ziel], t['spalten'][ziel])}**."}
    text = f"Das passt auf **{len(zeilen)} Artikel**:\n\n" + "\n".join(f"- {_kurz(v, i, -1, ziel)}: **{_wert(t['zeilen'][i][ziel], v.arten[ziel], t['spalten'][ziel])}**" for i in zeilen[:8]) + (f"\n- … und {len(zeilen) - 8} weitere" if len(zeilen) > 8 else "")
    return {"punkte": 40, "zeilen": zeilen, "spalte": bez, "ziele": [ziel], "text": text}


def _nummern_wie_in_der_liste(v, frage):
    """«LU6060» oder «lu 6060» -> «LU-6060», so wie die Nummer in dieser Tabelle steht."""
    spalten = [j for j, a in enumerate(v.arten) if a in ("artikelnummer", "ean", "enr")]
    if not spalten:
        return frage
    if not hasattr(v, "eng"):
        v.eng = {re.sub(r"[\W_]+", "", z[j].lower()): z[j] for z in v.t["zeilen"] for j in spalten if z[j]}
    for w in re.findall(r"[A-Za-z]{1,5} \d[\w\-/.]*\w|[\w][\w\-/.]*\w", frage):
        richtig = v.eng.get(re.sub(r"[\W_]+", "", w.lower())) if len(w) >= 4 and re.search(r"\d", w) else None
        if richtig and richtig != w:
            frage = frage.replace(w, richtig)
    return frage


def _nach_merkmal(v, frage, einzeln):
    """Datenblatt (eine Zeile, viele Merkmale): «Wie schwer ist das Panel?», «Welche Schutzart?» – der Name muss nur dabeistehen, wenn es mehrere Dokumente sind."""
    if len(v.t["zeilen"]) != 1 or len(v.t["spalten"]) < 4:
        return None
    f, werte, bez = frage.lower(), v.t["zeilen"][0], v.spalte("bezeichnung")
    ziel = next((j for j, s in enumerate(v.t["spalten"]) if j != bez and werte[j] and len(_norm(s)) >= 3 and re.search(rf"(?<!\w){re.escape(_norm(s))}(?!\w)", _norm(frage))), None)
    if ziel is None:
        ziel = next((j for muster, spalte in SINN if re.search(muster, f) for j, s in enumerate(v.t["spalten"]) if re.search(spalte, s.lower()) and werte[j]), None)
    erklaert = [m.span() for muster, _ in SINN for m in re.finditer(muster, f)]
    if ziel is None:
        return None
    text = _norm(" ".join(werte[j] for j in (bez, v.spalte("artikelnummer"), v.spalte("hersteller")) if j is not None))
    offen = [w for w in _uebrig(frage, erklaert, text.split(), v.t["spalten"]) if not any(t[:5] in text for t in _norm(w).split() if len(t) >= 4)]
    if offen or not einzeln and not any(w in text.split() for w in _norm(frage).split() if len(w) >= 3 and w not in WORTLOS):
        return None
    name = f" von **{werte[bez]}**" if bez is not None and werte[bez] else ""
    return {"punkte": 70, "zeilen": [0], "spalte": bez if bez is not None else ziel, "ziele": [ziel], "text": f"{v.t['spalten'][ziel]}{name}: **{werte[ziel]}**."}


def _eine_antwort(v, frage, einzeln=False):
    """Aus einer Tabelle; bei zwei Namen («Hager und Feller») beide nacheinander."""
    frage = _nummern_wie_in_der_liste(v, frage)
    e = _in_tabelle(v, frage) or _nach_merkmal(v, frage, einzeln)
    if e:
        return e
    namen = []
    for _, folge, stellen, genau in _stellen(v, frage):
        if genau and not any(set(folge) & set(n) for n, _ in namen) and any(v.arten[j] in ("hersteller", "shop", "artikelnummer") for j, _ in stellen):
            namen.append((folge, stellen))
    if 2 <= len(namen) <= 6 and re.search(r"\bund\b|,|\boder\b", frage.lower()):
        teile = []
        for folge, _ in namen:
            q = _norm(frage)
            for andere, _ in namen:
                if andere != folge:
                    q = re.sub(rf"(?<!\w){re.escape(' '.join(andere))}(?!\w)", " ", q)
            teile.append(_in_tabelle(v, q))
        if all(teile):
            return {**teile[0], "zeilen": [i for x in teile for i in x["zeilen"]], "text": "\n".join(f"- {x['text']}" for x in teile)}
    return _nach_worten(v, frage)


def antwort(frage, verzeichnisse, einzeln=False):
    """Beste Antwort aus allen Tabellen oder None. einzeln: Es geht um genau diese eine Datei.

    Rückgabe: {"text", "tabelle": {spalten, zeilen, gesamt}, "treffer": [Spaltennummern], "quellen": [{"quelle", "seite", "pfad"}]}"""
    frage = (frage or "").strip()
    if not frage or len(frage) > 200 or re.search(r"\b(warum|wieso|weshalb|unterschied|vergleich|erklär|zusammenfass|fasse)\w*", frage.lower()):
        return None
    if einzeln:                                                      # zählen, vergleichen, was fehlt: dafür die ganze Tabelle durchgehen
        import auswerten
        if erg := auswerten.antwort(frage, verzeichnisse):
            return erg
    funde = [(e, v) for v in verzeichnisse if (e := _eine_antwort(v, frage, einzeln))]
    if not funde:
        return auswerten.auflisten(frage, verzeichnisse) if einzeln else None
    beste = max(e["punkte"] for e, _ in funde)
    gute = [(e, v) for e, v in funde if e["punkte"] >= beste - 0.5]
    e, v = gute[0]
    text, mehrere = e["text"], False
    # Derselbe Artikel in mehreren Preislisten: alle Preise nennen, mit der Liste dazu
    if len(gute) > 1 and e["ziele"] and isinstance(e["ziele"][0], int) and v.arten[e["ziele"][0]] in ("ek", "uvp", "lager") and len({x["text"] for x, _ in gute}) > 1:
        mehrere = True
        if any("\n" in x["text"] for x, _ in gute):
            text = "\n\n".join(f"**{w.t.get('quelle') or 'Tabelle'}**\n\n{x['text']}" for x, w in gute[:3])
        else:
            text = "\n".join(f"- {w.t.get('quelle') or 'Tabelle'}: {x['text']}" for x, w in gute[:5])
    quellen, zeilen = [], []
    for x, w in gute[:5] if mehrere else gute[:1]:
        seiten = sorted({w.t["seiten"][i] for i in x["zeilen"]})
        quellen.append({"quelle": w.t.get("quelle") or "Tabelle", "seite": seiten[0] if w.t.get("seiten_anzahl", 1) > 1 else None, "pfad": w.t.get("pfad")})
        if w is v:
            zeilen = [w.t["zeilen"][i] for i in x["zeilen"]]
    return {"text": text, "tabelle": {"spalten": v.t["spalten"], "zeilen": zeilen[:400], "gesamt": len(zeilen)}, "treffer": [e["spalte"], *[z for z in e["ziele"] if isinstance(z, int)]], "quellen": quellen}


def lesen(name, inhalt):
    """Tabellen einer einzelnen Datei als Verzeichnisse (für Fragen zu einer Datei im Chat)."""
    endung = name.lower().rsplit(".", 1)[-1]
    if endung == "pdf":
        texte, tabellen, _, _ = aus_pdf(inhalt, kern._texterkennung)
        tabellen += [t for t in [merkmale(texte)] if t]
    elif endung in ("xlsx", "xlsm", "csv"):
        tabellen = aus_blaettern(name, inhalt)[0]
    else:
        return []
    return [Verzeichnis({**t, "quelle": name, "seiten_anzahl": max(t["seiten"]), "pfad": None}) for t in tabellen]
