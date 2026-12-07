"""
Seite «Was steht an» – offene Aufgaben aus den Mails, nach Dringlichkeit und Auftraggeber
"""

import datetime as dt

import streamlit as st

import pendenzen
from seiten import stil

GRUPPEN_ART = {"Überfällig": "fehler", "Heute": "fehler", "Morgen": "warnung", "Diese Woche": "warnung",
               "Später": "neutral", "Ohne Frist": "neutral"}
PRIO_ART = {"hoch": "fehler", "mittel": "warnung", "niedrig": "neutral"}

stil.kopf("Was steht an", "aufgaben", "Offene Aufgaben aus deinen Mails, nach Dringlichkeit und Auftraggeber.")

aufgaben = pendenzen.offene_aufgaben()
if not aufgaben:
    stil.hinweis_leer("Keine offenen Aufgaben. Im Mail-Assistenten Mails einordnen, dann erscheinen sie hier.",
                      icon="task_alt")
    st.stop()

zaehler = {g: sum(1 for a in aufgaben if a["gruppe"] == g) for g in pendenzen.GRUPPEN}
stil.kennzahlen([("Offen", len(aufgaben)), ("Überfällig", zaehler["Überfällig"]), ("Heute", zaehler["Heute"]),
                 ("Diese Woche", zaehler["Morgen"] + zaehler["Diese Woche"])])

c1, c2 = st.columns([3, 2])
auftraggeber = sorted({a["auftraggeber"] or "–" for a in aufgaben})
wahl = c1.multiselect("Auftraggeber", auftraggeber, placeholder="Alle")
ansicht = c2.segmented_control("Gruppieren nach", ["Dringlichkeit", "Auftraggeber"], default="Dringlichkeit") \
    or "Dringlichkeit"
gefiltert = [a for a in aufgaben if not wahl or (a["auftraggeber"] or "–") in wahl]


def zeile(a):
    links, rechts = st.columns([8, 1], vertical_alignment="center")
    with links:
        frist = dt.date.fromisoformat(a["frist"][:10]).strftime("%d.%m.%Y") if a["frist"] else "ohne Frist"
        st.markdown(f"**{a['text']}**")
        stil.badges([(a["gruppe"], GRUPPEN_ART[a["gruppe"]], "schedule"), (frist, "neutral", "event"),
                     (a["prio"] or "mittel", PRIO_ART.get(a["prio"], "neutral"), "flag"),
                     (a["auftraggeber"] or "–", "neutral", "person")])
        if a.get("betreff"):
            st.caption(f":material/mail: {a['betreff']}")
    if rechts.button(":material/check:", key=f"erledigt_{a['id']}", help="Erledigt"):
        pendenzen.aufgabe_erledigt(a["id"])
        st.toast("Erledigt", icon=":material/task_alt:")
        st.rerun()


if ansicht == "Dringlichkeit":
    gruppen = [(g, [a for a in gefiltert if a["gruppe"] == g]) for g in pendenzen.GRUPPEN]
else:
    gruppen = [(p, [a for a in gefiltert if (a["auftraggeber"] or "–") == p]) for p in auftraggeber]
for titel, liste in gruppen:
    if not liste:
        continue
    st.subheader(f"{titel} · {len(liste)}", anchor=False)
    for a in liste:
        with st.container(border=True):
            zeile(a)

st.divider()
st.markdown("**Export für die Pendenzen-App**")
e1, e2 = st.columns(2)
e1.download_button("JSON herunterladen", pendenzen.export_json(gefiltert), file_name="aufgaben.json",
                   mime="application/json", icon=":material/data_object:")
e2.download_button("CSV herunterladen", pendenzen.export_csv(gefiltert), file_name="aufgaben.csv",
                   mime="text/csv", icon=":material/table:")
