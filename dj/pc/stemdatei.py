#!/usr/bin/env python3
"""Stem-Datei für Mixxx bauen – gemeinsam benutzt vom Stem-Dienst auf dem Zynthian (dj/stems-arbeiter.py) und vom
PC-Programm (dj/pc/zynstems.py), damit beide exakt dieselbe Datei erzeugen.

Eine Stem-Datei ist eine MP4 mit fünf Tonspuren (Original + Schlagzeug, Bass, Melodie, Gesang, je AAC 256 kbit/s) und
einem kleinen Verzeichnis („stem“-Box nach dem Vorbild von Native Instruments), in dem Namen und Farben stehen.
Nur Standardbibliothek; ffmpeg wird als Programm aufgerufen."""
import json
import os
import re
import struct
import subprocess

# Farben der Spuren in Mixxx – ohne Blau
STEMS = [("Drums", "#E0445E"), ("Bass", "#E8B04A"), ("Melodie", "#34C78A"), ("Vocals", "#FF8A3D")]
DEMUCS_NAMEN = ["drums", "bass", "other", "vocals"]


STEM_MARKE = " [Stems]"      # hinter dem Titel – sonst steht die Stem-Datei in der DJ-Bibliothek wie ein Duplikat da


# ---------------------------------------------------------------------------------------------------------------
# Ordner der Stems: Eine Stem-Datei liegt im gleichen Unterordner wie ihr Original (relativ zum Musik-Ordner), also
# „Stems/Künstler/Album/03 Titel.stem.mp4“ auf dem Zynthian und „…/Vom Zynthian/Künstler/Album/03 Titel.stem.mp4“ am PC.
# Der Unterordner reist zwischen Zynthian und PC als Text mit „/“ – hier wird er geprüft und Windows-tauglich gemacht.
UNSORTIERT = "_unsortiert"            # was sich keinem Original zuordnen lässt (nie gelöscht, nur hierher gelegt)
_VERBOTEN = '<>:"/\\|?*'
_RESERVIERT = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
TEIL_MAX = 64                         # Zeichen je Ordner- oder Dateiname
ORDNER_MAX = 140                      # Zeichen für den ganzen Unterordner


class PfadFehler(ValueError):
    pass


def name_sauber(teil, laenge=TEIL_MAX):
    """Ein Ordner- oder Dateiname, den auch Windows nimmt: keine verbotenen Zeichen, kein Punkt/Leerzeichen am Ende,
    keine Gerätenamen (CON, NUL …), begrenzte Länge (die Endung bleibt erhalten)."""
    t = "".join("_" if (c in _VERBOTEN or ord(c) < 32) else c for c in str(teil or ""))
    t = t.strip().rstrip(". ")
    if len(t) > laenge:
        stamm, endung = t, ""
        for e in (".stem.mp4", ".stem.m4a"):
            if t.lower().endswith(e):
                stamm, endung = t[:-len(e)], t[-len(e):]
        stamm = stamm[:max(1, laenge - len(endung))].rstrip(". ")
        t = stamm + endung
    if not t or t in (".", ".."):
        t = "_"
    if t.split(".")[0].upper() in _RESERVIERT:
        t = "_" + t
    return t


def unterordner_sauber(rel):
    """Unterordner („Künstler/Album“) prüfen und sicher machen → Text mit „/“ ("" = direkt im Stems-Ordner).
    Gefährliches wird abgelehnt (PfadFehler): „..“, absolute Pfade, Laufwerksbuchstaben, Nullzeichen."""
    rel = str(rel or "")
    if "\x00" in rel:
        raise PfadFehler("Ungültiger Ordner")
    rel = rel.replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise PfadFehler("Der Ordner muss relativ sein")
    teile = []
    for t in rel.split("/"):
        if t in ("", "."):
            continue
        if t.strip() == "..":
            raise PfadFehler("„..“ ist im Ordner nicht erlaubt")
        teile.append(name_sauber(t))
    while teile and len("/".join(teile)) > ORDNER_MAX:   # zu lang: hinten kürzen, die oberen Ebenen bleiben
        rest = ORDNER_MAX - len("/".join(teile[:-1])) - 1
        if rest >= 8:
            teile[-1] = name_sauber(teile[-1][:rest])
            break
        teile.pop()
    return "/".join(teile)


def stem_relpfad(rel):
    """Relativer Pfad einer Stem-Datei („Künstler/Album/03 Titel.stem.mp4“ oder nur der Name) prüfen.
    → (Unterordner, Dateiname). Der Name muss auf .stem.mp4 enden und darf nicht versteckt sein."""
    rel = str(rel or "").replace("\\", "/")
    ordner, _, name = rel.rpartition("/")
    if not name or name.startswith(".") or not name.lower().endswith(".stem.mp4") or "\x00" in name or name.strip() == "..":
        raise PfadFehler("Kein gültiger Name für eine Stem-Datei")
    return unterordner_sauber(ordner), name


def titel_von(ffmpeg, quelle, **kw):
    """Titel aus den Tags des Originals (nur mit ffmpeg, ohne ffprobe – das hat das PC-Programm nicht);
    ohne Titel-Tag der Dateiname."""
    titel = ""
    try:
        r = subprocess.run(list(ffmpeg) + ["-v", "error", "-i", quelle, "-f", "ffmetadata", "-"], capture_output=True,
                           timeout=60, **kw)
        for z in r.stdout.decode("utf-8", "replace").splitlines():
            if z.lower().startswith("title="):
                titel = re.sub(r"\\(.)", r"\1", z[6:]).strip()
                break
    except (OSError, subprocess.SubprocessError):
        pass
    titel = titel or os.path.splitext(os.path.basename(quelle))[0]
    return titel if titel.endswith(STEM_MARKE) else titel + STEM_MARKE


def ffmpeg_befehl(ffmpeg, quelle, spuren, ziel, titel=None):
    """Aufruf, der Original und vier Spuren zur MP4 zusammenfügt (moov am Ende, damit das Verzeichnis anhängbar ist)."""
    cmd = list(ffmpeg) + ["-v", "error", "-y", "-i", quelle]
    for s in spuren:
        cmd += ["-i", s]
    return cmd + ["-map", "0:a:0", "-map", "1:a", "-map", "2:a", "-map", "3:a", "-map", "4:a",
                  "-c:a", "aac", "-b:a", "256k", "-ar", "44100", "-ac", "2", "-map_metadata", "0",
                  "-disposition:a:0", "default", "-disposition:a:1", "0", "-disposition:a:2", "0",
                  "-disposition:a:3", "0", "-disposition:a:4", "0"] + (["-metadata", f"title={titel}"] if titel else []) + \
        ["-f", "mp4", ziel]


def bauen(ffmpeg, quelle, spuren, ziel, **kw):
    """Stem-Datei nach „ziel“ schreiben. ffmpeg = Aufruf als Liste, z. B. ["nice", "-n", "19", "ffmpeg"]."""
    for s in spuren:
        if not os.path.exists(s):
            raise RuntimeError(f"Spur fehlt: {os.path.basename(s)}")
    r = subprocess.run(ffmpeg_befehl(ffmpeg, quelle, spuren, ziel, titel_von(ffmpeg, quelle, **kw)), capture_output=True,
                       text=True, errors="replace", **kw)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + (r.stderr.strip().splitlines() or ["?"])[-1][:160])
    manifest_einfuegen(ziel)
    return ziel


AAC_OPT = ["-c:a", "aac", "-b:a", "256k", "-ar", "44100", "-ac", "2"]


def spur_kodieren(ffmpeg, eingang, ziel, **kw):
    """Eine einzelne Tonspur genau so wie in ffmpeg_befehl nach AAC wandeln (für bauen_parallel). → ziel"""
    r = subprocess.run(list(ffmpeg) + ["-v", "error", "-y", "-i", eingang, "-map", "0:a:0", "-vn"] + AAC_OPT + ["-f", "mp4", ziel],
                       capture_output=True, text=True, errors="replace", **kw)
    if r.returncode != 0 or not os.path.exists(ziel):
        raise RuntimeError("ffmpeg: " + ((r.stderr or "").strip().splitlines() or ["?"])[-1][:160])
    return ziel


def bauen_parallel(ffmpeg, quelle, spuren, ziel, original_aac=None, **kw):
    """Wie bauen(), nur schneller (am PC): jede Spur wird in einem eigenen ffmpeg zugleich nach AAC gewandelt und
    danach ohne neues Kodieren zusammengesetzt. Der AAC-Kodierer ist je Spur derselbe wie in bauen() – der Ton in der
    Datei ist bitgenau gleich (Test: tests/stems_pc_test.py). original_aac: die Original-Spur ist schon fertig gewandelt
    (zynstems.py macht das, während die Grafikkarte trennt). Auf dem Zynthian bleibt es bei bauen() – ein Prozess,
    wenig Last."""
    import concurrent.futures
    for s in spuren:
        if not os.path.exists(s):
            raise RuntimeError(f"Spur fehlt: {os.path.basename(s)}")
    ordner = os.path.dirname(os.path.abspath(ziel))
    aufgaben = [] if original_aac and os.path.exists(original_aac) else [(quelle, os.path.join(ordner, "spur0.m4a"))]
    aufgaben += [(s, os.path.join(ordner, f"spur{i + 1}.m4a")) for i, s in enumerate(spuren)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(len(aufgaben), os.cpu_count() or 2))) as pool:
        for f in [pool.submit(spur_kodieren, ffmpeg, e, z, **kw) for e, z in aufgaben]:
            f.result()
    teile = [original_aac if original_aac and os.path.exists(original_aac) else os.path.join(ordner, "spur0.m4a")]
    teile += [os.path.join(ordner, f"spur{i + 1}.m4a") for i in range(len(spuren))]
    cmd = list(ffmpeg) + ["-v", "error", "-y"]
    for t in teile:
        cmd += ["-i", t]
    cmd += ["-i", quelle]
    for i in range(len(teile)):
        cmd += ["-map", f"{i}:a:0"]
    cmd += ["-c", "copy", "-map_metadata", str(len(teile))]
    for i in range(len(teile)):
        cmd += [f"-disposition:a:{i}", "default" if i == 0 else "0"]
    titel = titel_von(ffmpeg, quelle, **kw)
    cmd += (["-metadata", f"title={titel}"] if titel else []) + ["-f", "mp4", ziel]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", **kw)
        if r.returncode != 0:
            raise RuntimeError("ffmpeg: " + ((r.stderr or "").strip().splitlines() or ["?"])[-1][:160])
    finally:
        for t in teile[1:] + ([] if original_aac else teile[:1]):
            try:
                os.remove(t)
            except OSError:
                pass
    manifest_einfuegen(ziel)
    return ziel


def boxen(data, start, ende):
    """Top-Level-Boxen eines MP4-Bereichs: [(typ, anfang, groesse)]"""
    out, i = [], start
    while i + 8 <= ende:
        size, typ = struct.unpack(">I4s", data[i:i + 8])
        kopf = 8
        if size == 1:
            size = struct.unpack(">Q", data[i + 8:i + 16])[0]
            kopf = 16
        elif size == 0:
            size = ende - i
        out.append((typ.decode("latin-1"), i, size, kopf))
        i += size
    return out


def manifest_einfuegen(pfad):
    """NI-Stem-Manifest (Box „stem“ in moov/udta) anhängen. Steht moov am Dateiende, verschiebt das Einfügen keine
    Audiodaten und die Offsets bleiben gültig; steht es vorn, wird es zuerst ans Ende gelegt (siehe unten)."""
    manifest = {
        "version": 1,
        "mastering_dsp": {
            "compressor": {"enabled": False, "input_gain": 0.5, "output_gain": 0.5, "threshold": 0, "dry_wet": 50,
                           "attack": 0.003, "release": 0.3, "ratio": 3, "hp_cutoff": 300},
            "limiter": {"enabled": False, "threshold": 0, "ceiling": -0.35, "release": 0.05},
        },
        "stems": [{"name": n, "color": c} for n, c in STEMS],
    }
    js = json.dumps(manifest, separators=(",", ":")).encode("utf-8")
    stem_box = struct.pack(">I", 8 + len(js)) + b"stem" + js
    with open(pfad, "rb") as f:
        data = bytearray(f.read())
    top = boxen(data, 0, len(data))
    moov = next((b for b in top if b[0] == "moov"), None)
    if not moov or moov[3] != 8:
        raise RuntimeError("Die MP4 hat kein brauchbares Inhaltsverzeichnis (moov) – Manifest nicht einfügbar")
    if moov[1] + moov[2] != len(data):
        # Manche ffmpeg-Fassungen schreiben moov an den Anfang. Dann wandert es ans Ende; an seiner alten Stelle bleibt
        # ein gleich großer Platzhalter („free“) – so verschiebt sich kein Ton, und alle Offsets bleiben gültig.
        _, m_anf, m_gr, _ = moov
        inhalt = bytes(data[m_anf:m_anf + m_gr])
        data[m_anf:m_anf + m_gr] = struct.pack(">I", m_gr) + b"free" + bytes(m_gr - 8)
        data.extend(inhalt)
        moov = ("moov", len(data) - m_gr, m_gr, 8)
    _, m_anf, m_gr, _ = moov
    kinder = boxen(data, m_anf + 8, m_anf + m_gr)
    udta = next((b for b in kinder if b[0] == "udta"), None)
    if udta and udta[3] == 8:
        _, u_anf, u_gr, _ = udta
        ende_udta = u_anf + u_gr
        data[ende_udta:ende_udta] = stem_box
        struct.pack_into(">I", data, u_anf, u_gr + len(stem_box))
        struct.pack_into(">I", data, m_anf, m_gr + len(stem_box))
    else:
        neu = struct.pack(">I", 8 + len(stem_box)) + b"udta" + stem_box
        data.extend(neu)
        struct.pack_into(">I", data, m_anf, m_gr + len(neu))
    with open(pfad + ".neu", "wb") as f:
        f.write(data)
    os.replace(pfad + ".neu", pfad)
