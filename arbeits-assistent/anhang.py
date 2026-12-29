"""
anhang.py – Mail-Anhänge lesen und auswerten (ohne Oberfläche testbar)

Pro Anhang (PDF, Excel/CSV, Word, PowerPoint, Text):
  - Text lesen (dieselben Leser wie «Dokumente fragen», wissen.py)
  - Preisliste erkannt? -> Anzahl Artikel, Währung, Zeilen zum Prüfen (Regeln aus kern.py)
  - Bei Excel: Blätter, Zeilen, Spalten
  - Kurze Zusammenfassung und die wichtigsten Fakten (lokale KI; ohne KI: Anfang des Textes)
Die Datei wird nur kurz in einen temporären Ordner geschrieben und gleich wieder gelöscht.
Gespeichert wird nur, wenn man den Anhang ausdrücklich zu «Dokumente fragen» hinzufügt.
"""

import io
import re
import tempfile
from pathlib import Path

import ki

LESBAR = (".pdf", ".xlsx", ".xlsm", ".xls", ".csv", ".docx", ".pptx", ".txt", ".md", ".html", ".htm")
MAX_MB = 25
ARTEN = ("Preisliste", "Angebot", "Auftragsbestätigung", "Rechnung", "Lieferschein", "Datenblatt",
         "Präsentation", "Tabelle", "Vertrag/Konditionen", "Sonstiges")

SYSTEM = ("Du wertest Anhänge von Geschäftsmails aus (Licht & Haustechnik, Schweizer Händler). Antworte kurz, "
          "sachlich, auf Deutsch (ss statt ß). Zahlen, Preise, Daten, Artikelnummern genau übernehmen, nichts "
          "erfinden. Nur JSON.")
SCHEMA = {"type": "object", "properties": {
    "art": {"enum": list(ARTEN)},
    "zusammenfassung": {"type": "string"},
    "wichtig": {"type": "array", "items": {"type": "string"}, "maxItems": 6}},
    "required": ["art", "zusammenfassung", "wichtig"]}

DATENBLATT = r"datenbl(a|ä)tt|data.?sheet|produktblatt|technische daten|technical data|spec(ification)?.?sheet"


def lesbar(name):
    return Path(name or "").suffix.lower() in LESBAR


def _tabellen_uebersicht(name, inhalt):
    """Excel/CSV: Blätter mit Zeilen und Spaltennamen."""
    import pandas as pd
    try:
        if name.lower().endswith(".csv"):
            blaetter = {"CSV": pd.read_csv(io.BytesIO(inhalt), sep=None, engine="python", dtype=str)}
        else:
            blaetter = pd.read_excel(io.BytesIO(inhalt), sheet_name=None, dtype=str)
    except Exception:  # noqa: BLE001
        return []
    return [{"blatt": str(b), "zeilen": int(len(df.dropna(how="all"))),
             "spalten": [str(c) for c in df.columns if not str(c).startswith("Unnamed")][:12]}
            for b, df in blaetter.items()]


def _preisliste(name, inhalt):
    """Ist es eine Preisliste? -> {artikel, waehrung, hinweise} oder None."""
    if Path(name).suffix.lower() not in (".pdf", ".xlsx", ".xlsm", ".csv"):
        return None
    try:
        import assistent
        artikel, _, _, waehrung = assistent.preisliste_lesen(name, inhalt)
    except Exception:  # noqa: BLE001 – keine Tabelle / keine Preise
        return None
    preisspalten = [c for c in ("Einkaufspreis", "Verkaufspreis", "UVP", "Preis") if c in artikel]
    mit_preis = int(artikel[preisspalten].notna().any(axis=1).sum()) if preisspalten else 0
    if len(artikel) < 3 or mit_preis < 3:
        return None
    hinweise = int((artikel["Hinweis"] != "").sum()) if "Hinweis" in artikel else 0
    return {"artikel": len(artikel), "mit_preis": mit_preis, "waehrung": waehrung, "hinweise": hinweise,
            "lesehinweis": artikel.attrs.get("lesehinweis")}


def analysieren(name, inhalt, mit_ki=True, betreff=""):
    """Rückgabe: dict(name, groesse_kb, art, zusammenfassung, wichtig, preisliste, tabellen, seiten, ki, fehler)."""
    import wissen
    erg = {"name": name, "groesse_kb": round(len(inhalt) / 1024), "art": "Sonstiges", "zusammenfassung": "",
           "wichtig": [], "preisliste": None, "tabellen": [], "seiten": 0, "ki": None, "fehler": None, "text": ""}
    if not lesbar(name):
        erg["fehler"] = "Dieser Dateityp kann nicht gelesen werden."
        return erg
    if len(inhalt) > MAX_MB * 1e6:
        erg["fehler"] = f"Grösser als {MAX_MB} MB – bitte direkt öffnen."
        return erg
    with tempfile.TemporaryDirectory() as tmp:
        pfad = Path(tmp) / Path(name).name
        pfad.write_bytes(inhalt)
        try:
            seiten = wissen.datei_lesen(pfad)
        except wissen.WissenFehler as fehler:
            erg["fehler"] = str(fehler)
            return erg
    text = "\n\n".join(t for _, t in seiten)
    erg.update(seiten=len(seiten), text=text)
    if Path(name).suffix.lower() in (".xlsx", ".xlsm", ".xls", ".csv"):
        erg["tabellen"] = _tabellen_uebersicht(name, inhalt)
        erg["art"] = "Tabelle"
    erg["preisliste"] = _preisliste(name, inhalt)
    if erg["preisliste"]:
        erg["art"] = "Preisliste"
    elif name.lower().endswith(".pdf") and (re.search(DATENBLATT, Path(name).stem, re.I) or re.search(DATENBLATT, text[:600], re.I)):
        erg["art"] = "Datenblatt"

    if mit_ki:
        auszug = text[:3500]
        zusatz = ""
        if erg["preisliste"]:
            p = erg["preisliste"]
            zusatz = f"\n(Erkannt: Preisliste mit {p['artikel']} Artikeln, Währung {p['waehrung']}.)"
        prompt = (f"Mail-Betreff: {betreff}\nAnhang: {name} ({erg['seiten']} Seite(n)/Blatt){zusatz}\n\n"
                  "Was ist das für ein Dokument? Fasse in 2–3 Sätzen zusammen, worum es geht, und liste die "
                  "wichtigsten Fakten (Preise, Rabatte, Fristen, Gültigkeit, Mengen, Lieferdaten, Konditionen).\n\n"
                  f"Inhalt (Auszug):\n{auszug}")
        try:
            k, info = ki.json_anfrage("anhang_zusammenfassen", SYSTEM, prompt, SCHEMA)
            erg["zusammenfassung"] = (k.get("zusammenfassung") or "").replace("ß", "ss").strip()
            erg["wichtig"] = [w.replace("ß", "ss").strip() for w in (k.get("wichtig") or []) if w.strip()][:6]
            if k.get("art") in ARTEN and not erg["preisliste"]:
                erg["art"] = k["art"]
            erg["ki"] = info
        except ki.KiNichtVerfuegbar:
            pass
    if not erg["zusammenfassung"]:
        anfang = " ".join(text.split())[:280]
        erg["zusammenfassung"] = (anfang + "…") if anfang else "Kein lesbarer Text gefunden."
    return erg


def fuer_ki(analysen):
    """Kurzfassung der Anhänge für Antwort-Vorschläge und Fragen."""
    zeilen = []
    for a in analysen:
        if a.get("fehler"):
            continue
        teil = f"- {a['name']} ({a['art']}): {a['zusammenfassung']}"
        if a.get("wichtig"):
            teil += " Wichtig: " + "; ".join(a["wichtig"])
        zeilen.append(teil)
    return "ANHÄNGE:\n" + "\n".join(zeilen) if zeilen else ""
