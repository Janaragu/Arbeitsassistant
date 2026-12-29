"""
datenbank.py – SQLite-Verbindungen offen halten statt bei jeder Abfrage neu öffnen

Jede Seite macht viele kleine Abfragen. Früher wurde die Datenbank dafür bis zu 22-mal geöffnet, unter Windows prüft der
Virenschutz jedes Mal mit. Jetzt behält jeder Thread seine Verbindung. «closing(...)» im übrigen Code gibt sie nur zurück.
"""

import os
import sqlite3
import threading

_eigene = threading.local()
_fertig, _sperre = set(), threading.Lock()


class Verbindung(sqlite3.Connection):
    def close(self):
        """Zurückgeben: offen gebliebene Änderungen verwerfen, Verbindung behalten."""
        if self.in_transaction:
            self.rollback()

    def schliessen(self):
        super().close()


def verbinden(pfad, schluessel, vorbereiten):
    """Verbindung dieses Threads zur Datenbank. `vorbereiten(con)` legt die Tabellen an – einmal pro Datei und Programmlauf."""
    pfad = str(pfad)
    offen = _eigene.__dict__.setdefault("offen", {})
    con, kennung = offen.get(pfad, (None, None))
    try:
        st = os.stat(pfad)
        da = (st.st_dev, st.st_ino)
    except OSError:
        da = None
    if con is not None and da != kennung:                         # Datei wurde ersetzt oder gelöscht
        con.schliessen()
        con = None
    if con is None:
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        con = sqlite3.connect(pfad, timeout=30, factory=Verbindung)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=TRUNCATE")               # schneller als die Zwischendatei jedes Mal zu löschen
        con.execute("PRAGMA cache_size=-4000")
        st = os.stat(pfad)
        da = (st.st_dev, st.st_ino)
        offen[pfad] = (con, da)
    marke = (pfad, da, schluessel)
    if marke not in _fertig:
        with _sperre:
            if marke not in _fertig:
                vorbereiten(con)
                _fertig.add(marke)
    return con


def alle_schliessen():
    """Verbindungen dieses Threads wirklich schliessen (Tests, Datei ersetzen)."""
    for con, _ in _eigene.__dict__.pop("offen", {}).values():
        con.schliessen()
