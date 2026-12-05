# -*- coding: utf-8 -*-
"""
zyngemeinsam.update – der Updater-Kern für alle ZIP-Apps (Tekk-Maschine, Bard Hero, jede neue App).

    from zyngemeinsam import update
    app = update.App(name="tekk", repo="gansklebrig/tekkkeee", hier="/zynthian/zynthian-my-data/tekk-maschine",
                     daten="/zynthian/zynthian-my-data/tekkmaschine", hauptdatei="tekk.py", dienst="tekk-maschine")
    st = update.pruefen(app)            # {"installiert", "neueste", "verfuegbar", "fehler", "zweig", "gesperrt"}
    u = update.Updater(app); u.starten(st["neueste"])      # Faden; Fortschritt in u.stand
    update.bestand(app) / update.aufraeumen(liste)        # abgebrochene Downloads, alte ZIPs, Entpack-Reste, apt-Zwischenspeicher

Regeln (für alle gleich):
  • VERSION von raw.githubusercontent.com/<repo>/<zweig>/VERSION; Kanal „stabil“ (Standard) oder „test“ = main;
    gibt es „stabil“ nicht, wird main genommen.
  • Laden als <daten>/updates/<name>-<version>.zip, während des Ladens „.teil“; Größe begrenzt; ZIP wird geprüft
    (unversehrt, enthält Hauptdatei und install.sh, keine Pfade mit „..“). Auspacken auf der Karte, nie in /tmp.
  • install.sh läuft losgelöst (systemd-run), Fortschritt aus „SCHRITT n/m Text“, Erfolg = „Fertig!“ + ENDE 0.
  • Eine fertige ZIP der neuesten Version, die nicht installiert ist = abgebrochene Installation → fortsetzen.
  • Auftritts-Modus und „Updates für heute sperren“ (zyngemeinsam.buehne) verhindern jedes Update.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

APT_CACHE = "/var/cache/apt/archives"


class App:
    def __init__(self, name, repo, hier, daten, hauptdatei, dienst="", einstellungen="einstellungen.json",
                 grenze_mb=600, user_agent=None, platz_mb=200):
        self.name = name
        self.hier = hier
        self.daten = daten
        self.hauptdatei = hauptdatei
        self.dienst = dienst
        self.einstellungen = os.path.join(daten, einstellungen)
        self.grenze = grenze_mb * 1024 * 1024
        self.platz = platz_mb * 1_000_000
        self.ua = {"User-Agent": user_agent or f"{name}-Updater"}
        self.repo = self._repo_datei() or repo
        self.cache = os.path.join(daten, "updates")
        self.log = os.path.join(self.cache, "update.log")
        self.entpack = os.path.join(self.cache, "entpackt")

    def _repo_datei(self):
        try:
            with open(os.path.join(self.hier, "REPO"), encoding="utf-8") as f:
                r = f.read().strip()
            return r if r.count("/") == 1 and " " not in r else None
        except OSError:
            return None


def ver(s):
    try:
        return tuple(int(x) for x in str(s).strip().lstrip("v").split("."))
    except ValueError:
        return (0,)


def groesse_text(n):
    for e, f in (("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if n >= f:
            return f"{n / f:.1f} {e}".replace(".", ",")
    return f"{n} B"


def installiert(app):
    try:
        with open(os.path.join(app.hier, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def kanal(app):
    """(repo, zweig) aus der Einstellung „update_kanal“ (stabil/test) der App"""
    try:
        with open(app.einstellungen, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    return s.get("update_repo") or app.repo, "main" if s.get("update_kanal", "stabil") == "test" else "stabil"


def gesperrt():
    """→ (True, Grund) wenn Auftritts-Modus oder Update-Sperre gilt"""
    try:
        from .buehne import updates_gesperrt
        return updates_gesperrt()
    except Exception:
        return False, ""


def _holen(app, url, timeout=10, n=64):
    with urllib.request.urlopen(urllib.request.Request(url, headers=app.ua), timeout=timeout) as r:
        return r.read(n).decode("utf-8", "replace").strip()


def pruefen(app, timeout=10):
    repo, zweig = kanal(app)
    raus = {"installiert": installiert(app), "neueste": None, "verfuegbar": False, "fehler": None, "zweig": zweig,
            "zeit": time.time(), "gesperrt": ""}
    g, grund = gesperrt()
    if g:
        raus["gesperrt"] = grund
        return raus
    try:
        try:
            neu = _holen(app, f"https://raw.githubusercontent.com/{repo}/{zweig}/VERSION?t={int(time.time())}", timeout)
        except urllib.error.HTTPError as e:
            if e.code != 404 or zweig == "main":
                raise
            zweig = raus["zweig"] = "main"
            neu = _holen(app, f"https://raw.githubusercontent.com/{repo}/main/VERSION?t={int(time.time())}", timeout)
        raus["neueste"] = neu
        raus["verfuegbar"] = ver(neu) > ver(raus["installiert"])
    except urllib.error.HTTPError as e:
        raus["fehler"] = f"GitHub antwortet mit Fehler {e.code}"
    except Exception:
        raus["fehler"] = "Kein Internet oder GitHub nicht erreichbar"
    return raus


def zip_version(app, p):
    try:
        with zipfile.ZipFile(p) as z:
            if z.testzip() is not None:
                return None
            namen = z.namelist()
            if any(n.startswith("/") or ".." in n.split("/") for n in namen):
                return None
            if not any(n.endswith("/" + app.hauptdatei) or n == app.hauptdatei for n in namen):
                return None
            if not any(n.endswith("install.sh") for n in namen):
                return None
            for n in namen:
                if n.count("/") <= 1 and n.endswith("VERSION"):
                    return z.read(n).decode("utf-8", "replace").strip()
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return None
    return None


def _groesse(p):
    try:
        if os.path.isdir(p):
            return sum(os.path.getsize(os.path.join(w, f)) for w, _, fs in os.walk(p) for f in fs)
        return os.path.getsize(p)
    except OSError:
        return 0


def bestand(app, neueste=None, apt=True):
    """→ {"bereit": (pfad, version) | None, "weg": [(pfad, groesse, grund)]}"""
    jetzt = ver(installiert(app))
    bereit, weg = None, []
    for p in sorted(glob.glob(os.path.join(app.cache, "*"))):
        if p.endswith(".teil"):
            weg.append((p, _groesse(p), "abgebrochener Download"))
            continue
        if not p.endswith(".zip"):
            continue
        v = zip_version(app, p)
        if v is None:
            weg.append((p, _groesse(p), "beschädigte Datei"))
        elif ver(v) <= jetzt:
            weg.append((p, _groesse(p), f"Version {v} ist schon installiert"))
        elif neueste and ver(v) < ver(neueste):
            weg.append((p, _groesse(p), f"Version {v} ist überholt"))
        elif bereit is None or ver(v) > ver(bereit[1]):
            if bereit:
                weg.append((bereit[0], _groesse(bereit[0]), f"Version {bereit[1]} ist überholt"))
            bereit = (p, v)
    for p in glob.glob(os.path.join(tempfile.gettempdir(), f"{app.name}-update-*")) + \
            glob.glob(os.path.join(app.entpack, f"{app.name}-update-*")):
        try:
            if time.time() - os.path.getmtime(p) > 3600:
                weg.append((p, _groesse(p), "Entpack-Rest eines früheren Updates"))
        except OSError:
            pass
    if apt:
        debs = glob.glob(os.path.join(APT_CACHE, "*.deb"))
        if debs:
            weg.append((APT_CACHE, sum(_groesse(d) for d in debs), f"Paket-Zwischenspeicher ({len(debs)} Pakete)"))
    return {"bereit": bereit, "weg": weg}


def aufraeumen(weg):
    frei = 0
    for p, g, _ in weg:
        try:
            if p == APT_CACHE:
                subprocess.call(["apt-get", "clean"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            elif os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
            frei += g
        except (OSError, subprocess.TimeoutExpired):
            pass
    return frei


def platz_pruefen(ordner, noetig):
    try:
        frei = shutil.disk_usage(ordner).free
    except OSError:
        return
    if frei < noetig:
        raise RuntimeError(f"Zu wenig Platz in {ordner}: {groesse_text(frei)} frei, {groesse_text(noetig)} nötig")


class Updater:
    """Laden und Installieren im Faden. stand = {aktiv, phase, anteil, text, fehler, fertig}"""

    def __init__(self, app, stand_datei=None, ohne_systemd=None):
        self.app = app
        self.stand = {"aktiv": False, "phase": "", "anteil": 0.0, "text": "", "fehler": None, "fertig": False}
        self.lock = threading.Lock()
        self.stand_datei = stand_datei
        self.ohne_systemd = bool(os.environ.get("ZG_OHNE_SYSTEMD")) if ohne_systemd is None else ohne_systemd
        self._geschrieben = 0.0

    def _setzen(self, **k):
        with self.lock:
            self.stand.update(k)
            jetzt = time.time()
            if self.stand_datei and (jetzt - self._geschrieben > 0.3 or {"aktiv", "fertig", "fehler"} & set(k)):
                self._geschrieben = jetzt
                try:
                    with open(self.stand_datei + ".neu", "w", encoding="utf-8") as f:
                        json.dump(dict(self.stand, zeit=jetzt, pid=os.getpid()), f)
                    os.replace(self.stand_datei + ".neu", self.stand_datei)
                except OSError:
                    pass

    def starten(self, version, bereit=None):
        if self.stand["aktiv"]:
            return False
        g, grund = gesperrt()
        if g:
            self._setzen(fehler=grund)
            return False
        self._setzen(aktiv=True, phase="laden", anteil=0.0, text="", fehler=None, fertig=False)
        threading.Thread(target=self._lauf, args=(version, bereit), daemon=True, name="update").start()
        return True

    def _lauf(self, version, bereit):
        try:
            pfad = bereit or self.laden(version)
            self.installieren(pfad)
        except Exception as e:
            self._setzen(aktiv=False, fehler=str(e))

    def laden(self, version, url=None):
        app = self.app
        os.makedirs(app.cache, exist_ok=True)
        repo, zweig = kanal(app)
        if url is None:
            if zweig != "main":
                try:
                    _holen(app, f"https://raw.githubusercontent.com/{repo}/{zweig}/VERSION")
                except Exception:
                    zweig = "main"
            url = f"https://codeload.github.com/{repo}/zip/refs/heads/{zweig}"
        ziel = os.path.join(app.cache, f"{app.name}-{version}.zip")
        teil = ziel + ".teil"
        self._setzen(phase="laden", text="Update wird heruntergeladen")
        for alt in glob.glob(os.path.join(app.cache, "*.teil")):
            try:
                os.remove(alt)
            except OSError:
                pass
        platz_pruefen(app.cache, app.platz)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=app.ua), timeout=60) as r, open(teil, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0) or 50_000_000
                n = 0
                while True:
                    b = r.read(64 * 1024)
                    if not b:
                        break
                    f.write(b)
                    n += len(b)
                    if n > app.grenze:
                        raise RuntimeError("Download ist unerwartet groß")
                    self._setzen(anteil=min(0.97, n / total), text=f"{groesse_text(n)} geladen")
        except Exception as e:
            raise RuntimeError(f"Download fehlgeschlagen ({e}) – hat der Zynthian Internet?")
        v = zip_version(app, teil)
        if v is None:
            os.remove(teil)
            raise RuntimeError("Die geladene Datei ist beschädigt – bitte nochmal versuchen")
        ziel = os.path.join(app.cache, f"{app.name}-{v}.zip")
        os.replace(teil, ziel)
        self._setzen(anteil=1.0, text=f"Version {v} geladen")
        return ziel

    def installieren(self, pfad):
        app = self.app
        self._setzen(phase="installieren", anteil=0.0, text="Wird ausgepackt")
        shutil.rmtree(app.entpack, ignore_errors=True)
        os.makedirs(app.entpack, exist_ok=True)
        with zipfile.ZipFile(pfad) as z:
            for n in z.namelist():
                if n.startswith("/") or ".." in n.split("/"):
                    raise RuntimeError("Ungültige ZIP-Datei")
            platz_pruefen(app.entpack, 2 * sum(i.file_size for i in z.infolist()) + 20_000_000)
            tmp = tempfile.mkdtemp(prefix=f"{app.name}-update-", dir=app.entpack)
            z.extractall(tmp)
        src = next((w for w, _, fs in os.walk(tmp) if "install.sh" in fs and app.hauptdatei in fs), None)
        if not src:
            shutil.rmtree(tmp, ignore_errors=True)
            raise RuntimeError("In der ZIP fehlt install.sh")
        self.install_starten(src, tmp, pfad)

    def install_starten(self, src, tmp, pfad=None, frist=600):
        app = self.app
        self._setzen(phase="installieren", anteil=0.0, text="Wird installiert")
        try:
            os.remove(app.log)
        except OSError:
            pass
        os.makedirs(os.path.dirname(app.log), exist_ok=True)
        cmd = f"TMPDIR='{app.entpack}' bash '{src}/install.sh' > '{app.log}' 2>&1; echo \"ENDE $?\" >> '{app.log}'; rm -rf '{tmp}'"
        if shutil.which("systemd-run") and not self.ohne_systemd:
            subprocess.Popen(["systemd-run", "--no-block", "--collect", "--quiet", f"--unit={app.name}-update-{int(time.time())}",
                              "/bin/bash", "-c", cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["/bin/bash", "-c", cmd], start_new_session=True, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        t0 = time.monotonic()
        while time.monotonic() - t0 < frist:
            time.sleep(0.2)
            try:
                with open(app.log, encoding="utf-8", errors="replace") as f:
                    zeilen = [z.strip() for z in f if z.strip()]
            except OSError:
                continue
            for z in zeilen:
                m = re.match(r"SCHRITT (\d+)/(\d+) (.*)", z)
                if m:
                    self._setzen(anteil=(int(m.group(1)) - 1) / max(1, int(m.group(2)) - 1), text=m.group(3))
            ende = [z for z in zeilen if z.startswith("ENDE ")]
            if ende:
                if ende[-1] != "ENDE 0" or not any("Fertig!" in z for z in zeilen):
                    letzte = [z for z in zeilen if not z.startswith(("ENDE", "SCHRITT", "=="))][-1:]
                    raise RuntimeError("Installation fehlgeschlagen" + (f": {letzte[0][:80]}" if letzte else ""))
                if pfad:
                    try:
                        os.remove(pfad)
                    except OSError:
                        pass
                self._setzen(aktiv=False, fertig=True, anteil=1.0, text="Installiert – startet neu")
                return
        raise RuntimeError("Installation hat zu lange gedauert")


def neu_starten(app):
    if not app.dienst:
        return
    cmd = ["systemctl", "restart", app.dienst + ".service"]
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--no-block", "--collect", "--quiet"] + cmd
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
