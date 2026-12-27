"""
hintergrund.py – Der Assistent schaut selbst nach neuen Mails, solange das Tool läuft.

Beim Start und dann alle paar Stunden (Standard: alle 3 Stunden zwischen 7 und 17 Uhr, also 7, 10, 13, 16 Uhr):
  1. neue Mails im eigenen Postfach holen (nur Mails, die noch nie eingeordnet wurden)
  2. Anhänge lesen und zusammenfassen (PDF, Excel, Word, PowerPoint; Preislisten erkennen)
  3. die Mail mit den Anhang-Zusammenfassungen einordnen (Kategorie, Prio, Aufgaben, wer ist dran)
  4. bei dringenden Mails eine kleine Windows-Meldung unten rechts zeigen

Gesendet wird nie etwas. Die Anhänge selbst und ihre Zusammenfassungen bleiben nur im Arbeitsspeicher
(weg nach einem Neustart); in daten/ landet wie bisher nur die Einordnung der Mail und ihre Aufgaben.

Der Dienst läuft einmal pro Streamlit-Prozess (Modul-Variable), egal wie viele Browser-Tabs offen sind.
Er hat seine eigene Outlook-Verbindung (mail_quelle.outlook() gibt pro Thread eine eigene).
"""

import datetime as dt
import subprocess
import sys
import threading
import time
from collections import OrderedDict

import lernen

STANDARD = {"an": False, "minuten": 180, "von": 7, "bis": 17, "meldungen": True, "anhaenge": True}
MAX_MAILS = 40                 # pro Durchgang höchstens so viele neue Mails
MAX_CACHE = 60                 # Anhang-Auswertungen im Speicher (älteste fliegen raus)

_lock = threading.Lock()
_dienst = None
_anhaenge = OrderedDict()      # mail_id -> [Auswertung] (mit "inhalt" für Excel/Wissen)


# -----------------------------------------------------------------------------
#  Einstellungen
# -----------------------------------------------------------------------------
def einstellungen():
    import json
    try:
        gespeichert = json.loads(lernen.wert("hintergrund", "") or "{}")
    except ValueError:
        gespeichert = {}
    return {**STANDARD, **gespeichert}


def einstellungen_setzen(**neu):
    import json
    e = {**einstellungen(), **neu}
    lernen.wert_setzen("hintergrund", json.dumps(e))
    if e["an"]:
        starten()
    elif _dienst:
        _dienst.stoppen()
    return e


# -----------------------------------------------------------------------------
#  Anhang-Auswertungen für die Mail-Seite
# -----------------------------------------------------------------------------
def anhaenge(mail_id):
    """Im Hintergrund ausgewertete Anhänge dieser Mail, oder None (noch nicht gelesen)."""
    with _lock:
        return _anhaenge.get(mail_id)


def _anhaenge_merken(mail_id, liste):
    with _lock:
        _anhaenge[mail_id] = liste
        _anhaenge.move_to_end(mail_id)
        while len(_anhaenge) > MAX_CACHE:
            _anhaenge.popitem(last=False)


def anhaenge_auswerten(quelle, mail, betreff=None):
    """Anhänge einer Mail aus Outlook lesen und auswerten. Gibt die Liste zurück (leer = keine Anhänge)."""
    import anhang
    erg = []
    for name, inhalt in quelle.anhaenge(mail.id, getattr(mail, "store_id", ""), mail.betreff, mail.datum):
        if inhalt is None:
            erg.append({"name": name, "fehler": "Zu gross – bitte direkt in Outlook öffnen."})
            continue
        a = anhang.analysieren(name, inhalt, betreff=betreff or mail.betreff)
        a["inhalt"] = inhalt
        erg.append(a)
    _anhaenge_merken(mail.id, erg)
    return erg


# -----------------------------------------------------------------------------
#  Windows-Meldung
# -----------------------------------------------------------------------------
def _xml(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def melden(titel, text):
    """Kleine Meldung unten rechts (Windows 10/11, ohne Zusatzprogramme). Auf anderen Systemen: nichts."""
    if sys.platform != "win32":
        return False
    xml = (f"<toast><visual><binding template='ToastGeneric'><text>{_xml(titel)}</text>"
           f"<text>{_xml(text)[:200]}</text></binding></visual></toast>")
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] | Out-Null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml(\"{xml.replace(chr(34), chr(39))}\");"
        "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
        # AppId von PowerShell – damit erscheint die Meldung ohne eigene App-Registrierung
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
        "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($t)"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                       timeout=15, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except Exception:  # noqa: BLE001 – eine fehlende Meldung darf den Dienst nie stoppen
        return False


def erinnerungen_melden():
    """Fällige Erinnerungen (z.B. MPT-Fristen) als Windows-Meldung, jede nur einmal."""
    import pendenzen
    try:
        faellig = pendenzen.faellige_erinnerungen()
        if not faellig:
            return 0
        if len(faellig) == 1:
            a = faellig[0]
            frist = dt.date.fromisoformat(a["frist"][:10]).strftime("%d.%m.") if a.get("frist") else ""
            gesendet = melden(f"Erinnerung – fällig {frist}".strip(), f"{a.get('pm') or ''}: {a['text']}".strip(": "))
        else:
            gesendet = melden(f"{len(faellig)} Erinnerungen (MPT-Fristen)",
                              " · ".join(a["text"].replace("MPT ausfüllen: ", "") for a in faellig[:3]))
        if gesendet:
            pendenzen.als_erinnert([a["id"] for a in faellig])
        return len(faellig)
    except Exception:  # noqa: BLE001 – Erinnerungen dürfen den Mail-Durchgang nie stören
        return 0


# -----------------------------------------------------------------------------
#  Der Dienst
# -----------------------------------------------------------------------------
def naechste_zeit(e, jetzt=None):
    """Nächster fester Zeitpunkt: von, von+Intervall, … solange vor «bis»; sonst morgen «von» (Mo–Fr)."""
    jetzt = jetzt or dt.datetime.now()
    tag = jetzt.date()
    for _ in range(8):
        if tag.weekday() < 5:
            t = dt.datetime.combine(tag, dt.time(e["von"]))
            while t.hour < e["bis"] and t.date() == tag:
                if t > jetzt:
                    return t
                t += dt.timedelta(minutes=e["minuten"])
        tag += dt.timedelta(days=1)
    return jetzt + dt.timedelta(hours=24)


class Dienst:
    def __init__(self):
        self.laeuft = False
        self.zuletzt = None            # Zeit des letzten fertigen Durchgangs
        self.naechster = None
        self.aktuell = ""              # was gerade passiert (für die Anzeige)
        self.fehler = None
        self.neu = []                  # [{zeit, betreff, absender, kategorie, prio, anhaenge}] die letzten 20
        self.gesamt_mails = 0
        self.gesamt_anhaenge = 0
        self._stopp = threading.Event()
        self._jetzt = threading.Event()
        self._thread = None

    def starten(self):
        if self._thread and self._thread.is_alive():
            return self
        self._stopp.clear()
        self._thread = threading.Thread(target=self._schleife, name="assistent-hintergrund", daemon=True)
        self._thread.start()
        return self

    def stoppen(self):
        self._stopp.set()
        self._jetzt.set()

    def jetzt_pruefen(self):
        self._jetzt.set()

    @property
    def aktiv(self):
        return bool(self._thread and self._thread.is_alive() and not self._stopp.is_set())

    def _schleife(self):
        erster = True
        while not self._stopp.is_set():
            e = einstellungen()
            jetzt = dt.datetime.now()
            if e["an"] and (self._jetzt.is_set() or (erster and e["von"] <= jetzt.hour < e["bis"])
                            or (self.naechster and jetzt >= self.naechster)):
                self.durchgang(e)
            erster = False
            self._jetzt.clear()
            self.naechster = naechste_zeit(e)
            warten = (self.naechster - dt.datetime.now()).total_seconds()
            self._jetzt.wait(max(30, min(warten, 900)))       # spätestens alle 15 Min. Einstellungen neu lesen

    def durchgang(self, e=None):
        """Ein Durchgang: neue Mails holen, Anhänge auswerten, einordnen, melden."""
        import mail_logik
        import mail_quelle
        import pendenzen
        import anhang
        e = e or einstellungen()
        self.laeuft, self.fehler = True, None
        dringend = []
        if e.get("meldungen", True):
            erinnerungen_melden()                   # z.B. MPT: 3 Arbeitstage vor der Frist
        try:
            self.aktuell = "Schaue in Outlook nach neuen Mails …"
            q = mail_quelle.outlook()                       # eigene Verbindung für diesen Thread
            mails = mail_quelle.verlauf_gruppieren(q.mails(tage=3, max_anzahl=MAX_MAILS, bereich="mein"))
            neue = [m for m in mails if not pendenzen.mail_bekannt(m.id)]
            for m in neue:
                if self._stopp.is_set():
                    break
                self.aktuell = f"Lese «{m.betreff or '(ohne Betreff)'}»"
                analysen = []
                if e.get("anhaenge", True):
                    try:
                        analysen = anhaenge_auswerten(q, m)
                    except Exception:  # noqa: BLE001 – Mail trotzdem einordnen
                        analysen = []
                e_regeln = mail_logik.einordnen_regeln(m)   # liest den Text
                mit_ki, _ = mail_logik.braucht_ki(m)
                if mit_ki or analysen:
                    verlauf = mail_logik.verlauf_fuer_ki(m)
                    anh = anhang.fuer_ki(analysen)
                    if anh:
                        verlauf += "\n\n" + anh
                    try:
                        einordnung = mail_logik.einordnen(m, verlauf)
                    except Exception:  # noqa: BLE001 – KI aus: Regeln reichen fürs Erste
                        einordnung = e_regeln
                else:
                    einordnung = e_regeln
                pendenzen.mail_speichern(m, einordnung["kategorie"], einordnung["prio"], einordnung["aufgaben"],
                                         einordnung.get("wer"), einordnung.get("stichworte"))
                eintrag = {"zeit": dt.datetime.now(), "id": m.id, "betreff": m.betreff, "absender": m.absender,
                           "kategorie": einordnung["kategorie"], "prio": einordnung["prio"],
                           "anhaenge": [a["name"] for a in analysen if not a.get("fehler")]}
                self.neu = ([eintrag] + self.neu)[:20]
                self.gesamt_mails += 1
                self.gesamt_anhaenge += len(eintrag["anhaenge"])
                if einordnung["prio"] == "hoch" and einordnung.get("wer", "ich") == "ich":
                    dringend.append(eintrag)
            if dringend and e.get("meldungen", True):
                if len(dringend) == 1:
                    d = dringend[0]
                    melden("Dringende Mail", f"{d['absender']}: {d['betreff']}")
                else:
                    melden(f"{len(dringend)} dringende Mails",
                           " · ".join(d["betreff"] or "(ohne Betreff)" for d in dringend[:3]))
        except Exception as fehler:  # noqa: BLE001 – auf der Seite anzeigen, nächster Durchgang versucht es neu
            self.fehler = str(fehler)
        finally:
            self.zuletzt = dt.datetime.now()
            self.aktuell = ""
            self.laeuft = False


def dienst():
    return _dienst


def starten():
    """Startet den Dienst (einmal pro Prozess). Wird von app.py bei jedem Seitenaufruf gefahrlos aufgerufen."""
    global _dienst
    with _lock:
        if _dienst is None:
            _dienst = Dienst()
        return _dienst.starten()


def status_text():
    d = _dienst
    if not einstellungen()["an"] or not d:
        return None
    if d.laeuft:
        return d.aktuell or "Prüft gerade die Mails …"
    teile = []
    if d.zuletzt:
        teile.append(f"Zuletzt geprüft {d.zuletzt:%H:%M}")
    if d.naechster:
        heute = d.naechster.date() == dt.date.today()
        tag = "" if heute else ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[d.naechster.weekday()] + " "
        teile.append(f"nächstes Mal {tag}{d.naechster:%H:%M}")
    if d.gesamt_mails:
        teile.append(f"{d.gesamt_mails} neue Mail{'s' if d.gesamt_mails != 1 else ''} eingeordnet")
    if d.gesamt_anhaenge:
        teile.append(f"{d.gesamt_anhaenge} {'Anhang' if d.gesamt_anhaenge == 1 else 'Anhänge'} ausgewertet")
    return " · ".join(teile) or "Läuft – erster Durchgang gleich"
