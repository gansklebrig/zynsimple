#!/usr/bin/env python3
"""zyngemeinsam – Paket in beiden Python-Welten (install.sh in einen Testordner, zwei venvs: „System-Python“ und
„Zynthian-venv“), Einstellungen (atomar, .bak, Migration), Kanäle (Übernahme aus zynsimple.json, Menüzeilen, Spiegel),
Tasten (BACK lang, Notausgang, LEDs ohne Blau), Update (Laden/Prüfen/Installieren mit Attrappe, Fortsetzen, Aufräumen),
Update-Sperre, Bühnen-Check, Bluetooth-Attrappe über zyngemeinsam, DIN-Thru nutzt die zentrale Baudrate,
Beispiel-App ohne Bildschirm."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zg-test-")
os.environ.update(ZG_DATEN=T, ZG_MIDI_JSON=os.path.join(T, "midi.json"), ZS_JSON=os.path.join(T, "zynsimple.json"),
                  ZG_UPDATESPERRE=os.path.join(T, "sperre.json"), ZS_AUFTRITT=os.path.join(T, "auftritt-modus"),
                  ZG_MIDI_STAND=os.path.join(T, "stand.json"), ZG_MIDI_SOCK=os.path.join(T, "v.sock"),
                  ZG_BOOT_KONFIG=os.path.join(T, "config.txt"), ZG_OHNE_SYSTEMD="1")
sys.path.insert(0, os.path.join(WURZEL, "gemeinsam"))
import zyngemeinsam  # noqa: E402
from zyngemeinsam import buehne, einstellungen, kanaele, midi, tasten, update  # noqa: E402
import zyngemeinsam.auftritt as _au_vorerst  # noqa: E402
_au_vorerst.ABGESCHALTET = False     # prüft das Verhalten, wenn er wieder an geht (vorerst abgeschaltet)

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    fehler += 0 if ok else 1


# ---------------------------------------------------------------------------------------------------------
# 1) beide Python-Welten: install.sh legt das Paket systemweit ab und je eine .pth in beide site-packages
# ---------------------------------------------------------------------------------------------------------
quelle = os.path.join(T, "quelle")
os.makedirs(quelle)
for n in ("zynsimple", "dj", "gemeinsam"):
    shutil.copytree(os.path.join(WURZEL, n), os.path.join(quelle, n), ignore=shutil.ignore_patterns("__pycache__"))
for n in ("zynsimple_boot.py", "install.sh", "uninstall.sh", "ANLEITUNG.md", "VERSION"):
    shutil.copy(os.path.join(WURZEL, n), quelle)
welten = {}
for w in ("system", "zynthian"):
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", os.path.join(T, w)], check=True)
    py = os.path.join(T, w, "bin", "python3")
    welten[w] = (py, subprocess.run([py, "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                                    capture_output=True, text=True).stdout.strip())
ZIEL = os.path.join(T, "usr-local-lib", "zyngemeinsam")
env = dict(os.environ, ZS_DIR=os.path.join(T, "ziel"), PYTHON=welten["zynthian"][0], ZS_NO_RESTART="1", ZS_OHNE_SYSTEM="1",
           ZS_RF_OHNE_SYSTEM="1", ZG_ZIEL=ZIEL, ZG_PTH_ZIELE=welten["system"][1], ZS_AUFTRITT=os.path.join(T, "au"))
env.pop("PYTHONPATH", None)
r = subprocess.run(["bash", os.path.join(quelle, "install.sh")], env=env, capture_output=True, text=True, timeout=300)
pruef("install.sh läuft durch", r.returncode == 0 and "Fertig!" in r.stdout, r.stdout[-1500:] + r.stderr[-800:])
pruef("Paket liegt systemweit mit VERSION", os.path.isfile(os.path.join(ZIEL, "zyngemeinsam", "VERSION")))
for w, (py, site) in welten.items():
    pruef(f".pth in {w}", os.path.isfile(os.path.join(site, "zyngemeinsam.pth")))
    r2 = subprocess.run([py, "-c", "import zyngemeinsam, zyngemeinsam.midi, zyngemeinsam.bluetooth, zyngemeinsam.update, "
                         "zyngemeinsam.tasten, zyngemeinsam.buehne, zyngemeinsam.midiweg, zyngemeinsam.zustand, zyngemeinsam.auftritt, "
                         "zyngemeinsam.netz, zyngemeinsam.netz_lan, zyngemeinsam.zg_laden; "
                         "assert zyngemeinsam.tasten.grund_karte()['PLAY'][0] == 'Start/Stop'; print(zyngemeinsam.API_VERSION, zyngemeinsam.version(), "
                         "zyngemeinsam.HIER)"], capture_output=True, text=True, cwd="/", env={"PATH": "/usr/bin:/bin"})
    pruef(f"import zyngemeinsam in {w}-Python (ohne PYTHONPATH)", r2.returncode == 0 and r2.stdout.startswith("2 ")
          and ZIEL in r2.stdout, r2.stdout + r2.stderr)
pruef("Version = ZynSimple-Version", open(os.path.join(ZIEL, "zyngemeinsam", "VERSION")).read().strip()
      == open(os.path.join(WURZEL, "VERSION")).read().strip())
r = subprocess.run(["bash", os.path.join(quelle, "install.sh")], env=env, capture_output=True, text=True, timeout=300)
pruef("zweimal installieren: keine .neu/.alt-Reste", r.returncode == 0 and sorted(os.listdir(ZIEL)) == ["zyngemeinsam"],
      os.listdir(ZIEL))
pruef("gemeinsam/ liegt auch im ZynSimple-Ordner (Rückfall-Pfad)", os.path.isdir(os.path.join(T, "ziel", "gemeinsam", "zyngemeinsam")))
r = subprocess.run([welten["system"][0], os.path.join(T, "ziel", "dj", "bluetooth.py"), "stand"], capture_output=True, text=True,
                   env={"PATH": "/usr/bin:/bin", "ZS_BT_CTL": "/nicht/da", "ZS_BT_KONF": os.path.join(T, "bt.json"),
                        "ZS_BT_STAND": os.path.join(T, "bts.json")})
pruef("dj/bluetooth.py (Weiterleitung) antwortet mit einer Zeile JSON", r.returncode == 0 and json.loads(r.stdout).get("da") is False,
      r.stdout + r.stderr)

# ---------------------------------------------------------------------------------------------------------
# 2) Einstellungen
# ---------------------------------------------------------------------------------------------------------
p = os.path.join(T, "app", "einstellungen.json")
e = einstellungen.Einstellungen(p, {"led_hell": 1.0, "kanal": "stabil"}, migration={"alte_hell": "led_hell"})
pruef("Standardwert ohne Datei", e.get("led_hell") == 1.0)
e.setzen(led_hell=0.5)
e.setzen(kanal="test")
pruef("setzen speichert sofort", einstellungen.lesen(p)["led_hell"] == 0.5 and os.path.exists(p + ".bak"))
open(p, "w").write('{"led_hell": 0.')
pruef("halbe Datei → letzte gute .bak", einstellungen.Einstellungen(p, {}).get("led_hell") == 0.5)
json.dump({"alte_hell": 0.3}, open(p, "w"))
pruef("Migration alter Schlüssel", einstellungen.Einstellungen(p, {"led_hell": 1}, migration={"alte_hell": "led_hell"}).get("led_hell") == 0.3)

# ---------------------------------------------------------------------------------------------------------
# 3) Kanäle
# ---------------------------------------------------------------------------------------------------------
json.dump({"thru_kanal_ein": 1, "thru_kanal_aus": 5, "din_thru": True, "pin": ""}, open(os.environ["ZS_JSON"], "w"))
d = kanaele.laden()
pruef("Übernahme aus zynsimple.json", (d["thru_kanal_ein"], d["thru_kanal_aus"]) == (1, 5) and not d["midi_verteiler"], d)
z = kanaele.zeilen(mit_verteiler=True, quellen=["din"])
pruef("Menüzeilen fertig (Thru, rein, raus, Eingang, Verteiler)", [x["schluessel"] for x in z] ==
      ["din_thru", "thru_kanal_ein", "thru_kanal_aus", "eingang:din", "midi_verteiler"] and z[2]["wert"] == "Kanal 5", z)
pruef("weiter: Kanal raus 5 → 6", kanaele.weiter("thru_kanal_aus") == "Kanal 6")
pruef("weiter rückwärts: 6 → 5", kanaele.weiter("thru_kanal_aus", -1) == "Kanal 5")
kanaele.speichern(thru_kanal_aus=16)
pruef("16 → wie gekommen", kanaele.weiter("thru_kanal_aus") == "wie gekommen")
pruef("Spiegel in zynsimple.json (DJ-Pult/Mischpult lesen dort)", json.load(open(os.environ["ZS_JSON"]))["thru_kanal_aus"] == 0
      and json.load(open(os.environ["ZS_JSON"]))["pin"] == "")
kanaele.eingang_setzen("din", 3)
pruef("Eingang je Quelle", kanaele.eingang("din") == 3 and kanaele.wert_text("eingang:din") == "Kanal 3")
kanaele.speichern(thru_regeln=[{"von": "usb:beatstep-pro", "nach": "din", "kanal_raus": 2}], din_thru=False)
pruef("Thru-Regeln: DIN aus, USB-Regel bleibt", kanaele.thru_regeln() == [{"von": "usb:beatstep-pro", "nach": "din", "kanal_rein": 0,
                                                                         "kanal_raus": 2, "takt": False}], kanaele.thru_regeln())
kanaele.speichern(din_thru=True, thru_regeln=[])

# ---------------------------------------------------------------------------------------------------------
# 4) Tasten und LEDs
# ---------------------------------------------------------------------------------------------------------
gesendet, notaus = [], []
aw = tasten.Auswerter(gesendet.append, notaus=lambda: notaus.append(1))
BACK = 13 + 3
aw.schalter(BACK, 0, 100.0)
aw.schalter(BACK, -1, 103.1)
aw.schalter(BACK, -1, 110.2)
aw.schalter(BACK, 1, 111.0)
pruef("BACK: gedrückt, BACK_LANG nach 3 s, los", gesendet[0].startswith("T BACK 1") and "T BACK_LANG 1" in gesendet
      and gesendet[-1].startswith("T BACK 0"), gesendet)
pruef("BACK 10 s = Notausgang (einmal)", notaus == [1])
pruef("niemals Blau", tasten.ohne_blau((0, 0, 255)) == (0, 0, 0) and tasten.ohne_blau(tasten.VIOLETT) == tasten.VIOLETT
      and tasten.ohne_blau((40, 40, 200)) == (40, 40, 40))
import socket  # noqa: E402
led_pfad = os.path.join(T, "led.sock")
ls = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
ls.bind(led_pfad)
ls.setblocking(False)
li = tasten.Licht(led_pfad, hell=0.5)
msgs = []


def abholen():
    while True:
        try:
            msgs.append(ls.recv(4096).decode())
        except BlockingIOError:
            break


li.gebuendelt = True                 # alles in einer Meldung (der gemeinsame Tasten-Helfer versteht das)
n1 = li.karte({"PLAY": ("Start", tasten.GRUEN), "STOP": ("Stopp", tasten.ROT)})
abholen()
n2 = li.karte({"PLAY": ("Start", tasten.GRUEN), "STOP": ("Stopp", tasten.ROT)})
n3 = li.karte({"PLAY": ("Start", tasten.GOLD), "STOP": ("Stopp", tasten.ROT)})
abholen()
msgs = [z for m in msgs for z in m.split("\n")]
pruef("Licht: erst alle 20, dann nichts, dann nur die Änderung", (n1, n2, n3) == (20, 0, 1), (n1, n2, n3))
pruef("Licht: Helligkeit skaliert", "L PLAY 0 70 20" in msgs and msgs[-1] == "L PLAY 75 50 10", msgs[-3:])
lh = tasten.Leds.__new__(tasten.Leds)
lh.stand = {n: (0, 0, 0) for n in tasten.LED_NR}
lh.verarbeiten("L F1 0 0 200")
pruef("Tasten-Helfer lässt kein Blau auf die LEDs", lh.stand["F1"] == (0, 0, 0))
lh.verarbeiten("L F2 150 100 20\nL F3 0 140 40")
pruef("Tasten-Helfer versteht gebündelte Meldungen", lh.stand["F2"] == (150, 100, 20) and lh.stand["F3"] == (0, 140, 40))

# ---------------------------------------------------------------------------------------------------------
# 5) Update-Kern mit Attrappe (file://, install.sh-Attrappe), Sperre
# ---------------------------------------------------------------------------------------------------------
hier = os.path.join(T, "meineapp")
daten = os.path.join(T, "meineapp-daten")
os.makedirs(hier)
open(os.path.join(hier, "VERSION"), "w").write("1.0\n")
app = update.App("meineapp", "x/y", hier, daten, "meineapp.py", platz_mb=1)
zipp = os.path.join(T, "neu.zip")
with zipfile.ZipFile(zipp, "w") as z:
    z.writestr("y-main/VERSION", "1.1\n")
    z.writestr("y-main/meineapp.py", "print('hallo')\n")
    z.writestr("y-main/install.sh", f"echo 'SCHRITT 1/2 Kopiere'\necho 1.1 > '{hier}/VERSION'\necho 'SCHRITT 2/2 Fertig'\n"
                                    "echo 'Fertig! Version 1.1 ist installiert.'\n")
u = update.Updater(app)
pfad = u.laden("1.1", url="file://" + zipp)
pruef("Laden: ZIP geprüft und benannt", os.path.basename(pfad) == "meineapp-1.1.zip" and not os.path.exists(pfad + ".teil"))
open(os.path.join(app.cache, "x.zip.teil"), "w").write("halb")
open(os.path.join(app.cache, "kaputt.zip"), "w").write("kein zip")
b = update.bestand(app, "1.1", apt=False)
pruef("Bestand: fertige ZIP = Installation fortsetzen", b["bereit"] and b["bereit"][1] == "1.1", b)
pruef("Bestand: .teil und Kaputtes können weg", sorted(g for _, _, g in b["weg"]) == ["abgebrochener Download", "beschädigte Datei"], b["weg"])
update.aufraeumen(b["weg"])
pruef("Aufräumen löscht genau das", sorted(os.listdir(app.cache)) == ["meineapp-1.1.zip"], os.listdir(app.cache))
u.installieren(pfad)
pruef("Installieren: install.sh-Attrappe, SCHRITT-Zeilen, Fertig", u.stand["fertig"] and update.installiert(app) == "1.1"
      and not os.path.exists(pfad), u.stand)
boese = os.path.join(T, "boese.zip")
with zipfile.ZipFile(boese, "w") as z:
    z.writestr("../y-main/VERSION", "9")
    z.writestr("y-main/meineapp.py", "")
    z.writestr("y-main/install.sh", "")
pruef("böse ZIP (..) wird abgelehnt", update.zip_version(app, boese) is None)
bis = buehne.updates_sperren(stunden=1)
g, text = buehne.updates_gesperrt()
pruef("Update-Sperre: gilt, mit Uhrzeit", g and text.startswith("Updates gesperrt bis"), text)
pruef("Sperre: pruefen fragt GitHub gar nicht", update.pruefen(app)["gesperrt"].startswith("Updates gesperrt"))
pruef("Sperre: Updater startet nicht", update.Updater(app).starten("1.2") is False)
json.dump({"bis": time.time() - 5}, open(os.environ["ZG_UPDATESPERRE"], "w"))
pruef("abgelaufene Sperre räumt sich weg", buehne.updates_gesperrt() == (False, "") and not os.path.exists(os.environ["ZG_UPDATESPERRE"]))
open(os.environ["ZS_AUFTRITT"], "w").close()
pruef("Auftritts-Modus sperrt Updates", buehne.updates_gesperrt() == (True, "Auftritts-Modus ist an"))
os.remove(os.environ["ZS_AUFTRITT"])

# ---------------------------------------------------------------------------------------------------------
# 6) Bühnen-Check mit einem Stand des Verteilers
# ---------------------------------------------------------------------------------------------------------
pruef("ohne Verteiler: nichts gekommen", not buehne.midi_von("din") and buehne.clock_da() is None)
jetzt = time.time()
json.dump({"zeit": jetzt, "din": "direkt", "din_offen": True, "baud": "31250 Baud (termios2)", "baud_ok": True, "apps": [],
           "quellen": {"din": {"zuletzt": jetzt - 2, "noten": jetzt - 2, "clock": 0, "bpm": 0},
                       "usb:tr-8s": {"zuletzt": jetzt - 50, "noten": 0, "clock": jetzt - 0.1, "bpm": 123.4}}},
          open(os.environ["ZG_MIDI_STAND"], "w"))
pruef("midi_von(din, 10 s)", buehne.midi_von("din", 10) and buehne.noten_von("din", 10) and not buehne.midi_von("din", 1))
pruef("midi_von(usb:*)", buehne.midi_von("usb:*", 60) and not buehne.midi_von("usb:*", 10))
pruef("clock_da → TR-8S mit Tempo", buehne.clock_da() == ("usb:tr-8s", 123.4))
c = {n: (z, s) for z, n, s in buehne.check(("din",))}
pruef("Check: Verteiler, DIN-Geschwindigkeit, MIDI, Takt", c["MIDI-Verteiler"][0] == "✓" and c["DIN-Geschwindigkeit"][0] == "✓"
      and c["MIDI von din"][0] == "✓" and "123 BPM" in c["Takt"][1], c)
os.remove(os.environ["ZG_MIDI_STAND"])
open(os.environ["ZG_BOOT_KONFIG"], "w").write("# ohne\n")
c = {n: (z, s) for z, n, s in buehne.check(("din",))}
pruef("Check ohne Verteiler: sagt, wie die DIN-Geschwindigkeit sein muss", "31250" in c["DIN-Geschwindigkeit"][1], c)
pruef("Testnote ohne Verteiler: False statt ins Leere", buehne.testnote("din") is False)

# ---------------------------------------------------------------------------------------------------------
# 7) DIN-Thru im DJ-Pult nutzt die zentrale Geschwindigkeit
# ---------------------------------------------------------------------------------------------------------
sys.path.insert(0, os.path.join(WURZEL, "dj"))
import din_thru  # noqa: E402
m_, s_ = os.openpty()
meld = []
pruef("DJ-Thru: ohne Overlay echte 31250 (termios2)", din_thru.baud_einstellen(s_, os.ttyname(s_), meld.append) == "31250 Baud (termios2)")
open(os.environ["ZG_BOOT_KONFIG"], "w").write("dtoverlay=midi-uart0\n")
pruef("DJ-Thru: mit Overlay 38400", "Overlay" in din_thru.baud_einstellen(s_, os.ttyname(s_), meld.append))
midi.baud_31250, alt = (lambda fd: False), midi.baud_31250
open(os.environ["ZG_BOOT_KONFIG"], "w").write("# ohne\n")
din_thru.baud_einstellen(s_, os.ttyname(s_), meld.append)
midi.baud_31250 = alt
pruef("DJ-Thru: geht 31250 nicht, steht das laut im Protokoll", meld and "FALSCH" in meld[-1], meld)

# ---------------------------------------------------------------------------------------------------------
# 8) Bluetooth über die Bibliothek (Attrappe) und Beispiel-App
# ---------------------------------------------------------------------------------------------------------
ctl = os.path.join(T, "bluetoothctl")
open(ctl, "w").write("#!/bin/sh\n[ \"$1\" = devices ] && echo 'Device AA:BB:CC:00:00:01 Anlage'\n"
                     "[ \"$1\" = info ] && printf 'Device x\\n\\tName: Anlage\\n\\tIcon: audio-card\\n\\tPaired: yes\\n'\nexit 0\n")
os.chmod(ctl, 0o755)
os.environ.update(ZS_BT_CTL=ctl, ZS_BT_KONF=os.path.join(T, "bt.json"), ZS_BT_STAND=os.path.join(T, "bts.json"),
                  PYTHONPATH=os.path.join(WURZEL, "gemeinsam"))
erg = []
t = __import__("zyngemeinsam.bluetooth", fromlist=["x"]).im_hintergrund(erg.append, "stand")
pruef("Bluetooth im Hintergrund: kehrt sofort zurück", t.is_alive() or erg)
t.join(30)
pruef("Bluetooth-Attrappe: Gerät erkannt", erg and [g["name"] for g in erg[0].get("geraete", [])] == ["Anlage"], erg)
r = subprocess.run([sys.executable, os.path.join(WURZEL, "gemeinsam", "beispiel_app.py"), "--headless", "1.5"], capture_output=True,
                   text=True, timeout=30, env=dict(os.environ, BSP_UI_SOCK=os.path.join(T, "bsp-ui.sock"),
                                                   BSP_LED_SOCK=os.path.join(T, "bsp-led.sock"), BSP_OHNE_NETZ="1"))
pruef("Beispiel-App läuft ohne Bildschirm", r.returncode == 0 and "gemeinsame Bibliothek: ja" in r.stdout, r.stdout + r.stderr[-1500:])
allein = os.path.join(T, "allein")
os.makedirs(allein)
shutil.copy(os.path.join(WURZEL, "gemeinsam", "beispiel_app.py"), allein)
r = subprocess.run([sys.executable, "-S", os.path.join(allein, "beispiel_app.py"), "--headless", "0.5"],
                   capture_output=True, text=True, timeout=30, env={"PATH": "/usr/bin:/bin", "BSP_UI_SOCK": os.path.join(T, "b2.sock")},
                   cwd="/")
pruef("Beispiel-App ohne Bibliothek: eigener Weg", r.returncode == 0 and "nein (eigener Weg)" in r.stdout, r.stdout + r.stderr[-800:])
pruef("API-Version 2 (abwärtskompatibel zu 1)", zyngemeinsam.API_VERSION == 2 and zyngemeinsam.passt(1) and zyngemeinsam.passt(2)
      and not zyngemeinsam.passt(3))

print("zyngemeinsam-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
