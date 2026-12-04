#!/usr/bin/env python3
"""Test für dj/sicher_schreiben.py: halbe Dateien → .bak, atomar, Sperre über Prozesse hinweg, Mixxx-DB mit Zeitgrenze.
Aufruf: python3 tests/sicher_schreiben_test.py"""
import json
import multiprocessing
import os
import sqlite3
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import sicher_schreiben as sicher  # noqa: E402

T = tempfile.mkdtemp(prefix="sicher-test-")
probleme = 0


def soll(bed, text):
    global probleme
    print(("✓ " if bed else "✗ ") + text)
    probleme += 0 if bed else 1


# --- Lesen/Schreiben ------------------------------------------------------------------------------
P = os.path.join(T, "zynsimple.json")
soll(sicher.json_lesen(P, {"x": 1}) == {"x": 1}, "fehlende Datei → Vorgabe")
sicher.json_schreiben(P, {"a": 1})
soll(sicher.json_lesen(P) == {"a": 1}, "geschrieben und gelesen")
soll(not os.path.exists(P + ".bak"), "erste Fassung: noch keine .bak")
sicher.json_schreiben(P, {"a": 2, "ü": "ä"}, einrueckung=1)
soll(sicher.json_lesen(P + ".bak") == {"a": 1}, "vorige Fassung bleibt als .bak")
with open(P, encoding="utf-8") as f:
    soll("ä" in f.read(), "Umlaute bleiben lesbar (ensure_ascii=False)")
with open(P, "w") as f:
    f.write('{"a": 3, "b"')                               # Strom weg mitten im Schreiben
soll(sicher.json_lesen(P, {}) == {"a": 1}, "halbe Datei → letzte gute .bak")
with open(P, "w") as f:
    pass                                                 # leere Datei
soll(sicher.json_lesen(P, {}) == {"a": 1}, "leere Datei → letzte gute .bak")
sicher.json_schreiben(P, {"a": 4})
soll(sicher.json_lesen(P + ".bak") == {"a": 1}, "kaputte Fassung wird nicht zur .bak")
os.remove(P)
soll(sicher.json_lesen(P, "weg") == "weg", "absichtlich gelöscht → Vorgabe, nicht die .bak")
soll(not [n for n in os.listdir(T) if n.endswith(".neu")], "keine Zwischendateien liegen gelassen")

G = os.path.join(T, "konto.json")
sicher.json_schreiben(G, {"geheim": 1}, rechte=0o600)
sicher.json_schreiben(G, {"geheim": 2})
soll(os.stat(G).st_mode & 0o777 == 0o600, "Rechte der alten Datei bleiben (geheim bleibt 0600)")
soll(os.stat(G + ".bak").st_mode & 0o777 == 0o600, ".bak einer geheimen Datei ist ebenfalls 0600")

# --- Sperre: viele Prozesse ändern gleichzeitig – keine Änderung geht verloren -----------------------
Z = os.path.join(T, "zaehler.json")
sicher.json_schreiben(Z, {"n": 0})


def zaehlen(_):
    for _i in range(25):
        sicher.json_aendern(Z, lambda d: dict(d, n=d["n"] + 1), {"n": 0}, zeitgrenze=10)


with multiprocessing.Pool(4) as pool:
    pool.map(zaehlen, range(4))
soll(sicher.json_lesen(Z)["n"] == 100, f"4 Prozesse × 25 Änderungen = 100 (ist {sicher.json_lesen(Z)['n']})")

# Sperre hängt: nach der Zeitgrenze wird trotzdem geschrieben (nie hängen)
import fcntl  # noqa: E402
fd = os.open(Z + ".sperre", os.O_RDWR)
fcntl.flock(fd, fcntl.LOCK_EX)
t0 = time.monotonic()
sicher.json_aendern(Z, lambda d: dict(d, n=-1), {}, zeitgrenze=0.3)
dauer = time.monotonic() - t0
fcntl.flock(fd, fcntl.LOCK_UN)
os.close(fd)
soll(dauer < 2 and sicher.json_lesen(Z)["n"] == -1, f"belegte Sperre: nach der Zeitgrenze trotzdem gespeichert ({dauer:.2f} s)")

# --- Mixxx-DB ------------------------------------------------------------------------------------
DB = os.path.join(T, "mixxxdb.sqlite")
c = sqlite3.connect(DB)
c.execute("CREATE TABLE library (id INTEGER PRIMARY KEY, title TEXT)")
c.execute("INSERT INTO library (title) VALUES ('Lied')")
c.commit()
c.close()
con = sicher.db_verbinden(DB)
soll(con.execute("SELECT COUNT(*) FROM library").fetchone()[0] == 1, "lesen geht")
try:
    con.execute("INSERT INTO library (title) VALUES ('x')")
    soll(False, "lesende Verbindung darf nicht schreiben")
except sqlite3.OperationalError:
    soll(True, "lesende Verbindung ist wirklich nur lesend")
con.close()
try:
    sicher.db_verbinden(DB, schreiben=True, mixxx_pruefen=lambda: True)
    soll(False, "Mixxx läuft → Schreiben verweigert")
except sicher.MixxxLaeuft as e:
    soll("DJ-Pult" in str(e), "Mixxx läuft → Schreiben verweigert (mit Klartext)")
con = sicher.db_verbinden(DB, schreiben=True, mixxx_pruefen=lambda: False)
con.execute("INSERT INTO library (title) VALUES ('neu')")
con.commit()
con.close()
soll(True, "Mixxx läuft nicht → schreiben geht")
halter = sqlite3.connect(DB, timeout=1)
halter.execute("BEGIN EXCLUSIVE")
t0 = time.monotonic()
try:
    con = sicher.db_verbinden(DB, zeitgrenze=0.5)
    con.execute("SELECT COUNT(*) FROM library").fetchone()
    soll(False, "gesperrte Bibliothek → Fehler statt Hänger")
except sqlite3.OperationalError:
    soll(time.monotonic() - t0 < 3, f"gesperrte Bibliothek → Fehler nach der Zeitgrenze ({time.monotonic() - t0:.2f} s)")
halter.rollback()
halter.close()

# umask lesen, ohne sie umzustellen (sonst gälte kurz umask 0 für alle Fäden des Prozesses)
_alt = os.umask(0o027)
_gesehen = []
_echt_umask = os.umask


def _zaehl_umask(m):
    _gesehen.append(m)
    return _echt_umask(m)


os.umask = _zaehl_umask
try:
    soll(sicher._umask() == 0o027, "umask richtig gelesen")
    soll(not _gesehen or os.path.exists("/proc/self/status") is False, "umask gelesen, ohne sie umzustellen")
finally:
    os.umask = _echt_umask
    os.umask(_alt)

print("ALLES GUT" if not probleme else f"{probleme} PROBLEM(E)")
sys.exit(1 if probleme else 0)
