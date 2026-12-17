"""
seiten/details.py – gemeinsam für Startseite und «Was steht an»

Anklickbare Zeilen und Kärtchen (die ganze Fläche ist ein unsichtbarer Knopf) und das Detailfenster:
worum geht es, was ist zu tun (abhaken), «In Outlook öffnen», «Im Mail-Assistenten zeigen».
"""

import datetime as dt
import html

import streamlit as st

import pendenzen
from seiten import stil

ZEILEN_CSS = """<style>
/* anklickbare Zeilen und Kärtchen: ganze Fläche ist ein (unsichtbarer) Knopf */
[class*="st-key-zk-"], [class*="st-key-zc-"] { position: relative; gap: 0 !important; transition: background .15s ease; }
[class*="st-key-zk-"] { border-top: 1px solid rgba(255,255,255,0.09); border-radius: 12px; }
[class*="st-key-zk-"]:hover { background: rgba(255,255,255,0.07); border-top-color: transparent; }
[class*="st-key-zc-"] { margin-top: 8px; border-radius: 12px; background: rgba(255,255,255,0.06);
  border: 1px solid rgba(255,255,255,0.12); box-shadow: inset 0 1px 0 rgba(255,255,255,0.10); }
[class*="st-key-zc-"]:hover { background: rgba(255,255,255,0.11); border-color: rgba(103,232,249,0.45); }
[class*="st-key-zk-"] [data-testid="stElementContainer"], [class*="st-key-zk-"] [data-testid="stButton"],
[class*="st-key-zc-"] [data-testid="stElementContainer"], [class*="st-key-zc-"] [data-testid="stButton"],
[class*="st-key-zk-"] [data-testid="stHtml"], [class*="st-key-zc-"] [data-testid="stHtml"] { position: static !important; }
[class*="st-key-zk-"] button, [class*="st-key-zc-"] button { position: absolute !important; inset: 0; width: 100%;
  height: 100%; opacity: 0; z-index: 2; cursor: pointer; }
.aa-z { display: flex; gap: 12px; align-items: flex-start; padding: 11px 10px; }
.aa-z .aa-punkt { margin-top: 7px; }
.aa-z-text { flex: 1; min-width: 0; }
.aa-z-titel { font-size: 16px; line-height: 1.35; color: #F5F6F8; overflow-wrap: anywhere; display: -webkit-box;
  -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.aa-z-unter { font-size: 14px; color: #B4BAC4; margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.aa-z-unter b { color: #FF8A9A; font-weight: 600; }
.aa-z-pfeil { flex: none; align-self: center; color: #67E8F9; opacity: 0; transform: translateX(-4px);
  transition: opacity .15s ease, transform .15s ease; }
[class*="st-key-zk-"]:hover .aa-z-pfeil { opacity: 1; transform: none; }
.aa-c { padding: 9px 11px; font-size: 14px; line-height: 1.35; color: #F5F6F8; }
.aa-c-titel { overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.aa-c-unter { font-size: 12px; color: #B4BAC4; margin-top: 4px; }
.aa-c .aa-punkt { width: 8px; height: 8px; margin-right: 6px; vertical-align: 1px; }
/* drei Karten gleich hoch, Link immer unten */
[data-testid="stColumn"]:has([class*="st-key-glas-start-"]) > [data-testid="stVerticalBlock"],
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-glas-start-"]) { height: 100%; }
[class*="st-key-glas-start-"]:not(.st-key-glas-start-woche) { height: 100%; }
[class*="st-key-glas-start-"] > [data-testid="stElementContainer"]:last-child { margin-top: auto; }
[class*="st-key-glas-start-"] { gap: 0 !important; }
[class*="st-key-zk-"] > [data-testid="stElementContainer"]:has(button),
[class*="st-key-zc-"] > [data-testid="stElementContainer"]:has(button) { height: 0; margin: 0; overflow: visible; }
[class*="st-key-glas-start-"] [data-testid="stPageLink"] { margin-top: 10px; }
.aa-leer { padding: 14px 10px; color: #D3D7DE; font-size: 16px; border-top: 1px solid rgba(255,255,255,0.09); }
.aa-mehr { font-size: 14px; color: #B4BAC4; padding: 8px 10px 0; }
</style>"""


def css_laden():
    st.html(ZEILEN_CSS)


def _punkt(pm, farben):
    return f'<span class="aa-punkt" style="background:{farben.get(pm, "#4B5563")}"></span>'


def _datum_text(wert):
    try:
        d = dt.datetime.fromisoformat(wert)
        return f"{d:%d.%m. %H:%M}"
    except (TypeError, ValueError):
        return ""


def mail_in_outlook(daten):
    """Mail in Outlook öffnen; Fehler verständlich zeigen."""
    import mail_quelle
    try:
        mail_quelle.outlook().mail_oeffnen(daten["mail_id"], daten.get("store_id") or "",
                                           daten.get("betreff"), daten.get("datum"))
        st.toast("In Outlook geöffnet.", icon=":material/mail:")
    except Exception as fehler:  # noqa: BLE001
        st.error(f"Konnte die Mail nicht öffnen: {fehler}", icon=":material/error:")


def ist_outlook_mail(mail_id):
    return bool(mail_id) and not str(mail_id).startswith("datei:")


@st.dialog("Details", width="large")
def details(daten):
    """Klick auf eine Zeile: worum geht es, was ist zu tun, und direkt weiter zur Mail."""
    mail_id = daten.get("mail_id")
    betreff = daten.get("betreff") or daten.get("text") or "(ohne Betreff)"
    st.markdown(f"### {betreff}")
    meta = []
    if daten.get("absender"):
        meta.append(f":material/person: {daten['absender']}")
    if daten.get("datum"):
        meta.append(f":material/schedule: {_datum_text(daten['datum'])}")
    if daten.get("kategorie"):
        meta.append(stil.badge_md(daten["kategorie"], "neutral", "label"))
    if daten.get("pm"):
        meta.append(stil.badge_md(daten["pm"], "akzent", "person"))
    if meta:
        st.markdown(" · ".join(meta))

    aufgaben = pendenzen.aufgaben_der_mail(mail_id) if mail_id else [daten]
    aufgaben = [a for a in aufgaben if not a.get("erledigt")]
    st.caption("Haken setzen = erledigt")
    st.markdown("**Was ist zu tun?**" if aufgaben else "**Keine offenen Aufgaben mehr** :material/check_circle:")
    for a in aufgaben:
        frist = ""
        if a.get("frist"):
            f = dt.date.fromisoformat(a["frist"])
            frist = f" · :red[überfällig seit {f:%d.%m.}]" if f < dt.date.today() else f" · Frist {f:%d.%m.}"
        if st.checkbox(f"{a['text']}{frist}", key=f"det_erl_{a['id']}"):
            pendenzen.aufgabe_erledigt(a["id"])
            st.toast("Erledigt – gut gemacht!", icon=":material/check:")
            st.rerun()

    st.space("small")
    b1, b2 = st.columns(2)
    if mail_id:
        import mail_quelle
        if mail_quelle.outlook_vorhanden() and ist_outlook_mail(mail_id):
            if b1.button("In Outlook öffnen", icon=":material/open_in_new:", type="primary", width="stretch"):
                mail_in_outlook(daten)
        if b2.button("Im Mail-Assistenten zeigen", icon=":material/auto_awesome:", width="stretch",
                     help="Mit Verlauf, Anhängen und Antwort-Vorschlägen"):
            st.session_state["mail_fokus"] = mail_id
            st.session_state.pop("mail_fokus_geladen", None)
            st.switch_page("seiten/mail.py")
    else:
        if b1.button("Zu «Was steht an»", icon=":material/checklist:", width="stretch"):
            st.switch_page("seiten/aufgaben.py")


def klick_zeile(schluessel, titel, unter, pm, daten, farben=None):
    with st.container(key=f"zk-{schluessel}"):
        st.html(f'<div class="aa-z">{_punkt(pm, farben or {}) if pm else ""}<div class="aa-z-text"><div class="aa-z-titel">{html.escape(titel)}</div>'
                f'<div class="aa-z-unter">{unter}</div></div><span class="aa-z-pfeil">→</span></div>')
        if st.button("Öffnen", key=f"zkb-{schluessel}"):
            details(daten)


def klick_chip(schluessel, titel, unter, pm, daten, farben=None):
    with st.container(key=f"zc-{schluessel}"):
        st.html(f'<div class="aa-c"><div class="aa-c-titel">{_punkt(pm, farben or {}) if pm else ""}{html.escape(titel)}</div>'
                + (f'<div class="aa-c-unter">{html.escape(unter)}</div>' if unter else "") + '</div>')
        if st.button("Öffnen", key=f"zcb-{schluessel}"):
            details(daten)


