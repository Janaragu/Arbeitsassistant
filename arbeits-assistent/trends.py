"""
trends.py – Trend-Radar für Licht & Haustechnik (ohne Oberfläche testbar)

Quellen (alle öffentlich und kostenlos, es werden nur Seiten GELESEN – es wird nichts gesendet):
  - Fach-News als RSS-Feeds (Liste änderbar): neue Produkte, Hersteller-News
  - Matter-Datenbank der Connectivity Standards Alliance (DCL): neu zertifizierte Smart-Home-Geräte
    (Lampen, Schalter, Steckdosen, Sensoren, Thermostate, Beschattung …)
Auswertung lokal auf diesem Laptop (Regeln in trend_regeln.py):
  - nur Meldungen, die zum Sortiment passen (Thema muss im Titel stehen; Staubsauger, Firmennews usw. fallen weg)
  - Zuordnung zum PM über die Kategorien der Zuständigkeitsliste, mit Begründung; Themen ohne PM kommen zu «Andere Themen»
  - «Hersteller schon bei uns», wenn der Hersteller in der Zuständigkeitsliste steht
  - «im Aufwind» = mehr Meldungen in den letzten 30 Tagen als in den 30 Tagen davor
  - optional kurze deutsche Zusammenfassung mit der lokalen KI (kleines Modell)
  - das Bild zum Artikel (trend_bilder.py), im Hintergrund, nachdem die Meldungen da sind
Gespeichert in daten/trends.sqlite und daten/trend_bilder/ (nur öffentliche Meldungen, keine Firmendaten).
"""

import datetime as dt
import email.utils
import hashlib
import html
import json
import queue
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import datenbank
import lernen
import trend_bilder
import trend_regeln

DB = lernen.DATEN / "trends.sqlite"
AGENT = trend_bilder.AGENT
TIMEOUT = 20

FEEDS_STANDARD = [
    {"name": "smarthomeassistent.de", "url": "https://www.smarthomeassistent.de/feed/", "region": "Europa", "an": True},
    {"name": "LED professional", "url": "https://www.led-professional.com/rss.xml", "region": "Europa", "an": True},
    {"name": "Matter Alpha", "url": "https://www.matteralpha.com/feed", "region": "Welt", "an": True},
    {"name": "Baulinks Licht", "url": "https://www.baulinks.de/rssfeed/bauportale/licht.rss", "region": "Europa", "an": True},
    {"name": "Baulinks Haustechnik", "url": "https://www.baulinks.de/rssfeed/bauportale/haustechnik.rss", "region": "Europa", "an": True},
    {"name": "Baulinks Photovoltaik", "url": "https://www.baulinks.de/rssfeed/erneuerbare-energien/photovoltaik.rss", "region": "Europa", "an": True},
    {"name": "electrive Laden", "url": "https://www.electrive.net/category/energie-infrastruktur/feed/", "region": "Europa", "an": True},
]
FEEDS_STAND = 2               # erhöhen, wenn Standard-Quellen dazukommen: sie werden dann einmal ergänzt
DCL = "https://on.dcl.csa-iot.org/dcl"
STANDARD = {"an": False, "matter": True, "feeds": FEEDS_STANDARD, "feeds_stand": 1, "ki": True, "bilder": True, "uhrzeit": 7, "unbekannte": False, "ausblenden": []}
THEMEN = trend_regeln.THEMEN

# Matter-Gerätetypen (aus der Matter-Spezifikation), die zu Licht & Haustechnik passen
LICHT, SMART, SICHER = "Smarte Beleuchtung", "Smart Home & Automation", "Sicherheit & Zutritt"
GERAETETYPEN = {
    0x0100: ("Lampe ein/aus", LICHT), 0x0101: ("Dimmbare Lampe", LICHT), 0x010C: ("Lampe mit Farbtemperatur", LICHT),
    0x010D: ("Farbige Lampe (RGBW)", LICHT), 0x010A: ("Zwischenstecker", SMART), 0x010B: ("Dimmbarer Zwischenstecker", SMART),
    0x0103: ("Lichtschalter", SMART), 0x0104: ("Dimmer-Schalter", SMART), 0x0105: ("Farb-Dimmer-Schalter", SMART),
    0x010F: ("Unterputz-Schaltaktor", SMART), 0x0110: ("Unterputz-Dimmaktor", SMART), 0x000F: ("Taster", SMART),
    0x0107: ("Präsenzmelder", SMART), 0x0106: ("Lichtsensor", SMART), 0x0015: ("Kontaktsensor", SMART), 0x0302: ("Temperatursensor", SMART),
    0x0307: ("Feuchtesensor", SMART), 0x0301: ("Thermostat", SMART), 0x0202: ("Rollladen / Beschattung", SMART), 0x000A: ("Türschloss", SICHER),
    0x0076: ("Rauch-/CO-Melder", "Rauch- & CO-Melder"), 0x000E: ("Bridge", SMART), 0x0510: ("Energiemessung", SMART),
    0x050C: ("Wallbox (E-Auto)", "E-Mobilität"),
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
    if "feeds" in e and e.get("feeds_stand", 1) < FEEDS_STAND:         # neue Standard-Quellen einmal dazunehmen
        da = {f.get("url") for f in e["feeds"]}
        e["feeds"] = e["feeds"] + [f for f in FEEDS_STANDARD if f["url"] not in da]
        e["feeds_stand"] = FEEDS_STAND
        lernen.wert_setzen("trends", json.dumps(e, ensure_ascii=False))
    return {**STANDARD, **e}


def einstellungen_setzen(**neu):
    e = {**einstellungen(), **{k: v for k, v in neu.items() if k in STANDARD}}
    lernen.wert_setzen("trends", json.dumps(e, ensure_ascii=False))
    if e["an"]:
        dienst_starten()
        bilder_starten(sofort=True)
    return e


def _db():
    return datenbank.verbinden(DB, "trends", _tabellen)


def _tabellen(con):
    con.executescript("""
        CREATE TABLE IF NOT EXISTS eintraege (
            id TEXT PRIMARY KEY, quelle TEXT, feed TEXT, region TEXT, titel TEXT, kurz TEXT, link TEXT,
            datum TEXT, hersteller TEXT, bei_uns INTEGER DEFAULT 0, thema TEXT, geraet TEXT, pm TEXT,
            status TEXT DEFAULT 'neu', gefunden TEXT, ki INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS i_datum ON eintraege(datum);
        CREATE TABLE IF NOT EXISTS hersteller (vid INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE IF NOT EXISTS laeufe (zeit TEXT, neu INTEGER, fehler TEXT);
    """)
    da = {r["name"] for r in con.execute("PRAGMA table_info(eintraege)")}
    # später dazugekommen: Originaltext, Begründung, weitere PMs, von Hand zugeordnet, bekannter Hersteller
    # und zum Bild: Adressen aus dem Feed, das Bild selbst (Masse als JSON, '-' = es gibt keins), woher es ist, letzter Versuch, Anzahl Versuche
    for spalte, typ in (("text", "TEXT"), ("grund", "TEXT DEFAULT ''"), ("auch", "TEXT DEFAULT ''"), ("fest", "INTEGER DEFAULT 0"), ("bekannt", "INTEGER DEFAULT 1"),
                        ("bilder", "TEXT"), ("bild", "TEXT DEFAULT ''"), ("bild_url", "TEXT DEFAULT ''"), ("bild_zeit", "TEXT DEFAULT ''"), ("bild_mal", "INTEGER DEFAULT 0")):
        if spalte not in da:
            con.execute(f"ALTER TABLE eintraege ADD COLUMN {spalte} {typ}")
    con.commit()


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
    """RSS 2.0 oder Atom -> [{titel, link, datum, text, bilder}]"""
    wurzel = ET.fromstring(inhalt)
    atom = "{http://www.w3.org/2005/Atom}"
    eintraege = []
    for item in wurzel.iter("item"):
        eintraege.append({"titel": _sauber(item.findtext("title")), "link": (item.findtext("link") or "").strip(),
                          "datum": _datum(item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date")),
                          "text": _sauber(item.findtext("description") or "", 600), "bilder": trend_bilder.aus_feed(item, (item.findtext("link") or "").strip())})
    for e in wurzel.iter(f"{atom}entry"):
        link = e.find(f"{atom}link")
        eintraege.append({"titel": _sauber(e.findtext(f"{atom}title")), "link": link.get("href", "") if link is not None else "",
                          "datum": _datum(e.findtext(f"{atom}updated") or e.findtext(f"{atom}published")),
                          "text": _sauber(e.findtext(f"{atom}summary") or e.findtext(f"{atom}content") or "", 600),
                          "bilder": trend_bilder.aus_feed(e, link.get("href", "") if link is not None else "")})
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
#  Einordnen (Regeln: trend_regeln.py)
# -----------------------------------------------------------------------------
REGELN_STAND = "3"            # erhöhen, wenn sich trend_regeln.py ändert: gespeicherte Meldungen werden neu eingeordnet


def _bewerten(zuordner, quelle, titel, text, hersteller, thema, ausblenden):
    """-> {thema, pm, auch, grund, bei_uns, hersteller, bekannt} oder None (passt nicht zum Sortiment)."""
    if quelle == "matter":                       # Gerätetyp steht fest, der Titel ist oft nur eine Typennummer
        if ausblenden and trend_regeln.einordnen(f"Neue LED {hersteller} {titel}", "", ausblenden)[0] is None:
            return None
        q = zuordner.zuordnen(titel, thema, hersteller)
        return {**q, "bekannt": q["bei_uns"] or trend_regeln.bekannte_marke(hersteller)}
    q = zuordner.pruefen(titel, text, ausblenden)
    return q and {**q, "bekannt": True}


def neu_einordnen():
    """Alle gespeicherten Meldungen nochmals einordnen (neue Zuständigkeitsliste, andere Regeln). Was nicht mehr passt, fällt weg –
    ausser es ist vorgemerkt oder von dir zugeordnet. Rückgabe: Anzahl entfernter Meldungen."""
    zuordner, ausblenden, weg = trend_regeln.Zuordner(), einstellungen().get("ausblenden") or [], 0
    themen = {geraet: thema for geraet, thema in GERAETETYPEN.values()}
    con = _db()
    try:
        for r in con.execute("SELECT * FROM eintraege").fetchall():
            hersteller = r["hersteller"] if r["quelle"] == "matter" else ""
            q = _bewerten(zuordner, r["quelle"], r["titel"], r["text"] or ("" if r["ki"] else r["kurz"]), hersteller, themen.get(r["geraet"], r["thema"]), ausblenden)
            if q is None:
                if r["status"] != "vorgemerkt" and not r["fest"]:
                    con.execute("DELETE FROM eintraege WHERE id=?", (r["id"],))
                    weg += 1
                continue
            con.execute("UPDATE eintraege SET thema=?, hersteller=?, bei_uns=?, bekannt=?, pm=?, grund=?, auch=? WHERE id=?",
                        (q["thema"], q["hersteller"], int(q["bei_uns"]), int(q["bekannt"]), r["pm"] if r["fest"] else q["pm"],
                         r["grund"] if r["fest"] else q["grund"], json.dumps([x for x in q["auch"] if x != q["pm"]], ensure_ascii=False), r["id"]))
        con.commit()
    finally:
        con.close()
    lernen.wert_setzen("trends_regeln", REGELN_STAND)
    return weg


def bereit():
    """Beim ersten Öffnen nach einem Update: gespeicherte Meldungen nach den neuen Regeln einordnen."""
    if DB.exists() and lernen.wert("trends_regeln") != REGELN_STAND:
        neu_einordnen()


def pm_setzen(eintrag_id, pm):
    """Eine Meldung von Hand einem PM geben (pm None = niemand). Rückgabe: Thema der Meldung."""
    con = _db()
    r = con.execute("SELECT thema FROM eintraege WHERE id=?", (eintrag_id,)).fetchone()
    con.execute("UPDATE eintraege SET pm=?, fest=1, grund='von dir zugeordnet' WHERE id=?", (pm or None, eintrag_id))
    con.commit()
    con.close()
    return r["thema"] if r else None


def thema_pm_setzen(thema, pm):
    """«Smarte Beleuchtung» immer zu diesem PM (None = wieder nach deiner Liste, «-» = niemand)."""
    trend_regeln.eigene_wahl_setzen(thema, pm)
    neu_einordnen()


KI_SYSTEM = ("Du hilfst einem Product Manager Assistant (Licht & Haustechnik, Schweizer Onlinehändler). Fasse eine "
             "Fach-Meldung in EINEM kurzen deutschen Satz zusammen (Schweizer Schreibweise, ss statt ß) und sage, ob "
             "sie für das Sortiment interessant ist (neues Produkt, Trend, Preis- oder Marktänderung).")
KI_SCHEMA = {"type": "object", "properties": {"satz": {"type": "string"}, "interessant": {"type": "boolean"}},
             "required": ["satz", "interessant"]}


def _ki_satz(titel, text):
    import ki
    try:
        with ki.im_hintergrund():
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
    zuordner, ausblenden = trend_regeln.Zuordner(), e.get("ausblenden") or []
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
                    if x["bilder"]:                # gespeichert, bevor es Bilder gab: die Adresse nachtragen und nochmals suchen
                        con.execute("UPDATE eintraege SET bilder=?, bild=CASE bild WHEN '-' THEN '' ELSE bild END WHERE id=? AND bilder IS NULL", (json.dumps(x["bilder"]), i))
                    continue
                q = _bewerten(zuordner, "news", x["titel"], x["text"], "", None, ausblenden)
                if q is None:                      # passt nicht zum Sortiment: nicht merken
                    bekannt.add(i)
                    continue
                kurz, ki_genutzt = x["text"][:260], 0
                if q["pm"] and ki_frei > 0:
                    satz, _ = _ki_satz(x["titel"], x["text"])
                    ki_frei -= 1
                    if satz:
                        kurz, ki_genutzt = satz, 1
                _speichern(con, q, id=i, quelle="news", feed=f["name"], region=f.get("region", "Welt"), titel=x["titel"], kurz=kurz, text=x["text"],
                           link=x["link"], datum=(x["datum"] or jetzt).isoformat(timespec="minutes"), gefunden=jetzt.isoformat(timespec="minutes"), ki=ki_genutzt,
                           bilder=json.dumps(x["bilder"]))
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
                    q = _bewerten(zuordner, "matter", g["titel"], "", g["hersteller"], g["thema"], ausblenden)
                    if q is None:
                        continue
                    _speichern(con, q, id=i, quelle="matter", feed="Matter-Datenbank", region="Welt", titel=g["titel"], geraet=g["geraet"], text="",
                               kurz=f"{g['geraet']} von {g['hersteller'] or 'unbekanntem Hersteller'}, neu Matter-zertifiziert.", link=g["link"],
                               datum=g["datum"].isoformat(timespec="minutes"), gefunden=jetzt.isoformat(timespec="minutes"), ki=0)
                    bekannt.add(i)
                    neu += 1
                con.commit()
            except Exception as fe:  # noqa: BLE001
                fehler["Matter-Datenbank"] = _fehlertext(fe)
        grenze = (jetzt - dt.timedelta(days=365)).isoformat()
        con.execute("DELETE FROM eintraege WHERE datum < ? AND status != 'vorgemerkt'", (grenze,))
        con.execute("UPDATE eintraege SET bild_zeit='' WHERE COALESCE(bild, '') = ''")                    # das Netz geht: fehlende Bilder gleich nochmals versuchen
        con.execute("INSERT INTO laeufe VALUES (?,?,?)", (jetzt.isoformat(timespec="minutes"), neu,
                                                         json.dumps(fehler, ensure_ascii=False)))
        con.commit()
    finally:
        con.close()
        with _lock:
            STAND.update(laeuft=False, text="", fehler=fehler, letzte=jetzt)
    if holen_fn is None:
        bilder_starten(sofort=True)
    return {"neu": neu, "fehler": fehler}


def _speichern(con, q, **werte):
    werte.update(thema=q["thema"], hersteller=q["hersteller"], bei_uns=int(q["bei_uns"]), bekannt=int(q["bekannt"]), pm=q["pm"], grund=q["grund"],
                 auch=json.dumps([x for x in q["auch"] if x != q["pm"]], ensure_ascii=False))
    con.execute(f"INSERT OR IGNORE INTO eintraege ({', '.join(werte)}) VALUES ({', '.join('?' * len(werte))})", list(werte.values()))


def _fehlertext(f):
    t = str(f)
    if "getaddrinfo" in t or "Name or service" in t or "timed out" in t or "Errno 11001" in t:
        return "Keine Internetverbindung aus dem Tool (Firmen-Netz oder Proxy?)."
    if "407" in t:
        return "Der Firmen-Proxy verlangt eine Anmeldung – bitte die IT fragen."
    return t[:200]


# -----------------------------------------------------------------------------
#  Bilder zu den Artikeln, im Hintergrund
# -----------------------------------------------------------------------------
BILDER_TAGE, BILD_VERSUCHE, BILD_PAUSE = 60, 4, dt.timedelta(hours=6)      # nur was die Seite zeigt; klappt es nicht, später nochmals
PLATZHALTER_AB = 4            # dasselbe Bild bei so vielen Meldungen ist das Standardbild der Quelle, kein Artikelbild
_bilder = {"faden": None, "offen": 0, "frueh": 0.0}


def _bilder_offen():
    """Meldungen, zu denen noch ein Bild gesucht wird: zuerst die für deine PMs, die neuesten voran."""
    jetzt = dt.datetime.now()
    con = _db()
    try:
        return [dict(z) for z in con.execute(
            "SELECT id, quelle, link, bilder FROM eintraege WHERE datum >= ? AND status != 'verworfen' AND COALESCE(bild, '') = '' AND bild_mal < ? AND COALESCE(bild_zeit, '') < ?"
            + ("" if einstellungen().get("unbekannte") else " AND (bekannt = 1 OR status = 'vorgemerkt')") + " ORDER BY pm IS NULL, datum DESC LIMIT 400",
            ((jetzt - dt.timedelta(days=BILDER_TAGE)).isoformat(), BILD_VERSUCHE, (jetzt - BILD_PAUSE).isoformat()))]
    finally:
        con.close()


def _bild_holen(z, lesen=trend_bilder.laden):
    """Bild zu einer Meldung suchen, ablegen und merken. Der Versuch zählt immer, auch wenn etwas schiefgeht."""
    stand, url = "", ""
    try:
        kandidaten = [tuple(x) for x in json.loads(z["bilder"] or "[]")]
        b, spaeter = trend_bilder.suchen(z["link"], kandidaten, z["quelle"] != "matter" or trend_bilder.eigene_seite(z["link"]), lesen)
        stand, url = (trend_bilder.ablegen(z["id"], b), b["url"]) if b else ("" if spaeter else "-", "")
    finally:
        con = _db()
        con.execute("UPDATE eintraege SET bild=?, bild_url=?, bild_zeit=?, bild_mal=bild_mal+1 WHERE id=?", (stand, url, dt.datetime.now().isoformat(timespec="seconds"), z["id"]))
        con.commit()
        con.close()
    return bool(url)


def bilder_holen(lesen=trend_bilder.laden, pause=0.3):
    """Alle fehlenden Bilder holen. Vier Seiten gleichzeitig, dieselbe Seite schön der Reihe nach. Rückgabe: Anzahl gefundener Bilder."""
    offen, seiten, gefunden = _bilder_offen(), {}, []
    for z in offen:
        seiten.setdefault(urllib.parse.urlsplit(z["link"] or "").netloc, []).append(z)
    _bilder["offen"] = len(offen)
    arbeit = queue.SimpleQueue()
    for liste in seiten.values():
        arbeit.put(liste)

    def arbeiten():
        while True:
            try:
                liste = arbeit.get_nowait()
            except queue.Empty:
                break
            for z in liste:
                try:
                    if _bild_holen(z, lesen):
                        gefunden.append(z["id"])
                except Exception:  # noqa: BLE001 – ein Bild darf die anderen nicht aufhalten
                    pass
                with _lock:
                    _bilder["offen"] -= 1
                time.sleep(pause)
        datenbank.alle_schliessen()
    faeden = [threading.Thread(target=arbeiten, name=f"trend-bild-{i}", daemon=True) for i in range(min(4, len(seiten)))]      # daemon: beim Schliessen wartet niemand darauf
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    _bilder["frueh"] = time.time() + 60
    grenze = (dt.datetime.now() - dt.timedelta(days=BILDER_TAGE + 30)).isoformat()
    con = _db()
    trend_bilder.aufraeumen({z["id"] for z in con.execute("SELECT id FROM eintraege WHERE datum >= ? OR status = 'vorgemerkt'", (grenze,))})
    con.close()
    return len(gefunden)


def bilder_starten(sofort=False):
    """Fehlen noch Bilder, holt sie ein Faden im Hintergrund. Rückgabe: wie viele noch offen sind."""
    e = einstellungen()
    if not e["an"] or not e.get("bilder", True):
        return 0
    with _lock:
        if _bilder["faden"] and _bilder["faden"].is_alive():
            return max(0, _bilder["offen"])
    if not sofort and time.time() < _bilder["frueh"]:              # die Seite fragt alle paar Sekunden nach
        return 0
    offen = len(_bilder_offen())
    if offen:
        with _lock:
            if not (_bilder["faden"] and _bilder["faden"].is_alive()):
                _bilder.update(faden=threading.Thread(target=bilder_holen, name="trend-bilder", daemon=True), offen=offen)
                _bilder["faden"].start()
    return offen


def bild_vergessen(eintrag_id):
    """Die Datei ist weg (Ordner geleert): beim nächsten Mal neu holen."""
    con = _db()
    con.execute("UPDATE eintraege SET bild='', bild_zeit='', bild_mal=0 WHERE id=? AND bild != '-'", (eintrag_id,))
    con.commit()
    con.close()


def _fuer_anzeige(x, platzhalter, zeigen):
    """Aus den Spalten der Datenbank wird «bild»: {b, h, frei, v} oder None. Der Link ist sicher anklickbar."""
    x["link"] = trend_bilder.web_link(x["link"])
    for k in ("bilder", "bild_zeit", "bild_mal"):
        x.pop(k, None)
    url, roh = x.pop("bild_url", ""), x.get("bild") or ""
    x["bild"] = json.loads(roh) if zeigen and roh.startswith("{") and url not in platzhalter else None
    return x


def _platzhalter(con):
    grenze = (dt.datetime.now() - dt.timedelta(days=BILDER_TAGE)).isoformat()
    return {z["bild_url"] for z in con.execute("SELECT bild_url FROM eintraege WHERE bild_url != '' AND datum >= ? GROUP BY bild_url HAVING COUNT(*) >= ?", (grenze, PLATZHALTER_AB))}


def zu_aufgaben(aufgaben):
    """Aufgaben «Trend prüfen: …» bekommen die Meldung dazu (Bild, Link, worum es geht)."""
    meine = [a for a in aufgaben if (a.get("text") or "").startswith(PRUEFEN) or (a.get("details") or {}).get("trend")]
    if not meine or not DB.exists():
        return aufgaben
    con = _db()
    try:
        platzhalter, zeigen = _platzhalter(con), einstellungen().get("bilder", True)
        for a in meine:
            z = con.execute("SELECT * FROM eintraege WHERE id=?", ((a.get("details") or {}).get("trend"),)).fetchone() \
                or con.execute("SELECT * FROM eintraege WHERE status='vorgemerkt' AND substr(titel, 1, 120)=?", (a["text"][len(PRUEFEN):],)).fetchone()
            if z:
                x = _fuer_anzeige(dict(z), platzhalter, zeigen)
                a["trend"] = {k: x[k] for k in ("id", "titel", "kurz", "link", "feed", "quelle", "geraet", "thema", "datum", "bild")}
    finally:
        con.close()
    return aufgaben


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


def eintraege(tage=60, alle_status=False, unbekannte=None):
    """Gespeicherte Meldungen, neueste zuerst. Geräte unbekannter Hersteller nur, wenn eingeschaltet («unbekannte»)."""
    unbekannte = einstellungen().get("unbekannte") if unbekannte is None else unbekannte
    con = _db()
    grenze = (dt.datetime.now() - dt.timedelta(days=tage)).isoformat()
    sql = "SELECT * FROM eintraege WHERE datum >= ?" + ("" if alle_status else " AND status != 'verworfen'") + ("" if unbekannte else " AND (bekannt = 1 OR status = 'vorgemerkt')")
    platzhalter, zeigen = _platzhalter(con), einstellungen().get("bilder", True)
    liste = [_fuer_anzeige(dict(r), platzhalter, zeigen) for r in con.execute(sql + " ORDER BY datum DESC", (grenze,))]
    con.close()
    for x in liste:
        x.pop("text", None)
        try:
            x["auch"] = json.loads(x["auch"] or "[]")
        except ValueError:
            x["auch"] = []
    return liste


def themen_im_aufwind(liste=None):
    """[(thema, letzte 30 Tage, 30 Tage davor, Änderung %)] absteigend."""
    liste = liste if liste is not None else eintraege(60, alle_status=True)
    jetzt = dt.datetime.now()
    a, b = jetzt - dt.timedelta(days=30), jetzt - dt.timedelta(days=60)
    zahlen = {}
    for x in liste:
        if not x["thema"] or not x["pm"]:            # nur Themen, die jemand betreut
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


PRUEFEN = "Trend prüfen: "


def vormerken(eintrag_id, pm=None):
    """Als Aufgabe beim PM anlegen («Trend prüfen: …») und als vorgemerkt markieren."""
    import pendenzen
    con = _db()
    r = con.execute("SELECT * FROM eintraege WHERE id=?", (eintrag_id,)).fetchone()
    con.close()
    if not r:
        return None
    pm = pm or r["pm"]
    pendenzen.aufgabe_neu(PRUEFEN + r["titel"][:120], None, pm, prio="niedrig", quelle="manuell",
                          auftraggeber=r["feed"] or "Trends", details={"trend": eintrag_id})
    status_setzen(eintrag_id, "vorgemerkt")
    return pm


def zuletzt_gesehen(profil_id):
    """Wann diese Person die Trends zuletzt offen hatte; beim ersten Mal gelten zwei Tage."""
    return lernen.wert(f"trends_gesehen:{profil_id}") or (dt.datetime.now() - dt.timedelta(days=2)).isoformat()


def fuer_start(profil_id, pms=(), anzahl=3):
    """Für Startseite und Kopfzeile: {an, neu (seit dem letzten Besuch dieser Person), eintraege}. pms leer = alle."""
    if not einstellungen()["an"]:
        return {"an": False, "neu": 0, "eintraege": []}
    bereit()
    liste = [x for x in eintraege(30) if x["status"] == "neu" and x["pm"] and (not pms or x["pm"] in pms)]
    gesehen = zuletzt_gesehen(profil_id)
    return {"an": True, "neu": sum(1 for x in liste if (x["gefunden"] or "") > gesehen), "eintraege": liste[:anzahl]}


def gesehen_merken(profil_id):
    lernen.wert_setzen(f"trends_gesehen:{profil_id}", dt.datetime.now().isoformat())


def kurzfassung(pms=None):
    """Kurzer Text für den Assistenten auf der Startseite."""
    e = einstellungen()
    if not e["an"]:
        return ("Die Trends sind noch ausgeschaltet. Auf der Seite «Trends» kannst du sie einschalten. Dann lese ich täglich "
                "Fach-News und neue Matter-Geräte und ordne sie deinen PMs zu.")
    bereit()
    liste = [x for x in eintraege(7) if x["pm"]]
    if not liste:
        return "Diese Woche ist noch nichts Neues für deine PMs dabei. Auf der Seite «Trends» kannst du jetzt aktualisieren."
    zeilen = [f"Diese Woche **{len(liste)} neue {'Meldung' if len(liste) == 1 else 'Meldungen'}** für deine PMs."]
    auf = [t for t in themen_im_aufwind() if t[3] is None or t[3] > 0][:3]
    if auf:
        zeilen.append("Im Aufwind: " + ", ".join(f"**{t}**" for t, *_ in auf) + ".")
    pro_pm = {}
    for x in liste:
        if x["pm"]:
            pro_pm.setdefault(x["pm"], []).append(x)
    for pm, l in list(pro_pm.items())[:4]:
        zeilen.append(f"- {pm}: {len(l)}, zum Beispiel «{l[0]['titel'][:70]}»")
    return "\n".join(zeilen)


# -----------------------------------------------------------------------------
#  Täglich automatisch (solange das Tool läuft)
# -----------------------------------------------------------------------------
_dienst = {"thread": None}


def _schleife():
    try:
        bilder_starten()                                           # was beim letzten Mal nicht fertig wurde
    except Exception:  # noqa: BLE001 – die Meldungen gehen vor
        pass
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
