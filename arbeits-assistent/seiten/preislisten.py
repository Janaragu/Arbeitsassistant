"""
Seite «Preislisten → Excel»
"""

import hashlib
from pathlib import Path

import pandas as pd
import streamlit as st

import kern

@st.cache_data(show_spinner=False)
def pdf_lesen(pdf_bytes):
    return kern.tabellen_lesen(pdf_bytes)


# -----------------------------------------------------------------------------
#  Seitenleiste: lokales Modell
# -----------------------------------------------------------------------------
with st.sidebar:
    st.header("Lokale KI (Ollama)")
    modell = st.text_input("Modell", kern.STANDARD_MODELL)
    laeuft, vorhanden, modelle = kern.ollama_status(modell)
    if not laeuft:
        st.error("Ollama läuft nicht. Ollama-App starten – bis dahin arbeitet das Tool mit Stichwort-Regeln.")
    elif not vorhanden:
        st.warning(f"Modell fehlt. Im Terminal ausführen:\n\n`ollama pull {modell}`")
        if modelle:
            st.caption("Installiert: " + ", ".join(modelle))
    else:
        st.success(f"Bereit: {modell}")
    ki_bereit = laeuft and vorhanden
    ki_nutzen = st.toggle("KI für Spaltenzuordnung nutzen", value=ki_bereit, disabled=not ki_bereit)
    st.divider()
    st.caption("Alles läuft lokal auf diesem Laptop. Es werden keine Daten ins Internet gesendet.")

st.title("📄 Preislisten → Excel")
st.write("Lieferanten-Preisliste als PDF hochladen → Spalten prüfen → saubere Excel herunterladen.")

datei = st.file_uploader("PDF-Preisliste", type=["pdf"])
if datei is None:
    st.stop()

pdf_bytes = datei.getvalue()
schluessel = hashlib.md5(pdf_bytes).hexdigest()
if st.session_state.get("datei") != schluessel:
    # neue Datei: alten Zustand verwerfen
    for k in [k for k in st.session_state if k.startswith(("zuo_", "erg_"))]:
        del st.session_state[k]
    st.session_state["datei"] = schluessel

with st.spinner("PDF wird gelesen …"):
    roh, info = pdf_lesen(pdf_bytes)

# -----------------------------------------------------------------------------
#  Kein Tabelle gefunden -> KI liest den Text
# -----------------------------------------------------------------------------
textmodus = False
if roh.empty:
    st.warning(f"In den {info['seiten']} Seiten wurde keine Tabelle erkannt.")
    if not any(t.strip() for t in info["text"]):
        st.error("Das PDF enthält keinen Text (eingescannt?). Bitte eine digitale Version vom Lieferanten anfordern.")
        st.stop()
    if not ki_bereit:
        st.info("Mit laufender lokaler KI kann das Tool die Artikel direkt aus dem Text lesen.")
        st.stop()
    if "erg_text" not in st.session_state:
        if not st.button(f"Artikel mit KI aus dem Text lesen ({info['seiten']} Seiten, dauert etwas)"):
            st.stop()
        balken = st.progress(0.0, "KI liest …")
        st.session_state["erg_text"] = kern.artikel_aus_text_ki(
            info["text"], modell, lambda i, n: balken.progress(i / n, f"Seite {i + 1} von {n} …"))
        balken.empty()
    roh = st.session_state["erg_text"]
    textmodus = True

# -----------------------------------------------------------------------------
#  Schritt 1: Rohdaten
# -----------------------------------------------------------------------------
with st.expander(f"1 · Gelesene Rohdaten – {len(roh)} Zeilen, {info['seiten']} Seite(n)", expanded=False):
    st.dataframe(roh, width="stretch", height=300)

# -----------------------------------------------------------------------------
#  Schritt 2: Spaltenzuordnung (Vorschlag von KI oder Regeln, von Hand korrigierbar)
# -----------------------------------------------------------------------------
spalten = list(roh.columns)
if "zuo_vorschlag" not in st.session_state:
    quelle = "Stichwort-Regeln"
    if textmodus:
        vorschlag, waehrung = {z: z for z in kern.ZIELSPALTEN}, kern.waehrung_erkennen(info["text"])
        quelle = "KI (Textmodus)"
    else:
        vorschlag, waehrung = kern.zuordnung_regeln(spalten), kern.waehrung_erkennen(info["text"])
        if ki_nutzen:
            try:
                with st.spinner("Lokale KI ordnet die unklaren Spalten zu …"):
                    vorschlag, waehrung, ki_gefragt = kern.zuordnung_ki(roh, info["text"], modell)
                quelle = (f"Stichwort-Regeln + KI ({modell}) für unklare Spalten" if ki_gefragt
                          else "Stichwort-Regeln (alle Spalten eindeutig, KI nicht nötig)")
            except Exception as fehler:  # KI-Fehler -> Regeln bleiben als Vorschlag
                st.warning(f"KI-Zuordnung fehlgeschlagen ({fehler}). Vorschlag stammt aus den Stichwort-Regeln.")
    st.session_state["zuo_vorschlag"] = vorschlag
    st.session_state["zuo_waehrung"] = waehrung
    st.session_state["zuo_quelle"] = quelle

vorschlag = st.session_state["zuo_vorschlag"]
st.subheader("2 · Spaltenzuordnung prüfen")
st.caption(f"Vorschlag von: {st.session_state['zuo_quelle']}. Falls etwas falsch ist, hier korrigieren. "
           "Einkaufspreis auf «— keine —» lassen, wenn die PDF nur Bruttopreis + Rabatt oder einen Nettobetrag "
           "hat: Er wird dann pro Stück berechnet.")

optionen = ["— keine —"] + spalten
zuordnung = {}
cols = st.columns(4)
for i, ziel in enumerate(kern.ZIELSPALTEN):
    standard = vorschlag.get(ziel)
    with cols[i % 4]:
        wahl = st.selectbox(ziel, optionen, index=optionen.index(standard) if standard in spalten else 0,
                            help=kern.ZIELSPALTEN[ziel], key=f"zuo_{ziel}_{schluessel}")
    zuordnung[ziel] = None if wahl == "— keine —" else wahl
with cols[len(kern.ZIELSPALTEN) % 4]:
    w = st.session_state["zuo_waehrung"]
    waehrung = st.selectbox("Währung", kern.WAEHRUNGEN,
                            index=kern.WAEHRUNGEN.index(w) if w in kern.WAEHRUNGEN else 0,
                            key=f"zuo_waehrung_wahl_{schluessel}")

doppelt = [s for s in set(zuordnung.values()) if s and list(zuordnung.values()).count(s) > 1]
if doppelt:
    st.warning("Diese Spalte ist mehrfach zugeordnet: " + ", ".join(doppelt))

# -----------------------------------------------------------------------------
#  Schritt 3: Ergebnis
# -----------------------------------------------------------------------------
artikel, ausgelassen = kern.umwandeln(roh, zuordnung, waehrung)
mit_hinweis = artikel[artikel["Hinweis"] != ""]

st.subheader("3 · Ergebnis")
m1, m2, m3 = st.columns(3)
m1.metric("Artikel", len(artikel))
m2.metric("Mit Hinweis (gelb)", len(mit_hinweis))
m3.metric("Ausgelassen", len(ausgelassen), help="Zwischentitel, Summen, Leerzeilen")

formate = {p: "{:,.2f}" for p in kern.PREISSPALTEN}
formate.update({p: "{:g}" for p in kern.ZAHLSPALTEN})
formate.update({p: "{:.1%}" for p in kern.PROZENTSPALTEN})
st.dataframe(
    artikel.style.apply(lambda z: ["background-color: #FFF2CC" if z["Hinweis"] else "" for _ in z], axis=1)
                 .format({s: f for s, f in formate.items() if s in artikel.columns}, na_rep=""),
    width="stretch", height=420)

if not ausgelassen.empty:
    with st.expander(f"Ausgelassene Zeilen ({len(ausgelassen)}) – kurz prüfen, ob kein Artikel dabei ist"):
        st.dataframe(ausgelassen, width="stretch")

excel = kern.excel_erstellen(artikel, ausgelassen, roh)
st.download_button("⬇️ Excel herunterladen", excel, file_name=f"{Path(datei.name).stem}_bereinigt.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
