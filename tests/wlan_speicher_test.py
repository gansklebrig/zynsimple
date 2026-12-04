#!/usr/bin/env python3
"""Test WLAN-Speicher: Netze werden gesichert, nach einem geleerten NetworkManager wieder eingetragen,
nie wegen „fehlt gerade“ aus der Sicherung gelöscht, und Passwörter bleiben nur für root lesbar."""
import os
import stat
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
tmp = tempfile.mkdtemp(prefix="wlansp-")
ETC = os.path.join(tmp, "etc")
RUN = os.path.join(tmp, "run")
SP = os.path.join(tmp, "daten", "wlan-speicher")
os.makedirs(ETC)
os.makedirs(RUN)
aufrufe = os.path.join(tmp, "nmcli-aufrufe")
nm = os.path.join(tmp, "nmcli")
with open(nm, "w") as f:
    f.write(f'#!/bin/sh\necho "$@" >> {aufrufe}\n')
os.chmod(nm, 0o755)
os.environ.update(ZS_DATEN=os.path.join(tmp, "daten"), ZS_WLAN_SPEICHER=SP, ZS_NM_VERBINDUNGEN=ETC + ":" + RUN,
                  ZS_NMCLI=nm)
sys.path.insert(0, os.path.join(WURZEL, "dj"))
import wlan_speicher as ws  # noqa: E402

fehler = []


def pruefe(bed, text):
    print(("OK   " if bed else "FEHL ") + text)
    if not bed:
        fehler.append(text)


def netz(ordner, datei, uuid, ssid, psk="geheim123", modus="infrastructure", art="wifi"):
    with open(os.path.join(ordner, datei), "w") as f:
        f.write(f"[connection]\nid={ssid}\nuuid={uuid}\ntype={art}\n\n[wifi]\nmode={modus}\nssid={ssid}\n\n"
                f"[wifi-security]\nkey-mgmt=wpa-psk\npsk={psk}\n")


U1, U2, U3, U4 = ("11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222",
                  "33333333-3333-3333-3333-333333333333", "44444444-4444-4444-4444-444444444444")
netz(ETC, "Zuhause.nmconnection", U1, "Zuhause")
netz(ETC, "Proberaum.nmconnection", U2, "Proberaum", psk="band2026!")
netz(RUN, "Handy.nmconnection", U3, "Handy-Hotspot")                     # nur flüchtig in /run
netz(ETC, "zynthian-ap.nmconnection", U4, "zynthian", modus="ap")        # eigener Hotspot – nicht sichern
with open(os.path.join(ETC, "kabel.nmconnection"), "w") as f:
    f.write("[connection]\nid=Kabel\nuuid=55555555-5555-5555-5555-555555555555\ntype=ethernet\n")

pruefe(ws.sichern() == 3, "3 WLAN-Netze gesichert (ohne eigenen Hotspot und Kabel)")
pruefe(ws.sichern() == 0, "nochmal sichern ohne Änderung schreibt nichts")
st = os.stat(os.path.join(SP, U2 + ".nmconnection"))
pruefe(stat.S_IMODE(st.st_mode) == 0o600, "gesicherte Datei nur für den Besitzer lesbar (0600)")
pruefe(stat.S_IMODE(os.stat(SP).st_mode) == 0o700, "Speicher-Ordner 0700")
log = open(os.path.join(SP, "wlan-speicher.log")).read()
pruefe("band2026" not in log and "geheim" not in log, "Passwörter stehen nie im Protokoll")

# Update/Neustart leert die Liste
for d in (ETC, RUN):
    for n in os.listdir(d):
        os.remove(os.path.join(d, n))
pruefe(ws.sichern() == 0 and len(ws.gesicherte()) == 3, "leere Liste löscht nichts aus der Sicherung")
z = ws.zurueckspielen()
pruefe(sorted(z) == ["Handy-Hotspot", "Proberaum", "Zuhause"], f"alle 3 zurückgespielt ({z})")
pruefe(len(os.listdir(ETC)) == 3, "dauerhaft nach /etc geschrieben (auch das vorher nur flüchtige Netz)")
pruefe(any("band2026!" in open(os.path.join(ETC, n)).read() for n in os.listdir(ETC)), "Passwort ist wieder da")
pruefe(all(stat.S_IMODE(os.stat(os.path.join(ETC, n)).st_mode) == 0o600 for n in os.listdir(ETC)),
       "zurückgespielte Dateien 0600 (sonst lädt der NetworkManager sie nicht)")
pruefe("connection reload" in open(aufrufe).read(), "NetworkManager liest neu ein")
pruefe(ws.zurueckspielen() == [], "zweites Zurückspielen: nichts fehlt mehr")

# Netz mit gleichem Namen, aber neuer Kennung (z. B. am Zynthian neu eingetragen) → nicht doppelt
for n in os.listdir(ETC):
    os.remove(os.path.join(ETC, n))
netz(ETC, "Zuhause.nmconnection", "66666666-6666-6666-6666-666666666666", "Zuhause", psk="neuespw99")
z = ws.zurueckspielen(neu_einlesen=False)
pruefe("Zuhause" not in z and len(z) == 2, "gleicher Netzname schon da → nicht doppelt eintragen")

# bewusst löschen
pruefe(ws.vergessen(ssid="Proberaum") == 1, "vergessen nimmt das Netz aus dem Speicher")
pruefe(all(a["ssid"] != "Proberaum" for a, _ in ws.gesicherte().values()), "Proberaum ist nicht mehr gesichert")
pruefe(ws.stand()["anzahl"] == len(ws.gesicherte()), "stand() zählt richtig")

# Kaputte Datei stört nicht, Befehlszeile bricht nie ab
with open(os.path.join(ETC, "kaputt.nmconnection"), "w") as f:
    f.write("[[[ kein ini")
r = subprocess.run([sys.executable, os.path.join(WURZEL, "dj", "wlan_speicher.py"), "zurueckspielen"],
                   capture_output=True, text=True, timeout=20)
pruefe(r.returncode == 0, "Befehl zurueckspielen endet sauber trotz kaputter Datei")
r = subprocess.run([sys.executable, os.path.join(WURZEL, "dj", "wlan_speicher.py"), "sichern"],
                   capture_output=True, text=True, timeout=20, env=dict(os.environ, ZS_WLAN_SPEICHER="/proc/gibtsnicht/x"))
pruefe(r.returncode == 0, "nicht beschreibbarer Speicher → trotzdem Rückgabe 0 (hält keine Installation auf)")

print("\n" + ("ALLES OK" if not fehler else f"{len(fehler)} FEHLER"))
sys.exit(1 if fehler else 0)
