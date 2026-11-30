#!/usr/bin/env python3
"""Zynthian-Stems – rechnet die Stems für den Zynthian am PC (Windows, am besten mit NVIDIA-Grafikkarte).

Holt Titel aus der Stems-Warteschlange des Zynthian, trennt sie mit Demucs (htdemucs, dasselbe Modell wie auf dem
Zynthian) in Schlagzeug, Bass, Melodie und Gesang und schickt die vier Spuren zurück. Der Zynthian baut daraus die
Stem-Datei fürs DJ-Pult. Läuft, bis das Fenster geschlossen wird; ist nichts zu tun, wartet es.

Dieses Skript liegt auf dem Zynthian (Zentrale: /pc/zynstems.py). Der Starter am PC holt es bei jedem Start frisch –
Updates kommen also von selbst mit dem Zynthian-Update. Aufruf:  python zynstems.py <adresse:port>"""
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1"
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


def sag(text=""):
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
            with open(os.path.join(ziel_ordner, s + ".flac"), "wb") as f:
                f.write(b"fLaC" + s.encode() * 50)
            erg.append(os.path.join(ziel_ordner, s + ".flac"))
        return erg
    import imageio_ffmpeg
    import numpy as np
    import soundfile as sf
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    if "m" not in _modell:
        sag("   Lade das Trenn-Modell (beim ersten Mal wird es heruntergeladen, etwa 80 MB) …")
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
            spuren = apply_model(modell, ton[None], device=geraet, shifts=1, split=True, overlap=0.25, progress=True)[0]
        except RuntimeError as e:
            if geraet == "cuda" and "out of memory" in str(e).lower():       # Grafikspeicher voll → dieser Titel am Prozessor
                torch.cuda.empty_cache()
                sag("   Grafikspeicher reicht für diesen Titel nicht – rechne ihn am Prozessor …")
                spuren = apply_model(modell, ton[None], device="cpu", shifts=1, split=True, overlap=0.25, progress=True)[0]
            else:
                raise
    spuren = (spuren * streuung + mitte).clamp(-1.0, 1.0).cpu().numpy()
    erg = []
    for name, daten in zip(modell.sources, spuren):
        if name not in SPUREN:
            continue
        pfad = os.path.join(ziel_ordner, name + ".flac")
        sf.write(pfad, daten.T, modell.samplerate, subtype="PCM_16")
        erg.append(pfad)
    if len(erg) != len(SPUREN):
        raise Fehler("Das Modell hat nicht alle vier Spuren geliefert")
    return erg


def ein_titel(z, a, geraet):
    """Einen Auftrag erledigen: holen, trennen, abliefern."""
    name, h = a["name"], a["auftrag"]
    shutil.rmtree(ARBEIT, ignore_errors=True)             # Reste eines abgebrochenen Laufs
    os.makedirs(ARBEIT, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=ARBEIT)
    t0 = time.time()
    try:
        sag(f"♪ {name}")
        quelle = os.path.join(tmp, "quelle" + os.path.splitext(name)[1])
        z.holen("/api/stems/pc/quelle?auftrag=" + h, quelle, a.get("groesse", 0))
        sag("   trenne in Schlagzeug, Bass, Melodie, Gesang …")
        dateien = trennen(quelle, tmp, geraet)
        sag("   schicke die Spuren zum Zynthian …")
        for d in dateien:
            spur = os.path.splitext(os.path.basename(d))[0]
            z.schicken(f"/api/stems/pc/spur?auftrag={h}&spur={spur}", d)
        sag(f"   ✓ fertig nach {int(time.time() - t0)} s – der Zynthian baut daraus die Stem-Datei")
        return True
    except PinNoetig:
        raise
    except Exception as e:
        sag(f"   ✕ {e}")
        try:
            z.frage("/api/stems/pc/abgeben", {"auftrag": h, "grund": str(e)[:200]})
        except Fehler:
            pass
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    e = lesen()
    adresse = (sys.argv[1] if len(sys.argv) > 1 else "") or e.get("adresse", "")
    sag("Zynthian-Stems – der PC rechnet die Stems für den Zynthian")
    sag("=" * 62)
    geraet, geraet_name = ("cpu", "Probe") if PROBE else geraet_waehlen()
    sag(f"Gerechnet wird mit: {geraet_name}" + ("" if geraet == "cuda" or PROBE else "  (keine NVIDIA-Grafikkarte gefunden – es geht, dauert aber länger)"))
    wer = platform.node() or "PC"
    still = 0
    letzte_meldung = ""
    gescheitert = set()
    while True:
        if not adresse:
            adresse = input("Adresse des Zynthian (steht in der Zentrale, z. B. 192.168.1.50:8091): ").strip()
            continue
        z = Zynthian(adresse, e.get("pin", ""))
        try:
            a = z.frage("/api/stems/pc/naechster?wer=" + urllib.parse.quote(wer))
        except PinNoetig:
            e["pin"] = input("PIN der Zentrale: ").strip()
            merken(e)
            continue
        except Fehler as f:
            still += 1
            if still == 2 and e.get("adresse") and e["adresse"] != adresse:
                adresse = e["adresse"]                       # der Starter kennt nur die alte Adresse → die zuletzt gemerkte nehmen
                continue
            if letzte_meldung != str(f):
                sag(f"{f} – ich versuche es weiter (Adresse: {adresse})")
                letzte_meldung = str(f)
            if still == 6 and not EINMAL:                    # eine Minute nichts: vielleicht hat der Zynthian eine neue Adresse
                neu = input("Andere Adresse eingeben (oder Eingabe = weiter warten): ").strip()
                if neu:
                    adresse = neu
                still = 0
            if EINMAL:
                return 1
            time.sleep(10)
            continue
        still = 0
        if e.get("adresse") != adresse:
            e["adresse"] = adresse
            merken(e)
        if a.get("version") and a["version"] != VERSION:
            sag("Es gibt eine neue Fassung dieses Programms – sie wird geholt …")
            return 3                                         # der Starter holt das Skript neu und startet wieder
        if a.get("auftrag") and a["auftrag"] not in gescheitert:
            letzte_meldung = ""
            if not ein_titel(z, a, geraet):
                gescheitert.add(a["auftrag"])
            if EINMAL:
                return 0
            continue
        meldung = ("Pause: " + a["pause"]) if a.get("pause") else "Nichts zu tun – ich warte auf neue Titel (in der Zentrale: Musik → „≋ Stems erzeugen“)"
        if meldung != letzte_meldung:
            sag(meldung)
            letzte_meldung = meldung
        if EINMAL:
            return 0
        time.sleep(30)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
