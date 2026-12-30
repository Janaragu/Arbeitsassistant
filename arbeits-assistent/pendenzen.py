"""
pendenzen.py – eingeordnete Mails und erkannte Aufgaben (lokal in daten/gelernt.sqlite)

Gespeichert wird pro Mail nur: Mail-ID, Betreff, Absender, Datum, Kategorie, Priorität.
Pro Aufgabe: Text, Frist, Auftraggeber, PM, Quelle (Mail/MPT/eigene), Kachel (optional), Priorität, erledigt.
Zu Anhängen nur Name, Art und Umfang («24 Artikel»). Kein Mailtext, kein Inhalt, keine Zusammenfassung.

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

import datenbank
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

GRUPPEN = ("Überfällig", "Heute", "Morgen", "Diese Woche", "Nächste Woche", "Später", "Ohne Frist")
QUELLEN = {"mail": "Mail", "mpt": "MPT", "manuell": "Eigene"}
NACHTRAEGE = (("aufgaben", "pm", "TEXT"), ("aufgaben", "quelle", "TEXT DEFAULT 'mail'"), ("aufgaben", "ref", "TEXT"),
              ("mails", "store_id", "TEXT"), ("aufgaben", "bereich", "TEXT"),
              ("mails", "absender_adresse", "TEXT"), ("mails", "wer", "TEXT"),
              ("aufgaben", "erinnern", "TEXT"), ("aufgaben", "erinnert", "INTEGER DEFAULT 0"),
              ("mails", "stichworte", "TEXT"), ("mails", "anhaenge", "TEXT"), ("aufgaben", "details", "TEXT"),
              ("aufgaben", "erledigt_am", "TEXT"),   # wann abgehakt (für «heute erledigt» und die Erledigt-Liste)
              ("aufgaben", "urtext", "TEXT"))        # ursprünglicher Text, falls die Aufgabe von Hand geändert wurde

# Spalte «erledigt»: 0 = offen, 1 = erledigt, 2 = gelöscht (noch kurz da, damit «Rückgängig» geht)
OFFEN, ERLEDIGT, GELOESCHT = 0, 1, 2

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


def _tabellen(con):
    con.executescript(SCHEMA)
    for tabelle, spalte, typ in NACHTRAEGE:        # ältere Datenbanken ergänzen
        if spalte not in {z["name"] for z in con.execute(f"PRAGMA table_info({tabelle})")}:
            con.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} {typ}")
    con.commit()


def _verbindung():
    lernen._verbindung()
    return datenbank.verbinden(lernen.DB, "pendenzen", _tabellen)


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
    """Passt ein Name (z.B. «Muster Ben», «ben.muster@…») zu einem PM?"""
    n = (name or "").lower()
    if not n:
        return False
    for form in [pm["name"], *pm.get("kurz", [])]:
        teile = [t for t in form.lower().replace(".", " ").split() if len(t) > 1]
        # kurze Teile (z.B. Kürzel «BMU») nur als ganzes Wort, sonst passt «an» auch in «Johann»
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


def aufgabe_aendern(aufgabe_id, text=None, frist=False, erinnern=False):
    """Text und/oder Frist von Hand ändern (frist=None löscht die Frist, False lässt sie, wie sie ist).
    Der ursprüngliche Text bleibt gemerkt, damit eine neu eingeordnete Mail die Änderung nicht überschreibt."""
    teile, werte = [], []
    if text is not None and text.strip():
        teile += ["urtext=COALESCE(urtext, text)", "text=?"]
        werte.append(text.strip()[:300])
    if frist is not False:
        teile += ["urtext=COALESCE(urtext, text)"] if not teile else []
        teile.append("frist=?")
        werte.append(frist or None)
    if erinnern is not False:
        teile += ["erinnern=?", "erinnert=0"]
        werte.append(erinnern or None)
    if teile:
        with closing(_verbindung()) as con, con:
            con.execute(f"UPDATE aufgaben SET {', '.join(teile)} WHERE id=?", (*werte, aufgabe_id))


def aufgabe(aufgabe_id):
    with closing(_verbindung()) as con:
        z = con.execute("SELECT * FROM aufgaben WHERE id=?", (aufgabe_id,)).fetchone()
    return dict(z) if z else None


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


_NEBENWOERTER = {w[:6] for w in (
    "bitte könnt können könnten könntest kannst sollte sollten würde würden werden haben hätte noch auch dass diese dieser "
    "dieses einen eine einer eines ihre ihrem ihren ihnen unser unsere unseren deine deinen über unter nach vom beim oder "
    "aber wenn dann sind wird sein seine mehr kurz gerne danke heute morgen freitag montag dienstag mittwoch donnerstag "
    "prüfen senden schicken melden klären antworten beantworten bestätigen mitteilen geben angeben machen erledigen "
    "kontrollieren nachfragen").split()}          # allgemeine Verben: «Rechnung prüfen» ist nicht «Lieferschein prüfen»


def _kernwoerter(text):
    return {w[:6] for w in re.findall(r"[a-zäöü0-9]{4,}", (text or "").lower())} - _NEBENWOERTER


def gleiche_aufgabe(a, b):
    """Meinen zwei Texte dieselbe Aufgabe? Die Regeln schreiben z.B. «Können Sie uns bitte die Verfügbarkeit
    vom Panel bestätigen?», die KI «Verfügbarkeit Panel bestätigen»."""
    x, y = _kernwoerter(a), _kernwoerter(b)
    if not x or not y:
        return (a or "").strip().lower() == (b or "").strip().lower()
    return len(x & y) / min(len(x), len(y)) >= 0.5


def mail_speichern(mail, kategorie, prio, aufgaben, wer=None, stichworte=None):
    """Speichert die Einordnung und bringt die offenen Aufgaben dieser Mail auf den neusten Stand.
    stichworte: 2–3 Stichwörter für den Titel («Mail von X – …»), kein Mailtext.

    Wichtig, weil die KI oft erst Minuten nach den Regeln fertig ist: Bestehende Aufgaben behalten ihre Nummer
    (sonst wären Screenshots weg und ein Klick ginge ins Leere). Was schon abgehakt, gelöscht oder von Hand
    geändert ist, kommt nicht ein zweites Mal."""
    import aufgaben_bilder
    jetzt = dt.datetime.now().isoformat(timespec="seconds")
    adresse = (getattr(mail, "absender_adresse", "") or "")[:160]

    def pm_auto(auftraggeber):
        return pm_fuer(auftraggeber, mail.absender, texte=(adresse, mail.betreff))

    with closing(_verbindung()) as con, con:
        con.execute("INSERT INTO mails (id, betreff, absender, datum, kategorie, prio, eingeordnet, store_id, absender_adresse, wer, stichworte) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET betreff=excluded.betreff, absender=excluded.absender, "
                    "datum=excluded.datum, kategorie=excluded.kategorie, prio=excluded.prio, eingeordnet=excluded.eingeordnet, store_id=excluded.store_id, "
                    "absender_adresse=excluded.absender_adresse, wer=excluded.wer, stichworte=excluded.stichworte",
                    (mail.id, mail.betreff[:200], mail.absender[:120], mail.datum.isoformat(timespec="minutes"),
                     kategorie, prio, jetzt, getattr(mail, "store_id", "") or "", adresse, wer,
                     json.dumps([str(s)[:40] for s in (stichworte or [])][:3], ensure_ascii=False) or None))
        vorhanden = [dict(z) for z in con.execute("SELECT * FROM aufgaben WHERE mail_id=? ORDER BY id", (mail.id,))]
    offen = [z for z in vorhanden if z["erledigt"] == OFFEN and not z["urtext"]]
    fest = [z for z in vorhanden if z["erledigt"] != OFFEN or z["urtext"]]       # vom Benutzer bearbeitet
    neu = [a for a in aufgaben if not any(gleiche_aufgabe(a["text"], z["text"]) or (z["urtext"] and gleiche_aufgabe(a["text"], z["urtext"]))
                                          for z in fest)]
    if fest and not offen and len(aufgaben) <= len(fest):
        neu = []                                   # alles aus dieser Mail ist schon bearbeitet

    # Neue Fassung der passenden bisherigen Aufgabe zuordnen: gleicher Text, dann ähnlich, dann der Reihe nach
    paare = {}
    for passt in (lambda a, z: z["text"] == a["text"][:300], lambda a, z: gleiche_aufgabe(a["text"], z["text"]), lambda a, z: True):
        for i, a in enumerate(neu):
            treffer = None if i in paare else next((z for z in offen if passt(a, z)), None)
            if treffer:
                paare[i] = treffer
                offen.remove(treffer)
    schritte = []
    for i, a in enumerate(neu):
        auftraggeber, alt = (a.get("auftraggeber") or mail.absender)[:120], paare.get(i)
        if alt:
            von_hand = alt["pm"] and alt["pm"] != pm_auto(alt["auftraggeber"])      # selbst zugeordneten PM behalten
            schritte.append(("UPDATE aufgaben SET text=?, frist=?, auftraggeber=?, prio=?, pm=? WHERE id=?",
                             (a["text"][:300], a.get("frist") or None, auftraggeber, prio,
                              alt["pm"] if von_hand else pm_auto(auftraggeber) or alt["pm"], alt["id"])))
        else:
            schritte.append(("INSERT INTO aufgaben (mail_id, text, frist, auftraggeber, prio, erstellt, pm, quelle) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?, 'mail')",
                             (mail.id, a["text"][:300], a.get("frist") or None, auftraggeber, prio, jetzt, pm_auto(auftraggeber))))
    schritte += [("DELETE FROM aufgaben WHERE id=? AND erledigt=0", (z["id"],)) for z in offen if not aufgaben_bilder.liste(z["id"])]
    with closing(_verbindung()) as con, con:
        for sql, werte in schritte:
            con.execute(sql, werte)


def anhaenge_merken(mail_id, liste):
    """Name, Art und Umfang der Anhänge zu einer schon eingeordneten Mail."""
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE mails SET anhaenge=? WHERE id=?", (json.dumps(liste, ensure_ascii=False), mail_id))


def mail(mail_id):
    """Gespeicherte Angaben zu einer Mail (für «Was steht an», wenn sie nicht geladen ist) oder None."""
    with closing(_verbindung()) as con:
        z = con.execute("SELECT * FROM mails WHERE id=?", (mail_id,)).fetchone()
    return _anhaenge_auspacken(dict(z)) if z else None


def anhaenge_aller(mail_ids):
    """{Mail-ID: gespeicherte Anhänge} für viele Mails auf einmal."""
    with closing(_verbindung()) as con:
        zeilen = con.execute("SELECT id, anhaenge FROM mails WHERE anhaenge IS NOT NULL").fetchall()
    ids = set(mail_ids)
    return {z["id"]: _anhaenge_auspacken(dict(z))["anhaenge"] for z in zeilen if z["id"] in ids}


def mails_mit_anhang(tage=60):
    """Gespeicherte Mails mit Anhängen, neueste zuerst: [{id, betreff, absender, datum, store_id, anhaenge}] (für den Chat: «die Preisliste von Anna»)."""
    grenze = (dt.datetime.now() - dt.timedelta(days=tage)).isoformat()
    with closing(_verbindung()) as con:
        zeilen = con.execute("SELECT id, betreff, absender, datum, store_id, anhaenge FROM mails WHERE anhaenge IS NOT NULL AND anhaenge <> '[]' AND datum >= ? "
                             "ORDER BY datum DESC LIMIT 200", (grenze,)).fetchall()
    return [_anhaenge_auspacken(dict(z)) for z in zeilen]


def _anhaenge_auspacken(z):
    try:
        z["anhaenge"] = json.loads(z["anhaenge"]) if z.get("anhaenge") else None
    except ValueError:
        z["anhaenge"] = None
    return z


def einordnung_aendern(mail_id, kategorie, prio):
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE mails SET kategorie=?, prio=? WHERE id=?", (kategorie, prio, mail_id))
        con.execute("UPDATE aufgaben SET prio=? WHERE mail_id=? AND erledigt=0", (prio, mail_id))


def aufgaben_der_mail(mail_id):
    with closing(_verbindung()) as con:
        return [dict(z) for z in con.execute("SELECT * FROM aufgaben WHERE mail_id=? AND erledigt<>? ORDER BY id",
                                             (mail_id, GELOESCHT))]


def _zustand_setzen(aufgabe_id, zustand):
    """True, wenn es die Aufgabe (noch) gibt."""
    wann = None if zustand == OFFEN else dt.datetime.now().isoformat(timespec="seconds")
    with closing(_verbindung()) as con, con:
        return con.execute("UPDATE aufgaben SET erledigt=?, erledigt_am=? WHERE id=?", (zustand, wann, aufgabe_id)).rowcount > 0


def aufgabe_loeschen(aufgabe_id):
    """Gelöscht ist sie sofort überall weg; endgültig entfernt wird sie nach einer Stunde (aufraeumen)."""
    return _zustand_setzen(aufgabe_id, GELOESCHT)


def aufgabe_wiederherstellen(aufgabe_id):
    """Rückgängig: gelöschte oder erledigte Aufgabe wieder öffnen."""
    return _zustand_setzen(aufgabe_id, OFFEN)


def aufgabe_erledigt(aufgabe_id, erledigt=True):
    return _zustand_setzen(aufgabe_id, ERLEDIGT if erledigt else OFFEN)


def aufraeumen(stunden=1):
    """Gelöschte Aufgaben endgültig entfernen. Rückgabe: ihre Nummern (für die Screenshots)."""
    grenze = (dt.datetime.now() - dt.timedelta(hours=stunden)).isoformat(timespec="seconds")
    with closing(_verbindung()) as con, con:
        ids = [z["id"] for z in con.execute("SELECT id FROM aufgaben WHERE erledigt=? AND COALESCE(erledigt_am, '')<?",
                                            (GELOESCHT, grenze))]
        con.executemany("DELETE FROM aufgaben WHERE id=?", [(i,) for i in ids])
    return ids


def heute_erledigt(heute=None):
    """Wie viele Aufgaben wurden heute abgehakt?"""
    tag = (heute or dt.date.today()).isoformat()
    with closing(_verbindung()) as con:
        return con.execute("SELECT COUNT(*) AS n FROM aufgaben WHERE erledigt=? AND substr(erledigt_am, 1, 10)=?",
                           (ERLEDIGT, tag)).fetchone()["n"]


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
    sonntag = heute + dt.timedelta(days=6 - heute.weekday())
    if tag <= sonntag:
        return "Diese Woche"
    if tag <= sonntag + dt.timedelta(days=7):
        return "Nächste Woche"
    return "Später"


PRIO_RANG = {"hoch": 0, "mittel": 1, "niedrig": 2}


_AUFGABEN_SQL = ("SELECT a.*, m.betreff, m.absender, m.datum, m.kategorie, m.store_id, m.absender_adresse, "
                 "m.stichworte, m.anhaenge FROM aufgaben a LEFT JOIN mails m ON m.id = a.mail_id ")


def offene_aufgaben(heute=None):
    """Offene Aufgaben mit Gruppe (Dringlichkeit) und PM, sortiert nach Gruppe, Frist, Priorität."""
    with closing(_verbindung()) as con:
        zeilen = [dict(z) for z in con.execute(_AUFGABEN_SQL + "WHERE a.erledigt=0")]
    _ergaenzen(zeilen, heute)
    zeilen.sort(key=lambda z: (GRUPPEN.index(z["gruppe"]), z["frist"] or "9999", PRIO_RANG.get(z["prio"], 1)))
    return zeilen


def aufgabe_titel(a):
    """Titel wie in der Oberfläche: «Mail von Ben Muster – Preisliste Lumina», MPT «Name – Budget», sonst der Text."""
    d = a.get("details") or {}
    if a.get("quelle") == "mpt" and (d.get("name") or d.get("gefaess")):
        return " – ".join(x for x in (d.get("name") or d.get("gefaess"), d.get("budget")) if x)
    if a.get("mail_id") and a.get("betreff"):
        import mail_logik
        worte = " · ".join(a.get("stichworte") or [])
        return f"Mail von {mail_logik.absender_name(a.get('absender') or a.get('auftraggeber'))}" + (f" – {worte}" if worte else "")
    return a["text"]


def erledigte_aufgaben(anzahl=60):
    """Zuletzt abgehakte Aufgaben, neueste zuerst."""
    with closing(_verbindung()) as con:
        zeilen = [dict(z) for z in con.execute(
            _AUFGABEN_SQL + "WHERE a.erledigt=? ORDER BY COALESCE(a.erledigt_am, '') DESC, a.id DESC LIMIT ?",
            (ERLEDIGT, anzahl))]
    return _ergaenzen(zeilen)


def _ergaenzen(zeilen, heute=None):
    """Gruppe, Kachel, gültiger PM, Zusatzangaben und Stichwörter zu den Zeilen aus der Datenbank."""
    gueltig = {p["name"] for p in pms()}
    for z in zeilen:
        z["gruppe"] = gruppe(z["frist"], heute)
        z["quelle"] = z.get("quelle") or "mail"
        _anhaenge_auspacken(z)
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
    return zeilen


# -----------------------------------------------------------------------------
#  Aufgabe aus einem Satz verstehen («Muster an Meier senden bis Freitag für Ben»)
# -----------------------------------------------------------------------------
_TAGE = ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")
_TAG_KURZ = {"mo": 0, "di": 1, "mi": 2, "do": 3, "fr": 4, "sa": 5, "so": 6}
_KEINE_FRIST = ("vom", "von", "seit", "ab", "letzten", "letzter", "letzte", "nr", "nr.", "version")
_VOR = r"(?:\b(?:bis|am|per|frist|fällig|bis\s+am|bis\s+zum|bis\s+spätestens|spätestens)\s*:?\s+)?"


def _frist_im_text(text, heute):
    """(Datum, gefundene Textstelle) oder (None, None). Erkennt heute, morgen, Wochentage, «in 3 Tagen», 24.12. …"""
    t = text.lower()
    fuer = [(_VOR + r"übermorgen\b", lambda m: heute + dt.timedelta(days=2)),
            (_VOR + r"(?<!guten )\bmorgen\b(?!\s+(?:früh|vormittag)?\s*(?:sitzung|meeting))",
             lambda m: heute + dt.timedelta(days=1)),
            (_VOR + r"\bheute\b", lambda m: heute),
            (_VOR + r"\bin\s+(\d{1,2})\s+tag(?:en|e)?\b", lambda m: heute + dt.timedelta(days=int(m.group(1)))),
            (_VOR + r"\bin\s+(\d{1,2})\s+wochen?\b", lambda m: heute + dt.timedelta(days=7 * int(m.group(1)))),
            (_VOR + r"\bin\s+einer\s+woche\b", lambda m: heute + dt.timedelta(days=7)),
            (_VOR + r"\bende\s+(?:der\s+)?woche\b", lambda m: _naechster(heute, 4)),
            (_VOR + r"\bnächste\s+woche\s+(" + "|".join(_TAGE) + r")\b",
             lambda m: heute + dt.timedelta(days=7 - heute.weekday() + _TAGE.index(m.group(1)))),
            (_VOR + r"\bnächste\s+woche\b", lambda m: heute + dt.timedelta(days=7 - heute.weekday())),
            (_VOR + r"\b(?:nächste[rn]?\s+|kommende[rn]?\s+)?(" + "|".join(_TAGE) + r")\b",
             lambda m: _naechster(heute, _TAGE.index(m.group(1)))),
            (r"\b(?:bis|am|per)\s+(mo|di|mi|do|fr|sa|so)\b\.?", lambda m: _naechster(heute, _TAG_KURZ[m.group(1)])),
            (_VOR + r"\b(\d{1,2})\.\s?(\d{1,2})\.(?:\s?(\d{4}|\d{2})\b)?", lambda m: _datum_aus(m, heute))]
    for muster, wann in fuer:
        for m in re.finditer(muster, t):
            davor = t[:m.start()].split()[-1:]
            if davor and davor[0] in _KEINE_FRIST:       # «Preise vom 31.12. prüfen» nennt keinen Termin
                continue
            tag = wann(m)
            if tag:
                return tag, m.span()
    return None, None


def _naechster(heute, wochentag):
    return heute + dt.timedelta(days=(wochentag - heute.weekday()) % 7 or 7)


def _datum_aus(m, heute):
    try:
        jahr = m.group(3)
        if jahr:
            return dt.date(int(jahr) + (2000 if len(jahr) == 2 else 0), int(m.group(2)), int(m.group(1)))
        tag = dt.date(heute.year, int(m.group(2)), int(m.group(1)))
        return tag if tag >= heute - dt.timedelta(days=60) else tag.replace(year=heute.year + 1)
    except ValueError:
        return None


def aufgabe_verstehen(text, heute=None):
    """Frist und PM aus einem frei geschriebenen Satz lesen -> {"text", "frist", "pm"}; der Rest bleibt der Text."""
    heute = heute or dt.date.today()
    rest = " ".join((text or "").split())
    erinnern = re.match(r"(bitte\s+)?(erinnere?|erinner)\s+mich\b(\s+(bitte|daran|dran))*\s*[,:]?\s*", rest, flags=re.I)
    if erinnern:
        rest = rest[erinnern.end():]
    frist, stelle = _frist_im_text(rest, heute)
    if stelle:
        rest = (rest[:stelle[0]] + " " + rest[stelle[1]:])
    pm_name = None
    for pm in pms():
        vorname = pm["name"].split()[0]
        # «für Ben (Muster)», «Ben:» oder der volle Name – nur «Ben» mitten im Satz bleibt im Text stehen
        for muster in (rf"\b(?:für|fuer|pm)\s+{re.escape(pm['name'])}\b", rf"\b(?:für|fuer|pm)\s+{re.escape(vorname)}\b",
                       rf"^{re.escape(pm['name'])}\s*[:–-]\s*", rf"^{re.escape(vorname)}\s*[:–-]\s*",
                       rf"[,;(]\s*{re.escape(pm['name'])}\)?\s*$", rf"[,;(]\s*{re.escape(vorname)}\)?\s*$"):
            m = re.search(muster, rest, flags=re.I)
            if m:
                rest, pm_name = rest[:m.start()] + " " + rest[m.end():], pm["name"]
                break
        if pm_name:
            break
    if not pm_name:                                   # sonst nur erkennen, nichts aus dem Text entfernen
        pm_name = next((pm["name"] for pm in pms() if _passt(rest, pm)), None)
    rest = re.sub(r"\s+([,.;:!?])", r"\1", " ".join(rest.split())).strip(" ,;:–-")
    if erinnern:                                      # «Erinnere mich am Montag an die Preisliste» -> «Preisliste»
        rest = re.sub(r"^(daran|dran)\s*,?\s*|^ans?\s+((die|den|das|dem|der|meinen?|meine|unsere?n?)\s+)?(?=\S)", "", rest, flags=re.I)
    return {"text": (rest[:1].upper() + rest[1:]) if rest else "", "frist": frist.isoformat() if frist else None,
            "pm": pm_name}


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


def _tag(iso):
    try:
        return dt.date.fromisoformat((iso or "")[:10])
    except ValueError:
        return None


def export_excel(aufgaben):
    """Offene Aufgaben als formatierte Excel-Liste, das Dringendste zuoberst."""
    import openpyxl
    import excel_stil
    spalten = [("Frist", 13), ("Wann", 14), ("Aufgabe", 52), ("Zu", 46), ("PM", 20), ("Bereich", 24), ("Wichtig", 11), ("Woher", 12)]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Offene Aufgaben"
    ws.append([name for name, _ in spalten])
    for a in sorted(aufgaben, key=lambda x: (x.get("frist") or "9999", {"hoch": 0, "mittel": 1}.get(x.get("prio"), 2))):
        titel, frist = aufgabe_titel(a), _tag(a.get("frist"))
        zu = titel if titel != a.get("text") else None
        if a.get("quelle") == "mpt":                           # Name steht schon in der Aufgabe: hier Status und Laufzeit
            m = a.get("details") or {}
            zu = ", ".join(x for x in (m.get("status"), *(f"{wort} {t:%d.%m.%Y}" for wort, t in (("Start", _tag(m.get("start"))), ("Ende", _tag(m.get("ende")))) if t),
                                       m.get("kanal")) if x) or None
        ws.append([frist, a.get("gruppe"), a.get("text"), zu, a.get("pm"), a.get("kachel"),
                   "ja" if a.get("prio") == "hoch" else None, QUELLEN.get(a.get("quelle"), a.get("quelle"))])
    excel_stil.kopf(ws)
    excel_stil.zellen(ws)
    from openpyxl.styles import Alignment
    for (_, breite), spalte in zip(spalten, ws.columns):
        ws.column_dimensions[spalte[0].column_letter].width = breite
        for c in spalte[1:]:
            c.alignment = Alignment(vertical="top", wrap_text=breite > 40, horizontal="left")
            if spalte[0].value == "Frist":
                c.number_format = "dd.mm.yyyy"
            if spalte[0].value == "Wann" and c.value in ("Überfällig", "Heute"):
                c.font = excel_stil.ROT
    excel_stil.abschliessen(ws)
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def warten_beenden(mail_id, beenden=True):
    """«Nicht mehr nachfassen»: Mail aus «Wartet auf Antwort» nehmen (oder zurückholen)."""
    with closing(_verbindung()) as con, con:
        con.execute("UPDATE mails SET wer=? WHERE id=?", ("erledigt" if beenden else "andere", mail_id))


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
