#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: Tempo (BPM), Tonart und Lautheit aller Titel im Hintergrund ermitteln.

Sucht in der Mixxx-Bibliothek Titel ohne BPM oder ohne Tonart, hört sich je Titel 90 Sekunden aus der Mitte an
und trägt die Werte in die Bibliothek ein – nur was fehlt (Werte aus den Dateiangaben bleiben unangetastet).
Mixxx verfeinert das Tempo beim ersten Laden ins Deck ohnehin noch mit seinem Beatgrid.

Lautheit (seit 7.2, für „Lautstärke angleichen“): ganzer Titel nach EBU R128 (ffmpeg ebur128, dieselbe Messung wie
Mixxx' ReplayGain 2 mit libebur128). Eingetragen wird library.replaygain wie Mixxx selbst: als linearer Faktor
10^((−18 − LUFS) / 20), Bezug −18 LUFS – nur bei Titeln ohne Wert. So sind auch Titel, die noch nie im Deck lagen,
beim ersten Abspielen schon angeglichen.

Rücksicht: niedrigste Priorität; ruht, solange gespielt wird (DJ-Pult, Barden Beats, Tekk-Maschine, Bard Hero,
oder Ton/MIDI im Mischpult) – und schreibt nur, solange Mixxx nicht läuft,
und pausiert auch auf der Barden-Beats-Bühne. Abschaltbar: Einstellungen → DJ-Pult → „Titel automatisch analysieren“.
Status: /tmp/zynsimple-analyse.json
"""
import json
import os
import sqlite3
import subprocess
import sys
import time

import numpy as np

DATEN = "/zynthian/zynthian-my-data/dj"
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
ZS_JSON = "/zynthian/zynthian-my-data/zynsimple/zynsimple.json"
STATUS = "/tmp/zynsimple-analyse.json"
GEMERKT = os.path.join(DATEN, ".analyse-erledigt.json")
SR = 11025

TON = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
# Krumhansl-Kessler-Profile
DUR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MOLL = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

status = {"aktiv": True, "pause": False, "offen": 0, "fertig": 0, "aktuell": "", "t": 0}


def schreiben(**kw):
    status.update(kw)
    status["t"] = int(time.time())
    try:
        with open(STATUS + ".neu", "w", encoding="utf-8") as f:
            json.dump(status, f, ensure_ascii=False)
        os.replace(STATUS + ".neu", STATUS)
    except OSError:
        pass


def einstellung_an():
    try:
        with open(ZS_JSON, encoding="utf-8") as f:
            return bool(json.load(f).get("dj_analyse", True))
    except Exception:
        return True


# Programme, in denen gespielt wird – solange eines läuft, ruht die Hintergrund-Arbeit
SPIEL_DIENSTE = ("zynsimple-dj", "imres-buehne", "tekk-maschine", "bard-hero")
# Das Mischpult meldet hier alle 10 s, wenn Ton anliegt oder MIDI gespielt wird (zynsimple/__init__.py)
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
# „Über Nacht analysieren“ (☰ im DJ-Pult): dann zählt Ton/MIDI im Mischpult nicht als Spielen (ein offener
# Eingang würde sonst die ganze Nacht blockieren). Die Datei verschwindet von selbst, wenn alles fertig ist.
NACHT = os.environ.get("ZS_NACHT", "/zynthian/zynthian-my-data/dj/.nacht-analyse")
SPIELT_RUHE = 180            # so viele Sekunden nach dem letzten Ton gilt das Mischpult noch als „es wird gespielt“

# Von Hand pausiert (Zentrale → Im Hintergrund → „Pausieren“): in der Datei steht, bis wann (Unix-Zeit; 0 = bis
# jemand „Weitermachen“ tippt). Abgelaufene Pausen räumen sich selbst weg.
HAND_PAUSE = os.environ.get("ZS_HAND_PAUSE", "/zynthian/zynthian-my-data/dj/.hintergrund-pause")


def hand_pause(jetzt=None):
    """None = nicht pausiert · sonst die Endzeit (0 = ohne Ende)."""
    try:
        with open(HAND_PAUSE, encoding="utf-8") as f:
            bis = int(float(f.read().strip() or 0))
    except OSError:
        return None
    except ValueError:
        bis = 0
    if bis and (jetzt if jetzt is not None else time.time()) >= bis:
        try:
            os.remove(HAND_PAUSE)
        except OSError:
            pass
        return None
    return bis


def hand_pause_text(bis):
    return "von dir pausiert" + (time.strftime(" bis %H:%M", time.localtime(bis)) if bis else "")


def wird_gespielt():
    """DJ-Pult, Barden Beats, Tekk-Maschine oder Bard Hero laufen – oder im Mischpult klingt gerade etwas."""
    if os.path.exists(AUFTRITT):              # Auftritts-Modus: den ganzen Abend Ruhe
        return True
    try:
        if subprocess.call(["systemctl", "is-active", "-q"] + list(SPIEL_DIENSTE),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
            return True
    except OSError:
        pass
    try:
        if not os.path.exists(NACHT) and time.time() - os.path.getmtime(SPIELT) < SPIELT_RUHE:
            return True
    except OSError:
        pass
    try:
        return subprocess.call(["pgrep", "-x", "mixxx"], stdout=subprocess.DEVNULL) == 0
    except OSError:
        return False


def warum_pause():
    """Kurzer Grund, warum gerade nicht analysiert wird (für die Anzeige) – leer = es darf gerechnet werden."""
    bis = hand_pause()
    if bis is not None:
        return hand_pause_text(bis)
    if os.path.exists(AUFTRITT):
        return "Auftritts-Modus"
    try:
        if subprocess.call(["pgrep", "-x", "mixxx"], stdout=subprocess.DEVNULL) == 0:
            return "DJ-Pult ist offen"
    except OSError:
        pass
    try:
        if subprocess.call(["systemctl", "is-active", "-q"] + list(SPIEL_DIENSTE),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
            return "ein anderes Programm läuft"
    except OSError:
        pass
    return "im Mischpult wird gespielt"


# Nach der Nacht-Analyse ausschalten? (Zentrale → Im Hintergrund, DJ-Pult → 🌙 Nacht-Analyse)
AUS_WAHL = os.environ.get("ZS_NACHT_AUS", os.path.join(DATEN, ".nacht-ausschalten"))   # „bpm“ oder „alles“ (mit Stems)
AUS_GLEICH = os.environ.get("ZS_NACHT_AUS_GLEICH", "/run/zynsimple-nacht-aus")       # Countdown läuft – löschen = abbrechen
AUS_WARTEN = 120
BEFEHL = "/usr/local/bin/zynsimple-dj"
STEMS_STATUS = "/tmp/zynsimple-stems.json"


def aus_wahl():
    try:
        with open(AUS_WAHL, encoding="utf-8") as f:
            w = f.read().strip()
        return w if w in ("bpm", "alles") else ""
    except OSError:
        return ""


def stems_offen():
    """Wie viele Titel warten noch auf Stems? (nur, wenn der Stem-Dienst gerade lebt)"""
    try:
        with open(STEMS_STATUS, encoding="utf-8") as f:
            st = json.load(f)
        if time.time() - float(st.get("t", 0)) > 900:
            return 0
        return int(st.get("warteschlange") or 0) + (1 if st.get("aktuell") else 0)
    except Exception:
        return 0


def programm_laeuft():
    for d in SPIEL_DIENSTE:
        try:
            if subprocess.call(["systemctl", "is-active", "--quiet", d]) == 0:
                return True
        except Exception:
            pass
    return False


def ausschalten(schlaf=time.sleep, uhr=time.time, befehl=None):
    """Zwei Minuten ankündigen (das Nacht-Bild zeigt den Countdown, antippen bricht ab), dann ausschalten –
    aber nie, wenn inzwischen jemand ein Programm gestartet hat."""
    try:
        with open(AUS_GLEICH, "w", encoding="utf-8") as f:
            f.write(str(int(uhr() + AUS_WARTEN)))
    except OSError:
        return False
    schreiben(grund="fertig – schaltet gleich aus")
    ende = uhr() + AUS_WARTEN
    while uhr() < ende:
        schlaf(2)
        if not os.path.exists(AUS_GLEICH):
            schreiben(grund="fertig – Ausschalten abgebrochen")
            return False
    try:
        os.remove(AUS_GLEICH)
    except OSError:
        pass
    if programm_laeuft():
        schreiben(grund="fertig – nicht ausgeschaltet (es wird gespielt)")
        return False
    try:
        os.remove(AUS_WAHL)                     # gilt für eine Nacht
    except OSError:
        pass
    (befehl or (lambda: subprocess.Popen([BEFEHL, "aus"], start_new_session=True)))()
    return True


def besetzt():
    """Mixxx läuft (dann gehört ihm die Bibliothek) oder es wird gerade gespielt → warten."""
    return wird_gespielt()


GEMERKT_FASSUNG = 4      # erhöhen, wenn sich das Verfahren ändert: dann wird alles Gescheiterte noch einmal versucht


def gemerkt():
    """Titel, bei denen nichts Brauchbares herauskam (Pfad → Größe|Zeit). Aus einer älteren Fassung: verwerfen."""
    try:
        with open(GEMERKT, encoding="utf-8") as f:
            d = json.load(f)
        return d if d.get("_fassung") == GEMERKT_FASSUNG else {"_fassung": GEMERKT_FASSUNG}
    except Exception:
        return {"_fassung": GEMERKT_FASSUNG}


def merken(d):
    try:
        with open(GEMERKT + ".neu", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(GEMERKT + ".neu", GEMERKT)
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------
# Hören
# ---------------------------------------------------------------------------------------------
class WerkzeugFehlt(Exception):
    """ffmpeg fehlt – dann ist nicht der Titel schuld (nicht als „unbestimmbar“ merken)."""


FFMPEG_VERSUCH = {"t": 0.0}


def ffmpeg_da():
    """ffmpeg zum Dekodieren. Fehlt es, einmal pro Stunde nachinstallieren (früher kam es nur mit dem
    Stem-Werkzeug – ohne es scheiterte jeder Titel sofort, und die Zentrale meldete trotzdem „alles analysiert“)."""
    import shutil
    if shutil.which("ffmpeg"):
        return True
    if time.time() - FFMPEG_VERSUCH["t"] > 3600:
        FFMPEG_VERSUCH["t"] = time.time()
        schreiben(pause=True, grund="ffmpeg fehlt – wird installiert (braucht Internet)")
        try:
            env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
            if subprocess.call(["apt-get", "install", "-y", "-q", "--no-install-recommends", "ffmpeg"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1200) != 0:
                subprocess.call(["apt-get", "update", "-q"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
                subprocess.call(["apt-get", "install", "-y", "-q", "--no-install-recommends", "ffmpeg"], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1200)
        except Exception:
            pass
    return bool(shutil.which("ffmpeg"))


def laden(pfad, dauer):
    """90 s Mono aus der Mitte des Titels (Intro/Outro sind oft ohne Bass und Tonart)."""
    start = max(0.0, min(60.0, (dauer or 0) / 2 - 45)) if dauer and dauer > 100 else 0.0
    if not ffmpeg_da():
        raise WerkzeugFehlt()
    for ss in (start, 0.0):
        r = subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-ss", str(ss), "-t", "90", "-i", pfad,
                            "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, timeout=180)
        x = np.frombuffer(r.stdout, dtype=np.float32)
        if len(x) > SR * 10:
            return x
    return None


def tempo(x):
    """Tempo aus der Autokorrelation der Einsatz-Hüllkurve (spektraler Fluss), 60–190 BPM, Vorliebe um 122."""
    n, hop = 1024, 128
    fenster = np.hanning(n).astype(np.float32)
    frames = 1 + (len(x) - n) // hop
    idx = np.arange(n)[None, :] + hop * np.arange(frames)[:, None]
    spek = np.log1p(30 * np.abs(np.fft.rfft(x[idx] * fenster, axis=1)))
    fluss = np.maximum(0, np.diff(spek, axis=0)).sum(axis=1)
    fluss -= np.convolve(fluss, np.ones(16) / 16, mode="same")
    fluss = np.maximum(fluss, 0)
    fluss -= fluss.mean()
    fps = SR / hop
    ak = np.correlate(fluss, fluss, mode="full")[len(fluss) - 1:]
    lags = np.arange(len(ak))
    with np.errstate(divide="ignore"):
        bpm = 60 * fps / lags
    gut = (bpm >= 60) & (bpm <= 190)
    gewicht = np.exp(-0.5 * (np.log2(np.where(gut, bpm, 1) / 122.0) / 0.9) ** 2)
    wert = np.where(gut, ak * gewicht, -np.inf)
    i = int(np.argmax(wert))
    if 1 <= i < len(ak) - 1:                      # Spitze verfeinern
        a, b, c = ak[i - 1], ak[i], ak[i + 1]
        d = (a - c) / (2 * (a - 2 * b + c)) if (a - 2 * b + c) != 0 else 0
        i = i + max(-0.5, min(0.5, d))
    if i <= 0:
        return None
    b = 60 * fps / i
    return round(float(b), 1) if 60 <= b <= 190 else None


def tonart(x):
    """Tonart aus dem Chroma (Energie je Halbton, 55 Hz – 2 kHz) gegen die Krumhansl-Profile. → (ton 0–11, moll?)"""
    n, hop = 8192, 4096
    fenster = np.hanning(n).astype(np.float32)
    frames = 1 + (len(x) - n) // hop
    if frames < 4:
        return None
    idx = np.arange(n)[None, :] + hop * np.arange(frames)[:, None]
    mag = np.abs(np.fft.rfft(x[idx] * fenster, axis=1))
    f = np.fft.rfftfreq(n, 1 / SR)
    nutz = (f >= 55) & (f <= 2000)
    midi = 69 + 12 * np.log2(f[nutz] / 440.0)
    klasse = np.round(midi).astype(int) % 12
    nah = np.abs(midi - np.round(midi)) < 0.35       # nur Energie nahe am Halbton
    m = mag[:, nutz][:, nah]
    m = m / (m.sum(axis=1, keepdims=True) + 1e-9)    # jeder Moment zählt gleich
    chroma = np.zeros(12)
    # tiefe Töne (Bass, bis ~260 Hz) zählen doppelt: der Grundton liegt meist im Bass – trennt Moll von Paralleldur
    w = np.where(f[nutz][nah] < 260, 2.0, 1.0)
    np.add.at(chroma, klasse[nah], m.sum(axis=0) * w)
    if chroma.sum() <= 0:
        return None
    best, wahl = -2.0, None
    for t in range(12):
        for moll, prof in ((False, DUR), (True, MOLL)):
            r = np.corrcoef(chroma, np.roll(prof, t))[0, 1]
            if r > best:
                best, wahl = r, (t, moll)
    return wahl


# ---------------------------------------------------------------------------------------------
# Lautheit (EBU R128)
# ---------------------------------------------------------------------------------------------
RG_BEZUG_LUFS = -18.0          # Mixxx: kReplayGain2ReferenceLUFS (src/analyzer/analyzerebur128.cpp)


def lautheit_an():
    """„Lautstärke angleichen“ (☰ → ⚙ Einstellungen → Ton) – aus: keine Rechenzeit für die Messung."""
    try:
        with open(ZS_JSON, encoding="utf-8") as f:
            return str(json.load(f).get("dj_lautheit", "1")) != "0"
    except Exception:
        return True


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


def lautheit(pfad):
    """Ganzen Titel nach EBU R128 messen (niedrigste Priorität). → LUFS oder None."""
    if not ffmpeg_da():
        raise WerkzeugFehlt()
    for filt in ("ebur128=framelog=quiet", "ebur128"):     # alte ffmpeg kennen framelog nicht
        r = subprocess.run(["nice", "-n", "19", "ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", pfad, "-vn",
                            "-map", "0:a:0", "-af", filt, "-f", "null", "-"], capture_output=True, timeout=900)
        v = lufs_lesen(r.stderr.decode("utf-8", "replace")[-4000:])
        if v is not None or r.returncode == 0:
            return v
    return None


# ---------------------------------------------------------------------------------------------
def offene(con, erledigt, mit_lautheit=False):
    """Titel, denen BPM oder Tonart fehlt – und, wenn angleichen an ist, die Lautheit (replaygain ≤ 0)."""
    rg = " OR IFNULL(l.replaygain, 0) <= 0" if mit_lautheit else ""
    rows = con.execute(
        "SELECT l.id, t.location, l.duration, l.bpm, l.key_id, l.replaygain FROM library l "
        "JOIN track_locations t ON l.location = t.id "
        "WHERE l.mixxx_deleted = 0 AND t.fs_deleted = 0 AND (IFNULL(l.bpm, 0) < 1 OR IFNULL(l.key_id, 0) = 0" + rg + ") "
        "ORDER BY l.datetime_added DESC").fetchall()
    out = []
    for tid, pfad, dauer, bpm, key_id, rgwert in rows:
        try:
            st = os.stat(pfad)
        except OSError:
            continue
        if erledigt.get(pfad) == f"{st.st_size}|{int(st.st_mtime)}":
            continue                      # schon versucht (nichts Brauchbares gefunden)
        braucht_rg = bool(mit_lautheit and not (rgwert and rgwert > 0))
        out.append((tid, pfad, dauer, bpm, key_id, f"{st.st_size}|{int(st.st_mtime)}", braucht_rg))
    return out


def fehlende(con):
    """Alle Titel ohne BPM oder ohne Tonart (auch die, bei denen die Analyse nichts fand)."""
    return con.execute("SELECT COUNT(*) FROM library l JOIN track_locations t ON l.location = t.id WHERE l.mixxx_deleted = 0 "
                       "AND t.fs_deleted = 0 AND (IFNULL(l.bpm, 0) < 1 OR IFNULL(l.key_id, 0) = 0)").fetchone()[0]


def eintragen(tid, bpm_neu, ton, replaygain=None):
    con = sqlite3.connect(DB, timeout=10)
    try:
        if replaygain and replaygain > 0:   # wie Mixxx: linearer Faktor, nur wenn noch keiner da ist
            con.execute("UPDATE library SET replaygain = ? WHERE id = ? AND IFNULL(replaygain, 0) <= 0",
                        (float(replaygain), tid))
        if bpm_neu:
            con.execute("UPDATE library SET bpm = ? WHERE id = ? AND IFNULL(bpm, 0) < 1", (bpm_neu, tid))
        if ton:
            t, moll = ton
            con.execute("UPDATE library SET key_id = ?, key = ? WHERE id = ? AND IFNULL(key_id, 0) = 0",
                        (t + 13 if moll else t + 1, TON[t] + ("m" if moll else ""), tid))
        con.commit()
    finally:
        con.close()


def main():
    if "--datei" in sys.argv:                   # zum Ausprobieren: analyse-arbeiter.py --datei titel.mp3
        x = laden(sys.argv[sys.argv.index("--datei") + 1], 0)
        t = tonart(x)
        lu = lautheit(sys.argv[sys.argv.index("--datei") + 1])
        print("BPM", tempo(x), "Tonart", (TON[t[0]] + ("m" if t[1] else "")) if t else None,
              "Lautheit", f"{lu:.1f} LUFS → replaygain {lufs_zu_replaygain(lu):.4f}" if lu is not None else None)
        return
    erledigt = gemerkt()
    fertig = 0
    while True:
        if not einstellung_an():
            schreiben(aktiv=False, pause=False, aktuell="")
            time.sleep(60)
            continue
        if not os.path.exists(DB) or besetzt() or hand_pause() is not None:   # der laufende Titel wird noch fertig
            schreiben(aktiv=True, pause=True, aktuell="", grund=warum_pause() if os.path.exists(DB) else "keine Bibliothek")
            time.sleep(30)
            continue
        try:
            con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=10)
            liste = offene(con, erledigt, lautheit_an())
            fehlen = fehlende(con)
            con.close()
        except Exception as e:
            schreiben(fehler=str(e))
            time.sleep(120)
            continue
        offen_bpm = sum(1 for e in liste if not (e[3] and e[3] >= 1) or not e[4])
        schreiben(aktiv=True, pause=False, grund="", offen=len(liste), fertig=fertig, aktuell="", nacht=os.path.exists(NACHT),
                  fehlen=fehlen, unbestimmbar=max(0, fehlen - offen_bpm),
                  lautheit_offen=sum(1 for e in liste if e[6]))
        if not liste:
            if os.path.exists(NACHT):             # über Nacht: alles erledigt
                wahl = aus_wahl()
                if wahl == "alles" and stems_offen():
                    schreiben(grund=f"BPM/Tonart fertig – warte noch auf die Stems ({stems_offen()} Titel)")
                    time.sleep(60)
                    continue
                try:
                    os.remove(NACHT)
                except OSError:
                    pass
                if wahl:
                    ausschalten()
            time.sleep(300)
            continue
        tid, pfad, dauer, bpm, key_id, sig, braucht_rg = liste[0]
        braucht_bt = not (bpm and bpm >= 1) or not key_id
        schreiben(aktuell=os.path.basename(pfad))
        b = t = rg = None
        try:
            if braucht_bt:
                x = laden(pfad, dauer)
                b = tempo(x) if x is not None and not (bpm and bpm >= 1) else None
                t = tonart(x) if x is not None and not key_id else None
        except WerkzeugFehlt:
            schreiben(pause=True, aktuell="", grund="ffmpeg fehlt und ließ sich nicht installieren (Internet?)")
            time.sleep(300)
            continue
        except Exception:
            b, t = None, None
        try:
            if braucht_rg and not besetzt():
                lu = lautheit(pfad)
                rg = lufs_zu_replaygain(lu) if lu is not None else None
        except WerkzeugFehlt:
            schreiben(pause=True, aktuell="", grund="ffmpeg fehlt und ließ sich nicht installieren (Internet?)")
            time.sleep(300)
            continue
        except Exception:
            rg = None
        if besetzt():                           # Mixxx ist inzwischen gestartet → später nochmal
            continue
        try:
            if b or t or rg:
                eintragen(tid, b, t, rg)
                fertig += 1
        except Exception as e:
            schreiben(fehler=str(e))
            time.sleep(60)
            continue
        # was sich nicht bestimmen ließ, nicht endlos wiederholen
        if (not (bpm and bpm >= 1) and not b) or (not key_id and not t) or (braucht_rg and not rg):
            erledigt[pfad] = sig
            merken(erledigt)
        time.sleep(1)


if __name__ == "__main__":
    main()
