"""
Arbeits-Assistent (lokal) – Einstieg mit Navigation
Start: Doppelklick auf start.bat  (oder: python -m streamlit run app.py)
Läuft nur auf diesem Laptop (localhost). Daten verlassen den Rechner nicht.
"""

from pathlib import Path

import streamlit as st

from seiten import chat_fenster, ki_leiste, stil

ORDNER = Path(__file__).resolve().parent
st.set_page_config(page_title="Arbeits-Assistent", page_icon=str(ORDNER / "assets" / "logo_icon.svg"),
                   layout="wide", initial_sidebar_state="collapsed")
stil.einrichten()          # Design «Glas dunkel» (CSS lokal) laden
st.logo(str(ORDNER / "assets" / "logo.svg"), size="large", icon_image=str(ORDNER / "assets" / "logo_icon.svg"))

# Pillen-Navigation oben (wie in der Design-Vorlage); kurze Namen, damit alles in eine Zeile passt
I = stil.ICONS
navigation = st.navigation([
    st.Page("seiten/uebersicht.py", title="Übersicht", icon=I["uebersicht"], default=True),
    st.Page("seiten/aufgaben.py", title="Aufgaben", icon=I["aufgaben"]),
    st.Page("seiten/mail.py", title="Mails", icon=I["mail"]),
    st.Page("seiten/preislisten.py", title="Preislisten", icon=I["preislisten"]),
    st.Page("seiten/vergleich.py", title="Vergleich", icon=I["vergleich"]),
    st.Page("seiten/artikel.py", title="Artikel", icon=I["artikel"]),
    st.Page("seiten/wissen.py", title="Wissen", icon=I["wissen"]),
    st.Page("seiten/jahresgespraech.py", title="Jahresgespräch", icon=I["jahresgespraech"]),
    st.Page("seiten/gelerntes.py", title="Gelerntes", icon=I["gelerntes"]),
], position="top")
ki_leiste.seitenleiste()      # Lokale KI: Zustand, zuletzt verwendetes Modell, Einstellungen
chat_fenster.anzeigen()       # Chatbot-Knopf unten rechts + schwebendes Chatfenster (vor der Seite, wegen st.stop)
navigation.run()
