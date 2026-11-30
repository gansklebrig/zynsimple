#!/usr/bin/env python3
"""Prüft die WLAN-Verwaltung der Zentrale gegen einen nachgestellten NetworkManager (kein echtes nmcli nötig)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dj"))
import wlan  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


# ---- nachgestellter NetworkManager ----
netze = {
    "u-heim": {"name": "Heim:Netz", "typ": "802-11-wireless", "auto": "yes", "prio": 5, "aktiv": "yes", "ssid": "Heim:Netz", "mode": "infrastructure", "retries": "-1"},
    "u-probe": {"name": "Proberaum", "typ": "802-11-wireless", "auto": "yes", "prio": 2, "aktiv": "no", "ssid": "Proberaum", "mode": "infrastructure", "retries": "-1"},
    "u-ap": {"name": "zynthian-ap", "typ": "802-11-wireless", "auto": "no", "prio": 0, "aktiv": "no", "ssid": "zynthian", "mode": "ap", "retries": "-1"},
    "u-kabel": {"name": "Kabel", "typ": "802-3-ethernet", "auto": "yes", "prio": 0, "aktiv": "yes", "ssid": "", "mode": "", "retries": "-1"},
}
aufrufe = []


def nm(*a, zeit=20):
    aufrufe.append(a)
    sch = lambda t: str(t).replace("\\", "\\\\").replace(":", "\\:")  # noqa: E731
    if a[:2] == ("-t", "-f") and a[3:] == ("con", "show"):
        return 0, "\n".join(f"{sch(n['name'])}:{u}:{n['typ']}:{n['auto']}:{n['prio']}:{n['aktiv']}" for u, n in netze.items()) + "\n"
    if a[0] == "-g" and a[2:4] == ("con", "show"):
        n = netze[a[4]]
        return 0, f"{sch(n['ssid'])}\n{n['mode']}\n{n['retries']}\n"
    if a == ("-t", "radio", "wifi"):
        return 0, "enabled\n"
    if a[:6] == ("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list"):
        return 0, "*:Heim\\:Netz:80:WPA2\n :Heim\\:Netz:40:WPA2\n :Café:55:\n :Proberaum:30:WPA2\n ::20:WPA2\n"
    if a[:2] == ("con", "add"):
        d = dict(zip(a[2::2], a[3::2]))
        netze["u-neu%d" % len(netze)] = {"name": d["con-name"], "typ": "802-11-wireless", "auto": d["connection.autoconnect"],
                                        "prio": int(d["connection.autoconnect-priority"]), "aktiv": "no", "ssid": d["ssid"],
                                        "mode": "infrastructure", "retries": d["connection.autoconnect-retries"], "psk": d.get("wifi-sec.psk")}
        return 0, "ok"
    if a[:2] == ("con", "modify"):
        d = dict(zip(a[3::2], a[4::2]))
        n = netze[a[2]]
        if "connection.autoconnect-priority" in d:
            n["prio"] = int(d["connection.autoconnect-priority"])
        if "connection.autoconnect-retries" in d:
            n["retries"] = d["connection.autoconnect-retries"]
        if "connection.autoconnect" in d:
            n["auto"] = d["connection.autoconnect"]
        if "wifi-sec.psk" in d:
            n["psk"] = d["wifi-sec.psk"]
        return 0, "ok"
    if a[:2] == ("con", "delete"):
        del netze[a[2]]
        return 0, "ok"
    return 1, "unbekannt: " + " ".join(a)


wlan._nm = nm
wlan.da = lambda: True

s = wlan.stand(suchen=True)
namen = [n["name"] for n in s["netze"]]
pruef("nur WLAN-Netze, das verbundene zuerst, Name mit Doppelpunkt heil", namen == ["Heim:Netz", "Proberaum", "zynthian-ap"])
pruef("eigenes Netz des Zynthian erkannt", s["netze"][2]["art"] == "eigener-hotspot")
pruef("Suche: jeder Name einmal, stärkstes zuerst, leere Namen weg", [e["ssid"] for e in s["naehe"]] == ["Heim:Netz", "Café", "Proberaum"])
pruef("Suche: bekannt / offen markiert", s["naehe"][0]["bekannt"] and s["naehe"][0]["verbunden"] and s["naehe"][1]["offen"] and not s["naehe"][1]["bekannt"])

for name, pw in (("", "12345678"), ("x" * 33, "12345678"), ("Handy", "kurz")):
    try:
        wlan.eintragen(name, pw)
        pruef(f"ungültige Eingabe abgelehnt ({name[:5]!r})", False)
    except wlan.Fehler:
        pruef(f"ungültige Eingabe abgelehnt ({name[:5]!r})", True)
t = wlan.eintragen("Handy-Hotspot", "geheim123")
neu = next(n for n in netze.values() if n["name"] == "Handy-Hotspot")
pruef("Netz eingetragen: bevorzugt, hartnäckig, verbindet von selbst", "gespeichert" in t and neu["prio"] == 6 and neu["retries"] == "0" and neu["auto"] == "yes" and neu["psk"] == "geheim123")
pruef("Eintragen wechselt das Netz nicht", not any(a[:2] == ("con", "up") for a in aufrufe))
wlan.eintragen("Proberaum", "neuespasswort")
pruef("bekanntes Netz: nur Passwort ersetzt, kein zweiter Eintrag", netze["u-probe"]["psk"] == "neuespasswort" and sum(n["name"] == "Proberaum" for n in netze.values()) == 1)
wlan.eintragen("Café")
pruef("offenes Netz ohne Passwort", any(n["name"] == "Café" and n.get("psk") is None for n in netze.values()))

wlan.bevorzugen("u-probe")
pruef("Bevorzugen: höchste Priorität", netze["u-probe"]["prio"] == max(n["prio"] for n in netze.values()))
netze["u-heim"]["prio"] = wlan.PRIO_MAX
wlan.bevorzugen("u-probe")
pruef("Bevorzugen: auch wenn die Skala voll ist", netze["u-probe"]["prio"] > netze["u-heim"]["prio"] and netze["u-probe"]["prio"] <= wlan.PRIO_MAX)

wlan.hartnaeckig()
pruef("Hartnäckig: alle Netze, aber nicht das eigene Netz des Zynthian", netze["u-heim"]["retries"] == "0" and netze["u-ap"]["retries"] == "-1")

try:
    wlan.loeschen("u-heim")
    pruef("das verbundene Netz lässt sich nicht löschen", False)
except wlan.Fehler:
    pruef("das verbundene Netz lässt sich nicht löschen", "u-heim" in netze)
wlan.loeschen("u-probe")
pruef("anderes Netz gelöscht", "u-probe" not in netze)
try:
    wlan.loeschen("gibt-es-nicht")
    pruef("unbekanntes Netz → Fehler", False)
except wlan.Fehler:
    pruef("unbekanntes Netz → Fehler", True)

gestartet = []
t = wlan.verbinden(next(u for u, n in netze.items() if n["name"] == "Handy-Hotspot"), start=gestartet.append)
pruef("Verbinden: verzögert und losgelöst", len(gestartet) == 1 and "sleep 2" in gestartet[0][2] and "Wechsle" in t)
pruef("Verbinden mit dem aktiven Netz tut nichts", "schon verbunden" in wlan.verbinden("u-heim", start=gestartet.append) and len(gestartet) == 1)

wlan._nm = lambda *a, zeit=20: (127, "nmcli fehlt")
wlan.da = lambda: False
pruef("ohne NetworkManager: klare Auskunft statt Absturz", wlan.stand()["da"] is False)

print("WLAN-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
