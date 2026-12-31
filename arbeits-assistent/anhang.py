"""
anhang.py – eine Datei (Mail-Anhang oder im Chat hineingezogen) erkennen und auswerten, ohne Oberfläche testbar

  erkennen(name, inhalt)      sofort und ohne KI: Was ist es (Preisliste, Datenblatt, Rechnung, Vertrag …), wie gross, was steht Wichtiges
                              drin (gültig ab, Skonto, Betrag, Fristen), und womit geht es weiter (werkzeuge)
  zusammenfassen(a, betreff)  zwei bis drei Sätze von der lokalen KI dazu
  auspacken(name, inhalt)     ZIP -> einzelne Dateien

Die Datei liegt höchstens kurz in einem temporären Ordner. Gespeichert wird nichts; das macht mail_anhaenge.py (nur Name, Art, Umfang).
"""

import io
import re
import zipfile
from pathlib import Path

import ki

LESBAR = (".pdf", ".xlsx", ".xlsm", ".xls", ".csv", ".docx", ".pptx", ".txt", ".md", ".html", ".htm")
BILDER = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
MAX_MB = 25
ARTEN = ("Preisliste", "Datenblatt", "Angebot", "Auftragsbestätigung", "Rechnung", "Lieferschein", "Vertrag", "Protokoll", "Herstellerliste", "Jahresgespräch", "Präsentation", "Tabelle", "Bild", "Dokument")

SYSTEM = ("Du wertest Anhänge von Geschäftsmails aus (Licht und Haustechnik, Schweizer Händler). Antworte kurz, sachlich, auf Deutsch (ss statt ß). "
          "Zahlen, Preise, Daten und Artikelnummern genau übernehmen, nichts erfinden. Nur JSON.")
SCHEMA = {"type": "object", "properties": {"zusammenfassung": {"type": "string"}, "wichtig": {"type": "array", "items": {"type": "string"}, "maxItems": 5}},
          "required": ["zusammenfassung", "wichtig"]}

DATENBLATT = r"datenbl(a|ä)tt|data.?sheet|produktblatt|technische daten|technical data|spec(ification)?.?sheet"
# Zuerst der Dateiname, dann der Anfang des Textes. Reihenfolge = Vorrang.
MERKMALE = (
    ("Protokoll", r"protokoll|besprechungsnotiz|sitzungsnotiz"),
    ("Rechnung", r"\brechnung\b|\brechnungs-?n(r|ummer)|\binvoice\b|\bfacture\b|gutschrift"),
    ("Auftragsbestätigung", r"auftragsbest(ä|ae)tigung|order confirmation|bestellbest(ä|ae)tigung"),
    ("Lieferschein", r"lieferschein|delivery note|packing list|packliste"),
    ("Datenblatt", DATENBLATT),
    ("Angebot", r"\bangebots?\b|\bofferten?\b|quotation|\bquote\b"),
    ("Vertrag", r"vertrag|vereinbarung|konditionen|\bagb\b|allgemeine gesch(ä|ae)ftsbedingungen|agreement|contract"),
)
REST = r"(?:[^.\n]|\.(?=\d))"                    # bis zum Satzende, aber nicht bei «11.01.»
DATUM = r"\d{1,2}\.\s?(?:\d{1,2}\.\s?(?:\d{4}|\d{2})?|(?:januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)(?:\s\d{4})?)|\d{4}-\d{2}-\d{2}"
BETRAG = r"(?:CHF|EUR|Fr\.|€)\s?\d[\d'’., ]*\d(?:\.–|\.-)?|\d[\d'’.,]*\s?(?:CHF|EUR|€|Franken)"
# Zeilen, die man in einem Anhang zuerst sucht: [Name, Muster]
WICHTIGES = (
    ("Gültig", rf"g(?:ü|ue)ltig(?:keit)?[^.\n]{{0,25}}?(?:ab|bis|vom|per)\s*:?\s*(?:{DATUM})(?:[^.\n]{{0,12}}bis[^.\n]{{0,8}}(?:{DATUM}))?|preise? (?:gelten )?ab\s*(?:{DATUM})"),
    ("Zahlung", rf"zahlungsbedingung\w*\s*:?{REST}{{4,90}}|zahlbar{REST}{{0,70}}|\d{{1,3}}\s*tage?n?\s*(?:rein\s*)?netto{REST}{{0,60}}"),
    ("Skonto", rf"\d{{1,2}}(?:[.,]\d)?\s?%\s*skonto{REST}{{0,40}}|skonto{REST}{{0,24}}\d{{1,2}}(?:[.,]\d)?\s?%{REST}{{0,24}}"),
    ("Mindestbestellung", rf"mindestbestell\w*[^.\n]{{0,25}}?(?:{BETRAG}|\d+\s*st(?:ü|ue)ck)|mindermengenzuschlag[^.\n]{{0,40}}"),
    ("Total", rf"(?:gesamtbetrag|rechnungsbetrag|total(?:betrag)?(?: inkl[^\n]{{0,12}})?|summe)\s*:?\s*(?:{BETRAG}|\d[\d'’]*[.,]\d{{2}})"),
    ("Liefertermin", rf"liefer(?:termin|datum|woche|zeit)\w*[^.\n]{{0,20}}?(?:{DATUM}|kw\s?\d{{1,2}}|\d+(?:\s?[-–]\s?\d+)?\s*(?:tage|wochen|arbeitstage))"),
    ("Frist", rf"(?:bis (?:zum |spätestens )?|frist\s*:?\s*|spätestens (?:am |bis )?)(?:{DATUM})"),
    ("Preisänderung", rf"preis(?:erhöhung|anpassung|senkung|aufschlag){REST}{{0,60}}|preise? (?:steigen|erhöhen|sinken){REST}{{0,60}}"),
)
# Womit es weitergeht: Schlüssel des Werkzeugs im Chat -> Name auf dem Knopf
WEITER = {
    "Preisliste": (("preisliste", "In Excel umwandeln"), ("artikel", "Artikel eröffnen")),
    "Datenblatt": (("artikel", "Artikel eröffnen"),),
    "Angebot": (("preisliste", "In Excel umwandeln"),),
    "Auftragsbestätigung": (("tabelle", "In Excel umwandeln"),),
    "Tabelle": (("tabelle", "Als saubere Excel"), ("praesentation", "Folien daraus machen"), ("pdf", "Als PDF")),
    "Jahresgespräch": (("praesentation", "Jahresgespräch erstellen"),),
    "Herstellerliste": (("zustaendigkeit", "Zuständigkeiten übernehmen"),),
    "Bild": (("tabelle", "In Excel umwandeln"), ("pdf", "Als PDF")),
}


def lesbar(name):
    return Path(name or "").suffix.lower() in LESBAR


def auspacken(name, inhalt, hoechstens=60, max_mb=120):
    """ZIP -> [(Name, Bytes)] der lesbaren Dateien darin; alles andere bleibt, wie es ist."""
    if not name.lower().endswith(".zip"):
        return [(name, inhalt)]
    erg, summe = [], 0
    try:
        with zipfile.ZipFile(io.BytesIO(inhalt)) as z:
            for e in z.infolist():
                teil = Path(e.filename).name
                if e.is_dir() or teil.startswith((".", "~$")) or Path(teil).suffix.lower() not in LESBAR + BILDER or "__MACOSX" in e.filename:
                    continue
                summe += e.file_size
                if len(erg) >= hoechstens or summe > max_mb * 1e6 or e.file_size > MAX_MB * 1e6:
                    break
                erg.append((teil, z.read(e)))
    except (zipfile.BadZipFile, RuntimeError, OSError):          # kaputt oder mit Passwort
        return [(name, inhalt)]
    return erg or [(name, inhalt)]


# -----------------------------------------------------------------------------
#  Erkennen, ohne KI
# -----------------------------------------------------------------------------
def _preisliste(name, inhalt, fortschritt=None):
    """Ist es eine Preisliste? -> {artikel, waehrung, hinweise} oder None."""
    if Path(name).suffix.lower() not in (".pdf", ".xlsx", ".xlsm", ".csv"):
        return None
    try:
        import assistent
        artikel, _, _, waehrung = assistent.preisliste_lesen(name, inhalt, fortschritt)
    except Exception:  # noqa: BLE001 – keine Tabelle / keine Preise
        return None
    preisspalten = [c for c in ("Einkaufspreis", "Verkaufspreis", "UVP", "Preis") if c in artikel]
    mit_preis = int(artikel[preisspalten].notna().any(axis=1).sum()) if preisspalten else 0
    nummern = [c for c in ("Artikelnummer", "Herstellernummer", "EAN", "E-Nr") if c in artikel and artikel[c].astype(str).str.strip().ne("").mean() > 0.4]
    if mit_preis < 1 or not nummern or mit_preis < 0.4 * len(artikel):
        return None
    return {"artikel": len(artikel), "mit_preis": mit_preis, "waehrung": waehrung, "hinweise": int((artikel["Hinweis"] != "").sum()) if "Hinweis" in artikel else 0,
            "lesehinweis": artikel.attrs.get("lesehinweis")}


def _herstellerliste(tabellen):
    """Die Zuständigkeitsliste (Code, PM, Hersteller, Kategorie)?"""
    import nachschlagen
    for t in tabellen:
        arten = {nachschlagen._art(s) for s in t["spalten"]}
        if "pm" in arten and arten & {"hersteller", "kategorie"} and len(t["zeilen"]) >= 5:
            return len(t["zeilen"])
    return 0


def _bild_lesen(erg, inhalt):
    """Screenshot: Text und Tabelle dazu. Geht die Texterkennung nicht, bleibt es ein Bild, der Grund steht in «lesefehler»."""
    import bild_tabelle
    import mpt
    try:
        r = bild_tabelle.lesen([inhalt])
    except mpt.KeineTexterkennung as f:
        erg["lesefehler"] = str(f)
        return
    except Exception as f:  # noqa: BLE001 – ein Bild darf das Lesen der anderen Dateien nicht aufhalten
        erg["lesefehler"] = f"{type(f).__name__}: {f}"
        return
    if len(re.findall(r"\w{2,}", r["text"])) >= 3:
        erg["text"] = r["text"][:30000]
    if r["tabellen"]:
        t = max(r["tabellen"], key=lambda t: len(t["zeilen"]))
        erg["tabelle"] = [len(t["zeilen"]), len(t["spalten"])]
        erg["mpt"] = mpt.ist_mpt("\n".join("\t".join(z) for z in [t["spalten"], *t["zeilen"]]))
        erg["umfang"] = _mal(len(t["zeilen"]), "Zeile", "Zeilen")
        erg["zusammenfassung"] = f"Bild mit einer Tabelle: {erg['umfang']}, {_mal(len(t['spalten']), 'Spalte', 'Spalten')}."


def _wichtig(text):
    """Die Sätze, die man in einem Anhang zuerst sucht: gültig ab, Skonto, Mindestbestellung, Betrag, Liefertermin, Frist."""
    erg, stellen = [], []
    for name, muster in WICHTIGES:
        m = re.search(muster, text[:20000], re.IGNORECASE)
        if not m or any(a < m.end() and m.start() < b for a, b in stellen):
            continue
        satz = " ".join(m.group(0).split()).strip(" ,;:-")
        stellen.append(m.span())
        erg.append(satz[0].upper() + satz[1:])
    return erg[:5]


def _titel(text, art=""):
    """Die Zeile, die am besten sagt, was es ist: mit dem Wort («Rechnung Nr. 118»), sonst die erste, die kein blosser Firmenname ist."""
    muster, firma = dict(MERKMALE).get(art), ""
    zeilen = [z for z in (" ".join(x.split()).strip("#*-• ") for x in text.splitlines()[:14])
              if 6 <= len(z) <= 110 and re.search(r"[A-Za-zÄÖÜäöü]{3}", z) and not re.fullmatch(r"(technische daten|technical data|datenblatt|data ?sheet)\W*", z, re.I) and not re.search(r"@|www\.|\btel\b|telefon|https?:", z, re.I)]
    if muster:
        for z in zeilen[:8]:
            if re.search(muster, z, re.I):
                return z
    for z in zeilen:
        if not re.search(r"\b(ag|gmbh|sa|sàrl|ltd|inc|kg|co)\.?$", z, re.I):
            return z
        firma = firma or z
    return firma


def _mal(n, eins, viele):
    return f"{n} {eins if n == 1 else viele}"


def erkennen(name, inhalt, fortschritt=None, behalten=False):
    """Rückgabe: dict(name, groesse_kb, art, umfang, titel, wichtig, zusammenfassung, preisliste, seiten, werkzeuge, ki, fehler, text).

    fortschritt(anteil) bei langen PDFs; behalten=True legt die gelesene wissen.Unterlage für spätere Fragen dazu («unterlage»)."""
    endung = Path(name).suffix.lower()
    erg = {"name": name, "groesse_kb": max(1, round(len(inhalt) / 1024)), "art": "Dokument", "umfang": "", "titel": "", "wichtig": [], "zusammenfassung": "",
           "preisliste": None, "seiten": 0, "werkzeuge": [], "ki": False, "fehler": None, "text": ""}

    def fertig():
        erg["werkzeuge"] = [{"key": k, "name": n} for k, n in WEITER.get(erg["art"], ()) if not (erg["art"] == "Bild" and k == "tabelle" and not erg.get("tabelle"))]
        return erg
    if endung in BILDER:
        try:
            from PIL import Image
            with Image.open(io.BytesIO(inhalt)) as b:
                erg.update(art="Bild", umfang=f"{b.width} × {b.height}")
                lohnt = b.width >= 180 and b.height >= 50 and b.width * b.height < 45e6        # sonst ist es ein Logo oder ein riesiges Foto
        except Exception:  # noqa: BLE001
            erg["fehler"] = "Das Bild ist beschädigt."
            return fertig()
        if lohnt:
            _bild_lesen(erg, inhalt)
        return fertig()
    if endung not in LESBAR:
        erg["fehler"] = "Diesen Dateityp kann ich nicht lesen."
        return erg
    if len(inhalt) > MAX_MB * 1e6:
        erg["fehler"] = f"Grösser als {MAX_MB} MB. Bitte direkt öffnen."
        return erg
    if endung in (".xlsx", ".xlsm"):
        import assistent
        if assistent.ist_jahresgespraech_excel(inhalt):
            erg.update(art="Jahresgespräch", umfang="Eingabe-Excel")
            return fertig()
    import wissen
    try:
        u = wissen.Unterlage(name, inhalt, (lambda i, n: fortschritt(0.5 * i / max(1, n))) if fortschritt else None)
    except wissen.WissenFehler as f:
        erg["fehler"] = str(f)[:1].upper() + str(f)[1:]
        return erg
    if behalten:
        erg["unterlage"] = u
    text = u.text(30000)
    tabellen = [v.t for v in u.verzeichnisse]
    erg.update(seiten=u.anzahl, text=text, umfang=_mal(u.anzahl, "Seite", "Seiten") if endung in (".pdf", ".pptx") else "")
    ganz = "\n".join(t for _, t in u.seiten) or text
    stamm, anfang = Path(name).stem.replace("_", " ").replace("-", " "), "\n".join([z for z in ganz.splitlines() if z.strip()][:7])[:500]      # nur der Kopf: weiter unten ist «Gutschrift» nur erwähnt
    art = next((a for a, m in MERKMALE if re.search(m, stamm, re.I)), None) or next((a for a, m in MERKMALE if re.search(m, anfang, re.I)), None)
    hersteller = _herstellerliste(tabellen)
    if endung == ".pptx":
        erg.update(art="Präsentation", umfang=_mal(u.anzahl, "Folie", "Folien"))
    elif hersteller:
        erg.update(art="Herstellerliste", umfang=_mal(hersteller, "Zeile", "Zeilen"))
    elif art in ("Rechnung", "Auftragsbestätigung", "Lieferschein"):
        erg["art"] = art
    else:
        p = _preisliste(name, inhalt, (lambda i, n: fortschritt(0.5 + 0.5 * i / max(1, n))) if fortschritt else None) if art != "Datenblatt" or re.search(r"preis", stamm, re.I) else None
        if p and (p["artikel"] >= 3 or re.search(r"preis|price|tarif|konditionen", f"{stamm} {anfang}", re.I)):
            erg.update(preisliste=p, art="Angebot" if art == "Angebot" and p["artikel"] < 15 else "Preisliste", umfang=_mal(p["artikel"], "Artikel", "Artikel") + (f", {p['waehrung']}" if p["waehrung"] else ""))
        elif art:
            erg["art"] = art
        elif endung in (".xlsx", ".xlsm", ".xls", ".csv"):
            erg["art"] = "Tabelle"
    if erg["art"] in ("Tabelle",) or endung in (".xlsx", ".xlsm", ".xls", ".csv") and not erg["umfang"]:
        zeilen = sum(len(t["zeilen"]) for t in tabellen)
        erg["umfang"] = _mal(zeilen, "Zeile", "Zeilen") + (f" auf {len(tabellen)} Blättern" if len(tabellen) > 1 else "") if zeilen else ""
    erg["wichtig"] = _wichtig(text if erg["art"] not in ("Herstellerliste", "Tabelle") else "")
    erg["titel"] = _titel(ganz, erg["art"])
    erg["zusammenfassung"] = _in_worten(erg)
    return fertig()


def _in_worten(a):
    """Ein Satz ohne KI: was es ist und wie viel davon."""
    p = a["preisliste"]
    if p:
        satz = f"{a['art']} mit {_mal(p['artikel'], 'Artikel', 'Artikeln')}" + (f", Preise in {p['waehrung']}" if p["waehrung"] else "") + "."
        return satz + (f" {_mal(p['hinweise'], 'Zeile', 'Zeilen')} bitte prüfen." if p["hinweise"] else "")
    if a["art"] == "Herstellerliste":
        return f"Liste, welcher PM welchen Hersteller betreut ({a['umfang']})."
    titel = a["titel"]
    if titel:
        return titel if titel.endswith((".", "!", "?")) else f"{titel}."
    return f"{a['art']}{', ' + a['umfang'] if a['umfang'] else ''}."


# -----------------------------------------------------------------------------
#  Zusammenfassen mit der KI
# -----------------------------------------------------------------------------
def zusammenfassen(a, betreff=""):
    """Ergänzt Zusammenfassung und wichtige Punkte. Ändert nichts, wenn die KI nicht da ist (wirft dann KiNichtVerfuegbar)."""
    if a.get("fehler") or not a.get("text") or a["art"] in ("Herstellerliste", "Bild"):
        return a
    prompt = (f"Mail-Betreff: {betreff}\nAnhang: {a['name']} ({a['art']}{', ' + a['umfang'] if a['umfang'] else ''})\n\n"
              "Fasse in ein bis zwei Sätzen zusammen, worum es geht. Liste dann die wichtigsten Punkte (Preise, Rabatte, Fristen, Gültigkeit, Mengen, "
              f"Lieferdaten), höchstens fünf, je höchstens zwölf Wörter.\n\nInhalt (Anfang):\n{a['text'][:3000]}")
    k, _ = ki.json_anfrage("anhang_zusammenfassen", SYSTEM, prompt, SCHEMA)
    import wissen
    text = (k.get("zusammenfassung") or "").replace("ß", "ss").strip()
    punkte = [w.replace("ß", "ss").strip(" -•") for w in (k.get("wichtig") or []) if str(w).strip()]
    # Nur übernehmen, was sich im Dokument wiederfindet: Zahlen, die dort nicht stehen, hat die KI erfunden
    sicher = [w for w in punkte if not wissen.zahlen_pruefen(w, [a["text"], a["name"], a["umfang"]])]
    if text and not wissen.zahlen_pruefen(text, [a["text"], a["name"], a["umfang"], betreff]):
        a["zusammenfassung"] = text
        a["ki"] = True
    if sicher:
        a["wichtig"] = list(dict.fromkeys(sicher))[:5]
        a["ki"] = True
    return a


def analysieren(name, inhalt, mit_ki=True, betreff=""):
    """Erkennen und, wenn möglich, zusammenfassen."""
    a = erkennen(name, inhalt)
    if mit_ki:
        try:
            zusammenfassen(a, betreff)
        except ki.KiNichtVerfuegbar:
            pass
    return a


def fuer_ki(analysen):
    """Kurzfassung der Anhänge für Antwort-Vorschläge, Einordnung und Fragen."""
    zeilen = []
    for a in analysen or []:
        if a.get("fehler"):
            zeilen.append(f"- {a['name']}")
            continue
        teil = f"- {a['name']} ({a['art']}{', ' + a['umfang'] if a.get('umfang') else ''}): {a.get('zusammenfassung') or ''}"
        if a.get("wichtig"):
            teil += " Wichtig: " + "; ".join(a["wichtig"])
        zeilen.append(teil)
    return "ANHÄNGE:\n" + "\n".join(zeilen) if zeilen else ""
