"""
trend_regeln.py – Welche Meldung passt zu welchem PM? (Regeln für den Trend-Radar, ohne Internet testbar)

  1. einordnen(titel, text)   Um welches Thema geht es? Zählt vor allem, was im TITEL steht. None = kein Thema aus unserem
                              Sortiment (Staubsauger, Fernseher, Firmen- und Projektnews …) -> wird nicht gezeigt.
  2. thema_pms()              Wer betreut welches Thema? Aus den Kategorien deiner Zuständigkeitsliste: Der PM mit den meisten
                              Artikeln in den passenden Kategorien. Von Hand änderbar (Einstellung «thema_pm»).
  3. zuordnen(...)            PM und Grund für eine Meldung. Nennt der Titel einen Hersteller, den ein PM betreut, geht dieser vor.

Themen, die in deiner Liste niemand betreut, bekommen keinen PM – lieber keiner als der falsche.
"""

import json
import re

import lernen
import zustaendigkeit

# Thema -> Wörter im Titel/Text · Kategorien der Zuständigkeitsliste · Ersatz, wenn niemand das Thema betreut
THEMEN = {
    "E-Mobilität": {
        "worte": r"wall ?box\w*|ladestation\w*|ladesäule\w*|ladepunkt\w*|ev[- ]charg\w+|charging station|\bevse\b|typ-?2|ladekabel|bidirektional\w* lad\w+|"
                 r"vehicle[- ]to[- ](?:grid|home)|\bv2[hg]\b|e-?mobilit\w+|ladeinfrastruktur|id\. ?charger|home charger|autoladekabel|notladekabel",
        "kategorien": r"e-?mobil|elektromobil|ladestation|wallbox"},
    "Solar & Speicher": {
        "worte": r"solar(?!-?\w*(?:leucht|lampe|licht|light|lamp|kamera|cam|strahler))\w*|photovolta\w+|\bpv\b|pv-\w+|balkonkraftwerk\w*|wechselrichter\w*|\binverter\b|batteriespeicher\w*|heimspeicher\w*|stromspeicher\w*|"
                 r"power ?stations?|energiespeicher\w*|home battery|battery storage|plug-in solar",
        "kategorien": r"solar|photovolt|\bpv\b|power ?station|speicher"},
    "Rauch- & CO-Melder": {
        "worte": r"rauch(?:warn)?melder\w*|smoke (?:alarm|detector)s?|smoke co\b|co-?(?:warn)?melder|kohlenmonoxid\w*|hitzemelder|wärmemelder|brandmelde\w*",
        "kategorien": r"rauch|wärmemelder|co-?melder", "ersatz": ("Brandschutz", "Sicherheit & Zutritt")},
    "Brandschutz": {
        "worte": r"feuerlösch\w+|brandschutz\w*|löschdecke\w*|brandfrüh\w+|fire extinguishers?|brandabschottung\w*",
        "kategorien": r"brandschutz|feuer|lösch", "ersatz": ("Rauch- & CO-Melder", "Sicherheit & Zutritt")},
    "Sicherheit & Zutritt": {
        "worte": r"(?:überwachungs|aussen|außen|innen|sicherheits|akku|solar|türklingel|ip-?)?kameras?|(?:security |outdoor |indoor |doorbell )?cam(?:era)?s?|"
                 r"tür(?:schl[oö]ss\w*|klingel\w*|sprech\w*|öffner|kommunikation\w*|station\w*)|(?:smart|door) ?locks?|\block (?:pro|ultra|gen)|video ?doorbells?|"
                 r"doorbells?|gegensprech\w+|\bintercom\w*|alarmanlage\w*|alarm system\w*|zutritt\w*|schlie(?:ss|ß)zylinder|einbruch\w*|keypad",
        "kategorien": r"sicherheit|zutritt|alarm|überwach|kamera|türcontroller|türsprech"},
    "Smarte Beleuchtung": {
        "worte": r"philips hue|\bhue\b(?! sync)|nanoleaf|\bwiz\b|lifx|\bwled\b|smart(?:e|er|es|en)? (?:bulb|light|lamp|lighting|leuchte|lampe|licht|beleuchtung|led)\w*|"
                 r"intelligente? beleuchtung|govee[- ](?:lamp|leucht|licht|light)\w*",
        "kategorien": r"(?:intelligent|smart)\w* ?(?:beleucht|licht|leucht|lampe)", "ersatz": ("Smart Home & Automation", "Beleuchtung")},
    "Beleuchtung": {
        "worte": r"\w*leuchten?\b|\w*lampen?\b|leuchtmittel\w*|leuchtstoff\w*|luminaires?|downlights?|\bled\b|leds\b|led-\w+|\w*beleuchtung\w*|\blighting\b|\w*strahler\w*|spotlights?|"
                 r"floodlights?|\blamps?\b|light ?strips?|\w*lichtband\w*|lichtkette\w*|lichtleiste\w*|glühbirne\w*|glühlampe\w*|\bbulbs?\b|\be27\b|\bgu10\b|"
                 r"tunable white|human centric|stromschiene\w*|hallenstrahler|lichtsystem\w*|\blights?\b|lichtkanal\w*",
        "kategorien": r"beleucht|leuchte|lampe|\bled\b|leuchtmittel"},
    "Beschattung": {
        "worte": r"roll?laden\w*|rollläden|jalousie\w*|\bstoren?\b|beschattung\w*|\bblinds?\b|roller shades?|\bshades?\b|window covering\w*|vorhang\w*|curtains?|markise\w*|shutter",
        "kategorien": r"beschatt|storen|roll?laden|sonnenschutz"},
    "Heizung & Klima": {
        "worte": r"\w*thermostat\w*|heizung\w*|heizkörper\w*|heizlüfter\w*|wärmepumpe\w*|heat pumps?|klimaanlage\w*|klimagerät\w*|air condition\w*|\bhvac\b|ventilator\w*|"
                 r"luftreiniger|air purifiers?|luftentfeuchter|lüftung\w*|fussbodenheizung|fußbodenheizung",
        "kategorien": r"heiz|klima|lüftung|ventilat"},
    "Messgeräte": {
        "worte": r"messgerät\w*|multimeter\w*|stromzähler\w*|energiemess\w*|energy (?:meter|monitor)s?|smart meter\w*|stromqualität|leistungsmesser|strommess\w*|"
                 r"wärmebildkamera\w*|prüfgerät\w*",
        "kategorien": r"messger|messtechnik|prüfger", "ersatz": ("Elektroinstallation",)},
    "Kabel & Steckerleisten": {
        "worte": r"steckdosenleiste\w*|steckerleiste\w*|mehrfachstecker|verlängerungskabel\w*|kabelrolle\w*|kabeltrommel\w*|reise(?:adapter|stecker)\w*|travel adapters?|"
                 r"power strips?|extension cords?|kabelkanal\w*|kabelbinder|kabelmanagement|installationskabel\w*",
        "kategorien": r"kabel|steckerleiste|steckdosenleiste|adapter|reisezub", "ersatz": ("Elektroinstallation",)},
    "Netzteile & Ladegeräte": {
        "worte": r"netzteil\w*|\busb-?c?[- ]ladegerät\w*|gan[- ](?:charger|ladegerät|netzteil)\w*|power supply|power supplies|power ?banks?|led-?treiber|led drivers?",
        "kategorien": r"netzteil|ladeger|stromversorg", "ersatz": ("Kabel & Steckerleisten", "Elektroinstallation")},
    "Elektroinstallation": {
        "worte": r"\w*(?:licht|wand|zwischen|serien|wipp|kipp|fi-?)schalter\w*|\bschalter\w*|zwischenstecker\w*|dimmer\w*|\btaster\w*|unterputz\w*|aufputz\w*|schaltaktor\w*|\baktoren?\b|"
                 r"\brelais\b|\brelays?\b|sicherungs(?:kasten|automat|halter)\w*|verteiler(?:kasten|schrank)?\b|schaltanlage\w*|leitungsschutz\w*|überspannungsschutz|"
                 r"elektroinstallation\w*|\bknx\b|hutschiene\w*|din[- ]rail|\w*steckdosen?\b|(?:präsenz|bewegungs)melder\w*|(?:wall|light|dimmer) switch\w*|\bin-wall\b",
        "kategorien": r"elektro ?installation|installationsmaterial|schutzgerät|schaltgerät|schalter|steckdose(?!nleiste)|elektrozubehör|\bknx\b"},
    "Smart Home & Automation": {
        "worte": r"smart[- ]?homes?\w*|\bmatter\b|\bthread\b|zigbee|z-?wave|home assistant|\bhomey\b|homekit|smart ?things|smart (?:plug|sensor|switch|button|hub|speaker display)s?|"
                 r"\bplugs?\b|\bhubs?\b|\bbridge\b|hausautomat\w+|home automation|gebäudeautomat\w+|(?:motion|presence|contact|occupancy|temperature) sensors?|"
                 r"\w*sensoren?\b|\bsensors?\b|alexa|smarte?[rsn]? \w+",
        "kategorien": r"smart ?home|home ?automation|hausautomat|gebäudeautomat|haussteuerung"},
}
SMART = re.compile(r"(?i)\b(?:govee|nanoleaf|lifx|wiz|yeelight|innr|aqara|shelly|sonoff|switchbot|meross|homey|tuya|tapo|homematic|zemismart|tado)\b|\bsmart|matter\b|zigbee|\bthread\b|z-?wave|wi-?fi|\bwlan\b|homekit|home assistant|alexa|app-?steuer|app[- ]control|\bconnected\b|vernetzt|bluetooth|funk-")
# Vernetzte Geräte dieser Themen gehören im Sortiment zu Smart Home
SMART_WIRD = {"Heizung & Klima": "Smart Home & Automation", "Beschattung": "Smart Home & Automation", "Elektroinstallation": "Smart Home & Automation",
              "Messgeräte": "Smart Home & Automation", "Beleuchtung": "Smarte Beleuchtung"}

# Kategorien, die fast alles bedeuten können: daran lässt sich kein Thema ablesen
ALLGEMEIN = re.compile(r"(?i)^(?:haustechnik|energie ?(?:&|und)? ?elektro|zubehör|diverses|sonstiges|elektro|technik|haushalt|haus ?& ?garten)$")

# Nicht unser Sortiment (Wort im Titel) – unter «Quellen und Einstellungen» ergänzbar
FREMD = (r"saugroboter|staubsauger|wischroboter|mähroboter|rasenmäher|fernseher|\btvs?\b|smart-tv|fire tv|oled-tv|smartphones?|\bhandy\w*|tablets?|\bipad|iphone|"
         r"notebooks?|laptops?|macbook|kopfhörer|earbuds|headphones?|lautsprecher|soundbar\w*|speakers?|echo (?:show|dot|studio|spot)|homepod|playstation|xbox|nintendo|drohnen?|"
         r"smartwatch\w*|fitness\w*|waage|zahnbürste|kaffee\w*|kühlschrank|kühlschränke|waschmaschine\w*|wäschetrockner|geschirrspüler|backofen|airfryer|küchenmaschine\w*|"
         r"cuisine|heissluft\w*|heißluft\w*|kochstatus|\bgrill\w*|e-?bikes?|e-?scooter|\bnas\b|drucker|spielzeug|robot vacuum\w*|vacuums?|washing machine|dryers?|fridges?|"
         r"\bovens?\b|dishwasher|gaming|katze\w*|hunde\w*|\bpets?\b|aufzug\w*|aufzüge|parksystem|dusche\w*|armaturen|toilette\w*|matratze\w*|router\b|\bmesh\b")
# Basteln, Software, Ratgeber: für das Sortiment kein Hinweis
BASTELN = (r"esphome|dietpi|raspberry|\bhacs\b|homebridge|vs code|firmware|plug-?in\b(?! solar)|docker|zigbee2mqtt|node-?red|\bskript|\bscript|github|open ?source|\bbeta\b|"
           r"\bapp-update|\bupdate\b|tutorial|anleitung|how to|so geht|ohne ssh|blueprint|dashboard\w*|community-treiber|gratis|podcast|webinar\w*|gewinnspiel|verlosung|"
           r"home assistant (?:\d[\d.]*|in)|fehlermeldung|klappt wieder|ohne cloud|\bbugs?\b|\btipps?\b|erklärt|ratgeber|\bdeals?\b|rabatt\w*|black friday|prime day|sdk\b|\bapi\b")
# Firmen- und Branchennachrichten: nur interessant, wenn wir den Hersteller führen
BRANCHE = (r"übernimmt|übernahme|übernommen|insolven\w+|beteilig\w+|geschäftsführ\w+|\bceo\b|leitung|rekordumsatz|umsatz|quartal\w*|investor\w*|millionen|milliarden|"
           r"kooperier\w+|partnerschaft|kooperation|stellen(?:abbau)?\b|jede \w+ stelle|messe\w*|kongress|\baward\w*|preis verliehen|jubiläum|jahre |ausstell\w+|verband|"
           r"\bacquir\w+|\bacquisition|partners with|funding|conference|expo\b|revenue|appoints|stadtwerke|ladeparks?|schnelllade\w*|lkw\b|e-?bus\w*|ausschreib\w*|tarif\w*|"
           r"ladepreis\w*|preise? (?:senk|erhöh)\w*|senk\w+ .*preise?|förder\w*|studie|umfrage|bundesnetzagentur|verordnung|gesetz\w*|novelle|ladekarten?|ladenetz\w*|"
           r"ladepunkte\b.*\b(?:neue|ausbau|erreicht)|\d+ (?:neue )?ladepunkte|batteriewechsel\w*|supercharger|roaming|standorte|marktkonsultation|\bdin\b|\bvde\b|\bnorm\b|normen|"
           r"\bstandard\b.*veröffentlicht|recycling\w*|podium|handwerk\w*")
# Referenzprojekte und Kunst: kein neues Produkt
PROJEKT = (r"feuerwehr(?!schalter)\w*|\btestet\b|lichtkonzept\w*|beleuchtungskonzept\w*|\bbeleuchtet\b|erleuchtet|\w*kirche\b|kathedrale|\bdom\b|museum\w*|\w*saal\b|flughafen|stadion|campus\w*|firmensitz|hauptsitz|"
           r"\w*zentrale in|\btower\b|\bim einsatz\b|modernisiert|sanier\w+|lichtskulptur|lichtkunst\w*|lichtplanung\w*|lichtdesign\w*|weihnachtszeit|kindergarten|krippe|"
           r"klinik|krankenhaus|konzert\w*|kolleg|universität|quartier|tiefgarage|rechenzentr\w+")
NEUHEIT = re.compile(r"(?i)\bneue?[rsnm]?\b|neuheit\w*|vorgestellt|stell(?:t|en) .* vor\b|\bbring(?:t|en)\b|erscheint|im handel|\bkommt\b|kommen\b|startet|ab sofort|launch\w*|announc\w*|unveil\w*|\bnew\b|introduc\w*|"
                     r"releas\w*|präsentiert|zeigt|erweitert|kündigt|angekündigt|jetzt mit|debut\w*|now available|erhältlich|verkaufsstart|gen ?\d|zertifiziert|certif\w+")

# Namen, die im Titel auch gewöhnliche Wörter sein können
GEWOEHNLICH = set("""
nice one home smart connect block life nova max plus easy basic energy light power air flow core link edge point vision star royal city
swiss design comfort safe secure first best pro line world air solar matter thread bridge hub plug switch sensor cam lock door led licht
strom haus garten blue red green black white silver gold gen ultra mini multi uni trend logo go up on in by it de next now live move
""".split())

# Bekannte Marken im Bereich Licht, Haustechnik und Smart Home (öffentlich bekannt). Neu zertifizierte Geräte unbekannter
# Hersteller werden normalerweise nicht gezeigt.
BEKANNTE_MARKEN = set("""
abb aeotec aqara arlo axis bega bosch brennenstuhl busch-jaeger casambi devolo dyson ecoflow eglo elgato enphase ernesto erco eufy eve feller fibaro
fritz fronius gardena gira go-e google govee gree hager heatit homematic honeywell huawei hue ikea inter innr jung keba kasa leviton ledvance legrand
levoit lifx lg lutron meross midea mitsubishi mystrom nanoleaf netatmo nuki osram paulmann philips panasonic rademacher reolink ring rutenbeck samsung
schneider schlage schuko shelly siemens signify sma smartwings solaredge somfy sonoff steinel switchbot tado tapo theben tp-link trilux tridonic trust ubiquiti
velux wago wemo wiz xiaomi yale yeelight zaptec zumtobel easee anker zendure bluetti jackery
""".split())


# Marken mit sehr breitem Sortiment: ihr Name allein sagt nichts über das Produkt
VIELSEITIG = set("bosch siemens samsung philips lg panasonic abb xiaomi tp-link anker sony hama trust ikea makita dewalt honeywell mitsubishi dyson ubiquiti".split())


def _muster(name):
    return re.compile(rf"(?i)(?<!\w)(?:{THEMEN[name]['worte']})(?!\w)")


_WORTE = {t: _muster(t) for t in THEMEN}
_FREMD, _BASTELN = re.compile(rf"(?i)(?<!\w)(?:{FREMD})(?!\w)"), re.compile(rf"(?i)(?<!\w)(?:{BASTELN})(?!\w)")
_BRANCHE, _PROJEKT = re.compile(rf"(?i)(?<!\w)(?:{BRANCHE})(?!\w)"), re.compile(rf"(?i)(?<!\w)(?:{PROJEKT})(?!\w)")


# -----------------------------------------------------------------------------
#  1. Worum geht es?
# -----------------------------------------------------------------------------
MESSEN = re.compile(r"(?i)light ?(?:\+|and|&|\+ )\s?building|smart country|ifa \d{4}|ces \d{4}")
NEBENTEIL = re.compile(r"(?i)\s(?:mit|with|für|for|ohne|without|samt|inklusive|und|and)\s")


def einordnen(titel, text="", ausblenden=()):
    """Rückgabe (thema, art). thema None = nicht zeigen. art: «produkt» oder «branche» (nur mit bekanntem Hersteller zeigen)."""
    titel, text = MESSEN.sub(" ", titel or ""), (text or "")[:500]
    if any(w.strip() and re.search(rf"(?i)(?<!\w){re.escape(w.strip())}", titel) for w in ausblenden):
        return None, None
    if _BASTELN.search(titel) or _PROJEKT.search(titel):         # Software, Ratgeber, Referenzprojekt: kein Produkt
        return None, None
    neben = NEBENTEIL.search(titel)                              # «Kamera mit Solarpanel»: was vor «mit» steht, zählt doppelt
    haupt, rest = (titel[:neben.start()], titel[neben.start():]) if neben else (titel, "")
    punkte = {}
    for t, muster in _WORTE.items():
        p = 4 * min(2, len(muster.findall(haupt))) + 2 * min(2, len(muster.findall(rest)))
        if p:                                                    # nur im Text erwähnt: sagt zu wenig
            punkte[t] = (p + min(2, len(muster.findall(text)))) * (0.45 if t == "Smart Home & Automation" else 1)
    if not punkte:
        return None, None
    reihenfolge = list(THEMEN)
    thema = max(punkte, key=lambda t: (punkte[t], -reihenfolge.index(t)))
    if _FREMD.search(titel) and not (thema != "Smart Home & Automation" and NEUHEIT.search(titel) and punkte[thema] >= 4):
        return None, None
    if thema in SMART_WIRD and SMART.search(titel):
        thema = SMART_WIRD[thema]
    elif thema == "Smart Home & Automation" and punkte.get("Beleuchtung", 0) >= 3:
        thema = "Smarte Beleuchtung"
    return thema, "branche" if _BRANCHE.search(titel) else "produkt"


def bekannte_marke(name):
    n = str(name or "").lower()
    return any(re.search(rf"(?<![a-z]){re.escape(m)}(?![a-z])", n) for m in BEKANNTE_MARKEN)


# -----------------------------------------------------------------------------
#  2. Wer betreut welches Thema?
# -----------------------------------------------------------------------------
def themen_der_kategorie(kategorie):
    """Themen, zu denen eine Kategorie deiner Liste passt; [] bei allgemeinen («Haustechnik») und unbekannten."""
    k = re.sub(r"\s+", " ", str(kategorie or "")).strip().lower()
    if not k or ALLGEMEIN.match(k):
        return []
    treffer = [t for t, e in THEMEN.items() if re.search(e["kategorien"], k)]
    if "Smarte Beleuchtung" in treffer:
        treffer = [t for t in treffer if t != "Beleuchtung"]
    return treffer


def anteile():
    """{thema: {pm: Artikel}} aus der Zuständigkeitsliste (nur Hersteller mit aktiven Artikeln)."""
    zeilen = [z for z in zustaendigkeit.alle() if z["kategorie"] and (z["artikel"] or 0) > 0]
    pms = zustaendigkeit._kuerzel_tabelle(zeilen)
    erg = {}
    for z in zeilen:
        pm = pms[z["pm_kurz"]]
        for t in themen_der_kategorie(z["kategorie"]) if pm else []:
            erg.setdefault(t, {})
            erg[t][pm] = erg[t].get(pm, 0) + z["artikel"]
    return erg


NIEMAND = "-"


def eigene_wahl():
    """Von Hand festgelegt: {thema: PM-Name oder «-» für niemand}."""
    try:
        return {t: p for t, p in json.loads(lernen.wert("trend_thema_pm") or "{}").items() if t in THEMEN and p}
    except ValueError:
        return {}


def eigene_wahl_setzen(thema, pm):
    """pm None/"" = wieder automatisch."""
    wahl = eigene_wahl()
    wahl.pop(thema, None)
    if pm and thema in THEMEN:
        wahl[thema] = pm
    lernen.wert_setzen("trend_thema_pm", json.dumps(wahl, ensure_ascii=False))


def thema_pms():
    """[{thema, pm, automatisch, auch, artikel, wie}] – `auch`: weitere PMs mit mindestens einem Viertel der Artikel."""
    zahlen, wahl = anteile(), eigene_wahl()
    erg = {}
    for t in THEMEN:
        z = zahlen.get(t) or {}
        reihe = sorted(z.items(), key=lambda x: -x[1])
        auto = reihe[0][0] if reihe else None
        summe = sum(z.values())
        erg[t] = {"thema": t, "automatisch": auto, "auch": [pm for pm, n in reihe[1:] if n >= 0.25 * summe], "artikel": reihe[0][1] if reihe else 0,
                  "wie": "liste" if auto else ""}
    for t, e in erg.items():                                    # niemand hat die Kategorie: verwandtes Thema
        if not e["automatisch"]:
            for ersatz in THEMEN[t].get("ersatz", ()):
                if erg[ersatz]["automatisch"] and erg[ersatz]["wie"] == "liste":
                    e.update(automatisch=erg[ersatz]["automatisch"], wie=f"wie «{ersatz}»")
                    break
    for t, e in erg.items():
        e["wahl"] = wahl.get(t, "")
        e["pm"] = None if wahl.get(t) == NIEMAND else wahl.get(t) or e["automatisch"]
    return list(erg.values())


# -----------------------------------------------------------------------------
#  3. PM zu einer Meldung
# -----------------------------------------------------------------------------
class Zuordner:
    """Einmal pro Durchgang aufbauen, dann für viele Meldungen brauchen (liest die Liste nur einmal)."""

    def __init__(self):
        self.pms = {e["thema"]: e for e in thema_pms()}
        zeilen = zustaendigkeit.alle()
        kuerzel = zustaendigkeit._kuerzel_tabelle(zeilen)
        self.marken = []                                        # (Muster, Länge, Name, PM, Themen, Artikel, gewöhnliches Wort)
        for z in zeilen:
            for name in {z["hersteller"], z["shop"]}:
                n = zustaendigkeit._norm(name)
                if len(n.replace(" ", "")) < 2 or n in zustaendigkeit.ZU_ALLGEMEIN:
                    continue
                roh = re.sub(r"\s+", " ", zustaendigkeit.RECHTSFORM.sub(" ", str(name))).strip(" .,-")
                self.marken.append({"n": n, "muster": re.compile(rf"(?<![\w-]){re.escape(n)}(?![\w-])"), "laenge": len(n), "name": z["hersteller"] or z["shop"], "roh": roh,
                                    "pm": kuerzel[z["pm_kurz"]], "themen": themen_der_kategorie(z["kategorie"]), "artikel": z["artikel"] or 0,
                                    "gewoehnlich": n in GEWOEHNLICH or len(n) <= 3})
        self.marken.sort(key=lambda m: (-m["laenge"], -m["artikel"]))

    def hersteller(self, titel, thema=None, hersteller=""):
        """Eintrag aus deiner Liste, dessen Name im Titel oder im Hersteller-Feld steht (längster Name zuerst) oder None."""
        n_titel, n_hersteller = zustaendigkeit._norm(titel), zustaendigkeit._norm(hersteller)
        treffer = []
        for m in self.marken:
            if m["n"] not in n_titel and m["n"] not in n_hersteller:
                continue
            if n_hersteller and (m["muster"].search(n_hersteller) and (not m["gewoehnlich"] or n_hersteller == zustaendigkeit._norm(m["roh"]))):
                treffer.append(m)
            elif m["muster"].search(n_titel) and (not m["gewoehnlich"] or re.search(rf"(?<![\w-]){re.escape(m['roh'])}(?![\w-])", titel) and m["roh"].isupper()):
                treffer.append(m)
        if not treffer:
            return None
        laengste = max(m["laenge"] for m in treffer)
        return max((m for m in treffer if m["laenge"] == laengste), key=lambda m: (thema in m["themen"], m["artikel"]))

    def zuordnen(self, titel, thema, hersteller=""):
        """{thema, pm, auch, grund, bei_uns, hersteller} für eine Meldung mit bekanntem Thema."""
        m = self.hersteller(titel, thema, hersteller)
        if m and m["themen"] and thema not in m["themen"] and SMART_WIRD.get(thema) in m["themen"]:
            thema = SMART_WIRD[thema]                           # Präsenzmelder von einem Smart-Home-Hersteller
        e = self.pms.get(thema) or {}
        erg = {"thema": thema, "pm": e.get("pm"), "auch": e.get("auch") or [], "bei_uns": bool(m) and (m["artikel"] > 0 or bool(m["pm"])),
               "hersteller": hersteller or (m["name"] if m else ""), "grund": ""}
        if e.get("wahl"):                                       # von dir festgelegt: geht vor allem anderen
            erg["grund"] = f"Thema «{thema}», von dir festgelegt"
            return erg
        # Der PM des Herstellers gilt, wenn seine Kategorie zum Thema passt oder nichts verrät («Haustechnik»)
        if m and m["pm"] and m["artikel"] > 0 and (thema in m["themen"] or not m["themen"]):
            erg.update(pm=m["pm"], grund=f"{m['pm']} betreut {m['name']}")
        elif erg["pm"]:
            erg["grund"] = f"Thema «{thema}»" + ("" if e["wie"] == "liste" else f" ({e['wie']})")
        return erg

    def pruefen(self, titel, text="", ausblenden=()):
        """Eine Meldung ganz auswerten: wie zuordnen(), oder None, wenn sie nicht ins Sortiment passt."""
        thema, art = einordnen(titel, text, ausblenden)
        if not thema:
            # «Mennekes stellt Amtron-Angebot um»: kein Produktwort, aber ein Hersteller von uns mit klarer Kategorie
            m = self.hersteller(titel)
            if not m or not m["themen"] or m["gewoehnlich"] or zustaendigkeit._norm(m["name"]).split()[0] in VIELSEITIG or not NEUHEIT.search(titel) \
                    or any(x.search(titel) for x in (_FREMD, _BASTELN, _PROJEKT)) or ausblenden and einordnen(f"LED {titel}", "", ausblenden)[0] is None:
                return None
            thema, art = m["themen"][0], "branche" if _BRANCHE.search(titel) else "produkt"
        erg = self.zuordnen(titel, thema)
        if not erg["bei_uns"] and (art == "branche" or not NEUHEIT.search(titel) and not bekannte_marke(titel)):
            return None                                         # Firmennews und Allgemeines nur zu Herstellern, die wir führen
        return erg
