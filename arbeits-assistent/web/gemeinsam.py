"""
web/gemeinsam.py – Hilfen für den Web-Server

- sauber(): Python-/pandas-Werte in JSON-taugliche Werte (NaN -> None, Datum -> Text)
- tabelle(): DataFrame -> {"spalten": [...], "zeilen": [...]}
- Outlook immer aus EINEM Thread ansprechen (COM-Objekte gehören zu ihrem Thread)
- Dateien, Downloads und Hintergrund-Aufträge im Arbeitsspeicher (nur dieser Laptop, weg nach Neustart)
"""

import contextvars
import datetime as dt
import math
import threading
import time
import traceback
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import Response

import kern

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


# -----------------------------------------------------------------------------
#  JSON
# -----------------------------------------------------------------------------
def sauber(v):
    """Rekursiv in JSON-taugliche Werte umwandeln."""
    if v is None or isinstance(v, (str, bool, int)):
        return v
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else v
    if isinstance(v, dict):
        return {str(k): sauber(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [sauber(x) for x in v]
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return None
    try:                                   # numpy / pandas
        import numpy as np
        import pandas as pd
        if v is pd.NaT:
            return None
        if isinstance(v, pd.Timestamp):
            return v.isoformat()
        if isinstance(v, np.integer):
            return int(v)
        if isinstance(v, np.floating):
            return sauber(float(v))
        if isinstance(v, np.bool_):
            return bool(v)
        if isinstance(v, np.ndarray):
            return [sauber(x) for x in v.tolist()]
        if pd.isna(v):
            return None
    except (ImportError, TypeError, ValueError):
        pass
    return str(v)


def tabelle(df, max_zeilen=None):
    """DataFrame -> {"spalten", "zeilen", "gesamt"} (Zeilen als Listen, in Spaltenreihenfolge)."""
    if df is None:
        return {"spalten": [], "zeilen": [], "gesamt": 0}
    teil = df if max_zeilen is None else df.head(max_zeilen)
    return {"spalten": [str(c) for c in df.columns],
            "zeilen": [[sauber(x) for x in zeile] for zeile in teil.itertuples(index=False, name=None)],
            "gesamt": int(len(df))}


def fehler(text, code=400):
    raise HTTPException(status_code=code, detail=text)


def datei_antwort(inhalt, dateiname, mime):
    return Response(content=inhalt, media_type=mime,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(dateiname)}"})


# -----------------------------------------------------------------------------
#  Outlook: ein eigener Thread für alle Aufrufe
# -----------------------------------------------------------------------------
_outlook_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="outlook")


# Outlook ist zu, hängt oder wurde gerade neu gestartet
OUTLOOK_WEG = {-2147023174, -2147023170, -2147417848, -2147417846, -2147221021, -2146959355, -2147418111}


def outlook_klartext(f):
    """Fehler von Outlook in einem lesbaren Satz statt (-2147352567, 'Ausnahmefehler …', (0, …), None)."""
    a = getattr(f, "args", ())
    if len(a) < 2 or not isinstance(a[0], int):
        return str(f)
    zusatz = a[2] if len(a) > 2 and isinstance(a[2], (tuple, list)) else ()
    if a[0] in OUTLOOK_WEG or (len(zusatz) > 5 and zusatz[5] in OUTLOOK_WEG):
        return "Outlook antwortet nicht. Bitte Outlook öffnen und nochmals versuchen."
    return str((zusatz[2] if len(zusatz) > 2 else None) or a[1] or f).strip()


def im_outlook_thread(fn, *args, **kwargs):
    """fn im Outlook-Thread ausführen und auf das Ergebnis warten (von dort aus gerufen: gleich ausführen)."""
    try:
        if threading.current_thread().name.startswith("outlook"):
            return fn(*args, **kwargs)
        return _outlook_pool.submit(fn, *args, **kwargs).result()
    except Exception as f:
        text = outlook_klartext(f)
        if text == str(f):
            raise
        raise RuntimeError(text) from f


def outlook(methode, *args, **kwargs):
    """Methode der Outlook-Quelle im Outlook-Thread aufrufen, z.B. outlook("mail_oeffnen", id, ...)."""
    import mail_quelle

    def lauf():
        return getattr(mail_quelle.outlook(), methode)(*args, **kwargs)
    return im_outlook_thread(lauf)


# -----------------------------------------------------------------------------
#  Dateien und Downloads im Arbeitsspeicher
# -----------------------------------------------------------------------------
class Ablage:
    """Kleiner Speicher mit Obergrenze (älteste fliegen raus)."""

    def __init__(self, max_anzahl=40):
        self.max = max_anzahl
        self._daten = OrderedDict()
        self._lock = threading.Lock()

    def neu(self, wert, schluessel=None):
        schluessel = schluessel or uuid.uuid4().hex[:16]
        with self._lock:
            self._daten[schluessel] = wert
            self._daten.move_to_end(schluessel)
            while len(self._daten) > self.max:
                self._daten.popitem(last=False)
        return schluessel

    def get(self, schluessel):
        with self._lock:
            wert = self._daten.get(schluessel)
        if wert is None:
            fehler("Diese Datei ist nicht mehr da (Tool neu gestartet?). Bitte nochmals hochladen.", 404)
        return wert


DATEIEN = Ablage(60)          # hochgeladene Dateien mit gelesenen Tabellen
DOWNLOADS = Ablage(80)        # fertige Dateien: {inhalt, name, mime}


def download_merken(inhalt, name, mime):
    return DOWNLOADS.neu({"inhalt": inhalt, "name": name, "mime": mime})


# -----------------------------------------------------------------------------
#  Hintergrund-Aufträge mit Fortschritt (Abfrage über /api/auftrag/{id})
# -----------------------------------------------------------------------------
class Auftrag:
    def __init__(self, fn):
        self.id = uuid.uuid4().hex[:12]
        self.anteil, self.text = 0.0, ""
        self.zwischen = None                     # was schon da ist (Stellen, der Text bisher), während es weitergeht
        self.schliessen = None                   # setzt ki.py: Verbindung zur KI trennen, wenn abgebrochen wird
        self.ergebnis, self.fehler = None, None
        self.laeuft, self.abbruch = True, False
        self.start = time.time()
        self._fn = fn

    def melden(self, anteil=None, text=None):
        if anteil is not None:
            self.anteil = max(0.0, min(1.0, anteil))
        if text is not None:
            self.text = text

    def abbrechen(self):
        self.abbruch = True
        if self.schliessen:
            self.schliessen()

    def _lauf(self):
        try:
            self.ergebnis = self._fn(self)
        except kern.LeseFehler as f:             # Datei kaputt oder geschützt: Satz für die Seite, nichts zu untersuchen
            self.fehler = str(f)
        except HTTPException as f:
            self.fehler = str(f.detail)
        except Exception as f:  # noqa: BLE001 – auf der Seite anzeigen
            traceback.print_exc()
            self.fehler = str(f)
        finally:
            self.laeuft = False

    def json(self):
        return {"id": self.id, "laeuft": self.laeuft, "anteil": self.anteil, "text": self.text,
                "fehler": self.fehler, "zwischen": sauber(self.zwischen) if self.laeuft else None, "ergebnis": sauber(self.ergebnis) if not self.laeuft else None,
                "sekunden": round(time.time() - self.start, 1)}


AUFTRAEGE = Ablage(30)


def auftrag_starten(fn):
    a = Auftrag(fn)
    AUFTRAEGE.neu(a, a.id)
    # mit dem Zusammenhang der Anfrage (welches Profil), der sonst im neuen Faden verloren geht
    threading.Thread(target=contextvars.copy_context().run, args=(a._lauf,), name=f"auftrag-{a.id}", daemon=True).start()
    return a
