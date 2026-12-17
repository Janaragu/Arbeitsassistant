"""
Arbeits-Assistent (lokal) – Einstieg mit Navigation
Start: Doppelklick auf start.bat  (oder: python -m streamlit run app.py)
Läuft nur auf diesem Laptop (localhost). Daten verlassen den Rechner nicht.
"""

from pathlib import Path

import streamlit as st

import hintergrund
from seiten import chat_fenster, ki_leiste, stil

ORDNER = Path(__file__).resolve().parent
st.set_page_config(page_title="Arbeits-Assistent", page_icon=str(ORDNER / "assets" / "logo_icon.svg"),
                   layout="wide", initial_sidebar_state="expanded")
stil.einrichten()          # Design «Glas dunkel» (CSS lokal) laden
st.logo(str(ORDNER / "assets" / "logo.svg"), size="large", icon_image=str(ORDNER / "assets" / "logo_icon.svg"))

# Mails im Hintergrund prüfen (falls eingeschaltet) – läuft einmal pro Prozess, auch ohne offene Mail-Seite
if hintergrund.einstellungen()["an"]:
    hintergrund.starten()

# Menü links, in Gruppen. Neue Werkzeuge kommen einfach in «Werkzeuge» dazu.
I = stil.ICONS
navigation = st.navigation({
    "": [st.Page("seiten/uebersicht.py", title="Start", icon=I["uebersicht"], default=True)],
    "Tagesgeschäft": [
        st.Page("seiten/mail.py", title="Mails", icon=I["mail"]),
        st.Page("seiten/aufgaben.py", title="Was steht an", icon=I["aufgaben"]),
    ],
    "Werkzeuge": [
        st.Page("seiten/preislisten.py", title="Preisliste umwandeln", icon=I["preislisten"]),
        st.Page("seiten/vergleich.py", title="Preislisten vergleichen", icon=I["vergleich"]),
        st.Page("seiten/artikel.py", title="Artikel eröffnen", icon=I["artikel"]),
        st.Page("seiten/jahresgespraech.py", title="Präsentation erstellen", icon=I["jahresgespraech"]),
        st.Page("seiten/wissen.py", title="Dokumente fragen", icon=I["wissen"]),
    ],
    "Einstellungen": [st.Page("seiten/gelerntes.py", title="Gelerntes", icon=I["gelerntes"])],
}, position="sidebar")
ki_leiste.seitenleiste()      # Lokale KI: Zustand, zuletzt verwendetes Modell, Einstellungen
if navigation.title != "Start":   # auf der Startseite ist der Assistent schon in der Mitte
    chat_fenster.anzeigen()       # Chatbot-Knopf unten rechts + schwebendes Chatfenster (vor der Seite, wegen st.stop)
navigation.run()
