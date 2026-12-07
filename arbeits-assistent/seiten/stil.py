"""
stil.py – gemeinsames Aussehen aller Seiten

Nur Streamlit-Mittel: Farben kommen aus .streamlit/config.toml (Hell- und Dunkelmodus),
Icons sind die eingebauten Material-Icons (":material/name:"), Badges die farbigen
Markdown-Badges von Streamlit. Dadurch passt sich alles automatisch dem Modus an.
"""

import streamlit as st

# Icons an einem Ort, damit Navigation, Kacheln und Seitenköpfe gleich aussehen
ICONS = {
    "uebersicht": ":material/dashboard:",
    "preislisten": ":material/request_quote:",
    "jahresgespraech": ":material/co_present:",
    "vergleich": ":material/compare_arrows:",
    "mail": ":material/mail:",
    "aufgaben": ":material/checklist:",
    "artikel": ":material/inventory_2:",
    "gelerntes": ":material/school:",
    "benachrichtigung": ":material/notifications:",
}

SCHRITTE = ("Hochladen", "Prüfen", "Herunterladen")

# Badge-Farben: grau = neutral, grün = in Ordnung, orange = prüfen, rot = Fehler, primary = Akzent
_BADGE_ARTEN = {"neutral": "gray", "ok": "green", "warnung": "orange", "fehler": "red", "akzent": "primary"}


def kopf(titel, icon, untertitel=None):
    """Seitentitel mit Icon und einer Zeile Erklärung."""
    st.title(f"{ICONS.get(icon, icon)} {titel}", anchor=False)
    if untertitel:
        st.caption(untertitel)


def badge_md(text, art="neutral", icon=None):
    """Badge als Markdown-Text, z.B. zum Aneinanderreihen in einer Zeile."""
    farbe = _BADGE_ARTEN.get(art, art)
    symbol = f":material/{icon}: " if icon else ""
    return f":{farbe}-badge[{symbol}{text}]"


def badges(eintraege):
    """Mehrere Badges in einer Zeile: [(text, art, icon), …]"""
    teile = [badge_md(*e) if isinstance(e, tuple) else badge_md(e) for e in eintraege]
    if teile:
        st.markdown("&nbsp;".join(teile))


def schritte(aktiv, erledigt=None):
    """Schritt-Anzeige «Hochladen → Prüfen → Herunterladen».

    aktiv: Index des aktuellen Schritts (0–2). erledigt: Anzahl abgeschlossener Schritte
    (Standard: alle vor dem aktiven)."""
    erledigt = aktiv if erledigt is None else erledigt
    teile = []
    for i, name in enumerate(SCHRITTE):
        if i < erledigt:
            teile.append(badge_md(name, "ok", "check"))
        elif i == aktiv:
            teile.append(badge_md(f"{i + 1} · {name}", "akzent"))
        else:
            teile.append(badge_md(f"{i + 1} · {name}", "neutral"))
    st.markdown(" :gray[:material/chevron_right:] ".join(teile))
    st.space("small")


def kennzahlen(werte):
    """Kennzahlen als Karten in einer Reihe: [(titel, wert, hilfe), …]"""
    spalten = st.columns(len(werte))
    for spalte, (titel, wert, *rest) in zip(spalten, werte):
        spalte.metric(titel, wert, help=rest[0] if rest else None, border=True)


def kachel(titel, icon, text, seite=None, status=None, geplant=False):
    """Karte für ein Werkzeug auf der Übersicht. status: Liste von Badges (text, art, icon)."""
    with st.container(border=True):
        st.markdown(f"#### {ICONS.get(icon, icon)} {titel}")
        st.caption(text)
        if geplant:
            badges([("Geplant", "neutral", "schedule")])
        elif status:
            badges(status)
        if seite is not None and not geplant:
            st.page_link(seite, label="Öffnen", icon=":material/arrow_forward:")


def tabelle(df, wichtig, column_config=None, key=None, hoehe=420):
    """Breite Tabelle: wichtige Spalten zuerst, die übrigen per Schalter einblendbar."""
    vorne = [s for s in wichtig if s in df.columns]
    rest = [s for s in df.columns if s not in vorne]
    alle = False
    if rest:
        alle = st.toggle(f"Alle Spalten anzeigen ({len(rest)} weitere)", key=key)
    st.dataframe(df, column_order=vorne + rest if alle else vorne, column_config=column_config,
                 hide_index=True, width="stretch", height=hoehe)


def hinweis_leer(text, icon="info"):
    """Dezenter Platzhalter für Bereiche, die noch leer sind."""
    with st.container(border=True):
        st.caption(f":material/{icon}: {text}")
