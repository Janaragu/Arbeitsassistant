"""
mpt.py – MPT-Einträge aus einem Screenshot (oder kopiertem Text) als Aufgaben übernehmen

Ablauf:  Screenshot der MPT-Liste  ->  Texterkennung (OCR)  ->  Zeilen und Spalten erkennen
         ->  abgeschnittene Begriffe ergänzen («Lighting & Home Automatio…»)  ->  Vorschau  ->  Aufgaben.

Texterkennung, alles lokal (der Screenshot verlässt den Laptop nie und wird nicht gespeichert):
  1. Windows-Texterkennung (in Windows 10/11 eingebaut; Python-Pakete «winrt-…» aus requirements.txt)
  2. Tesseract, falls installiert (z.B. auf Testrechnern)
Geht beides nicht: MPT-Zeilen markieren, Strg+C, im Tool einfügen – Text wird genauso gelesen.

Spalten werden über die Kopfzeile erkannt (Status, Start Datum, Enddatum, Fälligkeitsdatum, Kanal, Gefäss, Name …).
Die Kopfzeile darf auch auf einem eigenen Screenshot sein. Ohne Kopfzeile: nach Reihenfolge und Inhalt.

Pro Eintrag entsteht eine Aufgabe (Quelle «MPT»): Frist = Fälligkeitsdatum, Erinnerung 3 Arbeitstage vorher
(Wochenenden und Feiertage im Aargau zählen nicht). Gleiche Einträge werden zusammengefasst; ein erneut
eingelesener Eintrag aktualisiert die bestehende Aufgabe statt sie doppelt anzulegen.
"""

import asyncio
import datetime as dt
import hashlib
import io
import re
import statistics
import sys
import unicodedata

import pendenzen

ERINNERN_ARBEITSTAGE = 3
# Status im MPT: «Frei»/«Gebucht» = neu, PM muss ausfüllen. «Produktion»/«In Produktion» = Marketing produziert
# schon – für den PM nichts mehr zu tun (wird nicht als Aufgabe übernommen, offene Aufgabe wird erledigt).
STATUS_FERTIG = ("produktion",)


def status_fertig(status):
    s = _norm(status)
    return any(w in s for w in STATUS_FERTIG)

# Spalten im MPT: (Feld, Beschriftungen in der Kopfzeile)
SPALTEN = (
    ("status", ("status",)),
    ("start", ("start datum", "startdatum", "start")),
    ("ende", ("enddatum", "end datum", "ende")),
    ("faellig", ("fälligkeitsdatum", "fälligkeit", "fällig am")),
    ("kanal", ("kanal",)),
    ("gefaess", ("gefäss", "gefäß")),
    ("name", ("name",)),
    ("preis", ("preis chf",)),
    ("preis_budget", ("preis budget",)),
    ("budget", ("budget",)),
    ("mehrere", ("mehrere produkte",)),
    ("pm", ("pm",)),
    ("cm", ("category manager",)),
    ("hinweis", ("hinweis für input", "hinweis")),
    ("umsetzung", ("umsetzungsstatus", "umsetzung", "umsetzungs")),
)
FELDER = [f for f, _ in SPALTEN]
DATUM = re.compile(r"(\d{1,2})\s?[.,:]\s?(\d{1,2})\s?[.,:]\s?(\d{4}|\d{2})")
ZAHL = re.compile(r"^-?[\d'’]+([.,]\d{1,2})?$")
BEKANNTE_BEGRIFFE = ("Lighting & Home Automation", "Sale / Produktplatzierungen", "Sale (Produktplatzierung)")


class KeineTexterkennung(RuntimeError):
    pass


_NICHT_ERKANNT = []          # Zeilen des letzten Durchgangs, die nach MPT aussehen, aber nicht lesbar waren


def _pm_in_zeile(text):
    """Bekannten PM irgendwo in der Zeile finden (falls die PM-Spalte verrutscht gelesen wurde).
    Der Teil des Category Managers «Name (Kategorie)» zählt nicht. Nur eindeutige Treffer."""
    ohne_cm = re.sub(r"\S+\s+\S+\s*\([^()]*\)?", " ", text or "")
    treffer = [p["name"] for p in pendenzen.pms() if pendenzen._passt(ohne_cm, p)]
    return treffer[0] if len(treffer) == 1 else None


# -----------------------------------------------------------------------------
#  Hilfen
# -----------------------------------------------------------------------------
def _norm(s):
    s = unicodedata.normalize("NFC", s or "").lower().replace("ß", "ss")
    return re.sub(r"[^a-z0-9äöüàéè&/()]+", " ", s).strip()


def _datum(text):
    """«21.12.2026» (auch mit OCR-Fehlern wie «21,12.2026») -> date, sonst None."""
    m = DATUM.search(text or "")
    if not m:
        return None
    t, mo, j = (int(x) for x in m.groups())
    if j < 100:
        j += 2000
    try:
        return dt.date(j, mo, t)
    except ValueError:
        return None


def _ostern(jahr):
    a, b, c = jahr % 19, jahr // 100, jahr % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    monat, tag = divmod(h + l_ - 7 * m + 114, 31)
    return dt.date(jahr, monat, tag + 1)


def feiertage(jahr):
    """Arbeitsfreie Tage Kanton Aargau (allgemein): Neujahr, Berchtoldstag, Karfreitag, Ostermontag, Auffahrt,
    Pfingstmontag, 1. August, Weihnachten, Stephanstag."""
    o = _ostern(jahr)
    return {dt.date(jahr, 1, 1), dt.date(jahr, 1, 2), o - dt.timedelta(days=2), o + dt.timedelta(days=1),
            o + dt.timedelta(days=39), o + dt.timedelta(days=50), dt.date(jahr, 8, 1), dt.date(jahr, 12, 25),
            dt.date(jahr, 12, 26)}


def arbeitstage_vorher(tag, anzahl=ERINNERN_ARBEITSTAGE):
    d = tag
    while anzahl > 0:
        d -= dt.timedelta(days=1)
        if d.weekday() < 5 and d not in feiertage(d.year):
            anzahl -= 1
    return d


# -----------------------------------------------------------------------------
#  Texterkennung
# -----------------------------------------------------------------------------
def _vorbereiten(bild_bytes, max_kante):
    """Bild öffnen, Graustufen, vergrössern (Screenshot-Schrift ist klein – OCR liest grössere Schrift besser)."""
    from PIL import Image
    bild = Image.open(io.BytesIO(bild_bytes))
    bild.load()
    if bild.mode in ("RGBA", "LA", "P"):
        bild = bild.convert("RGBA")
        weiss = Image.new("RGBA", bild.size, (255, 255, 255, 255))
        bild = Image.alpha_composite(weiss, bild)
    bild = bild.convert("L")
    faktor = min(2.0, max_kante / max(bild.size))     # 2× vergrössern, aber nie über die Grenze des Motors
    if abs(faktor - 1) > 0.05:
        bild = bild.resize((round(bild.width * faktor), round(bild.height * faktor)), Image.LANCZOS)
    return bild, faktor


async def _windows_ocr_async(png, sprachen):
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    motor = OcrEngine.try_create_from_user_profile_languages()
    for code in sprachen:
        if motor is not None:
            break
        if OcrEngine.is_language_supported(Language(code)):
            motor = OcrEngine.try_create_from_language(Language(code))
    if motor is None:
        raise KeineTexterkennung("Für die Windows-Texterkennung ist keine Sprache installiert "
                                 "(Einstellungen › Zeit und Sprache › Sprache › Deutsch › Optionen).")
    strom = InMemoryRandomAccessStream()
    schreiber = DataWriter(strom)
    try:
        schreiber.write_bytes(png)
    except TypeError:
        schreiber.write_bytes(list(png))
    await schreiber.store_async()
    schreiber.detach_stream()
    strom.seek(0)
    decoder = await BitmapDecoder.create_async(strom)
    bitmap = await decoder.get_software_bitmap_async()
    ergebnis = await motor.recognize_async(bitmap)
    woerter = []
    for zeile in ergebnis.lines:
        for w in zeile.words:
            r = w.bounding_rect
            woerter.append((w.text, r.x, r.y, r.x + r.width, r.y + r.height))
    return woerter


def _windows_ocr(bild_bytes):
    if sys.platform != "win32":
        raise KeineTexterkennung("nur unter Windows")
    try:
        from winrt.windows.media.ocr import OcrEngine
    except ImportError as fehler:
        raise KeineTexterkennung("Python-Pakete «winrt-…» fehlen (start.bat installiert sie)") from fehler
    try:
        grenze = int(OcrEngine.max_image_dimension) or 10000
    except Exception:  # noqa: BLE001
        grenze = 4000
    bild, faktor = _vorbereiten(bild_bytes, grenze)
    puffer = io.BytesIO()
    bild.convert("RGB").save(puffer, "PNG")
    try:
        woerter = asyncio.run(_windows_ocr_async(puffer.getvalue(), ("de-DE", "de-CH", "en-US")))
    except KeineTexterkennung:
        raise
    except Exception as fehler:  # noqa: BLE001 – z.B. Windows-Komponente fehlt: nächster Motor / Text-Tipp
        raise KeineTexterkennung(str(fehler)) from fehler
    return [(t, x0 / faktor, y0 / faktor, x1 / faktor, y1 / faktor) for t, x0, y0, x1, y1 in woerter]


def _tesseract(bild_bytes):
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
    except Exception as fehler:  # noqa: BLE001
        raise KeineTexterkennung("Tesseract ist nicht installiert") from fehler
    bild, faktor = _vorbereiten(bild_bytes, 8000)
    sprachen = pytesseract.get_languages(config="")
    lang = "+".join(s for s in ("deu", "eng") if s in sprachen) or "eng"
    d = pytesseract.image_to_data(bild, lang=lang, config="--psm 11", output_type=pytesseract.Output.DICT)
    woerter = []
    for i, t in enumerate(d["text"]):
        t = (t or "").strip()
        if t and float(d["conf"][i]) > 20:
            x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            woerter.append((t, x / faktor, y / faktor, (x + w) / faktor, (y + h) / faktor))
    return woerter


MOTOREN = (("Windows-Texterkennung", _windows_ocr), ("Tesseract", _tesseract))


def texterkennung(bild_bytes):
    """-> (Wörter [(text, x0, y0, x1, y1)], Name des Motors). Wirft KeineTexterkennung mit Begründungen."""
    gruende = []
    for name, motor in MOTOREN:
        try:
            return motor(bild_bytes), name
        except KeineTexterkennung as fehler:
            gruende.append(f"{name}: {fehler}")
    raise KeineTexterkennung("; ".join(gruende))


# -----------------------------------------------------------------------------
#  Wörter -> Zeilen -> Spalten
# -----------------------------------------------------------------------------
def _zeilen_bilden(woerter):
    """Wörter nach Höhe zu Tabellenzeilen gruppieren (links nach rechts sortiert)."""
    if not woerter:
        return []
    hoehe = statistics.median(w[4] - w[2] for w in woerter) or 10
    zeilen = []
    for w in sorted(woerter, key=lambda w: (w[2] + w[4]) / 2):
        mitte = (w[2] + w[4]) / 2
        if zeilen and abs(mitte - zeilen[-1]["mitte"]) < hoehe * 0.6:
            z = zeilen[-1]
            z["woerter"].append(w)
            z["mitte"] = statistics.mean((v[2] + v[4]) / 2 for v in z["woerter"])
        else:
            zeilen.append({"mitte": mitte, "woerter": [w]})
    for z in zeilen:
        z["woerter"].sort(key=lambda w: w[1])
    return [z["woerter"] for z in zeilen]


def _kopf_erkennen(woerter):
    """Kopfzeile: Folge bekannter Beschriftungen -> [(feld, x_start)], sonst None."""
    texte = [_norm(w[0]) for w in woerter]
    gekuerzt = [_abgeschnitten(w[0]) for w in woerter]    # «Preis C…», «Umsetzungs…»

    def passt(j, s, t):
        return s == t or (len(t) > 6 and s.startswith(t[:7])) or (gekuerzt[j] and s and t.startswith(s))

    gefunden, i = [], 0
    while i < len(texte):
        treffer = None
        for feld, namen in SPALTEN:
            if any(f == feld for f, _ in gefunden):
                continue
            for name in namen:
                teile = name.split()
                stueck = texte[i:i + len(teile)]
                if len(stueck) == len(teile) and all(passt(i + k, s, t)
                                                     for k, (s, t) in enumerate(zip(stueck, teile))):
                    if not treffer or len(teile) > treffer[1]:
                        treffer = (feld, len(teile))
        if treffer:
            gefunden.append((treffer[0], woerter[i][1]))
            i += treffer[1]
        else:
            i += 1
    felder = {f for f, _ in gefunden}
    if len(gefunden) >= 4 and ("faellig" in felder or "name" in felder):
        return sorted(gefunden, key=lambda x: x[1])
    return None


def _zellen(woerter, luecke):
    """Wörter einer Zeile zu Zellen zusammenfassen (grosse Lücke = neue Zelle)."""
    zellen = []
    for w in woerter:
        if zellen and w[1] - zellen[-1]["x1"] <= luecke:
            zellen[-1]["text"] += " " + w[0]
            zellen[-1]["x1"] = w[3]
        else:
            zellen.append({"text": w[0], "x0": w[1], "x1": w[3]})
    return zellen


def _nach_kopf(woerter, kopf, versatz):
    """Wörter den Spalten der Kopfzeile zuordnen (Spalte = letzte, die links vom Wort beginnt)."""
    werte = {}
    toleranz = 10
    for w in woerter:
        x = w[1] - versatz
        spalte = None
        for feld, start in kopf:
            if start <= x + toleranz:
                spalte = feld
        if spalte:
            werte[spalte] = (werte.get(spalte, "") + " " + w[0]).strip()
    return werte


def _nach_reihenfolge(zellen):
    """Ohne Kopfzeile: Status, 3 Daten, dann Kanal/Gefäss/Name, Zahlen, Budget, PM, Category Manager."""
    texte = [z["text"].strip() for z in zellen if z["text"].strip() not in ("|", "□", "☐", "[]", "O", "o")]
    daten_pos = [i for i, t in enumerate(texte) if _datum(t) and DATUM.fullmatch(t.strip())]
    if len(daten_pos) < 3:
        return {}
    werte = {"status": " ".join(texte[:daten_pos[0]])}
    for feld, i in zip(("start", "ende", "faellig"), daten_pos[:3]):
        werte[feld] = texte[i]
    rest = texte[daten_pos[2] + 1:]
    vor_zahl = []
    while rest and not ZAHL.match(rest[0]):
        vor_zahl.append(rest.pop(0))
    for feld, t in zip(("kanal", "gefaess", "name"), vor_zahl):
        werte[feld] = t
    zahlen = []
    while rest and ZAHL.match(rest[0]):
        zahlen.append(rest.pop(0))
    for feld, t in zip(("preis", "preis_budget"), zahlen):
        werte[feld] = t
    if rest and "(" in rest[-1]:
        werte["cm"] = rest.pop()
    if rest:
        werte["pm"] = rest.pop()
    if rest:
        werte["budget"] = " ".join(rest)
    return werte


def _zeilen_aus_woertern(bilder_woerter):
    """bilder_woerter: [[wörter eines Bildes], …] -> Liste roher Zeilen {feld: text}."""
    kopf = None
    alle = []                                       # (bild_nr, zeilenwörter)
    for nr, woerter in enumerate(bilder_woerter):
        for z in _zeilen_bilden(woerter):
            k = _kopf_erkennen(z)
            if k:
                kopf = kopf or (k, nr)
            else:
                alle.append((nr, z))
    ergebnis = []
    hoehen = [w[4] - w[2] for ws in bilder_woerter for w in ws] or [10]
    luecke = statistics.median(hoehen) * 1.1
    for nr, z in alle:
        werte = {}
        nach_reihenfolge = _nach_reihenfolge(_zellen(z, luecke))
        if kopf:
            spalten, _ = kopf
            # Zellen beginnen oft etwas links der Überschrift (Abstand, Sortierpfeile; Kopf evtl. auf eigenem
            # Screenshot): an der ersten Datums-Spalte ausrichten
            versatz = 0.0
            erstes = next((w for w in z if _datum(w[0])), None)
            start = dict(spalten).get("start")
            if erstes is not None and start is not None:
                versatz = erstes[1] - start
            werte = _nach_kopf(z, spalten, versatz)
            if _datum(werte.get("faellig", "")):
                # Spalten, deren Überschrift nicht gelesen wurde, aus der Reihenfolge ergänzen
                im_kopf = {f for f, _ in spalten}
                for feld, wert in nach_reihenfolge.items():
                    if feld not in im_kopf:
                        werte[feld] = wert
                if "ende" not in im_kopf and "start" in werte:
                    werte["start"] = nach_reihenfolge.get("start", werte["start"])
            else:
                werte = {}
        if not werte:
            werte = nach_reihenfolge
        zeilentext = " ".join(w[0] for w in z)
        if _datum(werte.get("faellig", "")) or (_datum(werte.get("start", "")) and werte.get("name")):
            werte["_zeile"] = zeilentext
            ergebnis.append(werte)
        elif len(DATUM.findall(zeilentext)) >= 2:          # sieht nach MPT-Zeile aus, aber nicht lesbar
            _NICHT_ERKANNT.append(zeilentext[:200])
    return ergebnis, bool(kopf)


def _zeilen_aus_text(text):
    """Kopierter Text aus dem MPT (Tabulatoren oder mehrere Leerzeichen zwischen den Spalten)."""
    zeilen = [z for z in (text or "").replace("\r", "").split("\n") if z.strip()]
    trenner = "\t" if any("\t" in z for z in zeilen) else re.compile(r"\s{2,}")
    teile = [[t.strip() for t in (z.split("\t") if trenner == "\t" else trenner.split(z.strip()))] for z in zeilen]
    kopf = None
    ergebnis = []
    for t in teile:
        if kopf is None:
            namen = [_norm(x) for x in t]
            zuordnung = {}
            for i, n in enumerate(namen):
                for feld, beschriftungen in SPALTEN:
                    if feld not in zuordnung.values() and any(n == b or n.startswith(b) for b in beschriftungen):
                        zuordnung[i] = feld
                        break
            if len(zuordnung) >= 4:
                kopf = zuordnung
                continue
        if kopf:
            werte = {kopf[i]: x for i, x in enumerate(t) if i in kopf and x}
        else:
            werte = {}
            # Ohne Kopfzeile, aber mit Tabulatoren: Spalten stehen in der MPT-Reihenfolge (leere Zellen bleiben
            # erhalten). Ab der ersten von drei Datums-Spalten zählen – davor kann eine Auswahl-Spalte stehen.
            erstes = next((i for i, x in enumerate(t) if DATUM.fullmatch(x.strip() or "-")), None)
            if trenner == "\t" and erstes and len(t) >= erstes + 3 and all(_datum(x) for x in t[erstes:erstes + 3]):
                start = erstes - 1
                werte = {f: x for f, x in zip(FELDER, t[start:]) if x}
            if not _datum(werte.get("faellig", "")):
                werte = _nach_reihenfolge([{"text": x} for x in t if x])
        if _datum(werte.get("faellig", "")):
            werte["_zeile"] = " ".join(t)       # falls die PM-Spalte nicht passt: PM in der ganzen Zeile suchen
            ergebnis.append(werte)
    return ergebnis, kopf is not None


# -----------------------------------------------------------------------------
#  Ergänzen, aufbereiten
# -----------------------------------------------------------------------------
def _abgeschnitten(text):
    t = (text or "").strip()
    return t.endswith("…") or t.endswith("...") or t.endswith("..")


def _kandidaten(zeilen):
    kand = set(BEKANNTE_BEGRIFFE)
    for z in zeilen:
        for feld, wert in z.items():
            if wert and not _abgeschnitten(wert):
                kand.add(wert.strip())
                kand.update(x.strip() for x in re.findall(r"\(([^()]+)\)", wert))
    try:
        import zustaendigkeit
        kand.update(z["kategorie"] for z in zustaendigkeit.alle() if z.get("kategorie"))
    except Exception:  # noqa: BLE001 – Liste ist nur eine Hilfe
        pass
    return kand


def ergaenzen(text, kandidaten):
    """«Lighting & Home Automatio…» -> «Lighting & Home Automation» (kürzester passender bekannter Begriff)."""
    markiert = _abgeschnitten(text)
    anfang = _norm(text.rstrip(".… "))
    if len(anfang) < (4 if markiert else 8):
        return text, False
    passend = []
    for k in kandidaten:
        nk = _norm(k)
        if nk.startswith(anfang) and len(nk) > len(anfang):
            # ohne «…» (die Texterkennung lässt es oft weg) nur ergänzen, wenn mitten im Wort abgeschnitten
            if markiert or nk[len(anfang)].isalpha():
                passend.append(k)
    passend.sort(key=len)
    return (passend[0], True) if passend else (text, False)


def _schluessel(z):
    teile = (z.get("start"), z.get("ende"), z.get("faellig"), _norm(z.get("kanal")), _norm(z.get("gefaess")),
             _norm(z.get("name")), _norm(z.get("pm_mpt")))
    return "mpt:" + hashlib.sha1("|".join(str(t or "") for t in teile).encode()).hexdigest()[:16]


def aufgaben_text(z):
    """Titel: «MPT: Name – Budget» (so steht es auch in Meldungen und im Export)."""
    name = z.get("name") or z.get("gefaess") or "MPT-Eintrag"
    text = f"MPT: {name}" + (f" – {z['budget']}" if z.get("budget") else "")
    if z.get("anzahl", 1) > 1:
        text += f" ({z['anzahl']} Einträge)"
    return text


def details(z):
    """Was «Was steht an» zu einem MPT-Eintrag anzeigt (keine Preise, nur die Angaben aus den Spalten)."""
    felder = ("name", "budget", "status", "start", "ende", "faellig", "kanal", "gefaess", "pm_mpt", "anzahl")
    return {f: z.get(f) for f in felder if z.get(f) not in (None, "")}


def aufbereiten(roh, heute=None):
    """Rohe Zeilen -> Vorschau: Daten als ISO, Begriffe ergänzt, PM zugeordnet, gleiche Einträge zusammengefasst."""
    heute = heute or dt.date.today()
    kand = _kandidaten(roh)
    gruppen = {}
    for r in roh:
        z = {"ergaenzt": []}
        for feld in ("status", "kanal", "gefaess", "name", "budget", "hinweis", "cm", "umsetzung"):
            wert = (r.get(feld) or "").strip()
            neu, geaendert = ergaenzen(wert, kand)
            if geaendert:
                z["ergaenzt"].append(f"{wert} → {neu}")
            z[feld] = neu
        for feld in ("start", "ende", "faellig"):
            d = _datum(r.get(feld, ""))
            z[feld] = d.isoformat() if d else None
        z["pm_mpt"] = (r.get("pm") or "").strip()
        if z["pm_mpt"] and (DATUM.search(z["pm_mpt"]) or ZAHL.match(z["pm_mpt"]) or
                            _norm(z["budget"]).startswith(_norm(z["pm_mpt"]).rstrip(". "))):
            z["pm_mpt"] = ""                        # Spalte verrutscht: lieber leer als falsch
        z["pm"] = pendenzen.pm_fuer(z["pm_mpt"]) if z["pm_mpt"] else None
        if not z["pm"] and r.get("_zeile"):
            z["pm"] = _pm_in_zeile(r["_zeile"])
            if z["pm"] and not z["pm_mpt"]:
                z["pm_mpt"] = z["pm"]
        if z["faellig"]:
            z["erinnern"] = arbeitstage_vorher(dt.date.fromisoformat(z["faellig"])).isoformat()
            z["vorbei"] = z["faellig"] < heute.isoformat()
        else:
            z["erinnern"], z["vorbei"] = None, False
        z["ref"] = _schluessel(z)
        if z["ref"] in gruppen:
            gruppen[z["ref"]]["anzahl"] += 1
        else:
            z["anzahl"] = 1
            gruppen[z["ref"]] = z
    zeilen = list(gruppen.values())
    for z in zeilen:
        z["text"] = aufgaben_text(z)
        bisher = pendenzen.aufgabe_per_ref(z["ref"]) or pendenzen.aufgabe_mpt_gleich(z["text"], z["faellig"])
        z["bekannt"] = None if not bisher else ("erledigt" if bisher["erledigt"] else "offen")
        z["in_produktion"] = status_fertig(z["status"])
        if z["in_produktion"]:
            # nur sinnvoll, wenn es dazu noch eine offene Aufgabe gibt: die wird dann erledigt
            z["uebernehmen"] = z["bekannt"] == "offen"
        else:
            z["uebernehmen"] = z["bekannt"] != "erledigt"
    zeilen.sort(key=lambda z: (z["faellig"] or "9999", z["name"] or ""))
    return zeilen


def ist_mpt(text):
    """Kommt der kopierte Text aus dem MPT? Entscheidend sind Status und Fälligkeit, die es in anderen Tabellen zusammen kaum gibt."""
    roh, kopf = _zeilen_aus_text(text)
    if not roh:
        return False
    if kopf:
        passt = [z for z in roh if z.get("status") and (z.get("budget") or z.get("start") or z.get("gefaess"))]
    else:
        passt = [z for z in roh if re.fullmatch(r"frei|gebucht|reserviert|(in )?produktion|abgeschlossen", _norm(z.get("status")))]
    return len(passt) >= max(1, len(roh) / 2)


def lesen(bilder=(), text=""):
    """Screenshots (Bytes) und/oder kopierten Text lesen -> {"zeilen", "kopf", "motor", "hinweise"}."""
    hinweise, motor, roh, kopf = [], None, [], False
    _NICHT_ERKANNT.clear()
    if bilder:
        bilder_woerter = []
        for b in bilder:
            woerter, motor = texterkennung(b)
            bilder_woerter.append(woerter)
        r, kopf = _zeilen_aus_woertern(bilder_woerter)
        roh += r
    if text and text.strip():
        r, k = _zeilen_aus_text(text)
        roh += r
        kopf = kopf or k
        motor = motor or "Kopierter Text"
    zeilen = aufbereiten(roh)
    if roh and not kopf:
        hinweise.append("Keine Kopfzeile gefunden – Spalten nach Reihenfolge erkannt. Bitte kurz prüfen.")
    if not roh:
        hinweise.append("Keine MPT-Zeilen erkannt. Am besten die ganze Liste mit Kopfzeile (Status, Start Datum, "
                        "… Fälligkeitsdatum …) aufnehmen.")
    if _NICHT_ERKANNT:
        hinweise.append(f"{len(_NICHT_ERKANNT)} Zeile(n) im Bild sehen nach MPT aus, konnten aber nicht gelesen "
                        "werden – bitte im MPT nachschauen oder den Text-Weg (Strg + C) nehmen.")
    gelesen = sum(z["anzahl"] for z in zeilen)
    return {"zeilen": zeilen, "kopf": kopf, "motor": motor, "hinweise": hinweise, "gelesen": gelesen,
            "nicht_erkannt": list(_NICHT_ERKANNT)}


def uebernehmen(zeilen):
    """Ausgewählte Vorschau-Zeilen als Aufgaben anlegen bzw. bestehende aktualisieren."""
    neu = aktualisiert = uebersprungen = erledigt = 0
    for z in zeilen:
        if status_fertig(z.get("status")):          # Marketing produziert schon: offene Aufgabe abschliessen
            bisher = (pendenzen.aufgabe_per_ref(z.get("ref") or _schluessel(z))
                      or pendenzen.aufgabe_mpt_gleich(z.get("text") or aufgaben_text(z), z.get("faellig")))
            if bisher and not bisher["erledigt"]:
                pendenzen.aufgabe_erledigt(bisher["id"])
                erledigt += 1
            else:
                uebersprungen += 1
            continue
        if not z.get("faellig"):
            uebersprungen += 1
            continue
        try:
            erinnern = arbeitstage_vorher(dt.date.fromisoformat(z["faellig"])).isoformat()
        except ValueError:
            uebersprungen += 1
            continue
        if z.get("pm") and z.get("pm_mpt") and pendenzen.pm_fuer(z["pm_mpt"]) != z["pm"]:
            pendenzen.pm_lernen(z["pm_mpt"], z["pm"])      # von Hand gewählt: nächstes Mal automatisch
        text = z.get("text") or aufgaben_text(z)
        ref = z.get("ref") or _schluessel(z)
        bisher = pendenzen.aufgabe_per_ref(ref) or pendenzen.aufgabe_mpt_gleich(text, z["faellig"])
        if bisher and bisher["erledigt"]:
            uebersprungen += 1
        elif bisher:
            pendenzen.aufgabe_aktualisieren(bisher["id"], text, z["faellig"], erinnern, z.get("pm") or None, ref,
                                            details(z))
            aktualisiert += 1
        else:
            pendenzen.aufgabe_neu(text, frist=z["faellig"], pm=z.get("pm") or None, quelle="mpt", ref=ref,
                                  auftraggeber=z.get("pm_mpt") or "MPT", bereich="MPT", erinnern=erinnern,
                                  details=details(z))
            neu += 1
    return {"neu": neu, "aktualisiert": aktualisiert, "erledigt": erledigt, "uebersprungen": uebersprungen}
