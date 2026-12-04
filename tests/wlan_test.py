#!/usr/bin/env python3
"""Prüft die WLAN-Verwaltung der Zentrale gegen einen nachgestellten NetworkManager (kein echtes nmcli nötig)."""
import os
import sys
import tempfile

os.environ["ZS_SYS_NET"] = tempfile.mkdtemp(prefix="wlan-test-sys-")    # kein LAN-Kabel (nicht das des Testrechners)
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

# ---- Am Gerät: neu verbinden mit Rückfall, Verwalter im Hintergrund, Passwort, Bildschirm-Tastatur ----
import time  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nmcli_attrappe import NmAttrappe  # noqa: E402
nm2 = NmAttrappe()
wlan._nm = nm2
wlan.da = lambda: True
import tempfile as _tf  # noqa: E402
wlan.PROC_WIRELESS = os.path.join(_tf.mkdtemp(), "wireless")       # Signal kommt aus /proc, nie aus „dev wifi list“
with open(wlan.PROC_WIRELESS, "w") as _f:
    _f.write("Inter-| sta-|   Quality        |   Discarded packets\n face | tus | link level noise |  nwid\n"
             " wlan0: 0000   56.  -54.  -256        0      0      0      0     12        0\n")
v0 = wlan.verbindung()
pruef("Stand: Netz, Signal und IP", v0["wlan"]["ssid"] == "Heim" and v0["wlan"]["signal"] == 80 and v0["ip"] == "192.168.178.42")
pruef("Kurztext fürs Menü: Netz · Signal · IP", wlan.kurz_text(v0) == "Heim · 80 % · 192.168.178.42")
e = wlan.neu_verbinden("Proberaum", "falsch123")
pruef("falsches Passwort: klarer Grund, zurück beim alten Netz", not e["ok"] and e["grund"] == "passwort" and "zurück bei „Heim“" in e["text"]
      and nm2.profile[nm2.aktiv]["ssid"] == "Heim")
pruef("falsches Passwort: angelegtes Profil wieder weg", [p["ssid"] for p in nm2.profile.values()] == ["Heim"])
pruef("Passwort nie in der Meldung", "falsch123" not in e["text"])
e = wlan.neu_verbinden("Weit weg", "irgendwas1")
pruef("Netz außer Reichweite: „nicht erreichbar“ + Rückfall", e["grund"] == "weg" and nm2.profile[nm2.aktiv]["ssid"] == "Heim")
e = wlan.neu_verbinden("Firma", "abcdefgh1", "WPA2 802.1X")
pruef("Firmen-Netz (802.1X): gleich abgelehnt, nichts angefasst", e["grund"] == "firma" and nm2.profile[nm2.aktiv]["ssid"] == "Heim")
pruef("zu kurzes Passwort abgelehnt", wlan.neu_verbinden("Proberaum", "kurz")["grund"] == "kurz")
e = wlan.neu_verbinden("Proberaum", "probe1234")
neu = nm2.profile[nm2.aktiv]
pruef("richtiges Passwort: verbunden, IP in der Meldung", e["ok"] and neu["ssid"] == "Proberaum" and "192.168.178.42" in e["text"])
pruef("neues Netz: verbindet künftig von selbst, höchste Priorität", neu["auto"] == "yes" and neu["prio"] > nm2.profile["u-heim"]["prio"])
pruef("bekanntes Netz ohne Passwort: altes Profil wird benutzt", wlan.neu_verbinden("Heim")["ok"] and nm2.aktiv == "u-heim"
      and len(nm2.profile) == 2)
pruef("offenes Netz", wlan.neu_verbinden("Café", None, "")["ok"])
pruef("Tipp-Art: verbunden / Firma / gespeichert / Passwort",
      [wlan.tipp_art(n) for n in ({"verbunden": True}, {"art": "firma"}, {"bekannt": True, "art": "wpa"}, {"art": "wpa"}, {"art": "offen"})]
      == ["verbunden", "geht-nicht", "direkt", "passwort", "direkt"])

# Verwalter: nichts wartet, Verbinden während einer Suche wird vorgemerkt
nm2.aktiv = "u-heim"
nm2.langsam = 0.4
protokoll = []
v = wlan.Verwalter(protokoll.append)
t0 = time.monotonic()
v.suchen()
ok_vorgemerkt = v.verbinden("Proberaum", "probe1234", "WPA2")
pruef("Verwalter: kehrt sofort zurück", time.monotonic() - t0 < 0.1 and ok_vorgemerkt and v.vorgemerkt())
for _ in range(100):
    if not v.beschaeftigt() and not v.vorgemerkt():
        break
    time.sleep(0.05)
pruef("Verwalter: Suche und danach Verbinden erledigt", v.ergebnis and v.ergebnis["ok"] and v.stand["wlan"]["ssid"] == "Proberaum"
      and any(n["ssid"] == "Proberaum" and n["verbunden"] for n in v.naehe))
pruef("Verwalter: Liste – verbundenes zuerst, dann gespeicherte", [n["ssid"] for n in v.naehe][:2] == ["Heim", "Proberaum"] or v.naehe[0]["verbunden"])
pruef("Protokoll ohne Passwort", protokoll and not any("probe1234" in z for z in protokoll))
nm2.langsam = 0

# Bildschirm-Tastatur (gemeinsam für Mischpult und DJ-Pult)
import bildtastatur  # noqa: E402
from canvas_attrappe import C  # noqa: E402
nm2.aktiv = "u-heim"
v = wlan.Verwalter()
t = bildtastatur.Tastatur("Proberaum", "WPA2", v)
for k in ["shift", "p", "r", "o", "b", "e", "ebene:123", "1", "2", "3", "4"]:
    t.tippen(k)
pruef("Tastatur: ⇧ macht nur den nächsten Buchstaben groß, 123 für Zahlen", t.pw.text() == "Probe1234")
t.tippen("loeschen")
pruef("Tastatur: ⌫ löscht", t.pw.text() == "Probe123")
pruef("Tastatur: verborgen, Auge zeigt", t.pw.sicht() == "•" * 8 and (t.tippen("auge") or t.pw.sicht() == "Probe123"))
alle = set()
for eb in bildtastatur.REIHEN:
    for r in bildtastatur.REIHEN[eb]:
        pruef(f"Tastatur {eb}: jede Reihe 10 Einheiten breit", abs(sum(bildtastatur.BREITE.get(k, 1.0) for k in r) - 10) < 1e-9)
        alle |= {k for k in r if len(k) == 1}
pruef("Tastatur: nur ASCII-Zeichen (WPA)", all(32 < ord(z) < 127 for z in alle))
t.tippen("ebene:abc")
cv = C(800, 480)
hits = t.zeichnen(cv, lambda *a, **k: cv.create_rectangle(*a[:4]), 800, 480, {x: "#000000" for x in
                  ("bg", "karte", "karte2", "linie", "gold", "gold2", "champ", "tx2", "rot", "gruen", "orange")}, "DejaVu Sans")
tasten_h = [h for h in hits if h[4] != "zurueck"]
pruef("Tastatur: alles im Bild", all(0 <= h[0] < h[2] <= 800 and 0 <= h[1] < h[3] <= 480 for h in hits))
pruef("Tastatur: Tasten groß genug für den Finger (≥ 60 × 60 px bei 800 × 480)",
      min(h[2] - h[0] for h in tasten_h) >= 60 and min(h[3] - h[1] for h in tasten_h) >= 60)
t.fokus = 0
t.fokus_richtung("DOWN")
pruef("Tastatur: Pfeil ▼ wählt die Taste darunter", t.fokus_id() == "a")
t.fokus_linear(-1)
t.fokus_linear(1)
pruef("Tastatur: Regler wählt der Reihe nach", t.fokus_id() == "a")
pruef("Tastatur: Verbinden mit kurzem Passwort → Hinweis, kein Auftrag",
      bildtastatur.Tastatur("X", "", v).tippen("verbinden") == "" and not v.beschaeftigt())
erg = t.tippen("verbinden")
pruef("Tastatur: Verbinden → Auftrag im Hintergrund", erg == "verbindet" and t.pw.wartet)
for _ in range(100):
    if t.nachsehen():
        break
    time.sleep(0.02)
pruef("Tastatur: falsches Passwort (Probe123) → Meldung, Passwort bleibt zum Ändern",
      not t.pw.wartet and t.pw.meldung[1] == "rot" and t.pw.text() == "Probe123" and nm2.profile[nm2.aktiv]["ssid"] == "Heim")
pruef("Tastatur: BACK vergisst das Passwort", t.tippen("zurueck") == "zurueck" and t.pw.text() == "")

wlan._nm = lambda *a, zeit=20: (127, "nmcli fehlt")
wlan.da = lambda: False
pruef("ohne NetworkManager: klare Auskunft statt Absturz", wlan.stand()["da"] is False)

print("WLAN-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
