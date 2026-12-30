"""
mail_anhaenge.py – Anhänge der Mails von selbst lesen, erkennen und bereithalten

Sobald Mails geladen sind, holt ein Faden im Hintergrund ihre Anhänge (zuerst dort, wo du dran bist), erkennt sie sofort mit Regeln
(anhang.py: Preisliste, Datenblatt, Rechnung …) und lässt sie danach von der KI zusammenfassen, wenn sie da ist und gerade niemand fragt.

  Arbeitsspeicher   Inhalt und Zusammenfassung – weg nach einem Neustart
  Datenbank         nur Name, Art und Umfang («24 Artikel»), damit «Was steht an» die Anhänge auch nach einem Neustart zeigt

Braucht ein Werkzeug den Inhalt und er ist nicht mehr da, holt ihn inhalt() nochmals aus der Mail.
"""

import threading
import time
from collections import OrderedDict

import anhang
import ki
import verstehen

MAX_SPEICHER_MB = 220          # Inhalte im Arbeitsspeicher; die ältesten fliegen zuerst raus, Name und Zusammenfassung bleiben
_schloss = threading.RLock()
_neues = threading.Condition(_schloss)
_da = OrderedDict()            # mail_id -> [Auswertung mit «inhalt»]
_lauf = {"offen": [], "faden": None, "aktuell": "", "fertig": 0, "gesamt": 0, "fehler": 0, "abbruch": False, "ki": False}
ZEIGEN = ("name", "groesse_kb", "art", "umfang", "zusammenfassung", "wichtig", "preisliste", "werkzeuge", "ki", "fehler")


# -----------------------------------------------------------------------------
#  Ablage
# -----------------------------------------------------------------------------
def kurz(liste):
    """Was gespeichert werden darf: Name, Art, Umfang."""
    return [{"name": a["name"][:160], "art": a.get("art") or "", "umfang": a.get("umfang") or "", "werkzeuge": a.get("werkzeuge") or []} for a in liste]


def _ablegen(mail_id, liste):
    import pendenzen
    with _neues:
        _da[mail_id] = liste
        _da.move_to_end(mail_id)
        summe = 0
        for eintraege in reversed(list(_da.values())):
            for a in eintraege:
                n = len(a.get("inhalt") or b"")
                summe += n
                if n and summe > MAX_SPEICHER_MB * 1e6:
                    a["inhalt"] = None
        while len(_da) > 400:
            _da.popitem(last=False)
        _neues.notify_all()
    try:
        pendenzen.anhaenge_merken(mail_id, kurz(liste))
    except Exception:  # noqa: BLE001 – die Anzeige geht auch ohne
        pass


def da(mail_id):
    """Ausgewertete Anhänge aus dem Arbeitsspeicher oder None (noch nicht gelesen)."""
    with _schloss:
        return _da.get(mail_id)


def fuer_anzeige(mail_id, gemerkt=None):
    """Liste für die Oberfläche: aus dem Arbeitsspeicher, sonst was gespeichert ist (Name, Art, Umfang). None = noch nicht gelesen."""
    liste = da(mail_id)
    if liste is None:
        return None if gemerkt is None else [{"nr": i, "geladen": False, "wichtig": [], "zusammenfassung": "", "ki": False, "fehler": None, **a} for i, a in enumerate(gemerkt)]
    return [{"nr": i, "geladen": True, **{k: a.get(k) for k in ZEIGEN}} for i, a in enumerate(liste)]


def aktionen(liste):
    """Was der Chat mit diesen Anhängen tun kann, das Naheliegendste zuerst: [{"werkzeug", "name", "nrs"}]. liste: aus fuer_anzeige()."""
    gut = [a for a in liste or [] if not a.get("fehler")]
    erg = []
    for key, name in verstehen.wahl(gut)[:3]:
        arten = verstehen.PASST_ZU.get(key)
        erg.append({"werkzeug": key, "name": name, "nrs": [a["nr"] for a in gut if arten is None or key == "pdf" or a["art"] in arten] or [a["nr"] for a in gut]})
    return erg


# -----------------------------------------------------------------------------
#  Lesen
# -----------------------------------------------------------------------------
def lesen(mail, holen):
    """Anhänge einer Mail jetzt lesen und erkennen (ohne KI). holen(mail) -> [(Name, Bytes oder None)]. Rückgabe: die Liste."""
    erg = []
    for name, inhalt in holen(mail) or []:
        if inhalt is None:
            erg.append({"name": name, "art": "Dokument", "umfang": "", "fehler": f"Grösser als {anhang.MAX_MB} MB. Bitte direkt in Outlook öffnen.", "werkzeuge": [], "wichtig": []})
            continue
        for teil, daten in anhang.auspacken(name, inhalt):
            a = anhang.erkennen(teil, daten)
            a["inhalt"] = daten
            erg.append(a)
    _ablegen(mail.id, erg)
    return erg


def inhalt(mail, nr, holen):
    """Auswertung Nummer nr mit Inhalt; nach einem Neustart oder wenn der Speicher voll war, kommt er nochmals aus der Mail."""
    liste = da(mail.id)
    if liste is None or not (0 <= nr < len(liste)) or liste[nr].get("inhalt") is None and not liste[nr].get("fehler"):
        liste = lesen(mail, holen)
    if not 0 <= nr < len(liste):
        raise LookupError("Diesen Anhang gibt es in der Mail nicht mehr.")
    return liste[nr]


def zusammenfassen(mail):
    """KI-Zusammenfassung ergänzen. False, wenn die KI nicht da ist."""
    for a in da(mail.id) or []:
        if a.get("ki") or a.get("fehler") or a.get("ki_versucht"):
            continue
        try:
            anhang.zusammenfassen(a, mail.betreff)
        except ki.KiNichtVerfuegbar:
            return False
        except Exception:  # noqa: BLE001 – unbrauchbare Antwort: Es bleibt bei dem, was die Regeln erkannt haben
            pass
        a["ki_versucht"] = True
    return True


# -----------------------------------------------------------------------------
#  Im Hintergrund, der Reihe nach
# -----------------------------------------------------------------------------
def starten(mails, holen, mit_ki=True):
    """Anhänge dieser Mails der Reihe nach lesen. Schon Gelesenes und Mails ohne Anhang werden übersprungen."""
    offen = [m for m in mails if da(m.id) is None and getattr(m, "hat_anhang", None) is not False]
    fuer_ki = [m for m in mails if getattr(m, "hat_anhang", None) is not False] if mit_ki else []
    with _schloss:
        if _lauf["faden"] and _lauf["faden"].is_alive():
            _lauf["abbruch"] = True
        alt = _lauf["faden"]
        _lauf.update(offen=[m.id for m in offen], fertig=0, gesamt=len(offen), fehler=0, aktuell="", ki=False)
        if not offen and not fuer_ki:
            return
        _lauf["faden"] = threading.Thread(target=_arbeiten, args=(alt, offen, fuer_ki, holen), name="mail-anhaenge", daemon=True)
        _lauf["faden"].start()


def _arbeiten(vorher, offen, fuer_ki, holen):
    if vorher is not None:
        vorher.join(timeout=60)
    _lauf["abbruch"] = False
    for m in offen:
        if _lauf["abbruch"]:
            break
        _lauf["aktuell"] = m.betreff or "(ohne Betreff)"
        try:
            lesen(m, holen)
        except Exception:  # noqa: BLE001 – Mail verschoben, Outlook beschäftigt: beim Öffnen nochmals
            _lauf["fehler"] += 1
        with _neues:
            _lauf["fertig"] += 1
            if m.id in _lauf["offen"]:
                _lauf["offen"].remove(m.id)
            _neues.notify_all()
    _lauf["aktuell"] = ""
    with ki.im_hintergrund():
        for m in fuer_ki:
            if _lauf["abbruch"]:
                break
            _lauf["ki"] = True
            if not zusammenfassen(m):
                break
    _lauf["ki"] = False


def warten(mail_id, sekunden):
    """Warten, bis die Anhänge dieser Mail gelesen sind (höchstens so lange). Für die Einordnung mit der KI."""
    ende = time.time() + sekunden
    with _neues:
        while mail_id in _lauf["offen"] and time.time() < ende:
            _neues.wait(max(0.05, ende - time.time()))
        return _da.get(mail_id)


def stand():
    """Für die Anzeige: läuft gerade etwas, wie weit?"""
    laeuft = bool(_lauf["faden"] and _lauf["faden"].is_alive())
    return {"laeuft": laeuft and bool(_lauf["offen"]), "ki": laeuft and _lauf["ki"], "fertig": _lauf["fertig"], "gesamt": _lauf["gesamt"], "aktuell": _lauf["aktuell"]}
