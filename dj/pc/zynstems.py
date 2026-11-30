#!/usr/bin/env python3
"""Zynthian-Stems – rechnet die Stems für den Zynthian am PC (Windows, am besten mit NVIDIA-Grafikkarte).

Holt Titel aus der Stems-Warteschlange des Zynthian, trennt sie mit Demucs (htdemucs, dasselbe Modell wie auf dem
Zynthian) in Schlagzeug, Bass, Melodie und Gesang, baut daraus gleich die fertige Stem-Datei fürs DJ-Pult und schickt
nur diese eine Datei zurück. Läuft, bis das Fenster geschlossen wird; ist nichts zu tun, wartet es.

Damit die Grafikkarte nie wartet, laufen drei Dinge nebeneinander:
  Holer   – lädt bis zu drei Titel im Voraus vom Zynthian
  Trennen – die Grafikkarte zerlegt einen Titel nach dem anderen
  Sender  – baut die Stem-Datei (am Prozessor) und schickt sie zurück, während schon der nächste Titel getrennt wird

Dieses Skript liegt auf dem Zynthian (Zentrale: /pc/zynstems.py). Der Starter am PC holt es bei jedem Start frisch –
Updates kommen also von selbst mit dem Zynthian-Update. Aufruf:  python zynstems.py <adresse:port>"""
import json
import os
import platform
import queue
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "2"
VORAUS = 3              # so viele Titel liegen höchstens fertig geladen bereit
ORDNER = os.path.dirname(os.path.abspath(__file__))
EINSTELLUNG = os.path.join(ORDNER, "einstellung.json")
ARBEIT = os.path.join(ORDNER, "arbeit")
SPUREN = ("drums", "bass", "other", "vocals")
PROBE = os.environ.get("ZS_STEMS_PROBE") == "1"          # für die Tests: nicht wirklich trennen
EINMAL = os.environ.get("ZS_STEMS_EINMAL") == "1"        # für die Tests: nach einem Durchgang aufhören
_modell = {}


class Fehler(Exception):
    pass


class PinNoetig(Fehler):
    pass


_druck = threading.Lock()


def sag(text=""):
    with _druck:
        print(text, flush=True)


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
            return urllib.request.urlopen(req, timeout=zeit)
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
                                         headers=self._kopf({"Content-Length": str(n), "Content-Type": "audio/flac"}))
            with self._auf(req, zeit=600) as r:
                return json.loads(r.read())


def geraet_waehlen():
    """Grafikkarte, wenn eine da ist – sonst der Prozessor (geht auch, dauert nur länger)."""
    import torch
    if torch.cuda.is_available():
        return "cuda", torch.cuda.get_device_name(0)
    return "cpu", platform.processor() or "Prozessor"


def trennen(quelle, ziel_ordner, geraet):
    """Einen Titel in vier Spuren zerlegen und als FLAC ablegen. → Liste der vier Dateien"""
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


def stem_bauen(quelle, spuren, ziel):
    """Aus Original und vier Spuren die Stem-Datei bauen – mit demselben Code wie der Zynthian (stemdatei.py)."""
    if PROBE:
        with open(ziel, "wb") as f:
            f.write(b"\x00\x00\x00\x18ftypM4A " + b"probe" * 40)
        return ziel
    import imageio_ffmpeg
    import stemdatei
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}       # kein aufblitzendes Fenster
    return stemdatei.bauen([imageio_ffmpeg.get_ffmpeg_exe()], quelle, spuren, ziel, **kw)


class Werk:
    """Die drei Arbeiter und was sie einander zureichen."""

    def __init__(self, z, wer, geraet):
        self.z, self.wer, self.geraet = z, wer, geraet
        self.bereit = queue.Queue(maxsize=VORAUS)         # geladen, wartet auf die Grafikkarte
        self.raus = queue.Queue(maxsize=VORAUS)           # getrennt, wartet auf Bauen und Senden
        self.ende = threading.Event()
        self.gescheitert = set()
        self.meldung = ""                                 # Pause / nichts zu tun / Zynthian weg
        self.erreichbar = True
        self.erneuern = False
        self.fertig = 0
        self.unterwegs = 0                                # Titel, die geholt, aber noch nicht abgeliefert sind
        self.schloss = threading.Lock()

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
                self.z.holen("/api/stems/pc/quelle?auftrag=" + a["auftrag"], quelle, a.get("groesse", 0))
            except Exception as f:
                shutil.rmtree(ordner, ignore_errors=True)
                self.abgeben(a, f)
                continue
            self.zaehle(1)
            self.bereit.put((a, quelle, ordner))

    def sender(self):
        """Stem-Datei bauen und abliefern – läuft neben dem Trennen her."""
        while True:
            stueck = self.raus.get()
            if stueck is None:
                return
            a, quelle, ordner, spuren, t_trenn = stueck
            try:
                stem = stem_bauen(quelle, spuren, os.path.join(ordner, "stem.mp4"))
                mb = os.path.getsize(stem) / 1e6
                self.z.schicken("/api/stems/pc/stem?auftrag=" + a["auftrag"], stem)
                self.fertig += 1
                sag(f"✓ {a['name']} – getrennt in {t_trenn:.0f} s, {mb:.0f} MB beim Zynthian abgeliefert")
            except Exception as f:
                self.abgeben(a, f)
            finally:
                shutil.rmtree(ordner, ignore_errors=True)
                self.zaehle(-1)
                self.raus.task_done()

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
        s_ = threading.Thread(target=self.sender, daemon=True)
        s_.start()
        try:
            return self.trennen_schleife()
        finally:
            self.ende.set()
            self.raus.put(None)
            s_.join(timeout=120)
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
    return Werk(z, wer, geraet).lauf()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
