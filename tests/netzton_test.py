#!/usr/bin/env python3
"""Netz-Lautsprecher (zyngemeinsam.netzton) und Bluetooth-Doktor-Bausteine – ohne echten WiiM, ohne Funkchip:
ein nachgebauter WiiM (HTTP-API) im Test, der Strom-Server mit einem Testton statt ALSA, BlueZ-Einstellungen in einer
Testdatei, Funkchip-Adresse aus einem nachgebauten Gerätebaum."""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zs-netz-")
befehle = []


class WiiM(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        k = urllib.parse.parse_qs(u.query).get("command", [""])[0]
        befehle.append(k)
        if k == "getStatusEx":
            d = {"DeviceName": "WiiM Amp-1A2B", "uuid": "FF970016A6FE22C1ABCDEF12", "project": "WiiM_Amp"}
        elif k == "getPlayerStatus":
            d = {"status": "stop", "vol": "30", "mode": "10"}
        else:
            d = "OK"
        roh = (json.dumps(d) if isinstance(d, dict) else d).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)


srv = ThreadingHTTPServer(("127.0.0.1", 0), WiiM)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(ZS_NETZ_HTTPS="0", ZS_NETZ_GERAET_PORT=str(srv.server_port), ZS_BT_KONF=os.path.join(T, "bt.json"),
                  ZS_BT_STAND=os.path.join(T, "stand.json"), ZS_BT_CTL=os.path.join(T, "kein-bluetoothctl"))
sys.path.insert(0, os.path.join(HIER, "gemeinsam"))
from zyngemeinsam import bluetooth as bt  # noqa: E402
from zyngemeinsam import netzton as nt  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


# ---- WiiM-API ----
i = nt.geraet_info("127.0.0.1")
pruef("WiiM erkannt (Name, Kennung)", i and i["name"] == "WiiM Amp-1A2B" and i["uuid"] == "c1abcdef12".rjust(10, "0")[-12:] or
      (i and len(i["uuid"]) == 12), i)
pruef("Nur Heimnetz: fremde Adresse wird abgelehnt", nt.heimnetz("192.168.0.247") and not nt.heimnetz("8.8.8.8")
      and not nt.heimnetz("192.168.0.1;rm"))
try:
    nt.befehl("8.8.8.8", "getStatusEx")
    pruef("fremde Adresse abgelehnt", False)
except nt.Fehler:
    pruef("fremde Adresse abgelehnt", True)
url = nt.abspielen("127.0.0.1")
pruef("Abspielen schickt die Strom-Adresse", befehle[-1] == "setPlayerCmd:play:" + url and url.endswith(":8095/zynthian.mp3"), befehle[-1:])
pruef("Lautstärke vom Gerät gelesen und gesetzt", nt.lautstaerke("127.0.0.1", schritt=10) == 40 and befehle[-1] == "setPlayerCmd:vol:40")
t0 = time.monotonic()
nt.kopplungs_modus("127.0.0.1")
pruef("Kopplungs-Modus: erst WLAN, dann Bluetooth", befehle[-2:] == ["setPlayerCmd:switchmode:wifi", "setPlayerCmd:switchmode:bluetooth"]
      and time.monotonic() - t0 >= 1.4, befehle[-2:])

# ---- Strom-Server mit Testton (ffmpeg statt ALSA) ----
if shutil.which("ffmpeg"):
    os.environ["ZS_NETZ_QUELLE"] = "-re -f lavfi -i sine=frequency=440:sample_rate=48000"
    threading.Thread(target=nt.server, args=(18095,), daemon=True).start()
    time.sleep(1.5)
    with urllib.request.urlopen("http://127.0.0.1:18095/zynthian.mp3", timeout=10) as r:
        typ = r.headers.get("Content-Type")
        daten = r.read(20000)
    pruef("Strom: MP3 kommt beim Hörer an", typ == "audio/mpeg" and len(daten) >= 20000 and
          (daten[:3] == b"ID3" or (daten[0] == 0xFF and daten[1] & 0xE0 == 0xE0)), (typ, daten[:4]))
    try:
        urllib.request.urlopen("http://127.0.0.1:18095/anders", timeout=5)
        pruef("Strom: andere Pfade gibt es nicht", False)
    except urllib.error.HTTPError as e:
        pruef("Strom: andere Pfade gibt es nicht", e.code == 404)
else:
    print("(ffmpeg fehlt – Strom-Test übersprungen)")

# ---- in der Bluetooth-Geräteliste ----
bt.netz_merken([dict(i, ip="127.0.0.1")])
g = [x for x in bt.geraete(mit_usb=False) if x.get("netz")]
pruef("Netz-Lautsprecher steht in der Geräteliste (📶, gekoppelt, Audio)", len(g) == 1 and g[0]["symbol"] == "📶"
      and g[0]["mac"] == "wlan:" + i["uuid"] and g[0]["audio"], g)
pruef("Kennung wird als Adresse akzeptiert", bt._mac("WLAN:" + i["uuid"].upper()) == "wlan:" + i["uuid"])
r = bt.befehl(["verbinden", g[0]["mac"]])
k = bt.konf()
pruef("Verbinden übers WLAN: Ziel gemerkt, Musik an", r.get("ok") and k["ziel"] == g[0]["mac"] and k["an"], r)
s = bt.stand(mit_geraeten=False)
pruef("Stand nennt WLAN-Verzögerung", "WLAN" in s.get("verzoegerung_text", "") and "MP3" in s.get("codec", ""), s)
r = bt.befehl(["lautstaerke", "55"])
pruef("Lautstärke am Netz-Lautsprecher", r.get("ok") and befehle[-1] == "setPlayerCmd:vol:55", r)
r = bt.befehl(["trennen"])
pruef("Trennen stoppt den Netz-Lautsprecher", r.get("ok") and befehle[-1] == "setPlayerCmd:stop" and not bt.konf()["an"], r)
r = bt.befehl(["vergessen", g[0]["mac"]])
pruef("Vergessen nimmt ihn aus der Liste", r.get("ok") and not bt.konf().get("netz"), bt.konf())

# ---- Doktor-Bausteine ----
mc = os.path.join(T, "main.conf")
with open(mc, "w") as f:
    f.write("[General]\n# Name = BlueZ\nControllerMode = le\n#FastConnectable = false\n\n[Policy]\n#AutoEnable=false\n")
neu, was = bt.main_conf_einstellen(mc)
inhalt = open(mc).read()
pruef("main.conf: LE-only wird zu dual, schnelles Verbinden, Just Works, AutoEnable", neu and "ControllerMode = dual" in inhalt
      and "FastConnectable = true" in inhalt and "JustWorksRepairing = always" in inhalt and "AutoEnable = true" in inhalt
      and "ControllerMode = le" not in inhalt, inhalt)
pruef("main.conf: Sicherung der alten Fassung", os.path.exists(mc + ".vor-zynsimple"))
pruef("main.conf: zweiter Lauf ändert nichts", bt.main_conf_einstellen(mc) == (False, []))
with open(mc, "w") as f:
    f.write("[General]\nName = Wohnzimmer-Synth\n")
bt.main_conf_einstellen(mc)
pruef("main.conf: eigener Name bleibt", "Name = Wohnzimmer-Synth" in open(mc).read() and "Name = Zynthian" not in open(mc).read())

dt = os.path.join(T, "dt", "soc", "serial@7e201000", "bluetooth")
os.makedirs(dt)
with open(os.path.join(dt, "local-bd-address"), "wb") as f:
    f.write(bytes([0xAC, 0x1F, 0x00, 0xC0, 0x45, 0x43]))           # Platzhalter rückwärts: 43:45:C0:00:1F:AC
os.environ["ZS_BT_DT"] = os.path.join(T, "dt")
pruef("Gerätebaum: Platzhalter-Adresse zählt nicht", bt.dt_adresse() is None)
with open(os.path.join(dt, "local-bd-address"), "wb") as f:
    f.write(bytes([0x56, 0x34, 0x12, 0x67, 0xCF, 0x2C]))
pruef("Gerätebaum: echte Adresse (rückwärts gespeichert) wird gelesen", bt.dt_adresse() == "2C:CF:67:12:34:56", bt.dt_adresse())
os.environ["ZS_BT_SYS"] = os.path.join(T, "keine-chips")
bt.SYS_BT = os.environ["ZS_BT_SYS"]
pruef("ohne Funkchip: keine Chips", bt.funkchips() == [])

if fehler:
    print(f"{fehler} Fehler")
    sys.exit(1)
print("Netzton-Test: alles in Ordnung")
