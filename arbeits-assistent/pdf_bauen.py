"""
pdf_bauen.py – ein PDF aus mehreren Bausteinen: Text, Tabellen, Bilder, fertige PDFs und Office-Dateien

Eigene Seiten (Text, Tabellen, Bilder) werden mit dokument.py gesetzt, fertige PDFs unverändert eingefügt. PowerPoint und
Word wandelt das installierte Office um, Excel auf Wunsch auch. Die Seitenzahlen laufen über das ganze Dokument.
"""

import io
import re

import dokument
import excel_lesen
import folien_plan
import kern
import office
import zeichnung

ARTEN = {"pdf": "pdf", "png": "bild", "jpg": "bild", "jpeg": "bild", "webp": "bild", "xlsx": "tabelle", "xlsm": "tabelle", "csv": "tabelle", "txt": "text", "md": "text",
         "pptx": "office", "docx": "office"}


def einlesen(name, inhalt):
    """Datei prüfen und beschreiben: {"art", "seiten", "info", …} – wirft kern.LeseFehler mit einem verständlichen Satz."""
    endung = name.lower().rsplit(".", 1)[-1]
    art = ARTEN.get(endung)
    if not art:
        raise kern.LeseFehler("Diese Datei kann ich nicht in ein PDF umwandeln. Möglich sind PDF, Bilder, Excel, CSV, Text, Word und PowerPoint.")
    b = {"art": art, "name": name, "inhalt": inhalt}
    if art == "pdf":
        try:
            b["seiten"] = zeichnung.seitenzahl(inhalt)
        except Exception as f:  # noqa: BLE001
            raise kern.lesefehler(name, inhalt, f) from f
        b["info"] = f"{b['seiten']} {'Seite' if b['seiten'] == 1 else 'Seiten'}"
    elif art == "bild":
        from PIL import Image
        try:
            img = Image.open(io.BytesIO(inhalt))
            b["info"] = f"{img.width} × {img.height} Pixel"
        except Exception as f:  # noqa: BLE001
            raise kern.LeseFehler("Das Bild kann ich nicht lesen. Bitte als PNG oder JPG speichern.") from f
    elif art == "tabelle":
        b["teile"], b["hinweise"] = excel_lesen.lesen(name, inhalt)
        tabellen = [t for t in b["teile"] if isinstance(t, excel_lesen.Tabelle)]
        zeilen = sum(len(t.daten()) for t in tabellen)
        b["info"] = f"{len(tabellen)} {'Tabelle' if len(tabellen) == 1 else 'Tabellen'}, {zeilen} {'Zeile' if zeilen == 1 else 'Zeilen'}"
        b["genau"] = office.programm("." + endung) if endung != "csv" else None
    elif art == "text":
        for k in ("utf-8-sig", "cp1252"):
            try:
                b["text"] = inhalt.decode(k)
                break
            except UnicodeDecodeError:
                continue
        b["info"] = f"{len(b['text'].split())} Wörter"
    else:
        womit = office.programm("." + endung)
        if endung == "docx" and not womit:
            b["art"], b["text"] = "text", _docx_text(inhalt)
            b["info"] = "nur der Text (Word ist hier nicht installiert)"
        else:
            b["info"] = {"pptx": "PowerPoint", "docx": "Word"}[endung]
    return b


def _docx_text(inhalt):
    """Absätze, Listen und Tabellen einer Word-Datei als einfacher Text mit Überschriften."""
    import zipfile

    from lxml import etree
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    x = etree.fromstring(zipfile.ZipFile(io.BytesIO(inhalt)).read("word/document.xml"))
    aus = []
    for el in x.find(f"{w}body"):
        if el.tag == f"{w}p":
            text = "".join(t.text or "" for t in el.iter(f"{w}t")).strip()
            st = el.find(f"{w}pPr/{w}pStyle")
            st = (st.get(f"{w}val") or "").lower() if st is not None else ""
            m = re.match(r"(heading|berschrift|überschrift)(\d)", st)
            if text:
                aus.append(("#" * min(3, int(m.group(2))) + " " if m else "# " if st in ("title", "titel") else "- " if el.find(f"{w}pPr/{w}numPr") is not None else "") + text
                           + ("" if el.find(f"{w}pPr/{w}numPr") is not None else "\n"))
        elif el.tag == f"{w}tbl":
            zeilen = [["".join(t.text or "" for t in tc.iter(f"{w}t")).replace("|", "/") for tc in tr.findall(f"{w}tc")] for tr in el.findall(f"{w}tr")]
            if zeilen:
                aus += ["", "| " + " | ".join(zeilen[0]) + " |", "|" + "---|" * len(zeilen[0]), *("| " + " | ".join(z) + " |" for z in zeilen[1:]), ""]
    return "\n".join(aus)


def seitenwahl(text, n):
    """«1-3, 5» -> [0, 1, 2, 4]; leer = alle"""
    text = (text or "").strip()
    if not text:
        return list(range(n))
    aus = []
    for teil in re.split(r"[,;]+", text):
        m = re.fullmatch(r"\s*(\d+)?\s*(?:[-–]\s*(\d+)?)?\s*", teil)
        if not m or not (m.group(1) or m.group(2)):
            raise ValueError(f"«{teil.strip()}» ist keine Seitenangabe. Beispiel: 1-3, 5")
        a = int(m.group(1) or 1)
        b = int(m.group(2)) if m.group(2) else (n if re.search(r"[-–]", teil) else a)
        if a < 1 or a > n:
            raise ValueError(f"Seite {a} gibt es nicht (das PDF hat {n}).")
        aus += range(a - 1, min(b, n))
    return aus


def _auszug(pdf, seiten):
    import pypdfium2 as pdfium
    quelle, neu = pdfium.PdfDocument(pdf), pdfium.PdfDocument.new()
    neu.import_pages(quelle, seiten)
    puffer = io.BytesIO()
    neu.save(puffer)
    neu.close()
    quelle.close()
    return puffer.getvalue()


def bauen(titel, unter, bausteine, stil=None):
    """bausteine: Liste aus {"art", …} in der Reihenfolge des PDFs. Rückgabe {"pdf", "seiten", "hinweise", "pruefung"}"""
    stil = dict(stil or {})
    gruppen, hinweise = [], []                                    # ("eigen", [Bausteine]) oder ("pdf", Bytes)
    for b in bausteine:
        if b["art"] in ("pdf", "office") or (b["art"] == "tabelle" and b.get("wie_excel")):
            daten = b["inhalt"]
            if b["art"] != "pdf":
                daten, womit = office.als_pdf(b["name"], b["inhalt"])
                if daten is None and b["name"].lower().endswith(".pptx"):
                    import folien_bild
                    daten, _ = folien_bild.pdf(b["inhalt"])
                elif daten is None:
                    hinweise.append(womit or f"«{b['name']}» konnte ich nicht umwandeln.")
                    continue
            n = zeichnung.seitenzahl(daten)
            wahl = seitenwahl(b.get("seitenwahl"), n)
            gruppen.append(("pdf", _auszug(daten, wahl) if wahl != list(range(n)) else daten))
        elif gruppen and gruppen[-1][0] == "eigen":
            gruppen[-1][1].append(b)
        else:
            gruppen.append(("eigen", [b]))
    if (titel or "").strip() and (not gruppen or gruppen[0][0] != "eigen"):
        gruppen.insert(0, ("eigen", []))
    if not gruppen:
        raise ValueError("Es ist noch nichts da, das ins PDF kommt.")

    def dokument_von(teile, erstes):
        d = dokument.Dokument(titel or (teile[0].get("titel") if teile else "") or "Dokument", unter if erstes else "", stil)
        d.ohne_kopf = not (erstes and (titel or "").strip())
        for b in teile:
            if b.get("titel"):
                d.ueberschrift(b["titel"])
            if b["art"] == "text":
                d.markdown(b["text"])
            elif b["art"] == "bild":
                d.bild(b["inhalt"], b.get("text") or "")
            elif b["art"] == "tabelle":
                _tabellen(d, b)
        return d
    fertig, summe = [], 0
    vorab = []
    for i, (art, x) in enumerate(gruppen):
        if art == "pdf":
            vorab.append(zeichnung.seitenzahl(x))
        else:
            d = dokument_von(x, i == 0)
            d.fertig()
            vorab.append(len(d.seiten))
    gesamt, zellen, fehlen = sum(vorab), 0, []
    for i, (art, x) in enumerate(gruppen):
        if art == "pdf":
            fertig.append(x)
        else:
            d = dokument_von(x, i == 0)
            pdf = d.fertig(summe, gesamt)
            p = d.pruefen(pdf)
            zellen, fehlen = zellen + p["zellen"], fehlen + p["fehlen"]
            hinweise += d.hinweise
            fertig.append(pdf)
        summe += vorab[i]
    pdf = dokument.zusammenfuegen(fertig)
    return {"pdf": pdf, "seiten": gesamt, "hinweise": list(dict.fromkeys(hinweise)), "pruefung": {"zellen": zellen, "fehlen": fehlen}}


def _tabellen(d, b):
    """Alle Tabellen einer Excel; auf Wunsch mit Diagramm davor."""
    teile = b["teile"]
    for i, t in enumerate(teile):
        if isinstance(t, excel_lesen.Text):
            d.ueberschrift(t.titel, 2)
            d.liste(t.punkte)
            continue
        titel = t.titel or (t.blatt if not folien_plan.ALLGEMEIN.match(t.blatt or "Tabelle1") else "")
        if titel and (len(teile) > 1 or t.titel) and titel != b.get("titel"):
            d.ueberschrift(titel, 2 if b.get("titel") else 1)
        if b.get("diagramm"):
            e = next((e for e in folien_plan.eintraege([t]) if e["art"] == "diagramm" and not e.get("gruppe")), None)
            if e:
                if e.get("unter"):
                    d.absatz(e["unter"].rstrip(".") + ".", leise=True)
                d.diagramm({"titel": titel, "quelle": b.get("name")}, [t], e, 210)
        d.tabelle(t)
        for n in t.notizen:
            d.absatz(n, leise=True)


__all__ = ["einlesen", "bauen", "seitenwahl", "ARTEN"]
