#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zyngemeinsam.netz_ap – das eigene WLAN des Zynthian (Zugangspunkt), für Orte ohne WLAN und ohne Internet.

Warum: Im Proberaum ohne WLAN hängt der Zynthian sonst im Handy-Hotspot – dort ändert sich die Adresse, „zynthian.local“
geht am Handy nicht, und manche Hotspots trennen die Geräte voneinander. Mit dem eigenen WLAN hat der Zynthian immer
dieselbe Adresse (10.42.0.1); das Handy verbindet sich mit „Zynthian“ und öffnet die Zentrale (:8091) oder die
Handy-Seite (:8090). Kein Internet nötig.

Schalter (eine Datei für alle Programme, DATEI), vier Stellungen:
  aus     nie ein eigenes WLAN.
  auto    (Standard) nur, wenn kein bekanntes WLAN verbunden ist: etwa 60 s ohne WLAN (beim Start oder nachdem das Netz
          weg ist) → eigenes WLAN an. Ein LAN-Kabel zählt nicht – dann läuft das eigene WLAN neben dem LAN.
          Ein bekanntes WLAN hat Vorrang: hängt am eigenen WLAN (auf dem eingebauten Chip) 15 Minuten lang kein Gerät
          und spielt nichts (und der Auftritts-Modus ist aus), schaut er bis zu 45 s, ob ein bekanntes Netz da ist.
  an      immer an. Fehlt ein zweiter Funk (USB-WLAN-Stick), übernimmt das eigene WLAN den eingebauten Chip – eine
          WLAN-Verbindung (z. B. Handy-Hotspot) endet dann. LAN bleibt.
  teilen  wie „an“, dazu Internet teilen: Handys im eigenen WLAN kommen über LAN/WLAN des Zynthian ins Internet.
          Sonst (Standard) sperrt die Wache das Weiterleiten (nft, sonst ip_forward=0) – Handys nutzen dann ihr Mobilnetz.
Dazu „gleichzeitig“ (Versuch, Standard aus): eigenes WLAN UND WLAN-Verbindung auf dem eingebauten Chip über eine zweite,
virtuelle Schnittstelle uap0 (nur auf dem Kanal des verbundenen Netzes). Klappt es nicht, geht er sauber zurück (uap0
weg, 30 Minuten kein neuer Versuch) und sagt warum.

Welcher Funk macht was (die Wache entscheidet und sagt warum, stand()["grund"]):
  1. USB-WLAN-Stick, der Zugangspunkt kann → eigenes WLAN auf dem Stick, der eingebaute Chip bleibt fürs WLAN.
  2. eingebauter Chip ist frei (kein WLAN verbunden, z. B. nur LAN) → eigenes WLAN auf dem Chip.
  3. Stick ohne Zugangspunkt-Fähigkeit → eigenes WLAN auf dem Chip, bekannte Netze verbindet der NetworkManager auf dem Stick.
  4. „gleichzeitig“ an → uap0 neben der WLAN-Verbindung (Versuch).
  5. sonst: „an“/„teilen“ übernehmen den Chip; „auto“ lässt das eigene WLAN aus (Grund steht im Bild).

Auftrittssicher: Alles läuft in EINEM Hintergrund-Faden (Wache) im Dienst der Zentrale, nmcli/iw/nft als eigene Prozesse
mit nice 10 und Zeitgrenzen. Am Ton-Weg (JACK, ALSA, I2S/USB-Audio) ändert sich nichts – umgeschaltet wird nur der Funk.
Die Wache schaut sparsam: alle 2 s eine Dateizeit und /sys, nmcli höchstens alle 5 s (solange nichts entschieden ist)
bzw. alle 30 s.

Für Apps:  from zyngemeinsam import netz_ap
    netz_ap.lesen()                → {"modus", "gleichzeitig", "ssid", "passwort"} (Passwort beim ersten Mal erzeugt)
    netz_ap.modus_setzen("auto")   → Text (die Wache reagiert binnen ~2 s) · gleichzeitig_setzen(True/False)
    netz_ap.stand_lesen()          → was die Wache zuletzt gemeldet hat (aktiv, geraet, text, grund …), ohne nmcli
    netz_ap.wlan_qr_text(e)        → „WIFI:T:WPA;S:Zynthian;P:…;;“ für den QR-Code zum Verbinden
    netz_ap.adressen()             → alle eigenen IPv4-Adressen [{geraet, ip}] (ip -4, Zeitgrenze 2 s)
    netz_ap.diagnose()             → Selbstdiagnose im Klartext {"ok", "kurz", "zeilen", "rat"} aus dem Stand der Wache
    netz_ap.anfrage_merken(ip, p)  → die Zentrale meldet jede Anfrage; aus 10.42.0.x wird gemerkt (wann, von wem)
Protokoll auf der Karte: LOG (eigenes-wlan.log im ZynSimple-Ordner) – Schalten, Fehler, Selbstdiagnose bei Änderung.
Für Tests: ZG_EIGENES_WLAN, ZG_EIGENES_WLAN_STAND, ZG_PROC_ARP, ZG_SYS_NET, ZS_SPIELT, ZS_AUFTRITT;
_nm, _iw, _nft, _usb, _kann_ap austauschbar."""
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time

try:
    from . import netz as _netz
except ImportError:                                   # als einzelne Datei geladen
    _netz = None

DATEI = os.environ.get("ZG_EIGENES_WLAN", "/zynthian/zynthian-my-data/eigenes-wlan.json")
STAND = os.environ.get("ZG_EIGENES_WLAN_STAND", "/run/zynsimple-eigenes-wlan.json")
ARP = os.environ.get("ZG_PROC_ARP", "/proc/net/arp")
SYS_NET = os.environ.get("ZG_SYS_NET", "/sys/class/net")
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
NMCLI = os.environ.get("ZG_NMCLI") or os.environ.get("ZS_NMCLI", "nmcli")
IW = os.environ.get("ZG_IW", "iw")
NFT = os.environ.get("ZG_NFT", "nft")
# Protokoll auf der Karte (eine *.log im ZynSimple-Ordner → geht mit jedem Fehlerbericht und „Alle Meldungen“ mit).
# Bis 11.68 stand das nur im Journal des Dienstes – in den Berichten vom 13.12.2026 fehlte deshalb jede Spur.
LOG = os.environ.get("ZG_EIGENES_WLAN_LOG") or (                       # Tests stellen DATEI um → Protokoll gleich daneben
    os.path.join(os.path.dirname(DATEI), "eigenes-wlan.log") if os.environ.get("ZG_EIGENES_WLAN")
    else "/zynthian/zynthian-my-data/zynsimple/eigenes-wlan.log")
LOG_MAX = 200_000
PACHT = os.environ.get("ZG_DNSMASQ_PACHT", "/var/lib/NetworkManager/dnsmasq-{geraet}.leases")
PROC = os.environ.get("ZG_PROC", "/proc")

PROFIL = "Zynthian-WLAN"                 # Name des NetworkManager-Profils
SSID = "Zynthian"
ADRESSE = "10.42.0.1"                    # feste Adresse des Zynthian im eigenen WLAN
VIRTUELL = "uap0"                        # zweite Schnittstelle auf dem eingebauten Chip (Versuch „gleichzeitig“)
NFT_TABELLE = "zynthian_ap"
MODI = ("aus", "auto", "an", "teilen")
MODUS_TEXT = {"aus": "aus", "auto": "automatisch", "an": "immer an", "teilen": "immer an + Internet teilen"}
WARTEN_S = 60.0                          # so lange ohne WLAN, dann geht (bei „auto“) das eigene auf
PROBE_ALLE_S = 15 * 60.0                 # bei „auto“: so lange ohne Gerät im eigenen WLAN, dann bekannte Netze probieren
PROBE_DAUER_S = 45.0                     # so lange darf ein bekanntes Netz zum Verbinden brauchen
VERSUCH_PAUSE_S = 30 * 60.0              # nach einem gescheiterten „gleichzeitig“: so lange nicht wieder versuchen
FEHLER_PAUSEN_S = (60.0, 120.0, 300.0, 900.0, 1800.0)   # geht es nicht an: immer seltener versuchen (keine Dauerschleife)
PROBE_MAX_FACH = 4                       # findet die Probe kein bekanntes Netz: 15 → 30 → 60 min (nie öfter das WLAN kappen)
PRUEF_ALLE_S = 300.0                     # Selbsttest höchstens so oft (und sofort, wenn sich etwas ändert)
SPIELT_RUHE_S = 180.0
WORTE = ("glut", "takt", "gans", "funke", "bass", "hall", "echo", "klang", "loop", "puls", "welle", "drone", "flamme", "sinus")


# ---------------------------------------------------------------------------------------------------------
# Einstellung (eine Datei für alle Programme)
# ---------------------------------------------------------------------------------------------------------
def passwort_neu():
    """Gut abzutippen (am Handy), 13–16 Zeichen, ohne verwechselbare Zeichen: „glut-takt-4827“."""
    a, b = secrets.choice(WORTE), secrets.choice(WORTE)
    while b == a:
        b = secrets.choice(WORTE)
    return f"{a}-{b}-{secrets.randbelow(9000) + 1000}"


def _schreiben(pfad, daten):
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    tmp = f"{pfad}.{os.getpid()}.{threading.get_ident()}.neu"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
    os.replace(tmp, pfad)


def _datei_lesen(pfad):
    """→ dict oder None (fehlt, leer, kaputt, falscher Inhalt)"""
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def protokoll(text):
    """Eine Zeile ins Protokoll auf der Karte (klein gehalten: ab LOG_MAX wandert es nach .log.1). Nie eine Ausnahme."""
    try:
        os.makedirs(os.path.dirname(LOG) or ".", exist_ok=True)
        try:
            if os.path.getsize(LOG) > LOG_MAX:
                os.replace(LOG, LOG + ".1")
        except OSError:
            pass
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(text).replace("\n", " ¶ ") + "\n")
    except OSError:
        pass


_sperre = threading.Lock()
FELDER = ("modus", "gleichzeitig", "ssid", "passwort")


def lesen():
    """→ {"modus", "gleichzeitig", "ssid", "passwort"}; fehlt etwas, wird es ergänzt und gespeichert.
    Ist die Datei unlesbar (Stromausfall beim Schreiben, kaputte Karte), gilt die Sicherung DATEI.bak – sonst bekäme
    das eigene WLAN ein neues Zufalls-Passwort, und kein Handy käme mehr von selbst hinein."""
    with _sperre:
        d = _datei_lesen(DATEI)
        aus_sicherung = False
        if d is None:
            b = _datei_lesen(DATEI + ".bak")
            if b is not None and isinstance(b.get("passwort"), str) and 8 <= len(b["passwort"]) <= 63:
                d, aus_sicherung = b, True
                if os.path.exists(DATEI):
                    protokoll("Einstellung eigenes-wlan.json war unlesbar – Sicherung (.bak) genommen, Passwort bleibt")
            else:
                if os.path.exists(DATEI):
                    protokoll("Einstellung eigenes-wlan.json war unlesbar und es gibt keine Sicherung – neues Passwort")
                d = {}
        neu = dict(d)
        if neu.get("modus") not in MODI:
            neu["modus"] = "auto"
        neu["gleichzeitig"] = neu.get("gleichzeitig") is True
        if not isinstance(neu.get("ssid"), str) or not 1 <= len(neu["ssid"].encode()) <= 32:
            neu["ssid"] = SSID
        pw = neu.get("passwort")
        if not isinstance(pw, str) or not 8 <= len(pw) <= 63:
            neu["passwort"] = passwort_neu()
        if neu != d or aus_sicherung:
            try:
                _schreiben(DATEI, neu)
            except OSError:
                pass                                  # Karte voll/schreibgeschützt: gilt trotzdem für diesen Lauf
        if _datei_lesen(DATEI + ".bak") != neu:       # Sicherung nachziehen (nur wenn sich etwas geändert hat)
            try:
                _schreiben(DATEI + ".bak", neu)
            except OSError:
                pass
        return {k: neu[k] for k in FELDER}


def _aendern(**werte):
    e = lesen()
    with _sperre:
        e.update(werte)
        _schreiben(DATEI, e)
        try:
            _schreiben(DATEI + ".bak", e)
        except OSError:
            pass
    return e


def modus_setzen(modus):
    if modus not in MODI:
        raise ValueError("Eigenes WLAN: aus, automatisch, immer an oder immer an + Internet teilen")
    e = _aendern(modus=modus)
    return {"aus": "📡 Eigenes WLAN aus – der Zynthian nutzt nur bekannte Netze",
            "auto": "📡 Eigenes WLAN automatisch – geht auf, wenn 60 s kein bekanntes WLAN da ist",
            "an": "📡 Eigenes WLAN „%s“ immer an (dauert ein paar Sekunden)" % e["ssid"],
            "teilen": "📡 Eigenes WLAN „%s“ immer an, Handys bekommen Internet über den Zynthian" % e["ssid"]}[modus]


def gleichzeitig_setzen(an):
    _aendern(gleichzeitig=bool(an))
    return ("📡 Versuch: eigenes WLAN und WLAN-Verbindung zugleich auf dem eingebauten Chip" if an
            else "📡 Ein Chip, eine Aufgabe (sicher)")


def modus_weiter(modus):
    """Antippen im Mischpult: automatisch → immer an → an + teilen → aus → automatisch"""
    return {"auto": "an", "an": "teilen", "teilen": "aus", "aus": "auto"}.get(modus, "auto")


def wlan_qr_text(e=None):
    """Text für den QR-Code „mit dem WLAN verbinden“ (Android-Kamera und iPhone-Kamera verstehen ihn)."""
    e = e or lesen()
    sch = lambda t: re.sub(r'([\\;,:"])', r"\\\1", str(t))  # noqa: E731
    return f"WIFI:T:WPA;S:{sch(e['ssid'])};P:{sch(e['passwort'])};;"


def stand_lesen():
    """Was die Wache zuletzt gemeldet hat – nur eine kleine Datei, kein nmcli (für Oberflächen)."""
    try:
        with open(STAND, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------------------------------------
# Befehle (nmcli, iw, nft) – mit nice 10 und Zeitgrenze
# ---------------------------------------------------------------------------------------------------------
def _befehl(prog, args, zeit):
    vorne = ["nice", "-n", "10"] if shutil.which("nice") else []
    try:
        r = subprocess.run(vorne + [prog] + [str(a) for a in args], capture_output=True, text=True, timeout=zeit,
                           env=dict(os.environ, LC_ALL="C", LANG="C"), stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, f"{os.path.basename(prog)} fehlt"
    except subprocess.TimeoutExpired:
        return 124, f"keine Antwort von {os.path.basename(prog)}"
    except OSError as e:
        return 126, str(e)


def _nm(*args, zeit=20):
    return _befehl(NMCLI, args, zeit)


def _iw(*args, zeit=8):
    return _befehl(IW, args, zeit)


def _nft(*args, zeit=8):
    return _befehl(NFT, args, zeit)


def _felder(z):
    if _netz is not None:
        return _netz._felder(z)
    return [t.replace("\\:", ":") for t in re.split(r"(?<!\\):", z)]


def _usb(geraet):
    """Hängt dieser Funk am USB (zweiter WLAN-Stick)?"""
    try:
        return "/usb" in os.path.realpath(os.path.join(SYS_NET, geraet, "device"))
    except OSError:
        return False


_ap_faehig = {}


def _kann_ap(geraet):
    """Kann dieser Funk einen Zugangspunkt aufspannen? (iw phy … info → „Supported interface modes: * AP“; gemerkt)"""
    if geraet in _ap_faehig:
        return _ap_faehig[geraet]
    phy = ""
    try:
        with open(os.path.join(SYS_NET, geraet, "phy80211", "name"), encoding="utf-8") as f:
            phy = f.read().strip()
    except OSError:
        pass
    if not phy:
        return True                                   # unbekannt → versuchen; scheitert es, merkt sich die Wache das
    rc, aus = _iw("phy", phy, "info")
    if rc != 0:
        return True
    ok, drin = False, False
    for z in aus.splitlines():
        if "Supported interface modes:" in z:
            drin = True
            continue
        if drin:
            m = re.match(r"^\s*\*\s*(\S+)\s*$", z)
            if not m:
                break
            ok = ok or m.group(1) == "AP"
    _ap_faehig[geraet] = ok
    return ok


def funke():
    """Alle WLAN-Funke → [{"geraet", "art": ap · client · verbindet · getrennt, "profil", "usb"}] oder None (nmcli weg)."""
    rc, aus = _nm("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status", zeit=8)
    if rc != 0:
        return None
    erg = []
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) < 4 or f[1] != "wifi":
            continue
        st, profil = f[2].strip(), f[3]
        if st == "connected" or st.startswith("connected "):
            art = "ap" if profil == PROFIL else "client"
        elif st.startswith("connecting") or st in ("prepare", "config", "ip-config", "need-auth", "deactivating"):
            art = "verbindet"
        else:
            art = "getrennt"                          # disconnected · unavailable · unmanaged
        erg.append({"geraet": f[0], "art": art, "profil": profil if art != "getrennt" else "", "zustand": st,
                    "usb": f[0] != VIRTUELL and _usb(f[0])})
    return erg


def zustand():
    """Kurzform für einen Funk (für ältere Aufrufer): der mit dem eigenen WLAN, sonst der eingebaute."""
    fs = funke()
    if fs is None:
        return {"geraet": "", "art": "fehlt", "profil": "", "grund": "nmcli antwortet nicht"}
    for f in fs:
        if f["art"] == "ap":
            return f
    for f in fs:
        if not f["usb"] and f["geraet"] != VIRTUELL:
            return f
    return fs[0] if fs else {"geraet": "", "art": "fehlt", "profil": "", "grund": "kein WLAN-Gerät gefunden"}


def _profile():
    """Namen aller gespeicherten Profile → {name: typ}"""
    rc, aus = _nm("-t", "-f", "NAME,TYPE", "con", "show", zeit=8)
    if rc != 0:
        return None
    erg = {}
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) >= 2:
            erg[f[0]] = f[1]
    return erg


def bekannte_netze():
    """Gibt es überhaupt ein bekanntes WLAN, das sich zu suchen lohnt? (ohne das eigene und ohne andere Hotspot-Profile)"""
    p = _profile() or {}
    return [n for n, t in p.items() if t in ("802-11-wireless", "wifi") and n != PROFIL and not n.lower().endswith("-ap")]


def _kanal(geraet):
    """Kanal des verbundenen WLANs (iw dev … info) → (Kanal, Band „bg“/„a“) oder (0, "")"""
    rc, aus = _iw("dev", geraet, "info")
    m = re.search(r"channel\s+(\d+)\s+\((\d+)\s*MHz", aus or "")
    if rc != 0 or not m:
        return 0, ""
    return int(m.group(1)), ("a" if int(m.group(2)) > 4000 else "bg")


def profil_sicherstellen(e, geraet, kanal=0, band="bg"):
    """Das NetworkManager-Profil des eigenen WLANs anlegen bzw. Gerät/Kanal/Name/Passwort nachziehen. → (ok, Text)"""
    p = _profile()
    if p is None:
        return False, "Die WLAN-Verwaltung (nmcli) antwortet nicht"
    # Kanal 0 („automatisch“) nimmt nmcli nicht an, sobald ein Band gesetzt ist: „'0' is not a valid channel“ – so ging
    # das eigene WLAN am 7.12.2026 gar nicht an. Automatisch = Wert leeren (nmcli setzt den Grundwert).
    funk = ["connection.interface-name", geraet, "802-11-wireless.band", band or "bg",
            "802-11-wireless.channel", str(int(kanal)) if kanal else ""]
    if PROFIL in p:
        rc, aus = _nm("con", "modify", PROFIL, *funk, "802-11-wireless.ssid", e["ssid"], "wifi-sec.psk", e["passwort"], zeit=10)
        if rc == 0:
            return True, ""
        # Ein altes Profil, das sich nicht mehr ändern lässt (z. B. mit Kanal 0 aus einer älteren Fassung): neu anlegen
        _nm("con", "delete", PROFIL, zeit=10)
    neu_funk = funk[2:] if kanal else funk[2:4]          # automatisch: Kanal beim Anlegen gar nicht erst nennen
    rc, aus = _nm("con", "add", "type", "wifi", "ifname", geraet, "con-name", PROFIL,
                  "autoconnect", "no", "ssid", e["ssid"], "802-11-wireless.mode", "ap", *neu_funk,
                  "ipv4.method", "shared", "ipv4.addresses", ADRESSE + "/24", "ipv6.method", "disabled",
                  "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.proto", "rsn", "wifi-sec.pairwise", "ccmp",
                  "wifi-sec.group", "ccmp", "wifi-sec.psk", e["passwort"], zeit=15)
    return rc == 0, ("" if rc == 0 else "Eigenes WLAN ließ sich nicht anlegen: " + aus.strip()[-160:].replace(e["passwort"], "•••"))


def ap_an(e, geraet="wlan0", kanal=0, band="bg"):
    ok, text = profil_sicherstellen(e, geraet, kanal, band)
    if not ok:
        return False, text
    rc, aus = _nm("-w", "25", "con", "up", "id", PROFIL, "ifname", geraet, zeit=35)
    if rc == 0:
        return True, f"Eigenes WLAN „{e['ssid']}“ ist an ({geraet}) · {ADRESSE}"
    return False, "Eigenes WLAN ging nicht an: " + aus.strip()[-160:].replace(e["passwort"], "•••")


def ap_aus():
    rc, aus = _nm("-w", "15", "con", "down", "id", PROFIL, zeit=25)
    return rc == 0, ("Eigenes WLAN ist aus" if rc == 0 else "Eigenes WLAN ging nicht aus: " + aus.strip()[-160:])


def virtuell_anlegen(intern):
    """uap0 neben der WLAN-Verbindung auf dem eingebauten Chip (Versuch)."""
    if os.path.exists(os.path.join(SYS_NET, VIRTUELL)):
        return True, ""
    rc, aus = _iw("dev", intern, "interface", "add", VIRTUELL, "type", "__ap")
    if rc != 0:
        return False, "Der Chip lässt keine zweite Schnittstelle zu: " + aus.strip()[-120:]
    _nm("dev", "set", VIRTUELL, "managed", "yes", zeit=8)
    return True, ""


def virtuell_weg():
    if os.path.exists(os.path.join(SYS_NET, VIRTUELL)):
        _iw("dev", VIRTUELL, "del")


def weitergabe(geraet, teilen):
    """Internet an Handys im eigenen WLAN weitergeben (teilen=True) oder sperren (Standard). → Text"""
    if teilen:
        _nft("delete", "table", "inet", NFT_TABELLE)
        return "Internet wird geteilt"
    rc, _ = _nft("add", "table", "inet", NFT_TABELLE)
    if rc == 0:
        _nft("add", "chain", "inet", NFT_TABELLE, "vor", "{ type filter hook forward priority -10 ; }")
        _nft("flush", "chain", "inet", NFT_TABELLE, "vor")
        rc, _ = _nft("add", "rule", "inet", NFT_TABELLE, "vor", "iifname", f'"{geraet}"', "drop")
    if rc == 0:
        return "kein Internet für Handys (gesperrt)"
    rc, _ = _befehl("sysctl", ["-q", "-w", "net.ipv4.ip_forward=0"], 5)
    return "kein Internet für Handys (Weiterleiten aus)" if rc == 0 else "Weitergabe ließ sich nicht sperren"


def gaeste(geraet):
    """Wie viele Geräte hängen gerade am eigenen WLAN? (ARP-Tabelle, ohne Befehl)"""
    return len(gaeste_liste(geraet))


def gaeste_liste(geraet):
    """Welche Geräte hängen am eigenen WLAN? → sortierte Adressen (ARP-Tabelle und DHCP-Vergaben von dnsmasq, ohne Befehl)"""
    ips = set()
    try:
        with open(ARP, encoding="utf-8") as f:
            for z in f.read().splitlines()[1:]:
                t = z.split()
                if len(t) >= 6 and t[5] == geraet and t[2] != "0x0" and t[3] != "00:00:00:00:00:00":
                    ips.add(t[0])
    except OSError:
        pass
    return sorted(ips)


def pacht(geraet, jetzt=None):
    """Adressen, die dnsmasq (DHCP des NetworkManager) gerade vergeben hat → Liste oder None (Datei fehlt)."""
    jetzt = time.time() if jetzt is None else jetzt
    try:
        with open(PACHT.format(geraet=geraet), encoding="utf-8") as f:
            zeilen = f.read().splitlines()
    except OSError:
        return None
    erg = []
    for z in zeilen:
        t = z.split()
        if len(t) >= 3 and t[0].isdigit() and (int(t[0]) == 0 or int(t[0]) > jetzt):
            erg.append(t[2])
    return erg


def dnsmasq_laeuft(geraet):
    """Läuft der DHCP-/DNS-Helfer des NetworkManager für dieses Gerät? → True · False · None (nicht feststellbar)"""
    try:
        namen = [n for n in os.listdir(PROC) if n.isdigit()]
    except OSError:
        return None
    gesehen = False
    for n in namen:
        try:
            with open(os.path.join(PROC, n, "cmdline"), "rb") as f:
                teile = f.read(4096).split(b"\0")
        except OSError:
            continue
        gesehen = True
        if teile and os.path.basename(teile[0]) == b"dnsmasq" and any(geraet.encode() in t for t in teile[1:]):
            return True
    return False if gesehen else None


def selbsttest(port=8091, zeit=2.0, adresse=None):
    """Antwortet die Zentrale auf der Adresse des eigenen WLANs? Eigene Anfrage VON 10.42.0.1 AN 10.42.0.1:port/api/ping.
    Das beweist: Adresse liegt an, der Dienst lauscht dort und antwortet. Es beweist NICHT den Funkweg zum Handy.
    → (ok, Text)"""
    import socket
    adresse = adresse or ADRESSE
    t0 = time.monotonic()
    try:
        with socket.create_connection((adresse, int(port)), timeout=zeit, source_address=(adresse, 0)) as sk:
            sk.settimeout(zeit)
            sk.sendall(b"GET /api/ping HTTP/1.0\r\nHost: " + adresse.encode() + b"\r\n\r\n")
            roh = b""
            while len(roh) < 65536:
                teil = sk.recv(4096)
                if not teil:
                    break
                roh += teil
    except OSError as e:
        return False, f"keine Antwort auf {adresse}:{port} ({e.__class__.__name__}: {str(e)[:60]})"
    ms = int((time.monotonic() - t0) * 1000)
    if roh.startswith(b"HTTP/") and b" 200 " in roh[:16] and b'"zynthian"' in roh:
        return True, f"antwortet auf {adresse}:{port} ({ms} ms)"
    return False, f"falsche Antwort auf {adresse}:{port}: {roh[:40]!r}"


def firewall_sperrt():
    """Gibt es eine Firewall-Kette für eingehende Verbindungen, die alles verwirft? → Text oder "" (nichts gefunden/kein nft)"""
    rc, aus = _nft("list", "ruleset", zeit=5)
    if rc != 0:
        return ""
    tabelle = ""
    for z in aus.splitlines():
        m = re.match(r"^\s*table\s+(\S+\s+\S+)", z)
        if m:
            tabelle = m.group(1)
        if re.search(r"hook\s+input\b.*policy\s+drop", z):
            return f"Firewall-Tabelle „{tabelle}“ verwirft eingehende Verbindungen (policy drop)"
    return ""


# Anfragen aus dem eigenen WLAN: die Zentrale meldet jede (anfrage_merken) – so sieht man am Gerät, ob das Handy ankommt.
_anfragen = {"zeit": 0.0, "ip": "", "pfad": "", "anzahl": 0, "ips": []}
_anfragen_sperre = threading.Lock()


def im_eigenen_netz(ip):
    return isinstance(ip, str) and ip.startswith(ADRESSE.rsplit(".", 1)[0] + ".") and ip != ADRESSE


def anfrage_merken(ip, pfad=""):
    """Von der Zentrale bei jeder Anfrage gerufen (billig: ein Vergleich). Merkt Anfragen aus 10.42.0.x."""
    if not im_eigenen_netz(ip):
        return False
    with _anfragen_sperre:
        neu = ip not in _anfragen["ips"]
        if neu:
            _anfragen["ips"] = (_anfragen["ips"] + [ip])[-16:]
        _anfragen.update(zeit=time.time(), ip=ip, pfad=str(pfad)[:60], anzahl=_anfragen["anzahl"] + 1)
    if neu:
        protokoll(f"erste Anfrage aus dem eigenen WLAN: {ip} {str(pfad)[:60]}")
    w = _wache
    if w is not None:
        w.anfrage_gesehen(neu)
    return True


def anfragen():
    with _anfragen_sperre:
        return dict(_anfragen, ips=list(_anfragen["ips"]))


def _vor(sek):
    sek = max(0, int(sek))
    if sek < 90:
        return f"vor {sek} s"
    if sek < 5400:
        return f"vor {sek // 60} min"
    return f"vor {sek // 3600} h"


def diagnose(st=None, jetzt=None):
    """Selbstdiagnose im Klartext aus dem Stand der Wache → {"ok": True/False/None, "kurz": eine Zeile, "zeilen": [...],
    "rat": was zu tun ist, "rat_kurz": dasselbe in einer Zeile fürs Display}. Liest nur die Stand-Datei – für Mischpult (Einstellungen → WLAN), Zentrale und Fehlerbericht."""
    st = stand_lesen() if st is None else st
    jetzt = time.time() if jetzt is None else jetzt
    if not st:
        return {"ok": None, "kurz": "Wache des eigenen WLANs meldet sich nicht (Dienst der Zentrale läuft nicht?)",
                "zeilen": ["✗ kein Stand der Wache – läuft der Dienst zynsimple-zentrale?"],
                "rat": "Gerät neu starten; bleibt es so: Fehlerbericht senden.", "rat_kurz": "→ neu starten, sonst Fehlerbericht senden"}
    alt = jetzt - float(st.get("zeit") or 0)
    zeilen, rat, ok, rat_kurz = [], "", True, ""
    if alt > 120:
        zeilen.append(f"⚠ Stand ist {_vor(alt)[4:]} alt – die Wache (Dienst der Zentrale) steht")
        ok = None
    if not st.get("aktiv"):
        grund = st.get("grund") or st.get("text") or "aus"
        zeilen.append(f"○ Eigenes WLAN ist nicht an: {grund}")
        if st.get("fehler"):
            zeilen.append("✗ " + st["fehler"])
        return {"ok": False if st.get("fehler") else None, "kurz": "nicht an – " + grund, "zeilen": zeilen,
                "rat": "Schalter auf „immer an“ stellen, wenn das Handy sich direkt verbinden soll." if st.get("modus") != "aus"
                else "Schalter steht auf „aus“.", "rat_kurz": ""}
    p = st.get("pruefung") or {}
    zeilen.append(f"✓ Eigenes WLAN „{st.get('ssid', SSID)}“ ist an ({st.get('geraet', '?')})")
    if p.get("adresse_da") is False:
        zeilen.append(f"✗ Die Adresse {ADRESSE} liegt nicht am Funk an")
        ok, rat = False, "Fehler am Zynthian: Schalter einmal aus und wieder an; sonst Fehlerbericht senden."
    elif p.get("adresse_da"):
        zeilen.append(f"✓ Adresse {ADRESSE} liegt an")
    if p.get("dnsmasq") is False:
        zeilen.append("✗ Der Adress-Verteiler (dnsmasq) läuft nicht – Handys bekommen keine Adresse")
        ok, rat = False, rat or "Fehler am Zynthian (dnsmasq fehlt oder startet nicht): Fehlerbericht senden."
    elif p.get("dnsmasq"):
        zeilen.append("✓ Adress-Verteiler (dnsmasq) läuft")
    if p.get("firewall"):
        zeilen.append("✗ " + p["firewall"])
        ok, rat = False, rat or "Eine Firewall am Zynthian sperrt den Eingang: Fehlerbericht senden."
    if "zentrale_ok" in p:
        zeilen.append(("✓ Zentrale " if p["zentrale_ok"] else "✗ Zentrale: ") + str(p.get("zentrale_text", "")))
        if not p["zentrale_ok"]:
            ok, rat = False, rat or "Die Zentrale antwortet am eigenen WLAN nicht – Fehler am Zynthian: Fehlerbericht senden."
    n = int(p.get("gaeste", st.get("gaeste", 0)) or 0)
    ips = p.get("gaeste_ips") or []
    zeilen.append((f"✓ {n} Gerät{'e' if n != 1 else ''} verbunden" + (f" ({', '.join(ips[:4])})" if ips else ""))
                  if n else "○ kein Gerät verbunden")
    a = st.get("anfragen") or {}
    if a.get("zeit"):
        zeilen.append(f"✓ letzte Anfrage an die Zentrale aus dem eigenen WLAN {_vor(jetzt - a['zeit'])} "
                      f"(von {a.get('ip', '?')}, {a.get('anzahl', 0)} insgesamt)")
    else:
        zeilen.append("○ noch keine Anfrage an die Zentrale aus dem eigenen WLAN")
    if ok is False:
        kurz = next((z[2:] for z in zeilen if z.startswith("✗")), "Fehler")
        rat_kurz = "→ Fehler am Zynthian: Schalter aus/an, sonst Fehlerbericht senden"
    elif n and not a.get("zeit"):
        kurz = f"{n} Gerät{'e' if n != 1 else ''} verbunden, aber noch keine Anfrage angekommen"
        rat = ("Das Handy ist im WLAN, fragt die Zentrale aber nicht über dieses WLAN – Android schickt bei „kein Internet“ "
               "alles über den Mobilfunk. Am Handy: die App „Zentrale“ nehmen (sie bindet sich ans WLAN) ODER mobile Daten "
               "kurz ausschalten ODER in der WLAN-Meldung „Verbunden bleiben / trotzdem nutzen“ wählen. "
               f"Im Browser die ganze Adresse tippen: http://{ADRESSE}:{p.get('port', 8091)}")
        rat_kurz = "→ am Handy: App „Zentrale“ nehmen oder mobile Daten kurz aus"
    elif not n:
        kurz = "an, kein Gerät verbunden"
        rat = (f"Handy mit „{st.get('ssid', SSID)}“ verbinden (QR-Code ①). Wechselt es von selbst zurück ins Mobilnetz: "
               "am Handy bei diesem WLAN „automatisch wechseln“ ausschalten bzw. „Verbunden bleiben“ wählen.")
        rat_kurz = "→ Handy verbinden (QR ①); bleibt es nicht drin: „Verbunden bleiben“ wählen"
    else:
        kurz = f"{n} Gerät{'e' if n != 1 else ''} verbunden · Zentrale erreicht {_vor(jetzt - a['zeit'])}"
    return {"ok": ok, "kurz": kurz, "zeilen": zeilen, "rat": rat, "rat_kurz": rat_kurz}


def diagnose_text(st=None, jetzt=None):
    """Dasselbe als Textblock (Fehlerbericht, Protokoll)."""
    d = diagnose(st, jetzt)
    return "\n".join(["Eigenes WLAN – Selbstdiagnose: " + d["kurz"]] + ["  " + z for z in d["zeilen"]]
                     + (["  → " + d["rat"]] if d["rat"] else []))


def adressen():
    """Alle eigenen IPv4-Adressen (ohne 127.x) → [{"geraet", "ip"}] – eigener Befehl mit Zeitgrenze."""
    try:
        r = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, timeout=2,
                           stdin=subprocess.DEVNULL)
        aus = r.stdout or ""
    except (OSError, subprocess.SubprocessError):
        aus = ""
    erg = []
    for z in aus.splitlines():
        m = re.match(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)/", z)
        if m and not m.group(2).startswith("127."):
            erg.append({"geraet": m.group(1), "ip": m.group(2)})
    if not erg and _netz is not None:
        ip = _netz.ip_schnell()
        if ip:
            erg.append({"geraet": "", "ip": ip})
    return erg


def beste_adresse(liste=None, ap_aktiv=None):
    """Welche Adresse soll das Handy nehmen? Eigenes WLAN zuerst, dann WLAN, dann Kabel."""
    liste = adressen() if liste is None else liste
    ips = [a["ip"] for a in liste]
    if ADRESSE in ips and ap_aktiv is not False:
        return ADRESSE
    for a in liste:
        if a["geraet"].startswith("wl"):
            return a["ip"]
    return ips[0] if ips else ""


def _ruhig():
    """Darf die Wache das eigene WLAN kurz zumachen, um bekannte Netze zu probieren? Nie bei Musik/Auftritt."""
    if os.path.exists(AUFTRITT):
        return False
    try:
        return time.time() - os.path.getmtime(SPIELT) >= SPIELT_RUHE_S
    except OSError:
        return True


# ---------------------------------------------------------------------------------------------------------
# Plan: welcher Funk macht was (reine Entscheidung, ohne Befehle – Tests prüfen sie direkt)
# ---------------------------------------------------------------------------------------------------------
def planen(modus, fs, gleichzeitig=False, versuch_gesperrt=False, kann_ap=None):
    """modus, Funke (funke()) → {"ap": Gerät oder "", "virtuell": bool, "grund": Text}"""
    kann_ap = kann_ap or _kann_ap
    echte = [f for f in fs if f["geraet"] != VIRTUELL]
    intern = next((f for f in echte if not f["usb"]), echte[0] if echte else None)
    sticks = [f for f in echte if f["usb"] and f is not intern]
    clients = [f for f in fs if f["art"] == "client"]
    if intern is None:
        return {"ap": "", "virtuell": False, "grund": "kein WLAN-Funk gefunden"}
    if modus == "aus":
        return {"ap": "", "virtuell": False, "grund": "aus (Schalter)"}
    if modus == "auto" and clients:
        c = clients[0]
        return {"ap": "", "virtuell": False,
                "grund": f"aus – mit dem bekannten WLAN „{c['profil']}“ verbunden (automatisch: nur ohne bekanntes WLAN)"
                + ("" if sticks else "; für beides zugleich: „immer an“ mit USB-WLAN-Stick")}
    stick_ap = next((s for s in sticks if kann_ap(s["geraet"])), None)
    if stick_ap:
        return {"ap": stick_ap["geraet"], "virtuell": False, "grund": "auf dem USB-WLAN-Stick – der eingebaute Chip bleibt fürs WLAN"}
    if intern["art"] != "client":
        if sticks:
            return {"ap": intern["geraet"], "virtuell": False,
                    "grund": "auf dem eingebauten Chip – der USB-Stick kann keinen Zugangspunkt, er übernimmt bekannte WLANs"}
        return {"ap": intern["geraet"], "virtuell": False, "grund": "auf dem eingebauten Chip"}
    # eingebauter Chip ist mit einem WLAN verbunden (z. B. Handy-Hotspot), kein Stick mit Zugangspunkt
    if gleichzeitig and not versuch_gesperrt:
        return {"ap": VIRTUELL, "virtuell": True,
                "grund": f"Versuch: zugleich mit „{intern['profil']}“ auf einem Chip (gleicher Kanal)"}
    if gleichzeitig and versuch_gesperrt:
        grund_v = " (Versuch „gleichzeitig“ ging vorhin nicht)"
    else:
        grund_v = ""
    return {"ap": intern["geraet"], "virtuell": False,
            "grund": f"übernimmt den eingebauten Chip – „{intern['profil']}“ endet, weil kein USB-WLAN-Stick steckt{grund_v}"}


# ---------------------------------------------------------------------------------------------------------
# Wache: entscheidet und schaltet (ein Faden im Dienst der Zentrale)
# ---------------------------------------------------------------------------------------------------------
class Wache:
    """schritt(jetzt) ist die ganze Logik (Tests rufen ihn direkt auf); starten() lässt ihn im Faden laufen."""

    def __init__(self, protokoll=None, port=8091):
        self.protokoll = protokoll or (lambda t: None)
        self.port = port                               # Port der Zentrale für den Selbsttest (0 = kein Selbsttest)
        self.pruefung = {}                             # Ergebnis der letzten Selbstprüfung (solange das eigene WLAN an ist)
        self._pruef_sig, self._pruef_zeit, self._diag_sig = None, -1e9, None
        self._stand_zeit = 0.0
        self.fehl_zahl = 0                             # so oft ging das eigene WLAN hintereinander nicht an
        self.probe_fach = 1                            # Abstand der Probe „bekanntes WLAN da?“ (×1, ×2, ×4)
        self.getrennt_seit = None
        self.ap_seit = None
        self.gast_zuletzt = None
        self.probe_bis = None
        self.naechster_versuch = 0.0
        self.versuch_gesperrt_bis = 0.0
        self.letzte = ""                               # letzte Aktion (Text)
        self.fehler = ""
        self.grund = ""
        self.teilen_text = ""
        self.fs = []
        self.ap_geraet = ""
        self.e = {}
        self.nr = 0
        self._teilen_stand = None
        self._faden = None
        self._halt = threading.Event()
        self._anstoss = threading.Event()

    def _log(self, t):
        self.letzte = t
        protokoll(t)                                   # auf die Karte (geht mit jedem Fehlerbericht mit)
        try:
            self.protokoll("Eigenes WLAN: " + t)
        except Exception:
            pass

    def schritt(self, jetzt=None):
        """Einmal schauen und ggf. schalten → was getan wurde: "" · an · aus · probe · warten · fehler"""
        jetzt = time.monotonic() if jetzt is None else jetzt
        e = self.e = lesen()
        fs = funke()
        tat = ""
        if fs is None:
            self.fs, self.ap_geraet = [], ""
            self.fehler = self.grund = "Die WLAN-Verwaltung (nmcli) antwortet nicht"
            self._stand_schreiben(jetzt)
            return tat
        self.fs = fs
        laeuft = next((f for f in fs if f["art"] == "ap"), None)
        self.ap_geraet = laeuft["geraet"] if laeuft else ""
        modus = e["modus"]
        clients = [f for f in fs if f["art"] == "client"]
        if not fs:
            self.grund = "kein WLAN-Funk gefunden"
            self._stand_schreiben(jetzt)
            return tat
        if modus != "auto":
            self.probe_bis = self.getrennt_seit = None
            self.probe_fach = 1
        plan = planen(modus, fs, e["gleichzeitig"], jetzt < self.versuch_gesperrt_bis)
        self.grund = plan["grund"]

        if modus == "auto" and self.probe_bis is not None:     # wir schauen gerade nach bekannten Netzen
            if clients:
                self._log(f"bekanntes WLAN „{clients[0]['profil']}“ gefunden – eigenes bleibt aus")
                self.probe_bis = self.ap_seit = None
                self.probe_fach = 1
            elif jetzt < self.probe_bis:
                self.grund = "schaut kurz, ob ein bekanntes WLAN da ist"
                self._stand_schreiben(jetzt)
                return "warten"
            else:
                self.probe_bis = None
                # Nichts gefunden: beim nächsten Mal länger warten (15 → 30 → 60 min), statt das eigene WLAN alle
                # 15 Minuten für 45 s zu kappen, solange die bekannten Netze ohnehin außer Reichweite sind.
                self.probe_fach = min(PROBE_MAX_FACH, self.probe_fach * 2)
                self._log(f"kein bekanntes WLAN in Reichweite (nächster Blick frühestens in {int(PROBE_ALLE_S * self.probe_fach / 60)} min)")
                return self._fertig(self._an(e, plan, jetzt), jetzt)

        if not plan["ap"]:
            self.getrennt_seit = None if clients else self.getrennt_seit
            if laeuft:
                ok, t = ap_aus()
                self._log(t)
                self.fehler = "" if ok else t
                tat = "aus"
            if not any(f["geraet"] == VIRTUELL and f["art"] == "ap" for f in fs):
                virtuell_weg()
            return self._fertig(tat, jetzt)

        if laeuft and laeuft["geraet"] == plan["ap"]:            # läuft schon am richtigen Ort
            self.getrennt_seit = None
            if self.ap_seit is None:
                self.ap_seit = jetzt
            self._teilen(e, plan["ap"])
            if modus == "auto" and not plan["virtuell"] and not any(f["usb"] for f in fs):
                if gaeste(laeuft["geraet"]) > 0:
                    self.gast_zuletzt = jetzt
                ruhe_seit = max(self.ap_seit, self.gast_zuletzt or self.ap_seit)
                if jetzt - ruhe_seit >= PROBE_ALLE_S * self.probe_fach and _ruhig() and bekannte_netze():
                    ok, t = ap_aus()
                    if ok:
                        self.probe_bis = jetzt + PROBE_DAUER_S
                        self.ap_seit = None
                        self._log("schaut kurz, ob ein bekanntes WLAN da ist")
                        tat = "probe"
                    else:
                        self.fehler = t
                        self.ap_seit = jetzt
            return self._fertig(tat, jetzt)

        # soll an (oder umziehen)
        if modus == "auto" and not laeuft:
            if self.getrennt_seit is None:
                self.getrennt_seit = jetzt
            if jetzt - self.getrennt_seit < WARTEN_S:
                rest = int(WARTEN_S - (jetzt - self.getrennt_seit))
                self.grund = f"kein bekanntes WLAN – geht in {rest} s auf ({plan['grund']})"
                return self._fertig("warten", jetzt)
        if jetzt < self.naechster_versuch:
            return self._fertig("", jetzt)
        if laeuft:                                    # läuft am falschen Ort (z. B. Stick gesteckt/gezogen)
            ap_aus()
        return self._fertig(self._an(e, plan, jetzt), jetzt)

    def _fertig(self, tat, jetzt):
        if self.ap_geraet and tat not in ("aus", "probe", "fehler"):
            try:
                self._pruefen(jetzt)
            except Exception as ex:                    # die Prüfung darf das Schalten nie stören
                self.pruefung = {"fehler": f"{ex!r}"[:120]}
        else:
            self.pruefung, self._pruef_sig = {}, None
        self._stand_schreiben(jetzt)
        return tat

    def _pruefen(self, jetzt):
        """Selbstprüfung, solange das eigene WLAN an ist: sofort bei jeder Änderung (Gerät, verbundene Handys), sonst
        höchstens alle PRUEF_ALLE_S. Kosten: zwei kleine Dateien, ein Blick in /proc, ein `ip`-Aufruf, eine Anfrage an sich selbst."""
        g = self.ap_geraet
        ips = gaeste_liste(g)
        sig = (g, tuple(ips))
        if sig == self._pruef_sig and jetzt - self._pruef_zeit < PRUEF_ALLE_S:
            return
        erst = self._pruef_sig is None or self._pruef_sig[0] != g
        self._pruef_sig, self._pruef_zeit = sig, jetzt
        p = {"gaeste": len(ips), "gaeste_ips": ips, "port": self.port, "zeit": time.time()}
        pa = pacht(g)
        if pa is not None:
            p["pacht"] = len(pa)
        p["dnsmasq"] = dnsmasq_laeuft(g)
        p["adresse_da"] = any(a["ip"] == ADRESSE for a in adressen())
        if self.port:
            p["zentrale_ok"], p["zentrale_text"] = selbsttest(self.port)
        p["firewall"] = firewall_sperrt() if erst else self.pruefung.get("firewall", "")
        self.pruefung = p
        d = diagnose(self.stand(jetzt))
        dsig = (d["ok"], len(ips), bool(anfragen()["zeit"]), tuple(z for z in d["zeilen"] if z.startswith("✗")))
        if dsig != self._diag_sig:                     # nur Änderungen ins Protokoll (kein Zeilen-Regen)
            self._diag_sig = dsig
            protokoll(diagnose_text(self.stand(jetzt)))

    def anfrage_gesehen(self, neu):
        """Die Zentrale bekam eine Anfrage aus dem eigenen WLAN: Stand nachführen (höchstens alle 3 s), damit das
        Mischpult es gleich zeigt – ohne nmcli."""
        if neu or time.time() - self._stand_zeit > 3.0:
            self._stand_schreiben(None)

    def _an(self, e, plan, jetzt):
        geraet, kanal, band = plan["ap"], 0, "bg"
        if plan["virtuell"]:
            intern = next((f for f in self.fs if not f["usb"] and f["geraet"] != VIRTUELL), None)
            kanal, band = _kanal(intern["geraet"]) if intern else (0, "")
            ok, t = (virtuell_anlegen(intern["geraet"]) if intern and kanal else
                     (False, "Kanal des verbundenen WLANs unbekannt"))
            if not ok:
                return self._versuch_gescheitert(t, jetzt)
        else:
            virtuell_weg()
        ok, t = ap_an(e, geraet, kanal, band or "bg")
        self._log(t)
        if ok:
            self.fehler = ""
            self.fehl_zahl = 0
            self.getrennt_seit = None
            self.ap_seit = self.gast_zuletzt = jetzt
            self.ap_geraet = geraet
            self._teilen_stand = None
            self._teilen(e, geraet)
            return "an"
        if plan["virtuell"]:
            return self._versuch_gescheitert(t, jetzt)
        if any(f["geraet"] == geraet and f["usb"] for f in self.fs):
            _ap_faehig[geraet] = False                # Stick wollte nicht – nächstes Mal den Chip
        self.fehler = t
        # Nicht in einer Schleife hämmern – und immer seltener: jeder Versuch auf dem eingebauten Chip beendet eine
        # bestehende WLAN-Verbindung für ein paar Sekunden (bis 11.68: alle 60 s, ohne Ende).
        pause = FEHLER_PAUSEN_S[min(self.fehl_zahl, len(FEHLER_PAUSEN_S) - 1)]
        self.fehl_zahl += 1
        self.naechster_versuch = jetzt + pause
        self._log(f"nächster Versuch in {int(pause / 60)} min ({self.fehl_zahl}. Fehlversuch)")
        self.fehler = t
        return "fehler"

    def _versuch_gescheitert(self, t, jetzt):
        """Sauberer Rückfall: uap0 weg, 30 Minuten Ruhe – danach greift der sichere Weg (Chip übernehmen bzw. aus)."""
        ap_aus()
        virtuell_weg()
        self.versuch_gesperrt_bis = jetzt + VERSUCH_PAUSE_S
        self.fehler = "Versuch „gleichzeitig“ ging nicht: " + t
        self._log(self.fehler)
        self.naechster_versuch = jetzt                # sofort im nächsten Schritt den sicheren Weg
        return "fehler"

    def _teilen(self, e, geraet):
        soll = (e["modus"] == "teilen", geraet)
        if self._teilen_stand != soll:
            self.teilen_text = weitergabe(geraet, soll[0])
            self._teilen_stand = soll

    def text(self, jetzt=None):
        e = self.e or lesen()
        if self.ap_geraet:
            t = f"an · „{e['ssid']}“ · {ADRESSE}"
            if e["modus"] == "teilen":
                t += " · Internet geteilt"
            return t
        if self.probe_bis is not None:
            return "schaut kurz nach bekannten WLANs …"
        return "aus" if e["modus"] == "aus" else "nicht an"

    def stand(self, jetzt=None):
        e = self.e or lesen()
        return {"modus": e["modus"], "modus_text": MODUS_TEXT[e["modus"]], "gleichzeitig": e["gleichzeitig"],
                "ssid": e["ssid"], "aktiv": bool(self.ap_geraet), "geraet": self.ap_geraet,
                "virtuell": self.ap_geraet == VIRTUELL, "adresse": ADRESSE, "text": self.text(jetzt), "grund": self.grund,
                "fehler": self.fehler, "letzte": self.letzte, "teilen": self.teilen_text if self.ap_geraet else "",
                "funke": [{k: f[k] for k in ("geraet", "art", "profil", "usb")} for f in self.fs], "zeit": time.time(),
                "pruefung": dict(self.pruefung), "anfragen": anfragen(), "gaeste": self.pruefung.get("gaeste", 0)}

    def _stand_schreiben(self, jetzt):
        try:
            _schreiben(STAND, self.stand(jetzt))
        except OSError:
            pass
        self._stand_zeit = time.time()
        self.nr += 1

    # ---- Faden ----
    def anstossen(self):
        """Sofort schauen (z. B. nachdem der Schalter umgestellt wurde)."""
        self._anstoss.set()

    def starten(self):
        if self._faden is not None and self._faden.is_alive():
            return self
        self._faden = threading.Thread(target=self._lauf, daemon=True, name="eigenes-wlan")
        self._faden.start()
        return self

    def anhalten(self):
        self._halt.set()
        self._anstoss.set()

    def _sys_zustand(self):
        """Fingerabdruck aus /sys: welche Funke es gibt und ob sie oben sind (Stick gesteckt, Verbindung weg …)."""
        try:
            namen = sorted(n for n in os.listdir(SYS_NET) if os.path.isdir(os.path.join(SYS_NET, n, "wireless"))
                           or n.startswith("wl") or n == VIRTUELL)
        except OSError:
            return ""
        teile = []
        for n in namen:
            try:
                with open(os.path.join(SYS_NET, n, "operstate"), encoding="utf-8") as f:
                    teile.append(n + "=" + f.read().strip())
            except OSError:
                teile.append(n)
        return ",".join(teile)

    def _lauf(self):
        letzte_datei, letzter_sys, zuletzt = None, None, -1e9
        while not self._halt.is_set():
            try:
                try:
                    mt = os.path.getmtime(DATEI)
                except OSError:
                    mt = None
                sysz = self._sys_zustand()
                jetzt = time.monotonic()
                entschieden = self.probe_bis is None and self.getrennt_seit is None and jetzt >= self.naechster_versuch
                abstand = 30.0 if entschieden else 5.0
                if mt != letzte_datei or sysz != letzter_sys or jetzt - zuletzt >= abstand or self._anstoss.is_set():
                    self._anstoss.clear()
                    self.schritt(jetzt)
                    zuletzt = jetzt
                    letzter_sys = self._sys_zustand()
                    try:
                        letzte_datei = os.path.getmtime(DATEI)
                    except OSError:
                        letzte_datei = None
            except Exception as ex:                    # nie den Dienst mitreißen
                self.fehler = f"{ex!r}"[:160]
            self._anstoss.wait(2.0)


_wache = None


def wache_starten(protokoll=None, port=8091):
    """Einmal je Gerät (im Dienst der Zentrale). port = Port der Zentrale für den Selbsttest."""
    global _wache
    if _wache is None:
        _wache = Wache(protokoll, port).starten()
    return _wache


def wache():
    return _wache
