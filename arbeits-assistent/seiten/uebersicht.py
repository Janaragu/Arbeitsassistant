"""
Seite «Start» – der Assistent im Mittelpunkt

Oben die leuchtende KI-Kugel (dreht sich, reine CSS-Animation), darunter die Leiste «Frag mich etwas».
Über die Leiste laufen alle Werkzeuge: «Erstelle eine PowerPoint» fragt nach der Excel und der Vorlage,
«Preisliste umwandeln» nach dem PDF usw. (Logik in assistent.py). Fragen zu Mails, Aufgaben und
Dokumenten beantwortet der Chat (chat.py).
Darunter: heute fällig, Mails bei denen du dran bist, wartet auf Antwort, Fristen der Woche.
"""

import datetime as dt
import html
import math
from pathlib import Path

import streamlit as st

import assistent
import chat
import ki
import lernen
import pendenzen
from seiten import stil

ORDNER = Path(__file__).resolve().parent.parent
VORLAGEN = ORDNER / "vorlagen"
WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
PM_FARBEN = ("#FF8AB0", "#7FA8FF", "#F5B56B", "#4ADE80", "#C4B5FD", "#7DD3FC")
CHIPS = ("Was ist heute dringend?", "Was habe ich heute im Kalender?", "Erstelle eine PowerPoint",
         "Preisliste umwandeln", "Artikel eröffnen", "Preislisten vergleichen")


# -----------------------------------------------------------------------------
#  Kugel (CSS, 3D-Punkte) und Seitenstil
# -----------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def kugel_html(g=210, n=300):
    r = g * 0.40
    punkte = []
    for i in range(n):                                   # gleichmässig verteilte Punkte (Fibonacci-Kugel)
        y = 1 - 2 * (i + 0.5) / n
        rad = math.sqrt(1 - y * y)
        phi = i * math.pi * (3 - math.sqrt(5))
        x, z = math.cos(phi) * rad, math.sin(phi) * rad
        t = (y + 1) / 2
        farbe = f"rgb({round(120 - 80 * t)},{round(240 - 130 * t)},255)"
        punkte.append(f'<i style="transform:translate3d({x * r:.1f}px,{y * r:.1f}px,{z * r:.1f}px)">'
                      f'<b class="orb-dot" style="background:{farbe};box-shadow:0 0 5px {farbe}"></b></i>')
    return (f'<div class="orb" style="width:{g}px;height:{g}px" aria-hidden="true"><div class="orb-glow"></div>'
            f'<div class="orb-kern"></div><div class="orb-raum"><div class="orb-neigung"><div class="orb-kugel">'
            f'{"".join(punkte)}</div></div></div><div class="orb-ring"></div></div>')


CSS = """
<style>
.orb{position:relative;margin:4px auto 0;flex:none}
.orb-glow{position:absolute;inset:-50px;border-radius:50%;
  background:radial-gradient(circle,rgba(34,211,238,.30),rgba(59,130,246,.14) 45%,transparent 70%);
  animation:orbAtmen 4.5s ease-in-out infinite}
.orb-kern{position:absolute;inset:6px;border-radius:50%;
  background:radial-gradient(circle at 50% 45%,rgba(10,40,70,.55),rgba(3,6,14,.92) 70%);
  box-shadow:inset 0 0 40px rgba(34,211,238,.30)}
.orb-raum{position:absolute;inset:0;perspective:700px}
.orb-neigung{position:absolute;inset:0;transform-style:preserve-3d;transform:rotateX(-16deg)}
.orb-kugel{position:absolute;inset:0;transform-style:preserve-3d;animation:orbKugel 14s linear infinite}
.orb-kugel i{position:absolute;left:50%;top:50%;width:0;height:0;transform-style:preserve-3d}
.orb-dot{position:absolute;display:block;width:3.4px;height:3.4px;margin:-1.7px;border-radius:50%;
  animation:orbKugel 14s linear infinite reverse}
.orb-ring{position:absolute;inset:-4px;border-radius:50%;
  background:conic-gradient(from 210deg,#22D3EE,#67E8F9,#E0FBFF,#38BDF8,#2563EB,#38BDF8,#67E8F9,#22D3EE);
  -webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 4px),#000 calc(100% - 3px));
  mask:radial-gradient(farthest-side,transparent calc(100% - 4px),#000 calc(100% - 3px));
  filter:drop-shadow(0 0 8px rgba(34,211,238,.95)) drop-shadow(0 0 22px rgba(37,99,235,.6));
  animation:orbDrehen 10s linear infinite}
.orb.denkt .orb-kugel,.orb.denkt .orb-dot{animation-duration:4s}
@keyframes orbDrehen{to{transform:rotate(360deg)}}
@keyframes orbKugel{from{transform:rotateY(0)}to{transform:rotateY(360deg)}}
@keyframes orbAtmen{0%,100%{transform:scale(.94);opacity:.7}50%{transform:scale(1.06);opacity:1}}
@media (prefers-reduced-motion: reduce){.orb-kugel,.orb-dot,.orb-ring,.orb-glow{animation:none}}
.aa-start-gruss{text-align:center;margin:26px 0 0;font-size:40px;font-weight:700;letter-spacing:-.01em;color:#F5F6F8}
.aa-start-satz{text-align:center;margin:8px 0 0;font-size:20px;line-height:1.5;color:#D3D7DE}
.aa-start-satz b{color:#FFFFFF}
.st-key-frage-leiste{max-width:760px;margin:0 auto;width:100%}
.st-key-frage-leiste [data-testid="stForm"]{border:1px solid #1E5A73;border-radius:999px;padding:6px 8px 6px 22px;
  background:#12141B;box-shadow:0 0 30px rgba(34,211,238,.22)}
.st-key-frage-leiste input{font-size:19px !important;background:transparent !important}
.st-key-frage-leiste [data-baseweb="input"],.st-key-frage-leiste [data-baseweb="base-input"]{background:transparent !important;border:none !important}
.st-key-chips{max-width:900px;margin:0 auto}
.st-key-chips [data-testid="stPills"] button,.st-key-chips button{font-size:16px !important;min-height:46px}
.st-key-chips [data-testid="stHorizontalBlock"],.st-key-chips div[role="group"]{justify-content:center}
.aa-zahl{font-size:40px;font-weight:700;line-height:1}
.aa-karten-titel{display:flex;align-items:center;gap:10px;font-size:19px;font-weight:700;color:#F5F6F8}
.aa-s-zeile{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-top:1px solid rgba(255,255,255,0.10);font-size:16px;line-height:1.35;color:#F5F6F8}
.aa-s-zeile .leise{display:block;color:#B4BAC4;font-size:14px;margin-top:2px}
.aa-s-zeile .aa-punkt{margin-top:6px}
.aa-punkt{width:10px;height:10px;border-radius:50%;flex:none;display:inline-block}
.aa-tag{font-size:15px;font-weight:700;color:#D3D7DE;padding-bottom:6px}
.aa-tag.heute{color:#67E8F9}
.aa-chip{display:block;padding:8px 10px;margin-top:6px;border-radius:10px;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.12);
  box-shadow:inset 0 1px 0 rgba(255,255,255,0.10);
  font-size:14px;line-height:1.35;color:#F5F6F8}
.aa-msg{font-size:17px;line-height:1.55}
.st-key-frage-leiste [data-testid="InputInstructions"]{display:none}
.st-key-frage-leiste [data-testid="stBaseButton-primaryFormSubmit"]{background:linear-gradient(135deg,#0891B2,#1D4ED8) !important;
  color:#FFFFFF !important;border:none !important;font-size:17px !important;font-weight:700 !important;min-height:46px;
  box-shadow:0 4px 18px rgba(34,211,238,.35)}
[data-testid="stChatMessage"] p,[data-testid="stChatMessage"] li{font-size:17px !important;line-height:1.55}
</style>
"""

# -----------------------------------------------------------------------------
#  Daten für heute
# -----------------------------------------------------------------------------
offen = pendenzen.offene_aufgaben()
heute_faellig = [a for a in offen if a["gruppe"] in ("Überfällig", "Heute")]
ueberfaellig = [a for a in offen if a["gruppe"] == "Überfällig"]
mails_dran = {a["mail_id"]: a for a in offen if a.get("quelle") == "mail" and a.get("mail_id")}
warten = pendenzen.warten_auf_antwort()
pm_namen = [p["name"] for p in pendenzen.pms()]
pm_farbe = {n: PM_FARBEN[i % len(PM_FARBEN)] for i, n in enumerate(pm_namen)}

zustand = st.session_state.setdefault("assistent", {"verlauf": [], "ablauf": None, "nr": 0})

# -----------------------------------------------------------------------------
#  Kugel, Begrüssung, Frage-Leiste
# -----------------------------------------------------------------------------
name = lernen.wert("name").strip()
stunde = dt.datetime.now().hour
gruss = "Guten Morgen" if stunde < 11 else "Guten Tag" if stunde < 17 else "Guten Abend"
if heute_faellig:
    satz = (f"Ich habe deine Aufgaben angeschaut. <b>{len(heute_faellig)} "
            f"{'Sache ist' if len(heute_faellig) == 1 else 'Dinge sind'} heute dringend</b> – frag mich einfach.")
else:
    satz = "Heute ist nichts dringend. Frag mich etwas oder wähle unten, was du tun möchtest."
import hintergrund
_hg = hintergrund.status_text()
if _hg:
    satz += f'<br><span style="font-size:0.8em;opacity:.65">Mails automatisch: {html.escape(_hg)}</span>'
denkt = " denkt" if zustand.get("arbeitet") else ""
st.html(CSS + kugel_html().replace('class="orb"', f'class="orb{denkt}"', 1)
        + f'<h1 class="aa-start-gruss">{gruss}{", " + html.escape(name) if name else ""}</h1>'
          f'<p class="aa-start-satz">{satz}</p>')


def frage_stellen(frage):
    """Frage an den Assistenten: Werkzeug starten oder an den Chat weitergeben."""
    frage = frage.strip()
    if not frage:
        return
    zustand["verlauf"].append(("du", frage))
    key = assistent.erkennen(frage)
    if key in assistent.SCHRITTE:
        zustand["nr"] += 1
        zustand["ablauf"] = {"werkzeug": key, "schritt": 0, "daten": {}, "id": zustand["nr"], "ergebnis": None}
        w = assistent.WERKZEUGE[key]
        zustand["verlauf"].append(("ki", f"Gern, ich helfe dir: **{w['name']}**. "
                                         + assistent.SCHRITTE[key][0][1]))
        return
    zustand["ablauf"] = None
    if key == "trends":
        zustand["verlauf"].append(("ki", "Der Trend-Radar ist noch in Arbeit. Sobald er fertig ist, zeige ich dir "
                                         "hier die neuen Produkt-Ideen für jeden PM."))
    elif key == "kalender":
        def termine_holen(von, tage, person):
            import mail_quelle
            return mail_quelle.outlook().termine(von, tage, person)
        with st.spinner("Ich schaue in den Kalender …"):
            zustand["verlauf"].append(("ki", assistent.kalender_antwort(frage, termine_holen, pendenzen.pms())))
    elif key == "aufgaben":
        zustand["verlauf"].append(("ki", assistent.aufgaben_antwort(frage, offen, pendenzen.pms())))
    elif key == "aufgabe_neu":
        text = assistent.aufgabe_text(frage)
        pendenzen.aufgabe_neu(text, quelle="manuell")
        zustand["verlauf"].append(("ki", f"Notiert: **{text}**. Du findest es unter «Was steht an» bei «Ohne PM» – "
                                         "dort kannst du einen PM und eine Frist setzen."))
    else:
        with st.spinner("Ich schaue nach …"):
            try:
                antwort = chat.beantworten(frage, letzte=zustand.get("letzte_treffer"))
            except Exception as fehler:  # noqa: BLE001 – im Gespräch verständlich melden
                antwort = {"text": f"Das konnte ich gerade nicht beantworten ({fehler}).", "treffer": None}
        if antwort.get("treffer"):
            zustand["letzte_treffer"] = antwort["treffer"]
        zustand["verlauf"].append(("ki", antwort.get("text") or "Dazu habe ich nichts gefunden."))


with st.container(key="frage-leiste"):
    with st.form("frage_form", clear_on_submit=True, border=False):
        f1, f2 = st.columns([6, 1], vertical_alignment="center")
        eingabe = f1.text_input("Frag mich etwas", placeholder="Frag mich etwas, z.B. «Erstelle eine PowerPoint» "
                                "oder «Was ist für Ben offen?»", label_visibility="collapsed")
        gesendet = f2.form_submit_button("Fragen", type="primary", width="stretch")
    if gesendet and eingabe.strip():
        frage_stellen(eingabe)
        st.rerun()

with st.container(key="chips"):
    gewaehlt = st.pills("Schnell", CHIPS, label_visibility="collapsed", key=f"chip_{zustand['nr']}_{len(zustand['verlauf'])}")
    if gewaehlt:
        frage_stellen(gewaehlt)
        st.rerun()

# -----------------------------------------------------------------------------
#  Gespräch mit dem Assistenten (inkl. Schritt-für-Schritt-Werkzeuge)
# -----------------------------------------------------------------------------


def ablauf_beenden():
    zustand["ablauf"] = None


def ablauf_ausfuehren(a):
    """Letzter Schritt erledigt: Werkzeug laufen lassen und Ergebnis merken."""
    d = a["daten"]
    w = a["werkzeug"]
    if w == "praesentation":
        vorlage = d.get("vorlage")
        muster = next(iter(sorted(VORLAGEN.glob("*.pptx"))), None) if VORLAGEN.exists() else None
        pptx, folien, hinweise, art = assistent.praesentation(
            d["excel"][0], d["excel"][1], vorlage[1] if vorlage else None,
            muster.read_bytes() if muster else None)
        text = (f"Fertig: **{folien} Folien** ({'Jahresgespräch' if art == 'Jahresgespräch' else 'Tabelle auf Folien'}"
                f"{', Vorlage ' + vorlage[0] if vorlage else ', schlichtes Design'}).")
        if hinweise:
            text += "  \nHinweise: " + "; ".join(hinweise[:4])
        return text, (pptx, Path(d["excel"][0]).stem + ".pptx",
                      "application/vnd.openxmlformats-officedocument.presentationml.presentation")
    if w == "preisliste":
        excel, n, hinweise, waehrung = assistent.preisliste(*d["pdf"])
        text = (f"Fertig: **{n} Artikel** gelesen ({waehrung})"
                + (f", **{hinweise}** davon bitte kurz prüfen (in der Excel gelb)." if hinweise else ".")
                + "  \nMit Spalten-Prüfung und KI geht es genauer auf der Seite «Preisliste umwandeln».")
        return text, (excel, Path(d["pdf"][0]).stem + "_bereinigt.xlsx",
                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if w == "vergleich":
        excel, k = assistent.vergleichen(*d["alt"], *d["neu"])
        text = (f"Fertig: **{k.get('gefunden', 0)}** Artikel verglichen – **{k.get('erhoehungen', 0)}** teurer, "
                f"**{k.get('senkungen', 0)}** günstiger, **{k.get('neu', 0)}** neu, "
                f"**{k.get('weggefallen', 0)}** weggefallen.")
        return text, (excel, "Preisvergleich.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if w == "artikel":
        zeilen = assistent.artikel_daten(d["pdf"][1])
        if not zeilen:
            return "Im Datenblatt habe ich keine technischen Daten gefunden.", None
        tabelle = "\n".join(f"| {f} | {html.escape(str(v))} |" for f, v, _ in zeilen)
        return (f"Diese Daten habe ich im Datenblatt gefunden:\n\n| Merkmal | Wert |\n|---|---|\n{tabelle}\n\n"
                "Für die Eröffnungs-Excel mit eurer Vorlage öffne die Seite «Artikel eröffnen»."), None
    return "Das Werkzeug kenne ich noch nicht.", None


if zustand["verlauf"]:
    with stil.karte("gespraech"):
        k1, k2 = st.columns([5, 1], vertical_alignment="center")
        k1.markdown("**Gespräch mit dem Assistenten**")
        if k2.button("Neu beginnen", icon=":material/refresh:", width="stretch"):
            st.session_state["assistent"] = {"verlauf": [], "ablauf": None, "nr": zustand["nr"] + 1}
            st.rerun()
        for i, eintrag in enumerate(zustand["verlauf"][-10:]):
            rolle, text = eintrag[0], eintrag[1]
            with st.chat_message("user" if rolle == "du" else "assistant",
                                 avatar=":material/person:" if rolle == "du" else ":material/auto_awesome:"):
                st.markdown(text)
                if len(eintrag) > 2 and eintrag[2]:
                    inhalt, dateiname, mime = eintrag[2]
                    st.download_button(f"{dateiname} herunterladen", inhalt, file_name=dateiname, mime=mime,
                                       type="primary", icon=":material/download:", key=f"dl_{zustand['nr']}_{i}_{dateiname}")

        a = zustand.get("ablauf")
        if a and not a.get("ergebnis"):
            key, frage_text, typen = assistent.SCHRITTE[a["werkzeug"]][a["schritt"]]
            schluessel = f"ab_{a['id']}_{a['schritt']}"
            if key == "vorlage":
                gespeichert = sorted(VORLAGEN.glob("*.pptx")) if VORLAGEN.exists() else []
                v1, v2 = st.columns(2)
                if gespeichert and v1.button(f"Gespeicherte Vorlage nehmen ({gespeichert[0].name})", type="primary",
                                             icon=":material/bookmark:", width="stretch"):
                    a["daten"]["vorlage"] = (gespeichert[0].name, gespeichert[0].read_bytes())
                    a["schritt"] += 1
                if v2.button("Ohne Vorlage (schlichtes Design)", icon=":material/slideshow:", width="stretch"):
                    a["daten"]["vorlage"] = None
                    a["schritt"] += 1
            datei = st.file_uploader(frage_text.replace("**", ""), type=typen, key=schluessel)
            if datei is not None:
                a["daten"][key] = (datei.name, datei.getvalue())
                if key == "vorlage" and st.checkbox("Als gespeicherte Vorlage für nächstes Mal merken", key=schluessel + "_m"):
                    VORLAGEN.mkdir(exist_ok=True)
                    (VORLAGEN / datei.name).write_bytes(datei.getvalue())
                if st.button("Weiter", type="primary", icon=":material/arrow_forward:", key=schluessel + "_w"):
                    a["schritt"] += 1
            if st.button("Abbrechen", icon=":material/close:", key=schluessel + "_x"):
                zustand["verlauf"].append(("ki", "Okay, abgebrochen."))
                ablauf_beenden()
                st.rerun()
            if a["schritt"] != int(schluessel.rsplit("_", 1)[1]):        # Schritt erledigt
                wert = a["daten"].get(key)
                zustand["verlauf"].append(("du", f"Datei geschickt: {wert[0]}" if wert else "Ohne Vorlage"))
                if a["schritt"] < len(assistent.SCHRITTE[a["werkzeug"]]):
                    zustand["verlauf"].append(("ki", assistent.SCHRITTE[a["werkzeug"]][a["schritt"]][1]))
                else:
                    zustand["arbeitet"] = True
                    with st.spinner("Ich arbeite daran …"):
                        try:
                            text, datei_erg = ablauf_ausfuehren(a)
                        except ki.KiNichtVerfuegbar as fehler:
                            text, datei_erg = f"Die lokale KI ist gerade nicht verfügbar ({fehler}).", None
                        except Exception as fehler:  # noqa: BLE001 – verständlich im Gespräch melden
                            text, datei_erg = (f"Das hat nicht geklappt: {fehler}  \nVersuch es auf der Seite "
                                               f"«{assistent.WERKZEUGE[a['werkzeug']]['name']}».", None)
                    zustand["arbeitet"] = False
                    a["ergebnis"] = {"datei": datei_erg}
                    zustand["verlauf"].append(("ki", text, datei_erg) if datei_erg else ("ki", text))
                st.rerun()

st.space("small")

# -----------------------------------------------------------------------------
#  Heute fällig · Du bist dran · Wartet auf Antwort
# -----------------------------------------------------------------------------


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
st.html(ZEILEN_CSS)


def _punkt(pm):
    return f'<span class="aa-punkt" style="background:{pm_farbe.get(pm, "#4B5563")}"></span>'


def frist_kurz(a):
    if not a.get("frist"):
        return "ohne Frist"
    tag = dt.date.fromisoformat(a["frist"])
    return "überfällig" if a["gruppe"] == "Überfällig" else "heute" if a["gruppe"] == "Heute" else f"{tag:%d.%m.}"


def _datum_text(wert):
    try:
        d = dt.datetime.fromisoformat(wert)
        return f"{d:%d.%m. %H:%M}"
    except (TypeError, ValueError):
        return ""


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
        if mail_quelle.outlook_vorhanden():
            if b1.button("In Outlook öffnen", icon=":material/open_in_new:", type="primary", width="stretch"):
                try:
                    mail_quelle.outlook().mail_oeffnen(mail_id, daten.get("store_id") or "",
                                                       daten.get("betreff"), daten.get("datum"))
                    st.toast("In Outlook geöffnet.", icon=":material/mail:")
                except Exception as fehler:  # noqa: BLE001 – verständlich zeigen
                    st.error(f"Konnte die Mail nicht öffnen: {fehler}", icon=":material/error:")
        if b2.button("Im Mail-Assistenten zeigen", icon=":material/auto_awesome:", width="stretch",
                     help="Mit Verlauf, Anhängen und Antwort-Vorschlägen"):
            st.session_state["mail_fokus"] = mail_id
            st.session_state.pop("mail_fokus_geladen", None)
            st.switch_page("seiten/mail.py")
    else:
        if b1.button("Zu «Was steht an»", icon=":material/checklist:", width="stretch"):
            st.switch_page("seiten/aufgaben.py")


def klick_zeile(schluessel, titel, unter, pm, daten):
    with st.container(key=f"zk-{schluessel}"):
        st.html(f'<div class="aa-z">{_punkt(pm)}<div class="aa-z-text"><div class="aa-z-titel">{html.escape(titel)}</div>'
                f'<div class="aa-z-unter">{unter}</div></div><span class="aa-z-pfeil">→</span></div>')
        if st.button("Öffnen", key=f"zkb-{schluessel}"):
            details(daten)


def klick_chip(schluessel, titel, unter, pm, daten):
    with st.container(key=f"zc-{schluessel}"):
        st.html(f'<div class="aa-c"><div class="aa-c-titel">{_punkt(pm) if pm else ""}{html.escape(titel)}</div>'
                + (f'<div class="aa-c-unter">{html.escape(unter)}</div>' if unter else "") + '</div>')
        if st.button("Öffnen", key=f"zcb-{schluessel}"):
            details(daten)


def kopf_html(icon, farbe, titel, zahl, zahl_farbe, satz, satz_farbe="#B4BAC4"):
    return (f'<div class="aa-karten-titel">{stil.icon_html(icon, farbe)}{titel}'
            f'<span class="aa-zahl" style="margin-left:auto;color:{zahl_farbe}">{zahl}</span></div>'
            f'<div style="color:{satz_farbe};font-size:15px;margin:6px 0 8px">{satz}</div>')


def _mail_daten(a):
    return {"art": "mail", "mail_id": a.get("mail_id") or a.get("id"), "betreff": a.get("betreff"),
            "absender": a.get("absender"), "datum": a.get("datum"), "kategorie": a.get("kategorie"),
            "store_id": a.get("store_id"), "pm": a.get("pm")}


# Mails, bei denen ich dran bin: pro Mail einmal, mit Anzahl Aufgaben
pro_mail = {}
for a in offen:
    if a.get("mail_id"):
        pro_mail.setdefault(a["mail_id"], []).append(a)

s1, s2, s3 = st.columns(3)
with s1, stil.karte("start-heute"):
    st.html(kopf_html("aufgaben", "rot", "Heute fällig", len(heute_faellig), "#FF8A9A",
                      f"{len(ueberfaellig)} davon überfällig" if ueberfaellig else "Was heute erledigt sein muss",
                      "#FF8A9A" if ueberfaellig else "#B4BAC4"))
    for a in heute_faellig[:4]:
        quelle = a.get("betreff") or a.get("auftraggeber") or ""
        unter = (f"<b>{frist_kurz(a)}</b>" if a["gruppe"] == "Überfällig" else frist_kurz(a)) \
            + (f" · {html.escape(quelle)}" if quelle else "")
        daten = {**_mail_daten(a), "art": "aufgabe", "mail_id": a.get("mail_id"), "text": a["text"],
                 "id": a["id"], "frist": a.get("frist")}
        klick_zeile(f"h{a['id']}", a["text"], unter, a.get("pm"), daten)
    if not heute_faellig:
        st.html('<div class="aa-leer">Nichts Dringendes – schön!</div>')
    elif len(heute_faellig) > 4:
        st.html(f'<div class="aa-mehr">+ {len(heute_faellig) - 4} weitere</div>')
    st.page_link("seiten/aufgaben.py", label="Alle Aufgaben ansehen", icon=":material/arrow_forward:")

with s2, stil.karte("start-mails"):
    st.html(kopf_html("mail", "blau", "Du bist dran", len(mails_dran), "#7FA8FF", "Mails, bei denen du etwas tun musst"))
    for mid, a in list(mails_dran.items())[:4]:
        n = len(pro_mail.get(mid, []))
        unter = html.escape((a.get("absender") or "")[:40]) + (f" · {n} Aufgaben" if n > 1 else "")
        klick_zeile(f"m{a['id']}", a.get("betreff") or a["text"], unter, a.get("pm"), _mail_daten(a))
    if not mails_dran:
        st.html('<div class="aa-leer">Alles beantwortet.</div>')
    elif len(mails_dran) > 4:
        st.html(f'<div class="aa-mehr">+ {len(mails_dran) - 4} weitere</div>')
    st.page_link("seiten/mail.py", label="Mails öffnen", icon=":material/arrow_forward:")

with s3, stil.karte("start-warten"):
    def tage_her(datum):
        try:
            return (dt.datetime.now() - dt.datetime.fromisoformat(datum)).days
        except (TypeError, ValueError):
            return 0
    st.html(kopf_html("uhr", "orange", "Wartet auf Antwort", len(warten), "#FBBF24",
                      "Seit mehr als 2 Tagen keine Antwort – nachfassen?"))
    for m in warten[:4]:
        unter = f"{html.escape((m['absender'] or '')[:30])} · seit {tage_her(m['datum'])} Tagen"
        klick_zeile(f"w{abs(hash(m['id'])) % 10**8}", m["betreff"] or "(ohne Betreff)", unter, None,
                    {**_mail_daten(m), "mail_id": m["id"]})
    if not warten:
        st.html('<div class="aa-leer">Niemand lässt dich warten.</div>')
    st.page_link("seiten/mail.py", label="Zu den Mails", icon=":material/arrow_forward:")

# -----------------------------------------------------------------------------
#  Fristen dieser Woche – pro Mail ein Kärtchen (nicht jeder Satz einzeln)
# -----------------------------------------------------------------------------
st.space("small")
heute = dt.date.today()
montag = heute - dt.timedelta(days=heute.weekday())
with stil.karte("start-woche"):
    st.html('<div class="aa-karten-titel">Diese Woche fällig</div>'
            '<div style="color:#B4BAC4;font-size:15px;margin:4px 0 6px">Fristen aus Mails, MPT und eigenen Aufgaben – '
            'klick auf ein Kärtchen für Details</div>')
    spalten = st.columns(5)
    for i, spalte in enumerate(spalten):
        tag = montag + dt.timedelta(days=i)
        gruppen = {}
        for a in offen:
            if a.get("frist") == tag.isoformat():
                gruppen.setdefault(a.get("mail_id") or f"a{a['id']}", []).append(a)
        with spalte:
            kopf = f'{WOCHENTAGE[i]} {tag:%d.%m.}' + (" · heute" if tag == heute else "")
            st.html(f'<div class="aa-tag{" heute" if tag == heute else ""}">{kopf}</div>')
            for j, (schl, liste) in enumerate(list(gruppen.items())[:4]):
                a = liste[0]
                if a.get("mail_id"):
                    titel = a.get("betreff") or a["text"]
                    unter = f"{len(liste)} Aufgaben" if len(liste) > 1 else (a.get("absender") or "")[:28]
                    daten = _mail_daten(a)
                else:
                    titel, unter = a["text"], ""
                    daten = {"art": "aufgabe", "mail_id": None, "text": a["text"], "id": a["id"],
                             "frist": a.get("frist"), "pm": a.get("pm")}
                klick_chip(f"{i}-{j}", titel, unter, a.get("pm"), daten)
            if len(gruppen) > 4:
                st.html(f'<div class="aa-mehr">+ {len(gruppen) - 4} weitere</div>')
            if not gruppen:
                st.html('<div style="color:#7E8591;font-size:14px;padding-top:8px">frei</div>')
