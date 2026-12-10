"""
Seite «Übersicht» – Startseite im Design «Glas dunkel»: Begrüssung, Werkzeuge, Was steht an, Benachrichtigungen
"""

import datetime as dt
from pathlib import Path

import streamlit as st

import jahresgespraech_generator as jg
import ki
import lernen
import pendenzen
import wissen
from seiten import stil

ORDNER = Path(__file__).resolve().parent.parent
MUSTER = ORDNER / "vorlagen" / jg.MUSTER_STANDARD
MODELLE = tuple(ki.MODELLE.values())
WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


@st.cache_data(ttl=30, show_spinner=False)
def ollama_lage():
    """(läuft, {modell: vorhanden}) – kurz zwischengespeichert, damit die Seite schnell bleibt."""
    s = ki.status()
    return s["laeuft"], {m: m in s["installiert"] for m in MODELLE}


laeuft, modelle = ollama_lage()
offen = pendenzen.offene_aufgaben()
heute_faellig = [a for a in offen if a["gruppe"] in ("Überfällig", "Heute")]

# -----------------------------------------------------------------------------
#  Begrüssung und KI-Status
# -----------------------------------------------------------------------------
name = lernen.wert("name").strip()
links, rechts = st.columns([4, 1], vertical_alignment="center")
with links:
    if heute_faellig:
        unter = f"Heute {'steht' if len(heute_faellig) == 1 else 'stehen'} {len(heute_faellig)} " \
                f"Aufgabe{'' if len(heute_faellig) == 1 else 'n'} an. Womit möchtest du starten?"
    else:
        unter = "Heute steht nichts Dringendes an. Womit möchtest du starten?"
    st.html(f'<h1 class="aa-gruss">Hallo{" " + name if name else ""}</h1>'
            f'<p class="aa-gruss-sub">{unter}</p>')
with rechts:
    if not laeuft:
        pille = stil.pill("KI aus – Regeln aktiv", "warnung")
    elif not all(modelle.values()):
        pille = stil.pill(f"KI bereit · {', '.join(m for m, da in modelle.items() if not da)} fehlt", "warnung")
    else:
        pille = stil.pill("KI bereit", "ok")
    st.html(f'<div class="aa-rechts">{pille}</div>')

st.space("small")

# -----------------------------------------------------------------------------
#  Werkzeuge
# -----------------------------------------------------------------------------
n_mails = len({a["mail_id"] for a in offen})
reihe1 = st.columns(4)
with reihe1[0]:
    stil.kachel("Preisliste → Excel", "preislisten", "PDF hochladen, Spalten prüfen, saubere Excel erhalten.",
                seite="seiten/preislisten.py", farbe="rot")
with reihe1[1]:
    stil.kachel("Preise vergleichen", "vergleich",
                "Alte und neue Liste: Änderungen, neue und weggefallene Artikel.",
                seite="seiten/vergleich.py", farbe="blau")
with reihe1[2]:
    stil.kachel("Jahresgespräch", "jahresgespraech", "Eingabe-Excel hochladen, Präsentation herunterladen.",
                seite="seiten/jahresgespraech.py", farbe="orange")
with reihe1[3]:
    stil.kachel("Mail-Assistent", "mail",
                f"{len(offen)} offene Aufgabe{'' if len(offen) == 1 else 'n'} aus {n_mails} Mail"
                f"{'' if n_mails == 1 else 's'}." if offen else "Mails einordnen, Aufgaben erkennen, Entwürfe anlegen.",
                seite="seiten/mail.py", farbe="gruen")

reihe2 = st.columns(4)
with reihe2[0]:
    stil.kachel("Artikeleröffnung", "artikel", "Datenblätter lesen, Titel und Kurzbeschreibung vorschlagen.",
                seite="seiten/artikel.py", farbe="violett")
with reihe2[1]:
    stil.kachel("Was steht an", "aufgaben", "Offene Aufgaben pro PM, als Kacheln je Kategorie.",
                seite="seiten/aufgaben.py", farbe="rot")
with reihe2[2]:
    w = wissen.kennzahlen()
    stil.kachel("Wissen", "wissen", f"{w['dokumente']} Dokumente – frag nach Konditionen oder Abläufen."
                if w["dokumente"] else "Eigene Dokumente lokal fragen: Datenblätter, Konditionen.",
                seite="seiten/wissen.py", farbe="orange")
with reihe2[3]:
    n = lernen.anzahl()
    stil.kachel("Gelerntes", "gelerntes",
                f"{n['profile']} Lieferanten-Profile, {n['mail'] + n['antwort']} Mail-Beispiele.",
                seite="seiten/gelerntes.py", farbe="blau")

st.space("small")

# -----------------------------------------------------------------------------
#  Was steht an / Benachrichtigungen
# -----------------------------------------------------------------------------
PUNKT = {"Überfällig": "rot", "Heute": "rot", "Morgen": "orange", "Diese Woche": "orange", "Später": "grau",
         "Ohne Frist": "grau"}


def wann(a):
    if not a["frist"]:
        return "ohne Frist"
    tag = dt.date.fromisoformat(a["frist"][:10])
    if a["gruppe"] in ("Heute", "Morgen", "Überfällig"):
        return a["gruppe"].lower() if a["gruppe"] != "Überfällig" else f"überfällig seit {tag:%d.%m.}"
    return WOCHENTAGE[tag.weekday()] if a["gruppe"] == "Diese Woche" else f"{tag:%d.%m.%Y}"


links, rechts = st.columns([3, 2])
with links:
    with stil.karte("was-steht-an"):
        st.subheader("Was steht an", anchor=False)
        if not offen:
            st.caption("Keine offenen Aufgaben. Im Mail-Assistenten Mails einordnen, dann erscheinen sie hier.")
        else:
            st.html(stil.zeilen_html([(a["text"], f"{a['auftraggeber'] or a.get('absender') or '–'} · {wann(a)}",
                                       PUNKT[a["gruppe"]]) for a in offen[:5]]))
            st.page_link("seiten/aufgaben.py", label=f"Alle {len(offen)} offenen Aufgaben öffnen",
                         icon=":material/arrow_forward:")

with rechts:
    with stil.karte("benachrichtigungen"):
        st.subheader("Benachrichtigungen", anchor=False)
        meldungen = []
        ueberfaellig = [a for a in offen if a["gruppe"] == "Überfällig"]
        if ueberfaellig:
            meldungen.append((f"{len(ueberfaellig)} Aufgabe(n) überfällig", ueberfaellig[0]["text"], "warnung"))
        morgen = [a for a in offen if a["gruppe"] == "Morgen"]
        if morgen:
            meldungen.append((f"{len(morgen)} Aufgabe(n) morgen fällig", morgen[0]["text"], "neutral"))
        if laeuft and not all(modelle.values()):
            meldungen.append(("KI-Modell fehlt", "Im Terminal: " + " · ".join(
                f"ollama pull {m}" for m, da in modelle.items() if not da), "warnung"))
        if not laeuft:
            meldungen.append(("Lokale KI aus", "Ollama-App starten, bis dahin gelten Regeln.", "warnung"))
        if not MUSTER.exists():
            meldungen.append(("Muster-Präsentation fehlt", "Beim ersten Jahresgespräch einmal hochladen.", "neutral"))
        if meldungen:
            st.html(stil.meldungen_html(meldungen))
        else:
            st.caption(":material/notifications_off: Keine Benachrichtigungen.")
