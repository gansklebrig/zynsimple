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

Seit API 2 zusätzlich:
  • sparsam (Teil-Update, wie _laden_teilweise der Tekk-Maschine): Updater(app, teilweise=True) holt die Dateiliste
    des Zweigs von GitHub, vergleicht jede Datei per Git-Prüfsumme mit dem installierten Stand und lädt nur Geändertes
    (Unverändertes als Hardlink). Klappt das nicht, von selbst das ganze ZIP.
  • Git-Weg (Barden Beats): GitWeg(ordner, repo, zweig).aktualisieren() – neue Fassung in <ordner>.neu (Unverändertes
    als Hardlink, .git kopiert), erst wenn sie vollständig ist, wird getauscht; die alte bleibt als <ordner>.alt-<Datum>
    (mit automatischem Aufräumen nur die letzte, sonst die letzten 5); ein halber Tausch repariert sich beim nächsten
    Aufruf; Sperrdatei gegen zwei Updates zugleich. cp und git laufen leise (nice/ionice).
  • Die Bibliothek zuerst: bibliothek_aktualisieren() holt nur gemeinsam/zyngemeinsam aus dem ZynSimple-Repo und legt
    es atomar nach /usr/local/lib/zyngemeinsam – die Zentrale ruft das vor „Alles aktualisieren“ der Apps auf.
  • Nach JEDEM Update aufräumen (eine Einstellung für alle Programme, Standard an):
        update.auto_aufraeumen_nebenher("Tekk-Maschine", app=app)     # nach „Fertig!“ – eigener Faden
        update.platz_schaffen(app.entpack, noetig, "Tekk-Maschine", app=app)   # VOR dem Entpacken
        update.auto_aufraeumen_an() / auto_aufraeumen_setzen(an) / aufraeum_bericht()
    Weg kommen ZIPs installierter und überholter Versionen, .teil-Reste, beschädigte ZIPs, Entpack-Reste in /tmp, der
    apt-Zwischenspeicher und ältere Fassungen – es bleiben die laufende und EINE vorige (für „Zurück zur vorherigen
    Version“). Der Updater macht das von selbst; eigene Wege rufen auto_aufraeumen_nebenher() nach dem Update auf.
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

from . import DATEN as _ZG_DATEN
from . import einstellungen as _einst

APT_CACHE = "/var/cache/apt/archives"

# ---------------------------------------------------------------------------------------------------------
# Nach JEDEM Update aufräumen – eine Einstellung für alle Programme
# ---------------------------------------------------------------------------------------------------------
# Wunsch vom 16.12.2026: alte Installationsdateien sollen von selbst verschwinden, „abgesehen von den letzten beiden
# Versionen“. Bisher gab es dafür nur den Menüpunkt „Aufräumen“, den man antippen musste. Jetzt räumt jedes Programm
# nach jedem Update selbst auf (ZIPs installierter und überholter Versionen, .teil-Reste, beschädigte ZIPs,
# Entpack-Reste, apt-Zwischenspeicher, ältere Fassungen) – es bleiben die laufende und EINE vorige Fassung
# (.vorher bzw. seite.alt-…, damit „Zurück zur vorherigen Version“ weiter geht).
# Die Einstellung liegt einmal für alle in zyngemeinsam (nicht je App); aus = genau das Verhalten von vorher.
AUFRAEUM_EINST = os.environ.get("ZG_AUFRAEUM_EINST", os.path.join(_ZG_DATEN, "update.json"))
AUFRAEUM_BERICHT = os.environ.get("ZG_AUFRAEUM_BERICHT", os.path.join(_ZG_DATEN, "aufgeraeumt.json"))
ALT_BEHALTEN = 1                      # so viele vorige Fassungen bleiben, wenn automatisch aufgeräumt wird


def auto_aufraeumen_an():
    """Ist „Nach Updates automatisch aufräumen“ an? (Standard: ja)"""
    d = _einst.lesen(AUFRAEUM_EINST, {}) or {}
    return bool(d.get("auto_aufraeumen", True)) if isinstance(d, dict) else True


def auto_aufraeumen_setzen(an):
    """Schalter für alle Programme. → der neue Stand"""
    an = bool(an)
    _einst.aendern(AUFRAEUM_EINST, lambda d: {**(d if isinstance(d, dict) else {}), "auto_aufraeumen": an})
    return an


def aufraeum_bericht():
    """Was zuletzt aufgeräumt wurde: {"zeit", "frei", "stuecke", "programm", "grund"} – für die Anzeige
    „zuletzt aufgeräumt: … · X MB frei geworden“ (Zentrale und Update-Abschnitt)."""
    d = _einst.lesen(AUFRAEUM_BERICHT, {}) or {}
    return d if isinstance(d, dict) else {}


def _bericht_schreiben(programm, frei, stuecke, grund):
    try:
        _einst.schreiben(AUFRAEUM_BERICHT, {"zeit": time.time(), "frei": int(frei), "stuecke": int(stuecke),
                                            "programm": str(programm), "grund": str(grund)})
    except Exception:
        pass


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


def blob_sha(pfad):
    """Git-Prüfsumme einer Datei (wie in der GitHub-Dateiliste): sha1(b"blob <größe>\\0" + inhalt)"""
    import hashlib
    h = hashlib.sha1()
    h.update(f"blob {os.path.getsize(pfad)}\0".encode())
    with open(pfad, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def _holen_alles(url, timeout=30, ua=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua or "zyngemeinsam-Updater"}),
                                timeout=timeout) as r:
        return r.read()


def _datei_holen(url, ziel, timeout=60, ua=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua or "zyngemeinsam-Updater"}),
                                timeout=timeout) as r, open(ziel, "wb") as f:
        shutil.copyfileobj(r, f, 256 * 1024)


def dateiliste(repo, zweig, unterordner="", ohne=("tests/", ".github/")):
    """→ (stand-sha, [{"path", "sha", "size", "mode"}]) des Zweigs (Pfade relativ zu unterordner)"""
    try:
        stand = json.loads(_holen_alles(f"https://api.github.com/repos/{repo}/commits/{zweig}"))["sha"]
    except Exception:
        if zweig == "main":
            raise
        stand = json.loads(_holen_alles(f"https://api.github.com/repos/{repo}/commits/main"))["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", str(stand)):
        raise RuntimeError("Stand nicht lesbar")
    liste = json.loads(_holen_alles(f"https://api.github.com/repos/{repo}/git/trees/{stand}?recursive=1"))
    if liste.get("truncated") or not liste.get("tree"):
        raise RuntimeError("Dateiliste unvollständig")
    vor = unterordner.strip("/") + "/" if unterordner else ""
    erg = []
    for e in liste["tree"]:
        p = e.get("path", "")
        if e.get("type") != "blob" or not p.startswith(vor) or p.startswith("/") or ".." in p.split("/"):
            continue
        rel = p[len(vor):]
        if rel.startswith(tuple(ohne)) or "__pycache__" in rel.split("/"):
            continue
        erg.append({"path": rel, "voll": p, "sha": e.get("sha", ""), "size": int(e.get("size", 0) or 0), "mode": e.get("mode", "")})
    return stand, erg


def sparsam_holen(repo, stand, dateien, hier, ziel_ordner, melden=None):
    """Baut ziel_ordner aus dem installierten Stand (hier, unverändert = Hardlink) + nur den geänderten Dateien.
    → (anzahl geladen, anzahl gleich, bytes geladen). Jede geladene Datei wird per Prüfsumme kontrolliert (3 Versuche)."""
    melden = melden or (lambda anteil, text: None)
    holen, gleich = [], 0
    for e in dateien:
        ziel, alt = os.path.join(ziel_ordner, e["path"]), os.path.join(hier, e["path"])
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        try:
            if os.path.isfile(alt) and os.path.getsize(alt) == e["size"] and blob_sha(alt) == e["sha"]:
                try:
                    os.link(alt, ziel)
                except OSError:
                    shutil.copy2(alt, ziel)
                gleich += 1
                continue
        except OSError:
            pass
        holen.append(e)
    gesamt = sum(e["size"] for e in holen) or 1
    n = 0
    for e in holen:
        url = f"https://raw.githubusercontent.com/{repo}/{stand}/" + urllib.request.quote(e.get("voll", e["path"]))
        ziel = os.path.join(ziel_ordner, e["path"])
        for versuch in range(3):
            try:
                _datei_holen(url, ziel)
                if blob_sha(ziel) == e["sha"]:
                    break
            except Exception:
                pass
            if versuch == 2:
                raise RuntimeError(f"{e['path']} kam nicht heil an")
        if e.get("mode") == "100755":
            os.chmod(ziel, 0o755)
        n += e["size"]
        melden(n / gesamt, f"{len(holen)} geänderte Dateien · {groesse_text(n)} von {groesse_text(gesamt)} ({gleich} bleiben)")
    return len(holen), gleich, n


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


_LEISE = None                       # kann dieses Gerät nice/ionice? (einmal geprüft)


def leise(befehl):
    """<befehl> mit kleiner Priorität auf Rechenzeit UND Karte – sonst unverändert.

    Ein Update darf dem, was gerade spielt, nie den Takt nehmen. install.sh macht das seit dem 04.12.2026 für die
    ganze Installation (ionice/renice; davor brauchte die Tekk-Maschine 27 s für eine kleine Datei). Der Git-Weg
    schreibt genauso viel auf die Karte, lief aber mit voller Priorität: am 15.12.2026 um 23:30 stieg die Last beim
    Laden von Barden Beats von 1,6 auf 6,4, die Karte verlor kurz 1,6 GB (Kopie von .git, fetch, alte Fassungen) und
    die Wache kam 25 s lang nicht mehr zum Messen – noch bevor die ZynSimple-Installation überhaupt anfing.

    Vorsicht mit ionice: Kann es die Klasse nicht setzen, bricht es ab, OHNE den Befehl zu starten. Darum einmal mit
    „true“ ausprobieren und bei Fehlschlag ganz weglassen (ein Update ohne kleine Priorität ist besser als keins)."""
    global _LEISE
    vorne = ["nice", "-n", "10", "ionice", "-c", "3"]
    if _LEISE is None:
        try:
            _LEISE = subprocess.run(vorne + ["true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=30).returncode == 0
        except Exception:
            _LEISE = False
    return (vorne if _LEISE else []) + list(befehl)


def reste_suchen(programm, app=None, neueste=None, ordner=(), muster=(), apt=True, alter_s=3600):
    """→ [(pfad, groesse, grund)]: was nach einem Update sicher weg kann.

    Mit `app` zusätzlich dessen Update-Ordner (ZIPs installierter/überholter Versionen, .teil, beschädigte, Entpack-
    Reste) über bestand(). `ordner` × `muster` sind die programmeigenen Reste (z. B. „seite.verworfen-*“); davon zählt
    nur, was älter als `alter_s` ist – alles Jüngere könnte zu einem laufenden Update gehören."""
    weg = []
    if app is not None:
        weg += bestand(app, neueste, apt=False)["weg"]
    for o in ordner or ():
        for m in muster or ():
            for p in sorted(glob.glob(os.path.join(o, m))):
                try:
                    if time.time() - os.path.getmtime(p) <= alter_s:
                        continue
                except OSError:
                    continue
                if not any(p == q for q, _, _ in weg):
                    weg.append((p, _groesse(p), "Rest eines früheren Updates"))
    name = re.sub(r"[^\w.-]", "-", str(programm)).lower()
    for p in glob.glob(os.path.join(tempfile.gettempdir(), f"{name}-update-*")):
        try:
            if not p.endswith(".log") and time.time() - os.path.getmtime(p) > alter_s:
                weg.append((p, _groesse(p), "Entpack-Rest eines früheren Updates"))
        except OSError:
            pass
    if apt:
        debs = glob.glob(os.path.join(APT_CACHE, "*.deb"))
        if debs and not any(q == APT_CACHE for q, _, _ in weg):
            weg.append((APT_CACHE, sum(_groesse(d) for d in debs), f"Paket-Zwischenspeicher ({len(debs)} Pakete)"))
    return weg


def auto_aufraeumen(programm, weg=None, app=None, neueste=None, ordner=(), muster=(), apt=True,
                    grund="nach dem Update", zwang=False):
    """Nach einem Update aufräumen, wenn der gemeinsame Schalter an ist (oder `zwang`). Räumt nichts an der laufenden
    und der vorigen Fassung weg. → {"an", "frei", "stuecke", "text"}"""
    if not zwang and not auto_aufraeumen_an():
        return {"an": False, "frei": 0, "stuecke": 0, "text": "Automatisches Aufräumen ist aus"}
    if weg is None:
        weg = reste_suchen(programm, app=app, neueste=neueste, ordner=ordner, muster=muster, apt=apt)
    frei = aufraeumen(weg)
    if weg:
        _bericht_schreiben(programm, frei, len(weg), grund)
    text = f"✓ Aufgeräumt: {groesse_text(frei)} frei geworden" if weg else "Es lag nichts herum"
    return {"an": True, "frei": frei, "stuecke": len(weg), "text": text}


def auto_aufraeumen_nebenher(programm, **k):
    """Wie auto_aufraeumen, aber in einem eigenen Faden: Aufräumen darf die Oberfläche nie aufhalten (Löschen auf der
    Karte kann Sekunden dauern). → der Faden (für Tests)"""
    f = threading.Thread(target=lambda: auto_aufraeumen(programm, **k), name="zg-aufraeumen", daemon=True)
    f.start()
    return f


def platz_pruefen(ordner, noetig):
    try:
        frei = shutil.disk_usage(ordner).free
    except OSError:
        return
    if frei < noetig:
        raise RuntimeError(f"Zu wenig Platz in {ordner}: {groesse_text(frei)} frei, {groesse_text(noetig)} nötig")


def platz_schaffen(ordner, noetig, programm, **k):
    """Vor dem Entpacken: Reicht der Platz? Sonst erst aufräumen (auch wenn der Schalter aus ist – ein halbes Update
    ist schlimmer) und noch einmal nachsehen; reicht es dann immer noch nicht, wirft platz_pruefen mit klarem Text.
    → wie viel frei geworden ist"""
    try:
        if shutil.disk_usage(ordner).free >= noetig:
            return 0
    except OSError:
        return 0
    k.setdefault("grund", "vor dem Entpacken: zu wenig Platz")
    frei = auto_aufraeumen(programm, zwang=True, **k)["frei"]
    platz_pruefen(ordner, noetig)
    return frei


class Updater:
    """Laden und Installieren im Faden. stand = {aktiv, phase, anteil, text, fehler, fertig}"""

    def __init__(self, app, stand_datei=None, ohne_systemd=None, teilweise=False):
        self.app = app
        self.teilweise = teilweise          # erst sparsam (nur Geändertes), bei Fehler das ganze ZIP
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
            if self.teilweise and not bereit:
                try:
                    src, tmp = self.laden_teilweise()
                except Exception as e:
                    self._setzen(text=f"Sparsam ging nicht ({str(e)[:60]}) – lade das ganze Paket")
                else:
                    self.install_starten(src, tmp)
                    return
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

    def laden_teilweise(self):
        """Nur Geändertes laden (Dateiliste + Git-Prüfsummen). → (Quellordner, Arbeitsordner) für install_starten"""
        app = self.app
        repo, zweig = kanal(app)
        self._setzen(phase="laden", anteil=0.0, text="Vergleiche mit dem installierten Stand")
        stand, dateien = dateiliste(repo, zweig)
        namen = {e["path"] for e in dateien}
        if "install.sh" not in namen or app.hauptdatei not in namen:
            raise RuntimeError("Dateiliste passt nicht")
        shutil.rmtree(app.entpack, ignore_errors=True)
        os.makedirs(app.entpack, exist_ok=True)
        platz_pruefen(app.entpack, sum(e["size"] for e in dateien) + 30_000_000)
        tmp = tempfile.mkdtemp(prefix=f"{app.name}-update-", dir=app.entpack)
        src = os.path.join(tmp, "neu")
        try:
            n, gleich, _ = sparsam_holen(repo, stand, dateien, app.hier, src,
                                         lambda a, t: self._setzen(anteil=min(0.97, a), text=t))
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        self._setzen(anteil=1.0, text=f"{n} Dateien geladen, {gleich} unverändert")
        return src, tmp

    def installieren(self, pfad):
        app = self.app
        self._setzen(phase="installieren", anteil=0.0, text="Wird ausgepackt")
        shutil.rmtree(app.entpack, ignore_errors=True)
        os.makedirs(app.entpack, exist_ok=True)
        with zipfile.ZipFile(pfad) as z:
            for n in z.namelist():
                if n.startswith("/") or ".." in n.split("/"):
                    raise RuntimeError("Ungültige ZIP-Datei")
            # vor dem Entpacken: reicht der Platz? – sonst erst aufräumen, statt mitten im Entpacken zu scheitern
            platz_schaffen(app.entpack, 2 * sum(i.file_size for i in z.infolist()) + 20_000_000, app.name, app=app)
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
                # nach JEDEM Update aufräumen (gemeinsame Einstellung, Standard an) – nebenher, hält nichts auf
                auto_aufraeumen_nebenher(app.name, app=app)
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


# ---------------------------------------------------------------------------------------------------------
# Git-Weg (Barden Beats): neue Fassung daneben bauen, erst vollständig tauschen
# ---------------------------------------------------------------------------------------------------------
class GitWeg:
    """Update eines git-Klons ohne Risiko:
        g = GitWeg("/zynthian/zynthian-my-data/imres/seite", "gansklebrig/Imres-tales-Public", "main")
        g.aktualisieren(melden=lambda schritt, n, text: …)      # → {"ok", "text", "vorher", "nachher"}
    Schritte: Sperrdatei · halben Tausch reparieren · Platz prüfen · <ordner>.neu = Hardlinks + Kopie von .git ·
    git fetch --depth 1 + reset --hard · tauschen (<ordner> → <ordner>.alt-<Datum>, .neu → <ordner>) · alte Fassungen
    bis auf behalten (5) wegräumen. Strom/Netz weg mittendrin: die alte Fassung bleibt heil."""

    def __init__(self, ordner, repo, zweig="main", behalten=5, git="git", platz_mb=300, name=""):
        self.ordner = ordner.rstrip("/")
        self.name = name or os.path.basename(self.ordner)
        self.repo, self.zweig, self.behalten, self.git, self.platz = repo, zweig, behalten, git, platz_mb * 1_000_000
        self.neu = self.ordner + ".neu"
        self.sperre = self.ordner + ".update-sperre"

    def _git(self, *args, ordner=None, zeit=600):
        r = subprocess.run(leise([self.git, "-C", ordner or self.ordner] + list(args)), capture_output=True, text=True, timeout=zeit)
        if r.returncode != 0:
            raise RuntimeError(f"git {args[0]}: {(r.stderr or r.stdout).strip()[:160]}")
        return r.stdout.strip()

    def alte_fassungen(self):
        """Die aufgehobenen Fassungen, älteste zuerst – nach Änderungszeit, NICHT nach Namen: Zwei Updates in
        derselben Sekunde bekommen fast denselben Namen (…-2), und nachdem die älteste weg ist, ist der Name ohne
        Anhängsel wieder frei. Nach Namen sortiert landete dann die ältere hinten – „Zurück zur vorherigen Version“
        holte die falsche Fassung zurück und das Aufräumen warf die neueste weg (gefunden am 16.12.2026)."""
        def alter(p):
            try:
                return (os.path.getmtime(p), p)
            except OSError:
                return (0.0, p)
        return sorted(glob.glob(self.ordner + ".alt-*"), key=alter)

    def reparieren(self):
        """Ein halber Tausch (Strom weg zwischen den beiden Umbenennungen): ordner fehlt, .neu ist fertig → nachholen;
        fehlt ordner und .neu ist nicht fertig → die jüngste .alt-Fassung zurück."""
        if os.path.isdir(self.ordner):
            return ""
        if os.path.isdir(self.neu) and os.path.exists(os.path.join(self.neu, ".zg-fertig")):
            os.rename(self.neu, self.ordner)
            return "halben Tausch nachgeholt"
        alte = self.alte_fassungen()
        if alte:
            os.rename(alte[-1], self.ordner)
            return "vorige Fassung zurückgeholt"
        return ""

    def version(self, ordner=None):
        try:
            return self._git("rev-parse", "--short", "HEAD", ordner=ordner, zeit=20)
        except Exception:
            return "?"

    def aktualisieren(self, melden=None):
        melden = melden or (lambda schritt, n, text: None)
        g, grund = gesperrt()
        if g:
            return {"ok": False, "text": grund}
        import fcntl
        os.makedirs(os.path.dirname(self.sperre) or ".", exist_ok=True)
        fd = os.open(self.sperre, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"ok": False, "text": "Es läuft schon ein Update"}
            melden(1, 5, "Vorbereiten")
            rep = self.reparieren()
            if not os.path.isdir(os.path.join(self.ordner, ".git")):
                return {"ok": False, "text": "kein git-Klon: " + self.ordner}
            platz_pruefen(os.path.dirname(self.ordner) or ".", self.platz)
            vorher = self.version()
            shutil.rmtree(self.neu, ignore_errors=True)
            melden(2, 5, "Neue Fassung daneben anlegen")
            r = subprocess.run(leise(["cp", "-al", self.ordner, self.neu]), capture_output=True, timeout=600)
            if r.returncode != 0:
                shutil.copytree(self.ordner, self.neu, symlinks=True, ignore=shutil.ignore_patterns(".git"))
            shutil.rmtree(os.path.join(self.neu, ".git"), ignore_errors=True)
            # .git wird wirklich kopiert (keine Hardlinks: git hängt an Dateien wie logs/HEAD hinten an und würde
            # sonst in die alte Fassung schreiben). Das ist der größte Schreibbatzen des ganzen Updates – darum über
            # „cp -a“ mit kleiner Priorität statt im eigenen Prozess (shutil bleibt der Rückfall).
            q, z = os.path.join(self.ordner, ".git"), os.path.join(self.neu, ".git")
            r = subprocess.run(leise(["cp", "-a", q, z]), capture_output=True, timeout=900)
            if r.returncode != 0 or not os.path.isdir(z):
                shutil.rmtree(z, ignore_errors=True)
                shutil.copytree(q, z, symlinks=True)
            melden(3, 5, "Laden (nur Geändertes)")
            # git ersetzt geänderte Dateien (neue Datei + umbenennen) – die Hardlinks der alten Fassung bleiben heil
            self._git("fetch", "--depth", "1", "origin", self.zweig, ordner=self.neu)
            self._git("reset", "--hard", "FETCH_HEAD", ordner=self.neu)
            with open(os.path.join(self.neu, ".zg-fertig"), "w", encoding="utf-8") as f:
                f.write(time.strftime("%F %T"))
            nachher = self.version(self.neu)
            if nachher == vorher:
                shutil.rmtree(self.neu, ignore_errors=True)
                return {"ok": True, "text": "schon aktuell" + (f" ({rep})" if rep else ""), "vorher": vorher, "nachher": nachher}
            melden(4, 5, "Tauschen")
            alt = self.ordner + ".alt-" + time.strftime("%Y%m%d-%H%M%S")
            if os.path.exists(alt):          # zwei Updates in derselben Sekunde: sonst „Directory not empty“
                alt += "-%d" % (len(glob.glob(alt + "*")) + 1)
            os.rename(self.ordner, alt)
            os.rename(self.neu, self.ordner)
            try:
                os.remove(os.path.join(self.ordner, ".zg-fertig"))
            except OSError:
                pass
            melden(5, 5, "Aufräumen")
            # Mit automatischem Aufräumen bleibt nur EINE vorige Fassung; ist der Schalter aus, bleibt es bei der
            # bisherigen Zahl (Barden Beats: 5). Beim Update selbst entsteht ohnehin kurz eine volle Kopie von .git –
            # am 15.12.2026 waren das 620 MB auf einen Schlag.
            behalten = ALT_BEHALTEN if auto_aufraeumen_an() else self.behalten
            frei = 0
            for p in self.alte_fassungen()[:-behalten or None]:
                frei += _groesse(p)
                shutil.rmtree(p, ignore_errors=True)
            if frei:
                _bericht_schreiben(self.name, frei, 1, "nach dem Update")
            # und die übrigen Reste (verworfene Fassungen, Entpack-Reste, apt) – nebenher, hält das Update nicht auf
            auto_aufraeumen_nebenher(self.name, ordner=[os.path.dirname(self.ordner) or "."],
                                     muster=[os.path.basename(self.ordner) + ".verworfen-*"])
            return {"ok": True, "text": f"aktualisiert {vorher} → {nachher}", "vorher": vorher, "nachher": nachher}
        except Exception as e:
            shutil.rmtree(self.neu, ignore_errors=True)
            return {"ok": False, "text": str(e)[:200]}
        finally:
            os.close(fd)

    def zurueck(self):
        """Die vorige Fassung (jüngste .alt-*) zurückholen; die jetzige wird zur .alt."""
        alte = self.alte_fassungen()
        if not alte:
            return False
        jetzt = self.ordner + ".alt-" + time.strftime("%Y%m%d-%H%M%S") + "-zurueck"
        os.rename(self.ordner, jetzt)
        os.rename(alte[-1], self.ordner)
        return True


# ---------------------------------------------------------------------------------------------------------
# Die Bibliothek selbst – vor den Apps
# ---------------------------------------------------------------------------------------------------------
BIB_REPO = os.environ.get("ZG_BIB_REPO", "gansklebrig/zynsimple")
BIB_ZIEL = os.environ.get("ZG_ZIEL", "/usr/local/lib/zyngemeinsam")


def bibliothek_installiert(ziel=None):
    try:
        with open(os.path.join(ziel or BIB_ZIEL, "zyngemeinsam", "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def bibliothek_aktualisieren(zweig="stabil", ziel=None, repo=None, melden=None):
    """Nur gemeinsam/zyngemeinsam aus dem ZynSimple-Repo holen (sparsam) und atomar nach /usr/local/lib/zyngemeinsam
    legen (.neu → umbenennen; eine laufende App sieht nie ein halbes Paket). Laufende Apps behalten ihren geladenen Stand
    bis zum nächsten Start. → {"ok", "text", "vorher", "nachher"}"""
    melden = melden or (lambda anteil, text: None)
    g, grund = gesperrt()
    if g:
        return {"ok": False, "text": grund}
    ziel = ziel or BIB_ZIEL
    repo = repo or BIB_REPO
    vorher = bibliothek_installiert(ziel)
    try:
        neu_v = _holen_alles(f"https://raw.githubusercontent.com/{repo}/{zweig}/VERSION?t={int(time.time())}").decode().strip()
    except Exception:
        if zweig == "main":
            return {"ok": False, "text": "Kein Internet oder GitHub nicht erreichbar"}
        zweig = "main"
        try:
            neu_v = _holen_alles(f"https://raw.githubusercontent.com/{repo}/main/VERSION").decode().strip()
        except Exception:
            return {"ok": False, "text": "Kein Internet oder GitHub nicht erreichbar"}
    if ver(neu_v) <= ver(vorher):
        return {"ok": True, "text": f"Bibliothek ist aktuell ({vorher})", "vorher": vorher, "nachher": vorher}
    try:
        stand, dateien = dateiliste(repo, zweig, "gemeinsam/zyngemeinsam", ohne=())
        if not any(e["path"] == "__init__.py" for e in dateien):
            raise RuntimeError("Dateiliste passt nicht")
        os.makedirs(ziel, exist_ok=True)
        neu = os.path.join(ziel, "zyngemeinsam.neu")
        shutil.rmtree(neu, ignore_errors=True)
        sparsam_holen(repo, stand, dateien, os.path.join(ziel, "zyngemeinsam"), neu, melden)
        with open(os.path.join(neu, "VERSION"), "w", encoding="utf-8") as f:
            f.write(neu_v + "\n")
        alt = os.path.join(ziel, "zyngemeinsam.alt")
        shutil.rmtree(alt, ignore_errors=True)
        if os.path.isdir(os.path.join(ziel, "zyngemeinsam")):
            os.rename(os.path.join(ziel, "zyngemeinsam"), alt)
        os.rename(neu, os.path.join(ziel, "zyngemeinsam"))
        shutil.rmtree(alt, ignore_errors=True)
        return {"ok": True, "text": f"Bibliothek {vorher} → {neu_v}", "vorher": vorher, "nachher": neu_v}
    except Exception as e:
        shutil.rmtree(os.path.join(ziel, "zyngemeinsam.neu"), ignore_errors=True)
        return {"ok": False, "text": f"Bibliothek: {str(e)[:160]}", "vorher": vorher, "nachher": vorher}
