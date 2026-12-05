# -*- coding: utf-8 -*-
"""zyngemeinsam.bluetooth – Musik zusätzlich über Bluetooth (Anlage, Lautsprecher, Kopfhörer). Gilt für ALLE Programme.

Wie es geht: Alles, was ein Programm an den Ausgang des Zynthian schickt (JACK „system:playback_1/2“), bekommt eine
Brücke zusätzlich auf das Bluetooth-Gerät („bluetooth:playback_1/2“ → bluez-alsa → A2DP). Kein Programm muss dafür
etwas umbauen; der Dienst zynsimple-bluetooth spiegelt die Anschlüsse alle 2 s.

Achtung Verzögerung: Bluetooth hinkt 0,15–0,3 s hinterher – zum Hören und für die Anlage gut, zum Live-Spielen über
den Bluetooth-Lautsprecher nicht (dann den Kabelausgang nehmen).

Befehle (für alle Oberflächen – Zentrale, Mischpult, DJ-Pult, Tekk-Maschine, Bard Hero, Barden Beats); jede Antwort ist
EINE Zeile JSON, Fehler stehen in „fehler“. Alles mit Zeitgrenzen, nichts wartet länger als ~40 s:
  bluetooth.py stand                 Stand: {"da", "eingerichtet", "an", "ziel", "verbunden", "bruecke", "geraete": [...]}
  bluetooth.py suchen [sekunden]     8 s suchen (Vorgabe), dann wie „stand“ – mit allen gefundenen Audio-Geräten
  bluetooth.py verbinden MAC         koppeln, vertrauen, verbinden; wird das Ziel, Musik an
  bluetooth.py trennen               Verbindung lösen (Ziel bleibt gemerkt, Musik aus)
  bluetooth.py vergessen MAC         Kopplung löschen (war es das Ziel: kein Ziel mehr)
  bluetooth.py an | aus              Musik auch über Bluetooth: an / aus
  bluetooth.py einrichten            fehlende Pakete holen (bluez-alsa-utils, zita-ajbridge) – einmalig, braucht Internet
  bluetooth.py dienst                der Dienst (zynsimple-bluetooth.service)

Gemerkt in /zynthian/zynthian-my-data/zynsimple/bluetooth.json: {"an": bool, "ziel": MAC, "name": "…"}.
Für Tests: ZS_BT_CTL (bluetoothctl-Attrappe), ZS_BT_JACK_LSP / ZS_BT_JACK_CONNECT / ZS_BT_JACK_DISCONNECT, ZS_BT_KONF.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import einstellungen as _einst

CTL = os.environ.get("ZS_BT_CTL", "bluetoothctl")
KONF = os.environ.get("ZS_BT_KONF", "/zynthian/zynthian-my-data/zynsimple/bluetooth.json")
STAND = os.environ.get("ZS_BT_STAND", "/run/zynsimple-bluetooth.json")      # was der Dienst gerade sieht
JACK_LSP = os.environ.get("ZS_BT_JACK_LSP", "jack_lsp")
JACK_CONNECT = os.environ.get("ZS_BT_JACK_CONNECT", "jack_connect")
JACK_DISCONNECT = os.environ.get("ZS_BT_JACK_DISCONNECT", "jack_disconnect")
JACK_NAME = "bluetooth"
MAC = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
# Audio-Geräte erkennt man am Symbol (audio-card, audio-headset, audio-headphones …) oder am Dienst „Audio Sink“
AUDIO_UUID = "0000110b"
PAKETE = ("bluez-alsa-utils", "zita-ajbridge")


class Fehler(Exception):
    pass


# ---------------------------------------------------------------------------------------------------------
# Werkzeug
# ---------------------------------------------------------------------------------------------------------
def _lauf(args, zeit=10):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=zeit, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or "") if isinstance(e.stdout, str) else ""
    except OSError as e:
        return 127, str(e)


def _ctl(*args, zeit=10):
    return _lauf([CTL] + [str(a) for a in args], zeit)


def werkzeug_da():
    return shutil.which(CTL) is not None or os.path.isfile(CTL)


def bruecken_programm():
    """zita-j2a (bevorzugt: puffert selbst, stört JACK nicht) oder alsa_out. → (Pfad, Art) oder (None, None)"""
    for name, art in (("zita-j2a", "zita"), ("alsa_out", "alsa_out")):
        p = shutil.which(name)
        if p:
            return p, art
    return None, None


def eingerichtet():
    """bluez-alsa da (Dienst oder Programm) und ein Brücken-Programm?"""
    alsa = shutil.which("bluealsa") or shutil.which("bluealsad") or os.path.exists("/usr/share/alsa/alsa.conf.d/20-bluealsa.conf") \
        or os.path.exists("/etc/alsa/conf.d/20-bluealsa.conf")
    return bool(alsa) and bruecken_programm()[0] is not None


def konf():
    d = _einst.lesen(KONF, {})
    return d if isinstance(d, dict) else {}


def konf_setzen(**werte):
    def aendern(d):
        d = d if isinstance(d, dict) else {}
        d.update(werte)
        return d
    return _einst.aendern(KONF, aendern, vorgabe=dict)


# ---------------------------------------------------------------------------------------------------------
# Geräte
# ---------------------------------------------------------------------------------------------------------
def _info(mac):
    c, t = _ctl("info", mac, zeit=5)
    d = {"mac": mac, "name": mac, "gekoppelt": False, "verbunden": False, "vertraut": False, "audio": False}
    for z in t.splitlines():
        z = z.strip()
        if z.startswith("Name:"):
            d["name"] = z.split(":", 1)[1].strip() or mac
        elif z.startswith("Alias:") and d["name"] == mac:
            d["name"] = z.split(":", 1)[1].strip() or mac
        elif z.startswith("Paired:"):
            d["gekoppelt"] = z.endswith("yes")
        elif z.startswith("Connected:"):
            d["verbunden"] = z.endswith("yes")
        elif z.startswith("Trusted:"):
            d["vertraut"] = z.endswith("yes")
        elif z.startswith("Icon:") and "audio" in z:
            d["audio"] = True
        elif z.startswith("UUID:") and (AUDIO_UUID in z.lower() or "Audio Sink" in z):
            d["audio"] = True
    return d


def geraete():
    """Alle bekannten Geräte (gefundene und gekoppelte), Audio-Geräte zuerst, dann nach Name."""
    c, t = _ctl("devices", zeit=5)
    erg = []
    for z in t.splitlines():
        m = re.match(r"^\s*Device\s+([0-9A-Fa-f:]{17})\s*(.*)$", z)
        if m:
            erg.append(_info(m.group(1).upper()))
    erg.sort(key=lambda d: (not d["verbunden"], not d["audio"], not d["gekoppelt"], d["name"].lower()))
    return erg


def _dienst_stand():
    try:
        with open(STAND, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and time.time() - float(d.get("t", 0)) < 15 else {}
    except (OSError, ValueError):
        return {}


def stand(mit_geraeten=True):
    k = konf()
    d = {"da": werkzeug_da(), "eingerichtet": eingerichtet(), "an": bool(k.get("an")), "ziel": k.get("ziel") or "",
         "name": k.get("name") or "", "verbunden": False, "bruecke": False, "geraete": []}
    if not d["da"]:
        d["grund"] = "Bluetooth-Werkzeug (bluetoothctl) fehlt"
        return d
    if mit_geraeten:
        d["geraete"] = geraete()
        z = next((g for g in d["geraete"] if g["mac"] == d["ziel"]), None)
        d["verbunden"] = bool(z and z["verbunden"])
    else:
        d["verbunden"] = _info(d["ziel"])["verbunden"] if d["ziel"] else False
    ds = _dienst_stand()
    d["bruecke"] = bool(ds.get("bruecke"))
    if ds.get("meldung"):
        d["meldung"] = ds["meldung"]
    return d


def _mac(mac):
    mac = str(mac or "").strip().upper()
    if not MAC.match(mac):
        raise Fehler("Ungültige Geräte-Adresse")
    return mac


def einschalten():
    _lauf(["rfkill", "unblock", "bluetooth"], 5)
    _ctl("power", "on", zeit=5)


def suchen(sek=8):
    einschalten()
    sek = max(3, min(20, int(sek)))
    _ctl("--timeout", sek, "scan", "on", zeit=sek + 5)
    return stand()


def verbinden(mac):
    mac = _mac(mac)
    einschalten()
    i = _info(mac)
    if not i["gekoppelt"]:
        c, t = _ctl("--agent", "NoInputNoOutput", "pair", mac, zeit=30)
        if not _info(mac)["gekoppelt"]:
            raise Fehler("Koppeln ging nicht – ist das Gerät im Kopplungs-Modus (meist Bluetooth-Taste lange drücken)?")
    _ctl("trust", mac, zeit=5)
    c, t = _ctl("connect", mac, zeit=25)
    i = _info(mac)
    if not i["verbunden"]:
        raise Fehler("Verbinden ging nicht – Gerät eingeschaltet und in der Nähe? Ist es noch mit einem Handy verbunden?")
    konf_setzen(an=True, ziel=mac, name=i["name"])
    return f"✓ Verbunden mit „{i['name']}“ – die Musik kommt in ein paar Sekunden auch dort"


def trennen():
    k = konf()
    if k.get("ziel"):
        _ctl("disconnect", k["ziel"], zeit=10)
    konf_setzen(an=False)
    return "✓ Bluetooth getrennt – Musik nur noch über den Kabelausgang"


def vergessen(mac):
    mac = _mac(mac)
    _ctl("remove", mac, zeit=10)
    if konf().get("ziel") == mac:
        konf_setzen(an=False, ziel="", name="")
    return "✓ Gerät vergessen"


def schalten(an):
    k = konf()
    if an and not k.get("ziel"):
        raise Fehler("Erst ein Gerät suchen und antippen")
    konf_setzen(an=bool(an))
    return "✓ Musik auch über Bluetooth" if an else "✓ Musik nur noch über den Kabelausgang"


def _alsa_dienst():
    """bluez-alsa starten (der Dienst heißt je nach Fassung bluealsa oder bluealsad)."""
    for d in ("bluealsa.service", "bluealsad.service"):
        if _lauf(["systemctl", "enable", "--now", d], 20)[0] == 0:
            return d
    return ""


def einrichten():
    """Fehlende Pakete holen. Erst probeweise (apt-get -s): würde etwas entfernt (z. B. das Bluetooth des Zynthian),
    bricht es ab, statt etwas kaputtzumachen."""
    fehlen = [p for p in PAKETE if _lauf(["dpkg", "-s", p], 10)[0] != 0]
    if not fehlen:
        _alsa_dienst()
        return "✓ Bluetooth-Ton ist eingerichtet"
    _lauf(["apt-get", "update", "-q"], 300)
    c, t = _lauf(["apt-get", "-s", "-y", "--no-install-recommends", "install"] + fehlen, 120)
    if c != 0:
        raise Fehler("Pakete nicht gefunden – Internet da? (" + t.strip().splitlines()[-1][:120] + ")" if t.strip() else "Pakete nicht gefunden")
    weg = [z.split()[1] for z in t.splitlines() if z.startswith("Remv ")]
    if weg:
        raise Fehler("Abgebrochen: die Pakete würden " + ", ".join(weg[:5]) + " entfernen – lieber nichts kaputtmachen")
    c, t = _lauf(["apt-get", "-y", "-q", "--no-install-recommends", "install"] + fehlen, 900)
    if c != 0:
        raise Fehler("Installieren ging nicht: " + (t.strip().splitlines() or ["?"])[-1][:160])
    _alsa_dienst()
    return "✓ Bluetooth-Ton eingerichtet (" + ", ".join(fehlen) + ")"


# ---------------------------------------------------------------------------------------------------------
# Dienst: Brücke halten und Anschlüsse spiegeln
# ---------------------------------------------------------------------------------------------------------
def jack_anschluesse(text=None):
    """jack_lsp -c → {Port: [verbundene Ports]}"""
    if text is None:
        c, text = _lauf([JACK_LSP, "-c"], 5)
        if c != 0:
            return {}
    erg, port = {}, None
    for z in text.splitlines():
        if not z.strip():
            continue
        if z[0] in " \t":
            if port is not None:
                erg[port].append(z.strip())
        else:
            port = z.strip()
            erg.setdefault(port, [])
    return erg


def spiegel_plan(ans, ziel=JACK_NAME):
    """Was muss an die Bluetooth-Brücke? → (verbinden [(quelle, ziel)], trennen [(quelle, ziel)])"""
    rein, raus = [], []
    for kanal in (1, 2):
        sys_p, bt_p = f"system:playback_{kanal}", f"{ziel}:playback_{kanal}"
        if bt_p not in ans:
            continue
        soll = {q for q in ans.get(sys_p, []) if not q.startswith(ziel + ":")}
        ist = set(ans.get(bt_p, []))
        rein += [(q, bt_p) for q in sorted(soll - ist)]
        raus += [(q, bt_p) for q in sorted(ist - soll)]
    return rein, raus


def spiegeln(ans=None):
    ans = jack_anschluesse() if ans is None else ans
    rein, raus = spiegel_plan(ans)
    for q, z in rein:
        _lauf([JACK_CONNECT, q, z], 5)
    for q, z in raus:
        _lauf([JACK_DISCONNECT, q, z], 5)
    return len(rein), len(raus)


def _stand_schreiben(**d):
    d["t"] = time.time()
    try:
        with open(STAND + ".neu", "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(STAND + ".neu", STAND)
    except OSError:
        pass


def _protokoll(text):
    print(time.strftime("%F %T ") + text, flush=True)


def dienst():
    """Hält die Brücke, solange „an“ und das Gerät verbunden ist; spiegelt die Anschlüsse; verbindet nach einem Abriss
    mit Pausen neu (30 s, 1, 2, 5 min) – nie dauernd, das Funkteil teilt sich der Bluetooth mit dem WLAN."""
    proz, art, ziel_vorher = None, None, None
    pausen, naechster, versuche = (30, 60, 120, 300), 0.0, 0
    start_fehler = 0
    while True:
        k = konf()
        an, ziel = bool(k.get("an")), k.get("ziel") or ""
        verbunden = bool(ziel) and an and _info(ziel)["verbunden"]
        meldung = ""
        if an and ziel and not verbunden and time.time() >= naechster:
            einschalten()
            _ctl("connect", ziel, zeit=20)
            verbunden = _info(ziel)["verbunden"]
            if not verbunden:
                naechster = time.time() + pausen[min(versuche, len(pausen) - 1)]
                versuche += 1
                meldung = f"„{k.get('name') or ziel}“ nicht erreichbar – neuer Versuch später"
        if verbunden:
            versuche, naechster = 0, 0.0
        soll = an and verbunden
        if proz is not None and (not soll or proz.poll() is not None or ziel != ziel_vorher):
            if proz.poll() is not None and soll:
                start_fehler += 1
                _protokoll(f"Brücke ({art}) beendet (Code {proz.returncode})")
            try:
                proz.terminate()
                proz.wait(5)
            except Exception:
                try:
                    proz.kill()
                except Exception:
                    pass
            proz = None
        if soll and proz is None and start_fehler < 6:
            prog, art = bruecken_programm()
            if prog is None:
                meldung = "Bluetooth-Ton ist noch nicht eingerichtet (Einstellungen → System → 🎧 Bluetooth oder Zentrale → Einrichten)"
            else:
                geraet = f"bluealsa:DEV={ziel},PROFILE=a2dp"
                if art == "zita":
                    cmd = [prog, "-j", JACK_NAME, "-d", geraet, "-r", "48000", "-p", "1024", "-n", "3", "-c", "2"]
                else:
                    cmd = [prog, "-j", JACK_NAME, "-d", geraet, "-r", "48000", "-p", "1024", "-n", "3", "-c", "2", "-q", "1"]
                try:
                    proz = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    ziel_vorher = ziel
                    _protokoll(f"Brücke ({art}) zu {k.get('name') or ziel} gestartet")
                except OSError as e:
                    meldung = f"Brücke startet nicht: {e}"
                    start_fehler += 1
        if not soll:
            start_fehler = 0
        if proz is not None and proz.poll() is None:
            try:
                spiegeln()
            except Exception as e:
                _protokoll(f"Spiegeln: {e}")
        elif start_fehler >= 6:
            meldung = "Die Bluetooth-Brücke startet nicht – Gerät aus- und einschalten, dann neu verbinden"
        _stand_schreiben(an=an, ziel=ziel, verbunden=verbunden, bruecke=proz is not None and proz.poll() is None,
                         art=art or "", meldung=meldung)
        time.sleep(2 if soll else 5)


# ---------------------------------------------------------------------------------------------------------
def befehl(args):
    was = args[0] if args else "stand"
    try:
        if was == "stand":
            return stand()
        if was == "suchen":
            return suchen(int(args[1]) if len(args) > 1 else 8)
        if was == "verbinden":
            return {"ok": True, "text": verbinden(args[1] if len(args) > 1 else "")}
        if was == "trennen":
            return {"ok": True, "text": trennen()}
        if was == "vergessen":
            return {"ok": True, "text": vergessen(args[1] if len(args) > 1 else "")}
        if was in ("an", "aus"):
            return {"ok": True, "text": schalten(was == "an")}
        if was == "einrichten":
            return {"ok": True, "text": einrichten()}
        return {"fehler": "Unbekannter Befehl"}
    except Fehler as e:
        return {"fehler": str(e)}
    except Exception as e:
        return {"fehler": f"{type(e).__name__}: {e}"}


def im_hintergrund(fertig, *args, zeit=60):
    """Für Oberflächen: einen Befehl als eigenen Prozess im Faden ausführen (nie blockierend) → fertig(dict).
    So lädt die Oberfläche weder bluetoothctl noch apt, und eine hängende Bluetooth-Antwort hält nichts auf."""
    import threading

    def lauf():
        try:
            r = subprocess.run([sys.executable, "-m", "zyngemeinsam.bluetooth"] + [str(a) for a in args],
                               capture_output=True, text=True, timeout=zeit, stdin=subprocess.DEVNULL,
                               env=dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
            z = [x for x in (r.stdout or "").splitlines() if x.strip()]
            d = json.loads(z[-1]) if z else {"fehler": "keine Antwort"}
        except subprocess.TimeoutExpired:
            d = {"fehler": "Bluetooth antwortet nicht (Zeitgrenze)"}
        except Exception as e:
            d = {"fehler": str(e)}
        try:
            fertig(d)
        except Exception:
            pass
    t = threading.Thread(target=lauf, daemon=True, name="bluetooth")
    t.start()
    return t


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["dienst"]:
        dienst()
    else:
        print(json.dumps(befehl(argv), ensure_ascii=False))


if __name__ == "__main__":
    main()
