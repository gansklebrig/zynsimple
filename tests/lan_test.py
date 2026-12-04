#!/usr/bin/env python3
"""LAN-Anschluss (dj/lan.py) ohne Gerät: nachgebautes /sys, nachgestellter NetworkManager (tests/nmcli_attrappe.py).
Fälle: kein Kabel-Profil → „LAN“ wird angelegt (LAN vor WLAN, WLAN bleibt) · zweiter Lauf ändert nichts · vorhandenes
Profil bleibt · Profil ohne Autoconnect wird eingeschaltet · unmanaged + dhcpcd/ifupdown → nichts geändert, nur Hinweis ·
unmanaged ohne anderen Dienst → verwaltet · kein NetworkManager · Anzeige (Kabel, IP, Geschwindigkeit) · LAN-IP bevorzugt.
Aufruf: python3 tests/lan_test.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="lan-test-")
SYSNET = os.path.join(T, "sys", "class", "net")
NMCONF = os.path.join(T, "NetworkManager")
os.makedirs(os.path.join(NMCONF, "conf.d"))
os.environ.update(ZS_SYS_NET=SYSNET, ZS_NM_CONF=NMCONF, ZS_NET_IF=os.path.join(T, "interfaces"),
                  ZS_DHCPCD_CONF=os.path.join(T, "dhcpcd.conf"), ZS_LAN_DHCPCD="0", ZS_LAN_STAND=os.path.join(T, "lan.json"))
sys.path.insert(0, os.path.join(HIER, "dj"))
sys.path.insert(0, os.path.join(HIER, "tests"))
import lan  # noqa: E402
import wlan  # noqa: E402
from nmcli_attrappe import NmAttrappe  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"   [{info}]"))
    fehler += 0 if ok else 1


def schreib(pfad, text):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


def kabel(steckt, ip="", mbit=1000, geraet="eth0"):
    b = os.path.join(SYSNET, geraet)
    for n, w in (("type", "1"), ("carrier", "1" if steckt else "0"), ("speed", str(mbit) if steckt else "-1"), ("ip4", ip)):
        schreib(os.path.join(b, n), w + "\n")


def aendernde(nm):
    return [a for a in nm.aufrufe if a[:2] in (("con", "add"), ("con", "modify"), ("con", "delete"), ("dev", "set"))]


kabel(False)
schreib(os.path.join(SYSNET, "wlan0", "wireless", "x"), "")

# ---- Anzeige
st = lan.stand()
pruef("kein Kabel: erkannt, keine IP", st["da"] and not st["kabel"] and st["ip"] == "" and lan.zeile(st) == "🔌 LAN: kein Kabel", st)
kabel(True, "")
st = lan.stand()
pruef("Kabel ohne Adresse", st["kabel"] and not st["verbunden"] and "wartet auf eine Adresse" in lan.text(st), st)
kabel(True, "192.168.178.20", 1000)
st = lan.stand()
pruef("Kabel mit Adresse: verbunden · IP · Mbit/s", lan.zeile(st) == "🔌 LAN: verbunden · IP 192.168.178.20 · 1000 Mbit/s", lan.zeile(st))
os.remove(os.path.join(SYSNET, "eth0", "carrier"))              # abgeschalteter Anschluss: carrier nicht lesbar
pruef("carrier nicht lesbar = kein Kabel", lan.stand()["kabel"] is False)
pruef("bevorzugte IP ohne Kabel = Ersatz", lan.bevorzugte_ip("10.0.0.5") == "10.0.0.5")
kabel(True, "192.168.178.20")
pruef("bevorzugte IP mit Kabel = LAN", lan.bevorzugte_ip("10.0.0.5") == "192.168.178.20")
leer = os.path.join(T, "leer")
os.makedirs(leer)
pruef("kein Anschluss: kein LAN-Anschluss", lan.text(lan.stand(leer)) == "kein LAN-Anschluss")
kabel(False)

# ---- Einrichten: kein Profil → angelegt
nm = NmAttrappe()
erg = lan.einrichten(nm)
add = [a for a in nm.aufrufe if a[:4] == ("con", "add", "type", "ethernet")]
pruef("kein Profil → „LAN“ angelegt", erg["zustand"] == "angelegt" and len(add) == 1, erg)
w = dict(zip(add[0][4::2], add[0][5::2])) if add else {}
pruef("Profil: eth0, DHCP, verbindet von selbst, gibt nie auf", w.get("ifname") == "eth0" and w.get("con-name") == "LAN"
      and w.get("ipv4.method") == "auto" and w.get("connection.autoconnect") == "yes" and w.get("connection.autoconnect-retries") == "0", w)
pruef("Profil: Routen-Metrik 100 (LAN vor WLAN, WLAN bleibt)", w.get("ipv4.route-metric") == "100", w)
pruef("am WLAN nichts geändert, keine Verbindung getrennt", not [a for a in aendernde(nm) if a[:2] != ("con", "add")]
      and nm.aktiv == "u-heim" and not any("down" in a or "disconnect" in a for a in nm.aufrufe), aendernde(nm))
pruef("ohne Kabel kein „dev connect“", not any(a[:2] == ("dev", "connect") for a in nm.aufrufe))

# ---- zweiter Lauf: nichts mehr
nm.aufrufe.clear()
erg = lan.einrichten(nm)
pruef("schon vorhanden → nichts geändert", erg["zustand"] == "ok" and not erg["geaendert"] and not aendernde(nm), (erg, aendernde(nm)))

# ---- fremdes Profil (Wired connection 1) vorhanden
nm = NmAttrappe()
nm.kabel_profil()
erg = lan.einrichten(nm)
pruef("vorhandenes Kabel-Profil bleibt, nichts angelegt", not aendernde(nm) and "Wired connection 1" in erg["hinweise"][0], erg)

# ---- Profil für einen anderen Anschluss zählt nicht
nm = NmAttrappe()
nm.kabel_profil("USB-Kabel", ifname="eth1")
lan.einrichten(nm)
pruef("Profil für eth1 zählt nicht → LAN angelegt", any(a[:4] == ("con", "add", "type", "ethernet") for a in nm.aufrufe))

# ---- Profil ohne Autoconnect
nm = NmAttrappe()
u = nm.kabel_profil(auto="no")
erg = lan.einrichten(nm)
pruef("Profil ohne Autoconnect → eingeschaltet, kein zweites", nm.profile[u]["auto"] == "yes"
      and not any(a[:2] == ("con", "add") for a in nm.aufrufe), erg)

# ---- Kabel steckt schon: gleich verbinden
kabel(True, "")
nm = NmAttrappe()
nm.eth["zustand"] = "disconnected"
nm.aktiv = None                                  # WLAN nicht verbunden
erg = lan.einrichten(nm)
pruef("Kabel steckt beim Einrichten, sonst keine Verbindung → gleich verbunden", any(a[:3] == ("dev", "connect", "eth0") for a in nm.aufrufe), erg)
nm = NmAttrappe()                                # WLAN „Heim“ ist verbunden
nm.eth["zustand"] = "disconnected"
erg = lan.einrichten(nm)
pruef("Kabel steckt, WLAN schon verbunden → kein automatisches Verbinden (Regel: verbunden = nichts von selbst)",
      not any(a[:2] == ("dev", "connect") for a in nm.aufrufe) and any("schon verbunden" in h for h in erg["hinweise"]), erg)
kabel(False)

# ---- unmanaged + dhcpcd aktiv → nichts geändert, nur Hinweis
nm = NmAttrappe()
nm.eth["zustand"] = "unmanaged"
os.environ["ZS_LAN_DHCPCD"] = "1"
erg = lan.einrichten(nm)
pruef("unmanaged + dhcpcd → nichts geändert, Hinweis", erg["zustand"] == "anderer-dienst" and not aendernde(nm)
      and "dhcpcd" in erg["hinweise"][0] and not os.path.exists(os.path.join(NMCONF, "conf.d", lan.UNSERE_CONF)), erg)
schreib(os.path.join(T, "dhcpcd.conf"), "hostname\ndenyinterfaces eth0 usb*\n")
nm.aufrufe.clear()
erg = lan.einrichten(nm)
pruef("dhcpcd nimmt eth0 nicht (denyinterfaces) → zählt nicht", erg["zustand"] != "anderer-dienst", erg)
os.environ["ZS_LAN_DHCPCD"] = "0"
os.remove(os.path.join(NMCONF, "conf.d", lan.UNSERE_CONF))

# ---- unmanaged + ifupdown → nichts geändert
schreib(os.path.join(T, "interfaces"), "source /etc/network/interfaces.d/*\n")
schreib(os.path.join(T, "interfaces.d", "eth0"), "auto eth0\niface eth0 inet dhcp\n")
nm = NmAttrappe()
nm.eth["zustand"] = "unmanaged"
erg = lan.einrichten(nm)
pruef("unmanaged + ifupdown → nichts geändert, Hinweis", erg["zustand"] == "anderer-dienst" and not aendernde(nm)
      and "ifupdown" in erg["hinweise"][0], erg)
shutil.rmtree(os.path.join(T, "interfaces.d"))
schreib(os.path.join(T, "interfaces.d", "lo"), "auto lo\niface lo inet loopback\n# iface eth0 auskommentiert\n")

# ---- unmanaged ohne anderen Dienst → verwaltet + Profil
schreib(os.path.join(NMCONF, "conf.d", "zynthian.conf"), "[keyfile]\nunmanaged-devices=interface-name:eth0\n")
nm = NmAttrappe()
nm.eth["zustand"] = "unmanaged"
erg = lan.einrichten(nm)
conf = open(os.path.join(NMCONF, "conf.d", lan.UNSERE_CONF), encoding="utf-8").read() \
    if os.path.exists(os.path.join(NMCONF, "conf.d", lan.UNSERE_CONF)) else ""
pruef("unmanaged allein → verwaltet gemacht und Profil angelegt", ("dev", "set", "eth0", "managed", "yes") in nm.aufrufe
      and any(a[:4] == ("con", "add", "type", "ethernet") for a in nm.aufrufe) and "managed=1" in conf, erg)
pruef("Ausnahme-Datei wird genannt, aber nicht verändert", any("zynthian.conf" in h for h in erg["hinweise"])
      and "unmanaged-devices=interface-name:eth0" in open(os.path.join(NMCONF, "conf.d", "zynthian.conf")).read(), erg)
os.remove(os.path.join(NMCONF, "conf.d", "zynthian.conf"))

# ---- hotspot-Profil des Zynthian bleibt
nm = NmAttrappe()
nm.profile["u-ap"] = {"name": "zynthian-ap", "ssid": "zynthian", "psk": None, "prio": 0, "auto": "no", "mode": "ap"}
lan.einrichten(nm)
pruef("Hotspot-Profil unangetastet", nm.profile["u-ap"]["auto"] == "no" and not any("u-ap" in a for a in aendernde(nm)))

# ---- kein NetworkManager
erg = lan.einrichten(lambda *a, **k: (127, "nmcli fehlt"))
pruef("kein NetworkManager → nichts, nur Hinweis", erg["zustand"] == "kein-nm" and not erg["geaendert"], erg)
nm = NmAttrappe()
nm.eth = None
erg = lan.einrichten(nm)
pruef("NetworkManager kennt keinen Kabel-Anschluss → nichts", not aendernde(nm), erg)

# ---- Befehlszeile: Rückgabe 0, Ergebnis-Datei, nie ein Abbruch
r = subprocess.run([sys.executable, os.path.join(HIER, "dj", "lan.py"), "einrichten"], capture_output=True, text=True, timeout=30,
                   env=dict(os.environ, ZS_NMCLI=os.path.join(T, "gibts-nicht")))
d = json.load(open(os.path.join(T, "lan.json")))
pruef("lan.py einrichten ohne nmcli: Rückgabe 0, Zeile LAN:, Ergebnis gemerkt", r.returncode == 0 and "LAN:" in r.stdout
      and d["zustand"] == "kein-nm", (r.returncode, r.stdout, r.stderr))
r = subprocess.run([sys.executable, os.path.join(HIER, "dj", "lan.py"), "stand"], capture_output=True, text=True, timeout=30)
pruef("lan.py stand: eine Zeile", r.returncode == 0 and r.stdout.startswith("🔌 LAN: kein Kabel"), r.stdout)

# ---- WLAN-Verwaltung: LAN im Stand, LAN-IP bevorzugt, Menüwert
nm = NmAttrappe()
wlan._nm = nm
wlan.da = lambda: True
kabel(True, "192.168.178.20")
v = wlan.verbindung()
pruef("Verbindung: LAN-IP vor WLAN-IP", v["ip"] == "192.168.178.20" and v["wlan"]["ip"] == "192.168.178.42", v)
pruef("Menüwert: LAN und WLAN", wlan.kurz_text(v).startswith("🔌 LAN 192.168.178.20 · 📶 Heim"), wlan.kurz_text(v))
s = wlan.stand()
pruef("Zentrale-Stand: LAN dabei", s["lan"]["verbunden"] and "192.168.178.20" in s["lan"]["text"], s.get("lan"))
kabel(False)
v = wlan.verbindung()
pruef("ohne Kabel: WLAN-IP, Menüwert wie bisher", v["ip"] == "192.168.178.42" and "LAN" not in wlan.kurz_text(v), v)
vw = wlan.Verwalter()
pruef("Verwalter: LAN-Zeile ohne nmcli", vw.lan_zeile() == "🔌 LAN: kein Kabel" and vw.lan_schluessel() == (False, ""))
pruef("Menüwert nur LAN (WLAN aus)", wlan.kurz_text({"da": True, "wlan": None, "kabel": None, "lan": {"kabel": True, "ip": "10.1.1.2"}})
      == "🔌 LAN 10.1.1.2")

shutil.rmtree(T, ignore_errors=True)
print("LAN: alles in Ordnung" if not fehler else f"LAN: {fehler} Fehler")
sys.exit(1 if fehler else 0)
