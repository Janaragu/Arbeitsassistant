"""
Seite «Mail-Assistent» – Mails aus Outlook (oder Dateien) einordnen, Aufgaben erkennen, Antwortentwürfe

Antworten werden nur als ENTWURF in Outlook gespeichert, nie gesendet.
Gespeichert wird nur Mail-ID, Betreff, Absender, Datum, Einordnung und Aufgaben – kein Mailtext.
"""

import streamlit as st

import ki
import lernen
import mail_logik
import mail_quelle
import pendenzen
from seiten import ki_leiste, stil

PRIO_ART = {"hoch": "fehler", "mittel": "warnung", "niedrig": "neutral"}
PRIO_RANG = {"hoch": 0, "mittel": 1, "niedrig": 2}

stil.kopf("Mail-Assistent", "mail",
          "Mails einordnen, Aufgaben mit Fristen erkennen, Antwortentwürfe als Outlook-Entwurf anlegen "
          "(nie automatisch gesendet).")

zustand = st.session_state.setdefault("mail", {"mails": [], "einordnung": {}, "entwuerfe": {}})

# -----------------------------------------------------------------------------
#  Quelle wählen
# -----------------------------------------------------------------------------
outlook_da = mail_quelle.outlook_vorhanden()
with st.container(border=True):
    quelle = st.segmented_control("Quelle", ["Outlook", "Dateien"], default="Outlook" if outlook_da else "Dateien",
                                  disabled=not outlook_da,
                                  help=None if outlook_da else "Outlook ist auf diesem Rechner nicht installiert.") \
        or "Dateien"
    if quelle == "Outlook":
        if "mail_ordner" not in st.session_state:
            st.caption("Outlook wird erst beim Verbinden gestartet bzw. angesprochen.")
            if st.button("Mit Outlook verbinden", icon=":material/link:"):
                try:
                    st.session_state["mail_ordner"] = mail_quelle.OutlookQuelle().ordner_liste()
                    st.rerun()
                except Exception as fehler:  # noqa: BLE001 – COM-Fehler anzeigen statt abstürzen
                    st.error(f"Outlook nicht erreichbar: {fehler}", icon=":material/error:")
            st.stop()
        c1, c2, c3 = st.columns([3, 2, 2])
        ordner = c1.selectbox("Ordner", st.session_state["mail_ordner"])
        tage = c2.slider("Zeitraum (Tage)", 1, 30, 3)
        anzahl = c3.number_input("Höchstens Mails", 1, 100, 10,
                                 help="Ohne Grafikkarte braucht die KI ca. 20–60 s pro Mail.")
    else:
        dateien = st.file_uploader("Mails als Dateien (.eml, .msg, .txt)", type=["eml", "msg", "txt"],
                                   accept_multiple_files=True)
    neu_einordnen = st.toggle("Bereits eingeordnete Mails neu einordnen", value=False,
                              help="Sonst werden bekannte Mails nicht nochmals an die KI geschickt.")
    laden = st.button("Mails laden und einordnen", type="primary", icon=":material/smart_toy:",
                      disabled=quelle == "Dateien" and not dateien)

if laden:
    try:
        if quelle == "Outlook":
            mails = mail_quelle.OutlookQuelle().mails(ordner, tage, anzahl)
        else:
            mails = [mail_quelle.datei_lesen(d.name, d.getvalue()) for d in dateien]
    except Exception as fehler:  # noqa: BLE001
        st.error(f"Mails konnten nicht gelesen werden: {fehler}", icon=":material/error:")
        st.stop()
    zustand.update(mails=mails, einordnung={}, entwuerfe={}, quelle=quelle)
    balken = st.progress(0.0, "Mails werden eingeordnet …")
    for i, m in enumerate(mails):
        balken.progress(i / max(1, len(mails)), f"Mail {i + 1} von {len(mails)}: {m.betreff[:60]}")
        bekannt = pendenzen.mail_bekannt(m.id)
        if bekannt and not neu_einordnen:
            zustand["einordnung"][m.id] = {"kategorie": bekannt["kategorie"], "prio": bekannt["prio"],
                                           "zusammenfassung": "", "quelle": "bereits eingeordnet", "ki": None,
                                           "aufgaben": pendenzen.aufgaben_der_mail(m.id)}
            continue
        e = mail_logik.einordnen(m)
        pendenzen.mail_speichern(m, e["kategorie"], e["prio"], e["aufgaben"])
        e["aufgaben"] = pendenzen.aufgaben_der_mail(m.id)
        zustand["einordnung"][m.id] = e
    balken.empty()

mails = zustand["mails"]
if not mails:
    stil.hinweis_leer("Noch keine Mails geladen.", icon="mail")
    st.stop()

# -----------------------------------------------------------------------------
#  Ergebnis
# -----------------------------------------------------------------------------
einordnung = zustand["einordnung"]
alle_aufgaben = sum(len(e["aufgaben"]) for e in einordnung.values())
stil.kennzahlen([("Mails", len(mails)),
                 ("Priorität hoch", sum(1 for e in einordnung.values() if e["prio"] == "hoch")),
                 ("Erkannte Aufgaben", alle_aufgaben, "Alle offenen Aufgaben: Seite «Was steht an»")])
ki_infos = [e["ki"] for e in einordnung.values() if e.get("ki") and "modell" in e["ki"]]
if ki_infos:
    st.caption(f":material/smart_toy: {ki_leiste.info_text(ki_infos[-1])}")
fehler = next((e["ki"]["fehler"] for e in einordnung.values() if e.get("ki") and "fehler" in e["ki"]), None)
if fehler:
    st.info(f"Teilweise mit Regeln statt KI eingeordnet: {fehler}", icon=":material/rule:")

for m in sorted(mails, key=lambda m: (PRIO_RANG.get(einordnung[m.id]["prio"], 1), -m.datum.timestamp())):
    e = einordnung[m.id]
    with st.container(border=True):
        stil.badges([(e["prio"], PRIO_ART.get(e["prio"], "neutral"), "flag"), (e["kategorie"], "neutral", "label")]
                    + ([(f"{len(e['aufgaben'])} Aufgabe(n)", "akzent", "task_alt")] if e["aufgaben"] else []))
        st.markdown(f"**{m.betreff or '(ohne Betreff)'}**")
        st.caption(f"{m.absender} · {m.datum:%d.%m.%Y %H:%M}" + (f" · {e['zusammenfassung']}" if e["zusammenfassung"] else ""))
        with st.expander("Details, Korrektur und Antwort", icon=":material/edit:"):
            # Korrektur der Einordnung (wird gelernt)
            c1, c2 = st.columns(2)
            kat = c1.selectbox("Kategorie", mail_logik.KATEGORIEN, index=mail_logik.KATEGORIEN.index(e["kategorie"]),
                               key=f"kat_{m.id}")
            prio = c2.selectbox("Priorität", mail_logik.PRIOS, index=mail_logik.PRIOS.index(e["prio"]),
                                key=f"prio_{m.id}")
            if (kat, prio) != (e["kategorie"], e["prio"]):
                lernen.mail_korrektur(m.betreff, m.absender, e["kategorie"], kat, e["prio"], prio)
                pendenzen.einordnung_aendern(m.id, kat, prio)
                e.update(kategorie=kat, prio=prio)
                st.toast("Korrektur gemerkt", icon=":material/school:")
                st.rerun()

            # Aufgaben (löschen = «war keine Aufgabe», wird gelernt)
            st.markdown("**Aufgaben**")
            if not e["aufgaben"]:
                st.caption("Keine Aufgabe erkannt.")
            for a in e["aufgaben"]:
                links, rechts = st.columns([6, 1], vertical_alignment="center")
                frist = f" · bis {a['frist'][8:10]}.{a['frist'][5:7]}." if a.get("frist") else ""
                links.markdown(f"{a['text']}  \n:gray[{a.get('auftraggeber') or m.absender}{frist}]")
                if rechts.button(":material/delete:", key=f"weg_{a['id']}", help="Keine Aufgabe – löschen"):
                    lernen.aufgabe_geloescht(m.betreff, m.absender, a["text"])
                    pendenzen.aufgabe_loeschen(a["id"])
                    e["aufgaben"] = pendenzen.aufgaben_der_mail(m.id)
                    st.rerun()

            # Antwortentwurf
            st.markdown("**Antwortentwurf**")
            hinweis = st.text_input("Hinweis für den Entwurf (optional)", key=f"hinweis_{m.id}",
                                    placeholder="z.B. Teillieferung ja, Rest im Januar")
            if st.button("Entwurf erstellen", icon=":material/edit_note:", key=f"entwurf_{m.id}"):
                with st.spinner("Lokale KI schreibt den Entwurf (grosses Modell, kann dauern) …"):
                    try:
                        text, info = mail_logik.antwort_entwurf(m, kat, hinweis)
                        zustand["entwuerfe"][m.id] = {"ki": text, "info": info}
                        st.session_state[f"text_{m.id}"] = text
                    except ki.KiNichtVerfuegbar as f:
                        st.error(f"Kein Entwurf möglich: {f}", icon=":material/error:")
            entwurf = zustand["entwuerfe"].get(m.id)
            if entwurf:
                st.caption(f":material/smart_toy: {ki_leiste.info_text(entwurf['info'])}")
                endfassung = st.text_area("Entwurf bearbeiten", key=f"text_{m.id}", height=220)
                if m.quelle == "outlook":
                    if st.button("Als Entwurf in Outlook speichern", type="primary", icon=":material/drafts:",
                                 key=f"speichern_{m.id}", help="Wird im Ordner «Entwürfe» abgelegt, nicht gesendet."):
                        try:
                            mail_quelle.OutlookQuelle().entwurf_anlegen(m.id, endfassung)
                            gelernt = lernen.antwort_merken(m.betreff, kat, entwurf["ki"], endfassung)
                            st.success("Entwurf in Outlook gespeichert (nicht gesendet)."
                                       + (" Deine Änderungen werden als Stil gemerkt." if gelernt else ""),
                                       icon=":material/drafts:")
                        except Exception as f:  # noqa: BLE001
                            st.error(f"Entwurf konnte nicht gespeichert werden: {f}", icon=":material/error:")
                else:
                    st.caption("Diese Mail stammt aus einer Datei: Entwurf hier kopieren.")
                    if st.button("Fassung als Stil merken", icon=":material/school:", key=f"stil_{m.id}"):
                        gemerkt = lernen.antwort_merken(m.betreff, kat, entwurf["ki"], endfassung)
                        st.toast("Gemerkt" if gemerkt else "Unverändert – nichts zu lernen", icon=":material/school:")
