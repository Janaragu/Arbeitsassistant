"""
Seite «Preislisten → Excel»
"""

import hashlib
import re
from pathlib import Path

import streamlit as st

import ki
import kern
from seiten import stil, zuordnung_ui


@st.cache_data(show_spinner=False)
def pdf_lesen(pdf_bytes):
    return kern.tabellen_lesen(pdf_bytes)


# Spalten, die in der Ergebnistabelle zuerst stehen (der Rest ist einblendbar)
WICHTIG = ["Pos", "Artikelnummer", "E-Nr", "EAN", "Bezeichnung", "Einkaufspreis", "Hinweis"]


def spalten_format():
    f = {p: st.column_config.NumberColumn(p, format="%.2f") for p in kern.PREISSPALTEN}
    f.update({p: st.column_config.NumberColumn(p, format="%g") for p in kern.ZAHLSPALTEN})
    f.update({p: st.column_config.NumberColumn(p, format="percent") for p in kern.PROZENTSPALTEN})
    f["Hinweis"] = st.column_config.TextColumn("Hinweis", width="medium")
    return f


# KI nutzbar? (Modellwahl, RAM-Prüfung und Rückfall macht ki.py; Einstellungen in der Seitenleiste)
ki_status = ki.status()
ki_bereit = ki_status["laeuft"] and any(m in ki_status["installiert"] for m in ki.MODELLE.values())

stil.kopf("Preislisten → Excel", "preislisten",
          "Preisliste oder Angebot als PDF hochladen, Spalten prüfen, saubere Excel herunterladen.")
schritt_platz = st.empty()

datei = st.file_uploader("PDF-Preisliste oder Angebot", type=["pdf"])
if datei is None:
    with schritt_platz.container():
        stil.schritte(0)
    st.stop()

pdf_bytes = datei.getvalue()
schluessel = hashlib.md5(pdf_bytes).hexdigest()
if st.session_state.get("datei") != schluessel:
    # neue Datei: alten Zustand verwerfen
    for k in [k for k in st.session_state if k.startswith(("zuo_", "erg_", "dl_"))]:
        del st.session_state[k]
    st.session_state["datei"] = schluessel

heruntergeladen = st.session_state.get(f"dl_{schluessel}", False)
with schritt_platz.container():
    stil.schritte(2 if heruntergeladen else 1, erledigt=3 if heruntergeladen else None)

with st.spinner("PDF wird gelesen …"):
    roh, info = pdf_lesen(pdf_bytes)
info = dict(info)

# -----------------------------------------------------------------------------
#  Keine Tabelle gefunden -> KI liest den Text
# -----------------------------------------------------------------------------
textmodus = False
if roh.empty:
    st.warning(f"In den {info['seiten']} Seiten wurde keine Tabelle erkannt.", icon=":material/table_rows:")
    if not any(t.strip() for t in info["text"]):
        st.error("Das PDF enthält keinen Text (eingescannt?). Bitte eine digitale Version vom Lieferanten anfordern.",
                 icon=":material/scanner:")
        st.stop()
    if not ki_bereit:
        st.info("Mit laufender lokaler KI kann das Tool die Artikel direkt aus dem Text lesen.")
        st.stop()
    if "erg_text" not in st.session_state:
        if not st.button(f"Artikel mit KI aus dem Text lesen ({info['seiten']} Seiten, dauert etwas)",
                         icon=":material/smart_toy:"):
            st.stop()
        balken = st.progress(0.0, "KI liest …")
        try:
            st.session_state["erg_text"], st.session_state["erg_text_info"] = kern.artikel_aus_text_ki(
                info["text"], lambda i, n, anteil=0: balken.progress(min(1.0, max(0.0, anteil)), f"Seite {i + 1} von {n} …"))
        except ki.KiNichtVerfuegbar as fehler:
            balken.empty()
            st.error(f"Die KI konnte den Text nicht lesen: {fehler}", icon=":material/error:")
            st.stop()
        balken.empty()
    roh = st.session_state["erg_text"]
    info["ki"] = st.session_state.get("erg_text_info")
    textmodus = True

with st.expander(f"Gelesene Rohdaten · {len(roh)} Zeilen aus {info['seiten']} Seite(n)", icon=":material/table:"):
    st.dataframe(roh, width="stretch", height=300, hide_index=True)

# -----------------------------------------------------------------------------
#  Spaltenzuordnung (Profil, Regeln, KI – von Hand korrigierbar, Korrektur wird gelernt)
# -----------------------------------------------------------------------------
auswahl = zuordnung_ui.zuordnung_pruefen(roh, info, schluessel, textmodus)
zuordnung, waehrung = auswahl["zuordnung"], auswahl["waehrung"]

# -----------------------------------------------------------------------------
#  Ergebnis
# -----------------------------------------------------------------------------
artikel, ausgelassen = kern.umwandeln(roh, zuordnung, waehrung)
mit_hinweis = artikel[artikel["Hinweis"] != ""]

st.subheader("Ergebnis", anchor=False)
kennzahlen = [("Artikel", len(artikel)),
              ("Mit Hinweis", len(mit_hinweis), "Zeilen, die du kurz prüfen solltest (in der Excel gelb)"),
              ("Ausgelassen", len(ausgelassen), "Zwischentitel, Summen, Fusszeilen")]
if "Einkaufspreis" in artikel and artikel["Einkaufspreis"].notna().any():
    kennzahlen.append(("Ø Einkaufspreis", f"{waehrung} {artikel['Einkaufspreis'].mean():,.2f}".replace(",", "’")))
stil.kennzahlen(kennzahlen)

# Hinweisarten als Badges mit Anzahl
arten = (mit_hinweis["Hinweis"].str.split("; ").explode()
         .map(lambda h: re.split(r"[«\d]", h)[0].strip(" :,")).value_counts())
if len(arten):
    stil.badges([(f"{art} · {n}", "warnung", None) for art, n in arten.items()])

nur_hinweise = st.toggle("Nur Zeilen mit Hinweis", disabled=mit_hinweis.empty, key=f"filter_{schluessel}")
stil.tabelle(mit_hinweis if nur_hinweise else artikel, WICHTIG, spalten_format(), key=f"alle_{schluessel}")

if not ausgelassen.empty:
    with st.expander(f"Ausgelassene Zeilen ({len(ausgelassen)}) – kurz prüfen, ob kein Artikel dabei ist",
                     icon=":material/visibility_off:"):
        st.dataframe(ausgelassen, width="stretch", hide_index=True)


def heruntergeladen_merken():
    st.session_state[f"dl_{schluessel}"] = True
    zuordnung_ui.merken_wenn_korrigiert(auswahl)       # Korrektur als Lieferanten-Profil lernen


excel = kern.excel_erstellen(artikel, ausgelassen, roh)
st.download_button("Excel herunterladen", excel, file_name=f"{Path(datei.name).stem}_bereinigt.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary",
                   icon=":material/download:", on_click=heruntergeladen_merken)
