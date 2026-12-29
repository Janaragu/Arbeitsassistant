"""
importtool.py – Preisliste als CSV für das ImportTool (Preise einlesen, ohne Oberfläche testbar)

Vorgaben des ImportTools:
  - .csv mit Semikolon, erste Zeile = Spaltenüberschriften
  - Herstellerartikelnummer (Pflicht, wird zuerst gesucht), Lieferantenartikelnummer (nur Ersatz, wenn die erste fehlt)
  - Einkaufspreis (Pflicht) in der Währung des Lieferanten: Punkt als Komma, kein Tausendertrennzeichen, keine Währung
  - freiwillig: EAN, Listenpreis, Lagerbestand, Staffelmenge – nur, wenn die Liste sie enthält

Eingabe ist die bereinigte Artikeltabelle aus kern.umwandeln().
"""

import csv
import io

import kern

MPN, LIEFERANT, EAN, EK, LISTE, LAGER, STAFFEL = SPALTEN = (
    "Herstellerartikelnummer", "Lieferantenartikelnummer", "EAN", "Einkaufspreis", "Listenpreis", "Lagerbestand", "Staffelmenge")
HERSTELLER, HAENDLER = "Hersteller", "Lieferant"            # von wem die «Artikelnummer» der Liste stammt


def _text(v):
    """Text einer Zelle; NaN und None sind leer."""
    return "" if v is None or v != v else kern._zelle(v)


def _zahl(v):
    return None if v is None or v != v or v == "" else float(v)


def preis_text(v):
    """1234.5 -> «1234.50», 0.0345 -> «0.0345»: Punkt, mindestens zwei Stellen, kein Tausendertrennzeichen."""
    t = f"{v:.4f}".rstrip("0")
    ganz, _, rest = t.partition(".")
    return f"{ganz}.{rest.ljust(2, '0')}"


def nummern(zeile, nummer_art=HERSTELLER):
    """(Herstellernummer, Lieferantennummer) eines Artikels. Hat die Liste nur eine Nummer, sagt `nummer_art`, wessen es ist."""
    nr, hersteller = _text(zeile.get("Artikelnummer")), _text(zeile.get("Herstellernummer"))
    if hersteller:
        return hersteller, "" if nr == hersteller else nr
    return ("", nr) if nummer_art == HAENDLER else (nr, "")


def zeilen(artikel, nummer_art=HERSTELLER):
    """Rückgabe: (spalten, zeilen als Texte, ausgelassen [{artikel, grund}], hinweise [Text])."""
    fertig, weg, doppelt = [], [], {}
    for _, z in artikel.iterrows():
        mpn, lief = nummern(z, nummer_art)
        ean = _text(z.get("EAN"))
        ean = ean if ean and kern.ean_pruefen(ean)[1] else ""
        ek, uvp = _zahl(z.get("Einkaufspreis")), _zahl(z.get("UVP"))
        if uvp is None:
            uvp = _zahl(z.get("Bruttopreis")) if not _zahl(z.get("Preiseinheit")) or z.get("Preiseinheit") == 1 else None
        name = " ".join(x for x in (mpn or lief or ean, _text(z.get("Bezeichnung"))) if x)
        if ek is None or ek <= 0:
            weg.append({"artikel": name, "grund": "Einkaufspreis fehlt" if ek is None else f"Einkaufspreis ist {preis_text(ek)}"})
            continue
        if not (mpn or lief or ean):
            weg.append({"artikel": name or "(ohne Angaben)", "grund": "keine Artikelnummer und keine EAN"})
            continue
        lager, staffel = _zahl(z.get("Lagerbestand")), _zahl(z.get("Mindestmenge"))
        fertig.append({MPN: mpn, LIEFERANT: lief, EAN: ean, EK: preis_text(ek), LISTE: "" if uvp is None else preis_text(uvp),
                       LAGER: "" if lager is None else str(int(lager)), STAFFEL: "" if staffel is None else str(int(staffel))})
        doppelt.setdefault((mpn or lief or ean, fertig[-1][STAFFEL]), set()).add(fertig[-1][EK])
    spalten = [s for s in SPALTEN if s in (MPN, EK) or any(f[s] for f in fertig)]
    hinweise = []
    ohne_mpn = sum(1 for f in fertig if not f[MPN])
    if fertig and ohne_mpn == len(fertig):
        hinweise.append("In der Datei steht keine Herstellerartikelnummer. Das ImportTool sucht dann nur über die Lieferantenartikelnummer.")
    elif ohne_mpn:
        hinweise.append(f"Bei {ohne_mpn} Artikel{'' if ohne_mpn == 1 else 'n'} fehlt die Herstellerartikelnummer.")
    mehrfach = [k for (k, _), preise in doppelt.items() if len(preise) > 1]
    if mehrfach:
        hinweise.append(f"{len(mehrfach)} Nummer{'' if len(mehrfach) == 1 else 'n'} mit verschiedenen Preisen (z.B. {mehrfach[0]}) – bitte prüfen, welcher gilt.")
    return spalten, fertig, weg, hinweise


def csv_datei(spalten, fertig, trenner=";"):
    """Bytes der CSV-Datei (UTF-8 ohne Zusatzzeichen am Anfang, sonst passt die erste Überschrift nicht)."""
    puffer = io.StringIO()
    schreiber = csv.writer(puffer, delimiter=trenner, lineterminator="\r\n")
    schreiber.writerow(spalten)
    schreiber.writerows([[f[s] for s in spalten] for f in fertig])
    return puffer.getvalue().encode("utf-8")
