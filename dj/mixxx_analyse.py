# -*- coding: utf-8 -*-
"""
Tempo, Beatgrid und Tonart genau so ermitteln, wie Mixxx es beim Laden selbst tut – und in Mixxx' eigenem Format in die
Bibliothek schreiben. Dann zeigt die Titelliste schon vorher die Werte, die das DJ-Pult beim Laden hätte, und Mixxx
rechnet beim Laden nichts mehr nach (nichts springt).

Gerechnet wird mit dem kleinen Programm analyse/zs-analyse.cpp: dieselben Verfahren wie Mixxx 2.6 („qm-tempotracker:0“
für Tempo und Beatgrid, „qm-keydetector:2“ für die Tonart, aus der mitgelieferten qm-dsp, dazu Mixxx' Beatgrid-Glättung).
Es wird beim ersten Gebrauch auf dem Zynthian übersetzt (g++, wird bei Bedarf installiert).

Dekodiert wird wie bei Mixxx: ganzer Titel, Original-Abtastrate, Stereo. Stem-Dateien analysiert Mixxx 2.6 aus der
Summe der vier Spuren (Einstellung „stem_strategy“: nur Drums fürs Tempo bzw. ohne Drums für die Tonart) – genauso hier.

Geschrieben wird nur, wenn Mixxx' Einstellungen zu diesem Verfahren passen (Queen-Mary-Verfahren, festes Tempo,
keine Schnell-Analyse). Sonst bleibt der Titel offen und Mixxx rechnet beim Laden selbst – lieber gar kein Wert als
ein geschätzter.
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import time

HIER = os.path.dirname(os.path.abspath(__file__))
QUELLE = os.path.join(HIER, "analyse")
DATEN = os.environ.get("ZS_DJ_DATEN", "/zynthian/zynthian-my-data/dj")
MIXXX_CFG = os.path.join(DATEN, ".mixxx", "mixxx.cfg")
WERKZEUG_ORDNER = os.path.join(DATEN, ".zs-analyse")

BEATS_VERSION = "BeatGrid-2.0"
BEATS_SUB_VERSION = "rounding=V4|vamp_plugin_id=qm-tempotracker:0"
KEYS_VERSION = "KeyMap-1.0"
KEYS_SUB_VERSION = "vamp_plugin_id=qm-keydetector:2"
BEAT_PLUGIN = "qm-tempotracker:0"
KEY_PLUGIN = "qm-keydetector:2"
# Mixxx' Tonart-Text (ID3v2-Schreibweise, src/track/keyutils.cpp) – Index = ChromaticKey
KEY_TEXT = ["o", "C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B",
            "Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"]
QM_DATEIEN = ["base/Pitch.cpp", "dsp/onsets/DetectionFunction.cpp", "dsp/phasevocoder/PhaseVocoder.cpp",
              "dsp/transforms/FFT.cpp", "dsp/tempotracking/TempoTrackV2.cpp", "dsp/keydetection/GetKeyMode.cpp",
              "dsp/chromagram/Chromagram.cpp", "dsp/chromagram/ConstantQ.cpp", "dsp/rateconversion/Decimator.cpp",
              "maths/MathUtilities.cpp"]
QM_C = ["ext/kissfft/kiss_fft.c", "ext/kissfft/tools/kiss_fftr.c"]


# Titel, die Mixxx beim Laden noch analysieren würde (kein Beatgrid, keine gespeicherte Tonart – auch alte Schätzungen);
# Tabelle library als „l“
OFFEN_SQL = ("(IFNULL(l.bpm_lock, 0) = 0 AND (IFNULL(l.beats_version, '') = '' OR l.beats IS NULL "
             "OR IFNULL(l.beats_sub_version, '') = '')) OR l.keys IS NULL OR length(l.keys) = 0")


class WerkzeugFehlt(Exception):
    """ffmpeg oder das Analyse-Programm fehlt – dann ist nicht der Titel schuld."""


# ---------------------------------------------------------------------------------------------
# Das Analyse-Programm
# ---------------------------------------------------------------------------------------------
_VERSUCH = {"t": 0.0, "fehler": ""}


def _fingerabdruck():
    h = hashlib.sha1()
    for rel in ["zs-analyse.cpp"] + ["qm-dsp/" + d for d in QM_DATEIEN + QM_C]:
        with open(os.path.join(QUELLE, rel), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:12]


def _apt(paket):
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    try:
        if subprocess.call(["apt-get", "install", "-y", "-q", "--no-install-recommends", paket], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1200) != 0:
            subprocess.call(["apt-get", "update", "-q"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
            subprocess.call(["apt-get", "install", "-y", "-q", "--no-install-recommends", paket], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1200)
    except Exception:
        pass


def werkzeug(melden=lambda text: None):
    """Pfad zum übersetzten Analyse-Programm. Fehlt es (oder hat sich der Quelltext geändert), wird es gebaut –
    höchstens einmal pro Stunde ein neuer Versuch. Gibt None zurück, solange es nicht geht."""
    ziel = os.path.join(WERKZEUG_ORDNER, "zs-analyse-" + _fingerabdruck())
    if os.access(ziel, os.X_OK):
        return ziel
    if time.time() - _VERSUCH["t"] < 3600:
        return None
    _VERSUCH["t"] = time.time()
    if not shutil.which("g++"):
        melden("Analyse-Werkzeug: Übersetzer wird installiert (braucht Internet)")
        _apt("g++")
        if not shutil.which("g++"):
            _VERSUCH["fehler"] = "g++ ließ sich nicht installieren"
            return None
    melden("Analyse-Werkzeug wird gebaut (einmalig, etwa eine Minute)")
    os.makedirs(WERKZEUG_ORDNER, exist_ok=True)
    q = os.path.join(QUELLE, "qm-dsp")
    tmp = ziel + ".neu"
    cmd = (["nice", "-n", "19", "g++", "-O2", "-std=c++17", "-Dkiss_fft_scalar=double", "-I" + q, "-I" + os.path.join(q, "include"),
            os.path.join(QUELLE, "zs-analyse.cpp")] + [os.path.join(q, d) for d in QM_DATEIEN] +
           ["-x", "c"] + [os.path.join(q, d) for d in QM_C] + ["-x", "none", "-o", tmp])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except Exception as e:
        _VERSUCH["fehler"] = str(e)
        return None
    if r.returncode != 0 or not os.path.exists(tmp):
        _VERSUCH["fehler"] = (r.stderr or "")[-400:]
        return None
    os.replace(tmp, ziel)
    for alt in os.listdir(WERKZEUG_ORDNER):         # alte Fassungen weg
        if alt.startswith("zs-analyse-") and os.path.join(WERKZEUG_ORDNER, alt) != ziel:
            try:
                os.remove(os.path.join(WERKZEUG_ORDNER, alt))
            except OSError:
                pass
    _VERSUCH["fehler"] = ""
    return ziel


# ---------------------------------------------------------------------------------------------
# Mixxx' Einstellungen: rechnet Mixxx genau so?
# ---------------------------------------------------------------------------------------------
def mixxx_einstellungen(pfad=None):
    erg, ab = {}, None
    try:
        with open(pfad or MIXXX_CFG, encoding="utf-8", errors="replace") as f:
            for z in f:
                z = z.rstrip("\n")
                if z.startswith("[") and z.endswith("]"):
                    ab = erg.setdefault(z, {})
                elif ab is not None and " " in z:
                    k, v = z.split(" ", 1)
                    ab[k] = v.strip()
    except OSError:
        pass
    bpm, key, vamp = erg.get("[BPM]", {}), erg.get("[Key]", {}), erg.get("[Vamp]", {})

    def an(d, k, std):
        v = d.get(k)
        return std if v in (None, "") else v not in ("0", "false")

    beat_plugin = vamp.get("AnalyserBeatPluginID") or BEAT_PLUGIN
    key_plugin = vamp.get("AnalyserKeyPluginID") or KEY_PLUGIN
    return {
        "bpm": (an(bpm, "BPMDetectionEnabled", True) and an(bpm, "BeatDetectionFixedTempoAssumption", True)
                and not an(bpm, "FastAnalysisEnabled", False) and beat_plugin == BEAT_PLUGIN),
        "key": (an(key, "KeyDetectionEnabled", True) and not an(key, "FastAnalysisEnabled", False) and key_plugin == KEY_PLUGIN),
        "bpm_nur_drums": bpm.get("stem_strategy") == "2",      # StemStrategy::Enforced
        "key_ohne_drums": key.get("stem_strategy") == "2",
    }


def mit_stems():
    """Liest das DJ-Pult Stem-Dateien als vier Spuren (Mixxx 2.6) – dann analysiert Mixxx deren Summe."""
    return os.path.exists("/opt/mixxx-2.6/bin/mixxx") and not os.path.exists(os.path.join(DATEN, ".mixxx26-aus"))


def ist_stem(pfad):
    p = pfad.lower()
    return p.endswith(".stem.mp4") or p.endswith(".stem.m4a")


# ---------------------------------------------------------------------------------------------
# Rechnen
# ---------------------------------------------------------------------------------------------
def _abtastrate(pfad):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                        "-of", "csv=p=0", pfad], capture_output=True, text=True, timeout=60)
    try:
        return int(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return 0


def _vorne(nett):
    """Niedrigste Priorität: auf dem Zynthian „nice -n 19“, unter Windows (Analyse am PC) über creationflags."""
    return ["nice", "-n", "19"] if nett and os.name != "nt" else []


def _prozess_optionen(nett):
    if os.name == "nt":                     # kein schwarzes Fenster je Titel, PC bleibt bedienbar
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0) |
                (getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if nett else 0)}
    return {}


def _dekodier_befehl(pfad, rate, spuren=None, ffmpeg="ffmpeg", nett=True):
    """ffmpeg: ganzer Titel, 32-Bit-Float, Stereo, Original-Abtastrate. spuren = Liste der Stem-Spuren (1–4), die
    wie in Mixxx einfach addiert werden. Derselbe Befehl auf dem Zynthian und am PC (Analyse am PC)."""
    cmd = _vorne(nett) + [ffmpeg, "-v", "error", "-nostdin", "-i", pfad]
    if spuren:
        eing = "".join(f"[0:a:{s}]" for s in spuren)
        cmd += ["-filter_complex", f"{eing}amix=inputs={len(spuren)}:normalize=0:duration=longest[m]" if len(spuren) > 1
                else f"{eing}anull[m]", "-map", "[m]"]
    else:
        cmd += ["-map", "0:a:0"]
    return cmd + ["-ac", "2", "-ar", str(rate), "-f", "f32le", "-acodec", "pcm_f32le", "-"]


def _rechnen(werkzeug_pfad, pfad, rate, spuren, ffmpeg="ffmpeg", nett=True):
    opt = _prozess_optionen(nett)
    ff = subprocess.Popen(_dekodier_befehl(pfad, rate, spuren, ffmpeg, nett), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, **opt)
    try:
        r = subprocess.run(_vorne(nett) + [werkzeug_pfad, str(rate)], stdin=ff.stdout, capture_output=True, timeout=1800, **opt)
    finally:
        ff.stdout.close()
        ff.wait(timeout=60)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout.decode().strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None


def spuren_fuer(pfad, einst):
    """Welche Stem-Spuren Mixxx 2.6 für Tempo bzw. Tonart addiert (stem_strategy) – None = normaler Titel."""
    if ist_stem(pfad) and mit_stems():
        return ([1] if einst["bpm_nur_drums"] else [1, 2, 3, 4]), ([2, 3, 4] if einst["key_ohne_drums"] else [1, 2, 3, 4])
    return None, None


def rechnen_teile(w, pfad, rate, bpm=True, key=True, b_spuren=None, k_spuren=None, ffmpeg="ffmpeg", nett=True):
    """Der eigentliche Rechenweg – gemeinsam für den Zynthian (analysieren) und den PC (dj/pc/zynanalyse.py):
    {"bpm", "erster_schlag", "tonart", "wechsel", "frames", "rate"} – nur die gewünschten Teile."""
    erg = {}
    if bpm and key and b_spuren == k_spuren:
        e = _rechnen(w, pfad, rate, b_spuren, ffmpeg, nett)
        if e:
            erg.update(e)
    else:
        if bpm:
            e = _rechnen(w, pfad, rate, b_spuren, ffmpeg, nett)
            if e:
                erg.update(bpm=e["bpm"], erster_schlag=e["erster_schlag"], frames=e["frames"])
        if key:
            e = _rechnen(w, pfad, rate, k_spuren, ffmpeg, nett)
            if e:
                erg.update(tonart=e["tonart"], wechsel=e["wechsel"], frames=e["frames"])
    if not bpm:
        erg.pop("bpm", None)
        erg.pop("erster_schlag", None)
    if not key:
        erg.pop("tonart", None)
        erg.pop("wechsel", None)
    erg["rate"] = rate
    return erg


def analysieren(pfad, rate=0, bpm=True, key=True, einst=None, werkzeug_pfad=None):
    """{"bpm": …, "erster_schlag": …, "tonart": …, "wechsel": …, "frames": …} – nur die gewünschten Teile."""
    if not shutil.which("ffmpeg"):
        raise WerkzeugFehlt("ffmpeg fehlt")
    w = werkzeug_pfad or werkzeug()
    if not w:
        raise WerkzeugFehlt("Analyse-Werkzeug fehlt: " + (_VERSUCH["fehler"] or "wird gebaut"))
    einst = einst or mixxx_einstellungen()
    rate = rate or _abtastrate(pfad)
    if not rate:
        return None
    b_spuren, k_spuren = spuren_fuer(pfad, einst)
    return rechnen_teile(w, pfad, rate, bpm, key, b_spuren, k_spuren)


# ---------------------------------------------------------------------------------------------
# Lautheit (EBU R128) – gemeinsam für den Zynthian und den PC
# ---------------------------------------------------------------------------------------------
RG_BEZUG_LUFS = -18.0          # Mixxx: kReplayGain2ReferenceLUFS (src/analyzer/analyzerebur128.cpp)


def lufs_lesen(text):
    """Integrierte Lautheit aus der Zusammenfassung von ffmpeg ebur128 („I:  -9.4 LUFS“) – die letzte zählt."""
    import re
    werte = re.findall(r"\bI:\s+(-?\d+(?:\.\d+)?)\s+LUFS", text or "")
    if not werte:
        return None
    v = float(werte[-1])
    return v if -70.0 < v < 0.0 else None          # −70 = Stille (Mixxx verwirft das ebenso)


def lufs_zu_replaygain(lufs):
    """Wie Mixxx: Faktor = 10^((−18 − LUFS) / 20)."""
    return 10 ** ((RG_BEZUG_LUFS - lufs) / 20.0)


def lautheit_messen(pfad, ffmpeg="ffmpeg", nett=True):
    """Ganzen Titel nach EBU R128 messen. → LUFS oder None."""
    for filt in ("ebur128=framelog=quiet", "ebur128"):     # alte ffmpeg kennen framelog nicht
        r = subprocess.run(_vorne(nett) + [ffmpeg, "-hide_banner", "-nostats", "-nostdin", "-i", pfad, "-vn",
                                           "-map", "0:a:0", "-af", filt, "-f", "null", "-"], capture_output=True,
                           timeout=900, **_prozess_optionen(nett))
        v = lufs_lesen(r.stderr.decode("utf-8", "replace")[-4000:])
        if v is not None or r.returncode == 0:
            return v
    return None


# ---------------------------------------------------------------------------------------------
# Abdruck einer Datei (Analyse am PC: liegt derselbe Titel schon am PC? Dann nicht übers WLAN laden)
# ---------------------------------------------------------------------------------------------
ABDRUCK_STUECK = 1024 * 1024


def abdruck(pfad):
    """Größe + SHA-1 des ersten und letzten MB – schnell, und bei Musikdateien praktisch eindeutig."""
    h = hashlib.sha1()
    n = os.path.getsize(pfad)
    h.update(str(n).encode())
    with open(pfad, "rb") as f:
        h.update(f.read(ABDRUCK_STUECK))
        if n > ABDRUCK_STUECK:
            f.seek(max(ABDRUCK_STUECK, n - ABDRUCK_STUECK))
            h.update(f.read(ABDRUCK_STUECK))
    return h.hexdigest()


# ---------------------------------------------------------------------------------------------
# Mixxx' Speicherformat (src/proto/beats.proto, keys.proto – Protocol Buffers, von Hand kodiert)
# ---------------------------------------------------------------------------------------------
def _varint(n):
    if n < 0:
        n += 1 << 64
    aus = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            aus.append(b | 0x80)
        else:
            aus.append(b)
            return bytes(aus)


def _feld(nr, art, daten):
    if art == 0:
        return _varint(nr << 3) + _varint(daten)
    if art == 1:
        return _varint(nr << 3 | 1) + struct.pack("<d", daten)
    return _varint(nr << 3 | 2) + _varint(len(daten)) + daten


def beats_blob(bpm, erster_schlag):
    """BeatGrid { bpm { bpm }, first_beat { frame_position } } – wie Beats::toBeatGridByteArray."""
    return _feld(1, 2, _feld(1, 1, float(bpm))) + _feld(2, 2, _feld(1, 0, int(erster_schlag)))


def keys_blob(tonart, wechsel):
    """KeyMap { global_key, global_key_text, key_change[] { frame_position, key }, source = ANALYZER }"""
    b = _feld(1, 0, int(tonart)) + _feld(2, 2, KEY_TEXT[tonart].encode())
    for k, fpos in wechsel:
        b += _feld(3, 2, _feld(1, 0, int(fpos)) + _feld(2, 0, int(k)))
    return b + _feld(4, 0, 0)


def _lies_varint(b, i):
    n, s = 0, 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            if n >= 1 << 63:
                n -= 1 << 64
            return n, i


def grid_erster_schlag(blob):
    """first_beat.frame_position aus einem BeatGrid-Blob (oder None)."""
    try:
        i = 0
        while i < len(blob):
            tag, i = _lies_varint(blob, i)
            nr, art = tag >> 3, tag & 7
            if art == 2:
                n, i = _lies_varint(blob, i)
                inhalt = blob[i:i + n]
                i += n
                if nr == 2:
                    j = 0
                    while j < len(inhalt):
                        t2, j = _lies_varint(inhalt, j)
                        if t2 >> 3 == 1 and t2 & 7 == 0:
                            v, j = _lies_varint(inhalt, j)
                            return v
                        return None
            elif art == 0:
                _, i = _lies_varint(blob, i)
            elif art == 1:
                i += 8
            elif art == 5:
                i += 4
            else:
                return None
    except IndexError:
        return None
    return 0


def braucht_beats(beats, version, sub_version, bpm_lock):
    """Würde Mixxx beim Laden neu rechnen (AnalyzerBeats::shouldAnalyze)? Dann rechnen wir es vorher."""
    if bpm_lock:
        return False
    if not version or not beats:
        return True                          # kein Beatgrid – nur eine Zahl (oder gar nichts)
    if not sub_version:
        if version == BEATS_VERSION:
            fb = grid_erster_schlag(bytes(beats))
            return fb is not None and fb <= 0   # Grid aus den Dateiangaben ohne ersten Schlag
        return False
    return False


def braucht_tonart(keys):
    """Ohne gespeicherte Tonart-Daten rechnet Mixxx sie beim Laden aus – oder es steht nur unsere alte Schätzung da."""
    return not keys


def spalten(erg, mit_bpm, mit_key):
    """Was in die Tabelle library geschrieben wird – genau wie TrackDAO es täte."""
    s = {}
    if mit_bpm and erg.get("bpm") and erg["bpm"] > 0:
        s.update(bpm=float(erg["bpm"]), beats=beats_blob(erg["bpm"], int(erg["erster_schlag"])),
                 beats_version=BEATS_VERSION, beats_sub_version=BEATS_SUB_VERSION)
    if mit_key and erg.get("tonart") and 1 <= erg["tonart"] <= 24:
        s.update(key_id=int(erg["tonart"]), key=KEY_TEXT[erg["tonart"]], keys=keys_blob(erg["tonart"], erg.get("wechsel") or []),
                 keys_version=KEYS_VERSION, keys_sub_version=KEYS_SUB_VERSION)
    return s
