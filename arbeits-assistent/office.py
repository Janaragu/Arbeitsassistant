"""
office.py – Office-Dateien genau so als PDF speichern, wie PowerPoint, Excel und Word sie zeigen

Auf dem Geschäftslaptop übernimmt das installierte Office die Umwandlung (gleiche Schriften, gleicher Umbruch). Läuft das
Programm schon, bleibt es offen; sonst wird es danach wieder geschlossen. Ohne Office hilft LibreOffice, falls vorhanden.
Gibt es beides nicht, kommt None zurück und das Tool zeichnet das PDF selbst.
"""

import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Zeit
from pathlib import Path

ART = {".pptx": "PowerPoint", ".potx": "PowerPoint", ".ppt": "PowerPoint", ".xlsx": "Excel", ".xlsm": "Excel", ".xls": "Excel", ".docx": "Word", ".doc": "Word"}
_faden = ThreadPoolExecutor(max_workers=1, thread_name_prefix="office")      # COM-Objekte gehören zu einem Thread
_da = {}
_sperre = threading.Lock()


def programm(endung):
    """«PowerPoint», «LibreOffice» oder None – womit diese Datei umgewandelt würde."""
    name = ART.get(endung.lower())
    if not name:
        return None
    if name not in _da:
        _da[name] = _registriert(name)
    return name if _da[name] else ("LibreOffice" if _libre() else None)


def _registriert(name):
    if sys.platform != "win32":
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f"{name}.Application"))
        import win32com.client  # noqa: F401
        return True
    except (OSError, ImportError):
        return False


def _libre():
    if "libre" not in _da:
        _da["libre"] = shutil.which("soffice") or next((str(p) for p in (Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),) if p.exists()), None)
    return _da["libre"]


def _com(name, quelle, ziel):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        try:
            app, lief = win32com.client.GetActiveObject(f"{name}.Application"), True
        except Exception:  # noqa: BLE001 – läuft noch nicht
            app, lief = win32com.client.DispatchEx(f"{name}.Application"), False
        try:
            if name == "PowerPoint":
                d = app.Presentations.Open(quelle, True, False, False)       # nur lesen, ohne Fenster
                try:
                    d.SaveAs(ziel, 32)                                       # ppSaveAsPDF
                finally:
                    d.Close()
            elif name == "Excel":
                app.DisplayAlerts = False
                d = app.Workbooks.Open(quelle, 0, True)
                try:
                    d.ExportAsFixedFormat(0, ziel)
                finally:
                    d.Close(False)
            else:
                d = app.Documents.Open(quelle, False, True, False)
                try:
                    d.ExportAsFixedFormat(ziel, 17)
                finally:
                    d.Close(False)
        finally:
            if not lief:
                app.Quit()
    finally:
        pythoncom.CoUninitialize()


def als_pdf(name, inhalt, warten=60, libre=True):
    """(PDF-Bytes oder None, Programm oder Meldung). libre=False: nur das echte Office, LibreOffice zeichnet Diagramme etwas anders."""
    endung = Path(name).suffix.lower()
    womit = programm(endung)
    if womit is None or (womit == "LibreOffice" and not libre):
        return None, ""
    with tempfile.TemporaryDirectory(prefix="aa_", ignore_cleanup_errors=True) as tmp:
        quelle, ziel = Path(tmp) / f"datei{endung}", Path(tmp) / "datei.pdf"
        quelle.write_bytes(inhalt)
        try:
            if womit == "LibreOffice":
                with _sperre:
                    subprocess.run([_libre(), "--headless", "--convert-to", "pdf", "--outdir", tmp, str(quelle)], capture_output=True, timeout=warten, check=False)
            else:
                _faden.submit(_com, womit, str(quelle), str(ziel)).result(timeout=warten)
        except Zeit:
            return None, f"{womit} hat nicht geantwortet (ist dort ein Fenster offen, das auf eine Antwort wartet?)"
        except Exception as f:  # noqa: BLE001 – dann zeichnet das Tool selbst
            return None, f"{womit} konnte die Datei nicht umwandeln ({f})"
        return (ziel.read_bytes(), womit) if ziel.exists() and ziel.stat().st_size > 500 else (None, f"{womit} hat kein PDF erzeugt")


__all__ = ["als_pdf", "programm", "ART"]
