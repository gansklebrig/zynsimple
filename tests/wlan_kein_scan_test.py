#!/usr/bin/env python3
"""Regel: Solange eine Verbindung besteht (WLAN oder LAN), sucht und verbindet ZynSimple NIE von selbst – nur von Hand
(↻ Suchen, Netz antippen) oder ohne Verbindung. Eine nmcli-Attrappe zählt Suchen („dev wifi list“, rescan) und
Verbinden („con up“, „dev connect“).

Aufruf (im Repo): python3 tests/wlan_kein_scan_test.py   → Rückgabe 1, wenn etwas schiefging"""
import os
import re
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
T = tempfile.mkdtemp()
os.environ.setdefault("ZS_WLAN_SPEICHER", os.path.join(T, "wlan-speicher"))
os.environ.setdefault("ZS_DATEN", T)
os.makedirs(os.path.join(T, "sys-net"))
os.environ["ZS_SYS_NET"] = os.path.join(T, "sys-net")          # kein echtes /sys: kein LAN-Kabel
os.environ["ZS_LAN_STAND"] = os.path.join(T, "lan.json")
sys.path[:0] = [os.path.join(REPO, "dj"), HIER]
import wlan  # noqa: E402
from nmcli_attrappe import NmAttrappe  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  ({info})"))
    fehler += 0 if ok else 1


def suchen(nm):
    return [a for a in nm.aufrufe if ("wifi" in a and "list" in a) or "rescan" in a]


def verbinden(nm):
    return [a for a in nm.aufrufe if ("con" in a and "up" in a) or a[:2] == ("dev", "connect")]


def warten(v, s=5.0):
    t0 = time.monotonic()
    while v.beschaeftigt() and time.monotonic() - t0 < s:
        time.sleep(0.02)


nm = NmAttrappe()                     # WLAN „Heim“ verbunden
wlan._nm = nm
wlan.da = lambda: True
wlan.PROC_WIRELESS = os.path.join(T, "wireless")
open(wlan.PROC_WIRELESS, "w").write("a\nb\n wlan0: 0000   49.  -60.  -256  0 0 0 0 0 0\n")

# verbunden, Seiten zu: Menüzeile/Stand alle 15 s, Zentrale fragt den Stand ab, Gesundheits-Prüfung
v = wlan.Verwalter()
for _ in range(5):
    v.auffrischen(nur_wenn_alt=False)
    warten(v)
st = wlan.verbindung()
z = wlan.stand(False)
pruef("verbunden + Seiten zu: 0 Suchen, 0 Verbinden", not suchen(nm) and not verbinden(nm), (suchen(nm), verbinden(nm)))
pruef("Signal trotzdem da (aus /proc/net/wireless)", st["wlan"]["signal"] == 70 and "70 %" in wlan.kurz_text(st),
      st)
pruef("Zentrale-Stand ohne Suche: Netze aus den Profilen", z["netze"] and z["naehe"] == [])

# verbunden, WLAN-Seite öffnen (Mischpult/DJ-Pult): keine Suche von selbst
v.suchen_wenn_getrennt()
warten(v)
pruef("verbunden + WLAN-Seite geöffnet: keine Suche", not suchen(nm) and not verbinden(nm), suchen(nm))
# von Hand: ↻ Suchen
v.suchen()
warten(v)
pruef("↻ Suchen von Hand: genau eine Suche", len(suchen(nm)) == 1 and v.naehe, suchen(nm))

# nur LAN verbunden (WLAN getrennt): ebenfalls keine Suche von selbst
nm.aufrufe.clear()
nm.aktiv = None
nm.eth = {"geraet": "eth0", "zustand": "connected", "profil": "LAN"}
v2 = wlan.Verwalter()
v2.suchen_wenn_getrennt()
warten(v2)
pruef("nur LAN verbunden + WLAN-Seite geöffnet: keine Suche", not suchen(nm) and not verbinden(nm), suchen(nm))

# gar keine Verbindung: dann darf die Seite beim Öffnen suchen (nach Verbindungsabbruch)
nm.aufrufe.clear()
nm.eth = {"geraet": "eth0", "zustand": "unavailable", "profil": ""}
v3 = wlan.Verwalter()
v3.suchen_wenn_getrennt()
warten(v3)
pruef("keine Verbindung: Seite öffnen sucht (einmal), verbindet nicht", len(suchen(nm)) == 1 and not verbinden(nm), nm.aufrufe)

# Quelltext: Seiten und Zentrale suchen beim Öffnen nur über suchen_wenn_getrennt / auf Knopfdruck
q_seite = open(os.path.join(REPO, "zynsimple", "wlan_seite.py"), encoding="utf-8").read()
q_dj = open(os.path.join(REPO, "dj", "wlan_dj.py"), encoding="utf-8").read()
pruef("Mischpult/DJ-Pult: beim Öffnen nur suchen_wenn_getrennt()",
      "suchen_wenn_getrennt()" in q_seite and "suchen_wenn_getrennt()" in q_dj)
html = open(os.path.join(REPO, "dj", "www", "zentrale.html"), encoding="utf-8").read()
mit_suche = re.findall(r"wlanLaden\(true\)", html)
pruef("Zentrale: Suche nur auf Knopfdruck (↻), keine Abfrage im Takt",
      len(mit_suche) == 1 and "#wl-suchen\").onclick = () => wlanLaden(true)" in html
      and not re.search(r"setInterval\([^)]*wlan", html))
wache = open(os.path.join(REPO, "dj", "zynsimple-wache.sh"), encoding="utf-8").read()
fern = open(os.path.join(REPO, "dj", "fern.py"), encoding="utf-8").read()
ges = open(os.path.join(REPO, "dj", "gesundheit.py"), encoding="utf-8").read()
pruef("Wache, Fernzugriff, Gesundheit: kein „wifi list“/rescan/„con up“",
      not any(re.search(r"wifi list|rescan|con(nection)? up|wifi connect", t) for t in (wache, fern, ges)))

print("\nWLAN-ohne-Suche-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
