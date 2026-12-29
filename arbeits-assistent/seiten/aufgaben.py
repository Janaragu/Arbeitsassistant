"""
Seite «Was steht an» – alle offenen Aufgaben (Mails, MPT, eigene) übersichtlich pro PM oder nach Frist

Ansicht «Nach PM»: eine Spalte pro PM, darin quadratische Kacheln je Kategorie (Mails beantworten, Artikel
eröffnen, Preise, WEP, MPT …) – nur wo etwas offen ist. Die Zahl an der Ecke zeigt, wie viele Einträge es sind
(rot = etwas ist überfällig oder heute fällig). Klick auf die Kachel klappt die Einträge darunter auf.
Aufgaben ohne PM landen in «Ohne PM»; einmal zuordnen -> der Absender wird künftig automatisch zugeordnet.
"""

import base64
import datetime as dt
import html

import streamlit as st

import mail_quelle
import pendenzen
import zustaendigkeit
from seiten import details, stil

GRUPPEN_ART = {"Überfällig": "fehler", "Heute": "fehler", "Morgen": "warnung", "Diese Woche": "warnung",
               "Nächste Woche": "neutral", "Später": "neutral", "Ohne Frist": "neutral"}
QUELLE_ICON = {"mail": "mail", "mpt": "campaign", "manuell": "edit_note"}
WOCHENTAG = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
OHNE_PM = "Ohne PM"
AUTOMATISCH = "Automatisch"
PM_FARBEN = ("#FF8A94", "#8FB0FF", "#F5B56B", "#6EE7A0", "#C4B5FD", "#7DD3FC", "#F9A8D4")
FRIST_FARBE = {"Überfällig": "#FF8A94", "Heute": "#FF8A94", "Morgen": "#FBBF24", "Diese Woche": "#FBBF24",
               "Nächste Woche": "#A9AEB8", "Später": "#A9AEB8", "Ohne Frist": "#A9AEB8"}
# Strich-Icons der Kacheln (24er Raster); unbekannte Kacheln (künftige Tools) bekommen das Raster-Icon
KACHEL_SVG = {
    "Mails beantworten": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "Artikel eröffnen": '<path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/>',
    "Preise einlesen / ändern": '<path d="M20 12l-8 8-9-9V3h8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
    "WEP": '<path d="M3 7l9-4 9 4v10l-9 4-9-4z"/><path d="M12 9v4M12 16h.01"/>',
    "MPT": '<path d="M3 11l14-6v14L3 13z"/><path d="M7 13v5"/>',
    "Marketing / DayDeal": '<path d="M12 2l2.6 6.5L21 9l-5 4.5L17.5 21 12 17l-5.5 4L8 13.5 3 9l6.4-.5z"/>',
    "Reklamation": '<path d="M4 4v6h6"/><path d="M20 20a8 8 0 0 0-14-9.5L4 10"/>',
    "Bestellung": '<path d="M3 4h2l2.4 11h11l2-8H6.2"/><circle cx="9" cy="19" r="1.5"/><circle cx="17" cy="19" r="1.5"/>',
    "Präsentation": '<rect x="3" y="4" width="18" height="12" rx="1"/><path d="M8 20h8M12 16v4"/>',
    "Aufträge": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h3"/>',
    "Eigene": '<path d="M4 20h4l11-11-4-4L4 16z"/><path d="M14 6l4 4"/>',
}
KACHEL_KURZ = {"Preise einlesen / ändern": "Preise", "Marketing / DayDeal": "Marketing / DD"}   # passt in die Kachel
SVG_STANDARD = '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/>' \
               '<rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>'

KACHEL_CSS = """
[class*="st-key-kachel-"] { position: relative; aspect-ratio: 1 / 1; box-sizing: border-box;
  padding: 12px !important; gap: 0 !important; border-radius: 16px; background: rgba(255,255,255,0.07);
  border: 1px solid rgba(255,255,255,0.13); overflow: visible; transition: transform .15s ease, background .15s ease; }
[class*="st-key-kachel-"]:hover { transform: translateY(-2px); background: rgba(255,255,255,0.11); }
[class*="st-key-kachel-"] [data-testid="stElementContainer"], [class*="st-key-kachel-"] [data-testid="stButton"],
[class*="st-key-kachel-"] [data-testid="stHtml"], [class*="st-key-kachel-"] .stTooltipHoverTarget,
[class*="st-key-kachel-"] [data-testid="stTooltipHoverTarget"] { position: static !important; }
[class*="st-key-kachel-"] [data-testid="stElementContainer"]:has(.aa-k) { flex: 1 1 auto; height: 100%; }
[class*="st-key-kachel-"] [data-testid="stHtml"] { height: 100%; }
[class*="st-key-kachel-"] button { position: absolute !important; inset: 0; width: 100%; height: 100%;
  opacity: 0; z-index: 2; cursor: pointer; }
.aa-k { height: 100%; display: flex; flex-direction: column; justify-content: space-between; gap: 8px; }
.aa-k-icon { flex: none; width: 30px; height: 30px; border-radius: 10px; background: rgba(255,255,255,0.08);
  display: flex; align-items: center; justify-content: center; }
.aa-k-name { display: block; font-size: 13px; font-weight: 600; line-height: 1.25; color: #F2F3F5;
  overflow-wrap: anywhere; }
.aa-k-frist { display: block; font-size: 12px; margin-top: 2px; }
.aa-k-zahl { position: absolute; top: -9px; right: -9px; min-width: 24px; height: 24px; padding: 0 7px;
  box-sizing: border-box; border-radius: 999px; font-size: 13px; font-weight: 700; display: flex;
  align-items: center; justify-content: center; box-shadow: 0 2px 8px rgba(0,0,0,0.45); z-index: 3; }
.aa-pm-kopf { display: flex; flex-direction: column; gap: 2px; margin-bottom: 16px; }
.aa-pm-name { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 700; color: #F2F3F5; }
.aa-pm-zahl { font-size: 12px; color: #A9AEB8; padding-left: 18px; }
.aa-pm-kat { font-size: 11px; color: #7E8591; padding-left: 18px; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
[class*="st-key-pmspalte-"] [data-testid="stHorizontalBlock"] { gap: 16px; }
[class*="st-key-pmspalte-"] [data-testid="stColumn"] { overflow: visible; }
"""

stil.kopf("Was steht an", "aufgaben", "Alle offenen Aufgaben aus Mails, MPT und eigenen Einträgen – pro PM oder nach Frist.")
details.css_laden()


# -----------------------------------------------------------------------------
#  PMs festlegen (einmalig)
# -----------------------------------------------------------------------------
def pm_formular(bisher):
    st.caption("Deine PMs, für die du arbeitest. Kurzformen/Mailnamen helfen bei der automatischen Zuordnung "
               "(z.B. «T. Muster, tmuster»).")
    eintraege = []
    for i in range(max(4, len(bisher) + 1)):
        alt = bisher[i] if i < len(bisher) else {"name": "", "kurz": []}
        c1, c2 = st.columns([2, 3])
        name = c1.text_input(f"PM {i + 1}", alt["name"], key=f"pm_name_{i}", placeholder="Vorname Nachname")
        kurz = c2.text_input(f"Kurzformen PM {i + 1}", ", ".join(alt.get("kurz", [])), key=f"pm_kurz_{i}",
                             placeholder="optional, mit Komma getrennt", label_visibility="visible")
        eintraege.append({"name": name, "kurz": kurz.split(",")})
    if st.button("PMs speichern", type="primary", icon=":material/save:"):
        pendenzen.pms_setzen(eintraege)
        st.toast("PMs gespeichert", icon=":material/group:")
        st.rerun()


pm_liste = pendenzen.pms()
if not pm_liste:
    with stil.karte("pm-einrichten"):
        st.subheader("Zuerst: deine PMs", anchor=False)
        pm_formular([])
    st.stop()
pm_namen = [p["name"] for p in pm_liste]

aufgaben = pendenzen.offene_aufgaben()
heute = dt.date.today()

# -----------------------------------------------------------------------------
#  Kopf: Kennzahlen, Ansicht, Filter, neue Aufgabe
# -----------------------------------------------------------------------------
zaehler = {g: sum(1 for a in aufgaben if a["gruppe"] == g) for g in pendenzen.GRUPPEN}
stil.kennzahlen([("Offen", len(aufgaben)), ("Überfällig", zaehler["Überfällig"]), ("Heute", zaehler["Heute"]),
                 ("Diese Woche", zaehler["Morgen"] + zaehler["Diese Woche"])])

c1, c2, c3 = st.columns([2, 3, 1], vertical_alignment="bottom")
ansicht = c1.segmented_control("Ansicht", ["Nach PM", "Nach Frist"], default="Nach PM") or "Nach PM"
quellen = c2.pills("Quelle", list(pendenzen.QUELLEN.values()), selection_mode="multi",
                   default=list(pendenzen.QUELLEN.values()))
with c3.popover("Neue Aufgabe", icon=":material/add:"):
    with st.form("neue_aufgabe", clear_on_submit=True, border=False):
        text = st.text_input("Aufgabe", placeholder="z.B. Muster an Kunde senden")
        pm = st.selectbox("PM", pm_namen + [OHNE_PM])
        frist = st.date_input("Frist", value=None, format="DD.MM.YYYY")
        bereich = st.selectbox("Kachel", (AUTOMATISCH,) + pendenzen.KACHELN,
                               help="Automatisch: aus Stichworten im Text (z.B. «Preis», «WEP», «Präsentation»)")
        if st.form_submit_button("Hinzufügen", type="primary") and text.strip():
            pendenzen.aufgabe_neu(text, frist.isoformat() if frist else None, None if pm == OHNE_PM else pm,
                                  bereich=None if bereich == AUTOMATISCH else bereich)
            st.rerun()

kuerzel = {v: k for k, v in pendenzen.QUELLEN.items()}
gewaehlt = {kuerzel[q] for q in (quellen or [])}
gefiltert = [a for a in aufgaben if a["quelle"] in gewaehlt]

if not aufgaben:
    stil.hinweis_leer("Keine offenen Aufgaben. Im Mail-Assistenten Mails einordnen oder MPT einlesen, "
                      "dann erscheinen sie hier.", icon="task_alt")


# -----------------------------------------------------------------------------
#  Eine Aufgabe (kompakte Karte)
# -----------------------------------------------------------------------------
def frist_text(a):
    if not a["frist"]:
        return "ohne Frist"
    tag = dt.date.fromisoformat(a["frist"][:10])
    if a["gruppe"] in ("Heute", "Morgen"):
        return a["gruppe"]
    text = f"{WOCHENTAG[tag.weekday()]} {tag:%d.%m.}"
    if a["gruppe"] == "Überfällig":
        return f"Überfällig {tag:%d.%m.}"
    return text


def karte(a, mit_pm=False):
    with stil.karte(f"aufgabe-{a['id']}"):
        st.markdown(f"**{a['text']}**")
        eintraege = [(frist_text(a), GRUPPEN_ART[a["gruppe"]], "event"),
                     (pendenzen.QUELLEN.get(a["quelle"], "Mail"), "neutral", QUELLE_ICON.get(a["quelle"], "mail"))]
        if a.get("prio") == "hoch":
            eintraege.append(("hoch", "fehler", "flag"))
        if mit_pm:
            eintraege.append((a["pm"] or OHNE_PM, "akzent" if a["pm"] else "warnung", "person"))
        stil.badges(eintraege)
        herkunft = a.get("betreff") or ""
        wer = a.get("auftraggeber") or a.get("absender") or ""
        ist_mail = a["quelle"] == "mail" and details.ist_outlook_mail(a.get("mail_id"))
        if a.get("mail_id") and herkunft:
            # Die Mail dazu: ganze Zeile anklickbar -> Detailfenster mit «In Outlook öffnen» / «Zur Mail»
            daten = {"art": "mail", "mail_id": a["mail_id"], "betreff": a.get("betreff"),
                     "absender": a.get("absender"), "datum": a.get("datum"), "kategorie": a.get("kategorie"),
                     "store_id": a.get("store_id"), "pm": a.get("pm")}
            details.klick_zeile(f"auf{a['id']}", f"✉  {herkunft}", html.escape(wer), None, daten)
        elif wer:
            st.caption(wer)

        optionen = pm_namen + [OHNE_PM]
        aktuell = a["pm"] if a["pm"] in pm_namen else OHNE_PM

        def pm_wahl(ort, schluessel):
            neu = ort.selectbox("PM zuordnen", optionen, index=optionen.index(aktuell), key=schluessel)
            if neu != aktuell:
                pendenzen.aufgabe_pm_setzen(a["id"], None if neu == OHNE_PM else neu,
                                            lernen_von=a.get("absender") if a["quelle"] == "mail" else None)
                if a["quelle"] == "mail" and a.get("absender") and neu != OHNE_PM:
                    st.toast(f"Gemerkt: Mails von {a['absender']} gehören zu {neu}", icon=":material/school:")
                st.rerun()

        if aktuell == OHNE_PM:                       # Zuordnung gut sichtbar anbieten
            pm_wahl(st, f"pm_{a['id']}")
        links, mitte, rechts, _ = st.columns([1, 1, 1, 1], vertical_alignment="center")
        if links.button(":material/check:", key=f"erledigt_{a['id']}", help="Erledigt"):
            pendenzen.aufgabe_erledigt(a["id"])
            st.toast("Erledigt", icon=":material/task_alt:")
            st.rerun()
        if ist_mail and mitte.button(":material/open_in_new:", key=f"mail_{a['id']}", help="Mail in Outlook öffnen"):
            try:
                datum = dt.datetime.fromisoformat(a["datum"]) if a.get("datum") else None
                mail_quelle.outlook().oeffnen(a["mail_id"], a.get("store_id") or "", a.get("betreff"), datum)
            except Exception as fehler:  # noqa: BLE001
                st.error(f"Mail nicht gefunden: {fehler}", icon=":material/error:")
        with rechts.popover(":material/more_horiz:", help="PM ändern, Kachel ändern, löschen"):
            if aktuell != OHNE_PM:
                pm_wahl(st, f"pm_mehr_{a['id']}")
            kacheln = list(pendenzen.KACHELN) + ([a["kachel"]] if a["kachel"] not in pendenzen.KACHELN else [])
            neu_k = st.selectbox("Kachel", kacheln, index=kacheln.index(a["kachel"]), key=f"kachel_wahl_{a['id']}")
            if neu_k != a["kachel"]:
                pendenzen.aufgabe_bereich_setzen(a["id"], neu_k)
                st.rerun()
            if st.button("Löschen", key=f"loeschen_{a['id']}", icon=":material/delete:"):
                pendenzen.aufgabe_loeschen(a["id"])
                st.rerun()


def sortiert(liste):
    return sorted(liste, key=lambda a: (pendenzen.GRUPPEN.index(a["gruppe"]), a["frist"] or "9999",
                                        pendenzen.PRIO_RANG.get(a["prio"], 1)))


# -----------------------------------------------------------------------------
#  Ansichten
# -----------------------------------------------------------------------------
def dringlichkeit(liste):
    return min(pendenzen.GRUPPEN.index(a["gruppe"]) for a in liste)


def svg_bild(pfade, farbe):
    """Streamlit filtert <svg> in st.html heraus – darum als Bild (data-URI), bleibt lokal."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="19" height="19" viewBox="0 0 24 24" fill="none" '
           f'stroke="{farbe}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{pfade}</svg>')
    return f'<img src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}" width="19" height="19" alt="">'


def kachel_html(name, liste, farbe):
    """Inhalt einer Kachel: Icon, Name, nächste Frist und die Anzahl als Zahl an der Ecke."""
    erste = sortiert(liste)[0]
    dringend = any(a["gruppe"] in ("Überfällig", "Heute") for a in liste)
    zahl_stil = "background:#FF5A6A;color:#FFFFFF" if dringend else "background:#FFFFFF;color:#0B0D12"
    svg = KACHEL_SVG.get(name, SVG_STANDARD)
    frist = frist_text(erste) if erste["frist"] else "ohne Frist"
    return (f'<div class="aa-k"><span class="aa-k-zahl" style="{zahl_stil}" aria-label="{len(liste)} offen">'
            f'{len(liste)}</span>'
            f'<span class="aa-k-icon">{svg_bild(svg, farbe)}</span>'
            f'<span><span class="aa-k-name" title="{html.escape(name)}">{html.escape(KACHEL_KURZ.get(name, name))}</span>'
            f'<span class="aa-k-frist" style="color:{FRIST_FARBE[erste["gruppe"]]}">{html.escape(frist)}</span>'
            f'</span></div>')


def pm_spalte(i, name, liste, farbe):
    offen_key = f"kachel_offen_{name}"
    with st.container(key=f"pmspalte-{i}"):
        dringend = sum(1 for a in liste if a["gruppe"] in ("Überfällig", "Heute"))
        zusatz = f' · <span style="color:#FF8A94">{dringend} dringend</span>' if dringend else ""
        st.html(f'<div class="aa-pm-kopf"><span class="aa-pm-name"><span class="aa-punkt" '
                f'style="background:{farbe}"></span>{html.escape(name)}</span>'
                f'<span class="aa-pm-zahl">{len(liste)} offen{zusatz}</span>'
                + (f'<span class="aa-pm-kat" title="{html.escape(", ".join(PM_KATEGORIEN[name]))}">'
                   f'{html.escape(" · ".join(PM_KATEGORIEN[name][:3]))}</span>' if PM_KATEGORIEN.get(name) else "")
                + '</div>')
        if not liste:
            st.caption("Nichts offen.")
            return
        gruppen = {}
        for a in liste:
            gruppen.setdefault(a["kachel"], []).append(a)
        reihenfolge = sorted(gruppen, key=lambda k: (dringlichkeit(gruppen[k]),
                                                     pendenzen.KACHELN.index(k) if k in pendenzen.KACHELN else 99))
        offen = st.session_state.get(offen_key)
        if offen not in gruppen:
            offen = None
        for start in range(0, len(reihenfolge), 2):
            for spalte, k in zip(st.columns(2), reihenfolge[start:start + 2]):
                j = list(pendenzen.KACHELN).index(k) if k in pendenzen.KACHELN else 90 + reihenfolge.index(k)
                with spalte, st.container(key=f"kachel-{'auf-' if k == offen else ''}p{i}-k{j}"):
                    st.html(kachel_html(k, gruppen[k], farbe))
                    if st.button(f"{k} ({len(gruppen[k])})", key=f"kachel_klick_{i}_{j}",
                                 help="Einträge zeigen" if k != offen else "Zuklappen"):
                        st.session_state[offen_key] = None if k == offen else k
                        st.rerun()
        if offen:
            eintraege = sortiert(gruppen[offen])
            st.html(f'<div style="font-size:12px;font-weight:700;color:{farbe};text-transform:uppercase;'
                    f'letter-spacing:.06em;margin-top:10px">{html.escape(offen)} · {len(eintraege)}</div>')
            for a in eintraege:
                karte(a)


PM_KATEGORIEN = {pm: [k for k, _ in kats] for pm, kats in zustaendigkeit.kategorien_pro_pm().items()}

if ansicht == "Nach PM":
    css = KACHEL_CSS + "".join(
        f'[class*="st-key-kachel-auf-p{i}-"] {{ box-shadow: inset 0 0 0 1.5px {PM_FARBEN[i % len(PM_FARBEN)]}; '
        f'background: rgba(255,255,255,0.12); }}\n' for i in range(len(pm_namen) + 1))
    st.html(f"<style>{css}</style>")
    ohne = [a for a in gefiltert if not a["pm"]]
    for spalte, (i, name) in zip(st.columns(len(pm_namen), gap="medium"), enumerate(pm_namen)):
        with spalte:
            pm_spalte(i, name, [a for a in gefiltert if a["pm"] == name], PM_FARBEN[i % len(PM_FARBEN)])
    if ohne:
        st.write("")
        links, _ = st.columns([1, 3 if len(pm_namen) >= 4 else 1])
        with links:
            pm_spalte(len(pm_namen), OHNE_PM, ohne, "#A9AEB8")
            st.caption("Einmal einem PM zuordnen – Mails desselben Absenders kommen danach automatisch dorthin.")
else:
    for g in pendenzen.GRUPPEN:
        liste = sortiert([a for a in gefiltert if a["gruppe"] == g])
        if not liste:
            continue
        st.subheader(f"{g} · {len(liste)}", anchor=False)
        for spalte, a in zip(st.columns(3) * ((len(liste) + 2) // 3), liste):
            with spalte:
                karte(a, mit_pm=True)

# -----------------------------------------------------------------------------
#  Unten: PMs verwalten, Export
# -----------------------------------------------------------------------------
st.divider()
u1, u2 = st.columns(2)
with u1.expander("PMs verwalten", icon=":material/group:"):
    pm_formular(pm_liste)
with u2.expander("Export für die Pendenzen-App", icon=":material/download:"):
    e1, e2 = st.columns(2)
    e1.download_button("JSON", pendenzen.export_json(gefiltert), file_name="aufgaben.json",
                       mime="application/json", icon=":material/data_object:")
    e2.download_button("CSV", pendenzen.export_csv(gefiltert), file_name="aufgaben.csv",
                       mime="text/csv", icon=":material/table:")


# -----------------------------------------------------------------------------
#  Zuständigkeiten: welcher PM betreut welche Hersteller und Kategorien (eigene Liste, nur lokal)
# -----------------------------------------------------------------------------
n_zust = zustaendigkeit.anzahl()
with st.expander(f"Zuständigkeiten – Hersteller & Kategorien pro PM ({n_zust} Einträge)" if n_zust else
                 "Zuständigkeiten – Hersteller & Kategorien pro PM", icon=":material/account_tree:",
                 expanded=bool(n_zust and zustaendigkeit.unbekannte_kuerzel())):   # offen, bis alle Kürzel zugeordnet sind
    st.caption("Deine Liste mit den Spalten Code | PM (Kürzel) | HerstellerID | Artikel | Hersteller | "
               "Shop Bezeichnung | Kategorie. Damit kommen Mails eines Herstellers automatisch zum richtigen PM. "
               "Die Liste bleibt auf diesem Laptop.")
    if n_zust:
        uebersicht = zustaendigkeit.uebersicht()
        st.dataframe([{"Kürzel": u["kuerzel"], "PM": u["pm"] or "– nicht zugeordnet –", "Hersteller": u["hersteller"],
                       "Artikel": u["artikel"], "Kategorien": ", ".join(u["kategorien"][:5])} for u in uebersicht],
                     hide_index=True, width="stretch")
        offen = zustaendigkeit.unbekannte_kuerzel()
        if offen:
            st.warning("Diese Kürzel kennt das Tool noch nicht. Wähle, zu welchem PM sie gehören "
                       "(wird bei «PMs verwalten» als Kurzform gespeichert):", icon=":material/help:")
            for k in offen:
                k1, k2 = st.columns([1, 3], vertical_alignment="bottom")
                k1.markdown(f"**{html.escape(k)}**")
                wahl = k2.selectbox(f"PM für {k}", pm_namen, index=None, placeholder="PM wählen …",
                                    key=f"kuerzel_{k}", label_visibility="collapsed")
                if wahl:
                    zustaendigkeit.kuerzel_zuordnen(k, wahl)
                    st.rerun()
        with st.popover("Zuordnung testen", icon=":material/science:"):
            probe = st.text_input("Absender, Mail-Adresse oder Betreff",
                                  placeholder="z.B. info@hersteller.ch oder «Preisliste Hersteller 2027»")
            if probe:
                pm_probe, hersteller_probe = zustaendigkeit.pm_fuer_text(probe)
                st.markdown(f"→ **{pm_probe}** (Hersteller {hersteller_probe})" if pm_probe else
                            "Kein Hersteller aus deiner Liste erkannt.")

    datei = st.file_uploader("Liste hochladen (Excel, CSV oder PDF)", type=["xlsx", "xls", "csv", "pdf"], key="zust_datei")
    if datei:
        try:
            gelesen = zustaendigkeit.lesen(datei.getvalue(), datei.name)
        except Exception as fehler:  # noqa: BLE001 – kaputte Dateien verständlich melden
            st.error(f"Liste nicht lesbar: {fehler}", icon=":material/error:")
            gelesen = None
        if gelesen:
            if gelesen["fehlende_spalten"]:
                st.error("Diese Spalten fehlen: " + ", ".join(gelesen["fehlende_spalten"])
                         + ". Erkannt: " + ", ".join(gelesen["erkannte_spalten"].values()), icon=":material/error:")
            else:
                unbekannt = zustaendigkeit.unbekannte_kuerzel(gelesen["zeilen"])
                st.success(f"{len(gelesen['zeilen'])} Zeilen erkannt · Spalten: "
                           + ", ".join(gelesen["erkannte_spalten"].values())
                           + (f" · {len(unbekannt)} Kürzel danach noch zuordnen" if unbekannt else ""),
                           icon=":material/check_circle:")
                if st.button("Liste übernehmen" + (" (ersetzt die bisherige)" if n_zust else ""), type="primary",
                             icon=":material/upload:"):
                    zustaendigkeit.speichern(gelesen["zeilen"])
                    st.toast("Zuständigkeiten gespeichert", icon=":material/account_tree:")
                    st.rerun()
    if n_zust and st.button("Liste löschen", icon=":material/delete:"):
        zustaendigkeit.loeschen()
        st.rerun()
