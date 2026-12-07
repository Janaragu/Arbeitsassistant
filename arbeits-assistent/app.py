"""
Arbeits-Assistent (lokal) – Einstieg mit Navigation
Start: Doppelklick auf start.bat  (oder: python -m streamlit run app.py)
Läuft nur auf diesem Laptop (localhost). Daten verlassen den Rechner nicht.
"""

import streamlit as st

from seiten import ki_leiste, stil

st.set_page_config(page_title="Arbeits-Assistent", page_icon=":material/handyman:", layout="wide")

I = stil.ICONS
navigation = st.navigation({
    "Start": [
        st.Page("seiten/uebersicht.py", title="Übersicht", icon=I["uebersicht"], default=True),
        st.Page("seiten/aufgaben.py", title="Was steht an", icon=I["aufgaben"]),
    ],
    "Mail": [
        st.Page("seiten/mail.py", title="Mail-Assistent", icon=I["mail"]),
    ],
    "Werkzeuge": [
        st.Page("seiten/preislisten.py", title="Preislisten → Excel", icon=I["preislisten"]),
        st.Page("seiten/vergleich.py", title="Preislisten-Vergleich", icon=I["vergleich"]),
        st.Page("seiten/artikel.py", title="Artikeleröffnung", icon=I["artikel"]),
        st.Page("seiten/jahresgespraech.py", title="Jahresgespräch", icon=I["jahresgespraech"]),
    ],
    "System": [
        st.Page("seiten/gelerntes.py", title="Gelerntes", icon=I["gelerntes"]),
    ],
})
ki_leiste.seitenleiste()      # Lokale KI: Zustand, zuletzt verwendetes Modell, Einstellungen
navigation.run()
