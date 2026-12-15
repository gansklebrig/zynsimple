# -*- coding: utf-8 -*-
"""ZynSimple – DJ-Pult (Mixxx im Vollbild, z. B. mit dem Pioneer DDJ-200)."""

import logging
import os
import threading
import shutil
import subprocess

log = logging.getLogger("zynsimple")

BEFEHL = "/usr/local/bin/zynsimple-dj"
INSTALL_LOG = "/tmp/zynsimple-dj-install.log"
ERLAUBT = ("dj", "zynthian", "imres", "aus", "neustart")


def eingerichtet():
    return os.path.isfile(BEFEHL)


def mixxx_da():
    return shutil.which("mixxx") is not None


def status():
    return {"eingerichtet": eingerichtet(), "mixxx": mixxx_da(),
            "imres": os.path.isfile("/usr/local/bin/imres-modus")}


def _losgeloest(args, wait=False):
    """Außerhalb des Zynthian-Dienstes starten – der DJ-Modus beendet die Oberfläche."""
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--quiet", "--collect"] + (["--wait"] if wait else ["--no-block"]) + [BEFEHL] + list(args)
    else:
        cmd = ["setsid", BEFEHL] + list(args)
    if wait:
        return subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def _deutsch(text):
    """apt-Meldungen kurz auf Deutsch."""
    import re
    for rx, ers in ((r"^Retrieving file (\d+) of (\d+)", r"Lade Datei \1 von \2"), (r"^Unpacking ", "Packe aus: "),
                    (r"^Preparing to unpack ", "Bereite vor: "), (r"^Setting up ", "Richte ein: "),
                    (r"^Installing ", "Installiere: "), (r"^Installed ", "Installiert: "),
                    (r"^Running dpkg", "Pakete werden eingetragen"), (r"^Processing triggers for ", "Abschluss: ")):
        text = re.sub(rx, ers, text)
    return text


INSTALL_SCHRITTE = [("Paketliste", 6), ("Herunterladen", 56), ("Installieren", 33), ("Einrichten", 5)]


def installieren():
    """Mixxx einmalig installieren – mit echtem Fortschritt aus apt (Download-MB, Pakete). (ok, meldung)"""
    import re
    import time
    from . import fortschritt as fs
    if mixxx_da():
        return True, "Mixxx ist schon da"
    fs.start("DJ-Pult wird eingerichtet (einmalig)", INSTALL_SCHRITTE)
    fs.schritt(0, "Paketquellen werden geprüft")
    try:
        os.remove(INSTALL_LOG)
    except OSError:
        pass
    _losgeloest(["installieren"])
    total = 0
    pos = 0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 40 * 60:
        time.sleep(0.4)
        try:
            with open(INSTALL_LOG, encoding="utf-8", errors="replace") as f:
                f.seek(pos)
                neu = f.read()
                pos = f.tell()
        except OSError:
            continue
        for z in neu.splitlines():
            z = z.strip()
            if not z:
                continue
            if z == "PHASE paketliste":
                fs.schritt(0, "Paketquellen werden aktualisiert")
            elif z == "PHASE laden":
                fs.schritt(1, "Mixxx und Helfer werden geladen")
            elif z == "PHASE einrichten":
                fs.schritt(3, "WLAN-Ordner und Mixxx werden eingerichtet")
            elif z == "FERTIG":
                fs.fertig("Mixxx ist installiert")
                return True, "Mixxx ist installiert"
            elif z == "FEHLER":
                break
            m = re.search(r"Need to get ([\d.,]+)\s*([kMG]?B)", z)
            if m:
                faktor = {"B": 1, "kB": 1e3, "MB": 1e6, "GB": 1e9}.get(m.group(2), 1)
                total = int(float(m.group(1).replace(",", "")) * faktor)
                fs.teil(total=total, detail=f"{fs.groesse(total)} zu laden")
            m = re.match(r"dlstatus:(\d+):([\d.]+):(.*)", z)
            if m:
                pct = float(m.group(2)) / 100
                if fs.STAND.get("schritt", 0) < 1:
                    fs.schritt(1)
                if total:
                    fs.teil(bytes_=int(total * pct), total=total, detail=_deutsch(m.group(3)))
                else:
                    fs.teil(anteil=pct, detail=_deutsch(m.group(3)))
            m = re.match(r"pmstatus:([^:]+):([\d.]+):(.*)", z)
            if m:
                if fs.STAND.get("schritt", 0) < 2:
                    fs.schritt(2)
                fs.teil(anteil=float(m.group(2)) / 100, detail=_deutsch(m.group(3)), zeile=f"Paket: {m.group(1)}")
            m = re.match(r"(?:Get|Hit|Holen|OK):\d+\s+(\S+)\s+.*?(\S+)\s+\S+\s+\S+(?:\s+\[([\d.,]+\s*[kMG]?B)\])?", z)
            if m and not z.startswith(("dlstatus", "pmstatus")):
                fs.teil(zeile=z)
        else:
            continue
        break
    letzte = ""
    try:
        with open(INSTALL_LOG, encoding="utf-8", errors="replace") as f:
            zeilen = [z.strip() for z in f if z.strip() and z.strip() not in ("FEHLER",) and not z.startswith(("dlstatus", "pmstatus", "PHASE"))]
        letzte = zeilen[-1] if zeilen else ""
    except OSError:
        pass
    if "resolve" in letzte or "Temporary failure" in letzte or "Could not" in letzte:
        meldung = "Kein Internet – der Zynthian braucht für die einmalige Installation WLAN oder Kabel."
    else:
        meldung = "Installation fehlgeschlagen" + (f": {letzte[:120]}" if letzte else "")
    fs.fehler(meldung)
    return False, meldung


IMPORT_LOG = "/tmp/zynsimple-dj-import.log"
SAMBA_LOG = "/tmp/zynsimple-dj-samba.log"
_samba = {"t": 0, "an": False}


def _samba_pruefen():  # hintergrund (läuft über hintergrund.gepuffert)
    try:
        r = subprocess.run(["systemctl", "is-active", "-q", "smbd"], timeout=2)
        return r.returncode == 0 and os.path.exists("/etc/samba/zynsimple-dj.conf")
    except Exception:
        return False


def samba_an():
    """Läuft die WLAN-Freigabe? Wartet nie: systemctl fragt ein Hintergrund-Faden (höchstens 5 s alter Stand);
    bis zur ersten Antwort gilt „aus“."""
    from . import hintergrund
    _samba["an"] = bool(hintergrund.gepuffert("samba", _samba_pruefen, 5.0, False))
    return _samba["an"]


def samba_einrichten():
    from . import hintergrund
    hintergrund.veraltet("samba")
    _losgeloest(["samba"])


def musik_stick():
    """Name des eingesteckten USB-Sticks / der SD-Karte (im USB-Kartenleser) – oder None."""
    try:
        st = stick_modul().sticks()
    except Exception:
        return None
    return st[0]["name"] if st else None


def musik_stick_gepuffert():
    """Wie musik_stick(), aber wartet nie (lsblk und das Einhängen laufen im Hintergrund). None, solange unbekannt."""
    from . import hintergrund
    return hintergrund.gepuffert("musik_stick", musik_stick, 4.0, None)


def sticks_anzahl_gepuffert():
    """Wie viele Sticks stecken? (für die Anzeige, wartet nie; 0, solange unbekannt)"""
    from . import hintergrund
    return hintergrund.gepuffert("sticks_anzahl", lambda: len(stick_modul().sticks()), 4.0, 0)


def stick_modul():
    """dj/stick.py – Stick/Karte durchblättern und Auswahl übernehmen (gemeinsam mit der DJ-Handy-Seite)."""
    import importlib.util
    import sys
    mod = sys.modules.get("zs_dj_stick")
    if mod is None:
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "stick.py")
        spec = importlib.util.spec_from_file_location("zs_dj_stick", pfad)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["zs_dj_stick"] = mod
    return mod


def speicher_modul():
    """dj/speicher.py – sehen, was Platz braucht, und Platz schaffen (Display und Handy)."""
    import importlib.util
    import sys
    mod = sys.modules.get("zs_dj_speicher")
    if mod is None:
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "speicher.py")
        spec = importlib.util.spec_from_file_location("zs_dj_speicher", pfad)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["zs_dj_speicher"] = mod
    return mod


def zentrale_modul():
    """dj/zentrale.py – Playlists lesen und abspielen (auch vom Display)."""
    import importlib.util
    import sys
    mod = sys.modules.get("zs_dj_zentrale")
    if mod is None:
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "zentrale.py")
        spec = importlib.util.spec_from_file_location("zs_dj_zentrale", pfad)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["zs_dj_zentrale"] = mod
    return mod


def tasten_modul():
    """dj/tastenbelegung.py – eigene Tastenbelegung (Mischer, DJ-Pult, Barden Beats)."""
    import importlib.util
    import sys
    mod = sys.modules.get("zs_dj_tasten")
    if mod is None:
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "tastenbelegung.py")
        spec = importlib.util.spec_from_file_location("zs_dj_tasten", pfad)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["zs_dj_tasten"] = mod
    return mod


_DJ_ORDNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj")
_DJ_SPERRE = threading.RLock()      # 8.12.2026: ein zweiter Faden bekam sonst ein halb geladenes Modul (wlan_ap.DATEI)


def _dj_modul(name):
    """Ein Modul aus dem Ordner dj/ unter seinem eigenen Namen laden (damit seine eigenen Importe wie
    „import wlan_speicher“ klappen) – ohne den Ordner in sys.path zu legen. Fadensicher: geladen wird unter einer
    Sperre, ein fertiges Modul kommt ohne Sperre."""
    import sys
    mod = sys.modules.get(name)
    if mod is not None and name not in _DJ_LAEDT:
        if getattr(getattr(mod, "__spec__", None), "_initializing", False):
            # Ein anderer Faden lädt es gerade mit einem gewöhnlichen „import“ (z. B. wlan → wlan_ap): Pythons eigene
            # Modul-Sperre abwarten statt das halbe Modul herauszugeben (Zufallstest 8.12.: wlan_ap ohne DATEI).
            import importlib
            try:
                return importlib.import_module(name)
            except ImportError:
                pass
        return mod
    with _DJ_SPERRE:
        return _dj_modul_laden(name)


_DJ_LAEDT = set()


def _dj_modul_laden(name):
    import importlib.util
    import sys
    mod = sys.modules.get(name)
    if mod is None:
        _DJ_LAEDT.add(name)
        pfad = os.path.join(_DJ_ORDNER, name + ".py")
        spec = importlib.util.spec_from_file_location(name, pfad)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(name, None)
            raise
        finally:
            _DJ_LAEDT.discard(name)
        mod = sys.modules.get(name, mod)      # Weiterleitungen (wlan, lan → zyngemeinsam.netz) tauschen sich selbst aus
    return mod


def _dj_modul_wenn_da(name):
    """Für Anzeigen im Tk-Faden: das Modul nur nehmen, wenn es schon fertig geladen ist – sonst None, und es wird im
    Hintergrund geladen. Das erste Laden liest (und nach einem Update: übersetzt und schreibt) Dateien auf der Karte;
    am 13.12.2026 stand das Mischpult so 10,8 s, als „⇄ Apps“ nur die Adresse der Zentrale zeigen wollte (haenger.log:
    dj.py _dj_modul_laden → _write_atomic)."""
    import sys
    mod = sys.modules.get(name)
    if mod is not None and name not in _DJ_LAEDT and not getattr(getattr(mod, "__spec__", None), "_initializing", False):
        return mod
    vorladen((name,))
    return None


VORLADEN = ("lan", "wlan_ap", "wlan", "wlan_speicher", "bluetooth_verwalter", "bildtastatur")
_vorlade = {"faden": None, "offen": []}
_vorlade_sperre = threading.Lock()


def vorladen(namen=None, verzoegerung=0.0, pause=0.0):
    """Module aus dj/ in EINEM Hintergrund-Faden laden (beim Start der Oberfläche: alle aus VORLADEN, nacheinander, mit
    Pausen) – damit der Tk-Faden später nie auf das erste Laden warten muss. → der Faden"""
    import time

    def lauf():  # hintergrund
        if verzoegerung:
            time.sleep(verzoegerung)
        while True:
            with _vorlade_sperre:
                if not _vorlade["offen"]:
                    _vorlade["faden"] = None
                    return
                name = _vorlade["offen"].pop(0)
            try:
                _dj_modul(name)
            except BaseException:                      # fehlt etwas: der eigentliche Aufrufer meldet es später selbst
                pass
            if pause:
                time.sleep(pause)

    with _vorlade_sperre:
        for n in (VORLADEN if namen is None else namen):
            if n not in _vorlade["offen"]:
                _vorlade["offen"].append(n)
        f = _vorlade["faden"]
        if f is None or not f.is_alive():
            f = _vorlade["faden"] = threading.Thread(target=lauf, daemon=True, name="zs-vorladen")
            f.start()
    return f


def wlan_modul():
    """dj/wlan.py – WLAN: Stand, Netze suchen, verbinden mit Rückfall (gemeinsam mit DJ-Pult und Zentrale)."""
    _dj_modul("wlan_speicher")
    return _dj_modul("wlan")


def wlan_ap_modul():
    """dj/wlan_ap.py – 📡 eigenes WLAN des Zynthian (zyngemeinsam.netz_ap): Schalter, Passwort, Stand der Wache."""
    return _dj_modul("wlan_ap")


def bluetooth_verwalter_modul():
    """dj/bluetooth_verwalter.py – 🎧 Bluetooth: Verwalter (Hintergrund-Faden, ruft bluetooth.py als eigenen Prozess),
    gemeinsam mit dem DJ-Pult-Menü."""
    return _dj_modul("bluetooth_verwalter")


def bildtastatur_modul():
    """dj/bildtastatur.py – Bildschirm-Tastatur (QWERTZ) fürs WLAN-Passwort, gemeinsam mit dem DJ-Pult."""
    wlan_modul()
    return _dj_modul("bildtastatur")


def kombis_modul():
    """dj/kombis.py – eigene Tasten-Kombinationen (Hotkeys) aller Programme."""
    import importlib.util
    import sys
    mod = sys.modules.get("zs_dj_kombis")
    if mod is None:
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "kombis.py")
        spec = importlib.util.spec_from_file_location("zs_dj_kombis", pfad)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["zs_dj_kombis"] = mod
    return mod


def import_starten(auswahl=None):
    """Musik vom USB-Stick übernehmen (läuft losgelöst; Fortschritt über import_stand()).
    auswahl: Liste von Ordnern/Dateien auf dem Stick – sonst jede Musikdatei auf allen Sticks."""
    if not eingerichtet():
        raise RuntimeError("DJ-Pult ist nicht eingerichtet")
    if _laeuft("/run/zynsimple-dj-import.lock"):
        raise RuntimeError("Es wird gerade schon Musik übernommen")
    liste = stick_modul().auswahl_vorbereiten(auswahl) if auswahl else None
    try:
        os.remove(IMPORT_LOG)
    except OSError:
        pass
    _losgeloest(["importieren"] + ([liste] if liste else []))


def import_stand():
    """{"phase": "laeuft"|"fertig"|"fehler"|None, "n", "gesamt", "bytes", "gesamt_b", "datei", "text"}"""
    return stick_modul().import_stand()


def system(aktion):
    if aktion not in ERLAUBT:
        raise ValueError(f"Unbekannte Aktion {aktion}")
    if not eingerichtet():
        raise RuntimeError("DJ-Pult ist nicht eingerichtet – ZynSimple einmal neu installieren")
    log.info(f"ZynSimple: DJ-Modus {aktion}")
    _losgeloest([aktion])


# ---------------------------------------------------------------------------------------------
# Lange Hintergrund-Aufgaben: Mixxx 2.6 bauen, Stem-Werkzeug einrichten, Stems berechnen
# ---------------------------------------------------------------------------------------------
MIXXX26 = "/opt/mixxx-2.6/bin/mixxx"
MIXXX26_LOG = os.environ.get("ZS_M26_LOG", "/zynthian/zynthian-my-data/zynsimple/mixxx26.log")   # auf der Karte: übersteht den Neustart
STEMS_PY = os.path.join(os.environ.get("ZS_STEMS_VENV", "/opt/zynsimple-stems/venv"), "bin", "python")
STEMS_INSTALL_LOG = "/zynthian/zynthian-my-data/zynsimple/stems-install.log"   # früher /tmp (zu klein, weg nach Neustart)
STEMS_STATUS = "/tmp/zynsimple-stems.json"


def _laeuft(lock):
    """Hält ein Hintergrund-Job seine Sperrdatei? (flock)"""
    import fcntl
    try:
        with open(lock, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f, fcntl.LOCK_UN)
        return False
    except BlockingIOError:
        return True
    except OSError:
        return False


def _log(pfad):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read().replace("\r", "\n").splitlines()
    except OSError:
        return []


def mixxx26_da():
    return os.path.exists(MIXXX26)


def mixxx26_starten():
    _losgeloest(["mixxx26"])


# Zwei Wege (siehe dj/mixxx26-holen.sh): das fertige Paket von GitHub laden – oder, wenn es für dieses System keins gibt, selbst bauen
MIXXX26_SCHRITTE = [("Platz prüfen", 1), ("Quellcode laden", 7), ("Bau-Pakete", 12), ("Konfigurieren", 3),
                    ("Kompilieren", 75), ("Installieren", 2)]
MIXXX26_SCHRITTE_FERTIG = [("Fertiges Paket suchen", 3), ("Laden", 55), ("Pakete", 27), ("Auspacken", 10), ("Startprobe", 5)]


def mixxx26_stand():
    import re
    z = [x.strip() for x in _log(MIXXX26_LOG) if x.strip()]
    weg = next((x[4:] for x in reversed(z) if x.startswith("WEG ")), "fertig")
    bauen = weg == "bauen"
    schritte = MIXXX26_SCHRITTE if bauen else MIXXX26_SCHRITTE_FERTIG
    phasen = ["platz", "quelle", "pakete", "konfigurieren", "bauen", "installieren"] if bauen else \
        ["f-suchen", "f-laden", "f-pakete", "f-auspacken", "f-probe"]
    st = {"schritte": schritte, "schritt": 0, "teil": 0.0, "detail": "", "zeile": "", "weg": weg,
          "laeuft": _laeuft("/run/zynsimple-mixxx26.lock"), "fertig": mixxx26_da() and any(x.startswith("FERTIG") for x in z),
          "fehler": next((x[7:] for x in z if x.startswith("FEHLER")), None),
          "grund": next((x[6:].strip()[:200] for x in reversed(z) if x.startswith("GRUND ")), ""),
          "hinweis": next((x[8:].strip()[:160] for x in reversed(z) if x.startswith("HINWEIS ")), "")}
    idx = 0
    for x in z:
        if x.startswith("PHASE "):
            p = x[6:]
            if p in phasen:
                idx = phasen.index(p)
                st["schritt"], st["teil"], st["detail"] = idx, 0.0, ""
                st.pop("_n", None)
                st.pop("_k", None)
            continue
        name = phasen[idx]
        if name == "quelle":
            m = re.search(r"(Receiving objects|Resolving deltas):\s+(\d+)%.*?(?:,\s*([\d.]+\s*[KMG]iB))?(?:\s*\|\s*([\d.]+\s*[KMG]iB/s))?", x)
            if m:
                pz = int(m.group(2)) / 100
                st["teil"] = pz * 0.85 if m.group(1).startswith("Receiving") else 0.85 + pz * 0.15
                st["detail"] = " · ".join(t.replace("iB", "B") for t in (m.group(3), m.group(4)) if t) or "Quellcode wird geladen"
        elif name == "f-laden":
            m = re.match(r"LADEN (\d+) (\d+) (\d+)$", x)
            if m:
                st["teil"] = min(1.0, int(m.group(1)) / 100)
                st["detail"] = f"{m.group(2)} von {m.group(3)} MB" if int(m.group(3)) else (f"{m.group(2)} MB" if int(m.group(2)) else "")
        elif name in ("pakete", "f-pakete"):
            m = re.search(r"(\d+) upgraded, (\d+) newly installed", x)
            if m:
                st["_n"] = int(m.group(1)) + int(m.group(2))
            if re.match(r"(Setting up|Unpacking) ", x):
                st["_k"] = st.get("_k", 0) + 1
                if st.get("_n"):
                    st["teil"] = min(1.0, st["_k"] / (2 * st["_n"]))
                st["detail"] = x[:90]
        elif name == "bauen":
            m = re.match(r"\[\s*(\d+)%\]\s*(.*)", x)
            if m:
                st["teil"] = int(m.group(1)) / 100
                st["detail"] = f"{m.group(1)} % der Dateien übersetzt"
                st["zeile"] = re.sub(r"^Building CXX object .*?/src/", "src/", m.group(2))[-110:]
        elif name in ("konfigurieren", "installieren", "f-auspacken", "f-probe"):
            st["zeile"] = x[-110:]
    st.pop("_n", None)
    st.pop("_k", None)
    if st["fertig"]:
        st["schritt"], st["teil"], st["detail"] = len(schritte) - 1, 1.0, "Mixxx 2.6 ist eingebaut"
    return st


def stems_bereit():
    """Eingerichtet heißt: Die Python-Umgebung ist da UND Demucs + PyTorch liegen darin – passend zu genau dem Python,
    das die Umgebung benutzt. (Früher zählte nur die Datei „python“; ein halb eingerichtetes Werkzeug galt als fertig,
    und jeder Titel scheiterte mit „No module named demucs“.)"""
    if not os.path.exists(STEMS_PY):
        return False
    import re
    lib = os.path.join(os.path.dirname(os.path.dirname(STEMS_PY)), "lib")
    echt = os.path.basename(os.path.realpath(STEMS_PY))          # z. B. python3.13
    try:
        ordner = [echt] if re.fullmatch(r"python3\.\d+", echt) else os.listdir(lib)
    except OSError:
        return False
    return any(all(os.path.isdir(os.path.join(lib, o, "site-packages", m)) for m in ("demucs", "torch")) for o in ordner)


def stems_einrichten():
    _losgeloest(["stems-einrichten"])


STEMS_SCHRITTE = [("Pakete", 10), ("Python-Umgebung", 10), ("Demucs + PyTorch", 70), ("KI-Modell", 10)]


def stems_install_stand():
    import re
    z = [x.strip() for x in _log(STEMS_INSTALL_LOG) if x.strip()]
    st = {"schritte": STEMS_SCHRITTE, "schritt": 0, "teil": 0.0, "detail": "", "zeile": "",
          "laeuft": _laeuft("/run/zynsimple-stems-install.lock"), "fertig": "FERTIG" in z and stems_bereit(),
          "fehler": next((x[7:] for x in z if x.startswith("FEHLER")), None)}
    phasen = ["pakete", "python", "demucs", "modell"]
    idx, pakete = 0, 0
    for x in z:
        if x.startswith("PHASE ") and x[6:] in phasen:
            idx = phasen.index(x[6:])
            st["schritt"], st["teil"] = idx, 0.0
            continue
        m = re.match(r"pmstatus:([^:]+):([\d.]+):(.*)", x)
        if m and idx == 0:
            st["teil"], st["detail"] = float(m.group(2)) / 100, _deutsch(m.group(3))
        m = re.match(r"PIP (Collecting|Downloading|Installing collected packages|Successfully installed)\s*(.*)", x)
        if m and idx == 2:
            if m.group(1) == "Collecting":
                pakete += 1
                st["detail"] = f"Paket {pakete}: {m.group(2)[:60]}"
                st["teil"] = min(0.6, pakete / 40)
            elif m.group(1) == "Downloading":
                st["zeile"] = "lade " + m.group(2)[:100]
            elif m.group(1).startswith("Installing"):
                st["teil"], st["detail"] = 0.75, "Pakete werden installiert (dauert etwas)"
            else:
                st["teil"] = 1.0
        if idx == 3 and "Modell bereit" in x:
            st["teil"] = 1.0
    if st["fertig"]:
        st["schritt"], st["teil"], st["detail"] = 3, 1.0, "Stem-Werkzeug ist bereit"
    return st


def stems_status_gepuffert():
    """Wie stems_status(), aber wartet nie auf systemctl (für den Tk-Faden); {} solange noch nichts da ist."""
    from . import hintergrund
    d = hintergrund.gepuffert("stems_status", stems_status, 2.0, None)
    return dict(d) if isinstance(d, dict) else {}


def stems_status():
    import json
    try:
        with open(STEMS_STATUS, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    try:
        r = subprocess.run(["systemctl", "is-active", "-q", "zynsimple-stems"], timeout=2)
        d["dienst"] = r.returncode == 0
    except Exception:
        d["dienst"] = False
    d["bereit"] = stems_bereit()
    return d


# ----------------------------------------------------------------------------------------------
# Diagnose automatisch hochladen (privates GitHub-Repository)
# ----------------------------------------------------------------------------------------------
DIAG_KONF = "/zynthian/zynthian-my-data/zynsimple/diagnose.json"
DIAG_SKRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "diagnose-hochladen.py")


def diagnose_status():
    try:
        from . import sicher
        k = sicher.json_lesen(DIAG_KONF, None) or {}
        return {"an": bool(k.get("token")), "repo": k.get("repo", "")}
    except Exception:
        return {"an": False, "repo": ""}


def _diag_lauf(*arg):
    r = subprocess.run(["/usr/bin/python3", DIAG_SKRIPT] + list(arg), capture_output=True, text=True, timeout=120)
    return (r.stdout or r.stderr or "").strip().splitlines()[-1:] or ["fertig"]


def diagnose(aktion, req):
    import re
    if aktion == "diagnose-aus":
        for p in (DIAG_KONF, DIAG_KONF + ".bak"):        # der Schlüssel soll nirgends liegen bleiben
            try:
                os.remove(p)
            except OSError:
                pass
        return "Diagnose-Upload ausgeschaltet"
    if aktion == "diagnose-jetzt":
        if not diagnose_status()["an"]:
            raise RuntimeError("Erst einrichten (Repository und Token)")
        return _diag_lauf("--jetzt")[0]
    repo = str(req.get("repo", "")).strip().strip("/")
    repo = re.sub(r"^https?://github\.com/", "", repo)
    token = str(req.get("token", "")).strip()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise RuntimeError("Repository bitte als name/repository angeben, z. B. gansklebrig/zynsimple-diagnose")
    if not re.fullmatch(r"(github_pat_|ghp_)\w{20,}", token):
        raise RuntimeError("Das sieht nicht wie ein GitHub-Token aus (beginnt mit github_pat_)")
    from . import sicher
    # atomar, nur für root lesbar (0600) – ohne .bak, damit kein alter Schlüssel daneben liegen bleibt
    sicher.json_schreiben(DIAG_KONF, {"repo": repo, "token": token}, rechte=0o600, sichern=False)
    try:
        os.remove(DIAG_KONF + ".bak")
    except OSError:
        pass
    return _diag_lauf("--test")[0]
