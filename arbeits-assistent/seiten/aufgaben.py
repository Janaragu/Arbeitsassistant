"""
Seite «Was steht an» – alle offenen Aufgaben (Mails, MPT, eigene) übersichtlich pro PM oder nach Frist

Ansicht «Nach PM»: eine Spalte pro PM, darin die Aufgaben nach Dringlichkeit.
Aufgaben ohne PM landen in «Ohne PM»; einmal zuordnen -> der Absender wird künftig automatisch zugeordnet.
"""

import datetime as dt

import streamlit as st

import mail_quelle
import pendenzen
from seiten import stil

GRUPPEN_ART = {"Überfällig": "fehler", "Heute": "fehler", "Morgen": "warnung", "Diese Woche": "warnung",
               "Später": "neutral", "Ohne Frist": "neutral"}
QUELLE_ICON = {"mail": "mail", "mpt": "campaign", "manuell": "edit_note"}
WOCHENTAG = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
OHNE_PM = "Ohne PM"

stil.kopf("Was steht an", "aufgaben", "Alle offenen Aufgaben aus Mails, MPT und eigenen Einträgen – pro PM oder nach Frist.")


# -----------------------------------------------------------------------------
#  PMs festlegen (einmalig)
# -----------------------------------------------------------------------------
def pm_formular(bisher):
    st.caption("Deine PMs, für die du arbeitest. Kurzformen/Mailnamen helfen bei der automatischen Zuordnung "
               "(z.B. «T. Muster, tmuster»).")
    eintraege = []
    for i in range(max(4, len(bisher) + 1)):
        alt = bisher[i] if i < len(bisher) else {"name": "", "kurz": []}
        c1, c2 = st.columns([2, 3])
        name = c1.text_input(f"PM {i + 1}", alt["name"], key=f"pm_name_{i}", placeholder="Vorname Nachname")
        kurz = c2.text_input(f"Kurzformen PM {i + 1}", ", ".join(alt.get("kurz", [])), key=f"pm_kurz_{i}",
                             placeholder="optional, mit Komma getrennt", label_visibility="visible")
        eintraege.append({"name": name, "kurz": kurz.split(",")})
    if st.button("PMs speichern", type="primary", icon=":material/save:"):
        pendenzen.pms_setzen(eintraege)
        st.toast("PMs gespeichert", icon=":material/group:")
        st.rerun()


pm_liste = pendenzen.pms()
if not pm_liste:
    with stil.karte("pm-einrichten"):
        st.subheader("Zuerst: deine PMs", anchor=False)
        pm_formular([])
    st.stop()
pm_namen = [p["name"] for p in pm_liste]

aufgaben = pendenzen.offene_aufgaben()
heute = dt.date.today()

# -----------------------------------------------------------------------------
#  Kopf: Kennzahlen, Ansicht, Filter, neue Aufgabe
# -----------------------------------------------------------------------------
zaehler = {g: sum(1 for a in aufgaben if a["gruppe"] == g) for g in pendenzen.GRUPPEN}
stil.kennzahlen([("Offen", len(aufgaben)), ("Überfällig", zaehler["Überfällig"]), ("Heute", zaehler["Heute"]),
                 ("Diese Woche", zaehler["Morgen"] + zaehler["Diese Woche"])])

c1, c2, c3 = st.columns([2, 3, 1], vertical_alignment="bottom")
ansicht = c1.segmented_control("Ansicht", ["Nach PM", "Nach Frist"], default="Nach PM") or "Nach PM"
quellen = c2.pills("Quelle", list(pendenzen.QUELLEN.values()), selection_mode="multi",
                   default=list(pendenzen.QUELLEN.values()))
with c3.popover("Neue Aufgabe", icon=":material/add:"):
    with st.form("neue_aufgabe", clear_on_submit=True, border=False):
        text = st.text_input("Aufgabe", placeholder="z.B. Muster an Kunde senden")
        pm = st.selectbox("PM", pm_namen + [OHNE_PM])
        frist = st.date_input("Frist", value=None, format="DD.MM.YYYY")
        if st.form_submit_button("Hinzufügen", type="primary") and text.strip():
            pendenzen.aufgabe_neu(text, frist.isoformat() if frist else None, None if pm == OHNE_PM else pm)
            st.rerun()

kuerzel = {v: k for k, v in pendenzen.QUELLEN.items()}
gewaehlt = {kuerzel[q] for q in (quellen or [])}
gefiltert = [a for a in aufgaben if a["quelle"] in gewaehlt]

if not aufgaben:
    stil.hinweis_leer("Keine offenen Aufgaben. Im Mail-Assistenten Mails einordnen oder MPT einlesen, "
                      "dann erscheinen sie hier.", icon="task_alt")


# -----------------------------------------------------------------------------
#  Eine Aufgabe (kompakte Karte)
# -----------------------------------------------------------------------------
def frist_text(a):
    if not a["frist"]:
        return "ohne Frist"
    tag = dt.date.fromisoformat(a["frist"][:10])
    if a["gruppe"] in ("Heute", "Morgen"):
        return a["gruppe"]
    text = f"{WOCHENTAG[tag.weekday()]} {tag:%d.%m.}"
    if a["gruppe"] == "Überfällig":
        return f"Überfällig · {tag:%d.%m.}"
    return text


def karte(a, mit_pm=False):
    with stil.karte(f"aufgabe-{a['id']}"):
        st.markdown(f"**{a['text']}**")
        eintraege = [(frist_text(a), GRUPPEN_ART[a["gruppe"]], "event"),
                     (pendenzen.QUELLEN.get(a["quelle"], "Mail"), "neutral", QUELLE_ICON.get(a["quelle"], "mail"))]
        if a.get("prio") == "hoch":
            eintraege.append(("hoch", "fehler", "flag"))
        if mit_pm:
            eintraege.append((a["pm"] or OHNE_PM, "akzent" if a["pm"] else "warnung", "person"))
        stil.badges(eintraege)
        herkunft = a.get("betreff") or ""
        wer = a.get("auftraggeber") or a.get("absender") or ""
        if herkunft or wer:
            st.caption(" · ".join(x for x in (wer, herkunft) if x))

        optionen = pm_namen + [OHNE_PM]
        aktuell = a["pm"] if a["pm"] in pm_namen else OHNE_PM

        def pm_wahl(ort, schluessel):
            neu = ort.selectbox("PM zuordnen", optionen, index=optionen.index(aktuell), key=schluessel)
            if neu != aktuell:
                pendenzen.aufgabe_pm_setzen(a["id"], None if neu == OHNE_PM else neu,
                                            lernen_von=a.get("absender") if a["quelle"] == "mail" else None)
                if a["quelle"] == "mail" and a.get("absender") and neu != OHNE_PM:
                    st.toast(f"Gemerkt: Mails von {a['absender']} gehören zu {neu}", icon=":material/school:")
                st.rerun()

        if aktuell == OHNE_PM:                       # Zuordnung gut sichtbar anbieten
            pm_wahl(st, f"pm_{a['id']}")
        links, rechts, _ = st.columns([1, 1, 2], vertical_alignment="center")
        if links.button(":material/check:", key=f"erledigt_{a['id']}", help="Erledigt"):
            pendenzen.aufgabe_erledigt(a["id"])
            st.toast("Erledigt", icon=":material/task_alt:")
            st.rerun()
        with rechts.popover(":material/more_horiz:", help="Mail zeigen, PM ändern, löschen"):
            ist_mail = a["quelle"] == "mail" and a.get("mail_id") and not str(a["mail_id"]).startswith("datei:")
            if ist_mail and st.button("Mail in Outlook zeigen", key=f"mail_{a['id']}", icon=":material/open_in_new:"):
                try:
                    datum = dt.datetime.fromisoformat(a["datum"]) if a.get("datum") else None
                    mail_quelle.outlook().oeffnen(a["mail_id"], a.get("store_id") or "", a.get("betreff"), datum)
                except Exception as fehler:  # noqa: BLE001
                    st.error(f"Mail nicht gefunden: {fehler}", icon=":material/error:")
            if aktuell != OHNE_PM:
                pm_wahl(st, f"pm_mehr_{a['id']}")
            if st.button("Löschen", key=f"loeschen_{a['id']}", icon=":material/delete:"):
                pendenzen.aufgabe_loeschen(a["id"])
                st.rerun()


def sortiert(liste):
    return sorted(liste, key=lambda a: (pendenzen.GRUPPEN.index(a["gruppe"]), a["frist"] or "9999",
                                        pendenzen.PRIO_RANG.get(a["prio"], 1)))


# -----------------------------------------------------------------------------
#  Ansichten
# -----------------------------------------------------------------------------
if ansicht == "Nach PM":
    spalten = pm_namen + ([OHNE_PM] if any(not a["pm"] for a in gefiltert) else [])
    for spalte, name in zip(st.columns(len(spalten)), spalten):
        liste = sortiert([a for a in gefiltert if (a["pm"] or OHNE_PM) == name])
        with spalte:
            dringend = sum(1 for a in liste if a["gruppe"] in ("Überfällig", "Heute"))
            st.markdown(f"#### {name}")
            stil.badges([(f"{len(liste)} offen", "neutral", "checklist")]
                        + ([(f"{dringend} dringend", "fehler", "priority_high")] if dringend else []))
            if not liste:
                st.caption("Nichts offen.")
            for a in liste:
                karte(a)
else:
    for g in pendenzen.GRUPPEN:
        liste = sortiert([a for a in gefiltert if a["gruppe"] == g])
        if not liste:
            continue
        st.subheader(f"{g} · {len(liste)}", anchor=False)
        for spalte, a in zip(st.columns(3) * ((len(liste) + 2) // 3), liste):
            with spalte:
                karte(a, mit_pm=True)

# -----------------------------------------------------------------------------
#  Unten: PMs verwalten, Export
# -----------------------------------------------------------------------------
st.divider()
u1, u2 = st.columns(2)
with u1.expander("PMs verwalten", icon=":material/group:"):
    pm_formular(pm_liste)
with u2.expander("Export für die Pendenzen-App", icon=":material/download:"):
    e1, e2 = st.columns(2)
    e1.download_button("JSON", pendenzen.export_json(gefiltert), file_name="aufgaben.json",
                       mime="application/json", icon=":material/data_object:")
    e2.download_button("CSV", pendenzen.export_csv(gefiltert), file_name="aufgaben.csv",
                       mime="text/csv", icon=":material/table:")
