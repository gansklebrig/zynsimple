# -*- coding: utf-8 -*-
"""
ZynSimple – Klangteppich: echte Aufnahmen

Die Instrumente kommen aus der Klangsammlung von Barden Beats (imrestales.de, Ordner klang/ und amb/):
  VSCO 2 CE und VCSL von Versilian Studios (CC0, gemeinfrei), FluidR3 von Frank Wen (CC BY 3.0, aufbereitet von
  Benjamin Gleitzman), Geräusch-Schleifen aus Blanket/Noisekun/Moodist (CC0, gemeinfrei bzw. CC BY) – siehe
  klang/LIZENZ-AUFNAHMEN.txt. Nichts davon liegt im ZynSimple-Repo.

Woher: zuerst die Kopie von Barden Beats auf dem Gerät (/zynthian/zynthian-my-data/imres/seite), sonst einzeln von
GitHub (nicht im Auftritts-Modus). Vorbereitet wird einmal im Hintergrund (ffmpeg → 16 bit, mono, 48 kHz; Stille vorn
weg, Pegel angeglichen, bei gehaltenen Instrumenten eine Schleife mit Überblendung eingebacken) und im Daten-Ordner
abgelegt (.klangkern/proben, rund 40 MB). Während gespielt wird, ruht das Vorbereiten.

Der Klangkern lädt die fertigen Dateien selbst (Befehle M und B); solange ein Instrument nicht bereit ist, spielt die
gerechnete Fassung.
"""
import json
import logging
import os
import shutil
import subprocess
import time
import urllib.request

log = logging.getLogger("zynsimple")

BUEHNE = os.environ.get("ZS_KLANG_BUEHNE", "/zynthian/zynthian-my-data/imres/seite")
GITHUB = "https://raw.githubusercontent.com/gansklebrig/Imres-tales-Public/main/"
SPIELT = "/run/zynsimple-spielt"
RATE = 48000


def _s(name, halt, noten, korr, by=False):
    return {"name": name, "halt": halt, "noten": noten, "korr": korr, "lizenz": "CC BY 3.0" if by else "CC0"}


def _a(name, datei, lizenz="CC0", sek=30.0):
    return {"name": name, "datei": datei, "schleife": True, "lizenz": lizenz, "sek": sek}


# Instrumente: Kürzel = Dateiname in klang/ (kuerzel_<MIDI-Note>.mp3) · halt = Schleife (gehaltener Ton)
# Töne mit mindestens 4 Halbtönen Abstand (reicht, und spart Platz); korr = Verstimmung der Aufnahme in Cent (aus Barden Beats)
INSTRUMENTE = {
    "vc": _s("Cello", True, [36, 40, 47, 53, 57, 64, 71, 77], {40: -4}),
    "vctrem": _s("Cello Tremolo", True, [36, 40, 50, 57, 64, 71, 77], {36: -6, 40: -6, 50: -6, 57: -5}),
    "geige": _s("Geige", True, [55, 60, 64, 69, 76, 81, 88, 93], {60: 22, 64: 7, 76: 7, 88: 8}),
    "vlntrem": _s("Geigen Tremolo", True, [55, 59, 69, 76, 83], {55: -10, 59: -10}),
    "bra": _s("Bratsche", True, [48, 54, 60, 66, 72, 78, 84], {72: -7}, by=True),
    "kb": _s("Kontrabass", True, [28, 34, 38, 42, 49, 56], {38: 7, 56: -6}),
    "aah": _s("Chor Aah", True, [48, 54, 60, 66, 72, 78], {48: -21, 54: -25, 60: -14, 66: -12}, by=True),
    "ooh": _s("Chor Ooh", True, [48, 54, 60, 66, 72, 78], {}, by=True),
    "stimme": _s("Gesang", True, [57, 63, 69, 75, 81, 87], {87: -10}, by=True),
    "fl": _s("Flöte", True, [60, 64, 69, 76, 81, 88, 93], {}),
    "bfl": _s("Blockflöte", True, [60, 66, 72, 78, 84, 90, 96], {60: 5, 66: 6, 72: 5, 78: 8, 84: 7, 90: 7, 96: 6}, by=True),
    "shaku": _s("Shakuhachi", True, [55, 61, 67, 73, 79], {}, by=True),
    "oka": _s("Okarina", True, [60, 66, 72, 78, 84, 90], {}, by=True),
    "pan": _s("Panflöte", True, [60, 66, 72, 78, 84, 90], {}, by=True),
    "orgel": _s("Orgel", True, [36, 48, 60, 72, 84, 96], {36: -10}),
    "rorg": _s("Renaissance-Orgel", True, [36, 44, 52, 60, 68, 76, 84], {}),
    "akk": _s("Akkordeon", True, [53, 59, 65, 71, 77, 83, 89], {53: 8, 59: 8, 83: 6, 89: 11}, by=True),
    "psab": _s("Streichpsalter", True, [70, 74, 78, 82, 86, 90], {}),
    "eh": _s("Englischhorn", True, [52, 58, 64, 70, 76], {64: -9, 70: -7, 76: -8}, by=True),
    "klar": _s("Klarinette", True, [50, 58, 62, 70, 74, 82, 86], {86: 6}),
    "horn": _s("Horn", True, [36, 43, 50, 57], {50: -4}),
    "didge": _s("Didgeridoo", True, [37], {}),
    "glas": _s("Weingläser", True, [75, 86], {75: 35, 86: 12}),
    "pizz": _s("Pizzicato", False, [36, 42, 48, 54, 60, 66, 72, 78, 84], {42: 9, 48: 10, 54: 8, 60: 5, 66: 10, 72: 16,
                                                                           78: 12}, by=True),
    "cel": _s("Celesta", False, [60, 66, 72, 78, 84, 90, 96, 102, 108], {84: 10, 96: 6, 102: 6, 108: 6}, by=True),
    "glock": _s("Glockenspiel", False, [79, 84, 91, 96, 103, 108], {79: 8, 84: 12, 91: 12, 96: 15, 103: 16, 108: 24}),
    "spiel": _s("Spieluhr", False, [60, 66, 72, 78, 84, 90, 96, 102], {}, by=True),
    "kal": _s("Kalimba", False, [60, 66, 72, 78, 84, 90, 96], {60: -12}, by=True),
    "mbira": _s("Mbira", False, [46, 50, 55, 60, 65, 70, 74], {46: -12, 50: -26, 55: -9, 65: -13, 70: -29, 74: -6}),
    "hglo": _s("Handglocken", False, [60, 68, 76, 84, 92], {60: 14}),
    "rgl": _s("Röhrenglocken", False, [60, 66, 72, 78], {}, by=True),
    "mar": _s("Marimba", False, [45, 51, 57, 63, 69, 75, 81, 87, 93], {}, by=True),
    "fharfe": _s("Harfe", False, [36, 44, 52, 60, 68, 76, 84, 92], {36: 9, 76: -6}),
    "hack": _s("Hackbrett", False, [48, 54, 60, 66, 72, 78, 84, 90, 96], {66: 5, 72: 7}, by=True),
    "koto": _s("Koto", False, [48, 54, 60, 66, 72, 78, 84, 90], {}, by=True),
    "sitar": _s("Sitar", False, [48, 54, 60, 66, 72, 78, 84], {}, by=True),
    "zit": _s("Zither", False, [47, 51, 56, 61, 66, 71, 75, 80], {61: 38, 66: -12}),
    "psa": _s("Psalter", False, [70, 74, 78, 82, 86, 90], {}),
}
# Geräusch-Schleifen für die Atmosphäre
SCHLEIFEN = {
    "s_wind": _a("Wind", "klang/k_wind.mp3"),
    "s_regen": _a("Regen", "klang/k_regen.mp3", "CC BY"),
    "s_wellen": _a("Wellen", "klang/k_wellen.mp3", "CC BY"),
    "s_feuer": _a("Kaminfeuer", "klang/k_feuer.mp3", "gemeinfrei"),
    "s_tropfstein": _a("Tropfsteinhöhle", "amb/a_tropfstein.mp3"),
    "s_klangschale": _a("Klangschale", "amb/a_klangschale.mp3"),
    "s_tempel": _a("Tempel", "amb/a_gesang.mp3"),
}
# Feste Reihenfolge = Satz-Nummer im Klangkern (nie umsortieren, nur hinten anfügen)
REIHE = list(INSTRUMENTE) + list(SCHLEIFEN)
# Atmosphäre: welche gerechnete Art durch welche Aufnahme ersetzt wird
ATMO_AUFNAHME = {"wind": "s_wind", "regen": "s_regen", "meer": "s_wellen", "knistern": "s_feuer", "tropfen": "s_tropfstein"}


def nummer(kuerzel):
    return REIHE.index(kuerzel) if kuerzel in REIHE else -1


def ordner(basis):
    return os.path.join(basis, "proben")


def _quellen(kuerzel):
    """[(relativer Pfad in Barden Beats, Note oder None)]"""
    if kuerzel in INSTRUMENTE:
        return [(f"klang/{kuerzel}_{n}.mp3", n) for n in INSTRUMENTE[kuerzel]["noten"]]
    return [(SCHLEIFEN[kuerzel]["datei"], None)]


def fertig(basis, kuerzel):
    """Liste der Zonen (dict) – oder None, wenn noch nicht vorbereitet."""
    try:
        with open(os.path.join(ordner(basis), kuerzel, "zonen.json"), encoding="utf-8") as f:
            z = json.load(f)
        if z and all(os.path.isfile(os.path.join(ordner(basis), kuerzel, x["datei"])) for x in z):
            return z
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def stand(basis):
    """(fertig, gesamt)"""
    return sum(1 for k in REIHE if fertig(basis, k)), len(REIHE)


def _holen(rel, ziel_ordner, download_erlaubt):  # hintergrund – nur im Faden „zs-klang-proben“
    lokal = os.path.join(BUEHNE, rel)
    if os.path.isfile(lokal):
        return lokal
    if not download_erlaubt:
        return None
    os.makedirs(ziel_ordner, exist_ok=True)
    ziel = os.path.join(ziel_ordner, "quelle-" + os.path.basename(rel))
    if os.path.isfile(ziel):
        return ziel
    try:
        with urllib.request.urlopen(GITHUB + rel, timeout=30) as r:
            daten = r.read(20 * 1024 * 1024)
        with open(ziel + ".teil", "wb") as f:
            f.write(daten)
        os.replace(ziel + ".teil", ziel)
        return ziel
    except Exception as e:
        log.info(f"Klangteppich: {rel} nicht geladen ({e})")
        return None


def _dekodieren(pfad, sek=None):  # hintergrund
    import numpy as np
    cmd = ["nice", "-n", "19", "ffmpeg", "-v", "error", "-i", pfad, "-ac", "1", "-ar", str(RATE)]
    if sek:
        cmd += ["-t", str(sek)]
    cmd += ["-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=120)
    if r.returncode != 0 or len(r.stdout) < 2000:
        raise RuntimeError((r.stderr or b"").decode("utf-8", "replace")[-200:] or "leer")
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _schleife(x, halt):
    """Stille vorn weg; bei gehaltenen Tönen eine Schleife im ruhigen Teil, Übergang eingebacken.
    → (x, schleife_an, schleife_ende)"""
    import numpy as np
    a = np.abs(x)
    schwelle = max(1e-4, a.max() * 0.02)
    start = int(np.argmax(a > schwelle))
    x = x[max(0, start - 64):]
    n = len(x)
    if not halt or n < RATE * 0.8:
        ende = int(np.nonzero(np.abs(x) > a.max() * 0.002)[0][-1]) + 1 if np.any(np.abs(x) > a.max() * 0.002) else n
        return x[:max(ende, 256)], 0, 0
    # Schleife: im ruhigen Mittelteil (nach dem Anschlag, vor dem Ausklang)
    le = int(n * 0.86)
    ls_ziel = int(max(RATE * 0.35, n * 0.42))
    fenster = 512
    ref = x[le - fenster:le]
    best, best_k = -1e9, ls_ziel
    for k in range(max(fenster, ls_ziel - 1200), min(le - RATE // 4, ls_ziel + 1200)):
        seg = x[k - fenster:k]
        c = float(np.dot(seg, ref)) / (float(np.linalg.norm(seg) * np.linalg.norm(ref)) + 1e-9)
        if c > best:
            best, best_k = c, k
    ls = best_k
    cf = min(int(RATE * 0.12), (le - ls) // 3)
    if cf > 32:
        t = np.linspace(0, 1, cf, dtype=np.float32)
        aus, ein = np.sqrt(1 - t), np.sqrt(t)
        x = x.copy()
        x[le - cf:le] = x[le - cf:le] * aus + x[ls - cf:ls] * ein
    return x[:le + 4], ls, le


def _schleife_ganz(x):
    """Geräusch-Schleife: Ende weich in den Anfang blenden (nahtlos im Kreis)."""
    import numpy as np
    cf = min(int(RATE * 1.0), len(x) // 4)
    t = np.linspace(0, 1, cf, dtype=np.float32)
    y = x[cf:].copy()
    y[-cf:] = x[-cf:] * np.sqrt(1 - t) + x[:cf] * np.sqrt(t)
    return y


def vorbereiten(basis, kuerzel, download_erlaubt=True):  # hintergrund – Faden „zs-klang-proben“
    """Ein Instrument (oder eine Schleife) vorbereiten. → True, wenn fertig."""
    import numpy as np
    if fertig(basis, kuerzel):
        return True
    ziel = os.path.join(ordner(basis), kuerzel)
    teil = ziel + ".teil"
    shutil.rmtree(teil, ignore_errors=True)
    os.makedirs(teil, exist_ok=True)
    zonen = []
    info = INSTRUMENTE.get(kuerzel) or SCHLEIFEN[kuerzel]
    roh = []
    for rel, note in _quellen(kuerzel):
        q = _holen(rel, os.path.join(ordner(basis), "_quellen"), download_erlaubt)
        if not q:
            continue
        try:
            x = _dekodieren(q, info.get("sek"))
        except Exception as e:
            log.info(f"Klangteppich: {rel} nicht lesbar ({e})")
            continue
        roh.append((rel, note, x))
    if not roh:
        shutil.rmtree(teil, ignore_errors=True)
        return False
    # Pegel angleichen: alle Zonen eines Instruments gleich laut (RMS der lauten Stelle), Spitze höchstens −1 dB
    pegel = []
    for _, _, x in roh:
        b = max(256, len(x) // 20)
        rms = [float(np.sqrt(np.mean(x[i:i + b] ** 2))) for i in range(0, max(1, len(x) - b), b)]
        pegel.append(max(rms) if rms else 1e-3)
    ziel_rms = float(np.median(pegel))
    for (rel, note, x), p in zip(roh, pegel):
        if note is None:
            x = _schleife_ganz(x)
            ls, le = 1, len(x)
        else:
            x, ls, le = _schleife(x, info["halt"])
        x = x * (ziel_rms / max(p, 1e-4)) * (0.35 / max(ziel_rms, 1e-4))
        spitze = float(np.max(np.abs(x))) or 1.0
        if spitze > 0.89:
            x = x * (0.89 / spitze)
        datei = f"{note if note is not None else 'schleife'}.raw"
        (np.clip(x, -1, 1) * 32767).astype("<i2").tofile(os.path.join(teil, datei))
        zonen.append({"datei": datei, "note": note if note is not None else 60,
                      "korr": float(info.get("korr", {}).get(note, 0) or 0), "ls": int(ls), "le": int(le)})
    with open(os.path.join(teil, "zonen.json"), "w", encoding="utf-8") as f:
        json.dump(zonen, f)
    shutil.rmtree(ziel, ignore_errors=True)
    os.replace(teil, ziel)
    return True


def alle_vorbereiten(basis, melden=None, darf=None):  # hintergrund – Faden „zs-klang-proben“
    """Alles vorbereiten, was fehlt. darf() → False = jetzt nicht (Auftritt, gespielt wird) – dann wartet es.
    → Anzahl neu fertiger."""
    melden = melden or (lambda *a: None)
    if not shutil.which("ffmpeg"):
        melden("ffmpeg fehlt – echte Aufnahmen später")
        return 0
    try:                                               # Platz: rund 80 MB – nur mit reichlich Luft auf der Karte
        os.makedirs(ordner(basis), exist_ok=True)
        if shutil.disk_usage(ordner(basis)).free < 1.5e9:
            melden("Echte Aufnahmen: zu wenig Platz (unter 1,5 GB frei)")
            return 0
    except OSError:
        pass
    neu = 0
    for k in REIHE:
        if fertig(basis, k):
            continue
        while darf is not None and not darf():
            time.sleep(5)
        try:
            from . import auftritt
            dl = not auftritt.an()
        except Exception:
            dl = True
        if vorbereiten(basis, k, download_erlaubt=dl):
            neu += 1
        melden(f"Echte Aufnahmen: {stand(basis)[0]}/{len(REIHE)}")
    shutil.rmtree(os.path.join(ordner(basis), "_quellen"), ignore_errors=True)       # geladene MP3 wieder weg
    return neu


def lade_befehle(basis, kuerzel):
    """Befehle für den Klangkern (M je Zone, dann B) – oder [] wenn nicht fertig."""
    z = fertig(basis, kuerzel)
    n = nummer(kuerzel)
    if not z or n < 0:
        return []
    o = os.path.join(ordner(basis), kuerzel)
    out = [f"M {n} {k} {x['note']} {x['korr']} {x['ls']} {x['le']} {os.path.join(o, x['datei'])}"
           for k, x in enumerate(z[:24])]
    out.append(f"B {n} {min(24, len(z))}")
    return out


def spielt_gerade():
    try:
        return time.time() - os.path.getmtime(SPIELT) < 180
    except OSError:
        return False
