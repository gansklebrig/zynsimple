#!/usr/bin/env python3
"""zyngemeinsam.netz_lan – LAN (Kabel) für alle Apps (seit API 2; vorher dj/lan.py in ZynSimple, das jetzt nur weiterleitet).

ZynSimple – LAN-Anschluss (Netzwerkkabel) für alle Programme.

Zwei Teile:
  stand()       Kabel steckt ja/nein, IP, Geschwindigkeit – nur aus /sys und per ioctl, ohne nmcli, ohne Warten.
                Darf darum auch aus dem Tk-Faden gerufen werden (Mischpult, DJ-Pult, Zentrale, Wache).
  einrichten()  sorgt dafür, dass der NetworkManager den LAN-Anschluss bedient: Anschluss „unmanaged“ → verwaltet
                machen (nur, wenn kein anderer Dienst wie dhcpcd/ifupdown ihn bedient); kein Kabel-Profil → Profil „LAN“
                anlegen (DHCP, verbindet von selbst, gibt nie auf, Routen-Metrik 100 = LAN hat Vorrang vor WLAN,
                das WLAN bleibt trotzdem verbunden). Am WLAN und am Hotspot des Zynthian ändert sich nichts.
                Läuft aus install.sh und einmal je Start aus der Wache (dj/zynsimple-wache.sh). Mehrfach aufrufen
                ändert nichts mehr (idempotent). Ergebnis zusätzlich in /run/zynsimple-lan.json (Zentrale, Alles prüfen).

Aufruf:  lan.py stand        Stand als eine Zeile
         lan.py einrichten   prüfen und, wenn nötig, einrichten (Zeilen „LAN: …“; Rückgabe immer 0)
Für Tests: ZS_SYS_NET, ZS_LAN_GERAET, ZS_NM_CONF, ZS_NET_IF, ZS_DHCPCD_CONF, ZS_LAN_DHCPCD (1/0), ZS_LAN_STAND, ZS_NMCLI."""
import fcntl
import glob
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time

SYS_NET = os.environ.get("ZS_SYS_NET", "/sys/class/net")
NM_CONF = os.environ.get("ZS_NM_CONF", "/etc/NetworkManager")
NET_IF = os.environ.get("ZS_NET_IF", "/etc/network/interfaces")
DHCPCD_CONF = os.environ.get("ZS_DHCPCD_CONF", "/etc/dhcpcd.conf")
STAND_DATEI = os.environ.get("ZS_LAN_STAND", "/run/zynsimple-lan.json")
PROFIL = "LAN"
METRIK = "100"                    # WLAN hat beim NetworkManager 600 – kleiner = bevorzugt
UNSERE_CONF = "99-zynsimple-lan.conf"


# ---------------------------------------------------------------------------------------------------------
# Stand – ohne nmcli, ohne Warten
# ---------------------------------------------------------------------------------------------------------
def _lies(pfad):
    try:
        with open(pfad, encoding="ascii", errors="replace") as f:
            return f.read().strip()
    except OSError:                       # carrier ist bei abgeschaltetem Anschluss nicht lesbar (EINVAL)
        return None


def geraet(sys_net=None):
    """Name des Kabel-Anschlusses (eth0; neuere Systeme: end0) – „“, wenn es keinen gibt."""
    sys_net = sys_net or SYS_NET
    wunsch = os.environ.get("ZS_LAN_GERAET", "")
    if wunsch:
        return wunsch if os.path.isdir(os.path.join(sys_net, wunsch)) else ""
    for n in ("eth0", "end0"):
        if os.path.isdir(os.path.join(sys_net, n)):
            return n
    for p in sorted(glob.glob(os.path.join(sys_net, "*"))):
        n = os.path.basename(p)
        if n == "lo" or os.path.isdir(os.path.join(p, "wireless")) or not os.path.exists(os.path.join(p, "device")):
            continue
        if _lies(os.path.join(p, "type")) == "1":
            return n
    return ""


def ip_von(name):
    """IPv4-Adresse eines Anschlusses per ioctl (SIOCGIFADDR) – keine Wartezeit, kein Werkzeug."""
    if not name:
        return ""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            roh = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name[:15].encode()))
        finally:
            s.close()
        return socket.inet_ntoa(roh[20:24])
    except OSError:
        return ""


def stand(sys_net=None):
    """→ {da, geraet, kabel (True/False), ip, mbit, verbunden}"""
    sys_net = sys_net or SYS_NET
    g = geraet(sys_net)
    if not g:
        return {"da": False, "geraet": "", "kabel": False, "ip": "", "mbit": 0, "verbunden": False}
    basis = os.path.join(sys_net, g)
    kabel = _lies(os.path.join(basis, "carrier")) == "1"
    mbit = 0
    if kabel:
        try:
            mbit = max(0, int(_lies(os.path.join(basis, "speed")) or 0))
        except ValueError:
            mbit = 0
    ip = ""
    if kabel:                                      # „ip4“ gibt es nur im nachgebauten /sys der Tests
        ip = _lies(os.path.join(basis, "ip4")) if os.path.isfile(os.path.join(basis, "ip4")) else ip_von(g)
    return {"da": True, "geraet": g, "kabel": kabel, "ip": ip, "mbit": mbit, "verbunden": bool(kabel and ip)}


def text(st):
    """Kurztext ohne Symbol: „verbunden · IP … · 1000 Mbit/s“, „Kabel steckt – wartet auf eine Adresse“, „kein Kabel“."""
    if not st or not st.get("da"):
        return "kein LAN-Anschluss"
    if not st.get("kabel"):
        return "kein Kabel"
    if not st.get("ip"):
        return "Kabel steckt – wartet auf eine Adresse"
    return f"verbunden · IP {st['ip']}" + (f" · {st['mbit']} Mbit/s" if st.get("mbit") else "")


def zeile(st):
    return "🔌 LAN: " + text(st)


def bevorzugte_ip(ersatz=""):
    """Die IP, die man am Handy/PC eintippen soll: LAN, wenn ein Kabel steckt und eine Adresse da ist, sonst ersatz."""
    try:
        st = stand()
        return st["ip"] if st["verbunden"] else ersatz
    except Exception:
        return ersatz


def letzte_einrichtung():
    try:
        with open(STAND_DATEI, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------------------------------------
# Einrichten – nmcli, nur außerhalb der Oberfläche (install.sh, Wache)
# ---------------------------------------------------------------------------------------------------------
NMCLI = os.environ.get("ZG_NMCLI") or os.environ.get("ZS_NMCLI", "nmcli")


def _nm(*args, zeit=10):
    try:
        r = subprocess.run([NMCLI] + [str(a) for a in args], capture_output=True, text=True, timeout=zeit,
                           env=dict(os.environ, LC_ALL="C", LANG="C"), stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, "nmcli fehlt"
    except subprocess.TimeoutExpired:
        return 124, "keine Antwort vom NetworkManager"
    except OSError as e:
        return 126, str(e)


def _felder(z):
    erg, akt, i = [], "", 0
    while i < len(z):
        if z[i] == "\\" and i + 1 < len(z):
            akt += z[i + 1]
            i += 2
            continue
        if z[i] == ":":
            erg.append(akt)
            akt = ""
        else:
            akt += z[i]
        i += 1
    return erg + [akt]


def _dateitext(pfad):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read(200_000)
    except OSError:
        return ""


def ifupdown_bedient(name):
    """Steht der Anschluss in /etc/network/interfaces(.d)? Dann bedient ifupdown ihn – Finger weg."""
    muster = re.compile(r"^\s*(auto|allow-hotplug|iface)\s+(.*\s)?" + re.escape(name) + r"(\s|$)", re.M)
    for p in [NET_IF] + sorted(glob.glob(NET_IF + ".d/*")):
        if muster.search(_dateitext(p)):
            return p
    return ""


def dhcpcd_bedient(name):
    """Läuft dhcpcd und nimmt diesen Anschluss? (denyinterfaces/allowinterfaces in dhcpcd.conf beachten)"""
    erzwungen = os.environ.get("ZS_LAN_DHCPCD")
    if erzwungen is not None:
        aktiv = erzwungen == "1"
    else:
        aktiv = False
        for befehl in (["systemctl", "is-active", "--quiet", "dhcpcd"], ["pgrep", "-x", "dhcpcd"]):
            try:
                if subprocess.run(befehl, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0:
                    aktiv = True
                    break
            except (OSError, subprocess.TimeoutExpired):
                pass
    if not aktiv:
        return False
    conf = _dateitext(DHCPCD_CONF)
    for z in conf.splitlines():
        z = z.split("#")[0].split()
        if len(z) >= 2 and z[0] == "denyinterfaces" and any(re.fullmatch(m.replace("*", ".*"), name) for m in z[1:]):
            return False
        if len(z) >= 2 and z[0] == "allowinterfaces" and not any(re.fullmatch(m.replace("*", ".*"), name) for m in z[1:]):
            return False
    return True


def unmanaged_dateien(name):
    """NetworkManager-Einstellungen, die diesen Anschluss ausdrücklich ausnehmen (unmanaged-devices)."""
    erg = []
    for p in [os.path.join(NM_CONF, "NetworkManager.conf")] + sorted(glob.glob(os.path.join(NM_CONF, "conf.d", "*.conf"))):
        for z in _dateitext(p).splitlines():
            z = z.split("#")[0].strip()
            if z.replace(" ", "").startswith("unmanaged-devices="):
                werte = [w.strip() for w in z.split("=", 1)[1].split(";") if w.strip()]
                if any(w in ("*", "type:ethernet", "interface-name:" + name, "interface-name:*", name) or
                       (w.startswith("interface-name:") and re.fullmatch(w[15:].replace("*", ".*"), name)) for w in werte):
                    erg.append(p)
    return erg


def _verwaltet_machen(name, protokoll, nm):
    """Eigene NetworkManager-Einstellung (bleibt über Neustarts) + sofort umschalten."""
    d = os.path.join(NM_CONF, "conf.d")
    pfad = os.path.join(d, UNSERE_CONF)
    inhalt = (f"# ZynSimple: den LAN-Anschluss vom NetworkManager bedienen lassen (dj/lan.py)\n"
              f"[device-zynsimple-lan]\nmatch-device=interface-name:{name}\nmanaged=1\n")
    if os.path.isdir(d) and _dateitext(pfad) != inhalt:
        try:
            with open(pfad + ".neu", "w", encoding="utf-8") as f:
                f.write(inhalt)
            os.replace(pfad + ".neu", pfad)
            protokoll(f"NetworkManager-Einstellung {pfad} geschrieben")
        except OSError as e:
            protokoll(f"Einstellung nicht schreibbar ({e})")
    rc, aus = nm("dev", "set", name, "managed", "yes")
    return rc == 0, aus.strip()[-160:]


def einrichten(nm=None):
    """→ {"zustand": ok|angelegt|verwaltet|anderer-dienst|kein-nm|kein-anschluss|fehler, "geaendert": [...], "hinweise": [...]}"""
    nm = nm or _nm
    geaendert, hinweise = [], []
    erg = {"zustand": "ok", "geaendert": geaendert, "hinweise": hinweise, "zeit": int(time.time())}
    name = geraet()
    rc, aus = nm("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status")
    if rc != 0:
        erg["zustand"] = "kein-nm"
        hinweise.append("NetworkManager antwortet nicht (" + (aus.strip()[-120:] or str(rc)) + ") – nichts geändert")
        return erg
    eth_status_text = aus
    eth = [_felder(z) for z in aus.splitlines()]
    eth = [f for f in eth if len(f) >= 4 and f[1] == "ethernet"]
    if not name:
        name = eth[0][0] if eth else ""
    zeile_ = next((f for f in eth if f[0] == name), None)
    if not name or zeile_ is None:
        erg["zustand"] = "kein-anschluss"
        hinweise.append("kein LAN-Anschluss gefunden – nichts zu tun")
        return erg
    erg["geraet"] = name
    zustand = zeile_[2].strip()
    if zustand.startswith("unmanaged"):
        anderer = ifupdown_bedient(name)
        anderer = f"ifupdown ({anderer})" if anderer else ("dhcpcd" if dhcpcd_bedient(name) else "")
        if anderer:
            erg["zustand"] = "anderer-dienst"
            hinweise.append(f"{name} wird von {anderer} bedient, nicht vom NetworkManager – nichts geändert")
            return erg
        dateien = unmanaged_dateien(name)
        if dateien:
            hinweise.append(f"{name} ist in {', '.join(dateien)} ausgenommen – wird bei jedem Start wieder eingeschaltet")
        ok, text_ = _verwaltet_machen(name, hinweise.append, nm)
        if not ok:
            erg["zustand"] = "fehler"
            hinweise.append(f"{name} ließ sich nicht einschalten: {text_}")
            return erg
        geaendert.append(f"{name} wird jetzt vom NetworkManager bedient")
        erg["zustand"] = "verwaltet"
    rc, aus = nm("-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT,AUTOCONNECT-PRIORITY,ACTIVE", "con", "show")
    if rc != 0:
        erg["zustand"] = "fehler"
        hinweise.append("Profile nicht lesbar: " + aus.strip()[-120:])
        return erg
    profile = []
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) >= 6 and f[2] == "802-3-ethernet":
            rc2, aus2 = nm("-g", "connection.interface-name", "con", "show", f[1])
            an = aus2.strip() if rc2 == 0 else ""
            if an in ("", "--", name):
                profile.append({"name": f[0], "uuid": f[1], "auto": f[3] == "yes"})
    if profile:
        if not any(p["auto"] for p in profile):
            p = profile[0]
            rc, aus = nm("con", "modify", p["uuid"], "connection.autoconnect", "yes", "connection.autoconnect-retries", "0")
            if rc == 0:
                geaendert.append(f"Profil „{p['name']}“ verbindet jetzt von selbst")
                erg["zustand"] = "angelegt"
            else:
                hinweise.append(f"Profil „{p['name']}“ ließ sich nicht ändern: {aus.strip()[-120:]}")
        else:
            hinweise.append("Kabel-Profil „" + next(p["name"] for p in profile if p["auto"]) + "“ ist da – nichts geändert")
    else:
        rc, aus = nm("con", "add", "type", "ethernet", "ifname", name, "con-name", PROFIL,
                     "ipv4.method", "auto", "ipv6.method", "auto", "ipv4.route-metric", METRIK, "ipv6.route-metric", METRIK,
                     "connection.autoconnect", "yes", "connection.autoconnect-retries", "0", zeit=15)
        if rc != 0:
            erg["zustand"] = "fehler"
            hinweise.append("Profil „LAN“ ließ sich nicht anlegen: " + aus.strip()[-160:])
            return erg
        geaendert.append("Profil „LAN“ angelegt (verbindet von selbst, LAN vor WLAN, WLAN bleibt)")
        erg["zustand"] = "angelegt"
    # Kabel steckt schon, aber noch nicht verbunden? Gleich verbinden (sonst erst beim nächsten Einstecken)
    # Regel: solange schon eine Verbindung besteht (WLAN oder LAN), verbindet ZynSimple nie von selbst – dann übernimmt
    # das Profil (verbindet von selbst) beim nächsten Einstecken bzw. der NetworkManager.
    schon = [f[0] for f in (_felder(z) for z in eth_status_text.splitlines()) if len(f) >= 3 and f[2] == "connected"]
    if geaendert and stand().get("kabel") and schon:
        hinweise.append(f"Kabel steckt – {', '.join(schon)} ist schon verbunden: kein Verbinden von uns (das Profil verbindet von selbst)")
    elif geaendert and stand().get("kabel"):
        rc, aus = nm("dev", "connect", name, zeit=25)
        (geaendert if rc == 0 else hinweise).append("Kabel steckt: " + ("verbunden" if rc == 0 else "verbinden klappte nicht – " + aus.strip()[-100:]))
    return erg


def _merken(erg):
    try:
        with open(STAND_DATEI + ".neu", "w", encoding="utf-8") as f:
            json.dump(erg, f, ensure_ascii=False)
        os.replace(STAND_DATEI + ".neu", STAND_DATEI)
    except OSError:
        pass


def main(argv):
    if len(argv) > 1 and argv[1] == "einrichten":
        try:
            erg = einrichten()
        except Exception as e:                                     # nie den Start oder die Installation aufhalten
            erg = {"zustand": "fehler", "geaendert": [], "hinweise": [f"{type(e).__name__}: {e}"], "zeit": int(time.time())}
        _merken(erg)
        for t in erg["geaendert"]:
            print("LAN: ✓ " + t)
        for t in erg["hinweise"]:
            print("LAN: · " + t)
        return 0
    print(zeile(stand()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
