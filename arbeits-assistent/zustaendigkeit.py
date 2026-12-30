"""
zustaendigkeit.py – welcher PM betreut welchen Hersteller und welche Kategorie

Grundlage ist deine eigene Liste (Excel, CSV oder PDF) mit den Spalten
    Code | PM (Kürzel) | HerstellerID | Artikel (Anzahl) | Hersteller | Shop Bezeichnung | Kategorie
Sie wird nur lokal gespeichert (daten/, nicht im Git) und genutzt, um
  - Mails eines Herstellers/Lieferanten automatisch dem richtigen PM zuzuordnen
    (Hersteller- oder Shopname im Absender, in der Absender-Adresse oder im Betreff),
  - Produkte (z.B. im Trend-Radar) über ihre Kategorie dem passenden PM vorzuschlagen.
Betreut ein Hersteller/eine Kategorie mehrere PMs, gewinnt der PM mit den meisten Artikeln.
"""

import io
import re
import sqlite3
from contextlib import closing
from functools import lru_cache

import kern
import lernen
import pendenzen          # legt die Tabelle «zustaendigkeiten» an (pendenzen.SCHEMA)

# Spaltenname in deiner Liste -> internes Feld (Gross/Klein, Leerzeichen, Bindestriche egal)
SPALTEN = {
    "code": "code",
    "pm": "pm_kurz", "pmkurzel": "pm_kurz", "kurzel": "pm_kurz", "productmanager": "pm_kurz",
    "herstellerid": "hersteller_id", "herstellernr": "hersteller_id", "herstellernummer": "hersteller_id",
    "artikel": "artikel", "artike": "artikel", "anzahlartikel": "artikel", "artikelanzahl": "artikel",
    "artikelnichtgesperrt": "artikel", "nichtgesperrt": "artikel", "aktiveartikel": "artikel",
    "hersteller": "hersteller",
    "shopbezeichnung": "shop", "shop": "shop", "shopname": "shop",
    "kategorie": "kategorie", "kategorien": "kategorie",
}
PFLICHT = {"pm_kurz": "PM (Kürzel)"}
WEITERE = {"businesscategory", "bereich"}            # Spalten, die wir kennen, aber nicht brauchen (wichtig fürs PDF-Lesen)

# Rechtsform-Zusätze, die beim Vergleichen von Namen wegfallen
RECHTSFORM = re.compile(r"\b(ag|gmbh|sa|sarl|sàrl|ltd|limited|inc|co|kg|ohg|se|srl|spa|bv|nv|llc|plc|corp|"
                        r"corporation|company|holding|group|gruppe|international|europe|schweiz|suisse|"
                        r"switzerland|deutschland|germany)\b\.?", re.IGNORECASE)
# Namen, die zu allgemein sind, um daran einen Hersteller zu erkennen
ZU_ALLGEMEIN = set("""
led light lights lighting licht leuchten lampen lampe smart home haus electric electro elektro elektronik
technik tech solar power energy energie design pro plus one max mini group service info shop online
brack alltron mail team
""".split())


def _verbindung():
    """Zum Schreiben (legt Tabellen bei Bedarf an)."""
    return pendenzen._verbindung()


def _zeilen(sql, parameter=()):
    """Nur lesen – ohne Tabellen anzulegen, damit es auch mitten in einer anderen Speicherung geht."""
    try:
        with closing(lernen._verbindung()) as con:
            return [dict(z) for z in con.execute(sql, parameter)]
    except sqlite3.OperationalError:          # Tabelle gibt es noch nicht
        return []


def _schluessel(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower().replace("ü", "u").replace("ä", "a").replace("ö", "o"))


def _norm(text):
    """Name zum Vergleichen: klein, ohne Rechtsform und Satzzeichen."""
    t = RECHTSFORM.sub(" ", str(text or "").lower())
    t = re.sub(r"[^\w&+ ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# -----------------------------------------------------------------------------
#  Import
# -----------------------------------------------------------------------------

def lesen(inhalt, dateiname, fortschritt=None):
    """Liste lesen (Excel, CSV oder PDF). Rückgabe: dict(zeilen=[...], fehlende_spalten=[...],
    erkannte_spalten={feld: spalte}, hinweis)."""
    try:
        if dateiname.lower().endswith(".pdf"):
            kopf, reihen, hinweis = _aus_pdf(inhalt, fortschritt)
        else:
            kopf, reihen, hinweis = _aus_tabelle(inhalt, dateiname)
    except Exception as f:  # noqa: BLE001 – kaputte oder geschützte Datei
        raise kern.lesefehler(dateiname, inhalt, f) from f
    zuordnung = {}
    for j, k in enumerate(_schluessel(v) for v in kopf):
        feld = SPALTEN.get(k)
        if feld and feld not in zuordnung:
            zuordnung[feld] = j
    fehlend = [PFLICHT[f] for f in PFLICHT if f not in zuordnung]
    if "hersteller" not in zuordnung and "kategorie" not in zuordnung:
        fehlend.append("Hersteller oder Kategorie")
    zeilen, gerundet = [], 0
    for reihe in reihen:
        z = {f: str(reihe[j]).strip() for f, j in zuordnung.items()}
        if not z.get("pm_kurz") or not (z.get("hersteller") or z.get("kategorie")):
            continue
        try:
            z["artikel"] = int(float(re.sub(r"['’ ]", "", z.get("artikel") or "0")))
        except ValueError:
            z["artikel"] = 0
        if re.fullmatch(r"\d(?:[.,]\d+)?E\+?\d+", z.get("hersteller_id") or ""):      # Excel druckt grosse Nummern als «1E+05»
            z["hersteller_id"] = ""
            gerundet += 1
        zeilen.append(z)
    if gerundet:
        hinweis = " ".join(x for x in (hinweis, f"{gerundet} HerstellerIDs sind im PDF nur gerundet gedruckt («1E+05») und bleiben leer. "
                                       "Für die Zuordnung braucht es sie nicht.") if x)
    return {"zeilen": zeilen, "fehlende_spalten": fehlend, "erkannte_spalten": {f: str(kopf[j]) for f, j in zuordnung.items()},
            "hinweis": hinweis}


def _aus_tabelle(inhalt, dateiname):
    """Excel oder CSV -> (Überschriften, Zeilen, Hinweis)."""
    import pandas as pd
    if dateiname.lower().endswith(".csv"):
        for kodierung in ("utf-8-sig", "cp1252"):
            try:
                df = pd.read_csv(io.BytesIO(inhalt), sep=None, engine="python", encoding=kodierung, dtype=str,
                                 header=None)
                break
            except (UnicodeDecodeError, ValueError):
                continue
        else:
            raise kern.LeseFehler("Die CSV ist nicht lesbar. Öffne sie in Excel und speichere sie als .xlsx.")
    else:
        df = pd.read_excel(io.BytesIO(inhalt), dtype=str, header=None)   # erstes Blatt
    df = df.dropna(how="all").fillna("")
    # Kopfzeile suchen: die Zeile (unter den ersten 20), in der am meisten bekannte Spaltennamen stehen
    beste, treffer = 0, -1
    for i, reihe in enumerate(df.head(20).itertuples(index=False)):
        n = sum(1 for v in reihe if _schluessel(v) in SPALTEN)
        if n > treffer:
            beste, treffer = i, n
    return list(df.iloc[beste]), list(df.iloc[beste + 1:].itertuples(index=False, name=None)), ""


def _aus_pdf(inhalt, fortschritt=None):
    """PDF-Ausdruck der Liste -> (Überschriften, Zeilen, Hinweis). Auch, wenn Excel die Spalten auf mehrere Seiten
    nebeneinander verteilt hat (pdf_tabelle.py setzt sie wieder zusammen)."""
    import pdf_tabelle

    def kennt(name, genau=False):
        k = _schluessel(name)
        return SPALTEN.get(k) or ("bereich" if k in WEITERE else None)
    erg = pdf_tabelle.lesen(inhalt, kennt, fortschritt, kern._texterkennung)
    if not erg["tabellen"]:
        raise kern.LeseFehler("Im PDF ist keine Tabelle zu erkennen" + (" (eingescannt)" if erg["bildseiten"] else "")
                         + ". Am besten geht die Excel-Liste.")
    t = max(erg["tabellen"], key=lambda t: sum(1 for z in t["zeilen"] if z["art"] == "artikel"))
    hinweis = "Das PDF ist eingescannt – bitte die Namen kurz prüfen." if erg["ocr_seiten"] else ""
    return t["namen"], [z["zellen"] for z in t["zeilen"] if z["art"] == "artikel"], hinweis


def speichern(zeilen):
    """Ersetzt die gespeicherte Liste komplett."""
    with closing(_verbindung()) as con, con:
        con.execute("DELETE FROM zustaendigkeiten")
        con.executemany("INSERT INTO zustaendigkeiten (code, pm_kurz, hersteller_id, artikel, hersteller, shop, "
                        "kategorie) VALUES (:code, :pm_kurz, :hersteller_id, :artikel, :hersteller, :shop, :kategorie)",
                        [{"code": z.get("code", ""), "pm_kurz": z["pm_kurz"], "hersteller_id": z.get("hersteller_id", ""),
                          "artikel": z.get("artikel", 0), "hersteller": z.get("hersteller", ""),
                          "shop": z.get("shop", ""), "kategorie": z.get("kategorie", "")} for z in zeilen])
    _index.cache_clear()


def loeschen():
    speichern([])


def alle():
    return _zeilen("SELECT * FROM zustaendigkeiten ORDER BY pm_kurz, hersteller")


def anzahl():
    z = _zeilen("SELECT COUNT(*) AS n FROM zustaendigkeiten")
    return z[0]["n"] if z else 0


def beispiel_hersteller():
    """Hersteller mit den meisten Artikeln, für den Beispielsatz «Wer ist für … zuständig?»; leer ohne Liste."""
    z = _zeilen("SELECT hersteller, SUM(COALESCE(artikel, 0)) AS n FROM zustaendigkeiten WHERE LENGTH(COALESCE(hersteller, '')) BETWEEN 3 AND 18 GROUP BY hersteller ORDER BY n DESC LIMIT 1")
    return z[0]["hersteller"] if z else ""


# -----------------------------------------------------------------------------
#  Kürzel -> PM
# -----------------------------------------------------------------------------

def _passt_kuerzel(k, name):
    """Könnte «MUBE» für «Muriel Beispiel» stehen? Anfang des Vornamens, oder Anfang von Vor- und Nachname zusammen."""
    teile = [_schluessel(t) for t in str(name).split() if _schluessel(t)]
    if len(k) < 2 or not teile:
        return False
    return teile[0].startswith(k) or len(teile) >= 2 and any(
        teile[0].startswith(k[:i]) and teile[-1].startswith(k[i:]) for i in range(1, len(k)))


def pm_zu_kuerzel(kuerzel, liste=None):
    """PM-Name zu einem Kürzel aus der Liste: über die Kurzformen bei «PMs verwalten», sonst über die Anfangsbuchstaben
    des Namens – aber nur, wenn genau ein PM dazu passt."""
    k = _schluessel(kuerzel)
    if not k:
        return None
    liste = pendenzen.pms() if liste is None else liste
    for pm in liste:
        if k in {_schluessel(f) for f in [pm["name"], *pm.get("kurz", [])]}:
            return pm["name"]
    passend = [pm["name"] for pm in liste if _passt_kuerzel(k, pm["name"])]
    return passend[0] if len(passend) == 1 else None


def _kuerzel_tabelle(zeilen):
    """{Kürzel: PM-Name oder None} für alle Kürzel der Liste."""
    liste = pendenzen.pms()
    return {k: pm_zu_kuerzel(k, liste) for k in {z["pm_kurz"] for z in zeilen}}


def unbekannte_kuerzel(zeilen=None):
    """Kürzel in der Liste, die noch keinem PM zugeordnet sind: {kürzel: artikel}."""
    zeilen = alle() if zeilen is None else zeilen
    offen, pms = {}, _kuerzel_tabelle(zeilen)
    for z in zeilen:
        if not pms[z["pm_kurz"]]:
            offen[z["pm_kurz"]] = offen.get(z["pm_kurz"], 0) + (z.get("artikel") or 0)
    return offen


def kuerzel_zuordnen(kuerzel, pm_name):
    """Kürzel bei einem PM als Kurzform eintragen (und bei allen anderen entfernen)."""
    liste = pendenzen.pms()
    for pm in liste:
        if pm["name"] != pm_name:
            pm["kurz"] = [k for k in pm.get("kurz", []) if _schluessel(k) != _schluessel(kuerzel)]
        if pm["name"] == pm_name and kuerzel not in pm.get("kurz", []):
            pm.setdefault("kurz", []).append(kuerzel)
    pendenzen.pms_setzen(liste)
    _index.cache_clear()


# -----------------------------------------------------------------------------
#  Suchen
# -----------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _index():
    """[(muster, kompakt, pm_name, hersteller, artikel)] – längste Namen zuerst (spezifischer gewinnt)."""
    eintraege, zeilen = [], alle()
    pms = _kuerzel_tabelle(zeilen)
    for z in zeilen:
        pm = pms[z["pm_kurz"]]
        if not pm:
            continue
        for name in {z["hersteller"], z["shop"]}:
            n = _norm(name)
            kompakt = n.replace(" ", "")
            if len(kompakt) < 3 or n in ZU_ALLGEMEIN:
                continue
            muster = re.compile(rf"(?<![\w]){re.escape(n)}(?![\w])")
            eintraege.append((muster, kompakt, pm, z["hersteller"] or z["shop"], z["artikel"] or 0))
    eintraege.sort(key=lambda e: -len(e[1]))
    return eintraege


def pm_fuer_text(*texte):
    """PM zu Absender/Adresse/Betreff über die Hersteller-Liste. Rückgabe (pm, hersteller) oder (None, None)."""
    text = _norm(" ".join(str(t or "") for t in texte))
    if not text:
        return None, None
    # Wörter aus Mail-Adressen (max@ledvance.com -> ledvance) als zusätzliche Kandidaten
    domains = {d for d in re.findall(r"@([\w.-]+)", " ".join(str(t or "") for t in texte).lower())}
    domain_woerter = {_schluessel(teil) for d in domains for teil in d.split(".")[:-1] if len(teil) >= 3}
    punkte = {}
    for muster, kompakt, pm, hersteller, artikel in _index():
        if muster.search(text) or kompakt in domain_woerter:
            alt = punkte.get(pm, (0, 0, ""))
            punkte[pm] = (max(alt[0], len(kompakt)), alt[1] + artikel + 1, alt[2] or hersteller)
    if not punkte:
        return None, None
    pm = max(punkte, key=lambda p: (punkte[p][0], punkte[p][1]))   # längster Name, dann meiste Artikel
    return pm, punkte[pm][2]


def kategorien_pro_pm():
    """{pm_name: [(kategorie, artikel), ...]} absteigend nach Artikeln."""
    summen, zeilen = {}, alle()
    pms = _kuerzel_tabelle(zeilen)
    for z in zeilen:
        pm = pms[z["pm_kurz"]]
        if pm and z["kategorie"]:
            summen.setdefault(pm, {}).setdefault(z["kategorie"], 0)
            summen[pm][z["kategorie"]] += z["artikel"] or 0
    return {pm: sorted(k.items(), key=lambda x: -x[1]) for pm, k in summen.items()}


def pm_fuer_kategorie(kategorie):
    """PM mit den meisten Artikeln in dieser Kategorie (genauer Name, sonst enthalten). (pm, kategorie) oder (None, None)."""
    ziel = _norm(kategorie)
    if not ziel:
        return None, None
    beste = None
    for pm, kats in kategorien_pro_pm().items():
        for kat, artikel in kats:
            n = _norm(kat)
            if n == ziel or (len(n) >= 4 and (n in ziel or ziel in n)):
                rang = (n == ziel, artikel)
                if beste is None or rang > beste[0]:
                    beste = (rang, pm, kat)
    return (beste[1], beste[2]) if beste else (None, None)


def uebersicht():
    """Pro Kürzel: PM, Anzahl Hersteller, Artikel, wichtigste Kategorien – für die Anzeige."""
    pro, zeilen = {}, alle()
    pms = _kuerzel_tabelle(zeilen)
    for z in zeilen:
        k = z["pm_kurz"]
        e = pro.setdefault(k, {"kuerzel": k, "pm": pms[k], "hersteller": set(), "artikel": 0, "kat": {}})
        if z["hersteller"]:
            e["hersteller"].add(z["hersteller"])
        e["artikel"] += z["artikel"] or 0
        if z["kategorie"]:
            e["kat"][z["kategorie"]] = e["kat"].get(z["kategorie"], 0) + (z["artikel"] or 0)
    return [{"kuerzel": e["kuerzel"], "pm": e["pm"], "hersteller": len(e["hersteller"]), "artikel": e["artikel"],
             "kategorien": [k for k, _ in sorted(e["kat"].items(), key=lambda x: -x[1])]}
            for e in sorted(pro.values(), key=lambda e: -e["artikel"])]
