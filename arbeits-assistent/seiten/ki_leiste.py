"""
ki_leiste.py – Seitenleiste «Lokale KI» (auf allen Seiten, aus app.py aufgerufen)

Zeigt Zustand und zuletzt verwendetes Modell, Einstellungen werden in daten/einstellungen.json gespeichert.
"""

import os

import streamlit as st

import ki
from seiten import stil


@st.cache_data(ttl=10, show_spinner=False)
def zustand():
    return ki.status(), ki.freier_ram_gb()


def info_text(info):
    """Kurztext zu einem KI-Aufruf, z.B. «qwen2.5:3b · 12 s · Spalten zuordnen → kleines Modell»."""
    if not info:
        return ""
    if "fehler" in info:
        return f"Regeln statt KI: {info['fehler']}"
    return f"{info['modell']} · {info['sekunden']:.0f} s · {info['hinweis']}"


def seitenleiste():
    einst = ki.einstellungen()
    status, frei = zustand()
    with st.sidebar:
        st.markdown("**Lokale KI**")
        if not status["laeuft"]:
            stil.badges([("Ollama aus – Regeln statt KI", "warnung", "warning")])
        else:
            eintraege = []
            for m in ki.MODELLE.values():
                if m in status["geladen"]:
                    eintraege.append((f"{m} geladen", "ok", "memory"))
                elif m in status["installiert"]:
                    eintraege.append((m, "neutral", "check"))
                else:
                    eintraege.append((f"{m} fehlt", "warnung", "download"))
            stil.badges(eintraege)
        if frei is not None:
            st.caption(f":material/memory_alt: {frei:.1f} GB Arbeitsspeicher frei")

        letzter = ki.letzter_aufruf()
        if letzter:
            st.caption(f":material/history: Zuletzt ({letzter['zeit']}): {info_text(letzter)}")

        with st.expander("KI-Einstellungen", icon=":material/tune:"):
            wahl_optionen = ["auto"] + list(ki.MODELLE.values())
            neu = dict(einst, aufgaben=dict(einst["aufgaben"]))
            neu["modellwahl"] = st.selectbox(
                "Modell", wahl_optionen, index=wahl_optionen.index(einst["modellwahl"])
                if einst["modellwahl"] in wahl_optionen else 0,
                format_func=lambda m: "Automatisch (je nach Aufgabe)" if m == "auto" else m,
                help="Automatisch: einfache Aufgaben mit dem kleinen, anspruchsvolle mit dem grossen Modell. "
                     "Bei wenig freiem Arbeitsspeicher wird auf das kleine ausgewichen.")
            neu["entladen_minuten"] = st.number_input(
                "Modell entladen nach (Minuten)", 0, 60, int(einst["entladen_minuten"]),
                help="Danach gibt Ollama den Arbeitsspeicher wieder frei. 0 = sofort nach jeder Anfrage.")
            kerne = os.cpu_count() or 4
            neu["cpu_kerne"] = st.slider(
                "Maximale CPU-Kerne", 1, kerne, min(int(einst["cpu_kerne"]), kerne),
                help="Weniger Kerne = Teams/Outlook/Excel bleiben flüssiger, die KI braucht länger.")
            st.caption("Aufgabe → Modell (bei «Automatisch»)")
            for aufgabe, (name, _) in ki.AUFGABEN.items():
                neu["aufgaben"][aufgabe] = st.segmented_control(
                    name, list(ki.MODELLE), default=einst["aufgaben"][aufgabe],
                    format_func=lambda g: ki.MODELLE[g], key=f"ki_aufgabe_{aufgabe}"
                ) or einst["aufgaben"][aufgabe]
            if neu != einst:
                ki.einstellungen_speichern(neu)
                st.toast("KI-Einstellungen gespeichert", icon=":material/save:")
            if st.button("Modelle jetzt entladen", icon=":material/eject:",
                         disabled=not status["geladen"], help="Gibt den Arbeitsspeicher sofort frei."):
                entladen = ki.alle_entladen()
                zustand.clear()
                st.toast("Entladen: " + (", ".join(entladen) or "nichts"), icon=":material/eject:")
        st.caption(":material/lock: Alles läuft lokal. Es werden keine Daten ins Internet gesendet.")
