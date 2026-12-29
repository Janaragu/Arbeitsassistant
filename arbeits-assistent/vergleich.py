"""
vergleich.py – alte und neue Preisliste abgleichen (ohne Oberfläche)

Eingabe sind zwei bereinigte Artikeltabellen aus kern.umwandeln().
Abgleich über Artikelnummer, für die übrigen Artikel über Herstellernummer, EAN, danach über E-Nr.
"""

import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment

import excel_stil
import kern
from faul import Faul

pd = Faul("pandas")
SCHLUESSEL = ("Artikelnummer", "Herstellernummer", "EAN", "E-Nr")
PREISFELDER = ("Einkaufspreis", "UVP", "Bruttopreis")
DATENFELDER = ("Bezeichnung", "Einheit", "EAN")


def _schluessel(feld, wert):
    t = kern._zelle(wert)
    if not t:
        return ""
    if feld in ("EAN", "E-Nr"):
        return re.sub(r"\D", "", t)
    return re.sub(r"\s+", "", t).upper()


def _text(v):
    return re.sub(r"\s+", " ", kern._zelle(v)).strip()


def _zahl(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) else float(v)


def _preis_text(v):
    """1234.5 -> «1’234.50», 0.0345 -> «0.0345» (Kleinteile haben oft mehr als zwei Stellen)."""
    t = f"{v:,.2f}" if abs(v - round(v, 2)) < 0.00005 else f"{v:,.4f}".rstrip("0")
    return t.replace(",", "’")


def abgleichen(alt, neu):
    """Rückgabe: dict mit preise, neu, weggefallen, daten, zu_aendern (DataFrames) und kennzahlen."""
    paare, offen_alt, offen_neu = [], set(alt.index), set(neu.index)
    for feld in SCHLUESSEL:
        if feld not in alt or feld not in neu:
            continue
        index_alt = {}
        for i in sorted(offen_alt):
            k = _schluessel(feld, alt.at[i, feld])
            if k and k not in index_alt:
                index_alt[k] = i
        for j in sorted(offen_neu):
            k = _schluessel(feld, neu.at[j, feld])
            i = index_alt.pop(k, None) if k else None
            if i is not None:
                paare.append((i, j, feld))
                offen_alt.discard(i)
                offen_neu.discard(j)

    def kennung(df, i):
        return {"Artikelnummer": _text(df.at[i, "Artikelnummer"]) if "Artikelnummer" in df else "",
                "EAN": _text(df.at[i, "EAN"]) if "EAN" in df else "",
                "E-Nr": _text(df.at[i, "E-Nr"]) if "E-Nr" in df else "",
                "Bezeichnung": _text(df.at[i, "Bezeichnung"]) if "Bezeichnung" in df else ""}

    preise, daten = [], []
    for i, j, feld in paare:
        basis = kennung(neu, j)
        basis["Abgleich über"] = feld
        for p in PREISFELDER:
            if p not in alt or p not in neu:
                continue
            a, n = _zahl(alt.at[i, p]), _zahl(neu.at[j, p])
            # unter einem halben Rappen gleich – ausser bei Kleinteilen (0.034 -> 0.036)
            if a is None or n is None or abs(n - a) < 0.005 and abs(n - a) < 0.005 * abs(a) + 0.00005:
                continue
            preise.append({**basis, "Preisfeld": p, "Alt": a, "Neu": n, "Differenz": round(n - a, 4),
                           "Differenz %": (n - a) / a if a else None})
        for d in DATENFELDER:
            if d not in alt or d not in neu:
                continue
            a, n = _text(alt.at[i, d]), _text(neu.at[j, d])
            if a.casefold() != n.casefold() and (a or n):
                daten.append({**basis, "Feld": d, "Alt": a, "Neu": n})

    spalten_preis = ["Artikelnummer", "EAN", "E-Nr", "Bezeichnung", "Preisfeld", "Alt", "Neu", "Differenz",
                     "Differenz %", "Abgleich über"]
    preise = pd.DataFrame(preise, columns=spalten_preis)
    daten = pd.DataFrame(daten, columns=["Artikelnummer", "EAN", "E-Nr", "Bezeichnung", "Feld", "Alt", "Neu",
                                         "Abgleich über"])
    neu_art = neu.loc[sorted(offen_neu)].reset_index(drop=True)
    weg_art = alt.loc[sorted(offen_alt)].reset_index(drop=True)

    zu_aendern = []
    for _, z in preise.iterrows():
        richtung = "erhöhen" if z["Differenz"] > 0 else "senken"
        zu_aendern.append({"Aktion": f"{z['Preisfeld']} {richtung}", "Artikelnummer": z["Artikelnummer"],
                           "EAN": z["EAN"], "Bezeichnung": z["Bezeichnung"], "Alt": z["Alt"], "Neu": z["Neu"]})
    for _, z in daten.iterrows():
        zu_aendern.append({"Aktion": f"{z['Feld']} anpassen", "Artikelnummer": z["Artikelnummer"], "EAN": z["EAN"],
                           "Bezeichnung": z["Bezeichnung"], "Alt": z["Alt"], "Neu": z["Neu"]})
    for df, aktion in ((neu_art, "Artikel eröffnen"), (weg_art, "Auslauf prüfen / Artikel sperren")):
        for i in df.index:
            k = kennung(df, i)
            preis = _zahl(df.at[i, "Einkaufspreis"]) if "Einkaufspreis" in df else None
            zu_aendern.append({"Aktion": aktion, "Artikelnummer": k["Artikelnummer"], "EAN": k["EAN"],
                               "Bezeichnung": k["Bezeichnung"],
                               "Alt": preis if aktion.startswith("Auslauf") else None,
                               "Neu": preis if aktion == "Artikel eröffnen" else None})
    zu_aendern = pd.DataFrame(zu_aendern, columns=["Aktion", "Artikelnummer", "EAN", "Bezeichnung", "Alt", "Neu"])
    # Alt/Neu enthalten Preise UND Texte (Bezeichnung, Einheit) -> einheitlich als Text
    for s in ("Alt", "Neu"):
        zu_aendern[s] = zu_aendern[s].map(
            lambda v: "" if v is None or (isinstance(v, float) and pd.isna(v))
            else _preis_text(v) if isinstance(v, (int, float)) else str(v))

    return {"preise": preise, "neu": neu_art, "weggefallen": weg_art, "daten": daten, "zu_aendern": zu_aendern,
            "neu_zeilen": sorted(offen_neu),                    # Zeilennummern in der neuen Liste (für «Artikel eröffnen»)
            "kennzahlen": kennzahlen(preise, neu_art, weg_art, daten, len(paare))}


def hauptpreisfeld(preise):
    """Das Preisfeld für Kennzahlen: Einkaufspreis, sonst das erste vorhandene."""
    return next((p for p in PREISFELDER if (preise["Preisfeld"] == p).any()), "Einkaufspreis")


def kennzahlen(preise, neu, weg, daten, gefunden):
    feld = hauptpreisfeld(preise)
    p = preise[preise["Preisfeld"] == feld]
    return {
        "preisfeld": feld,
        "gefunden": gefunden,
        "aenderungen": int(p["Artikelnummer"].count()),
        "erhoehungen": int((p["Differenz"] > 0).sum()),
        "senkungen": int((p["Differenz"] < 0).sum()),
        "durchschnitt": float(p["Differenz %"].mean()) if len(p) else None,
        "groesste_erhoehung": p.loc[p["Differenz %"].idxmax()].to_dict() if (p["Differenz"] > 0).any() else None,
        "groesste_senkung": p.loc[p["Differenz %"].idxmin()].to_dict() if (p["Differenz"] < 0).any() else None,
        "neu": len(neu), "weggefallen": len(weg), "daten": len(daten),
    }


def filtern(preise, ab_prozent=0.0, richtung="alle", preisfeld=None):
    p = preise
    if preisfeld:
        p = p[p["Preisfeld"] == preisfeld]
    if ab_prozent:
        p = p[p["Differenz %"].abs() >= ab_prozent / 100]
    if richtung == "Erhöhungen":
        p = p[p["Differenz"] > 0]
    elif richtung == "Senkungen":
        p = p[p["Differenz"] < 0]
    return p


# -----------------------------------------------------------------------------
#  Excel
# -----------------------------------------------------------------------------



def excel_erstellen(erg, name_alt="alt", name_neu="neu", waehrung="CHF"):
    k = erg["kennzahlen"]
    wb = Workbook()
    wb.remove(wb.active)

    ws = wb.create_sheet("Übersicht")
    ws.append(["Preislisten vergleichen – Übersicht"])
    ws.append([])
    zeilen = [("Alte Liste", name_alt), ("Neue Liste", name_neu),
              ("Artikel in beiden Listen", k["gefunden"]),
              (f"Preisänderungen ({k['preisfeld']})", k["aenderungen"]),
              ("davon Erhöhungen", k["erhoehungen"]), ("davon Senkungen", k["senkungen"]),
              ("Durchschnittliche Änderung", k["durchschnitt"]),
              ("Neue Artikel", k["neu"]), ("Weggefallene Artikel", k["weggefallen"]),
              ("Geänderte Stammdaten", k["daten"])]
    for z in zeilen:
        ws.append(list(z))
    ws["B9"].number_format = "+0.0%;-0.0%;0.0%"
    for titel, eintrag in (("Grösste Erhöhung", k["groesste_erhoehung"]), ("Grösste Senkung", k["groesste_senkung"])):
        if eintrag:
            ws.append([titel, f"{eintrag['Artikelnummer']} {eintrag['Bezeichnung']}: "
                              f"{_preis_text(eintrag['Alt'])} → {_preis_text(eintrag['Neu'])} {waehrung} ({eintrag['Differenz %']:+.1%})"])
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 78
    excel_stil.zellen(ws, 3)
    for zeile in ws.iter_rows(min_row=3, max_col=2):
        zeile[0].font = excel_stil.LEISE
        zeile[1].font = excel_stil.FETT
        zeile[1].alignment = Alignment(horizontal="left")
    ws["A1"].font = excel_stil.TITEL
    ws.row_dimensions[1].height = 28
    excel_stil.drucken(ws)

    preise = erg["preise"].sort_values("Differenz %", ascending=False)
    blaetter = [("Preisänderungen", preise), ("Neu", erg["neu"]), ("Weggefallen", erg["weggefallen"]),
                ("Zu ändern", erg["zu_aendern"])]
    for titel, df in blaetter:
        kern._blatt(wb, titel, df.drop(columns=["Hinweis", "Währung"], errors="ignore"),
                    textspalten=kern.TEXTSPALTEN, preisspalten=kern.PREISSPALTEN + ("Alt", "Neu", "Differenz"),
                    prozentspalten=kern.PROZENTSPALTEN + ("Differenz %",))
    # Erhöhungen rot, Senkungen grün
    ws = wb["Preisänderungen"]
    kopf = [c.value for c in ws[1]]
    if "Differenz" in kopf:
        spalte = kopf.index("Differenz")
        for zeile in ws.iter_rows(min_row=2):
            wert = zeile[spalte].value
            if isinstance(wert, (int, float)) and wert:
                for c in zeile[spalte:spalte + 2]:
                    c.font = excel_stil.ROT if wert > 0 else excel_stil.GRUEN
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()
