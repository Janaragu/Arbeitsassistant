"""
Seite «Mail-Assistent» – Mails aus Outlook (oder Dateien) einordnen, Aufgaben erkennen, Antwortentwürfe

Schnell: Mails erscheinen sofort (Regeln), die lokale KI ordnet danach im Hintergrund nur die Mails ein,
bei denen es sich lohnt. Jede Mail wird im Zusammenhang angeschaut: schon beantwortet/weitergeleitet
(auch vom Team)? frühere Nachrichten im selben Verlauf? Zwei Bereiche: Mein Postfach und Team-Postfach.
Klick auf den Betreff öffnet die Mail in Outlook.

Antworten werden nur als ENTWURF in Outlook gespeichert, nie gesendet.
Gespeichert wird nur Mail-ID, Betreff, Absender, Datum, Einordnung und Aufgaben – kein Mailtext.
"""

import hashlib
import json
import time
from pathlib import Path

import streamlit as st

import hintergrund
import ki
import lernen
import mail_arbeit
import mail_logik
import anhang
import assistent
import mail_quelle
import wissen
import pendenzen
from seiten import ki_leiste, stil

PRIO_ART = {"hoch": "fehler", "mittel": "warnung", "niedrig": "neutral"}
PRIO_RANG = {"hoch": 0, "mittel": 1, "niedrig": 2}
STATUS_RANG = {"offen": 0, "weitergeleitet": 1, "beantwortet": 2}
WER_RANG = {"ich": 0, "andere": 1, "erledigt": 2}


def _dran(m, e):
    """Muss ich bei diesem Verlauf etwas tun?"""
    return e.get("wer", "ich") == "ich" and e["kategorie"] != "Info" and m.status == "offen"
KEIN_TEAM = "— kein Team-Postfach —"
ANDERES = "Anderes Postfach (Adresse eingeben) …"
BEREICH_NAME = {"mein": "Mein Postfach", "team": "Team-Postfach", "dateien": "Dateien"}

stil.kopf("Mail-Assistent", "mail",
          "Mailverläufe im Zusammenhang einordnen (WEP, Artikeleröffnung, Kundenanfrage …, wer ist dran?), "
          "Aufgaben mit Fristen erkennen, "
          "Antwortentwürfe als Outlook-Entwurf anlegen (nie automatisch gesendet).")

zustand = st.session_state.setdefault("mail_v2", {"bereiche": {}, "einordnung": {}, "entwuerfe": {},
                                                  "auftrag": None, "uebernommen": set(), "dauer": {},
                                                  "lief": False, "team_name": ""})


def _schluessel(mail_id):
    return hashlib.md5(mail_id.encode()).hexdigest()[:12]


STIL_ICH = "Wie ich (meine gesendeten Mails)"
STIL_NEUTRAL = "Neutral"


def stil_optionen():
    return [STIL_ICH] + [f"Wie {p['name']} (seine/ihre Mails an mich)" for p in pendenzen.pms()] + [STIL_NEUTRAL]


def stil_texte(wahl, mail):
    """Echte Mails als Stil-Vorbild holen (im Seiten-Thread, liest Outlook). Rückgabe (texte, name).
    Es wird nichts gespeichert – die Texte gehen nur in diese eine Anfrage an die lokale KI."""
    if wahl == STIL_ICH and mail.quelle == "outlook":
        gesendet = [g for g in mail_quelle.outlook().gesendete(60) if not g["weiterleitung"]]
        nachname = (mail.absender or "").split()[-1].lower() if mail.absender else ""
        # zuerst Mails an dieselbe Person oder zum selben Thema, dann die neusten
        gesendet.sort(key=lambda g: (not (nachname and nachname in g["an"].lower()),
                                     g["thema"] != getattr(mail, "thema", None)))
        return [mail_quelle.gesendet_text(g) for g in gesendet[:8]], "ich"
    for p in pendenzen.pms():
        if wahl.startswith(f"Wie {p['name']} "):
            vom_pm = [x for liste in zustand["bereiche"].values() for x in liste
                      if x.id != mail.id and pendenzen._passt(x.absender, p)]
            return [x.text for x in vom_pm[:8]], p["name"]
    return [], ""


def _team_einstellung():
    try:
        return json.loads(lernen.wert("team_postfach") or "{}")
    except ValueError:
        return {}


# -----------------------------------------------------------------------------
#  Automatisch im Hintergrund
# -----------------------------------------------------------------------------
outlook_da = mail_quelle.outlook_vorhanden()
if outlook_da:
    hg = hintergrund.einstellungen()
    with stil.karte("mail-auto"):
        a1, a2 = st.columns([3, 2], vertical_alignment="center")
        an = a1.toggle("Mails automatisch prüfen", value=hg["an"],
                       help="Solange das Tool läuft, schaut der Assistent selbst in dein Postfach: neue Mails "
                            "einordnen, Anhänge lesen und zusammenfassen, Aufgaben anlegen. Bei dringenden Mails "
                            "kommt unten rechts eine Meldung. Gesendet wird nie etwas.")
        if an != hg["an"]:
            hg = hintergrund.einstellungen_setzen(an=an)
        if hg["an"]:
            stunden = {"jede Stunde": 60, "alle 2 Stunden": 120, "alle 3 Stunden": 180, "alle 4 Stunden": 240}
            aktuell = next((k for k, v in stunden.items() if v == hg["minuten"]), "alle 3 Stunden")
            b1, b2, b3 = st.columns([2, 3, 2], vertical_alignment="bottom")
            takt = b1.selectbox("Wie oft", list(stunden), index=list(stunden).index(aktuell))
            von, bis = b2.select_slider("Zwischen (Uhr)", options=list(range(6, 21)), value=(hg["von"], hg["bis"]))
            meldungen = b3.toggle("Meldung bei dringenden Mails", value=hg["meldungen"])
            if (stunden[takt], von, bis, meldungen) != (hg["minuten"], hg["von"], hg["bis"], hg["meldungen"]):
                hintergrund.einstellungen_setzen(minuten=stunden[takt], von=von, bis=bis, meldungen=meldungen)
            d = hintergrund.dienst()
            s1, s2 = st.columns([4, 1], vertical_alignment="center")
            s1.caption(hintergrund.status_text() or "")
            if s2.button("Jetzt prüfen", icon=":material/sync:", disabled=bool(d and d.laeuft)) and d:
                d.jetzt_pruefen()
                st.toast("Ich schaue jetzt nach – das läuft im Hintergrund.", icon=":material/sync:")
            if d and d.fehler:
                st.warning(f"Letzte Prüfung hat nicht geklappt: {d.fehler}", icon=":material/warning:")
            if d and d.neu:
                with st.expander(f"Zuletzt automatisch eingeordnet ({len(d.neu)})"):
                    for x in d.neu[:10]:
                        anh = f" · :material/attach_file: {', '.join(x['anhaenge'])}" if x["anhaenge"] else ""
                        st.markdown(f"{x['zeit']:%H:%M} · **{x['betreff'] or '(ohne Betreff)'}** · "
                                    f":gray[{x['absender']} · {x['kategorie']} · {x['prio']}]{anh}")

# -----------------------------------------------------------------------------
#  Quelle wählen
# -----------------------------------------------------------------------------
with stil.karte("mail-quelle"):
    quelle = st.segmented_control("Quelle", ["Outlook", "Dateien"], default="Outlook" if outlook_da else "Dateien",
                                  disabled=not outlook_da,
                                  help=None if outlook_da else "Outlook ist auf diesem Rechner nicht installiert.") \
        or "Dateien"
    team_name, team_adresse = "", ""
    if quelle == "Outlook":
        if "mail_postfaecher" not in st.session_state:
            st.caption("Outlook wird erst beim Verbinden angesprochen.")
            if st.button("Mit Outlook verbinden", icon=":material/link:"):
                try:
                    st.session_state["mail_postfaecher"] = mail_quelle.outlook().postfach_info()
                    st.rerun()
                except Exception as fehler:  # noqa: BLE001 – COM-Fehler anzeigen statt abstürzen
                    st.error(f"Outlook nicht erreichbar: {fehler}", icon=":material/error:")
            st.stop()
        info = st.session_state["mail_postfaecher"]
        eigenes = next((p["name"] for p in info if p["standard"]), info[0]["name"] if info else "")
        andere = [p["name"] for p in info if p["name"] != eigenes]
        team = _team_einstellung()
        optionen = [KEIN_TEAM] + andere + [ANDERES]
        vorgabe = team.get("name") if team.get("name") in andere else (ANDERES if team.get("adresse") else KEIN_TEAM)

        c1, c2 = st.columns(2)
        c1.text_input("Mein Postfach", eigenes, disabled=True)
        wahl = c2.selectbox("Team-Postfach", optionen, index=optionen.index(vorgabe),
                            help="Eingebundene Postfächer aus Outlook. Fehlt das Team-Postfach, «Anderes» wählen "
                                 "und die Adresse eingeben (braucht Leserechte).")
        if wahl == ANDERES:
            team_adresse = c2.text_input("Adresse des Team-Postfachs", team.get("adresse", ""),
                                         placeholder="z.B. licht-haustechnik@firma.ch").strip()
        elif wahl != KEIN_TEAM:
            team_name = wahl
        neu_team = {"name": team_name, "adresse": team_adresse}
        if neu_team != {"name": team.get("name", ""), "adresse": team.get("adresse", "")}:
            lernen.wert_setzen("team_postfach", json.dumps(neu_team, ensure_ascii=False))
        if st.button("Postfächer neu einlesen", icon=":material/refresh:", type="tertiary"):
            st.session_state.pop("mail_postfaecher", None)
            st.rerun()

        c3, c4, c5 = st.columns([2, 2, 2], vertical_alignment="bottom")
        tage = c3.slider("Zeitraum (Tage)", 1, 30, 3)
        anzahl = c4.number_input("Höchstens Mails pro Postfach", 5, 200, 30)
        unterordner = c5.toggle("Unterordner des Posteingangs einbeziehen", value=False)
    else:
        dateien = st.file_uploader("Mails als Dateien (.eml, .msg, .txt)", type=["eml", "msg", "txt"],
                                   accept_multiple_files=True)
    neu_einordnen = st.toggle("Bereits eingeordnete Mails neu einordnen", value=False,
                              help="Sonst werden bekannte Mails nicht nochmals an die KI geschickt.")
    laden = st.button("Mails laden", type="primary", icon=":material/download:",
                      disabled=quelle == "Dateien" and not dateien)

# Von der Startseite angeklickt: Mail hier zeigen (bei Bedarf automatisch laden)
fokus = st.session_state.get("mail_fokus")
if fokus and quelle == "Outlook" and not zustand["bereiche"] and not st.session_state.get("mail_fokus_geladen"):
    st.session_state["mail_fokus_geladen"] = True
    laden = True
    tage, anzahl = max(tage, 14), max(int(anzahl), 60)


# -----------------------------------------------------------------------------
#  Laden: sofort mit Regeln, KI im Hintergrund
# -----------------------------------------------------------------------------
def _sortierschluessel(m):
    return (m.gelesen, not m.wichtig, -m.datum.timestamp())     # ungelesen und wichtig zuerst


if laden:
    alt = zustand.get("auftrag")
    if alt:
        alt.abbrechen = True
    dauer = {}
    bereiche = {}
    try:
        if quelle == "Outlook":
            q = mail_quelle.outlook()
            bereiche["mein"] = q.mails(tage=tage, max_anzahl=int(anzahl), unterordner=unterordner, bereich="mein")
            dauer.update({f"Mein Postfach {k}": v for k, v in q.dauer.items()})
            if team_name or team_adresse:
                try:
                    bereiche["team"] = q.mails(tage=tage, max_anzahl=int(anzahl), postfach=team_name or None,
                                               adresse=team_adresse or None, unterordner=unterordner,
                                               bereich="team")
                    dauer.update({f"Team-Postfach {k}": v for k, v in q.dauer.items()})
                except Exception as fehler:  # noqa: BLE001 – eigenes Postfach trotzdem zeigen
                    st.warning(f"Team-Postfach konnte nicht gelesen werden: {fehler}", icon=":material/warning:")
        else:
            bereiche["dateien"] = [mail_quelle.datei_lesen(d.name, d.getvalue()) for d in dateien]
            for m in bereiche["dateien"]:
                m.bereich = "dateien"
    except Exception as fehler:  # noqa: BLE001
        st.error(f"Mails konnten nicht gelesen werden: {fehler}", icon=":material/error:")
        st.stop()

    start = time.time()
    einordnung, auftraege = {}, []
    for bereich, liste in bereiche.items():
        bereiche[bereich] = mail_quelle.verlauf_gruppieren(liste)
        for m in bereiche[bereich]:
            bekannt = pendenzen.mail_bekannt(m.id)
            if bekannt and not neu_einordnen:
                einordnung[m.id] = {"kategorie": bekannt["kategorie"], "prio": bekannt["prio"],
                                    "zusammenfassung": "", "quelle": "bereits eingeordnet", "ki": None,
                                    "wer": "andere" if m.status != "offen"
                                    else "erledigt" if bekannt["kategorie"] == "Info" else "ich",
                                    "aufgaben": pendenzen.aufgaben_der_mail(m.id)}
                continue
            e = mail_logik.einordnen_regeln(m)          # liest den Text (Outlook, hier im Seiten-Thread)
            mit_ki, grund = mail_logik.braucht_ki(m)
            if mit_ki:
                e.update(quelle="Regeln – KI folgt", wartet=True)
                auftraege.append((m, mail_logik.verlauf_fuer_ki(m)))      # Texte hier lesen (Outlook)
            else:
                e["quelle"] = f"Regeln ({grund})"
            # vorläufig speichern (die KI ersetzt die offenen Aufgaben später)
            pendenzen.mail_speichern(m, e["kategorie"], e["prio"], e["aufgaben"], e.get("wer"))
            e["aufgaben"] = pendenzen.aufgaben_der_mail(m.id)
            einordnung[m.id] = e
    dauer["Text lesen und Regeln"] = round(time.time() - start, 2)
    auftraege.sort(key=lambda a: _sortierschluessel(a[0]))
    zustand.update(bereiche=bereiche, einordnung=einordnung, entwuerfe={}, uebernommen=set(), quelle=quelle,
                   dauer=dauer, auftrag=mail_arbeit.KiAuftrag(auftraege).starten(), lief=bool(auftraege),
                   team_name=team_name or team_adresse)

if not zustand["bereiche"]:
    stil.hinweis_leer("Noch keine Mails geladen.", icon="mail")
    st.stop()


# -----------------------------------------------------------------------------
#  Eine Mail
# -----------------------------------------------------------------------------
def _status_badge(m):
    if m.status == "offen":
        return None
    wann = ""
    if m.gesendet_danach and m.gesendet_danach[-1].get("zeit"):
        wann = f" {m.gesendet_danach[-1]['zeit']:%d.%m. %H:%M}"
    elif m.beantwortet_am:
        wann = f" {m.beantwortet_am:%d.%m. %H:%M}"
    von = {"dir": " von dir", "Team": " vom Team"}.get(m.antwort_von, f" von {m.antwort_von}" if m.antwort_von else "")
    if m.status == "beantwortet":
        return (f"Beantwortet{wann}{von}", "ok", "reply")
    return (f"Weitergeleitet{wann}{von}", "neutral", "forward")


def mail_karte(m, e, auftrag, offen=False):
    k = _schluessel(m.id)
    with stil.karte(f"mail-{k}"):
        eintraege = [(e["prio"], PRIO_ART.get(e["prio"], "neutral"), "flag"), (e["kategorie"], "neutral", "label")]
        status = _status_badge(m)
        if status:
            eintraege.append(status)
        elif e["kategorie"] != "Info" and m.quelle == "outlook" and e.get("wer") != "ich":
            eintraege.append(("Noch nicht beantwortet", "warnung", "schedule"))
        wer = e.get("wer")
        if wer == "ich" and e["kategorie"] != "Info":
            eintraege.append((mail_logik.WER_TEXT["ich"], "fehler" if e["prio"] == "hoch" else "warnung",
                              "pan_tool"))
        elif wer == "andere":
            eintraege.append((mail_logik.WER_TEXT["andere"], "neutral", "hourglass_empty"))
        if not m.gelesen:
            eintraege.append(("ungelesen", "akzent", "mark_email_unread"))
        if m.aeltere:
            eintraege.append((f"{len(m.aeltere) + 1} Nachrichten im Verlauf", "neutral", "forum"))
        if e["aufgaben"]:
            eintraege.append((f"{len(e['aufgaben'])} Aufgabe(n)", "akzent", "task_alt"))
        if e.get("wartet") and m.id not in (auftrag.ergebnisse if auftrag else {}):
            eintraege.append(("KI folgt …", "neutral", "hourglass_top"))
        stil.badges(eintraege)

        if m.quelle == "outlook":
            if st.button(m.betreff or "(ohne Betreff)", key=f"oeffnen_{k}", type="tertiary",
                         icon=":material/open_in_new:", help="In Outlook anzeigen"):
                try:
                    wie = mail_quelle.outlook().oeffnen(m.id, m.store_id, m.betreff, m.datum)
                    st.toast("In Outlook markiert" if wie == "markiert" else "In Outlook geöffnet",
                             icon=":material/open_in_new:")
                except Exception as fehler:  # noqa: BLE001
                    st.error(f"Konnte die Mail nicht öffnen: {fehler}", icon=":material/error:")
        else:
            st.markdown(f"**{m.betreff or '(ohne Betreff)'}**")
        st.caption(f"{m.absender} · {m.datum:%d.%m.%Y %H:%M}"
                   + (f" · {m.postfach}" if m.bereich == "team" and m.postfach else "")
                   + (f" · {e['zusammenfassung']}" if e.get("zusammenfassung") else ""))

        offene = [a for a in e["aufgaben"] if not a.get("erledigt")]
        if m.status != "offen" and offene:
            links, rechts = st.columns([4, 2], vertical_alignment="center")
            links.caption(":material/info: Die Mail wurde inzwischen beantwortet – sind die Aufgaben erledigt?")
            if rechts.button("Aufgaben erledigt", key=f"erledigt_{k}", icon=":material/done_all:"):
                for a in offene:
                    pendenzen.aufgabe_erledigt(a["id"])
                e["aufgaben"] = pendenzen.aufgaben_der_mail(m.id)
                st.rerun()

        with st.expander("Verlauf, Details und Antwort", icon=":material/edit:", expanded=offen):
            # Verlauf
            if m.aeltere or m.gesendet_thema:
                st.markdown("**Mailverlauf**")
                zeilen = [(x.datum, f"Eingang von {x.absender}", x) for x in m.aeltere]
                zeilen += [(g["zeit"], ("Weitergeleitet" if g.get("weiterleitung") else "Antwort")
                            + (" von dir" if g["postfach"] == "dir" else f" aus {g['postfach']}")
                            + (f" an {g['an']}" if g.get("an") else ""), g) for g in m.gesendet_thema if g.get("zeit")]
                zeilen.append((m.datum, f"Eingang von {m.absender} (neueste)", m))
                for zeit, titel, quelle_ in sorted(zeilen, key=lambda z: z[0]):
                    text = (mail_logik.teilen(quelle_.text)[0] if hasattr(quelle_, "text")
                            else mail_logik.teilen(mail_quelle.gesendet_text(quelle_))[0])
                    auszug = " ".join(text.split())[:160]
                    st.caption(f"**{zeit:%d.%m. %H:%M} · {titel}**  \n{auszug}{'…' if len(text) > 160 else ''}")

            st.caption(f"Eingeordnet mit: {e.get('quelle', '')}"
                       + (f" · {ki_leiste.info_text(e['ki'])}" if e.get("ki") and "modell" in e["ki"] else "")
                       + (f" · {e['sekunden']} s" if e.get("sekunden") else ""))
            if e.get("quelle", "").startswith("Regeln") and not e.get("wartet"):
                if st.button("Mit KI einordnen", key=f"ki_{k}", icon=":material/smart_toy:"):
                    with st.spinner("Lokale KI ordnet ein …"):
                        neu = mail_logik.einordnen(m, mail_logik.verlauf_fuer_ki(m))
                    pendenzen.mail_speichern(m, neu["kategorie"], neu["prio"], neu["aufgaben"], neu.get("wer"))
                    neu["aufgaben"] = pendenzen.aufgaben_der_mail(m.id)
                    zustand["einordnung"][m.id] = neu
                    st.rerun()

            # Korrektur der Einordnung (wird gelernt)
            c1, c2 = st.columns(2)
            kat = c1.selectbox("Kategorie", mail_logik.KATEGORIEN, index=mail_logik.KATEGORIEN.index(e["kategorie"]),
                               key=f"kat_{k}")
            prio = c2.selectbox("Priorität", mail_logik.PRIOS, index=mail_logik.PRIOS.index(e["prio"]),
                                key=f"prio_{k}")
            if (kat, prio) != (e["kategorie"], e["prio"]):
                lernen.mail_korrektur(m.betreff, m.absender, e["kategorie"], kat, e["prio"], prio)
                pendenzen.einordnung_aendern(m.id, kat, prio)
                e.update(kategorie=kat, prio=prio)
                st.toast("Korrektur gemerkt", icon=":material/school:")
                st.rerun()

            # Aufgaben (löschen = «war keine Aufgabe», wird gelernt)
            st.markdown("**Aufgaben**")
            if not e["aufgaben"]:
                st.caption("Keine Aufgabe erkannt.")
            for a in e["aufgaben"]:
                links, rechts = st.columns([6, 1], vertical_alignment="center")
                frist = f" · bis {a['frist'][8:10]}.{a['frist'][5:7]}." if a.get("frist") else ""
                erledigt = " · erledigt" if a.get("erledigt") else ""
                links.markdown(f"{a['text']}  \n:gray[{a.get('auftraggeber') or m.absender}{frist}{erledigt}]")
                if rechts.button(":material/delete:", key=f"weg_{a['id']}", help="Keine Aufgabe – löschen"):
                    lernen.aufgabe_geloescht(m.betreff, m.absender, a["text"])
                    pendenzen.aufgabe_loeschen(a["id"])
                    e["aufgaben"] = pendenzen.aufgaben_der_mail(m.id)
                    st.rerun()

            # Anhänge: lesen, zusammenfassen, Preislisten erkennen, Fragen beantworten
            if m.quelle == "outlook":
                st.markdown("**Anhänge**")
                analysen = zustand.setdefault("anhaenge", {}).get(m.id)
                if analysen is None:
                    analysen = hintergrund.anhaenge(m.id)            # schon automatisch ausgewertet?
                    if analysen is not None:
                        zustand["anhaenge"][m.id] = analysen
                if analysen is None:
                    if st.button("Anhänge lesen und auswerten", icon=":material/attach_file:", key=f"anh_{k}"):
                        with st.spinner("Anhänge werden gelesen und ausgewertet …"):
                            try:
                                dateien = mail_quelle.outlook().anhaenge(m.id, m.store_id, m.betreff, m.datum)
                            except Exception as f:  # noqa: BLE001 – Outlook-Fehler verständlich zeigen
                                st.error(f"Anhänge konnten nicht gelesen werden: {f}", icon=":material/error:")
                                dateien = None
                        if dateien is not None:
                            erg = []
                            for name, inhalt in dateien:
                                if inhalt is None:
                                    erg.append({"name": name, "fehler": "Zu gross – bitte direkt in Outlook öffnen."})
                                    continue
                                with st.spinner(f"Werte {name} aus …"):
                                    a = anhang.analysieren(name, inhalt, betreff=m.betreff)
                                a["inhalt"] = inhalt              # nur in dieser Sitzung, für Excel/Wissen
                                erg.append(a)
                            zustand["anhaenge"][m.id] = erg
                            st.rerun()
                elif not analysen:
                    st.caption("Diese Mail hat keine Anhänge (Logos in der Signatur zählen nicht).")
                else:
                    for i, a in enumerate(analysen):
                        with st.container(border=True):
                            if a.get("fehler"):
                                st.markdown(f":material/description: **{a['name']}**  \n:gray[{a['fehler']}]")
                                continue
                            umfang = (f"{a['seiten']} Seite(n)" if not a.get("tabellen") else
                                      " · ".join(f"{b['blatt']}: {b['zeilen']} Zeilen" for b in a["tabellen"][:3]))
                            st.markdown(f":material/description: **{a['name']}** · :blue-badge[{a['art']}] "
                                        f":gray[{umfang} · {a['groesse_kb']} KB]")
                            st.markdown(a["zusammenfassung"])
                            if a.get("wichtig"):
                                st.markdown("\n".join(f"- {w}" for w in a["wichtig"]))
                            if a.get("tabellen"):
                                for b in a["tabellen"][:3]:
                                    if b["spalten"]:
                                        st.caption(f"{b['blatt']} – Spalten: {', '.join(b['spalten'])}")
                            p = a.get("preisliste")
                            if p:
                                st.success(f"Preisliste erkannt: **{p['artikel']} Artikel** ({p['waehrung']})"
                                           + (f", {p['hinweise']} zum Prüfen" if p["hinweise"] else ""),
                                           icon=":material/sell:")
                            b1, b2 = st.columns(2)
                            if p:
                                if "excel" not in a:
                                    if b1.button("Als Excel umwandeln", icon=":material/table_view:",
                                                 key=f"anh_xl_{k}_{i}", width="stretch"):
                                        with st.spinner("Preisliste wird umgewandelt …"):
                                            a["excel"] = assistent.preisliste(a["name"], a["inhalt"])[0]
                                        st.rerun()
                                else:
                                    b1.download_button("Excel herunterladen", a["excel"], width="stretch",
                                                       file_name=Path(a["name"]).stem + "_bereinigt.xlsx",
                                                       icon=":material/download:", key=f"anh_dl_{k}_{i}",
                                                       mime="application/vnd.openxmlformats-officedocument."
                                                            "spreadsheetml.sheet")
                            if b2.button("Zu «Dokumente fragen» hinzufügen", icon=":material/menu_book:",
                                         key=f"anh_wissen_{k}_{i}", width="stretch",
                                         help="Speichert den Anhang im Wissens-Ordner auf diesem Laptop. Danach "
                                              "können alle Fragen dazu gestellt werden, auch über die Startseite."):
                                wissen.datei_speichern(a["name"], a["inhalt"])
                                if not (st.session_state.get("wissen_auftrag") and
                                        st.session_state["wissen_auftrag"].laeuft):
                                    st.session_state["wissen_auftrag"] = wissen.EinleseAuftrag().starten()
                                st.toast("Wird eingelesen – danach kannst du überall Fragen dazu stellen.",
                                         icon=":material/menu_book:")
                            frage = st.text_input("Frage zu diesem Anhang", key=f"anh_frage_{k}_{i}",
                                                  placeholder="z.B. Welche Preise haben sich geändert? Bis wann gilt das Angebot?")
                            if frage and st.button("Fragen", icon=":material/auto_awesome:", key=f"anh_q_{k}_{i}"):
                                with st.spinner("Die KI liest den Anhang …"):
                                    try:
                                        antwort, _ = ki.json_anfrage(
                                            "wissen_antwort", wissen.SYSTEM,
                                            f"Auszüge:\n\n[1] Quelle: {a['name']}\n{a['text'][:5000]}\n\nFrage: {frage}",
                                            wissen.SCHEMA_ANTWORT)
                                        a.setdefault("antworten", []).append((frage, antwort.get("antwort", "")))
                                    except ki.KiNichtVerfuegbar as f:
                                        st.error(f"Die KI ist gerade nicht verfügbar: {f}", icon=":material/error:")
                            for fr, an_ in a.get("antworten", [])[-3:]:
                                st.markdown(f"**{fr}**  \n{an_}")

            # Antwort-Vorschläge: KI liest den ganzen Verlauf, Klick öffnet das Fenster in Outlook
            st.markdown("**Antwort-Vorschläge**")
            st.caption("Die KI liest den ganzen Verlauf und schlägt passende Antworten vor. Ein Klick öffnet das "
                       "Antwort- oder Weiterleiten-Fenster in Outlook – gesendet wird erst, wenn du dort auf "
                       "«Senden» drückst.")
            optionen = stil_optionen()
            gemerkt = lernen.wert("stil_wahl")
            h0, h1, h2 = st.columns([2, 2, 1], vertical_alignment="bottom")
            stil_wahl = h0.selectbox("Schreiben wie", optionen, key=f"stil_{k}",
                                     index=optionen.index(gemerkt) if gemerkt in optionen else 0,
                                     help="Die KI schaut sich echte Mails an und übernimmt Ton, Anrede und typische "
                                          "Formulierungen – z.B. wie dein PM schreibt, wenn du für ihn antwortest.")
            if stil_wahl != gemerkt:
                lernen.wert_setzen("stil_wahl", stil_wahl)
            hinweis = h1.text_input("Hinweis an die KI (optional)", key=f"hinweis_{k}",
                                    placeholder="z.B. Teillieferung ja, Rest im Januar")
            if h2.button("Antworten vorschlagen", type="primary", icon=":material/auto_awesome:", key=f"vorschlag_{k}",
                         width="stretch"):
                with st.spinner("Die KI liest den Verlauf und schreibt Vorschläge (grosses Modell, kann dauern) …"):
                    try:
                        verlauf = mail_logik.verlauf_fuer_ki(m)          # Texte hier lesen (Outlook-Thread)
                        anh_text = anhang.fuer_ki(zustand.get("anhaenge", {}).get(m.id)
                                                  or hintergrund.anhaenge(m.id) or [])
                        if anh_text:
                            verlauf += "\n\n" + anh_text                  # ausgewertete Anhänge mitgeben
                        try:
                            vorbilder, stil_name = stil_texte(stil_wahl, m)
                        except Exception:  # noqa: BLE001 – ohne Vorbilder weiter
                            vorbilder, stil_name = [], ""
                        liste, info = mail_logik.antwort_vorschlaege(m, kat, verlauf, hinweis, vorbilder, stil_name)
                        info = dict(info or {}, stil=f"{len(mail_logik.stil_beispiele(vorbilder))} Vorbild-Mails"
                                    if vorbilder else "")
                        zustand["entwuerfe"][m.id] = {"liste": liste, "info": info}
                        for i, v in enumerate(liste):
                            st.session_state[f"text_{k}_{i}"] = v["text"]
                            st.session_state[f"an_{k}_{i}"] = v["an"]
                        if not liste:
                            st.warning("Die KI hat keinen brauchbaren Vorschlag geliefert. Mit einem Hinweis nochmals "
                                       "versuchen.", icon=":material/info:")
                    except ki.KiNichtVerfuegbar as f:
                        st.error(f"Keine Vorschläge möglich: {f}", icon=":material/error:")
            entwurf = zustand["entwuerfe"].get(m.id)
            if entwurf and entwurf.get("liste"):
                st.caption(f":material/smart_toy: {ki_leiste.info_text(entwurf['info'])}"
                           + (f" · Stil aus {entwurf['info']['stil']}" if entwurf["info"].get("stil") else ""))
                ART_TEXT = {"antworten": ("Antworten", ":material/reply:"),
                            "allen_antworten": ("Allen antworten", ":material/reply_all:"),
                            "weiterleiten": ("Weiterleiten", ":material/forward:")}
                for i, v in enumerate(entwurf["liste"]):
                    with st.container(border=True):
                        st.markdown(f"**{i + 1}. {v['titel']}** · :gray[{ART_TEXT[v['art']][0]}"
                                    + (f" an {v['an']}" if v["art"] == "weiterleiten" and v["an"] else "") + "]")
                        endfassung = st.text_area("Text bearbeiten", key=f"text_{k}_{i}", height=180,
                                                  label_visibility="collapsed")
                        if m.quelle != "outlook":
                            st.caption("Diese Mail stammt aus einer Datei: Text hier kopieren.")
                            continue
                        an = ""
                        if v["art"] == "weiterleiten":
                            an = st.text_input("Weiterleiten an", key=f"an_{k}_{i}",
                                               placeholder="Name oder Mail-Adresse")
                        knoepfe = st.columns(4)
                        reihenfolge = [v["art"]] + [a for a in ART_TEXT if a != v["art"]]
                        for spalte, art in zip(knoepfe, reihenfolge):
                            name, icon = ART_TEXT[art]
                            if spalte.button(f"In Outlook: {name}" if art == v["art"] else name, icon=icon,
                                             type="primary" if art == v["art"] else "secondary",
                                             key=f"fenster_{k}_{i}_{art}", width="stretch"):
                                try:
                                    mail_quelle.outlook().antwort_fenster(m.id, endfassung, art, m.store_id,
                                                                          an if art == "weiterleiten" else "",
                                                                          m.betreff, m.datum)
                                    gelernt = lernen.antwort_merken(m.betreff, kat, v["text"], endfassung)
                                    st.toast("In Outlook geöffnet – prüfen und dort selbst senden."
                                             + (" Deine Änderungen werden als Stil gemerkt." if gelernt else ""),
                                             icon=":material/open_in_new:")
                                except Exception as f:  # noqa: BLE001 – Outlook-Fehler verständlich zeigen
                                    st.error(f"Outlook-Fenster konnte nicht geöffnet werden: {f}",
                                             icon=":material/error:")
                        if knoepfe[3].button("Als Entwurf", icon=":material/drafts:", key=f"speichern_{k}_{i}",
                                             width="stretch", help="Still im Ordner «Entwürfe» ablegen, ohne Fenster"):
                            try:
                                mail_quelle.outlook().entwurf_anlegen(m.id, endfassung, m.store_id)
                                lernen.antwort_merken(m.betreff, kat, v["text"], endfassung)
                                st.toast("Entwurf in Outlook gespeichert (nicht gesendet).", icon=":material/drafts:")
                            except Exception as f:  # noqa: BLE001
                                st.error(f"Entwurf konnte nicht gespeichert werden: {f}", icon=":material/error:")


# -----------------------------------------------------------------------------
#  Ergebnis (aktualisiert sich alle 2 s, solange die KI im Hintergrund arbeitet)
# -----------------------------------------------------------------------------
def ergebnis():
    auftrag = zustand["auftrag"]
    einordnung = zustand["einordnung"]
    if auftrag:
        for mail_id, e in list(auftrag.ergebnisse.items()):
            if mail_id not in zustand["uebernommen"]:
                einordnung[mail_id] = e
                zustand["uebernommen"].add(mail_id)
        if auftrag.laeuft:
            text = f"Lokale KI ordnet im Hintergrund ein: {auftrag.erledigt} von {auftrag.gesamt}"
            if auftrag.aktuell:
                text += f" · {auftrag.aktuell[:60]}"
            if auftrag.schnitt:
                text += f" · Ø {auftrag.schnitt} s pro Mail"
            st.progress(auftrag.erledigt / max(1, auftrag.gesamt), text)
            if st.button("KI anhalten", icon=":material/stop_circle:", type="tertiary"):
                auftrag.abbrechen = True
        elif zustand.get("lief"):
            zustand["lief"] = False
            st.rerun()                       # einmal ganz neu zeichnen, damit die Aktualisierung stoppt
        if auftrag.fehler:
            st.warning(f"KI-Einordnung unterbrochen: {auftrag.fehler}", icon=":material/warning:")

    alle = [m for liste in zustand["bereiche"].values() for m in liste]
    dran = [m for m in alle if _dran(m, einordnung[m.id])]
    stil.kennzahlen([("Verläufe", len(alle)),
                     ("Du bist dran", len(dran), "Verläufe, bei denen du antworten oder etwas tun musst"),
                     ("Priorität hoch", sum(1 for m in alle if einordnung[m.id]["prio"] == "hoch")),
                     ("Erkannte Aufgaben", sum(len(einordnung[m.id]["aufgaben"]) for m in alle),
                      "Alle offenen Aufgaben: Seite «Was steht an»")])
    fehler = next((e["ki"]["fehler"] for e in einordnung.values() if e.get("ki") and "fehler" in e["ki"]), None)
    if fehler:
        st.info(f"Teilweise mit Regeln statt KI eingeordnet: {fehler}", icon=":material/rule:")
    teile = [f"{name} {sek} s" for name, sek in zustand["dauer"].items()]
    if auftrag and auftrag.schnitt:
        teile.append(f"KI Ø {auftrag.schnitt} s pro Mail ({len(auftrag.sekunden)} Mails)")
    if teile:
        st.caption(":material/timer: " + " · ".join(teile))

    fokus = st.session_state.get("mail_fokus")
    if fokus:
        gewaehlt = next((m for m in alle if m.id == fokus), None)
        with st.container(key="mail-fokus"):
            k1, k2 = st.columns([5, 1], vertical_alignment="center")
            k1.markdown("**:material/push_pin: Von der Startseite geöffnet**")
            if k2.button("Schliessen", icon=":material/close:", type="tertiary", key="fokus_zu"):
                st.session_state.pop("mail_fokus", None)
                st.session_state.pop("mail_fokus_geladen", None)
                st.rerun()
            if gewaehlt:
                mail_karte(gewaehlt, einordnung[gewaehlt.id], auftrag, offen=True)
            else:
                st.info("Diese Mail ist nicht in den geladenen Mails (älter oder in einem anderen Ordner). "
                        "Erhöhe den Zeitraum und lade neu – oder öffne sie direkt in Outlook.",
                        icon=":material/search:")
        st.divider()

    namen = list(zustand["bereiche"])
    reiter = st.tabs([f"{BEREICH_NAME.get(b, b)}"
                      + (f": {zustand['team_name']}" if b == "team" and zustand.get("team_name") else "")
                      + f" ({sum(1 for m in zustand['bereiche'][b] if _dran(m, einordnung[m.id]))} für dich)"
                      for b in namen])
    for reiter_, bereich in zip(reiter, namen):
        with reiter_:
            liste = zustand["bereiche"][bereich]
            if not liste:
                st.caption("Keine Mails im gewählten Zeitraum.")
            c1, c2 = st.columns([1, 2], vertical_alignment="center")
            nur_offen = c1.toggle("Nur wo ich dran bin", value=False, key=f"nur_offen_{bereich}")
            kats = sorted({einordnung[m.id]["kategorie"] for m in liste},
                          key=lambda k: mail_logik.KATEGORIEN.index(k) if k in mail_logik.KATEGORIEN else 99)
            filter_kat = c2.multiselect("Kategorien", kats, key=f"kat_filter_{bereich}", placeholder="Alle Kategorien",
                                        label_visibility="collapsed")
            for m in sorted(liste, key=lambda m: (WER_RANG.get(einordnung[m.id].get("wer", "ich"), 0),
                                                  STATUS_RANG.get(m.status, 0),
                                                  PRIO_RANG.get(einordnung[m.id]["prio"], 1),
                                                  -m.datum.timestamp())):
                if nur_offen and not _dran(m, einordnung[m.id]):
                    continue
                if filter_kat and einordnung[m.id]["kategorie"] not in filter_kat:
                    continue
                if fokus and m.id == fokus:
                    continue                          # steht schon oben
                mail_karte(m, einordnung[m.id], auftrag)


auftrag_laeuft = bool(zustand["auftrag"] and zustand["auftrag"].laeuft)
st.fragment(run_every=2 if auftrag_laeuft else None)(ergebnis)()
