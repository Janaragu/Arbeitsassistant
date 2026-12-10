"""
chat_fenster.py – schwebendes Chatfenster mit Chatbot-Knopf unten rechts (auf allen Seiten)

Klick auf den Knopf öffnet/schliesst das Fenster; im Fenster vergrössern/verkleinern und leeren.
Der Verlauf bleibt nur im Arbeitsspeicher dieser Sitzung (nichts wird gespeichert).
Mails werden live aus Outlook gelesen (alle eingebundenen Postfächer, wählbar, schnell über Outlook-Tabellen,
Text erst bei Bedarf) und 2 Minuten zwischengespeichert.
"""

import json
import time

import streamlit as st

import chat
import ki
import lernen
import mail_quelle
from seiten import ki_leiste

AVATAR = {"user": ":material/person:", "assistant": ":material/smart_toy:"}
VORSCHLAEGE = ("Welche Aufgaben habe ich heute?", "Bei welchen Mails wird eine Antwort erwartet?",
               "Welche Mails habe ich übersehen?", "Hilfe")

CSS = """
.st-key-chat-knopf { position: fixed !important; bottom: 24px; right: 24px; z-index: 1001; width: auto !important; }
.st-key-chat-knopf button { width: 60px; height: 60px; border-radius: 50% !important; border: none !important;
  background: linear-gradient(135deg, #C8102E, #7C3AED) !important; box-shadow: 0 8px 28px rgba(200,16,46,0.55); }
.st-key-chat-knopf button:hover { transform: scale(1.06); }
.st-key-chat-knopf [data-testid="stIconMaterial"] { font-size: 28px !important; color: #FFFFFF; }
.st-key-glas-chat, .st-key-glas-chat-gross { position: fixed !important; z-index: 1000; right: 24px; bottom: 96px;
  width: 430px; max-height: calc(100vh - 130px); overflow-y: auto;
  background: rgba(16,18,26,0.88) !important; }
.st-key-glas-chat-gross { width: min(980px, calc(100vw - 48px)); top: 88px; }
.st-key-glas-chat [data-testid="stChatMessage"], .st-key-glas-chat-gross [data-testid="stChatMessage"] {
  background: rgba(255,255,255,0.04); border-radius: 14px; padding: 10px 12px; }
.st-key-chat-kopf button { padding: 2px 8px !important; min-height: 32px; }
/* Die schwebenden Elemente sollen keinen Platz in der Seite belegen */
[data-testid="stLayoutWrapper"]:has(> .st-key-chat-knopf),
[data-testid="stLayoutWrapper"]:has(> .st-key-glas-chat),
[data-testid="stLayoutWrapper"]:has(> .st-key-glas-chat-gross) { position: absolute !important; }
"""


class OutlookAnbieter:
    """Mail-Quelle für den Chat: Outlook, alle gewählten Postfächer, kurz zwischengespeichert."""

    def __init__(self, postfaecher):
        self.postfaecher = postfaecher or None

    def mails(self, tage, stichwort=None):
        speicher = st.session_state.setdefault("chat_mailspeicher", {})
        schluessel = (tage, stichwort, tuple(self.postfaecher or ()))
        if schluessel in speicher and time.time() - speicher[schluessel][0] < 120:
            return speicher[schluessel][1]
        mails = mail_quelle.outlook().mails_ueberall(tage, self.postfaecher, stichwort)
        speicher[schluessel] = (time.time(), mails)
        return mails


def _postfaecher():
    return json.loads(lernen.wert("chat_postfaecher") or "[]")


def _fragen(frage, zustand):
    zustand["verlauf"].append({"rolle": "user", "text": frage})
    anbieter = OutlookAnbieter(_postfaecher()) if mail_quelle.outlook_vorhanden() else None
    try:
        with st.spinner("Assistent sucht …"):
            antwort = chat.beantworten(frage, anbieter, zustand["letzte"])
    except mail_quelle.OutlookNichtVerfuegbar as fehler:
        antwort = {"text": f"Outlook ist nicht erreichbar: {fehler}", "treffer": None, "entwurf": None, "ki": None}
    except Exception as fehler:  # noqa: BLE001 – COM-Fehler sauber melden statt abstürzen
        antwort = {"text": f"Das hat nicht geklappt: {fehler}", "treffer": None, "entwurf": None, "ki": None}
    if antwort.get("treffer"):
        zustand["letzte"] = antwort["treffer"]
    eintrag = {"rolle": "assistant", "text": antwort["text"],
               "info": ki_leiste.info_text(antwort["ki"]) if antwort.get("ki") else ""}
    if antwort.get("entwurf"):
        mail, text = antwort["entwurf"]
        eintrag["entwurf"] = {"mail_id": mail.id, "store_id": getattr(mail, "store_id", ""),
                              "quelle": mail.quelle, "text": text}
    zustand["verlauf"].append(eintrag)


def anzeigen():
    st.html(f"<style>{CSS}</style>")
    z = st.session_state.setdefault("chat", {"offen": False, "gross": False, "verlauf": [], "letzte": []})

    with st.container(key="chat-knopf"):
        if st.button(":material/close:" if z["offen"] else ":material/smart_toy:", key="chat_umschalten",
                     help="Assistent schliessen" if z["offen"] else "Assistent öffnen (Fragen zu Mails und Aufgaben)"):
            z["offen"] = not z["offen"]
            st.rerun()
    if not z["offen"]:
        return

    with st.container(key="glas-chat-gross" if z["gross"] else "glas-chat"):
        with st.container(key="chat-kopf", horizontal=True, vertical_alignment="center"):
            st.markdown("**:material/smart_toy: Assistent**")
            st.space("stretch")
            with st.popover(":material/tune:", help="Postfächer wählen"):
                if mail_quelle.outlook_vorhanden():
                    if st.button("Postfächer aus Outlook laden", icon=":material/refresh:"):
                        try:
                            st.session_state["chat_alle_postfaecher"] = mail_quelle.OutlookQuelle().postfaecher()
                        except Exception as fehler:  # noqa: BLE001
                            st.error(f"Outlook nicht erreichbar: {fehler}")
                    alle = st.session_state.get("chat_alle_postfaecher", [])
                    gewaehlt = [p for p in _postfaecher() if p in alle] if alle else _postfaecher()
                    if alle:
                        neu = st.multiselect("Durchsuchte Postfächer (leer = alle)", alle, default=gewaehlt)
                        if neu != gewaehlt:
                            lernen.wert_setzen("chat_postfaecher", json.dumps(neu, ensure_ascii=False))
                            st.session_state.pop("chat_mailspeicher", None)
                    st.caption("Durchsucht alle Ordner ausser Gelöschte, Junk, Entwürfe, Gesendete, Postausgang. "
                               "Mailtexte werden nicht gespeichert.")
                else:
                    st.caption("Outlook ist auf diesem Rechner nicht verfügbar. Fragen zu Aufgaben gehen trotzdem.")
            if st.button(":material/close_fullscreen:" if z["gross"] else ":material/open_in_full:",
                         key="chat_groesse", help="Verkleinern" if z["gross"] else "Vergrössern"):
                z["gross"] = not z["gross"]
                st.rerun()
            if st.button(":material/delete_sweep:", key="chat_leeren", help="Verlauf leeren"):
                z.update(verlauf=[], letzte=[])
                st.rerun()
            if st.button(":material/remove:", key="chat_minimieren", help="Minimieren"):
                z["offen"] = False
                st.rerun()

        verlauf = st.container(height=560 if z["gross"] else 380, border=False)
        with verlauf:
            if not z["verlauf"]:
                st.caption("Frag mich zu deinen Mails und Aufgaben, z.B.:")
                for i, v in enumerate(VORSCHLAEGE):
                    if st.button(v, key=f"chat_vorschlag_{i}", width="stretch"):
                        _fragen(v, z)
                        st.rerun()
            for nr, e in enumerate(z["verlauf"]):
                with st.chat_message(e["rolle"], avatar=AVATAR[e["rolle"]]):
                    st.markdown(e["text"])
                    if e.get("info"):
                        st.caption(f":material/smart_toy: {e['info']}")
                    entwurf = e.get("entwurf")
                    if entwurf and entwurf["quelle"] == "outlook" and not entwurf.get("gespeichert"):
                        if st.button("Als Entwurf in Outlook speichern", key=f"chat_entwurf_{nr}",
                                     icon=":material/drafts:", help="Wird nur gespeichert, nie gesendet."):
                            try:
                                mail_quelle.outlook().entwurf_anlegen(entwurf["mail_id"], entwurf["text"],
                                                                      entwurf.get("store_id", ""))
                                entwurf["gespeichert"] = True
                                st.toast("Entwurf in Outlook gespeichert (nicht gesendet)", icon=":material/drafts:")
                            except Exception as fehler:  # noqa: BLE001
                                st.error(f"Nicht gespeichert: {fehler}")
                    elif entwurf and entwurf.get("gespeichert"):
                        st.caption(":material/check: Als Entwurf in Outlook gespeichert")

        frage = st.chat_input("Frage zu Mails, Aufgaben oder Dokumenten …", key="chat_eingabe")
        if frage:
            _fragen(frage, z)
            st.rerun()
