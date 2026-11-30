#!/usr/bin/env python3
"""ZynSimple – Bandcamp-Abgleich (für die Zynthian-Zentrale).

Zeigt die eigene Bandcamp-Sammlung (gekaufte Alben und Titel), gleicht sie mit der Musik auf dem Zynthian ab und lädt
ausgewählte Käufe im gewünschten Format in den Musik-Ordner – einzeln ausgewählt, nie alles von selbst (Platz!).

Wichtig zu wissen:
  • Bandcamp bietet dafür keine offizielle Schnittstelle. Benutzt werden dieselben Wege wie die Bandcamp-Seite selbst
    (und wie bekannte Werkzeuge, z. B. bandcampsync). Ändert Bandcamp seine Seite, kann das hier brechen.
  • Angemeldet wird mit dem Anmelde-Keks („identity“) aus dem Browser. Er liegt nur auf dem Zynthian
    (Datei konto.json, nur für root lesbar), nie auf GitHub, nie in einer Sicherung und nie in einem Bericht.
  • Bandcamp weist einfache Programme teils ab („Client Challenge“). Dagegen hilft das Paket curl_cffi, das sich wie
    ein Browser meldet – es wird einmal in eine eigene Umgebung geladen (einrichten). Ohne es wird es trotzdem versucht.

Aufbau: Die Zentrale (System-Python) liest und schreibt nur die Dateien hier. Alles, was ins Netz geht, läuft als
eigener Prozess über die Befehle unten – mit dem Python der eigenen Umgebung, falls vorhanden:
    bandcamp.py pruefen | sammlung | arbeiten | einrichten

Rücksicht: Im Auftritts-Modus wird nichts geladen; solange gespielt wird, wartet der Lader."""
import fcntl
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from urllib.parse import urlsplit, urlunsplit, unquote

MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
DJ = os.path.join(MEIN, "dj")
ORDNER = os.environ.get("ZS_BANDCAMP", os.path.join(DJ, ".bandcamp"))
MUSIK = os.environ.get("ZS_BC_MUSIK", os.path.join(DJ, "MUSIK gekauft"))
BASIS = os.environ.get("ZS_BC_BASIS", "https://bandcamp.com")
VENV = os.environ.get("ZS_BC_VENV", os.path.join(ORDNER, "umgebung"))
AUFTRITT = os.environ.get("ZS_AUFTRITT", os.path.join(MEIN, "auftritt-modus"))
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
SPIEL_DIENSTE = ("zynsimple-dj", "imres-buehne", "tekk-maschine", "bard-hero")
SPIELT_RUHE = 180
PAUSE_ZWISCHEN = float(os.environ.get("ZS_BC_PAUSE", "1.5"))      # höflich bleiben: nie Anfragen im Dauerfeuer

KONTO = os.path.join(ORDNER, "konto.json")
SAMMLUNG = os.path.join(ORDNER, "sammlung.json")
AUFTRAEGE = os.path.join(ORDNER, "auftraege.json")
GELADEN = os.path.join(ORDNER, "geladen.json")
STAND = os.path.join(ORDNER, "stand.json")
SPERRE = os.path.join(ORDNER, "lader.sperre")
TEIL = os.path.join(ORDNER, "teil")

# Format-Kennung bei Bandcamp → (Anzeige, Datei-Endung)
FORMATE = {
    "mp3-320": ("MP3 320 kbit/s – klein, überall abspielbar", "mp3"),
    "mp3-v0": ("MP3 V0 – am kleinsten", "mp3"),
    "flac": ("FLAC – verlustfrei, etwa 3× so groß", "flac"),
    "aac-hi": ("AAC", "m4a"),
    "vorbis": ("Ogg Vorbis", "ogg"),
    "alac": ("ALAC (Apple, verlustfrei)", "m4a"),
    "wav": ("WAV – unkomprimiert, sehr groß", "wav"),
    "aiff-lossless": ("AIFF – unkomprimiert, sehr groß", "aiff"),
}
ERSATZ = ("mp3-320", "mp3-v0", "flac")          # falls ein Kauf das gewünschte Format nicht anbietet
AUDIO = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus")
PROFILE = ("chrome146", "firefox155", "safari270", "chrome", "firefox", "safari")
AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"


class Fehler(ValueError):
    pass


class Abgewiesen(Fehler):
    """Bandcamp hat die Anfrage als Automat abgewiesen (Client Challenge)."""


# =============================================================================================================
# Dateien (nutzt auch die Zentrale – hier geht nichts ins Netz)
# =============================================================================================================
def _lesen(pfad, sonst):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return sonst


def _schreiben(pfad, daten, geheim=False):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = pfad + ".neu"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if geheim else 0o644), "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False)
    os.replace(tmp, pfad)


_stand = {}


def melden(**kw):
    """Fortschritt für die Zentrale."""
    _stand.update(kw)
    _stand["t"] = int(time.time())
    try:
        _schreiben(STAND, _stand)
    except OSError:
        pass


def keks_aus(text):
    """Aus dem, was jemand einfügt, den Wert des Kekses „identity“ holen: der reine Wert, eine Zeile
    „identity=…“, ein ganzer Cookie-Kopf oder eine cookies.txt."""
    text = str(text or "").strip()
    for zeile in text.splitlines():
        teile = zeile.split("\t")
        if len(teile) == 7 and teile[5].strip() == "identity":
            return teile[6].strip()
    m = re.search(r"(?:^|[;\s])identity=([^;\s]+)", text)
    if m:
        return m.group(1).strip().strip('"')
    if re.search(r"\s", text) or len(text) < 20:
        raise Fehler("Das sieht nicht nach dem Keks „identity“ aus – bitte nur dessen Wert einfügen")
    return text.strip('"')


def konto():
    """Für die Anzeige – ohne den Keks selbst."""
    k = _lesen(KONTO, {})
    return {"angemeldet": bool(k.get("keks")), "name": k.get("name", ""), "fan_id": k.get("fan_id"),
            "format": k.get("format", "mp3-320"), "geprueft": k.get("geprueft", 0)}


def konto_speichern(text):
    k = _lesen(KONTO, {})
    k.update(keks=keks_aus(text), name="", fan_id=None, geprueft=0)
    _schreiben(KONTO, k, geheim=True)


def format_merken(fmt):
    if fmt not in FORMATE:
        raise Fehler("Dieses Format gibt es nicht")
    k = _lesen(KONTO, {})
    k["format"] = fmt
    _schreiben(KONTO, k, geheim=True)


def abmelden():
    """Keks und Sammlungsliste weg. Was schon geladen wurde, bleibt (Musik und die Merkliste)."""
    for p in (KONTO, SAMMLUNG, AUFTRAEGE, STAND):
        try:
            os.remove(p)
        except OSError:
            pass
    shutil.rmtree(TEIL, ignore_errors=True)


def norm(text):
    """Namen vergleichbar machen: klein, nur Buchstaben und Ziffern."""
    return re.sub(r"[\W_]+", "", str(text or "").lower(), flags=re.UNICODE)


def auf_dem_geraet(bibliothek=()):
    """Was liegt schon auf dem Zynthian? Menge aus (künstler, album) – aus den Ordnernamen
    („Künstler/Album“ und „Künstler - Album“) und aus der DJ-Bibliothek (Tags)."""
    da_ = set()
    for kuenstler, album in bibliothek:
        if album:
            da_.add((norm(kuenstler), norm(album)))
    try:
        for a in os.listdir(MUSIK):
            pa = os.path.join(MUSIK, a)
            if a.startswith(".") or not os.path.isdir(pa):
                continue
            if " - " in a:
                k, _, al = a.partition(" - ")
                da_.add((norm(k), norm(al)))
            try:
                for b in os.listdir(pa):
                    if os.path.isdir(os.path.join(pa, b)):
                        da_.add((norm(a), norm(re.sub(r" \((mp3-320|mp3-v0|flac|aac-hi|vorbis|alac|wav|aiff-lossless)\)$", "", b))))
                    elif b.lower().endswith(AUDIO):
                        da_.add((norm(a), norm(os.path.splitext(b)[0])))
                        if " - " in b:
                            da_.add((norm(a), norm(os.path.splitext(b)[0].partition(" - ")[2])))
            except OSError:
                pass
    except OSError:
        pass
    return da_


def sammlung(bibliothek=()):
    """Die zuletzt geholte Sammlung mit Abgleich – für die Zentrale. Keine Download-Adressen nach außen."""
    s = _lesen(SAMMLUNG, {})
    geladen = _lesen(GELADEN, {})
    wartet = {str(a["id"]): a for a in _lesen(AUFTRAEGE, [])}
    da_ = auf_dem_geraet(bibliothek)
    eintraege = []
    for e in s.get("eintraege", []):
        i = str(e["id"])
        g = geladen.get(i)
        ordner_da = bool(g) and os.path.exists(os.path.join(MUSIK, g.get("pfad", "\0")))
        eintraege.append({
            "id": e["id"], "kuenstler": e["kuenstler"], "titel": e["titel"], "art": e["art"], "bild": e.get("bild", ""),
            "gekauft": e.get("gekauft", ""), "seite": e.get("seite", ""), "ladbar": bool(e.get("laden")),
            "da": ordner_da or (norm(e["kuenstler"]), norm(e["titel"])) in da_,
            "format": g.get("format", "") if ordner_da else "",
            "wartet": wartet.get(i, {}).get("format", ""),
        })
    return {"eintraege": eintraege, "geholt": s.get("geholt", 0), "gesamt": len(eintraege),
            "fehlen": sum(1 for e in eintraege if not e["da"] and e["ladbar"])}


def einreihen(ids, fmt):
    """Ausgewählte Käufe in die Warteschlange (übersteht Neustart und Abbruch)."""
    if fmt not in FORMATE:
        raise Fehler("Dieses Format gibt es nicht")
    bekannt = {str(e["id"]): e for e in _lesen(SAMMLUNG, {}).get("eintraege", [])}
    q = _lesen(AUFTRAEGE, [])
    drin = {str(a["id"]) for a in q}
    neu = 0
    for i in ids:
        i = str(i)
        e = bekannt.get(i)
        if not e or not e.get("laden") or i in drin:
            continue
        q.append({"id": e["id"], "format": fmt})
        drin.add(i)
        neu += 1
    _schreiben(AUFTRAEGE, q)
    return neu


def warteschlange_leeren():
    n = len(_lesen(AUFTRAEGE, []))
    _schreiben(AUFTRAEGE, [])
    return n


def stand():
    d = _lesen(STAND, {})
    d["wartend"] = len(_lesen(AUFTRAEGE, []))
    d["laeuft"] = lader_laeuft()
    d["umgebung"] = os.path.exists(os.path.join(VENV, "bin", "python"))
    return d


def lader_laeuft():
    try:
        with open(SPERRE, "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(f, fcntl.LOCK_UN)
                return False
            except OSError:
                return True
    except OSError:
        return False


def python():
    """Das Python, mit dem die Netz-Befehle laufen sollen."""
    p = os.path.join(VENV, "bin", "python")
    return p if os.path.exists(p) else sys.executable


def wird_gespielt():
    if os.path.exists(AUFTRITT):
        return True
    try:
        if subprocess.call(["systemctl", "is-active", "-q"] + list(SPIEL_DIENSTE),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
            return True
    except OSError:
        pass
    try:
        return time.time() - os.path.getmtime(SPIELT) < SPIELT_RUHE
    except OSError:
        return False


# =============================================================================================================
# Netz
# =============================================================================================================
class Netz:
    """Anfragen an Bandcamp – mit curl_cffi (meldet sich wie ein Browser), sonst mit Bordmitteln."""

    def __init__(self, keks):
        self.keks = keks
        self.profil = None
        try:
            from curl_cffi import requests as cr     # nur in der eigenen Umgebung vorhanden
            self.cr = cr
        except Exception:
            self.cr = None
        self.sitzungen = {}

    def _mit_keks(self, url):
        """Den Keks nur an Bandcamp selbst schicken, nie an die Datei-Server."""
        host = urlsplit(url).netloc.split(":")[0]
        basis = urlsplit(BASIS).netloc.split(":")[0]
        return host == basis or host.endswith(".bandcamp.com") or host == "bandcamp.com"

    @staticmethod
    def _probe(text):
        return "Client Challenge" in text and "_fs-ch-" in text

    def hol(self, url, daten=None, strom=None):
        """GET (oder POST mit JSON) → Text. strom=Funktion(kopf, lese) für große Dateien."""
        if self.cr is not None:
            return self._hol_cffi(url, daten, strom)
        return self._hol_urllib(url, daten, strom)

    def _hol_urllib(self, url, daten, strom):
        import urllib.error
        import urllib.request
        kopf = {"User-Agent": AGENT, "Accept": "*/*", "Accept-Language": "de,en;q=0.8"}
        if self._mit_keks(url):
            kopf["Cookie"] = "identity=" + self.keks
        roh = None
        if daten is not None:
            roh = json.dumps(daten).encode()
            kopf["Content-Type"] = "application/json"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=roh, headers=kopf), timeout=60) as r:
                if strom:
                    return strom(dict(r.headers.items()), lambda n: r.read(n))
                text = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")[:4000]
            if self._probe(text) or e.code in (403, 429):
                raise Abgewiesen(f"Bandcamp hat die Anfrage abgewiesen (Antwort {e.code})")
            raise Fehler(f"Bandcamp antwortet mit Fehler {e.code}")
        except OSError as e:
            raise Fehler(f"Kein Internet oder Bandcamp nicht erreichbar ({getattr(e, 'reason', e)})")
        if self._probe(text):
            raise Abgewiesen("Bandcamp hat die Anfrage als Automat abgewiesen")
        return text

    def _hol_cffi(self, url, daten, strom):
        profile = ([self.profil] if self.profil else []) + [p for p in PROFILE if p != self.profil]
        letzter = None
        for p in profile:
            try:
                s = self.sitzungen.get(p)
                if s is None:
                    s = self.sitzungen[p] = self.cr.Session(impersonate=p)
                kw = {"timeout": 60}
                if self._mit_keks(url):
                    kw["cookies"] = {"identity": self.keks}
                if strom:
                    r = s.get(url, stream=True, **kw)
                    try:
                        if r.status_code != 200:
                            raise Fehler(f"Download antwortet mit Fehler {r.status_code}")
                        stuecke = r.iter_content(chunk_size=65536)

                        def lese(n, _it=stuecke):
                            return next(_it, b"")
                        return strom({k.title(): v for k, v in r.headers.items()}, lese)
                    finally:
                        r.close()
                r = s.post(url, json=daten, **kw) if daten is not None else s.get(url, **kw)
            except Fehler:
                raise
            except Exception as e:                      # unbekanntes Profil, Netzfehler … → nächstes Profil
                letzter = e
                continue
            text = r.text or ""
            if self._probe(text):
                letzter = Abgewiesen("Bandcamp hat die Anfrage als Automat abgewiesen")
                time.sleep(1)
                continue
            if r.status_code != 200:
                if r.status_code in (403, 429):
                    letzter = Abgewiesen(f"Bandcamp hat die Anfrage abgewiesen (Antwort {r.status_code})")
                    continue
                raise Fehler(f"Bandcamp antwortet mit Fehler {r.status_code}")
            self.profil = p
            return text
        if isinstance(letzter, Abgewiesen):
            raise letzter
        raise Fehler(f"Kein Internet oder Bandcamp nicht erreichbar ({letzter})")


def _blob(seite, kennung):
    """Die Daten, die Bandcamp in <div id="…" data-blob="…"> in die Seite legt."""
    m = re.search(r'<div[^>]*\bid="' + re.escape(kennung) + r'"[^>]*\bdata-blob="([^"]*)"', seite) or \
        re.search(r'<div[^>]*\bdata-blob="([^"]*)"[^>]*\bid="' + re.escape(kennung) + r'"', seite)
    if not m:
        return None
    try:
        return json.loads(html.unescape(m.group(1)))
    except ValueError:
        return None


def _netz():
    k = _lesen(KONTO, {})
    if not k.get("keks"):
        raise Fehler("Noch nicht bei Bandcamp angemeldet")
    return Netz(k["keks"]), k


def pruefen():
    """Stimmt der Keks? Holt Fan-Nummer und Namen."""
    netz, k = _netz()
    fan_id, name = None, ""
    try:
        d = json.loads(netz.hol(BASIS + "/api/fan/2/collection_summary"))
        fan_id = d.get("fan_id")
        name = (d.get("collection_summary") or {}).get("username") or ""
    except ValueError:
        pass
    if not fan_id:                                   # zweiter Weg: die Startseite
        b = _blob(netz.hol(BASIS + "/"), "HomepageApp") or {}
        ident = (b.get("pageContext") or {}).get("identity") or {}
        fan_id = ident.get("fanId") if isinstance(ident, dict) else None
    if not isinstance(fan_id, int) or fan_id <= 0:
        raise Fehler("Bandcamp erkennt die Anmeldung nicht – den Keks „identity“ im Browser neu kopieren "
                     "(dort angemeldet bleiben) und noch einmal einfügen")
    k.update(fan_id=fan_id, name=name, geprueft=int(time.time()))
    _schreiben(KONTO, k, geheim=True)
    return {"fan_id": fan_id, "name": name}


def sammlung_holen():
    """Alle Käufe von Bandcamp holen (seitenweise) und merken."""
    netz, k = _netz()
    if not k.get("fan_id"):
        pruefen()
        k = _lesen(KONTO, {})
    eintraege, gesehen = [], set()
    marke = f"{int(time.time())}::a::"
    melden(phase="sammlung", text="Sammlung wird geholt …", anzahl=0, fehler="")
    for _ in range(200):                             # 200 Seiten × 100 = mehr als genug, aber nie endlos
        d = json.loads(netz.hol(BASIS + "/api/fancollection/1/collection_items",
                                {"fan_id": k["fan_id"], "older_than_token": marke, "count": 100}))
        stuecke = d.get("items") or []
        if not stuecke:
            break
        adressen = d.get("redownload_urls") or {}
        vorher = marke
        for it in stuecke:
            marke = it.get("token") or marke
            i = it.get("item_id")
            if i is None or i in gesehen or not it.get("band_name") or not it.get("item_title"):
                continue
            gesehen.add(i)
            art_nr = it.get("item_art_id")
            eintraege.append({
                "id": i, "kuenstler": it["band_name"], "titel": it["item_title"],
                "art": "titel" if (it.get("item_type") or it.get("tralbum_type")) in ("track", "t") else "album",
                "bild": f"https://f4.bcbits.com/img/a{int(art_nr):010d}_3.jpg" if art_nr else "",
                "gekauft": it.get("purchased") or "", "seite": it.get("item_url") or "",
                "laden": adressen.get(f"{it.get('sale_item_type')}{it.get('sale_item_id')}", ""),
            })
        melden(anzahl=len(eintraege), text=f"Sammlung wird geholt … {len(eintraege)} Käufe")
        if marke == vorher or not d.get("more_available", True):
            break
        time.sleep(PAUSE_ZWISCHEN)
    _schreiben(SAMMLUNG, {"geholt": int(time.time()), "eintraege": eintraege}, geheim=True)
    melden(phase="", text=f"✓ {len(eintraege)} Käufe gefunden", anzahl=len(eintraege))
    return len(eintraege)


def _sauber(name, laenge=90):
    """Ein Name, der als Ordner oder Datei taugt (auch unter Windows über die Netz-Freigabe)."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name or "")).strip(" .")
    return (name[:laenge].rstrip(" .")) or "Unbenannt"


def _datei_adresse(netz, e, fmt):
    """Von der „Erneut laden“-Seite eines Kaufs zur Adresse der Datei im gewünschten Format."""
    b = _blob(netz.hol(e["laden"]), "pagedata")
    if not b:
        raise Fehler("Die Download-Seite ließ sich nicht lesen (Anmeldung abgelaufen?)")
    stuecke = b.get("digital_items") or b.get("download_items") or []
    wahl = next((x for x in stuecke if x.get("item_id") == e["id"]), stuecke[0] if stuecke else None)
    formate = (wahl or {}).get("downloads") or {}
    if not formate:
        raise Fehler("Für diesen Kauf gibt es keinen Download (z. B. nur Platte oder Vorbestellung)")
    for f in [fmt] + [x for x in ERSATZ if x != fmt]:
        if f in formate and formate[f].get("url"):
            adresse = formate[f]["url"]
            break
    else:
        raise Fehler("Kein passendes Format im Angebot: " + ", ".join(formate))
    # Bandcamp bereitet die Datei manchmal erst vor: die „stat“-Adresse sagt, ob sie fertig ist – oder nennt eine neue
    teile = urlsplit(adresse)
    pfad = teile.path.split("/")
    if len(pfad) > 1 and pfad[1] == "download":
        pfad[1] = "statdownload"
        try:
            antwort = netz.hol(urlunsplit((teile.scheme, teile.netloc, "/".join(pfad), teile.query, "")))
            m = re.search(r'"download_url"\s*:\s*"([^"]+)"', antwort)
            if m:
                adresse = m.group(1).replace("\\/", "/")
        except Fehler:
            pass
    return adresse, f


def _auspacken(zip_pfad, ziel):
    """ZIP flach in den Zielordner – nie aus dem Ordner heraus."""
    n = 0
    with zipfile.ZipFile(zip_pfad) as z:
        if z.testzip() is not None:
            raise Fehler("Die geladene Datei ist beschädigt")
        os.makedirs(ziel, exist_ok=True)
        benutzt = set()
        for info in z.infolist():
            if info.is_dir():
                continue
            name = _sauber(os.path.basename(info.filename.replace("\\", "/")), 150)
            stamm, endung = os.path.splitext(name)
            i = 1
            while name.lower() in benutzt:
                i += 1
                name = f"{stamm} ({i}){endung}"
            benutzt.add(name.lower())
            with z.open(info) as q, open(os.path.join(ziel, name), "wb") as zf:
                shutil.copyfileobj(q, zf, 1 << 20)
            n += 1
    return n


def _hat_musik(ordner):
    try:
        return any(f.lower().endswith(AUDIO) for f in os.listdir(ordner))
    except OSError:
        return False


def laden(e, fmt, netz):
    """Einen Kauf laden und in den Musik-Ordner legen. → (Pfad relativ zum Musik-Ordner, benutztes Format)"""
    adresse, fmt = _datei_adresse(netz, e, fmt)
    os.makedirs(TEIL, exist_ok=True)
    tmp = os.path.join(TEIL, f"{e['id']}.teil")
    info = {}

    def strom(kopf, lese):
        typ = (kopf.get("Content-Type") or kopf.get("Content-type") or "").split(";")[0].strip().lower()
        if typ == "text/html":
            raise Fehler("Statt der Datei kam eine Seite – Bandcamp will vermutlich eine Bestätigung per E-Mail "
                         "(Kauf einmal im Browser laden)")
        gesamt = int(kopf.get("Content-Length") or kopf.get("Content-length") or 0)
        os.makedirs(MUSIK, exist_ok=True)
        frei = min(shutil.disk_usage(TEIL).free, shutil.disk_usage(MUSIK).free)
        if gesamt and frei < gesamt * 2.2 + 300e6:
            raise Fehler(f"Zu wenig Platz: gebraucht werden etwa {gesamt * 2.2 / 1e6:.0f} MB, frei sind {frei / 1e6:.0f} MB")
        info["name"] = ""
        m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", kopf.get("Content-Disposition") or "")
        if m:
            info["name"] = unquote(m.group(1))
        geladen_, letzte = 0, 0.0
        with open(tmp, "wb") as f:
            while True:
                stueck = lese(1 << 16)
                if not stueck:
                    break
                f.write(stueck)
                geladen_ += len(stueck)
                if time.time() - letzte > 1:
                    letzte = time.time()
                    melden(prozent=round(geladen_ * 100 / gesamt, 1) if gesamt else 0, mb=round(geladen_ / 1e6, 1))
        if not geladen_ or (gesamt and geladen_ < gesamt):
            raise Fehler("Der Download brach ab")
        return geladen_

    try:
        netz.hol(adresse, strom=strom)
        kuenstler = _sauber(e["kuenstler"])
        if zipfile.is_zipfile(tmp):
            ziel = os.path.join(MUSIK, kuenstler, _sauber(e["titel"]))
            if _hat_musik(ziel):                      # dasselbe Album liegt schon da (anderes Format) → daneben
                ziel += f" ({fmt})"
            melden(text=f"Packe aus: {e['kuenstler']} – {e['titel']}")
            neu = ziel + ".neu"
            shutil.rmtree(neu, ignore_errors=True)
            _auspacken(tmp, neu)
            shutil.rmtree(ziel, ignore_errors=True)
            os.replace(neu, ziel)
        else:                                         # ein einzelner Titel kommt als Datei
            endung = os.path.splitext(info.get("name") or "")[1] or "." + FORMATE[fmt][1]
            os.makedirs(os.path.join(MUSIK, kuenstler), exist_ok=True)
            ziel = os.path.join(MUSIK, kuenstler, _sauber(f"{e['kuenstler']} - {e['titel']}", 150) + endung)
            shutil.move(tmp, ziel)
        return os.path.relpath(ziel, MUSIK), fmt
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def arbeiten():
    """Die Warteschlange abarbeiten – einer nach dem anderen, mit Rücksicht aufs Spielen."""
    os.makedirs(ORDNER, exist_ok=True)
    sperre = open(SPERRE, "a")
    try:
        fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0                                      # es läuft schon ein Lader
    shutil.rmtree(TEIL, ignore_errors=True)           # Reste eines abgebrochenen Laufs
    netz, _ = _netz()
    bekannt = {str(e["id"]): e for e in _lesen(SAMMLUNG, {}).get("eintraege", [])}
    fertig, gescheitert = 0, []
    melden(phase="laden", fertig=0, gescheitert=[], fehler="", prozent=0, aktuell="")
    while True:
        q = _lesen(AUFTRAEGE, [])
        if not q:
            break
        if os.path.exists(AUFTRITT):
            melden(phase="", text="Auftritts-Modus: Bandcamp-Downloads ruhen – die Auswahl bleibt gemerkt", aktuell="")
            return fertig
        if wird_gespielt():
            melden(text="wartet – es wird gespielt", aktuell="", prozent=0)
            time.sleep(20)
            continue
        a = q[0]
        e = bekannt.get(str(a["id"]))
        name = f"{e['kuenstler']} – {e['titel']}" if e else str(a["id"])
        melden(aktuell=name, prozent=0, mb=0, text=f"Lade: {name}", rest=len(q))
        try:
            if not e or not e.get("laden"):
                raise Fehler("nicht mehr in der Sammlung – Sammlung neu holen")
            pfad, fmt = laden(e, a.get("format", "mp3-320"), netz)
            g = _lesen(GELADEN, {})
            g[str(e["id"])] = {"format": fmt, "pfad": pfad, "zeit": int(time.time())}
            _schreiben(GELADEN, g)
            fertig += 1
        except Fehler as f:
            gescheitert.append({"name": name, "grund": str(f)})
            if isinstance(f, Abgewiesen):             # dann scheitert alles Weitere genauso → aufhören, Auswahl bleibt
                melden(phase="", fertig=fertig, gescheitert=gescheitert[-20:], aktuell="", fehler=str(f),
                       text="Bandcamp weist den Zynthian gerade ab – später noch einmal versuchen")
                return fertig
        except Exception as f:                        # nie an einem einzelnen Kauf hängen bleiben
            gescheitert.append({"name": name, "grund": f"{type(f).__name__}: {f}"})
        q = [x for x in _lesen(AUFTRAEGE, []) if str(x["id"]) != str(a["id"])]
        _schreiben(AUFTRAEGE, q)
        melden(fertig=fertig, gescheitert=gescheitert[-20:], rest=len(q))
        time.sleep(PAUSE_ZWISCHEN)
    melden(phase="", aktuell="", prozent=0, neu_da=fertig > 0,
           text=f"✓ {fertig} geladen" + (f" · {len(gescheitert)} gescheitert" if gescheitert else ""))
    return fertig


def einrichten():
    """Eigene Umgebung mit curl_cffi (meldet sich bei Bandcamp wie ein Browser). Einmalig, braucht Internet."""
    py = os.path.join(VENV, "bin", "python")
    melden(phase="einrichten", text="Bandcamp-Werkzeug wird eingerichtet (einmalig, braucht Internet) …", fehler="")
    try:
        if not os.path.exists(py):
            r = subprocess.run([sys.executable, "-m", "venv", VENV], capture_output=True, text=True, timeout=300)
            if r.returncode != 0:
                raise Fehler("Umgebung ließ sich nicht anlegen: " + (r.stderr or r.stdout).strip()[-300:])
        r = subprocess.run([py, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check", "curl_cffi"],
                           capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            raise Fehler("curl_cffi ließ sich nicht laden: " + (r.stderr or r.stdout).strip()[-300:])
    except (Fehler, OSError, subprocess.TimeoutExpired) as e:
        if not os.path.exists(py):
            shutil.rmtree(VENV, ignore_errors=True)
        melden(phase="", werkzeug_fehler=str(e), text="Bandcamp-Werkzeug fehlt – es wird ohne versucht")
        return False
    melden(phase="", werkzeug_fehler="", text="✓ Bandcamp-Werkzeug eingerichtet")
    return True


def main():
    was = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if was == "pruefen":
            print(json.dumps(dict(pruefen(), ok=True), ensure_ascii=False))
        elif was == "sammlung":
            print(json.dumps({"ok": True, "anzahl": sammlung_holen()}))
        elif was == "arbeiten":
            print(json.dumps({"ok": True, "fertig": arbeiten()}))
        elif was == "einrichten":
            print(json.dumps({"ok": einrichten()}))
        else:
            print("bandcamp.py pruefen | sammlung | arbeiten | einrichten")
            return 2
    except Fehler as e:
        melden(phase="", fehler=str(e), text=str(e), abgewiesen=isinstance(e, Abgewiesen))
        print(json.dumps({"ok": False, "fehler": str(e), "abgewiesen": isinstance(e, Abgewiesen)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
