#!/usr/bin/env python3
"""Prüft „Stems am PC“ von Ende zu Ende ohne PC und ohne Demucs: die Zentrale vergibt Titel, das PC-Programm
(dj/pc/zynstems.py im Probe-Modus) holt einen, liefert vier Spuren ab, der Stem-Dienst baut daraus die Datei.
Dazu: Pausen-Regeln, Reservierungen, Aufräumen, und dass der Zynthian nicht selbst rechnet, solange der PC da ist."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp()
os.environ.update(ZS_STEMS_PC=os.path.join(T, "pc-eingang"), ZS_STEMS_PC_AKTIV=os.path.join(T, "pc-aktiv"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt"), ZS_SPIELT=os.path.join(T, "spielt"),
                  ZS_HAND_PAUSE=os.path.join(T, "hand-pause"), ZS_STEMS_GEMERKT=os.path.join(T, "gemerkt.json"),
                  ZS_STEMS_VENV=os.path.join(T, "kein-venv"), ZS_BANDCAMP=os.path.join(T, "bc"))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import speicher  # noqa: E402
import zentrale as z  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


sp = z.stems_pc
a = sp.arbeiter()
M = os.path.join(T, "MUSIK gekauft")
a.DATEN, a.MUSIK, a.AUSGABE, a.EINGANG, a.DB = T, M, os.path.join(M, "Stems"), os.path.join(M, "Stems erzeugen"), os.path.join(T, "keine.db")
a.STATUS = sp.STATUS = os.path.join(T, "stems.json")
os.makedirs(a.EINGANG)
for n in ("Erster.mp3", "Zweiter.flac"):
    with open(os.path.join(a.EINGANG, n), "wb") as f:
        f.write(b"x" * (3000 if n[0] == "E" else 5000))
speicher._mixxx_laeuft = lambda: False
z.ZS_JSON = os.path.join(T, "zs.json")
gestartet = []


def aufruf(cmd, **k):                                    # subprocess ist für Zentrale und Stem-Dienst dasselbe Modul
    if "is-active" in cmd or cmd[0] == "pgrep":
        return 3                                         # kein Programm läuft
    gestartet.append(cmd)
    return 0


z.subprocess.call = aufruf
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
ADR = f"127.0.0.1:{srv.server_port}"


def get(p):
    with urllib.request.urlopen(f"http://{ADR}{p}") as r:
        return r.read()


# ---- das Programm liegt bereit ----
pruef("PC-Programm wird ausgeliefert", b"Zynthian-Stems" in get("/pc/zynstems.py"))
cmd = get("/pc/lauf.cmd")
pruef("Einrichtung: Windows-Zeilenenden, nur ASCII, Marke richtig geschrieben", b"\r\n" in cmd and b"\n" not in cmd.replace(b"\r\n", b"")
      and all(c < 128 for c in cmd) and b">umgebung.ok echo %SOLL%" in cmd)
st = get("/starter/stems").decode()
pruef("Starter kennt die Adresse des Zynthian und holt das Programm von dort", f'set "ADR={ADR}"' in st and "/pc/lauf.cmd" in st)
pruef("PC-Version wird gemeldet", sp.version() == "1")

# ---- Pausen: der PC bekommt nichts ----
open(a.AUFTRITT, "w").close()
pruef("Auftritts-Modus → Pause", "Auftritts-Modus" in sp.naechster("pc")["pause"])
os.remove(a.AUFTRITT)
with open(a.HAND_PAUSE, "w") as f:
    f.write("0")
pruef("von Hand pausiert → Pause", "pausiert" in sp.naechster("pc")["pause"])
os.remove(a.HAND_PAUSE)
open(a.SPIELT, "w").close()
pruef("es wird gespielt → Pause", "gespielt" in sp.naechster("pc")["pause"])
os.remove(a.SPIELT)
pruef("bei Pause wird nichts reserviert", not sp.auftraege())

# ---- der Zynthian rechnet nicht selbst, solange der PC da ist ----
pruef("PC meldet sich → aktiv", sp.aktiv() and a.pc_aktiv() and sp.stand()["wer"] == "pc")
alt = time.time() - 1000
os.utime(sp.AKTIV, (alt, alt))
pruef("PC länger still → nicht mehr aktiv", not sp.aktiv() and not a.pc_aktiv())

# ---- ein Titel von Ende zu Ende mit dem echten PC-Programm (Probe-Modus) ----
pc_ordner = os.path.join(T, "pc")
os.makedirs(pc_ordner)
with open(os.path.join(pc_ordner, "zynstems.py"), "wb") as f:
    f.write(get("/pc/zynstems.py"))
umg = dict(os.environ, ZS_STEMS_PROBE="1", ZS_STEMS_EINMAL="1", PYTHONIOENCODING="utf-8")
r = subprocess.run([sys.executable, os.path.join(pc_ordner, "zynstems.py"), ADR], capture_output=True, text=True, env=umg, timeout=60)
auf = sp.auftraege()
pruef("PC-Programm: Titel geholt, getrennt, vier Spuren abgeliefert", r.returncode == 0 and "✓ fertig" in r.stdout and len(auf) == 1
      and list(auf.values())[0]["fertig"])
h = list(auf)[0]
pruef("abgeliefert: der Stem-Dienst wird angestoßen", any("zynsimple-stems" in c for c in gestartet))
pruef("PC merkt sich die Adresse, keine Arbeitsreste", json.load(open(os.path.join(pc_ordner, "einstellung.json")))["adresse"] == ADR
      and not os.listdir(os.path.join(pc_ordner, "arbeit")))
n2 = sp.naechster("pc")
pruef("der nächste Auftrag ist ein anderer Titel", n2["auftrag"] and n2["auftrag"] != h and n2["name"] == "Zweiter.flac" and n2["groesse"] == 5000)
pruef("mehr gibt es nicht", sp.naechster("pc")["auftrag"] is None)

# ---- der Stem-Dienst baut die Datei aus der Lieferung ----
gepackt = []


def packen(quelle, spuren):
    gepackt.append((os.path.basename(quelle), [os.path.basename(s) for s in spuren], all(os.path.exists(s) for s in spuren)))
    return a.ziel_fuer(quelle)


a.stem_packen = packen
a.schreiben = lambda **k: None
erledigt = []
pruef("Lieferung wird zusammengebaut", a.pc_eingang_abarbeiten(erledigt) is True
      and gepackt == [("Erster.mp3", ["drums.flac", "bass.flac", "other.flac", "vocals.flac"], True)])
g = a.gemerkt()
pruef("Titel ist erledigt (vom PC), Original aus dem Eingang weg, Lieferung aufgeräumt",
      len(g) == 1 and list(g.values())[0].get("pc") and not os.path.exists(os.path.join(a.EINGANG, "Erster.mp3"))
      and not os.path.exists(os.path.join(sp.EINGANG, h)))
pruef("nur Abgeliefertes wird gebaut (der zweite Titel ist noch beim PC)", a.pc_eingang_abarbeiten(erledigt) is False)

# ---- unvollständige Lieferung, Abgeben, Aufräumen ----
h2 = n2["auftrag"]
req = urllib.request.Request(f"http://{ADR}/api/stems/pc/spur?auftrag={h2}&spur=drums", data=b"fLaC123", method="PUT")
pruef("eine Spur allein ist noch keine Lieferung", json.loads(urllib.request.urlopen(req).read())["fertig"] is False)
for unsinn in (f"auftrag={h2}&spur=../boese", "auftrag=../../etc&spur=drums", "auftrag=0000000000000000&spur=drums"):
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://{ADR}/api/stems/pc/spur?{unsinn}", data=b"x", method="PUT"))
        pruef(f"Unsinn abgelehnt ({unsinn[:24]})", False)
    except urllib.error.HTTPError as e:
        pruef(f"Unsinn abgelehnt ({unsinn[:24]})", e.code == 400)
req = urllib.request.Request(f"http://{ADR}/api/stems/pc/abgeben", data=json.dumps({"auftrag": h2, "grund": "kaputt"}).encode(),
                             headers={"Content-Type": "application/json"})
urllib.request.urlopen(req)
pruef("abgegebener Titel ist wieder frei", not sp.auftraege() and sp.naechster("pc")["auftrag"] == h2)
d = os.path.join(sp.EINGANG, h2, "auftrag.json")
j = json.load(open(d))
j["t"] -= sp.RESERVIERT_S + 10
json.dump(j, open(d, "w"))
sp.aufraeumen()
pruef("Reservierung ohne Lieferung verfällt", not sp.auftraege())
n3 = sp.naechster("pc")
with open(os.path.join(a.EINGANG, "Zweiter.flac"), "wb") as f:
    f.write(b"neu" * 999)
try:
    get("/api/stems/pc/quelle?auftrag=" + n3["auftrag"])
    pruef("geänderter Titel wird nicht mehr ausgeliefert", False)
except urllib.error.HTTPError as e:
    pruef("geänderter Titel wird nicht mehr ausgeliefert", e.code == 400 and not sp.auftraege())

# ---- neue Fassung des PC-Programms: das alte beendet sich mit 3, der Starter holt es neu ----
sp.version = lambda: "2"
r = subprocess.run([sys.executable, os.path.join(pc_ordner, "zynstems.py"), ADR], capture_output=True, text=True, env=umg, timeout=60)
pruef("andere Version am Zynthian → PC-Programm will sich erneuern", r.returncode == 3)
r = subprocess.run([sys.executable, os.path.join(pc_ordner, "zynstems.py"), "127.0.0.1:9"], capture_output=True, text=True, env=umg, timeout=60)
pruef("Zynthian nicht erreichbar → klare Meldung, kein Absturz", r.returncode == 1 and "nicht erreichbar" in r.stdout and "Traceback" not in r.stderr)

print("Stems-am-PC-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
