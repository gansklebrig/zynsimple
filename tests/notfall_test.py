#!/usr/bin/env python3
"""🛟 Notfall in der Zentrale (dj/notfall.py) – ohne Zynthian, mit Attrappen für systemd-run, systemctl, curl, unzip:
  • jeder Knopf löst nur seinen festen Ablauf aus (keine fremden Knöpfe, keine Befehle von außen), Ausgabe streamt,
    Ergebnis grün/rot, ein Ablauf zur Zeit, der Stand überlebt einen Neustart der Zentrale
  • Terminal: im Heimnetz mit PIN ok, ohne PIN abgelehnt, fremde Seite / kein JSON / fremder Host abgelehnt,
    über den Eingang für draußen standardmäßig 403, mit Einstellung + frisch bestätigtem Passwort erlaubt,
    Zeitgrenze und Abbrechen wirken, Sitzung endet nach 15 min ohne Eingabe, Protokoll ohne Passwörter
Schreibt nie unter /zynthian oder /run."""
import http.client
import importlib
import json
import os
import stat
import sys
import tempfile
import threading
import time

T = tempfile.mkdtemp(prefix="notfall-test-")
BIN = os.path.join(T, "bin")
MEIN = os.path.join(T, "mein")
RUN = os.path.join(T, "run")
AUFRUFE = os.path.join(T, "aufrufe.txt")
for d in (BIN, MEIN, RUN, os.path.join(MEIN, "zynsimple")):
    os.makedirs(d, exist_ok=True)
os.environ.update(ZS_MEIN=MEIN, ZS_RUN=RUN, ZS_NOTFALL_DIR=os.path.join(MEIN, "zynsimple", "notfall"),
                  ZS_NOTFALL_ZS=os.path.join(MEIN, "zynsimple"), ZS_TERMINAL_LOG=os.path.join(MEIN, "zynsimple", "terminal.log"),
                  ZS_FERN_DATEI=os.path.join(T, "fern.json"), ZS_FERN_LOG=os.path.join(T, "fern.log"),
                  ZS_FERN_EINRICHT_LOG=os.path.join(T, "einrichten.log"), ZS_AUFTRITT=os.path.join(T, "auftritt"),
                  ZS_TAILSCALE=os.path.join(BIN, "tailscale"), ZS_FERN_PORT="0", ZS_STEMS_LISTE=os.path.join(T, "sl.json"),
                  ZS_DIAG_ORDNER=os.path.join(T, "diag"), NF_TEST_AUFRUFE=AUFRUFE, NF_TEST_T=T,
                  PATH=BIN + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"))
for k in ("ZS_WECHSEL_MERKER", "ZS_INST_MERKER", "ZS_DT_MARKE", "ZS_DT_STOPP", "ZS_DT_AUFRAEUMEN", "ZS_START_AKTION", "ZS_KEINE_RETTUNG"):
    os.environ.pop(k, None)


def attrappe(name, text):
    p = os.path.join(BIN, name)
    with open(p, "w") as f:
        f.write(text)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


# systemd-run: Optionen überspringen, den Rest losgelöst starten (wie eine eigene Einheit)
attrappe("systemd-run", """#!/bin/bash
echo "systemd-run $*" >> "$NF_TEST_AUFRUFE"
U=""
while [ $# -gt 0 ]; do case "$1" in --unit) U="$2"; shift 2;; --*) shift;; *) break;; esac; done
touch "$NF_TEST_T/einheit-$U"
nohup bash -c '"$@"; rm -f "$NF_TEST_T/einheit-$0"' "$U" "$@" >/dev/null 2>&1 &
exit 0
""")
attrappe("systemctl", """#!/bin/bash
echo "systemctl $*" >> "$NF_TEST_AUFRUFE"
case "$1" in is-active) [ -f "$NF_TEST_T/einheit-$2" ] && { echo active; exit 0; }; for a in "$@"; do grep -qx -- "$a" "$NF_TEST_T/aktiv" 2>/dev/null && { [ "$2" = -q ] || echo active; exit 0; }; done
  [ "$2" = -q ] || echo inactive; exit 3;; esac
exit 0
""")
attrappe("zynsimple-notfall", '#!/bin/bash\necho "zynsimple-notfall $*" >> "$NF_TEST_AUFRUFE"\n')
attrappe("zynsimple-dj", '#!/bin/bash\necho "zynsimple-dj $*" >> "$NF_TEST_AUFRUFE"\n')
attrappe("curl", """#!/usr/bin/env python3
import os, sys, zipfile
with open(os.environ["NF_TEST_AUFRUFE"], "a") as f:
    f.write("curl " + " ".join(sys.argv[1:]) + "\\n")
if os.path.exists(os.path.join(os.environ["NF_TEST_T"], "offline")):
    print("curl: (6) Could not resolve host", file=sys.stderr); sys.exit(6)
url = [a for a in sys.argv[1:] if a.startswith("https://")][0]
ziel = sys.argv[sys.argv.index("-o") + 1]
repo, zweig = url.split("/")[4], url.rsplit("/", 1)[1]
with zipfile.ZipFile(ziel, "w") as z:
    z.writestr(f"{repo}-{zweig}/install.sh", 'echo "SCHRITT 1/2 Kopiere"\\nsleep ${NF_TEST_SCHLAF:-0}\\n'
               'echo "INSTALL $(basename "$(dirname "$0")")" >> "$NF_TEST_AUFRUFE"\\necho "SCHRITT 2/2 Dienste"\\n'
               'echo "Fertig! Version 9.9 ist installiert."\\n')
""")
attrappe("unzip", """#!/usr/bin/env python3
import sys, zipfile
zipfile.ZipFile([a for a in sys.argv[1:] if not a.startswith("-")][0]).extractall(".")
""")

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import fern  # noqa: E402
import notfall  # noqa: E402
import zentrale as z  # noqa: E402

fern.ITERATIONEN = 2000
fern.soll_offen = lambda: True
notfall.TERMINAL_ZEIT = (1, 600, 120)            # im Test: Zeitgrenze ab 1 s
PIN = {"wert": ""}
z.einstellungen = lambda: {"pin": PIN["wert"]}
fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  [{info}]"))
    fehler += 0 if ok else 1


def aufrufe():
    try:
        return open(AUFRUFE).read()
    except OSError:
        return ""


lan = z.ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=lan.serve_forever, daemon=True).start()
draussen = z.ThreadingHTTPServer(("127.0.0.1", 0), z.AussenHandler)
threading.Thread(target=draussen.serve_forever, daemon=True).start()
LAN, AUS = lan.server_address[1], draussen.server_address[1]


def anfrage(methode, pfad, daten=None, kopf=None, port=None, cookie="", roh=None):
    port = port or LAN
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    h = {"Host": f"127.0.0.1:{port}" if port == LAN else "zynthian.test.ts.net"}
    if port == AUS:
        h["X-Forwarded-For"] = "5.6.7.8"
    if cookie:
        h["Cookie"] = f"{fern.COOKIE}={cookie}"
    if daten is not None:
        h["Content-Type"] = "application/json"
    h.update(kopf or {})
    c.request(methode, pfad, roh if roh is not None else (json.dumps(daten).encode() if daten is not None else None), h)
    r = c.getresponse()
    try:
        j = json.loads(r.read())
    except ValueError:
        j = {}
    c.close()
    return r.status, j


def bis_fertig(port=LAN, cookie="", grenze=20):
    """liest die Ausgabe Stück für Stück (wie die Seite alle 0,5 s) → (letzter Stand, ganzer Text, Zahl der Stücke)"""
    ab, text, stuecke, t0 = 0, "", 0, time.time()
    while time.time() - t0 < grenze:
        st, j = anfrage("GET", f"/api/notfall/lauf?ab={ab}", port=port, cookie=cookie)
        lauf = j.get("lauf") or {}
        if lauf.get("text"):
            text += lauf["text"]
            stuecke += 1
        ab = lauf.get("ab", ab)
        if lauf and not lauf.get("laeuft"):
            st, j = anfrage("GET", f"/api/notfall/lauf?ab={ab}", port=port, cookie=cookie)
            text += (j.get("lauf") or {}).get("text", "")
            return lauf, text, stuecke
        time.sleep(0.2)
    return {}, text, stuecke


# =============================================================================================================
# Knöpfe
# =============================================================================================================
st, j = anfrage("GET", "/api/notfall")
ids = {k["id"] for k in j.get("knoepfe", [])}
pruef("Übersicht: alle Knöpfe da", st == 200 and {"zs_stabil", "zs_main", "zs_vorher", "mischpult", "zurueck", "dj", "jack",
                                                   "aufraeumen", "selbstheilung", "bibliothek", "uebernehmen", "senden", "tekk", "bardhero", "barden",
                                                   "neustart"} <= ids, j)
pruef("Übersicht: jeder Knopf hat Titel und Erklärung", all(k["titel"] and len(k["text"]) > 20 for k in j["knoepfe"]))
pruef("Übersicht ohne PIN: Terminal gesperrt mit Hinweis „erst eine PIN setzen“", not j["terminal"]["darf"]
      and j["terminal"].get("pin_fehlt") and "erst eine PIN setzen" in j["terminal"]["grund"] and not j["terminal"]["unterwegs"], j["terminal"])
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"})
pruef("ohne PIN: Terminal öffnen → 403 mit Hinweis", st == 403 and j.get("pin_fehlt") and "Zentrale → Einstellungen" in j.get("fehler", ""), j)
st, j = anfrage("GET", "/api/notfall/terminal?sitzung=x&ab=0")
pruef("ohne PIN: auch Terminal lesen → 403", st == 403 and j.get("pin_fehlt"))
st, j = anfrage("POST", "/api/notfall/einstellung", {"terminal_unterwegs": True})
pruef("ohne PIN: „Terminal auch von unterwegs“ lässt sich nicht einschalten", st == 403 and not notfall.einstellung()["terminal_unterwegs"])

st, j = anfrage("POST", "/api/notfall/los", {"knopf": "zs_stabil; rm -rf /"})
pruef("unbekannter Knopf → abgelehnt", st == 400 and "Unbekannt" in j.get("fehler", ""))
st, j = anfrage("POST", "/api/notfall/los", {"knopf": "mischpult", "befehl": "touch " + os.path.join(T, "boese")})
lauf, text, _ = bis_fertig()
pruef("Mischpult neu starten: systemctl restart zynthian", "systemctl restart zynthian" in aufrufe(), aufrufe())
pruef("ein mitgeschicktes „befehl“ wird nie ausgeführt", not os.path.exists(os.path.join(T, "boese")))
pruef("Abläufe laufen losgelöst über systemd-run (eigene Einheit)", "--unit zynsimple-notfall-" in aufrufe())
pruef("gewollter Wechsel gemerkt (die Wache rettet nicht dazwischen)", os.path.exists(os.path.join(RUN, "zynsimple-wechsel")))

# ZynSimple neu installieren (Stabil) – genau der SSH-Weg, mit Attrappen
open(AUFRUFE, "w").close()
open(os.path.join(T, "aktiv"), "w").close()
os.environ["NF_TEST_SCHLAF"] = "1.2"
st, j = anfrage("POST", "/api/notfall/los", {"knopf": "zs_stabil"})
pruef("Stabil: gestartet", st == 200 and j.get("ok"), j)
st2, j2 = anfrage("POST", "/api/notfall/los", {"knopf": "zs_main"})
pruef("zweiter Ablauf, solange einer läuft → abgelehnt", st2 == 400 and "läuft noch" in j2.get("fehler", ""), j2)
lauf, text, stuecke = bis_fertig()
os.environ["NF_TEST_SCHLAF"] = "0"
a = aufrufe()
pruef("Stabil: ZIP von codeload …/heads/stabil", "https://codeload.github.com/gansklebrig/zynsimple/zip/refs/heads/stabil" in a, a)
pruef("Stabil: install.sh aus zynsimple-stabil", "INSTALL zynsimple-stabil" in a, a)
pruef("Stabil: Ergebnis grün", lauf.get("ergebnis") == "ok" and lauf.get("code") == 0, lauf)
pruef("Ausgabe streamt in mehreren Stücken und ist vollständig", stuecke >= 2 and "SCHRITT 1/3" in text and "Fertig! Version 9.9" in text,
      f"{stuecke} · {text[-200:]}")
pruef("Ausgabe ohne interne Endzeile", "@@ENDE" not in text)
pruef("Arbeitsordner auf der Karte wieder weg", not os.path.exists(os.path.join(MEIN, ".notfall-arbeit")))

open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "zs_main"})
lauf, text, _ = bis_fertig()
pruef("Test/main: …/heads/main und zynsimple-main", "refs/heads/main" in aufrufe() and "INSTALL zynsimple-main" in aufrufe()
      and lauf.get("ergebnis") == "ok")

# kein Internet → rot mit Grund
open(os.path.join(T, "offline"), "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "zs_stabil"})
lauf, text, _ = bis_fertig()
os.remove(os.path.join(T, "offline"))
pruef("ohne Internet: Ergebnis rot, Grund steht da", lauf.get("ergebnis") == "fehler" and "Kein Internet" in text, text[-200:])

# zu wenig Platz auf der Karte: „neu installieren“ bricht vorher ab, lädt nichts
open(AUFRUFE, "w").close()
_pz, _pa = notfall.PLATZ_ZS_MB, notfall.PLATZ_APP_MB
notfall.PLATZ_ZS_MB = notfall.PLATZ_APP_MB = 10 ** 9
notfall.ABLAEUFE = notfall._ablaeufe()
anfrage("POST", "/api/notfall/los", {"knopf": "zs_stabil"})
lauf, text, _ = bis_fertig()
anfrage("POST", "/api/notfall/los", {"knopf": "tekk"})
lauf2, text2, _ = bis_fertig()
notfall.PLATZ_ZS_MB, notfall.PLATZ_APP_MB = _pz, _pa
notfall.ABLAEUFE = notfall._ablaeufe()
pruef("zu wenig Platz: ZynSimple/Apps neu installieren brechen vorher ab, ohne zu laden",
      lauf.get("ergebnis") == "fehler" and "Zu wenig Platz auf der Karte – nichts geändert" in text
      and lauf2.get("ergebnis") == "fehler" and "Zu wenig Platz" in text2 and "curl" not in aufrufe(), (text[-300:], aufrufe()))

# vorige Version
anfrage("POST", "/api/notfall/los", {"knopf": "zs_vorher"})
lauf, text, _ = bis_fertig()
pruef("ohne .vorher: rot, „keine gesicherte vorige Version“", lauf.get("ergebnis") == "fehler" and "keine gesicherte" in text)
V = os.path.join(MEIN, "zynsimple", ".vorher")
os.makedirs(V)
with open(os.path.join(V, "VERSION"), "w") as f:
    f.write("8.0\n")
with open(os.path.join(V, "install.sh"), "w") as f:
    f.write('echo "INSTALL vorher $(basename "$(dirname "$0")")" >> "$NF_TEST_AUFRUFE"\necho "Fertig! Version 8.0 ist installiert."\n')
anfrage("POST", "/api/notfall/los", {"knopf": "zs_vorher"})
lauf, text, _ = bis_fertig()
pruef("vorige Version: von einer Kopie installiert, .vorher bleibt", lauf.get("ergebnis") == "ok" and "INSTALL vorher zynsimple-vorher" in aufrufe()
      and os.path.isfile(os.path.join(V, "install.sh")) and "Vorige Version: 8.0" in text, text)

# die übrigen Knöpfe – je nur ihr fester Weg
open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "zurueck"})
bis_fertig()
pruef("Zurück ins Mischpult: zynsimple-notfall (Notausgang)", "zynsimple-notfall zentrale" in aufrufe())
with open(os.path.join(T, "aktiv"), "w") as f:
    f.write("zynsimple-dj\n")
open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "dj"})
lauf, _, _ = bis_fertig()
pruef("DJ-Pult läuft: systemctl restart zynsimple-dj", "systemctl restart zynsimple-dj" in aufrufe() and lauf.get("ergebnis") == "ok",
      (aufrufe(), lauf))
open(os.path.join(T, "aktiv"), "w").close()
open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "dj"})
bis_fertig()
pruef("DJ-Pult läuft nicht: zynsimple-dj dj", "zynsimple-dj dj" in aufrufe())
with open(os.path.join(T, "aktiv"), "w") as f:
    f.write("zynthian\njack2\n")
open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "jack"})
lauf, text, _ = bis_fertig()
a = aufrufe()
pruef("JACK: erst jack2, dann das laufende Programm neu", "systemctl restart jack2" in a and "systemctl restart zynthian" in a
      and a.index("restart jack2") < a.index("restart zynthian") and "zynsimple-dj" not in a.split("restart jack2")[1], a)
open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "tekk"})
lauf, text, _ = bis_fertig()
pruef("Tekk-Maschine: …/tekkkeee/…/stabil und dessen install.sh", "gansklebrig/tekkkeee/zip/refs/heads/stabil" in aufrufe()
      and "INSTALL tekkkeee-stabil" in aufrufe() and lauf.get("ergebnis") == "ok", text)
open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "bardhero"})
lauf, _, _ = bis_fertig()
pruef("Bard Hero: …/Bard-Hero/…", "gansklebrig/Bard-Hero/zip/refs/heads/stabil" in aufrufe() and lauf.get("ergebnis") == "ok")
open(AUFRUFE, "w").close()
anfrage("POST", "/api/notfall/los", {"knopf": "neustart"})
lauf, text, _ = bis_fertig()
time.sleep(1.5)                                   # nach der Endzeile kommt erst der Neustart
pruef("Zynthian neu starten: systemctl reboot, Ergebnis grün", "systemctl reboot" in aufrufe() and lauf.get("ergebnis") == "ok", (text, aufrufe(), lauf))

# Merker aufräumen
for n in ("zynsimple-dauertest.laeuft", "zynsimple-dauertest.stopp", "zynsimple-start-aktion"):
    open(os.path.join(RUN, n), "w").close()
_sa = os.path.join(RUN, "zynsimple-start-aktion")
os.utime(_sa, (time.time() - 30, time.time() - 30))         # frisch (30 s): gehört zu einem laufenden Programmstart
anfrage("POST", "/api/notfall/los", {"knopf": "aufraeumen"})
lauf, text, _ = bis_fertig()
pruef("Aufräumen: frischer Start-Auftrag (< 2 min) bleibt", os.path.exists(_sa) and "frisch" in text, (os.listdir(RUN), text))
for n in ("zynsimple-dauertest.laeuft", "zynsimple-dauertest.stopp"):
    open(os.path.join(RUN, n), "w").close()
os.utime(_sa, (time.time() - 300, time.time() - 300))       # vergessen (5 min alt)
with open(os.path.join(RUN, "zynsimple-installation"), "w") as f:
    f.write(f"{int(time.time()) + 600} 999999 zynsimple\n")
with open(os.path.join(RUN, "zynsimple-wechsel"), "w") as f:
    f.write(f"{int(time.time()) - 5} alt\n")
os.makedirs(os.path.join(MEIN, "nicht-anfassen"))
anfrage("POST", "/api/notfall/los", {"knopf": "aufraeumen"})
lauf, text, _ = bis_fertig()
rest = sorted(os.listdir(RUN))
pruef("Aufräumen: verwaiste Merker weg (Dauertest, Installation, Start-Auftrag, Wechsel)", rest == [], f"{rest} · {text}")
pruef("Aufräumen: sagt, was weg ist", lauf.get("ergebnis") == "ok" and "Merker entfernt" in text, text)
pruef("Aufräumen: nichts anderes angefasst", os.path.isdir(os.path.join(MEIN, "nicht-anfassen")))

# Zentrale startet neu → der Stand ist noch da
importlib.reload(notfall)
s = notfall.stand(0)
pruef("nach Neustart der Zentrale: letzter Ablauf samt Ausgabe noch lesbar", s and s["knopf"] == "aufraeumen" and "Merker" in s["text"])
notfall.einhaengen(z.Handler)                     # schon eingehängt → nichts doppelt
notfall.TERMINAL_ZEIT = (1, 600, 120)

# =============================================================================================================
# Terminal – Heimnetz
# =============================================================================================================
PIN["wert"] = "4711"
st, j = anfrage("GET", "/api/notfall", kopf={"X-Zynsimple-Pin": "4711"})
pruef("Übersicht mit PIN: Terminal im Heimnetz erlaubt", st == 200 and j["terminal"]["darf"] and not j["terminal"].get("pin_fehlt"), j.get("terminal"))
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"})
pruef("PIN gesetzt, ohne PIN → abgelehnt (auch vom Gerät selbst)", st == 401 and j.get("fehler") == "pin")
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"}, kopf={"X-Zynsimple-Pin": "1234"})
pruef("falsche PIN → abgelehnt", st == 401)
P = {"X-Zynsimple-Pin": "4711"}
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"}, kopf=dict(P, Origin="http://boese.example"))
pruef("fremde Seite (Origin) → abgelehnt", st == 403 and "Fremde" in j.get("fehler", ""))
st, j = anfrage("POST", "/api/notfall/terminal", None, kopf=dict(P, **{"Content-Type": "text/plain"}), roh=b'{"was":"oeffnen"}')
pruef("ohne JSON → abgelehnt", st == 415)
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"}, kopf=dict(P, Host="zynthian.boese.example"))
pruef("fremder Host-Name (DNS-Rebinding) → abgelehnt", st == 403)
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"}, kopf=P)
SID = j.get("sitzung", "")
pruef("im Heimnetz mit PIN: Terminal öffnet", st == 200 and SID, j)


def befehl(text, zeit=None, warten=True):
    st, j = anfrage("POST", "/api/notfall/terminal", {"was": "befehl", "sitzung": SID, "befehl": text, "zeit": zeit}, kopf=P)
    if st != 200:
        return st, j, ""
    ab, aus, t0, zwischen = 0, "", time.time(), []
    while warten and time.time() - t0 < 20:
        st2, k = anfrage("GET", f"/api/notfall/terminal?sitzung={SID}&ab={ab}", kopf=P)
        aus += k.get("text", "")
        ab = k.get("ab", ab)
        zwischen.append((k.get("laeuft"), aus))
        if not k.get("laeuft"):
            break
        time.sleep(0.15)
    return st, {"stand": k if warten else j, "zwischen": zwischen}, aus


st, j, aus = befehl("echo hallo-notfall; echo fehler >&2; exit 3")
pruef("Befehl läuft, Ausgabe und Fehlerausgabe kommen an", "hallo-notfall" in aus and "fehler" in aus and "[Ende 3" in aus, aus)
st, j, aus = befehl(f"cd {T}")
st, j, aus = befehl("pwd")
pruef("„cd“ bleibt für den nächsten Befehl", T in aus and j["stand"]["cwd"] == T, aus)
st, j, aus = befehl("for i in 1 2 3; do echo zeile$i; sleep 0.4; done")
teil = [a for l, a in j["zwischen"] if l and "zeile1" in a and "zeile3" not in a]
pruef("Ausgabe streamt, während der Befehl läuft", bool(teil) and "zeile3" in aus, j["zwischen"][-1:])
t0 = time.time()
st, j, aus = befehl("sleep 30; echo nie", zeit=1)
pruef("Zeitgrenze beendet den Befehl", time.time() - t0 < 10 and "Zeitgrenze" in aus and "\nnie" not in aus, aus)
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "befehl", "sitzung": SID, "befehl": "sleep 30; echo nie", "zeit": 60}, kopf=P)
st2, j2 = anfrage("POST", "/api/notfall/terminal", {"was": "befehl", "sitzung": SID, "befehl": "echo zwei"}, kopf=P)
pruef("ein Befehl zur Zeit je Sitzung", st == 200 and st2 == 400 and "läuft noch" in j2.get("fehler", ""), (st, j, st2, j2))
time.sleep(0.3)
t0 = time.time()
anfrage("POST", "/api/notfall/terminal", {"was": "abbrechen", "sitzung": SID}, kopf=P)
k = {}
while time.time() - t0 < 10:
    _, k = anfrage("GET", f"/api/notfall/terminal?sitzung={SID}&ab=0", kopf=P)
    if not k.get("laeuft"):
        break
    time.sleep(0.1)
pruef("Abbrechen beendet den Befehl", not k.get("laeuft") and time.time() - t0 < 6 and "abgebrochen" in k.get("text", "")
      and k.get("code") != 0, k.get("text", "")[-200:])
st, j, aus = befehl("echo x --password Geheim-PW-1 token=abc123xyz ghp_ABCDEFGHIJKLMNOP; nmcli dev wifi connect Netz password WlanPW-99")
st, j, aus = befehl("echo 'gans:Neues-PW-7' | chpasswd --dry-run 2>/dev/null; true")
log = open(os.environ["ZS_TERMINAL_LOG"]).read()
pruef("Protokoll: Sitzung und Befehle stehen drin", "SITZUNG AUF" in log and "BEFEHL" in log and "echo hallo-notfall" in log and "ENDE" in log)
pruef("Protokoll: ohne Passwörter, Schlüssel, PIN", not any(x in log for x in ("Geheim-PW-1", "abc123xyz", "ABCDEFGHIJKLMNOP", "WlanPW-99",
                                                                             "Neues-PW-7", "4711")), log[-600:])
pruef("Protokoll: nur für root lesbar", stat.S_IMODE(os.stat(os.environ["ZS_TERMINAL_LOG"]).st_mode) == 0o600)
try:
    notfall.terminal_lesen(SID, "heim:192.168.1.99")
    pruef("Sitzung gilt nur für den, der sie geöffnet hat", False)
except notfall.TerminalFehler:
    pruef("Sitzung gilt nur für den, der sie geöffnet hat", True)
notfall._sitzungen[SID]["zuletzt"] -= notfall.TERMINAL_UNTAETIG_S + 5
st, j = anfrage("GET", f"/api/notfall/terminal?sitzung={SID}&ab=0", kopf=P)
pruef("nach 15 min ohne Eingabe: Sitzung zu", st == 410 and "15 Minuten" in j.get("fehler", ""), j)
pruef("Ablauf steht im Protokoll", "ABGELAUFEN" in open(os.environ["ZS_TERMINAL_LOG"]).read())


class Schein:                                       # für darf_terminal ohne echten Server
    AUSSEN = False

    def __init__(self, ip, host="192.168.1.20:8091"):
        self.client_address = (ip, 1)
        self.headers = {"Host": host, "X-Zynsimple-Pin": "4711"}
        self.path = "/api/notfall/terminal"


pruef("Heimnetz-Adresse: erlaubt", notfall.darf_terminal(Schein("192.168.1.20"))[2] is None)
pruef("über Tailscale direkt (100.64/10): abgelehnt", notfall.darf_terminal(Schein("100.101.2.3"))[2][0] == 403)
pruef("öffentliche Adresse: abgelehnt", notfall.darf_terminal(Schein("8.8.8.8"))[2][0] == 403)
pruef("Host-Namen: IP, zynthian.local, zynthian erlaubt; fremde Domain nicht",
      all(notfall.host_heimisch(h) for h in ("192.168.1.5:8091", "zynthian.local:8091", "zynthian", "[fe80::1]:8091"))
      and not notfall.host_heimisch("zynthian.boese.example") and not notfall.host_heimisch(""))

# =============================================================================================================
# Terminal und Knöpfe – von unterwegs (Eingang für draußen)
# =============================================================================================================
fern.konto_anlegen("gans@example.org", "Feuerinsel-2026!")
st, j = anfrage("POST", "/fern/anmelden", {"email": "gans@example.org", "passwort": "Feuerinsel-2026!"}, port=AUS)
TOK = fern.anmelden("gans@example.org", "Feuerinsel-2026!", "5.6.7.8")
st, j = anfrage("GET", "/api/notfall", port=AUS)
pruef("unterwegs ohne Anmeldung: nichts", st == 401)
st, j = anfrage("GET", "/api/notfall", port=AUS, cookie=TOK)
pruef("unterwegs angemeldet: Übersicht ja, Terminal aus, kein Terminal-Protokoll", st == 200 and j["aussen"] and not j["terminal"]["darf"]
      and "terminal_log" not in j, j.get("terminal"))
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"}, port=AUS, cookie=TOK)
pruef("unterwegs: Terminal standardmäßig 403", st == 403 and j.get("terminal") == "aus", j)
st, j = anfrage("GET", "/api/notfall/terminal?sitzung=x&ab=0", port=AUS, cookie=TOK)
pruef("unterwegs: auch Lesen 403", st == 403)
st, j = anfrage("POST", "/api/notfall/einstellung", {"terminal_unterwegs": True}, port=AUS, cookie=TOK)
pruef("unterwegs: Einstellung lässt sich nicht von draußen einschalten", st == 403 and not notfall.einstellung()["terminal_unterwegs"])
st, j = anfrage("POST", "/api/notfall/einstellung", {"terminal_unterwegs": True})
pruef("Heimnetz ohne PIN: Einstellung abgelehnt", st == 401 and not notfall.einstellung()["terminal_unterwegs"])
st, j = anfrage("POST", "/api/notfall/einstellung", {"terminal_unterwegs": True}, kopf=P)
pruef("Heimnetz mit PIN: „Terminal auch von unterwegs“ an", st == 200 and notfall.einstellung()["terminal_unterwegs"])
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"}, port=AUS, cookie=TOK, kopf={"Origin": "https://boese.example"})
pruef("unterwegs: fremde Seite abgelehnt", st == 403 and "Fremde" in j.get("fehler", ""))
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "oeffnen"}, port=AUS, cookie=TOK)
FSID = j.get("sitzung", "")
pruef("unterwegs mit Einstellung + frisch bestätigt: Terminal öffnet", st == 200 and FSID, j)
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "befehl", "sitzung": FSID, "befehl": "echo von-unterwegs"}, port=AUS, cookie=TOK)
time.sleep(0.6)
st, j = anfrage("GET", f"/api/notfall/terminal?sitzung={FSID}&ab=0", port=AUS, cookie=TOK)
pruef("unterwegs: Befehl läuft", st == 200 and "von-unterwegs" in j.get("text", ""), j)
st, j = anfrage("GET", f"/api/notfall/terminal?sitzung={SID}&ab=0", port=AUS, cookie=TOK)
pruef("unterwegs: fremde (Heimnetz-)Sitzung nicht nutzbar", st == 410)
st, j = anfrage("POST", "/api/notfall/los", {"knopf": "mischpult"}, port=AUS, cookie=TOK)
pruef("unterwegs: Notfall-Knopf mit frischer Bestätigung geht", st == 200, j)
bis_fertig(port=AUS, cookie=TOK)
d = fern._laden()
d["sitzungen"][fern._schluessel(TOK)]["frisch"] -= fern.FRISCH_SEK + 5
fern._speichern(d)
st, j = anfrage("GET", f"/api/notfall/terminal?sitzung={FSID}&ab=0", port=AUS, cookie=TOK)
pruef("unterwegs, nicht mehr frisch: Terminal lesen → „bestaetigen“", st == 403 and j.get("fehler") == "bestaetigen")
st, j = anfrage("POST", "/api/notfall/terminal", {"was": "befehl", "sitzung": FSID, "befehl": "echo nein"}, port=AUS, cookie=TOK)
pruef("unterwegs, nicht mehr frisch: Befehl → „bestaetigen“", st == 403 and j.get("fehler") == "bestaetigen")
st, j = anfrage("POST", "/api/notfall/los", {"knopf": "zurueck"}, port=AUS, cookie=TOK)
pruef("unterwegs, nicht mehr frisch: Knopf → „bestaetigen“", st == 403 and j.get("fehler") == "bestaetigen")
st, j = anfrage("GET", "/api/notfall/lauf?ab=0", port=AUS, cookie=TOK)
pruef("unterwegs: Ausgabe ansehen geht ohne Bestätigung", st == 200 and j.get("lauf"))
log = open(os.environ["ZS_TERMINAL_LOG"]).read()
pruef("Protokoll: unterwegs-Sitzung mit Konto und Adresse, ohne Passwort", "unterwegs gans@example.org (5.6.7.8)" in log
      and "Feuerinsel" not in log and "EINSTELLUNG" in log, log[-400:])
alle_logs = "".join(open(os.path.join(os.environ["ZS_NOTFALL_DIR"], n), errors="replace").read()
                    for n in os.listdir(os.environ["ZS_NOTFALL_DIR"]))
pruef("Ablauf-Protokolle ohne Passwort und PIN", "Feuerinsel" not in alle_logs and "4711" not in alle_logs)

# Protokoll der Schwärzung im Einzelnen
for roh, weg in (("curl https://gans:Pw-123@github.com/x", "Pw-123"), ("mysql -uroot -pGeheim1 db", "Geheim1"),
                 ("export TOKEN=abc999", "abc999"), ("sshpass -p Hallo123 ssh pi@x", "Hallo123"),
                 ("wpa_passphrase Netz", ""), ("nmcli con modify x wifi-sec.psk Sehr-Geheim", "Sehr-Geheim"),
                 ("wpa_passphrase MeinNetz Wlan-Geheim9", "Wlan-Geheim9"),
                 ("curl -H 'Authorization: Bearer abcTOKEN987' x", "abcTOKEN987"),
                 ("curl -u gans:Pw-777 https://x", "Pw-777"),
                 ("tailscale up --authkey tskey-auth-k123456", "k123456"),
                 ("tailscale up --auth-key=Schluessel55", "Schluessel55")):
    pruef(f"Schwärzen: {roh.split()[0]} …", not weg or weg not in notfall.schwaerzen(roh), notfall.schwaerzen(roh))
for roh in ("ls -la /root", "systemctl restart zynthian", "git log --oneline -5", "journalctl -u jack2 -n 50"):
    pruef(f"Schwärzen lässt Harmloses stehen: {roh}", notfall.schwaerzen(roh) == roh, notfall.schwaerzen(roh))
# DNS-Rebinding: „.box“ ist eine echte Internet-Endung – nur „.fritz.box“ zählt als Heimnetz
pruef("Host „boese.box“ zählt nicht als Heimnetz", not notfall.host_heimisch("boese.box:8091")
      and notfall.host_heimisch("zynthian.fritz.box:8091"))

lan.shutdown()
draussen.shutdown()
print("FEHLER:", fehler)
sys.exit(1 if fehler else 0)
