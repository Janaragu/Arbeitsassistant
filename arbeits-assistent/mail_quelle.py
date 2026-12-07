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
