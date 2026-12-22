#!/usr/bin/env python3
"""📲 App fürs Handy (dj/handy_app.py): vorladen von einem nachgestellten GitHub, Prüfsumme, zwei Fassungen behalten,
Ausliefern ohne PIN, QR-Seite, Verhalten ohne Internet und im Auftritt. Aufruf: python3 tests/handy_app_test.py"""
import hashlib
import io
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

T = tempfile.mkdtemp(prefix="handy-app-")
os.environ.update(ZS_HANDY_APP=os.path.join(T, "ablage"), ZS_AUFTRITT=os.path.join(T, "auftritt"), ZS_OHNE_FAEDEN="1",
                  ZS_STEMS_LISTE=os.path.join(T, "stems.json"), ZG_DATEN=T)
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += not ok


def apk(inhalt):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("AndroidManifest.xml", "x")
        z.writestr("classes.dex", inhalt)
    return b.getvalue()


GH = {"releases": [], "dateien": {}, "anfragen": 0}


class GitHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        GH["anfragen"] += 1
        if self.path.startswith("/repos/gansklebrig/zynsimple/releases"):
            roh = json.dumps(GH["releases"]).encode()
        else:
            roh = GH["dateien"].get(self.path)
        self.send_response(200 if roh is not None else 404)
        self.send_header("Content-Length", str(len(roh or b"")))
        self.end_headers()
        self.wfile.write(roh or b"")


gh = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
threading.Thread(target=gh.serve_forever, daemon=True).start()
os.environ["ZS_HANDY_APP_API"] = f"http://127.0.0.1:{gh.server_port}"


def release(v, daten, sha=None, **kw):
    pfad = f"/dl/{v}.apk"
    GH["dateien"][pfad] = daten
    return dict({"tag_name": f"zentrale-app-v{v}", "draft": False, "prerelease": False, "assets": [
        {"name": "Zynthian-Zentrale.apk", "size": len(daten), "browser_download_url": os.environ["ZS_HANDY_APP_API"] + pfad,
         "digest": "sha256:" + (sha or hashlib.sha256(daten).hexdigest())}]}, **kw)


import handy_app as ha  # noqa: E402
import zentrale as z  # noqa: E402

REPO = "gansklebrig/zynsimple"


def neu_fragen():
    ha._z.update(naechstes=0.0, gefragt=0.0)
    return ha.holen(REPO)


srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{srv.server_port}"


class Ohne(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def hol(pfad, methode="GET"):
    try:
        r = urllib.request.build_opener(Ohne).open(urllib.request.Request(B + pfad, method=methode), timeout=20)
        return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


# --- noch nichts da und GitHub kennt keine App → das Handy wird zu GitHub geleitet
s, b, h = hol("/app/Zynthian-Zentrale.apk")
pruef("ohne eigene Fassung: Weiterleitung zu GitHub", s == 302 and h["Location"] ==
      "https://github.com/gansklebrig/zynsimple/releases/latest/download/Zynthian-Zentrale.apk")
s, b, _ = hol("/api/handy-app")
pruef("Stand sagt: kommt von GitHub", s == 200 and json.loads(b)["da"] is False and "GitHub" in json.loads(b)["text"])

# --- neueste Fassung nehmen (Zahlen, nicht Buchstaben; Vorab-Fassungen und Mixxx zählen nicht)
GH["releases"] = [{"tag_name": "mixxx-2.6-fertig", "prerelease": True, "assets": []}, release("1.9.9", apk("alt")),
                  release("1.10.12", apk("neu")), release("2.0.1", apk("vorab"), prerelease=True)]
pruef("neueste Fassung geladen", neu_fragen() == "1.10.12")
n = GH["anfragen"]
ha.holen(REPO)
pruef("fragt nicht gleich wieder", GH["anfragen"] == n)
s, b, h = hol("/app/Zynthian-Zentrale.apk")
pruef("App kommt vom Zynthian", s == 200 and b == apk("neu") and h["Content-Type"] == "application/vnd.android.package-archive"
      and "Zynthian-Zentrale.apk" in h["Content-Disposition"])
s, b, h = hol("/app/Zynthian-Zentrale.apk", "HEAD")
pruef("HEAD (Download-Manager)", s == 200 and not b and int(h["Content-Length"]) == len(apk("neu")))
s, b, _ = hol("/api/handy-app")
pruef("Stand nennt die Version", json.loads(b)["version"] == "1.10.12" and "ohne Internet" in json.loads(b)["text"])

# --- falsche Prüfsumme, kaputte Datei: alte Fassung bleibt, kein halber Rest
GH["releases"].insert(0, release("1.11.1", apk("boese"), sha="0" * 64))
pruef("falsche Prüfsumme: vorige Fassung bleibt", neu_fragen() == "1.10.12" and ha._z["fehler"])
GH["releases"][0] = release("1.11.1", b"kein zip")
pruef("keine APK: vorige Fassung bleibt", neu_fragen() == "1.10.12")
pruef("nichts Halbes liegt herum", not [x for x in os.listdir(ha.ABLAGE) if not x.endswith(".apk")])

# --- immer genau zwei Fassungen
for v in ("1.11.2", "1.12.3", "1.13.4"):
    GH["releases"][0] = release(v, apk(v))
    neu_fragen()
pruef("genau zwei Fassungen bleiben", [v for v, _ in ha.fassungen()] == ["1.13.4", "1.12.3"])

# --- ohne Internet: die vorhandene geht weiter; im Auftritt wird gar nicht gefragt
api, ha.API = ha.API, "http://127.0.0.1:9"
pruef("ohne Internet: vorhandene Fassung", neu_fragen() == "1.13.4" and "Internet" in ha._z["fehler"])
pruef("… und die App lädt trotzdem", hol("/app/Zynthian-Zentrale.apk")[0] == 200)
ha.API = api
open(os.environ["ZS_AUFTRITT"], "w").close()
n = GH["anfragen"]
neu_fragen()
pruef("im Auftritt wird nichts geladen", GH["anfragen"] == n)
os.remove(os.environ["ZS_AUFTRITT"])

# --- Seite, PIN, Zentrale-Knopf
z.einstellungen = lambda: {"pin": "1234"}
z.Handler.erlaubt = lambda self: False
pruef("mit PIN: Seite und App gehen ohne", hol("/app")[0] == 200 and hol("/app/Zynthian-Zentrale.apk")[0] == 200)
pruef("… der Rest nicht", hol("/api/status")[0] == 401)
s, b, _ = hol("/")
pruef("Knopf in der Zentrale", b'href="/app#jetzt"' in b and "App laden (APK)" in b.decode())
pruef("nur dieser Pfad liefert Dateien", hol("/app/../zynsimple.json")[0] != 200 and hol("/app/x.apk")[0] in (401, 404))

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
    print("–    Playwright fehlt: Seiten-Prüfung übersprungen")
if sync_playwright:
    import shutil
    ch = os.environ.get("ZS_CHROME") or next((shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser") if shutil.which(n)), None)
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=ch, args=["--no-sandbox"])
        fs = []
        s1 = br.new_page(viewport={"width": 1000, "height": 760})
        s1.on("pageerror", lambda e: fs.append(str(e)))
        s1.goto(B + "/app#jetzt")
        s1.wait_for_selector("#qr svg")
        pruef("PC: QR-Code und Adresse", "/app" in s1.inner_text("#adr"))
        if os.environ.get("ZS_BILDER"):
            s1.screenshot(path=os.path.join(os.environ["ZS_BILDER"], "app-pc.png"))
        k = br.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, accept_downloads=True,
                           user_agent="Mozilla/5.0 (Linux; Android 15; XQ-EC54) AppleWebKit/537.36 Chrome/143 Mobile Safari/537.36")
        s2 = k.new_page()
        s2.on("pageerror", lambda e: fs.append(str(e)))
        with s2.expect_download(timeout=8000) as dl:
            s2.goto(B + "/app#jetzt")
        pruef("Android: Download startet von selbst", dl.value.suggested_filename == "Zynthian-Zentrale.apk")
        pruef("Android: kein QR, Schritte sichtbar", not s2.is_visible("#pc") and s2.is_visible("#schritte"))
        pruef("ragt nicht heraus", s2.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        if os.environ.get("ZS_BILDER"):
            s2.screenshot(path=os.path.join(os.environ["ZS_BILDER"], "app-handy.png"))
        s3 = br.new_context(user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)").new_page()
        s3.goto(B + "/app#jetzt")
        pruef("iPhone: Hinweis statt Download", s3.is_visible("#ios") and not s3.is_visible("#jetzt"))
        pruef("keine Skriptfehler", not fs)
        br.close()

print("App fürs Handy:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
