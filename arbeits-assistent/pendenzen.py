"""
pendenzen.py – eingeordnete Mails und erkannte Aufgaben (lokal in daten/gelernt.sqlite)

Gespeichert wird pro Mail nur: Mail-ID, Betreff, Absender, Datum, Kategorie, Priorität.
Pro Aufgabe: Text, Frist, Auftraggeber, Priorität, erledigt. Kein Mailtext, keine Zusammenfassung.
"""

import csv
import datetime as dt
import io
import json
from contextlib import closing

import lernen

SCHEMA = """
CREATE TABLE IF NOT EXISTS mails (
    id TEXT PRIMARY KEY, betreff TEXT, absender TEXT, datum TEXT, kategorie TEXT, prio TEXT, eingeordnet TEXT);
CREATE TABLE IF NOT EXISTS aufgaben (
    id INTEGER PRIMARY KEY, mail_id TEXT, text TEXT NOT NULL, frist TEXT, auftraggeber TEXT, prio TEXT,
    erledigt INTEGER DEFAULT 0, erstellt TEXT);
"""

GRUPPEN = ("Überfällig", "Heute", "Morgen", "Diese Woche", "Später", "Ohne Frist")


def _verbindung():
    con = lernen._verbindung()
    con.executescript(SCHEMA)
    return con


def mail_bekannt(mail_id):
    with closing(_verbindung()) as con:
        z = con.execute("SELECT * FROM mails WHERE id=?", (mail_id,)).fetchone()
    return dict(z) if z else None


def mail_speichern(mail, kategorie, prio, aufgaben):
    """Speichert die Einordnung und ersetzt die (offenen) Aufgaben dieser Mail."""
    jetzt = dt.datetime.now().isoformat(timespec="seconds")
    with closing(_verbindung()) as con, con:
        con.execute("INSERT OR REPLACE INTO mails VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (mail.id, mail.betreff[:200], mail.absender[:120], mail.datum.isoformat(timespec="minutes"),
                     kategorie, prio, jetzt))
        con.execute("DELETE FROM aufgaben WHERE mail_id=? AND erledigt=0", (mail.id,))
        for a in aufgaben:
            con.execute("INSERT INTO aufgaben (mail_id, text, frist, auftraggeber, prio, erstellt) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (mail.id, a["text"][:300], a.get("frist") or None, (a.get("auftraggeber") or mail.absender)[:120],
                         prio, jetzt))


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
    """Offene Aufgaben mit Gruppe (Dringlichkeit), sortiert nach Gruppe, Frist, Priorität."""
    with closing(_verbindung()) as con:
        zeilen = [dict(z) for z in con.execute(
            "SELECT a.*, m.betreff, m.absender, m.datum, m.kategorie FROM aufgaben a "
            "LEFT JOIN mails m ON m.id = a.mail_id WHERE a.erledigt=0")]
    for z in zeilen:
        z["gruppe"] = gruppe(z["frist"], heute)
    zeilen.sort(key=lambda z: (GRUPPEN.index(z["gruppe"]), z["frist"] or "9999", PRIO_RANG.get(z["prio"], 1)))
    return zeilen


def export_json(aufgaben):
    felder = ("text", "frist", "auftraggeber", "prio", "gruppe", "betreff", "kategorie")
    return json.dumps([{f: a.get(f) for f in felder} for a in aufgaben], ensure_ascii=False, indent=2)


def export_csv(aufgaben):
    puffer = io.StringIO()
    felder = ["text", "frist", "auftraggeber", "prio", "gruppe", "betreff", "kategorie"]
    schreiber = csv.DictWriter(puffer, fieldnames=felder, delimiter=";", extrasaction="ignore")
    schreiber.writeheader()
    schreiber.writerows(aufgaben)
    return "﻿" + puffer.getvalue()          # BOM, damit Excel die Umlaute richtig zeigt
