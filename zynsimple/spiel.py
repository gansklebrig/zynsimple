# -*- coding: utf-8 -*-
"""ZynSimple – eigene Apps (Bard Hero, Tekk-Maschine) starten, beim ersten Mal von GitHub holen und einrichten.

Beide sind eigene Apps mit eigenen GitHub-Repos und Updates; ZynSimple startet sie nur. Beide Befehle verstehen
start · zynthian · aus · neustart · installieren · bereit, und schreiben beim Installieren PHASE…/FERTIG/FEHLER ins Protokoll."""

import logging
import os
import re
import shutil
import subprocess
import time

log = logging.getLogger("zynsimple")

MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")       # in Tests umstellbar
APPS = {
    "bardhero": {"name": "Bard Hero", "befehl": "/usr/local/bin/bard-hero", "app": os.path.join(MEIN, "bard-hero"),
                 "repo": "gansklebrig/Bard-Hero", "datei": "bardhero.py", "app_log": "/tmp/bardhero-app-install.log",
                 "install_log": "/tmp/bardhero-install.log", "zweige": ("stabil", "main")},
    "tekk": {"name": "Tekk-Maschine", "befehl": "/usr/local/bin/tekk-maschine", "app": os.path.join(MEIN, "tekk-maschine"),
             "repo": "gansklebrig/tekkkeee", "datei": "maschine.py", "app_log": "/tmp/tekk-app-install.log",
             "install_log": "/tmp/tekk-install.log", "zweige": ("stabil", "main"), "groesse": 115_000_000},
}
_A = APPS["bardhero"]
BEFEHL, APP, REPO, APP_LOG, INSTALL_LOG = _A["befehl"], _A["app"], _A["repo"], _A["app_log"], _A["install_log"]
ERLAUBT = ("start", "zynthian", "aus", "neustart")
SCHRITTE = [("Paketliste", 6), ("Herunterladen", 60), ("Installieren", 30), ("Einrichten", 4)]


def eingerichtet(wer="bardhero"):
    """Ist die App installiert?"""
    a = APPS[wer]
    return os.path.isfile(a["befehl"]) and os.path.isfile(os.path.join(a["app"], a["datei"]))


def app_laden(wer="bardhero"):
    """App von GitHub laden und installieren (mit Fortschritt). (ok, meldung)"""
    import tempfile
    import urllib.request
    import zipfile
    from . import fortschritt as fs
    a = APPS[wer]
    name = a["name"]
    if not os.path.isdir(os.path.dirname(a["app"])):
        return False, f"{name} läuft nur auf dem Zynthian"
    fs.start(f"{name} wird geladen", [("Herunterladen", 60), ("Installieren", 40)])
    # auf der Karte arbeiten, nicht in /tmp (liegt im Arbeitsspeicher, zu klein für 150 MB Klänge)
    tmp = tempfile.mkdtemp(prefix=f".{wer}-update-", dir=os.path.dirname(a["app"]))
    try:
        daten = None
        for zweig in a["zweige"]:
            try:
                url = f"https://codeload.github.com/{a['repo']}/zip/refs/heads/{zweig}"
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ZynSimple"}),
                                            timeout=60) as r:
                    total = int(r.headers.get("Content-Length") or 0) or a.get("groesse", 3_000_000)
                    n = 0
                    with open(os.path.join(tmp, "app.zip"), "wb") as f:      # gleich auf die Karte – nicht erst alles im Arbeitsspeicher sammeln
                        while True:
                            b = r.read(256 * 1024)
                            if not b:
                                break
                            f.write(b)
                            n += len(b)
                            fs.teil(bytes_=n, anteil=min(0.97, n / total))
                    daten = True
                break
            except Exception as e:
                log.info(f"ZynSimple: {name} von {zweig}: {e}")
        if not daten:
            raise RuntimeError("Kein Internet oder GitHub nicht erreichbar")
        zp = os.path.join(tmp, "app.zip")
        with zipfile.ZipFile(zp) as z:
            for name in z.namelist():
                if name.startswith("/") or ".." in name.split("/"):
                    raise RuntimeError("Ungültige ZIP-Datei")
            z.extractall(tmp)
        src = next((w for w, _, fs_ in os.walk(tmp) if "install.sh" in fs_ and a["datei"] in fs_), None)
        if not src:
            raise RuntimeError("In der ZIP fehlt install.sh")
        fs.schritt(1, f"{name} wird installiert")
        with open(a["app_log"], "w") as logf:
            rc = subprocess.call(["bash", os.path.join(src, "install.sh")], stdout=logf, stderr=subprocess.STDOUT,
                                 timeout=600)
        if rc != 0 or not eingerichtet(wer):
            raise RuntimeError("Installation fehlgeschlagen – Protokoll: " + a["app_log"])
        fs.fertig(f"{name} ist installiert")
        return True, f"{name} ist installiert"
    except Exception as e:
        fs.fehler(str(e))
        return False, str(e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


_STAND = {}                       # wer → (zeit, neueste Version oder None, fehler)
_LAEUFT = {}                      # wer → Text, solange ein Update aus der Zentrale läuft


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:4])


def stand(wer, neu=False):
    """Für die Zentrale: installiert? welche Version? gibt es auf GitHub eine neuere? (10 Minuten gemerkt)"""
    import urllib.request
    a = APPS[wer]
    version = None
    try:
        with open(os.path.join(a["app"], "VERSION"), encoding="utf-8") as f:
            version = f.read().strip()
    except OSError:
        pass
    zeit, neueste, fehler = _STAND.get(wer, (0, None, None))
    if neu or time.time() - zeit > 600:
        neueste, fehler = None, None
        for zweig in a["zweige"]:
            try:
                url = f"https://raw.githubusercontent.com/{a['repo']}/{zweig}/VERSION"
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ZynSimple"}), timeout=8) as r:
                    neueste = r.read(40).decode("utf-8", "replace").strip()
                break
            except Exception as e:
                fehler = "GitHub nicht erreichbar"
                log.info(f"ZynSimple: Version von {a['name']} ({zweig}): {e}")
        if neueste:
            fehler = None
        _STAND[wer] = (time.time(), neueste, fehler)
    try:
        aktiv = subprocess.call(["systemctl", "is-active", "-q", os.path.basename(a["befehl"]) + ".service"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3) == 0
    except (OSError, subprocess.TimeoutExpired):
        aktiv = False
    return {"name": a["name"], "installiert": eingerichtet(wer), "version": version, "neueste": neueste, "fehler": fehler, "aktiv": aktiv,
            "verfuegbar": bool(neueste and (not version or _ver(neueste) > _ver(version))), "laeuft": _LAEUFT.get(wer)}


def aktualisieren(wer):
    """Aus der Zentrale: App (neu) von GitHub holen und installieren – im Hintergrund. Die laufende App merkt es beim nächsten Start."""
    import threading
    if wer not in APPS:
        raise ValueError("Unbekannte App")
    if _LAEUFT.get(wer):
        raise RuntimeError("Das läuft schon")
    _LAEUFT[wer] = "wird geladen und installiert …"

    def lauf():
        try:
            ok, meldung = app_laden(wer)
            _STAND.pop(wer, None)
            _LAEUFT[wer + "/ergebnis"] = meldung if not ok else ""
        finally:
            _LAEUFT.pop(wer, None)
    threading.Thread(target=lauf, daemon=True).start()


def bereit(wer="bardhero"):
    try:
        return subprocess.call([APPS[wer]["befehl"], "bereit"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20) == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _losgeloest(args, wer="bardhero"):
    """Außerhalb des Zynthian-Dienstes starten – die App beendet die Oberfläche."""
    befehl = APPS[wer]["befehl"]
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--quiet", "--collect", "--no-block", befehl] + list(args)
    else:
        cmd = ["setsid", befehl] + list(args)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def system(aktion, wer="bardhero"):
    if aktion not in ERLAUBT:
        raise ValueError(f"Unbekannte Aktion {aktion}")
    if not eingerichtet(wer):
        raise RuntimeError(f"{APPS[wer]['name']} ist nicht installiert")
    _losgeloest([aktion], wer)


def installieren(wer="bardhero"):
    """Pakete einmalig installieren – mit Fortschritt aus apt. (ok, meldung)"""
    from . import fortschritt as fs
    from .dj import _deutsch
    name, install_log = APPS[wer]["name"], APPS[wer]["install_log"]
    if bereit(wer):
        return True, f"{name} ist bereit"
    fs.start(f"{name} wird eingerichtet (einmalig)", SCHRITTE)
    fs.schritt(0, "Paketquellen werden geprüft")
    try:
        os.remove(install_log)
    except OSError:
        pass
    _losgeloest(["installieren"], wer)
    total = 0
    pos = 0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30 * 60:
        time.sleep(0.4)
        try:
            with open(install_log, encoding="utf-8", errors="replace") as f:
                f.seek(pos)
                neu = f.read()
                pos = f.tell()
        except OSError:
            continue
        for z in neu.splitlines():
            z = z.strip()
            if z == "PHASE paketliste":
                fs.schritt(0, "Paketquellen werden aktualisiert")
            elif z == "PHASE laden":
                fs.schritt(1, "Bausteine werden geladen")
            elif z == "PHASE einrichten":
                fs.schritt(3, "Wird eingerichtet")
            elif z == "FERTIG":
                fs.fertig(f"{name} ist bereit")
                return True, f"{name} ist bereit"
            elif z == "FEHLER":
                letzte = neu.strip().splitlines()[-2:] if neu.strip() else []
                text = " ".join(letzte)
                meldung = ("Kein Internet – für die einmalige Installation braucht der Zynthian WLAN oder Kabel."
                           if re.search(r"resolve|Temporary failure|Could not", text) else "Installation fehlgeschlagen")
                fs.fehler(meldung)
                return False, meldung
            m = re.search(r"Need to get ([\d.,]+)\s*([kMG]?B)", z)
            if m:
                faktor = {"B": 1, "kB": 1e3, "MB": 1e6, "GB": 1e9}.get(m.group(2), 1)
                total = int(float(m.group(1).replace(",", "")) * faktor)
                fs.teil(total=total, detail=f"{fs.groesse(total)} zu laden")
            m = re.match(r"dlstatus:(\d+):([\d.]+):(.*)", z)
            if m:
                pct = float(m.group(2)) / 100
                if total:
                    fs.teil(bytes_=int(total * pct), total=total, detail=_deutsch(m.group(3)))
                else:
                    fs.teil(anteil=pct, detail=_deutsch(m.group(3)))
            m = re.match(r"pmstatus:([^:]+):([\d.]+):(.*)", z)
            if m:
                if fs.STAND.get("schritt", 0) < 2:
                    fs.schritt(2)
                fs.teil(anteil=float(m.group(2)) / 100, detail=_deutsch(m.group(3)), zeile=f"Paket: {m.group(1)}")
    fs.fehler("Installation hat zu lange gedauert")
    return False, "Installation hat zu lange gedauert"
