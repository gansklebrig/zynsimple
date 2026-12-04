#!/usr/bin/env python3
"""ZynSimple – WLAN verwalten (für die Zynthian-Zentrale).

Der Zynthian merkt sich Netze über den NetworkManager (nmcli) – dasselbe Werkzeug nutzt die Zynthian-Verwaltungsseite.
Hier: gespeicherte Netze zeigen, Netze in der Nähe suchen, ein Netz (auch den Handy-Hotspot) vorab eintragen, die
Reihenfolge festlegen, wechseln, löschen – und „hartnäckig verbinden“: der Zynthian gibt nach ein paar Fehlversuchen
nicht mehr auf, sondern versucht es immer wieder.

Sicherheit: Das Netz, über das der Zynthian gerade verbunden ist, lässt sich nicht löschen (sonst sperrt man sich
aus). Wechseln geschieht mit 2 s Verzögerung, damit die Zentrale die Antwort noch zeigen kann."""
import os
import shutil
import subprocess

import wlan_speicher

NMCLI = os.environ.get("ZS_NMCLI", "nmcli")
PRIO_MAX = 90


class Fehler(ValueError):
    pass


def _nm(*args, zeit=20):
    """nmcli aufrufen → (Rückgabewert, Ausgabe). Kein nmcli → (127, …)."""
    try:
        r = subprocess.run([NMCLI] + list(args), capture_output=True, text=True, timeout=zeit)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, "nmcli fehlt"
    except subprocess.TimeoutExpired:
        return 124, "keine Antwort vom NetworkManager"
    except OSError as e:
        return 126, str(e)


def _felder(zeile):
    """Eine Zeile aus „nmcli -t“ zerlegen (Trenner „:“, im Text als „\\:“ geschützt)."""
    erg, akt, i = [], "", 0
    while i < len(zeile):
        c = zeile[i]
        if c == "\\" and i + 1 < len(zeile):
            akt += zeile[i + 1]
            i += 2
            continue
        if c == ":":
            erg.append(akt)
            akt = ""
        else:
            akt += c
        i += 1
    erg.append(akt)
    return erg


def da():
    return bool(shutil.which(NMCLI)) or os.path.isfile(NMCLI)


def gespeichert():
    """Alle gespeicherten WLAN-Netze, das bevorzugte zuerst."""
    rc, aus = _nm("-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT,AUTOCONNECT-PRIORITY,ACTIVE", "con", "show")
    if rc != 0:
        raise Fehler(aus.strip() or "nmcli antwortet nicht")
    netze = []
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) < 6 or f[2] != "802-11-wireless":
            continue
        n = {"name": f[0], "uuid": f[1], "auto": f[3] == "yes", "prio": int(f[4] or 0) if f[4].lstrip("-").isdigit() else 0,
             "aktiv": f[5] == "yes", "ssid": f[0], "hartnaeckig": False, "art": "netz"}
        rc2, aus2 = _nm("-g", "802-11-wireless.ssid,802-11-wireless.mode,connection.autoconnect-retries", "con", "show", f[1])
        if rc2 == 0:
            w = aus2.splitlines() + ["", "", ""]
            n["ssid"] = w[0].replace("\\:", ":") or f[0]
            if w[1].strip() == "ap":
                n["art"] = "eigener-hotspot"            # der Zynthian spannt selbst ein Netz auf
            n["hartnaeckig"] = w[2].strip() == "0"
        netze.append(n)
    netze.sort(key=lambda n: (-n["aktiv"], -n["prio"], n["name"].lower()))
    return netze


def in_der_naehe():
    """Netze, die der Zynthian gerade sieht (stärkstes zuerst, jeder Name einmal)."""
    rc, aus = _nm("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "auto", zeit=30)
    if rc != 0:
        raise Fehler(aus.strip() or "Suche fehlgeschlagen")
    beste = {}
    for z in aus.splitlines():
        f = _felder(z)
        if len(f) < 4 or not f[1]:
            continue
        e = {"ssid": f[1], "staerke": int(f[2]) if f[2].isdigit() else 0, "offen": f[3].strip() in ("", "--"),
             "verbunden": f[0].strip() == "*"}
        if f[1] not in beste or e["staerke"] > beste[f[1]]["staerke"] or e["verbunden"]:
            beste[f[1]] = e
    return sorted(beste.values(), key=lambda e: -e["staerke"])


def stand(suchen=False):
    if not da():
        return {"da": False, "netze": [], "naehe": [], "grund": "Der NetworkManager (nmcli) fehlt auf diesem Gerät"}
    d = {"da": True, "naehe": []}
    try:
        d["netze"] = gespeichert()
    except Fehler as e:
        return {"da": False, "netze": [], "naehe": [], "grund": str(e)}
    rc, aus = _nm("-t", "radio", "wifi")
    d["funk"] = aus.strip() != "disabled"
    if suchen:
        try:
            d["naehe"] = in_der_naehe()
        except Fehler as e:
            d["suche_fehler"] = str(e)
    try:
        d["gesichert"] = wlan_speicher.stand()["anzahl"]
    except OSError:
        d["gesichert"] = 0
    bekannt = {n["ssid"] for n in d["netze"]}
    for e in d["naehe"]:
        e["bekannt"] = e["ssid"] in bekannt
    return d


def _finden(uuid):
    for n in gespeichert():
        if n["uuid"] == uuid:
            return n
    raise Fehler("Dieses Netz gibt es nicht (mehr)")


def eintragen(ssid, passwort=""):
    """Netz vorab speichern (es muss gerade nicht in Reichweite sein). Gibt es den Namen schon, wird nur das
    Passwort ersetzt. Die bestehende Verbindung bleibt, wie sie ist."""
    ssid = str(ssid or "").strip()
    passwort = str(passwort or "")
    if not ssid or len(ssid.encode()) > 32:
        raise Fehler("Der Netzname muss 1 bis 32 Zeichen haben")
    if passwort and not 8 <= len(passwort) <= 63:
        raise Fehler("Das Passwort muss 8 bis 63 Zeichen haben (leer lassen für ein offenes Netz)")
    netze = gespeichert()
    vorhanden = next((n for n in netze if n["ssid"] == ssid and n["art"] == "netz"), None)
    schutz = ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", passwort] if passwort else []
    if vorhanden:
        if not passwort:
            raise Fehler("Dieses Netz ist schon gespeichert")
        rc, aus = _nm("con", "modify", vorhanden["uuid"], *schutz)
        if rc != 0:
            raise Fehler("Passwort ließ sich nicht ändern: " + aus.strip()[-200:])
        return f"✓ Passwort für „{ssid}“ ersetzt"
    prio = min(PRIO_MAX, max([n["prio"] for n in netze if n["art"] == "netz"] + [0]) + 1)
    rc, aus = _nm("con", "add", "type", "wifi", "ifname", "*", "con-name", ssid, "ssid", ssid, *schutz,
                  "connection.autoconnect", "yes", "connection.autoconnect-priority", str(prio),
                  "connection.autoconnect-retries", "0")
    if rc != 0:
        raise Fehler("Netz ließ sich nicht eintragen: " + aus.strip()[-200:])
    return f"✓ „{ssid}“ gespeichert – der Zynthian verbindet sich von selbst, sobald es in Reichweite ist"


def bevorzugen(uuid):
    """Dieses Netz gewinnt, wenn mehrere bekannte in Reichweite sind."""
    n = _finden(uuid)
    netze = [x for x in gespeichert() if x["art"] == "netz"]
    hoch = max([x["prio"] for x in netze if x["uuid"] != uuid] + [0])
    if hoch >= PRIO_MAX:                              # Platz schaffen: alle anderen der Reihe nach neu nummerieren
        for i, x in enumerate(sorted((x for x in netze if x["uuid"] != uuid), key=lambda x: x["prio"]), 1):
            _nm("con", "modify", x["uuid"], "connection.autoconnect-priority", str(i))
        hoch = len(netze) - 1
    rc, aus = _nm("con", "modify", uuid, "connection.autoconnect", "yes", "connection.autoconnect-priority", str(hoch + 1))
    if rc != 0:
        raise Fehler(aus.strip()[-200:])
    return f"✓ „{n['name']}“ wird bevorzugt"


def hartnaeckig():
    """Alle gespeicherten Netze: von selbst verbinden und nach Fehlversuchen nie aufgeben."""
    n = 0
    for x in gespeichert():
        if x["art"] != "netz":
            continue
        rc, _ = _nm("con", "modify", x["uuid"], "connection.autoconnect", "yes", "connection.autoconnect-retries", "0")
        n += rc == 0
    return f"✓ {n} Netz(e): der Zynthian versucht es jetzt immer wieder, statt aufzugeben"


def loeschen(uuid):
    n = _finden(uuid)
    if n["aktiv"]:
        raise Fehler("Über dieses Netz ist der Zynthian gerade verbunden – erst mit einem anderen verbinden, dann löschen")
    rc, aus = _nm("con", "delete", uuid)
    if rc != 0:
        raise Fehler(aus.strip()[-200:])
    try:
        wlan_speicher.vergessen(uuid, n["ssid"])         # bewusst gelöscht → kommt nach dem Neustart nicht zurück
    except OSError:
        pass
    return f"„{n['name']}“ gelöscht"


def verbinden(uuid, start=None):
    """Zu diesem Netz wechseln – verzögert und losgelöst, damit die Antwort noch ankommt."""
    n = _finden(uuid)
    if n["aktiv"]:
        return f"Mit „{n['name']}“ ist der Zynthian schon verbunden"
    befehl = ["sh", "-c", 'sleep 2; exec "$0" con up "$1"', NMCLI, uuid]
    (start or (lambda b: subprocess.Popen(b, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))(befehl)
    return (f"Wechsle zu „{n['name']}“ … Die Zentrale ist danach nur noch aus diesem Netz erreichbar, "
            "eventuell unter einer neuen Adresse (steht am Zynthian im Menü)")
