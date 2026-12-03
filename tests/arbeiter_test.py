#!/usr/bin/env python3
"""Prüft: Die Hintergrund-Arbeiter (Analyse, Stems) pausieren, sobald irgendwo gespielt wird –
in einem der Vollbild-Programme oder im Mischpult (Meldedatei /run/zynsimple-spielt)."""
import importlib.util
import os
import sys
import tempfile
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["ZS_SPIELT"] = os.path.join(tmp, "spielt")
fehler = 0


def laden(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HIER, "dj", name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


for name in ("analyse-arbeiter", "stems-arbeiter"):
    m = laden(name)
    aufrufe = []

    def call(cmd, **k):
        aufrufe.append(cmd)
        if cmd[0] == "systemctl":
            return 0 if call.dienst else 3
        return 0 if call.mixxx else 1
    call.dienst = call.mixxx = False
    m.subprocess.call = call
    pruef(f"{name}: nichts läuft → arbeiten", m.wird_gespielt() is False)
    for d in ("zynsimple-dj", "imres-buehne", "tekk-maschine", "bard-hero"):
        pruef(f"{name}: fragt nach {d}", any(d in c for c in aufrufe if c[0] == "systemctl"))
    call.dienst = True
    pruef(f"{name}: Vollbild-Programm läuft → Pause", m.wird_gespielt() is True)
    call.dienst = False
    call.mixxx = True
    pruef(f"{name}: Mixxx läuft → Pause", m.wird_gespielt() is True)
    call.mixxx = False
    open(os.environ["ZS_SPIELT"], "w").close()
    pruef(f"{name}: im Mischpult klingt etwas → Pause", m.wird_gespielt() is True)
    alt = time.time() - m.SPIELT_RUHE - 5
    os.utime(os.environ["ZS_SPIELT"], (alt, alt))
    pruef(f"{name}: seit {m.SPIELT_RUHE} s still → arbeiten", m.wird_gespielt() is False)
    open(os.environ["ZS_SPIELT"], "w").close()
    nacht = os.path.join(tmp, "nacht")
    m.NACHT = nacht
    open(nacht, "w").close()
    pruef(f"{name}: über Nacht zählt Ton im Mischpult nicht", m.wird_gespielt() is False)
    call.dienst = True
    pruef(f"{name}: über Nacht ruht er trotzdem, wenn ein Programm läuft", m.wird_gespielt() is True)
    call.dienst = False
    os.remove(nacht)
    os.remove(os.environ["ZS_SPIELT"])

# Von Hand pausiert (Zentrale → Im Hintergrund → Pausieren): beide Arbeiter ruhen, mit Grund; eine Pause auf Zeit endet von selbst
for name in ("analyse-arbeiter", "stems-arbeiter"):
    m = laden(name)
    m.subprocess.call = lambda cmd, **k: 3 if cmd[0] == "systemctl" else 1
    m.HAND_PAUSE = os.path.join(tmp, "hand-pause")
    pruef(f"{name}: ohne Pausen-Datei → arbeiten", m.hand_pause() is None)
    with open(m.HAND_PAUSE, "w") as f:
        f.write("0")
    pruef(f"{name}: Pause ohne Ende", m.hand_pause() == 0 and m.warum_pause() == "von dir pausiert")
    bis = int(time.time()) + 3600
    with open(m.HAND_PAUSE, "w") as f:
        f.write(str(bis))
    pruef(f"{name}: Pause auf Zeit, Grund nennt die Uhrzeit", m.hand_pause() == bis and " bis " in m.warum_pause())
    if name == "stems-arbeiter":
        pruef("stems-arbeiter: hält auch einen laufenden Titel an", m.dj_laeuft() is True)
    pruef(f"{name}: abgelaufen → weiter, Datei räumt sich weg", m.hand_pause(jetzt=bis + 1) is None and not os.path.exists(m.HAND_PAUSE))
    with open(m.HAND_PAUSE, "w") as f:
        f.write("kaputt")
    pruef(f"{name}: unlesbare Datei gilt als Pause (lieber Ruhe)", m.hand_pause() == 0)
    os.remove(m.HAND_PAUSE)
    if name == "stems-arbeiter":
        pruef("stems-arbeiter: ohne Pause wieder frei", m.dj_laeuft() is False)

# Fehlt ffmpeg, ist nicht der Titel schuld: kein „erledigt“, sondern WerkzeugFehlt (früher: alles als fertig gemeldet)
m = laden("analyse-arbeiter")
import shutil
alt_which = shutil.which
shutil.which = lambda n: None
m.subprocess.call = lambda *a, **k: 1
m.schreiben = lambda **k: None
pruef("ohne ffmpeg: nicht da", m.ffmpeg_da() is False)
t0 = m.FFMPEG_VERSUCH["t"]
m.ffmpeg_da()
pruef("ffmpeg-Installation höchstens einmal pro Stunde", m.FFMPEG_VERSUCH["t"] == t0)
try:
    m.ma.analysieren("/gibt/es/nicht.mp3", 44100, werkzeug_pfad="/x")
    pruef("ohne ffmpeg → WerkzeugFehlt", False)
except m.WerkzeugFehlt:
    pruef("ohne ffmpeg → WerkzeugFehlt (Titel bleibt offen)", True)
shutil.which = alt_which

# Nach der Nacht-Analyse ausschalten: 2 Minuten Vorlauf, abbrechbar, nie mitten im Spiel
m = laden("analyse-arbeiter")
m.AUS_GLEICH = os.path.join(tmp, "nacht-aus")
m.AUS_WAHL = os.path.join(tmp, "nacht-wahl")
m.schreiben = lambda **k: None
uhr = {"t": 1000.0}
aus = []
m.programm_laeuft = lambda: False
with open(m.AUS_WAHL, "w") as f:
    f.write("bpm")
pruef("Wahl gelesen", m.aus_wahl() == "bpm")
ok = m.ausschalten(schlaf=lambda s_: uhr.__setitem__("t", uhr["t"] + s_), uhr=lambda: uhr["t"], befehl=lambda: aus.append(1))
pruef("nach 2 Minuten ausgeschaltet, Wahl gilt nur eine Nacht", ok and aus == [1] and not os.path.exists(m.AUS_WAHL))
aus.clear()


def schlaf_abbruch(s_):
    uhr["t"] += s_
    if uhr["t"] > 1030 + 1000 and os.path.exists(m.AUS_GLEICH):
        os.remove(m.AUS_GLEICH)                 # jemand tippt aufs Bild


uhr["t"] = 2000.0
pruef("antippen bricht ab", not m.ausschalten(schlaf=schlaf_abbruch, uhr=lambda: uhr["t"], befehl=lambda: aus.append(1)) and not aus)
m.programm_laeuft = lambda: True
pruef("läuft ein Programm: bleibt an", not m.ausschalten(schlaf=lambda s_: uhr.__setitem__("t", uhr["t"] + s_), uhr=lambda: uhr["t"],
                                                        befehl=lambda: aus.append(1)) and not aus)

print("Arbeiter-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
