#!/usr/bin/env python3
"""Lautstärke angleichen (ReplayGain 2 / EBU R128) und Pegel-Schutz im DJ-Pult (seit 7.2):
  - ☰ → ⚙ Einstellungen: Zeilen, Standardwerte, Live-Befehle, Übernahme in mixxx.cfg
  - dj-einrichten.py: einmal für alle einschalten (Merkdatei) – danach gewinnt, was der Nutzer wählt
  - dj-einrichten.py: Begrenzer am Hauptausgang in effects.xml (<MainEQ>), fremder Haupt-EQ bleibt
  - analyse-arbeiter.py: Lautheit messen und library.replaygain wie Mixxx schreiben (linearer Faktor, Bezug −18 LUFS)
Läuft ohne Zynthian und ohne Mixxx."""
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="lautheit-")
os.environ["ZS_EINST"] = os.path.join(T, "zynsimple.json")
os.environ["ZS_DJ_DATEN"] = os.path.join(T, "dj")
os.environ["HOME"] = os.path.join(T, "dj")
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(T, "stems-liste.json"))
os.makedirs(os.path.join(T, "dj", ".mixxx"))
sys.path.insert(0, os.path.join(HIER, "dj"))

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


def laden(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HIER, "dj", name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


import dj_einstellungen as dje  # noqa: E402
dje.OFFEN = os.path.join(T, "offen")

# --- Einstellungen
for k in ("dj_lautheit", "dj_zielpegel", "dj_limiter"):
    pruef(f"Zeile {k} gibt es (Gruppe Ton)", dje.zeile(k)[1] == "Ton")
pruef("Standard: angleichen an, Zielpegel normal, Limiter an",
      dje.wert("dj_lautheit") == "1" and dje.anzeige("dj_zielpegel") == "normal" and dje.wert("dj_limiter") is True)
pruef("Zielpegel normal = +4 dB (−14 LUFS), leiser/lauter = ±2 dB",
      [w for w, _ in dje.zeile("dj_zielpegel")[4]] == ["2", "4", "6"])
pruef("Mixxx-Schlüssel wie in Mixxx 2.6 (replaygainsettings.cpp)",
      dje.zeile("dj_lautheit")[6] == ("mixxx", "[ReplayGain]", "ReplayGainEnabled")
      and dje.zeile("dj_zielpegel")[6] == ("mixxx", "[ReplayGain]", "InitialReplayGainBoost"))
pruef("angleichen und Zielpegel wirken sofort, Limiter nach Neuladen",
      dje.zeile("dj_lautheit")[5] == "sofort" and dje.zeile("dj_zielpegel")[5] == "sofort"
      and dje.zeile("dj_limiter")[5] == "neustart")
pruef("Live-Befehle: aus 8, an 9, Zielpegel 28 + dB",
      dje.live_befehl("dj_lautheit", "0") == 8 and dje.live_befehl("dj_lautheit", "1") == 9
      and dje.live_befehl("dj_zielpegel", "2") == 30 and dje.live_befehl("dj_zielpegel", "6") == 34
      and dje.live_befehl("dj_zielpegel", "x") is None)
live = {dje.live_befehl(k, w) for k in ("dj_keylock", "dj_quantize", "dj_uebergang", "dj_lautheit", "dj_zielpegel")
        for w, _ in (dje.zeile(k)[4] or [])}
pruef("Live-Befehle überschneiden sich nicht (je Wert ein eigener)",
      len(live) == sum(len(dje.zeile(k)[4]) for k in ("dj_keylock", "dj_quantize", "dj_uebergang", "dj_lautheit", "dj_zielpegel")))
neu, wann = dje.weiter("dj_lautheit")
pruef("antippen: an → aus, sofort", neu == "0" and wann == "sofort")
data = {}
dje.mixxx_anwenden(data, json.load(open(os.environ["ZS_EINST"])))
pruef("Übernehmen: ReplayGainEnabled 0 in mixxx.cfg", data.get("[ReplayGain]", {}).get("ReplayGainEnabled") == "0")
data = {"[ReplayGain]": {"ReplayGainEnabled": "0", "InitialDefaultBoost": "-6"}}
dje.lautheit_grundwerte(data, {"dj_zielpegel": "6"})
rg = data["[ReplayGain]"]
pruef("Grundwerte: an, EBU R128 (Version 2), Titel ohne Messung 0 dB, eigene Wahl des Zielpegels bleibt",
      rg["ReplayGainEnabled"] == "1" and rg["ReplayGainAnalyserEnabled"] == "1" and rg["ReplayGainAnalyserVersion"] == "2"
      and rg["InitialDefaultBoost"] == "0" and rg["InitialReplayGainBoost"] == "6" and rg["ReplayGainReanalyze"] == "0")

# --- dj-einrichten: einmal für alle, danach nie wieder überschreiben
ein = laden("dj-einrichten")
pruef("Merkdatei liegt im DJ-Ordner", os.path.dirname(ein.LAUTHEIT_ERLEDIGT) == os.path.join(T, "dj"))
data = {"[ReplayGain]": {"ReplayGainEnabled": "0", "InitialDefaultBoost": "-6"}}
pruef("bestehende Installation: wird einmal eingeschaltet", ein.lautheit_einmalig(data, {}) is True
      and data["[ReplayGain]"]["ReplayGainEnabled"] == "1" and data["[ReplayGain]"]["InitialReplayGainBoost"] == "4"
      and data["[ReplayGain]"]["InitialDefaultBoost"] == "0" and os.path.exists(ein.LAUTHEIT_ERLEDIGT))
data = {"[ReplayGain]": {"ReplayGainEnabled": "0", "InitialReplayGainBoost": "2"}}
pruef("zweiter Start: eigene Werte bleiben", ein.lautheit_einmalig(data, {}) is False
      and data["[ReplayGain]"] == {"ReplayGainEnabled": "0", "InitialReplayGainBoost": "2"})

# --- dj-einrichten: Pegel-Schutz in effects.xml
fx = os.path.join(ein.MIXXX, "effects.xml")
pruef("ohne effects.xml (erster Start): später", ein.pegel_schutz(True) == "spaeter" and not os.path.exists(fx))
GRUND = ('<?xml version="1.0" encoding="utf-8"?>\n<MixxxEffects><SchemaVersion>1</SchemaVersion>'
         '<Rack><Chains/></Rack><MainEQ><EffectChain><Name>---</Name><MixMode>DRY/WET</MixMode>'
         '<SuperParameterValue>0</SuperParameterValue><Effects><Effect/></Effects></EffectChain></MainEQ>'
         '<VisibleEffects><Effect><Id>org.mixxx.effects.echo</Id><BackendType>Built-In</BackendType></Effect>'
         '</VisibleEffects></MixxxEffects>')
with open(fx, "w") as f:
    f.write(GRUND)
pruef("leerer Haupt-EQ-Platz: Begrenzer wird eingebaut", ein.pegel_schutz(True) == "an")
w = ET.parse(fx).getroot()
eff = w.find("MainEQ/EffectChain/Effects/Effect")
werte = {p.findtext("Id"): float(p.findtext("Value")) for p in eff.iter("Parameter")}
pruef("Kompressor als Begrenzer: −1 dBFS, 1000:1, 0 ms, ohne Aufholverstärkung",
      eff.findtext("Id") == "org.mixxx.effects.compressor" and werte["threshold"] == -1 and werte["ratio"] == 1000
      and werte["attack"] == 0 and werte["automakeup"] == 0 and werte["level"] == 0)
pruef("nur ein <MainEQ>, sichtbare Effekte bleiben", len(w.findall("MainEQ")) == 1
      and w.find("VisibleEffects/Effect/Id").text == "org.mixxx.effects.echo")
vorher = os.stat(fx).st_mtime_ns
os.utime(fx, ns=(vorher - 10**9, vorher - 10**9))
vorher = os.stat(fx).st_mtime_ns
pruef("schon eingebaut: Datei bleibt unberührt", ein.pegel_schutz(True) == "an" and os.stat(fx).st_mtime_ns == vorher)
pruef("ausschalten: Begrenzer weg", ein.pegel_schutz(False) == "aus" and ET.parse(fx).getroot().find("MainEQ") is None)
pruef("ausschalten, wenn schon aus: nichts zu tun", ein.pegel_schutz(False) == "aus")
with open(fx, "w") as f:
    f.write(GRUND.replace("<Effects><Effect/></Effects>", "<Effects><Effect><Id>org.mixxx.effects.parametriceq</Id>"
                                                           "<BackendType>Built-In</BackendType></Effect></Effects>"))
pruef("fremder Haupt-EQ: bleibt", ein.pegel_schutz(True) == "fremd" and ein.pegel_schutz(False) == "fremd"
      and "parametriceq" in open(fx).read() and "compressor" not in open(fx).read())
with open(fx, "w") as f:
    f.write(GRUND)
pruef("alter Haupt-EQ in mixxx.cfg ([Mixer Profile]): bleibt",
      ein.pegel_schutz(True, {"[Mixer Profile]": {"EffectForGroup_[Master]": "org.mixxx.effects.graphiceq"}}) == "fremd")

# --- analyse-arbeiter: Lautheit
an = laden("analyse-arbeiter")
an.DB = os.path.join(T, "mixxxdb.sqlite")
an.ZS_JSON = os.environ["ZS_EINST"]
pruef("LUFS aus der ffmpeg-Zusammenfassung", an.lufs_lesen("Summary:\n  Integrated loudness:\n    I:         -9.4 LUFS\n") == -9.4)
pruef("Stille/kaputt → nichts", an.lufs_lesen("I: -70.0 LUFS") is None and an.lufs_lesen("") is None)
pruef("Faktor wie Mixxx: −18 LUFS → 1, −12 LUFS → ½ (−6 dB)",
      abs(an.lufs_zu_replaygain(-18) - 1) < 1e-9 and abs(an.lufs_zu_replaygain(-12) - 10 ** (-6 / 20)) < 1e-9)
con = sqlite3.connect(an.DB)
con.executescript("CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER DEFAULT 0);"
                  "CREATE TABLE library (id INTEGER PRIMARY KEY, location INTEGER, duration REAL, bpm REAL, key_id INTEGER,"
                  " key TEXT, replaygain REAL DEFAULT 0, mixxx_deleted INTEGER DEFAULT 0, datetime_added TEXT, samplerate INTEGER,"
                  " beats BLOB, beats_version TEXT, beats_sub_version TEXT, bpm_lock INTEGER DEFAULT 0, keys BLOB,"
                  " keys_version TEXT, keys_sub_version TEXT);")
musik = os.path.join(T, "musik")
os.makedirs(musik)
for i, (bpm, key_id, rgw) in enumerate([(124, 5, 0), (124, 5, 0.7), (0, 5, 0.7)], 1):
    p = os.path.join(musik, f"t{i}.wav")
    open(p, "wb").write(b"x" * (100 + i))
    con.execute("INSERT INTO track_locations (id, location) VALUES (?, ?)", (i, p))
    con.execute("INSERT INTO library (id, location, duration, bpm, key_id, replaygain, datetime_added) VALUES (?,?,?,?,?,?,?)",
                (i, i, 200, bpm, key_id, rgw, f"2026-12-0{i}"))
    if bpm:                                   # von Mixxx analysiert: Beatgrid und Tonart in Mixxx' Format (seit 7.9 zählt das)
        con.execute("UPDATE library SET beats = ?, beats_version = ?, beats_sub_version = ?, keys = ?, keys_version = ?, "
                    "keys_sub_version = ? WHERE id = ?", (an.ma.beats_blob(bpm, 500), an.ma.BEATS_VERSION, an.ma.BEATS_SUB_VERSION,
                                                         an.ma.keys_blob(key_id, [[key_id, 0]]), an.ma.KEYS_VERSION,
                                                         an.ma.KEYS_SUB_VERSION, i))
con.commit()
ohne = {e[0] for e in an.offene(con, {})}
mit = {e[0]: e[6] for e in an.offene(con, {}, True)}
pruef("ohne angleichen: nur, was Mixxx noch analysieren müsste", ohne == {3})
pruef("mit angleichen: auch Titel ohne Lautheit", mit == {1: True, 3: False})
con.close()
an.eintragen(1, {}, 0.5)
an.eintragen(2, {}, 0.25)
con = sqlite3.connect(an.DB)
rgs = dict(con.execute("SELECT id, replaygain FROM library").fetchall())
con.close()
pruef("eintragen: nur wo noch kein Wert steht", rgs[1] == 0.5 and rgs[2] == 0.7)
with open(os.environ["ZS_EINST"], "w") as f:
    json.dump({"dj_lautheit": "0"}, f)
pruef("Schalter „Lautstärke angleichen“ aus: keine Messung", an.lautheit_an() is False)
with open(os.environ["ZS_EINST"], "w") as f:
    json.dump({}, f)
pruef("ohne Eintrag: Messung an", an.lautheit_an() is True)

if shutil.which("ffmpeg"):
    ton = os.path.join(T, "sinus.wav")
    welle = "0.1*sin(2*PI*1000*t)"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={welle}|{welle}:s=48000:d=8", ton],
                   check=True)
    lu = an.lautheit(ton)
    # 1 kHz-Sinus, Spitze −20 dBFS, Stereo: −20 − 3,01 + 3,01 (zwei Kanäle) ≈ −20 LUFS
    pruef(f"echte Messung mit ffmpeg ebur128: {lu} LUFS (≈ −20)", lu is not None and abs(lu + 20) < 1.5)
else:
    print("(ffmpeg fehlt – echte Messung übersprungen)")

print("Lautheit-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
