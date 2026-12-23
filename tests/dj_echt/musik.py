#!/usr/bin/env python3
"""Test-Musik für den Echt-Test: künstliche Tracks mit bekanntem Tempo und bekannter Tonart (Kick auf jedem Schlag, Bass
auf den Achteln dazwischen, Akkord-Fläche, Hi-Hats), sauber nach Interpret/Album sortiert – dazu Stem-Titel und
absichtlich schwierige Dateien (sehr lange Namen, Umlaute, Emoji, kaputte Datei, leere Datei).
Aufruf: musik.py <Ordner>"""
import os
import subprocess
import sys
import wave

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
SR = 44100
TON = {"C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}
# (Interpret, Album, Titel, BPM, Tonart, Moll?, Sekunden, Format)
TRACKS = [
    ("Barradin", "Glutnacht", "Funkenflug", 124, "A", True, 130, "flac"),
    ("Barradin", "Glutnacht", "Kohle und Gold", 126, "E", True, 120, "flac"),
    ("Barradin", "Glutnacht", "Letzte Asche", 128, "C", False, 120, "mp3"),
    ("Waldrausch", "Moosgrund", "Farn", 138, "D", True, 120, "mp3"),
    ("Waldrausch", "Moosgrund", "Unterholz bei Nacht", 145, "G", True, 120, "mp3"),
    ("Waldrausch", "Pilzkönig", "Sporen", 150, "F", True, 120, "flac"),
    ("Das unendlich lange Künstlernamen-Orchester feat. Die Übergröße", "Ein Album mit einem wirklich sehr langen Titel (Deluxe Remastered Edition 2026)",
     "Dieser Titel ist absichtlich viel zu lang, damit man sieht, was die Ansicht damit macht (Extended Club Mix)", 122, "Bb", False, 110, "mp3"),
    ("Ömer & Söhne", "Größe ☀", "Süße Straße – für Élodie", 95, "Gb", False, 110, "flac"),
    ("Downtempo Kollektiv", "Halbe Kraft", "Langsam", 84, "A", False, 110, "mp3"),
    ("Downtempo Kollektiv", "Halbe Kraft", "Noch langsamer", 76, "D", False, 110, "mp3"),
    ("Dark Pilz", "Mycel", "Darkpsy One", 160, "E", True, 120, "mp3"),
    ("Dark Pilz", "Mycel", "Darkpsy Two", 165, "Gb", True, 120, "mp3"),
]
STEMS = [("Barradin", "Glutnacht", "Stem-Lied", 125, "A", True, 100)]


def spur(bpm, ton, moll, sek):
    """→ dict der vier Spuren (Drums, Bass, Melodie, Gesang), je float32 mono"""
    n = int(sek * SR)
    t = np.arange(n, dtype=np.float32) / SR
    schlag = 60.0 / bpm
    ph = np.mod(t, schlag)
    kick = np.sin(2 * np.pi * (50 * ph + 18 * (1 - np.exp(-ph * 30)))) * np.exp(-ph * 9) * 0.8
    ph8 = np.mod(t + schlag / 2, schlag)
    rng = np.random.default_rng(int(bpm * 10))
    hat = rng.standard_normal(n).astype(np.float32) * np.exp(-ph8 * 60) * 0.12
    takt = np.floor(t / (schlag * 4)).astype(int)
    stufen = np.array([0, 5, 3, 4] if moll else [0, 7, 9, 5])           # einfache Folge, bleibt in der Tonart
    grund = 48 + TON[ton] + np.array([0, 8, 3, 10] if moll else stufen)[takt % 4]
    f = 440 * 2 ** ((grund - 69) / 12.0)
    phase = 2 * np.pi * np.cumsum(f / 2) / SR
    ph4 = np.mod(t, schlag / 4)
    bass = np.tanh(2 * np.sin(phase)) * np.exp(-ph4 * 6) * (ph > schlag / 4 * 0.98) * 0.35
    terz = np.where(np.isin(takt % 4, [0]) & moll, 3, 4)
    mel = sum(np.sin(2 * phase * 2 ** ((i) / 12.0)) for i in (0, 7)) * 0.10 + np.sin(2 * phase * 2 ** (terz / 12.0)) * 0.10
    ges = np.sin(4 * phase + 3 * np.sin(2 * np.pi * 5 * t)) * 0.08 * (takt % 8 >= 4)
    ein = np.clip(t / 2, 0, 1)
    return {"drums": (kick + hat).astype(np.float32), "bass": bass.astype(np.float32), "melodie": (mel * ein).astype(np.float32),
            "gesang": ges.astype(np.float32)}


def wav(pfad, mono):
    x = (np.clip(mono, -1, 1) * 32000).astype(np.int16)
    with wave.open(pfad, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.repeat(x, 2).tobytes())


def sauber(s):
    return s.replace("/", "-").replace(":", "-")[:120]


def main(ziel):
    os.makedirs(ziel, exist_ok=True)
    tmp = os.path.join(ziel, "..", ".musik-tmp")
    os.makedirs(tmp, exist_ok=True)
    for k, (kuenstler, album, titel, bpm, ton, moll, sek, fmt) in enumerate(TRACKS):
        ordner = os.path.join(ziel, sauber(kuenstler), sauber(album))
        os.makedirs(ordner, exist_ok=True)
        z = os.path.join(ordner, f"{k + 1:02d} {sauber(titel)}.{fmt}")
        if os.path.exists(z):
            continue
        s = spur(bpm, ton, moll, sek)
        w = os.path.join(tmp, "a.wav")
        wav(w, sum(s.values()) * 0.6)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", w, "-metadata", f"artist={kuenstler}", "-metadata", f"album={album}",
                        "-metadata", f"title={titel}", "-metadata", f"track={k + 1}"] +
                       (["-b:a", "192k"] if fmt == "mp3" else []) + [z], check=True)
    sys.path.insert(0, os.path.join(HIER, "..", "..", "dj", "pc"))
    import stemdatei
    for kuenstler, album, titel, bpm, ton, moll, sek in STEMS:
        z = os.path.join(ziel, "Stems", f"{kuenstler} - {titel}.stem.mp4")
        if os.path.exists(z):
            continue
        os.makedirs(os.path.dirname(z), exist_ok=True)
        s = spur(bpm, ton, moll, sek)
        teile = []
        for name in ("drums", "bass", "melodie", "gesang"):
            p = os.path.join(tmp, name + ".wav"); wav(p, s[name] * 0.6); teile.append(p)
        q = os.path.join(tmp, "summe.wav"); wav(q, sum(s.values()) * 0.6)
        q2 = os.path.join(tmp, "summe.flac")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", q, "-metadata", f"artist={kuenstler}", "-metadata",
                        f"album={album}", "-metadata", f"title={titel}", q2], check=True)
        stemdatei.bauen(["ffmpeg"], q2, teile, z)
    kaputt = os.path.join(ziel, "Kaputt")
    os.makedirs(kaputt, exist_ok=True)
    open(os.path.join(kaputt, "leer.mp3"), "wb").close()
    with open(os.path.join(kaputt, "muell.flac"), "wb") as f:
        f.write(os.urandom(200000))
    subprocess.run(["rm", "-rf", tmp])


if __name__ == "__main__":
    main(sys.argv[1])
