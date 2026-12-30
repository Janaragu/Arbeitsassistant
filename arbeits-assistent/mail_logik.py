"""
mail_logik.py – Mails einordnen, Aufgaben erkennen, Antwortentwürfe (ohne Oberfläche, ohne Outlook)

  einordnen()        liest den ganzen Mailverlauf (frühere Eingänge, eigene/Team-Antworten, neueste Mail) und
                     bestimmt Kategorie (WEP, Artikeleröffnung, Kundenanfrage …), Stand, wer am Zug ist,
                     Priorität und offene Aufgaben -> lokale KI mit deinen Korrekturen als Beispiele, sonst Regeln
  verlauf_fuer_ki()  baut den gekürzten Verlauf für die KI
  braucht_ki()       ob sich die KI lohnt (Newsletter, Automails, bereits beantwortete Mails: nur Regeln)
  text_fuer_ki()     Mailtext ohne zitierten Verlauf, Signatur und Disclaimer (kürzer = schneller)
  antwort_entwurf()  -> lokale KI (grosses Modell) mit deinen früheren Entwürfen als Stilvorlage
"""

import datetime as dt
import re

import ki
import lernen
import profil

# Reihenfolge = Auswahlliste. Neue Kategorien hinten anhängen, bestehende Namen nicht umbenennen
# (gespeicherte Einordnungen und gelernte Korrekturen verweisen darauf).
KATEGORIEN = ("WEP/Wareneingangsproblem", "Artikeleröffnung", "Preisliste", "Auftrag von PM", "Kundenanfrage",
              "Reklamation/Retoure", "Bestellung/Liefertermin", "Marketing/DayDeal", "Lieferant", "Info")
PRIOS = ("hoch", "mittel", "niedrig")
WER = ("ich", "andere", "erledigt")      # wer ist im Verlauf am Zug?
WER_TEXT = {"ich": "Du bist dran", "andere": "Wartet auf andere", "erledigt": "Erledigt"}

SYSTEM = ("Du bist Assistent eines Product Manager Assistants (Licht & Haustechnik) bei einem Schweizer "
          "Elektronik-Händler (Online-Shop, Deal-Seite DayDeal). Du liest Mailverläufe und ordnest sie ein. "
          "Schweizer Rechtschreibung (ss statt ß). Antworte ausschliesslich mit gültigem JSON. Erfinde nichts: "
          "nur Aufgaben und Fristen, die im Verlauf stehen.")

SYSTEM_ANTWORT = ("Du bist Assistent eines Product Manager Assistants (Licht & Haustechnik) bei einem Schweizer Elektronik-Händler (Online-Shop, "
                  "Deal-Seite DayDeal). Du entwirfst Antworten auf Geschäftsmails. Schweizer Rechtschreibung (ss statt ß). Antworte ausschliesslich "
                  "mit gültigem JSON. Erfinde nichts: nur, was im Verlauf, in den Anhängen oder im Hinweis steht.")

KATEGORIE_HILFE = {
    "WEP/Wareneingangsproblem": "Problem beim Wareneingang (WEP): Mengendifferenz, Lieferung fehlt, Ware beschädigt, "
                                "falscher Artikel, Lieferschein stimmt nicht",
    "Artikeleröffnung": "Neue Artikel anlegen/eröffnen, Datenblätter, Stammdaten, Bilder, Artikeltexte",
    "Preisliste": "Lieferant schickt neue Preise, Preisliste, Preiserhöhung, Konditionen",
    "Auftrag von PM": "Interner Auftrag vom Product Manager / Vorgesetzten an mich (z.B. Auswertung, Präsentation)",
    "Kundenanfrage": "Frage eines Kunden (oder vom Kundendienst weitergeleitet): Verfügbarkeit, technische Frage, "
                     "Kompatibilität, Offerte, Muster",
    "Reklamation/Retoure": "Kunde oder Kundendienst meldet defekten/falschen Artikel, Garantie, Ersatz, Rücksendung",
    "Bestellung/Liefertermin": "Bestellung beim Lieferanten, Auftragsbestätigung, Liefertermin, Verzug, Teillieferung",
    "Marketing/DayDeal": "Aktionen, DayDeal-Deals, Werbung, Banner, Newsletter-Platzierung, WKZ/Marketingbeiträge",
    "Lieferant": "Sonstige Korrespondenz mit Lieferanten (Rückfragen, Besuche, Kontaktdaten)",
    "Info": "Nur zur Information, Newsletter, Rundmail, keine Handlung nötig",
}

# Stichwörter für die Einordnung ohne KI (kleingeschrieben)
REGEL_WOERTER = {
    "WEP/Wareneingangsproblem": ["wareneingang", "wep", "mengendifferenz", "beschädigt", "beschaedigt",
                                 "fehlmenge", "lieferschein", "falsch geliefert", "unterlieferung", "überlieferung"],
    "Artikeleröffnung": ["artikeleröffnung", "artikeleroeffnung", "eröffnen", "neuer artikel", "neue artikel",
                         "datenblatt", "stammdaten", "artikeltext", "produktbilder"],
    "Preisliste": ["preisliste", "preiserhöhung", "preiserhoehung", "neue preise", "preisanpassung", "konditionen"],
    "Auftrag von PM": ["kannst du", "könntest du", "bitte erledige", "bitte prüfe", "bitte kümmere", "auftrag",
                       "präsentation", "auswertung"],
    "Kundenanfrage": ["kundenanfrage", "kunde fragt", "kundin fragt", "anfrage", "verfügbarkeit", "lieferbar",
                      "kompatibel", "offerte", "muster", "können sie mir", "haben sie"],
    "Reklamation/Retoure": ["reklamation", "defekt", "retoure", "rücksendung", "ruecksendung", "garantie",
                            "kaputt", "ersatzlieferung", "funktioniert nicht"],
    "Bestellung/Liefertermin": ["liefertermin", "lieferverzug", "verzögerung", "verschoben", "auftragsbestätigung",
                                "bestellung", "teillieferung", "rückstand", "liefertermine"],
    "Marketing/DayDeal": ["daydeal", "deal", "aktion", "banner", "werbung", "marketing", "wkz", "promotion"],
    "Lieferant": ["lieferant", "besuch", "rückfrage", "rueckfrage", "ansprechpartner"],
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


def _sauber(text):
    text = re.sub(r"[ \t]+", " ", text or "")
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def teilen(text):
    """(neuer Teil, zitierter früherer Verlauf). Signatur/Disclaimer werden vom neuen Teil abgeschnitten."""
    text = text or ""
    zitiert = ""
    m = ZITAT.search(text)
    if m and m.start() > 40:
        text, zitiert = text[:m.start()], text[m.start():]
    m = SCHLUSS.search(text)
    if m and m.start() > 40:
        text = text[:m.start()]
    return _sauber(text), _sauber(zitiert)


def text_fuer_ki(text, max_zeichen=1500):
    """Nur der neue Teil der Mail: ohne zitierten Verlauf, Signatur und Disclaimer."""
    return teilen(text)[0][:max_zeichen]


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


def kontext_text(mail):
    """Eine Zeile zum Stand: schon beantwortet/weitergeleitet (von wem, wann)?"""
    status = getattr(mail, "status", "offen")
    if status == "offen":
        return ""
    wann = ""
    gesendet = getattr(mail, "gesendet_danach", [])
    if gesendet and gesendet[-1].get("zeit"):
        wann = f" am {gesendet[-1]['zeit']:%d.%m. %H:%M}"
    elif getattr(mail, "beantwortet_am", None):
        wann = f" am {mail.beantwortet_am:%d.%m. %H:%M}"
    von = getattr(mail, "antwort_von", "")
    return f"Die neueste Nachricht wurde bereits {status}{wann}" + (f" (von {von})" if von and von != "dir" else "") + "."


def _gesendet_text(g):
    if "text" not in g:
        try:
            g["text"] = g["lader"]() if g.get("lader") else ""
        except Exception:  # noqa: BLE001 – gelöscht/verschoben
            g["text"] = ""
    return g["text"]


def verlauf_fuer_ki(mail, max_gesamt=2600, pro_nachricht=450, neueste=1200):
    """Der ganze Mailverlauf, chronologisch und gekürzt: frühere Eingänge, eigene/Team-Antworten, neueste Mail.

    Liest Mailtexte (bei Outlook im Thread der Seite aufrufen, nicht im Hintergrund-Thread).
    Fehlen frühere Nachrichten, dient der in der Mail zitierte Verlauf als Ersatz."""
    neu, zitiert = teilen(mail.text)
    eintraege = []                         # (zeit, text)
    for alt in getattr(mail, "aeltere", []):
        eintraege.append((alt.datum, f"[{alt.datum:%d.%m. %H:%M}] {alt.absender} schrieb:\n"
                                     f"{teilen(alt.text)[0][:pro_nachricht]}"))
    for g in getattr(mail, "gesendet_thema", []):
        wer = "Ich" if g.get("postfach") == "dir" else f"Team ({g.get('postfach')})"
        art = "leitete weiter" if g.get("weiterleitung") else "antwortete"
        eintraege.append((g["zeit"], f"[{g['zeit']:%d.%m. %H:%M}] {wer} {art}"
                                     + (f" an {g['an']}" if g.get("an") else "") + ":\n"
                                     + teilen(_gesendet_text(g))[0][:pro_nachricht]))
    eintraege.sort(key=lambda e: e[0])
    frueher = [e for e in eintraege if e[0] < mail.datum]
    spaeter = [e for e in eintraege if e[0] >= mail.datum]

    teile = []
    if frueher:
        teile.append("FRÜHERER VERLAUF:\n" + "\n\n".join(e[1] for e in frueher))
    elif zitiert:
        teile.append("FRÜHERER VERLAUF (in der Mail zitiert):\n" + zitiert[:900])
    teile.append(f"NEUESTE NACHRICHT [{mail.datum:%d.%m. %H:%M}] von {mail.absender}, Betreff «{mail.betreff}»:\n"
                 + (neu or mail.text)[:neueste])
    if spaeter:
        teile.append("DANACH:\n" + "\n\n".join(e[1] for e in spaeter))
    stand = kontext_text(mail)
    if stand:
        teile.append(stand)

    text = "\n\n".join(teile)
    while len(text) > max_gesamt and len(frueher) > 1:     # älteste Nachrichten zuerst weglassen
        frueher.pop(0)
        teile[0] = "FRÜHERER VERLAUF (gekürzt):\n" + "\n\n".join(e[1] for e in frueher)
        text = "\n\n".join(teile)
    return text[:max_gesamt + 600]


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
#  Stichwörter für den Kartentitel («Mail von X – Preisliste Lumina · Lieferverzug»)
# -----------------------------------------------------------------------------
_VORSILBEN = re.compile(r"^\s*((aw|wg|re|fw|fwd|tr|antw|sv|wtr|rif)\s*(\[\d+\])?\s*:\s*|\[[^\]]{1,20}\]\s*)+", re.I)
_FUELL = {"der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einer", "und", "oder", "für", "fuer",
          "von", "vom", "mit", "zu", "zum", "zur", "im", "in", "am", "an", "auf", "aus", "bei", "bis", "nach", "über",
          "ihre", "ihr", "unsere", "unser", "deine", "dein", "meine", "mein", "bitte", "info", "information",
          "anfrage", "betreff", "hallo", "guten", "tag", "the", "of", "and", "for", "to", "your", "our", "re", "nr",
          "ist", "sind", "wird", "wurde", "werden", "noch", "auch", "nicht", "kein", "keine", "neu", "neue", "neuer"}


def absender_name(absender):
    """«Muster, Ben <ben.muster@…>» -> «Ben Muster» (gleich wie in der Oberfläche)."""
    n = re.sub(r"<[^>]*(>|$)", "", absender or "").replace('"', "").replace("'", "").strip()
    if re.fullmatch(r"[^,@]+,\s*[^,@]+", n):
        nach, vor = n.split(",")
        n = f"{vor.strip()} {nach.strip()}"
    return n or "unbekannt"


_GRUSS = re.compile(r"^\s*(hallo|hoi|hi|guten (tag|morgen|abend)|liebe[rs]?|sehr geehrte[rs]?)\b[^,\n]*,?\s*", re.I)


def stichworte(betreff, text="", anzahl=3):
    """2–3 Stichwörter aus Betreff (und Anfang des Textes), ohne KI. Z.B. «AW: WEP 4711 – Mengendifferenz Lumina»
    -> ["WEP 4711", "Mengendifferenz Lumina"]."""
    b = _VORSILBEN.sub("", betreff or "").strip()
    teile = [x.strip(" .!?\"'«»") for x in re.split(r"\s[-–|/]\s|[:;,]\s*|\s{2,}", b) if x.strip(" .!?\"'«»")]
    ergebnis = []
    for teil in teile:
        woerter = [w for w in teil.split() if w.lower().strip(".,") not in _FUELL]
        if not woerter:
            continue
        wichtig = [w for w in woerter if w[:1].isupper() or any(c.isdigit() for c in w)]
        if not wichtig and ergebnis:              # Teil ohne Nomen/Nummer (z.B. «bitte beachten»): weglassen
            continue
        if len(woerter) > 3:                      # langer Teil: nur Nomen (gross) und Nummern behalten
            woerter = wichtig[:3] or woerter[:3]
        if all(w.isdigit() and len(w) < 4 for w in woerter):   # nur «4» o.ä. sagt nichts
            continue
        kurz = " ".join(woerter)
        if kurz.lower() not in (e.lower() for e in ergebnis):
            ergebnis.append(kurz[:40])
        if len(ergebnis) >= anzahl:
            break
    if not ergebnis and text:                     # ohne Betreff: Nomen aus dem ersten Satz
        ohne_gruss = _GRUSS.sub("", text)
        satz = next((s for s in re.split(r"(?<=[.!?])\s+|\n", ohne_gruss) if len(s.strip()) > 15), "")
        nomen = [w.strip(".,:;!?") for w in satz.split() if w[:1].isupper() and w.lower().strip(".,:;!?") not in _FUELL]
        ergebnis = [" ".join(nomen[:3])] if nomen else []
    return ergebnis


# -----------------------------------------------------------------------------
#  Einordnen
# -----------------------------------------------------------------------------

def _kategorie_regeln(text):
    t = text.lower()
    punkte = {k: sum(len(re.findall(rf"\b{re.escape(w)}", t)) for w in woerter) for k, woerter in REGEL_WOERTER.items()}
    return max(punkte, key=punkte.get) if max(punkte.values()) else None


def einordnen_regeln(mail):
    """Schnelle Einordnung ohne KI. Schaut zuerst auf Betreff und neuen Teil der Mail, nicht auf Zitate."""
    neu, zitiert = teilen(mail.text)
    neu = neu or mail.text
    kategorie = (_kategorie_regeln(f"{mail.betreff}\n{neu}") or _kategorie_regeln(zitiert) or "Info")
    if ist_automail(mail):
        kategorie = "Info"
    aufgaben = []
    for satz in re.split(r"(?<=[.!?])\s+|\n", neu):
        s = satz.strip()
        if kategorie != "Info" and 8 < len(s) < 300 and re.search(
                r"\b(bitte|kannst du|könntest du|könnten sie|können sie|bis \S+|benötige|brauche)\b", s, re.IGNORECASE):
            aufgaben.append({"text": s, "frist": frist_waehlen(s, None, mail), "auftraggeber": mail.absender})
    bald = any(a["frist"] and a["frist"] <= (mail.datum.date() + dt.timedelta(days=1)).isoformat() for a in aufgaben)
    t = f"{mail.betreff}\n{neu}".lower()
    prio = ("hoch" if any(w in t for w in DRINGEND) or kategorie == "WEP/Wareneingangsproblem" or bald
            else "niedrig" if kategorie == "Info" else "mittel")
    wer = "erledigt" if kategorie == "Info" else "ich"
    if getattr(mail, "status", "offen") != "offen":
        prio, aufgaben, wer = "niedrig", [], "andere"     # schon beantwortet/weitergeleitet
    erster = next((s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", _GRUSS.sub("", neu)) if len(s.strip()) > 20), mail.betreff)
    return {"kategorie": kategorie, "prio": prio, "zusammenfassung": erster[:200], "aufgaben": aufgaben[:5],
            "wer": wer, "quelle": "Regeln", "ki": None, "stichworte": stichworte(mail.betreff, neu)}


def einordnen(mail, verlauf=""):
    """Ordnet einen Mailverlauf ein. Rückgabe: dict(kategorie, prio, zusammenfassung (= Stand), wer
    (ich/andere/erledigt), aufgaben[{text, frist, auftraggeber}], quelle, ki)

    verlauf: Text aus verlauf_fuer_ki() (im Seiten-Thread gelesen). Leer: nur die Mail selbst."""
    beispiele = lernen.mail_beispiele_prompt()
    schema = {
        "type": "object",
        "properties": {
            "kategorie": {"enum": list(KATEGORIEN)},
            "prio": {"enum": list(PRIOS)},
            "zusammenfassung": {"type": "string"},
            "stichworte": {"type": "array", "items": {"type": "string"}},
            "wer": {"enum": list(WER)},
            "aufgaben": {"type": "array", "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "frist": {"type": "string"},
                               "auftraggeber": {"type": "string"}},
                "required": ["text", "frist", "auftraggeber"]}},
        },
        "required": ["kategorie", "zusammenfassung", "wer", "prio", "aufgaben"],
    }
    kategorien = "\n".join(f"- {k}: {h}" for k, h in KATEGORIE_HILFE.items())
    verlauf = verlauf or (f"NEUESTE NACHRICHT [{mail.datum:%d.%m. %H:%M}] von {mail.absender}, "
                          f"Betreff «{mail.betreff}»:\n{text_fuer_ki(mail.text) or mail.text[:1500]}")
    prompt = (
        "Lies den ganzen Mailverlauf (chronologisch) und ordne ihn ein. Entscheidend ist, worum es im Verlauf "
        "geht und was NACH der letzten Nachricht noch von mir erwartet wird.\n\n"
        f"Kategorien (nach dem Thema des Verlaufs):\n{kategorien}\n\n"
        "zusammenfassung: Stand des Verlaufs in 1–2 kurzen Sätzen (worum geht es, was ist der letzte Stand).\n"
        "stichworte: 2–3 kurze Stichwörter zum Inhalt für einen Titel, je 1–3 Wörter, z.B. «Preisliste Lumina», "
        "«Lieferverzug», «WEP 4711», «DayDeal-Texte».\n"
        "wer: «ich» = ich muss etwas tun oder antworten; «andere» = ich habe schon geantwortet/gehandelt und "
        "warte auf andere; «erledigt» = nichts mehr offen oder reine Info.\n"
        "prio: hoch = dringend/heute/Frist in 1–2 Tagen oder Problem im Wareneingang; mittel = normale "
        "Aufgabe; niedrig = Info oder ich warte nur.\n"
        "aufgaben: nur Dinge, die nach dem letzten Stand noch ICH erledigen muss (nicht schon Beantwortetes). "
        "Kurz, mit Verb im Infinitiv, z.B. «Mengendifferenz mit Lieferant klären», «Kunde Verfügbarkeit "
        "mitteilen», «Artikel eröffnen». Bei wer = andere/erledigt meist keine. "
        f"Frist als JJJJ-MM-TT, wenn genannt (neueste Nachricht vom {mail.datum:%d.%m.%Y}), sonst \"\". "
        "Auftraggeber = wer die Aufgabe gibt.\n"
        + (f"\nSo wurde früher korrigiert (daran halten):\n{beispiele}\n" if beispiele else "")
        + f"\nMailverlauf:\n{verlauf}"
    )
    try:
        erg, info = ki.json_anfrage("mail_einordnen", SYSTEM, prompt, schema)
    except ki.KiNichtVerfuegbar as fehler:
        regeln = einordnen_regeln(mail)
        regeln["ki"] = {"fehler": str(fehler)}
        return regeln
    kategorie = erg.get("kategorie") if erg.get("kategorie") in KATEGORIEN else "Info"
    wer = erg.get("wer") if erg.get("wer") in WER else ("erledigt" if kategorie == "Info" else "ich")
    aufgaben = []
    for a in erg.get("aufgaben", []) if kategorie != "Info" else []:
        text = (a.get("text") or "").strip().rstrip(".")
        if len(text) < 4:
            continue
        aufgaben.append({"text": text[0].upper() + text[1:], "frist": frist_waehlen(text, a.get("frist"), mail),
                         "auftraggeber": (a.get("auftraggeber") or mail.absender).strip()})
    return {"kategorie": kategorie,
            "prio": erg.get("prio") if erg.get("prio") in PRIOS else "mittel",
            "zusammenfassung": (erg.get("zusammenfassung") or "").strip(), "wer": wer, "aufgaben": aufgaben[:6],
            "stichworte": [s.strip()[:40] for s in (erg.get("stichworte") or []) if str(s).strip()][:3]
            or stichworte(mail.betreff),
            "quelle": "KI (ganzer Verlauf)" if "FRÜHERER" in verlauf or "DANACH" in verlauf else "KI",
            "ki": info}


# -----------------------------------------------------------------------------
#  Antwortentwurf
# -----------------------------------------------------------------------------

def _gemerktes(mail):
    """Was im Gedächtnis zu dieser Mail passt («Lumina gibt 2 % Skonto»), als Zusatz für den Prompt."""
    import gedaechtnis
    neu, _ = teilen(mail.text or "")
    text = gedaechtnis.fuer_ki(f"{mail.absender}\n{mail.betreff}\n{neu[:3000]}")
    return f"\n{text}\n" if text else ""


def antwort_entwurf(mail, kategorie, hinweis=""):
    """Entwurf einer Antwort (nur Text, wird nie gesendet). Rückgabe: (text, ki_info). Wirft KiNichtVerfuegbar."""
    beispiele = lernen.antwort_beispiele(kategorie)
    stil = "\n\n".join(f"Beispiel ({b['kategorie']}, Betreff «{b['betreff']}»):\n{b['entwurf']}" for b in beispiele)
    schema = {"type": "object", "properties": {"antwort": {"type": "string"}}, "required": ["antwort"]}
    prompt = (
        "Ich habe die folgende Mail ERHALTEN. Schreibe MEINE Antwort an den Absender: kurz, freundlich, "
        "professionell. Beantworte seine Fragen und Bitten (stelle sie nicht zurück). Schweizer Rechtschreibung "
        "(ss statt ß). Anrede: «Guten Tag Herr/Frau Nachname» bei Sie-Form, «Hallo Vorname» nur, wenn die Mail "
        f"duzt; danach durchgehend dieselbe Form. Grussformel «{profil.grussformel() or 'Freundliche Grüsse'}», ohne Namen am Schluss. "
        "Wiederhole KEINE Sätze aus der erhaltenen Mail. "
        "Nichts versprechen oder erfinden, was weder in der Mail noch in meinem Hinweis steht; offene Punkte als "
        "[Platzhalter] markieren.\n"
        + (f"\nZusätzlicher Hinweis von mir: {hinweis}\n" if hinweis else "")
        + (f"\nSo schreibe ich normalerweise (Stil übernehmen, Inhalt nicht kopieren):\n{stil}\n" if stil else "")
        + _gemerktes(mail)
        + f"\nMail:\nVon: {mail.absender}\nBetreff: {mail.betreff}\n\n{text_fuer_ki(mail.text, 2500) or mail.text[:2500]}"
    )
    erg, info = ki.json_anfrage("antwort_entwurf", SYSTEM_ANTWORT,
                                prompt, schema)
    return ohne_kopien((erg.get("antwort") or "").replace("ß", "ss").strip(), mail.text), info


ARTEN = ("antworten", "allen_antworten", "weiterleiten")


def stil_beispiele(texte, anzahl=3, laenge=650):
    """Echte Mails als Stil-Vorbild: nur der neue Teil (ohne zitierten Verlauf), gekürzt, keine Einzeiler."""
    beispiele = []
    for t in texte:
        neu, _ = teilen(t or "")
        neu = re.sub(r"\n{3,}", "\n\n", neu).strip()
        if len(neu) < 30:              # auch kurze Mails zeigen den Stil (z.B. knappe PM-Aufträge)
            continue
        beispiele.append(neu[:laenge] + ("…" if len(neu) > laenge else ""))
        if len(beispiele) >= anzahl:
            break
    return beispiele


def antwort_vorschlaege(mail, kategorie, verlauf="", hinweis="", stil_texte=None, stil_name=""):
    """2–3 Antwort-Vorschläge mit Blick auf den ganzen Verlauf (nur Text, nie gesendet).

    Jeder Vorschlag: {art: antworten|allen_antworten|weiterleiten, titel, an, text}.
    «weiterleiten» nur, wenn die Mail eigentlich zu jemand anderem gehört (z.B. zum PM oder zur Logistik).
    Rückgabe: (vorschlaege, ki_info). Wirft KiNichtVerfuegbar."""
    beispiele = lernen.antwort_beispiele(kategorie)
    stil = "\n\n".join(f"Beispiel ({b['kategorie']}, Betreff «{b['betreff']}»):\n{b['entwurf']}" for b in beispiele)
    echte = stil_beispiele(stil_texte or [])
    if echte:
        wer = stil_name or "ich"
        stil = (f"So schreibt {wer} wirklich (echte Mails). Übernimm Ton, Anrede, Satzlänge, Direktheit und typische "
                f"Formulierungen – den Inhalt NICHT kopieren:\n\n"
                + "\n\n---\n\n".join(echte) + (f"\n\nWeitere Beispiele:\n{stil}" if stil else ""))
    schema = {"type": "object", "properties": {"vorschlaege": {"type": "array", "minItems": 1, "maxItems": 3, "items": {
        "type": "object", "properties": {
            "art": {"enum": list(ARTEN)},
            "titel": {"type": "string"},
            "an": {"type": "string"},
            "text": {"type": "string"}},
        "required": ["art", "titel", "text"]}}}, "required": ["vorschlaege"]}
    verlauf = verlauf or (f"NEUESTE NACHRICHT von {mail.absender}:\n" + (text_fuer_ki(mail.text, 2200) or mail.text[:2200]))
    prompt = (
        f"Ich bin {profil.rolle()} (Licht & Haustechnik) und muss auf diese Mail reagieren. Lies den GANZEN "
        "Verlauf und verstehe, worum es geht, was schon besprochen wurde und was jetzt von mir erwartet wird.\n"
        "Schlage 2 bis 3 unterschiedliche, sinnvolle Reaktionen vor, z.B. zusagen/bestätigen, eine gezielte Rückfrage, "
        "oder – nur wenn die Sache eigentlich jemand anderen betrifft – weiterleiten (dann in «an» an wen, z.B. den "
        "zuständigen PM, und im Text eine kurze Notiz an diese Person). Keine Standardfloskeln, sondern konkret auf "
        "den Inhalt eingehen; offene Angaben als [Platzhalter]. Nichts erfinden, nichts versprechen, was nicht im "
        "Verlauf oder in meinem Hinweis steht. Schweizer Rechtschreibung (ss statt ß). "
        + ("Anrede (Sie/Du) wie im Verlauf; Begrüssung, Grussformel und Ton wie in den Stil-Vorbildern unten. "
           if echte and not profil.grussformel() else f"Anrede wie im Verlauf (Sie/Du); Grussformel «{profil.grussformel() or 'Freundliche Grüsse'}», ohne Namen. ")
        + "«titel» = 1–3 Wörter, was der Vorschlag macht. "
        "«allen_antworten» nur, wenn weitere Personen beteiligt sind und informiert sein sollten.\n"
        + (f"\nHinweis von mir: {hinweis}\n" if hinweis else "")
        + _gemerktes(mail)
        + (f"\n{stil}\n" if echte else
           f"\nSo schreibe ich normalerweise (Stil übernehmen, Inhalt nicht kopieren):\n{stil}\n" if stil else "")
        + f"\nBetreff: {mail.betreff}\n\n{verlauf}"
    )
    erg, info = ki.json_anfrage("antwort_entwurf", SYSTEM_ANTWORT,
                                prompt, schema)
    vorschlaege = []
    for v in (erg.get("vorschlaege") or [])[:3]:
        text = ohne_kopien((v.get("text") or "").replace("ß", "ss").strip(), mail.text)
        if text:
            vorschlaege.append({"art": v.get("art") if v.get("art") in ARTEN else "antworten",
                                "titel": (v.get("titel") or "Vorschlag").strip()[:40],
                                "an": (v.get("an") or "").strip()[:80], "text": text})
    return vorschlaege, info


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
