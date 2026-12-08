#!/usr/bin/env python3
"""📡 Eigenes WLAN des Zynthian (zyngemeinsam.netz_ap) gegen einen nachgestellten NetworkManager, iw und nft:
automatisch · immer an · an + teilen · aus · Rückfall · USB-Stick · „gleichzeitig“ (Versuch) mit Rückfall · nie blockieren.
Dazu QR-Code (zynsimple/qr.py), die Zentrale (/api/ping mit CORS, /sw.js, Manifest, /api/eigenes-wlan) und – wenn
Playwright und Chrome/Chromium da sind – die Suche der Zentrale im Browser mit nachgestelltem Zynthian.
Aufruf: python3 tests/eigenes_wlan_test.py"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request

T = tempfile.mkdtemp(prefix="eigenes-wlan-test-")
os.environ.update(ZG_EIGENES_WLAN=os.path.join(T, "eigenes-wlan.json"), ZG_EIGENES_WLAN_STAND=os.path.join(T, "stand.json"),
                  ZG_PROC_ARP=os.path.join(T, "arp"), ZG_SYS_NET=os.path.join(T, "sys"), ZS_SPIELT=os.path.join(T, "spielt"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt-modus"), ZS_DT_MARKE=os.path.join(T, "dt"))
os.makedirs(os.path.join(T, "sys"))
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import wlan_ap as ap  # noqa: E402   (leitet auf gemeinsam/zyngemeinsam/netz_ap.py)

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


# ---------------------------------------------------------------------------------------------------------
# Nachgestellter Funk: wlan0 (eingebauter Chip), optional wlan1 (USB-Stick), optional uap0 (virtuell)
# ---------------------------------------------------------------------------------------------------------
class Funk:
    def __init__(self):
        self.geraete = {"wlan0": {"art": "client", "profil": "Handy-Hotspot"}}   # art: client · ap · getrennt
        self.usb = set()
        self.ap_faehig = {"wlan0": True}
        self.profile = {"Handy-Hotspot": "802-11-wireless", "Heim": "802-11-wireless", "Kabel": "802-3-ethernet"}
        self.ap_profil = None                         # Werte des eigenen Profils
        self.aufrufe = []
        self.iw_aufrufe = []
        self.nft_aufrufe = []
        self.langsam = 0.0
        self.weg = False
        self.iw_add_geht = True
        self.kanal = "channel 6 (2437 MHz), width: 20 MHz"

    def nm(self, *a, zeit=20):
        a = tuple(str(x) for x in a)
        self.aufrufe.append(a)
        if self.langsam:
            time.sleep(self.langsam)
        if self.weg:
            return 127, "nmcli fehlt"
        if a[:5] == ("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status"):
            z = []
            for g, d in self.geraete.items():
                if d["art"] == "getrennt":
                    z.append(f"{g}:wifi:disconnected:")
                else:
                    z.append(f"{g}:wifi:connected:{ap.PROFIL if d['art'] == 'ap' else d['profil']}")
            z.append("eth0:ethernet:connected:Kabel")
            z.append("p2p-dev-wlan0:wifi-p2p:disconnected:")
            return 0, "\n".join(z) + "\n"
        if a[:5] == ("-t", "-f", "NAME,TYPE", "con", "show"):
            p = dict(self.profile)
            if self.ap_profil:
                p[ap.PROFIL] = "802-11-wireless"
            return 0, "".join(f"{n}:{t}\n" for n, t in p.items())
        # wie das echte nmcli: Kanal 0 mit gesetztem Band ist ungültig (Gerät 7.12.2026: „'0' is not a valid channel“);
        # leerer Wert = Grundwert (automatisch)
        if a[:2] in (("con", "add"), ("con", "modify")) and "802-11-wireless.channel" in a:
            k = a[a.index("802-11-wireless.channel") + 1]
            if k != "" and (not k.isdigit() or int(k) == 0):
                return 2, f"Error: failed to modify 802-11-wireless.channel: '{k}' is not a valid channel."
        if a[:2] == ("con", "add"):
            d = dict(zip(a[2::2], a[3::2]))
            self.ap_profil = d
            return 0, f"Connection '{ap.PROFIL}' (1234) successfully added."
        if a[:3] == ("con", "delete", ap.PROFIL):
            self.ap_profil = None
            return 0, ""
        if a[:3] == ("con", "modify", ap.PROFIL):
            self.ap_profil.update(dict(zip(a[3::2], a[4::2])))
            return 0, ""
        if a[:5] == ("-w", "25", "con", "up", "id"):
            g = a[-1]
            if g not in self.geraete or not self.ap_faehig.get(g, True):
                return 4, "Error: Connection activation failed: device does not support AP"
            self.geraete[g] = {"art": "ap", "profil": ap.PROFIL}
            return 0, "Connection successfully activated"
        if a[:5] == ("-w", "15", "con", "down", "id"):
            for g, d in self.geraete.items():
                if d["art"] == "ap":
                    self.geraete[g] = {"art": "getrennt", "profil": ""}
            return 0, ""
        if a[:2] == ("dev", "set"):
            return 0, ""
        return 1, "unbekannt: " + " ".join(a)

    def iw(self, *a, zeit=8):
        a = tuple(str(x) for x in a)
        self.iw_aufrufe.append(a)
        if a[:3] == ("dev", "wlan0", "info"):
            return 0, f"Interface wlan0\n\ttype managed\n\t{self.kanal}\n"
        if a[2:5] == ("interface", "add", ap.VIRTUELL):
            if not self.iw_add_geht:
                return 161, "command failed: Operation not supported (-95)"
            self.geraete[ap.VIRTUELL] = {"art": "getrennt", "profil": ""}
            os.makedirs(os.path.join(T, "sys", ap.VIRTUELL), exist_ok=True)
            return 0, ""
        if a[:3] == ("dev", ap.VIRTUELL, "del"):
            self.geraete.pop(ap.VIRTUELL, None)
            shutil.rmtree(os.path.join(T, "sys", ap.VIRTUELL), ignore_errors=True)
            return 0, ""
        return 1, "?"

    def nft(self, *a, zeit=8):
        self.nft_aufrufe.append(tuple(str(x) for x in a))
        return 0, ""


def neu(**k):
    f = Funk()
    for n, w in k.items():
        setattr(f, n, w)
    ap._nm, ap._iw, ap._nft = f.nm, f.iw, f.nft
    ap._usb = lambda g: g in f.usb
    ap._kann_ap = lambda g: f.ap_faehig.get(g, True)
    for p in (ap.DATEI, ap.STAND, ap.SPIELT, ap.AUFTRITT):
        if os.path.exists(p):
            os.remove(p)
    return f, ap.Wache()


# ---- Einstellung, Passwort, QR-Text
e = ap.lesen()
pruef("Standard: automatisch, Name „Zynthian“", e["modus"] == "auto" and e["ssid"] == "Zynthian" and e["gleichzeitig"] is False)
pruef(f"Passwort erzeugt und gut abzutippen ({e['passwort']})", 8 <= len(e["passwort"]) <= 63 and e["passwort"].islower())
pruef("Passwort bleibt gleich", ap.lesen()["passwort"] == e["passwort"])
pruef("QR-Text zum Verbinden", ap.wlan_qr_text({"ssid": "Zyn;thian", "passwort": "a:b,c"}) == "WIFI:T:WPA;S:Zyn\\;thian;P:a\\:b\\,c;;")
pruef("Schalter reihum: auto → an → teilen → aus → auto",
      [ap.modus_weiter(m) for m in ("auto", "an", "teilen", "aus")] == ["an", "teilen", "aus", "auto"])
try:
    ap.modus_setzen("quatsch")
    pruef("falscher Modus abgelehnt", False)
except ValueError:
    pruef("falscher Modus abgelehnt", True)

# ---- automatisch: bekanntes WLAN verbunden → kein eigenes, Grund nennt den Chip und den fehlenden Stick
f, w = neu()
pruef("auto + Hotspot verbunden → nichts", w.schritt(0) == "" and not f.ap_profil)
st = ap.stand_lesen()
pruef(f"Grund steht im Bild ({st.get('grund')})", "Handy-Hotspot" in st.get("grund", "") and "USB-WLAN-Stick" in st.get("grund", ""))
pruef("Stand: nicht aktiv", st.get("aktiv") is False)
# Netz weg → 60 s warten → eigenes WLAN an
f.geraete["wlan0"] = {"art": "getrennt", "profil": ""}
pruef("Netz weg: erst warten", w.schritt(100) == "warten")
pruef("nach 30 s: weiter warten (Countdown im Grund)", w.schritt(130) == "warten" and "30 s" in w.grund)
pruef("nach 60 s: eigenes WLAN an", w.schritt(160.5) == "an" and f.geraete["wlan0"]["art"] == "ap")
pruef("Profil: Zugangspunkt, feste Adresse, WPA2, nicht von selbst",
      f.ap_profil.get("802-11-wireless.mode") == "ap" and f.ap_profil.get("ipv4.addresses") == "10.42.0.1/24"
      and f.ap_profil.get("autoconnect") == "no" and f.ap_profil.get("wifi-sec.key-mgmt") == "wpa-psk"
      and f.ap_profil.get("ipv4.method") == "shared")
pruef("Passwort nie im Protokoll/Stand", e["passwort"] not in json.dumps(ap.stand_lesen()))
pruef("Internet für Handys gesperrt (Standard)", any("drop" in x for x in f.nft_aufrufe))
pruef("Stand: aktiv auf wlan0", ap.stand_lesen().get("aktiv") is True and ap.stand_lesen().get("geraet") == "wlan0")
# Probe: 15 min ohne Gast, nichts spielt → kurz zu, bekanntes Netz suchen
pruef("nach 10 min: bleibt", w.schritt(160.5 + 600) == "")
with open(ap.SPIELT, "w"):
    pass
pruef("nach 16 min, aber Musik läuft: bleibt (nie während Musik)", w.schritt(160.5 + 960) == "")
os.utime(ap.SPIELT, (time.time() - 3600, time.time() - 3600))
with open(ap.ARP, "w") as fa:
    fa.write("IP address HW type Flags HW address Mask Device\n10.42.0.50 0x1 0x2 aa:bb:cc:dd:ee:ff * wlan0\n")
pruef("Handy hängt dran: bleibt", w.schritt(160.5 + 970) == "")
os.remove(ap.ARP)
with open(ap.AUFTRITT, "w"):
    pass
pruef("Auftritts-Modus: bleibt", w.schritt(160.5 + 970 + 901) == "")
os.remove(ap.AUFTRITT)
pruef("15 min Ruhe: schaut kurz nach bekannten Netzen", w.schritt(160.5 + 970 + 902) == "probe" and f.geraete["wlan0"]["art"] == "getrennt")
pruef("während der Probe: warten", w.schritt(160.5 + 970 + 920) == "warten")
pruef("nichts gefunden → wieder an (Rückfall)", w.schritt(160.5 + 970 + 950) == "an" and f.geraete["wlan0"]["art"] == "ap")
# Probe mit Erfolg
w.ap_seit = -1e9
w.gast_zuletzt = None
pruef("nächste Probe", w.schritt(5000) == "probe")
f.geraete["wlan0"] = {"art": "client", "profil": "Heim"}
pruef("bekanntes WLAN gefunden → eigenes bleibt aus", w.schritt(5010) == "" and w.probe_bis is None and not w.ap_geraet)

# ---- immer an: ohne Stick übernimmt es den Chip (Hotspot-Verbindung endet), Grund steht da
f, w = neu()
ap.modus_setzen("an")
pruef("immer an + Hotspot, kein Stick → übernimmt den Chip", w.schritt(0) == "an" and f.geraete["wlan0"]["art"] == "ap")
pruef("Grund: Chip übernommen, kein USB-Stick", "kein USB-WLAN-Stick" in ap.stand_lesen().get("grund", ""))
pruef("läuft → nichts mehr zu tun", w.schritt(10) == "")

# ---- immer an + USB-Stick mit Zugangspunkt: Stick macht das eigene WLAN, der Chip bleibt im Hotspot
f, w = neu()
f.geraete["wlan1"] = {"art": "getrennt", "profil": ""}
f.usb.add("wlan1")
ap.modus_setzen("an")
pruef("Stick steckt → eigenes WLAN auf wlan1", w.schritt(0) == "an" and f.geraete["wlan1"]["art"] == "ap")
pruef("eingebauter Chip bleibt im Hotspot", f.geraete["wlan0"] == {"art": "client", "profil": "Handy-Hotspot"})
pruef("Profil an den Stick gebunden", f.ap_profil.get("connection.interface-name", f.ap_profil.get("ifname")) == "wlan1")
# Stick gezogen → zieht auf den Chip um
del f.geraete["wlan1"]
f.usb.discard("wlan1")
pruef("Stick gezogen → zieht auf den Chip um", w.schritt(10) == "an" and f.geraete["wlan0"]["art"] == "ap")

# ---- Stick ohne Zugangspunkt: eigenes WLAN auf dem Chip (wenn frei), Stick fürs bekannte WLAN
f, w = neu()
f.geraete = {"wlan0": {"art": "getrennt", "profil": ""}, "wlan1": {"art": "client", "profil": "Heim"}}
f.usb.add("wlan1")
f.ap_faehig["wlan1"] = False
ap.modus_setzen("an")
pruef("Stick ohne AP: eigenes WLAN auf dem Chip, Stick bleibt im WLAN",
      w.schritt(0) == "an" and f.geraete["wlan0"]["art"] == "ap" and f.geraete["wlan1"]["art"] == "client")

# ---- teilen
f, w = neu()
f.geraete["wlan0"] = {"art": "getrennt", "profil": ""}
ap.modus_setzen("teilen")
pruef("an + teilen → an", w.schritt(0) == "an")
pruef("Internet geteilt (Sperre weg)", ("delete", "table", "inet", ap.NFT_TABELLE) in f.nft_aufrufe
      and "geteilt" in ap.stand_lesen().get("teilen", ""))
ap.modus_setzen("an")
f.nft_aufrufe.clear()
w.schritt(5)
pruef("zurück auf „an“ → wieder gesperrt", any("drop" in x for x in f.nft_aufrufe))

# ---- aus
ap.modus_setzen("aus")
pruef("aus → eigenes WLAN geht aus", w.schritt(10) == "aus" and f.geraete["wlan0"]["art"] == "getrennt")
pruef("aus bleibt aus", w.schritt(500) == "")

# ---- gleichzeitig (Versuch): uap0 auf dem Kanal des Hotspots
f, w = neu()
ap.modus_setzen("an")
ap.gleichzeitig_setzen(True)
pruef("Versuch: uap0 neben dem Hotspot", w.schritt(0) == "an" and f.geraete.get(ap.VIRTUELL, {}).get("art") == "ap")
pruef("Hotspot bleibt verbunden", f.geraete["wlan0"]["art"] == "client")
pruef(f"gleicher Kanal wie der Hotspot (6, 2,4 GHz) {f.ap_profil}", f.ap_profil.get("802-11-wireless.channel") == "6"
      and f.ap_profil.get("802-11-wireless.band") == "bg" and f.ap_profil.get("connection.interface-name", f.ap_profil.get("ifname")) == ap.VIRTUELL)
# Hotspot weg → uap0 weg, eigenes WLAN auf den Chip
f.geraete["wlan0"] = {"art": "getrennt", "profil": ""}
f.geraete[ap.VIRTUELL] = {"art": "getrennt", "profil": ""}
pruef("Hotspot weg → eigenes WLAN zieht auf den Chip, uap0 weg",
      w.schritt(10) == "an" and f.geraete["wlan0"]["art"] == "ap" and ap.VIRTUELL not in f.geraete)
# 5-GHz-Hotspot → Band a
f2, w2 = neu(kanal="channel 36 (5180 MHz), width: 80 MHz")
ap.modus_setzen("an")
ap.gleichzeitig_setzen(True)
w2.schritt(0)
pruef("5-GHz-Hotspot → eigenes WLAN auf Kanal 36, Band a", f2.ap_profil.get("802-11-wireless.channel") == "36"
      and f2.ap_profil.get("802-11-wireless.band") == "a")
# Kanal automatisch (0): nmcli nimmt „0“ nicht – Kanal leer lassen (Gerät 7.12.2026: eigenes WLAN ging nie an)
f3, w3 = neu()
ap.modus_setzen("an")
ap.gleichzeitig_setzen(False)
f3.geraete["wlan0"] = {"art": "getrennt", "profil": ""}
pruef(f"automatischer Kanal: Profil ohne „0“ angelegt, WLAN an {f3.ap_profil}", w3.schritt(0) == "an"
      and f3.ap_profil.get("802-11-wireless.channel", "") == "" and f3.geraete["wlan0"]["art"] == "ap")
_alt_mod = f3.nm


def _mod_kaputt(*a, zeit=20):
    if tuple(str(x) for x in a[:2]) == ("con", "modify"):
        return 2, "Error: failed to modify 802-11-wireless.channel: '0' is not a valid channel."
    return _alt_mod(*a, zeit=zeit)


ap._nm = _mod_kaputt
ok3, t3 = ap.profil_sicherstellen({"ssid": "Zynthian", "passwort": "geheim123"}, "wlan0", 0, "bg")
pruef(f"altes Profil lässt sich nicht ändern → gelöscht und neu angelegt ({t3})",
      ok3 and any(x[:2] == ("con", "delete") for x in f3.aufrufe) and f3.ap_profil is not None)
ap._nm = _alt_mod
# Chip kann keine zweite Schnittstelle → sauberer Rückfall
f, w = neu(iw_add_geht=False)
ap.modus_setzen("an")
ap.gleichzeitig_setzen(True)
pruef("Versuch scheitert → Rückfall gemeldet", w.schritt(0) == "fehler" and "Versuch" in ap.stand_lesen().get("fehler", ""))
pruef("danach sicherer Weg: Chip übernimmt", w.schritt(1) == "an" and f.geraete["wlan0"]["art"] == "ap")
pruef("30 Minuten kein neuer Versuch", w.versuch_gesperrt_bis >= 1800 and "ging vorhin nicht" in ap.stand_lesen().get("grund", ""))

# ---- nmcli fehlt / hängt
f, w = neu(weg=True)
pruef("nmcli fehlt → kein Absturz, Grund steht da", w.schritt(0) == "" and "nmcli" in ap.stand_lesen().get("grund", ""))
f, w = neu(langsam=1.5)
w.starten()
t0 = time.monotonic()
ap.modus_setzen("an")
w.anstossen()
dt = time.monotonic() - t0
pruef(f"Schalter umstellen wartet nie auf nmcli ({dt * 1000:.1f} ms)", dt < 0.2)
w.anhalten()

# ---------------------------------------------------------------------------------------------------------
# QR-Code
# ---------------------------------------------------------------------------------------------------------
spec = importlib.util.spec_from_file_location("zs_qr", os.path.join(HIER, "..", "zynsimple", "qr.py"))
qr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qr)
m = qr.qr_matrix("WIFI:T:WPA;S:Zynthian;P:glut-takt-4827;;")
pruef(f"QR fürs WLAN: Version 3 ({len(m)}×{len(m)})", len(m) == 29)
finder = [[True] * 7, [True, False, False, False, False, False, True]]
pruef("Suchmuster in den Ecken", list(m[0][:7]) == finder[0] and list(m[1][:7]) == finder[1] and list(m[0][-7:]) == finder[0])
pruef("Streifen decken genau die dunklen Module", sum(b - a for _, a, b in qr.qr_streifen(m)) == sum(sum(r) for r in m))
try:
    import qrcode
    ungleich = 0
    for text in ("http://10.42.0.1:8091/", "WIFI:T:WPA;S:Zynthian;P:glut-takt-4827;;", "x" * 120, "y" * 200):
        v = qr._version(len(text))
        for k in range(8):
            r = qrcode.QRCode(version=v, error_correction=qrcode.constants.ERROR_CORRECT_M, border=0, mask_pattern=k)
            r.add_data(text.encode(), optimize=0)
            r.make(fit=False)
            ungleich += [tuple(bool(c) for c in z) for z in r.get_matrix()] != list(qr.qr_matrix(text, k))
    pruef("QR gleicht der Referenz (python-qrcode, alle Masken, Version 2–10)", ungleich == 0)
except ImportError:
    print("–    python-qrcode fehlt: Vergleich mit der Referenz übersprungen")

# ---------------------------------------------------------------------------------------------------------
# Zentrale: /api/ping (CORS), OPTIONS, /sw.js, Manifest, /api/eigenes-wlan
# ---------------------------------------------------------------------------------------------------------
f, w = neu()
os.environ["ZS_OHNE_FAEDEN"] = "1"
import zentrale as z  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

z.wlan_ap.adressen = lambda: [{"geraet": "wlan0", "ip": "10.42.0.1"}, {"geraet": "eth0", "ip": "192.168.1.20"}]
STATUS = {"version": "test", "modus": "mischpult", "zeit": 0, "geraet": {"name": "zynthian"}, "auftritt": False,
          "eigenes_wlan": {"aktiv": True, "ssid": "Zynthian", "adresse": "10.42.0.1"}}
z.status = lambda: dict(STATUS)
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{srv.server_port}"


def hole(pfad, methode="GET", daten=None, kopf=None):
    r = urllib.request.Request(B + pfad, method=methode, data=json.dumps(daten).encode() if daten is not None else None,
                               headers=dict({"Content-Type": "application/json"}, **(kopf or {})))
    with urllib.request.urlopen(r, timeout=10) as a:
        return a.status, dict(a.headers), a.read()


c, h, b = hole("/api/ping", kopf={"Origin": "http://192.168.43.7:8091"})
j = json.loads(b)
pruef("/api/ping: Zynthian, Adressen, ohne PIN", c == 200 and j["zynthian"] and "10.42.0.1" in j["adressen"])
pruef("/api/ping: CORS offen", h.get("Access-Control-Allow-Origin") == "*")
pruef("/api/ping verrät kein Passwort", ap.lesen()["passwort"] not in b.decode())
z.einstellungen = (lambda alt: (lambda: dict(alt(), pin="4711")))(z.einstellungen)
c, h, b = hole("/api/ping")
pruef("/api/ping auch mit PIN offen", c == 200)
z.einstellungen = (lambda alt: (lambda: {k: v for k, v in alt().items() if k != "pin"}))(z.einstellungen)
c, h, _ = hole("/api/ping", "OPTIONS", kopf={"Origin": "http://10.42.0.5:8091", "Access-Control-Request-Private-Network": "true"})
pruef("OPTIONS: 204 + Private Network erlaubt", c == 204 and h.get("Access-Control-Allow-Private-Network") == "true")
c, h, b = hole("/sw.js")
pruef("/sw.js ausgeliefert (Service-Worker-Allowed, JavaScript)", c == 200 and h.get("Service-Worker-Allowed") == "/"
      and "javascript" in h.get("Content-Type", "") and b"addEventListener(\"fetch\"" in b)
c, h, b = hole("/manifest.webmanifest")
mf = json.loads(b)
pruef("Manifest: installierbar (standalone, start_url, scope, Symbol)", c == 200 and mf["display"] == "standalone"
      and mf["start_url"] == "/" and mf["scope"] == "/" and mf["icons"] and "Zynthian-Zentrale" in mf["name"])
html = open(os.path.join(HIER, "..", "dj", "www", "zentrale.html"), encoding="utf-8").read()
import re  # noqa: E402
fremd = [u for u in re.findall(r'(?:src|href)=["\'](https?://[^"\']+)', html) if "${" not in u]
pruef(f"kein externes CDN, keine fremden Schriften ({fremd})", not fremd and "fonts.googleapis" not in html)
c, h, b = hole("/api/eigenes-wlan")
d = json.loads(b)
pruef("/api/eigenes-wlan: Modus, Passwort, QR, Adressen", c == 200 and d["modus"] == "auto" and d["passwort"] == ap.lesen()["passwort"]
      and d["qr_wlan"].startswith("WIFI:") and d["adressen"])
c, h, b = hole("/api/eigenes-wlan", "POST", {"modus": "teilen"}, kopf={"Host": "10.42.0.1:8091"})
pruef("Zentrale schaltet: immer an + teilen", c == 200 and ap.lesen()["modus"] == "teilen")
c, h, b = hole("/api/eigenes-wlan", "POST", {"gleichzeitig": True}, kopf={"Host": "10.42.0.1:8091"})
pruef("Zentrale: Versuch „gleichzeitig“ an", c == 200 and ap.lesen()["gleichzeitig"] is True)
with open(os.environ["ZS_DT_MARKE"], "w"):
    pass
try:
    hole("/api/eigenes-wlan", "POST", {"modus": "aus"}, kopf={"Host": "10.42.0.1:8091"})
    pruef("Dauertest: Netz bleibt, wie es ist", False)
except urllib.error.HTTPError as ex:
    pruef("Dauertest: Netz bleibt, wie es ist", ex.code == 400 and ap.lesen()["modus"] == "teilen")
os.remove(os.environ["ZS_DT_MARKE"])
c, h, b = hole("/api/status")
pruef("Status meldet das eigene WLAN", json.loads(b)["eigenes_wlan"]["aktiv"] is True)

# ---------------------------------------------------------------------------------------------------------
# Browser: die Zentrale am Handy sucht den Zynthian selbst (Seite unter alter Adresse, Zynthian unter neuer)
# ---------------------------------------------------------------------------------------------------------
browser = os.environ.get("ZS_CHROME") or next((shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser")
                                                if shutil.which(n)), None)
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
if sync_playwright is None or not browser:
    print("–    Playwright/Chrome fehlt: Browser-Test der Suche übersprungen")
else:
    from http.server import BaseHTTPRequestHandler
    WWW = os.path.join(HIER, "..", "dj", "www")

    class Alt(BaseHTTPRequestHandler):
        """Die alte Adresse: liefert die Seite (wie aus dem Zwischenspeicher), aber der Zynthian ist nicht mehr da."""
        def log_message(self, *a):
            pass

        def do_GET(self):
            p = self.path.split("?")[0]
            datei = {"/": "zentrale.html", "/qr.js": "qr.js"}.get(p)
            if datei:
                inhalt = open(os.path.join(WWW, datei), "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8" if datei.endswith("html") else "text/javascript")
            else:
                inhalt = b'{"fehler": "weg"}'
                self.send_response(503)
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(inhalt)))
            self.end_headers()
            self.wfile.write(inhalt)

        do_POST = do_GET

    neu_srv = ThreadingHTTPServer(("127.0.0.2", 0), z.Handler)           # „der Zynthian unter neuer Adresse“
    port = neu_srv.server_port
    threading.Thread(target=neu_srv.serve_forever, daemon=True).start()
    alt_srv = ThreadingHTTPServer(("127.0.0.1", port), Alt)               # gleiche Portnummer, alte Adresse
    threading.Thread(target=alt_srv.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=browser, headless=True, args=["--no-sandbox"])
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        seite = ctx.new_page()
        fehler_js = []
        seite.on("pageerror", lambda ex: fehler_js.append(str(ex)))
        seite.add_init_script("localStorage.setItem('zs_adressen', JSON.stringify(['127.0.0.2']))")
        seite.goto(f"http://127.0.0.1:{port}/")
        try:
            seite.wait_for_url(f"http://127.0.0.2:{port}/**", timeout=20000)
            seite.wait_for_selector("#verbindung.an", timeout=10000)
            text = seite.inner_text("#vb-text")
            pruef(f"Suche: gefunden unter neuer Adresse, Leiste „{text}“", "verbunden mit Zynthian 127.0.0.2" in text)
        except Exception as ex:
            pruef(f"Suche findet den Zynthian unter neuer Adresse ({ex})", False)
        breite = seite.evaluate("document.documentElement.scrollWidth")
        pruef(f"Handy-Ansicht: nichts ragt seitlich heraus ({breite} px)", breite <= 392)
        knopf = seite.evaluate("Math.min(...[...document.querySelectorAll('#k-handy .handy-links > *')].map(e => e.getBoundingClientRect().height))")
        pruef(f"große Knöpfe am Handy ({knopf:.0f} px)", knopf >= 44)
        pruef("Handy-Seite verlinkt (:8090)", seite.get_attribute("#hd-handy", "href") == "http://127.0.0.2:8090/")
        # seit 11.28 am Handy keine Leiste oben mehr: Bereich „Netz“ unten (erste Seite dort = WLAN)
        seite.click('#mob-faecher [data-mobg="netz"]')
        seite.wait_for_function("document.querySelector('#ap-pw').textContent.length > 5", timeout=8000)
        pruef("📡 Karte zeigt Passwort und QR-Codes", seite.inner_text("#ap-pw") == ap.lesen()["passwort"]
              and seite.locator("#ap-qr-wlan svg").count() == 1 and seite.locator("#ap-qr-url svg").count() == 1)
        os.makedirs(os.path.join(T, "bilder"), exist_ok=True)
        seite.screenshot(path=os.path.join(T, "bilder", "zentrale-handy-wlan.png"), full_page=True)
        # nichts zu finden → klare Anzeige mit Netzname und Passwort (aus dem letzten Besuch gemerkt)
        seite.close()
        br.close()                                    # neuer Browser: keine offenen Verbindungen zum alten Zynthian
        br = pw.chromium.launch(executable_path=browser, headless=True, args=["--no-sandbox"])
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        seite2 = ctx.new_page()
        seite2.on("pageerror", lambda ex: fehler_js.append(str(ex)))
        seite2.add_init_script("localStorage.setItem('zs_ap', JSON.stringify({ssid: 'Zynthian', passwort: '%s'}))" % ap.lesen()["passwort"])
        neu_srv.shutdown()
        neu_srv.server_close()
        seite2.goto(f"http://127.0.0.1:{port}/")
        try:
            seite2.wait_for_selector("#weg-ap:not([hidden])", timeout=60000)
            pruef("nicht gefunden → „mit WLAN ‚Zynthian‘ verbinden (Passwort …)“",
                  seite2.inner_text("#weg-pw") == ap.lesen()["passwort"] and "Zynthian" in seite2.inner_text("#vb-text"))
        except Exception as ex:
            pruef(f"nicht gefunden → klare Anzeige ({ex})  {seite2.url}", False)
        pruef(f"keine JS-Fehler ({fehler_js[:2]})", not fehler_js)
        br.close()
    alt_srv.shutdown()

srv.shutdown()
print("Bilder:", os.path.join(T, "bilder"))
print("FEHLER:", fehler if fehler else "keine")
sys.exit(1 if fehler else 0)
