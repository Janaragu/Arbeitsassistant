"""
ki.py – alle Aufrufe der lokalen KI (Ollama) laufen über dieses Modul

  - wählt das Modell je nach Aufgabe (einfach -> klein, anspruchsvoll -> gross)
  - weicht auf das kleine Modell aus, wenn der freie Arbeitsspeicher knapp ist
  - fällt bei Fehlern auf das andere Modell zurück; sonst KiNichtVerfuegbar -> Aufrufer nimmt Regeln
  - Einstellungen (Entladen nach X Minuten, CPU-Kerne, manuelle Wahl) in daten/einstellungen.json
  - merkt sich die letzten Aufrufe (Modell, Aufgabe, Dauer) für die Anzeige

Nur lokal: Anfragen gehen ausschliesslich an Ollama auf diesem Laptop (localhost).
"""

import ctypes
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path

OLLAMA_URL = "http://localhost:11434"
DATEN = Path(os.environ.get("ARBEITS_ASSISTENT_DATEN") or Path(__file__).resolve().parent / "daten")
EINSTELLUNGEN_DATEI = DATEN / "einstellungen.json"

MODELLE = {"klein": "qwen2.5:3b", "gross": "qwen2.5:7b"}

# Aufgabe -> (Beschriftung, Standardgrösse)
AUFGABEN = {
    "spalten_zuordnen": ("Spalten zuordnen", "klein"),
    "mail_einordnen": ("Mail einordnen", "klein"),
    "chat_verstehen": ("Chat: Frage verstehen", "klein"),
    "mail_zusammenfassen": ("Chat: Mail zusammenfassen", "klein"),
    "antwort_entwurf": ("Antwortentwurf", "gross"),
    "text_aus_pdf": ("Artikel aus PDF-Text lesen", "gross"),
    "datenblatt": ("Datenblatt auswerten", "gross"),
    "wissen_antwort": ("Wissen: Frage zu Dokumenten", "gross"),
    "anhang_zusammenfassen": ("Mail-Anhang zusammenfassen", "klein"),
    "trend_einordnen": ("Trend-Radar: Meldung zusammenfassen", "klein"),
}

# Einbettungsmodell für die Suche in eigenen Dokumenten (mehrsprachig, gut für Deutsch); optional
EINBETTUNG_STANDARD = "bge-m3"

# Kontextfenster und maximale Antwortlänge pro Aufgabe (kleiner = schneller und weniger RAM).
# Nicht aufgeführte Aufgaben nutzen die Standardwerte von Ollama.
GRENZEN = {
    "mail_einordnen": {"num_ctx": 4096, "num_predict": 450},       # ganzer Verlauf
    "mail_zusammenfassen": {"num_ctx": 3072, "num_predict": 300},
    "chat_verstehen": {"num_ctx": 2048, "num_predict": 200},
    "wissen_antwort": {"num_ctx": 4096, "num_predict": 500},
    "antwort_entwurf": {"num_ctx": 6144, "num_predict": 1000},
    "anhang_zusammenfassen": {"num_ctx": 4096, "num_predict": 400},
    "trend_einordnen": {"num_ctx": 2048, "num_predict": 200},
    "text_aus_pdf": {"num_ctx": 8192, "num_predict": 4500},        # ein Stück Seitentext, viele Felder pro Artikel
}

# Zeitlimit pro Modellgrösse (Sekunden). Erster Aufruf lädt das Modell (ohne Grafikkarte langsam).
TIMEOUT = {"klein": 300, "gross": 600}
PUFFER_GB = 1.5          # so viel RAM soll für Windows, Outlook, Teams frei bleiben
KONTEXT_GB = 0.7         # Zusatzbedarf über der Dateigrösse des Modells (Kontext, Laufzeit)

STANDARD = {
    "modellwahl": "auto",              # "auto" oder ein Modellname
    "entladen_minuten": 1,
    "cpu_kerne": max(2, (os.cpu_count() or 4) // 2),
    "aufgaben": {a: g for a, (_, g) in AUFGABEN.items()},
}

VERLAUF = deque(maxlen=20)   # letzte Aufrufe: {aufgabe, modell, sekunden, hinweis, ok}


class KiNichtVerfuegbar(Exception):
    """Keine KI nutzbar (Ollama aus, kein Modell, zu wenig RAM, Fehler). Aufrufer nimmt Regeln."""


# -----------------------------------------------------------------------------
#  Einstellungen
# -----------------------------------------------------------------------------

def einstellungen():
    daten = json.loads(json.dumps(STANDARD))
    try:
        gespeichert = json.loads(EINSTELLUNGEN_DATEI.read_text(encoding="utf-8"))
        daten.update({k: v for k, v in gespeichert.items() if k in STANDARD and k != "aufgaben"})
        daten["aufgaben"].update({k: v for k, v in gespeichert.get("aufgaben", {}).items()
                                  if k in AUFGABEN and v in MODELLE})
    except (OSError, ValueError):
        pass
    return daten


def einstellungen_speichern(daten):
    DATEN.mkdir(exist_ok=True)
    EINSTELLUNGEN_DATEI.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")


# -----------------------------------------------------------------------------
#  Zustand von Ollama und Arbeitsspeicher
# -----------------------------------------------------------------------------

def _get(pfad, timeout=3):
    with urllib.request.urlopen(f"{OLLAMA_URL}{pfad}", timeout=timeout) as r:
        return json.load(r)


def status():
    """{"laeuft": bool, "installiert": {name: GB}, "geladen": {name: GB}}"""
    try:
        tags = _get("/api/tags")
    except (urllib.error.URLError, OSError, ValueError):
        return {"laeuft": False, "installiert": {}, "geladen": {}}
    installiert = {m["name"]: m.get("size", 0) / 1e9 for m in tags.get("models", [])}
    try:
        geladen = {m["name"]: m.get("size", 0) / 1e9 for m in _get("/api/ps").get("models", [])}
    except (urllib.error.URLError, OSError, ValueError):
        geladen = {}
    return {"laeuft": True, "installiert": installiert, "geladen": geladen}


def freier_ram_gb():
    """Freier Arbeitsspeicher in GB (Windows über GlobalMemoryStatusEx), None wenn unbekannt."""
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
            return m.ullAvailPhys / 1e9
        return None
    try:
        with open("/proc/meminfo") as f:
            for zeile in f:
                if zeile.startswith("MemAvailable:"):
                    return int(zeile.split()[1]) / 1e6
    except OSError:
        pass
    return None


def ram_bedarf_gb(modell, zustand):
    """Zusätzlicher RAM, den das Modell braucht (0, wenn es schon geladen ist)."""
    if modell in zustand["geladen"]:
        return 0.0
    return zustand["installiert"].get(modell, 5.0) + KONTEXT_GB


# -----------------------------------------------------------------------------
#  Modellwahl
# -----------------------------------------------------------------------------

def _groesse(modell):
    return next((g for g, m in MODELLE.items() if m == modell), "gross")


def modell_waehlen(aufgabe, zustand=None, frei_gb=None, einst=None):
    """Gibt (modell, begruendung, kandidaten) zurück. kandidaten = Reihenfolge zum Ausprobieren.

    Wirft KiNichtVerfuegbar, wenn kein Modell nutzbar ist."""
    einst = einst or einstellungen()
    zustand = zustand or status()
    if not zustand["laeuft"]:
        raise KiNichtVerfuegbar("Ollama läuft nicht")
    installiert = [m for m in MODELLE.values() if m in zustand["installiert"]]
    if not installiert:
        raise KiNichtVerfuegbar("Kein passendes Modell installiert (ollama pull qwen2.5:3b)")

    if einst["modellwahl"] != "auto":
        wunsch, grund = einst["modellwahl"], "manuell gewählt"
    else:
        wunsch = MODELLE[einst["aufgaben"].get(aufgabe, AUFGABEN.get(aufgabe, ("", "gross"))[1])]
        grund = f"{AUFGABEN.get(aufgabe, (aufgabe,))[0]} → {_groesse(wunsch)}es Modell"

    # Reihenfolge: Wunsch zuerst, dann das andere installierte Modell
    kandidaten = [wunsch] + [m for m in MODELLE.values() if m != wunsch]
    kandidaten = [m for m in kandidaten if m in installiert]
    if wunsch not in installiert:
        grund += f"; {wunsch} fehlt"

    # Arbeitsspeicher: grosse Modelle überspringen, wenn sie nicht hineinpassen
    frei = freier_ram_gb() if frei_gb is None else frei_gb
    if frei is not None:
        passend = [m for m in kandidaten if ram_bedarf_gb(m, zustand) + PUFFER_GB <= frei]
        if not passend:
            raise KiNichtVerfuegbar(f"Zu wenig freier Arbeitsspeicher ({frei:.1f} GB frei)")
        if passend[0] != kandidaten[0]:
            grund += f"; nur {frei:.1f} GB RAM frei → {passend[0]}"
        elif len(passend) < len(kandidaten):
            grund += f"; Ausweichen auf {', '.join(m for m in kandidaten if m not in passend)} nicht möglich " \
                     f"(nur {frei:.1f} GB RAM frei)"
        kandidaten = passend
    return kandidaten[0], grund, kandidaten


# -----------------------------------------------------------------------------
#  Aufrufe
# -----------------------------------------------------------------------------

def _chat(modell, system, prompt, schema, einst, grenzen=None):
    optionen = {"temperature": 0, "num_thread": int(einst["cpu_kerne"])}
    optionen.update(grenzen or {})
    daten = {
        "model": modell,
        "stream": False,
        "format": schema,
        "keep_alive": f"{int(einst['entladen_minuten'])}m",
        "options": optionen,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    anfrage = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=json.dumps(daten).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=TIMEOUT[_groesse(modell)]) as r:
        antwort = json.load(r)
    return json.loads(antwort["message"]["content"])


def json_anfrage(aufgabe, system, prompt, schema):
    """Stellt eine Anfrage mit JSON-Schema. Rückgabe: (ergebnis, info)

    info = {"aufgabe", "modell", "sekunden", "hinweis"}. Wirft KiNichtVerfuegbar, wenn nichts klappt."""
    einst = einstellungen()
    modell, grund, kandidaten = modell_waehlen(aufgabe, einst=einst)
    fehler = []
    for m in kandidaten:
        start = time.time()
        try:
            try:
                ergebnis = _chat(m, system, prompt, schema, einst, GRENZEN.get(aufgabe))
            except urllib.error.URLError as e:
                if isinstance(e.reason, (socket.timeout, TimeoutError)):
                    raise TimeoutError(str(e.reason)) from e
                raise
        except (socket.timeout, TimeoutError) as e:
            # Timeout: kein zweiter langer Versuch, lieber gleich auf Regeln zurückfallen
            _merken(aufgabe, m, time.time() - start, f"Zeitlimit überschritten ({e})", False)
            raise KiNichtVerfuegbar(f"{m}: Zeitlimit von {TIMEOUT[_groesse(m)]} s überschritten") from e
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            fehler.append(f"{m}: {e}")
            _merken(aufgabe, m, time.time() - start, f"Fehler: {e}", False)
            continue
        hinweis = grund if m == modell else f"{grund}; {modell} fehlgeschlagen → {m}"
        info = _merken(aufgabe, m, time.time() - start, hinweis, True)
        return ergebnis, info
    raise KiNichtVerfuegbar("; ".join(fehler + [grund]) or "kein Modell nutzbar")


def einbettung_verfuegbar(modell=EINBETTUNG_STANDARD):
    zustand = status()
    return zustand["laeuft"] and any(m == modell or m.split(":")[0] == modell.split(":")[0]
                                     for m in zustand["installiert"])


def einbetten(texte, modell=EINBETTUNG_STANDARD):
    """Vektoren für Texte (Suche in eigenen Dokumenten). Wirft KiNichtVerfuegbar, wenn das Modell fehlt."""
    einst = einstellungen()
    daten = {"model": modell, "input": list(texte), "truncate": True,
             "keep_alive": f"{int(einst['entladen_minuten'])}m", "options": {"num_thread": int(einst["cpu_kerne"])}}
    anfrage = urllib.request.Request(f"{OLLAMA_URL}/api/embed", data=json.dumps(daten).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=300) as r:
            vektoren = json.load(r).get("embeddings")
    except urllib.error.HTTPError as e:
        if e.code == 404 and b"not found" in e.read().lower():
            raise KiNichtVerfuegbar(f"Einbettungsmodell {modell} fehlt (ollama pull {modell})") from e
        raise KiNichtVerfuegbar(f"Einbettung fehlgeschlagen: {e}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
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
    for modell in status()["geladen"]:
        daten = json.dumps({"model": modell, "keep_alive": 0}).encode()
        anfrage = urllib.request.Request(f"{OLLAMA_URL}/api/generate", data=daten,
                                         headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(anfrage, timeout=30).close()
            entladen.append(modell)
        except (urllib.error.URLError, OSError):
            pass
    return entladen
