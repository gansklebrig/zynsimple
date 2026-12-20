#!/usr/bin/env python3
"""Zynthian-Stems – rechnet die Stems für den Zynthian am PC (Windows, am besten mit NVIDIA-Grafikkarte).

Holt Titel aus der Stems-Warteschlange des Zynthian, trennt sie mit Demucs (htdemucs, dasselbe Modell wie auf dem
Zynthian) in Schlagzeug, Bass, Melodie und Gesang, baut daraus gleich die fertige Stem-Datei fürs DJ-Pult und schickt
nur diese eine Datei zurück. Läuft, bis das Fenster geschlossen wird; ist nichts zu tun, wartet es.

Damit die Grafikkarte nie wartet, laufen drei Dinge nebeneinander:
  Holer   – lädt bis zu drei Titel im Voraus vom Zynthian
  Trennen – die Grafikkarte zerlegt einen Titel nach dem anderen
  Bauer   – baut die Stem-Datei am Prozessor (alle fünf Spuren zugleich; das Original wird schon gewandelt, während
            die Grafikkarte trennt)
  Sender  – schickt fertige Stem-Dateien zurück, während schon die nächste gebaut und getrennt wird
Seit Fassung 9 nennt jede Zeile, wie lange Laden, Bauen und Schicken dauerten (vorher baute und schickte ein einziger
Faden nacheinander, und das Bauen kodierte die fünf Spuren nacheinander auf einem Kern – das dauerte länger als das
Trennen, die Grafikkarte wartete).

Außerdem (Fenster):
  • Stems sichern – jede fertige Stem-Datei bleibt auch am PC liegen; „Alle Stems vom Zynthian sichern“ holt die
    übrigen nach. Geht am Zynthian etwas verloren, spielt „Zurückspielen“ sie wieder hin, ohne neu zu rechnen.
    Sie liegen in denselben Ordnern wie die Songs auf dem Zynthian („Vom Zynthian/Künstler/Album/03 Titel.stem.mp4“);
    früher flach gesicherte werden beim Start in diese Ordner sortiert, Unzuordenbares kommt nach „_unsortiert“.
  • Eigene Musik – Dateien oder Ordner auf der Festplatte auswählen und in Stems umwandeln (auch ganz ohne Zynthian).
  • Sicherung – einmal am Tag holt es die Sicherung des Zynthian (Einstellungen, DJ-Bibliothek mit Cues, Tempo,
    Tonart, Playlists, Kisten, Tekk-Projekte …) auf den PC; die letzten 30 bleiben. Zurückspielen geht von hier aus.
  • Titel analysieren – Tempo, Beatgrid, Tonart und Lautheit fürs DJ-Pult, mit mehreren Prozessor-Kernen zugleich und
    genau wie auf dem Zynthian gerechnet (zynanalyse.py, kommt ebenfalls vom Zynthian). Läuft neben den Stems.

Dieses Skript liegt auf dem Zynthian (Zentrale: /pc/zynstems.py). Der Starter am PC holt es bei jedem Start frisch –
Updates kommen also von selbst mit dem Zynthian-Update. Ist der Zynthian aus, läuft die zuletzt geholte Fassung.
Der feste Starter (starten.cmd im Ordner %LOCALAPPDATA%/ZynStems, Verknüpfung auf dem Desktop, Knopf in der Zentrale) wird
einmal eingerichtet; danach muss nichts mehr heruntergeladen werden. Es läuft immer nur ein Fenster: ein zweiter Start
holt das offene nach vorn (Absprache über 127.0.0.1 – von außen nicht erreichbar).
Aufruf:  python zynstems.py <adresse:port> [--konsole] [--hintergrund]"""
import concurrent.futures
import json
import os
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import stemdatei          # liegt daneben (kommt mit diesem Skript vom Zynthian): Bau der Stem-Datei, sichere Ordnernamen

VERSION = "11"
VORAUS = 3              # so viele Titel liegen höchstens fertig geladen bereit
ORDNER = os.path.dirname(os.path.abspath(__file__))
EINSTELLUNG = os.path.join(ORDNER, "einstellung.json")
ARBEIT = os.path.join(ORDNER, "arbeit")
SPUREN = ("drums", "bass", "other", "vocals")
PROBE = os.environ.get("ZS_STEMS_PROBE") == "1"          # für die Tests: nicht wirklich trennen
EINMAL = os.environ.get("ZS_STEMS_EINMAL") == "1"        # für die Tests: nach einem Durchgang aufhören
_modell = {}
EINZIG_PORT = int(os.environ.get("ZS_STEMS_EINZIG", "47391"))     # nur ein Fenster: Absprache über 127.0.0.1
AUTOSTART = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
                         "Zynthian-Stems.vbs")


def starter_version():
    """Version des fest eingerichteten Starters (starter.txt) – leer, wenn das Programm vom alten Einrichter kommt."""
    try:
        with open(os.path.join(ORDNER, "starter.txt"), encoding="utf-8") as f:
            return f.read().strip()[:12]
    except OSError:
        return ""


def einzig(zeigen):
    """Läuft das Programm schon? Dann dessen Fenster nach vorn holen und None liefern. Sonst lauschen (nur 127.0.0.1)
    und bei „zeigen“ die Funktion zeigen() aufrufen."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", EINZIG_PORT), timeout=1.5) as s:
            s.sendall(b"zeigen")
        return None
    except OSError:
        pass
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        srv.bind(("127.0.0.1", EINZIG_PORT))
    except OSError:
        return True                                  # Port belegt von etwas anderem: trotzdem starten, ohne Absprache
    srv.listen(4)

    def hoeren():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            try:
                c.settimeout(2)
                if c.recv(16).startswith(b"zeigen"):
                    zeigen()
            except OSError:
                pass
            finally:
                c.close()
    threading.Thread(target=hoeren, daemon=True).start()
    return srv


def autostart_an():
    return os.path.isfile(AUTOSTART)


def autostart_setzen(an):
    """Mit Windows im Hintergrund starten: eine kleine .vbs im Autostart-Ordner startet starten.cmd unsichtbar."""
    if not an:
        try:
            os.remove(AUTOSTART)
        except OSError:
            pass
        return False
    starter = os.path.join(ORDNER, "starten.cmd")
    if os.name != "nt" or not os.path.isfile(starter):
        raise Fehler("Geht nur mit dem fest eingerichteten Starter unter Windows")
    os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
    with open(AUTOSTART, "w", encoding="utf-16") as f:          # UTF-16 mit BOM: Windows Script Host liest auch Umlaute im Pfad
        f.write('CreateObject("WScript.Shell").Run """' + starter + '"" still", 0, False\n')
    return True


class Fehler(Exception):
    pass


class PinNoetig(Fehler):
    pass


_druck = threading.Lock()
_hoerer = []                 # das Fenster hängt sich hier an, um alle Meldungen mitzulesen
_gpu = threading.Lock()      # die Grafikkarte trennt immer nur einen Titel – egal ob für den Zynthian oder eigene Musik
ENDUNGEN = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus", ".wv")
STANDARD_ABLAGE = os.path.join(os.path.expanduser("~"), "Music", "Zynthian-Stems")
STANDARD_MUSIK = os.path.join(os.path.expanduser("~"), "Music")      # Titel analysieren: liegt der Titel schon hier?


def sag(text=""):
    with _druck:
        try:
            print(text, flush=True)
        except (OSError, ValueError):           # ohne Konsole (pythonw) gibt es nichts zu drucken
            pass
    for h in list(_hoerer):
        try:
            h(text)
        except Exception:
            pass


def lesen():
    try:
        with open(EINSTELLUNG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def merken(d):
    with open(EINSTELLUNG + ".neu", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(EINSTELLUNG + ".neu", EINSTELLUNG)


# ---- Zynthian im Heimnetz finden (seit Fassung 10) ------------------------------------------------------------
# Der Starter am Desktop kennt nur die zuletzt gemerkte Adresse. Bekommt der Zynthian im Heimnetz eine andere IP und
# geht „zynthian.local“ am PC nicht, fand ihn das Programm nicht – erst der Knopf in der Zentrale brachte die neue
# Adresse mit. Jetzt sucht der PC selbst: er fragt in seinem eigenen Heimnetz (x.x.x.1–254) jede Adresse kurz nach
# „/api/ping“ (antwortet ohne PIN, verrät nichts Geheimes). Gesucht wird nur in privaten Netzen.
SUCH_ZEIT = 0.7          # Sekunden je Adresse
SUCH_FAEDEN = 64


def _privat(ip):
    t = [int(x) for x in ip.split(".")]
    return t[0] == 10 or (t[0] == 192 and t[1] == 168) or (t[0] == 172 and 16 <= t[1] <= 31)


def eigene_netze():
    """Die /24-Netze dieses PCs (nur private), das wahrscheinlichste zuerst."""
    import socket
    ips = []
    try:
        s_ = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)       # schickt nichts – fragt nur, welche Karte ins Netz geht
        s_.connect(("192.168.0.1", 9))
        ips.append(s_.getsockname()[0])
        s_.close()
    except OSError:
        pass
    try:
        for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.append(a[4][0])
    except OSError:
        pass
    netze = []
    for ip in ips:
        try:
            if _privat(ip):
                n = ip.rsplit(".", 1)[0]
                if n not in netze:
                    netze.append(n)
        except ValueError:
            pass
    return netze


def ist_zynthian(adresse, zeit=SUCH_ZEIT):
    """Antwortet unter adresse eine Zynthian-Zentrale? → ihre bevorzugte Adresse („ip:port“) oder None"""
    try:
        with urllib.request.urlopen("http://" + adresse + "/api/ping", timeout=zeit) as r:
            d = json.loads(r.read(4096))
    except Exception:
        return None
    if not (isinstance(d, dict) and d.get("zynthian") and d.get("app") == "Zynthian-Zentrale"):
        return None
    return adresse


def zynthian_suchen(alt="", port=8091, stop=None):
    """Den Zynthian im Heimnetz suchen. → „ip:port“ oder None. Erst die alte Adresse und zynthian.local, dann das Netz."""
    import concurrent.futures as cf
    if alt and ":" in alt:
        try:
            port = int(alt.rsplit(":", 1)[1])
        except ValueError:
            pass
    for a in [alt, f"zynthian.local:{port}"]:
        if a and ist_zynthian(a, 2.0):
            return a
    for netz in eigene_netze():
        if stop is not None and stop.is_set():
            return None
        kandidaten = [f"{netz}.{i}:{port}" for i in range(1, 255)]
        if alt.startswith(netz + "."):                               # die alte IP zuerst
            kandidaten.sort(key=lambda k: k != alt)
        with cf.ThreadPoolExecutor(max_workers=SUCH_FAEDEN) as pool:
            for erg in pool.map(ist_zynthian, kandidaten):
                if erg:
                    return erg
    return None


def adresse_merken_fuer_starter(adresse):
    """Auch der Starter (starten.cmd) soll beim nächsten Mal die neue Adresse nehmen."""
    try:
        with open(os.path.join(ORDNER, "adresse.txt"), "w", encoding="ascii") as f:
            f.write(adresse + "\n")
    except (OSError, UnicodeEncodeError):
        pass


class _GrossBlock(urllib.request.HTTPHandler):
    """Hochladen in 1-MB-Blöcken statt 8 KB (http.client-Vorgabe) – weniger Leerlauf im WLAN."""

    def http_open(self, req):
        import http.client

        class Verb(http.client.HTTPConnection):
            def __init__(self, *a, **k):
                k["blocksize"] = 1 << 20
                super().__init__(*a, **k)
        return self.do_open(Verb, req)


_oeffner = urllib.request.build_opener(_GrossBlock)


class Zynthian:
    def __init__(self, adresse, pin=""):
        self.basis = "http://" + adresse.replace("http://", "").strip("/")
        self.pin = pin

    def _kopf(self, extra=None):
        k = {"X-Zynsimple-Pin": self.pin} if self.pin else {}
        k.update(extra or {})
        return k

    def _auf(self, req, zeit=60):
        try:
            return _oeffner.open(req, timeout=zeit)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise PinNoetig("Die Zentrale will eine PIN")
            try:
                grund = json.loads(e.read()).get("fehler", "")
            except Exception:
                grund = ""
            raise Fehler(grund or f"Der Zynthian antwortet mit Fehler {e.code}")
        except OSError as e:
            raise Fehler(f"Der Zynthian ist nicht erreichbar ({getattr(e, 'reason', e)})")

    def frage(self, pfad, daten=None):
        if pfad.startswith("/api/stems/pc/naechster") and starter_version():
            pfad += "&starter=" + urllib.parse.quote(starter_version())
        roh = None if daten is None else json.dumps(daten).encode()
        kopf = self._kopf({"Content-Type": "application/json"} if roh is not None else None)
        with self._auf(urllib.request.Request(self.basis + pfad, data=roh, headers=kopf)) as r:
            return json.loads(r.read())

    def holen(self, pfad, ziel, groesse=0):
        with self._auf(urllib.request.Request(self.basis + pfad, headers=self._kopf()), zeit=120) as r, open(ziel, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        if groesse and os.path.getsize(ziel) != groesse:
            raise Fehler("Die Datei kam unvollständig an")

    def schicken(self, pfad, datei):
        n = os.path.getsize(datei)
        with open(datei, "rb") as f:
            req = urllib.request.Request(self.basis + pfad, data=f, method="PUT",
                                         headers=self._kopf({"Content-Length": str(n), "Content-Type": "application/octet-stream"}))
            with self._auf(req, zeit=600) as r:
                return json.loads(r.read())


def geraet_waehlen():
    """Grafikkarte, wenn eine da ist – sonst der Prozessor (geht auch, dauert nur länger)."""
    import torch
    if torch.cuda.is_available():
        return "cuda", torch.cuda.get_device_name(0)
    return "cpu", platform.processor() or "Prozessor"


def _stems_cpu_flagge():
    """Die Analyse (zynanalyse) rechnet weniger Titel zugleich, solange hier am Prozessor getrennt wird."""
    try:
        import zynanalyse
        return getattr(zynanalyse, "STEMS_CPU", None)
    except Exception:
        return None


def trennen(quelle, ziel_ordner, geraet):
    """Einen Titel in vier Spuren zerlegen (immer nur einer zugleich). → Liste der vier WAV-Dateien"""
    with _gpu:
        flagge = _stems_cpu_flagge() if geraet != "cuda" else None
        if flagge is not None:
            flagge.set()
        try:
            return _trennen(quelle, ziel_ordner, geraet)
        finally:
            if flagge is not None:
                flagge.clear()


def _trennen(quelle, ziel_ordner, geraet):
    if PROBE:
        erg = []
        for s in SPUREN:
            with open(os.path.join(ziel_ordner, s + ".wav"), "wb") as f:
                f.write(b"RIFF" + s.encode() * 50)
            erg.append(os.path.join(ziel_ordner, s + ".wav"))
        return erg
    import imageio_ffmpeg
    import numpy as np
    import soundfile as sf
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    if "m" not in _modell:
        sag("Lade das Trenn-Modell (beim ersten Mal wird es heruntergeladen, etwa 80 MB) …")
        m = get_model("htdemucs")
        m.eval()
        _modell["m"] = m
    modell = _modell["m"]
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", quelle, "-f", "f32le", "-ac", "2",
                        "-ar", str(modell.samplerate), "-"], capture_output=True)
    if r.returncode != 0 or len(r.stdout) < 8:
        raise Fehler("Die Datei ließ sich nicht lesen: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["?"])[-1][:120])
    ton = torch.from_numpy(np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).T.copy())
    bezug = ton.mean(0)
    mitte, streuung = bezug.mean(), bezug.std()
    if float(streuung) < 1e-8:
        raise Fehler("Die Datei ist stumm")
    ton = (ton - mitte) / streuung
    with torch.no_grad():
        try:
            spuren = apply_model(modell, ton[None], device=geraet, shifts=1, split=True, overlap=0.25, progress=False)[0]
        except RuntimeError as e:
            if geraet == "cuda" and "out of memory" in str(e).lower():       # Grafikspeicher voll → dieser Titel am Prozessor
                torch.cuda.empty_cache()
                sag("  Grafikspeicher reicht für diesen Titel nicht – rechne ihn am Prozessor …")
                spuren = apply_model(modell, ton[None], device="cpu", shifts=1, split=True, overlap=0.25, progress=False)[0]
            else:
                raise
    spuren = (spuren * streuung + mitte).clamp(-1.0, 1.0).cpu().numpy()
    nach_name = dict(zip(modell.sources, spuren))
    erg = []
    for name in SPUREN:                                   # feste Reihenfolge: Schlagzeug, Bass, Melodie, Gesang
        if name not in nach_name:
            raise Fehler("Das Modell hat nicht alle vier Spuren geliefert")
        pfad = os.path.join(ziel_ordner, name + ".wav")
        sf.write(pfad, nach_name[name].T, modell.samplerate, subtype="PCM_16")
        erg.append(pfad)
    return erg


def original_kodieren(quelle, ordner):
    """Die Original-Spur schon nach AAC wandeln, solange der Titel noch auf die Grafikkarte wartet. → Pfad oder None"""
    if PROBE:
        return None
    import imageio_ffmpeg
    import stemdatei
    if not hasattr(stemdatei, "spur_kodieren"):
        return None
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    try:
        return stemdatei.spur_kodieren([imageio_ffmpeg.get_ffmpeg_exe()], quelle, os.path.join(ordner, "original.m4a"), **kw)
    except Exception:
        return None                                  # dann wandelt bauen_parallel es eben selbst


def stem_bauen(quelle, spuren, ziel, original_aac=None):
    """Aus Original und vier Spuren die Stem-Datei bauen – mit demselben Code wie der Zynthian (stemdatei.py)."""
    if PROBE:
        with open(ziel, "wb") as f:
            f.write(b"\x00\x00\x00\x18ftypM4A " + b"probe" * 40)
        return ziel
    import imageio_ffmpeg
    import stemdatei
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}       # kein aufblitzendes Fenster
    if hasattr(stemdatei, "bauen_parallel"):
        return stemdatei.bauen_parallel([imageio_ffmpeg.get_ffmpeg_exe()], quelle, spuren, ziel, original_aac=original_aac, **kw)
    return stemdatei.bauen([imageio_ffmpeg.get_ffmpeg_exe()], quelle, spuren, ziel, **kw)


class Werk:
    """Die drei Arbeiter und was sie einander zureichen."""

    def __init__(self, z, wer, geraet):
        self.z, self.wer, self.geraet = z, wer, geraet
        self.bereit = queue.Queue(maxsize=VORAUS)         # geladen, wartet auf die Grafikkarte
        self.raus = queue.Queue(maxsize=VORAUS)           # getrennt, wartet aufs Bauen
        self.senden = queue.Queue(maxsize=2)              # gebaut, wartet aufs Schicken
        self._vorab = concurrent.futures.ThreadPoolExecutor(max_workers=1)   # Original wandeln, während getrennt wird
        self.ende = threading.Event()
        self.gescheitert = set()
        self.meldung = ""                                 # Pause / nichts zu tun / Zynthian weg
        self.erreichbar = True
        self.erneuern = False
        self.fertig = 0
        self.unterwegs = 0                                # Titel, die geholt, aber noch nicht abgeliefert sind
        self.schloss = threading.Lock()
        self.halt = threading.Event()                     # gesetzt = keine neuen Titel vom Zynthian holen
        self.nach_lieferung = None                        # Fenster: fertige Stem-Datei auch am PC sichern
        self.still = False                                # Fenster: Pausen-Meldungen nicht ins Protokoll

    def zaehle(self, d):
        with self.schloss:
            self.unterwegs += d

    def abgeben(self, a, grund):
        self.gescheitert.add(a["auftrag"])
        sag(f"✕ {a['name']}: {grund}")
        try:
            self.z.frage("/api/stems/pc/abgeben", {"auftrag": a["auftrag"], "grund": str(grund)[:200]})
        except Fehler:
            pass

    def holer(self):
        """Titel im Voraus laden, damit die Grafikkarte nie auf das WLAN wartet."""
        gemeldet = 0.0
        while not self.ende.is_set():
            if self.halt.is_set():                         # „für den Zynthian rechnen“ aus: nicht melden → der Zynthian
                self.meldung = "Für den Zynthian rechnen ist aus"   # rechnet nach gut zwei Minuten wieder selbst
                self.ende.wait(2)
                continue
            try:
                if self.bereit.full() or self.erneuern:
                    if time.time() - gemeldet > 60:       # „ich bin noch da“ – sonst fängt der Zynthian selbst an zu rechnen
                        self.z.frage("/api/stems/pc/naechster?nur_melden=1&wer=" + urllib.parse.quote(self.wer))
                        gemeldet = time.time()
                    self.ende.wait(2)
                    continue
                a = self.z.frage("/api/stems/pc/naechster?wer=" + urllib.parse.quote(self.wer))
                gemeldet = time.time()
                self.erreichbar = True
            except Fehler as f:
                self.erreichbar = False
                self.meldung = f"{f} – ich versuche es weiter"
                self.ende.wait(10)
                continue
            if a.get("version") and a["version"] != VERSION:
                self.erneuern = True
                continue
            if not a.get("auftrag") or a["auftrag"] in self.gescheitert:
                self.meldung = ("Pause: " + a["pause"]) if a.get("pause") else \
                    "Nichts zu tun – ich warte auf neue Titel (in der Zentrale: Musik → „≋ Stems erzeugen“)"
                self.ende.wait(30 if not EINMAL else 0.5)
                continue
            self.meldung = ""
            ordner = os.path.join(ARBEIT, a["auftrag"])
            try:
                shutil.rmtree(ordner, ignore_errors=True)
                os.makedirs(ordner)
                quelle = os.path.join(ordner, "quelle" + os.path.splitext(a["name"])[1])
                t0 = time.time()
                self.z.holen("/api/stems/pc/quelle?auftrag=" + a["auftrag"], quelle, a.get("groesse", 0))
                a["_laden_s"] = time.time() - t0
                a["_vorab"] = self._vorab.submit(original_kodieren, quelle, ordner)
            except Exception as f:
                shutil.rmtree(ordner, ignore_errors=True)
                self.abgeben(a, f)
                continue
            self.zaehle(1)
            self.bereit.put((a, quelle, ordner))

    def bauer(self):
        """Stem-Datei bauen – läuft neben dem Trennen und dem Schicken her."""
        while True:
            stueck = self.raus.get()
            if stueck is None:
                self.senden.put(None)
                return
            a, quelle, ordner, spuren, t_trenn = stueck
            try:
                t0 = time.time()
                vorab = a.pop("_vorab", None)
                original = vorab.result() if vorab else None
                stem = stem_bauen(quelle, spuren, os.path.join(ordner, "stem.mp4"), original)
                for s in spuren:                         # die WAV-Spuren werden nicht mehr gebraucht
                    try:
                        os.remove(s)
                    except OSError:
                        pass
                self.senden.put((a, ordner, stem, t_trenn, time.time() - t0))
            except Exception as f:
                self.abgeben(a, f)
                shutil.rmtree(ordner, ignore_errors=True)
                self.zaehle(-1)
            finally:
                self.raus.task_done()

    def sender(self):
        """Fertige Stem-Datei am PC sichern und beim Zynthian abliefern."""
        while True:
            stueck = self.senden.get()
            if stueck is None:
                return
            a, ordner, stem, t_trenn, t_bau = stueck
            try:
                mb = os.path.getsize(stem) / 1e6
                if self.nach_lieferung:
                    try:
                        self.nach_lieferung(a, stem)
                    except Exception as f:
                        sag(f"  (am PC sichern ging nicht: {f})")
                t0 = time.time()
                self.z.schicken("/api/stems/pc/stem?auftrag=" + a["auftrag"], stem)
                t_send = max(0.01, time.time() - t0)
                self.fertig += 1
                laden = a.get("_laden_s")
                sag(f"✓ {a['name']} – getrennt {t_trenn:.0f} s · gebaut {t_bau:.0f} s · "
                    f"{mb:.0f} MB geschickt in {t_send:.0f} s ({mb / t_send:.1f} MB/s)"
                    + (f" · geholt in {laden:.0f} s" if laden is not None else ""))
            except Exception as f:
                self.abgeben(a, f)
            finally:
                shutil.rmtree(ordner, ignore_errors=True)
                self.zaehle(-1)

    def trennen_schleife(self):
        """Die Hauptarbeit: einen bereitliegenden Titel nach dem anderen auf der Grafikkarte zerlegen."""
        gezeigt = ""
        while True:
            try:
                a, quelle, ordner = self.bereit.get(timeout=1)
            except queue.Empty:
                if self.erneuern and self.unterwegs == 0:
                    sag("Es gibt eine neue Fassung dieses Programms – sie wird geholt …")
                    return 3
                if self.meldung and self.meldung != gezeigt and self.unterwegs == 0:
                    gezeigt = self.meldung
                    if not self.still:
                        sag(gezeigt)
                if EINMAL and self.unterwegs == 0 and (self.meldung or self.fertig or self.gescheitert):
                    return 0 if self.erreichbar else 1
                continue
            gezeigt = ""
            sag(f"♪ {a['name']}" + (f"   ({self.bereit.qsize()} weitere liegen schon bereit)" if self.bereit.qsize() else ""))
            t0 = time.time()
            try:
                spuren = trennen(quelle, ordner, self.geraet)
            except Exception as f:
                shutil.rmtree(ordner, ignore_errors=True)
                self.abgeben(a, f)
                self.zaehle(-1)
                continue
            self.raus.put((a, quelle, ordner, spuren, time.time() - t0))

    def lauf(self):
        shutil.rmtree(ARBEIT, ignore_errors=True)         # Reste eines abgebrochenen Laufs
        os.makedirs(ARBEIT, exist_ok=True)
        threading.Thread(target=self.holer, daemon=True).start()
        b_ = threading.Thread(target=self.bauer, daemon=True)
        b_.start()
        s_ = threading.Thread(target=self.sender, daemon=True)
        s_.start()
        try:
            return self.trennen_schleife()
        finally:
            self.ende.set()
            self.raus.put(None)
            b_.join(timeout=120)
            s_.join(timeout=120)
            self._vorab.shutdown(wait=False)
            shutil.rmtree(ARBEIT, ignore_errors=True)
            os.makedirs(ARBEIT, exist_ok=True)


def main():
    e = lesen()
    adresse = (sys.argv[1] if len(sys.argv) > 1 else "") or e.get("adresse", "")
    sag("Zynthian-Stems – der PC rechnet die Stems für den Zynthian")
    sag("=" * 62)
    geraet, geraet_name = ("cpu", "Probe") if PROBE else geraet_waehlen()
    sag(f"Gerechnet wird mit: {geraet_name}" + ("" if geraet == "cuda" or PROBE else "  (keine NVIDIA-Grafikkarte gefunden – es geht, dauert aber länger)"))
    wer = platform.node() or "PC"
    versuche = 0
    while True:                                           # erst die Verbindung klären (Adresse, PIN) – danach läuft alles von selbst
        if not adresse:
            adresse = input("Adresse des Zynthian (steht in der Zentrale, z. B. 192.168.1.50:8091): ").strip()
            continue
        z = Zynthian(adresse, e.get("pin", ""))
        try:
            z.frage("/api/stems/pc/naechster?nur_melden=1&wer=" + urllib.parse.quote(wer))
            break
        except PinNoetig:
            e["pin"] = input("PIN der Zentrale: ").strip()
            merken(e)
        except Fehler as f:
            versuche += 1
            if versuche == 1:
                sag(f"{f} – suche den Zynthian im Heimnetz …")
                gefunden = zynthian_suchen(adresse)
                if gefunden and gefunden != adresse:
                    adresse = gefunden
                    adresse_merken_fuer_starter(adresse)
                    sag(f"Gefunden: {adresse}")
                    continue
            if versuche == 2 and e.get("adresse") and e["adresse"] != adresse:
                adresse = e["adresse"]                    # der Starter kennt nur die alte Adresse → die zuletzt gemerkte nehmen
                continue
            sag(f"{f} (Adresse: {adresse})")
            if EINMAL:
                return 1
            neu = input("Andere Adresse eingeben – oder nur Eingabe drücken, um es noch einmal zu versuchen: ").strip()
            adresse = neu or adresse
    if e.get("adresse") != adresse:
        e["adresse"] = adresse
        merken(e)
    sag(f"Verbunden mit dem Zynthian ({adresse}). Dieses Fenster einfach offen lassen.")
    sag()
    werk = Werk(z, wer, geraet)
    an = analyse_starten(z, wer, e.get("musik_pc"))
    if an is not None:
        threading.Thread(target=lambda: setattr(werk, "erneuern", an.lauf() == 3 or werk.erneuern), daemon=True).start()
    return werk.lauf()


def analyse_starten(z, wer, musik=None, still=False):
    """„Titel analysieren“ (zynanalyse.py) – fehlt das Modul (alter Starter), läuft alles andere trotzdem."""
    try:
        import zynanalyse
    except Exception as f:
        sag(f"(Titel analysieren geht noch nicht: {f})")
        return None
    return zynanalyse.Analyse(z, wer, musik=musik or None, sag=sag)


# =============================================================================================================
# Stems am PC: sichern, zurückspielen, eigene Musik umwandeln
# =============================================================================================================
def stem_name(quelle_name):
    """So heißt die Stem-Datei zu einem Titel – genau wie auf dem Zynthian."""
    return os.path.splitext(os.path.basename(quelle_name))[0] + ".stem.mp4"


PFAD_MAX = 240          # Windows: ganze Pfade bleiben unter 260 Zeichen
UNSORTIERT = stemdatei.UNSORTIERT


def pc_ziel(ordner, unterordner, name):
    """Platz einer Stem-Datei am PC: <ordner>/<Unterordner des Originals>/<Name> – Windows-taugliche Namen, ohne „..“,
    Pfadlänge begrenzt (zu lang: die tiefsten Ordner fallen weg, zuletzt wird der Name gekürzt)."""
    try:
        teile = [t for t in stemdatei.unterordner_sauber(unterordner).split("/") if t]
    except stemdatei.PfadFehler:
        teile = [UNSORTIERT]
    n = stemdatei.name_sauber(os.path.basename(str(name).replace("\\", "/")), 120)
    while teile and len(os.path.join(ordner, *teile, n)) > PFAD_MAX:
        teile.pop()
    p = os.path.join(ordner, *teile, n)
    if len(p) > PFAD_MAX:
        p = os.path.join(ordner, stemdatei.name_sauber(n, max(16, PFAD_MAX - len(ordner) - 1)))
    return p


def _lokale_stems(ordner):
    """Alle Stem-Dateien unter dem Ordner → [(pfad, relativer Pfad mit „/“)]"""
    out = []
    for wurzel, unter, namen in os.walk(ordner):
        unter[:] = sorted(u for u in unter if not u.startswith("."))
        for f in sorted(namen, key=str.lower):
            if f.lower().endswith(".stem.mp4") and not f.startswith("."):
                p = os.path.join(wurzel, f)
                out.append((p, os.path.relpath(p, ordner).replace(os.sep, "/")))
    return out


def _frei(p):
    if not os.path.exists(p):
        return p
    b, e = p[:-len(".stem.mp4")], ".stem.mp4"
    for i in range(2, 1000):
        q = f"{b} ({i}){e}"
        if not os.path.exists(q):
            return q
    raise Fehler("kein freier Name")


def pc_sortieren(z, ordner):
    """Früher flach gesicherte Stems in die Ordner der Songs auf dem Zynthian legen. Der Zynthian sagt, wohin jede
    gehört (wo sie bei ihm liegt, sonst wo ihr Original liegt). Nichts wird gelöscht; was er nicht kennt, kommt nach
    „_unsortiert“. → (sortiert, unsortiert)"""
    flach = []
    for o in (ordner, os.path.join(ordner, UNSORTIERT)):
        try:
            flach += [os.path.join(o, f) for f in sorted(os.listdir(o))
                      if f.lower().endswith(".stem.mp4") and not f.startswith(".") and os.path.isfile(os.path.join(o, f))]
        except OSError:
            pass
    if not flach:
        return 0, 0
    wohin = z.frage("/api/stems/pc/ordner", {"namen": sorted({os.path.basename(p) for p in flach})}).get("ordner") or {}
    sortiert = unsortiert = 0
    for p in flach:
        rel = wohin.get(os.path.basename(p))
        im_unsortiert = os.path.dirname(p) != ordner
        if rel is None:
            if im_unsortiert:
                continue
            ziel = _frei(os.path.join(ordner, UNSORTIERT, os.path.basename(p)))
        else:
            ziel = pc_ziel(ordner, rel, os.path.basename(p))
            if os.path.abspath(ziel) == os.path.abspath(p):
                continue
            if os.path.exists(ziel):                          # dort liegt sie schon (z. B. frisch gesichert)
                if im_unsortiert:
                    continue
                ziel, rel = _frei(os.path.join(ordner, UNSORTIERT, os.path.basename(p))), None
        try:
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            os.replace(p, ziel)
        except OSError as f:
            sag(f"✕ {os.path.basename(p)}: {f}")
            continue
        if rel is None:
            unsortiert += 1
        else:
            sortiert += 1
    return sortiert, unsortiert


def sichern_alle(z, ordner, stop, melde):
    """Alle Stem-Dateien des Zynthian in den Ordner holen, die dort noch fehlen – in dieselben Unterordner wie auf dem
    Zynthian. → (neu, gesamt)"""
    liste = z.frage("/api/stems/pc/liste")["stems"]
    os.makedirs(ordner, exist_ok=True)
    neu = 0
    for i, s in enumerate(liste, 1):
        if stop.is_set():
            break
        rel = s.get("pfad") or s["name"]
        ziel = pc_ziel(ordner, s.get("ordner", ""), s["name"])
        if os.path.exists(ziel) and os.path.getsize(ziel) == s["groesse"]:
            continue
        flach = os.path.join(ordner, s["name"])               # noch vom alten, flachen Sichern da → nur verschieben
        if flach != ziel and os.path.isfile(flach) and os.path.getsize(flach) == s["groesse"] and not os.path.exists(ziel):
            try:
                os.makedirs(os.path.dirname(ziel), exist_ok=True)
                os.replace(flach, ziel)
                continue
            except OSError:
                pass
        melde(i, len(liste), rel)
        try:
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            z.holen("/api/stems/pc/datei?name=" + urllib.parse.quote(rel), ziel + ".teil", s["groesse"])
            os.replace(ziel + ".teil", ziel)
            neu += 1
        except (Fehler, OSError) as f:
            sag(f"✕ {rel}: {f}")
            try:
                os.remove(ziel + ".teil")
            except OSError:
                pass
    return neu, len(liste)


def zurueckspielen(z, ordner, stop, melde):
    """Stem-Dateien aus dem Ordner (mit Unterordnern) zum Zynthian schicken, die er nicht (mehr) hat – samt Unterordner,
    damit sie dort wieder bei ihren Songs liegen. → (geschickt, fehlten)"""
    da = {s["name"].lower() for s in z.frage("/api/stems/pc/liste")["stems"]}
    lokal = [(p, rel) for p, rel in _lokale_stems(ordner) if os.path.basename(p).lower() not in da]
    n = 0
    for i, (p, rel) in enumerate(lokal, 1):
        if stop.is_set():
            break
        melde(i, len(lokal), rel)
        if rel.split("/")[0] == UNSORTIERT:
            rel = os.path.basename(p)                     # der Zynthian sucht selbst den passenden Ordner
        try:
            z.schicken("/api/stems/pc/zurueck?name=" + urllib.parse.quote(rel), p)
            n += 1
        except Fehler as e:
            sag(f"✕ {rel}: {e}")
            if "fast voll" in str(e):
                break
    return n, len(lokal)


SICHERUNG_BEHALTEN = 30
SICHERUNG_ALLE_S = 20 * 3600          # „einmal am Tag“: fällig, wenn die letzte älter als 20 Stunden ist


def _sicherungen(ordner):
    try:
        return sorted((os.path.join(ordner, f) for f in os.listdir(ordner)
                       if f.startswith("zynthian-sicherung-") and f.endswith(".zip")), key=os.path.getmtime)
    except OSError:
        return []


def sicherung_letzte(ordner):
    """→ (Zeitpunkt, Name) der neuesten Sicherung am PC oder (0, "")"""
    s_ = _sicherungen(ordner)
    return (os.path.getmtime(s_[-1]), os.path.basename(s_[-1])) if s_ else (0, "")


def sicherung_faellig(ordner, jetzt=None):
    return (jetzt or time.time()) - sicherung_letzte(ordner)[0] > SICHERUNG_ALLE_S


def sicherung_holen(z, ordner, behalten=SICHERUNG_BEHALTEN):
    """Eine frische Sicherung vom Zynthian holen, prüfen und ablegen; ältere über „behalten“ hinaus wegräumen."""
    import zipfile
    os.makedirs(ordner, exist_ok=True)
    name = time.strftime("zynthian-sicherung-%Y-%m-%d_%H%M.zip")
    ziel = os.path.join(ordner, name)
    try:
        z.holen("/api/sicherung/neu", ziel + ".teil")
        with zipfile.ZipFile(ziel + ".teil") as zf:
            if zf.testzip() is not None or "SICHERUNG.txt" not in zf.namelist():
                raise Fehler("Die Sicherung kam beschädigt an")
            n = len(zf.namelist()) - 1
        os.replace(ziel + ".teil", ziel)
    except zipfile.BadZipFile:
        raise Fehler("Die Sicherung kam beschädigt an")
    finally:
        if os.path.exists(ziel + ".teil"):
            os.remove(ziel + ".teil")
    for alt in _sicherungen(ordner)[:-behalten]:
        try:
            os.remove(alt)
        except OSError:
            pass
    return name, os.path.getsize(ziel), n


def sicherung_zurueck(z, datei):
    """Eine Sicherung zum Zynthian zurückspielen. Der Zynthian legt vorher selbst eine „vor-…“-Sicherung an
    (in der Zentrale unter „Sichern“) – so lässt sich das rückgängig machen."""
    return z.schicken("/api/sicherung/hoch", datei).get("text", "zurückgespielt")


def eigene_sammeln(dateien=(), ordner=None):
    """Ausgewählte Dateien und/oder einen Ordner (mit Unterordnern) → [(pfad, relativer Name)]"""
    out = []
    for d in dateien:
        if d.lower().endswith(ENDUNGEN) and not d.lower().endswith(".stem.mp4"):
            out.append((d, os.path.basename(d)))
    if ordner:
        for wurzel, unter, namen in os.walk(ordner):
            unter[:] = sorted(u for u in unter if not u.startswith("."))
            for f in sorted(namen):
                if f.lower().endswith(ENDUNGEN) and not f.lower().endswith(".stem.mp4"):
                    p = os.path.join(wurzel, f)
                    out.append((p, os.path.relpath(p, ordner)))
    return out


def eigene_ziel(pfad, rel, ablage, daneben):
    if daneben:
        return os.path.join(os.path.dirname(pfad), stem_name(pfad))
    return os.path.join(ablage, "Eigene Musik", os.path.dirname(rel), stem_name(pfad))


def eigene_umwandeln(eintraege, ablage, daneben, geraet, stop, melde, zynthian=None):
    """Eigene Musik in Stems umwandeln. Schon vorhandene werden übersprungen. → (fertig, übersprungen, gescheitert)"""
    fertig = uebersprungen = gescheitert = 0
    os.makedirs(ARBEIT, exist_ok=True)
    for i, (pfad, rel) in enumerate(eintraege, 1):
        if stop.is_set():
            break
        ziel = eigene_ziel(pfad, rel, ablage, daneben)
        if os.path.exists(ziel):
            uebersprungen += 1
            continue
        melde(i, len(eintraege), rel)
        tmp = tempfile.mkdtemp(dir=ARBEIT, prefix="eigen-")
        t0 = time.time()
        try:
            spuren = trennen(pfad, tmp, geraet)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            stem_bauen(pfad, spuren, ziel + ".teil")
            os.replace(ziel + ".teil", ziel)
            fertig += 1
            sag(f"✓ {rel} – {time.time() - t0:.0f} s")
            if zynthian is not None:
                try:
                    zynthian.schicken("/api/stems/pc/zurueck?name=" + urllib.parse.quote(os.path.basename(ziel)), ziel)
                except Fehler as e:
                    sag(f"  (zum Zynthian ging nicht: {e})")
        except Exception as e:
            gescheitert += 1
            sag(f"✕ {rel}: {e}")
            try:
                os.remove(ziel + ".teil")
            except OSError:
                pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return fertig, uebersprungen, gescheitert


# =============================================================================================================
# Fenster
# =============================================================================================================
FARBEN = {"bg": "#0b0908", "karte": "#181310", "karte2": "#221b15", "linie": "#3a2e24", "text": "#f3e9d8",
          "text2": "#a69a8a", "gold": "#e8b04a", "gold2": "#ffd98a", "gruen": "#3dd68c", "rot": "#e5484d"}


def fenster(adresse="", hintergrund=False):
    import queue as _q
    import tkinter as tk
    from tkinter import filedialog, simpledialog, ttk

    e = lesen()
    e.setdefault("ablage", STANDARD_ABLAGE)
    e.setdefault("zynthian_rechnen", True)
    e.setdefault("sichern", True)
    e.setdefault("daneben", False)
    e.setdefault("an_zynthian", False)
    e.setdefault("auto_sicherung", True)
    e.setdefault("analysieren", True)
    e.setdefault("musik_pc", STANDARD_MUSIK)
    adresse = adresse or e.get("adresse", "")
    F = FARBEN
    post = _q.Queue()                                   # alles, was Fäden dem Fenster mitteilen wollen
    if einzig(lambda: post.put(("zeigen", None))) is None:
        print("Zynthian-Stems läuft schon – das offene Fenster wird nach vorn geholt.")
        return 0
    root = tk.Tk()
    root.title(f"Zynthian-Stems {VERSION}")
    root.configure(bg=F["bg"])
    root.geometry("880x980")
    root.minsize(720, 640)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=F["bg"], foreground=F["text"], fieldbackground=F["karte2"], bordercolor=F["linie"],
                 lightcolor=F["linie"], darkcolor=F["linie"], troughcolor=F["karte2"], focuscolor=F["gold"],
                 selectbackground=F["gold"], selectforeground=F["bg"], font=("Segoe UI", 10))
    st.configure("Karte.TFrame", background=F["karte"])
    st.configure("Karte.TLabel", background=F["karte"], foreground=F["text"])
    st.configure("Klein.TLabel", background=F["karte"], foreground=F["text2"], font=("Segoe UI", 9))
    st.configure("Titel.TLabel", background=F["karte"], foreground=F["gold"], font=("Segoe UI", 12, "bold"))
    st.configure("Kopf.TLabel", background=F["bg"], foreground=F["gold"], font=("Segoe UI", 16, "bold"))
    st.configure("Unter.TLabel", background=F["bg"], foreground=F["text2"])
    st.configure("TButton", background=F["karte2"], foreground=F["text"], padding=(10, 5))
    st.map("TButton", background=[("active", F["linie"]), ("disabled", F["karte"])], foreground=[("disabled", F["text2"])])
    st.configure("Haupt.TButton", background=F["gold"], foreground=F["bg"], font=("Segoe UI", 10, "bold"))
    st.map("Haupt.TButton", background=[("active", F["gold2"]), ("disabled", F["linie"])])
    st.configure("TCheckbutton", background=F["karte"], foreground=F["text"])
    st.map("TCheckbutton", background=[("active", F["karte"])], indicatorcolor=[("selected", F["gold"]), ("!selected", F["karte2"])])
    st.configure("TEntry", fieldbackground=F["karte2"], foreground=F["text"], insertcolor=F["gold"])
    st.configure("Horizontal.TProgressbar", background=F["gold"], troughcolor=F["karte2"], bordercolor=F["linie"])

    _hoerer.append(lambda t: post.put(("log", t)))
    zustand = {"z": None, "werk": None, "werk_faden": None, "aufgabe": None, "stop": threading.Event(), "auswahl": [],
               "ende": None, "analyse": None}
    geraet, geraet_name = ("cpu", "Probe") if PROBE else geraet_waehlen()

    def karte(titel, unter=None):
        f = ttk.Frame(root, style="Karte.TFrame", padding=12)
        f.pack(fill="x", padx=14, pady=(0, 10))
        ttk.Label(f, text=titel, style="Titel.TLabel").pack(anchor="w")
        if unter:
            ttk.Label(f, text=unter, style="Klein.TLabel", wraplength=780, justify="left").pack(anchor="w", pady=(2, 6))
        return f

    kopf = ttk.Frame(root, padding=(14, 12, 14, 8))
    kopf.pack(fill="x")
    ttk.Label(kopf, text="Zynthian-Stems", style="Kopf.TLabel").pack(side="left")
    ttk.Label(kopf, text=f"  Version {VERSION} · gerechnet wird mit: {geraet_name}" +
              ("" if geraet == "cuda" or PROBE else " (keine NVIDIA-Karte – dauert länger)"), style="Unter.TLabel").pack(side="left")

    # ---- Zynthian
    k1 = karte("Zynthian", "Holt Titel aus der Stems-Warteschlange des Zynthian, rechnet sie hier und schickt die fertige "
                           "Stem-Datei zurück. Solange das läuft, rechnet der Zynthian nicht selbst.")
    r = ttk.Frame(k1, style="Karte.TFrame")
    r.pack(fill="x")
    ttk.Label(r, text="Adresse", style="Karte.TLabel").pack(side="left")
    adr_var = tk.StringVar(value=adresse)
    ttk.Entry(r, textvariable=adr_var, width=28).pack(side="left", padx=8)
    knopf_verb = ttk.Button(r, text="Verbinden")
    knopf_verb.pack(side="left")
    z_stand = ttk.Label(r, text="", style="Klein.TLabel")
    z_stand.pack(side="left", padx=10)
    v_rechnen = tk.BooleanVar(value=e["zynthian_rechnen"])
    v_sichern = tk.BooleanVar(value=e["sichern"])
    ttk.Checkbutton(k1, text="Stems für den Zynthian rechnen", variable=v_rechnen).pack(anchor="w", pady=(8, 0))
    ttk.Checkbutton(k1, text="Jede fertige Stem-Datei auch hier am PC sichern (Backup – muss nie neu gerechnet werden)",
                    variable=v_sichern).pack(anchor="w")
    r = ttk.Frame(k1, style="Karte.TFrame")
    r.pack(fill="x", pady=(8, 0))
    knopf_hol = ttk.Button(r, text="⇩ Alle Stems vom Zynthian sichern")
    knopf_hol.pack(side="left")
    knopf_zur = ttk.Button(r, text="⇧ Gesicherte Stems zum Zynthian zurückspielen")
    knopf_zur.pack(side="left", padx=8)

    # ---- Titel analysieren (zynanalyse.py)
    k5 = karte("Titel analysieren (Tempo, Beatgrid, Tonart, Lautheit)",
               "Rechnet für das DJ-Pult, was sonst der Zynthian Titel für Titel macht – hier mit mehreren Kernen zugleich, "
               "auf genau demselben Weg. Titel, die schon im Musikordner am PC liegen, werden nicht übers WLAN geladen; "
               "geladene werden nach dem Rechnen gleich wieder gelöscht. Läuft neben den Stems.")
    v_analyse = tk.BooleanVar(value=e["analysieren"])
    ttk.Checkbutton(k5, text="Titel für den Zynthian analysieren", variable=v_analyse).pack(anchor="w")
    r = ttk.Frame(k5, style="Karte.TFrame")
    r.pack(fill="x", pady=(6, 0))
    ttk.Label(r, text="Musik am PC:", style="Karte.TLabel").pack(side="left")
    musik_lbl = ttk.Label(r, text=e["musik_pc"], style="Klein.TLabel")
    musik_lbl.pack(side="left", padx=6)
    knopf_musik = ttk.Button(r, text="Ändern …")
    knopf_musik.pack(side="right")
    an_balken = ttk.Progressbar(k5, mode="determinate", maximum=100)
    an_balken.pack(fill="x", pady=(8, 2))
    an_lbl = ttk.Label(k5, text="startet nach dem Verbinden", style="Klein.TLabel")
    an_lbl.pack(anchor="w")
    hh_lbl = ttk.Label(k5, text="", style="Klein.TLabel")      # Taschen-DJ (Handheld) im WLAN
    hh_lbl.pack(anchor="w")

    # ---- Eigene Musik
    k2 = karte("Eigene Musik in Stems umwandeln", "Dateien oder einen ganzen Ordner (mit Unterordnern) von der Festplatte "
                                                 "auswählen. Schon umgewandelte werden übersprungen.")
    r = ttk.Frame(k2, style="Karte.TFrame")
    r.pack(fill="x")
    knopf_dat = ttk.Button(r, text="Dateien wählen …")
    knopf_dat.pack(side="left")
    knopf_ord = ttk.Button(r, text="Ordner wählen …")
    knopf_ord.pack(side="left", padx=8)
    auswahl_lbl = ttk.Label(r, text="noch nichts ausgewählt", style="Klein.TLabel")
    auswahl_lbl.pack(side="left", padx=6)
    v_daneben = tk.BooleanVar(value=e["daneben"])
    v_anz = tk.BooleanVar(value=e["an_zynthian"])
    ttk.Checkbutton(k2, text="Stem-Dateien neben die Originale legen (sonst in den Ablage-Ordner unten)",
                    variable=v_daneben).pack(anchor="w", pady=(8, 0))
    ttk.Checkbutton(k2, text="Auch auf den Zynthian schicken (braucht dort Platz: etwa 10 MB je Minute Musik)",
                    variable=v_anz).pack(anchor="w")
    knopf_los = ttk.Button(k2, text="▶ Umwandeln", style="Haupt.TButton", state="disabled")
    knopf_los.pack(anchor="w", pady=(8, 0))

    # ---- Sicherung der DJ-Bibliothek
    k4 = karte("Sicherung des Zynthian", "Einstellungen, DJ-Bibliothek (Cues, Tempo, Tonart, Sterne), Playlists, Kisten, "
                                          "Tekk-Projekte – die Arbeit, die man nicht neu laden kann. Die letzten 30 bleiben.")
    v_auto = tk.BooleanVar(value=e["auto_sicherung"])
    ttk.Checkbutton(k4, text="Einmal am Tag von selbst sichern, solange dieses Programm läuft", variable=v_auto).pack(anchor="w")
    v_mitwin = tk.BooleanVar(value=autostart_an())
    if os.name == "nt" and os.path.isfile(os.path.join(ORDNER, "starten.cmd")):
        ttk.Checkbutton(k4, text="Mit Windows starten – unauffällig unten in der Taskleiste; Stems, Analyse und die "
                                 "tägliche Sicherung laufen dann von selbst, sobald der Zynthian im WLAN ist",
                        variable=v_mitwin).pack(anchor="w")
    r = ttk.Frame(k4, style="Karte.TFrame")
    r.pack(fill="x", pady=(8, 0))
    knopf_sich = ttk.Button(r, text="Jetzt sichern")
    knopf_sich.pack(side="left")
    knopf_szur = ttk.Button(r, text="Sicherung zurückspielen …")
    knopf_szur.pack(side="left", padx=8)
    sich_lbl = ttk.Label(r, text="", style="Klein.TLabel")
    sich_lbl.pack(side="left", padx=6)

    # ---- Ablage
    k3 = karte("Ablage am PC")
    r = ttk.Frame(k3, style="Karte.TFrame")
    r.pack(fill="x")
    abl_lbl = ttk.Label(r, text=e["ablage"], style="Karte.TLabel")
    abl_lbl.pack(side="left")
    knopf_abl = ttk.Button(r, text="Ändern …")
    knopf_abl.pack(side="right")
    knopf_auf = ttk.Button(r, text="Öffnen")
    knopf_auf.pack(side="right", padx=8)

    # ---- Fortschritt und Protokoll
    unten = ttk.Frame(root, padding=(14, 0, 14, 12))
    unten.pack(fill="both", expand=True)
    r = ttk.Frame(unten)
    r.pack(fill="x")
    akt_lbl = ttk.Label(r, text="", style="Unter.TLabel")
    akt_lbl.pack(side="left")
    knopf_stop = ttk.Button(r, text="■ Anhalten", state="disabled")
    knopf_stop.pack(side="right")
    balken = ttk.Progressbar(unten, mode="determinate", maximum=100)
    balken.pack(fill="x", pady=6)
    log = tk.Text(unten, height=10, bg=F["karte"], fg=F["text"], insertbackground=F["gold"], relief="flat",
                  selectbackground=F["gold"], selectforeground=F["bg"], wrap="word", font=("Consolas", 9))
    log.pack(fill="both", expand=True)
    log.configure(state="disabled")

    def merken_alles():
        e.update(adresse=adr_var.get().strip(), zynthian_rechnen=v_rechnen.get(), sichern=v_sichern.get(),
                 daneben=v_daneben.get(), an_zynthian=v_anz.get(), auto_sicherung=v_auto.get(), analysieren=v_analyse.get())
        try:
            merken(e)
        except OSError:
            pass

    def zynthian_ordner():
        return os.path.join(e["ablage"], "Vom Zynthian")

    def sicherungs_ordner():
        return os.path.join(e["ablage"], "Sicherungen")

    def zeige_sicherung():
        t, n = sicherung_letzte(sicherungs_ordner())
        sich_lbl.configure(text=("letzte: " + time.strftime("%d.%m.%Y %H:%M", time.localtime(t))) if t else "noch keine Sicherung am PC")

    def sichern_jetzt():
        z = brauche_zynthian()
        if z:
            aufgabe("Sicherung holen", lambda stop, melde: "🛟 Gesichert: {} ({:.1f} MB, {} Dateien)".format(
                *(lambda r_: (r_[0], r_[1] / 1e6, r_[2]))(sicherung_holen(z, sicherungs_ordner()))))

    def sicherung_zurueckspielen():
        z = brauche_zynthian()
        if not z:
            return
        d = filedialog.askopenfilename(title="Welche Sicherung zurückspielen?", initialdir=sicherungs_ordner(),
                                       filetypes=[("Sicherung", "*.zip")])
        if d:
            aufgabe("Sicherung zurückspielen", lambda stop, melde: "↩ " + sicherung_zurueck(z, d) +
                    " · rückgängig: Zentrale → Sichern → die „vor-…“-Sicherung")

    def sichern_hier(a, stem):
        if v_sichern.get():
            ziel = pc_ziel(zynthian_ordner(), a.get("unterordner", ""), stem_name(a["name"]))
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            shutil.copyfile(stem, ziel + ".teil")
            os.replace(ziel + ".teil", ziel)

    def verbinden():
        merken_alles()
        adr = adr_var.get().strip()
        if not adr:
            z_stand.configure(text="Adresse eintragen (steht in der Zentrale)")
            return

        if zustand.get("verb_halt"):                       # ein früherer Versuch sucht vielleicht noch – der hört auf
            zustand["verb_halt"].set()
        halt = zustand["verb_halt"] = threading.Event()

        def versuch(a):
            z = Zynthian(a, e.get("pin", ""))
            z.frage("/api/stems/pc/naechster?nur_melden=1&wer=" + urllib.parse.quote(platform.node() or "PC"))
            return z

        def lauf():
            a = adr
            runde = 0
            while not halt.is_set():
                try:
                    z = versuch(a)
                    if a != adr:
                        post.put(("neue_adresse", a))
                    post.put(("verbunden", z))
                    return
                except PinNoetig:
                    post.put(("pin", None))
                    return
                except Fehler as f:
                    post.put(("zstand", f"{f} – suche den Zynthian im Heimnetz …"))
                gefunden = zynthian_suchen(a, stop=halt)
                if gefunden and gefunden != a:
                    a = gefunden
                    continue
                runde += 1                                  # Zynthian (noch) aus? Leise weiter versuchen
                post.put(("zstand", "Zynthian nicht gefunden – an? Im selben Heimnetz? Ich suche weiter …"))
                halt.wait(min(60, 10 * runde))
        z_stand.configure(text="verbinde …")
        threading.Thread(target=lauf, daemon=True).start()

    def sortieren_beim_start(z):
        """Einmal je Programmstart: früher flach gesicherte Stems in die Ordner der Songs legen."""
        if zustand.get("sortiert"):
            return
        zustand["sortiert"] = True

        def lauf():
            try:
                n, u = pc_sortieren(z, zynthian_ordner())
            except Exception as f:
                if not isinstance(f, PinNoetig):
                    sag(f"(Stems in Ordner sortieren ging noch nicht: {f})")
                return
            if n or u:
                sag(f"⇅ {n} Stems in Ordner sortiert" + (f" · {u} ohne passenden Song in „{UNSORTIERT}“" if u else ""))
        threading.Thread(target=lauf, daemon=True).start()

    def werk_starten(z):
        if zustand["werk"] is not None:
            zustand["werk"].halt.set()                  # die alte Verbindung ruhen lassen
        w = Werk(z, platform.node() or "PC", geraet)
        w.nach_lieferung = sichern_hier
        w.still = True
        if not v_rechnen.get():
            w.halt.set()

        def lauf():
            rc = w.lauf()
            post.put(("werk_ende", rc))
        zustand["werk"] = w
        zustand["werk_faden"] = threading.Thread(target=lauf, daemon=True)
        zustand["werk_faden"].start()

    def analyse_neu(z):
        alt = zustand["analyse"]
        if alt is not None:
            alt.halt.set()
            alt.ende.set()
        a = analyse_starten(z, platform.node() or "PC", e["musik_pc"])
        zustand["analyse"] = a
        if a is None:
            an_lbl.configure(text="noch nicht möglich – Zynthian-Stems einmal neu starten")
            return
        if not v_analyse.get():
            a.halt.set()

        def lauf():
            post.put(("analyse_ende", a.lauf()))
        threading.Thread(target=lauf, daemon=True).start()
        handheld_starten()

    def handheld_starten():
        """Taschen-DJ (Anbernic) im WLAN suchen und seine Titel mitrechnen – läuft einmal, neben dem Zynthian."""
        if zustand.get("handheld") is not None:
            return
        try:
            import zynanalyse
            h = zynanalyse.Handheld(platform.node() or "PC", e["musik_pc"], sag=sag)
        except Exception as f:                       # alte zynanalyse.py: ohne Taschen-DJ weiter
            sag(f"(Taschen-DJ geht noch nicht: {f})")
            return
        if not v_analyse.get():
            h.halt.set()
        zustand["handheld"] = h
        threading.Thread(target=h.lauf, daemon=True).start()

    def analyse_umschalten(*_):
        merken_alles()
        a = zustand["analyse"]
        if a is not None:
            (a.halt.clear if v_analyse.get() else a.halt.set)()
        h = zustand.get("handheld")
        if h is not None:
            (h.halt.clear if v_analyse.get() else h.halt.set)()

    def musik_aendern():
        d = filedialog.askdirectory(title="Wo liegt deine Musik am PC?", initialdir=e["musik_pc"])
        if d:
            e["musik_pc"] = d
            musik_lbl.configure(text=d)
            merken_alles()
            a = zustand["analyse"]
            if a is not None:
                a.musik, a._index_t = d, 0.0

    def aufgabe(name, fn):
        """Eine Arbeit im Hintergrund (Sichern, Zurückspielen, Umwandeln) – immer nur eine zugleich."""
        if zustand["aufgabe"] is not None and zustand["aufgabe"].is_alive():
            return
        zustand["stop"] = threading.Event()
        stop = zustand["stop"]

        def melde(i, n, was):
            post.put(("fortschritt", (i, n, was)))

        def lauf():
            try:
                post.put(("ergebnis", fn(stop, melde)))
            except PinNoetig:
                post.put(("pin", None))
            except Exception as f:
                post.put(("ergebnis", f"✕ {name}: {f}"))
        zustand["aufgabe"] = threading.Thread(target=lauf, daemon=True)
        zustand["aufgabe"].start()
        knopf_stop.configure(state="normal")
        for k in (knopf_hol, knopf_zur, knopf_los, knopf_dat, knopf_ord, knopf_sich, knopf_szur):
            k.configure(state="disabled")
        akt_lbl.configure(text=name + " …")

    def brauche_zynthian():
        if zustand["z"] is None:
            sag("Erst mit dem Zynthian verbinden (Adresse oben, „Verbinden“).")
            return None
        return zustand["z"]

    def holen():
        z = brauche_zynthian()
        if z:
            aufgabe("Stems vom Zynthian sichern", lambda stop, melde: "⇩ {} neu gesichert · {} Stems hat der Zynthian".format(
                *sichern_alle(z, zynthian_ordner(), stop, melde)))

    def zurueck():
        z = brauche_zynthian()
        if z:
            aufgabe("Stems zurückspielen", lambda stop, melde: "⇧ {} zum Zynthian geschickt (von {}, die ihm fehlten)".format(
                *zurueckspielen(z, zynthian_ordner(), stop, melde)))

    def waehle_dateien():
        d = filedialog.askopenfilenames(title="Musik auswählen", filetypes=[("Musik", " ".join("*" + x for x in ENDUNGEN)),
                                                                           ("Alle Dateien", "*.*")])
        if d:
            zustand["auswahl"] = eigene_sammeln(dateien=list(d))
            zeige_auswahl()

    def waehle_ordner():
        d = filedialog.askdirectory(title="Ordner mit Musik auswählen", mustexist=True)
        if d:
            zustand["auswahl"] = eigene_sammeln(ordner=d)
            zeige_auswahl()

    def zeige_auswahl():
        a = zustand["auswahl"]
        offen = sum(1 for p, rel in a if not os.path.exists(eigene_ziel(p, rel, e["ablage"], v_daneben.get())))
        auswahl_lbl.configure(text=f"{len(a)} Titel ausgewählt · {offen} noch ohne Stems" if a else "keine Musik gefunden")
        knopf_los.configure(state="normal" if offen else "disabled")

    def umwandeln():
        merken_alles()
        a = list(zustand["auswahl"])
        z = zustand["z"] if v_anz.get() else None
        if v_anz.get() and z is None:
            sag("Hinweis: nicht mit dem Zynthian verbunden – die Stems bleiben nur am PC.")
        aufgabe("Eigene Musik umwandeln", lambda stop, melde: "▶ {} umgewandelt · {} hatten schon Stems · {} gescheitert".format(
            *eigene_umwandeln(a, e["ablage"], v_daneben.get(), geraet, stop, melde, z)))

    def ablage_aendern():
        d = filedialog.askdirectory(title="Wohin sollen die Stems am PC?", initialdir=e["ablage"])
        if d:
            e["ablage"] = d
            abl_lbl.configure(text=d)
            merken_alles()
            zeige_auswahl() if zustand["auswahl"] else None

    def ablage_oeffnen():
        os.makedirs(e["ablage"], exist_ok=True)
        try:
            os.startfile(e["ablage"])                  # nur Windows
        except AttributeError:
            subprocess.Popen(["xdg-open", e["ablage"]])

    def rechnen_umschalten(*_):
        merken_alles()
        w = zustand["werk"]
        if w is not None:
            (w.halt.clear if v_rechnen.get() else w.halt.set)()

    knopf_verb.configure(command=verbinden)
    knopf_hol.configure(command=holen)
    knopf_zur.configure(command=zurueck)
    knopf_dat.configure(command=waehle_dateien)
    knopf_ord.configure(command=waehle_ordner)
    knopf_los.configure(command=umwandeln)
    knopf_abl.configure(command=ablage_aendern)
    knopf_sich.configure(command=sichern_jetzt)
    knopf_szur.configure(command=sicherung_zurueckspielen)
    v_auto.trace_add("write", lambda *_: merken_alles())

    def mitwin_umschalten(*_):
        try:
            an = autostart_setzen(v_mitwin.get())
            sag("Startet ab jetzt mit Windows (im Hintergrund)." if an else "Startet nicht mehr mit Windows.")
        except (OSError, Fehler) as f:
            sag(f"Mit Windows starten geht nicht: {f}")
            if v_mitwin.get():
                v_mitwin.set(False)
    v_mitwin.trace_add("write", mitwin_umschalten)
    knopf_auf.configure(command=ablage_oeffnen)
    knopf_musik.configure(command=musik_aendern)
    v_analyse.trace_add("write", analyse_umschalten)
    knopf_stop.configure(command=lambda: (zustand["stop"].set(), akt_lbl.configure(text="hält nach dem laufenden Titel an …")))
    v_rechnen.trace_add("write", rechnen_umschalten)
    for v in (v_sichern, v_daneben, v_anz):
        v.trace_add("write", lambda *_: merken_alles())
    v_daneben.trace_add("write", lambda *_: zeige_auswahl() if zustand["auswahl"] else None)

    def schreibe(t):
        log.configure(state="normal")
        log.insert("end", t + "\n")
        if int(log.index("end-1c").split(".")[0]) > 500:
            log.delete("1.0", "100.0")
        log.see("end")
        log.configure(state="disabled")

    def takt():
        try:
            while True:
                art, wert = post.get_nowait()
                if art == "log":
                    schreibe(wert)
                elif art == "zeigen":                  # zweiter Start (Desktop, Zentrale): dieses Fenster nach vorn
                    root.deiconify()
                    root.lift()
                    root.attributes("-topmost", True)
                    root.after(400, lambda: root.attributes("-topmost", False))
                    root.focus_force()
                    if zustand["z"] is None:          # noch nicht verbunden: Knopf in der Zentrale bringt vielleicht eine neue Adresse
                        try:
                            with open(os.path.join(ORDNER, "adresse.txt"), encoding="ascii") as f:
                                neu = f.read().strip()
                            if neu and neu != adr_var.get().strip():
                                adr_var.set(neu)
                        except (OSError, UnicodeDecodeError):
                            pass
                        verbinden()
                elif art == "zstand":
                    z_stand.configure(text=wert)
                elif art == "neue_adresse":
                    adr_var.set(wert)
                    e["adresse"] = wert
                    merken(e)
                    adresse_merken_fuer_starter(wert)
                    sag(f"Zynthian unter neuer Adresse gefunden: {wert}")
                elif art == "verbunden":
                    adresse_merken_fuer_starter(adr_var.get().strip())
                    zustand["z"] = wert
                    z_stand.configure(text="● verbunden")
                    sag(f"Verbunden mit dem Zynthian ({adr_var.get().strip()})")
                    werk_starten(wert)
                    analyse_neu(wert)
                    sortieren_beim_start(wert)
                elif art == "pin":
                    pin = simpledialog.askstring("PIN", "PIN der Zentrale:", parent=root, show="•")
                    if pin:
                        e["pin"] = pin.strip()
                        merken(e)
                        verbinden()
                elif art == "fortschritt":
                    i, n, was = wert
                    balken.configure(value=100 * (i - 1) / max(1, n))
                    akt_lbl.configure(text=f"{i} von {n}: {was}")
                elif art == "ergebnis":
                    sag(str(wert))
                    balken.configure(value=0)
                    akt_lbl.configure(text="")
                    knopf_stop.configure(state="disabled")
                    for k in (knopf_hol, knopf_zur, knopf_dat, knopf_ord, knopf_sich, knopf_szur):
                        k.configure(state="normal")
                    zeige_auswahl() if zustand["auswahl"] else None
                    zeige_sicherung()
                elif art in ("werk_ende", "analyse_ende") and wert == 3:
                    zustand["ende"] = 3                 # neue Fassung: beenden, sobald nichts mehr läuft
        except _q.Empty:
            pass
        w = zustand["werk"]
        if w is not None and zustand["z"] is not None:
            if w.erneuern:
                zustand["ende"] = zustand["ende"] or 3
            elif not w.erreichbar:
                z_stand.configure(text="○ Zynthian gerade nicht erreichbar – versucht es weiter")
            else:
                z_stand.configure(text=("● verbunden · " + (w.meldung or f"rechnet mit · {w.fertig} geliefert"))[:110])
        an = zustand["analyse"]
        if an is not None:
            gesamt = an.fertig + len(an.laufend) + (an.offen or 0)
            an_balken.configure(value=100 * an.fertig / gesamt if gesamt else 0)
            an_lbl.configure(text=("aus – " if an.halt.is_set() and not an.laufend else "") + an.stand_text()[:140])
        hh = zustand.get("handheld")
        if hh is not None:
            hh_lbl.configure(text=("aus – " if hh.halt.is_set() else "") + hh.stand_text()[:140])
        laeuft = zustand["aufgabe"] is not None and zustand["aufgabe"].is_alive()
        # einmal am Tag von selbst sichern – nicht im Auftritt, nicht während gespielt wird, nicht neben anderer Arbeit
        if (v_auto.get() and not laeuft and w is not None and w.erreichbar and zustand["z"] is not None
                and time.time() - zustand.get("sich_versucht", 0) > 1800 and sicherung_faellig(sicherungs_ordner())
                and not any(x in (w.meldung or "") for x in ("Auftritt", "gespielt"))):
            zustand["sich_versucht"] = time.time()
            sag("Tägliche Sicherung wird geholt …")
            sichern_jetzt()
            laeuft = True
        if zustand["ende"] == 3 and not laeuft and (w is None or w.unterwegs == 0) and (an is None or not an.laufend):
            sag("Es gibt eine neue Fassung dieses Programms – sie wird geholt …")
            root.after(800, lambda: (root.destroy(), os._exit(3)))
            return
        root.after(250, takt)

    def schliessen():
        merken_alles()
        if zustand["werk"] is not None:
            zustand["werk"].halt.set()
            zustand["werk"].ende.set()
        if zustand.get("handheld") is not None:
            zustand["handheld"].ende.set()
        if zustand["analyse"] is not None:
            zustand["analyse"].ende.set()            # halb Geladenes bleibt liegen und wird beim nächsten Start weitergeladen
        zustand["stop"].set()
        root.destroy()
        os._exit(0)

    root.protocol("WM_DELETE_WINDOW", schliessen)
    if hintergrund:
        root.iconify()                                  # Autostart: klein in der Taskleiste, arbeitet trotzdem
    zeige_sicherung()
    sag("Bereit. " + ("Verbinde mit dem Zynthian …" if adresse else "Adresse des Zynthian eintragen und „Verbinden“ tippen."))
    root.after(250, takt)
    if adresse:
        root.after(300, verbinden)
    root.mainloop()
    return 0


def start():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    konsole = "--konsole" in sys.argv or PROBE or EINMAL
    if not konsole:
        import importlib.util
        konsole = importlib.util.find_spec("tkinter") is None
    if konsole:
        sys.argv = [sys.argv[0]] + args
        return main()
    return fenster(args[0] if args else "", "--hintergrund" in sys.argv)


if __name__ == "__main__":
    try:
        sys.exit(start())
    except KeyboardInterrupt:
        sys.exit(0)
