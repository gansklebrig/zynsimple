# -*- coding: utf-8 -*-
"""
ZynSimple – 📲 Die Zentrale-App fürs Handy (Android) direkt vom Zynthian laden.

  GET /app                         → Seite mit einem Knopf (Handy) bzw. QR-Code (PC) und den drei Schritten zum Installieren
  GET /app/Zynthian-Zentrale.apk   → die App selbst
  GET /api/handy-app               → {"version", "groesse", "da", "text"} für die Karte „📱 Am Handy“

Die App liegt auf GitHub als Release „zentrale-app-v…“ (gebaut von .github/workflows/zentrale-app.yml, rund 50 KB). Der
Zynthian holt die neueste vor, sobald er Internet hat, prüft sie (Größe, Prüfsumme von GitHub, vollständige APK) und
behält genau zwei Fassungen: die aktuelle und die vorige. So geht das Laden auch im eigenen WLAN ohne Internet. Hat der
Zynthian noch keine, leitet er das Handy zu GitHub weiter.

Ohne PIN: die App ist öffentlich und enthält nichts vom Gerät. Im Auftritts-Modus wird nichts nachgeladen.
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.request
import zipfile
from urllib.parse import urlparse

HIER = os.path.dirname(os.path.abspath(__file__))
ABLAGE = os.environ.get("ZS_HANDY_APP", "/zynthian/zynthian-my-data/.handy-app")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
API = os.environ.get("ZS_HANDY_APP_API", "https://api.github.com")
NAME = "Zynthian-Zentrale.apk"
APK_TYP = "application/vnd.android.package-archive"
GROSS_MAX = 40 * 1024 * 1024
ALLE_S = 6 * 3600                       # so oft höchstens nach einer neueren Fassung fragen
FEHLER_S = 600                          # nach einem Fehler (kein Internet): frühestens nach 10 Minuten wieder
BEHALTEN = 2

_sperre = threading.Lock()
_z = {"gefragt": 0.0, "naechstes": 0.0, "fehler": ""}


def _zahlen(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "")))


def fassungen():
    """[(version, pfad)] – neueste zuerst"""
    aus = []
    try:
        for n in os.listdir(ABLAGE):
            m = re.fullmatch(r"Zynthian-Zentrale-(\d+(?:\.\d+)*)\.apk", n)
            if m:
                aus.append((m.group(1), os.path.join(ABLAGE, n)))
    except OSError:
        pass
    return sorted(aus, key=lambda x: _zahlen(x[0]), reverse=True)


def apk_ok(pfad):
    """Vollständig und wirklich eine Android-App?"""
    try:
        with zipfile.ZipFile(pfad) as z:
            namen = set(z.namelist())
            return "AndroidManifest.xml" in namen and "classes.dex" in namen and z.testzip() is None
    except (OSError, zipfile.BadZipFile, ValueError):
        return False


def aufraeumen():
    """Genau zwei Fassungen behalten, halbe Downloads weg."""
    for _, pfad in fassungen()[BEHALTEN:]:
        try:
            os.remove(pfad)
        except OSError:
            pass
    try:
        for n in os.listdir(ABLAGE):
            if n.endswith(".teil"):
                os.remove(os.path.join(ABLAGE, n))
    except OSError:
        pass


def _oeffnen(url, sek=12):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ZynSimple", "Accept": "application/vnd.github+json"
                                                                       if url.startswith(API) else "*/*"}), timeout=sek)


def neueste(repo):
    """Neuestes fertiges App-Release → {"version", "url", "groesse", "sha256"} oder None"""
    with _oeffnen(f"{API}/repos/{repo}/releases?per_page=30") as r:
        liste = json.loads(r.read(4_000_000))
    beste = None
    for rel in liste if isinstance(liste, list) else []:
        m = re.fullmatch(r"zentrale-app-v(\d+(?:\.\d+)*)", str(rel.get("tag_name") or ""))
        if not m or rel.get("draft") or rel.get("prerelease"):
            continue
        datei = next((a for a in rel.get("assets") or [] if a.get("name") == NAME), None)
        if datei and (beste is None or _zahlen(m.group(1)) > _zahlen(beste["version"])):
            d = str(datei.get("digest") or "")
            beste = {"version": m.group(1), "url": datei.get("browser_download_url") or "", "groesse": int(datei.get("size") or 0),
                     "sha256": d[7:] if d.startswith("sha256:") else ""}
    return beste


def holen(repo, sofort=False):
    """Neueste Fassung vorladen, wenn es dran ist. → Version, die jetzt da ist (oder None). Wirft nie."""
    with _sperre:
        jetzt = time.monotonic()
        da = fassungen()
        if os.path.exists(AUFTRITT) or (jetzt < _z["naechstes"] and not (sofort and not da and jetzt - _z["gefragt"] > 20)):
            return da[0][0] if da else None
        _z["gefragt"] = jetzt
        try:
            n = neueste(repo)
            if n and (not da or _zahlen(n["version"]) > _zahlen(da[0][0])):
                if not n["url"].startswith(("https://", API)) or n["groesse"] > GROSS_MAX:
                    raise ValueError("unerwartete Adresse oder Größe")
                os.makedirs(ABLAGE, exist_ok=True)
                ziel = os.path.join(ABLAGE, f"Zynthian-Zentrale-{n['version']}.apk")
                teil = ziel + ".teil"
                h, laenge = hashlib.sha256(), 0
                with _oeffnen(n["url"], 30) as r, open(teil, "wb") as f:
                    for stueck in iter(lambda: r.read(65536), b""):
                        laenge += len(stueck)
                        if laenge > GROSS_MAX:
                            raise ValueError("zu groß")
                        h.update(stueck)
                        f.write(stueck)
                    f.flush()
                    os.fsync(f.fileno())
                if (n["groesse"] and laenge != n["groesse"]) or (n["sha256"] and h.hexdigest() != n["sha256"]) or not apk_ok(teil):
                    raise ValueError("Download unvollständig")
                os.replace(teil, ziel)
            aufraeumen()
            _z["fehler"], _z["naechstes"] = "", jetzt + ALLE_S
        except Exception as e:
            aufraeumen()
            _z["fehler"] = ("kein Internet oder GitHub nicht erreichbar" if isinstance(e, OSError) else str(e))[:120]
            _z["naechstes"] = jetzt + FEHLER_S
        da = fassungen()
        return da[0][0] if da else None


def stand():
    da = fassungen()
    if not da:
        return {"da": False, "version": "", "groesse": 0,
                "text": "kommt direkt von GitHub (das Handy braucht dafür Internet)" + (f" – {_z['fehler']}" if _z["fehler"] else "")}
    v, pfad = da[0]
    try:
        groesse = os.path.getsize(pfad)
    except OSError:
        groesse = 0
    return {"da": True, "version": v, "groesse": groesse, "text": f"Version {v} · {max(1, round(groesse / 1000))} KB · liegt auf dem Zynthian, "
                                                                 "geht auch ohne Internet"}


def einhaengen(klasse, repo):
    """repo(): GitHub-Repo der App. Endpunkte vor do_GET der Zentrale hängen (mehrfach aufrufen schadet nicht)."""
    if klasse.__dict__.get("_handy_app_eingehaengt"):
        return klasse
    vorher = klasse.do_GET

    def do_GET(self):
        p = urlparse(self.path).path
        if p not in ("/app", "/app/", "/app/" + NAME, "/api/handy-app"):
            return vorher(self)
        try:
            if p == "/api/handy-app":
                if not os.environ.get("ZS_OHNE_FAEDEN"):
                    threading.Thread(target=holen, args=(repo(),), daemon=True).start()
                return self.antwort(200, stand())
            if p in ("/app", "/app/"):
                return self.seite("app.html")
            da = fassungen()
            if not da:
                holen(repo(), sofort=True)                 # rund 50 KB: gleich selbst holen
                da = fassungen()
            if not da:                                     # Zynthian ohne Internet → das Handy lädt selbst von GitHub
                return self.antwort(302, b"", "text/plain", {"Location": f"https://github.com/{repo()}/releases/latest/download/{NAME}"})
            with open(da[0][1], "rb") as f:
                inhalt = f.read()
            return self.antwort(200, inhalt, APK_TYP, {"Content-Disposition": f'attachment; filename="{NAME}"'})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    klasse.do_GET = do_GET
    klasse._handy_app_eingehaengt = True
    return klasse


def faden_starten(repo):
    """Leise vorladen: 2 Minuten nach dem Start, dann alle 6 Stunden – damit die App unterwegs ohne Internet da ist."""
    def lauf():
        time.sleep(120)
        while True:
            holen(repo())
            time.sleep(max(300, min(ALLE_S, _z["naechstes"] - time.monotonic() + 5)))
    threading.Thread(target=lauf, daemon=True, name="handy-app").start()
