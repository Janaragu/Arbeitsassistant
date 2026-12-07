"""
Arbeits-Assistent (lokal) – Startseite mit Navigation
Start: Doppelklick auf start.bat  (oder: python -m streamlit run app.py)
Läuft nur auf diesem Laptop (localhost). Daten verlassen den Rechner nicht.
"""

import streamlit as st

st.set_page_config(page_title="Arbeits-Assistent", page_icon="🧰", layout="wide")

navigation = st.navigation([
    st.Page("seiten/preislisten.py", title="Preislisten → Excel", icon="📄", default=True),
    st.Page("seiten/jahresgespraech.py", title="Jahresgespräch-Präsentation", icon="📊"),
])
navigation.run()
