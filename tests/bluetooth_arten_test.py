#!/usr/bin/env python3
"""zyngemeinsam.bluetooth mit Attrappen (bluetoothctl mit PIN-Dialog, bluealsa, bluealsa-cli, aplay, Brücke):
jede Empfänger-Art, Koppeln ohne PIN / mit 0000 / 1234, Telefonprofil zuerst → A2DP erzwingen, vertrauen,
Codec-Aushandlung (bookworm: SBC/LDAC, neuere Fassung mit aptX/FastStream), bluez-alsa-Optionen, Rückstufung bei
Unterlauf, Neuverbinden mit Abstand, zuletzt benutztes Gerät, USB-Sender, Verzögerung, Lautstärke."""
import json
import os
import sys
import tempfile
import time

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zg-bt-")
Z = os.path.join(T, "welt.json")            # Zustand aller Attrappen
LOG = os.path.join(T, "aufrufe.log")


def datei(name, text):
    p = os.path.join(T, name)
    with open(p, "w") as f:
        f.write(text)
    os.chmod(p, 0o755)
    return p


A2DP = "0000110b-0000-1000-8000-00805f9b34fb"
geraete = {
    "AA:00:00:00:00:01": {"name": "Sony WH-1000XM4", "icon": "audio-headphones", "klasse": "0x240404", "codecs": ["SBC", "AAC", "LDAC"],
                          "avrcp": True},
    "AA:00:00:00:00:02": {"name": "Galaxy Buds2", "icon": "audio-headset", "klasse": "0x240404", "codecs": ["SBC", "AAC"],
                          "telefon_zuerst": True},
    "AA:00:00:00:00:03": {"name": "JBL Flip 5", "icon": "audio-card", "klasse": "0x240414", "codecs": ["SBC"]},
    "AA:00:00:00:00:04": {"name": "VW Radio", "icon": "audio-card", "klasse": "0x240420", "codecs": ["SBC", "AAC"], "pin": "1234"},
    "AA:00:00:00:00:05": {"name": "Mpow BH044 Receiver", "icon": "audio-card", "klasse": "0x240404", "codecs": ["SBC", "APTX"],
                          "pin": "0000"},
    "AA:00:00:00:00:06": {"name": "WiiM Pro", "icon": "audio-card", "klasse": "0x24042c", "codecs": ["SBC", "AAC", "LDAC"]},
    "AA:00:00:00:00:07": {"name": "Tastatur", "icon": "input-keyboard", "klasse": "0x000540", "codecs": [], "koppelbar": False},
}
for g in geraete.values():
    g.update(da=True, gekoppelt=False, verbunden=False, vertraut=False, profil="", codec="SBC", an=True)
json.dump({"g": geraete, "alsa": ["SBC", "LDAC"]}, open(Z, "w"))

CTL = datei("bluetoothctl", f'''#!/usr/bin/env python3
import json, sys
Z = {Z!r}
open({LOG!r}, "a").write("ctl " + " ".join(sys.argv[1:]) + "\\n")
w = json.load(open(Z)); d = w["g"]
def schreib(): json.dump(w, open(Z, "w"))
def koppeln(m, pin=None):
    g = d[m]
    if g.get("koppelbar", True) is False: return False
    if g.get("pin") and g["pin"] != pin: return False
    g["gekoppelt"] = True; schreib(); return True
a = [x for x in sys.argv[1:] if not x.startswith("--") and x not in ("NoInputNoOutput",)]
if not a:                                   # Dialog (PIN)
    for z in sys.stdin:
        t = z.split()
        if t[:1] == ["pair"]:
            m = t[1]
            if d[m].get("pin"):
                print("[agent] Enter PIN code: ", flush=True)
                pin = sys.stdin.readline().strip()
                print("Pairing successful" if koppeln(m, pin) else "Failed to pair: org.bluez.Error.AuthenticationFailed", flush=True)
            else:
                print("Pairing successful" if koppeln(m) else "Failed to pair", flush=True)
        if t[:1] == ["quit"]: break
    sys.exit(0)
if a[0] == "devices":
    for m, g in d.items():
        if g["da"]: print("Device", m, g["name"])
elif a[0] == "info":
    g = d.get(a[1])
    if not g: sys.exit(1)
    print("Device", a[1]); print("\\tName:", g["name"]); print("\\tIcon:", g["icon"]); print("\\tClass:", g["klasse"])
    for k, n in (("gekoppelt", "Paired"), ("verbunden", "Connected"), ("vertraut", "Trusted")):
        print(f"\\t{{n}}:", "yes" if g[k] else "no")
    if g["codecs"]: print("\\tUUID: Audio Sink                (0000110b-0000-1000-8000-00805f9b34fb)")
    print("\\tUUID: Handsfree                 (0000111e-0000-1000-8000-00805f9b34fb)")
    if g.get("avrcp"): print("\\tUUID: A/V Remote Control        (0000110e-0000-1000-8000-00805f9b34fb)")
elif a[0] == "pair":
    koppeln(a[1])
elif a[0] == "trust":
    d[a[1]]["vertraut"] = True; schreib()
elif a[0] == "connect":
    g = d[a[1]]
    if g["gekoppelt"] and g["an"]:
        g["verbunden"] = True
        g["profil"] = "a2dp" if (len(a) > 2 and a[2] == "0000110b-0000-1000-8000-00805f9b34fb") or not g.get("telefon_zuerst") else "hfp"
    schreib()
elif a[0] == "disconnect":
    d[a[1]]["verbunden"] = False; d[a[1]]["profil"] = ""; schreib()
elif a[0] == "remove":
    d[a[1]]["gekoppelt"] = False; schreib()
''')
CLI = datei("bluealsa-cli", f'''#!/usr/bin/env python3
import json, sys
Z = {Z!r}
open({LOG!r}, "a").write("cli " + " ".join(sys.argv[1:]) + "\\n")
w = json.load(open(Z)); d = w["g"]
def mac(p): return p.split("dev_")[1].split("/")[0].replace("_", ":")
a = sys.argv[1:]
if a[0] == "list-pcms":
    for m, g in d.items():
        if g["verbunden"] and g["profil"] == "a2dp":
            print(f"/org/bluealsa/hci0/dev_{{m.replace(':', '_')}}/a2dpsrc/sink")
elif a[0] == "info":
    g = d[mac(a[1])]
    print("Device:", g["name"]); print("Sequence: 0"); print("Transport: A2DP-source")
    print("Selected codec:", g["codec"])
    print("Available codecs:", " ".join(c for c in g["codecs"] if c in w["alsa"]))
    print("Delay: %.1f ms" % ({{"SBC": 150, "LDAC": 230, "APTX": 110, "FASTSTREAM": 50}}.get(g["codec"], 160)))
    print("SoftVolume:", "false" if g.get("avrcp") else "true")
    print("Volume: L: %d R: %d" % (g.get("vol", 127), g.get("vol", 127)))
elif a[0] == "codec":
    g = d[mac(a[1])]
    if a[2] not in g["codecs"] or a[2] not in w["alsa"]: sys.exit(1)
    g["codec"] = a[2]; json.dump(w, open(Z, "w"))
elif a[0] == "volume":
    d[mac(a[1])]["vol"] = int(a[2]); json.dump(w, open(Z, "w"))
''')
ALSA = datei("bluealsa", '''#!/bin/sh
cat <<'H'
Usage:
  bluealsa -p PROFILE [OPTION]...
  -p, --profile=NAME      enable BT profile
  -c, --codec=NAME        enable BT audio codec
  --sbc-quality=MODE      set SBC encoder quality mode
  --a2dp-volume           native volume control by default
  --ldac-abr              use LDAC adaptive bit rate
  --ldac-quality=MODE     set LDAC encoder quality mode

Available BT profiles:
  - a2dp-source   Advanced Audio Source (SBC, LDAC)

Available BT audio codecs:
  a2dp-source: SBC, LDAC
  a2dp-sink: SBC
  hfp-*: CVSD
H
''')
SC = datei("systemctl", f"#!/bin/sh\necho \"systemctl $*\" >> {LOG}\n")
ASOUND = os.path.join(T, "asound")
for nr in (2, 3):
    os.makedirs(os.path.join(ASOUND, f"card{nr}"))
    open(os.path.join(ASOUND, f"card{nr}", "usbid"), "w").write("0a12:0001\n")
APLAY = datei("aplay", '''#!/bin/sh
cat <<'A'
**** List of PLAYBACK Hardware Devices ****
card 0: vc4hdmi0 [vc4-hdmi-0], device 0: MAI PCM i2s-hifi-0 [MAI PCM i2s-hifi-0]
card 1: sndrpihifiberry [snd_rpi_hifiberry_dacplusadc], device 0: HiFiBerry DAC+ADC HiFi [HiFiBerry DAC+ADC HiFi]
card 2: Dongle [aptX LL USB Bluetooth Transmitter], device 0: USB Audio [USB Audio]
card 3: Device [USB Audio Device], device 0: USB Audio [USB Audio]
A
''')
BRUECKE_LOG = os.path.join(T, "bruecke.log")
FLAG = os.path.join(T, "unterlauf")
BRUECKE = datei("zita-j2a", f'''#!/usr/bin/env python3
import os, sys, time
open({BRUECKE_LOG!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
while True:
    if os.path.exists({FLAG!r}):
        print("Detected excessive timing errors, waiting 10 seconds.", file=sys.stderr, flush=True)
        print("xrun", file=sys.stderr, flush=True)
    time.sleep(0.05)
''')
JACK = datei("jack_lsp", "#!/bin/sh\nexit 0\n")
DROPIN = os.path.join(T, "bluealsa.service.d", "zynsimple.conf")
os.environ.update(ZS_BT_CTL=CTL, ZS_BT_ALSA_CLI=CLI, ZS_BT_ALSA_BIN=ALSA, ZS_BT_APLAY=APLAY, ZS_BT_ASOUND=ASOUND, ZS_SYSTEMCTL=SC,
                  ZS_BT_BRUECKE=BRUECKE, ZS_BT_DROPIN=DROPIN, ZS_BT_JACK_LSP=JACK, ZS_BT_KONF=os.path.join(T, "bt.json"),
                  ZS_BT_STAND=os.path.join(T, "stand.json"))
sys.path.insert(0, os.path.join(WURZEL, "gemeinsam"))
from zyngemeinsam import bluetooth as bt  # noqa: E402

bt.einschalten = lambda: None
fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


def welt():
    return json.load(open(Z))


def welt_setzen(fn):
    w = welt()
    fn(w)
    json.dump(w, open(Z, "w"))


def aufrufe():
    try:
        return open(LOG).read()
    except OSError:
        return ""


# ---- Empfänger-Arten ----
st = bt.stand()
arten = {g["name"]: g["art"] for g in st["geraete"]}
pruef("Kopfhörer", arten.get("Sony WH-1000XM4") == "kopfhoerer", arten)
pruef("True-Wireless-Ohrhörer", arten.get("Galaxy Buds2") == "ohrhoerer", arten)
pruef("Lautsprecher", arten.get("JBL Flip 5") == "lautsprecher", arten)
pruef("Autoradio", arten.get("VW Radio") == "auto", arten)
pruef("Bluetooth-Empfänger (Adapter)", arten.get("Mpow BH044 Receiver") == "empfaenger", arten)
pruef("Soundbar / Streamer (WiiM)", arten.get("WiiM Pro") == "soundbar", arten)
pruef("kein Audio (Tastatur)", arten.get("Tastatur") == "anderes", arten)
pruef("USB-Sender erkannt (nur der mit Bluetooth im Namen, nicht die USB-Soundkarte)",
      [g["mac"] for g in st["geraete"] if g.get("usb")] == ["usb:Dongle"] and arten.get("aptX LL USB Bluetooth Transmitter") == "usb", arten)
pruef("Symbole je Art", {g["art"]: g["symbol"] for g in st["geraete"]}.get("auto") == "🚗")
pruef("Hinweis: nie für die Bühne", "Bühne" in st["hinweis"])

# ---- bluez-alsa-Optionen (Debian bookworm 4.0.0: SBC + LDAC) ----
args, codecs = bt.alsa_optionen()
pruef("bluez-alsa: nur A2DP, LDAC an, SBC-XQ, Lautstärke am Gerät", args[:2] == ["-p", "a2dp-source"] and "--codec=LDAC" in args
      and "--sbc-quality=xq" in args and "--a2dp-volume" in args and "--ldac-abr" in args and codecs == ["SBC", "LDAC"], args)
pruef("erstes Einstellen meldet die Codecs", bt.alsa_einstellen() == "bluez-alsa eingestellt: SBC, LDAC")
pruef("Drop-in geschrieben und Dienst neu gestartet", "ExecStart=" + ALSA in open(DROPIN).read()
      and "systemctl restart bluealsa.service" in aufrufe(), aufrufe()[-300:])
pruef("zweimal: nichts geändert", bt.alsa_einstellen().startswith("bluez-alsa ist schon eingestellt"))

# ---- Koppeln: Just Works, PIN 0000, PIN 1234; Telefonprofil zuerst → A2DP ----
r = bt.befehl(["verbinden", "AA:00:00:00:00:01"])
pruef("Kopfhörer ohne PIN verbunden", r.get("ok") and "Kopfhörer" in r["text"], r)
pruef("… und vertraut (verbindet sich von selbst wieder)", welt()["g"]["AA:00:00:00:00:01"]["vertraut"])
r = bt.befehl(["verbinden", "AA:00:00:00:00:05"])
pruef("Empfänger mit PIN 0000", r.get("ok") and welt()["g"]["AA:00:00:00:00:05"]["gekoppelt"], r)
r = bt.befehl(["verbinden", "AA:00:00:00:00:04"])
pruef("Autoradio mit PIN 1234 (0000 vorher abgelehnt)", r.get("ok") and welt()["g"]["AA:00:00:00:00:04"]["gekoppelt"], r)
r = bt.befehl(["verbinden", "AA:00:00:00:00:07"])
pruef("nicht koppelbar → verständlich, mit den versuchten PINs", "0000 und 1234" in r.get("fehler", ""), r)
r = bt.befehl(["verbinden", "AA:00:00:00:00:02"])
pruef("Ohrhörer mit Telefonprofil zuerst → A2DP erzwungen", r.get("ok") and welt()["g"]["AA:00:00:00:00:02"]["profil"] == "a2dp", r)
pruef("… gezielt mit der A2DP-Kennung verbunden", f"connect AA:00:00:00:00:02 {bt.A2DP_SINK}" in aufrufe())

# ---- Codec-Aushandlung ----
welt_setzen(lambda w: w["g"]["AA:00:00:00:00:01"].update(codec="SBC"))
c = bt.codec_aushandeln("AA:00:00:00:00:01", "sicher")
pruef("bookworm, sicher: LDAC (AAC kann bluez-alsa dort nicht)", c["codec"] == "LDAC" and c["gewechselt"], c)
c = bt.codec_aushandeln("AA:00:00:00:00:01", "knapp")
pruef("bookworm, knapp: SBC (weniger Verzögerung als LDAC)", c["codec"] == "SBC", c)
welt_setzen(lambda w: w.update(alsa=["SBC", "APTX", "APTX-HD", "LDAC", "FASTSTREAM"]))
welt_setzen(lambda w: w["g"]["AA:00:00:00:00:05"].update(codecs=["SBC", "APTX", "FASTSTREAM"], verbunden=True, profil="a2dp"))
c = bt.codec_aushandeln("AA:00:00:00:00:05", "sicher")
pruef("neueres bluez-alsa, sicher: aptX vor FastStream", c["codec"] == "APTX", c)
c = bt.codec_aushandeln("AA:00:00:00:00:05", "knapp")
pruef("neueres bluez-alsa, knapp: FastStream", c["codec"] == "FASTSTREAM", c)
pruef("Reihenfolge ohne Gerät: aptX LL zuerst", bt.bester_codec(["SBC", "aptX-LL", "LDAC"]) == "aptX-LL")
welt_setzen(lambda w: w.update(alsa=["SBC", "LDAC"]))

# ---- Verzögerung ----
pruef("Verzögerung „sicher“ + LDAC: Puffer 64 ms + Gerät", bt.verzoegerung("sicher", "LDAC") == 64 + 250 + 10)
pruef("Text: zum Mitspielen zu langsam", bt.verzoegerung_text(140) == "ca. 140 ms – zum Anhören gut, zum Mitspielen zu langsam")
pruef("gemeldete Verzögerung von bluez-alsa geht vor", bt.verzoegerung("knapp", "SBC", 150.0) == 11 + 150 + 10)

# ---- Lautstärke ----
bt.konf_setzen(ziel="AA:00:00:00:00:01", name="Sony WH-1000XM4", an=True)
r = bt.befehl(["lautstaerke", "50"])
pruef("Lautstärke am Gerät (AVRCP)", r.get("ok") and "AVRCP" in r["text"] and welt()["g"]["AA:00:00:00:00:01"]["vol"] == 64, r)
r = bt.befehl(["leiser"])
pruef("relativ: leiser", r.get("ok") and "40 %" in r["text"], r)

# ---- Dienst: Brücke, Rückstufung bei Unterlauf, Neuverbinden, zuletzt benutzt ----
uhr = [1000.0]
d = bt.Dienst(uhr=lambda: uhr[0])
bt.spiegeln = lambda ans=None: (0, 0)
bt.befehl(["latenz", "knapp"])
s = d.schritt()
time.sleep(0.3)
pruef("Brücke läuft mit kleinen Puffern („knapp“: 256 × 2)", s["bruecke"] and "-p 256 -n 2" in open(BRUECKE_LOG).read(), open(BRUECKE_LOG).read())
pruef("Stand: Codec und Verzögerung", s["codec"] and "ms" in s["verzoegerung_text"], s)
uhr[0] += 20
open(FLAG, "w").close()
time.sleep(0.6)
os.remove(FLAG)
s = d.schritt()
pruef("Unterläufe in „knapp“ → eine Stufe sicherer, gemeldet", s["stufe"] == "mittel" and "sicherer" in s["meldung"], s)
s = d.schritt()
time.sleep(0.2)
pruef("Brücke sauber neu aufgebaut mit 512 × 2", "-p 512 -n 2" in open(BRUECKE_LOG).read().splitlines()[-1], open(BRUECKE_LOG).read())
pruef("Wahl bleibt „knapp“, Stufe gemerkt", bt.konf()["latenz"] == "knapp" and bt.konf()["stufe_ist"] == "mittel")
bt.befehl(["latenz", "sicher"])
pruef("Latenz neu gewählt → Stufe zurückgesetzt", not bt.konf().get("stufe_ist"))
# Abriss: Gerät aus → Brücke weg, Neuverbinden mit Abstand (alle anderen Geräte sind aus)
welt_setzen(lambda w: [g.update(verbunden=False, an=False) for g in w["g"].values()])
vorher = aufrufe().count("connect AA:00:00:00:00:01")
s = d.schritt()
pruef("Abriss: Brücke abgebaut, Versuch gemacht, Meldung", not s["bruecke"] and d.proz is None and "nicht erreichbar" in s["meldung"]
      and aufrufe().count("connect AA:00:00:00:00:01") > vorher, s)
n = aufrufe().count("connect AA:00:00:00:00:01")
uhr[0] += 5
d.schritt()
pruef("vor Ablauf der Pause: kein neuer Versuch (nie dauernd funken)", aufrufe().count("connect AA:00:00:00:00:01") == n)
welt_setzen(lambda w: [g.update(an=True) for g in w["g"].values()])
uhr[0] += 31
s = d.schritt()
pruef("nach der Pause: wieder verbunden, Brücke wieder da", s["verbunden"] and s["bruecke"], s)
# zuletzt benutzt: Kopfhörer weg, die WiiM (früher benutzt) hat sich selbst verbunden
z = dict(bt.konf()["zuletzt"])
z["AA:00:00:00:00:06"] = time.time() - 3600         # vor einer Stunde benutzt
z["AA:00:00:00:00:03"] = time.time() - 7200         # vor zwei Stunden (auch da – aber älter)
bt.konf_setzen(zuletzt=z)
welt_setzen(lambda w: w["g"]["AA:00:00:00:00:03"].update(gekoppelt=True, verbunden=True, profil="a2dp"))
welt_setzen(lambda w: (w["g"]["AA:00:00:00:00:01"].update(verbunden=False, an=False),
                       w["g"]["AA:00:00:00:00:06"].update(gekoppelt=True, verbunden=True, profil="a2dp")))
uhr[0] += 400
d.schritt()
pruef("zuletzt benutztes Gerät, das da ist, wird übernommen", bt.konf()["ziel"] == "AA:00:00:00:00:06", bt.konf())
# USB-Sender
r = bt.befehl(["verbinden", "usb:Dongle"])
s = d.schritt()
time.sleep(0.2)
pruef("USB-Sender als Ziel: Brücke an die USB-Karte", r.get("ok") and s["bruecke"]
      and "-d hw:CARD=Dongle,DEV=0" in open(BRUECKE_LOG).read().splitlines()[-1], (r, open(BRUECKE_LOG).read()[-200:]))
d.bruecke_stoppen("Testende")
pruef("Brücke am Ende sauber weg", d.proz is None)

print("Bluetooth-Arten-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
