"""
Seite «Präsentation erstellen»
Zwei Arten:
  - Jahresgespräch: ausgefüllte Eingabe-Excel (+ Bilder) -> fertige PPTX im Muster (17 Folien)
  - Aus beliebiger Excel: jede Tabelle -> Folien in der gewählten Vorlage (assistent.praesentation)
Dateien per Drag & Drop auf die grosse Fläche ziehen. Rechts zeigt eine Vorschau, wie das Ergebnis aussieht;
nach dem Erstellen die echten Folientitel.
"""

import base64
import html
import io
import tempfile
from pathlib import Path

import streamlit as st

import assistent
import jahresgespraech_generator as jg
from seiten import stil

ORDNER = Path(__file__).resolve().parent.parent
VORLAGEN = ORDNER / "vorlagen"
MUSTER = VORLAGEN / jg.MUSTER_STANDARD
SCHLICHT = "Schlichtes Design (ohne Vorlage)"

# Bildfelder in der Excel: Feldname -> Beschriftung
BILDFELDER = {
    "Logo": "Logo Lieferant",
    "LG_Bild_Wert": "Lagerwert & -reichweite",
    "LG_Bild_Mover": "Slow- & Nonmover",
    "WEP_Bild": "WEP-Auswertung",
    "MK_Bild": "Marketing-Bild",
}

ARTEN = {
    "jg": ("Jahresgespräch", "Eingabe-Excel ausfüllen, fertig sind 17 Folien im Brack-Muster – mit Umsatz, "
                             "Lager, WEP und Marketing.", "slideshow"),
    "tab": ("Aus beliebiger Excel", "Jede Tabelle wird zu Folien in eurer Vorlage: Titel, eine Folie pro "
                                    "Tabellenblatt, übersichtlich formatiert.", "table_view"),
}

VORSCHAU = {
    "jg": ["Alltron × Lieferant", "Agenda", "Umsatz & Marge", "Top-Artikel", "Lagerwert & Reichweite",
           "Slow- & Nonmover", "WEP-Auswertung", "Marketing", "Ziele nächstes Jahr"],
    "tab": ["Titel aus Dateiname", "Tabellenblatt 1", "Tabellenblatt 2", "Tabellenblatt 3"],
}

# als Base64: Streamlit filtert SVG-Text aus st.html heraus (auch innerhalb von <style>)
UPLOAD_SVG = "data:image/svg+xml;base64," + base64.b64encode(
    b"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2' "
    b"stroke-linecap='round' stroke-linejoin='round'><path d='M12 16V4M7 9l5-5 5 5'/>"
    b"<path d='M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3'/></svg>").decode()

CSS = f"""<style>
/* ---------- grosse Ablage-Fläche (Drag & Drop) ---------- */
[class*="st-key-pp-drop"] [data-testid="stFileUploaderDropzone"] {{
  min-height: 250px; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 14px; text-align: center; cursor: pointer;
  border: 2px dashed rgba(34,211,238,0.45) !important; border-radius: 22px !important;
  background: radial-gradient(ellipse at 50% 0%, rgba(34,211,238,0.14), rgba(255,255,255,0.03) 70%) !important;
  transition: border-color .2s ease, box-shadow .2s ease, transform .2s ease;
}}
[class*="st-key-pp-drop"] [data-testid="stFileUploaderDropzone"]:hover {{
  border-color: #67E8F9 !important; transform: translateY(-1px);
  box-shadow: 0 0 0 4px rgba(34,211,238,0.12), 0 0 46px rgba(34,211,238,0.20);
}}
[class*="st-key-pp-drop"] [data-testid="stFileUploaderDropzone"]::before {{
  content: ""; order: 0; width: 76px; height: 76px; border-radius: 22px;
  background: url("{UPLOAD_SVG}") center / 38px no-repeat, linear-gradient(135deg, #22D3EE, #1D4ED8);
  box-shadow: 0 10px 30px rgba(34,211,238,0.35), inset 0 1px 0 rgba(255,255,255,0.35);
  animation: pp-schweben 3.2s ease-in-out infinite;
}}
[class*="st-key-pp-drop"] [data-testid="stFileUploaderDropzone"]::after {{
  order: 1; white-space: pre-line; font-size: 21px; font-weight: 700; color: #F5F6F8; line-height: 1.5;
}}
.st-key-pp-drop-excel-jg [data-testid="stFileUploaderDropzone"]::after {{
  content: "Eingabe-Excel hierher ziehen\\A oder klicken und auswählen"; }}
.st-key-pp-drop-excel-tab [data-testid="stFileUploaderDropzone"]::after {{
  content: "Excel oder CSV hierher ziehen\\A oder klicken und auswählen"; }}
.st-key-pp-drop-muster [data-testid="stFileUploaderDropzone"]::after {{
  content: "Muster-Präsentation (.pptx) hierher ziehen"; }}
.st-key-pp-drop-vorlage [data-testid="stFileUploaderDropzone"]::after {{
  content: "Eigene Vorlage (.pptx) hierher ziehen"; }}
.st-key-pp-drop-bilder [data-testid="stFileUploaderDropzone"]::after {{
  content: "Logo und Screenshots hierher ziehen\\A (mehrere auf einmal möglich)"; }}
[class*="st-key-pp-drop"] [data-testid="stFileUploaderDropzone"] > * {{ order: 3; }}
[class*="st-key-pp-drop"] [data-testid="stFileUploaderDropzoneInstructions"] {{ opacity: .75; }}
.st-key-pp-drop-muster [data-testid="stFileUploaderDropzone"], .st-key-pp-drop-vorlage [data-testid="stFileUploaderDropzone"],
.st-key-pp-drop-bilder [data-testid="stFileUploaderDropzone"] {{ min-height: 170px; }}
.st-key-pp-drop-muster [data-testid="stFileUploaderDropzone"]::before, .st-key-pp-drop-vorlage [data-testid="stFileUploaderDropzone"]::before,
.st-key-pp-drop-bilder [data-testid="stFileUploaderDropzone"]::before {{ width: 54px; height: 54px; border-radius: 16px;
  background-size: 28px, auto; animation: none; }}
.st-key-pp-drop-muster [data-testid="stFileUploaderDropzone"]::after, .st-key-pp-drop-vorlage [data-testid="stFileUploaderDropzone"]::after,
.st-key-pp-drop-bilder [data-testid="stFileUploaderDropzone"]::after {{ font-size: 17px; }}
@keyframes pp-schweben {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-6px); }} }}
@media (prefers-reduced-motion: reduce) {{ [class*="st-key-pp-drop"] [data-testid="stFileUploaderDropzone"]::before {{ animation: none; }} }}

/* ---------- Auswahl der Art: zwei grosse Karten ---------- */
[class*="st-key-pp-art-"] {{ position: relative; gap: 0 !important; border-radius: 20px; padding: 20px 22px;
  background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.13);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.12); transition: background .15s ease, border-color .15s ease, transform .15s ease; }}
[class*="st-key-pp-art-"]:hover {{ background: rgba(255,255,255,0.09); transform: translateY(-2px); }}
[class*="st-key-pp-art-an-"] {{ border: 1.5px solid #22D3EE; background: linear-gradient(160deg, rgba(34,211,238,0.16), rgba(29,78,216,0.10));
  box-shadow: 0 0 0 4px rgba(34,211,238,0.10), 0 10px 30px rgba(8,145,178,0.25); }}
[class*="st-key-pp-art-"] [data-testid="stElementContainer"], [class*="st-key-pp-art-"] [data-testid="stButton"],
[class*="st-key-pp-art-"] [data-testid="stHtml"] {{ position: static !important; }}
[class*="st-key-pp-art-"] > [data-testid="stElementContainer"]:has(button) {{ height: 0; margin: 0; }}
[class*="st-key-pp-art-"] button {{ position: absolute !important; inset: 0; width: 100%; height: 100%; opacity: 0; z-index: 2; cursor: pointer; }}
.pp-art {{ display: flex; gap: 16px; align-items: flex-start; }}
.pp-art-icon {{ width: 52px; height: 52px; border-radius: 16px; flex: none; display: flex; align-items: center; justify-content: center;
  font-family: 'Material Symbols Rounded'; font-size: 28px; color: #E0FBFF; background: rgba(255,255,255,0.08); }}
[class*="st-key-pp-art-an-"] .pp-art-icon {{ background: linear-gradient(135deg, #22D3EE, #1D4ED8); color: #FFFFFF; }}
.pp-art-titel {{ font-size: 20px; font-weight: 700; color: #F5F6F8; display: flex; align-items: center; gap: 10px; }}
.pp-art-text {{ font-size: 15px; line-height: 1.5; color: #C9CED8; margin-top: 4px; }}
.pp-haken {{ margin-left: auto; font-size: 13px; font-weight: 700; color: #0B0D12; background: #67E8F9; border-radius: 999px; padding: 3px 10px; }}

/* ---------- Schritte ---------- */
.pp-schritte {{ display: flex; align-items: center; gap: 0; margin: 4px 0 8px; }}
.pp-schritt {{ display: flex; align-items: center; gap: 10px; font-size: 16px; font-weight: 600; color: #8A91A0; white-space: nowrap; }}
.pp-kreis {{ width: 34px; height: 34px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  font-weight: 700; border: 2px solid rgba(255,255,255,0.18); color: #B4BAC4; }}
.pp-schritt.aktiv {{ color: #F5F6F8; }}
.pp-schritt.aktiv .pp-kreis {{ border-color: #22D3EE; color: #67E8F9; box-shadow: 0 0 0 5px rgba(34,211,238,0.14); }}
.pp-schritt.fertig {{ color: #D3D7DE; }}
.pp-schritt.fertig .pp-kreis {{ background: #22D3EE; border-color: #22D3EE; color: #0B0D12; }}
.pp-linie {{ flex: 1; height: 2px; min-width: 30px; margin: 0 14px; background: rgba(255,255,255,0.14); border-radius: 2px; }}
.pp-linie.fertig {{ background: linear-gradient(90deg, #22D3EE, #1D4ED8); }}

/* ---------- Folien-Vorschau ---------- */
.pp-folien {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
.pp-folie {{ position: relative; aspect-ratio: 16 / 9; border-radius: 8px; background: #FFFFFF; overflow: hidden;
  box-shadow: 0 6px 18px rgba(0,0,0,0.35); padding: 9% 8% 0; box-sizing: border-box; }}
.pp-folie::before {{ content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: #C8102E; }}
.pp-folie-titel {{ font-size: 11px; font-weight: 700; color: #14161A; line-height: 1.25; overflow: hidden;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }}
.pp-folie-inhalt {{ position: absolute; left: 8%; right: 8%; bottom: 10%; height: 40%; display: flex; align-items: flex-end; gap: 6%; }}
.pp-folie-inhalt i {{ flex: 1; background: #E5E7EB; border-radius: 2px; }}
.pp-folie-inhalt i:nth-child(2) {{ background: #F3B3BD; }}
.pp-folie-nr {{ position: absolute; right: 6px; bottom: 4px; font-size: 9px; color: #9CA3AF; font-weight: 700; }}
.pp-folie.titel {{ background: linear-gradient(135deg, #C8102E, #7A0A1C); }}
.pp-folie.titel .pp-folie-titel {{ color: #FFFFFF; font-size: 13px; margin-top: 18%; }}
.pp-folie.titel::before {{ display: none; }}
.pp-mehr {{ font-size: 14px; color: #B4BAC4; margin-top: 10px; }}

/* ---------- Bilder-Liste, Ergebnis ---------- */
.pp-bilder {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 10px; }}
.pp-bild {{ display: inline-flex; align-items: center; gap: 8px; padding: 7px 12px; border-radius: 999px; font-size: 14px;
  background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12); color: #D3D7DE; }}
.pp-bild.da {{ background: rgba(74,222,128,0.12); border-color: rgba(74,222,128,0.40); color: #BBF7D0; }}
.pp-fertig {{ display: flex; gap: 18px; align-items: center; }}
.pp-fertig-icon {{ width: 64px; height: 64px; border-radius: 20px; flex: none; display: flex; align-items: center; justify-content: center;
  font-family: 'Material Symbols Rounded'; font-size: 36px; color: #0B0D12; background: linear-gradient(135deg, #4ADE80, #22D3EE);
  box-shadow: 0 10px 30px rgba(74,222,128,0.30); }}
.pp-fertig-titel {{ font-size: 24px; font-weight: 700; color: #F5F6F8; }}
.pp-fertig-text {{ font-size: 16px; color: #C9CED8; margin-top: 2px; }}
.pp-abschnitt {{ font-size: 13px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: #8A91A0; margin-bottom: 10px; }}
.st-key-pp-los button {{ min-height: 56px; font-size: 18px !important; }}
</style>"""


# -----------------------------------------------------------------------------
#  Hilfen
# -----------------------------------------------------------------------------
def schritte_html(aktiv, erledigt):
    teile = []
    for i, name in enumerate(("Datei hineinziehen", "Prüfen", "Herunterladen")):
        art = "fertig" if i < erledigt else "aktiv" if i == aktiv else ""
        zeichen = "✓" if i < erledigt else str(i + 1)
        if i:
            teile.append(f'<span class="pp-linie{" fertig" if i <= erledigt else ""}"></span>')
        teile.append(f'<span class="pp-schritt {art}"><span class="pp-kreis">{zeichen}</span>{name}</span>')
    return f'<div class="pp-schritte">{"".join(teile)}</div>'


def folien_html(titel_liste, max_anzahl=9):
    karten = []
    for i, titel in enumerate(titel_liste[:max_anzahl]):
        if i == 0:
            karten.append(f'<div class="pp-folie titel"><div class="pp-folie-titel">{html.escape(titel)}</div></div>')
            continue
        hoehen = [(35 + (i * 17 + j * 23) % 60) for j in range(4)]
        balken = "".join(f'<i style="height:{h}%"></i>' for h in hoehen)
        karten.append(f'<div class="pp-folie"><div class="pp-folie-titel">{html.escape(titel)}</div>'
                      f'<div class="pp-folie-inhalt">{balken}</div><span class="pp-folie-nr">{i + 1}</span></div>')
    mehr = (f'<div class="pp-mehr">+ {len(titel_liste) - max_anzahl} weitere Folien</div>'
            if len(titel_liste) > max_anzahl else "")
    return f'<div class="pp-folien">{"".join(karten)}</div>{mehr}'


def folien_titel(pptx_bytes):
    """Titel jeder Folie (für die Vorschau nach dem Erstellen)."""
    from pptx import Presentation
    titel = []
    for i, folie in enumerate(Presentation(io.BytesIO(pptx_bytes)).slides):
        t = ""
        try:
            if folie.shapes.title is not None:
                t = folie.shapes.title.text_frame.text
        except Exception:  # noqa: BLE001
            t = ""
        if not t.strip():
            t = next((s.text_frame.text for s in folie.shapes if s.has_text_frame and s.text_frame.text.strip()), "")
        titel.append(" ".join(t.split())[:70] or f"Folie {i + 1}")
    return titel


def tabellen_info(name, inhalt):
    """[(blatt, zeilen, spalten)] für die Prüfung."""
    import pandas as pd
    try:
        if name.lower().endswith(".csv"):
            df = pd.read_csv(io.BytesIO(inhalt), sep=None, engine="python")
            return [(Path(name).stem, len(df), len(df.columns))]
        blaetter = pd.read_excel(io.BytesIO(inhalt), sheet_name=None)
        return [(b, len(df), len(df.columns)) for b, df in blaetter.items() if not df.empty]
    except Exception:  # noqa: BLE001
        return []


def neu_anfangen():
    st.session_state["pp_nr"] = st.session_state.get("pp_nr", 0) + 1
    st.session_state.pop("pp_ergebnis", None)
    st.session_state.pop("pp_heruntergeladen", None)


# -----------------------------------------------------------------------------
#  Seite
# -----------------------------------------------------------------------------
st.html(CSS)
stil.kopf("Präsentation erstellen", "jahresgespraech",
          "Excel auf die Fläche ziehen – die fertige PowerPoint in eurer Vorlage kommt zurück.")

art = st.session_state.setdefault("pp_art", "jg")
nr = st.session_state.setdefault("pp_nr", 0)

# Art wählen: zwei grosse Karten
k1, k2 = st.columns(2)
for spalte, key in ((k1, "jg"), (k2, "tab")):
    titel, text, icon = ARTEN[key]
    an = key == art
    with spalte, st.container(key=f"pp-art-{'an-' if an else ''}{key}"):
        st.html(f'<div class="pp-art"><span class="pp-art-icon">{icon}</span><div style="flex:1">'
                f'<div class="pp-art-titel">{titel}{"<span class=pp-haken>gewählt</span>" if an else ""}</div>'
                f'<div class="pp-art-text">{text}</div></div></div>')
        if st.button(titel, key=f"pp_art_{key}") and not an:
            st.session_state["pp_art"] = key
            neu_anfangen()
            st.rerun()

schritt_platz = st.empty()
st.space("small")
links, rechts = st.columns([3, 2], gap="large")

erg = st.session_state.get("pp_ergebnis")
excel = None
with links:
    # ------------------------------------------------------------------ Datei(en)
    with stil.karte("pp-upload"):
        st.html('<div class="pp-abschnitt">1 · Datei</div>')
        with st.container(key=f"pp-drop-excel-{art}"):
            excel = st.file_uploader("Excel", type=["xlsx"] if art == "jg" else ["xlsx", "xls", "csv"],
                                     key=f"pp_excel_{art}_{nr}", label_visibility="collapsed")

        muster_bytes, vorlage_bytes, vorlage_name = None, None, None
        if art == "jg":
            if MUSTER.exists():
                muster_bytes = MUSTER.read_bytes()
                st.caption(f":material/check_circle: Muster: vorlagen/{MUSTER.name}")
            else:
                st.html('<div class="pp-abschnitt" style="margin-top:18px">Einmalig · Muster-Präsentation</div>')
                st.caption("Lade einmal die fertige Jahresgespräch-Präsentation (17 Folien) hoch. Sie wird danach für alle "
                           "Lieferanten verwendet.")
                with st.container(key="pp-drop-muster"):
                    muster_datei = st.file_uploader("Muster", type=["pptx"], key="pp_muster",
                                                    label_visibility="collapsed")
                if muster_datei is not None:
                    muster_bytes = muster_datei.getvalue()
                    if st.button("Als Standard-Muster speichern", icon=":material/save:"):
                        VORLAGEN.mkdir(exist_ok=True)
                        MUSTER.write_bytes(muster_bytes)
                        st.toast(f"Gespeichert unter vorlagen/{MUSTER.name}", icon=":material/save:")
                        st.rerun()
        else:
            gespeichert = sorted(p for p in VORLAGEN.glob("*.pptx")) if VORLAGEN.exists() else []
            optionen = [p.name for p in gespeichert] + [SCHLICHT, "Andere Vorlage hochladen …"]
            wahl = st.selectbox("Vorlage", optionen, key="pp_vorlage_wahl",
                                help="Gespeicherte Vorlagen liegen im Ordner «vorlagen».")
            if wahl == "Andere Vorlage hochladen …":
                with st.container(key="pp-drop-vorlage"):
                    v = st.file_uploader("Vorlage", type=["pptx", "potx"], key=f"pp_vorlage_{nr}",
                                         label_visibility="collapsed")
                if v is not None:
                    vorlage_bytes, vorlage_name = v.getvalue(), v.name
                    if st.checkbox("Für nächstes Mal merken", key=f"pp_merken_{nr}"):
                        VORLAGEN.mkdir(exist_ok=True)
                        (VORLAGEN / v.name).write_bytes(vorlage_bytes)
            elif wahl != SCHLICHT:
                pfad = VORLAGEN / wahl
                vorlage_bytes, vorlage_name = pfad.read_bytes(), wahl

    # ------------------------------------------------------------------ Prüfen
    bereit = False
    bilder = {}
    ohne_bilder = False
    excel_inhalt = excel.getvalue() if excel is not None else None
    if excel is not None:
        with stil.karte("pp-pruefen"):
            st.html('<div class="pp-abschnitt">2 · Prüfen</div>')
            if art == "jg" and not assistent.ist_jahresgespraech_excel(excel_inhalt):
                st.warning("Das sieht nicht nach der Jahresgespräch-Eingabe-Excel aus (die Felder «Lieferant» "
                           "und «Jahr» fehlen).", icon=":material/help:")
                if st.button("Stattdessen als normale Präsentation erstellen", icon=":material/table_view:"):
                    st.session_state["pp_art"] = "tab"
                    st.rerun()
            elif art == "jg":
                with tempfile.TemporaryDirectory() as tmp:
                    pfad = Path(tmp) / excel.name
                    pfad.write_bytes(excel_inhalt)
                    try:
                        eingabe = jg.Eingabe(pfad)
                    except Exception as fehler:  # noqa: BLE001
                        st.error(f"Die Excel kann nicht gelesen werden: {fehler}", icon=":material/error:")
                        st.stop()
                st.markdown(f"#### Alltron × {eingabe.txt('Lieferant') or '?'} · Jahresgespräch {eingabe.txt('Jahr') or '?'}")
                with st.container(key="pp-drop-bilder"):
                    hoch = st.file_uploader("Bilder", type=["png", "jpg", "jpeg"], accept_multiple_files=True,
                                            key=f"pp_bilder_{nr}", label_visibility="collapsed")
                bilder = {b.name: b.getvalue() for b in (hoch or [])}
                namen = {n.lower() for n in bilder}
                chips, fehlen, gesamt = [], 0, 0
                for feld, beschriftung in BILDFELDER.items():
                    try:
                        datei = eingabe.txt(feld)
                    except KeyError:
                        continue
                    if not datei:
                        continue
                    gesamt += 1
                    da = Path(datei).name.lower() in namen
                    fehlen += not da
                    chips.append(f'<span class="pp-bild{" da" if da else ""}" title="{html.escape(datei)}">'
                                 f'{"✓" if da else "○"} {beschriftung}</span>')
                if chips:
                    st.caption(f"Bilder aus der Excel: {gesamt - fehlen} von {gesamt} da – fehlende werden Platzhalter, "
                               "die du später in PowerPoint ersetzt.")
                    st.html(f'<div class="pp-bilder">{"".join(chips)}</div>')
                ohne_bilder = st.toggle("Ohne Bilder erstellen (überall Platzhalter)", value=False)
                bereit = muster_bytes is not None
                if not bereit:
                    st.info("Zuerst oben die Muster-Präsentation hineinziehen.", icon=":material/arrow_upward:")
            else:
                info = tabellen_info(excel.name, excel_inhalt)
                if info:
                    st.markdown(f"#### {Path(excel.name).stem}")
                    st.html('<div class="pp-bilder">' + "".join(
                        f'<span class="pp-bild da">▦ {html.escape(str(b))} · {z} Zeilen · {s} Spalten</span>'
                        for b, z, s in info[:8]) + "</div>")
                    st.caption(f"Daraus werden etwa {1 + len(info)} Folien · Vorlage: {vorlage_name or 'schlicht'}")
                    bereit = True
                else:
                    st.error("In der Datei wurde keine Tabelle gefunden.", icon=":material/error:")

            if bereit:
                with st.container(key="pp-los"):
                    los = st.button("Präsentation erstellen", type="primary", icon=":material/auto_awesome:",
                                    width="stretch")
                if los:
                    try:
                        with st.spinner("Folien werden gebaut …"):
                            if art == "jg":
                                with tempfile.TemporaryDirectory() as tmp:
                                    tmp = Path(tmp)
                                    (tmp / excel.name).write_bytes(excel_inhalt)
                                    for name, inhalt in bilder.items():
                                        (tmp / name).write_bytes(inhalt)
                                    (tmp / "_muster.pptx").write_bytes(muster_bytes)
                                    gen = jg.Generator(tmp / "_muster.pptx", jg.Eingabe(tmp / excel.name), ohne_bilder)
                                    prs = gen.erstellen()
                                    puffer = io.BytesIO()
                                    prs.save(puffer)
                                    daten, hinweise = puffer.getvalue(), list(dict.fromkeys(gen.hinweise))
                            else:
                                daten, _, hinweise, _ = assistent.praesentation(excel.name, excel_inhalt, vorlage_bytes)
                        st.session_state["pp_ergebnis"] = {
                            "excel": excel.name, "art": art, "pptx": daten, "name": Path(excel.name).stem + ".pptx",
                            "hinweise": hinweise, "titel": folien_titel(daten)}
                        st.rerun()
                    except Exception as fehler:  # noqa: BLE001 – verständlich zeigen
                        st.session_state.pop("pp_ergebnis", None)
                        st.error(f"Fehler beim Erstellen: {fehler}", icon=":material/error:")

    # ------------------------------------------------------------------ Ergebnis
    erg = st.session_state.get("pp_ergebnis")
    fertig = bool(erg and excel is not None and erg["excel"] == excel.name and erg["art"] == art)
    if fertig:
        with stil.karte("pp-ergebnis"):
            st.html(f'<div class="pp-fertig"><span class="pp-fertig-icon">check</span><div>'
                    f'<div class="pp-fertig-titel">Fertig – {len(erg["titel"])} Folien</div>'
                    f'<div class="pp-fertig-text">{html.escape(erg["name"])}</div></div></div>')
            st.space("small")
            d1, d2 = st.columns([3, 2])
            d1.download_button("PowerPoint herunterladen", erg["pptx"], file_name=erg["name"], width="stretch",
                               mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                               type="primary", icon=":material/download:",
                               on_click=lambda: st.session_state.update(pp_heruntergeladen=erg["name"]))
            if d2.button("Neue Präsentation", icon=":material/add:", width="stretch"):
                neu_anfangen()
                st.rerun()
            if erg["hinweise"]:
                with st.expander(f"{len(erg['hinweise'])} Hinweise – Felder, die leer waren oder nicht passten",
                                 icon=":material/info:"):
                    for h in erg["hinweise"]:
                        st.markdown(f"- {h}")

# ------------------------------------------------------------------ Vorschau rechts
with rechts, stil.karte("pp-vorschau"):
    if fertig:
        st.html('<div class="pp-abschnitt">Deine Folien</div>' + folien_html(erg["titel"]))
    else:
        st.html('<div class="pp-abschnitt">So sieht das Ergebnis aus</div>' + folien_html(VORSCHAU[art]))
        st.caption("Vorschau mit Beispieltiteln. Nach dem Erstellen siehst du hier die echten Folien.")

heruntergeladen = fertig and st.session_state.get("pp_heruntergeladen") == erg["name"]
with schritt_platz.container():
    st.html(schritte_html(2 if fertig else 1 if excel is not None else 0,
                          3 if heruntergeladen else 2 if fertig else 1 if excel is not None else 0))
