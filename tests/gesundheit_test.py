#!/usr/bin/env python3
"""Test für „🩺 Alles prüfen“ (dj/gesundheit.py) ohne Zynthian: die Werkzeuge (vcgencmd, systemctl, pgrep, aplay, tailscale …)
sind kleine Attrappen-Skripte in einem eigenen PATH, /proc ist ein falscher Ordner.
Fälle: alles gut · Unterspannung · voller Speicher · Dienst fehlgeschlagen · hängendes Werkzeug (Zeitgrenze greift) ·
Werkzeuge fehlen (grau statt Fehler) · kaputte Einstellungen/Mixxx-Bibliothek · Endpunkt in der Zentrale.
Aufruf: python3 tests/gesundheit_test.py"""
import json
import os
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="gesundheit-test-")
MEIN = os.path.join(T, "mein")
BIN = os.path.join(T, "bin")
LEER = os.path.join(T, "leer")
PROC = os.path.join(T, "proc")
for d in (MEIN, BIN, LEER, PROC, os.path.join(MEIN, "zynsimple"), os.path.join(MEIN, "dj", ".mixxx"), os.path.join(T, "diag"),
          os.path.join(PROC, "asound", "seq"), os.path.join(PROC, "net"), os.path.join(MEIN, "tekk-maschine"),
          os.path.join(MEIN, "tekkmaschine", "updates")):
    os.makedirs(d, exist_ok=True)
os.environ.update(ZS_MEIN=MEIN, ZS_GH_PROC=PROC, ZS_GH_SYS=os.path.join(T, "sys"), ZS_DIAG_ORDNER=os.path.join(T, "diag"),
                  ZS_DT_MIXXX_ABSTUERZE=os.path.join(T, "mixxx-abstuerze"), ZS_M26_PREFIX=os.path.join(T, "mixxx26"),
                  ZS_GH_ZEITGRENZE="3", ZS_STEMS_LISTE=os.path.join(T, "stems-liste.json"),
                  ZS_LAN_STAND=os.path.join(T, "lan.json"))
PATH_ECHT = os.environ.get("PATH", "")
os.environ["PATH"] = BIN                         # nur die Attrappen – was fehlt, fehlt wirklich
sys.path.insert(0, os.path.join(HIER, "dj"))
import gesundheit as g  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"   ({info})"))
    fehler += 0 if ok else 1


def schreib(pfad, text):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


def werkzeug(name, skript):
    """Attrappe: #!/bin/sh-Skript (nur absolute Pfade, denn PATH kennt nur die Attrappen)"""
    p = os.path.join(BIN, name)
    schreib(p, "#!/bin/sh\n" + skript + "\n")
    os.chmod(p, 0o755)


def systemctl(zustaende):
    bloecke = "\n\n".join(f"Id={e}.service\nLoadState=loaded\nActiveState={a}" for e, a in zustaende.items())
    werkzeug("systemctl", "/bin/cat <<'ENDE'\n" + bloecke + "\nENDE")


DIENSTE_GUT = {"zynsimple-wache": "active", "zynsimple-zentrale": "active", "zynsimple-analyse": "active",
               "zynsimple-leistung": "inactive", "zynsimple-stems": "inactive", "jack2": "active", "zynthian": "active"}


def alles_gut():
    werkzeug("vcgencmd", 'case "$1" in get_throttled) echo "throttled=0x0";; measure_temp) echo "temp=48.3\'C";; esac')
    werkzeug("pgrep", '[ "$2" = jackd ] && exit 0; exit 1')
    werkzeug("jack_samplerate", "echo 48000")
    werkzeug("jack_bufsize", "echo 256")
    systemctl(DIENSTE_GUT)
    werkzeug("aplay", "echo 'card 0: V5 [Zynthian V5 Audio], device 0: x [x]'")
    werkzeug("tailscale", 'echo \'{"BackendState": "Running", "Self": {"DNSName": "zynthian.tail.ts.net."}}\'')
    werkzeug("dpkg-query", "echo 2.5.0~zyn")
    schreib(os.path.join(PROC, "meminfo"), "MemTotal: 8000000 kB\nMemFree: 5000000 kB\nMemAvailable: 6000000 kB\n"
                                          "SwapTotal: 1000000 kB\nSwapFree: 1000000 kB\n")
    schreib(os.path.join(PROC, "asound", "seq", "clients"),
            'Client info\n  cur  clients : 4\n\nClient   0 : "System" [Kernel]\nClient  14 : "Midi Through" [Kernel]\n'
            'Client  20 : "TR-8S" [Kernel]\n  Port   0 : "TR-8S MIDI 1" (RWe-)\nClient 128 : "ZynMidiRouter" [User]\n')
    schreib(os.path.join(PROC, "net", "wireless"), "Inter-| sta-|   Quality        |\n face | tus | link level noise |\n"
                                                  " wlan0: 0000   54.  -55.  -256        0      0      0      0     12        0\n")
    for n, w in (("carrier", "1"), ("speed", "1000"), ("type", "1"), ("ip4", "192.168.178.20")):   # LAN: Kabel steckt
        schreib(os.path.join(T, "sys", "class", "net", "eth0", n), w + "\n")
    schreib(os.path.join(g.ZS, "zynsimple.json"), json.dumps({"update_kanal": "stabil"}))
    schreib(os.path.join(MEIN, "dj", "pads.json"), "[]")
    schreib(g.SELBSTHEILUNG, json.dumps({"zeit": int(time.time()), "repariert": [], "probleme": [], "hinweise": [],
                                         "zeitgrenze": False}))   # dj/selbstheilung.py beim Start: alles heil
    schreib(os.path.join(MEIN, "tekk-maschine", "VERSION"), "0.50\n")
    schreib(g.DAUERTEST_STAND, json.dumps({"laeuft": False, "ergebnis": "✓ 72 Abschnitte, keine Probleme", "ende": time.time() - 3600}))
    schreib(g.WACHE, "=== Start 2026-12-01 10:00:00 ===\n")
    for p in (os.path.join(g.ZS, "haenger.log"), g.MIXXX_ABSTUERZE):
        if os.path.exists(p):
            os.remove(p)
    if os.path.exists(g.MIXXX_DB):
        os.remove(g.MIXXX_DB)
    c = sqlite3.connect(g.MIXXX_DB)
    c.execute("CREATE TABLE library (id INTEGER PRIMARY KEY, title TEXT)")
    c.execute("INSERT INTO library (title) VALUES ('Lied')")
    c.commit()
    c.close()
    schreib(os.path.join(g.BIB_SICHERUNGEN, "mixxxdb-2026-12-04.sqlite"), "x")   # Zentrale: tägliche Bibliotheks-Sicherung
    g.platz = lambda p: Genug           # nicht der echte Rechner: dessen Platte kann knapp sein (dann wäre „daten“ gelb)


class Genug:
    f_frsize, f_blocks, f_bavail = 4096, 16_000_000, 10_000_000       # 64 GB, 40 GB frei


def frisch():
    g._letztes.clear()
    return {e["id"]: e for e in g.pruefe_alles()["pruefungen"]}


# „GitHub“ zum Erreichen: ein Platz auf dem eigenen Rechner
lauscher = socket.socket()
lauscher.bind(("127.0.0.1", 0))
lauscher.listen(16)
threading.Thread(target=lambda: [lauscher.accept()[0].close() for _ in iter(int, 1)], daemon=True).start()
g.GITHUB = f"127.0.0.1:{lauscher.getsockname()[1]}"

# --- 1) alles gut
alles_gut()
t0 = time.time()
d = g.pruefe_alles()
e = {x["id"]: x for x in d["pruefungen"]}
pruef("alles gut: Gesamt-Ampel grün", d["gesamt"] == "gruen", d["text"])
pruef("alles gut: jede Prüfung grün", all(x["stufe"] == "gruen" for x in d["pruefungen"]),
      [(x["id"], x["stufe"], x["wert"]) for x in d["pruefungen"] if x["stufe"] != "gruen"])
pruef("alles gut: alle Prüfungen da", len(d["pruefungen"]) == len(g.PRUEFUNGEN) >= 18)
pruef("alles gut: schnell (< 3 s)", time.time() - t0 < 3, time.time() - t0)
pruef("MIDI: TR-8S gefunden, Midi Through/System nicht", "TR-8S" in e["midi"]["wert"] and "Through" not in e["midi"]["wert"], e["midi"])
pruef("JACK: Abtastrate und Puffer", "48000 Hz" in e["jack"]["wert"] and "Puffer 256" in e["jack"]["wert"], e["jack"])
pruef("Versionen: Tekk-Maschine und Kanal", "Tekk-Maschine 0.50" in e["versionen"]["wert"] and "Stabil" in e["versionen"]["wert"], e["versionen"])
pruef("Mixxx-DB: unversehrt", "unversehrt" in e["mixxxdb"]["wert"], e["mixxxdb"])
pruef("Text zum Kopieren: Kopfzeile und je Prüfung eine Zeile",
      d["text"].startswith("Zynthian – Alles prüfen") and d["text"].count("\n✓ ") == len(g.PRUEFUNGEN), d["text"])
json.dumps(d)                                                       # muss als JSON gehen
pruef("LAN: verbunden mit IP und Geschwindigkeit", "192.168.178.20" in e["lan"]["wert"] and "1000 Mbit/s" in e["lan"]["wert"], e["lan"])
os.remove(os.path.join(T, "sys", "class", "net", "eth0", "ip4"))
schreib(os.path.join(T, "sys", "class", "net", "eth0", "ip4"), "")
e = frisch()
pruef("LAN: Kabel ohne Adresse = gelb", e["lan"]["stufe"] == "gelb" and "keine Adresse" in e["lan"]["wert"], e["lan"])
schreib(os.path.join(T, "sys", "class", "net", "eth0", "carrier"), "0\n")
schreib(os.path.join(T, "lan.json"), json.dumps({"zustand": "anderer-dienst", "hinweise": ["eth0 wird von dhcpcd bedient"]}))
e = frisch()
pruef("LAN: kein Kabel = grau (kein Fehler), Hinweis auf anderen Dienst", e["lan"]["stufe"] == "grau" and "kein Kabel" in e["lan"]["wert"]
      and "dhcpcd" in e["lan"]["tun"], e["lan"])
os.remove(os.path.join(T, "lan.json"))

# --- 2) Unterspannung
werkzeug("vcgencmd", 'case "$1" in get_throttled) echo "throttled=0x50005";; measure_temp) echo "temp=61.0\'C";; esac')
e = frisch()
pruef("Unterspannung jetzt: rot", e["strom"]["stufe"] == "rot" and "Netzteil" in e["strom"]["tun"], e["strom"])
pruef("Drosselung jetzt: Wärme rot", e["waerme"]["stufe"] == "rot", e["waerme"])
werkzeug("vcgencmd", 'case "$1" in get_throttled) echo "throttled=0x50000";; measure_temp) echo "temp=50.0\'C";; esac')
schreib(g.WACHE, "=== Start 2026-12-04 08:00:00 ===\n2026-12-04 08:00:10 strom=0x50000 temp=50.0\n")
e = frisch()
pruef("Unterspannung nur beim Einschalten: grün (beim V5 üblich)", e["strom"]["stufe"] == "gruen" and "Einschalten" in e["strom"]["wert"], e["strom"])
g.STROM_BETRIEB = os.path.join(T, "unterspannung-betrieb")
schreib(g.STROM_BETRIEB, "2026-12-04 09:00:00\n")
e = frisch()
pruef("Wache sah Unterspannung im Betrieb: gelb, Hohlstecker-Tipp", e["strom"]["stufe"] == "gelb" and "Hohlstecker" in e["strom"]["tun"], e["strom"])
os.remove(g.STROM_BETRIEB)
schreib(g.WACHE, "=== Start 2026-12-04 08:00:00 ===\n2026-12-04 08:00:10 strom=0x50000\n2026-12-04 09:00:10 strom=0x50005\n"
                 "2026-12-04 09:00:20 strom=0x50000\n")
e = frisch()
pruef("Unterspannung auch im Betrieb (Wache-Protokoll): gelb", e["strom"]["stufe"] == "gelb" and "im Betrieb" in e["strom"]["wert"], e["strom"])

# --- 3) voller Speicher
alles_gut()


class Voll:
    f_frsize, f_blocks, f_bavail = 4096, 16_000_000, 50_000           # 64 GB, 200 MB frei


g.platz = lambda p: Voll
schreib(os.path.join(PROC, "meminfo"), "MemTotal: 8000000 kB\nMemAvailable: 90000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
g._letztes.clear()
d = g.pruefe_alles()
e = {x["id"]: x for x in d["pruefungen"]}
pruef("voller Speicher: Daten rot mit Hinweis", e["daten"]["stufe"] == "rot" and "Platz schaffen" in e["daten"]["tun"], e["daten"])
pruef("voller Speicher: Arbeitsspeicher rot", e["ram"]["stufe"] == "rot", e["ram"])
pruef("voller Speicher: Gesamt rot", d["gesamt"] == "rot" and "Problem" in d["gesamt_text"], d["gesamt_text"])
pruef("Kopier-Text nennt das Problem und was tun", "✗ Speicherplatz (Daten)" in d["text"] and "→" in d["text"], d["text"])

# --- 4) Dienst fehlgeschlagen
alles_gut()
systemctl(dict(DIENSTE_GUT, **{"zynsimple-analyse": "failed"}))
e = frisch()
pruef("Dienst fehlgeschlagen: rot, nennt Analyse", e["dienste"]["stufe"] == "rot" and "Analyse" in e["dienste"]["wert"], e["dienste"])
systemctl(dict(DIENSTE_GUT, **{"zynsimple-wache": "inactive"}))
e = frisch()
pruef("Wache aus: gelb", e["dienste"]["stufe"] == "gelb" and "Wache" in e["dienste"]["wert"], e["dienste"])
werkzeug("pgrep", "exit 1")
e = frisch()
pruef("JACK läuft nicht: rot", e["jack"]["stufe"] == "rot", e["jack"])

# --- 5) hängendes Werkzeug → Zeitgrenze greift
alles_gut()
werkzeug("vcgencmd", "/bin/sleep 30")
g.WERKZEUG_GRENZE, g.ZEITGRENZE = 20, 1.5
t0 = time.time()
g._letztes.clear()
d = g.pruefe_alles()
dauer = time.time() - t0
e = {x["id"]: x for x in d["pruefungen"]}
pruef("hängt: Antwort trotzdem pünktlich (< 2,5 s)", dauer < 2.5, dauer)
pruef("hängt: Strom grau „keine Antwort“", e["strom"]["stufe"] == "grau" and "keine Antwort" in e["strom"]["wert"], e["strom"])
pruef("hängt: die anderen sind trotzdem fertig", e["daten"]["stufe"] == "gruen" and e["midi"]["stufe"] == "gruen", (e["daten"], e["midi"]))
pruef("hängt: Gesamt bleibt grün (grau zählt nicht)", d["gesamt"] == "gruen", d["gesamt"])
g._letztes.clear()
d = g.pruefe_alles()
e = {x["id"]: x for x in d["pruefungen"]}
pruef("hängt noch: kein zweiter Faden", e["strom"]["wert"].endswith("hängt noch vom letzten Mal"), e["strom"])
g.WERKZEUG_GRENZE, g.ZEITGRENZE = 0.5, 3
werkzeug("vcgencmd", "/bin/sleep 5")
g._haengt.clear()
e = frisch()
pruef("Werkzeug-Zeitgrenze: „antwortet nicht“ (grau)", e["strom"]["stufe"] == "grau" and "antwortet nicht" in e["strom"]["wert"], e["strom"])
g.WERKZEUG_GRENZE = 3

# --- 6) Werkzeuge fehlen → grau, nie ein Fehler
alles_gut()
os.environ["PATH"] = LEER
e = frisch()
for k in ("strom", "dienste", "audio", "tailscale", "jack"):
    pruef(f"ohne Werkzeug: {k} grau", e[k]["stufe"] == "grau" and "unbekannt" in e[k]["wert"], e[k])
pruef("ohne pgrep: Mixxx-DB übersprungen statt geprüft", e["mixxxdb"]["stufe"] == "grau", e["mixxxdb"])
os.environ["PATH"] = BIN

# --- 7) kaputte Dateien, Mixxx läuft, letzte Probleme, Updates
alles_gut()
schreib(os.path.join(MEIN, "dj", "pads.json"), '["halb')
with open(g.MIXXX_DB, "r+b") as f:
    f.seek(100)
    f.write(b"\x00kaputt" * 400)
e = frisch()
pruef("kaputtes JSON: rot, nennt die Datei", e["einstellungen"]["stufe"] == "rot" and "dj/pads.json" in e["einstellungen"]["wert"], e["einstellungen"])
pruef("kaputte Mixxx-DB: rot, mit Knopf „Bibliothek reparieren“", e["mixxxdb"]["stufe"] == "rot"
      and e["mixxxdb"].get("knopf") == "bibliothek", e["mixxxdb"])
werkzeug("pgrep", "exit 0")
e = frisch()
pruef("Mixxx läuft: DB-Prüfung übersprungen", e["mixxxdb"]["stufe"] == "grau" and "übersprungen" in e["mixxxdb"]["wert"], e["mixxxdb"])
alles_gut()
jetzt = time.strftime("%Y-%m-%d %H:%M:%S")
schreib(os.path.join(g.ZS, "haenger.log"), f"{jetzt} Oberfläche hing 7 s in zeichnen\n2020-01-01 00:00:00 alt\n")
schreib(g.MIXXX_ABSTUERZE, f"{time.time() - 60:.0f} 139\n{time.time() - 9 * 86400:.0f} 139\n")
e = frisch()
pruef("Probleme: 1 Hänger + 1 Mixxx-Absturz in 24 h → gelb", e["probleme"]["stufe"] == "gelb" and "Hänger 1" in e["probleme"]["wert"]
      and "Mixxx-Abstürze 1" in e["probleme"]["wert"], e["probleme"])
schreib(g.NEUSTARTS, json.dumps([{"t": time.time() - 30}, {"t": time.time() - 90}]))
e = frisch()
pruef("Probleme: mit Neustarts der Oberfläche → rot", e["probleme"]["stufe"] == "rot" and "Neustarts der Oberfläche 2" in e["probleme"]["wert"], e["probleme"])
os.remove(g.NEUSTARTS)
schreib(os.path.join(MEIN, "tekkmaschine", "updates", "tekk-0.51.zip"), "PK")
e = frisch()
pruef("abgebrochene Installation: gelb, „fortsetzen“", e["updates"]["stufe"] == "gelb" and "fortsetzen" in e["updates"]["tun"], e["updates"])
os.remove(os.path.join(MEIN, "tekkmaschine", "updates", "tekk-0.51.zip"))
g._letztes.clear()
d = g.pruefe_alles(lambda: {"zynsimple": {"neu": True, "online": "99.0"}, "apps": {}})
e = {x["id"]: x for x in d["pruefungen"]}
pruef("Update bereit (laut Zentrale): gelb", e["updates"]["stufe"] == "gelb" and "ZynSimple 99.0" in e["updates"]["wert"], e["updates"])
schreib(g.DAUERTEST_STAND, json.dumps({"laeuft": False, "ergebnis": "✗ 2 Hänger im DJ-Pult", "ende": time.time() - 600}))
e = frisch()
pruef("Dauertest mit ✗ von eben: rot mit Kurzsatz", e["dauertest"]["stufe"] == "rot" and "2 Hänger" in e["dauertest"]["wert"], e["dauertest"])

# --- 8) Endpunkt in der Zentrale (eingehängt über zentrale_extra, ohne zentrale.py zu ändern)
alles_gut()
os.environ["PATH"] = PATH_ECHT + os.pathsep + BIN
import zentrale as z  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402
sys.modules["zs_dj_gesundheit"] = g                     # dieselben Attrappen wie oben
os.environ["PATH"] = BIN
g._letztes.clear()
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
basis = f"http://127.0.0.1:{srv.server_port}"
t0 = time.time()
with urllib.request.urlopen(basis + "/api/gesundheit", timeout=15) as r:
    j = json.loads(r.read())
pruef("Endpunkt /api/gesundheit: Ampel-Liste als JSON", j.get("gesamt") == "gruen" and len(j.get("pruefungen", [])) == len(g.PRUEFUNGEN), j)
pruef("Endpunkt: unter 8 s", time.time() - t0 < 8)
try:
    urllib.request.urlopen(basis + "/api/gibtsnicht", timeout=5)
    pruef("andere Pfade: weiter beim alten Handler (404)", False)
except urllib.error.HTTPError as x:
    pruef("andere Pfade: weiter beim alten Handler (404)", x.code == 404, x.code)
# nicht blockierend: während eine Prüfung hängt, antwortet die Zentrale sofort auf anderes
werkzeug("vcgencmd", "/bin/sleep 30")
g.ZEITGRENZE, g.WERKZEUG_GRENZE = 2, 20
g._letztes.clear()
g._haengt.clear()
ergebnis = {}
f = threading.Thread(target=lambda: ergebnis.update(j=json.loads(urllib.request.urlopen(basis + "/api/gesundheit", timeout=15).read())))
f.start()
time.sleep(0.3)
t0 = time.time()
with urllib.request.urlopen(basis + "/fern/ich", timeout=5) as r:
    r.read()
pruef("nicht blockierend: andere Anfrage sofort beantwortet", time.time() - t0 < 1, time.time() - t0)
f.join(10)
pruef("nicht blockierend: Prüfung kommt nach der Zeitgrenze", ergebnis.get("j", {}).get("gesamt") in ("gruen", "gelb"), ergebnis)
srv.shutdown()

print("\n" + ("Alles prüfen: alles in Ordnung" if not fehler else f"Alles prüfen: {fehler} FEHLER"))
sys.exit(1 if fehler else 0)
