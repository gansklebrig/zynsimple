#!/usr/bin/env python3
"""Prüft dj/bluetooth.py mit einer bluetoothctl-Attrappe: Geräte lesen, koppeln/verbinden, trennen, vergessen,
Fehlermeldungen – und das Spiegeln der JACK-Anschlüsse auf die Bluetooth-Brücke."""
import json
import os
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zs-bt-")
ZUSTAND = os.path.join(T, "geraete.json")
ATTRAPPE = os.path.join(T, "bluetoothctl")
with open(ATTRAPPE, "w") as f:
    f.write(f'''#!/usr/bin/env python3
import json, sys
Z = {ZUSTAND!r}
d = json.load(open(Z))
a = [x for x in sys.argv[1:] if not x.startswith("--") and x not in ("NoInputNoOutput",)]
a = [x for x in a if not x.isdigit()]
def schreib(): json.dump(d, open(Z, "w"))
if a[:1] == ["devices"]:
    for m, g in d.items():
        if g.get("da", True): print("Device", m, g["name"])
elif a[:1] == ["info"]:
    g = d.get(a[1])
    if not g: print("Device", a[1], "not available"); sys.exit(1)
    print("Device", a[1]); print("\\tName:", g["name"])
    print("\\tIcon:", g.get("icon", "audio-card"))
    for k, n in (("gekoppelt", "Paired"), ("verbunden", "Connected"), ("vertraut", "Trusted")):
        print(f"\\t{{n}}:", "yes" if g.get(k) else "no")
elif a[:2] == ["scan", "on"]:
    d["AA:BB:CC:00:00:02"]["da"] = True; schreib()
elif a[:1] == ["pair"]:
    g = d[a[1]]
    if g.get("koppelbar", True): g["gekoppelt"] = True
    schreib()
elif a[:1] == ["trust"]:
    d[a[1]]["vertraut"] = True; schreib()
elif a[:1] == ["connect"]:
    g = d[a[1]]
    if g.get("gekoppelt") and g.get("an", True): g["verbunden"] = True
    schreib()
elif a[:1] == ["disconnect"]:
    d[a[1]]["verbunden"] = False; schreib()
elif a[:1] == ["remove"]:
    d.pop(a[1], None); schreib()
''')
os.chmod(ATTRAPPE, 0o755)
json.dump({"AA:BB:CC:00:00:01": {"name": "Anlage Wohnzimmer", "gekoppelt": True},
           "AA:BB:CC:00:00:02": {"name": "Boombox", "da": False},
           "AA:BB:CC:00:00:03": {"name": "Tastatur", "icon": "input-keyboard", "koppelbar": False}}, open(ZUSTAND, "w"))
os.environ.update(ZS_BT_CTL=ATTRAPPE, ZS_BT_KONF=os.path.join(T, "bluetooth.json"), ZS_BT_STAND=os.path.join(T, "stand.json"))
sys.path.insert(0, os.path.join(HIER, "dj"))
import bluetooth as bt  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


bt._lauf_orig = bt._lauf
bt.einschalten = lambda: None                     # kein rfkill/power im Test
s = bt.stand()
pruef("Stand: Werkzeug da, nichts gewählt, aus", s["da"] and not s["an"] and not s["ziel"], s)
pruef("Geräteliste: Audio zuerst, unsichtbare fehlen", [g["name"] for g in s["geraete"]] == ["Anlage Wohnzimmer", "Tastatur"], s["geraete"])
s = bt.suchen(3)
pruef("Suchen findet die Boombox", any(g["name"] == "Boombox" for g in s["geraete"]))
r = bt.befehl(["verbinden", "aa:bb:cc:00:00:02"])
pruef("Verbinden: koppeln, vertrauen, verbinden", r.get("ok") and "Boombox" in r["text"], r)
k = bt.konf()
pruef("Ziel gemerkt, Musik an, zuletzt benutzt", {x: k[x] for x in ("an", "ziel", "name")} == {"an": True, "ziel": "AA:BB:CC:00:00:02",
      "name": "Boombox"} and "AA:BB:CC:00:00:02" in k.get("zuletzt", {}), k)
s = bt.stand()
pruef("Stand zeigt verbunden", s["verbunden"] and s["an"] and s["geraete"][0]["name"] == "Boombox", s)
r = bt.befehl(["verbinden", "AA:BB:CC:00:00:03"])
pruef("Nicht koppelbar → verständlicher Fehler", "Kopplungs-Modus" in r.get("fehler", ""), r)
r = bt.befehl(["verbinden", "kaputt"])
pruef("Ungültige Adresse abgelehnt", r.get("fehler") == "Ungültige Geräte-Adresse", r)
r = bt.befehl(["trennen"])
pruef("Trennen: aus, Ziel bleibt", r.get("ok") and bt.konf()["an"] is False and bt.konf()["ziel"] == "AA:BB:CC:00:00:02", r)
r = bt.befehl(["an"])
pruef("Wieder an", bt.konf()["an"] is True, r)
r = bt.befehl(["vergessen", "AA:BB:CC:00:00:02"])
pruef("Vergessen: Ziel weg, aus", r.get("ok") and bt.konf()["ziel"] == "" and not bt.konf()["an"], bt.konf())
r = bt.befehl(["an"])
pruef("Ohne Ziel kein „an“", "Erst ein Gerät" in r.get("fehler", ""), r)

# Spiegeln: was am Kabelausgang hängt, kommt auch an die Brücke – und nur das
lsp = """system:capture_1
system:playback_1
   mixxx:out_l
   tekk:aus_l
system:playback_2
   mixxx:out_r
   tekk:aus_r
bluetooth:playback_1
   mixxx:out_l
   alt:weg
bluetooth:playback_2
mixxx:out_l
   system:playback_1
"""
rein, raus = bt.spiegel_plan(bt.jack_anschluesse(lsp))
pruef("Spiegeln: fehlende Anschlüsse", rein == [("tekk:aus_l", "bluetooth:playback_1"), ("mixxx:out_r", "bluetooth:playback_2"),
                                               ("tekk:aus_r", "bluetooth:playback_2")], rein)
pruef("Spiegeln: überzählige lösen", raus == [("alt:weg", "bluetooth:playback_1")], raus)
pruef("Ohne Brücke nichts zu tun", bt.spiegel_plan(bt.jack_anschluesse("system:playback_1\n   a:b\n")) == ([], []))
# CLI-Ausgabe: eine Zeile JSON
out = subprocess.run([sys.executable, os.path.join(HIER, "dj", "bluetooth.py"), "stand"], capture_output=True, text=True,
                     env=dict(os.environ)).stdout.strip().splitlines()
pruef("Befehlszeile: eine Zeile JSON", len(out) == 1 and "geraete" in json.loads(out[0]), out)

print("Bluetooth-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
