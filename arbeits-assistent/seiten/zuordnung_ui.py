"""
zuordnung_ui.py – Spaltenzuordnung prüfen/korrigieren, mit Lieferanten-Profilen

Wird von «Preislisten → Excel» und «Preislisten-Vergleich» verwendet.
Reihenfolge für den Vorschlag: gespeichertes Lieferanten-Profil → Regeln/Inhalt → KI (nur unklare Spalten).
"""

import streamlit as st

import kern
import lernen
from seiten import ki_leiste, stil

KEINE = "— keine —"


def _vorschlag(roh, info, textmodus):
    spalten = list(roh.columns)
    if textmodus:
        return ({z: z for z in kern.ZIELSPALTEN}, kern.waehrung_erkennen(info["text"]),
                "KI (Textmodus) · " + ki_leiste.info_text(info.get("ki")), None)
    profil = lernen.profil_finden(spalten, info["text"])
    if profil:
        lernen.profil_genutzt(profil["id"])
        vorschlag = {z: (s if s in spalten else None) for z, s in profil["zuordnung"].items()}
        return (vorschlag, profil["waehrung"] or kern.waehrung_erkennen(info["text"]),
                f"Lieferanten-Profil «{profil['name']}» (von dir gelernt)", profil)
    with st.spinner("Spalten werden zugeordnet (Regeln, bei Bedarf lokale KI) …"):
        vorschlag, waehrung, ki_info = kern.zuordnung_ki(roh, info["text"])
    if ki_info is None:
        quelle = "Stichwort-Regeln und Inhalt (KI nicht nötig)"
    elif "fehler" in ki_info:
        quelle = f"Stichwort-Regeln (KI nicht genutzt: {ki_info['fehler']})"
    else:
        quelle = f"Regeln + KI für unklare Spalten · {ki_leiste.info_text(ki_info)}"
    return vorschlag, waehrung, quelle, None


def zuordnung_pruefen(roh, info, schluessel, textmodus=False, titel="Spaltenzuordnung prüfen"):
    """Zeigt die Zuordnung zum Korrigieren. Rückgabe: dict mit zuordnung, waehrung, lieferant,
    spalten, geaendert (True, wenn von Hand korrigiert)."""
    k = f"zuo_{schluessel}"
    if k not in st.session_state:
        vorschlag, waehrung, quelle, profil = _vorschlag(roh, info, textmodus)
        st.session_state[k] = {
            "vorschlag": {z: vorschlag.get(z) for z in kern.ZIELSPALTEN}, "waehrung": waehrung,
            "quelle": quelle, "profil": profil["name"] if profil else None,
            "lieferant": profil["name"] if profil else lernen.lieferant_raten(info["text"]),
        }
    zustand = st.session_state[k]
    vorschlag = zustand["vorschlag"]
    spalten = list(roh.columns)
    optionen = [KEINE] + spalten
    zuordnung = {}

    def auswahl(ziel):
        standard = vorschlag.get(ziel)
        wahl = st.selectbox(ziel, optionen, index=optionen.index(standard) if standard in spalten else 0,
                            help=kern.ZIELSPALTEN[ziel], key=f"{k}_{ziel}")
        zuordnung[ziel] = None if wahl == KEINE else wahl

    sichtbar = [z for z in kern.ZIELSPALTEN if vorschlag.get(z) or z in kern.GRUNDSPALTEN]
    weitere = [z for z in kern.ZIELSPALTEN if z not in sichtbar]

    with st.container(border=True):
        kopf_links, kopf_rechts = st.columns([3, 2])
        kopf_links.markdown(f"**{titel}**")
        if zustand["profil"]:
            with kopf_rechts:
                stil.badges([(f"Profil «{zustand['profil']}» angewendet", "ok", "school")])
        st.caption(f"Vorschlag von: {zustand['quelle']}. Falls etwas falsch ist, hier korrigieren. "
                   "Einkaufspreis auf «— keine —» lassen, wenn es nur Bruttopreis + Rabatt oder einen "
                   "Nettobetrag gibt: Er wird dann pro Stück berechnet.")
        cols = st.columns(4)
        for i, ziel in enumerate(sichtbar):
            with cols[i % 4]:
                auswahl(ziel)
        with cols[len(sichtbar) % 4]:
            w = zustand["waehrung"]
            waehrung = st.selectbox("Währung", kern.WAEHRUNGEN,
                                    index=kern.WAEHRUNGEN.index(w) if w in kern.WAEHRUNGEN else 0,
                                    key=f"{k}_waehrung")
        if weitere:
            with st.expander(f"Weitere Zielspalten ({len(weitere)}, zurzeit nicht zugeordnet)"):
                cols = st.columns(4)
                for i, ziel in enumerate(weitere):
                    with cols[i % 4]:
                        auswahl(ziel)

        geaendert = (any(zuordnung[z] != vorschlag.get(z) for z in kern.ZIELSPALTEN)
                     or waehrung != zustand["waehrung"])
        lieferant = ""
        if not textmodus:
            links, rechts = st.columns([3, 2], vertical_alignment="bottom")
            lieferant = links.text_input(
                "Lieferant (für das Profil)", value=zustand["lieferant"], key=f"{k}_lieferant",
                help="Unter diesem Namen merkt sich das Tool deine Zuordnung. Beim nächsten PDF dieses "
                     "Lieferanten (gleiche Spalten oder Name im PDF) wird sie automatisch angewendet.")
            if rechts.button("Zuordnung merken", icon=":material/school:", key=f"{k}_merken",
                             disabled=not lieferant.strip()):
                lernen.profil_speichern(lieferant, spalten, zuordnung, waehrung)
                zustand.update(profil=lieferant.strip(), vorschlag=dict(zuordnung), waehrung=waehrung)
                st.toast(f"Zuordnung für «{lieferant.strip()}» gemerkt", icon=":material/school:")
            if geaendert:
                st.caption(":material/school: Deine Korrektur wird beim Herunterladen für "
                           f"«{lieferant.strip() or '…'}» gemerkt." if lieferant.strip()
                           else ":material/info: Lieferant eintragen, damit die Korrektur gemerkt wird.")

    doppelt = [s for s in set(zuordnung.values()) if s and list(zuordnung.values()).count(s) > 1]
    if doppelt:
        st.warning("Diese Spalte ist mehrfach zugeordnet: " + ", ".join(doppelt), icon=":material/content_copy:")
    return {"zuordnung": zuordnung, "waehrung": waehrung, "lieferant": lieferant.strip(),
            "spalten": spalten, "geaendert": geaendert, "schluessel": k}


def merken_wenn_korrigiert(ergebnis):
    """Beim Herunterladen aufrufen: Korrektur als Lieferanten-Profil speichern."""
    if ergebnis["geaendert"] and ergebnis["lieferant"]:
        lernen.profil_speichern(ergebnis["lieferant"], ergebnis["spalten"], ergebnis["zuordnung"],
                                ergebnis["waehrung"])
        zustand = st.session_state.get(ergebnis["schluessel"])
        if zustand:
            zustand.update(profil=ergebnis["lieferant"], vorschlag=dict(ergebnis["zuordnung"]),
                           waehrung=ergebnis["waehrung"])
