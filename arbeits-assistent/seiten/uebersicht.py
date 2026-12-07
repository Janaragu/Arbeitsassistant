"""
Seite «Übersicht» – Startseite mit Status und Kacheln für alle Werkzeuge
"""

import datetime as dt
from pathlib import Path

import streamlit as st

import jahresgespraech_generator as jg
import ki
import lernen
import pendenzen
from seiten import stil

ORDNER = Path(__file__).resolve().parent.parent
MUSTER = ORDNER / "vorlagen" / jg.MUSTER_STANDARD
MODELLE = tuple(ki.MODELLE.values())

WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember")


@st.cache_data(ttl=30, show_spinner=False)
def ollama_lage():
    """(läuft, {modell: vorhanden}) – kurz zwischengespeichert, damit die Seite schnell bleibt."""
    s = ki.status()
    return s["laeuft"], {m: m in s["installiert"] for m in MODELLE}


heute = dt.date.today()
stil.kopf("Übersicht", "uebersicht",
          f"{WOCHENTAGE[heute.weekday()]}, {heute.day}. {MONATE[heute.month - 1]} {heute.year} · "
          "alles läuft lokal auf diesem Laptop")

# -----------------------------------------------------------------------------
#  Status
# -----------------------------------------------------------------------------
laeuft, modelle = ollama_lage()
with st.container(border=True):
    st.markdown("**Status**")
    eintraege = [("Lokale KI läuft", "ok", "check_circle") if laeuft
                 else ("Lokale KI aus – Regeln statt KI", "warnung", "warning")]
    if laeuft:
        for m, da in modelle.items():
            eintraege.append((m, "ok", "check") if da else (f"{m} fehlt", "warnung", "download"))
    eintraege.append(("Muster-Präsentation vorhanden", "ok", "check") if MUSTER.exists()
                     else ("Muster-Präsentation fehlt", "neutral", "upload_file"))
    stil.badges(eintraege)
    fehlend = [m for m, da in modelle.items() if laeuft and not da]
    if fehlend:
        st.caption("Fehlendes Modell im Terminal laden: " + " · ".join(f"`ollama pull {m}`" for m in fehlend))

st.space("small")

# -----------------------------------------------------------------------------
#  Werkzeuge
# -----------------------------------------------------------------------------
st.subheader("Werkzeuge", anchor=False)
reihe1 = st.columns(3)
with reihe1[0]:
    stil.kachel("Preislisten → Excel", "preislisten",
                "Preislisten und Angebote (PDF) in eine saubere Excel umwandeln.",
                seite="seiten/preislisten.py",
                status=[("PDF", "neutral", None), ("Angebote mehrzeilig", "neutral", None)])
with reihe1[1]:
    stil.kachel("Jahresgespräch", "jahresgespraech",
                "Ausgefüllte Eingabe-Excel hochladen, fertige PowerPoint herunterladen.",
                seite="seiten/jahresgespraech.py",
                status=[("Muster bereit", "ok", "check")] if MUSTER.exists()
                else [("Muster beim ersten Mal hochladen", "neutral", "upload_file")])
with reihe1[2]:
    stil.kachel("Preislisten-Vergleich", "vergleich",
                "Alte und neue Preisliste abgleichen: Preisänderungen, neue und weggefallene Artikel.",
                seite="seiten/vergleich.py", status=[("PDF", "neutral", None), ("Excel", "neutral", None)])

reihe2 = st.columns(3)
with reihe2[0]:
    stil.kachel("Mail-Assistent", "mail",
                "Outlook-Mails einordnen, Aufgaben mit Fristen erkennen, Antwortentwürfe anlegen.",
                seite="seiten/mail.py", status=[("Nur Entwürfe, nie senden", "neutral", "drafts")])
with reihe2[1]:
    stil.kachel("Artikeleröffnung", "artikel",
                "Technische Daten aus Datenblättern lesen, Titel und Kurzbeschreibung vorschlagen.",
                seite="seiten/artikel.py", status=[("Unsichere Werte markiert", "neutral", "warning")])
with reihe2[2]:
    n = lernen.anzahl()
    stil.kachel("Gelerntes", "gelerntes",
                "Was das Tool aus deinen Korrekturen gelernt hat, ansehen und löschen.",
                seite="seiten/gelerntes.py",
                status=[(f"{n['profile']} Lieferanten-Profile", "neutral", "school"),
                        (f"{n['mail'] + n['antwort']} Mail-Beispiele", "neutral", "mail")])

st.space("small")

# -----------------------------------------------------------------------------
#  Was steht an / Benachrichtigungen (folgen mit Mail-Assistent und Benachrichtigungs-Center)
# -----------------------------------------------------------------------------
links, rechts = st.columns(2)
with links:
    st.subheader(":material/checklist: Was steht an", anchor=False)
    offen = pendenzen.offene_aufgaben()
    if not offen:
        stil.hinweis_leer("Keine offenen Aufgaben. Im Mail-Assistenten Mails einordnen, dann erscheinen sie hier.")
    else:
        with st.container(border=True):
            for a in offen[:5]:
                art = "fehler" if a["gruppe"] in ("Überfällig", "Heute") else \
                    "warnung" if a["gruppe"] in ("Morgen", "Diese Woche") else "neutral"
                st.markdown(f"{stil.badge_md(a['gruppe'], art)} {a['text']}  \n"
                            f":gray[{a['auftraggeber'] or '–'}]")
            st.page_link("seiten/aufgaben.py", label=f"Alle {len(offen)} offenen Aufgaben",
                         icon=":material/arrow_forward:")
with rechts:
    st.subheader(f"{stil.ICONS['benachrichtigung']} Benachrichtigungen", anchor=False)
    stil.hinweis_leer("Keine Benachrichtigungen.", icon="notifications_off")
