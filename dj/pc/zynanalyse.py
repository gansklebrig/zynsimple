#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zynthian-Stems: Titel analysieren – Tempo, Beatgrid, Tonart und Lautheit fürs DJ-Pult am PC rechnen.

Genau derselbe Rechenweg wie auf dem Zynthian: das Analyse-Programm ist dieselbe Quelle für Windows übersetzt
(zs-analyse-<abdruck>.exe, kommt vom Zynthian), der ffmpeg-Befehl und die Stem-Regel stehen in mixxx_analyse.py, das
ebenfalls vom Zynthian kommt. Nur gerechnet wird hier – mehrere Titel zugleich (Kerne − 1), während der Zynthian
einen nach dem anderen schafft. Die Zentrale prüft jedes Ergebnis und trägt es in die DJ-Bibliothek ein.

  • Liegt ein Titel schon im Musikordner am PC (gleiche Größe und gleicher Abdruck – erstes und letztes MB), wird er
    nicht übers WLAN geladen.
  • Geladene Titel liegen nur, solange sie gerechnet werden (Ordner analyse-arbeit), danach sind sie weg.
  • Abbruch (Fenster zu, Strom weg): beim nächsten Start bekommt der PC dieselben Titel wieder, halb geladene Dateien
    werden weitergeladen.
  • Läuft neben dem Stems-Rechnen (das braucht die Grafikkarte, die Analyse die Prozessor-Kerne).
  • Laden und Rechnen laufen getrennt: drei Lader holen die Titel übers WLAN und halten einen kleinen Vorrat bereit,
    die Rechen-Fäden rechnen nur noch – kein Kern wartet mehr auf die Übertragung.
  • Wie viele Titel zugleich gerechnet werden, stellt sich selbst ein (seit Fassung 3): Start bei „echte Kerne − 1“
    (nicht alle logischen Kerne: jeder Titel braucht ffmpeg UND das Analyse-Programm, also schon gut einen Kern), dann
    misst das Programm Titel pro Minute und probiert eins mehr bzw. weniger – behalten wird, was wirklich schneller ist.
    Rechnet dieser PC gerade Stems am Prozessor (keine passende Grafikkarte), bekommt die Analyse höchstens die Hälfte.
    Fassung 2 rechnete mit „alle logischen Kerne − 1“ Titeln zugleich – zusammen mit dem Laden lief der PC damit über,
    jeder Titel brauchte länger und es wurde kaum mehr geschafft (6.12.: „dauert jetzt noch länger“).
  • Jedes Ergebnis nennt dem Zynthian seine Zeiten (laden, warten, rechnen, wie viele zugleich): dj/analyse-pc.log dort,
    so lässt sich nachprüfen, was wirklich schneller ist.
  • Update: die Zentrale meldet ihre Version; ist sie anders, beendet sich das Programm mit Rückgabe 3 und der Starter
    holt die neue Fassung. Das Analyse-Programm wird geholt, sobald sich das Verfahren ändert; alte Fassungen werden
    gelöscht.

Allein aufrufen (zum Ausprobieren):  python zynanalyse.py <adresse:port>"""
import concurrent.futures
import hashlib
import json
import os
import platform
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "4"
ORDNER = os.path.dirname(os.path.abspath(__file__))
ARBEIT = os.environ.get("ZS_ANALYSE_ARBEIT", os.path.join(ORDNER, "analyse-arbeit"))
ENDUNGEN = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".mp4", ".aac", ".aif", ".aiff", ".opus", ".wv", ".wma")
STANDARD_MUSIK = os.path.join(os.path.expanduser("~"), "Music")
INDEX_ALLE_S = 30 * 60           # Musikordner am PC so oft neu einlesen
MELDEN_S = 30                    # so oft „ich rechne noch“ – hält die Vormerkungen am Zynthian frisch
REST_AUFHEBEN_S = 24 * 3600      # halb geladene Dateien so lange aufheben (Weiterladen nach Abbruch)
LADER = 3                        # so viele Titel gleichzeitig übers WLAN laden (mehr bringt im WLAN nichts)
VORRAT = 4                       # so viele Titel liegen zusätzlich fertig geladen bereit, damit kein Kern auf das WLAN wartet

sys.path.insert(0, ORDNER)


def _sag_standard(text=""):
    try:
        print(text, flush=True)
    except (OSError, ValueError):
        pass


class Fehler(Exception):
    pass


STEMS_CPU = threading.Event()      # gesetzt, solange zynstems am Prozessor trennt (dann weniger Analyse zugleich)
FENSTER = 8                        # nach so vielen fertigen Titeln wird gemessen und ggf. nachgestellt


def kerne():
    """Logische Kerne − 1 (Obergrenze für das Nachstellen)."""
    return max(1, (os.cpu_count() or 2) - 1)


def kerne_echt():
    """Echte (physische) Kerne – Hyperthreading zählt nicht doppelt. Windows: WMI; Linux: /proc/cpuinfo; sonst die Hälfte."""
    logisch = os.cpu_count() or 2
    try:
        if os.name == "nt":
            import subprocess
            r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                "(Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum"],
                               capture_output=True, text=True, timeout=10, creationflags=0x08000000)
            n = int((r.stdout or "").strip().splitlines()[-1])
            if 1 <= n <= logisch:
                return n
        else:
            paare = set()
            with open("/proc/cpuinfo", encoding="utf-8") as f:
                phys = core = None
                for z in f:
                    if z.startswith("physical id"):
                        phys = z.split(":")[1].strip()
                    elif z.startswith("core id"):
                        core = z.split(":")[1].strip()
                        paare.add((phys, core))
            if paare:
                return max(1, min(logisch, len(paare)))
    except Exception:
        pass
    return max(1, logisch // 2 if logisch >= 4 else logisch)


def start_parallel():
    return max(1, kerne_echt() - 1)


def ffmpeg_pfad():
    """ffmpeg am PC: dasselbe wie für die Stems (imageio-ffmpeg in der Umgebung von Zynthian-Stems)."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


class Analyse:
    """Holt Titel vom Zynthian, rechnet sie parallel und liefert die Werte zurück. lauf() blockiert bis ende."""

    def __init__(self, z, wer=None, musik=None, parallel=None, sag=_sag_standard, ffmpeg=None):
        self.z = z
        self.wer = wer or platform.node() or "PC"
        self.musik = musik if musik is not None else STANDARD_MUSIK
        self.fest = bool(parallel)                 # von außen fest vorgegeben (Tests): nicht nachstellen
        self.max_parallel = max(parallel or 1, kerne())
        self.parallel = parallel or min(self.max_parallel, start_parallel())
        self.platz = threading.Condition()         # Rechen-Plätze: höchstens self.ziel() Titel rechnen zugleich
        self._mess = {"t0": None, "n": 0, "bester": None, "richtung": 1, "ruhig": 0}
        self.tempo = None                          # Titel pro Minute im letzten Messfenster
        self.sag = sag
        self.ffmpeg = ffmpeg
        self.ende = threading.Event()
        self.halt = threading.Event()             # gesetzt = keine neuen Titel annehmen (laufende werden fertig)
        self.erneuern = False                     # der Zynthian hat eine neue Fassung dieses Programms
        self.erreichbar = True
        self.meldung = ""
        self.fertig = 0
        self.lokal = 0
        self.gescheitert = 0
        self.offen = None                         # wie viele Titel am Zynthian noch warten
        self.laufend = {}                         # kennung → Name (lädt, liegt bereit oder wird gerechnet)
        self.rechnet = 0                          # wie viele davon gerade wirklich gerechnet werden
        self.laedt = 0                            # … und wie viele gerade übers WLAN kommen
        self.geladen_mb = 0.0                     # für die Anzeige: MB übers WLAN und die Zeit dafür
        self.lade_s = 0.0
        self.schloss = threading.Lock()
        self._index = {}                          # Größe → [Pfade] im Musikordner am PC
        self._index_t = 0.0
        self._index_laeuft = False
        self._exe = None
        self.ma = None

    # ---- Werkzeuge
    def _ma(self):
        if self.ma is None:
            import mixxx_analyse
            self.ma = mixxx_analyse
        return self.ma

    def werkzeug(self, info):
        """Das Analyse-Programm, das zum Verfahren des Zynthian passt – fehlt es, holen (und alte Fassungen löschen)."""
        if os.environ.get("ZS_ANALYSE_EXE"):            # Tests: eigenes Programm (Linux-Bau oder wine-Hülle)
            self._exe = os.environ["ZS_ANALYSE_EXE"]
            return self._exe
        if not info:                                    # Taschen-DJ: bringt kein Programm mit → das vom Zynthian nehmen
            if self._exe and os.path.exists(self._exe):
                return self._exe
            vorhanden = sorted((p for p in (os.path.join(ORDNER, n) for n in os.listdir(ORDNER))
                                if os.path.basename(p).startswith("zs-analyse-") and not p.endswith(".teil")),
                               key=os.path.getmtime, reverse=True)
            if not vorhanden:
                raise Fehler("Das Analyse-Programm fehlt noch – einmal mit dem Zynthian verbinden, dann kommt es")
            self._exe = vorhanden[0]
            return self._exe
        ziel = os.path.join(ORDNER, f"zs-analyse-{info['verfahren']}.exe" if os.name == "nt" else f"zs-analyse-{info['verfahren']}")
        if self._exe == ziel and os.path.exists(ziel):
            return ziel
        if not (os.path.exists(ziel) and os.path.getsize(ziel) == info["groesse"] and _sha256(ziel) == info["sha256"]):
            self.sag("Analyse-Programm wird vom Zynthian geholt …")
            teil = ziel + ".teil"
            self.z.holen("/pc/zs-analyse.exe", teil, info["groesse"])
            if _sha256(teil) != info["sha256"]:
                os.remove(teil)
                raise Fehler("Das Analyse-Programm kam beschädigt an")
            os.replace(teil, ziel)
            if os.name != "nt":
                os.chmod(ziel, 0o755)
        for alt in os.listdir(ORDNER):                      # alte Fassungen weg
            if alt.startswith("zs-analyse-") and os.path.join(ORDNER, alt) != ziel:
                try:
                    os.remove(os.path.join(ORDNER, alt))
                except OSError:
                    pass
        self._exe = ziel
        return ziel

    # ---- Musik, die schon am PC liegt
    def _index_bauen(self):
        idx = {}
        if self.musik and os.path.isdir(self.musik):
            for wurzel, _, dateien in os.walk(self.musik):
                for n in dateien:
                    if n.lower().endswith(ENDUNGEN):
                        p = os.path.join(wurzel, n)
                        try:
                            idx.setdefault(os.path.getsize(p), []).append(p)
                        except OSError:
                            pass
        self._index, self._index_t, self._index_laeuft = idx, time.time(), False

    def index_auffrischen(self, warten=False):
        if self._index_laeuft or time.time() - self._index_t < INDEX_ALLE_S:
            return
        self._index_laeuft = True
        if warten:
            self._index_bauen()
        else:
            threading.Thread(target=self._index_bauen, daemon=True).start()

    def lokal_finden(self, t):
        for p in self._index.get(t.get("groesse"), []):
            try:
                if self._ma().abdruck(p) == t.get("abdruck"):
                    return p
            except OSError:
                pass
        return None

    # ---- Laden mit Weiterladen
    def laden(self, t):
        os.makedirs(ARBEIT, exist_ok=True)
        ziel = os.path.join(ARBEIT, f"{t['kennung']}-{t['sig'].replace('|', '-')}{t.get('endung', '')}")
        if os.path.exists(ziel) and os.path.getsize(ziel) == t["groesse"]:
            return ziel
        teil = ziel + ".teil"
        schon = os.path.getsize(teil) if os.path.exists(teil) else 0
        if schon > t["groesse"]:
            os.remove(teil)
            schon = 0
        kopf = self.z._kopf({"Range": f"bytes={schon}-"} if schon else None)
        req = urllib.request.Request(self.z.basis + "/api/analyse/pc/datei?kennung=" + urllib.parse.quote(t["kennung"]), headers=kopf)
        with self.z._auf(req, zeit=120) as r:
            weiter = schon and getattr(r, "status", 200) == 206
            with open(teil, "ab" if weiter else "wb") as f:
                while not self.ende.is_set():
                    s = r.read(1 << 20)
                    if not s:
                        break
                    f.write(s)
        if self.ende.is_set():
            raise Fehler("abgebrochen")
        if os.path.getsize(teil) != t["groesse"]:
            raise Fehler("Die Datei kam unvollständig an")
        os.replace(teil, ziel)
        return ziel

    # ---- ein Titel: erst laden (Lader-Faden), dann rechnen (Rechen-Faden)
    def vorbereiten(self, t, verfahren, rechen_pool):
        """Titel bereitlegen (am PC finden oder übers WLAN laden) und dann zum Rechnen einreihen."""
        geladen = None
        try:
            pfad = self.lokal_finden(t)
            woher = "lag am PC"
            if not pfad:
                with self.schloss:
                    self.laedt += 1
                t0 = time.time()
                try:
                    pfad = geladen = self.laden(t)
                finally:
                    with self.schloss:
                        self.laedt -= 1
                dt = max(0.01, time.time() - t0)
                t["_lade_s"] = dt
                with self.schloss:
                    self.geladen_mb += t["groesse"] / 1e6
                    self.lade_s += dt
                woher = f"geladen ({t['groesse'] / 1e6:.0f} MB in {dt:.0f} s)"
            if self.ende.is_set():
                raise Fehler("abgebrochen")
            rechen_pool.submit(self.rechnen, t, verfahren, pfad, geladen, woher)
        except Exception as f:
            self._scheitern(t, f, geladen)

    def bearbeiten(self, t, verfahren):
        """Laden und rechnen am Stück (für einzelne Aufrufe)."""
        geladen = None
        try:
            pfad = self.lokal_finden(t)
            woher = "lag am PC"
            if not pfad:
                pfad = geladen = self.laden(t)
                woher = f"geladen ({t['groesse'] / 1e6:.0f} MB)"
        except Exception as f:
            self._scheitern(t, f, geladen)
            return
        self.rechnen(t, verfahren, pfad, geladen, woher)

    def _scheitern(self, t, f, geladen=None):
        with self.schloss:
            self.gescheitert += 1
        self.sag(f"✕ {t['name']}: {f}")
        try:
            self.z.frage("/api/analyse/pc/abgeben", {"kennung": t["kennung"], "grund": str(f)[:200]})
        except Exception:
            pass
        self._fertig_machen(t, geladen)

    def _fertig_machen(self, t, geladen):
        if geladen:
            for p in (geladen, geladen + ".teil"):
                try:
                    os.remove(p)
                except OSError:
                    pass
        with self.schloss:
            self.laufend.pop(t["kennung"], None)

    def ziel(self):
        """So viele Titel sollen gerade zugleich gerechnet werden."""
        n = self.parallel
        if STEMS_CPU.is_set():
            n = min(n, max(1, kerne_echt() // 2))
        return max(1, n)

    def _messen(self):
        """Nach jedem fertigen Titel: im Fenster von FENSTER Titeln Titel/min messen und eins mehr/weniger probieren."""
        if self.fest:
            return
        m = self._mess
        jetzt = time.time()
        if m["t0"] is None:
            m["t0"], m["n"] = jetzt, 0
            return
        m["n"] += 1
        if m["n"] < max(FENSTER, 2 * self.parallel):
            return
        tempo = m["n"] / max(1e-6, jetzt - m["t0"]) * 60.0
        self.tempo = tempo
        alt = self.parallel
        if m["bester"] is None:
            m["bester"] = (tempo, alt)
        elif tempo > m["bester"][0] * 1.05:
            m["bester"] = (tempo, alt)
        elif tempo < m["bester"][0] * 0.95:
            self.parallel = m["bester"][1]               # schlechter: zurück auf das beste und andersherum probieren
            m["richtung"] = -m["richtung"]
            m["ruhig"] += 1
        else:
            m["ruhig"] += 1
        if self.parallel == alt:
            if m["ruhig"] >= 3:                           # eingependelt: nur noch ab und zu nachprüfen
                m["ruhig"] = 0
                m["bester"] = (tempo, alt)
            self.parallel = max(1, min(self.max_parallel, self.parallel + m["richtung"]))
        if self.parallel != alt:
            self.sag(f"(⌀ {tempo:.1f} Titel/min mit {alt} zugleich – probiere {self.parallel})")
        m["t0"], m["n"] = jetzt, 0
        with self.platz:
            self.platz.notify_all()

    def rechnen(self, t, verfahren, pfad, geladen, woher):
        ma = self._ma()
        bereit = time.time()
        with self.platz:                                  # auf einen freien Rechen-Platz warten (liegt solange „bereit“)
            while self.rechnet >= self.ziel() and not self.ende.is_set():
                self.platz.wait(1)
            with self.schloss:
                self.rechnet += 1
        t0 = time.time()
        zugleich = self.rechnet
        try:
            if self.ende.is_set():
                return
            ff = self.ffmpeg or ffmpeg_pfad()
            if not ff:
                raise Fehler("ffmpeg fehlt")
            erg = {}
            if t.get("bpm") or t.get("tonart"):
                erg = ma.rechnen_teile(self._exe, pfad, t["rate"], bool(t.get("bpm")), bool(t.get("tonart")),
                                       t.get("b_spuren"), t.get("k_spuren"), ffmpeg=ff, nett=True)
                if "frames" not in erg:
                    raise Fehler("Die Analyse lieferte nichts (Datei beschädigt?)")
            lufs = ma.lautheit_messen(pfad, ffmpeg=ff, nett=True) if t.get("lautheit") else None
            if self.ende.is_set():
                return
            d = dict(erg, kennung=t["kennung"], sig=t["sig"], verfahren=verfahren, programm=VERSION, lufs=lufs, rate=t["rate"],
                     zeiten={"laden_s": round(t.get("_lade_s", 0.0), 1), "mb": round(t.get("groesse", 0) / 1e6, 1),
                             "warten_s": round(t0 - bereit, 1), "rechnen_s": round(time.time() - t0, 1),
                             "zugleich": zugleich, "ziel": self.ziel(), "kerne": os.cpu_count(), "echt": kerne_echt(),
                             "stems_cpu": STEMS_CPU.is_set(), "lokal": woher == "lag am PC"})
            r = self.z.frage("/api/analyse/pc/ergebnis", d)
            with self.schloss:
                self.fertig += 1
                self.lokal += woher == "lag am PC"
            teile = []
            if erg.get("bpm"):
                teile.append(f"{erg['bpm']:.2f} BPM")
            if erg.get("tonart"):
                teile.append(ma.KEY_TEXT[erg["tonart"]])
            if lufs is not None:
                teile.append(f"{lufs:.1f} LUFS")
            self.sag(f"✓ {t['name']} – {' · '.join(teile) or 'nicht bestimmbar'} · {woher}, gerechnet {time.time() - t0:.0f} s"
                     + (" · vorgemerkt" if r.get("vorgemerkt") else ""))
        except Exception as f:
            self._platz_frei()
            self._scheitern(t, f, geladen)
            return
        self._platz_frei()
        self._messen()
        self._fertig_machen(t, geladen)

    def _platz_frei(self):
        with self.platz:
            with self.schloss:
                self.rechnet -= 1
            self.platz.notify_all()

    # ---- Hauptschleife
    def aufraeumen(self):
        """Reste eines abgebrochenen Laufs, die älter als ein Tag sind (jüngere werden weitergeladen bzw. gleich benutzt)."""
        try:
            for n in os.listdir(ARBEIT):
                p = os.path.join(ARBEIT, n)
                if time.time() - os.path.getmtime(p) > REST_AUFHEBEN_S:
                    os.remove(p)
        except OSError:
            pass

    def lauf(self, einmal=False):
        """einmal: nur bis nichts mehr zu tun ist (für Tests). → 3 = neue Fassung holen, 0 = Ende, 1 = Zynthian weg"""
        self.aufraeumen()
        self.index_auffrischen(warten=einmal)
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=self.max_parallel)      # rechnen: höchstens ziel() zugleich
        lader = concurrent.futures.ThreadPoolExecutor(max_workers=LADER)                 # laden: übers WLAN
        gemeldet = 0.0
        try:
            while not self.ende.is_set():
                with self.schloss:
                    halten = list(self.laufend)
                # so viele Titel hat der PC gern in Arbeit: jeder Kern einen und dazu einen kleinen Vorrat
                frei = 0 if (self.halt.is_set() or self.erneuern) else self.ziel() + VORRAT - len(halten)
                if self.erneuern and not halten:
                    return 3
                if frei <= 0 and time.time() - gemeldet < MELDEN_S:
                    self.ende.wait(1)
                    continue
                try:
                    r = self.z.frage("/api/analyse/pc/liste?" + urllib.parse.urlencode(
                        {"wer": self.wer, "anzahl": frei, "halten": ",".join(halten)}))
                    gemeldet = time.time()
                    self.erreichbar = True
                except Exception as f:
                    self.erreichbar = False
                    self.meldung = f"{f} – ich versuche es weiter"
                    if einmal:
                        return 1
                    self.ende.wait(10)
                    continue
                self.offen = r.get("offen")
                if r.get("version") and r["version"] != VERSION:
                    self.erneuern = True
                    for t in r.get("titel") or []:
                        try:
                            self.z.frage("/api/analyse/pc/abgeben", {"kennung": t["kennung"], "grund": "neue Fassung"})
                        except Exception:
                            pass
                    continue
                titel = r.get("titel") or []
                if titel:
                    try:
                        self.werkzeug(r.get("werkzeug"))
                    except Exception as f:
                        self.meldung = f"Analyse-Programm: {f}"
                        for t in titel:
                            try:
                                self.z.frage("/api/analyse/pc/abgeben", {"kennung": t["kennung"], "grund": str(f)[:200]})
                            except Exception:
                                pass
                        self.ende.wait(60 if not einmal else 0)
                        if einmal:
                            return 1
                        continue
                    self.meldung = ""
                    self.index_auffrischen()
                    for t in titel:
                        with self.schloss:
                            self.laufend[t["kennung"]] = t["name"]
                        lader.submit(self.vorbereiten, t, r.get("verfahren", ""), pool)
                    self.ende.wait(0.5)
                    continue
                if not halten:
                    self.meldung = ("Pause: " + r["pause"]) if r.get("pause") else "Alle Titel sind analysiert – ich warte auf neue"
                    if einmal:
                        return 0
                self.ende.wait(2 if halten else 30)
        finally:
            self.ende.set()
            lader.shutdown(wait=True)
            pool.shutdown(wait=True)
        return 0

    def stand_text(self):
        teile = []
        if self.laufend:
            teile.append(f"{self.rechnet} rechnen, {self.laedt} laden, {max(0, len(self.laufend) - self.rechnet - self.laedt)} bereit")
        if self.tempo:
            teile.append(f"⌀ {self.tempo:.1f} Titel/min mit {self.ziel()} zugleich"
                         + (" (Stems rechnen mit)" if STEMS_CPU.is_set() else ""))
        if self.lade_s > 0 and self.geladen_mb > 0:
            teile.append(f"WLAN ⌀ {self.geladen_mb / self.lade_s:.1f} MB/s je Titel")
        teile.append(f"{self.fertig} fertig" + (f" ({self.lokal} lagen am PC)" if self.lokal else ""))
        if self.offen is not None:
            teile.append(f"{self.offen} offen")
        if self.gescheitert:
            teile.append(f"{self.gescheitert} gescheitert")
        if self.meldung and not self.laufend:
            teile.append(self.meldung)
        return " · ".join(teile)


# =============================================================================================================
# Taschen-DJ (Anbernic-Handheld): bietet im WLAN dieselbe Schnittstelle wie der Zynthian (Port 8093).
# Zynthian-Stems sucht ihn alle 2 Minuten und rechnet seine Titel mit demselben Programm.
HANDHELD_PORT = 8093


def eigene_adressen():
    """Eigene IPv4-Adressen im Heimnetz (für die Suche im selben /24-Netz)."""
    import ipaddress
    import socket
    gef = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))               # schickt nichts, wählt nur die Netzwerkkarte
        gef.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        gef.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return sorted(a for a in gef if ipaddress.ip_address(a).is_private and not a.startswith("127."))


def _hallo(adresse, zeit=0.6):
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open(f"http://{adresse}/api/analyse/pc/hallo", timeout=zeit) as r:
            return bool(json.loads(r.read(4096)).get("taschendj"))
    except Exception:
        return False


def handheld_finden(kandidaten=None, port=HANDHELD_PORT):
    """→ Liste „ip:port“ aller Taschen-DJs. Ohne Kandidaten: das ganze /24-Netz jeder eigenen Adresse."""
    if kandidaten is None:
        kandidaten = []
        for a in eigene_adressen():
            netz = a.rsplit(".", 1)[0]
            kandidaten += [f"{netz}.{i}:{port}" for i in range(1, 255) if f"{netz}.{i}" != a]
    if not kandidaten:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        treffer = list(pool.map(_hallo, kandidaten))
    return [k for k, ok in zip(kandidaten, treffer) if ok]


class Handheld:
    """Findet den Taschen-DJ und rechnet seine Titel, solange er erreichbar ist. lauf() blockiert bis ende."""

    def __init__(self, wer=None, musik=None, sag=_sag_standard, finden=handheld_finden, takt=120, weg_s=180):
        self.wer, self.musik, self.sag = wer, musik, sag
        self.finden, self.takt, self.weg_s = finden, takt, weg_s
        self.halt = threading.Event()
        self.ende = threading.Event()
        self.analyse = None
        self.adresse = None
        self.gesucht = False

    def _melde(self, text):
        self.sag("Taschen-DJ: " + text)

    def lauf(self):
        weg_seit = None
        while not self.ende.is_set():
            a = self.analyse
            if a is None:
                if not self.halt.is_set():
                    gef = self.finden()
                    self.gesucht = True
                    if gef:
                        self.adresse = gef[0]
                        a = Analyse(_Zynthian(self.adresse), self.wer, musik=self.musik, sag=self._melde)
                        self.analyse = a
                        threading.Thread(target=a.lauf, daemon=True).start()
                        self._melde(f"gefunden ({self.adresse}) – rechne mit")
                        weg_seit = None
                        continue
                self.ende.wait(self.takt)
                continue
            (a.halt.set if self.halt.is_set() else a.halt.clear)()
            if a.erreichbar:
                weg_seit = None
            else:
                weg_seit = weg_seit or time.time()
            if a.ende.is_set() or (weg_seit and time.time() - weg_seit > self.weg_s):
                a.ende.set()
                self.analyse = None
                self._melde("nicht mehr erreichbar – ich suche weiter")
                continue
            self.ende.wait(1)
        if self.analyse is not None:
            self.analyse.ende.set()

    def stand_text(self):
        a = self.analyse
        if a is None:
            return "Taschen-DJ: " + ("nicht im WLAN gefunden – ich suche alle 2 Minuten" if self.gesucht else "suche …")
        return f"Taschen-DJ ({self.adresse.split(':')[0]}): " + a.stand_text()


def _sha256(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for s in iter(lambda: f.read(1 << 20), b""):
            h.update(s)
    return h.hexdigest()


class _Zynthian:
    """Kleiner Ersatz, wenn das Modul allein läuft (sonst kommt der von Zynthian-Stems)."""

    def __init__(self, adresse, pin=""):
        self.basis = "http://" + adresse.replace("http://", "").strip("/")
        self.pin = pin

    def _kopf(self, extra=None):
        k = {"X-Zynsimple-Pin": self.pin} if self.pin else {}
        k.update(extra or {})
        return k

    def _auf(self, req, zeit=60):
        try:
            return urllib.request.urlopen(req, timeout=zeit)
        except urllib.error.HTTPError as e:
            try:
                grund = json.loads(e.read()).get("fehler", "")
            except Exception:
                grund = ""
            raise Fehler(grund or f"Der Zynthian antwortet mit Fehler {e.code}")
        except OSError as e:
            raise Fehler(f"Der Zynthian ist nicht erreichbar ({getattr(e, 'reason', e)})")

    def frage(self, pfad, daten=None):
        roh = None if daten is None else json.dumps(daten).encode()
        kopf = self._kopf({"Content-Type": "application/json"} if roh is not None else None)
        with self._auf(urllib.request.Request(self.basis + pfad, data=roh, headers=kopf)) as r:
            return json.loads(r.read())

    def holen(self, pfad, ziel, groesse=0):
        with self._auf(urllib.request.Request(self.basis + pfad, headers=self._kopf()), zeit=120) as r, open(ziel, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        if groesse and os.path.getsize(ziel) != groesse:
            raise Fehler("Die Datei kam unvollständig an")


if __name__ == "__main__":
    a = Analyse(_Zynthian(sys.argv[1] if len(sys.argv) > 1 else "zynthian.local:8091", os.environ.get("ZS_PIN", "")),
                musik=os.environ.get("ZS_MUSIK", STANDARD_MUSIK))
    try:
        sys.exit(a.lauf(einmal=os.environ.get("ZS_EINMAL") == "1"))
    except KeyboardInterrupt:
        a.ende.set()
        sys.exit(0)
