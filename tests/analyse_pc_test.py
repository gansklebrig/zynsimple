#!/usr/bin/env python3
"""Analyse am PC (dj/analyse_pc.py in der Zentrale, dj/pc/zynanalyse.py am PC) ohne Zynthian:
Arbeitsliste wie der Pi-Arbeiter, Vormerkung mit Ablaufzeit, Pi überspringt Vorgemerktes, Ergebnis schreiben bei Mixxx
aus / an (→ vormerken und später einspielen), unplausible Ergebnisse abgelehnt, nur im Heimnetz, Auftritts-Modus –
und vor allem: der PC-Weg liefert bitgenau dieselben Bibliotheks-Einträge wie der Weg auf dem Zynthian.
Das PC-Programm rechnet mit der Windows-.exe unter wine, wenn wine da ist (ZS_TEST_WINE=0 schaltet das ab), sonst mit
dem Linux-Bau derselben Quelle. Aufruf: python3 tests/analyse_pc_test.py"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

import numpy as np

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="analyse-pc-")
DJ = os.path.join(T, "dj")
os.makedirs(os.path.join(DJ, ".mixxx"))
os.environ.update(ZS_DJ_DATEN=DJ, ZS_ANALYSE_PC=os.path.join(DJ, ".analyse-pc.json"),
                  ZS_ANALYSE_PC_ERGEBNISSE=os.path.join(DJ, ".analyse-pc-ergebnisse.json"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt-modus"), ZS_HAND_PAUSE=os.path.join(T, "pause"),
                  ZS_SPIELT=os.path.join(T, "spielt"), ZS_NACHT=os.path.join(T, "nacht"),
                  ZS_ANALYSE_PC_AKTIV=os.path.join(T, "pc-aktiv"), ZS_ANALYSE_ARBEIT=os.path.join(T, "pc", "analyse-arbeit"),
                  ZS_STEMS_LISTE=os.path.join(T, "stems-liste.json"), ZS_DT_MARKE=os.path.join(T, "dauertest.laeuft"),
                  ZS_ANALYSE_PC_LOG=os.path.join(T, "analyse-pc.log"))
sys.path.insert(0, os.path.join(HIER, "dj"))
sys.path.insert(0, os.path.join(HIER, "dj", "pc"))
import mixxx_analyse as ma  # noqa: E402
import sicher_schreiben as sicher  # noqa: E402
import analyse_pc  # noqa: E402
import zentrale as z  # noqa: E402
import zynanalyse  # noqa: E402

fehler = 0


def soll(ok, text):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text, flush=True)
    fehler += 0 if ok else 1


if not (shutil.which("g++") and shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("g++ oder ffmpeg fehlt – Test übersprungen")
    sys.exit(0)

# --- Testtitel (Kick + Hi-Hat + Akkord), verschiedene Formate
def titel(pfad, sr, bpm, dauer, versatz, akkord):
    rng = np.random.default_rng(int(bpm))
    t = np.arange(int(sr * dauer)) / sr
    kick, hat, schlag = np.zeros_like(t), np.zeros_like(t), 60 / bpm
    for k in range(int((dauer - versatz) / schlag)):
        s = int((versatz + k * schlag) * sr)
        n = min(int(0.15 * sr), len(t) - s)
        tt = np.arange(n) / sr
        kick[s:s + n] += np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
        s2 = int((versatz + k * schlag + schlag / 2) * sr)
        n2 = max(0, min(int(0.03 * sr), len(t) - s2))
        hat[s2:s2 + n2] += rng.standard_normal(n2) * np.exp(-np.arange(n2) / sr * 100) * 0.3
    fl = 0.15 * sum(np.sin(2 * np.pi * f * t) for f in akkord)
    roh = os.path.join(T, "roh.raw")
    np.stack([(kick + fl + hat) * 0.5, (kick + 0.8 * fl - hat) * 0.5], 1).astype(np.float32).tofile(roh)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", roh] +
                   (["-b:a", "320k"] if pfad.endswith(".mp3") else []) + [pfad], check=True)
    os.remove(roh)


MUSIK = os.path.join(DJ, "MUSIK gekauft")
os.makedirs(MUSIK)
DATEIEN = [("a.mp3", 44100, 128, 40, 0.3, (220.0, 261.63, 329.63)),
           ("b.flac", 48000, 174, 30, 0.5, (196.0, 246.94, 293.66)),
           ("c.ogg", 44100, 93.5, 35, 0.1, (146.83, 174.61, 220.0))]
for n, *rest in DATEIEN:
    titel(os.path.join(MUSIK, n), *rest)

DB = os.path.join(DJ, ".mixxx", "mixxxdb.sqlite")


def bibliothek(pfad):
    con = sqlite3.connect(pfad)
    con.executescript("""
    DROP TABLE IF EXISTS track_locations; DROP TABLE IF EXISTS library;
    CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER DEFAULT 0);
    CREATE TABLE library (id INTEGER PRIMARY KEY, location INTEGER, mixxx_deleted INTEGER DEFAULT 0, samplerate INTEGER,
      duration REAL, bpm REAL, beats BLOB, beats_version TEXT, beats_sub_version TEXT, bpm_lock INTEGER DEFAULT 0,
      key TEXT, key_id INTEGER, keys BLOB, keys_version TEXT, keys_sub_version TEXT, replaygain REAL DEFAULT 0,
      datetime_added TEXT DEFAULT '2026-01-01');""")
    for i, (n, sr, _, dauer, *_r) in enumerate(DATEIEN, 1):
        con.execute("INSERT INTO track_locations (id, location) VALUES (?, ?)", (i, os.path.join(MUSIK, n)))
        con.execute("INSERT INTO library (id, location, samplerate, duration) VALUES (?, ?, ?, ?)", (i, i, sr, dauer))
    con.commit()
    con.close()


bibliothek(DB)

# --- Zynthian-Seite einrichten
a = analyse_pc.arbeiter()
a.DB = DB
a.STATUS = os.path.join(T, "analyse-status.json")
a.GEMERKT = os.path.join(DJ, ".analyse-erledigt.json")
a.ZS_JSON = os.path.join(T, "zs.json")
spielt = {"ja": False}
a.wird_gespielt = lambda: spielt["ja"]
mixxx = {"laeuft": False}
sicher.mixxx_laeuft = lambda: mixxx["laeuft"]
w_pi = ma.werkzeug(print)
soll(bool(w_pi), "Analyse-Werkzeug (Linux) gebaut")
soll(analyse_pc.exe_pfad() is not None,
     "Windows-Programm zur aktuellen Quelle liegt bei (dj/pc/bin/zs-analyse-%s.exe – sonst: python3 dj/pc/bau_analyse_exe.py)"
     % analyse_pc.verfahren())

# --- Arbeitsliste und Vormerkung
r = analyse_pc.liste("PC-1", 2)
soll(len(r["titel"]) == 2 and r["offen"] == 3 and not r["pause"] and r["version"] == zynanalyse.VERSION,
     f"Arbeitsliste: 2 von 3 offenen Titeln vorgemerkt ({r['offen']} offen, Pause: {r['pause']!r})")
t0 = r["titel"][0]
soll(t0["bpm"] and t0["tonart"] and t0["lautheit"] and t0["rate"] == 44100 and t0["abdruck"] == ma.abdruck(os.path.join(MUSIK, "a.mp3"))
     and t0["b_spuren"] is None, "Eintrag hat Teile, Abtastrate, Abdruck, Stem-Spuren wie auf dem Pi")
r2 = analyse_pc.liste("PC-2", 5)
soll([t["kennung"] for t in r2["titel"]] == ["3"], "zweiter PC bekommt nur, was der erste nicht hat")
soll(a.beim_pc() == {os.path.join(MUSIK, n) for n, *_ in DATEIEN}, "Pi-Arbeiter überspringt alle vorgemerkten Titel")
r3 = analyse_pc.liste("PC-1", 2)
soll(sorted(t["kennung"] for t in r3["titel"]) == ["1", "2"], "nach Neustart bekommt derselbe PC seine Titel wieder (Fortsetzen)")
r4 = analyse_pc.liste("PC-1", 2, halten=["1", "2"])
soll(r4["titel"] == [], "was der PC gerade rechnet (halten), wird nicht doppelt ausgegeben")
# Ablauf
vm = sicher.json_lesen(os.environ["ZS_ANALYSE_PC"], {})
vm["3"]["bis"] = time.time() - 1
sicher.json_schreiben(os.environ["ZS_ANALYSE_PC"], vm)
soll(os.path.join(MUSIK, "c.ogg") not in a.beim_pc(), "abgelaufene Vormerkung: der Pi darf den Titel wieder nehmen")
vm["1"]["bis"] = time.time() + 5
sicher.json_schreiben(os.environ["ZS_ANALYSE_PC"], vm)
analyse_pc.liste("PC-1", 0, halten=["1"])
soll(sicher.json_lesen(os.environ["ZS_ANALYSE_PC"], {})["1"]["bis"] > time.time() + 600, "Melden mit „halten“ verlängert die Vormerkung")
# Pausen
open(os.environ["ZS_AUFTRITT"], "w").close()
r = analyse_pc.liste("PC-3", 3)
soll(r["titel"] == [] and "Auftritt" in r["pause"], "Auftritts-Modus: keine Arbeit")
os.remove(os.environ["ZS_AUFTRITT"])
spielt["ja"] = True
soll("gespielt" in analyse_pc.liste("PC-3", 3)["pause"], "während gespielt wird: keine Arbeit")
open(os.environ["ZS_DT_MARKE"], "w").close()
mixxx["laeuft"] = True                               # im Dauertest läuft auch mal das DJ-Pult
r = analyse_pc.liste("PC-3", 3)
soll(not r["pause"] and len(r["titel"]) >= 1, f"Dauertest: der PC rechnet weiter, auch wenn der Test spielt ({r['pause']!r})")
for t_ in r["titel"]:
    analyse_pc.abgeben(t_["kennung"])
mixxx["laeuft"] = False
os.remove(os.environ["ZS_DT_MARKE"])
spielt["ja"] = False
with open(os.environ["ZS_HAND_PAUSE"], "w") as f:
    f.write("0")
soll("pausiert" in analyse_pc.liste("PC-3", 3)["pause"], "„Pausieren“ in der Zentrale gilt auch für den PC")
os.remove(os.environ["ZS_HAND_PAUSE"])
vorher = analyse_pc.exe_pfad
analyse_pc.exe_pfad = lambda: None
soll("fehlt" in analyse_pc.liste("PC-3", 3)["pause"], "ohne passendes Windows-Programm: keine Arbeit (der Pi rechnet selbst)")
analyse_pc.exe_pfad = vorher
for k in ("1", "2", "3"):
    analyse_pc.abgeben(k)
soll(a.beim_pc() == set(), "abgeben löst die Vormerkung")

# --- Server: echte Zentrale
from http.server import ThreadingHTTPServer  # noqa: E402

z.subprocess.call = lambda *a_, **k_: 0
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASIS = f"127.0.0.1:{srv.server_port}"
aussen = ThreadingHTTPServer(("127.0.0.1", 0), z.AussenHandler)
threading.Thread(target=aussen.serve_forever, daemon=True).start()


def http(pfad, daten=None, basis=BASIS):
    req = urllib.request.Request("http://" + basis + pfad, data=None if daten is None else json.dumps(daten).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


soll(http("/api/analyse/pc/liste?wer=x&anzahl=0", basis=f"127.0.0.1:{aussen.server_port}")[0] == 403
     and http("/pc/zs-analyse.exe", basis=f"127.0.0.1:{aussen.server_port}")[0] == 403,
     "über den Fernzugriff: abgelehnt (nur Heimnetz)")
soll(analyse_pc.heimnetz("192.168.1.20") and analyse_pc.heimnetz("10.0.0.5") and analyse_pc.heimnetz("::1")
     and analyse_pc.heimnetz("::ffff:192.168.178.3") and not analyse_pc.heimnetz("100.101.1.2")
     and not analyse_pc.heimnetz("8.8.8.8") and not analyse_pc.heimnetz("fd7a:115c:a1e0::5"),
     "Heimnetz erkannt (privat ja, Tailscale/Internet nein)")
hn = analyse_pc.heimnetz
analyse_pc.heimnetz = lambda ip: False
soll(http("/api/analyse/pc/liste?wer=x&anzahl=0")[0] == 403, "Anfrage von außerhalb des Heimnetzes: abgelehnt")
analyse_pc.heimnetz = hn
code, roh = http("/pc/zynanalyse.py")
soll(code == 200 and b"VERSION" in roh and http("/pc/mixxx_analyse.py")[0] == 200, "PC-Programm wird ausgeliefert")
code, roh = http("/pc/zs-analyse.exe")
soll(code == 200 and roh[:2] == b"MZ", "Windows-Programm wird ausgeliefert")
code, roh = http("/api/status")
soll(code == 200 and "analyse_pc" in json.loads(roh) and json.loads(roh)["analyse_pc"]["programm_da"], "Status der Zentrale zeigt die Analyse am PC")

# --- Unplausible Ergebnisse
r = json.loads(http("/api/analyse/pc/liste?wer=Falsch&anzahl=1")[1])
t = r["titel"][0]
gut = {"kennung": t["kennung"], "sig": t["sig"], "verfahren": r["verfahren"], "rate": t["rate"], "frames": 40 * 44100,
       "bpm": 128.0, "erster_schlag": 13000, "tonart": 22, "wechsel": [[22, 16384]], "lufs": -9.0}
for aend, text in [({"verfahren": "anders"}, "anderes Verfahren"), ({"rate": 48000}, "falsche Abtastrate"),
                   ({"bpm": 1000.0}, "BPM 1000"), ({"bpm": float("nan")}, "BPM NaN"),
                   ({"frames": 10 * 44100}, "Länge passt nicht zum Titel"), ({"tonart": 30}, "Tonart 30"),
                   ({"wechsel": [[99, 0]]}, "Tonart-Wechsel unsinnig"), ({"erster_schlag": 10 ** 9}, "erster Schlag hinter dem Ende"),
                   ({"lufs": 5.0}, "Lautheit +5 LUFS"), ({"sig": "1|2"}, "andere Datei-Fassung")]:
    analyse_pc.liste("Falsch", 1, halten=[])        # Vormerkung wieder holen (Ablehnen löst sie)
    code, roh = http("/api/analyse/pc/ergebnis", dict(gut, **aend))
    soll(code == 400, f"abgelehnt: {text} ({json.loads(roh).get('fehler', '')[:60]})")
con = sqlite3.connect(DB)
soll(con.execute("SELECT COUNT(*) FROM library WHERE beats IS NOT NULL OR replaygain > 0").fetchone()[0] == 0,
     "nach abgelehnten Ergebnissen steht nichts in der Bibliothek")
con.close()
soll(t["kennung"] not in sicher.json_lesen(os.environ["ZS_ANALYSE_PC"], {}), "abgelehntes Ergebnis: Titel frei für den Pi")
soll(http("/api/analyse/pc/ergebnis", dict(gut, kennung="999"))[0] == 400, "Ergebnis für nicht vorgemerkten Titel: abgelehnt")

# --- PC-Programm: echter Lauf gegen die Zentrale
exe_lauf = w_pi
wine = shutil.which("wine64") or shutil.which("wine") or (os.path.exists("/usr/lib/wine/wine64") and "/usr/lib/wine/wine64")
if wine and os.environ.get("ZS_TEST_WINE", "1") != "0":
    hulle = os.path.join(T, "zs-analyse-wine")
    with open(hulle, "w") as f:
        f.write(f'#!/bin/sh\nexec env -i HOME="{T}" PATH=/usr/bin:/bin WINEDEBUG=-all WINEPREFIX="{T}/wine" "{wine}" '
                f'"{analyse_pc.exe_pfad()}" "$@" 2>/dev/null\n')
    os.chmod(hulle, 0o755)
    probe = subprocess.run([hulle, "44100"], input=b"", capture_output=True, timeout=300)
    if probe.returncode == 0 and b"frames" in probe.stdout:
        exe_lauf = hulle
print("PC rechnet mit:", "Windows-Programm unter wine" if exe_lauf != w_pi else "Linux-Bau derselben Quelle")

PC = os.path.join(T, "pc")
os.makedirs(PC)
zynanalyse.ORDNER = PC
pc_musik = os.path.join(T, "Musik am PC")
os.makedirs(os.path.join(pc_musik, "Album"))
shutil.copy(os.path.join(MUSIK, "b.flac"), os.path.join(pc_musik, "Album", "anders benannt.flac"))   # liegt schon am PC

# Werkzeug holen (wie unter Windows): Prüfsumme, alte Fassung weg
open(os.path.join(PC, "zs-analyse-alt.exe"), "w").close()
an = zynanalyse.Analyse(zynanalyse._Zynthian(BASIS), "Test-PC", musik=pc_musik, parallel=3, sag=lambda t_: print("   PC:", t_))
info = analyse_pc.exe_info()
geholt = an.werkzeug(info)
soll(os.path.basename(geholt) == "zs-analyse-" + info["verfahren"] and zynanalyse._sha256(geholt) == info["sha256"]
     and not os.path.exists(os.path.join(PC, "zs-analyse-alt.exe")), "Analyse-Programm geholt, geprüft, alte Fassung gelöscht")

# Mixxx läuft → nur vormerken
os.environ["ZS_ANALYSE_EXE"] = exe_lauf
mixxx["laeuft"] = True
t_start = time.time()
rc = an.lauf(einmal=True)
dauer_pc = time.time() - t_start
soll(rc == 0 and an.fertig == 3 and an.gescheitert == 0, f"PC hat alle 3 Titel gerechnet (Rückgabe {rc}, {an.fertig} fertig, {dauer_pc:.1f} s)")
soll(an.lokal == 1, "der Titel, der schon am PC lag, wurde nicht geladen")
soll(os.listdir(zynanalyse.ARBEIT) == [], "geladene Titel sind wieder gelöscht")
erg_datei = os.environ["ZS_ANALYSE_PC_ERGEBNISSE"]
soll(len(analyse_pc.wartende()) == 3 and not os.path.exists(erg_datei), "DJ-Pult läuft: Ergebnisse vorgemerkt (je Titel eine Datei)")
con = sqlite3.connect(DB)
soll(con.execute("SELECT COUNT(*) FROM library WHERE beats IS NOT NULL").fetchone()[0] == 0, "… und die Bibliothek nicht angefasst")
con.close()
soll(a.beim_pc() == {os.path.join(MUSIK, n) for n, *_ in DATEIEN}, "Pi-Arbeiter überspringt Titel mit wartendem Ergebnis")
soll(analyse_pc.liste("PC-9", 5)["titel"] == [], "… und kein PC bekommt sie noch einmal")
# Auftritt: nicht einspielen
mixxx["laeuft"] = False
open(os.environ["ZS_AUFTRITT"], "w").close()
soll(analyse_pc.einspielen() == 0 and len(analyse_pc.wartende()) == 3, "Auftritts-Modus: bleibt vorgemerkt")
os.remove(os.environ["ZS_AUFTRITT"])
open(os.environ["ZS_DT_MARKE"], "w").close()
soll(analyse_pc.einspielen() == 0 and len(analyse_pc.wartende()) == 3,
     "Dauertest läuft: bleibt vorgemerkt (kommt erst nach dem Zurückspielen hinein – nichts wird zurückgesetzt)")
os.remove(os.environ["ZS_DT_MARKE"])
# alte Sammeldatei (bis 10.93) wird beim Einspielen mitgenommen
alt_e = analyse_pc.wartende()["3"]
os.remove(os.path.join(analyse_pc._ergebnis_ordner(), "3.json"))
sicher.json_schreiben(erg_datei, {"3": alt_e})
soll(analyse_pc.wartende_ids() == {"1", "2", "3"}, "alte Sammeldatei wird mitgezählt")
# Mixxx hat einen Titel inzwischen selbst analysiert → dessen Wert bleibt
con = sqlite3.connect(DB)
mixxx_grid = ma.beats_blob(130.0, 999)
con.execute("UPDATE library SET bpm = 130, beats = ?, beats_version = 'BeatGrid-2.0', beats_sub_version = ? WHERE id = 3",
            (mixxx_grid, ma.BEATS_SUB_VERSION))
con.commit()
con.close()
n = analyse_pc.einspielen()
soll(n == 3 and not os.path.exists(erg_datei) and not analyse_pc.wartende_ids(), f"DJ-Pult zu: {n} vorgemerkte Ergebnisse eingespielt")
con = sqlite3.connect(DB)
z3 = con.execute("SELECT bpm, beats, keys FROM library WHERE id = 3").fetchone()
soll(z3[0] == 130 and bytes(z3[1]) == mixxx_grid and z3[2], "von Mixxx inzwischen Analysiertes nicht überschrieben (nur die Tonart ergänzt)")
pc_drei = con.execute("SELECT key, key_id, keys, keys_version, replaygain FROM library WHERE id = 3").fetchone()
pc_zeilen = {i: con.execute("SELECT bpm, beats, beats_version, beats_sub_version, key, key_id, keys, keys_version, keys_sub_version, "
                            "replaygain FROM library WHERE id = ?", (i,)).fetchone() for i in (1, 2)}
con.close()
soll(analyse_pc.liste("PC-9", 5)["titel"] == [] and analyse_pc.liste("PC-9", 5)["offen"] == 0, "danach ist nichts mehr offen")

# --- Derselbe Weg auf dem Zynthian (Pi): frische Bibliothek, der Arbeiter rechnet selbst
DB2 = os.path.join(T, "pi.sqlite")
bibliothek(DB2)
a.DB = DB2
con = sqlite3.connect(DB2)
offen = a.offene(con, {}, True)
con.close()
einst = ma.mixxx_einstellungen()
t_start = time.time()
for tid, pfad, rate, b, k, sig, rg in offen:
    erg = ma.analysieren(pfad, rate, bpm=b, key=k, einst=einst, werkzeug_pfad=w_pi)
    lu = a.lautheit(pfad)
    a.ergebnis_schreiben(tid, pfad, sig, erg, ma.lufs_zu_replaygain(lu) if lu is not None else None, rg, {}, einst)
dauer_pi = time.time() - t_start
con = sqlite3.connect(DB2)
pi_drei = con.execute("SELECT key, key_id, keys, keys_version, replaygain FROM library WHERE id = 3").fetchone()
pi_zeilen = {i: con.execute("SELECT bpm, beats, beats_version, beats_sub_version, key, key_id, keys, keys_version, keys_sub_version, "
                            "replaygain FROM library WHERE id = ?", (i,)).fetchone() for i in (1, 2)}
con.close()
for i in (1, 2):
    gleich = pc_zeilen[i] == pi_zeilen[i]
    soll(gleich and pc_zeilen[i][1], f"{DATEIEN[i - 1][0]}: PC-Weg und Pi-Weg bitgenau gleich (BPM {pc_zeilen[i][0]}, "
                                     f"Tonart {pc_zeilen[i][4]}, ReplayGain {pc_zeilen[i][9]:.4f})")
    if not gleich:
        print("   PC:", pc_zeilen[i], "\n   Pi:", pi_zeilen[i])
soll(pc_drei == pi_drei and pc_drei[2], f"c.ogg: Tonart und Lautheit PC-Weg = Pi-Weg ({pc_drei[0]}, {pc_drei[4]:.4f})")
soll(abs(pi_zeilen[1][0] - 128) < 0.1 and abs(pi_zeilen[2][0] - 174) < 0.1, "Tempo stimmt (128 / 174 BPM)")
print(f"Zeit: PC-Weg {dauer_pc:.1f} s (3 Titel, 3 parallel, inkl. Laden und Zentrale) · Pi-Weg hier {dauer_pi:.1f} s (nacheinander)")

# --- Zeiten je Titel landen am Zynthian im Protokoll (kommt mit der Gesamt-Diagnose)
try:
    log_z = open(os.environ["ZS_ANALYSE_PC_LOG"], encoding="utf-8").read().splitlines()
except OSError:
    log_z = []
soll(len(log_z) >= 3 and all("rechnen" in x and "zugleich" in x and "Fassung " + zynanalyse.VERSION in x for x in log_z[-3:]),
     f"Zeiten je Titel im Protokoll analyse-pc.log ({log_z[-1] if log_z else 'leer'})")

# --- Wie viele zugleich: echte Kerne, Selbst-Nachstellen, weniger während Stems am Prozessor
soll(1 <= zynanalyse.kerne_echt() <= (os.cpu_count() or 1), f"echte Kerne erkannt ({zynanalyse.kerne_echt()} von {os.cpu_count()})")
a_ = zynanalyse.Analyse(None, "Test", musik="", sag=lambda t_="": None)
a_.max_parallel, a_.parallel = 16, 6
uhr = [1000.0]
zynanalyse.time.time = lambda: uhr[0]           # nachgestellte Uhr: Tempo hängt hier nur von „zugleich“ ab
verlauf = []


def fenster_laufen(n_titel, tempo_bei):
    for _ in range(n_titel):
        uhr[0] += 60.0 / tempo_bei(a_.parallel)
        a_._messen()
    verlauf.append(a_.parallel)


wahr = lambda p: {4: 6.0, 5: 7.0, 6: 8.0, 7: 7.0, 8: 6.0}.get(p, 4.0)   # am schnellsten mit 6 zugleich
a_._messen()                                    # Start der Messung
for _ in range(14):
    fenster_laufen(16, wahr)
soll(sum(1 for p in verlauf[-6:] if p in (5, 6, 7)) >= 5 and 6 in verlauf[-6:],
     f"Nachstellen pendelt sich beim schnellsten Wert ein (6 zugleich; Verlauf {verlauf})")
zynanalyse.time.time = time.time
a_.parallel = 8
zynanalyse.STEMS_CPU.set()
soll(a_.ziel() <= max(1, zynanalyse.kerne_echt() // 2), f"Stems am Prozessor: Analyse rechnet weniger zugleich ({a_.ziel()})")
zynanalyse.STEMS_CPU.clear()
soll(a_.ziel() == 8, "ohne Stems wieder wie eingestellt")
a.DB = DB

# --- Mixxx aus: direkt geschrieben; Pi-Arbeiter spielt Vorgemerktes selbst ein
bibliothek(DB)
an2 = zynanalyse.Analyse(zynanalyse._Zynthian(BASIS), "Test-PC", musik=pc_musik, parallel=2, sag=lambda t_: None)
rc = an2.lauf(einmal=True)
con = sqlite3.connect(DB)
soll(rc == 0 and con.execute("SELECT COUNT(*) FROM library WHERE beats IS NOT NULL AND keys IS NOT NULL AND replaygain > 0").fetchone()[0] == 3
     and not os.path.exists(erg_datei), "DJ-Pult zu: Ergebnisse sofort in der Bibliothek")
con.close()
bibliothek(DB)
sicher.json_schreiben(erg_datei, {"1": {"tid": 1, "pfad": os.path.join(MUSIK, "a.mp3"), "sig": "{}|{}".format(
    os.path.getsize(os.path.join(MUSIK, "a.mp3")), int(os.path.getmtime(os.path.join(MUSIK, "a.mp3")))),
    "erg": {"bpm": 128.0, "erster_schlag": 13000, "tonart": 22, "wechsel": [[22, 16384]], "frames": 1764000}, "rg": None,
    "gefragt_rg": False, "verfahren": analyse_pc.verfahren()},
    "2": {"tid": 2, "pfad": os.path.join(MUSIK, "b.flac"), "sig": "1|1", "erg": {"bpm": 174.0, "erster_schlag": 1}, "rg": None,
          "gefragt_rg": False, "verfahren": analyse_pc.verfahren()}})
pi_arbeiter = a.pc_einspielen()
con = sqlite3.connect(DB)
soll(pi_arbeiter == 1 and con.execute("SELECT key FROM library WHERE id = 1").fetchone()[0] == "Am"
     and con.execute("SELECT beats FROM library WHERE id = 2").fetchone()[0] is None and not os.path.exists(erg_datei),
     "Pi-Arbeiter spielt Vorgemerktes ein (geänderte Datei fällt weg)")
con.close()

# --- Update: andere Version am Zynthian → Rückgabe 3 (der Starter holt die neue Fassung)
bibliothek(DB)
alt = zynanalyse.VERSION
zynanalyse.VERSION = "0"
an3 = zynanalyse.Analyse(zynanalyse._Zynthian(BASIS), "Test-PC", musik=pc_musik, parallel=2, sag=lambda t_: None)
soll(an3.lauf(einmal=True) == 3 and a.beim_pc() == set(), "neue Fassung am Zynthian: Programm holt sie (Rückgabe 3), Titel zurückgegeben")
zynanalyse.VERSION = alt

# --- Weiterladen nach Abbruch (Range)
r = analyse_pc.liste("Lader", 1)
t = r["titel"][0]
quelle = os.path.join(MUSIK, "a.mp3")
an4 = zynanalyse.Analyse(zynanalyse._Zynthian(BASIS), "Lader", musik="", parallel=1, sag=lambda t_: None)
os.makedirs(zynanalyse.ARBEIT, exist_ok=True)
ziel = os.path.join(zynanalyse.ARBEIT, f"{t['kennung']}-{t['sig'].replace('|', '-')}{t['endung']}")
with open(quelle, "rb") as f, open(ziel + ".teil", "wb") as g:
    g.write(f.read(123457))
p = an4.laden(t)
soll(open(p, "rb").read() == open(quelle, "rb").read(), "halb geladene Datei wird weitergeladen (Range) und ist danach vollständig")
os.remove(p)
analyse_pc.abgeben(t["kennung"])

# --- Taschen-DJ (Handheld): gleiche Schnittstelle auf Port 8093, PC findet ihn und rechnet seine Titel
import http.server  # noqa: E402
import socketserver  # noqa: E402
hh = {"ergebnis": [], "abgegeben": [], "vergeben": False}
hh_datei = os.path.join(MUSIK, "b.flac")


class HhHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _json(self, d, code=200):
        b = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/analyse/pc/hallo"):
            return self._json({"taschendj": True})
        if self.path.startswith("/api/analyse/pc/liste"):
            titel = []
            if not hh["vergeben"]:
                hh["vergeben"] = True
                titel = [{"kennung": "hh1", "sig": "s1", "name": "b.flac", "endung": ".flac",
                          "groesse": os.path.getsize(hh_datei), "abdruck": "x", "rate": 44100,
                          "bpm": True, "tonart": True, "lautheit": True, "b_spuren": None, "k_spuren": None}]
            return self._json({"titel": titel, "pause": "", "offen": 0 if hh["ergebnis"] else 1, "werkzeug": None, "verfahren": ""})
        if self.path.startswith("/api/analyse/pc/datei"):
            daten = open(hh_datei, "rb").read()
            self.send_response(200)
            self.send_header("Content-Length", str(len(daten)))
            self.end_headers()
            self.wfile.write(daten)
            return
        self._json({"fehler": "?"}, 404)

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if self.path.startswith("/api/analyse/pc/ergebnis"):
            hh["ergebnis"].append(d)
        else:
            hh["abgegeben"].append(d)
        self._json({"ok": True})


hh_srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), HhHandler)
threading.Thread(target=hh_srv.serve_forever, daemon=True).start()
hh_adr = f"127.0.0.1:{hh_srv.server_address[1]}"
soll(zynanalyse.handheld_finden([hh_adr, "127.0.0.1:1"]) == [hh_adr], "Taschen-DJ wird im Netz gefunden (andere Adressen nicht)")
# ohne mitgeliefertes Programm: das vorhandene vom Zynthian nehmen
exe_env = os.environ.pop("ZS_ANALYSE_EXE")
an5 = zynanalyse.Analyse(zynanalyse._Zynthian(hh_adr), "Test-PC", musik="", parallel=1, sag=lambda t_: None)
soll(an5.werkzeug(None) == geholt, "Taschen-DJ: nimmt das schon geholte Analyse-Programm")
os.environ["ZS_ANALYSE_EXE"] = exe_env
h = zynanalyse.Handheld("Test-PC", "", sag=lambda t_: print("   HH:", t_), finden=lambda: [hh_adr], takt=1)
threading.Thread(target=h.lauf, daemon=True).start()
bis = time.time() + 180
while not hh["ergebnis"] and time.time() < bis:
    time.sleep(0.5)
h.ende.set()
e_hh = hh["ergebnis"][0] if hh["ergebnis"] else {}
soll(abs(e_hh.get("bpm", 0) - 174) < 1 and e_hh.get("frames", 0) > 0 and e_hh.get("tonart"),
     f"Taschen-DJ: Titel am PC gerechnet und zurückgeliefert ({e_hh.get('bpm')} BPM, Tonart {e_hh.get('tonart')})")
soll("Taschen-DJ" in h.stand_text(), "Stand zeigt den Taschen-DJ")
hh_srv.shutdown()

srv.shutdown()
aussen.shutdown()
shutil.rmtree(T, ignore_errors=True)
print("Analyse am PC: alles in Ordnung" if not fehler else f"Analyse am PC: {fehler} Fehler")
sys.exit(1 if fehler else 0)
