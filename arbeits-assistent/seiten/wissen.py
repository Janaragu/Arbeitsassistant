"""
Seite «Wissen» – eigene Dokumente lokal fragen (RAG)

Oben: Frage stellen -> Antwort der lokalen KI mit Quellen (Datei, Seite, Ausschnitt).
«Nur suchen» zeigt sofort die passenden Stellen, ohne KI.
Unten: Dokumente hinzufügen (hochladen oder in den Wissens-Ordner kopieren), einlesen, verwalten.
"""

import html
import os
from pathlib import Path

import pandas as pd
import streamlit as st

import ki
import wissen
from seiten import stil

stil.kopf("Wissen", "wissen", "Frag deine eigenen Dokumente – Datenblätter, Preislisten, Konditionen, Prozesse. "
                              "Alles bleibt auf diesem Laptop.")


@st.cache_data(ttl=30, show_spinner=False)
def einbettung_da(modell):
    return ki.einbettung_verfuegbar(modell)


zahlen = wissen.kennzahlen()
modell = wissen.einbettungsmodell()
mit_bedeutung = einbettung_da(modell)
auftrag = st.session_state.get("wissen_auftrag")

stil.kennzahlen([("Dokumente", zahlen["dokumente"]), ("Abschnitte", zahlen["abschnitte"]),
                 ("Suche", "Wort + Sinn" if mit_bedeutung and zahlen["mit_vektor"] else "Wortsuche",
                  "Wort + Sinn: findet auch Stellen mit anderen Worten (Modell " + modell + "). Wortsuche: nur gleiche Wörter.")])

# -----------------------------------------------------------------------------
#  Fragen
# -----------------------------------------------------------------------------
BEISPIELE = ("Welche Zahlungsbedingungen hat Lumina?", "Was kostet PL-6060-40 netto?",
             "Wie läuft eine Artikeleröffnung ab?")


def quellen_zeigen(treffer, frage, titel="Quellen"):
    st.markdown(f"**{titel}**")
    for i, t in enumerate(treffer, 1):
        art = {"beide": "Wort + Bedeutung", "wort": "Wortsuche", "bedeutung": "Bedeutung"}.get(t.get("art"), "")
        with st.expander(f"[{i}] {wissen.quelle_text(t)}", icon=":material/description:", expanded=i == 1):
            st.markdown(wissen.ausschnitt(t["text"], frage, 600))
            links, rechts = st.columns([3, 1], vertical_alignment="center")
            links.caption(f"Gefunden über: {art}")
            if rechts.button("Datei öffnen", key=f"oeffnen_{titel}_{i}_{t['id']}", icon=":material/open_in_new:"):
                try:
                    os.startfile(t["pfad"])  # noqa: S606 – lokale Datei im Wissens-Ordner
                except (AttributeError, OSError) as fehler:
                    st.error(f"Datei nicht zu öffnen: {fehler}", icon=":material/error:")


with stil.karte("wissen-frage"):
    with st.form("wissen_form", border=False):
        frage = st.text_input("Deine Frage", placeholder="z.B. " + BEISPIELE[0], label_visibility="collapsed")
        f1, f2, _ = st.columns([1, 1, 3])
        fragen = f1.form_submit_button("Fragen", type="primary", icon=":material/auto_awesome:",
                                       width="stretch")
        nur_suchen = f2.form_submit_button("Nur suchen", icon=":material/search:", width="stretch",
                                           help="Sofort die passenden Stellen zeigen, ohne KI")
    if not zahlen["dokumente"]:
        st.caption("Noch keine Dokumente – unten unter «Dokumente» hinzufügen.")
    else:
        st.caption("Beispiele: " + " · ".join(f"«{b}»" for b in BEISPIELE))

    if (fragen or nur_suchen) and frage.strip():
        if nur_suchen:
            st.session_state["wissen_ergebnis"] = {"frage": frage, "nur_suchen": True,
                                                   "treffer": wissen.suchen(frage, 8)}
        else:
            with st.spinner("Suche in deinen Dokumenten und frage die lokale KI … (ohne Grafikkarte 10–40 s)"):
                st.session_state["wissen_ergebnis"] = {"frage": frage, "nur_suchen": False,
                                                       **wissen.antworten(frage)}

    erg = st.session_state.get("wissen_ergebnis")
    if erg:
        st.divider()
        if erg["nur_suchen"]:
            if erg["treffer"]:
                quellen_zeigen(erg["treffer"], erg["frage"], f"{len(erg['treffer'])} passende Stellen")
            else:
                st.caption("Nichts gefunden. Andere Wörter versuchen (z.B. Lieferantenname, Artikelnummer).")
        else:
            if erg.get("ki"):
                stil.badges([("in deinen Dokumenten gefunden", "ok", "check_circle") if erg["gefunden"] else
                              ("nicht in deinen Dokumenten", "warnung", "help"),
                              (f"{erg['ki']['modell']} · {erg['ki']['sekunden']} s", "neutral", "memory")])
            elif erg.get("hinweis"):
                stil.badges([("KI nicht verfügbar", "warnung", "cloud_off")])
            st.markdown(erg["antwort"].replace("$", "\\$"))
            if erg["quellen"]:
                quellen_zeigen(erg["quellen"], erg["frage"])
            andere = [t for t in erg["treffer"] if t not in erg["quellen"]]
            if andere and erg.get("ki"):
                with st.popover(f"Weitere {len(andere)} gefundene Stellen", icon=":material/manage_search:"):
                    for t in andere:
                        st.markdown(f"**{html.escape(wissen.quelle_text(t))}**  \n{wissen.ausschnitt(t['text'], erg['frage'])}")
            st.caption("Die Antwort stammt nur aus deinen Dokumenten. Bei Wichtigem kurz an der Quelle prüfen.")

# -----------------------------------------------------------------------------
#  Dokumente hinzufügen und einlesen
# -----------------------------------------------------------------------------
st.space("small")
st.subheader("Dokumente", anchor=False)


def einlesen_starten():
    st.session_state["wissen_auftrag"] = wissen.EinleseAuftrag().starten()


def fortschritt():
    a = st.session_state.get("wissen_auftrag")
    if not a:
        return
    if a.laeuft:
        s = a.stand
        anteil = (s["nr"] - 1) / s["von"] if s["von"] else 0
        st.progress(max(0.0, min(anteil, 1.0)), text=f"Lese ein: {s['datei']} ({s['nr']}/{s['von']}) {s['teil']}")
        if st.button("Abbrechen", icon=":material/stop:"):
            a.abbrechen()
        return
    e = a.ergebnis
    if a.fehler:
        st.error(f"Einlesen abgebrochen: {a.fehler}", icon=":material/error:")
    else:
        teile = [f"{e['neu']} Datei(en) neu/aktualisiert ({e['abschnitte']} Abschnitte)"]
        if e["entfernt"]:
            teile.append(f"{e['entfernt']} entfernt (nicht mehr im Ordner)")
        st.success(" · ".join(teile) if e["neu"] or e["entfernt"] else "Alles aktuell – nichts Neues im Ordner.",
                   icon=":material/check_circle:")
    for f in e["fehler"]:
        st.warning(f, icon=":material/warning:")
    if e["ohne_vektor"]:
        st.info(f"Ohne Bedeutungssuche eingelesen (Modell {modell} fehlt). Die Wortsuche funktioniert. "
                f"Für bessere Treffer im Terminal: `ollama pull {modell}`, dann nochmals «Einlesen».",
                icon=":material/info:")
    if st.session_state.get("wissen_auftrag_gemeldet") is not a:   # Zahlen oben einmal auffrischen
        st.session_state["wissen_auftrag_gemeldet"] = a
        st.rerun(scope="app")


links, rechts = st.columns([3, 2])
with links:
    with stil.karte("wissen-hinzufuegen"):
        st.markdown("**Hinzufügen**")
        dateien = st.file_uploader("Dateien", type=sorted(e.lstrip(".") for e in wissen.ENDUNGEN),
                                   accept_multiple_files=True, label_visibility="collapsed",
                                   key=f"wissen_upload_{st.session_state.get('wissen_upload_nr', 0)}")
        st.caption("PDF, Word, Excel/CSV, PowerPoint, Text und HTML (z.B. Seiten-Export aus Confluence). "
                   "Gescannte PDFs ohne Text kann das Tool nicht lesen.")
        laeuft = bool(auftrag and auftrag.laeuft)
        if dateien and st.button(f"{len(dateien)} Datei(en) übernehmen und einlesen", type="primary",
                                 icon=":material/upload:", disabled=laeuft):
            for d in dateien:
                wissen.datei_speichern(d.name, d.getvalue())
            st.session_state["wissen_upload_nr"] = st.session_state.get("wissen_upload_nr", 0) + 1
            einlesen_starten()
            st.rerun()
        st.fragment(run_every=1 if laeuft else None)(fortschritt)()

with rechts:
    with stil.karte("wissen-ordner"):
        st.markdown("**Wissens-Ordner**")
        try:
            pfad = wissen.ordner()
            st.code(str(pfad), language=None)
        except OSError as fehler:
            st.error(f"Ordner nicht verfügbar: {fehler}", icon=":material/error:")
        st.caption("Dateien einfach hier hineinkopieren (auch Unterordner) und «Einlesen» drücken. "
                   "Geänderte Dateien werden neu gelesen, gelöschte entfernt.")
        o1, o2 = st.columns(2)
        if o1.button("Einlesen", icon=":material/sync:", type="primary", disabled=bool(auftrag and auftrag.laeuft),
                     width="stretch"):
            einlesen_starten()
            st.rerun()
        if o2.button("Ordner öffnen", icon=":material/folder_open:", width="stretch"):
            if not wissen.ordner_oeffnen():
                st.toast("Ordner öffnen geht nur unter Windows", icon=":material/info:")
        with st.popover("Anderen Ordner wählen", icon=":material/drive_folder_upload:", width="stretch"):
            neu = st.text_input("Ordnerpfad", value=wissen.lernen.wert("wissen_ordner"),
                                placeholder=str(wissen.STANDARD_ORDNER),
                                help="z.B. ein Ordner auf OneDrive mit euren Datenblättern. Leer = Standardordner.")
            if st.button("Speichern", key="ordner_speichern"):
                if neu.strip() and not Path(neu.strip()).is_dir():
                    st.error("Diesen Ordner gibt es nicht.", icon=":material/error:")
                else:
                    wissen.ordner_setzen(neu)
                    st.rerun()

if not mit_bedeutung:
    st.info(f"Tipp: Mit dem Modell **{modell}** (ca. 1.2 GB) findet die Suche auch Stellen mit anderen Worten "
            f"(z.B. «Zahlungsziel» ↔ «30 Tage netto»). Im Terminal: `ollama pull {modell}`, dann «Einlesen». "
            "Ohne funktioniert die Wortsuche.", icon=":material/lightbulb:")

liste = wissen.dokumente()
if liste:
    with st.expander(f"Eingelesene Dokumente ({len(liste)})", icon=":material/folder:"):
        df = pd.DataFrame([{"Datei": d["name"], "Seiten": d["seiten"], "Abschnitte": d["abschnitte"],
                            "Eingelesen": (d["eingelesen"] or "")[:16].replace("T", " "),
                            "Status": "Fehler: " + d["fehler"] if d["fehler"] else "OK"} for d in liste])
        st.dataframe(df, hide_index=True, width="stretch")
        namen = {f"{d['name']}  ({d['pfad']})": d["id"] for d in liste}
        w1, w2 = st.columns([3, 1], vertical_alignment="bottom")
        weg = w1.selectbox("Dokument entfernen", list(namen), index=None, placeholder="Dokument wählen …")
        if w2.button("Entfernen", icon=":material/delete:", disabled=not weg, width="stretch"):
            if wissen.dokument_entfernen(namen[weg]):
                st.toast("Entfernt (Datei aus dem Wissens-Ordner gelöscht)", icon=":material/delete:")
                st.rerun()
            else:
                st.warning("Aus der Suche entfernt. Die Datei liegt in deinem eigenen Ordner und wurde nicht "
                           "gelöscht – nimm sie dort heraus, sonst kommt sie beim nächsten «Einlesen» zurück.",
                           icon=":material/info:")
