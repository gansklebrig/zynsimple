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

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.append(_HIER)          # auch wenn das Mischpult dieses Modul per Dateipfad lädt (hinten anhängen: verdrängt nichts)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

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
PLAYLISTS = os.path.join(ORDNER, "playlists.json")            # Playlists aus der Bandcamp-App (Titel-Listen)
PL_OFFEN = os.path.join(ORDNER, "playlists-offen.json")       # sollen im DJ-Pult angelegt werden (macht die Zentrale)
PL_WAHL = os.path.join(ORDNER, "playlists-wahl.json")         # je Playlist: welche Titel gewählt wurden (sammelt sich an)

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
    return sicher.json_lesen(pfad, sonst)             # halb geschrieben/kaputt → letzte gute Fassung (.bak)


def _schreiben(pfad, daten, geheim=False):
    # Zentrale und dieser Arbeiter-Prozess schreiben dieselben Dateien → atomar, mit .bak, unter Sperre
    with sicher.sperre(pfad):
        sicher.json_schreiben(pfad, daten, rechte=0o600 if geheim else 0o644)


_stand = {}


_lauf = {"an": False, "erledigt": 0, "rest": 0}      # für den Gesamtfortschritt über alle Downloads eines Laufs


def melden(**kw):
    """Fortschritt für die Zentrale. Während eines Laufs kommt der Gesamtfortschritt über alle Aufträge dazu:
    fertige Aufträge zählen ganz, der laufende anteilig (Download 90 %, Auspacken der Rest) – ohne Mehrarbeit."""
    if _lauf["an"] and ("prozent" in kw or "rest" in kw or "fertig" in kw):
        p = kw.get("prozent", _stand.get("prozent", 0)) or 0
        teil = 0.0 if not _stand.get("aktuell") and not kw.get("aktuell") else min(p, 100) / 100 * 0.9
        if kw.get("auspacken"):
            teil = 0.95
        ges = _lauf["erledigt"] + _lauf["rest"]
        kw.update(gesamt_prozent=round((_lauf["erledigt"] + teil) * 100 / ges, 1) if ges else 0,
                  gesamt_nr=min(_lauf["erledigt"] + 1, ges), gesamt_von=ges)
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
    for p in (KONTO, SAMMLUNG, AUFTRAEGE, STAND, PLAYLISTS):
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
        teil = ordner_da and bool(g.get("teil"))          # nur die Titel einer Playlist liegen da, nicht das ganze Album
        eintraege.append({
            "id": e["id"], "kuenstler": e["kuenstler"], "titel": e["titel"], "art": e["art"], "bild": e.get("bild", ""),
            "gekauft": e.get("gekauft", ""), "seite": e.get("seite", ""), "ladbar": bool(e.get("laden")),
            "album_id": e.get("album_id"), "versteckt": bool(e.get("versteckt")),
            "da": not teil and (ordner_da or (norm(e["kuenstler"]), norm(e["titel"])) in da_),
            "teil": len(g.get("titel") or []) if teil else 0,
            "format": g.get("format", "") if ordner_da else "",
            "wartet": wartet.get(i, {}).get("format", ""),
        })
    return {"eintraege": eintraege, "geholt": s.get("geholt", 0), "gesamt": len(eintraege),
            "fehlen": sum(1 for e in eintraege if not e["da"] and e["ladbar"])}


def _kauf_finder(eintraege):
    """Zu einem Playlist-Titel den passenden Kauf finden: über die Album-Nummer (auch bei Platte/Kassette mit
    Download), über die Titel-Nummer (Einzelkauf) und zuletzt über Künstler + Album bzw. Künstler + Titel."""
    nach_id, nach_name = {}, {}
    for e in eintraege:
        for i in (e["id"], e.get("album_id")):
            if i is not None:
                alt = nach_id.get(i)
                if not alt or (not alt["ladbar"] and e["ladbar"]):
                    nach_id[i] = e
        schl = (e["art"], norm(e["kuenstler"]), norm(e["titel"]))
        if schl not in nach_name or (not nach_name[schl]["ladbar"] and e["ladbar"]):
            nach_name[schl] = e

    def finden(t):
        kandidaten = [nach_id.get(t.get("album_id")), nach_id.get(t.get("id")),
                      nach_name.get(("album", norm(t.get("kuenstler", "")), norm(t.get("album", "")))) if t.get("album") else None,
                      nach_name.get(("titel", norm(t.get("kuenstler", "")), norm(t.get("titel", "")))),
                      ]
        kandidaten = [k for k in kandidaten if k]
        return next((k for k in kandidaten if k["ladbar"]), kandidaten[0] if kandidaten else None)
    return finden


def playlists(bibliothek=()):
    """Die Playlists aus der Bandcamp-App – je Playlist: welche Käufe dafür nötig sind und was davon fehlt."""
    s = sammlung(bibliothek)
    kauf = {e["id"]: e for e in s["eintraege"]}
    finde = _kauf_finder(s["eintraege"])
    geladen = _lesen(GELADEN, {})
    offen = {str(o["id"]): o for o in _lesen(PL_OFFEN, [])}
    erg = []
    for p in _lesen(PLAYLISTS, {}).get("playlists", []):
        noetig, fremd = {}, 0
        for t in p.get("titel", []):
            k = finde(t)
            if not k or not k["ladbar"]:
                fremd += 1                               # nicht (mehr) in der Sammlung oder ohne Download
                continue
            noetig.setdefault(k["id"], []).append(norm(t["titel"]))
        fehlen = 0
        for i, titel in noetig.items():
            k = kauf[i]
            hat = set(geladen.get(str(i), {}).get("titel") or []) if k["teil"] else set()
            if not k["da"] and not set(titel) <= hat:
                fehlen += 1
        o = offen.get(str(p["id"]))
        erg.append({"id": p["id"], "name": p["name"], "anzahl": len(p.get("titel", [])), "privat": bool(p.get("privat")),
                    "voll": bool(p.get("titel_liste_voll", True)),
                    "kaeufe": len(noetig), "fehlen": fehlen, "fremd": fremd,
                    "im_pult": "" if not o else f"{o.get('gefunden', 0)} von {len(o['titel'])} Titeln im DJ-Pult"})
    roh = _lesen(PLAYLISTS, {})
    return {"playlists": erg, "geholt": roh.get("geholt", 0), "fehler": roh.get("fehler", ""), "hinweis": roh.get("hinweis", "")}


def playlist_titel(pid, bibliothek=()):
    """Die Titel einer Bandcamp-Playlist, je mit Stand: „da“ (auf dem Zynthian), „fehlt“ (lässt sich laden) oder
    „ohne“ (nicht in deiner Sammlung bzw. ohne Download) – für die Auswahl in der Zentrale."""
    p = next((x for x in _lesen(PLAYLISTS, {}).get("playlists", []) if str(x["id"]) == str(pid)), None)
    if not p:
        raise Fehler("Diese Playlist gibt es nicht (mehr) – Sammlung neu holen")
    s = sammlung(bibliothek)
    kauf = {e["id"]: e for e in s["eintraege"]}
    finde = _kauf_finder(s["eintraege"])
    geladen = _lesen(GELADEN, {})
    gewaehlt = set(str(x) for x in _lesen(PL_WAHL, {}).get(str(pid), []))
    erg = []
    for t in p.get("titel", []):
        k = finde(t)
        if not k or not k["ladbar"]:
            st = "ohne"
        else:
            hat = set(geladen.get(str(k["id"]), {}).get("titel") or []) if k["teil"] else set()
            st = "da" if (k["da"] or norm(t["titel"]) in hat) else ("wartet" if k["wartet"] else "fehlt")
        erg.append({"id": t["id"], "titel": t["titel"], "kuenstler": t["kuenstler"], "album": t.get("album", ""), "stand": st,
                    "gewaehlt": str(t["id"]) in gewaehlt, "kauf": k["id"] if k else None, "bild": (k or {}).get("bild", ""),
                    "format": (k or {}).get("format", "") if st == "da" else "", "wartet": (k or {}).get("wartet", "")})
    return {"id": p["id"], "name": p["name"], "titel": erg}


def playlist_einreihen(pid, fmt, ganze_alben=False, nur=None):
    """Eine Playlist holen: alles, was dafür fehlt, in die Warteschlange – wahlweise nur die Titel der Playlist
    (spart Platz) oder die ganzen Alben. Außerdem vormerken, dass sie im DJ-Pult als Playlist angelegt wird.
    nur = Liste von Titel-Nummern: nur diese Titel (sie sammeln sich an – wer später weitere wählt, bekommt sie dazu;
    die Playlist im DJ-Pult behält die Reihenfolge aus Bandcamp)."""
    if fmt not in FORMATE:
        raise Fehler("Dieses Format gibt es nicht")
    p = next((x for x in _lesen(PLAYLISTS, {}).get("playlists", []) if str(x["id"]) == str(pid)), None)
    if not p:
        raise Fehler("Diese Playlist gibt es nicht (mehr) – Sammlung neu holen")
    if not p.get("titel"):
        raise Fehler(f"Von „{p.get('name', 'Playlist')}“ kennt der Zynthian noch keine Titel – „↻ Playlists holen“ tippen "
                     "(klappt es dann immer noch nicht, steht ein Bericht im Diagnose-Ordner)")
    if nur is not None:
        wahl = _lesen(PL_WAHL, {})
        alle = set(str(x) for x in wahl.get(str(p["id"]), [])) | {str(x) for x in nur}
        if not nur:
            raise Fehler("Keine Titel gewählt")
        wahl[str(p["id"])] = sorted(alle)
        _schreiben(PL_WAHL, wahl)
        p = dict(p, titel=[t for t in p.get("titel", []) if str(t["id"]) in alle])
    else:
        wahl = _lesen(PL_WAHL, {})
        if wahl.pop(str(p["id"]), None) is not None:
            _schreiben(PL_WAHL, wahl)
    s = sammlung()
    kauf = {e["id"]: e for e in s["eintraege"]}
    finde = _kauf_finder(s["eintraege"])
    geladen = _lesen(GELADEN, {})
    noetig = {}
    for t in p.get("titel", []):
        k = finde(t)
        if k and k["ladbar"]:
            noetig.setdefault(k["id"], []).append(t["titel"])
    q = _lesen(AUFTRAEGE, [])
    drin = {str(a["id"]): a for a in q}
    neu = 0
    for i, titel in noetig.items():
        k = kauf[i]
        hat = set(geladen.get(str(i), {}).get("titel") or []) if k["teil"] else set()
        if k["da"] or {norm(x) for x in titel} <= hat:
            continue
        a = drin.get(str(i))
        nur = None if ganze_alben or k["art"] != "album" else titel
        if a:                                            # steht schon an: Wünsche zusammenlegen
            if a.get("nur") is not None:
                a["nur"] = None if nur is None else sorted(set(a["nur"]) | set(nur))
            continue
        a = {"id": i, "format": fmt, "nur": nur}
        q.append(a)
        drin[str(i)] = a
        neu += 1
    _schreiben(AUFTRAEGE, q)
    offen = [o for o in _lesen(PL_OFFEN, []) if str(o["id"]) != str(p["id"])]
    offen.append({"id": p["id"], "name": p["name"], "gefunden": 0,
                  "titel": [{"kuenstler": t["kuenstler"], "titel": t["titel"], "album": t.get("album", "")} for t in p.get("titel", [])]})
    _schreiben(PL_OFFEN, offen)
    return neu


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
    # jedes Element (div, section, script …), Anführungszeichen " oder ' – Bandcamp wechselt das je nach Seite
    k = re.escape(kennung)
    for muster in (r'<[A-Za-z][\w-]*\b[^>]*?\bid=(["\'])' + k + r'\1[^>]*?\bdata-blob=(["\'])(.*?)\2',
                   r'<[A-Za-z][\w-]*\b[^>]*?\bdata-blob=(["\'])(.*?)\1[^>]*?\bid=(["\'])' + k + r'\3'):
        m = re.search(muster, seite, re.S)
        if not m:
            continue
        roh = m.group(3) if m.re.groups == 3 and m.group(3) and m.group(3) not in ('"', "'") else m.group(2)
        try:
            return json.loads(html.unescape(roh))
        except ValueError:
            continue
    return None


def _bericht(art, text):
    """Kurzer Fehlerbericht in den Diagnose-Ordner (geht mit dem Diagnose-Upload mit) – ohne Keks, ohne Seiteninhalt."""
    try:
        ordner = os.environ.get("ZS_BC_DIAG", os.path.join(MUSIK, "_Diagnose"))
        os.makedirs(ordner, exist_ok=True)
        with open(os.path.join(ordner, f"bandcamp-{art}-{time.strftime('%Y-%m-%d_%H%M%S')}.txt"), "w", encoding="utf-8") as f:
            f.write(f"Bandcamp {art} · {time.strftime('%Y-%m-%d %H:%M:%S')}\n{text}\n")
    except OSError:
        pass


def _alle_blobs(seite):
    """Alle data-blob-Daten einer Seite (für Seiten, deren Aufbau Bandcamp geändert hat)."""
    erg = []
    for m in re.finditer(r'\bdata-blob=(["\'])(.*?)\1', seite, re.S):
        try:
            erg.append(json.loads(html.unescape(m.group(2))))
        except ValueError:
            pass
    return erg


def _als_daten(wert, tiefe=0):
    """JSON in Zeichenketten aufmachen (Bandcamp legt manche Teile als Text-JSON ab)."""
    if isinstance(wert, str) and tiefe < 3 and wert[:1] in "{[":
        try:
            return _als_daten(json.loads(wert), tiefe + 1)
        except ValueError:
            return wert
    return wert


def _suche_playlist(wert, tiefe=0):
    """Irgendwo in den Seitendaten das Stück mit der Titelliste finden: ein Objekt mit „tracks“ (Liste von Titeln mit
    id/title) oder „additionalTrackIds“ – egal, wie tief Bandcamp es gerade verschachtelt."""
    wert = _als_daten(wert)
    if tiefe > 8:
        return None
    if isinstance(wert, dict):
        for schl in ("tracks", "trackList", "track_list", "items"):
            t = _als_daten(wert.get(schl))
            if isinstance(t, list) and t and isinstance(t[0], dict) and \
                    any(k in t[0] for k in ("title", "trackTitle", "track_title", "trackId", "track_id")):
                return dict(wert, tracks=t)
        if wert.get("additionalTrackIds"):
            return wert
        for k in ("appData", "playlist", "data", "pageData", "props"):
            if k in wert:
                r = _suche_playlist(wert[k], tiefe + 1)
                if r:
                    return r
        for v in wert.values():
            if isinstance(v, (dict, list, str)):
                r = _suche_playlist(v, tiefe + 1)
                if r:
                    return r
    elif isinstance(wert, list):
        for v in wert[:200]:
            r = _suche_playlist(v, tiefe + 1)
            if r:
                return r
    return None


def _aufbau(wert, tiefe=0):
    """Nur die Schlüssel und Typen (ohne Inhalte) – für den Bericht, wenn keine Titel gefunden werden."""
    wert = _als_daten(wert)
    if isinstance(wert, dict) and tiefe < 2:
        return "{" + ", ".join(f"{k}: {_aufbau(v, tiefe + 1)}" for k, v in list(wert.items())[:25]) + "}"
    if isinstance(wert, list):
        return f"Liste[{len(wert)}]"
    return type(wert).__name__


def _playlist_daten(seite):
    """Die Playlist-Daten (mit tracks/additionalTrackIds) aus einer Playlist-Seite – erst am bekannten Platz
    (#PlaylistPage → appData), sonst in allen data-blob der Seite, beliebig tief."""
    b = _blob(seite, "PlaylistPage")
    if isinstance(b, dict) and isinstance(_als_daten(b.get("appData")), dict):
        app = _als_daten(b["appData"])
        if app.get("tracks") or app.get("additionalTrackIds"):
            return app
    for kandidat in ([b] if b else []) + _alle_blobs(seite):
        r = _suche_playlist(kandidat)
        if r:
            return r
    return _als_daten(b.get("appData")) if isinstance(b, dict) and isinstance(_als_daten(b.get("appData")), dict) else {}


def _seitenbild(seite):
    """Kurze Beschreibung einer Seite für den Fehlerbericht (ohne Inhalte): Titel, Elemente mit id und data-blob."""
    titel = re.search(r"<title>(.*?)</title>", seite, re.S)
    ids = re.findall(r'<([A-Za-z][\w-]*)[^>]*\bid=["\']([^"\']+)["\'][^>]*\bdata-blob', seite)[:10]
    return (f"Seite „{(titel.group(1).strip() if titel else '?')[:80]}“, {len(seite)} Zeichen, "
            f"data-blob an: {', '.join(f'<{t} id={i}>' for t, i in ids) or 'keinem Element mit id'}, "
            f"data-blob gesamt: {len(re.findall('data-blob=', seite))}")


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


def _kaeufe_holen(netz, k, wo, eintraege, gesehen, versteckt=False):
    """Eine Liste der Käufe seitenweise holen (sichtbare oder versteckte)."""
    marke = f"{int(time.time())}::a::"
    for _ in range(200):                             # 200 Seiten × 100 = mehr als genug, aber nie endlos
        d = json.loads(netz.hol(BASIS + f"/api/fancollection/1/{wo}",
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
                # Platte/Kassette mit Download: item_id ist die Nummer des Pakets, das Album steckt in tralbum_id
                "album_id": it.get("tralbum_id") or it.get("album_id"),
                "bild": f"https://f4.bcbits.com/img/a{int(art_nr):010d}_3.jpg" if art_nr else "",
                "gekauft": it.get("purchased") or "", "seite": it.get("item_url") or "",
                "laden": adressen.get(f"{it.get('sale_item_type')}{it.get('sale_item_id')}", ""),
                "versteckt": versteckt,
            })
        melden(anzahl=len(eintraege), text=f"Sammlung wird geholt … {len(eintraege)} Käufe")
        if marke == vorher or not d.get("more_available", True):
            break
        time.sleep(PAUSE_ZWISCHEN)


def sammlung_holen():
    """Alle Käufe von Bandcamp holen (seitenweise) und merken."""
    netz, k = _netz()
    if not k.get("fan_id"):
        pruefen()
        k = _lesen(KONTO, {})
    eintraege, gesehen = [], set()
    melden(phase="sammlung", text="Sammlung wird geholt …", anzahl=0, fehler="")
    _kaeufe_holen(netz, k, "collection_items", eintraege, gesehen)
    try:                                             # in der Sammlung „versteckte“ Käufe gehören dir genauso
        _kaeufe_holen(netz, k, "hidden_items", eintraege, gesehen, versteckt=True)
    except Abgewiesen:
        raise
    except Exception:
        pass
    _schreiben(SAMMLUNG, {"geholt": int(time.time()), "eintraege": eintraege}, geheim=True)
    n_pl = 0
    try:
        n_pl = playlists_holen()
    except Exception as e:                           # Playlists sind Zugabe – die Sammlung zählt auch ohne
        alt = _lesen(PLAYLISTS, {})
        alt["fehler"] = f"Playlists ließen sich nicht holen: {e}"
        alt.setdefault("playlists", [])
        _schreiben(PLAYLISTS, alt)
    melden(phase="", text=f"✓ {len(eintraege)} Käufe" + (f" und {n_pl} Playlists" if n_pl else "") + " gefunden",
           anzahl=len(eintraege))
    return len(eintraege)


def playlists_holen():
    """Die Playlists aus der Bandcamp-App holen (Liste, dann je Playlist die Titel). Diese Wege sind noch jünger und
    wackliger als die Sammlung – scheitert es, bleibt die Sammlung trotzdem heil."""
    netz, k = _netz()
    if not k.get("fan_id"):
        raise Fehler("Konto noch nicht geprüft – erst „Sammlung neu holen“")
    liste, marke, gesamt = [], None, None
    for _ in range(50):
        frage = {"page_fan_id": k["fan_id"], "page_size": 20, "query": ""}
        if marke:
            frage["next_cursor"] = marke
        d = json.loads(netz.hol(BASIS + "/api/fan_collection/1/playlists", frage))
        if not isinstance(d, dict):
            raise Fehler("Bandcamp antwortet bei den Playlists unerwartet")
        if d.get("error"):
            raise Fehler(f"Bandcamp meldet bei den Playlists: {str(d.get('error_message') or d.get('error'))[:120]}")
        liste += d.get("items") or []
        gesamt = d.get("totalCount") if gesamt is None else gesamt
        marke = d.get("nextCursor")
        if not marke or not d.get("items"):
            break
        time.sleep(PAUSE_ZWISCHEN)
    vorher = {str(p.get("id")): p for p in _lesen(PLAYLISTS, {}).get("playlists", [])}
    erg, probleme = [], []
    for n, it in enumerate(liste, 1):
        melden(text=f"Playlists werden geholt … {n} von {len(liste)}")
        seite = it.get("itemUrl") or ""
        html_seite = ""
        try:
            html_seite = netz.hol(seite) if seite else ""
        except Abgewiesen:
            raise
        except Fehler:
            if str(it.get("itemId")) not in vorher:
                raise
                                                         # eine Seite klemmt: die zuletzt geholte Fassung behalten (unten)
        app = _playlist_daten(html_seite) if html_seite else {}
        titel = list(app.get("tracks") or [])
        soll = (it.get("tracksSummary") or {}).get("totalCount") or 0
        if html_seite and soll and not titel and not app.get("additionalTrackIds"):
            _b = _blob(html_seite, "PlaylistPage")
            probleme.append(f"„{it.get('title') or '?'}“: {soll} Titel laut Bandcamp, aber keine Titeldaten auf der Seite "
                            f"({_seitenbild(html_seite)}; Aufbau: {_aufbau(_b)[:1500]})")
        mehr = [i for i in (app.get("additionalTrackIds") or []) if i not in {t.get("id") for t in titel}]
        for a in range(0, len(mehr), 50):                # lange Playlists kommen in Stücken
            time.sleep(PAUSE_ZWISCHEN)
            titel += json.loads(netz.hol(BASIS + "/api/playlist/1/load_web_tracks_async",
                                         {"playlist_id": app.get("playlistId") or it.get("itemId"), "track_ids": mehr[a:a + 50]})) or []
        erg.append({"id": it.get("itemId"), "name": it.get("title") or app.get("title") or "Playlist", "seite": seite,
                    "privat": bool(it.get("isPrivate")),
                    "titel_liste_voll": len(titel) >= ((it.get("tracksSummary") or {}).get("totalCount") or 0),
                    "titel": [{"id": t.get("id"), "titel": t.get("title") or "", "kuenstler": t.get("artistName") or "",
                               "album_id": (t.get("album") or {}).get("id") or t.get("albumId") or t.get("album_id"),
                               "album": (t.get("album") or {}).get("title") or t.get("albumTitle") or ""}
                              for t in titel if t.get("id") and t.get("title")]})
        alt = vorher.get(str(it.get("itemId")))
        if not erg[-1]["titel"] and alt and alt.get("titel"):
            erg[-1] = dict(alt, name=erg[-1]["name"])   # Seite kam leer/kaputt: lieber die alte Titelliste als keine
        time.sleep(PAUSE_ZWISCHEN)
    if not erg and gesamt and vorher:                    # Bandcamp nennt Playlists, gibt aber keine heraus → nichts verlieren
        alt = _lesen(PLAYLISTS, {})
        alt.update(hinweis=f"Bandcamp nennt {gesamt} Playlists, gab aber gerade keine heraus – die zuletzt geholten bleiben. "
                           "„↻ Playlists holen“ später nochmal tippen.", fehler="")
        _schreiben(PLAYLISTS, alt)
        return len(alt.get("playlists", []))
    hinweis = "" if erg else ("Bandcamp meldet für dieses Konto keine Playlists. Sie entstehen in der Bandcamp-App und brauchen "
                              "eigene Käufe; sind sie privat, sieht sie nur dein angemeldetes Konto." if not gesamt else
                              f"Bandcamp nennt {gesamt} Playlists, gab aber keine heraus – bitte „Playlists holen“ nochmal tippen.")
    if probleme:
        hinweis = (hinweis + " " if hinweis else "") + "Bei manchen Playlists fehlen die Titel – Bericht gespeichert."
        _bericht("playlists", "\n".join(probleme))
    _schreiben(PLAYLISTS, {"geholt": int(time.time()), "playlists": erg, "fehler": "", "hinweis": hinweis})
    return len(erg)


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


def _passt(dateiname, titel):
    """Gehört diese Datei aus dem Album-ZIP zu einem der gewünschten Titel? (Bandcamp: „Künstler - Album - 03 Titel.mp3“)"""
    stamm = norm(os.path.splitext(os.path.basename(dateiname.replace("\\", "/")))[0])
    return next((t for t in titel if norm(t) and stamm.endswith(norm(t))), None)


def _auspacken(zip_pfad, ziel, nur=None):
    """ZIP flach in den Zielordner – nie aus dem Ordner heraus. nur = Liste von Titeln: dann nur diese (und das Cover).
    Lässt sich einer der gewünschten Titel im ZIP nicht finden, wird lieber alles ausgepackt (→ None statt der Liste)."""
    n = 0
    with zipfile.ZipFile(zip_pfad) as z:
        if z.testzip() is not None:
            raise Fehler("Die geladene Datei ist beschädigt")
        if nur is not None:
            gefunden = {_passt(i.filename, nur) for i in z.infolist() if i.filename.lower().endswith(AUDIO)}
            if not all(t in gefunden for t in nur):
                nur = None
        os.makedirs(ziel, exist_ok=True)
        benutzt = set()
        for info in z.infolist():
            if info.is_dir():
                continue
            if nur is not None and info.filename.lower().endswith(AUDIO) and not _passt(info.filename, nur):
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
    return nur


def _hat_musik(ordner):
    try:
        return any(f.lower().endswith(AUDIO) for f in os.listdir(ordner))
    except OSError:
        return False


def laden(e, fmt, netz, nur=None, vorher=None):
    """Einen Kauf laden und in den Musik-Ordner legen. nur = nur diese Titel des Albums behalten (für Playlists);
    vorher = der bisherige Merk-Eintrag dieses Kaufs. → (Pfad relativ zum Musik-Ordner, Format, behaltene Titel oder None)"""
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
            teil_da = bool(vorher and vorher.get("teil") and vorher.get("format") == fmt
                           and os.path.isdir(os.path.join(MUSIK, vorher.get("pfad", "\0"))))
            if teil_da:                               # ein Teil dieses Albums liegt schon da → ergänzen bzw. ersetzen
                ziel = os.path.join(MUSIK, vorher["pfad"])
            elif _hat_musik(ziel):                    # dasselbe Album liegt schon da (anderes Format) → daneben
                ziel += f" ({fmt})"
            melden(text=f"Packe aus: {e['kuenstler']} – {e['titel']}", prozent=100, auspacken=True)
            neu = ziel + ".neu"
            shutil.rmtree(neu, ignore_errors=True)
            behalten = _auspacken(tmp, neu, nur)
            if behalten is not None and teil_da:      # weitere Titel zu den schon vorhandenen legen
                for f in os.listdir(neu):
                    os.replace(os.path.join(neu, f), os.path.join(ziel, f))
                shutil.rmtree(neu, ignore_errors=True)
                behalten = sorted(set(behalten) | set(vorher.get("titel_roh") or []))
            else:
                shutil.rmtree(ziel, ignore_errors=True)
                os.replace(neu, ziel)
            return os.path.relpath(ziel, MUSIK), fmt, behalten
        else:                                         # ein einzelner Titel kommt als Datei
            endung = os.path.splitext(info.get("name") or "")[1] or "." + FORMATE[fmt][1]
            os.makedirs(os.path.join(MUSIK, kuenstler), exist_ok=True)
            ziel = os.path.join(MUSIK, kuenstler, _sauber(f"{e['kuenstler']} - {e['titel']}", 150) + endung)
            shutil.move(tmp, ziel)
        return os.path.relpath(ziel, MUSIK), fmt, None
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
    _lauf.update(an=True, erledigt=0, rest=len(_lesen(AUFTRAEGE, [])))
    melden(phase="laden", fertig=0, gescheitert=[], fehler="", prozent=0, aktuell="")
    try:
        return _abarbeiten(netz, bekannt, fertig, gescheitert)
    finally:
        _lauf["an"] = False
        melden(gesamt_prozent=0, gesamt_nr=0, gesamt_von=0)


def _abarbeiten(netz, bekannt, fertig, gescheitert):
    while True:
        q = _lesen(AUFTRAEGE, [])
        _lauf["rest"] = len(q)                        # kommen unterwegs Aufträge dazu, wächst das Ganze mit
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
        melden(aktuell=name, prozent=0, mb=0, auspacken=False, text=f"Lade: {name}", rest=len(q))
        try:
            if not e or not e.get("laden"):
                raise Fehler("nicht mehr in der Sammlung – Sammlung neu holen")
            g = _lesen(GELADEN, {})
            pfad, fmt, behalten = laden(e, a.get("format", "mp3-320"), netz, a.get("nur"), g.get(str(e["id"])))
            g[str(e["id"])] = {"format": fmt, "pfad": pfad, "zeit": int(time.time())}
            if behalten is not None:                  # nur einzelne Titel des Albums (für eine Playlist)
                g[str(e["id"])].update(teil=True, titel_roh=behalten, titel=sorted({norm(t) for t in behalten}))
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
        _lauf["erledigt"] += 1
        _lauf["rest"] = len(q)
        melden(fertig=fertig, gescheitert=gescheitert[-20:], rest=len(q), prozent=0, aktuell="", auspacken=False)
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
        elif was == "playlists":
            melden(phase="playlists", fehler="", text="Playlists werden geholt …")
            try:
                n = playlists_holen()
            except Fehler as e:
                alt = _lesen(PLAYLISTS, {})
                alt.update(fehler=f"Playlists ließen sich nicht holen: {e}", geholt=int(time.time()))
                alt.setdefault("playlists", [])
                _schreiben(PLAYLISTS, alt)
                raise
            melden(phase="", text=f"✓ {n} Playlists gefunden" if n else "Keine Playlists gefunden – siehe Hinweis bei den Playlists")
            print(json.dumps({"ok": True, "anzahl": n}))
        elif was == "arbeiten":
            print(json.dumps({"ok": True, "fertig": arbeiten()}))
        elif was == "einrichten":
            print(json.dumps({"ok": einrichten()}))
        else:
            print("bandcamp.py pruefen | sammlung | playlists | arbeiten | einrichten")
            return 2
    except Fehler as e:
        melden(phase="", fehler=str(e), text=str(e), abgewiesen=isinstance(e, Abgewiesen))
        print(json.dumps({"ok": False, "fehler": str(e), "abgewiesen": isinstance(e, Abgewiesen)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
