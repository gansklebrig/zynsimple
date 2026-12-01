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
