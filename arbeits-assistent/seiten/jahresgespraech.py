"""
Seite «Jahresgespräch-Präsentation»
Ausgefüllte Eingabe-Excel (+ Bilder) hochladen -> fertige PPTX herunterladen.
"""

import io
import tempfile
from pathlib import Path

import streamlit as st

import jahresgespraech_generator as jg
from seiten import stil

ORDNER = Path(__file__).resolve().parent.parent
VORLAGEN = ORDNER / "vorlagen"
MUSTER = VORLAGEN / jg.MUSTER_STANDARD

# Bildfelder in der Excel: Feldname -> Beschriftung
BILDFELDER = {
    "Logo": "Logo Lieferant",
    "LG_Bild_Wert": "Screenshot Lagerwert & -reichweite",
    "LG_Bild_Mover": "Screenshot Slow- & Nonmover",
    "WEP_Bild": "Screenshot WEP-Auswertung",
    "MK_Bild": "Eigenes Marketing-Bild",
}

stil.kopf("Jahresgespräch-Präsentation", "jahresgespraech",
          "Ausgefüllte Eingabe-Excel hochladen, fertige PowerPoint herunterladen.")
schritt_platz = st.empty()

# -----------------------------------------------------------------------------
#  Muster-Präsentation
# -----------------------------------------------------------------------------
if MUSTER.exists():
    stil.badges([(f"Muster: vorlagen/{MUSTER.name}", "ok", "check")])
    muster_bytes = MUSTER.read_bytes()
else:
    with st.container(border=True):
        st.markdown("**Muster-Präsentation hinterlegen** (nur beim ersten Mal)")
        st.caption("Lade einmal die Steffen-Präsentation hoch. Sie wird dann für alle weiteren Lieferanten verwendet.")
        muster_datei = st.file_uploader("Muster-Präsentation (17 Folien)", type=["pptx"], key="jg_muster")
        if muster_datei is None:
            with schritt_platz.container():
                stil.schritte(0)
            st.stop()
        muster_bytes = muster_datei.getvalue()
        if st.button("Als Standard-Muster speichern", icon=":material/save:"):
            VORLAGEN.mkdir(exist_ok=True)
            MUSTER.write_bytes(muster_bytes)
            st.success(f"Gespeichert unter vorlagen/{MUSTER.name}")
            st.rerun()

# -----------------------------------------------------------------------------
#  Excel und Bilder
# -----------------------------------------------------------------------------
excel = st.file_uploader("Ausgefüllte Eingabe-Excel", type=["xlsx"], key="jg_excel")
if excel is None:
    with schritt_platz.container():
        stil.schritte(0)
    st.stop()

bilder = st.file_uploader("Bilder (Logo, Screenshots) – optional, können auch später in PowerPoint eingefügt werden",
                          type=["png", "jpg", "jpeg"], accept_multiple_files=True, key="jg_bilder")
bilder = {b.name: b.getvalue() for b in (bilder or [])}

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    excel_pfad = tmp / excel.name
    excel_pfad.write_bytes(excel.getvalue())
    try:
        eingabe = jg.Eingabe(excel_pfad)
    except Exception as fehler:
        st.error(f"Die Excel kann nicht gelesen werden: {fehler}", icon=":material/error:")
        st.stop()

    lieferant = eingabe.txt("Lieferant") or "?"
    jahr = eingabe.txt("Jahr") or "?"
    st.subheader(f"Alltron x {lieferant} · Jahresgespräch {jahr}", anchor=False)

    # Welche Bilder erwartet die Excel, welche sind hochgeladen?
    hochgeladen = {n.lower() for n in bilder}
    zeilen = []
    for feld, beschriftung in BILDFELDER.items():
        try:
            name = eingabe.txt(feld)
        except KeyError:
            continue
        if not name:
            continue
        da = Path(name).name.lower() in hochgeladen
        zeilen.append({"Bild": beschriftung, "Dateiname in Excel": name,
                       "Status": "✓ hochgeladen" if da else "fehlt – Platzhalter"})
    if zeilen:
        fehlen = sum(1 for z in zeilen if not z["Status"].startswith("✓"))
        stil.badges([(f"{len(zeilen) - fehlen} von {len(zeilen)} Bildern hochgeladen",
                      "ok" if not fehlen else "warnung", "image")])
        st.dataframe(zeilen, width="stretch", hide_index=True)

    ohne_bilder = st.toggle("Ohne Bilder erstellen (überall Platzhalter)", value=False)

    if st.button("Präsentation erstellen", type="primary", icon=":material/slideshow:"):
        for name, inhalt in bilder.items():
            (tmp / name).write_bytes(inhalt)
        muster_pfad = tmp / "_muster.pptx"
        muster_pfad.write_bytes(muster_bytes)
        try:
            with st.spinner("Präsentation wird erstellt …"):
                gen = jg.Generator(muster_pfad, jg.Eingabe(excel_pfad), ohne_bilder)
                prs = gen.erstellen()
                puffer = io.BytesIO()
                prs.save(puffer)
            st.session_state["jg_ergebnis"] = {
                "excel": excel.name,
                "pptx": puffer.getvalue(),
                "name": Path(excel.name).stem + ".pptx",
                "hinweise": list(dict.fromkeys(gen.hinweise)),
                "folien": len(prs.slides),
            }
        except Exception as fehler:
            st.session_state.pop("jg_ergebnis", None)
            st.error(f"Fehler beim Erstellen: {fehler}", icon=":material/error:")

# -----------------------------------------------------------------------------
#  Ergebnis
# -----------------------------------------------------------------------------
erg = st.session_state.get("jg_ergebnis")
fertig = bool(erg and erg["excel"] == excel.name)
heruntergeladen = fertig and st.session_state.get("jg_heruntergeladen") == erg["name"]
with schritt_platz.container():
    stil.schritte(2 if fertig else 1, erledigt=3 if heruntergeladen else None)

if fertig:
    stil.kennzahlen([("Folien", erg["folien"]), ("Hinweise", len(erg["hinweise"]),
                                                  "Felder, die leer waren oder nicht passten")])
    for h in erg["hinweise"]:
        st.warning(h, icon=":material/info:")
    st.download_button("PowerPoint herunterladen", erg["pptx"], file_name=erg["name"],
                       mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                       type="primary", icon=":material/download:",
                       on_click=lambda: st.session_state.update(jg_heruntergeladen=erg["name"]))
