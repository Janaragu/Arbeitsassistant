"""
Seite «Artikeleröffnung» – Datenblätter/Preisliste lesen, Titel und Kurzbeschreibung vorschlagen,
Export im Zielformat einer Vorlagen-Excel. Unsichere Werte sind gelb markiert, nichts wird erfunden.
"""

import hashlib
import json

import pandas as pd
import streamlit as st

import artikel
import ki
import kern
import lernen
from seiten import ki_leiste, stil, zuordnung_ui

LEER = "— leer —"
SICHERHEIT_ANZEIGE = {artikel.SICHER: "sicher", artikel.UNSICHER: "⚠ unsicher", artikel.MANUELL: "✎ manuell"}


@st.cache_data(show_spinner=False)
def text_lesen(inhalt):
    return artikel.datenblatt_text(inhalt)


@st.cache_data(show_spinner=False)
def tabelle_lesen(name, inhalt):
    return kern.datei_lesen(name, inhalt)


stil.kopf("Artikeleröffnung", "artikel",
          "Datenblätter und/oder Preisliste hochladen: technische Daten, Titel und Kurzbeschreibung im Zielformat. "
          "Unsichere Werte sind markiert, nichts wird erfunden.")
schritt_platz = st.empty()

c1, c2 = st.columns(2)
datenblaetter = c1.file_uploader("Datenblätter (PDF)", type=["pdf"], accept_multiple_files=True, key="art_db") or []
preisliste = c2.file_uploader("Preisliste (optional, PDF oder Excel)", type=["pdf", "xlsx"], key="art_pl")

# -----------------------------------------------------------------------------
#  Zielformat: Vorlagen-Excel (wird gespeichert, bis das interne Format da ist)
# -----------------------------------------------------------------------------
gespeichert = json.loads(lernen.wert("artikel_vorlage") or "null")
with st.expander("Zielformat (Vorlagen-Excel)" + (f" · gespeichert: {len(gespeichert['spalten'])} Spalten"
                                                 if gespeichert else " · Standardspalten"), icon=":material/table_view:"):
    vorlage = st.file_uploader("Vorlagen-Excel: die Spalten der ersten Zeile werden übernommen", type=["xlsx"],
                               key="art_vorlage")
    if vorlage is not None:
        spalten = artikel.vorlage_spalten(vorlage.getvalue())
        zuordnung_basis = artikel.spalten_zuordnen(spalten)
    elif gespeichert:
        spalten, zuordnung_basis = gespeichert["spalten"], gespeichert["zuordnung"]
    else:
        spalten = list(artikel.ZIELFELDER)
        zuordnung_basis = {s: s for s in spalten}
    optionen = [LEER] + list(artikel.ZIELFELDER)
    zielzuordnung = {}
    cols = st.columns(4)
    for i, s in enumerate(spalten):
        standard = zuordnung_basis.get(s)
        wahl = cols[i % 4].selectbox(s, optionen, index=optionen.index(standard) if standard in optionen else 0,
                                     key=f"art_ziel_{i}_{s}")
        zielzuordnung[s] = None if wahl == LEER else wahl
    b1, b2 = st.columns(2)
    if b1.button("Als Zielformat speichern", icon=":material/save:", disabled=vorlage is None and not gespeichert):
        lernen.wert_setzen("artikel_vorlage", artikel.vorlage_als_json(spalten, zielzuordnung))
        st.toast("Zielformat gespeichert", icon=":material/save:")
    if gespeichert and b2.button("Gespeichertes Zielformat entfernen", icon=":material/delete:"):
        lernen.wert_setzen("artikel_vorlage", "")
        st.rerun()

with st.expander("Regeln für Titel und Kurzbeschreibung", icon=":material/rule:"):
    st.caption("Platzhalter {Feld}, z.B. {Hersteller}, {Typ}, {Leistung}, {Lichtstrom}, {Farbtemperatur}, {CRI}, "
               "{Schutzart}, {Sockel}, {Dimmbar}, {Lebensdauer}, {Abmessungen}, {Gewicht}, "
               "{Energieeffizienzklasse}. Teile in [ ] fallen weg, wenn ein Wert darin fehlt.")
    titel_vorlage = st.text_input("Titel", lernen.wert("titel_vorlage", artikel.TITEL_VORLAGE))
    beschreibung_vorlage = st.text_area("Kurzbeschreibung",
                                        lernen.wert("beschreibung_vorlage", artikel.BESCHREIBUNG_VORLAGE), height=90)
    if titel_vorlage != lernen.wert("titel_vorlage", artikel.TITEL_VORLAGE):
        lernen.wert_setzen("titel_vorlage", titel_vorlage)
    if beschreibung_vorlage != lernen.wert("beschreibung_vorlage", artikel.BESCHREIBUNG_VORLAGE):
        lernen.wert_setzen("beschreibung_vorlage", beschreibung_vorlage)
    if st.button("Standardregeln wiederherstellen", icon=":material/restart_alt:"):
        lernen.wert_setzen("titel_vorlage", artikel.TITEL_VORLAGE)
        lernen.wert_setzen("beschreibung_vorlage", artikel.BESCHREIBUNG_VORLAGE)
        st.rerun()

if not datenblaetter and preisliste is None:
    with schritt_platz.container():
        stil.schritte(0)
    st.stop()

# -----------------------------------------------------------------------------
#  Preisliste (gleiche Erkennung wie «Preislisten → Excel»)
# -----------------------------------------------------------------------------
preise = None
if preisliste is not None:
    inhalt = preisliste.getvalue()
    roh, info = tabelle_lesen(preisliste.name, inhalt)
    if roh.empty:
        st.warning("In der Preisliste wurde keine Tabelle erkannt.", icon=":material/table_rows:")
    else:
        with st.expander(f"Preisliste: {preisliste.name} · Spaltenzuordnung", icon=":material/tune:"):
            auswahl = zuordnung_ui.zuordnung_pruefen(roh, dict(info), f"art_{hashlib.md5(inhalt).hexdigest()}",
                                                     titel="Spaltenzuordnung Preisliste")
        preise, _ = kern.umwandeln(roh, auswahl["zuordnung"], auswahl["waehrung"])

# -----------------------------------------------------------------------------
#  Artikel zusammenstellen
# -----------------------------------------------------------------------------
ki_ergaenzt = st.session_state.setdefault("art_ki", {})
quellen = []          # (name, text)
for d in datenblaetter:
    quellen.append((d.name, text_lesen(d.getvalue())))

artikel_liste, verwendet = [], set()
for name, text in quellen:
    m = artikel.merkmale_regeln(text)
    m.update(ki_ergaenzt.get(name, {}))
    zeile = artikel.preiszeile_finden(m, text, preise)
    if zeile is not None:
        verwendet.add(zeile.name)
    artikel_liste.append({"name": name, "text": text, "merkmale": artikel.mit_preisliste(m, zeile)})

ohne_datenblatt = [] if preise is None else [i for i in preise.index if i not in verwendet]
if ohne_datenblatt:
    mitnehmen = st.toggle(f"Auch {len(ohne_datenblatt)} Artikel der Preisliste ohne Datenblatt übernehmen",
                          value=not datenblaetter)
    if mitnehmen:
        for i in ohne_datenblatt:
            z = preise.loc[i]
            artikel_liste.append({"name": f"{z.get('Artikelnummer') or ''} {z.get('Bezeichnung') or ''}".strip(),
                                  "text": "", "merkmale": artikel.mit_preisliste({}, z)})

if not artikel_liste:
    st.info("Keine Artikel gefunden.")
    st.stop()

fehlend = sum(1 for a in artikel_liste if a["text"] and any(f not in a["merkmale"] for f in artikel.FELDER))
if fehlend:
    if st.button(f"Fehlende Felder mit KI suchen ({fehlend} Datenblatt/Datenblätter, grosses Modell, ca. 1–2 Min. "
                 "pro Datenblatt)", icon=":material/smart_toy:"):
        balken = st.progress(0.0, "KI liest die Datenblätter …")
        for i, a in enumerate(x for x in artikel_liste if x["text"]):
            balken.progress(i / fehlend, f"{a['name']} …")
            try:
                neu, info = artikel.merkmale_ki(a["text"], a["merkmale"])
            except ki.KiNichtVerfuegbar as fehler:
                st.error(f"KI nicht verfügbar: {fehler}", icon=":material/error:")
                break
            ki_ergaenzt[a["name"]] = {f: v for f, v in neu.items() if v["herkunft"] == "KI"}
            if info:
                st.caption(f":material/smart_toy: {a['name']}: {ki_leiste.info_text(info)} · "
                           f"{len(ki_ergaenzt[a['name']])} Feld(er) gefunden")
        balken.empty()
        st.rerun()

with schritt_platz.container():
    stil.schritte(1 if not st.session_state.get("art_heruntergeladen") else 2,
                  erledigt=3 if st.session_state.get("art_heruntergeladen") else None)

# -----------------------------------------------------------------------------
#  Prüfen und korrigieren
# -----------------------------------------------------------------------------
alle_unsicher = sum(1 for a in artikel_liste for m in a["merkmale"].values() if m["sicherheit"] == artikel.UNSICHER)
stil.kennzahlen([("Artikel", len(artikel_liste)),
                 ("Unsichere Werte", alle_unsicher, "Gelb in der Excel, bitte prüfen"),
                 ("Felder gefunden", sum(len(a["merkmale"]) for a in artikel_liste))])

for nr, a in enumerate(artikel_liste):
    m = a["merkmale"]
    with st.container(border=True):
        unsicher = [f for f, x in m.items() if x["sicherheit"] == artikel.UNSICHER]
        stil.badges([(a["name"], "neutral", "description"),
                     (f"{len(m) - len(unsicher)} sicher", "ok", "check")]
                    + ([(f"{len(unsicher)} unsicher", "warnung", "warning")] if unsicher else []))

        # Werte prüfen und korrigieren (Änderung = «manuell»)
        tabelle = pd.DataFrame([{"Feld": f, "Wert": m[f]["wert"] if f in m else "",
                                 "Sicherheit": SICHERHEIT_ANZEIGE.get(m[f]["sicherheit"], "") if f in m else "",
                                 "Herkunft": m[f]["herkunft"] if f in m else "",
                                 "Textstelle / Hinweis": (" · ".join(x for x in (m[f]["quelle"], m[f]["hinweis"]) if x)
                                                          if f in m else "")}
                                for f in artikel.ALLE_FELDER])
        schluessel = hashlib.md5(json.dumps(m, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]
        bearbeitet = st.data_editor(tabelle, hide_index=True, width="stretch", disabled=["Feld", "Sicherheit",
                                    "Herkunft", "Textstelle / Hinweis"], key=f"art_tab_{nr}_{schluessel}",
                                    column_config={"Wert": st.column_config.TextColumn(width="medium"),
                                                   "Textstelle / Hinweis": st.column_config.TextColumn(width="large")})
        for _, z in bearbeitet.iterrows():
            alt = m.get(z["Feld"], {}).get("wert", "")
            neu = str(z["Wert"] or "").strip()
            if neu != alt:
                if neu:
                    m[z["Feld"]] = artikel.merkmal(neu, artikel.MANUELL, "manuell", "", f"vorher: {alt}" if alt else "")
                else:
                    m.pop(z["Feld"], None)

        titel, titel_unsicher = artikel.vorlage_fuellen(titel_vorlage, m)
        beschreibung, beschr_unsicher = artikel.vorlage_fuellen(beschreibung_vorlage, m)
        h = hashlib.md5((titel + beschreibung).encode()).hexdigest()[:8]
        a["titel"] = (st.text_input("Titel", titel, key=f"art_titel_{nr}_{h}"), titel_unsicher)
        a["beschreibung"] = (st.text_area("Kurzbeschreibung", beschreibung, key=f"art_beschr_{nr}_{h}", height=80),
                             beschr_unsicher)
        if titel_unsicher or beschr_unsicher:
            st.caption(":orange-badge[:material/warning: enthält unsichere Werte]")

# -----------------------------------------------------------------------------
#  Export
# -----------------------------------------------------------------------------
excel = artikel.excel_erstellen(artikel_liste, spalten, zielzuordnung)
st.download_button("Excel im Zielformat herunterladen", excel, file_name="Artikeleroeffnung.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary",
                   icon=":material/download:", on_click=lambda: st.session_state.update(art_heruntergeladen=True))
