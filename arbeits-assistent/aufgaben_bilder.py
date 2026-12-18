"""
aufgaben_bilder.py – Screenshots an Aufgaben («Was steht an»)

Bilder liegen nur auf diesem Laptop: daten/bilder/<aufgaben-id>/<name>.png|jpg|gif|webp
Keine Datenbank nötig – der Ordner ist die Liste. Wird eine Aufgabe gelöscht, fliegen ihre Bilder mit.
"""

import datetime as dt
import shutil
import uuid

import lernen

ORDNER = lernen.DATEN / "bilder"
ENDUNGEN = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
MAX_MB = 15
# Dateianfänge der erlaubten Bildformate (damit nur echte Bilder gespeichert werden)
SIGNATUREN = (b"\x89PNG", b"\xff\xd8\xff", b"GIF87a", b"GIF89a", b"RIFF")


def _ordner(aufgabe_id):
    return ORDNER / str(int(aufgabe_id))


def liste(aufgabe_id):
    o = _ordner(aufgabe_id)
    if not o.is_dir():
        return []
    return sorted(p.name for p in o.iterdir() if p.suffix.lower() in ENDUNGEN)


def alle():
    """{aufgabe_id: [namen]} für alle Aufgaben mit Bildern."""
    if not ORDNER.is_dir():
        return {}
    erg = {}
    for o in ORDNER.iterdir():
        if o.is_dir() and o.name.isdigit():
            namen = liste(int(o.name))
            if namen:
                erg[int(o.name)] = namen
    return erg


def speichern(aufgabe_id, dateiname, inhalt):
    endung = ("." + dateiname.rsplit(".", 1)[-1].lower()) if "." in (dateiname or "") else ".png"
    if endung not in ENDUNGEN:
        raise ValueError("Nur Bilder (PNG, JPG, GIF, WEBP) – z.B. ein Screenshot.")
    if len(inhalt) > MAX_MB * 1024 * 1024:
        raise ValueError(f"Das Bild ist grösser als {MAX_MB} MB.")
    if not inhalt.startswith(SIGNATUREN) or (inhalt.startswith(b"RIFF") and inhalt[8:12] != b"WEBP"):
        raise ValueError("Die Datei ist kein Bild.")
    o = _ordner(aufgabe_id)
    o.mkdir(parents=True, exist_ok=True)
    name = f"{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}{'.jpg' if endung == '.jpeg' else endung}"
    (o / name).write_bytes(inhalt)
    return name


def pfad(aufgabe_id, name):
    """Sicherer Pfad zu einem Bild dieser Aufgabe (nur Namen aus der Liste)."""
    if name not in liste(aufgabe_id):
        return None
    return _ordner(aufgabe_id) / name


def loeschen(aufgabe_id, name=None):
    """Ein Bild oder (ohne Namen) alle Bilder einer Aufgabe löschen."""
    if name is None:
        shutil.rmtree(_ordner(aufgabe_id), ignore_errors=True)
        return True
    p = pfad(aufgabe_id, name)
    if p:
        p.unlink(missing_ok=True)
        return True
    return False
