"""
mail_logik.py – Mails einordnen, Aufgaben erkennen, Antwortentwürfe (ohne Oberfläche, ohne Outlook)

  einordnen()        Kategorie, Priorität, Zusammenfassung, Aufgaben mit Frist – im Zusammenhang
                     (schon beantwortet? frühere Nachrichten?) -> lokale KI (kleines Modell) mit deinen
                     Korrekturen als Beispiele, sonst Regeln
  braucht_ki()       ob sich die KI lohnt (Newsletter, Automails, bereits beantwortete Mails: nur Regeln)
  text_fuer_ki()     Mailtext ohne zitierten Verlauf, Signatur und Disclaimer (kürzer = schneller)
  antwort_entwurf()  -> lokale KI (grosses Modell) mit deinen früheren Entwürfen als Stilvorlage
"""

import datetime as dt
import re

import ki
import lernen

KATEGORIEN = ("WEP/Wareneingangsproblem", "Preisliste", "Auftrag von PM", "Artikeleröffnung", "Lieferant", "Info")
PRIOS = ("hoch", "mittel", "niedrig")

SYSTEM = ("Du bist Assistent eines Product Manager Assistants (Licht & Haustechnik) bei einem Schweizer "
          "Elektronik-Händler. Du ordnest Geschäftsmails ein. Schweizer Rechtschreibung (ss statt ß). "
          "Antworte ausschliesslich mit gültigem JSON. Erfinde nichts: nur Aufgaben und Fristen, die in der "
          "Mail stehen.")

KATEGORIE_HILFE = {
    "WEP/Wareneingangsproblem": "Problem beim Wareneingang: Mengendifferenz, Lieferung fehlt, Ware beschädigt, "
                                "falscher Artikel, Lieferschein stimmt nicht",
    "Preisliste": "Lieferant schickt neue Preise, Preisliste, Preiserhöhung, Konditionen",
    "Auftrag von PM": "Interner Auftrag vom Product Manager / Vorgesetzten an mich",
    "Artikeleröffnung": "Neue Artikel anlegen/eröffnen, Datenblätter, Stammdaten",
    "Lieferant": "Sonstige Lieferantenkorrespondenz (Liefertermine, Rückfragen, Muster)",
    "Info": "Nur zur Information, Newsletter, keine Handlung nötig",
}

# Stichwörter für die Einordnung ohne KI (kleingeschrieben)
REGEL_WOERTER = {
    "WEP/Wareneingangsproblem": ["wareneingang", "wep", "mengendifferenz", "beschädigt", "beschaedigt",
                                 "fehlmenge", "lieferschein", "falsch geliefert", "unterlieferung", "überlieferung"],
    "Preisliste": ["preisliste", "preiserhöhung", "preiserhoehung", "neue preise", "preisanpassung", "konditionen"],
    "Artikeleröffnung": ["artikeleröffnung", "artikeleroeffnung", "eröffnen", "neuer artikel", "neue artikel",
                         "datenblatt", "stammdaten"],
    "Auftrag von PM": ["kannst du", "könntest du", "bitte erledige", "bitte prüfe", "bitte kümmere", "auftrag"],
    "Lieferant": ["liefertermin", "lieferung", "bestellung", "auftragsbestätigung", "teillieferung", "muster",
                  "anfrage", "rückfrage", "rueckfrage", "offerte", "reklamation"],
    "Info": ["newsletter", "abmelden", "veranstaltung", "zur info", "zur kenntnis", "fyi"],
}
DRINGEND = ["dringend", "asap", "sofort", "heute noch", "eilt", "umgehend", "priorität hoch", "wichtig"]
WOCHENTAGE = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4}


# -----------------------------------------------------------------------------
#  Text kürzen und entscheiden, ob die KI nötig ist
# -----------------------------------------------------------------------------

# Ab hier beginnt eine zitierte frühere Mail
ZITAT = re.compile(r"^\s*(-{2,}\s*(original|ursprüngliche|urspruengliche|weitergeleitete|forwarded)[^\n]*"
                   r"|(von|from)\s*:.*\n\s*(gesendet|sent|datum|date)\s*:"
                   r"|am .{5,80}schrieb.{0,80}:\s*$|on .{5,80}wrote:\s*$"
                   r"|_{10,})", re.IGNORECASE | re.MULTILINE)
# Ab hier beginnt Gruss/Signatur/Disclaimer
SCHLUSS = re.compile(r"^\s*(freundliche gr(ü|ue|u)(ss|ß)e|mit freundlichen gr(ü|ue|u)(ss|ß)en|beste gr(ü|ue|u)(ss|ß)e|"
                     r"liebe gr(ü|ue|u)(ss|ß)e|herzliche gr(ü|ue|u)(ss|ß)e|viele gr(ü|ue|u)(ss|ß)e|gruss|gr(ü|ue|u)(ss|ß)e|"
                     r"best regards|kind regards|regards|cordialement|meilleures salutations|"
                     r"diese (e-?mail|nachricht) (ist|enthält|kann) .{0,40}vertraulich|this (e-?mail|message) .{0,40}confidential)",
                     re.IGNORECASE | re.MULTILINE)
AUTOMAIL = re.compile(r"no-?reply|do-?not-?reply|donotreply|newsletter|mailer-daemon|postmaster|notification|"
                      r"benachrichtigung|mailchimp|marketing@|news@", re.IGNORECASE)
NEWSLETTER_TEXT = re.compile(r"\b(abmelden|abbestellen|unsubscribe|newsletter|im browser (an)?sehen|"
                             r"view (it )?in (your )?browser)\b", re.IGNORECASE)


def text_fuer_ki(text, max_zeichen=1500):
    """Nur der neue Teil der Mail: ohne zitierten Verlauf, Signatur und Disclaimer."""
    text = text or ""
    m = ZITAT.search(text)
    if m and m.start() > 40:
        text = text[:m.start()]
    m = SCHLUSS.search(text)
    if m and m.start() > 40:
        text = text[:m.start()]
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:max_zeichen]


def ist_automail(mail):
    return bool(AUTOMAIL.search(mail.absender or "")) or bool(NEWSLETTER_TEXT.search(mail.text[-1500:]))


def braucht_ki(mail):
    """(True/False, Grund). Spart die langsame KI bei Mails, die die Regeln sicher einordnen."""
    if ist_automail(mail):
        return False, "Newsletter/Automail"
    status = getattr(mail, "status", "offen")
    if status == "beantwortet":
        return False, "bereits beantwortet"
    if status == "weitergeleitet":
        return False, "bereits weitergeleitet"
    return True, ""


def kontext_text(mail, antwort_auszug=""):
    """Zusammenhang für die KI: Status im Verlauf, frühere Nachrichten, eigene Antwort."""
    teile = []
    status = getattr(mail, "status", "offen")
    if status != "offen":
        wann = ""
        gesendet = getattr(mail, "gesendet_danach", [])
        if gesendet and gesendet[-1].get("zeit"):
            wann = f" am {gesendet[-1]['zeit']:%d.%m. %H:%M}"
        elif getattr(mail, "beantwortet_am", None):
            wann = f" am {mail.beantwortet_am:%d.%m. %H:%M}"
        von = getattr(mail, "antwort_von", "")
        teile.append(f"Diese Mail wurde bereits {status}{wann}" + (f" (von {von})" if von and von != "dir" else "")
                     + ".")
    aeltere = getattr(mail, "aeltere", [])
    if aeltere:
        teile.append(f"Im selben Verlauf gibt es {len(aeltere)} ältere Nachricht(en), zuletzt von "
                     f"{aeltere[0].absender} am {aeltere[0].datum:%d.%m.}.")
    if antwort_auszug:
        teile.append(f"Meine letzte Antwort (Auszug): {antwort_auszug[:500]}")
    return "\n".join(teile)


# -----------------------------------------------------------------------------
#  Fristen
# -----------------------------------------------------------------------------

def frist_aus_text(text, bezug):
    """Erste Frist im Text: «bis 12.12.», «bis 12.12.2026», «bis morgen», «heute», «bis Freitag», «Ende Woche»."""
    t = text.lower()
    m = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", t)
    if m and re.search(r"(bis|spätestens|spaetestens|per|frist|deadline|am)\s*(zum\s*)?\D{0,12}" + re.escape(m.group(0)), t):
        jahr = int(m.group(3)) if m.group(3) else bezug.year
        jahr += 2000 if jahr < 100 else 0
        try:
            tag = dt.date(jahr, int(m.group(2)), int(m.group(1)))
            if not m.group(3) and tag < bezug.date() - dt.timedelta(days=30):
                tag = tag.replace(year=jahr + 1)
            return tag.isoformat()
        except ValueError:
            pass
    if re.search(r"\b(heute|heute noch|asap|sofort)\b", t):
        return bezug.date().isoformat()
    if re.search(r"\bbis morgen\b|\bmorgen\b", t):
        return (bezug.date() + dt.timedelta(days=1)).isoformat()
    m = re.search(r"\bbis (montag|dienstag|mittwoch|donnerstag|freitag)\b", t)
    if m:
        tage = (WOCHENTAGE[m.group(1)] - bezug.weekday()) % 7 or 7
        return (bezug.date() + dt.timedelta(days=tage)).isoformat()
    if re.search(r"ende (der )?woche", t):
        return (bezug.date() + dt.timedelta(days=(4 - bezug.weekday()) % 7)).isoformat()
    return None


FRIST_HINWEIS = re.compile(r"\b(bis|spätestens|spaetestens|frist|deadline|heute|morgen|ende (der )?woche|asap)\b",
                           re.IGNORECASE)


def fristen_der_mail(text, bezug):
    """Alle eindeutig erkennbaren Fristen der Mail (aus Sätzen mit «bis», «spätestens», «morgen» …)."""
    fristen = []
    for satz in re.split(r"(?<=[.!?])\s+|\n", text):
        if FRIST_HINWEIS.search(satz):
            f = frist_aus_text(satz, bezug)
            if f and f not in fristen:
                fristen.append(f)
    return fristen


def frist_waehlen(aufgabe_text, ki_frist, mail):
    """Frist für eine Aufgabe: aus dem Aufgabentext; sonst die einzige Frist der Mail; sonst die KI-Frist,
    aber nur wenn dieses Datum wirklich in der Mail steht (kleine Modelle rechnen Wochentage oft falsch)."""
    eigene = frist_aus_text(aufgabe_text, mail.datum)
    if eigene:
        return eigene
    fristen = fristen_der_mail(mail.text, mail.datum)
    if len(fristen) == 1:
        return fristen[0]
    ki = _gueltige_frist(ki_frist, mail.datum)
    if ki:
        tag = dt.date.fromisoformat(ki)
        if re.search(rf"\b0?{tag.day}\.0?{tag.month}\.", mail.text) or ki in fristen:
            return ki
    return None


def _gueltige_frist(frist, bezug):
    if not frist:
        return None
    try:
        tag = dt.date.fromisoformat(str(frist)[:10])
    except ValueError:
        return None
    # Fristen weit in der Vergangenheit oder Zukunft sind fast sicher falsch gelesen
    if not (bezug.date() - dt.timedelta(days=60) <= tag <= bezug.date() + dt.timedelta(days=400)):
        return None
    return tag.isoformat()


# -----------------------------------------------------------------------------
#  Einordnen
# -----------------------------------------------------------------------------

def einordnen_regeln(mail):
    t = f"{mail.betreff}\n{mail.text}".lower()
    punkte = {k: sum(t.count(w) for w in woerter) for k, woerter in REGEL_WOERTER.items()}
    kategorie = max(punkte, key=punkte.get) if max(punkte.values()) else "Info"
    if ist_automail(mail):
        kategorie = "Info"
    aufgaben = []
    for satz in re.split(r"(?<=[.!?])\s+|\n", mail.text):
        s = satz.strip()
        if kategorie != "Info" and 8 < len(s) < 300 and re.search(
                r"\b(bitte|kannst du|könntest du|könnten sie|bis \S+|benötige|brauche)\b", s, re.IGNORECASE):
            aufgaben.append({"text": s, "frist": frist_waehlen(s, None, mail), "auftraggeber": mail.absender})
    bald = any(a["frist"] and a["frist"] <= (mail.datum.date() + dt.timedelta(days=1)).isoformat() for a in aufgaben)
    prio = ("hoch" if any(w in t for w in DRINGEND) or kategorie == "WEP/Wareneingangsproblem" or bald
            else "niedrig" if kategorie == "Info" else "mittel")
    if getattr(mail, "status", "offen") != "offen":
        prio, aufgaben = "niedrig", []           # schon beantwortet/weitergeleitet: erledigt
    neu = text_fuer_ki(mail.text, 800) or mail.text
    erster = next((s.strip() for s in re.split(r"(?<=[.!?])\s+", neu) if len(s.strip()) > 20), mail.betreff)
    return {"kategorie": kategorie, "prio": prio, "zusammenfassung": erster[:200], "aufgaben": aufgaben[:5],
            "quelle": "Regeln", "ki": None}


def einordnen(mail, kontext=""):
    """Rückgabe: dict(kategorie, prio, zusammenfassung, aufgaben[{text, frist, auftraggeber}], quelle, ki)

    kontext: Zusammenhang aus kontext_text() (schon beantwortet, frühere Nachrichten, eigene Antwort)."""
    beispiele = lernen.mail_beispiele_prompt()
    schema = {
        "type": "object",
        "properties": {
            "kategorie": {"enum": list(KATEGORIEN)},
            "prio": {"enum": list(PRIOS)},
            "zusammenfassung": {"type": "string"},
            "aufgaben": {"type": "array", "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "frist": {"type": "string"},
                               "auftraggeber": {"type": "string"}},
                "required": ["text", "frist", "auftraggeber"]}},
        },
        "required": ["kategorie", "prio", "zusammenfassung", "aufgaben"],
    }
    kategorien = "\n".join(f"- {k}: {h}" for k, h in KATEGORIE_HILFE.items())
    prompt = (
        f"Ordne diese Mail ein.\n\nKategorien:\n{kategorien}\n\n"
        "Priorität: hoch = dringend/heute/Frist in 1–2 Tagen oder Problem im Wareneingang; mittel = normale "
        "Aufgabe; niedrig = nur Info.\n"
        "Zusammenfassung: 1–2 kurze Sätze auf Deutsch.\n"
        "Aufgaben: nur Dinge, um die mich die Mail ausdrücklich bittet. Kurz, beginnend mit einem Verb im "
        "Infinitiv, z.B. «Mengendifferenz mit Lieferant klären», «Erhalt der Preisliste bestätigen», "
        "«Mitteilen, ob Teillieferung gewünscht». Bei Kategorie Info: keine Aufgaben. "
        f"Frist als JJJJ-MM-TT, wenn in der Mail genannt (Mail vom {mail.datum:%d.%m.%Y}), sonst \"\". "
        "Auftraggeber = wer die Aufgabe gibt. Keine Aufgabe -> leere Liste.\n"
        + (f"\nSo wurde früher korrigiert (daran halten):\n{beispiele}\n" if beispiele else "")
        + (f"\nZusammenhang: {kontext}\nWenn schon beantwortet: nur Aufgaben, die danach noch offen sind.\n"
           if kontext else "")
        + f"\nMail:\nVon: {mail.absender}\nBetreff: {mail.betreff}\n\n{text_fuer_ki(mail.text) or mail.text[:1500]}"
    )
    try:
        erg, info = ki.json_anfrage("mail_einordnen", SYSTEM, prompt, schema)
    except ki.KiNichtVerfuegbar as fehler:
        regeln = einordnen_regeln(mail)
        regeln["ki"] = {"fehler": str(fehler)}
        return regeln
    kategorie = erg.get("kategorie") if erg.get("kategorie") in KATEGORIEN else "Info"
    aufgaben = []
    for a in erg.get("aufgaben", []) if kategorie != "Info" else []:
        text = (a.get("text") or "").strip().rstrip(".")
        if len(text) < 4:
            continue
        aufgaben.append({"text": text[0].upper() + text[1:], "frist": frist_waehlen(text, a.get("frist"), mail),
                         "auftraggeber": (a.get("auftraggeber") or mail.absender).strip()})
    return {"kategorie": kategorie,
            "prio": erg.get("prio") if erg.get("prio") in PRIOS else "mittel",
            "zusammenfassung": (erg.get("zusammenfassung") or "").strip(), "aufgaben": aufgaben[:6],
            "quelle": "KI", "ki": info}


# -----------------------------------------------------------------------------
#  Antwortentwurf
# -----------------------------------------------------------------------------

def antwort_entwurf(mail, kategorie, hinweis=""):
    """Entwurf einer Antwort (nur Text, wird nie gesendet). Rückgabe: (text, ki_info). Wirft KiNichtVerfuegbar."""
    beispiele = lernen.antwort_beispiele(kategorie)
    stil = "\n\n".join(f"Beispiel ({b['kategorie']}, Betreff «{b['betreff']}»):\n{b['entwurf']}" for b in beispiele)
    schema = {"type": "object", "properties": {"antwort": {"type": "string"}}, "required": ["antwort"]}
    prompt = (
        "Ich habe die folgende Mail ERHALTEN. Schreibe MEINE Antwort an den Absender: kurz, freundlich, "
        "professionell. Beantworte seine Fragen und Bitten (stelle sie nicht zurück). Schweizer Rechtschreibung "
        "(ss statt ß). Anrede: «Guten Tag Herr/Frau Nachname» bei Sie-Form, «Hallo Vorname» nur, wenn die Mail "
        "duzt; danach durchgehend dieselbe Form. Grussformel «Freundliche Grüsse», ohne Namen am Schluss. "
        "Wiederhole KEINE Sätze aus der erhaltenen Mail. "
        "Nichts versprechen oder erfinden, was weder in der Mail noch in meinem Hinweis steht; offene Punkte als "
        "[Platzhalter] markieren.\n"
        + (f"\nZusätzlicher Hinweis von mir: {hinweis}\n" if hinweis else "")
        + (f"\nSo schreibe ich normalerweise (Stil übernehmen, Inhalt nicht kopieren):\n{stil}\n" if stil else "")
        + f"\nMail:\nVon: {mail.absender}\nBetreff: {mail.betreff}\n\n{text_fuer_ki(mail.text, 2500) or mail.text[:2500]}"
    )
    erg, info = ki.json_anfrage("antwort_entwurf", SYSTEM.replace("Du ordnest Geschäftsmails ein.",
                                                                  "Du entwirfst Antworten auf Geschäftsmails."),
                                prompt, schema)
    return ohne_kopien((erg.get("antwort") or "").replace("ß", "ss").strip(), mail.text), info


def _saetze(text):
    return [s for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def ohne_kopien(entwurf, original, grenze=0.75):
    """Entfernt Sätze, die (fast) wörtlich aus der erhaltenen Mail kopiert sind – kleine Modelle tun das oft."""
    import difflib
    fliesstext = re.sub(r"(?<!\n)\n(?!\n)", " ", original)          # Zeilenumbrüche mitten im Satz
    quellen = [s.strip().lower() for s in _saetze(fliesstext) if len(s.strip()) > 25]
    zeilen = []
    for zeile in entwurf.split("\n"):
        behalten = [s for s in re.split(r"(?<=[.!?])\s+", zeile)
                    if len(s.strip()) <= 25 or not any(
                        difflib.SequenceMatcher(None, s.strip().lower(), q).ratio() >= grenze for q in quellen)]
        if zeile.strip() and not behalten:
            continue                    # ganze Zeile war eine Kopie
        zeilen.append(" ".join(behalten))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(zeilen)).strip()
