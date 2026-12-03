#!/usr/bin/env python3
"""Tempo, Beatgrid und Tonart wie Mixxx (dj/mixxx_analyse.py, dj/analyse/zs-analyse.cpp):
Werkzeug bauen, Testtitel (128 BPM, A-Moll; 174 BPM; Stem-Datei) analysieren, in eine nachgebaute Mixxx-Bibliothek
schreiben – im Format, das Mixxx selbst schreibt – und prüfen, dass danach nichts mehr offen ist."""
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

import numpy as np

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="mixxx-analyse-")
os.environ["ZS_DJ_DATEN"] = os.path.join(T, "dj")
os.makedirs(os.path.join(T, "dj", ".mixxx"))
sys.path.insert(0, os.path.join(HIER, "dj"))
import mixxx_analyse as ma  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


# --- Speicherformat (gegen echte Protocol-Buffers-Kodierung geprüft: dieselben Bytes)
pruef("BeatGrid-Blob", ma.beats_blob(128.0, 13009) == bytes.fromhex("0a09090000000000006040") + bytes.fromhex("1203") + b"\x08\xd1\x65")
pruef("KeyMap-Blob", ma.keys_blob(22, [[22, 16384]]) == bytes.fromhex("0816") + b"\x12\x02Am" + bytes.fromhex("1a06088080011016") + b"\x20\x00")
pruef("erster Schlag zurücklesen", ma.grid_erster_schlag(ma.beats_blob(120, 4410)) == 4410)
pruef("braucht Beats: nichts da / nur Zahl", ma.braucht_beats(None, None, None, 0) and ma.braucht_beats(b"", "", "", 0))
pruef("braucht Beats: Grid aus Dateiangaben ohne ersten Schlag ja, mit nein",
      ma.braucht_beats(ma.beats_blob(120, 0), "BeatGrid-2.0", "", 0) and not ma.braucht_beats(ma.beats_blob(120, 500), "BeatGrid-2.0", "", 0))
pruef("braucht Beats: von Mixxx analysiert / gesperrt → nein",
      not ma.braucht_beats(ma.beats_blob(120, 500), "BeatGrid-2.0", ma.BEATS_SUB_VERSION, 0) and not ma.braucht_beats(None, None, None, 1))

# --- Mixxx-Einstellungen
cfg = os.path.join(T, "m.cfg")
open(cfg, "w").write("[BPM]\nBeatDetectionFixedTempoAssumption 1\n\n[Key]\nKeyNotation Lancelot\n")
e = ma.mixxx_einstellungen(cfg)
pruef("Standard-Einstellungen: beides wie Mixxx", e["bpm"] and e["key"] and not e["bpm_nur_drums"])
open(cfg, "w").write("[BPM]\nFastAnalysisEnabled 1\n\n[Vamp]\nAnalyserKeyPluginID keyfinder:2\n\n[Key]\nstem_strategy 2\n")
e = ma.mixxx_einstellungen(cfg)
pruef("Schnell-Analyse / KeyFinder: dann nichts schreiben (Mixxx rechnet anders)", not e["bpm"] and not e["key"] and e["key_ohne_drums"])

if not (shutil.which("g++") and shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("g++ oder ffmpeg fehlt – Rechen-Teil übersprungen")
    sys.exit(1 if fehler else 0)

# --- Werkzeug bauen
w = ma.werkzeug(print)
pruef("Werkzeug gebaut: " + str(ma._VERSUCH["fehler"])[-300:], bool(w) and os.access(w, os.X_OK))
pruef("zweiter Aufruf baut nicht neu", ma.werkzeug() == w)


def titel(pfad, sr, bpm, dauer, versatz, akkord=(220.0, 261.63, 329.63), spuren=False):
    t = np.arange(int(sr * dauer)) / sr
    kick = np.zeros_like(t)
    schlag = 60 / bpm
    for k in range(int((dauer - versatz) / schlag)):
        s = int((versatz + k * schlag) * sr)
        n = min(int(0.15 * sr), len(t) - s)
        tt = np.arange(n) / sr
        kick[s:s + n] += np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
    flaeche = 0.15 * sum(np.sin(2 * np.pi * f * t) for f in akkord)
    roh = os.path.join(T, "roh")
    os.makedirs(roh, exist_ok=True)
    if not spuren:
        x = (kick + flaeche) * 0.5
        np.stack([x, x], 1).astype(np.float32).tofile(os.path.join(roh, "a.raw"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", os.path.join(roh, "a.raw"),
                        pfad], check=True)
        return
    # Stem-Datei: Spur 0 = Gesamtmix, 1 Drums, 2 Bass, 3 Melodie, 4 Gesang
    teile = [(kick + flaeche) * 0.5, kick * 0.5, np.zeros_like(t), flaeche * 0.5, np.zeros_like(t)]
    eing = []
    for i, x in enumerate(teile):
        f = os.path.join(roh, f"s{i}.raw")
        np.stack([x, x], 1).astype(np.float32).tofile(f)
        eing += ["-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", f]
    maps = sum((["-map", f"{i}:a"] for i in range(5)), [])
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + eing + maps + ["-c:a", "aac", "-b:a", "192k", pfad], check=True)


musik = os.path.join(T, "musik")
os.makedirs(musik)
a = os.path.join(musik, "a.flac")
b = os.path.join(musik, "b.flac")
s = os.path.join(musik, "c.stem.mp4")
titel(a, 44100, 128, 75, 0.3)
titel(b, 48000, 174, 60, 0.5, akkord=(196.0, 246.94, 293.66))          # G-Dur
titel(s, 44100, 124, 60, 0.2, spuren=True)

# --- Nachgebaute Mixxx-Bibliothek (nur die Spalten, um die es geht)
db = os.path.join(T, "dj", ".mixxx", "mixxxdb.sqlite")
con = sqlite3.connect(db)
con.executescript("""
CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER DEFAULT 0);
CREATE TABLE library (id INTEGER PRIMARY KEY, location INTEGER, mixxx_deleted INTEGER DEFAULT 0, samplerate INTEGER,
  bpm REAL, beats BLOB, beats_version TEXT, beats_sub_version TEXT, bpm_lock INTEGER DEFAULT 0,
  key TEXT, key_id INTEGER, keys BLOB, keys_version TEXT, keys_sub_version TEXT, replaygain REAL DEFAULT 0,
  datetime_added TEXT DEFAULT '2026-01-01');
""")
for i, (p, sr) in enumerate([(a, 44100), (b, 48000), (s, 44100)], 1):
    con.execute("INSERT INTO track_locations (id, location) VALUES (?, ?)", (i, p))
con.execute("INSERT INTO library (id, location, samplerate, bpm, key, key_id) VALUES (1, 1, 44100, 126.3, 'Em', 17)")  # alte Schätzung
con.execute("INSERT INTO library (id, location, samplerate) VALUES (2, 2, 48000)")
con.execute("INSERT INTO library (id, location, samplerate) VALUES (3, 3, 44100)")
con.commit()
con.close()

spec = importlib.util.spec_from_file_location("analyse_arbeiter", os.path.join(HIER, "dj", "analyse-arbeiter.py"))
arb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arb)
arb.DB = db
con = sqlite3.connect(db)
liste = arb.offene(con, {}, False)
pruef("offen: alte Schätzung zählt als offen, dazu die zwei neuen", sorted(x[0] for x in liste) == [1, 2, 3]
      and all(x[3] and x[4] for x in liste) and arb.fehlende(con) == 3)
con.close()

stem_vorher = ma.mit_stems
ma.mit_stems = lambda: True                       # so wie Mixxx 2.6 am Gerät
einst = ma.mixxx_einstellungen(os.path.join(T, "gibtsnicht.cfg"))
for tid, pfad, rate, mb, mk, sig, rg in liste:
    erg = ma.analysieren(pfad, rate, bpm=mb, key=mk, einst=einst, werkzeug_pfad=w)
    arb.eintragen(tid, ma.spalten(erg, mb, mk))
ma.mit_stems = stem_vorher

con = sqlite3.connect(db)
r = {i: (bpm, beats, bv, bsv, key, kid, keys, kv, ksv) for i, bpm, beats, bv, bsv, key, kid, keys, kv, ksv in con.execute(
    "SELECT id, bpm, beats, beats_version, beats_sub_version, key, key_id, keys, keys_version, keys_sub_version FROM library")}
pruef(f"128 BPM, A-Moll (Schätzung 126,3 / Em ersetzt): {r[1][0]} {r[1][4]}", r[1][0] == 128.0 and r[1][4] == "Am" and r[1][5] == 22)
pruef(f"erster Schlag auf der Kick (≈ 0,3 s): {ma.grid_erster_schlag(r[1][1])}", abs(ma.grid_erster_schlag(r[1][1]) - 13230) < 600)
pruef(f"174 BPM bei 48 kHz, G-Dur: {r[2][0]} {r[2][4]}", r[2][0] == 174.0 and r[2][4] == "G")
pruef(f"Stem-Datei: Summe der Spuren, 124 BPM: {r[3][0]} {r[3][4]}", r[3][0] == 124.0 and r[3][4] == "Am")
pruef("Versionen wie Mixxx 2.6", all(x[2] == "BeatGrid-2.0" and x[3] == "rounding=V4|vamp_plugin_id=qm-tempotracker:0"
                                    and x[7] == "KeyMap-1.0" and x[8] == "vamp_plugin_id=qm-keydetector:2" for x in r.values()))
pruef("danach ist nichts mehr offen – Mixxx rechnet beim Laden nicht nach", arb.offene(con, {}, False) == [] and arb.fehlende(con) == 0)
con.close()

print("Mixxx-Analyse: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
