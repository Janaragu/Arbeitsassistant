"""
entwuerfe.py – angefangene Eingaben (Jahresgespräch) laufend speichern, damit nichts verloren geht. Nur lokal.
"""

import json
from contextlib import closing

import datenbank
import lernen

SCHEMA = "CREATE TABLE IF NOT EXISTS entwuerfe (art TEXT, key TEXT, titel TEXT, daten TEXT, geaendert TEXT, PRIMARY KEY (art, key));"


def _verbindung():
    lernen._verbindung()
    return datenbank.verbinden(lernen.DB, "entwuerfe", lambda con: con.executescript(SCHEMA))


def liste(art):
    with closing(_verbindung()) as con:
        return [dict(z) for z in con.execute("SELECT key, titel, geaendert FROM entwuerfe WHERE art=? ORDER BY geaendert DESC LIMIT 60", (art,))]


def holen(art, key):
    with closing(_verbindung()) as con:
        z = con.execute("SELECT * FROM entwuerfe WHERE art=? AND key=?", (art, key)).fetchone()
    return {"key": z["key"], "titel": z["titel"], "daten": json.loads(z["daten"]), "geaendert": z["geaendert"]} if z else None


def speichern(art, key, daten, titel=""):
    with closing(_verbindung()) as con, con:
        con.execute("INSERT OR REPLACE INTO entwuerfe VALUES (?, ?, ?, ?, ?)", (art, key, titel or key, json.dumps(daten, ensure_ascii=False), lernen._jetzt()))


def loeschen(art, key):
    with closing(_verbindung()) as con, con:
        con.execute("DELETE FROM entwuerfe WHERE art=? AND key=?", (art, key))
