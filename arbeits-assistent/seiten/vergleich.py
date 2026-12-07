"""
Seite «Preislisten-Vergleich» – alte und neue Preisliste (PDF oder Excel) abgleichen
"""

import hashlib
from pathlib import Path

import streamlit as st

import kern
import vergleich
from seiten import stil, zuordnung_ui


@st.cache_data(show_spinner=False)
def lesen(name, inhalt):
    return kern.datei_lesen(name, inhalt)


def chf(x, waehrung):
    return f"{waehrung} {x:,.2f}".replace(",", "’")


stil.kopf("Preislisten-Vergleich", "vergleich",
          "Alte und neue Preisliste hochladen (PDF oder Excel): Preisänderungen, neue und weggefallene Artikel.")
schritt_platz = st.empty()

links, rechts = st.columns(2)
dateien = {
    "alt": links.file_uploader("Alte Preisliste (PDF oder Excel)", type=["pdf", "xlsx"], key="vg_alt"),
    "neu": rechts.file_uploader("Neue Preisliste (PDF oder Excel)", type=["pdf", "xlsx"], key="vg_neu"),
}
if not all(dateien.values()):
    with schritt_platz.container():
        stil.schritte(0)
    st.stop()

# -----------------------------------------------------------------------------
#  Beide Listen einlesen und zuordnen (gleiche Erkennung wie «Preislisten → Excel»)
# -----------------------------------------------------------------------------
listen, auswahl = {}, {}
for art, datei in dateien.items():
    inhalt = datei.getvalue()
    schluessel = f"{art}_{hashlib.md5(inhalt).hexdigest()}"
    with st.spinner(f"{datei.name} wird gelesen …"):
        roh, info = lesen(datei.name, inhalt)
    if roh.empty:
        st.error(f"In «{datei.name}» wurde keine Tabelle erkannt.", icon=":material/table_rows:")
        st.stop()
    titel = "Alte Liste" if art == "alt" else "Neue Liste"
    with st.expander(f"{titel}: {datei.name} · {len(roh)} Zeilen · Spaltenzuordnung", icon=":material/tune:"):
        auswahl[art] = zuordnung_ui.zuordnung_pruefen(roh, dict(info), schluessel, titel=f"Spaltenzuordnung {titel}")
    listen[art], _ = kern.umwandeln(roh, auswahl[art]["zuordnung"], auswahl[art]["waehrung"])

waehrung = auswahl["neu"]["waehrung"]
erg = vergleich.abgleichen(listen["alt"], listen["neu"])
k = erg["kennzahlen"]
heruntergeladen = st.session_state.get("vg_heruntergeladen") == (dateien["alt"].name, dateien["neu"].name)
with schritt_platz.container():
    stil.schritte(2 if heruntergeladen else 1, erledigt=3 if heruntergeladen else None)

if not k["gefunden"]:
    st.warning("Kein Artikel kommt in beiden Listen vor. Stimmt die Zuordnung von Artikelnummer/EAN/E-Nr?",
               icon=":material/link_off:")

# -----------------------------------------------------------------------------
#  Kennzahlen
# -----------------------------------------------------------------------------
st.subheader("Ergebnis", anchor=False)
stil.kennzahlen([
    (f"Preisänderungen ({k['preisfeld']})", k["aenderungen"],
     f"{k['erhoehungen']} Erhöhungen, {k['senkungen']} Senkungen von {k['gefunden']} Artikeln in beiden Listen"),
    ("Ø Änderung", f"{k['durchschnitt']:+.1%}" if k["durchschnitt"] is not None else "–",
     "Durchschnitt der geänderten Preise"),
    ("Neue Artikel", k["neu"]), ("Weggefallen", k["weggefallen"]),
    ("Geänderte Stammdaten", k["daten"], "Bezeichnung, Einheit oder EAN anders"),
])
extreme = []
for titel, e, art in (("Grösste Erhöhung", k["groesste_erhoehung"], "fehler"),
                      ("Grösste Senkung", k["groesste_senkung"], "ok")):
    if e:
        extreme.append((f"{titel}: {e['Artikelnummer']} {e['Bezeichnung'][:30]} "
                        f"{chf(e['Alt'], waehrung)} → {chf(e['Neu'], waehrung)} ({e['Differenz %']:+.1%})",
                        art, "trending_up" if art == "fehler" else "trending_down"))
stil.badges(extreme)

# -----------------------------------------------------------------------------
#  Details
# -----------------------------------------------------------------------------
reiter = st.tabs([f":material/sell: Preisänderungen ({len(erg['preise'])})",
                  f":material/add_circle: Neu ({k['neu']})", f":material/remove_circle: Weggefallen ({k['weggefallen']})",
                  f":material/edit: Stammdaten ({k['daten']})", f":material/checklist: Zu ändern ({len(erg['zu_aendern'])})"])
geld = {s: st.column_config.NumberColumn(s, format="%.2f") for s in ("Alt", "Neu", "Differenz")}
geld["Differenz %"] = st.column_config.NumberColumn("Differenz %", format="percent")

with reiter[0]:
    f1, f2, f3 = st.columns(3)
    felder = sorted(erg["preise"]["Preisfeld"].unique(), key=lambda p: vergleich.PREISFELDER.index(p))
    preisfeld = f1.selectbox("Preisfeld", ["alle"] + felder, index=1 if felder else 0)
    ab = f2.slider("Nur Änderungen ab (%)", 0, 30, 0)
    richtung = f3.segmented_control("Richtung", ["alle", "Erhöhungen", "Senkungen"], default="alle") or "alle"
    gefiltert = vergleich.filtern(erg["preise"], ab, richtung, None if preisfeld == "alle" else preisfeld)
    st.caption(f"{len(gefiltert)} von {len(erg['preise'])} Preisänderungen")
    stil.tabelle(gefiltert.sort_values("Differenz %", ascending=False),
                 ["Artikelnummer", "Bezeichnung", "Preisfeld", "Alt", "Neu", "Differenz", "Differenz %"],
                 geld, key="vg_alle_preise")

with reiter[1]:
    stil.tabelle(erg["neu"], ["Artikelnummer", "EAN", "Bezeichnung", "Einkaufspreis", "UVP"],
                 {"Einkaufspreis": geld["Alt"], "UVP": geld["Alt"]}, key="vg_alle_neu")
with reiter[2]:
    stil.tabelle(erg["weggefallen"], ["Artikelnummer", "EAN", "Bezeichnung", "Einkaufspreis", "UVP"],
                 {"Einkaufspreis": geld["Alt"], "UVP": geld["Alt"]}, key="vg_alle_weg")
with reiter[3]:
    stil.tabelle(erg["daten"], ["Artikelnummer", "Bezeichnung", "Feld", "Alt", "Neu"], key="vg_alle_daten")
with reiter[4]:
    st.caption("Was in unserem System angepasst werden muss.")
    stil.tabelle(erg["zu_aendern"], list(erg["zu_aendern"].columns), key="vg_alle_aendern")


def heruntergeladen_merken():
    st.session_state["vg_heruntergeladen"] = (dateien["alt"].name, dateien["neu"].name)
    for a in auswahl.values():
        zuordnung_ui.merken_wenn_korrigiert(a)


excel = vergleich.excel_erstellen(erg, dateien["alt"].name, dateien["neu"].name, waehrung)
st.download_button("Vergleich als Excel herunterladen", excel,
                   file_name=f"Vergleich_{Path(dateien['neu'].name).stem}.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary",
                   icon=":material/download:", on_click=heruntergeladen_merken)
