"""
gedaechtnis.py – was sich der Assistent auf deinen Wunsch merkt (ohne Oberfläche testbar)

Zwei Arten von Einträgen:
  notiz      ein freier Satz: «Lumina gibt 2 % Skonto», «Ben will kurze Mails»
  lieferant  feste Angaben zu einem Lieferanten oder Hersteller, die Formulare vorausfüllen:
             Kreditorennr., Vorlage-Artikel, Herstellercode, Marke, wessen Artikelnummer in der Liste steht

Gemerkt wird nur, was du sagst («Merk dir, …») oder in ein Formular einträgst – keine Mailtexte, nichts Erratenes.
Alles steht in daten/gelernt.sqlite (nur auf diesem Laptop) und ist unter Einstellungen › Gedächtnis änderbar.

Gebraucht wird es für: Fragen an den Assistenten, Antwort-Vorschläge für Mails, «Artikel eröffnen», «Preisliste umwandeln».
"""

import math
import re
from contextlib import closing

import datenbank
import lernen

SCHEMA = """
CREATE TABLE IF NOT EXISTS gedaechtnis (
    id INTEGER PRIMARY KEY, art TEXT NOT NULL, name TEXT DEFAULT '', schluessel TEXT DEFAULT '', feld TEXT DEFAULT '',
    zusatz TEXT DEFAULT '', zusatz_k TEXT DEFAULT '', text TEXT NOT NULL, immer INTEGER DEFAULT 0, erstellt TEXT, geaendert TEXT,
    genutzt INTEGER DEFAULT 0, zuletzt TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS i_gedaechtnis_angabe ON gedaechtnis(schluessel, feld, zusatz_k) WHERE art = 'lieferant';
"""
MAX_ZEICHEN = 600

KREDITOR, VORLAGE, HERSTELLERCODE, MARKE, NUMMER = "Kreditorennr.", "Vorlage-Artikel", "Herstellercode", "Marke", "Nummer in der Preisliste"
ANGABEN = (KREDITOR, VORLAGE, HERSTELLERCODE, MARKE, NUMMER)

# Wörter, die beim Suchen nichts aussagen
FUELLWOERTER = set("""
der die das dem den des ein eine einen einem einer eines und oder aber auch noch nur schon mal bitte ist sind war hat haben habe
hast wird werden wurde kann kannst koennen soll sollen muss muessen will wollen mit ohne fuer von vom zu zum zur bei beim im in am an
auf aus nach vor ueber unter um als wie was wer wo wann warum welche welcher welches welchen welchem denn dann dass es er sie wir ihr
ich du mich mir dich dir uns euch mein meine dein deine sein seine ihre unser unsere nicht kein keine immer nie sehr gibt gib sag
viel viele wieviel wieviele lange hoch gross eigentlich gerade
sage zeig zeige nenne weisst weiss wissen gemerkt merk merke merken erinnere heute morgen hier dort diese dieser dieses alle alles
nr nummer mail mails
""".split())


def _verbindung():
    lernen._verbindung()
    return datenbank.verbinden(lernen.DB, "gedaechtnis", lambda con: con.executescript(SCHEMA))


def schluessel(name):
    """Name zum Vergleichen: klein, ohne AG/GmbH – «Lumina Licht AG» und «LUMINA LICHT» sind gleich."""
    import zustaendigkeit
    return lernen._norm(zustaendigkeit.RECHTSFORM.sub(" ", str(name or "").lower())) or lernen._norm(name)


def _eintrag(z):
    return dict(z, immer=bool(z["immer"]))


# -----------------------------------------------------------------------------
#  Merken, ändern, vergessen
# -----------------------------------------------------------------------------
# «Schreib meine Mails immer per Du»: gilt bei jedem Antwort-Vorschlag, nicht nur, wenn ein Name passt
IMMER = re.compile(r"(?i)\b(immer|nie|niemals|grundsätzlich|generell|jede[rnms]?|alle[nr]?|meine[nr]?)\b.*\b(mails?|antwort\w*|schreib\w*|entw[uü]rf\w*|gruss|grüsse|"
                   r"anrede|signatur|unterschr\w*)\b|\b(mails?|antwort\w*|schreib\w*|entw[uü]rf\w*|gruss|grüsse|anrede)\b.*\b(immer|nie|niemals|grundsätzlich|generell)\b")


def gilt_immer(text):
    return bool(IMMER.search(text or ""))


def _satz(text):
    t = re.sub(r"\s+", " ", str(text or "")).strip(" \t\n–-:,;")[:MAX_ZEICHEN]
    return t[:1].upper() + t[1:] if t else ""


def merken(text, immer=None):
    """Einen Satz merken. Steht (fast) das Gleiche schon da, wird der alte Eintrag ersetzt. Rückgabe: Eintrag oder None."""
    text = _satz(text)
    if len(text) < 3:
        return None
    immer = gilt_immer(text) if immer is None else bool(immer)
    woerter = set(_woerter(text))
    gleich = None
    for n in notizen():
        andere = set(_woerter(n["text"]))
        if woerter and andere and len(woerter & andere) / len(woerter | andere) >= 0.85 and re.findall(r"\d+", text) == re.findall(r"\d+", n["text"]):
            gleich = n["id"]
    jetzt = lernen._jetzt()
    with closing(_verbindung()) as con, con:
        if gleich:
            con.execute("UPDATE gedaechtnis SET text=?, immer=?, geaendert=? WHERE id=?", (text, int(immer), jetzt, gleich))
            i = gleich
        else:
            i = con.execute("INSERT INTO gedaechtnis (art, text, immer, erstellt, geaendert) VALUES ('notiz', ?, ?, ?, ?)",
                            (text, int(immer), jetzt, jetzt)).lastrowid
        return _eintrag(con.execute("SELECT * FROM gedaechtnis WHERE id=?", (i,)).fetchone())


def aendern(eintrag_id, text, immer=None):
    text = _satz(text) if text is not None else None
    with closing(_verbindung()) as con, con:
        alt = con.execute("SELECT * FROM gedaechtnis WHERE id=?", (eintrag_id,)).fetchone()
        if not alt or text == "":
            return None
        if alt["art"] == "lieferant" and text is not None:      # Nummern nicht umformen
            text = text if alt["feld"] in (NUMMER, MARKE) else text.replace(" ", "")
        con.execute("UPDATE gedaechtnis SET text=?, immer=?, geaendert=? WHERE id=?",
                    (alt["text"] if text is None else text, alt["immer"] if immer is None else int(bool(immer)), lernen._jetzt(), eintrag_id))
        return _eintrag(con.execute("SELECT * FROM gedaechtnis WHERE id=?", (eintrag_id,)).fetchone())


def vergessen(ids):
    """Einträge löschen. Rückgabe: die gelöschten Einträge (für «Rückgängig»)."""
    with closing(_verbindung()) as con, con:
        weg = [_eintrag(z) for i in ids if (z := con.execute("SELECT * FROM gedaechtnis WHERE id=?", (int(i),)).fetchone())]
        con.executemany("DELETE FROM gedaechtnis WHERE id=?", [(z["id"],) for z in weg])
    return weg


def wiederherstellen(eintraege):
    with closing(_verbindung()) as con, con:
        for e in eintraege:
            con.execute("INSERT OR REPLACE INTO gedaechtnis (id, art, name, schluessel, feld, zusatz, zusatz_k, text, immer, erstellt, geaendert, genutzt, "
                        "zuletzt) VALUES (:id, :art, :name, :schluessel, :feld, :zusatz, :zusatz_k, :text, :immer, :erstellt, :geaendert, :genutzt, :zuletzt)",
                        {**{k: "" for k in ("name", "schluessel", "feld", "zusatz", "zusatz_k", "erstellt", "geaendert", "zuletzt")}, "genutzt": 0,
                         "id": None, **e, "immer": int(bool(e.get("immer")))})


def alle(art=None):
    with closing(_verbindung()) as con:
        zeilen = con.execute("SELECT * FROM gedaechtnis" + (" WHERE art=?" if art else "") + " ORDER BY name COLLATE NOCASE, feld, zusatz, id DESC",
                             (art,) if art else ()).fetchall()
    return [_eintrag(z) for z in zeilen]


def notizen():
    return alle("notiz")


def anzahl():
    return len(alle())


def alles_vergessen():
    with closing(_verbindung()) as con, con:
        con.execute("DELETE FROM gedaechtnis")


# -----------------------------------------------------------------------------
#  Angaben zu Lieferanten und Herstellern (füllen Formulare vor)
# -----------------------------------------------------------------------------
def angabe_setzen(name, feld, wert, zusatz=""):
    """«Lumina Licht AG», «Kreditorennr.», «A1234». `zusatz`: Warengruppe, für die ein Vorlage-Artikel gilt. Leer = vergessen."""
    name, wert, k = str(name or "").strip(), str(wert or "").strip(), schluessel(name)
    if feld not in (MARKE, NUMMER):
        wert = re.sub(r"\s+", "", wert)                          # Nummern ohne Leerzeichen: «A 1234» -> «A1234»
    if not k or feld not in ANGABEN:
        return False
    zusatz = str(zusatz or "").strip()
    wo, ort = "art='lieferant' AND schluessel=? AND feld=? AND zusatz_k=?", (k, feld, lernen._norm(zusatz))
    with closing(_verbindung()) as con, con:
        alt = con.execute(f"SELECT * FROM gedaechtnis WHERE {wo}", ort).fetchone()
        if not wert:
            con.execute(f"DELETE FROM gedaechtnis WHERE {wo}", ort)
            return bool(alt)
        if alt and alt["text"] == wert:
            return False
        if alt:
            con.execute("UPDATE gedaechtnis SET text=?, name=?, geaendert=? WHERE id=?", (wert, name, lernen._jetzt(), alt["id"]))
        else:
            con.execute("INSERT INTO gedaechtnis (art, name, schluessel, feld, zusatz, zusatz_k, text, erstellt, geaendert) "
                        "VALUES ('lieferant',?,?,?,?,?,?,?,?)", (name, k, feld, zusatz, ort[2], wert, lernen._jetzt(), lernen._jetzt()))
    return True


def angabe(name, feld, zusatz="", genau=False):
    """Gemerkter Wert oder "" – zuerst genau für diese Warengruppe, sonst (ohne `genau`) für den ganzen Lieferanten."""
    k = schluessel(name)
    if not k:
        return ""
    with closing(_verbindung()) as con, con:
        for z in [lernen._norm(zusatz)] if genau else dict.fromkeys((lernen._norm(zusatz), "")):
            e = con.execute("SELECT * FROM gedaechtnis WHERE art='lieferant' AND schluessel=? AND feld=? AND zusatz_k=?", (k, feld, z)).fetchone()
            if e:
                con.execute("UPDATE gedaechtnis SET genutzt=genutzt+1, zuletzt=? WHERE id=?", (lernen._jetzt(), e["id"]))
                return e["text"]
    return ""


def angaben(name):
    """Alles, was zu einem Lieferanten gemerkt ist: {feld: wert} (ohne die Werte einzelner Warengruppen)."""
    k = schluessel(name)
    return {e["feld"]: e["text"] for e in alle("lieferant") if k and e["schluessel"] == k and not e["zusatz"]}


# -----------------------------------------------------------------------------
#  Suchen
# -----------------------------------------------------------------------------
def _woerter(text):
    """Bedeutungstragende Wörter, klein und ohne Umlaute; Zahlen und Kürzel bleiben («A1234», «LED»)."""
    erg = []
    for roh in re.findall(r"[\wäöüÄÖÜéèàç&+-]+", str(text or "")):
        w = lernen._norm(roh.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue")).replace(" ", "")
        if w and w not in FUELLWOERTER and (len(w) >= 3 or roh.isupper() or w.isdigit()):
            erg.append(w)
    return erg


def _stamm(w):
    return re.sub(r"(ungen|ung|ern|en|er|es|em|e|n|s)$", "", w) if len(w) > 5 else w


def _aehnlich(a, b):
    """1 = gleiches Wort, 0.6–0.9 = verwandt («Kreditorennummer» / «Kreditorennr.», «Frist» / «Zahlungsfrist»)."""
    if a == b or _stamm(a) == _stamm(b):
        return 1
    kurz, lang = sorted((_stamm(a), _stamm(b)), key=len)
    if len(kurz) >= 5 and kurz in lang:
        return 0.8
    gleich = 0
    for x, y in zip(a, b):
        if x != y:
            break
        gleich += 1
    return 0.8 if gleich >= 7 and gleich >= 0.6 * min(len(a), len(b)) else 0


def _volltext(e):
    return e["text"] if e["art"] == "notiz" else f"{e['name']} {e['feld']} {e['zusatz']} {e['text']}"


def lesbar(e):
    """Ein Eintrag als Satz: «Lumina Licht AG – Kreditorennr.: A1234»."""
    if e["art"] == "notiz":
        return e["text"]
    return f"{e['name']} – {e['feld']}{f' ({e_zusatz})' if (e_zusatz := e['zusatz']) else ''}: {e['text']}"


def suchen(frage, max_anzahl=6):
    """[(punkte 0–1, eintrag)] – wie viel der Frage im Eintrag vorkommt; seltene Wörter (Namen) zählen mehr."""
    eintraege = alle()
    gefragt = list(dict.fromkeys(_woerter(frage)))
    if not eintraege or not gefragt:
        return []
    texte = [_woerter(_volltext(e)) for e in eintraege]
    gewicht = {}
    for g in gefragt:
        n = sum(1 for t in texte if any(_aehnlich(g, w) for w in t))
        gewicht[g] = math.log(1 + len(eintraege) / (1 + n)) + 0.6
    summe = sum(gewicht.values())
    erg = []
    for e, t in zip(eintraege, texte):
        p = sum(gewicht[g] * max((_aehnlich(g, w) for w in t), default=0) for g in gefragt) / summe
        if p > 0:
            erg.append((round(p, 3), e))
    erg.sort(key=lambda x: (-x[0], -x[1]["id"]))
    return erg[:max_anzahl]


def _genutzt(eintraege):
    with closing(_verbindung()) as con, con:
        con.executemany("UPDATE gedaechtnis SET genutzt=genutzt+1, zuletzt=? WHERE id=?", [(lernen._jetzt(), e["id"]) for e in eintraege])


def antwort(frage, ab=0.62):
    """Steht die Antwort im Gedächtnis? -> [Eintrag] (nur, wenn der grösste Teil der Frage vorkommt), sonst []."""
    treffer = suchen(frage)
    gut = [e for p, e in treffer if p >= ab and p >= 0.75 * treffer[0][0]]
    if gut:
        _genutzt(gut)
    return gut


def fuer_ki(text, max_anzahl=5):
    """Zusatz für den Prompt eines Antwort-Vorschlags: was für alle Mails gilt, und was zu dieser Mail passt."""
    eintraege = alle()
    if not eintraege:
        return ""
    im_text = set(_woerter(text))
    passend = [e for e in eintraege if e["immer"]]
    for e in eintraege:
        if e["immer"] or e["art"] != "notiz":
            continue
        woerter = _woerter(e["text"])
        namen = {w for w in _woerter(" ".join(re.findall(r"(?<![.!?] )(?<!^)\b[A-ZÄÖÜ][\w-]+|^\w+", e["text"])))}
        treffer = {w for w in woerter if any(_aehnlich(w, t) == 1 for t in im_text)}
        if len(treffer) >= 2 or treffer & namen and len(treffer) >= max(1, 0.25 * len(woerter)):
            passend.append(e)
    passend = passend[:max_anzahl]
    if not passend:
        return ""
    _genutzt(passend)
    return ("Das habe ich dir früher zu merken gegeben (nur verwenden, wenn es zu dieser Mail passt):\n"
            + "\n".join(f"- {e['text']}" for e in passend))


# -----------------------------------------------------------------------------
#  Gespräch: «Merk dir …», «Was weisst du über …?», «Vergiss …»
# -----------------------------------------------------------------------------
MERKEN = re.compile(r"(?i)^\s*(?:bitte\s+)?(?:merk(?:e|s|st)?(?: du)?(?: dir)?(?: bitte)?(?: (?:das|folgendes))?|behalte?(?: bitte)?(?: im (?:kopf|gedächtnis))?|"
                    r"(?:für|in) (?:dein|das) gedächtnis|notiz(?: ans gedächtnis)?)\s*[:,–-]?\s*(,?\s*dass\s+)?(.*)$", re.S)
FRAGEN = re.compile(r"(?i)^\s*(?:was|zeig)\b.*?\b(?:wei(?:ss|ß)t du(?: denn| noch| alles)?(?:\s+(?:über|von|zu[mr]?|vom)\s+(.+?))?|"
                    r"hast du dir(?: alles)? gemerkt(?:\s+(?:über|von|zu[mr]?|vom)\s+(.+?))?|(?:dein|das) gedächtnis)\s*[?.!]*$")
VERGESSEN = re.compile(r"(?i)^\s*(?:bitte\s+)?(?:vergiss|vergesse|lösche?(?: bitte)?(?: (?:aus (?:dem|deinem) gedächtnis|die notiz))+)\b(?!\s+(?:bitte\s+)?nicht)\s*"
                       r"(?:bitte\s+)?(?:was du (?:über|von|zu[mr]?)|das(?: mit)?|die sache mit|alles (?:über|zu[mr]?|von))?\s*[:,]?\s*(.*?)(?:\s+weisst)?\s*[?.!]*$", re.S)
# Klingt nach einer Aufgabe: «Muster an Meier senden» (endet mit einem Verb in der Grundform, kein «ist/hat/gibt …»)
AUFGABE = re.compile(r"\b(?:zu )?(?:senden|schicken|anrufen|telefonieren|prüfen|bestellen|bezahlen|erledigen|nachfragen|nachfassen|melden|antworten|"
                     r"schreiben|machen|holen|bringen|klären|abklären|erfassen|eröffnen|ausfüllen|einlesen|vorbereiten|kontrollieren|mitnehmen|"
                     r"organisieren|buchen|reservieren|abgeben|einreichen|weiterleiten|informieren|besprechen|anpassen|aktualisieren)\s*[.!]*$", re.I)
AUSSAGE = re.compile(r"(?i)\b(ist|sind|war|hat|haben|heisst|heissen|will|wollen|möchte|mag|braucht|gehört|gehören|bekommt|bekommen|gibt|geben|gilt|"
                     r"gelten|kostet|liefert|arbeitet|betreut|nutzt|darf|dürfen|muss immer|soll immer|immer|nie|niemals|jeweils)\b|[=:]\s*\S")


def absicht(text):
    """("merken", satz) | ("fragen", thema oder "") | ("vergessen", thema) | (None, None)"""
    t = (text or "").strip()
    if m := VERGESSEN.match(t):
        return "vergessen", m.group(1).strip(" ,.")
    if (m := FRAGEN.match(t)) and not re.search(r"(?i)\bmails?\b", t):
        return "fragen", (m.group(1) or m.group(2) or "").strip(" ,.?!")
    if m := MERKEN.match(t):
        satz = m.group(2).strip()
        return "merken", _umformen(satz) if m.group(1) and satz else satz
    return None, None


def ist_aufgabe(satz, frist):
    """«Merk dir: morgen Muster senden» ist eine Aufgabe, «Merk dir, Lumina gibt 2 % Skonto» eine Notiz."""
    return bool(frist) and not re.search(r"(?i)\b(immer|jeden|jeweils|gilt|gültig)\b", satz) or bool(AUFGABE.search(satz)) and not AUSSAGE.search(satz)


VERBEN = (r"(?:ist|sind|war|waren|hat|haben|heisst|heissen|will|wollen|möchte|möchten|mag|mögen|braucht|brauchen|gehört|gehören|bekommt|bekommen|"
          r"gibt|geben|gilt|gelten|kostet|kosten|liefert|liefern|arbeitet|arbeiten|betreut|betreuen|nutzt|nutzen|darf|dürfen|muss|müssen|soll|"
          r"sollen|kann|können|wird|werden|schreibe|schreibt|schreiben|macht|machen|kommt|kommen|verlangt|verlangen|bestellt|bestellen|verrechnet)")
GROSS = r"[A-ZÄÖÜ0-9][\w&.-]*(?:\s+(?!(?:AG|GmbH|SA|KG|SE)\b)[A-ZÄÖÜ][\w&.-]*)?(?:\s+(?:AG|GmbH|SA|KG|SE|Ltd|Inc)\b)?"
SUBJEKT = (rf"(?:ich|wir|er|sie|es|man|(?:der|die|das|mein|meine|unser|unsere|alle|jede|jeder)\s+{GROSS}"
           rf"(?:\s+(?:von|der|des|bei|vom|für|mit)\s+(?:(?:der|die|den|dem)\s+)?{GROSS})?|{GROSS}(?:\s+von\s+{GROSS})?)")


def _umformen(satz):
    """Nach «dass» steht das Verb am Schluss: «Lumina 2 % Skonto gibt» -> «Lumina gibt 2 % Skonto»."""
    m = re.fullmatch(rf"({SUBJEKT})\s+(.+?)\s+({VERBEN})\s*[.!]?", satz)
    if not m or re.search(rf"(?i)\b{VERBEN}\b", m.group(2).rsplit(" ", 1)[0]):
        return _satz(satz)
    return _satz(f"{m.group(1)} {m.group(3)} {m.group(2)}")


def ueber(thema):
    """Alles, was der Assistent zu einem Namen weiss: Notizen, Lieferanten-Angaben, Zuständigkeit, Spalten, offene Aufgaben."""
    import pendenzen
    import zustaendigkeit
    zeilen = []
    treffer = [e for p, e in suchen(thema, 12) if p >= 0.5]
    zeilen += [f"- {lesbar(e)}" for e in treffer]
    k = schluessel(thema)
    if len(k) >= 2:
        # Herstellerliste: wer betreut das?
        passend = [z for z in zustaendigkeit.alle() if k in (schluessel(z["hersteller"]), schluessel(z["shop"]))]
        for z in passend[:3]:
            pm = zustaendigkeit.pm_zu_kuerzel(z["pm_kurz"]) or z["pm_kurz"]
            zeilen.append(f"- {z['hersteller'] or z['shop']} betreut {pm}" + (f" ({z['artikel']} Artikel" + (f", {z['kategorie']}" if z["kategorie"] else "") + ")"
                                                                               if z["artikel"] else ""))
        for p in lernen.profile():
            if schluessel(p["Lieferant"]) == k:
                zeilen.append(f"- Ich kenne die Spalten der Preisliste von {p['Lieferant']}")
        offen = [a for a in pendenzen.offene_aufgaben() if k in lernen._norm(f"{a.get('text')} {a.get('auftraggeber')} {a.get('betreff') or ''}")]
        if offen:
            zeilen.append(f"- {'Eine offene Aufgabe' if len(offen) == 1 else f'{len(offen)} offene Aufgaben'} dazu, zum Beispiel «{pendenzen.aufgabe_titel(offen[0])}»")
    if treffer:
        _genutzt(treffer)
    return zeilen


BEISPIEL = "Sag zum Beispiel: «Merk dir, Lumina gibt 2 % Skonto.»"

# Das Gedächtnis ist nicht verschlüsselt: Passwörter und PINs gehören nicht hinein
GEHEIM = re.compile(r"(?i)\b(?:passw(?:or|ör)t\w*|kennw(?:or|ör)t\w*|password|pin(?:-?code)?|puk|zugangscode|login)\b[^.!?]{0,40}?(?:\bist\b|\blautet\b|[:=])\s*\S")
GEHEIM_TEXT = "Passwörter merke ich mir nicht, sie wären hier nicht geschützt. Dafür nimmst du besser einen Passwort-Manager."


def gespraech(text, aufgabe_verstehen):
    """Antwort auf «Merk dir …», «Was weisst du …?», «Vergiss …» als dict(text, geaendert) – None: etwas anderes ist gemeint.
    `aufgabe_verstehen(satz)` -> {text, frist, pm} (aus pendenzen), um Aufgaben von Notizen zu unterscheiden."""
    was, inhalt = absicht(text)
    if was is None:
        return None
    if was == "merken":
        if len(inhalt) < 3:
            return {"text": f"Was soll ich mir merken? {BEISPIEL}"}
        if GEHEIM.search(inhalt):
            return {"text": GEHEIM_TEXT}
        if ist_aufgabe(inhalt, aufgabe_verstehen(inhalt).get("frist")):
            return None                                         # als Aufgabe notieren
        e = merken(inhalt)
        zusatz = "\n\nDas berücksichtige ich bei jedem Antwort-Vorschlag." if e["immer"] else ""
        return {"text": f"Gemerkt: **{e['text']}**{zusatz}\n\n:gray[Nr. {e['id']}. Alles Gemerkte findest du unter Einstellungen › Gedächtnis.]"}
    if was == "fragen":
        if inhalt and lernen._norm(inhalt) not in ("mir", "mich", "alles", "uns"):
            zeilen = ueber(inhalt)
            return {"text": f"Das weiss ich zu «{inhalt}»:\n\n" + "\n".join(zeilen) if zeilen
                    else f"Zu «{inhalt}» habe ich mir nichts gemerkt. {BEISPIEL}"}
        eintraege = alle()
        if not eintraege:
            return {"text": f"Ich habe mir noch nichts gemerkt. {BEISPIEL}"}
        zeilen = [f"- {lesbar(e)}" for e in eintraege[:15]]
        mehr = f"\n\n… und {len(eintraege) - 15} weitere unter Einstellungen › Gedächtnis." if len(eintraege) > 15 else ""
        return {"text": f"Das habe ich mir gemerkt ({len(eintraege)}):\n\n" + "\n".join(zeilen) + mehr}
    # vergessen
    if m := re.fullmatch(r"(?i)(?:nr\.?|nummer|#)\s*(\d+)", inhalt):
        weg = vergessen([int(m.group(1))])
        return {"text": f"Vergessen: {lesbar(weg[0])}" if weg else f"Eine Notiz Nr. {m.group(1)} gibt es nicht."}
    if not inhalt or lernen._norm(inhalt) in ("alles", "bitte alles"):
        return {"text": "Alles auf einmal löschst du unter Einstellungen › Gedächtnis. Oder sag mir, was: «Vergiss das mit Lumina»."}
    treffer = [(p, e) for p, e in suchen(inhalt) if p >= 0.55]
    if not treffer:
        return {"text": f"Zu «{inhalt}» habe ich mir nichts gemerkt."}
    if len(treffer) == 1 or treffer[0][0] >= 0.9 and treffer[1][0] < 0.75:
        weg = vergessen([treffer[0][1]["id"]])
        return {"text": f"Vergessen: {lesbar(weg[0])}"}
    liste = "\n".join(f"- Nr. {e['id']}: {lesbar(e)}" for _, e in treffer)
    return {"text": f"Dazu habe ich mir mehreres gemerkt:\n\n{liste}\n\nWas soll weg? Sag zum Beispiel «Vergiss Nr. {treffer[0][1]['id']}»."}
