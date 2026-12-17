"""
stil.py – gemeinsames Aussehen aller Seiten, Design «Glas dunkel»

Fast schwarzer Grund mit farbigen Lichtflächen (Rot, Blau, Violett), darüber halbtransparente
Glaskarten mit Unschärfe. Alles lokal: CSS hier im Modul, Icons als eingebaute Material-Icons
bzw. kleine Inline-SVGs, Schrift Manrope (lokal in static/fonts, Ersatz Segoe UI). Keine CDNs, keine Google Fonts.

Glaskarten: stil.karte() – ein Streamlit-Container mit Schlüssel «glas…», den das CSS erkennt.
"""

import base64
import html

import streamlit as st

# Icons an einem Ort, damit Navigation, Kacheln und Seitenköpfe gleich aussehen
ICONS = {
    "uebersicht": ":material/home:",
    "preislisten": ":material/table_view:",
    "jahresgespraech": ":material/slideshow:",
    "vergleich": ":material/difference:",
    "mail": ":material/mail:",
    "aufgaben": ":material/checklist:",
    "artikel": ":material/inventory_2:",
    "gelerntes": ":material/psychology:",
    "wissen": ":material/menu_book:",
    "benachrichtigung": ":material/notifications:",
}

# Kleine Strich-Icons für die Werkzeug-Kacheln (wie in der Design-Vorlage)
SVG = {
    "preislisten": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
    "vergleich": '<path d="M7 4v16M3 8l4-4 4 4M17 20V4M13 16l4 4 4-4"/>',
    "jahresgespraech": '<rect x="3" y="4" width="18" height="12" rx="1"/><path d="M8 20h8M12 16v4"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "artikel": '<path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/>',
    "aufgaben": '<path d="M10 6h10M10 12h10M10 18h10"/><path d="M3.5 6l1.5 1.5L7.5 5M3.5 12l1.5 1.5 2.5-2.5'
                'M3.5 18l1.5 1.5 2.5-2.5"/>',
    "gelerntes": '<path d="M22 10L12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 2 9 2 12 0v-5"/>',
    "wissen": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 21V5M8 7h7M8 11h5"/>',
    "uhr": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "ki": '<rect x="5" y="7" width="14" height="12" rx="3"/><path d="M12 3v4M9 12h.01M15 12h.01M9 16h6"/>',
}
# Akzentfarben der Kacheln: (Hintergrund, Strich)
FARBEN = {
    "rot": ("rgba(255,90,106,0.16)", "#FF8A94"), "blau": ("rgba(143,176,255,0.16)", "#A8C1FF"),
    "orange": ("rgba(245,181,107,0.16)", "#F5B56B"), "gruen": ("rgba(110,231,160,0.16)", "#6EE7A0"),
    "violett": ("rgba(196,181,253,0.16)", "#C4B5FD"), "grau": ("rgba(255,255,255,0.08)", "#C9CDD4"),
}
PUNKT = {"rot": "#F87171", "orange": "#FBBF24", "gruen": "#4ADE80", "grau": "#6B7280", "blau": "#8FB0FF"}

# Stil A «Glas» (Design S1): Milchglas mit heller Lichtkante oben, Hintergrund schimmert durch
# Upload-Symbol als Base64 (Streamlit filtert SVG-Text aus st.html, auch innerhalb von <style>)
UPLOAD_SVG = "data:image/svg+xml;base64," + base64.b64encode(
    b"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2' "
    b"stroke-linecap='round' stroke-linejoin='round'><path d='M12 16V4M7 9l5-5 5 5'/>"
    b"<path d='M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3'/></svg>").decode()

GLAS = ("background: rgba(255,255,255,0.07) !important;"
        "backdrop-filter: blur(22px) saturate(160%); -webkit-backdrop-filter: blur(22px) saturate(160%);"
        "border: 1px solid rgba(255,255,255,0.16) !important; border-radius: 20px !important;"
        "box-shadow: inset 0 1px 0 rgba(255,255,255,0.18), 0 10px 30px rgba(0,0,0,0.35);")

CSS = f"""
/* ---------- Grund mit Lichtflächen ---------- */
.stApp {{
  background-color: #0B0D12;
  background-image:
    radial-gradient(520px circle at 4% 0%, rgba(8,145,178,0.30), transparent 70%),
    radial-gradient(480px circle at 100% 38%, rgba(43,79,214,0.36), transparent 70%),
    radial-gradient(420px circle at 45% 105%, rgba(124,58,237,0.28), transparent 70%);
  background-attachment: fixed;
}}
[data-testid="stMainBlockContainer"] {{ max-width: 1200px; padding-top: 2.5rem; padding-bottom: 3rem; }}
.stApp, .stApp p, .stApp li, .stApp label {{ letter-spacing: 0; }}
h1 {{ letter-spacing: -0.02em; }}
[data-testid="stCaptionContainer"], .stApp small {{ color: #A9AEB8 !important; }}

/* ---------- Kopfzeile: unsichtbar (Menü ist links) ---------- */
[data-testid="stHeader"] {{ background: transparent !important; }}
[data-testid="stTopNavLink"], [data-testid="stTopNavSection"] > div {{
  border-radius: 999px !important; padding: 6px 14px !important;
}}
[data-testid="stTopNavLink"]:hover {{ background: rgba(255,255,255,0.10) !important; }}
[data-testid="stTopNavPopoverBody"], [data-testid="stPopoverBody"], [data-testid="stToast"] {{ {GLAS} }}

/* ---------- Seitenleiste ---------- */
[data-testid="stSidebar"] {{
  background: rgba(14,16,22,0.72) !important;
  backdrop-filter: blur(20px) saturate(160%); -webkit-backdrop-filter: blur(20px) saturate(160%);
  border-right: 1px solid rgba(255,255,255,0.08);
}}

/* ---------- Glaskarten ---------- */
[class*="st-key-glas"] {{ {GLAS} padding: 20px; }}
[data-testid="stMetric"] {{ {GLAS} padding: 16px 18px !important; }}
[data-testid="stMetricLabel"] {{ color: #A9AEB8 !important; }}
[data-testid="stExpander"] details {{ {GLAS} }}
[data-testid="stExpander"] summary:hover {{ background: rgba(255,255,255,0.04); border-radius: 18px; }}
/* ---------- Ablage-Fläche (Drag & Drop) – überall gleich ---------- */
[data-testid="stFileUploader"] > label p {{ font-size: 16px !important; font-weight: 600 !important; color: #F2F3F5 !important; }}
[data-testid="stFileUploaderDropzone"] {{
  min-height: 190px; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 12px; text-align: center; cursor: pointer; padding: 22px 16px !important;
  border: 2px dashed rgba(34,211,238,0.40) !important; border-radius: 20px !important;
  background: radial-gradient(ellipse at 50% 0%, rgba(34,211,238,0.12), rgba(255,255,255,0.03) 70%) !important;
  transition: border-color .2s ease, box-shadow .2s ease, transform .2s ease;
}}
[data-testid="stFileUploaderDropzone"]:hover {{
  border-color: #67E8F9 !important; transform: translateY(-1px);
  box-shadow: 0 0 0 4px rgba(34,211,238,0.12), 0 0 40px rgba(34,211,238,0.18);
}}
[data-testid="stFileUploaderDropzone"]::before {{
  content: ""; order: 0; width: 58px; height: 58px; border-radius: 18px; flex: none;
  background: url("{UPLOAD_SVG}") center / 30px no-repeat, linear-gradient(135deg, #22D3EE, #1D4ED8);
  box-shadow: 0 8px 24px rgba(34,211,238,0.30), inset 0 1px 0 rgba(255,255,255,0.35);
}}
[data-testid="stFileUploaderDropzone"]::after {{
  content: "Hierher ziehen\\A oder klicken und auswählen"; order: 1; white-space: pre-line;
  font-size: 17px; font-weight: 700; color: #F5F6F8; line-height: 1.45;
}}
[data-testid="stFileUploaderDropzone"] > * {{ order: 3; }}
[data-testid="stFileUploaderDropzoneInstructions"] {{ opacity: .7; }}
[data-testid="stFileUploaderFile"] {{ background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12);
  border-radius: 12px; padding: 6px 10px; }}

/* ---------- Schritt-Anzeige ---------- */
.aa-schritte {{ display: flex; align-items: center; margin: 4px 0 14px; }}
.aa-schritt {{ display: flex; align-items: center; gap: 10px; font-size: 16px; font-weight: 600; color: #8A91A0; white-space: nowrap; }}
.aa-kreis {{ width: 34px; height: 34px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  font-weight: 700; border: 2px solid rgba(255,255,255,0.18); color: #B4BAC4; flex: none; }}
.aa-schritt.aktiv {{ color: #F5F6F8; }}
.aa-schritt.aktiv .aa-kreis {{ border-color: #22D3EE; color: #67E8F9; box-shadow: 0 0 0 5px rgba(34,211,238,0.14); }}
.aa-schritt.fertig {{ color: #D3D7DE; }}
.aa-schritt.fertig .aa-kreis {{ background: #22D3EE; border-color: #22D3EE; color: #0B0D12; }}
.aa-linie {{ flex: 1; height: 2px; min-width: 30px; margin: 0 14px; background: rgba(255,255,255,0.14); border-radius: 2px; }}
.aa-linie.fertig {{ background: linear-gradient(90deg, #22D3EE, #1D4ED8); }}
[data-testid="stDataFrame"] {{ border-radius: 12px; overflow: hidden; border: 1px solid rgba(255,255,255,0.10); }}
[data-testid="stAlert"] > div {{ border-radius: 14px; backdrop-filter: blur(12px); }}

/* Werkzeug-Kacheln: ganze Karte klickbar, leichtes Anheben beim Darüberfahren */
[class*="st-key-glas-kachel"] {{ position: relative; transition: transform .15s ease, border-color .15s ease;
                                min-height: 192px !important; }}
[class*="st-key-glas"] h3 {{ font-size: 18px !important; font-weight: 600 !important; padding-top: 0 !important; }}
.aa-rechts {{ display: flex; justify-content: flex-end; }}
[class*="st-key-glas-kachel"]:hover {{ transform: translateY(-2px); border-color: rgba(255,255,255,0.28) !important; }}
[class*="st-key-glas-kachel"] [data-testid="stPageLink"] a::after {{ content: ""; position: absolute; inset: 0; }}
[class*="st-key-glas-kachel"] [data-testid="stPageLink"] p {{ color: #FF8A94; font-weight: 600; font-size: 13px; }}

/* ---------- Eingaben und Knöpfe ---------- */
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"], [data-testid="stTextAreaRootElement"],
[data-baseweb="select"] > div {{
  background: rgba(255,255,255,0.05) !important; border-color: rgba(255,255,255,0.14) !important;
}}
[data-testid="stBaseButton-primary"] {{
  background: linear-gradient(135deg, #0891B2, #1D4ED8) !important; color: #FFFFFF !important; border: none !important;
  box-shadow: 0 4px 18px rgba(34,211,238,0.35); font-weight: 600 !important;
}}
[data-testid="stBaseButton-primary"]:hover {{ background: linear-gradient(135deg, #06B6D4, #2563EB) !important; }}
/* Menü links: gross und gut lesbar */
[data-testid="stSidebarNav"] a span {{ font-size: 16px !important; }}
[data-testid="stSidebarNav"] a {{ padding-top: 6px !important; padding-bottom: 6px !important; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: rgba(34,211,238,0.12) !important;
  box-shadow: inset 4px 0 0 #22D3EE; }}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ color: #67E8F9 !important; font-weight: 600 !important; }}
[data-testid="stNavSectionHeader"] {{ font-size: 13px !important; letter-spacing: .06em; text-transform: uppercase; }}
/* Menü: jedes Werkzeug mit eigenem, farbigem Symbol in einem Feld */
[data-testid="stSidebarNavLink"] {{ gap: 10px !important; align-items: center !important; padding-left: 9px !important; padding-right: 6px !important;
  border-radius: 12px !important; }}
/* Streamlit gibt dem Symbol nur 16 px – das Feld ist 36 px breit, sonst ragt es links heraus */
[data-testid="stSidebarNavLink"] span:has(> [data-testid="stIconMaterial"]),
[data-testid="stSidebarNavLink"] span:has(> span > [data-testid="stIconMaterial"]) {{
  width: 36px !important; min-width: 36px !important; height: 36px !important; flex: none !important;
  display: inline-flex !important; align-items: center; justify-content: center; }}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {{
  width: 36px; height: 36px; min-width: 36px; margin: 0 !important; border-radius: 10px; display: inline-flex !important;
  align-items: center; justify-content: center; font-size: 22px !important;
  color: #67E8F9 !important; background: rgba(34,211,238,0.13) !important; }}
[data-testid="stSidebarNavLink"][href$="/mail"] [data-testid="stIconMaterial"] {{ color: #7FA8FF !important; background: #7FA8FF22 !important; }}
[data-testid="stSidebarNavLink"][href$="/aufgaben"] [data-testid="stIconMaterial"] {{ color: #67E8F9 !important; background: #67E8F922 !important; }}
[data-testid="stSidebarNavLink"][href$="/preislisten"] [data-testid="stIconMaterial"] {{ color: #F5B56B !important; background: #F5B56B22 !important; }}
[data-testid="stSidebarNavLink"][href$="/vergleich"] [data-testid="stIconMaterial"] {{ color: #FBBF24 !important; background: #FBBF2422 !important; }}
[data-testid="stSidebarNavLink"][href$="/artikel"] [data-testid="stIconMaterial"] {{ color: #A8C1FF !important; background: #A8C1FF22 !important; }}
[data-testid="stSidebarNavLink"][href$="/jahresgespraech"] [data-testid="stIconMaterial"] {{ color: #C4B5FD !important; background: #C4B5FD22 !important; }}
[data-testid="stSidebarNavLink"][href$="/wissen"] [data-testid="stIconMaterial"] {{ color: #4ADE80 !important; background: #4ADE8022 !important; }}
[data-testid="stSidebarNavLink"][href$="/gelerntes"] [data-testid="stIconMaterial"] {{ color: #B4BAC4 !important; background: #B4BAC422 !important; }}
[data-testid="stBaseButton-secondary"] {{
  background: rgba(255,255,255,0.06) !important; border: 1px solid rgba(255,255,255,0.16) !important;
}}
[data-testid="stBaseButton-secondary"]:hover {{ background: rgba(255,255,255,0.12) !important; }}
[data-testid="stTabs"] [role="tablist"] {{ gap: 4px; }}

/* ---------- eigene Bausteine (HTML) ---------- */
.aa-icon {{ width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center;
           justify-content: center; margin-bottom: 4px; }}
.aa-kachel-titel {{ font-size: 16px; font-weight: 600; color: #F2F3F5; margin: 6px 0 2px; }}
.aa-kachel-text {{ font-size: 13px; color: #A9AEB8; line-height: 1.45; }}
.aa-zeile {{ display: flex; align-items: center; gap: 14px; background: rgba(255,255,255,0.05);
            border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; padding: 12px 14px; margin-bottom: 10px; }}
.aa-punkt {{ width: 10px; height: 10px; border-radius: 50%; flex: none; }}
.aa-zeile-text {{ flex: 1; min-width: 0; }}
.aa-zeile-titel {{ font-size: 15px; font-weight: 500; color: #F2F3F5; }}
.aa-zeile-sub {{ font-size: 13px; color: #A9AEB8; }}
.aa-meldung {{ border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; padding: 14px; font-size: 14px;
              line-height: 1.45; margin-bottom: 10px; background: rgba(255,255,255,0.05); }}
.aa-meldung-titel {{ font-weight: 600; }}
.aa-meldung-text {{ color: #A9AEB8; }}
.aa-pill {{ display: inline-flex; align-items: center; gap: 8px; font-size: 13px; border-radius: 999px;
           padding: 6px 12px; font-weight: 600; }}
.aa-pill-punkt {{ width: 8px; height: 8px; border-radius: 50%; }}
.aa-gruss {{ font-size: 32px; font-weight: 700; letter-spacing: -0.02em; margin: 0; color: #F2F3F5; }}
.aa-gruss-sub {{ font-size: 16px; color: #A9AEB8; margin: 6px 0 0; }}
"""

SCHRITTE = ("Hochladen", "Prüfen", "Herunterladen")

# Badge-Farben: grau = neutral, grün = in Ordnung, orange = prüfen, rot = Fehler, primary = Akzent
_BADGE_ARTEN = {"neutral": "gray", "ok": "green", "warnung": "orange", "fehler": "red", "akzent": "primary"}


def einrichten():
    """Einmal pro Durchlauf (app.py): CSS laden und Kartenzähler zurücksetzen."""
    st.html(f"<style>{CSS}</style>")
    st.session_state["_karte_nr"] = 0


def karte(name=None):
    """Glaskarte als Container. Ohne Namen wird fortlaufend nummeriert (stabil pro Durchlauf)."""
    if name is None:
        st.session_state["_karte_nr"] = st.session_state.get("_karte_nr", 0) + 1
        name = str(st.session_state["_karte_nr"])
    return st.container(key=f"glas-{name}")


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


def pill(text, art="ok"):
    """Status-Pille wie «KI bereit» (HTML)."""
    farben = {"ok": ("rgba(74,222,128,0.12)", "rgba(74,222,128,0.3)", "#4ADE80", "#16A34A"),
              "warnung": ("rgba(251,191,36,0.12)", "rgba(251,191,36,0.3)", "#FBBF24", "#D97706"),
              "fehler": ("rgba(248,113,113,0.12)", "rgba(248,113,113,0.3)", "#F87171", "#DC2626")}
    grund, rand, schrift, punkt = farben.get(art, farben["ok"])
    return (f'<span class="aa-pill" style="background:{grund};border:1px solid {rand};color:{schrift}">'
            f'<span class="aa-pill-punkt" style="background:{punkt}"></span>{html.escape(text)}</span>')


def schritte(aktiv, erledigt=None):
    """Schritt-Anzeige «Hochladen → Prüfen → Herunterladen».

    aktiv: Index des aktuellen Schritts (0–2). erledigt: Anzahl abgeschlossener Schritte
    (Standard: alle vor dem aktiven)."""
    erledigt = aktiv if erledigt is None else erledigt
    st.html(schritte_html(aktiv, erledigt))


def schritte_html(aktiv, erledigt, namen=SCHRITTE):
    """Kreise mit Linien dazwischen: erledigt = Haken, aktiv = leuchtender Ring."""
    teile = []
    for i, name in enumerate(namen):
        art = "fertig" if i < erledigt else "aktiv" if i == aktiv else ""
        if i:
            teile.append(f'<span class="aa-linie{" fertig" if i <= erledigt else ""}"></span>')
        teile.append(f'<span class="aa-schritt {art}"><span class="aa-kreis">{"✓" if i < erledigt else i + 1}</span>'
                     f'{name}</span>')
    return f'<div class="aa-schritte">{"".join(teile)}</div>'


def kennzahlen(werte):
    """Kennzahlen als Glaskarten in einer Reihe: [(titel, wert, hilfe), …]"""
    spalten = st.columns(len(werte))
    for spalte, (titel, wert, *rest) in zip(spalten, werte):
        spalte.metric(titel, wert, help=rest[0] if rest else None)


def icon_html(name, farbe="rot"):
    """Farbiges Quadrat mit Strich-Icon. Das SVG wird als Bild (data-URI) eingebunden, weil Streamlit
    SVG-Elemente in st.html herausfiltert; es bleibt lokal, nichts wird nachgeladen."""
    grund, strich = FARBEN.get(farbe, FARBEN["grau"])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" '
           f'stroke="{strich}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
           f'{SVG.get(name, SVG["ki"])}</svg>')
    daten = base64.b64encode(svg.encode()).decode()
    return (f'<div class="aa-icon" style="background:{grund}">'
            f'<img src="data:image/svg+xml;base64,{daten}" width="22" height="22" alt=""></div>')


def kachel(titel, icon, text, seite=None, status=None, geplant=False, farbe="rot"):
    """Werkzeug-Karte: farbiges Icon, Titel, Text; die ganze Karte ist klickbar."""
    with karte(f"kachel-{icon}"):
        st.html(f'{icon_html(icon, farbe)}<div class="aa-kachel-titel">{html.escape(titel)}</div>'
                f'<div class="aa-kachel-text">{html.escape(text)}</div>')
        if geplant:
            badges([("Geplant", "neutral", "schedule")])
        elif status:
            badges(status)
        if seite is not None and not geplant:
            st.page_link(seite, label="Öffnen", icon=":material/arrow_forward:")


def zeilen_html(eintraege):
    """Liste wie «Was steht an»: [(titel, untertitel, punktfarbe)]"""
    return "".join(
        f'<div class="aa-zeile"><span class="aa-punkt" style="background:{PUNKT.get(f, f)}"></span>'
        f'<div class="aa-zeile-text"><div class="aa-zeile-titel">{html.escape(t)}</div>'
        f'<div class="aa-zeile-sub">{html.escape(u)}</div></div></div>' for t, u, f in eintraege)


def meldungen_html(eintraege):
    """Benachrichtigungs-Karten: [(titel, text, art)] mit art = warnung | neutral"""
    teile = []
    for titel, text, art in eintraege:
        grund = "rgba(245,158,11,0.14)" if art == "warnung" else "rgba(255,255,255,0.05)"
        farbe = "#FBBF24" if art == "warnung" else "#F2F3F5"
        teile.append(f'<div class="aa-meldung" style="background:{grund}"><div class="aa-meldung-titel" '
                     f'style="color:{farbe}">{html.escape(titel)}</div><div class="aa-meldung-text">'
                     f'{html.escape(text)}</div></div>')
    return "".join(teile)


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
    with karte():
        st.caption(f":material/{icon}: {text}")
