"""
chat.py – Chat-Assistent: Fragen zu Mails und Aufgaben beantworten (ohne Oberfläche, ohne Outlook testbar)

Ablauf: 1. Frage verstehen (Regeln, bei Unklarheit lokale KI)  2. Daten holen (Aufgaben aus pendenzen,
Mails live über eine Quelle)  3. Antwort zusammenstellen, immer mit den Mails als Quelle.
Die KI erfindet keine Antworten aus dem Kopf: sie erkennt nur die Absicht bzw. fasst eine Mail zusammen.

Die Mail-Quelle ist ein Objekt mit .mails(tage, stichwort=None) -> [Mail] (Outlook oder Testliste).
"""

import datetime as dt
import re

import gedaechtnis
import ki
import mail_logik
import pendenzen
import wissen

UEBERSEHEN_TAGE = 3                     # ab so vielen Tagen gilt eine Mail als übersehen
ZEITRAUM = {"antwort_erwartet": 14, "uebersehen": 30, "suche": 90}
MAX_LISTE = 10

ABSICHTEN = {
    "aufgaben_heute": "Welche Aufgaben habe ich heute (inkl. überfällige)?",
    "aufgaben": "Welche offenen Aufgaben habe ich (evtl. von einer Person)?",
    "antwort_erwartet": "Bei welchen Mails wird eine Antwort von mir erwartet?",
    "uebersehen": "Welche Mails habe ich übersehen?",
    "suche": "Mails zu einem Stichwort / von einem Absender suchen",
    "zusammenfassen": "Eine Mail aus der letzten Liste zusammenfassen (Nummer)",
    "entwurf": "Antwortentwurf zu einer Mail aus der letzten Liste (Nummer)",
    "wissen": "Frage zu eigenen Dokumenten (Datenblätter, Preislisten, Konditionen, Abläufe/Prozesse)",
    "hilfe": "Was kann der Assistent?",
}
WISSEN = re.compile(r"\blaut\b|datenbl[aä]tt|kondition|zahlungsbeding|zahlungsziel|skonto|rabatt|bonus|"
                    r"mindestbestell|prozess|ablauf|wie (läuft|geht|mache|erfasse|eröffne|melde)|was kostet|"
                    r"\bpreis (von|für|des|der)|nettopreis|\buvp\b|\bean\b|lichtstrom|lumen|schutzklasse|\bip\d\d|"
                    r"garantie|\bwissen\b|in (meinen|den) (dokumenten|unterlagen)|confluence|competec", re.IGNORECASE)

ANFRAGE = re.compile(r"\?|\bbitte\b|kannst du|könntest du|könnten sie|können sie|rückmeldung|bestätig|mitteil|"
                     r"\bbis (morgen|montag|dienstag|mittwoch|donnerstag|freitag|ende|\d)", re.IGNORECASE)
ZAHLWORT = {"ersten": 1, "erste": 1, "zweiten": 2, "zweite": 2, "dritten": 3, "dritte": 3, "vierten": 4,
            "vierte": 4, "fünften": 5, "fünfte": 5, "letzten": -1, "letzte": -1}


# -----------------------------------------------------------------------------
#  1. Frage verstehen
# -----------------------------------------------------------------------------

def _nummer(frage):
    m = re.search(r"(?:nr\.?|nummer|#|mail|punkt)\s*(\d{1,2})\b|\b(\d{1,2})\s*\.?\s*(?:mail|e-mail)", frage, re.I)
    if m:
        return int(m.group(1) or m.group(2))
    for wort, zahl in ZAHLWORT.items():
        if re.search(rf"\b{wort}\b", frage, re.I):
            return zahl
    m = re.fullmatch(r"\D*(\d{1,2})\D*", frage)
    return int(m.group(1)) if m else None


def _tage(frage):
    m = re.search(r"(?:letzten|vergangenen|seit)\s+(\d{1,3})\s*(tag|woche|monat)", frage, re.I)
    if m:
        return int(m.group(1)) * {"tag": 1, "woche": 7, "monat": 30}[m.group(2).lower()]
    if re.search(r"diese woche|letzte woche", frage, re.I):
        return 7
    if re.search(r"diesen monat|letzten monat", frage, re.I):
        return 30
    return None


def _stichwort(frage):
    m = re.search(r"[«\"'„](.+?)[»\"'“]", frage)
    if m:
        return m.group(1).strip()
    m = re.search(r"\b(?:nach|zu|zum|zur|über|mit|von|betreff|stichwort)\s+(.+?)(?:\s+(?:in den|der letzten|"
                  r"seit|diese|letzte)\b.*)?[?.!]*$", frage, re.I)
    if m:
        wort = re.sub(r"^(dem|der|den|die|das|mails?|e-mails?)\s+", "", m.group(1).strip(), flags=re.I)
        return wort.strip(" ?.!") or None
    return None


def verstehen_regeln(frage):
    f = frage.lower()
    ergebnis = {"absicht": None, "stichwort": None, "absender": None, "tage": _tage(frage),
                "nummer": _nummer(frage)}
    if re.search(r"fass|zusammenfass|worum geht", f):
        ergebnis["absicht"] = "zusammenfassen"
    elif re.search(r"antwort (wird )?erwartet|antwort erwarten|warten auf (eine |meine )?antwort|unbeantwortet|"
                   r"noch (nicht )?beantwort|muss ich .{0,30}(antworten|beantworten)|wem muss ich|"
                   r"(mails?|wer|jemand|niemand)\b.{0,24}\bwart\w*\b.{0,24}\b(auf mich|von mir|antwort)|\bwart\w*\b.{0,24}\bauf mich\b|\bbin ich dran\b|bei welchen mails", f):
        ergebnis["absicht"] = "antwort_erwartet"
        m = re.search(r"\b(?:bei|von|an)\s+([A-ZÄÖÜ][\w-]+(?:\s[A-ZÄÖÜ][\w-]+)?)", frage)
        ergebnis["stichwort"] = m.group(1) if m else None
    elif re.search(r"entw(urf|erf)|antwort (schreib|vorschlag)|schreib.*antwort|antworte (auf|der|dem|nr)|"
                   r"beantworte\s+(nr|die|mail)", f):
        ergebnis["absicht"] = "entwurf"
    elif re.search(r"übersehen|uebersehen|vergessen|liegen geblieben|verpasst", f):
        ergebnis["absicht"] = "uebersehen"
    elif re.search(r"aufgabe|pendenz|to-?do|was steht an|was muss ich", f):
        ergebnis["absicht"] = "aufgaben_heute" if re.search(r"heute|jetzt|dringend", f) else "aufgaben"
        m = re.search(r"\bvon\s+(\w+(?:\s\w+)?)", frage)
        ergebnis["absender"] = m.group(1) if m and ergebnis["absicht"] == "aufgaben" else None
    elif WISSEN.search(f) and not re.search(r"mail", f):
        ergebnis["absicht"] = "wissen"
    elif re.search(r"such|finde|zeig|welche mails|mails? (von|zu|über|mit)|gibt es mails", f):
        ergebnis["absicht"] = "suche"
        ergebnis["stichwort"] = _stichwort(frage)
    elif m := (re.search(r"hat sich\s+(.+?)\s+(?:\w+\s+){0,3}gemeldet", frage, re.I)
               or re.search(r"(?:neues|neuigkeiten|news)\s+(?:von|vom|von der|zu|zum|zur)\s+(.+?)(?:\s+(?:diese|letzte|"
                            r"seit|in den)\b.*)?[?.!]*$", frage, re.I)
               or re.search(r"was (?:schreibt|will|wollte|sagt)\s+(.+?)[?.!]*$", frage, re.I)):
        ergebnis["absicht"] = "suche"
        ergebnis["stichwort"] = re.sub(r"^(der|die|das|dem|den)\s+", "", m.group(1).strip(), flags=re.I)
    elif re.search(r"hilfe|was kannst du|was kann ich fragen", f):
        ergebnis["absicht"] = "hilfe"
    return ergebnis


def verstehen(frage):
    """Rückgabe: dict(absicht, stichwort, absender, tage, nummer, quelle, ki)"""
    erg = verstehen_regeln(frage)
    erg.update(quelle="Regeln", ki=None)
    if erg["absicht"]:
        return erg
    schema = {"type": "object", "properties": {
        "absicht": {"enum": list(ABSICHTEN)}, "stichwort": {"type": "string"}, "nummer": {"type": "integer"},
        "tage": {"type": "integer"}}, "required": ["absicht", "stichwort", "nummer", "tage"]}
    liste = "\n".join(f"- {k}: {v}" for k, v in ABSICHTEN.items())
    try:
        k, info = ki.json_anfrage("chat_verstehen", "Du ordnest Fragen einer Absicht zu. Nur JSON.",
                                  f"Absichten:\n{liste}\n\nFrage: {frage}\n\nstichwort = Suchbegriff oder \"\", "
                                  "nummer = Nummer der Mail oder 0, tage = Zeitraum in Tagen oder 0.", schema)
    except ki.KiNichtVerfuegbar:
        erg.update(absicht="suche", stichwort=frage.strip(" ?"))      # ohne KI: als Stichwortsuche behandeln
        return erg
    erg.update(absicht=k.get("absicht") if k.get("absicht") in ABSICHTEN else "hilfe",
               stichwort=(k.get("stichwort") or "").strip() or None, quelle="KI", ki=info)
    # Mit Stichwort ist es eine Suche (kleine Modelle wählen sonst gern «übersehen» o.ä.)
    if erg["stichwort"] and erg["absicht"] not in ("aufgaben", "aufgaben_heute", "zusammenfassen", "entwurf",
                                                   "wissen"):
        erg["absicht"] = "suche"
    erg["nummer"] = erg["nummer"] or (k.get("nummer") or None)
    erg["tage"] = erg["tage"] or (k.get("tage") or None)
    return erg


# -----------------------------------------------------------------------------
#  2. Regeln für «Antwort erwartet» und «übersehen»
# -----------------------------------------------------------------------------

def antwort_erwartet(mail):
    """Noch nicht beantwortet, kein Newsletter/Info, und die Mail fragt oder bittet um etwas."""
    if getattr(mail, "status", "offen") != "offen":      # beantwortet/weitergeleitet (auch vom Team)
        return False
    if mail_logik.einordnen_regeln(mail)["kategorie"] == "Info":
        return False
    return bool(ANFRAGE.search(f"{mail.betreff}\n{mail.text}"))


def uebersehen(mail, jetzt=None):
    """Seit mindestens 3 Tagen ungelesen, oder seit 3 Tagen wartet jemand auf eine Antwort."""
    jetzt = jetzt or dt.datetime.now()
    if (jetzt.date() - mail.datum.date()).days < UEBERSEHEN_TAGE:          # Kalendertage
        return False
    return (not mail.gelesen) or antwort_erwartet(mail)


# -----------------------------------------------------------------------------
#  3. Antworten
# -----------------------------------------------------------------------------

def _alter(mail, jetzt):
    tage = (jetzt.date() - mail.datum.date()).days
    return "heute" if tage == 0 else "gestern" if tage == 1 else f"vor {tage} Tagen"


def mail_zeile(nr, m, jetzt):
    teile = [mail_logik.absender_name(m.absender), f"{m.datum:%d.%m. %H:%M} ({_alter(m, jetzt)})", "ungelesen" if not m.gelesen else "",
             "wichtig" if m.wichtig else "", m.postfach, m.ordner]
    return f"**[{nr}]** {m.betreff or '(ohne Betreff)'}  \n:gray[{' · '.join(t for t in teile if t)}]"


def _liste(treffer, jetzt, einleitung, leer):
    if not treffer:
        return leer
    zeilen = [mail_zeile(i + 1, m, jetzt) for i, m in enumerate(treffer[:MAX_LISTE])]
    rest = f"\n\n:gray[… und {len(treffer) - MAX_LISTE} weitere]" if len(treffer) > MAX_LISTE else ""
    return f"{einleitung}\n\n" + "\n\n".join(zeilen) + rest + \
        "\n\n:gray[Tipp: «Fasse Nr. 2 zusammen» oder «Antwort auf Nr. 1 entwerfen»]"


def _aufgaben_text(liste, titel):
    if not liste:
        return f"{titel}: keine offenen Aufgaben."
    zeilen = []
    for a in liste[:15]:
        frist = f" (bis {a['frist'][8:10]}.{a['frist'][5:7]}.)" if a.get("frist") else ""
        name = pendenzen.aufgabe_titel(a)
        text = f"  \n  {a['text']}" if name != a["text"] and a.get("quelle") != "mpt" else ""
        zeilen.append(f"- **{name}**{text}  \n  :gray[{a['gruppe']}{frist}{' · ' + a['pm'] if a.get('pm') else ''}]")
    mehr = f"\n\n:gray[… und {len(liste) - 15} weitere unter «Was steht an»]" if len(liste) > 15 else ""
    return f"{titel}:\n\n" + "\n".join(zeilen) + mehr


def gemerkt(frage, ab=0.62):
    """Antwort aus dem Gedächtnis oder ""."""
    eintraege = gedaechtnis.antwort(frage, ab)
    if not eintraege:
        return ""
    if len(eintraege) == 1:
        text = f"Das habe ich mir gemerkt: **{gedaechtnis.lesbar(eintraege[0])}**"
    else:
        text = "Das habe ich mir dazu gemerkt:\n\n" + "\n".join(f"- {gedaechtnis.lesbar(e)}" for e in eintraege)
    return text + "\n\n:gray[Aus dem Gedächtnis. Ändern kannst du es unter Einstellungen › Gedächtnis.]"


def beantworten(frage, quelle=None, letzte=None, jetzt=None):
    """Rückgabe: dict(text, treffer [Mail], absicht, entwurf (Mail, Text) oder None, ki)"""
    jetzt = jetzt or dt.datetime.now()
    # «Merk dir …», «Was weisst du über …?», «Vergiss …» – und Fragen, deren Antwort im Gedächtnis steht
    g = gedaechtnis.gespraech(frage, pendenzen.aufgabe_verstehen)
    if g:
        return {"absicht": "gedaechtnis", "treffer": None, "entwurf": None, "ki": None, "text": g["text"]}
    regeln = verstehen_regeln(frage)["absicht"]
    notiz = gemerkt(frage) if regeln in (None, "wissen") else ""
    if notiz and regeln is None:
        return {"absicht": "gedaechtnis", "treffer": None, "entwurf": None, "ki": None, "text": notiz}
    v = verstehen(frage)
    absicht, letzte = v["absicht"], letzte or []
    antwort = {"absicht": absicht, "treffer": None, "entwurf": None, "ki": v["ki"], "text": ""}

    if absicht == "hilfe":
        antwort["text"] = ("Ich kann zum Beispiel:\n\n- «Welche Aufgaben habe ich heute?»\n"
                           "- «Bei welchen Mails wird eine Antwort erwartet?»\n- «Welche Mails habe ich übersehen?»\n"
                           "- «Suche Mails zu Lumina» oder «Mails von Petra der letzten 2 Wochen»\n"
                           "- «Fasse Nr. 2 zusammen», «Antwort auf Nr. 1 entwerfen»\n"
                           "- «Welche Konditionen hat Lumina laut Vertrag?» (aus «Dokumente fragen»)\n"
                           "- «Merk dir, Lumina gibt 2 % Skonto», «Was weisst du über Lumina?», «Vergiss das mit Lumina»")
        return antwort

    if absicht == "wissen":
        r = wissen.antworten(frage)
        quellen = " · ".join(f"[{i}] {wissen.quelle_text(q)}" for i, q in enumerate(r["quellen"], 1))
        antwort.update(text=r["antwort"] + (f"\n\n:gray[Quellen: {quellen}]" if quellen else "")
                       + ("\n\n:gray[Mehr Details mit Ausschnitten auf der Seite «Dokumente fragen».]" if r["treffer"] else ""),
                       ki=r["ki"] or antwort["ki"])
        if not r["ki"] and r["treffer"]:                 # ohne KI: die besten Stellen kurz zeigen
            antwort["text"] += "\n\n" + "\n\n".join(
                f"**{wissen.quelle_text(t)}**  \n{wissen.ausschnitt(t['text'], frage, 240)}" for t in r["treffer"][:3])
        if notiz:                                         # was du selbst gesagt hast, steht zuerst
            antwort["text"] = notiz + (f"\n\nIn deinen Dokumenten: {antwort['text']}" if r["treffer"] else "")
        return antwort

    if absicht in ("aufgaben_heute", "aufgaben"):
        offen = pendenzen.offene_aufgaben(jetzt.date())
        if absicht == "aufgaben_heute":
            antwort["text"] = _aufgaben_text([a for a in offen if a["gruppe"] in ("Überfällig", "Heute")],
                                             "Deine Aufgaben für heute (inkl. überfällige)")
        else:
            if v["absender"]:
                offen = [a for a in offen if v["absender"].lower() in (a["auftraggeber"] or "").lower()]
            antwort["text"] = _aufgaben_text(offen, "Offene Aufgaben" + (f" von {v['absender']}" if v["absender"]
                                                                         else ""))
        return antwort

    if absicht in ("zusammenfassen", "entwurf"):
        nr = v["nummer"]
        if not letzte:
            antwort["text"] = "Dazu brauche ich zuerst eine Liste, z.B. «Welche Mails habe ich übersehen?»."
            return antwort
        if nr is None:
            nr = 1 if len(letzte) == 1 else None
        if nr is None or not (-len(letzte) <= nr <= len(letzte)) or nr == 0:
            antwort["text"] = f"Welche Mail meinst du? Bitte mit Nummer 1 bis {len(letzte)}."
            return antwort
        mail = letzte[nr - 1] if nr > 0 else letzte[nr]
        if absicht == "zusammenfassen":
            text, info = zusammenfassen(mail)
            antwort.update(text=f"**{mail.betreff}** ({mail.absender})\n\n{text}", ki=info, treffer=[mail])
        else:
            kategorie = mail_logik.einordnen_regeln(mail)["kategorie"]
            try:
                text, info = mail_logik.antwort_entwurf(mail, kategorie)
            except ki.KiNichtVerfuegbar as fehler:
                antwort["text"] = f"Kein Entwurf möglich: {fehler}"
                return antwort
            antwort.update(text=f"Entwurf für **{mail.betreff}**:\n\n{text}", ki=info, entwurf=(mail, text),
                           treffer=[mail])
        return antwort

    # Mail-Fragen brauchen eine Quelle (Outlook)
    if quelle is None:
        antwort["text"] = "Für Fragen zu Mails brauche ich Outlook. Es ist auf diesem Rechner nicht verfügbar."
        return antwort
    tage = v["tage"] or ZEITRAUM.get(absicht, 30)

    if absicht == "antwort_erwartet":
        treffer = [m for m in quelle.mails(tage) if antwort_erwartet(m)]
        wer = v["stichwort"]
        if wer:
            treffer = [m for m in treffer if wer.lower() in f"{m.absender} {m.betreff}".lower()]
        bei = f" von/zu «{wer}»" if wer else ""
        antwort["text"] = _liste(treffer, jetzt, f"Bei diesen {len(treffer)} Mail(s){bei} der letzten {tage} Tage "
                                 "wird wohl eine Antwort von dir erwartet (noch nicht beantwortet):",
                                 f"In den letzten {tage} Tagen wartet keine Mail{bei} auf deine Antwort.")
    elif absicht == "uebersehen":
        treffer = [m for m in quelle.mails(tage) if uebersehen(m, jetzt)]
        antwort["text"] = _liste(treffer, jetzt, f"Diese {len(treffer)} Mail(s) sind seit mindestens "
                                 f"{UEBERSEHEN_TAGE} Tagen ungelesen oder unbeantwortet:",
                                 "Nichts übersehen: keine Mail ist seit 3 Tagen ungelesen oder unbeantwortet.")
    else:                                                         # suche
        wort = v["stichwort"] or frage.strip(" ?")
        treffer = quelle.mails(tage, stichwort=wort)
        antwort["text"] = _liste(treffer, jetzt, f"{len(treffer)} Mail(s) mit «{wort}» in den letzten {tage} Tagen:",
                                 f"Keine Mail mit «{wort}» in den letzten {tage} Tagen gefunden.")
    antwort["treffer"] = treffer
    return antwort


def zusammenfassen(mail):
    """Kurze Zusammenfassung mit der lokalen KI; ohne KI die ersten Sätze. Rückgabe: (text, info)"""
    schema = {"type": "object", "properties": {"zusammenfassung": {"type": "string"},
                                               "offene_punkte": {"type": "array", "items": {"type": "string"}}},
              "required": ["zusammenfassung", "offene_punkte"]}
    try:
        erg, info = ki.json_anfrage(
            "mail_zusammenfassen", "Du fasst Geschäftsmails kurz und sachlich zusammen. Schweizer Rechtschreibung "
            "(ss statt ß). Nur JSON. Erfinde nichts.",
            f"Fasse diese Mail in 2–3 Sätzen zusammen und nenne offene Punkte für mich (leer, wenn keine).\n\n"
            f"Von: {mail.absender}\nBetreff: {mail.betreff}\n\n{mail.text[:3000]}", schema)
    except ki.KiNichtVerfuegbar as fehler:
        saetze = [s.strip() for s in re.split(r"(?<=[.!?])\s+", mail.text) if len(s.strip()) > 20][:3]
        return " ".join(saetze) + f"\n\n:gray[(ohne KI: {fehler})]", {"fehler": str(fehler)}
    text = (erg.get("zusammenfassung") or "").replace("ß", "ss").strip()
    punkte = [p.replace("ß", "ss").strip() for p in erg.get("offene_punkte", []) if p.strip()]
    if punkte:
        text += "\n\n**Offene Punkte:**\n" + "\n".join(f"- {p}" for p in punkte)
    return text, info


class ListenQuelle:
    """Quelle aus einer festen Mail-Liste (Tests, Beispielmails)."""

    def __init__(self, mails, jetzt=None):
        self.alle, self.jetzt = mails, jetzt or dt.datetime.now()

    def mails(self, tage, stichwort=None):
        grenze = self.jetzt - dt.timedelta(days=tage)
        treffer = [m for m in self.alle if m.datum >= grenze]
        if stichwort:
            treffer = [m for m in treffer if stichwort.lower() in f"{m.betreff} {m.absender} {m.text}".lower()]
        return sorted(treffer, key=lambda m: m.datum, reverse=True)
