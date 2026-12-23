"""
pendenzen.py – eingeordnete Mails und erkannte Aufgaben (lokal in daten/gelernt.sqlite)

Gespeichert wird pro Mail nur: Mail-ID, Betreff, Absender, Datum, Kategorie, Priorität.
Pro Aufgabe: Text, Frist, Auftraggeber, PM, Quelle (Mail/MPT/eigene), Kachel (optional), Priorität, erledigt.
Kein Mailtext, keine Zusammenfassung.

Jede Aufgabe gehört zu einem PM: automatisch über Auftraggeber/Absender (Namen und Kurzformen der PMs)
oder über eine gelernte Zuordnung «Absender -> PM» (einmal von Hand zugeordnet, danach automatisch).

Für «Was steht an» kommt jede Aufgabe in eine Kachel (Mails beantworten, Artikel eröffnen, WEP, MPT …):
aus der Mail-Kategorie, der Quelle oder Stichworten im Text; von Hand geändert gilt die eigene Wahl.
"""

import re

import csv
import datetime as dt
import io
import json
from contextlib import closing

import lernen

SCHEMA = """
CREATE TABLE IF NOT EXISTS mails (
    id TEXT PRIMARY KEY, betreff TEXT, absender TEXT, datum TEXT, kategorie TEXT, prio TEXT, eingeordnet TEXT);
CREATE TABLE IF NOT EXISTS zustaendigkeiten (
    id INTEGER PRIMARY KEY, code TEXT, pm_kurz TEXT, hersteller_id TEXT, artikel INTEGER,
    hersteller TEXT, shop TEXT, kategorie TEXT);
CREATE TABLE IF NOT EXISTS aufgaben (
    id INTEGER PRIMARY KEY, mail_id TEXT, text TEXT NOT NULL, frist TEXT, auftraggeber TEXT, prio TEXT,
    erledigt INTEGER DEFAULT 0, erstellt TEXT);
"""

GRUPPEN = ("Überfällig", "Heute", "Morgen", "Diese Woche", "Später", "Ohne Frist")
QUELLEN = {"mail": "Mail", "mpt": "MPT", "manuell": "Eigene"}
NACHTRAEGE = (("aufgaben", "pm", "TEXT"), ("aufgaben", "quelle", "TEXT DEFAULT 'mail'"), ("aufgaben", "ref", "TEXT"),
              ("mails", "store_id", "TEXT"), ("aufgaben", "bereich", "TEXT"),
              ("mails", "absender_adresse", "TEXT"), ("mails", "wer", "TEXT"),
              ("aufgaben", "erinnern", "TEXT"), ("aufgaben", "erinnert", "INTEGER DEFAULT 0"),
              ("mails", "stichworte", "TEXT"), ("aufgaben", "details", "TEXT"))

# Kacheln in «Was steht an» – Reihenfolge = Reihenfolge bei gleicher Dringlichkeit
KACHELN = ("Mails beantworten", "Artikel eröffnen", "Preise einlesen / ändern", "WEP", "MPT", "Marketing / DayDeal",
           "Reklamation", "Bestellung", "Präsentation", "Aufträge", "Eigene")
KACHEL_VON_KATEGORIE = {
    "WEP/Wareneingangsproblem": "WEP", "Artikeleröffnung": "Artikel eröffnen", "Preisliste": "Preise einlesen / ändern",
    "Marketing/DayDeal": "Marketing / DayDeal", "Reklamation/Retoure": "Reklamation",
    "Bestellung/Liefertermin": "Bestellung", "Auftrag von PM": "Aufträge",
}
KACHEL_WOERTER = (   # Stichworte im Aufgabentext (für Aufträge, eigene Einträge und künftige Tools)
    ("WEP", r"\bwep\b|wareneingang"),
    ("Artikel eröffnen", r"artikel\w*\s*(er)?öffn|eröffn\w*\s+artikel|neuanlage|artikelanlage"),
    ("Preise einlesen / ändern", r"preis"),
    ("Präsentation", r"präsentation|powerpoint|\bpptx?\b|folien|jahresgespräch"),
    ("Marketing / DayDeal", r"marketing|daydeal|\bdd\b|newsletter|aktion"),
    ("Reklamation", r"reklamation|retoure|defekt"),
    ("Bestellung", r"bestell|liefertermin"),
    ("MPT", r"\bmpt\b"),
)


def kachel_fuer(a):
    """In welche Kachel gehört die Aufgabe? Von Hand gewählt > Quelle > Mail-Kategorie > Stichworte."""
    if a.get("bereich") in KACHELN:
        return a["bereich"]
    quelle = a.get("quelle") or "mail"
    if quelle == "mpt":
        return "MPT"
    kategorie = a.get("kategorie") or ""
    if quelle == "mail" and kategorie in KACHEL_VON_KATEGORIE and kategorie != "Auftrag von PM":
        return KACHEL_VON_KATEGORIE[kategorie]
    text = (a.get("text") or "").lower()
    for kachel, muster in KACHEL_WOERTER:
        if re.search(muster, text):
            return kachel
    if quelle == "mail":
        return "Aufträge" if kategorie == "Auftrag von PM" else "Mails beantworten"
    return "Eigene" if quelle == "manuell" else _quelle_name(quelle)


def _quelle_name(quelle):
    """Künftige Tools bekommen automatisch eine eigene Kachel mit ihrem Namen."""
    return QUELLEN.get(quelle, quelle.upper())


def _verbindung():
    con = lernen._verbindung()
    con.executescript(SCHEMA)
    for tabelle, spalte, typ in NACHTRAEGE:        # ältere Datenbanken ergänzen
        if spalte not in {z["name"] for z in con.execute(f"PRAGMA table_info({tabelle})")}:
            con.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} {typ}")
    return con


# -----------------------------------------------------------------------------
#  PMs und Zuordnung
# -----------------------------------------------------------------------------

def pms():
    """[{"name", "kurz": [Kurzformen/Mailnamen]}] in der gespeicherten Reihenfolge."""
    try:
        return json.loads(lernen.wert("pms") or "[]")
    except ValueError:
        return []


def pms_setzen(liste):
    sauber = [{"name": p["name"].strip(), "kurz": [k.strip() for k in p.get("kurz", []) if k.strip()]}
              for p in liste if p.get("name", "").strip()]
    lernen.wert_setzen("pms", json.dumps(sauber, ensure_ascii=False))
    import zustaendigkeit                       # Kürzel könnten sich geändert haben
    zustaendigkeit._index.cache_clear()


def _zuordnungen():
    try:
        return json.loads(lernen.wert("absender_pm") or "{}")
    except ValueError:
        return {}


def _passt(name, pm):
    """Passt ein Name (z.B. «Kneuss Thomas», «thomas.kneuss@…») zu einem PM?"""
    n = (name or "").lower()
    if not n:
        return False
    for form in [pm["name"], *pm.get("kurz", [])]:
        teile = [t for t in form.lower().replace(".", " ").split() if len(t) > 1]
        # kurze Teile (z.B. Kürzel «TKN») nur als ganzes Wort, sonst passt «an» auch in «Johann»
        if teile and all(t in n if len(t) >= 5 else re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", n)
                         for t in teile):
            return True
    return False


def pm_fuer(*namen, texte=()):
    """PM zu Auftraggeber/Absender: zuerst Namen der PMs, dann gelernte Zuordnung, dann deine Hersteller-Liste
    (Hersteller im Absender, in der Adresse oder in texte, z.B. dem Betreff). Sonst None."""
    liste = pms()
    for name in namen:
        for pm in liste:
            if _passt(name, pm):
                return pm["name"]
    gelernt = _zuordnungen()
    gueltig = {p["name"] for p in liste}
    for name in namen:
        pm = gelernt.get((name or "").strip().lower())
        if pm in gueltig:
            return pm
    import zustaendigkeit
    pm, _ = zustaendigkeit.pm_fuer_text(*namen, *texte)
    return pm


def pm_lernen(absender, pm):
    """Merkt sich «Absender -> PM» (z.B. Lieferant Lumina gehört zu PM X)."""
    if not absender:
        return
    z = _zuordnungen()
    if pm:
        z[absender.strip().lower()] = pm
    else:
        z.pop(absender.strip().lower(), None)
    lernen.wert_setzen("absender_pm", json.dumps(z, ensure_ascii=False))


def aufgabe_pm_setzen(aufgabe_id, pm, lernen_von=None):
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE aufgaben SET pm=? WHERE id=?", (pm, aufgabe_id))
    if lernen_von:
        pm_lernen(lernen_von, pm)


def aufgabe_bereich_setzen(aufgabe_id, bereich):
    """Kachel von Hand festlegen (None = wieder automatisch)."""
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE aufgaben SET bereich=? WHERE id=?", (bereich, aufgabe_id))


def aufgabe_neu(text, frist=None, pm=None, prio="mittel", quelle="manuell", ref=None, auftraggeber="", bereich=None,
                erinnern=None, details=None):
    """details: kleine Zusatzangaben für die Anzeige (z.B. MPT: Name, Budget, Status, Aktionsdaten)."""
    jetzt = dt.datetime.now().isoformat(timespec="seconds")
    with closing(_verbindung()) as con, con:
        cur = con.execute("INSERT INTO aufgaben (mail_id, text, frist, auftraggeber, prio, erstellt, pm, quelle, ref, "
                          "bereich, erinnern, details) VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (text.strip()[:300], frist or None, auftraggeber[:120], prio, jetzt, pm, quelle, ref,
                           bereich, erinnern or None, json.dumps(details, ensure_ascii=False) if details else None))
        return cur.lastrowid


def aufgabe_per_ref(ref):
    """Aufgabe mit dieser Referenz (z.B. MPT-Eintrag), offen oder erledigt – sonst None."""
    with closing(_verbindung()) as con:
        z = con.execute("SELECT * FROM aufgaben WHERE ref=? ORDER BY id DESC", (ref,)).fetchone()
    return dict(z) if z else None


def aufgabe_mpt_gleich(text, frist):
    """Offene MPT-Aufgabe mit gleichem Text und gleicher Frist (falls die Referenz sich geändert hat)."""
    with closing(_verbindung()) as con:
        z = con.execute("SELECT * FROM aufgaben WHERE quelle='mpt' AND erledigt=0 AND text=? AND frist=? "
                        "ORDER BY id DESC", (text.strip()[:300], frist)).fetchone()
    return dict(z) if z else None


def aufgabe_aktualisieren(aufgabe_id, text, frist, erinnern, pm=None, ref=None, details=None):
    """Bestehende Aufgabe neu einlesen (z.B. MPT-Frist hat sich geändert); ein von Hand gesetzter PM bleibt."""
    with closing(_verbindung()) as con, con:
        alt = con.execute("SELECT frist, erinnern FROM aufgaben WHERE id=?", (aufgabe_id,)).fetchone()
        neu_erinnern = alt and (alt["erinnern"] or "") != (erinnern or "")
        con.execute("UPDATE aufgaben SET text=?, frist=?, erinnern=?, pm=COALESCE(pm, ?), ref=COALESCE(?, ref), "
                    "details=COALESCE(?, details)" + (", erinnert=0" if neu_erinnern else "") + " WHERE id=?",
                    (text.strip()[:300], frist or None, erinnern or None, pm, ref,
                     json.dumps(details, ensure_ascii=False) if details else None, aufgabe_id))


def faellige_erinnerungen(heute=None):
    """Offene Aufgaben, deren Erinnerungstag erreicht ist und die noch nicht gemeldet wurden."""
    heute = (heute or dt.date.today()).isoformat()
    with closing(_verbindung()) as con:
        return [dict(z) for z in con.execute(
            "SELECT * FROM aufgaben WHERE erledigt=0 AND erinnern IS NOT NULL AND erinnern<=? AND "
            "COALESCE(erinnert, 0)=0 ORDER BY frist", (heute,))]


def als_erinnert(ids):
    with closing(_verbindung()) as con, con:
        con.executemany("UPDATE aufgaben SET erinnert=1 WHERE id=?", [(i,) for i in ids])


def mail_bekannt(mail_id):
    with closing(_verbindung()) as con:
        z = con.execute("SELECT * FROM mails WHERE id=?", (mail_id,)).fetchone()
    return dict(z) if z else None


def mail_speichern(mail, kategorie, prio, aufgaben, wer=None, stichworte=None):
    """Speichert die Einordnung und ersetzt die (offenen) Aufgaben dieser Mail.
    stichworte: 2–3 Stichwörter für den Titel («Mail von X – …»), kein Mailtext."""
    jetzt = dt.datetime.now().isoformat(timespec="seconds")
    with closing(_verbindung()) as con, con:
        adresse = (getattr(mail, "absender_adresse", "") or "")[:160]
        con.execute("INSERT OR REPLACE INTO mails (id, betreff, absender, datum, kategorie, prio, eingeordnet, "
                    "store_id, absender_adresse, wer, stichworte) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (mail.id, mail.betreff[:200], mail.absender[:120], mail.datum.isoformat(timespec="minutes"),
                     kategorie, prio, jetzt, getattr(mail, "store_id", "") or "", adresse, wer,
                     json.dumps([str(s)[:40] for s in (stichworte or [])][:3], ensure_ascii=False) or None))
        # von Hand gesetzte PMs und Kacheln der bisherigen offenen Aufgaben behalten
        bisher = {z["text"]: (z["pm"], z["bereich"]) for z in con.execute(
            "SELECT text, pm, bereich FROM aufgaben WHERE mail_id=? AND erledigt=0", (mail.id,))}
        con.execute("DELETE FROM aufgaben WHERE mail_id=? AND erledigt=0", (mail.id,))
        for a in aufgaben:
            auftraggeber = (a.get("auftraggeber") or mail.absender)[:120]
            alt_pm, alt_bereich = bisher.get(a["text"][:300], (None, None))
            pm = alt_pm or pm_fuer(auftraggeber, mail.absender, texte=(adresse, mail.betreff))
            con.execute("INSERT INTO aufgaben (mail_id, text, frist, auftraggeber, prio, erstellt, pm, quelle, "
                        "bereich) VALUES (?, ?, ?, ?, ?, ?, ?, 'mail', ?)",
                        (mail.id, a["text"][:300], a.get("frist") or None, auftraggeber, prio, jetzt, pm,
                         alt_bereich))


def einordnung_aendern(mail_id, kategorie, prio):
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE mails SET kategorie=?, prio=? WHERE id=?", (kategorie, prio, mail_id))
        con.execute("UPDATE aufgaben SET prio=? WHERE mail_id=? AND erledigt=0", (prio, mail_id))


def aufgaben_der_mail(mail_id):
    with closing(_verbindung()) as con:
        return [dict(z) for z in con.execute("SELECT * FROM aufgaben WHERE mail_id=? ORDER BY id", (mail_id,))]


def aufgabe_loeschen(aufgabe_id):
    with closing(_verbindung()) as con, con:
        con.execute("DELETE FROM aufgaben WHERE id=?", (aufgabe_id,))


def aufgabe_erledigt(aufgabe_id, erledigt=True):
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE aufgaben SET erledigt=? WHERE id=?", (int(erledigt), aufgabe_id))


def gruppe(frist, heute=None):
    heute = heute or dt.date.today()
    if not frist:
        return "Ohne Frist"
    tag = dt.date.fromisoformat(frist[:10])
    if tag < heute:
        return "Überfällig"
    if tag == heute:
        return "Heute"
    if tag == heute + dt.timedelta(days=1):
        return "Morgen"
    if tag <= heute + dt.timedelta(days=6 - heute.weekday()):
        return "Diese Woche"
    return "Später"


PRIO_RANG = {"hoch": 0, "mittel": 1, "niedrig": 2}


def offene_aufgaben(heute=None):
    """Offene Aufgaben mit Gruppe (Dringlichkeit) und PM, sortiert nach Gruppe, Frist, Priorität."""
    with closing(_verbindung()) as con:
        zeilen = [dict(z) for z in con.execute(
            "SELECT a.*, m.betreff, m.absender, m.datum, m.kategorie, m.store_id, m.absender_adresse, "
            "m.stichworte FROM aufgaben a "
            "LEFT JOIN mails m ON m.id = a.mail_id WHERE a.erledigt=0")]
    gueltig = {p["name"] for p in pms()}
    for z in zeilen:
        z["gruppe"] = gruppe(z["frist"], heute)
        z["quelle"] = z.get("quelle") or "mail"
        if z.get("pm") not in gueltig:                 # (noch) nicht oder nicht mehr gültig zugeordnet
            z["pm"] = pm_fuer(z.get("auftraggeber"), z.get("absender"),
                              texte=(z.get("absender_adresse"), z.get("betreff")))
        z["kachel"] = kachel_fuer(z)
        try:
            z["details"] = json.loads(z.get("details") or "null")
        except ValueError:
            z["details"] = None
        if z.get("betreff") is not None:              # Mail-Aufgabe: Stichwörter für «Mail von X – …»
            try:
                z["stichworte"] = json.loads(z.get("stichworte") or "[]")
            except ValueError:
                z["stichworte"] = []
            if not z["stichworte"]:
                import mail_logik
                z["stichworte"] = mail_logik.stichworte(z["betreff"])
    zeilen.sort(key=lambda z: (GRUPPEN.index(z["gruppe"]), z["frist"] or "9999", PRIO_RANG.get(z["prio"], 1)))
    return zeilen


def export_json(aufgaben):
    felder = ("text", "frist", "pm", "kachel", "auftraggeber", "prio", "gruppe", "quelle", "betreff", "kategorie")
    return json.dumps([{f: a.get(f) for f in felder} for a in aufgaben], ensure_ascii=False, indent=2)


def export_csv(aufgaben):
    puffer = io.StringIO()
    felder = ["text", "frist", "pm", "kachel", "auftraggeber", "prio", "gruppe", "quelle", "betreff", "kategorie"]
    schreiber = csv.DictWriter(puffer, fieldnames=felder, delimiter=";", extrasaction="ignore")
    schreiber.writeheader()
    schreiber.writerows(aufgaben)
    return "﻿" + puffer.getvalue()          # BOM, damit Excel die Umlaute richtig zeigt


def warten_auf_antwort(tage=2, anzahl=6):
    """Mails, bei denen andere dran sind (z.B. Lieferant soll antworten) und die älter als «tage» sind."""
    grenze = (dt.datetime.now() - dt.timedelta(days=tage)).isoformat(timespec="minutes")
    with closing(_verbindung()) as con:
        zeilen = [dict(z) for z in con.execute(
            "SELECT id, betreff, absender, datum, kategorie, store_id, stichworte FROM mails WHERE wer='andere' "
            "AND datum<=? ORDER BY datum LIMIT ?", (grenze, anzahl))]
    for m in zeilen:
        try:
            m["stichworte"] = json.loads(m.get("stichworte") or "[]")
        except ValueError:
            m["stichworte"] = []
        if not m["stichworte"]:
            import mail_logik
            m["stichworte"] = mail_logik.stichworte(m["betreff"])
    return zeilen
