#!/usr/bin/env python3
"""ZynSimple – WLAN-Speicher: gespeicherte Netze überstehen jedes Update.

Der NetworkManager legt jedes WLAN als Datei in /etc/NetworkManager/system-connections ab (manche Werkzeuge auch
nur flüchtig in /run/NetworkManager/system-connections – die sind nach dem Neustart weg). Geht diese Liste bei einem
Update oder Neustart verloren, war bisher jedes Passwort weg.

So arbeitet der Speicher – ohne ständig nachzusehen:
  sichern          kopiert alle WLAN-Netze (nur Netze, keinen eigenen Hotspot) in den ZynSimple-Datenordner.
                   Läuft NUR, wenn sich dort etwas ändert (systemd-Pfad-Wächter zynsimple-wlan-speicher.path,
                   kostet nichts), außerdem bei jeder Installation und nach dem Zurückspielen.
  zurueckspielen   beim Hochfahren (zynsimple-wlan-zurueck.service) und nach jeder Installation: jedes gesicherte
                   Netz, das fehlt, wird wieder eingetragen – dauerhaft in /etc – und der NetworkManager liest neu ein.
  vergessen        nur wenn ein Netz bewusst in der Zentrale gelöscht wird, fliegt es auch aus dem Speicher.

Absichtlich: Fehlt ein Netz, gilt das nie als „gelöscht“ – sonst würde ein Update, das die Liste leert, auch die
Sicherung leeren. Passwörter stehen nur in den Dateien (Rechte 0600, nur root), nie im Protokoll."""
import configparser
import json
import os
import re
import subprocess
import sys
import time

DATEN = os.environ.get("ZS_DATEN", "/zynthian/zynthian-my-data/zynsimple")
SPEICHER = os.environ.get("ZS_WLAN_SPEICHER", os.path.join(DATEN, "wlan-speicher"))
QUELLEN = os.environ.get("ZS_NM_VERBINDUNGEN",
                         "/etc/NetworkManager/system-connections:/run/NetworkManager/system-connections").split(":")
NMCLI = os.environ.get("ZS_NMCLI", "nmcli")
PROTOKOLL = os.path.join(SPEICHER, "wlan-speicher.log")
WLAN_ARTEN = ("wifi", "802-11-wireless")


def _lesen(pfad):
    """Eine .nmconnection-Datei → (Angaben, Inhalt) oder None, wenn es kein WLAN-Netz ist."""
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            inhalt = f.read()
    except OSError:
        return None
    ini = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        ini.read_string(inhalt)
    except configparser.Error:
        return None
    if ini.get("connection", "type", fallback="") not in WLAN_ARTEN:
        return None
    wifi = "wifi" if ini.has_section("wifi") else "802-11-wireless"
    if ini.get(wifi, "mode", fallback="infrastructure") == "ap":
        return None                                        # eigener Hotspot des Zynthian – legt Zynthian selbst an
    uuid = ini.get("connection", "uuid", fallback="").strip()
    if not re.fullmatch(r"[0-9a-fA-F-]{8,64}", uuid):
        return None
    return {"uuid": uuid.lower(), "name": ini.get("connection", "id", fallback=uuid),
            "ssid": ini.get(wifi, "ssid", fallback="")}, inhalt


def _netze(ordner):
    """Alle WLAN-Netze in einem Ordner → {uuid: (angaben, inhalt)}."""
    erg = {}
    try:
        namen = sorted(os.listdir(ordner))
    except OSError:
        return erg
    for n in namen:
        p = os.path.join(ordner, n)
        if not os.path.isfile(p) or n.startswith("."):
            continue
        r = _lesen(p)
        if r:
            erg[r[0]["uuid"]] = r
    return erg


def aktuelle():
    erg = {}
    for q in QUELLEN:
        for u, r in _netze(q).items():
            erg.setdefault(u, r)                           # /etc zuerst – das ist die dauerhafte Fassung
    return erg


def gesicherte():
    return _netze(SPEICHER)


def _schreiben(pfad, inhalt):
    """Atomar und nur für root lesbar (es stehen Passwörter darin)."""
    os.makedirs(os.path.dirname(pfad), mode=0o700, exist_ok=True)
    tmp = pfad + ".neu"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, inhalt.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.chmod(tmp, 0o600)
    os.replace(tmp, pfad)


def _merken(text):
    try:
        os.makedirs(SPEICHER, mode=0o700, exist_ok=True)
        with open(PROTOKOLL, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
        if os.path.getsize(PROTOKOLL) > 50_000:
            with open(PROTOKOLL, encoding="utf-8") as f:
                rest = f.readlines()[-200:]
            with open(PROTOKOLL, "w", encoding="utf-8") as f:
                f.writelines(rest)
    except OSError:
        pass


def sichern():
    """Neue oder geänderte Netze in den Speicher kopieren. Löscht nie etwas."""
    alt = gesicherte()
    neu = 0
    for uuid, (angaben, inhalt) in aktuelle().items():
        if uuid in alt and alt[uuid][1] == inhalt:
            continue
        _schreiben(os.path.join(SPEICHER, uuid + ".nmconnection"), inhalt)
        neu += 1
        _merken(f"gesichert: {angaben['ssid'] or angaben['name']}")
    try:
        os.chmod(SPEICHER, 0o700)
    except OSError:
        pass
    return neu


def _dateiname(angaben, vorhanden):
    basis = re.sub(r"[^A-Za-z0-9._ -]", "_", angaben["name"] or angaben["ssid"] or angaben["uuid"]).strip() or angaben["uuid"]
    name = basis + ".nmconnection"
    if name in vorhanden:
        name = f"{basis}-{angaben['uuid'][:8]}.nmconnection"
    return name


def zurueckspielen(neu_einlesen=True):
    """Jedes gesicherte Netz, das fehlt (weder gleiche Kennung noch gleicher Netzname), wieder eintragen."""
    jetzt = aktuelle()
    ssids = {a["ssid"] for a, _ in jetzt.values() if a["ssid"]}
    ziel = QUELLEN[0]
    try:
        vorhanden = set(os.listdir(ziel))
    except OSError:
        vorhanden = set()
    zurueck = []
    for uuid, (angaben, inhalt) in gesicherte().items():
        if uuid in jetzt or (angaben["ssid"] and angaben["ssid"] in ssids):
            continue
        name = _dateiname(angaben, vorhanden)
        try:
            _schreiben(os.path.join(ziel, name), inhalt)
        except OSError as e:
            _merken(f"FEHLER beim Zurückspielen von {angaben['ssid'] or angaben['name']}: {e}")
            continue
        vorhanden.add(name)
        zurueck.append(angaben["ssid"] or angaben["name"])
    if zurueck:
        _merken("zurückgespielt: " + ", ".join(zurueck))
        if neu_einlesen:
            try:
                subprocess.run([NMCLI, "connection", "reload"], capture_output=True, timeout=15)
            except (OSError, subprocess.TimeoutExpired):
                pass
    return zurueck


def vergessen(uuid=None, ssid=None):
    """Bewusst gelöschtes Netz auch aus dem Speicher nehmen (nur von der Zentrale aufgerufen)."""
    weg = 0
    for u, (angaben, _) in gesicherte().items():
        if (uuid and u == str(uuid).lower()) or (ssid and angaben["ssid"] == ssid):
            try:
                os.remove(os.path.join(SPEICHER, u + ".nmconnection"))
                weg += 1
                _merken(f"vergessen: {angaben['ssid'] or angaben['name']}")
            except OSError:
                pass
    return weg


def stand():
    """Für die Zentrale: wie viele Netze gesichert sind (ohne Passwörter)."""
    g = gesicherte()
    return {"anzahl": len(g), "netze": sorted(a["ssid"] or a["name"] for a, _ in g.values())}


def main(argv):
    befehl = argv[1] if len(argv) > 1 else "sichern"
    try:
        if befehl == "sichern":
            print(f"WLAN-Speicher: {sichern()} Netz(e) neu gesichert, {len(gesicherte())} insgesamt")
        elif befehl == "zurueckspielen":
            z = zurueckspielen()
            sichern()
            print("WLAN-Speicher: " + (f"{len(z)} Netz(e) wieder eingetragen" if z else "nichts fehlte"))
        elif befehl == "stand":
            print(json.dumps(stand(), ensure_ascii=False))
        else:
            print("Aufruf: wlan_speicher.py sichern|zurueckspielen|stand", file=sys.stderr)
            return 2
    except Exception as e:                                 # darf nie einen Start oder eine Installation aufhalten
        _merken(f"FEHLER: {e}")
        print(f"WLAN-Speicher: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
