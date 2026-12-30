"""
assistent.py – die Leiste «Frag mich etwas» auf der Startseite (ohne Oberfläche testbar)

Versteht, welches Werkzeug gemeint ist, und führt Schritt für Schritt durch:
  «Erstelle eine PowerPoint»  -> fragt nach der Excel -> fragt nach der Vorlage -> erstellt die Präsentation
  «Preisliste umwandeln»      -> fragt nach dem PDF -> Excel zum Herunterladen
  «Preislisten vergleichen»   -> alte Liste -> neue Liste -> Vergleich als Excel
  «Artikel eröffnen»          -> Datenblatt -> technische Daten
  Fragen zu Mails, Aufgaben und Dokumenten -> beantwortet der bestehende Chat (chat.py)
Alles läuft lokal; Dateien bleiben im Arbeitsspeicher dieser Sitzung.
"""

import io
import re
from pathlib import Path

import pendenzen

# -----------------------------------------------------------------------------
#  1. Welches Werkzeug ist gemeint?
# -----------------------------------------------------------------------------
WERKZEUGE = {
    "praesentation": {"name": "Präsentation erstellen", "seite": "seiten/jahresgespraech.py",
                      "muster": r"power ?point|präsentation|praesentation|\bpptx?\b|folien|slides|jahresgespräch"},
    "vergleich": {"name": "Preislisten vergleichen", "seite": "seiten/vergleich.py",
                  "muster": r"vergleich|was ist teurer|preisänderung|preisaenderung|alt.*neu.*preis|unterschied.*preis"},
    "preisliste": {"name": "Preisliste umwandeln", "seite": "seiten/preislisten.py",
                   "muster": r"preisliste|pdf.*excel|excel.*aus.*pdf|angebot.*(einlesen|umwandeln)|preise einlesen"},
    "artikel": {"name": "Artikel eröffnen", "seite": "seiten/artikel.py",
                "muster": r"artikel.*(eröffn|anleg|erfass)|(eröffn|anleg).*artikel|datenblatt|technische daten"},
    "trends": {"name": "Trends", "seite": None, "muster": r"\btrends?\b|bestseller|meistverkauft|neue produkte"},
    "aufgaben": {"name": "Was steht an", "seite": "seiten/aufgaben.py", "muster": ""},
    "kalender": {"name": "Kalender", "seite": None,
                 "muster": r"kalender|\btermine?\b|\bmeetings?\b|\bsitzung|\bbesprechung|\bagenda\b"},
    "aufgabe_neu": {"name": "Neue Aufgabe", "seite": "seiten/aufgaben.py",
                    "muster": r"^(bitte\s+)?(erinnere? mich|neue aufgabe|aufgabe:|notier|merk dir)"},
}
# Reihenfolge wichtig: «Preislisten vergleichen» vor «Preisliste», «Artikel aus Datenblatt» vor allem anderen
REIHENFOLGE = ("aufgabe_neu", "kalender", "vergleich", "praesentation", "artikel", "preisliste", "trends", "aufgaben")
AUFGABEN_MUSTER = r"dringend|was steht an|aufgabe|\boffen\b|zu tun|erledigen|fällig|faellig|\bfrist|überfällig"

SCHRITTE = {
    "praesentation": [("excel", "Schick mir die **Excel-Datei** mit den Zahlen.", ["xlsx", "xlsm", "csv"]),
                      ("vorlage", "Welche **Vorlage** soll ich nehmen? Lade eure PowerPoint-Vorlage hoch "
                                  "oder nimm die gespeicherte.", ["pptx"])],
    "preisliste": [("pdf", "Schick mir die **Preisliste** (PDF, Excel oder CSV).", ["pdf", "xlsx", "xlsm", "csv"])],
    "vergleich": [("alt", "Schick mir zuerst die **alte** Preisliste.", ["pdf", "xlsx", "xlsm", "csv"]),
                  ("neu", "Und jetzt die **neue** Preisliste.", ["pdf", "xlsx", "xlsm", "csv"])],
    "artikel": [("pdf", "Schick mir das **Datenblatt** als PDF.", ["pdf"])],
}


# Fragen zu Mails und Auskünfte («Was steht in der Preisliste von Lumina?») sind kein Auftrag für ein Werkzeug
MAILFRAGE = r"\bmails?\b|\bantworten?\b|gemeldet|geschrieben|\bnr\.? ?\d"
AUSKUNFT = (r"^(was (steht|stand|kostet|kosten|sagt|gilt)|welche\w*|wann|wer|wo|wie (viele?|hoch|lange?|läuft|geht|funktioniert)|"
            r"gibt es|hat|hast|habe|haben|ist|sind|suche?|finde|fasse)\b")


def erkennen(text):
    """Werkzeug-Schlüssel oder None (dann beantwortet der normale Chat die Frage)."""
    t = (text or "").strip().lower()
    mail, auskunft = re.search(MAILFRAGE, t), re.search(AUSKUNFT, t)
    for key in REIHENFOLGE:
        if mail and key in ("kalender", "vergleich", "praesentation", "preisliste", "artikel"):
            continue
        if auskunft and key in ("praesentation", "preisliste", "artikel"):
            continue
        if key == "aufgaben":
            if re.search(AUFGABEN_MUSTER, t) and "mail" not in t:
                return key
        elif re.search(WERKZEUGE[key]["muster"], t):
            return key
    return None


WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


def kalender_zeitraum(frage, heute=None):
    """(von, tage, text) aus der Frage: heute / morgen / übermorgen / diese Woche / nächste Woche / Wochentag."""
    import datetime as dt
    t = frage.lower()
    heute = heute or dt.date.today()
    tag0 = dt.datetime.combine(heute, dt.time())
    if "nächste woche" in t or "naechste woche" in t:
        montag = tag0 + dt.timedelta(days=7 - heute.weekday())
        return montag, 5, "nächste Woche"
    if "woche" in t:
        montag = tag0 - dt.timedelta(days=heute.weekday())
        return max(montag, tag0), 5 - min(heute.weekday(), 4), "diese Woche"
    if "übermorgen" in t or "uebermorgen" in t:
        return tag0 + dt.timedelta(days=2), 1, "übermorgen"
    if "morgen" in t:
        return tag0 + dt.timedelta(days=1), 1, "morgen"
    for i, name in enumerate(WOCHENTAGE):
        if name.lower() in t:
            abstand = (i - heute.weekday()) % 7
            return tag0 + dt.timedelta(days=abstand), 1, f"am {name}"
    return tag0, 1, "heute"


def kalender_antwort(frage, termine_holen, pms):
    """Antwort auf «Was habe ich heute im Kalender?» oder «Welche Termine hat Ben morgen?».
    termine_holen(von, tage, person) liefert die Termine (Outlook)."""
    t = frage.lower()
    pm = next((p for p in pms if any(w.lower() in t for w in [p["name"], p["name"].split()[0], *p.get("kurz", [])]
                                     if len(w) >= 2)), None)
    von, tage, wann = kalender_zeitraum(frage)
    try:
        termine = termine_holen(von, tage, pm["name"] if pm else None)
    except Exception as fehler:  # noqa: BLE001 – Outlook fehlt oder keine Freigabe
        if pm:
            return (f"Auf den Kalender von {pm['name']} habe ich keinen Zugriff. {pm['name'].split()[0]} müsste ihn "
                    "in Outlook für dich freigeben (Kalender › Freigeben › mindestens «Alle Details»).")
        return f"Ich komme gerade nicht an den Outlook-Kalender. Ist Outlook offen?\n\n:gray[Meldung: {fehler}]"
    wer = f"{pm['name']} hat" if pm else "Du hast"
    termine = [x for x in termine if not x["absage"]]
    if not termine:
        return f"{wer} {wann} keine Termine im Kalender."
    zeilen = []
    for x in termine[:12]:
        tag = f"{WOCHENTAGE[x['start'].weekday()][:2]} " if tage > 1 else ""
        zeit = "ganztägig" if x["ganztag"] else f"{x['start']:%H:%M}–{x['ende']:%H:%M}" if x["ende"] else f"{x['start']:%H:%M}"
        zeilen.append(f"- {tag}{zeit} · **{x['betreff']}**" + (f" · {x['ort']}" if x["ort"] else ""))
    return f"{wer} {wann} **{len(termine)} Termin{'e' if len(termine) != 1 else ''}**:\n\n" + "\n".join(zeilen)


def aufgaben_antwort(frage, offen, pms):
    """Antwort aus «Was steht an» – auf Wunsch nur für einen PM («Was ist für Ben offen?»)."""
    t = frage.lower()
    pm = next((p["name"] for p in pms if any(w.lower() in t for w in [p["name"], p["name"].split()[0],
                                                                       *p.get("kurz", [])] if len(w) >= 2)), None)
    liste = [a for a in offen if not pm or a.get("pm") == pm]
    nur_dringend = bool(re.search(r"dringend|heute|überfällig", t))
    if nur_dringend:
        liste = [a for a in liste if a["gruppe"] in ("Überfällig", "Heute")]
    wer = f" für {pm}" if pm else ""
    if not liste:
        return f"Gerade ist nichts{wer} {'dringend' if nur_dringend else 'offen'}."
    zeilen = []
    for a in liste[:8]:
        frist = {"Überfällig": "**überfällig**", "Heute": "**heute**"}.get(
            a["gruppe"], f"bis {a['frist'][8:10]}.{a['frist'][5:7]}." if a.get("frist") else "ohne Frist")
        name = pendenzen.aufgabe_titel(a)
        text = f"  \n  {a['text']}" if name != a["text"] and a.get("quelle") != "mpt" else ""
        zeilen.append(f"- **{name}** · {frist}" + (f" · {a['pm']}" if a.get("pm") and not pm else "") + text)
    mehr = f"\n\n… und {len(liste) - 8} weitere unter «Was steht an»." if len(liste) > 8 else ""
    titel = f"{'Heute dringend' if nur_dringend else 'Offen'}{wer}: **{len(liste)}**"
    return titel + "\n\n" + "\n".join(zeilen) + mehr


def aufgabe_text(text):
    """«Erinnere mich: Muster an Meier senden» -> «Muster an Meier senden»."""
    return re.sub(r"^(bitte\s+)?(erinnere? mich( daran)?|neue aufgabe|aufgabe|notier(e)?( dir| mir)?|merk dir)\s*[:,-]?\s*", "",
                  text.strip(), flags=re.IGNORECASE).strip() or text.strip()


# -----------------------------------------------------------------------------
#  2. Präsentation aus einer beliebigen Excel in eine beliebige Vorlage
# -----------------------------------------------------------------------------

def ist_jahresgespraech_excel(inhalt):
    """Die spezielle Eingabe-Excel fürs Jahresgespräch? Erkennbar an den Feldnamen, die in der Vorlage hinterlegt sind."""
    import re
    import zipfile
    try:
        mappe = zipfile.ZipFile(io.BytesIO(inhalt)).read("xl/workbook.xml").decode("utf-8", "ignore")
        return {"Lieferant", "Jahr", "UG_Tabelle"} <= set(re.findall(r'<(?:\w+:)?definedName [^>]*?name="([^"]+)"', mappe))
    except Exception:  # noqa: BLE001 – dann eben die allgemeine Präsentation
        return False


def praesentation_aus_tabelle(excel_name, excel_inhalt, vorlage_inhalt=None, stil=None):
    """PowerPoint mit echten Diagrammen und Tabellen aus einer beliebigen Excel oder CSV. Rückgabe (pptx_bytes, folien, hinweise)."""
    import excel_lesen
    import folien
    import folien_plan
    teile, hinweise = excel_lesen.lesen(excel_name, excel_inhalt)
    plan = folien_plan.erstellen(teile, excel_name, (stil or {}).get("autor") or "")
    r = folien.erstellen(plan, teile, vorlage_inhalt, stil, inhalt=excel_inhalt)
    return r["pptx"], len(r["folien"]), hinweise + r["hinweise"]


def praesentation(excel_name, excel_inhalt, vorlage_inhalt=None, muster_jahresgespraech=None, stil=None):
    """Jahresgespräch-Excel -> bestehender Generator, sonst allgemeine Präsentation aus der Tabelle."""
    if ist_jahresgespraech_excel(excel_inhalt) and (vorlage_inhalt or muster_jahresgespraech):
        import tempfile
        import jahresgespraech_generator as jg
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp = Path(tmp)
            (tmp / excel_name).write_bytes(excel_inhalt)
            muster = tmp / "_muster.pptx"
            muster.write_bytes(vorlage_inhalt or muster_jahresgespraech)
            gen = jg.Generator(muster, jg.Eingabe(tmp / excel_name), True, stil)
            prs = gen.erstellen()
            puffer = io.BytesIO()
            prs.save(puffer)
            return puffer.getvalue(), len(prs.slides), list(dict.fromkeys(gen.hinweise)), "Jahresgespräch"
    daten, folien, hinweise = praesentation_aus_tabelle(excel_name, excel_inhalt, vorlage_inhalt, stil)
    return daten, folien, hinweise, "Tabelle"


# -----------------------------------------------------------------------------
#  3. Preisliste, Vergleich, Artikel (nutzen die bestehenden Werkzeuge)
# -----------------------------------------------------------------------------

def preisliste_lesen(name, inhalt, fortschritt=None):
    """PDF/Excel -> (artikel, ausgelassen, roh, waehrung). Nur Regeln (schnell); die Seite kann mehr."""
    import kern
    roh, info = kern.datei_lesen(name, inhalt, fortschritt)
    if roh.empty:
        raise ValueError("In der Datei wurde keine Tabelle erkannt. Öffne sie auf der Seite «Preisliste "
                         "umwandeln» – dort kann die KI den Text lesen.")
    zuordnung = kern.zuordnung_schnell(roh)
    waehrung = kern.waehrung_erkennen(info.get("text") or [" ".join(map(str, roh.columns))]) or "CHF"
    artikel, ausgelassen = kern.umwandeln(roh, zuordnung, waehrung)
    artikel.attrs["lesehinweis"] = info.get("hinweis")       # z.B. «im PDF stehen 24 Preise, erkannt 3»
    return artikel, ausgelassen, roh, waehrung


def preisliste(name, inhalt):
    """-> (excel, anzahl, hinweise, waehrung, lesehinweis)"""
    import kern
    artikel, ausgelassen, roh, waehrung = preisliste_lesen(name, inhalt)
    excel = kern.excel_erstellen(artikel, ausgelassen, roh)
    hinweise = int((artikel["Hinweis"] != "").sum()) if "Hinweis" in artikel else 0
    return excel, len(artikel), hinweise, waehrung, artikel.attrs.get("lesehinweis")


def vergleichen(name_alt, alt, name_neu, neu, mit_ergebnis=False):
    import vergleich
    a, *_ = preisliste_lesen(name_alt, alt)
    n, _, _, waehrung = preisliste_lesen(name_neu, neu)
    erg = vergleich.abgleichen(a, n)
    excel = vergleich.excel_erstellen(erg, Path(name_alt).stem, Path(name_neu).stem, waehrung)
    return (excel, erg.get("kennzahlen", {}), erg) if mit_ergebnis else (excel, erg.get("kennzahlen", {}))


def artikel_daten(pdf_inhalt, mit_ki=True):
    """Technische Daten aus dem Datenblatt: [(Merkmal, Wert, Sicherheit)]."""
    import artikel
    import ki
    text = artikel.datenblatt_text(pdf_inhalt)
    merkmale = artikel.merkmale_regeln(text)
    if mit_ki:
        try:
            merkmale, _ = artikel.merkmale_ki(text, merkmale)
        except ki.KiNichtVerfuegbar:
            pass
    zeilen = []
    for feld, m in merkmale.items():
        wert = m.get("wert") if isinstance(m, dict) else m
        if wert not in (None, ""):
            zeilen.append((feld, wert, m.get("sicherheit", "") if isinstance(m, dict) else ""))
    return zeilen
