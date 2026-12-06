# -*- coding: utf-8 -*-
"""ZynSimple – Updates direkt von GitHub holen (wenn der Zynthian Internet hat)."""

import logging
import os
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("zynsimple")

DEFAULT_REPO = "gansklebrig/zynsimple"
UA = {"User-Agent": "ZynSimple-Updater"}

status = {"current": None, "latest": None, "available": False, "checked": None, "error": None, "gesperrt": None}


def _ver(s):
    try:
        return tuple(int(x) for x in str(s).strip().lstrip("v").split("."))
    except Exception:
        return (0,)


def kanal_modul():
    """dj/update_kanal.py – dieselbe Stelle für Repo/Zweig wie in der Zentrale."""
    import importlib.util
    import sys
    m = sys.modules.get("zs_update_kanal")
    if m is None:
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "update_kanal.py")
        spec = importlib.util.spec_from_file_location("zs_update_kanal", pfad)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.modules["zs_update_kanal"] = m
    return m


PROTOKOLL = os.environ.get("ZS_UPDATE_PROTOKOLL",
                           os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "update.log"))


def protokoll(text):
    """update.log im ZynSimple-Ordner (geht mit „Alle Meldungen senden“ mit) – jeder Update-Versuch und jeder Grund."""
    try:
        with open(PROTOKOLL, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"Mischpult: {text}\n")
        if os.path.getsize(PROTOKOLL) > 200 * 1024:
            with open(PROTOKOLL, encoding="utf-8", errors="replace") as f:
                rest = f.readlines()[-400:]
            with open(PROTOKOLL, "w", encoding="utf-8") as f:
                f.writelines(rest)
    except OSError:
        pass
    log.info(f"ZynSimple-Update: {text}")


def _repo(settings):
    """Kanal „stabil“ (Standard) = Zweig „stabil“, Kanal „test“ = Zweig „main“. Veraltete/unbekannte update_branch- oder
    update_repo-Werte (z. B. aus einer alten Sicherung) werden ignoriert und protokolliert (dj/update_kanal.py)."""
    try:
        repo, zweig, hinweise = kanal_modul().repo_zweig(settings or {})
    except Exception as e:
        log.warning(f"ZynSimple: update_kanal: {e}")
        s = settings or {}
        repo, zweig, hinweise = DEFAULT_REPO, ("main" if s.get("update_kanal") == "test" else "stabil"), []
    for h in hinweise:
        protokoll(h)
    return repo, zweig


VORHER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".vorher")


def vorher_version():
    """Version der beim letzten Update gesicherten Installation (oder None)."""
    try:
        with open(os.path.join(VORHER, "VERSION"), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def zurueck():
    """Die vorherige Version wieder einspielen (sie liegt seit dem letzten Update in .vorher)."""
    from . import dauertest
    if dauertest.gesperrt("zurueck"):
        return "Dauertest läuft"
    import shutil
    import tempfile
    from .web import install_aus_ordner
    if not os.path.isfile(os.path.join(VORHER, "install.sh")):
        raise RuntimeError("Es gibt keine gesicherte vorherige Version")
    tmp = tempfile.mkdtemp(prefix="zynsimple-zurueck-")
    src = os.path.join(tmp, "zynsimple-vorher")
    shutil.copytree(VORHER, src)
    return install_aus_ordner(src, tmp, vorher_version() or "?")


def rueckfall_modul():
    """dj/update_rueckfall.py (Update mit Rückfall) – per Dateipfad, dieselbe Stelle wie die Wache."""
    import importlib.util
    import sys
    m = sys.modules.get("zs_update_rueckfall")
    if m is None:
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "update_rueckfall.py")
        spec = importlib.util.spec_from_file_location("zs_update_rueckfall", pfad)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.modules["zs_update_rueckfall"] = m
    return m


def gesperrt(version):
    """Ging diese Version schon einmal schief (automatischer Rückfall)? Dann wird sie nicht mehr angeboten."""
    try:
        return rueckfall_modul().gesperrt(version)
    except Exception:
        return False


def check(settings=None, timeout=8):
    from . import VERSION
    repo, branch = _repo(settings)
    status["current"] = VERSION
    status["kanal"] = f"github.com/{repo} · Zweig {branch}"
    try:
        url = f"https://raw.githubusercontent.com/{repo}/{branch}/VERSION?t={int(time.time())}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                latest = r.read(64).decode("utf-8", "replace").strip()
        except urllib.error.HTTPError as e:
            if e.code != 404 or branch == "main":
                raise
            # Zweig „stabil“ gibt es (noch) nicht → main
            url = f"https://raw.githubusercontent.com/{repo}/main/VERSION?t={int(time.time())}"
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                latest = r.read(64).decode("utf-8", "replace").strip()
        neuer = _ver(latest) > _ver(VERSION)
        schief = neuer and gesperrt(latest)        # ging beim letzten Mal schief → nicht nochmal anbieten
        status.update(latest=latest, available=neuer and not schief, checked=time.time(), error=None,
                      gesperrt=latest if schief else None)
    except urllib.error.HTTPError as e:
        status.update(checked=time.time(), error=f"GitHub antwortet mit Fehler {e.code} ({status['kanal']})")
    except Exception:
        status.update(checked=time.time(), error="Kein Internet oder GitHub nicht erreichbar")
    return dict(status)


UPDATE_SCHRITTE = [("Prüfen", 3), ("Herunterladen", 45), ("Entpacken", 10), ("Installieren", 37), ("Neustart", 5)]
GROESSE_DATEI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".update_groesse")


DT_WARTEN_S = 300


def dauertest_abwarten():
    """Update und Dauertest schließen sich aus. Räumt der Dauertest gerade auf (BACK gehalten, Stand wird zurückgespielt),
    wartet das Update mit Anzeige – statt mittendrin Dienste neu zu starten und schiefzugehen. Läuft ein Test, den niemand
    beendet hat, gibt es eine klare Meldung statt eines stillen Nichts."""
    from . import dauertest
    from . import fortschritt as fs
    z = dauertest.zustand()
    if z == "aus":
        return
    if z == "laeuft":
        raise RuntimeError("Dauertest läuft – erst beenden (BACK lange halten), dann updaten")
    if not fs.STAND.get("aktiv"):
        fs.start("ZynSimple-Update", UPDATE_SCHRITTE)
    fs.schritt(0, "wartet, bis der Dauertest aufgeräumt hat …")
    log.info("ZynSimple: Update wartet, bis der Dauertest aufgeräumt hat")
    if not dauertest.warten_bis_aufgeraeumt(DT_WARTEN_S):
        raise RuntimeError("Der Dauertest ist noch nicht fertig – Update bitte gleich nochmal starten")
    fs.teil(anteil=1.0, detail="Dauertest ist fertig – das Update geht weiter")


def install(settings=None, timeout=60):
    """Lädt den aktuellen Stand von GitHub und installiert ihn – mit echtem Fortschritt (Bytes, Tempo)."""
    from . import auftritt
    g, grund = auftritt.updates_gesperrt()          # Auftritts-Modus oder „Updates für heute sperren“
    if g:
        return grund
    from . import fortschritt as fs
    from .web import install_update
    dauertest_abwarten()
    repo, branch = _repo(settings)
    if branch != "main":
        try:                                   # gibt es den Zweig? sonst main
            urllib.request.urlopen(urllib.request.Request(
                f"https://raw.githubusercontent.com/{repo}/{branch}/VERSION", headers=UA), timeout=10).close()
        except Exception:
            branch = "main"
    url = f"https://codeload.github.com/{repo}/zip/refs/heads/{branch}"
    if not fs.STAND.get("aktiv"):
        fs.start("ZynSimple-Update", UPDATE_SCHRITTE)
    fs.schritt(1, f"von github.com/{repo}")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            total = int(r.headers.get("Content-Length") or 0)
            if not total:
                # GitHub nennt die Größe oft nicht – dann die vom letzten Mal als Schätzung
                try:
                    with open(GROESSE_DATEI) as f:
                        schaetz = int(f.read().strip())
                except Exception:
                    schaetz = 0
            teile, n = [], 0
            while True:
                b = r.read(32 * 1024)
                if not b:
                    break
                teile.append(b)
                n += len(b)
                if n > 25 * 1024 * 1024:
                    raise RuntimeError("Download ist unerwartet groß")
                if total:
                    fs.teil(bytes_=n, total=total)
                else:
                    fs.teil(bytes_=n, anteil=min(0.97, n / schaetz) if schaetz else None)
            data = b"".join(teile)
        try:
            with open(GROESSE_DATEI, "w") as f:
                f.write(str(len(data)))
        except OSError:
            pass
        fs.teil(anteil=1.0, bytes_=len(data), total=len(data))
    except Exception as e:
        fs.fehler(f"Download fehlgeschlagen ({e}) – hat der Zynthian Internet?")
        raise RuntimeError(f"Download fehlgeschlagen ({e}). Hat der Zynthian Internet?")
    return install_update(data)


def start_background_check(settings):
    if not settings.get("update_check", True):
        return

    def run():
        time.sleep(45)   # erst wenn WLAN und Oberfläche sicher laufen
        while True:
            from . import auftritt
            while auftritt.updates_gesperrt()[0]:   # Auftritts-Modus / heute gesperrt: keine Update-Suche
                time.sleep(600)
            check(settings)
            if status["available"]:
                log.info(f"ZynSimple: Update {status['latest']} verfügbar")
            time.sleep(6 * 3600)

    threading.Thread(target=run, name="zynsimple-updatecheck", daemon=True).start()
