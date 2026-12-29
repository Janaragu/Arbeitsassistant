"""
faul.py – grosse Pakete erst laden, wenn sie gebraucht werden

pandas, numpy und pdfplumber brauchen beim Laden am längsten. Das Tool startet ohne sie und lädt sie danach im
Hintergrund (vorwaermen). So ist die Startseite sofort da.
"""

import importlib
import threading
import time


class Faul:
    """Steht für ein Paket (oder einen Namen daraus) und lädt es beim ersten Zugriff."""

    def __init__(self, paket, name=None):
        self.__dict__["_paket"], self.__dict__["_name"], self.__dict__["_ding"] = paket, name, None

    def _holen(self):
        if self._ding is None:
            m = importlib.import_module(self._paket)
            self.__dict__["_ding"] = getattr(m, self._name) if self._name else m
        return self._ding

    def __getattr__(self, name):
        return getattr(self._holen(), name)

    def __call__(self, *a, **k):
        return self._holen()(*a, **k)


def vorwaermen(pakete, danach=(), pause=0.4):
    """Pakete nacheinander im Hintergrund laden, damit der erste Klick auf ein Werkzeug nicht warten muss."""
    def lauf():
        time.sleep(pause)
        for p in pakete:
            try:
                importlib.import_module(p)
            except Exception:  # noqa: BLE001 – fehlt etwas, meldet es das Werkzeug selbst
                pass
            time.sleep(0.02)
        for fn in danach:
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
    t = threading.Thread(target=lauf, name="vorwaermen", daemon=True)
    t.start()
    return t
