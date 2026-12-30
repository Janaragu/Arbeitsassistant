"""
trend_bilder.py – das Bild zum Artikel für die Trends (ohne Oberfläche testbar)

Die meisten Fachseiten nennen das Bild schon im Feed. Fehlt es dort oder ist es nur ein kleines Vorschaubild, steht das grosse auf der
Artikelseite (og:image, dasselbe Bild wie in der Vorschau von Teams oder WhatsApp).

Das Tool holt jedes Bild einmal, verkleinert es und legt es in daten/trend_bilder/ ab. Der Browser bekommt es nur noch von diesem Laptop.
So erfährt keine fremde Seite, wann jemand die Trends anschaut, und die Liste ist auch ohne Internet sofort da.
"""

import hashlib
import html
import io
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

import lernen

ORDNER = lernen.DATEN / "trend_bilder"
AGENT = "Mozilla/5.0 (Arbeits-Assistent; Trend-Radar; nur lesen)"
TIMEOUT = 15
MAX_BILD, MAX_SEITE = 15_000_000, 700_000      # mehr liest das Tool nie; die Bild-Adresse steht am Anfang der Seite
GUT = 600                                      # ab dieser Breite ist das Bild scharf genug, darunter schaut das Tool noch auf der Artikelseite nach
GROSS, KLEIN = (1280, 1280), (276, 210)        # abgelegt werden: das Bild für die Meldung und ein Ausschnitt für die Listen

MEDIA, ATOM, INHALT = "{http://search.yahoo.com/mrss/}", "{http://www.w3.org/2005/Atom}", "{http://purl.org/rss/1.0/modules/content/}encoded"
KEIN_BILD = re.compile(r"\.(svg|mp4|webm|mov|mp3|m3u8|pdf)$", re.I)
UNPASSEND = re.compile(r"(?<![a-z])(logo\w*|favicon\w*|icons?|placeholder|platzhalter|avatar\w*|gravatar|sprite\w*|spacer|blank|pixel(?=\.(?:gif|png)$)|1x1|no-?image|emoji)(?![a-z])", re.I)
META = {"og:image:secure_url": 0, "og:image": 1, "og:image:url": 2, "twitter:image": 3, "twitter:image:src": 4, "image_src": 5}


# -----------------------------------------------------------------------------
#  Adressen finden
# -----------------------------------------------------------------------------
def _attribute(tag):
    return {k.lower(): html.unescape(a or b or c) for k, a, b, c in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", tag)}


def adresse(url, basis=""):
    """Vollständige https-Adresse oder None. Umlaute und Leerschläge werden übersetzt, http wird zu https."""
    url = (url or "").strip()
    if not url or url.startswith(("data:", "blob:", "#")):
        return None
    try:
        t = urllib.parse.urlsplit(urllib.parse.urljoin(basis, url) if basis else web_link(url))
        if t.scheme not in ("http", "https") or not t.hostname or t.username:
            return None
        host = t.hostname.encode("idna").decode() + (f":{t.port}" if t.port not in (None, 80, 443) else "")
    except (ValueError, UnicodeError):
        return None
    pfad = urllib.parse.quote(re.sub(r"^/{2,}", "/", t.path), safe="/%:@!$&'()*+,;=~-._")
    return urllib.parse.urlunsplit(("https", host, pfad, urllib.parse.quote(t.query, safe="=&%/?:@!$'()*+,;~-._[]|"), ""))


def web_link(url):
    """Link zum Anklicken: nur http und https. Hersteller tragen ihn oft ohne «https://» ein."""
    url = (url or "").strip()
    if re.match(r"https?://", url, re.I):
        return url
    return f"https://{url}" if re.match(r"[\w-]+(\.[\w-]+)+(/|$)", url) else ""


def _breite(url, angabe=None):
    """Breite laut Feed oder Dateiname («…-400x267.jpg», «?w=300»), sonst None."""
    if str(angabe or "").isdigit():
        return int(angabe)
    m = re.search(r"[-_](\d{2,4})x(\d{2,4})(?=\.\w{3,4}$)", urllib.parse.urlsplit(url).path) or re.search(r"[?&](?:w|width|breite)=(\d{2,4})\b", url)
    return int(m.group(1)) if m else None


def _aus_text(text, basis):
    """Das erste richtige Bild in einem Stück HTML: [(Adresse, Breite)], die passende Grösse zuerst."""
    for tag in re.findall(r"<img\b[^>]*>", text or "", re.I):
        a = _attribute(tag)
        if any(str(a.get(k) or "").isdigit() and int(a[k]) < 90 for k in ("width", "height")):       # Zählpixel, Symbole
            continue
        stufen = sorted((int(b), u) for s in ("srcset", "data-srcset") for u, b in re.findall(r"(\S+)\s+(\d+)w\b", a.get(s) or ""))
        passend = next(((u, b) for b, u in stufen if b >= 900), None) or ((stufen[-1][1], stufen[-1][0]) if stufen else None)
        quelle = next((a[k] for k in ("data-src", "data-lazy-src", "data-original", "src") if (a.get(k) or "").strip() and not a[k].startswith("data:")), None)
        funde = [x for x in (passend, (quelle, a.get("width")) if quelle else None) if x]
        funde = [(z, _breite(z, b)) for u, b in funde if (z := adresse(u, basis)) and _brauchbar(z)]
        if funde:
            return funde
    return []


def _brauchbar(url):
    pfad = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    return not KEIN_BILD.search(pfad) and not UNPASSEND.search(pfad.rsplit("/", 1)[-1])


def aus_feed(item, link=""):
    """Bilder, die im Feed bei dieser Meldung stehen: [(Adresse, Breite oder None)], das Titelbild zuerst."""
    funde = []
    for e in item.iter():
        typ = e.get("type") or ""
        if e.tag in (MEDIA + "content", MEDIA + "thumbnail"):
            if (e.get("medium") or "image") == "image" and (not typ or typ.startswith("image/")):
                funde.append((e.get("url"), e.get("width"), e.tag.endswith("thumbnail")))
        elif e.tag == "enclosure" and typ.startswith("image/"):
            funde.append((e.get("url"), None, False))
        elif e.tag == ATOM + "link" and e.get("rel") == "enclosure" and typ.startswith("image/"):
            funde.append((e.get("href"), None, False))
    funde = [(z, _breite(z, b)) for u, b, _ in sorted(funde, key=lambda x: x[2]) if (z := adresse(u, link)) and _brauchbar(z)]
    for feld in (INHALT, "description", ATOM + "content", ATOM + "summary"):
        if im_text := _aus_text(item.findtext(feld), link):
            funde += im_text
            break
    einmal = {}
    for url, breite in funde:
        einmal.setdefault(url, breite)
    return list(einmal.items())[:6]


def aus_seite(text, link):
    """Bilder, die eine Artikelseite für die Vorschau angibt; sonst das erste Bild im Artikel."""
    funde = {}
    for tag in re.findall(r"<(?:meta|link)\b[^>]*>", text, re.I):
        a = _attribute(tag)
        name = (a.get("property") or a.get("name") or a.get("rel") or "").lower().strip()
        if name in META and (z := adresse(a.get("content") or a.get("href"), link)) and _brauchbar(z):
            funde.setdefault(META[name], z)
    liste = [funde[k] for k in sorted(funde)]
    if not liste:                                                  # Produktseiten nennen es oft nur in den Angaben für Suchmaschinen
        m = re.search(r'"image"\s*:\s*\[?\s*(?:\{[^{}]*?"url"\s*:\s*)?"((?:https?:)?\\?/\\?/[^"]+)"', text)
        liste = [z for z in [adresse(m.group(1).replace("\\/", "/"), link)] if z and _brauchbar(z)] if m else []
    if not liste and (m := re.search(r"<(article|main)\b", text, re.I)):
        liste = [u for u, _ in _aus_text(text[m.start():], link)]
    return list(dict.fromkeys(liste))[:3]


def eigene_seite(link):
    """Führt der Link zum Produkt selbst? Auf der Startseite oder beim Support eines Herstellers wäre das Bild nur sein Logo."""
    t = urllib.parse.urlsplit(link or "")
    allgemein = r"[a-z]{2}([-_][a-z]{2})?|index\.\w+|home|products?|produkte?|solutions?|support|help|service|shop|store|contact|about(-us)?|downloads?|manuals?|faqs?|collections?|all|pages?|matter"
    return any(x and not re.fullmatch(allgemein, x) for x in t.path.lower().split("/")) or bool(re.search(r"(^|&)(id|p|pid|product|sku|item)=\w", t.query))


# -----------------------------------------------------------------------------
#  Laden (nur lesen, nur öffentliche Adressen)
# -----------------------------------------------------------------------------
def erlaubt(url):
    """Nur Adressen im Internet: Ein Feed soll das Tool nie auf Geräte im Firmen-Netz oder auf diesen Laptop schicken können."""
    t = urllib.parse.urlsplit(url)
    host = (t.hostname or "").rstrip(".").lower()
    if t.scheme not in ("http", "https") or not host or t.username or host.endswith((".local", ".localhost", ".internal", ".intern", ".lan", ".home")):
        return False
    try:
        nummern = [ipaddress.ip_address(host)]
    except ValueError:
        if "." not in host:
            return False
        try:
            nummern = [ipaddress.ip_address(x[4][0].split("%")[0]) for x in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]
        except (OSError, UnicodeError):
            nummern = []                                           # hinter einem Firmen-Proxy kennt nur der Proxy die Namen
    nummern = [getattr(n, "ipv4_mapped", None) or n for n in nummern]
    return not any(n.is_private or n.is_loopback or n.is_link_local or n.is_multicast or n.is_unspecified for n in nummern)


class _Weiterleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not erlaubt(newurl):
            raise urllib.error.HTTPError(newurl, 403, "keine öffentliche Adresse", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def laden(url, hoechstens=MAX_BILD):
    """Öffentliche Adresse lesen. Ein zu grosses Bild gilt als nicht da, von einer Seite genügt der Anfang."""
    if not erlaubt(url):
        raise urllib.error.HTTPError(url, 403, "keine öffentliche Adresse", None, None)
    annehmen = "image/webp,image/jpeg,image/png,image/*;q=0.8" if hoechstens == MAX_BILD else "text/html,*/*;q=0.8"
    anfrage = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": annehmen, "Accept-Language": "de-CH,de;q=0.9,en;q=0.7"})
    with urllib.request.build_opener(_Weiterleitung).open(anfrage, timeout=TIMEOUT) as r:
        inhalt = r.read(hoechstens + 1)
    if hoechstens == MAX_BILD and len(inhalt) > hoechstens:
        raise ValueError("Bild zu gross")
    return inhalt


def _spaeter(f):
    """Lohnt sich ein neuer Versuch? Netz weg, Server überlastet: ja. Seite oder Bild gibt es nicht: nein."""
    if isinstance(f, urllib.error.HTTPError):
        return f.code in (407, 408, 425, 429) or f.code >= 500
    return isinstance(f, OSError)                                  # URLError, Zeitüberschreitung, Verbindung abgebrochen


# -----------------------------------------------------------------------------
#  Prüfen und verkleinern
# -----------------------------------------------------------------------------
def _rand(bild):
    """Die Punkte rundherum, an einer kleinen Fassung: (Anteil Weiss, wie unruhig der Rest). Weiss heisst freigestelltes Produkt, unruhig heisst Foto."""
    from PIL import Image
    mini = bild.resize((80, min(400, max(16, round(80 * bild.height / bild.width)))), Image.BILINEAR)
    b, h = mini.size
    p = mini.load()
    rand = [p[x, y] for x in range(b) for y in (0, h - 1)] + [p[x, y] for y in range(h) for x in (0, b - 1)]
    rest = sorted(sum(x) / 3 for x in rand if min(x) < 242)
    return 1 - len(rest) / len(rand), rest[len(rest) * 3 // 4] - rest[len(rest) // 4] if rest else 0


def verarbeiten(inhalt):
    """-> {"gross", "klein" (WebP), "breite", "b", "h", "frei"} oder None, wenn es kein brauchbares Bild ist.
    frei: Produkt auf weissem Grund. Es wird ganz gezeigt, ein Foto darf am Rand beschnitten werden."""
    from PIL import Image, ImageChops, ImageOps, ImageStat
    try:
        with Image.open(io.BytesIO(inhalt)) as roh:
            breite, hoehe = roh.size
            if roh.format not in ("JPEG", "MPO", "PNG", "WEBP", "GIF", "AVIF") or breite < 200 or hoehe < 110 or not 0.3 < breite / hoehe < 5:
                return None
            if breite * hoehe > (120e6 if roh.format in ("JPEG", "MPO") else 40e6):                   # braucht sonst zu viel Arbeitsspeicher
                return None
            roh.draft("RGB", GROSS)                                # grosse Fotos gleich kleiner entpacken
            bild = ImageOps.exif_transpose(roh)
            if bild.mode in ("RGBA", "LA", "PA") or "transparency" in bild.info:
                bild = bild.convert("RGBA")
                weiss = Image.new("RGBA", bild.size, "white")
                bild = Image.alpha_composite(weiss, bild)
            bild = bild.convert("RGB")
    except Exception:  # noqa: BLE001 – beschädigt, unbekanntes Format, absichtlich riesig
        return None
    breite = breite if (bild.width > bild.height) == (breite > hoehe) else hoehe                      # Hochformat laut Kamera
    if max(ImageStat.Stat(bild.resize((80, 60), Image.BILINEAR)).stddev) < 6:                         # eine einzige Farbe: Platzhalter
        return None
    frei = _rand(bild)[0] >= 0.93
    if frei and (kasten := ImageChops.invert(bild.convert("L")).point(lambda v: 255 if v > 14 else 0).getbbox()):
        links, oben, rechts, unten = kasten                        # leeres Weiss rundherum wegschneiden
        if rechts - links < 0.45 * bild.width and unten - oben < 0.25 * bild.height:
            return None                                            # kleiner Schriftzug auf viel Weiss: ein Logo
        innen = bild.crop(kasten)
        weiss, unruhig = _rand(innen)
        if weiss < 0.5 and unruhig > 16 and innen.width * innen.height > 0.35 * bild.width * bild.height:
            bild, frei = innen, False                              # ein Foto mit weissem Rahmen
        else:
            luft = round(0.05 * max(innen.size))
            bild = bild.crop((max(0, links - luft), max(0, oben - luft), min(bild.width, rechts + luft), min(bild.height, unten + luft)))
    gross = bild.copy()
    gross.thumbnail(GROSS, Image.LANCZOS)
    if frei:
        klein = ImageOps.pad(bild, (KLEIN[0] - 28, KLEIN[1] - 28), Image.LANCZOS, color="white")
        klein = ImageOps.expand(klein, 14, "white")
    else:
        klein = ImageOps.fit(bild, KLEIN, Image.LANCZOS, centering=(0.5, 0.5 if bild.width >= bild.height else 0.3))
    return {"gross": _webp(gross, 82), "klein": _webp(klein, 80), "breite": breite, "b": gross.width, "h": gross.height, "frei": frei}


def _webp(bild, guete):
    aus = io.BytesIO()
    bild.save(aus, "WEBP", quality=guete, method=4)
    return aus.getvalue()


# -----------------------------------------------------------------------------
#  Das beste Bild zu einem Artikel
# -----------------------------------------------------------------------------
def suchen(link, kandidaten=(), seite=True, lesen=laden):
    """(Bild aus verarbeiten() mit «url» oder None, später nochmals versuchen?)
    Reihenfolge: grosse Bilder aus dem Feed, Vorschaubild der Artikelseite, kleine Bilder aus dem Feed."""
    stand = {"bestes": None, "spaeter": False}
    probiert = set()

    def gut():
        return stand["bestes"] and stand["bestes"]["breite"] >= GUT

    def versuchen(adressen):
        for url in adressen:
            if gut() or url in probiert:
                continue
            probiert.add(url)
            try:
                b = verarbeiten(lesen(url, MAX_BILD))
            except Exception as f:  # noqa: BLE001 – das nächste versuchen
                stand["spaeter"] |= _spaeter(f)
                continue
            if b and (stand["bestes"] is None or b["breite"] > stand["bestes"]["breite"]):
                stand["bestes"] = {**b, "url": url}

    versuchen(u for u, breite in kandidaten if breite is None or breite >= GUT)
    if not gut() and seite and (link := adresse(link)):
        try:
            versuchen(aus_seite(lesen(link, MAX_SEITE).decode("utf-8", "replace"), link))
        except Exception as f:  # noqa: BLE001
            stand["spaeter"] |= _spaeter(f)
    if not stand["bestes"]:
        versuchen(u for u, _ in kandidaten)
    return stand["bestes"], stand["spaeter"] and not stand["bestes"]


# -----------------------------------------------------------------------------
#  Ablage
# -----------------------------------------------------------------------------
def datei(eintrag_id, klein=False):
    """Pfad zum abgelegten Bild oder None."""
    if not re.fullmatch(r"[0-9a-f]{16}", eintrag_id or ""):
        return None
    p = ORDNER / f"{eintrag_id}{'-k' if klein else ''}.webp"
    return p if p.exists() else None


def ablegen(eintrag_id, b):
    """Speichern und zurückgeben, was die Oberfläche braucht (als Text für die Datenbank)."""
    ORDNER.mkdir(parents=True, exist_ok=True)
    for endung, inhalt in (("", b["gross"]), ("-k", b["klein"])):
        ziel = ORDNER / f"{eintrag_id}{endung}.webp"
        neu = ziel.with_suffix(".neu")
        neu.write_bytes(inhalt)
        neu.replace(ziel)
    return json.dumps({"b": b["b"], "h": b["h"], "frei": bool(b["frei"]), "v": hashlib.md5(b["gross"]).hexdigest()[:8]})


def aufraeumen(behalten):
    """Bilder von Meldungen löschen, die es nicht mehr gibt."""
    if not ORDNER.exists():
        return
    for p in ORDNER.iterdir():
        if p.stem.removesuffix("-k") not in behalten:
            try:
                p.unlink()
            except OSError:                                        # wird gerade angezeigt: beim nächsten Mal
                pass
