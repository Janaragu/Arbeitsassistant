"""
mail_logik.py – Mails einordnen, Aufgaben erkennen, Antwortentwürfe (ohne Oberfläche, ohne Outlook)

  einordnen()        Kategorie, Priorität, Zusammenfassung, Aufgaben mit Frist
                     -> lokale KI (kleines Modell) mit deinen Korrekturen als Beispiele, sonst Regeln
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
    "Lieferant": ["liefertermin", "lieferung", "bestellung", "auftragsbestätigung", "teillieferung"],
    "Info": ["newsletter", "abmelden", "veranstaltung", "zur info", "zur kenntnis", "fyi"],
}
DRINGEND = ["dringend", "asap", "sofort", "heute noch", "eilt", "umgehend", "priorität hoch", "wichtig"]
WOCHENTAGE = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4}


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
    aufgaben = []
    for satz in re.split(r"(?<=[.!?])\s+|\n", mail.text):
        s = satz.strip()
        if kategorie != "Info" and 8 < len(s) < 300 and re.search(
                r"\b(bitte|kannst du|könntest du|könnten sie|bis \S+|benötige|brauche)\b", s, re.IGNORECASE):
            aufgaben.append({"text": s, "frist": frist_waehlen(s, None, mail), "auftraggeber": mail.absender})
    bald = any(a["frist"] and a["frist"] <= (mail.datum.date() + dt.timedelta(days=1)).isoformat() for a in aufgaben)
    prio = ("hoch" if any(w in t for w in DRINGEND) or kategorie == "WEP/Wareneingangsproblem" or bald
            else "niedrig" if kategorie == "Info" else "mittel")
    erster = next((s.strip() for s in re.split(r"(?<=[.!?])\s+", mail.text) if len(s.strip()) > 20), mail.betreff)
    return {"kategorie": kategorie, "prio": prio, "zusammenfassung": erster[:200], "aufgaben": aufgaben[:5],
            "quelle": "Regeln", "ki": None}


def einordnen(mail):
    """Rückgabe: dict(kategorie, prio, zusammenfassung, aufgaben[{text, frist, auftraggeber}], quelle, ki)"""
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
        + f"\nMail:\nVon: {mail.absender}\nBetreff: {mail.betreff}\n\n{mail.text[:3000]}"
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
        + f"\nMail:\nVon: {mail.absender}\nBetreff: {mail.betreff}\n\n{mail.text[:3000]}"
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
