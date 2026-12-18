"""
trends.py – Trend-Radar für Licht & Haustechnik (ohne Oberfläche testbar)

Quellen (alle öffentlich und kostenlos, es werden nur Seiten GELESEN – es wird nichts gesendet):
  - Fach-News als RSS-Feeds (Liste änderbar): neue Produkte, Marktthemen, Hersteller-News
  - Matter-Datenbank der Connectivity Standards Alliance (DCL): neu zertifizierte Smart-Home-Geräte
    (Lampen, Schalter, Steckdosen, Sensoren, Thermostate, Beschattung …)
Auswertung lokal auf diesem Laptop:
  - Themen (Präsenzmelder, Aussenleuchten, Matter …) per Stichwort; «im Aufwind» = mehr Meldungen in den
    letzten 30 Tagen als in den 30 Tagen davor
  - Zuordnung zum PM über die Zuständigkeitsliste (Hersteller -> PM, sonst Warengruppe -> PM)
  - «Hersteller schon bei uns», wenn der Hersteller in der Zuständigkeitsliste steht
  - optional kurze deutsche Zusammenfassung mit der lokalen KI (kleines Modell)
Gespeichert in daten/trends.sqlite (nur öffentliche Meldungen, keine Firmendaten).
"""

import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import lernen

DB = lernen.DATEN / "trends.sqlite"
AGENT = "Mozilla/5.0 (Arbeits-Assistent; Trend-Radar; nur lesen)"
TIMEOUT = 20

FEEDS_STANDARD = [
    {"name": "smarthomeassistent.de", "url": "https://www.smarthomeassistent.de/feed/", "region": "Europa", "an": True},
    {"name": "LED professional", "url": "https://www.led-professional.com/rss.xml", "region": "Europa", "an": True},
    {"name": "Matter Alpha", "url": "https://www.matteralpha.com/feed", "region": "Welt", "an": True},
]
DCL = "https://on.dcl.csa-iot.org/dcl"
STANDARD = {"an": False, "matter": True, "feeds": FEEDS_STANDARD, "ki": True, "uhrzeit": 7}

# Themen: Name -> (Stichworte im Text, Wörter für die Warengruppen der Zuständigkeitsliste)
THEMEN = {
    "Matter / Thread": (r"\bmatter\b|\bthread\b|zigbee|bridge|hub\b", ("smart home", "haussteuerung", "automation")),
    "Präsenzmelder & Sensoren": (r"präsenz|praesenz|bewegungsmelder|presence|occupancy|motion sensor|mmwave|sensor",
                                 ("sensor", "melder", "smart home")),
    "Smarte Lampen": (r"smart (bulb|lamp|light)|leuchtmittel|glühbirne|gluehbirne|\bbulb\b|\bgu10\b|\be27\b|rgbw?\b",
                      ("leuchtmittel", "lampe", "beleuchtung", "licht", "leucht")),
    "Leuchten & Design": (r"leuchte|luminaire|pendel|downlight|deckenleuchte|stehleuchte|tischleuchte|wandleuchte|lamp\b",
                          ("leuchte", "lampe", "beleuchtung", "licht", "leucht")),
    "Lichtleisten & LED-Streifen": (r"lichtleiste|led-?streifen|light ?strip|lightstrip|led strip|wled", ("led", "beleuchtung", "licht", "leucht")),
    "Aussen & Solar": (r"aussen|außen|outdoor|garten|solar|wetterfest|ip6[5-8]", ("aussen", "garten", "solar")),
    "Schalter & Dimmer": (r"schalter|dimmer|taster|switch|wall ?panel", ("schalter", "elektro", "installation", "dimmer")),
    "Steckdosen & Energie": (r"steckdose|zwischenstecker|\bplug\b|energie|strommess|energy|wallbox|batteriespeicher|balkonkraftwerk",
                             ("steckdose", "energie", "elektro", "solar")),
    "Heizung & Klima": (r"thermostat|heiz|klima|heating|hvac|wärmepumpe|waermepumpe|ventilator|fan\b|luftreiniger",
                        ("heiz", "klima", "thermostat")),
    "Beschattung": (r"rollladen|rolladen|jalousie|beschattung|blind|shade|window covering|vorhang|curtain", ("beschattung", "rolll", "storen")),
    "Sicherheit": (r"kamera|camera|türschloss|tuerschloss|lock\b|alarm|rauchmelder|smoke|türklingel|doorbell", ("sicherheit", "kamera", "alarm")),
}

# Matter-Gerätetypen (aus der Matter-Spezifikation), die zu Licht & Haustechnik passen
GERAETETYPEN = {
    0x0100: ("Lampe ein/aus", "Smarte Lampen"), 0x0101: ("Dimmbare Lampe", "Smarte Lampen"),
    0x010C: ("Lampe mit Farbtemperatur", "Smarte Lampen"), 0x010D: ("Farbige Lampe (RGBW)", "Smarte Lampen"),
    0x010A: ("Zwischenstecker", "Steckdosen & Energie"), 0x010B: ("Dimmbarer Zwischenstecker", "Steckdosen & Energie"),
    0x0103: ("Lichtschalter", "Schalter & Dimmer"), 0x0104: ("Dimmer-Schalter", "Schalter & Dimmer"),
    0x0105: ("Farb-Dimmer-Schalter", "Schalter & Dimmer"), 0x010F: ("Unterputz-Schaltaktor", "Schalter & Dimmer"),
    0x0110: ("Unterputz-Dimmaktor", "Schalter & Dimmer"), 0x000F: ("Taster", "Schalter & Dimmer"),
    0x0107: ("Präsenzmelder", "Präsenzmelder & Sensoren"), 0x0106: ("Lichtsensor", "Präsenzmelder & Sensoren"),
    0x0015: ("Kontaktsensor", "Präsenzmelder & Sensoren"), 0x0302: ("Temperatursensor", "Präsenzmelder & Sensoren"),
    0x0307: ("Feuchtesensor", "Präsenzmelder & Sensoren"), 0x0301: ("Thermostat", "Heizung & Klima"),
    0x0202: ("Rollladen / Beschattung", "Beschattung"), 0x000A: ("Türschloss", "Sicherheit"),
    0x0076: ("Rauch-/CO-Melder", "Sicherheit"), 0x000E: ("Bridge", "Matter / Thread"),
    0x0510: ("Energiemessung", "Steckdosen & Energie"), 0x050C: ("Wallbox (E-Auto)", "Steckdosen & Energie"),
}
MATTER_TAGE = 120             # so weit zurück werden neu zertifizierte Geräte gemerkt

_lock = threading.Lock()
STAND = {"laeuft": False, "text": "", "fehler": {}, "letzte": None}


# -----------------------------------------------------------------------------
#  Einstellungen und Speicher
# -----------------------------------------------------------------------------
def einstellungen():
    try:
        e = json.loads(lernen.wert("trends") or "{}")
    except ValueError:
        e = {}
    return {**STANDARD, **e}


def einstellungen_setzen(**neu):
    e = {**einstellungen(), **{k: v for k, v in neu.items() if k in STANDARD}}
    lernen.wert_setzen("trends", json.dumps(e, ensure_ascii=False))
    if e["an"]:
        dienst_starten()
    return e


def _db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE IF NOT EXISTS eintraege (
            id TEXT PRIMARY KEY, quelle TEXT, feed TEXT, region TEXT, titel TEXT, kurz TEXT, link TEXT,
            datum TEXT, hersteller TEXT, bei_uns INTEGER DEFAULT 0, thema TEXT, geraet TEXT, pm TEXT,
            status TEXT DEFAULT 'neu', gefunden TEXT, ki INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS i_datum ON eintraege(datum);
        CREATE TABLE IF NOT EXISTS hersteller (vid INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE IF NOT EXISTS laeufe (zeit TEXT, neu INTEGER, fehler TEXT);
    """)
    return con


def _id(*teile):
    return hashlib.sha1("|".join(str(t) for t in teile).encode()).hexdigest()[:16]


def _sauber(text, laenge=None):
    t = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return (t[:laenge - 1] + "…") if laenge and len(t) > laenge else t


# -----------------------------------------------------------------------------
#  Holen (nur lesen)
# -----------------------------------------------------------------------------
def holen(url):
    """Öffentliche Seite lesen. Nimmt den Proxy aus den Windows-Einstellungen."""
    anfrage = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(anfrage, timeout=TIMEOUT) as r:    # noqa: S310 – nur https-Adressen aus der Liste
        return r.read()


def _datum(text):
    if not text:
        return None
    try:
        d = email.utils.parsedate_to_datetime(text)            # RSS: «Thu, 17 Dec 2026 08:59:59 +0000»
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))   # Atom / ISO
        except ValueError:
            return None
    if d.tzinfo:
        d = d.astimezone().replace(tzinfo=None)
    return d


def feed_lesen(inhalt):
    """RSS 2.0 oder Atom -> [{titel, link, datum, text}]"""
    wurzel = ET.fromstring(inhalt)
    atom = "{http://www.w3.org/2005/Atom}"
    eintraege = []
    for item in wurzel.iter("item"):
        eintraege.append({"titel": _sauber(item.findtext("title")), "link": (item.findtext("link") or "").strip(),
                          "datum": _datum(item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date")),
                          "text": _sauber(item.findtext("description") or "", 600)})
    for e in wurzel.iter(f"{atom}entry"):
        link = e.find(f"{atom}link")
        eintraege.append({"titel": _sauber(e.findtext(f"{atom}title")), "link": link.get("href", "") if link is not None else "",
                          "datum": _datum(e.findtext(f"{atom}updated") or e.findtext(f"{atom}published")),
                          "text": _sauber(e.findtext(f"{atom}summary") or e.findtext(f"{atom}content") or "", 600)})
    return [x for x in eintraege if x["titel"]]


def _dcl_alle(pfad, schluessel, max_seiten=40):
    """Alle Einträge einer DCL-Liste (Cosmos-Seiten mit next_key)."""
    alle, key = [], None
    for _ in range(max_seiten):
        q = {"pagination.limit": "1000"}
        if key:
            q["pagination.key"] = key
        daten = json.loads(holen(f"{DCL}/{pfad}?{urllib.parse.urlencode(q)}"))
        alle += daten.get(schluessel) or []
        key = (daten.get("pagination") or {}).get("next_key")
        if not key:
            break
    return alle


def _feld(d, *namen):
    for n in namen:
        if d.get(n) not in (None, ""):
            return d[n]
    return None


def matter_lesen(seit_tage=MATTER_TAGE):
    """Neu zertifizierte Matter-Geräte der passenden Gerätetypen -> [{titel, hersteller, geraet, thema, datum, link}]"""
    hersteller = {int(_feld(v, "vendorID", "vendor_id", "vid") or 0): _feld(v, "vendorName", "companyPreferredName", "companyLegalName") or ""
                  for v in _dcl_alle("vendorinfo/vendors", "vendorInfo")}
    modelle = {}
    for m in _dcl_alle("model/models", "model"):
        typ = int(_feld(m, "deviceTypeId", "device_type_id") or 0)
        if typ in GERAETETYPEN:
            modelle[(int(_feld(m, "vid") or 0), int(_feld(m, "pid") or 0))] = m
    grenze = dt.datetime.now() - dt.timedelta(days=seit_tage)
    neu = {}
    for c in _dcl_alle("compliance/compliance-info", "complianceInfo"):
        schluessel = (int(_feld(c, "vid") or 0), int(_feld(c, "pid") or 0))
        if schluessel not in modelle or str(_feld(c, "softwareVersionCertificationStatus") or "2") not in ("2", "certified"):
            continue
        d = _datum(str(_feld(c, "date") or ""))
        if d and d >= grenze and (schluessel not in neu or d < neu[schluessel]):
            neu[schluessel] = d
    erg = []
    for (vid, pid), d in neu.items():
        m = modelle[(vid, pid)]
        geraet, thema = GERAETETYPEN[int(_feld(m, "deviceTypeId", "device_type_id"))]
        name = _feld(m, "productName", "productLabel") or f"Gerät {pid}"
        erg.append({"titel": str(name), "hersteller": hersteller.get(vid, ""), "geraet": geraet, "thema": thema,
                    "datum": d, "link": _feld(m, "productUrl", "supportUrl") or "", "id": f"matter-{vid}-{pid}"})
    return erg


# -----------------------------------------------------------------------------
#  Einordnen: Thema, PM, Hersteller bei uns
# -----------------------------------------------------------------------------
def thema_fuer(text):
    t = (text or "").lower()
    treffer = [(len(re.findall(muster, t)), name) for name, (muster, _) in THEMEN.items()]
    treffer = [x for x in treffer if x[0]]
    return max(treffer)[1] if treffer else None


def pm_fuer(text, thema, hersteller=""):
    """(pm, hersteller_bei_uns) über die Zuständigkeitsliste."""
    import zustaendigkeit
    try:
        pm, h = zustaendigkeit.pm_fuer_text(hersteller, text)
    except Exception:  # noqa: BLE001 – keine Liste geladen
        pm, h = None, None
    if pm:
        return pm, h
    if thema:
        try:
            for wort in THEMEN[thema][1]:
                pm, _ = zustaendigkeit.pm_fuer_kategorie(wort)
                if pm:
                    return pm, None
            for pm, kats in zustaendigkeit.kategorien_pro_pm().items():   # Warengruppe enthält ein Themenwort
                if any(w in k.lower() for k, _ in kats for w in THEMEN[thema][1]):
                    return pm, None
        except Exception:  # noqa: BLE001
            pass
    return None, None


KI_SYSTEM = ("Du hilfst einem Product Manager Assistant (Licht & Haustechnik, Schweizer Onlinehändler). Fasse eine "
             "Fach-Meldung in EINEM kurzen deutschen Satz zusammen (Schweizer Schreibweise, ss statt ß) und sage, ob "
             "sie für das Sortiment interessant ist (neues Produkt, Trend, Preis- oder Marktänderung).")
KI_SCHEMA = {"type": "object", "properties": {"satz": {"type": "string"}, "interessant": {"type": "boolean"}},
             "required": ["satz", "interessant"]}


def _ki_satz(titel, text):
    import ki
    try:
        erg, _ = ki.json_anfrage("trend_einordnen", KI_SYSTEM, f"Titel: {titel}\nText: {text[:900]}", KI_SCHEMA)
        return _sauber(erg.get("satz") or "", 260), bool(erg.get("interessant", True))
    except Exception:  # noqa: BLE001 – ohne KI: Anfang des Textes
        return None, True


# -----------------------------------------------------------------------------
#  Aktualisieren
# -----------------------------------------------------------------------------
def aktualisieren(melden=None, holen_fn=None, matter_fn=None, max_ki=15):
    """Alle Quellen lesen und neue Einträge speichern. Rückgabe {neu, fehler}."""
    melden = melden or (lambda text: None)
    lesen = holen_fn or holen
    e = einstellungen()
    jetzt = dt.datetime.now()
    neu, fehler, ki_frei = 0, {}, max_ki if e.get("ki", True) else 0
    with _lock:
        STAND.update(laeuft=True, text="", fehler={})
    con = _db()
    try:
        bekannt = {r["id"] for r in con.execute("SELECT id FROM eintraege")}
        for f in [x for x in e["feeds"] if x.get("an", True) and x.get("url")]:
            STAND["text"] = f"Lese {f['name']} …"
            melden(STAND["text"])
            try:
                eintraege = feed_lesen(lesen(f["url"]))
            except Exception as fe:  # noqa: BLE001 – eine Quelle darf die anderen nicht stoppen
                fehler[f["name"]] = _fehlertext(fe)
                continue
            for x in eintraege:
                i = _id(x["link"] or x["titel"])
                if i in bekannt:
                    continue
                volltext = f"{x['titel']} {x['text']}"
                thema = thema_fuer(volltext)
                if not thema:                      # kein Bezug zu Licht & Haustechnik: nicht merken
                    bekannt.add(i)
                    continue
                pm, h = pm_fuer(volltext, thema)
                kurz, ki_genutzt = x["text"][:260], 0
                if thema and ki_frei > 0:
                    satz, _ = _ki_satz(x["titel"], x["text"])
                    ki_frei -= 1
                    if satz:
                        kurz, ki_genutzt = satz, 1
                con.execute("INSERT OR IGNORE INTO eintraege (id, quelle, feed, region, titel, kurz, link, datum, hersteller, "
                            "bei_uns, thema, pm, gefunden, ki) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (i, "news", f["name"], f.get("region", "Welt"), x["titel"], kurz, x["link"],
                             (x["datum"] or jetzt).isoformat(timespec="minutes"), h or "", 1 if h else 0, thema, pm,
                             jetzt.isoformat(timespec="minutes"), ki_genutzt))
                bekannt.add(i)
                neu += 1
            con.commit()
        if e.get("matter", True):
            STAND["text"] = "Lese die Matter-Datenbank …"
            melden(STAND["text"])
            try:
                geraete = (matter_fn or matter_lesen)()
                for g in geraete:
                    i = _id(g["id"])
                    if i in bekannt:
                        continue
                    pm, h = pm_fuer(g["titel"], g["thema"], g["hersteller"])
                    con.execute("INSERT OR IGNORE INTO eintraege (id, quelle, feed, region, titel, kurz, link, datum, hersteller, "
                                "bei_uns, thema, geraet, pm, gefunden) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (i, "matter", "Matter-Datenbank", "Welt", g["titel"],
                                 f"{g['geraet']} von {g['hersteller'] or 'unbekanntem Hersteller'}, neu Matter-zertifiziert.",
                                 g["link"], g["datum"].isoformat(timespec="minutes"), g["hersteller"], 1 if h else 0,
                                 g["thema"], g["geraet"], pm, jetzt.isoformat(timespec="minutes")))
                    bekannt.add(i)
                    neu += 1
                con.commit()
            except Exception as fe:  # noqa: BLE001
                fehler["Matter-Datenbank"] = _fehlertext(fe)
        grenze = (jetzt - dt.timedelta(days=365)).isoformat()
        con.execute("DELETE FROM eintraege WHERE datum < ? AND status != 'vorgemerkt'", (grenze,))
        con.execute("INSERT INTO laeufe VALUES (?,?,?)", (jetzt.isoformat(timespec="minutes"), neu,
                                                         json.dumps(fehler, ensure_ascii=False)))
        con.commit()
    finally:
        con.close()
        with _lock:
            STAND.update(laeuft=False, text="", fehler=fehler, letzte=jetzt)
    return {"neu": neu, "fehler": fehler}


def _fehlertext(f):
    t = str(f)
    if "getaddrinfo" in t or "Name or service" in t or "timed out" in t or "Errno 11001" in t:
        return "Keine Internetverbindung aus dem Tool (Firmen-Netz oder Proxy?)."
    if "407" in t:
        return "Der Firmen-Proxy verlangt eine Anmeldung – bitte die IT fragen."
    return t[:200]


# -----------------------------------------------------------------------------
#  Lesen für die Seite und den Assistenten
# -----------------------------------------------------------------------------
def letzter_lauf():
    try:
        con = _db()
        r = con.execute("SELECT * FROM laeufe ORDER BY zeit DESC LIMIT 1").fetchone()
        con.close()
        return dict(r) if r else None
    except sqlite3.Error:
        return None


def eintraege(tage=60, alle_status=False):
    con = _db()
    grenze = (dt.datetime.now() - dt.timedelta(days=tage)).isoformat()
    sql = "SELECT * FROM eintraege WHERE datum >= ?" + ("" if alle_status else " AND status != 'verworfen'")
    liste = [dict(r) for r in con.execute(sql + " ORDER BY datum DESC", (grenze,))]
    con.close()
    return liste


def themen_im_aufwind(liste=None):
    """[(thema, letzte 30 Tage, 30 Tage davor, Änderung %)] absteigend."""
    liste = liste if liste is not None else eintraege(60, alle_status=True)
    jetzt = dt.datetime.now()
    a, b = jetzt - dt.timedelta(days=30), jetzt - dt.timedelta(days=60)
    zahlen = {}
    for x in liste:
        if not x["thema"]:
            continue
        d = dt.datetime.fromisoformat(x["datum"])
        z = zahlen.setdefault(x["thema"], [0, 0])
        if d >= a:
            z[0] += 1
        elif d >= b:
            z[1] += 1
    erg = [(t, n, v, round((n - v) / v * 100) if v else None) for t, (n, v) in zahlen.items() if n]
    return sorted(erg, key=lambda x: (-(x[1] - x[2]), -x[1]))


def status_setzen(eintrag_id, status):
    con = _db()
    con.execute("UPDATE eintraege SET status=? WHERE id=?", (status, eintrag_id))
    con.commit()
    con.close()


def vormerken(eintrag_id, pm=None):
    """Als Aufgabe beim PM anlegen («Trend prüfen: …») und als vorgemerkt markieren."""
    import pendenzen
    con = _db()
    r = con.execute("SELECT * FROM eintraege WHERE id=?", (eintrag_id,)).fetchone()
    con.close()
    if not r:
        return None
    pm = pm or r["pm"]
    pendenzen.aufgabe_neu(f"Trend prüfen: {r['titel'][:120]}", None, pm, prio="niedrig", quelle="manuell",
                          auftraggeber=r["feed"] or "Trend-Radar")
    status_setzen(eintrag_id, "vorgemerkt")
    return pm


def kurzfassung(pms=None):
    """Kurzer Text für den Assistenten auf der Startseite."""
    e = einstellungen()
    if not e["an"]:
        return ("Der Trend-Radar ist noch ausgeschaltet. Auf der Seite «Trends» kannst du ihn einschalten – er liest "
                "dann täglich Fach-News und neue Matter-Geräte und ordnet sie deinen PMs zu.")
    liste = eintraege(7)
    if not liste:
        return "Im Trend-Radar ist diese Woche noch nichts Neues. Auf der Seite «Trends» kannst du jetzt aktualisieren."
    zeilen = [f"Diese Woche **{len(liste)} neue Einträge** im Trend-Radar."]
    auf = [t for t in themen_im_aufwind() if t[3] is None or t[3] > 0][:3]
    if auf:
        zeilen.append("Im Aufwind: " + ", ".join(f"**{t}**" for t, *_ in auf) + ".")
    pro_pm = {}
    for x in liste:
        if x["pm"]:
            pro_pm.setdefault(x["pm"], []).append(x)
    for pm, l in list(pro_pm.items())[:4]:
        zeilen.append(f"- {pm}: {len(l)} – z.B. «{l[0]['titel'][:70]}»")
    zeilen.append("\nAlles mit Links auf der Seite «Trends».")
    return "\n".join(zeilen)


# -----------------------------------------------------------------------------
#  Täglich automatisch (solange das Tool läuft)
# -----------------------------------------------------------------------------
_dienst = {"thread": None}


def _schleife():
    while True:
        e = einstellungen()
        if e["an"] and not STAND["laeuft"]:
            letzte = letzter_lauf()
            alt = not letzte or dt.datetime.fromisoformat(letzte["zeit"]) < dt.datetime.now() - dt.timedelta(hours=20)
            if alt and dt.datetime.now().hour >= int(e.get("uhrzeit", 7)):
                try:
                    aktualisieren()
                except Exception:  # noqa: BLE001 – nächster Versuch später
                    pass
        time.sleep(1800)


def dienst_starten():
    if _dienst["thread"] is None or not _dienst["thread"].is_alive():
        _dienst["thread"] = threading.Thread(target=_schleife, name="trend-radar", daemon=True)
        _dienst["thread"].start()
