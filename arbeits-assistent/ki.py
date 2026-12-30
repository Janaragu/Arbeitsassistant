"""
ki.py – alle Aufrufe der lokalen KI (Ollama) laufen über dieses Modul

  - weckt die KI selbst (startet Ollama, lädt das Modell) und hält sie wach, solange das Tool offen ist
  - nimmt jedes installierte Modell: je nach Aufgabe, freiem Arbeitsspeicher und gemessenem Tempo das schnelle oder das gründliche
  - Fragen von dir gehen vor: Arbeit im Hintergrund (Mails einordnen, Anhänge lesen) macht so lange Pause
  - Antworten kommen Wort für Wort (text_anfrage)
  - klappt etwas nicht, steht der Grund in einem verständlichen Satz (KiNichtVerfuegbar, lage())

Nur lokal: Anfragen gehen ausschliesslich an Ollama auf diesem Laptop.
"""

import ctypes
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlsplit

# 127.0.0.1 statt «localhost»: Windows probiert sonst zuerst IPv6 und verliert bei jeder Anfrage bis zu zwei Sekunden
OLLAMA_URL = os.environ.get("ARBEITS_ASSISTENT_OLLAMA") or "http://127.0.0.1:11434"
DATEN = Path(os.environ.get("ARBEITS_ASSISTENT_DATEN") or Path(__file__).resolve().parent / "daten")
EINSTELLUNGEN_DATEI = DATEN / "einstellungen.json"
TEMPO_DATEI = DATEN / "ki_tempo.json"

MODELLE = {"klein": "qwen2.5:3b", "gross": "qwen2.5:7b"}          # empfohlen; andere installierte Modelle gehen auch (modelle())
KEIN_CHAT = re.compile(r"embed|bge-|minilm|paraphrase|rerank|\be5-|gte-", re.IGNORECASE)     # nur für die Suche, kann nicht antworten

# Aufgabe -> (Beschriftung, Standardgrösse)
AUFGABEN = {
    "spalten_zuordnen": ("Spalten zuordnen", "klein"),
    "mail_einordnen": ("Mail einordnen", "klein"),
    "chat_verstehen": ("Chat: Frage verstehen", "klein"),
    "chat_antwort": ("Chat: allgemeine Antwort", "klein"),
    "mail_zusammenfassen": ("Chat: Mail zusammenfassen", "klein"),
    "antwort_entwurf": ("Antwortentwurf", "gross"),
    "text_aus_pdf": ("Artikel aus PDF-Text lesen", "gross"),
    "datenblatt": ("Datenblatt auswerten", "gross"),
    "wissen_antwort": ("Frage zu Dokumenten", "gross"),
    "chat_frei": ("Chat: Texte schreiben und erklären", "gross"),
    "anhang_zusammenfassen": ("Mail-Anhang zusammenfassen", "klein"),
    "trend_einordnen": ("Trends: Meldung zusammenfassen", "klein"),
}

# Einbettungsmodell für die Suche in eigenen Dokumenten (mehrsprachig, gut für Deutsch); optional
EINBETTUNG_STANDARD = "bge-m3"

# Kontextfenster (so viel muss hineinpassen) und maximale Antwortlänge pro Aufgabe. Ist das Modell schon mit einem grösseren Fenster
# geladen, bleibt es dabei: Ein anderes Fenster würde das Modell jedes Mal neu laden.
GRENZEN = {
    "mail_einordnen": {"num_ctx": 4096, "num_predict": 450},       # ganzer Verlauf
    "mail_zusammenfassen": {"num_ctx": 4096, "num_predict": 300},
    "chat_verstehen": {"num_ctx": 4096, "num_predict": 200},
    "chat_antwort": {"num_ctx": 4096, "num_predict": 400},
    "wissen_antwort": {"num_ctx": 4096, "num_predict": 500},
    "chat_frei": {"num_ctx": 4096, "num_predict": 700},
    "antwort_entwurf": {"num_ctx": 6144, "num_predict": 1000},
    "anhang_zusammenfassen": {"num_ctx": 4096, "num_predict": 400},
    "trend_einordnen": {"num_ctx": 4096, "num_predict": 200},
    "text_aus_pdf": {"num_ctx": 8192, "num_predict": 4500},        # ein Stück Seitentext, viele Felder pro Artikel
}
KONTEXT_NORMAL, KONTEXT_GROSS = 4096, 8192

# So lange darf es dauern, bis das erste Wort kommt (Sekunden). Der erste Aufruf lädt das Modell.
TIMEOUT = {"klein": 300, "gross": 600}
PUFFER_GB = 2.0          # so viel Arbeitsspeicher bleibt neben dem gründlichen Modell frei (Outlook, Teams, Browser)
PUFFER_KLEIN_GB = 0.2    # beim kleinsten Modell reicht weniger, sonst gäbe es gar keine Antwort
KONTEXT_GB = 0.5         # Zusatzbedarf über der Dateigrösse des Modells (Kontext, Laufzeit)
NOTFALL_GB = 0.75        # darunter gibt die wache KI den Speicher zurück, damit Outlook und Excel flüssig bleiben
WACH_MINUTEN = 15        # so lange bleibt das Modell nach der letzten Verlängerung geladen
ZU_LANGSAM_S = 45        # dauert eine Antwort mit dem gründlichen Modell länger, antwortet das schnelle

STANDARD = {
    "modellwahl": "auto",              # "auto" oder ein Modellname
    "modelle": {"klein": "", "gross": ""},   # eigene Wahl; leer = von selbst
    "wach": True,                      # KI wach halten, solange das Tool offen ist
    "entladen_minuten": 5,             # nur wenn «wach» aus ist
    "cpu_kerne": max(2, (os.cpu_count() or 4) // 2),
    "aufgaben": {a: g for a, (_, g) in AUFGABEN.items()},
}

VERLAUF = deque(maxlen=20)   # letzte Aufrufe: {aufgabe, modell, sekunden, hinweis, ok}


class KiNichtVerfuegbar(Exception):
    """Keine KI nutzbar. Der Text ist für die Oberfläche gedacht; art: aus, fehlt, modell, speicher, zeit, abbruch, fehler."""

    def __init__(self, text, art="fehler"):
        super().__init__(text)
        self.art = art


class _Unterbrochen(Exception):
    """Hintergrund-Arbeit macht Platz für eine Frage."""


# -----------------------------------------------------------------------------
#  Einstellungen
# -----------------------------------------------------------------------------

def einstellungen():
    daten = json.loads(json.dumps(STANDARD))
    try:
        gespeichert = json.loads(EINSTELLUNGEN_DATEI.read_text(encoding="utf-8"))
        daten.update({k: v for k, v in gespeichert.items() if k in STANDARD and k not in ("aufgaben", "modelle")})
        daten["aufgaben"].update({k: v for k, v in gespeichert.get("aufgaben", {}).items() if k in AUFGABEN and v in MODELLE})
        daten["modelle"].update({k: str(v or "") for k, v in (gespeichert.get("modelle") or {}).items() if k in MODELLE})
    except (OSError, ValueError, AttributeError):
        pass
    return daten


def einstellungen_speichern(daten):
    DATEN.mkdir(parents=True, exist_ok=True)
    EINSTELLUNGEN_DATEI.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")


# -----------------------------------------------------------------------------
#  Verbindung zu Ollama
# -----------------------------------------------------------------------------

def _verbinden(timeout):
    u = urlsplit(OLLAMA_URL)
    return http.client.HTTPConnection(u.hostname, u.port or 11434, timeout=timeout)


def _senden(methode, pfad, daten=None, timeout=3):
    """Kurze Anfrage ohne Wort-für-Wort-Antwort -> JSON. Wirft OSError oder _OllamaFehler."""
    con = _verbinden(timeout)
    try:
        con.request(methode, pfad, None if daten is None else json.dumps(daten).encode(), {"Content-Type": "application/json"})
        r = con.getresponse()
        roh = r.read()
        if r.status >= 400:
            raise _OllamaFehler(r.status, roh)
        return json.loads(roh or b"{}")
    except http.client.HTTPException as f:
        raise OSError(str(f)) from f
    finally:
        con.close()


class _OllamaFehler(Exception):
    def __init__(self, code, roh):
        try:
            text = json.loads(roh)["error"]
        except (ValueError, KeyError, TypeError):
            text = roh.decode("utf-8", "replace")[:300] if isinstance(roh, bytes) else str(roh)
        super().__init__(str(text))
        self.code = code

    @property
    def speicher(self):
        return bool(re.search(r"more system memory|out of memory|unable to allocate|insufficient memory|cannot allocate", str(self), re.I))


_status = {"zeit": 0.0, "wert": None}


def status(frisch=False):
    """{"laeuft": bool, "installiert": {name: GB}, "geladen": {name: GB}, "kontext": {name: Fenster}} – eine Sekunde gemerkt"""
    if not frisch and _status["wert"] and time.time() - _status["zeit"] < 1:
        return _status["wert"]
    wert = {"laeuft": False, "installiert": {}, "geladen": {}, "kontext": {}}
    try:
        tags = _senden("GET", "/api/tags")
        wert.update(laeuft=True, installiert={m["name"]: m.get("size", 0) / 1e9 for m in tags.get("models") or []})
        ps = _senden("GET", "/api/ps").get("models") or []
        wert.update(geladen={m["name"]: m.get("size", 0) / 1e9 for m in ps}, kontext={m["name"]: m.get("context_length") for m in ps})
    except (OSError, ValueError, _OllamaFehler):
        pass
    _status.update(zeit=time.time(), wert=wert)
    return wert


def _speicher():
    """(frei, gesamt) in GB, None wenn unbekannt. Windows über GlobalMemoryStatusEx."""
    if sys.platform == "win32":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEMORYSTATUSEX()
        m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.ullAvailPhys / 1e9, m.ullTotalPhys / 1e9
        return None, None
    try:
        with open("/proc/meminfo") as f:
            z = {k: int(v.split()[0]) / 1e6 for k, v in (x.split(":", 1) for x in f)}
        return z.get("MemAvailable"), z.get("MemTotal")
    except (OSError, ValueError, IndexError):
        return None, None


def freier_ram_gb():
    return _speicher()[0]


# -----------------------------------------------------------------------------
#  Welche Modelle gibt es, welches passt?
# -----------------------------------------------------------------------------

def _voll(name):
    return name if ":" in name else f"{name}:latest"


def chat_modelle(zustand):
    """Installierte Modelle, die antworten können: [(Name, GB)], das kleinste zuerst."""
    return sorted(((m, gb) for m, gb in zustand["installiert"].items() if not KEIN_CHAT.search(m)), key=lambda x: (x[1], x[0]))


def modelle(zustand=None, einst=None):
    """{"klein": Name, "gross": Name} auf diesem Laptop (None, wenn keines da ist): eigene Wahl, sonst die empfohlenen, sonst nach Grösse."""
    zustand, einst = zustand or status(), einst or einstellungen()
    da = chat_modelle(zustand)
    namen = [m for m, _ in da]
    if not namen:
        return {"klein": None, "gross": None}
    wahl = {g: next((m for m in ((einst.get("modelle") or {}).get(g), MODELLE[g]) if m and (m in namen or _voll(m) in namen)), None) for g in MODELLE}
    wahl = {g: m if m is None or m in namen else _voll(m) for g, m in wahl.items()}
    klein = wahl["klein"] or ([m for m, gb in da if gb <= 3.8 and m != wahl["gross"]] or [namen[0]])[-1]
    groesser = [m for m, gb in da if zustand["installiert"][klein] < gb <= 10]
    return {"klein": klein, "gross": wahl["gross"] or (groesser[-1] if groesser else klein)}


def ram_bedarf_gb(modell, zustand):
    """Zusätzlicher Arbeitsspeicher, den das Modell braucht (0, wenn es schon geladen ist)."""
    if modell in zustand["geladen"]:
        return 0.0
    return zustand["installiert"].get(modell, 5.0) + KONTEXT_GB


def _gb(x):
    return f"{x:.1f} GB"


def _tempo():
    try:
        return json.loads(TEMPO_DATEI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _dauer(modell, lesen=1300, schreiben=130):
    """Geschätzte Sekunden für eine Antwort (aus früheren Antworten auf diesem Laptop), None wenn noch nie gemessen."""
    t = _tempo().get(modell)
    return lesen / max(t["lesen"], 0.1) + schreiben / max(t["schreiben"], 0.1) if t else None


def _tempo_merken(modell, ende):
    """Ollama misst jede Antwort selbst (Wörter pro Sekunde beim Lesen und Schreiben). Der Durchschnitt wird gemerkt."""
    try:
        lesen, schreiben = ende["prompt_eval_count"] / (ende["prompt_eval_duration"] / 1e9), ende["eval_count"] / (ende["eval_duration"] / 1e9)
        if ende["eval_count"] < 12 or ende["prompt_eval_count"] < 80:
            return
        alle = _tempo()
        alt = alle.get(modell)
        alle[modell] = {"lesen": round(lesen if not alt else 0.6 * alt["lesen"] + 0.4 * lesen, 1),
                        "schreiben": round(schreiben if not alt else 0.6 * alt["schreiben"] + 0.4 * schreiben, 1)}
        TEMPO_DATEI.write_text(json.dumps(alle), encoding="utf-8")
    except (KeyError, TypeError, ZeroDivisionError, OSError):
        pass


def modell_waehlen(aufgabe, zustand=None, frei_gb=None, einst=None):
    """Gibt (modell, begruendung, kandidaten) zurück. kandidaten = Reihenfolge zum Ausprobieren.

    Wirft KiNichtVerfuegbar, wenn kein Modell nutzbar ist."""
    einst = einst or einstellungen()
    zustand = zustand or status()
    zustand = {"kontext": {}, **zustand}
    if not zustand["laeuft"]:
        raise KiNichtVerfuegbar("Ollama läuft nicht.", "aus")
    da, alle = modelle(zustand, einst), chat_modelle(zustand)
    if not da["klein"]:
        raise KiNichtVerfuegbar(f"Es ist noch kein KI-Modell installiert. Einmal in der Eingabeaufforderung: ollama pull {MODELLE['klein']}", "modell")
    name = AUFGABEN.get(aufgabe, (aufgabe,))[0]
    if einst["modellwahl"] != "auto" and einst["modellwahl"] in zustand["installiert"]:
        wunsch, grund = einst["modellwahl"], "von dir gewählt"
    else:
        g = einst["aufgaben"].get(aufgabe) or AUFGABEN.get(aufgabe, ("", "gross"))[1]
        wunsch, grund = da[g], f"{name}: {'schnelles' if da[g] == da['klein'] else 'gründliches'} Modell"
        if g == "gross" and da["klein"] != wunsch and not HINTERGRUND.get() and aufgabe in ("wissen_antwort", "datenblatt", "chat_frei") and (_dauer(wunsch) or 0) > ZU_LANGSAM_S:
            wunsch, grund = da["klein"], f"{name}: schnelles Modell, das gründliche braucht hier über {ZU_LANGSAM_S} Sekunden"

    # Reihenfolge: das gewünschte, sonst was schon geladen ist, sonst das nächstkleinere, das in den freien Speicher passt
    groesse = zustand["installiert"]
    frei = freier_ram_gb() if frei_gb is None else frei_gb
    kleinste = alle[0][0]

    def passt(m):
        return m in zustand["geladen"] or frei is None or ram_bedarf_gb(m, zustand) + (PUFFER_KLEIN_GB if m == kleinste else PUFFER_GB) <= frei
    geladen = sorted((m for m, _ in alle if m in zustand["geladen"] and m != wunsch), key=lambda m: -groesse[m])
    kleiner = sorted((m for m, _ in alle if groesse[m] < groesse[wunsch] and m not in geladen), key=lambda m: -groesse[m])
    kandidaten = [m for m in dict.fromkeys([wunsch] * passt(wunsch) + geladen + kleiner + [wunsch]) if passt(m)]
    if not kandidaten:
        if frei is not None and frei >= 0.45 * groesse[kleinste]:      # knapp: Ollama entscheidet selbst, ob es noch geht
            return kleinste, f"{grund}; nur {_gb(frei)} Arbeitsspeicher frei, darum das kleinste Modell", [kleinste]
        raise KiNichtVerfuegbar(f"Es sind nur noch {_gb(frei)} Arbeitsspeicher frei, die KI braucht rund {_gb(ram_bedarf_gb(kleinste, zustand))}. "
                                "Schliess ein Programm oder ein paar Browser-Tabs, dann geht es wieder.", "speicher")
    if kandidaten[0] != wunsch:
        grund += f"; {wunsch} passt nicht in den freien Speicher ({_gb(frei)})" if frei is not None else ""
    return kandidaten[0], grund, kandidaten


def _kontext(modell, aufgabe, zustand, frei):
    """Fenster, mit dem das Modell läuft: das schon geladene behalten, wenn es reicht."""
    braucht = GRENZEN.get(aufgabe, {}).get("num_ctx", KONTEXT_NORMAL)
    geladen = (zustand.get("kontext") or {}).get(modell) or _K["kontext"].get(modell)
    if modell in zustand["geladen"] and geladen and geladen >= braucht:
        return geladen
    platz = None if frei is None else frei - ram_bedarf_gb(modell, zustand)
    return max(braucht, KONTEXT_GROSS if platz is None or platz > 1.5 else KONTEXT_NORMAL)


# -----------------------------------------------------------------------------
#  Ollama starten, wecken, wach halten
# -----------------------------------------------------------------------------
_K = {"kontext": {}, "faehig": {}, "prozess": None, "start_versucht": 0.0, "start_bis": 0.0, "weckt": None, "seit": 0.0, "schritt": "", "fehler": None,
      "herz": 0.0, "gebraucht": 0.0, "eng_bis": 0.0, "waechter": None, "aktiv": [], "schlafen": False}
_schloss = threading.RLock()


def programm():
    """Pfad zu Ollama auf diesem Rechner oder None."""
    if sys.platform == "win32":
        for basis, teil in (("LOCALAPPDATA", "Programs/Ollama/ollama.exe"), ("ProgramFiles", "Ollama/ollama.exe")):
            pfad = Path(os.environ.get(basis) or "C:/") / teil
            if pfad.exists():
                return str(pfad)
    return shutil.which("ollama")


def bereit_machen(warten=40):
    """Läuft Ollama? Sonst starten und warten, bis es antwortet. Wirft KiNichtVerfuegbar."""
    if status()["laeuft"]:
        return
    exe = programm()
    if not exe:
        raise KiNichtVerfuegbar("Ollama ist auf diesem Laptop nicht installiert. Ohne KI geht alles weiter, ausser freien Fragen.", "fehlt")
    zu = KiNichtVerfuegbar("Ollama startet gerade nicht. Öffne es einmal von Hand über das Startmenü.", "aus")
    with _schloss:
        if time.time() - _K["start_versucht"] > 90:
            _K.update(start_versucht=time.time(), start_bis=time.time() + 45)
            try:
                _K["prozess"] = subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError as f:
                _K["start_bis"] = 0.0
                raise KiNichtVerfuegbar(f"Ollama lässt sich nicht starten: {f}", "aus") from f
    ende = min(time.time() + warten, _K["start_bis"])          # schon einmal vergeblich gewartet: nicht bei jeder Mail nochmals
    while time.time() < ende:
        if status(frisch=True)["laeuft"]:
            return
        time.sleep(0.4)
    raise zu


def _bleibt(einst):
    """keep_alive für Ollama: so lange bleibt das Modell nach dieser Anfrage geladen."""
    return f"{WACH_MINUTEN}m" if einst["wach"] and not _K["schlafen"] else f"{int(einst['entladen_minuten'])}m"


def _laufzeit(einst, kontext):
    """Diese Werte müssen bei jeder Anfrage gleich sein, sonst lädt Ollama das Modell neu."""
    return {"num_ctx": kontext, "num_thread": int(einst["cpu_kerne"])}


def _laden(modell, kontext, einst):
    _senden("POST", "/api/generate", {"model": modell, "keep_alive": _bleibt(einst), "options": _laufzeit(einst, kontext)}, timeout=TIMEOUT["klein"])
    _K["kontext"][modell] = kontext


def _wecken():
    einst = einstellungen()
    try:
        _K["schritt"] = "Ollama startet"
        bereit_machen()
        zustand, frei = status(frisch=True), freier_ram_gb()
        _, _, kandidaten = modell_waehlen("wissen_antwort", zustand, frei, einst)
        for i, m in enumerate(kandidaten):
            _K["schritt"] = m
            try:
                _laden(m, _kontext(m, "wissen_antwort", zustand, frei), einst)
                break
            except _OllamaFehler as f:
                if i == len(kandidaten) - 1:
                    raise _klartext(f) from f
        _K["fehler"] = None
    except KiNichtVerfuegbar as f:
        _K["fehler"] = f
    except (OSError, ValueError, _OllamaFehler) as f:
        _K["fehler"] = KiNichtVerfuegbar(f"Die KI ist nicht aufgewacht: {f}")
    finally:
        status(frisch=True)
        _K.update(weckt=None, schritt="")


def wecken():
    """Modell im Hintergrund laden, damit die nächste Frage sofort drankommt."""
    with _schloss:
        _K.update(schlafen=False, eng_bis=0.0)
        if _K["weckt"]:
            return
        _K.update(weckt=threading.Thread(target=_wecken, name="ki-wecken", daemon=True), seit=time.time())
        _K["weckt"].start()


def schlafen():
    """Speicher freigeben, bis jemand fragt oder weckt."""
    _K["schlafen"] = True
    return alle_entladen()


def herzschlag():
    """Die Oberfläche ist offen und sichtbar (kommt alle paar Sekunden)."""
    _K["herz"] = time.time()
    if _K["waechter"] is None and einstellungen()["wach"]:
        with _schloss:
            if _K["waechter"] is None:
                _K["waechter"] = threading.Thread(target=_waechter, name="ki-wach", daemon=True)
                _K["waechter"].start()


def _waechter():
    """Hält das Modell geladen, solange das Tool offen ist, und gibt den Speicher zurück, wenn andere Programme ihn brauchen."""
    zuletzt = 0.0
    while True:
        try:
            einst, jetzt = einstellungen(), time.time()
            offen = jetzt - _K["herz"] < 180
            if einst["wach"] and offen and not _K["schlafen"] and not _K["weckt"]:
                zustand, frei = status(frisch=True), freier_ram_gb()
                wach = [m for m, _ in chat_modelle(zustand) if m in zustand["geladen"]]
                if wach and frei is not None and frei < NOTFALL_GB and not _K["aktiv"] and jetzt - _K["gebraucht"] > 60:
                    alle_entladen()
                    _K["eng_bis"] = jetzt + 600
                    _K["fehler"] = KiNichtVerfuegbar(f"Der Arbeitsspeicher war fast voll ({_gb(frei)} frei), darum habe ich ihn für deine anderen Programme "
                                                     "freigegeben. Bei der nächsten Frage wacht die KI wieder auf.", "speicher")
                elif not wach and jetzt > _K["eng_bis"] and (jetzt - zuletzt > 120 or not zuletzt):
                    zuletzt = jetzt
                    if (_K["fehler"] is None or _K["fehler"].art not in ("fehlt", "modell") or jetzt - _K["seit"] > 1800):
                        with _schloss:
                            if not _K["weckt"]:
                                _K.update(weckt=threading.current_thread(), seit=jetzt)
                        _wecken()
                elif wach and jetzt - zuletzt > WACH_MINUTEN * 30 and not _K["aktiv"]:        # nach der Hälfte der Zeit verlängern
                    zuletzt = jetzt
                    m = wach[-1]
                    _laden(m, (zustand.get("kontext") or {}).get(m) or _K["kontext"].get(m) or KONTEXT_NORMAL, einst)
        except Exception:  # noqa: BLE001 – der Wächter darf nie stehen bleiben
            pass
        time.sleep(8)


def beenden():
    """Beim Schliessen des Tools: Speicher freigeben, selbst gestartetes Ollama beenden."""
    if _K["herz"] or _K["prozess"]:
        try:
            alle_entladen()
        except Exception:  # noqa: BLE001
            pass
    if _K["prozess"] and _K["prozess"].poll() is None:
        _K["prozess"].terminate()


def lage():
    """Für die Anzeige oben rechts: {"stand", "kurz", "text", "modell", "frei_gb", "kann"}; kann: was der Knopf tut (wecken, schlafen)."""
    z, einst = status(), einstellungen()
    f, frei = _K["fehler"], freier_ram_gb()
    wach = [m for m, _ in chat_modelle(z) if m in z["geladen"]]
    aktiv = list(_K["aktiv"])
    basis = {"modell": wach[-1] if wach else None, "frei_gb": frei, "sekunden": None, "kann": "wecken"}
    if aktiv and wach:
        return {**basis, "stand": "arbeitet", "kurz": "KI denkt nach", "text": f"Gerade: {aktiv[-1]}. Fragen von dir gehen vor.", "kann": None}
    if _K["weckt"] or aktiv:
        s = round(time.time() - _K["seit"]) if _K["weckt"] else None
        return {**basis, "stand": "wacht_auf", "kurz": "KI wacht auf", "sekunden": s, "kann": None,
                "text": "Beim ersten Mal am Tag dauert das bis zu einer Minute. Du kannst schon fragen, die Antwort kommt, sobald sie da ist."}
    if wach:
        return {**basis, "stand": "wach", "kurz": "KI ist wach", "kann": "schlafen",
                "text": "Sie bleibt wach, solange das Tool offen ist, und antwortet darum schneller." if einst["wach"] else "Sie antwortet sofort und legt sich danach wieder schlafen."}
    if f is not None and f.art == "speicher":
        return {**basis, "stand": "speicher", "kurz": "Zu wenig Speicher", "text": str(f)}
    if not z["laeuft"]:
        if programm():
            return {**basis, "stand": "aus", "kurz": "KI ist aus", "text": str(f) if f is not None and f.art == "aus" else "Sie startet, sobald du etwas fragst oder sie weckst."}
        return {**basis, "stand": "fehlt", "kurz": "KI fehlt", "kann": None,
                "text": "Ollama ist auf diesem Laptop nicht installiert. Dateien umwandeln, Aufgaben und Listen gehen auch ohne KI, nur freie Fragen nicht."}
    if not chat_modelle(z):
        return {**basis, "stand": "modell", "kurz": "KI-Modell fehlt", "kann": None,
                "text": f"Ollama läuft, aber es ist kein Modell installiert. Einmal in der Eingabeaufforderung: ollama pull {MODELLE['klein']}"}
    return {**basis, "stand": "schlaeft", "kurz": "KI schläft", "text": str(f) if f is not None else "Sie wacht auf, sobald du etwas fragst."}


# -----------------------------------------------------------------------------
#  Aufrufe: Fragen von dir gehen vor
# -----------------------------------------------------------------------------
HINTERGRUND = ContextVar("ki_hintergrund", default=False)
_platz = threading.Condition()
_vorn = [0]                       # so viele Fragen vom Benutzer laufen oder warten
_hinten = set()                   # Verbindungen der Hintergrund-Arbeit, die eine Frage unterbrechen darf


@contextmanager
def im_hintergrund():
    """Alles darin wartet, wenn jemand etwas fragt: with ki.im_hintergrund(): …"""
    marke = HINTERGRUND.set(True)
    try:
        yield
    finally:
        HINTERGRUND.reset(marke)


def _trennen(con):
    try:
        if con.sock:
            con.sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


@contextmanager
def _an_der_reihe():
    """Frage: laufende Hintergrund-Arbeit unterbrechen. Hintergrund: warten, bis keine Frage mehr offen ist."""
    if HINTERGRUND.get():
        with _platz:
            _platz.wait_for(lambda: not _vorn[0], timeout=900)
        yield
        return
    with _platz:
        _vorn[0] += 1
        for con in list(_hinten):
            _trennen(con)
    try:
        yield
    finally:
        with _platz:
            _vorn[0] -= 1
            _platz.notify_all()


def _denkt(modell):
    """Modelle, die vor der Antwort lange «nachdenken», sollen hier direkt antworten."""
    if modell not in _K["faehig"]:
        try:
            _K["faehig"][modell] = _senden("POST", "/api/show", {"model": modell}).get("capabilities") or []
        except (OSError, ValueError, _OllamaFehler):
            return False
    return "thinking" in _K["faehig"][modell]


def _klartext(f):
    """Fehler von Ollama als Satz für die Oberfläche."""
    if isinstance(f, _OllamaFehler) and f.speicher:
        frei = freier_ram_gb()
        return KiNichtVerfuegbar("Der freie Arbeitsspeicher reicht gerade nicht für die KI" + (f" ({_gb(frei)} frei)" if frei is not None else "")
                                 + ". Schliess ein Programm oder ein paar Browser-Tabs, dann geht es wieder.", "speicher")
    if isinstance(f, _OllamaFehler):
        return KiNichtVerfuegbar(f"Ollama meldet: {f}")
    return KiNichtVerfuegbar(f"Die Verbindung zu Ollama ist abgebrochen ({f}).")


def _strom(modell, system, prompt, schema, einst, kontext, grenzen, beim_text, griff):
    """Eine Anfrage, Antwort Wort für Wort. Rückgabe (Text, Messwerte)."""
    daten = {"model": modell, "stream": True, "keep_alive": _bleibt(einst),
             "options": {"temperature": 0, **_laufzeit(einst, kontext), **{k: v for k, v in (grenzen or {}).items() if k != "num_ctx"}},
             "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if schema:
        daten["format"] = schema
    if _denkt(modell):
        daten["think"] = False
    hinten = HINTERGRUND.get()
    con = _verbinden(TIMEOUT["gross" if modell == modelle(einst=einst)["gross"] else "klein"])
    if griff is not None:
        griff.schliessen = lambda: _trennen(con)
    if hinten:
        with _platz:
            _hinten.add(con)
    text, ende = "", {}
    try:
        con.request("POST", "/api/chat", json.dumps(daten).encode(), {"Content-Type": "application/json"})
        r = con.getresponse()
        if r.status >= 400:
            raise _OllamaFehler(r.status, r.read())
        for zeile in r:
            if hinten and _vorn[0]:
                raise _Unterbrochen
            if griff is not None and getattr(griff, "abbruch", False):
                raise KiNichtVerfuegbar("Abgebrochen.", "abbruch")
            if not zeile.strip():
                continue
            d = json.loads(zeile)
            if d.get("error"):
                raise _OllamaFehler(500, json.dumps(d).encode())
            stueck = (d.get("message") or {}).get("content") or ""
            if stueck:
                text += stueck
                if beim_text:
                    beim_text(text)
            if d.get("done"):
                ende = d
                break
        if not ende:
            raise OSError("Antwort unvollständig")
        _K["kontext"][modell] = kontext
        return text, ende
    except (http.client.HTTPException, OSError) as f:
        if hinten and _vorn[0]:
            raise _Unterbrochen from f
        if griff is not None and getattr(griff, "abbruch", False):
            raise KiNichtVerfuegbar("Abgebrochen.", "abbruch") from f
        raise f if isinstance(f, OSError) else OSError(str(f)) from f
    finally:
        with _platz:
            _hinten.discard(con)
        con.close()


def _ausfuehren(aufgabe, system, prompt, schema=None, beim_text=None, griff=None):
    """Modell wählen, bei Bedarf wecken, fragen; klappt es nicht, das nächstkleinere Modell. Rückgabe (Ergebnis, info)."""
    einst, hinten = einstellungen(), HINTERGRUND.get()
    name = AUFGABEN.get(aufgabe, (aufgabe,))[0]
    versuche = 0
    while True:
        try:
            with _an_der_reihe():
                _K["aktiv"].append(name)
                try:
                    bereit_machen(6 if hinten else 40)
                    zustand, frei = status(frisch=True), freier_ram_gb()
                    modell, grund, kandidaten = modell_waehlen(aufgabe, zustand, frei, einst)
                    fehler = None
                    for m in kandidaten:
                        start = time.time()
                        try:
                            text, ende = _strom(m, system, prompt, schema, einst, _kontext(m, aufgabe, zustand, frei), GRENZEN.get(aufgabe), beim_text, griff)
                            ergebnis = json.loads(text) if schema else text.strip()
                        except (socket.timeout, TimeoutError) as f:        # kein zweiter langer Versuch
                            _merken(aufgabe, m, time.time() - start, "Zeitlimit überschritten", False)
                            raise KiNichtVerfuegbar("Die KI hat zu lange gebraucht. Mit weniger offenen Programmen geht es schneller.", "zeit") from f
                        except (_OllamaFehler, OSError, ValueError, KeyError) as f:
                            fehler = _klartext(f)
                            _merken(aufgabe, m, time.time() - start, f"Fehler: {f}", False)
                            continue
                        _K.update(gebraucht=time.time(), fehler=None)
                        _tempo_merken(m, ende)
                        info = _merken(aufgabe, m, time.time() - start, grund if m == modell else f"{grund}; {modell} ging nicht", True)
                        return ergebnis, info
                    _K["fehler"] = fehler if fehler is not None and fehler.art == "speicher" else _K["fehler"]
                    raise fehler or KiNichtVerfuegbar("Kein Modell nutzbar.")
                finally:
                    _K["aktiv"].remove(name)
        except _Unterbrochen as f:
            versuche += 1
            if versuche > 6:
                raise KiNichtVerfuegbar("Fragen gingen vor.", "abbruch") from f


def json_anfrage(aufgabe, system, prompt, schema, beim_text=None, griff=None):
    """Stellt eine Anfrage mit JSON-Schema. Rückgabe: (ergebnis, info)

    info = {"aufgabe", "modell", "sekunden", "hinweis"}. Wirft KiNichtVerfuegbar, wenn nichts klappt."""
    return _ausfuehren(aufgabe, system, prompt, schema, beim_text, griff)


def text_anfrage(aufgabe, system, prompt, beim_text=None, griff=None):
    """Freie Antwort. beim_text(bisher) wird bei jedem neuen Wort aufgerufen; griff: Objekt mit .abbruch (und bekommt .schliessen)."""
    return _ausfuehren(aufgabe, system, prompt, None, beim_text, griff)


# -----------------------------------------------------------------------------
#  Bedeutungssuche (Vektoren)
# -----------------------------------------------------------------------------

def einbettung_verfuegbar(modell=EINBETTUNG_STANDARD):
    zustand = status()
    return zustand["laeuft"] and any(m == modell or m.split(":")[0] == modell.split(":")[0]
                                     for m in zustand["installiert"])


def einbetten(texte, modell=EINBETTUNG_STANDARD):
    """Vektoren für Texte (Suche in eigenen Dokumenten). Wirft KiNichtVerfuegbar, wenn das Modell fehlt."""
    einst = einstellungen()
    if not einbettung_verfuegbar(modell):
        raise KiNichtVerfuegbar(f"Einbettungsmodell {modell} fehlt (ollama pull {modell})", "modell")
    daten = {"model": modell, "input": list(texte), "truncate": True, "keep_alive": f"{int(einst['entladen_minuten'])}m",
             "options": {"num_thread": int(einst["cpu_kerne"])}}
    try:
        vektoren = _senden("POST", "/api/embed", daten, timeout=300).get("embeddings")
    except (OSError, ValueError, _OllamaFehler) as e:
        raise KiNichtVerfuegbar(f"Einbettung nicht möglich: {e}") from e
    if not vektoren or len(vektoren) != len(texte):
        raise KiNichtVerfuegbar("Einbettung lieferte keine Vektoren")
    return vektoren


def _merken(aufgabe, modell, sekunden, hinweis, ok):
    info = {"aufgabe": aufgabe, "modell": modell, "sekunden": round(sekunden, 1), "hinweis": hinweis, "ok": ok,
            "zeit": time.strftime("%H:%M")}
    VERLAUF.appendleft(info)
    return info


def letzter_aufruf():
    return VERLAUF[0] if VERLAUF else None


def alle_entladen():
    """Entlädt alle geladenen Modelle sofort (gibt Arbeitsspeicher frei)."""
    entladen = []
    for modell in status(frisch=True)["geladen"]:
        try:
            _senden("POST", "/api/generate", {"model": modell, "keep_alive": 0}, timeout=30)
            entladen.append(modell)
        except (OSError, ValueError, _OllamaFehler):
            pass
    _status["zeit"] = 0.0
    return entladen
