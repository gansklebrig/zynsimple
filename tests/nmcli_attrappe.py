"""Nachgestellter NetworkManager für Tests (kein echtes nmcli): Netze in der Nähe, gespeicherte Profile, verbinden.

    nm = NmAttrappe(); wlan._nm = nm; wlan.da = lambda: True
Richtiges Passwort für ein Netz: nm.passwoerter[ssid]. Offene Netze verbinden immer, Netze außer Reichweite nie.
nm.langsam = Sekunden, die „con up“ dauert (für Tests, dass die Oberfläche nicht wartet).
LAN: nm.eth = {"geraet": "eth0", "zustand": "unavailable" | "disconnected" | "unmanaged" | "connected", "profil": ""};
Kabel-Profile stehen mit "typ": "802-3-ethernet" in nm.profile (nm.kabel_profil(...) legt eins an)."""
import threading
import time
import uuid as _uuid


class NmAttrappe:
    def __init__(self):
        self.sperre = threading.Lock()
        self.aufrufe = []
        self.langsam = 0.0
        self.naehe = [("Heim", 80, "WPA2"), ("Proberaum", 55, "WPA2"), ("Café", 40, ""), ("Firma", 30, "WPA2 802.1X")]
        self.passwoerter = {"Heim": "heimpasswort", "Proberaum": "probe1234"}
        self.profile = {"u-heim": {"name": "Heim", "ssid": "Heim", "psk": "heimpasswort", "prio": 3, "auto": "yes", "mode": "infrastructure"}}
        self.aktiv = "u-heim"
        self.eth = {"geraet": "eth0", "zustand": "unavailable", "profil": ""}

    def kabel_profil(self, name="Wired connection 1", auto="yes", ifname=""):
        u = str(_uuid.uuid4())
        self.profile[u] = {"name": name, "typ": "802-3-ethernet", "auto": auto, "prio": 0, "ifname": ifname, "ssid": "", "mode": ""}
        return u

    def __call__(self, *a, zeit=20):
        a = tuple(str(x) for x in a)
        with self.sperre:
            self.aufrufe.append(a)
        sch = lambda t: str(t).replace("\\", "\\\\").replace(":", "\\:")  # noqa: E731
        if a[:2] == ("-t", "-f") and a[2].startswith("NAME,UUID") and a[3:] == ("con", "show"):
            return 0, "".join(f"{sch(p['name'])}:{u}:{p.get('typ', '802-11-wireless')}:{p['auto']}:{p['prio']}:"
                              f"{'yes' if u == self.aktiv else 'no'}\n" for u, p in self.profile.items())
        if a[0] == "-g" and a[1] == "connection.interface-name" and a[2:4] == ("con", "show"):
            p = self.profile.get(a[4])
            return (0, p.get("ifname", "") + "\n") if p else (10, "no such connection")
        if a[0] == "-g" and a[2:4] == ("con", "show"):
            p = self.profile.get(a[4])
            return (0, f"{sch(p['ssid'])}\n{p['mode']}\n-1\n") if p else (10, "no such connection")
        if a == ("-t", "radio", "wifi"):
            return 0, "enabled\n"
        if a[:6] == ("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list"):
            if self.langsam and "yes" in a:
                time.sleep(self.langsam)
            jetzt = self.profile.get(self.aktiv, {}).get("ssid")
            return 0, "".join(f"{'*' if s == jetzt else ' '}:{sch(s)}:{st}:{se}\n" for s, st, se in self.naehe)
        if a[:5] == ("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status"):
            p = self.profile.get(self.aktiv)
            e = self.eth
            return 0, ((f"wlan0:wifi:connected:{sch(p['name'])}\n" if p else "wlan0:wifi:disconnected:\n")
                       + (f"{e['geraet']}:ethernet:{e['zustand']}:{sch(e['profil'])}\n" if e else "") + "lo:loopback:unmanaged:\n")
        if a[:2] == ("dev", "set") and a[3:] == ("managed", "yes"):
            if not self.eth or a[2] != self.eth["geraet"]:
                return 10, "Error: Device not found."
            self.eth["zustand"] = "unavailable"
            return 0, ""
        if a[:2] == ("dev", "connect"):
            return 0, "Device successfully activated"
        if a[:4] == ("con", "add", "type", "ethernet"):
            d = dict(zip(a[4::2], a[5::2]))
            u = str(_uuid.uuid4())
            self.profile[u] = {"name": d["con-name"], "typ": "802-3-ethernet", "auto": d.get("connection.autoconnect", "yes"), "prio": 0,
                               "ifname": d.get("ifname", ""), "ssid": "", "mode": "", "werte": d}
            return 0, f"Connection '{d['con-name']}' ({u}) successfully added.\n"
        if a[:2] == ("-g", "IP4.ADDRESS"):
            return 0, ("192.168.178.42/24\n" if a[-1] == "wlan0" and self.aktiv else "")
        if a[:2] == ("con", "add"):
            d = dict(zip(a[2::2], a[3::2]))
            u = str(_uuid.uuid4())
            self.profile[u] = {"name": d["con-name"], "ssid": d["ssid"], "psk": d.get("wifi-sec.psk"), "prio": 0,
                               "auto": d.get("connection.autoconnect", "yes"), "mode": "infrastructure"}
            return 0, f"Connection '{d['con-name']}' ({u}) successfully added.\n"
        if "up" in a and "con" in a:
            u = a[-1]
            if self.langsam:
                time.sleep(self.langsam)
            p = self.profile.get(u)
            if not p:
                return 10, "Error: unknown connection"
            if p["ssid"] not in [s for s, _, _ in self.naehe]:
                return 10, "Error: No network with SSID found."
            richtig = self.passwoerter.get(p["ssid"])
            if richtig is not None and p.get("psk") != richtig:
                self.aktiv = None
                return 4, "Error: Connection activation failed: Secrets were required, but not provided."
            self.aktiv = u
            return 0, "Connection successfully activated"
        if a[:2] == ("con", "modify"):
            p = self.profile.get(a[2])
            if not p:
                return 10, "no such connection"
            d = dict(zip(a[3::2], a[4::2]))
            if "connection.autoconnect-priority" in d:
                p["prio"] = int(d["connection.autoconnect-priority"])
            if "connection.autoconnect" in d:
                p["auto"] = d["connection.autoconnect"]
            if "connection.autoconnect-retries" in d:
                p["retries"] = d["connection.autoconnect-retries"]
            return 0, "ok"
        if a[:2] == ("con", "delete"):
            self.profile.pop(a[2], None)
            return 0, "ok"
        return 1, "unbekannt: " + " ".join(a)
