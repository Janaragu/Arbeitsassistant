"""
Seite «Gelerntes» – was das Tool aus deinen Korrekturen gelernt hat (ansehen, löschen, zurücksetzen)
"""

import pandas as pd
import streamlit as st

import lernen
from seiten import stil

stil.kopf("Gelerntes", "gelerntes",
          "Was sich das Tool aus deinen Korrekturen gemerkt hat. Alles liegt nur auf diesem Laptop "
          "(daten/gelernt.sqlite).")

n = lernen.anzahl()
stil.kennzahlen([("Lieferanten-Profile", n["profile"], "Spaltenzuordnungen pro Lieferant"),
                 ("Mail-Beispiele", n["mail"], "Geänderte Kategorien/Prioritäten und gelöschte Aufgaben"),
                 ("Antwort-Beispiele", n["antwort"], "Deine bearbeiteten Entwürfe (Stilvorlagen)")])


def liste(art, df, spalten_config=None, leer="Noch nichts gelernt."):
    """Tabelle mit Mehrfachauswahl und Knopf zum Löschen der ausgewählten Einträge."""
    if df.empty:
        stil.hinweis_leer(leer)
        return
    auswahl = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="multi-row",
                           column_order=[c for c in df.columns if c != "id"], column_config=spalten_config,
                           key=f"tabelle_{art}")
    zeilen = auswahl.selection.rows
    if st.button(f"Ausgewählte löschen ({len(zeilen)})", icon=":material/delete:", disabled=not zeilen,
                 key=f"loeschen_{art}"):
        lernen.loeschen(art, [int(df.iloc[i]["id"]) for i in zeilen])
        st.toast(f"{len(zeilen)} Eintrag/Einträge gelöscht", icon=":material/delete:")
        st.rerun()


reiter = st.tabs([":material/request_quote: Lieferanten-Profile", ":material/mail: Mail-Einordnung",
                  ":material/edit_note: Antwort-Stil", ":material/settings: Einstellungen"])

with reiter[0]:
    st.caption("Wird beim nächsten PDF desselben Lieferanten automatisch angewendet (gleiche Spalten "
               "oder Lieferantenname im PDF).")
    liste("profile", pd.DataFrame(lernen.profile()),
          {"Zuordnung": st.column_config.TextColumn(width="large")},
          leer="Noch keine Profile. Korrigiere eine Spaltenzuordnung und lade die Excel herunter "
               "(oder klicke «Zuordnung merken»).")

with reiter[1]:
    st.caption("Wird dem Mail-Assistenten als Beispiel mitgegeben. Es wird kein Mailtext gespeichert.")
    eintraege = pd.DataFrame(lernen.eintraege("mail"))
    if not eintraege.empty:
        eintraege["Art"] = eintraege["art"].map({"einordnung": "Einordnung geändert",
                                                 "aufgabe_geloescht": "Keine Aufgabe"})
        eintraege["Änderung"] = eintraege.apply(
            lambda z: f"{z['kategorie_alt']}/{z['prio_alt']} → {z['kategorie_neu']}/{z['prio_neu']}"
            if z["art"] == "einordnung" else z["aufgabe"], axis=1)
        eintraege = eintraege[["id", "Art", "betreff", "absender", "Änderung", "zeit"]].rename(
            columns={"betreff": "Betreff", "absender": "Absender", "zeit": "Zeit"})
    liste("mail", eintraege, leer="Noch keine Mail-Korrekturen (kommt mit dem Mail-Assistenten).")

with reiter[2]:
    st.caption("Deine bearbeiteten Antwortentwürfe (gekürzt). Die neuesten dienen als Stilvorlage für neue Entwürfe.")
    eintraege = pd.DataFrame(lernen.eintraege("antwort"))
    if not eintraege.empty:
        eintraege = eintraege[["id", "betreff", "kategorie", "entwurf", "zeit"]].rename(
            columns={"betreff": "Betreff", "kategorie": "Kategorie", "entwurf": "Deine Fassung", "zeit": "Zeit"})
    liste("antwort", eintraege, {"Deine Fassung": st.column_config.TextColumn(width="large")},
          leer="Noch keine Antwort-Beispiele (kommt mit dem Mail-Assistenten).")

with reiter[3]:
    firma = st.text_input("Eigene Firma", value=lernen.wert("eigene_firma"),
                          help="Wird nie als Lieferant vorgeschlagen (z.B. wenn sie als Empfänger im Angebot steht).")
    if firma != lernen.wert("eigene_firma"):
        lernen.wert_setzen("eigene_firma", firma.strip())
        st.toast("Gespeichert", icon=":material/save:")
    name = st.text_input("Dein Name (für die Begrüssung auf der Übersicht)", value=lernen.wert("name"))
    if name != lernen.wert("name"):
        lernen.wert_setzen("name", name.strip())
        st.toast("Gespeichert", icon=":material/save:")

st.divider()
with st.expander("Alles zurücksetzen", icon=":material/restart_alt:"):
    st.caption("Löscht alle Profile, Mail- und Antwort-Beispiele. Das kann nicht rückgängig gemacht werden.")
    sicher = st.checkbox("Ja, alles Gelernte löschen")
    if st.button("Alles zurücksetzen", type="primary", disabled=not sicher, icon=":material/delete_forever:"):
        lernen.alles_zuruecksetzen()
        st.toast("Alles Gelernte wurde gelöscht", icon=":material/restart_alt:")
        st.rerun()
