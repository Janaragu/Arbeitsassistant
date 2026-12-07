"""
mail_quelle.py – woher die Mails kommen (gekapselt, damit die Logik ohne Outlook testbar ist)

  OutlookQuelle  – lokal installiertes klassisches Outlook über COM (pywin32), keine Graph-API.
                   Liest Mails, legt Antworten nur als ENTWURF an (Save), sendet nie.
  dateien_lesen  – .eml und .txt ohne Outlook (Tests, Beispiele); .msg über Outlook, falls vorhanden.

Der Mailtext bleibt nur im Arbeitsspeicher (für die KI); gespeichert wird er nie.
"""

import datetime as dt
import email
import email.policy
import email.utils
import re
from dataclasses import dataclass, field
from pathlib import Path

TEXT_MAX = 6000          # mehr braucht die Einordnung nicht


@dataclass
class Mail:
    id: str
    betreff: str
    absender: str
    datum: dt.datetime
    text: str = field(repr=False)
    quelle: str = "datei"          # "outlook" oder "datei"
    ordner: str = ""
    postfach: str = ""
    gelesen: bool = True
    beantwortet: bool = False
    wichtig: bool = False          # Outlook-Wichtigkeit «hoch»


def _text_kuerzen(text):
    text = re.sub(r"\r\n?", "\n", text or "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:TEXT_MAX]


# -----------------------------------------------------------------------------
#  Outlook (COM)
# -----------------------------------------------------------------------------

class OutlookNichtVerfuegbar(Exception):
    pass


class OutlookQuelle:
    POSTEINGANG = 6          # olFolderInbox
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

    def ordner_liste(self, tiefe=3):
        """Posteingang und Unterordner als Pfade, z.B. «Posteingang/Lieferanten»."""
        start = self.ns.GetDefaultFolder(self.POSTEINGANG)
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

    def _ordner(self, pfad):
        ordner = self.ns.GetDefaultFolder(self.POSTEINGANG)
        for teil in pfad.split("/")[1:]:
            ordner = ordner.Folders.Item(teil)
        return ordner

    def mails(self, ordner_pfad, tage=7, max_anzahl=30):
        ordner = self._ordner(ordner_pfad)
        seit = (dt.datetime.now() - dt.timedelta(days=tage)).strftime("%d.%m.%Y %H:%M")
        items = ordner.Items
        items.Sort("[ReceivedTime]", True)
        try:
            items = items.Restrict(f"[ReceivedTime] >= '{seit}'")
        except Exception:  # noqa: BLE001 – Datumsformat je nach Ländereinstellung
            pass
        ergebnis = []
        for item in items:
            if len(ergebnis) >= max_anzahl:
                break
            if getattr(item, "Class", None) != self.OL_MAIL:
                continue
            empfangen = item.ReceivedTime
            datum = dt.datetime(empfangen.year, empfangen.month, empfangen.day, empfangen.hour, empfangen.minute)
            if datum < dt.datetime.now() - dt.timedelta(days=tage):
                break
            ergebnis.append(Mail(id=item.EntryID, betreff=item.Subject or "", absender=item.SenderName or "",
                                 datum=datum, text=_text_kuerzen(item.Body), quelle="outlook", ordner=ordner_pfad))
        return ergebnis

    # ---------- alle Postfächer (eigenes, Gruppen, freigegebene) ----------

    AUSLASSEN = re.compile(r"(?i)gelöscht|deleted|junk|spam|entwürfe|drafts|gesendet|sent items|postausgang|outbox|"
                           r"rss|conversation history|unterhaltungsverlauf|synchroni|sync issues|archiv.*suche")
    BEANTWORTET_TAG = "http://schemas.microsoft.com/mapi/proptag/0x10810003"   # PR_LAST_VERB_EXECUTED

    def postfaecher(self):
        """Namen aller eingebundenen Postfächer (eigenes Geschäftspostfach, Gruppen, freigegebene)."""
        return [self.ns.Stores.Item(i).DisplayName for i in range(1, self.ns.Stores.Count + 1)]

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
                    yield store.DisplayName, unterpfad, unter

    def _mail(self, item, postfach, pfad, mit_text):
        empfangen = item.ReceivedTime
        try:
            verb = item.PropertyAccessor.GetProperty(self.BEANTWORTET_TAG)
        except Exception:  # noqa: BLE001 – Eigenschaft fehlt, wenn nie beantwortet
            verb = 0
        return Mail(id=item.EntryID, betreff=item.Subject or "", absender=item.SenderName or "",
                    datum=dt.datetime(empfangen.year, empfangen.month, empfangen.day, empfangen.hour,
                                      empfangen.minute),
                    text=_text_kuerzen(item.Body) if mit_text else "", quelle="outlook", ordner=pfad,
                    postfach=postfach, gelesen=not item.UnRead, beantwortet=verb in (102, 103),
                    wichtig=item.Importance == 2)

    def mails_ueberall(self, tage=14, postfaecher=None, stichwort=None, max_anzahl=300, mit_text=True):
        """Mails der letzten `tage` Tage aus allen Mail-Ordnern der gewählten Postfächer, neueste zuerst.
        Mit `stichwort`: nur Mails mit dem Wort in Betreff, Text oder Absender (Outlook-Suche)."""
        grenze = dt.datetime.now() - dt.timedelta(days=tage)
        ergebnis = []
        for postfach, pfad, ordner in self._alle_ordner(postfaecher):
            items = ordner.Items
            if stichwort:
                w = stichwort.replace("'", "''")
                felder = ("subject", "textdescription", "fromname")
                filter_ = "@SQL=(" + " OR ".join(f'"urn:schemas:httpmail:{f}" LIKE \'%{w}%\'' for f in felder) + ")"
                try:
                    items = items.Restrict(filter_)
                except Exception:  # noqa: BLE001 – dann ohne Filter, unten wird nochmals geprüft
                    pass
            try:
                items.Sort("[ReceivedTime]", True)
            except Exception:  # noqa: BLE001
                pass
            for item in items:
                try:
                    if getattr(item, "Class", None) != self.OL_MAIL:
                        continue
                    empfangen = item.ReceivedTime
                    if dt.datetime(empfangen.year, empfangen.month, empfangen.day) < grenze.replace(
                            hour=0, minute=0, second=0, microsecond=0):
                        break                        # sortiert: ab hier nur noch ältere
                    m = self._mail(item, postfach, pfad, mit_text)
                except Exception:  # noqa: BLE001 – einzelne defekte Elemente überspringen
                    continue
                if stichwort and stichwort.lower() not in f"{m.betreff} {m.absender} {m.text}".lower():
                    continue
                ergebnis.append(m)
                if len(ergebnis) >= max_anzahl * 3:
                    break
        ergebnis.sort(key=lambda m: m.datum, reverse=True)
        return ergebnis[:max_anzahl]

    def entwurf_anlegen(self, mail_id, text):
        """Legt eine Antwort als ENTWURF an (im Ordner Entwürfe). Es wird nichts gesendet."""
        original = self.ns.GetItemFromID(mail_id)
        antwort = original.Reply()
        antwort.Body = text.rstrip() + "\n\n" + (antwort.Body or "")
        antwort.Save()                    # nur speichern – niemals .Send()
        return antwort.Subject

    def msg_lesen(self, pfad):
        item = self.ns.OpenSharedItem(str(Path(pfad).resolve()))
        empfangen = item.ReceivedTime
        return Mail(id=f"datei:{Path(pfad).name}", betreff=item.Subject or "", absender=item.SenderName or "",
                    datum=dt.datetime(empfangen.year, empfangen.month, empfangen.day, empfangen.hour, empfangen.minute),
                    text=_text_kuerzen(item.Body), quelle="datei")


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
    return Mail(id=f"datei:{name}", betreff=str(nachricht["Subject"] or ""), absender=name_absender,
                datum=datum, text=_text_kuerzen(text))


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
    return Mail(id=f"datei:{name}", betreff=felder.get("betreff", name), absender=felder.get("von", ""),
                datum=datum, text=_text_kuerzen(rumpf))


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
            return OutlookQuelle().msg_lesen(pfad)
    raise ValueError(f"Dateityp {endung} wird nicht unterstützt (.eml, .msg, .txt)")
