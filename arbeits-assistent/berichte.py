"""
berichte.py – fertige PDF-Berichte aus den Werkzeugen

Preisvergleich, saubere Preisliste, Aufgabenliste für einen PM, Trend-Meldungen, kopierte Tabellen und Antworten des
Assistenten. Alle nutzen dokument.py und sehen darum gleich aus (Farbe, Schrift und Logo kommen aus dem Profil).
"""

import datetime as dt
import re

import dokument
from dokument import Dokument, aus_werten, datum_lang, veraenderung
from excel_lesen import tausend

PREIS, PROZENT, UNTERSCHIED = "#,##0.00##", "+0.0%;-0.0%;0.0%", "+#,##0.00##;-#,##0.00##;0.00"


def _fertig(d):
    pdf = d.fertig()
    return {"pdf": pdf, "seiten": len(d.seiten), "hinweise": d.hinweise, "pruefung": d.pruefen(pdf)}


def _werte(df, spalten):
    return [[None if v is None or v != v or v == "" else v for v in z] for z in df[spalten].itertuples(index=False, name=None)]


def _art(df, c):
    """(Art, Format) einer Spalte aus ihren Werten."""
    w = [v for v in df[c] if v is not None and v == v and v != ""]
    if not w or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in map(lambda x: x.item() if hasattr(x, "item") else x, w)):
        return "text", None
    if c.endswith("%"):
        return "prozent", PROZENT
    if c == "Differenz":
        return "zahl", UNTERSCHIED
    return "zahl", PREIS if any(float(v) % 1 for v in w) or re.search("preis|uvp|alt|neu|differenz|betrag", c, re.IGNORECASE) else "#,##0"


def aus_df(df, spalten=None, titel="", formate=None):
    """pandas-Tabelle -> Tabelle fürs Dokument; leere Spalten fallen weg."""
    spalten = [c for c in (spalten or df.columns) if c in df.columns and df[c].map(lambda v: v is not None and v == v and str(v).strip() != "").any()]
    kopf = [(c, *((formate or {}).get(c) or _art(df, c))) for c in spalten]
    zeilen = [[v.item() if hasattr(v, "item") else v for v in z] for z in _werte(df, spalten)]
    return aus_werten(kopf, zeilen, titel)


# -----------------------------------------------------------------------------
def vergleich(erg, name_alt, name_neu, waehrung="CHF", stil=None, lieferant=""):
    """Bericht zum Preisvergleich: Kennzahlen, alle Preisänderungen (grösste zuerst), neue und weggefallene Artikel."""
    k, preise = erg["kennzahlen"], erg["preise"]
    d = Dokument(f"Preisvergleich {lieferant}".strip(), f"Alt: {name_alt}\nNeu: {name_neu}", stil)
    schnitt = k.get("durchschnitt")
    d.kennzahlen([(tausend(k.get("gefunden", 0)), "Artikel verglichen"), (tausend(k.get("erhoehungen", 0)), "teurer", dokument.ROT), (tausend(k.get("senkungen", 0)), "günstiger", dokument.GRUEN),
                  *([(f"{'+' if schnitt > 0 else '−' if schnitt < 0 else ''}{tausend(abs(schnitt) * 100, 1)}%", "im Durchschnitt")] if isinstance(schnitt, (int, float)) and schnitt == schnitt else []),
                  (tausend(k.get("neu", 0)), "neu im Sortiment"), (tausend(k.get("weggefallen", 0)), "weggefallen")])
    felder = [f for f in dict.fromkeys([k.get("preisfeld"), "Einkaufspreis", "UVP", "Bruttopreis"]) if f and len(preise[preise["Preisfeld"] == f])]
    if len(felder) > 1:
        d.absatz(f"Teurer, günstiger und Durchschnitt beziehen sich auf den {felder[0]}.", leise=True)
    if not felder:
        d.absatz("Kein Preis hat sich geändert.")
    for f in felder:
        teil = preise[preise["Preisfeld"] == f]
        teil = teil.reindex(teil["Differenz %"].abs().sort_values(ascending=False, na_position="last").index)
        # Womit die Artikel gefunden wurden, interessiert nur, wenn es nicht überall die Artikelnummer war
        weg = {"Preisfeld", *(["Abgleich über"] if set(teil["Abgleich über"]) == {"Artikelnummer"} else [])}
        t = aus_df(teil, [c for c in teil.columns if c not in weg])
        namen = [s.name for s in t.spalten]
        d.ueberschrift(f"Geänderter {f} ({len(teil)})")
        d.absatz(f"In {waehrung}, grösste Änderung zuerst.", leise=True)
        d.tabelle(t, farben={namen.index(c): veraenderung for c in ("Differenz", "Differenz %") if c in namen}, breit=True)
    for key, titel in (("neu", "Neue Artikel"), ("weggefallen", "Weggefallene Artikel"), ("daten", "Andere Angaben geändert")):
        df = erg.get(key)
        if df is not None and len(df):
            d.ueberschrift(f"{titel} ({len(df)})")
            d.tabelle(aus_df(df), breit=True)
    return _fertig(d)


def preisliste(df, name, waehrung="CHF", stil=None, lieferant=""):
    """Bereinigte Preisliste als PDF (ohne Hinweisspalte)."""
    titel = f"Preisliste {lieferant}".strip() if lieferant else re.sub(r"\.[^.]+$", "", name).replace("_", " ")
    n = len(df)
    d = Dokument(titel, f"{tausend(n)} Artikel, Preise in {waehrung}", stil)
    d.tabelle(aus_df(df, [c for c in df.columns if c != "Hinweis"]), breit=True)
    return _fertig(d)


def aufgaben(liste, titel="Was steht an", unter="", stil=None):
    """Offene Aufgaben nach Dringlichkeit – als Briefing für einen PM oder zum Mitnehmen."""
    d = Dokument(titel, unter or datum_lang(), stil)
    gruppen = {}
    for a in liste:
        gruppen.setdefault(a.get("gruppe") or "Ohne Frist", []).append(a)
    dringend = len(gruppen.get("Überfällig", [])) + len(gruppen.get("Heute", []))
    d.kennzahlen([(tausend(len(liste)), "offen"), (tausend(dringend), "heute oder überfällig", dokument.ROT if dringend else None),
                  (tausend(sum(1 for a in liste if a.get("quelle") == "mail")), "aus Mails"), (tausend(sum(1 for a in liste if a.get("quelle") == "mpt")), "aus dem MPT")])
    if not liste:
        d.absatz("Es ist nichts offen.")
    ein_pm = len({a.get("pm") for a in liste}) == 1
    zeilen, arten = [], []                                         # eine Tabelle mit Zwischentiteln: so stehen die Spalten überall gleich
    for g, l in gruppen.items():
        zeilen.append([f"{g} ({len(l)})", None, None, None])
        arten.append("gruppe")
        for a in l:
            det = a.get("details") or {}
            was = det.get("name") or a.get("text") or ""
            if det.get("budget"):
                was += f", {det['budget']}"
            von = a.get("absender") if a.get("quelle") == "mail" else a.get("auftraggeber")
            frist = a.get("frist")
            von = re.sub(r"\s*<[^>]*(>|$)", "", von or "") or {"mpt": "MPT"}.get(a.get("quelle"), "")
            zeilen.append([was, von, a.get("pm") or "offen", dt.date.fromisoformat(frist[:10]) if frist else None])
            arten.append("")
    if zeilen:
        t = aus_werten([("Aufgabe", "text", None), ("Von", "text", None), ("PM", "text", None), ("Bis", "datum", "dd.mm.yyyy")], zeilen, "", arten)
        d.tabelle(t, spalten=[0, 1, 3] if ein_pm else None, breit=True)
    return _fertig(d)


def tabellen(teile, titel="Tabelle", stil=None):
    """[(Titel, Spalten, Zeilen aus Text)] – z.B. aus einer Mail kopierte Tabellen."""
    d = Dokument(titel, datum_lang(), stil)
    for name, spalten, zeilen in teile:
        if len(teile) > 1:
            d.ueberschrift(name)
        d.tabelle(dokument.aus_texten(spalten, zeilen), breit=len(spalten) > 3)
    return _fertig(d)


def text(inhalt, titel="", unter="", stil=None):
    """Text oder Antwort des Assistenten (Markdown) als Dokument."""
    m = re.match(r"^\s*#\s+(.+)\n?", inhalt)
    if m and not titel:
        titel, inhalt = m.group(1), inhalt[m.end():]
    d = Dokument(titel or "Notiz", unter or datum_lang(), stil)
    d.markdown(inhalt)
    return _fertig(d)
