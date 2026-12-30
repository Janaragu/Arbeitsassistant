"""
mail_quelle.py – woher die Mails kommen (gekapselt, damit die Logik ohne Outlook testbar ist)

  OutlookQuelle  – lokal installiertes klassisches Outlook über COM (pywin32), keine Graph-API.
                   Schnell: Listen über Folder.GetTable() (nur die nötigen Spalten, ein Aufruf pro Zeile),
                   der Mailtext wird erst gelesen, wenn er wirklich gebraucht wird.
                   Eigenes Postfach und Team-Postfach (eingebunden oder per Adresse).
                   Verlauf: ob eine Mail beantwortet/weitergeleitet wurde (Outlook-Markierung) und ob
                   danach etwas zum selben Thema gesendet wurde (Ordner «Gesendete Elemente»).
                   Öffnet Mails in Outlook. Legt Antworten nur als ENTWURF an (Save), sendet nie.
  dateien_lesen  – .eml und .txt ohne Outlook (Tests, Beispiele); .msg über Outlook, falls vorhanden.

Der Mailtext bleibt nur im Arbeitsspeicher (für die KI); gespeichert wird er nie.
"""

import datetime as dt
import email
import email.policy
import email.utils
import functools
import html
import re
import threading
import time
from pathlib import Path

TEXT_MAX = 6000          # mehr braucht die Einordnung nicht

# MAPI-Eigenschaften (Schema-Namen funktionieren in Tabellen immer)
PR_LAST_VERB_EXECUTED = "http://schemas.microsoft.com/mapi/proptag/0x10810003"      # 102/103 Antwort, 104 Weiterl.
PR_LAST_VERB_EXECUTION_TIME = "http://schemas.microsoft.com/mapi/proptag/0x10820040"
PR_CONVERSATION_TOPIC = "http://schemas.microsoft.com/mapi/proptag/0x0070001F"
PR_MESSAGE_CLASS = "http://schemas.microsoft.com/mapi/proptag/0x001A001F"
PR_DISPLAY_TO = "http://schemas.microsoft.com/mapi/proptag/0x0E04001F"
PR_HASATTACH = "http://schemas.microsoft.com/mapi/proptag/0x0E1B000B"               # Hat die Mail Anhänge? (auch Bilder in der Signatur)
# Tabellen liefern bei Exchange nur kurzlebige EntryIDs (gültig, solange die Tabelle lebt).
# Die dauerhafte ID kommt aus dieser Spalte (binär) – nur damit findet GetItemFromID später die richtige Mail.
PR_LONGTERM_ENTRYID_FROM_TABLE = "http://schemas.microsoft.com/mapi/proptag/0x66700102"

NUR_MAILS = f'@SQL="{PR_MESSAGE_CLASS}" LIKE \'IPM.Note%\''

VERB_ANTWORT = (102, 103)
VERB_WEITERGELEITET = 104

PRAEFIX = re.compile(r"^\s*((re|aw|wg|fw|fwd|antw|antwort|wtr|sv|vs|tr|r)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)


WEITERLEITUNG = re.compile(r"^\s*(wg|fw|fwd|tr|wtr)\s*:", re.IGNORECASE)


def _name_in(name, empfaenger):
    """Steht der Absender (Name oder Adresse) unter den Empfängern?"""
    teile = [t for t in re.split(r"[\s,;<>()\"']+", (name or "").lower()) if len(t) > 2]
    e = (empfaenger or "").lower()
    return any(t in e for t in teile)


def thema(betreff):
    """Betreff ohne «AW:», «RE:», «WG:» … – damit Antworten und Original zusammenfinden."""
    return re.sub(r"\s+", " ", PRAEFIX.sub("", betreff or "")).strip().lower()


def _smtp(adresse):
    """Nur normale Mail-Adressen behalten (interne Exchange-Adressen «/O=…» sind für die Zuordnung nutzlos)."""
    a = str(adresse or "").strip()
    return a if "@" in a and not a.startswith("/") else ""


class Mail:
    """Eine Mail. Bei Outlook wird der Text erst beim ersten Zugriff auf .text gelesen."""

    def __init__(self, id, betreff, absender, datum, text=None, quelle="datei", ordner="", postfach="",
                 gelesen=True, beantwortet=False, wichtig=False, store_id="", bereich="", lader=None,
                 weitergeleitet=False, beantwortet_am=None, absender_adresse=""):
        self.id, self.betreff, self.absender, self.datum = id, betreff, absender, datum
        self.absender_adresse = absender_adresse or ""     # nur echte Adressen (extern), für die PM-Zuordnung
        self._text = None if text is None else _text_kuerzen(text)
        self._lader = lader
        self.quelle, self.ordner, self.postfach, self.store_id, self.bereich = quelle, ordner, postfach, store_id, bereich
        self.hat_anhang = None             # True/False, None = unbekannt
        self.dateien = None                # [(Name, Bytes)] bei Mails aus Dateien
        self.gelesen, self.wichtig = gelesen, wichtig
        self.beantwortet, self.beantwortet_am = beantwortet, beantwortet_am
        self.weitergeleitet = weitergeleitet
        self.thema = thema(betreff)
        # Verlauf (wird von verlauf_ergaenzen bzw. verlauf_gruppieren gesetzt)
        self.gesendet_danach = []      # [{"zeit", "an", "betreff", "postfach", "id", "store_id", "lader"}]
        self.gesendet_thema = []       # alle gesendeten Mails zum selben Thema (auch vor dieser Mail)
        self.aeltere = []              # ältere Mails desselben Themas im selben Bereich
        self.antwort_von = ""          # «dir» oder Name des Team-Postfachs

    @property
    def text(self):
        if self._text is None:
            try:
                self._text = _text_kuerzen(self._lader()) if self._lader else ""
            except Exception:  # noqa: BLE001 – Mail gelöscht/verschoben: lieber leer als Absturz
                self._text = ""
        return self._text

    @text.setter
    def text(self, wert):
        self._text = _text_kuerzen(wert)

    @property
    def status(self):
        """«beantwortet», «weitergeleitet» oder «offen»"""
        if self.beantwortet or any(not g.get("weiterleitung") for g in self.gesendet_danach):
            return "beantwortet"
        if self.weitergeleitet or self.gesendet_danach:
            return "weitergeleitet"
        return "offen"

    def __repr__(self):
        return f"Mail({self.betreff!r}, {self.absender!r}, {self.datum:%d.%m.%Y %H:%M})"


def _text_kuerzen(text):
    text = re.sub(r"\r\n?", "\n", text or "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:TEXT_MAX]


def _dauerhafte_id(zeile):
    """Dauerhafte EntryID als Hex-Text; sonst die EntryID der Tabelle (bei PST-Dateien ist die schon dauerhaft)."""
    wert = zeile.get(PR_LONGTERM_ENTRYID_FROM_TABLE)
    if wert:
        if isinstance(wert, str):
            return wert.upper()
        try:
            return bytes(wert).hex().upper()
        except (TypeError, ValueError):
            pass
    return zeile["EntryID"]


def _zeit(wert, utc=False):
    """COM-Datum -> naive lokale datetime (None für «kein Datum» 01.01.4501)."""
    if wert is None or not hasattr(wert, "year") or wert.year > 4000:
        return None
    zeit = dt.datetime(wert.year, wert.month, wert.day, wert.hour, wert.minute)
    if utc:
        zeit = zeit.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    return zeit


# -----------------------------------------------------------------------------
#  Outlook (COM)
# -----------------------------------------------------------------------------

def _anhaenge_von(item, max_mb=25):
    import tempfile
    liste = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for i in range(1, item.Attachments.Count + 1):
            a = item.Attachments.Item(i)
            if getattr(a, "Type", 1) != 1:                          # 1 = normale Datei
                continue
            name = a.FileName or f"Anhang {i}"
            if Path(name).suffix.lower() in BILDER and a.Size < 60_000:
                continue                                            # Logos und Signatur-Bilder
            if a.Size > max_mb * 1e6:
                liste.append((name, None))
                continue
            pfad = Path(tmp) / f"{i}_{Path(name).name}"
            a.SaveAsFile(str(pfad))
            liste.append((name, pfad.read_bytes()))
    return liste


BILDER = (".png", ".jpg", ".jpeg", ".gif", ".bmp")


class OutlookNichtVerfuegbar(Exception):
    pass


_pro_thread = threading.local()


def outlook():
    """Eine OutlookQuelle pro Thread (COM-Objekte dürfen nicht zwischen Threads wandern)."""
    quelle = getattr(_pro_thread, "quelle", None)
    if quelle is None:
        quelle = _pro_thread.quelle = OutlookQuelle()
    return quelle


def _text_lesen(entry_id, store_id):
    return outlook().text_lesen(entry_id, store_id)


class OutlookQuelle:
    POSTEINGANG, GESENDET, KALENDER = 6, 5, 9
    OL_MAIL = 43             # olMail

    def __init__(self):
        try:
            import pythoncom
            import win32com.client
        except ImportError as e:
            raise OutlookNichtVerfuegbar("pywin32 fehlt (pip install pywin32)") from e
        pythoncom.CoInitialize()          # Streamlit ruft aus wechselnden Threads auf
        try:
            self.app = win32com.client.Dispatch("Outlook.Application")
            self.ns = self.app.GetNamespace("MAPI")
        except Exception as e:  # noqa: BLE001 – COM-Fehler sind sehr unterschiedlich
            raise OutlookNichtVerfuegbar(f"Outlook nicht erreichbar: {e}") from e
        self.dauer = {}                   # Messwerte der letzten Aufrufe (Sekunden)

    # ---------- Postfächer und Ordner ----------

    def postfaecher(self):
        """Namen aller eingebundenen Postfächer (eigenes Geschäftspostfach, Gruppen, freigegebene)."""
        return [self.ns.Stores.Item(i).DisplayName for i in range(1, self.ns.Stores.Count + 1)]

    def postfach_info(self):
        """[{"name", "standard"}] – das eigene (Standard-)Postfach zuerst."""
        try:
            standard = self.ns.DefaultStore.StoreID
        except Exception:  # noqa: BLE001
            standard = None
        info = []
        for i in range(1, self.ns.Stores.Count + 1):
            store = self.ns.Stores.Item(i)
            try:
                if store.ExchangeStoreType == 3:          # öffentliche Ordner
                    continue
            except Exception:  # noqa: BLE001
                pass
            info.append({"name": store.DisplayName, "standard": store.StoreID == standard})
        return sorted(info, key=lambda p: not p["standard"])

    def _store(self, postfach=None):
        if not postfach:
            return self.ns.DefaultStore
        for i in range(1, self.ns.Stores.Count + 1):
            store = self.ns.Stores.Item(i)
            if store.DisplayName == postfach:
                return store
        raise OutlookNichtVerfuegbar(f"Postfach «{postfach}» ist in Outlook nicht eingebunden")

    def _standardordner(self, postfach=None, adresse=None, art=6):
        """Posteingang (6) bzw. Gesendete (5) eines Postfachs. Mit `adresse`: freigegebenes Postfach,
        das nicht in Outlook eingebunden ist (GetSharedDefaultFolder, braucht Leserechte)."""
        if adresse:
            empfaenger = self.ns.CreateRecipient(adresse)
            if not empfaenger.Resolve():
                raise OutlookNichtVerfuegbar(f"Adresse «{adresse}» konnte in Outlook nicht aufgelöst werden")
            return self.ns.GetSharedDefaultFolder(empfaenger, art)
        return self._store(postfach).GetDefaultFolder(art)

    def ordner_liste(self, postfach=None, adresse=None, tiefe=3):
        """Posteingang und Unterordner als Pfade, z.B. «Posteingang/Lieferanten»."""
        start = self._standardordner(postfach, adresse)
        pfade = []

        def rein(ordner, pfad, t):
            pfade.append(pfad)
            if t <= 0:
                return
            for i in range(1, ordner.Folders.Count + 1):
                unter = ordner.Folders.Item(i)
                rein(unter, f"{pfad}/{unter.Name}", t - 1)

        rein(start, start.Name, tiefe)
        return pfade

    def _ordner(self, pfad, postfach=None, adresse=None):
        ordner = self._standardordner(postfach, adresse)
        for teil in pfad.split("/")[1:]:
            ordner = ordner.Folders.Item(teil)
        return ordner

    def _unterordner(self, ordner, pfad, tiefe=3):
        yield ordner, pfad
        if tiefe <= 0:
            return
        for i in range(1, ordner.Folders.Count + 1):
            unter = ordner.Folders.Item(i)
            yield from self._unterordner(unter, f"{pfad}/{unter.Name}", tiefe - 1)

    # ---------- schnelles Lesen über Tabellen ----------

    def _zeilen(self, ordner, spalten, sortierung, filter_=NUR_MAILS):
        """Zeilen einer Outlook-Tabelle, neueste zuerst, als dict. Ein COM-Aufruf pro Zeile."""
        self.filter_aktiv = bool(filter_)
        try:
            tabelle = ordner.GetTable(filter_) if filter_ else ordner.GetTable()
        except Exception:  # noqa: BLE001 – Filter nicht unterstützt: ohne Filter, Klasse unten prüfen
            tabelle = ordner.GetTable()
            filter_ = None
            self.filter_aktiv = False
        tabelle.Columns.RemoveAll()
        namen = list(spalten) + ([] if filter_ else [PR_MESSAGE_CLASS])
        for s in namen:
            tabelle.Columns.Add(s)
        tabelle.Sort(sortierung, True)
        while not tabelle.EndOfTable:
            werte = tabelle.GetNextRow().GetValues()
            zeile = dict(zip(namen, werte))
            if not filter_ and not str(zeile.get(PR_MESSAGE_CLASS) or "").startswith("IPM.Note"):
                continue
            yield zeile

    EINGANG_SPALTEN = ("EntryID", PR_LONGTERM_ENTRYID_FROM_TABLE, "Subject", "SenderName", "SenderEmailAddress",
                       "ReceivedTime", "UnRead",
                       "Importance", PR_LAST_VERB_EXECUTED, PR_LAST_VERB_EXECUTION_TIME, PR_HASATTACH)

    def _mail_aus_zeile(self, z, store_id, postfach, pfad, bereich=""):
        verb = z.get(PR_LAST_VERB_EXECUTED) or 0
        eid = _dauerhafte_id(z)
        m = Mail(id=eid, betreff=z.get("Subject") or "", absender=z.get("SenderName") or "",
                    datum=_zeit(z.get("ReceivedTime")) or dt.datetime.now(), quelle="outlook", ordner=pfad,
                    postfach=postfach, store_id=store_id, bereich=bereich,
                    gelesen=not z.get("UnRead"), wichtig=z.get("Importance") == 2,
                    beantwortet=verb in VERB_ANTWORT, weitergeleitet=verb == VERB_WEITERGELEITET,
                    beantwortet_am=_zeit(z.get(PR_LAST_VERB_EXECUTION_TIME), utc=True),
                    lader=functools.partial(_text_lesen, eid, store_id),
                    absender_adresse=_smtp(z.get("SenderEmailAddress")))
        m.hat_anhang = None if z.get(PR_HASATTACH) is None else bool(z[PR_HASATTACH])
        return m

    def mails(self, ordner_pfad=None, tage=7, max_anzahl=30, postfach=None, adresse=None, unterordner=False,
              bereich="", verlauf=True):
        """Mails der letzten `tage` Tage, neueste zuerst. Text wird erst bei Bedarf gelesen.

        verlauf=True: zusätzlich «Gesendete Elemente» prüfen (eigenes Postfach und dieses Postfach)."""
        t0 = time.time()
        ordner = self._ordner(ordner_pfad, postfach, adresse) if ordner_pfad else self._standardordner(postfach, adresse)
        store = ordner.Store
        store_id, name = store.StoreID, (adresse or postfach or store.DisplayName)
        grenze = dt.datetime.now() - dt.timedelta(days=tage)
        ergebnis = []
        quellen = self._unterordner(ordner, ordner_pfad or ordner.Name) if unterordner else [(ordner, ordner_pfad or ordner.Name)]
        for o, pfad in quellen:
            for z in self._zeilen(o, self.EINGANG_SPALTEN, "[ReceivedTime]"):
                datum = _zeit(z.get("ReceivedTime"))
                if datum and datum < grenze:
                    break                               # sortiert: ab hier nur noch ältere
                ergebnis.append(self._mail_aus_zeile(z, store_id, name, pfad, bereich))
                if len(ergebnis) >= max_anzahl * 4:
                    break
        ergebnis.sort(key=lambda m: m.datum, reverse=True)
        ergebnis = ergebnis[:max_anzahl]
        self.dauer["lesen"] = round(time.time() - t0, 2)
        if verlauf and ergebnis:
            t1 = time.time()
            self.verlauf_ergaenzen(ergebnis, postfach=postfach, adresse=adresse)
            self.dauer["verlauf"] = round(time.time() - t1, 2)
        return ergebnis

    # ---------- Verlauf: wurde schon geantwortet? ----------

    GESENDET_SPALTEN = ("EntryID", PR_LONGTERM_ENTRYID_FROM_TABLE, "Subject", "SentOn", PR_CONVERSATION_TOPIC,
                        PR_DISPLAY_TO)

    def gesendete(self, tage, postfach=None, adresse=None):
        """Gesendete Mails der letzten `tage` Tage (nur Kopfdaten)."""
        try:
            ordner = self._standardordner(postfach, adresse, art=self.GESENDET)
            store_id = ordner.Store.StoreID
        except Exception:  # noqa: BLE001 – Team-Postfach ohne eigenen Gesendet-Ordner oder ohne Rechte
            return []
        grenze = dt.datetime.now() - dt.timedelta(days=tage)
        name = adresse or postfach or ""
        liste = []
        try:
            for z in self._zeilen(ordner, self.GESENDET_SPALTEN, "[SentOn]"):
                zeit = _zeit(z.get("SentOn"))
                if zeit and zeit < grenze:
                    break
                liste.append({"zeit": zeit, "an": z.get(PR_DISPLAY_TO) or "", "betreff": z.get("Subject") or "",
                              "thema": thema(z.get(PR_CONVERSATION_TOPIC) or z.get("Subject")),
                              "weiterleitung": bool(WEITERLEITUNG.match(z.get("Subject") or "")),
                              "postfach": name, "id": _dauerhafte_id(z), "store_id": store_id,
                              "lader": functools.partial(_text_lesen, _dauerhafte_id(z), store_id)})
        except Exception:  # noqa: BLE001
            return liste
        return liste

    def verlauf_ergaenzen(self, mails, postfach=None, adresse=None, extra_tage=14):
        """Setzt pro Mail `gesendet_danach` (gesendete Mails zum selben Thema nach Eingang) und `antwort_von`.
        Geprüft werden das eigene Postfach und die Postfächer der Mails (Team), bzw. das angegebene."""
        if not mails:
            return mails
        tage = (dt.datetime.now() - min(m.datum for m in mails)).days + extra_tage
        gesendet = self.gesendete(tage)                                   # eigenes Postfach
        for g in gesendet:
            g["postfach"] = "dir"
        try:
            eigenes = self.ns.DefaultStore.DisplayName
        except Exception:  # noqa: BLE001
            eigenes = None
        weitere = [(None, adresse)] if adresse else [(postfach, None)] if postfach else []
        if not weitere:
            weitere = [(n, None) for n in sorted({m.postfach for m in mails if m.quelle == "outlook" and m.postfach})]
        for name, adr in weitere:
            if (adr or name) and (adr or name) != eigenes:
                gesendet += self.gesendete(tage, name, adr)
        nach_thema = {}
        for g in gesendet:
            nach_thema.setdefault(g["thema"], []).append(g)
        for m in mails:
            if not m.thema:
                continue
            # gleiches Thema; Antworten nur, wenn sie an den Absender gingen (Weiterleitungen immer)
            passend = sorted((g for g in nach_thema.get(m.thema, []) if g["zeit"]
                              and (g["weiterleitung"] or not g["an"] or not m.absender
                                   or _name_in(m.absender, g["an"]))),
                             key=lambda g: g["zeit"])
            m.gesendet_thema = passend
            danach = [g for g in passend if g["zeit"] >= m.datum]
            m.gesendet_danach = danach
            if danach:
                m.antwort_von = danach[-1]["postfach"]
            elif m.beantwortet or m.weitergeleitet:
                eigene_mail = m.bereich == "mein" or (not m.bereich and (not eigenes or m.postfach == eigenes))
                m.antwort_von = "dir" if eigene_mail and m.bereich != "team" else "Team"
        return mails

    def _item(self, entry_id, store_id=""):
        return self.ns.GetItemFromID(entry_id, store_id) if store_id else self.ns.GetItemFromID(entry_id)

    def text_lesen(self, entry_id, store_id=""):
        return self._item(entry_id, store_id).Body

    def _suchen(self, betreff, datum, store_id=""):
        """Ersatzweg, falls die ID nicht mehr passt: Mail im Posteingang über Betreff und Eingangszeit finden."""
        store = next((self.ns.Stores.Item(i) for i in range(1, self.ns.Stores.Count + 1)
                      if self.ns.Stores.Item(i).StoreID == store_id), None) if store_id else None
        posteingang = (store or self.ns.DefaultStore).GetDefaultFolder(self.POSTEINGANG)
        ordner = [o for o, _ in self._unterordner(posteingang, posteingang.Name, 2)]
        w = (betreff or "").replace("'", "''")
        for o in ordner:
            try:
                treffer = o.Items.Restrict(f"[Subject] = '{w}'")
            except Exception:  # noqa: BLE001
                continue
            for item in treffer:
                zeit = _zeit(getattr(item, "ReceivedTime", None))
                if datum is None or (zeit and abs((zeit - datum).total_seconds()) <= 120):
                    return item
        return None

    def oeffnen(self, entry_id, store_id="", betreff=None, datum=None):
        """Zeigt die Mail im Outlook-Hauptfenster: Ordner öffnen, Mail markieren, Fenster nach vorne.
        Geht das nicht (z.B. Ansicht gefiltert), öffnet sie sich in einem eigenen Fenster.
        Rückgabe: «markiert» oder «geöffnet»."""
        item = None
        try:
            item = self._item(entry_id, store_id)
            if betreff is not None and (item.Subject or "") != betreff:
                item = None                          # falsche Mail erwischt
        except Exception:  # noqa: BLE001 – ID ungültig (z.B. Mail verschoben)
            item = None
        if item is None and betreff is not None:
            item = self._suchen(betreff, datum, store_id)
        if item is None:
            raise OutlookNichtVerfuegbar("Mail nicht gefunden – wurde sie verschoben oder gelöscht?")

        try:
            ordner = item.Parent
            explorer = self.app.ActiveExplorer()
            neu = explorer is None
            if neu:
                explorer = ordner.GetExplorer()
            explorer.CurrentFolder = ordner
            for _ in range(5):                       # die Ansicht braucht einen Moment zum Laden
                try:
                    explorer.ClearSelection()
                    explorer.AddToSelection(item)
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(0.3)
            else:
                raise RuntimeError("nicht in der Ansicht")
            if neu:
                explorer.Display()
            try:
                if explorer.WindowState == 1:        # minimiert -> normal
                    explorer.WindowState = 2
            except Exception:  # noqa: BLE001
                pass
            explorer.Activate()
            return "markiert"
        except Exception:  # noqa: BLE001 – dann eben im eigenen Fenster
            item.Display(False)
            try:
                item.GetInspector.Activate()
            except Exception:  # noqa: BLE001
                pass
            return "geöffnet"

    # ---------- alle Postfächer (für den Chat) ----------

    AUSLASSEN = re.compile(r"(?i)gelöscht|deleted|junk|spam|entwürfe|drafts|gesendet|sent items|postausgang|outbox|"
                           r"rss|conversation history|unterhaltungsverlauf|synchroni|sync issues|archiv.*suche")

    def _alle_ordner(self, postfaecher=None):
        """(Postfach, Ordnerpfad, Ordner) für alle Mail-Ordner; Gelöschte, Junk, Entwürfe, Gesendete,
        Postausgang werden übersprungen."""
        for i in range(1, self.ns.Stores.Count + 1):
            store = self.ns.Stores.Item(i)
            if postfaecher and store.DisplayName not in postfaecher:
                continue
            auslassen = set()
            for nr in (3, 4, 5, 16, 23):            # Gelöscht, Postausgang, Gesendet, Entwürfe, Junk
                try:
                    auslassen.add(store.GetDefaultFolder(nr).EntryID)
                except Exception:  # noqa: BLE001 – Gruppen-Postfächer haben nicht alle Standardordner
                    pass
            try:
                stapel = [(store.GetRootFolder(), "")]
            except Exception:  # noqa: BLE001
                continue
            while stapel:
                ordner, pfad = stapel.pop()
                for j in range(1, ordner.Folders.Count + 1):
                    unter = ordner.Folders.Item(j)
                    try:
                        if (unter.EntryID in auslassen or unter.DefaultItemType != 0
                                or self.AUSLASSEN.search(unter.Name)):
                            continue
                    except Exception:  # noqa: BLE001
                        continue
                    unterpfad = f"{pfad}/{unter.Name}" if pfad else unter.Name
                    stapel.append((unter, unterpfad))
                    yield store, unterpfad, unter

    def mails_ueberall(self, tage=14, postfaecher=None, stichwort=None, max_anzahl=300, mit_text=True):
        """Mails der letzten `tage` Tage aus allen Mail-Ordnern der gewählten Postfächer, neueste zuerst.
        Mit `stichwort`: nur Mails mit dem Wort in Betreff, Text oder Absender (Outlook-Suche in der Tabelle).
        Schnell: pro Ordner eine Tabelle, Text erst bei Bedarf (mit_text bleibt für Kompatibilität)."""
        t0 = time.time()
        grenze = dt.datetime.now() - dt.timedelta(days=tage)
        filter_ = NUR_MAILS
        if stichwort:
            w = stichwort.replace("'", "''")
            felder = ("subject", "textdescription", "fromname")
            filter_ = (f'@SQL="{PR_MESSAGE_CLASS}" LIKE \'IPM.Note%\' AND ('
                       + " OR ".join(f'"urn:schemas:httpmail:{f}" LIKE \'%{w}%\'' for f in felder) + ")")
        ergebnis = []
        wort = (stichwort or "").lower()
        for store, pfad, ordner in self._alle_ordner(postfaecher):
            try:
                store_id = store.StoreID
                zeilen = self._zeilen(ordner, self.EINGANG_SPALTEN, "[ReceivedTime]", filter_)
                for z in zeilen:
                    datum = _zeit(z.get("ReceivedTime"))
                    if datum and datum.date() < grenze.date():
                        break                        # sortiert: ab hier nur noch ältere
                    m = self._mail_aus_zeile(z, store_id, store.DisplayName, pfad)
                    # Hat Outlook den Stichwort-Filter nicht übernommen, hier selbst prüfen (Text nur bei Bedarf)
                    if wort and not self.filter_aktiv and wort not in f"{m.betreff} {m.absender}".lower() \
                            and wort not in m.text.lower():
                        continue
                    ergebnis.append(m)
                    if len(ergebnis) >= max_anzahl * 3:
                        break
            except Exception:  # noqa: BLE001 – einzelne Ordner ohne Rechte überspringen
                continue
        ergebnis.sort(key=lambda m: m.datum, reverse=True)
        ergebnis = ergebnis[:max_anzahl]
        try:
            self.verlauf_ergaenzen(ergebnis)
        except Exception:  # noqa: BLE001 – Verlauf ist ein Zusatz
            pass
        self.dauer["chat_suche"] = round(time.time() - t0, 2)
        return ergebnis

    # ---------- Entwürfe und Dateien ----------

    def entwurf_anlegen(self, mail_id, text, store_id=""):
        """Legt eine Antwort als ENTWURF an (im Ordner Entwürfe). Es wird nichts gesendet."""
        original = self._item(mail_id, store_id)
        antwort = original.Reply()
        antwort.Body = text.rstrip() + "\n\n" + (antwort.Body or "")
        antwort.Save()                    # nur speichern – niemals .Send()
        return antwort.Subject

    def termine(self, von=None, tage=1, person=None, max_anzahl=200):
        """Kalendertermine von `von` (Standard: heute 00:00) über `tage` Tage, Serien eingeschlossen.
        Mit `person` (Name oder Adresse): freigegebener Kalender dieser Person – braucht ihre Freigabe in Outlook.
        Rückgabe: [{start, ende, betreff, ort, ganztag, organisator, absage}], nach Beginn sortiert."""
        von = von or dt.datetime.combine(dt.date.today(), dt.time())
        bis = von + dt.timedelta(days=tage)
        ordner = self._standardordner(adresse=person, art=self.KALENDER) if person else \
            self.ns.GetDefaultFolder(self.KALENDER)
        items = ordner.Items
        items.IncludeRecurrences = True                   # Serientermine einzeln liefern
        items.Sort("[Start]")
        gefiltert = None
        for fmt in ("%d.%m.%Y %H:%M", "%m/%d/%Y %I:%M %p"):  # Outlook will das Datum im Format der Spracheinstellung
            try:
                gefiltert = items.Restrict(f"[Start] < '{bis.strftime(fmt)}' AND [End] > '{von.strftime(fmt)}'")
                break
            except Exception:  # noqa: BLE001
                continue
        quelle = gefiltert if gefiltert is not None else items
        liste = []
        for i, t in enumerate(quelle):
            if i >= max_anzahl:
                break
            start, ende = _zeit(t.Start), _zeit(t.End)
            if not start or start >= bis or (ende and ende <= von):
                if start and start >= bis and gefiltert is None:
                    break                                  # ohne Filter: sortiert, also fertig
                continue
            liste.append({"start": start, "ende": ende, "betreff": t.Subject or "(ohne Titel)",
                          "ort": getattr(t, "Location", "") or "", "ganztag": bool(getattr(t, "AllDayEvent", False)),
                          "organisator": getattr(t, "Organizer", "") or "",
                          "absage": (t.Subject or "").lower().startswith(("abgesagt", "canceled", "cancelled"))})
        return sorted(liste, key=lambda x: x["start"])

    def mail_oeffnen(self, entry_id, store_id="", betreff=None, datum=None):
        """Die Mail in Outlook in einem eigenen Fenster öffnen (nur anzeigen, nichts ändern)."""
        if isinstance(datum, str):
            try:
                datum = dt.datetime.fromisoformat(datum)
            except ValueError:
                datum = None
        item = self._item_sicher(entry_id, store_id, betreff, datum)
        item.Display()
        try:
            item.GetInspector.Activate()                  # Fenster nach vorne holen
        except Exception:  # noqa: BLE001
            pass
        return True

    def _item_sicher(self, entry_id, store_id="", betreff=None, datum=None):
        """Mail über die ID holen; passt sie nicht (verschoben), über Betreff und Datum suchen."""
        item = None
        try:
            item = self._item(entry_id, store_id)
            if betreff is not None and (item.Subject or "") != betreff:
                item = None
        except Exception:  # noqa: BLE001 – ID ungültig (z.B. Mail verschoben)
            item = None
        if item is None and betreff is not None:
            item = self._suchen(betreff, datum, store_id)
        if item is None:
            raise RuntimeError("Mail in Outlook nicht gefunden (verschoben oder gelöscht?)")
        return item

    def anhaenge(self, entry_id, store_id="", betreff=None, datum=None, max_mb=25):
        """Anhänge einer Mail als [(name, bytes)]. Eingebettete Bilder (Logos in Signaturen) und eingebettete
        Mails werden übersprungen. Die Dateien liegen nur kurz in einem temporären Ordner."""
        return _anhaenge_von(self._item_sicher(entry_id, store_id, betreff, datum), max_mb)

    def antwort_fenster(self, entry_id, text, art="antworten", store_id="", an="", betreff=None, datum=None):
        """Öffnet in Outlook ein Antwort-, Allen-antworten- oder Weiterleiten-Fenster mit dem Text oben drin.
        Die Signatur und der Verlauf bleiben darunter. Gesendet wird NICHTS – das macht man selbst in Outlook."""
        item = self._item_sicher(entry_id, store_id, betreff, datum)
        neu = {"allen_antworten": item.ReplyAll, "weiterleiten": item.Forward}.get(art, item.Reply)()
        if art == "weiterleiten" and an:
            neu.To = an
            try:
                neu.Recipients.ResolveAll()          # Name -> Adresse aus dem Adressbuch, wenn eindeutig
            except Exception:  # noqa: BLE001
                pass
        neu.Display()                                 # erst anzeigen: dann fügt Outlook die Signatur ein
        absaetze = "".join(f"<p style=\"margin:0 0 10px\">{html.escape(z).replace(chr(10), '<br>')}</p>"
                           for z in re.split(r"\n\s*\n", text.strip()))
        block = f'<div style="font-family:Calibri,Arial,sans-serif;font-size:11pt">{absaetze}</div>'
        alt = neu.HTMLBody or ""
        treffer = re.search(r"<body[^>]*>", alt, re.IGNORECASE)
        neu.HTMLBody = alt[:treffer.end()] + block + alt[treffer.end():] if treffer else block + alt
        try:
            neu.GetInspector.Activate()               # Fenster nach vorne
        except Exception:  # noqa: BLE001
            pass
        return neu.Subject

    def msg_lesen(self, pfad):
        item = self.ns.OpenSharedItem(str(Path(pfad).resolve()))
        m = Mail(id=f"datei:{Path(pfad).name}", betreff=item.Subject or "", absender=item.SenderName or "",
                 datum=_zeit(item.ReceivedTime) or dt.datetime.now(), text=item.Body, quelle="datei",
                 absender_adresse=_smtp(getattr(item, "SenderEmailAddress", "")))
        try:
            m.dateien = _anhaenge_von(item)
        except Exception:  # noqa: BLE001 – die Mail selbst ist lesbar
            m.dateien = []
        m.hat_anhang = bool(m.dateien)
        return m


def gesendet_text(g):
    """Text einer gesendeten Mail (aus verlauf_ergaenzen), einmal gelesen und gemerkt."""
    if "text" not in g:
        try:
            g["text"] = _text_kuerzen(g["lader"]()) if g.get("lader") else ""
        except Exception:  # noqa: BLE001
            g["text"] = ""
    return g["text"]


def outlook_vorhanden():
    """Ist Outlook registriert? (ohne Outlook zu starten)"""
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Outlook.Application\CurVer").Close()
        import win32com.client  # noqa: F401
        return True
    except (ImportError, OSError):
        return False


# -----------------------------------------------------------------------------
#  Verlauf ohne Outlook: Mails desselben Themas bündeln
# -----------------------------------------------------------------------------

def verlauf_gruppieren(mails):
    """Pro Thema nur die neueste Mail behalten; die älteren hängen an `.aeltere`.
    So wird jeder Verlauf einmal (im Zusammenhang) eingeordnet statt jede Nachricht einzeln."""
    gruppen = {}
    for m in sorted(mails, key=lambda m: m.datum, reverse=True):
        schluessel = (m.bereich, m.thema or m.id)
        if schluessel in gruppen:
            gruppen[schluessel].aeltere.append(m)
        else:
            m.aeltere = []
            gruppen[schluessel] = m
    return list(gruppen.values())


# -----------------------------------------------------------------------------
#  Dateien (.eml, .txt, .msg)
# -----------------------------------------------------------------------------

def _eml(name, inhalt):
    nachricht = email.message_from_bytes(inhalt, policy=email.policy.default)
    teil = nachricht.get_body(preferencelist=("plain", "html"))
    text = teil.get_content() if teil else ""
    if teil is not None and teil.get_content_type() == "text/html":
        text = re.sub(r"<[^>]+>", " ", text)
    try:
        datum = email.utils.parsedate_to_datetime(nachricht["Date"]).replace(tzinfo=None)
    except (TypeError, ValueError):
        datum = dt.datetime.now()
    absender = nachricht["From"]
    name_absender = absender.addresses[0].display_name or absender.addresses[0].addr_spec if absender else ""
    m = Mail(id=f"datei:{name}", betreff=str(nachricht["Subject"] or ""), absender=name_absender,
             datum=datum, text=text, absender_adresse=absender.addresses[0].addr_spec if absender else "")
    m.dateien = []
    for t in nachricht.iter_attachments():
        inhalt_t = t.get_payload(decode=True) or b""
        dateiname = t.get_filename() or ""
        if dateiname and inhalt_t and not (Path(dateiname).suffix.lower() in BILDER and len(inhalt_t) < 60_000):
            m.dateien.append((dateiname, inhalt_t))
    m.hat_anhang = bool(m.dateien)
    return m


def _txt(name, inhalt):
    """Einfaches Textformat: Kopfzeilen «Betreff:», «Von:», «Datum:» (TT.MM.JJJJ), dann Leerzeile, dann Text."""
    text = inhalt.decode("utf-8", errors="replace")
    kopf, _, rumpf = text.partition("\n\n")
    felder = {}
    for zeile in kopf.splitlines():
        if ":" in zeile:
            k, v = zeile.split(":", 1)
            felder[k.strip().lower()] = v.strip()
    try:
        datum = dt.datetime.strptime(felder.get("datum", ""), "%d.%m.%Y %H:%M")
    except ValueError:
        try:
            datum = dt.datetime.strptime(felder.get("datum", ""), "%d.%m.%Y")
        except ValueError:
            datum = dt.datetime.now()
    m = Mail(id=f"datei:{name}", betreff=felder.get("betreff", name), absender=felder.get("von", ""), datum=datum, text=rumpf)
    m.hat_anhang, m.dateien = False, []
    return m


def datei_lesen(name, inhalt):
    endung = Path(name).suffix.lower()
    if endung == ".eml":
        return _eml(name, inhalt)
    if endung == ".txt":
        return _txt(name, inhalt)
    if endung == ".msg":
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            pfad = Path(tmp) / Path(name).name
            pfad.write_bytes(inhalt)
            return outlook().msg_lesen(pfad)
    raise ValueError(f"Dateityp {endung} wird nicht unterstützt (.eml, .msg, .txt)")
