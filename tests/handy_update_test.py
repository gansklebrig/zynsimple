#!/usr/bin/env python3
"""📲 Update übers Handy: Prüfungen am Zynthian (dj/handy_update.py, Endpunkte der Zentrale) und der Bote der Zentrale-App
(android/…/Bote.java, ohne Android im gewöhnlichen Java) gegen ein nachgestelltes GitHub und einen nachgestellten Zynthian:
gefälschtes Paket abgelehnt, gutes Paket installiert (Attrappe), sparsam (nur Geändertes), Fortsetzen nach Abbruch,
Aufräumen (installiert, überholt, halbe Downloads, Obergrenze). Ohne javac wird der Java-Teil übersprungen.
Aufruf: python3 tests/handy_update_test.py"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

T = tempfile.mkdtemp(prefix="handy-update-test-")
os.environ.update(ZS_HANDY_ABLAGE=os.path.join(T, "ablage"), ZS_OHNE_FAEDEN="1",
                  ZS_AUFTRITT=os.path.join(T, "auftritt-modus"), ZG_DATEN=T,
                  ZG_EIGENES_WLAN=os.path.join(T, "ew.json"), ZG_EIGENES_WLAN_STAND=os.path.join(T, "ew-stand.json"),
                  ZS_UPDATE_PROTOKOLL=os.path.join(T, "update.log"), ZS_UPDATE_INSTALL_LOG=os.path.join(T, "install.log"))
HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "dj"))
import handy_update as hu  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


def sha(b):
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


# ---------------------------------------------------------------------------------------------------------
# 1) Prüfungen am Zynthian
# ---------------------------------------------------------------------------------------------------------
try:
    git = subprocess.run(["git", "hash-object", "--stdin"], input=b"hallo\n", capture_output=True).stdout.decode().strip()
    pruef("git-Prüfsumme wie git hash-object", hu.git_sha(b"hallo\n") == git)
except OSError:
    print("–    git fehlt")
for schlecht in ([{"pfad": "../etc/passwd", "sha": "a" * 40, "groesse": 1}], [{"pfad": "/etc/x", "sha": "a" * 40, "groesse": 1}],
                 [{"pfad": "a/./b", "sha": "a" * 40, "groesse": 1}], [{"pfad": "ok", "sha": "kein-sha", "groesse": 1}],
                 [{"pfad": "a\\b", "sha": "a" * 40, "groesse": 1}], [], "quatsch"):
    try:
        hu.baum_pruefen(schlecht)
        pruef(f"Dateiliste abgelehnt: {str(schlecht)[:50]}", False)
    except hu.Fehler:
        pruef(f"Dateiliste abgelehnt: {str(schlecht)[:50]}", True)
try:
    hu.datei_annehmen("tekk", sha(b"echt"), b"gefaelscht")
    pruef("gefälschte Datei abgelehnt", False)
except hu.Fehler:
    pruef("gefälschte Datei abgelehnt", True)
pruef("passende Datei angenommen, nochmal = schon da (fortsetzbar)",
      hu.datei_annehmen("tekk", sha(b"echt"), b"echt") == "ok" and hu.datei_annehmen("tekk", sha(b"echt"), b"echt") == "schon da")
pruef("nur aus dem eigenen Netz", hu.lokal("10.42.0.23") and hu.lokal("192.168.1.2") and hu.lokal("127.0.0.1")
      and not hu.lokal("8.8.8.8") and not hu.lokal("2a00:1450::1"))
pruef("Klang-Dateien gelten als groß", hu.ist_gross({"pfad": "klang/a.WAV", "groesse": 10}) and hu.ist_gross({"pfad": "x.bin", "groesse": 9 << 20}))
hu.aufraeumen("tekk")

# ---------------------------------------------------------------------------------------------------------
# 2) Nachgestellter Zynthian: echte Zentrale, Programme in Testordnern, Installation als Attrappe
# ---------------------------------------------------------------------------------------------------------
import zentrale as z  # noqa: E402

ZS = os.path.join(T, "zynsimple")
TEKK = os.path.join(T, "tekk-maschine")
BH = os.path.join(T, "bard-hero")
DATEIEN_ALT = {
    "zynsimple": {"VERSION": b"11.0\n", "install.sh": b"#!/bin/bash\necho alt\n", "zynsimple_boot.py": b"# alt\n", "dj/a.py": b"A = 1\n"},
    "tekk": {"VERSION": b"1.0\n", "install.sh": b"#!/bin/bash\n", "maschine.py": b"# maschine\n", "kern.c": b"int x;\n",
             "klang/kick.wav": b"RIFF....alt"},
    "bardhero": {"VERSION": b"0.9\n", "install.sh": b"#!/bin/bash\n", "bardhero.py": b"# bh\n"},
}
for ordner, app in ((ZS, "zynsimple"), (TEKK, "tekk"), (BH, "bardhero")):
    for p, inhalt in DATEIEN_ALT[app].items():
        os.makedirs(os.path.dirname(os.path.join(ordner, p)), exist_ok=True)
        with open(os.path.join(ordner, p), "wb") as f:
            f.write(inhalt)
z.ZS_DIR = ZS
z.APPS["tekk"]["app"] = TEKK
z.APPS["bardhero"]["app"] = BH
z.update_kanal.repo_zweig = lambda s: ("gansklebrig/zynsimple", "stabil", [])
z._barden_stand = lambda e: e.update(version="2.3", installiert=True)
z.merker.installation_laeuft = lambda *a: False
z.zs_protokoll = lambda t: None
installiert = []


def attrappe_app(wer, src, tmp, protokoll):
    """wie install.sh: die neue Fassung nach <app> legen"""
    ziel = z.APPS[wer]["app"]
    shutil.rmtree(ziel)
    shutil.copytree(src, ziel)
    installiert.append(wer)


def attrappe_zs(src, tmp):
    shutil.rmtree(ZS)
    shutil.copytree(src, ZS)
    shutil.rmtree(tmp, ignore_errors=True)
    installiert.append("zynsimple")


z._app_installieren = attrappe_app
z._install_starten = attrappe_zs
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
ZB = f"http://127.0.0.1:{srv.server_port}"


def zyn(pfad, daten=None, methode=None, roh=None):
    r = urllib.request.Request(ZB + pfad, method=methode or ("POST" if daten is not None or roh is not None else "GET"),
                               data=roh if roh is not None else (json.dumps(daten).encode() if daten is not None else None),
                               headers={"Content-Type": "application/json", "Host": f"127.0.0.1:{srv.server_port}"})
    try:
        with urllib.request.urlopen(r, timeout=20) as a:
            return a.status, json.loads(a.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


c, st = zyn("/api/update/handy")
pruef("Stand: Versionen und Zweige je Programm", c == 200 and st["apps"]["tekk"]["version"] == "1.0"
      and st["apps"]["zynsimple"]["zweige"][0] == "stabil" and st["apps"]["barden"].get("nur_anzeige"))


def eintrag(p, b, modus="100644"):
    return {"pfad": p, "sha": sha(b), "groesse": len(b), "modus": modus}


# gefälschtes Paket: Datei passt nicht zur Prüfsumme
c, j = zyn(f"/api/update/handy/datei?app=tekk&sha={sha(b'echt2')}", roh=b"boese", methode="PUT")
pruef("PUT mit falscher Prüfsumme → abgelehnt", c == 400 and "Prüfsumme" in j.get("fehler", ""))
c, j = zyn("/api/update/handy/datei?app=fremd&sha=" + sha(b"x"), roh=b"x", methode="PUT")
pruef("PUT für unbekanntes Programm → abgelehnt", c == 400)
baum_neu = [eintrag("VERSION", b"2.0\n"), eintrag("install.sh", b"#!/bin/bash\n", "100755"), eintrag("maschine.py", b"# maschine neu\n"),
            eintrag("kern.c", b"int x;\n"), eintrag("klang/kick.wav", b"RIFF....neu")]
c, j = zyn("/api/update/handy/installieren", {"app": "tekk", "version": "2.0", "baum": baum_neu})
pruef(f"Installieren ohne die neuen Dateien → abgelehnt ({j.get('fehler')})", c == 400 and "fehlt" in j.get("fehler", ""))
c, j = zyn("/api/update/handy/installieren", {"app": "tekk", "version": "1.0", "baum": baum_neu})
pruef("gleiche Version → abgelehnt", c == 400 and "nicht neuer" in j.get("fehler", ""))
c, j = zyn("/api/update/handy/installieren", {"app": "tekk", "version": "3.0", "baum": baum_neu})
pruef("VERSION passt nicht zur Ankündigung → abgelehnt", c == 400)
c, j = zyn("/api/update/handy/installieren", {"app": "barden", "version": "9.9", "baum": baum_neu})
pruef("Barden Beats (git) → nicht übers Handy", c == 400)
open(os.environ["ZS_AUFTRITT"], "w").close()
c, j = zyn("/api/update/handy/installieren", {"app": "tekk", "version": "2.0", "baum": baum_neu})
pruef("Auftritts-Modus → keine Updates", c == 400 and "Auftritt" in j.get("fehler", ""))
os.remove(os.environ["ZS_AUFTRITT"])
c, j = zyn("/api/update/handy/vergleich", {"app": "tekk", "baum": baum_neu})
pruef(f"Vergleich: nur VERSION und maschine.py fehlen ({len(j.get('fehlt', []))}), Klang bleibt",
      c == 200 and sorted(j["fehlt"]) == sorted([sha(b"2.0\n"), sha(b"# maschine neu\n")]) and j["gross_fehlt"] == [])
pruef("Fernzugriff (draußen) darf nicht", any(x.startswith("/api/update/handy") for x in z.NUR_HEIMNETZ_PFADE))

# ---------------------------------------------------------------------------------------------------------
# 3) Bote (Java) gegen nachgestelltes GitHub
# ---------------------------------------------------------------------------------------------------------
javac, java = shutil.which("javac"), shutil.which("java")
if not javac or not java:
    print("–    javac fehlt: Bote-Test übersprungen")
    srv.shutdown()
    print("FEHLER:", fehler if fehler else "keine")
    sys.exit(1 if fehler else 0)

KLASSEN = os.path.join(T, "klassen")
QUELLEN = [os.path.join(WURZEL, "android/app/src/main/java/de/gans/zentrale", n) for n in ("Json.java", "Bote.java")]
QUELLEN.append(os.path.join(HIER, "java/de/gans/zentrale/BoteTest.java"))
r = subprocess.run([javac, "-encoding", "UTF-8", "-d", KLASSEN] + QUELLEN, capture_output=True, text=True)
pruef("Bote übersetzt (ohne Android)", r.returncode == 0)
if r.returncode:
    print(r.stderr[-2000:])

ZYN = sha  # nur Kürzel
REPOS = {
    "gansklebrig/tekkkeee": {"stabil": {"VERSION": b"2.0\n", "install.sh": b"#!/bin/bash\n", "maschine.py": b"# maschine neu\n",
                                        "kern.c": b"int x;\n", "klang/kick.wav": b"RIFF....neu", "tests/t.py": b"# test\n",
                                        "gross.py": os.urandom(300_000)}},
    "gansklebrig/Bard-Hero": {"main": {"VERSION": b"1.0\n", "install.sh": b"#!/bin/bash\n", "bardhero.py": b"# bh neu\n"}},
    "gansklebrig/zynsimple": {"stabil": {"VERSION": b"11.5\n", "install.sh": b"#!/bin/bash\necho neu\n", "zynsimple_boot.py": b"# neu\n",
                                         "dj/a.py": b"A = 1\n", "android/x.java": b"//"}},
}
# alter Zynthian hat Klang alt – damit der Klang nicht „fehlt“: groß, bleibt wie er ist (Tekk hat kick.wav)
GH = {"anfragen": [], "abbrechen": set(), "faelschen": set()}


def commit_von(repo, zweig):
    return hashlib.sha1(f"{repo}@{zweig}@{sorted(REPOS[repo][zweig].items())}".encode()).hexdigest()


class GitHub(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def senden(self, code, b, kopf=None):
        self.send_response(code)
        for k, v in (kopf or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        GH["anfragen"].append((self.path, self.headers.get("Range")))
        teile = self.path.split("?")[0].strip("/").split("/")
        if self.path.startswith("/api/repos/"):
            repo = "/".join(teile[2:4])
            if teile[4] == "branches":
                z_ = teile[5]
                if repo not in REPOS or z_ not in REPOS[repo]:
                    return self.senden(404, b'{"message":"Branch not found"}')
                return self.senden(200, json.dumps({"commit": {"sha": commit_von(repo, z_)}}).encode())
            if teile[4:6] == ["git", "trees"]:
                for z_, dateien in REPOS.get(repo, {}).items():
                    if commit_von(repo, z_) == teile[6]:
                        baum = [{"path": p, "type": "blob", "sha": sha(b), "size": len(b),
                                 "mode": "100755" if p.endswith(".sh") else "100644"} for p, b in dateien.items()]
                        baum.append({"path": "dj", "type": "tree", "sha": "0" * 40, "mode": "040000"})
                        return self.senden(200, json.dumps({"sha": "t", "tree": baum, "truncated": False}).encode())
            return self.senden(404, b"{}")
        if self.path.startswith("/raw/"):
            repo, commit, pfad = "/".join(teile[1:3]), teile[3], urllib.request.unquote("/".join(teile[4:]))
            for z_, dateien in REPOS.get(repo, {}).items():
                if commit_von(repo, z_) == commit and pfad in dateien:
                    b = dateien[pfad]
                    if pfad in GH["faelschen"]:
                        b = b"untergeschoben"
                    rng = self.headers.get("Range")
                    if rng:
                        von = int(rng.split("=")[1].split("-")[0])
                        teil = b[von:]
                        return self.senden(206, teil, {"Content-Range": f"bytes {von}-{len(b) - 1}/{len(b)}"})
                    if pfad in GH["abbrechen"]:                  # Verbindung reißt nach der Hälfte ab
                        GH["abbrechen"].discard(pfad)
                        self.send_response(200)
                        self.send_header("Content-Length", str(len(b)))
                        self.end_headers()
                        self.wfile.write(b[:len(b) // 2])
                        self.wfile.flush()
                        self.close_connection = True
                        return
                    return self.senden(200, b)
            return self.senden(404, b"404")
        return self.senden(404, b"")


gh = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
gh.daemon_threads = True
threading.Thread(target=gh.serve_forever, daemon=True).start()
API, RAW = f"http://127.0.0.1:{gh.server_port}/api", f"http://127.0.0.1:{gh.server_port}/raw"
HANDY = os.path.join(T, "handy")


def bote(befehl, zyn_basis=ZB, grenze=None):
    args = [java, "-cp", KLASSEN, "de.gans.zentrale.BoteTest", befehl, HANDY, API, RAW, zyn_basis] + ([str(grenze)] if grenze else [])
    r = subprocess.run(args, capture_output=True, text=True, timeout=120)
    if r.returncode:
        print(r.stderr[-1500:])
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        print(r.stdout[-800:], r.stderr[-800:])
        return {}


# a) vorladen ohne Zynthian (zuhause, nur Internet): lädt alles außer Tests/Android/Klang; Abbruch mitten in gross.py
GH["abbrechen"].add("gross.py")
s = bote("vorladen", zyn_basis="")
raw = [p for p, _ in GH["anfragen"] if p.startswith("/raw/")]
pruef("ohne Zynthian: Tekk, Bard Hero (Zweig main als Rückfall) und ZynSimple bereit",
      [a["fertig"] for a in s["apps"][:3]] == [True, True, True] and "bereit zum Übertragen" in s.get("bereit", ""))
pruef("nie Tests, Android-Teil oder Klang geladen", not any("tests/" in p or "android/" in p or ".wav" in p for p in raw))
pruef("Abbruch mitten in der Datei → mit Range fortgesetzt", any(p.endswith("/gross.py") and rg for p, rg in GH["anfragen"]))
pruef(f"Anzeige: {s.get('bereit')}", "Tekk-Maschine 2.0" in s.get("bereit", "") and "MB" in s.get("bereit", ""))
belegt1 = s["belegt"]

# b) übertragen: alles installiert, ZynSimple zuletzt, danach ist das Handy leer
s = bote("uebertragen")
pruef(f"übertragen: {s.get('text')}", installiert == ["tekk", "bardhero", "zynsimple"])
pruef("Zynthian hat die neuen Versionen", open(os.path.join(TEKK, "VERSION")).read().strip() == "2.0"
      and open(os.path.join(BH, "VERSION")).read().strip() == "1.0" and open(os.path.join(ZS, "VERSION")).read().strip() == "11.5")
pruef("Klang-Datei blieb, wie sie war (nie übers Handy)", open(os.path.join(TEKK, "klang/kick.wav"), "rb").read() == b"RIFF....alt")
pruef("install.sh ist ausführbar (Modus aus der Dateiliste)", os.access(os.path.join(TEKK, "install.sh"), os.X_OK)
      and not os.access(os.path.join(TEKK, "maschine.py"), os.X_OK))
pruef(f"installiert → vom Handy gelöscht ({belegt1} → {s['belegt']} Bytes)", s["belegt"] < 1000 and not any(a["fertig"] for a in s["apps"]))
pruef("Abgelegtes auf dem Zynthian aufgeräumt", hu.ablage_groesse() == 0)

# c) sparsam: neue Tekk-Version, eine Datei geändert, Zynthian erreichbar → nur die eine Datei (+ VERSION)
REPOS["gansklebrig/tekkkeee"]["stabil"]["maschine.py"] = b"# maschine noch neuer\n"
REPOS["gansklebrig/tekkkeee"]["stabil"]["VERSION"] = b"2.1\n"
GH["anfragen"].clear()
s = bote("vorladen")
raw = sorted(p.rsplit("/", 1)[-1] for p, _ in GH["anfragen"] if p.startswith("/raw/"))
pruef(f"sparsam: nur VERSION und maschine.py geladen ({raw})", raw == ["VERSION", "maschine.py"])
pruef("Bard Hero/ZynSimple aktuell → nichts zu tun", [a["fertig"] for a in s["apps"][1:3]] == [False, False])

# d) Aufräumen: halber Download älter als 2 Tage, fremde Datei, Obergrenze
blobs = os.path.join(HANDY, "blobs")
for n in ("f" * 40 + ".teil", "e" * 40):
    with open(os.path.join(blobs, n), "wb") as f:
        f.write(b"x" * 100)
alt = time.time() - 3 * 86400
os.utime(os.path.join(blobs, "f" * 40 + ".teil"), (alt, alt))
s = bote("aufraeumen")
pruef("halbe/fremde Downloads weg, das fertige Tekk-Paket bleibt",
      not os.path.exists(os.path.join(blobs, "f" * 40 + ".teil")) and not os.path.exists(os.path.join(blobs, "e" * 40))
      and s["apps"][0]["fertig"])
s = bote("aufraeumen", grenze=10)
pruef(f"Obergrenze überschritten → Ältestes weg ({s['belegt']} Bytes)", not s["apps"][0]["fertig"] and s["belegt"] <= 10)

# e) gefälschte Datei bei GitHub (Prüfsumme passt nicht) → nie fertig, nichts übertragen
GH["faelschen"].add("maschine.py")
s = bote("vorladen", zyn_basis="")
pruef("untergeschobene Datei → Paket nicht fertig, Grund steht da", not s["apps"][0]["fertig"] and "Prüfsumme" in s.get("text", ""))
GH["faelschen"].clear()
s = bote("vorladen", zyn_basis="")
pruef("beim nächsten Mal geht es weiter", s["apps"][0]["fertig"])
installiert.clear()
s = bote("uebertragen")
pruef("Tekk 2.1 installiert", installiert == ["tekk"] and open(os.path.join(TEKK, "VERSION")).read().strip() == "2.1")

srv.shutdown()
gh.shutdown()
print("FEHLER:", fehler if fehler else "keine")
sys.exit(1 if fehler else 0)
