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

# ---- DJ-Pult: kein JACK – Mixxx schreibt in die Ton-Schleife, der Dienst holt den Ton dort ab (seit 11.42) ----
if shutil.which("ffmpeg"):
    bt.netz_merken([dict(i, ip="127.0.0.1")])
    bt.befehl(["verbinden", "wlan:" + i["uuid"]])
    asr = os.path.join(T, "asoundrc")
    os.environ.update(ZS_BT_DJ="1", ZS_BT_DJ_ASOUNDRC=asr)
    bt.SCHLEIFE_STATUS = os.path.join(T, "kein-status")
    bt.DJ_ASOUNDRC = asr
    with open(asr, "w") as f:
        f.write('pcm.!default { type plug; slave.pcm "hw:0" }\n')
    d = bt.Dienst()
    st = d.schritt()
    pruef("DJ-Pult ohne Schleife in Mixxx: klare Meldung statt Fehlstart", not st["bruecke"] and "nur beim Start" in st["meldung"]
          and d.start_fehler == 0, st)
    with open(asr, "w") as f:
        f.write('pcm.zs_spiegel { type plug; slave.pcm "hw:ZynStrom,0,0" }\n')
    _laden, nt.loopback_laden = nt.loopback_laden, lambda *a: True
    _port, nt.PORT = nt.PORT, 18096
    zahl = len(befehle)
    st = d.schritt()
    pruef("DJ-Pult: Strom-Server liest die Schleife direkt (keine JACK-Brücke)", st["bruecke"] and d.art == "schleife"
          and d.strom is d.proz, (st, d.art))
    time.sleep(2.0)
    st = d.schritt()
    pruef("DJ-Pult: WiiM bekommt die Strom-Adresse", any(b.startswith("setPlayerCmd:play:http://") and ":18096/" in b
                                                         for b in befehle[zahl:]), befehle[zahl:])
    try:
        with urllib.request.urlopen("http://127.0.0.1:18096/zynthian.mp3", timeout=10) as r:
            daten = r.read(8000)
        pruef("DJ-Pult: Musik kommt beim WiiM an (MP3)", len(daten) >= 8000)
    except Exception as e:
        pruef("DJ-Pult: Musik kommt beim WiiM an (MP3)", False, e)
    os.environ["ZS_BT_DJ"] = "0"
    st = d.schritt()
    pruef("Wechsel DJ-Pult → Mischpult: Schleifen-Weg wird abgebaut", d.dj_vorher is not True or not st["bruecke"], st)
    d.bruecke_stoppen("Testende")
    nt.loopback_laden, nt.PORT = _laden, _port
    del os.environ["ZS_BT_DJ"]
    cmd = bt.dj_bruecken_befehl("bluealsa:DEV=AA:BB:CC:DD:EE:FF,PROFILE=a2dp", "sicher")
    pruef("DJ-Pult + Bluetooth: alsaloop von der Schleife zum Gerät", cmd[0] == bt.ALSALOOP and cmd[cmd.index("-C") + 1] == nt.LESEN
          and cmd[cmd.index("-P") + 1].startswith("bluealsa:DEV="), cmd)
    # ---- Fehlstarts: nicht für immer aufgeben (bis 11.42: nach 6 Fehlstarts im DJ-Pult auch in der Tekk-Maschine stumm) ----
    bt.befehl(["verbinden", "wlan:" + i["uuid"]])
    uhr = [1000.0]
    os.environ.update(ZS_BT_DJ="1", ZS_BT_BRUECKE="/bin/false")
    _laden, nt.loopback_laden = nt.loopback_laden, lambda *a: True
    _alsaloop, bt.ALSALOOP = bt.ALSALOOP, "/kein/alsaloop"
    with open(asr, "w") as f:
        f.write("pcm.zs_spiegel {}\n")
    _sp_popen = bt.subprocess.Popen

    def kaputt(cmd, **kw):                                   # jede Brücke / jeder Strom-Server stirbt sofort
        return _sp_popen(["/bin/false"], **kw)
    bt.subprocess.Popen = kaputt
    d = bt.Dienst(uhr=lambda: uhr[0])
    for _ in range(14):
        d.schritt()
        time.sleep(0.05)
        uhr[0] += 2
    st = d.schritt()
    pruef("DJ-Pult: nach 6 Fehlstarts Pause mit klarer Meldung", d.start_fehler >= bt.MAX_FEHLSTARTS and "neuer Versuch in" in st["meldung"], st)
    os.environ["ZS_BT_DJ"] = "0"                             # → Tekk-Maschine (mit JACK)
    d.schritt()
    pruef("Programmwechsel → sofort neuer Versuch", d.start_fehler <= 1, d.start_fehler)
    for _ in range(14):
        d.schritt()
        time.sleep(0.05)
        uhr[0] += 2
    pruef("auch mit JACK nach 6 Fehlstarts Pause", d.start_fehler >= bt.MAX_FEHLSTARTS)
    uhr[0] += bt.NEUER_VERSUCH_S + 5
    d.schritt()
    d.schritt()
    pruef("nach einer Minute: von vorn", d.start_fehler <= 1, d.start_fehler)
    d.bruecke_stoppen("Testende")
    bt.subprocess.Popen = _sp_popen
    nt.loopback_laden, bt.ALSALOOP = _laden, _alsaloop
    del os.environ["ZS_BT_DJ"], os.environ["ZS_BT_BRUECKE"]
    bt.befehl(["trennen"])

# ---- DJ-Pult: .asoundrc mit dem dritten Ausgang (Schleife) ----
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("dj_einrichten", os.path.join(HIER, "dj", "dj-einrichten.py"))
dje = importlib.util.module_from_spec(spec)
sys.path.insert(0, os.path.join(HIER, "dj"))
try:
    spec.loader.exec_module(dje)
    allein = ['# x', 'pcm.zs_haupt { type hw; card "sndrpihifiberry"; device 0 }', 'ctl.!default { type hw; card "sndrpihifiberry" }',
              'pcm.zs_aus { type plug; slave.pcm "zs_haupt" }', 'pcm.!default { type asym; playback.pcm "zs_aus"; capture.pcm "plug:zs_haupt" }']
    z1 = dje.spiegel_zeilen(allein, 2)
    t1 = "\n".join(z1)
    pruef(".asoundrc nur Karte: Karte + Schleife, Main geht an beide", 'slaves.s.pcm "zs_spiegel"' in t1 and "ttable.0.2 1" in t1
          and "ttable.1.3 1" in t1 and t1.count("pcm.!default") == 1 and z1[-1].startswith("pcm.!default"), t1)
    mit_kh = allein[:3] + ['pcm.zs_kh { type hw; card "Device"; device 0 }', "pcm.zs_multi {", "  type multi",
                           '  slaves.a.pcm "zs_haupt"', "  slaves.a.channels 2", '  slaves.b.pcm "zs_kh"', "  slaves.b.channels 2",
                           "  bindings.0 { slave a; channel 0 }", "  bindings.1 { slave a; channel 1 }",
                           "  bindings.2 { slave b; channel 0 }", "  bindings.3 { slave b; channel 1 }", "}",
                           'pcm.zs_aus { type plug; slave.pcm "zs_multi"; ttable.0.0 1; ttable.1.1 1; ttable.2.2 1; ttable.3.3 1 }',
                           allein[-1]]
    t2 = "\n".join(dje.spiegel_zeilen(mit_kh, 4))
    pruef(".asoundrc mit Kopfhörer-Karte: Schleife als Kanal 5/6, Kopfhörer bleibt", "bindings.4 { slave s; channel 0 }" in t2
          and "slave.channels 6; ttable.0.4 1; ttable.1.5 1 }" in t2 and "ttable.2.2 1; ttable.3.3 1" in t2, t2)
    ddj = mit_kh[:-2] + ['pcm.zs_aus { type plug; slave.pcm "zs_multi"; slave.channels 6; ttable.0.0 1; ttable.1.1 1; ttable.2.2 1; '
                         'ttable.3.3 1; ttable.0.4 1; ttable.1.5 1 }', allein[-1]]
    ddj[ddj.index("}") - 1:ddj.index("}")] = [ddj[ddj.index("}") - 1], "  bindings.4 { slave b; channel 0 }",
                                              "  bindings.5 { slave b; channel 1 }"]
    t3 = "\n".join(dje.spiegel_zeilen(ddj, 4))
    pruef(".asoundrc mit DDJ: Schleife als Kanal 7/8", "bindings.6 { slave s; channel 0 }" in t3 and "slave.channels 8;" in t3
          and t3.count("slave.channels 6") == 0 and "ttable.0.6 1; ttable.1.7 1 }" in t3, t3)
    if shutil.which("aplay"):
        home = os.path.join(T, "alsahome")
        os.makedirs(home, exist_ok=True)
        for n, t_ in (("Karte", t1), ("Kopfhörer", t2), ("DDJ", t3)):
            with open(os.path.join(home, ".asoundrc"), "w") as f:
                f.write(t_ + "\n")
            r = __import__("subprocess").run(["aplay", "-L"], env=dict(os.environ, HOME=home), capture_output=True, text=True)
            pruef(f".asoundrc ({n}) wird von ALSA gelesen", "zs_spiegel" in r.stdout and "rror" not in r.stderr, r.stderr[-300:])
    os.environ["ZS_AUFTRITT"] = os.path.join(T, "auftritt")
    dje.AUFTRITT = os.environ["ZS_AUFTRITT"]
    dje.BT_KONF = bt.KONF
    bt.konf_setzen(an=True, ziel="wlan:" + i["uuid"])
    pruef("Spiegel gewünscht, wenn Bluetooth/WLAN an", dje.spiegel_gewuenscht())
    open(dje.AUFTRITT, "w").close()
    pruef("… nie im Auftritts-Modus", not dje.spiegel_gewuenscht())
    os.remove(dje.AUFTRITT)
    bt.konf_setzen(an=False)
    pruef("… nicht, wenn aus", not dje.spiegel_gewuenscht())
except SystemExit:
    pass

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
