"""
web/mail_stand.py – Stand der Mail-Liste merken, damit nach einem Neustart nicht neu synchronisiert werden muss

Gespeichert wird in daten/mail_stand.json nur, was ohnehin schon in den Aufgaben-Daten steht: Mail-ID, Betreff,
Absender, Datum, Ordner/Postfach, Status (gelesen, beantwortet, weitergeleitet, mit Anhang), Verlauf-Verweise und die
Einordnung (Kategorie, Priorität, wer ist dran). KEIN Mailtext, kein Inhalt von Anhängen, keine KI-Zusammenfassung –
Text und Anhänge holt das Tool bei Bedarf wie bisher direkt aus Outlook.

Nur Outlook-Mails werden gemerkt (Mails aus Dateien hätten nach einem Neustart keinen Text mehr).
"""

import datetime as dt
import functools
import json

import lernen
import mail_quelle

DATEI = lernen.DATEN / "mail_stand.json"
MAIL_FELDER = ("id", "betreff", "absender", "absender_adresse", "quelle", "ordner", "postfach", "store_id", "bereich",
               "gelesen", "wichtig", "beantwortet", "weitergeleitet", "antwort_von", "hat_anhang")
EINORDNUNG_FELDER = ("kategorie", "prio", "wer", "quelle", "stichworte")


def _zeit(v):
    return v.isoformat() if isinstance(v, (dt.datetime, dt.date)) else v


def _zeit_lesen(v):
    try:
        return dt.datetime.fromisoformat(v) if v else None
    except (TypeError, ValueError):
        return None


def _gesendet(g):
    return {k: _zeit(v) for k, v in g.items() if k not in ("lader", "text") and not callable(v)}


def _mail(m, tiefe=0):
    d = {k: getattr(m, k, None) for k in MAIL_FELDER}
    d["datum"] = _zeit(m.datum)
    d["beantwortet_am"] = _zeit(m.beantwortet_am)
    d["gesendet_danach"] = [_gesendet(g) for g in m.gesendet_danach]
    d["gesendet_thema"] = [_gesendet(g) for g in m.gesendet_thema]
    d["aeltere"] = [_mail(x, tiefe + 1) for x in m.aeltere] if tiefe < 2 else []
    return d


def speichern(z):
    """Aktuellen Stand der Mail-Seite schreiben (nur Outlook-Bereiche)."""
    bereiche = {b: [_mail(m) for m in liste if m.quelle == "outlook"] for b, liste in z["bereiche"].items()}
    bereiche = {b: l for b, l in bereiche.items() if l}
    if not bereiche:
        return
    einordnung = {mid: {k: e.get(k) for k in EINORDNUNG_FELDER} for mid, e in z["einordnung"].items()
                  if any(mid == m["id"] for l in bereiche.values() for m in l)}
    daten = {"zeit": _zeit(z.get("stand_zeit") or dt.datetime.now()), "einstellungen": z.get("einstellungen") or {},
             "team_name": z.get("team_name", ""), "postfaecher": z.get("postfaecher"), "dauer": z.get("dauer") or {},
             "bereiche": bereiche, "einordnung": einordnung}
    DATEI.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DATEI)


def _mail_bauen(d):
    m = mail_quelle.Mail(d["id"], d.get("betreff") or "", d.get("absender") or "", _zeit_lesen(d.get("datum")) or dt.datetime.now(),
                         quelle=d.get("quelle") or "outlook", ordner=d.get("ordner") or "", postfach=d.get("postfach") or "",
                         gelesen=bool(d.get("gelesen")), beantwortet=bool(d.get("beantwortet")), wichtig=bool(d.get("wichtig")),
                         store_id=d.get("store_id") or "", bereich=d.get("bereich") or "",
                         lader=functools.partial(mail_quelle._text_lesen, d["id"], d.get("store_id") or ""),
                         weitergeleitet=bool(d.get("weitergeleitet")), beantwortet_am=_zeit_lesen(d.get("beantwortet_am")),
                         absender_adresse=d.get("absender_adresse") or "")
    m.antwort_von, m.hat_anhang = d.get("antwort_von") or "", d.get("hat_anhang")
    for feld in ("gesendet_danach", "gesendet_thema"):
        liste = []
        for g in d.get(feld) or []:
            g = dict(g, zeit=_zeit_lesen(g.get("zeit")))
            if g.get("id"):
                g["lader"] = functools.partial(mail_quelle._text_lesen, g["id"], g.get("store_id") or "")
            liste.append(g)
        setattr(m, feld, liste)
    m.aeltere = [_mail_bauen(x) for x in d.get("aeltere") or []]
    return m


def laden():
    """Gespeicherten Stand lesen. Rückgabe: Teile für den Zustand der Mail-Seite oder None."""
    if not DATEI.exists():
        return None
    try:
        daten = json.loads(DATEI.read_text(encoding="utf-8"))
        bereiche = {b: [_mail_bauen(d) for d in liste] for b, liste in daten["bereiche"].items()}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    einordnung = {}
    for b, liste in bereiche.items():
        for m in liste:
            e = dict(daten["einordnung"].get(m.id) or {})
            e.setdefault("kategorie", "Info")
            e.setdefault("prio", "mittel")
            e.setdefault("wer", "ich")
            q = e.get("quelle") or ""
            if "KI folgt" in q:                              # KI war beim Schliessen noch nicht fertig
                e["quelle"] = "Regeln (KI nicht fertig geworden)"
            e["zusammenfassung"] = ""
            einordnung[m.id] = e
    return {"bereiche": bereiche, "einordnung": einordnung, "team_name": daten.get("team_name", ""),
            "postfaecher": daten.get("postfaecher"), "dauer": {}, "einstellungen": daten.get("einstellungen") or {},
            "stand_zeit": _zeit_lesen(daten.get("zeit"))}


def loeschen():
    try:
        DATEI.unlink()
    except FileNotFoundError:
        pass
