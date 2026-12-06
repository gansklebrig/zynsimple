#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: Stems im Hintergrund vorbereiten.

Woher die Tracks kommen:
  - Mixxx-Kiste „Stems vorbereiten“ (in Mixxx Tracks hineinziehen)
  - Ordner „MUSIK gekauft/Stems erzeugen“ (per WLAN Dateien hineinlegen)

Was passiert: Demucs trennt jeden Track in Drums, Bass, Melodie (Rest) und Vocals. Daraus wird eine
NI-Stem-Datei (.stem.mp4) im Ordner „MUSIK gekauft/Stems/<Künstler>/<Album>“ (gleicher Unterordner wie das Original), die Mixxx 2.6 mit einzeln schaltbaren Spuren abspielt.

Rücksicht: Läuft mit niedrigster Priorität und pausiert, solange gespielt wird – DJ-Pult, Barden Beats,
Tekk-Maschine, Bard Hero oder Ton/MIDI im Mischpult.
Status für die Anzeige: /tmp/zynsimple-stems.json
"""
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

DATEN = "/zynthian/zynthian-my-data/dj"
MUSIK = os.path.join(DATEN, "MUSIK gekauft")
AUSGABE = os.path.join(MUSIK, "Stems")
EINGANG = os.path.join(MUSIK, "Stems erzeugen")
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
ZS_JSON = "/zynthian/zynthian-my-data/zynsimple/zynsimple.json"
VENV = os.environ.get("ZS_STEMS_VENV", "/opt/zynsimple-stems/venv")
STATUS = "/tmp/zynsimple-stems.json"
GEMERKT = os.environ.get("ZS_STEMS_GEMERKT", os.path.join(DATEN, ".stems-erledigt.json"))
KISTE = "Stems vorbereiten"
ENDUNGEN = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus")
# Bau der Stem-Datei (Spurnamen, Farben, Verzeichnis): gemeinsam mit dem PC-Programm in dj/pc/stemdatei.py
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "pc"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stemdatei  # noqa: E402
import stems_liste  # noqa: E402   eingereihte Titel (Liste statt Verknüpfungen im Musik-Ordner)
import stems_ordner  # noqa: E402   Stems im gleichen Unterordner wie ihr Original (Künstler/Album)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre
from stemdatei import DEMUCS_NAMEN  # noqa: E402

status = {"aktiv": True, "pause": False, "warteschlange": 0, "fertig_heute": 0, "aktuell": "", "prozent": 0.0,
          "eta_s": None, "fehler": None, "letzte": [], "t": 0}


lauf = {"n": 0, "ok": 0, "sek": 0.0}            # Gesamtfortschritt: Titel dieses Schwungs und ihre Rechenzeit


def schreiben(**kw):
    status.update(kw)
    if "prozent" in kw or "warteschlange" in kw:     # Gesamt über alle Titel des Schwungs – nur Rechnen mit Zahlen, die da sind
        offen = status.get("warteschlange") or 0     # enthält den laufenden Titel
        ges = lauf["n"] + offen
        teil = (status.get("prozent") or 0) / 100 if status.get("aktuell") else 0
        schnitt = lauf["sek"] / lauf["ok"] if lauf["ok"] else None
        rest = None
        if schnitt and offen:
            rest = int(schnitt * max(0, offen - 1) + (status.get("eta_s") or schnitt * (1 - teil)))
        status.update(lauf_prozent=round((lauf["n"] + teil) * 100 / ges, 1) if ges else 0,
                      lauf_nr=min(lauf["n"] + 1, ges), lauf_von=ges, lauf_rest_s=rest)
    status["t"] = int(time.time())
    try:
        with open(STATUS + ".neu", "w", encoding="utf-8") as f:
            json.dump(status, f, ensure_ascii=False)
        os.replace(STATUS + ".neu", STATUS)
    except OSError:
        pass


def einstellung_an():
    try:
        return bool(sicher.json_lesen(ZS_JSON, {}).get("dj_stems", True))
    except Exception:
        return True


# Programme, in denen gespielt wird – solange eines läuft, ruht die Hintergrund-Arbeit
SPIEL_DIENSTE = ("zynsimple-dj", "imres-buehne", "tekk-maschine", "bard-hero")
# Das Mischpult meldet hier alle 10 s, wenn Ton anliegt oder MIDI gespielt wird (zynsimple/__init__.py)
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
NACHT = os.environ.get("ZS_NACHT", "/zynthian/zynthian-my-data/dj/.nacht-analyse")   # „Über Nacht analysieren“
SPIELT_RUHE = 180            # so viele Sekunden nach dem letzten Ton gilt das Mischpult noch als „es wird gespielt“
# Stockt die Mischpult-Oberfläche (der Wächter schreibt dann in haenger.log), macht das Trennen 10 min Platz:
# Demucs braucht so viel Rechenkraft und Speicher-Durchsatz, dass das Bild sonst alle paar Sekunden steht.
HAENGER_LOGS = tuple(os.environ.get("ZS_HAENGER_LOGS", "/zynthian/zynthian-my-data/zynsimple/haenger.log").split(":"))
HAENGER_RUHE = 600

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


def oberflaeche_stockte(jetzt=None):
    """Hat die Oberfläche in den letzten 10 min gestockt? (haenger.log wurde gerade beschrieben)"""
    jetzt = jetzt if jetzt is not None else time.time()
    for d in HAENGER_LOGS:
        try:
            if jetzt - os.path.getmtime(d) < HAENGER_RUHE:
                return True
        except OSError:
            pass
    return False


def dj_laeuft():
    """Wird gerade gespielt – oder hat jemand in der Zentrale „Pausieren“ getippt? → Stems anhalten
    (das Trennen braucht minutenlang alle Rechenkerne). Ein angefangener Titel bleibt stehen und läuft danach weiter."""
    return hand_pause() is not None or wird_gespielt() or oberflaeche_stockte()


def warum_pause():
    """Kurzer Grund für die Anzeige."""
    bis = hand_pause()
    if bis is not None:
        return hand_pause_text(bis)
    if os.path.exists(AUFTRITT):
        return "Auftritts-Modus"
    if not einstellung_an():
        return "ausgeschaltet"
    if oberflaeche_stockte() and not wird_gespielt():
        return "die Oberfläche stockte – 10 min Rücksicht"
    return "es wird gespielt"


def gemerkt():
    d = sicher.json_lesen(GEMERKT, {})
    return d if d is not None else {}


def merken(d):
    with sicher.sperre(GEMERKT):                     # dieselbe Datei ändert auch die Zentrale (Stems neu erzeugen)
        sicher.json_schreiben(GEMERKT, d, einrueckung=1)


def schluessel(p):
    try:
        st = os.stat(p)
        return f"{p}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        return p


def ziel_fuer(p):
    """Stems/<Unterordner des Originals>/<Name>.stem.mp4 – so bleibt die Sammlung sortiert wie die Musik."""
    return stems_ordner.ziel(p, MUSIK, AUSGABE, EINGANG)


def stem_da(p):
    """Gibt es zu diesem Titel schon eine Stem-Datei (neuer Platz, alter flacher Platz oder „_unsortiert“)?"""
    return stems_ordner.vorhanden(p, MUSIK, AUSGABE, EINGANG) is not None


# ---------------------------------------------------------------------------------------------
# Warteschlange
# ---------------------------------------------------------------------------------------------
def aus_kiste():
    """Tracks der Mixxx-Kiste „Stems vorbereiten“ (nur lesen, solange Mixxx nicht läuft)."""
    if not os.path.exists(DB) or dj_laeuft():
        return []
    try:
        con = sicher.db_verbinden(DB, zeitgrenze=3)
        rows = con.execute(
            "SELECT tl.location FROM crates c JOIN crate_tracks ct ON ct.crate_id=c.id "
            "JOIN library l ON l.id=ct.track_id JOIN track_locations tl ON tl.id=l.location "
            "WHERE c.name=? AND l.mixxx_deleted=0", (KISTE,)).fetchall()
        con.close()
        return [r[0] for r in rows if r[0]]
    except Exception as e:
        print("Kiste lesen:", e, flush=True)
        return []


def kiste_aufraeumen(fertige_pfade):
    """Erledigte Tracks aus der Kiste nehmen – nur wenn Mixxx nicht läuft."""
    if not fertige_pfade or not os.path.exists(DB) or dj_laeuft():
        return
    try:
        con = sicher.db_verbinden(DB, schreiben=True)
        cid = con.execute("SELECT id FROM crates WHERE name=?", (KISTE,)).fetchone()
        if cid:
            for p in fertige_pfade:
                con.execute("DELETE FROM crate_tracks WHERE crate_id=? AND track_id IN "
                            "(SELECT l.id FROM library l JOIN track_locations tl ON tl.id=l.location WHERE tl.location=?)",
                            (cid[0], p))
            n = con.execute("SELECT COUNT(*) FROM crate_tracks WHERE crate_id=?", (cid[0],)).fetchone()[0]
            con.execute("UPDATE crates SET count=? WHERE id=?", (n, cid[0]))
        con.commit()
        con.close()
    except Exception as e:
        print("Kiste aufräumen:", e, flush=True)


def aus_ordner():
    os.makedirs(EINGANG, exist_ok=True)
    out = []
    for root, _, files in os.walk(EINGANG):
        for f in sorted(files):
            if f.lower().endswith(ENDUNGEN) and not f.lower().endswith(".stem.mp4"):
                out.append(os.path.join(root, f))
    return out


def warteschlange():
    erledigt = gemerkt()
    q = []
    liste = stems_liste.lesen()
    raus = []
    for p in aus_kiste() + liste + aus_ordner():
        if not os.path.isfile(p) or p.lower().endswith((".stem.mp4", ".stem.m4a")) or stem_da(p):
            if p in liste:
                raus.append(p)                            # verschwunden oder schon fertig → aus der Liste
            continue
        if schluessel(p) in erledigt:
            continue
        if p not in q:
            q.append(p)
    if raus:
        stems_liste.weg(raus)
    return q


# Speicher: Stem-Dateien sind groß (fünf Tonspuren, etwa 4× ein MP3 mit 320 kbit/s). Wird es knapp, wird angehalten.
RESERVE = float(os.environ.get("ZS_STEMS_RESERVE_GB", "4")) * 1e9


def platz_frei():
    try:
        return shutil.disk_usage(MUSIK if os.path.isdir(MUSIK) else DATEN).free
    except OSError:
        return float("inf")


def platz_knapp():
    """Text, wenn so wenig frei ist, dass keine Stems mehr gemacht werden sollen – sonst leer."""
    frei = platz_frei()
    if frei >= RESERVE:
        return ""
    return (f"Speicher fast voll ({frei / 1e9:.1f} GB frei) – Stems angehalten, bis wieder mehr als "
            f"{RESERVE / 1e9:.0f} GB frei sind (Zentrale → Speicher)")


def reste_aufraeumen():
    """Zwischenordner früherer Läufe (nach Absturz, Stromausfall oder voller Karte) wegräumen."""
    try:
        for n in os.listdir(DATEN):
            p = os.path.join(DATEN, n)
            if n.startswith("zs-stems-") and os.path.isdir(p) and time.time() - os.path.getmtime(p) > 3600:
                shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------
# Stem-Datei bauen
# ---------------------------------------------------------------------------------------------
def dauer(p):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


class ZumPC(Exception):
    """Ein PC hat sich gemeldet, während der Zynthian selbst rechnete: Titel abbrechen und dem PC überlassen."""


def demucs_laufen(quelle, tmp, sekunden):
    """Demucs mit niedriger Priorität; pausiert, solange das DJ-Pult läuft. Liefert den Ordner mit den 4 WAVs.
    Meldet sich mittendrin ein PC, wird abgebrochen (ZumPC) – der PC ist um ein Vielfaches schneller."""
    py = os.path.join(VENV, "bin", "python")
    threads = os.environ.get("STEMS_THREADS", "2")
    env = dict(os.environ, OMP_NUM_THREADS=threads, MKL_NUM_THREADS=threads, PYTHONUNBUFFERED="1")
    cmd = ["nice", "-n", "19", "ionice", "-c", "3", py, "-m", "demucs", "-n", "htdemucs", "-d", "cpu",
           "--segment", "7", "-j", "1", "-o", tmp, quelle]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
    os.set_blocking(p.stdout.fileno(), False)
    puffer = b""
    t0 = time.monotonic()
    pausiert_seit = None
    pause_gesamt = 0.0
    while True:
        rc = p.poll()
        if rc is None and pc_aktiv():
            os.killpg(p.pid, signal.SIGKILL)               # wirkt auch auf einen angehaltenen Prozess
            p.wait()
            raise ZumPC()
        # Rücksicht: DJ-Pult oder Schalter aus → anhalten
        stopp = dj_laeuft() or dauertest_laeuft() or not einstellung_an()
        if stopp and pausiert_seit is None:
            os.killpg(p.pid, signal.SIGSTOP)
            pausiert_seit = time.monotonic()
            schreiben(pause=True, grund=warum_pause())
        elif not stopp and pausiert_seit is not None:
            os.killpg(p.pid, signal.SIGCONT)
            pause_gesamt += time.monotonic() - pausiert_seit
            pausiert_seit = None
            schreiben(pause=False, grund="")
        try:
            stueck = os.read(p.stdout.fileno(), 65536)
            if stueck:
                puffer = (puffer + stueck)[-4000:]
        except (BlockingIOError, OSError):
            pass
        m = re.findall(rb"(\d+)%\|", puffer)
        if m and pausiert_seit is None:
            pz = int(m[-1])
            lauf = time.monotonic() - t0 - pause_gesamt
            eta = lauf / pz * (100 - pz) if pz >= 3 else None
            schreiben(prozent=float(pz), eta_s=int(eta) if eta else None)
        if rc is not None:
            break
        time.sleep(1.0)
    if p.returncode != 0:
        letzte = puffer.decode("utf-8", "replace").strip().splitlines()[-1:] or ["unbekannt"]
        raise RuntimeError("Demucs: " + letzte[0][:160])
    name = os.path.splitext(os.path.basename(quelle))[0]
    kand = glob.glob(os.path.join(tmp, "htdemucs", "*"))
    ordner = next((k for k in kand if os.path.basename(k) == name), kand[0] if kand else None)
    if not ordner:
        raise RuntimeError("Demucs hat keine Spuren geschrieben")
    return ordner


# Stems am PC rechnen (dj/stems_pc.py, dj/pc/zynstems.py): der PC legt hier je Titel vier Spuren ab
PC_EINGANG = os.environ.get("ZS_STEMS_PC", os.path.join(DATEN, ".stems-pc"))
PC_AKTIV = os.environ.get("ZS_STEMS_PC_AKTIV", "/run/zynsimple-stems-pc")
PC_AKTIV_S = 150


def pc_aktiv():
    """Meldet sich gerade ein PC, der die Stems rechnet? Dann rechnet der Zynthian nicht selbst."""
    try:
        return time.time() - os.path.getmtime(PC_AKTIV) < PC_AKTIV_S
    except OSError:
        return False


def pc_fertige():
    """Vom PC abgelieferte Titel: [(Ordner, Auftrag)] – älteste zuerst."""
    erg = []
    try:
        namen = sorted(os.listdir(PC_EINGANG))
    except OSError:
        return erg
    for h in namen:
        ordner = os.path.join(PC_EINGANG, h)
        if not os.path.exists(os.path.join(ordner, "fertig")):
            continue
        try:
            with open(os.path.join(ordner, "auftrag.json"), encoding="utf-8") as f:
                erg.append((ordner, json.load(f)))
        except (OSError, ValueError):
            shutil.rmtree(ordner, ignore_errors=True)
    return sorted(erg, key=lambda x: x[1].get("t", 0))


def dauertest_laeuft():
    try:
        return time.time() - os.path.getmtime(os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")) < 90
    except OSError:
        return False


def pc_eingang_abarbeiten(erledigt_jetzt):
    """Einen vom PC gelieferten Titel ablegen (fertige Stem-Datei) bzw. zusammenbauen (alte PC-Fassung: vier Spuren).
    Im Dauertest nur ablegen – Zusammenbauen ist echte Rechenarbeit und wartet bis nach dem Test. → True, wenn einer
    bearbeitet wurde."""
    fertige = pc_fertige()
    if dauertest_laeuft():
        fertige = [f for f in fertige if os.path.exists(os.path.join(f[0], "stem.mp4"))]
    if not fertige:
        return False
    ordner, auftrag = fertige[0]
    quelle, schl = auftrag.get("quelle", ""), auftrag.get("schluessel", "")
    name = os.path.basename(quelle)
    e = gemerkt()
    try:
        if not os.path.isfile(quelle) or schluessel(quelle) != schl:
            return True                                   # Titel inzwischen geändert oder weg → Lieferung verwerfen
        schreiben(pause=False, grund="", aktuell=name, prozent=99.0, eta_s=5, fehler=None)
        t0 = time.monotonic()
        fertig = os.path.join(ordner, "stem.mp4")
        stems_liste.weg([quelle])
        if os.path.exists(fertig):                        # der PC hat die Stem-Datei schon gebaut → nur noch ablegen
            ziel = ziel_fuer(quelle)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            shutil.move(fertig, ziel + ".teil")
            os.replace(ziel + ".teil", ziel)
        else:                                             # ältere PC-Fassung: vier Spuren → hier zusammenbauen
            ziel = stem_packen(quelle, [os.path.join(ordner, n + ".flac") for n in DEMUCS_NAMEN])
        e[schl] = {"ziel": ziel, "t": int(time.time()), "sek": int(time.monotonic() - t0), "pc": auftrag.get("wer") or True}
        status["fertig_heute"] += 1
        status["letzte"] = ([f"✓ {name} (vom PC)"] + status["letzte"])[:5]
        erledigt_jetzt.append(quelle)
        if quelle.startswith(EINGANG + os.sep):
            os.remove(quelle)
    except Exception as ex:
        print("PC-Lieferung:", ex, flush=True)
        e[schl] = {"fehler": str(ex)[:200], "t": int(time.time())}
        fehler_melden(name, ex)
        status["letzte"] = ([f"✕ {name} (vom PC): {str(ex)[:70]}"] + status["letzte"])[:5]
        schreiben(fehler=f"{name}: {ex}")
    finally:
        shutil.rmtree(ordner, ignore_errors=True)
    merken(e)
    schreiben(aktuell="", prozent=0.0, eta_s=None)
    return True


def stem_bauen(quelle):
    tmp = tempfile.mkdtemp(prefix="zs-stems-", dir=DATEN)
    try:
        sek = dauer(quelle)
        ordner = demucs_laufen(quelle, tmp, sek)
        spuren = [os.path.join(ordner, n + ".wav") for n in DEMUCS_NAMEN]
        schreiben(prozent=99.0, eta_s=5)
        return stem_packen(quelle, spuren)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def stem_packen(quelle, spuren):
    """Original + vier Spuren (WAV vom Zynthian oder FLAC vom PC) zur Stem-Datei für Mixxx zusammenbauen."""
    os.makedirs(AUSGABE, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="zs-stems-", dir=DATEN)
    try:
        for s in spuren:
            if not os.path.exists(s):
                raise RuntimeError(f"Spur fehlt: {os.path.basename(s)}")
        ziel = ziel_fuer(quelle)
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        zwischen = os.path.join(tmp, "stem.mp4")
        stemdatei.bauen(["nice", "-n", "19", "ffmpeg"], quelle, spuren, zwischen)
        shutil.move(zwischen, ziel + ".teil")
        os.replace(ziel + ".teil", ziel)
        return ziel
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def gescheitert():
    """Wie viele Titel im Eingang sind gescheitert (und warten auf „noch einmal“ aus der Zentrale)?"""
    e = gemerkt()
    return sum(1 for k, v in e.items() if isinstance(v, dict) and v.get("fehler") and os.path.exists(k.split("|")[0]))


_gemeldet = set()


def fehler_melden(name, ex, werkzeug=False):
    """Jeder neue Fehlergrund einmal als Bericht in den Diagnose-Ordner (geht mit den Meldungen an GitHub)."""
    grund = re.sub(r"\d+", "#", str(ex))[:120]
    if grund in _gemeldet:
        return
    _gemeldet.add(grund)
    try:
        import traceback
        d = os.path.join(MUSIK, "_Diagnose")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, time.strftime("stems-fehler-%Y-%m-%d_%H%M%S.txt")), "w", encoding="utf-8") as f:
            f.write(f"Stems für „{name}“ gescheitert: {time.strftime('%F %T')}\n{ex}\n\n{traceback.format_exc()}")
            if werkzeug:
                f.write("\n" + werkzeug_bericht() + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------
# Das Stem-Werkzeug selbst (Demucs + PyTorch in einer eigenen Python-Umgebung). Ist es unvollständig, scheitert
# JEDER Titel auf dieselbe Weise – dann wird nicht die ganze Warteschlange als „gescheitert“ abgehakt, sondern
# das Werkzeug einmal von selbst neu eingerichtet und danach weitergemacht.
WERKZEUG_TEILE = ("demucs", "torch", "torchaudio")
INSTALL_LOG = "/zynthian/zynthian-my-data/zynsimple/stems-install.log"
BEFEHL = os.environ.get("ZS_DJ_BEFEHL", "/usr/local/bin/zynsimple-dj")
WERKZEUG_FEHLER = re.compile(r"No module named|ModuleNotFoundError|ImportError|cannot import name|libtorch|"
                             r"No such file or directory: .*/venv/|Exec format error|Illegal instruction", re.I)


def werkzeug_ok():
    """Sind Demucs und PyTorch in der Umgebung wirklich da? (ohne sie zu laden – dauert einen Wimpernschlag)"""
    py = os.path.join(VENV, "bin", "python")
    if not os.path.exists(py):
        return False
    probe = ("import importlib.util as u, sys; "
             f"sys.exit(0 if all(u.find_spec(m) for m in {WERKZEUG_TEILE!r}) else 3)")
    try:
        return subprocess.run([py, "-c", probe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ist_werkzeug_fehler(ex):
    """Liegt der Fehler am Werkzeug (und nicht an diesem einen Titel)?"""
    return bool(WERKZEUG_FEHLER.search(str(ex))) or not werkzeug_ok()


def _aus(cmd, zeit=30):
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=zeit)
        return r.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError) as ex:
        return f"({ex})"


def werkzeug_bericht():
    """Alles, was man zur Fehlersuche am Werkzeug braucht – kommt in den Fehlerbericht."""
    py = os.path.join(VENV, "bin", "python")
    z = ["--- Stem-Werkzeug ---",
         f"python: {py} -> {os.path.realpath(py)} · {_aus([py, '--version'])}",
         f"System-Python: {_aus(['/usr/bin/python3', '--version'])}"]
    try:
        with open(os.path.join(VENV, "pyvenv.cfg"), encoding="utf-8") as f:
            z.append("pyvenv.cfg: " + " | ".join(x.strip() for x in f if x.strip()))
    except OSError as ex:
        z.append(f"pyvenv.cfg: fehlt ({ex})")
    for lib in sorted(glob.glob(os.path.join(VENV, "lib", "python*"))):
        sp = os.path.join(lib, "site-packages")
        try:
            inhalt = sorted(os.listdir(sp))
        except OSError:
            inhalt = []
        da = [m for m in WERKZEUG_TEILE if m in inhalt]
        z.append(f"{sp}: {len(inhalt)} Einträge · vorhanden: {', '.join(da) or 'nichts vom Werkzeug'}")
    z.append("Teile ladbar: " + _aus([py, "-c", "import importlib.util as u; print({m: bool(u.find_spec(m)) for m in "
                                                  f"{WERKZEUG_TEILE!r}" + "})"]))
    z.append("--- pip list (Auszug) ---")
    z.append("\n".join(x for x in _aus([py, "-m", "pip", "list", "--disable-pip-version-check"], 60).splitlines()
                       if re.match(r"(?i)(demucs|torch|torchaudio|numpy|soundfile|lameenc|julius|openunmix|dora|pip)\b", x)) or "(leer)")
    z.append("--- Platz ---")
    z.append(_aus(["df", "-h", "/", "/opt"]))
    z.append("--- Einrichtungs-Protokoll (Ende) ---")
    try:
        with open(INSTALL_LOG, encoding="utf-8", errors="replace") as f:
            z.append("".join(f.readlines()[-60:]).strip())
    except OSError as ex:
        z.append(f"(nicht lesbar: {ex})")
    return "\n".join(z)


def werkzeug_fehler_vergessen():
    """Titel, die nur wegen des kaputten Werkzeugs als gescheitert gemerkt sind, kommen wieder dran."""
    e = gemerkt()
    weg = [k for k, v in e.items() if isinstance(v, dict) and v.get("fehler") and WERKZEUG_FEHLER.search(str(v["fehler"]))]
    for k in weg:
        del e[k]
    if weg:
        merken(e)
    return len(weg)


def reparatur_starten():
    """Stem-Werkzeug neu einrichten (derselbe Weg wie der Knopf „Stem-Werkzeug einrichten“). Nicht im Auftritts-Modus."""
    if os.path.exists(AUFTRITT):
        return False
    cmd = (["systemd-run", "--quiet", "--collect", "--no-block"] if shutil.which("systemd-run") else ["setsid"]) + [BEFEHL, "stems-einrichten"]
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def auf_werkzeug_warten(repariert, schlaf=120):
    """Das Werkzeug ist kaputt: einmal von selbst neu einrichten, dann warten, bis es wieder da ist.
    Liefert True, sobald es wieder geht (auch wenn der Nutzer selbst „einrichten“ getippt hat)."""
    if repariert and werkzeug_ok():
        # frisch eingerichtet, alle Teile da – und Demucs scheitert trotzdem: nicht im Minutentakt dagegen anrennen
        schreiben(aktuell="", prozent=0.0, eta_s=None, werkzeug=False,
                  fehler="Stem-Werkzeug startet nicht – ein Bericht ging an die Diagnose; nächster Versuch in 30 Minuten")
        time.sleep(1 if os.environ.get("ZS_STEMS_TEST") else 1800)
        return False
    if not repariert and reparatur_starten():
        text = "Stem-Werkzeug ist unvollständig – wird von selbst neu eingerichtet (≈ 1 GB, braucht Internet)"
    elif os.path.exists(AUFTRITT):
        text = "Stem-Werkzeug ist unvollständig – nach dem Auftritts-Modus „Stem-Werkzeug einrichten“ tippen"
    else:
        text = "Stem-Werkzeug ist unvollständig – „Stem-Werkzeug einrichten“ tippen (Grund steht im Fehlerbericht)"
    schreiben(aktuell="", prozent=0.0, eta_s=None, fehler=text, werkzeug=False)
    print(text, flush=True)
    while True:
        time.sleep(schlaf)
        if werkzeug_ok():
            n = werkzeug_fehler_vergessen()
            schreiben(fehler=None, werkzeug=True)
            print(f"Stem-Werkzeug ist wieder da – {n} Titel kommen noch einmal dran", flush=True)
            return True
        if os.environ.get("ZS_STEMS_TEST"):
            return False


# ---------------------------------------------------------------------------------------------
def main():
    reste_aufraeumen()
    try:                                                  # alte Verknüpfungen aus „Stems erzeugen“ in die Liste umziehen
        n = len(stems_liste.links_umziehen(MUSIK, EINGANG))
        if n:
            print(f"{n} Verknüpfungen aus „Stems erzeugen“ in die Warteschlange umgezogen", flush=True)
    except Exception as ex:
        print("Umzug der Warteschlange:", ex, flush=True)
    knapp_gemeldet = False
    pc_gezaehlt = 0.0
    erledigt_jetzt = []
    repariert = False        # höchstens ein selbst gestarteter Reparaturversuch je Lauf des Dienstes
    werkzeug_geprueft = False
    while True:
        if dj_laeuft():
            schreiben(pause=True, grund=warum_pause())
            time.sleep(15)
            continue
        if pc_eingang_abarbeiten(erledigt_jetzt):         # was der PC gerechnet hat, geht vor – und braucht kein Stem-Werkzeug
            continue
        kiste_aufraeumen(erledigt_jetzt)
        erledigt_jetzt = []
        if pc_aktiv():                                    # ein PC rechnet: der Zynthian schont sich
            if time.monotonic() - pc_gezaehlt > 120:      # die Warteschlange zu zählen kostet bei großen Bibliotheken
                pc_gezaehlt = time.monotonic()            # spürbar – darum nur alle 2 Minuten
                schreiben(aktiv=True, pause=True, grund="der PC rechnet die Stems", aktuell="", prozent=0.0,
                          eta_s=None, warteschlange=len(warteschlange()))
            time.sleep(20)
            continue
        if not os.path.exists(os.path.join(VENV, "bin", "python")):
            schreiben(aktiv=False, pause=False, aktuell="",
                      fehler="Stem-Werkzeug fehlt – in den Einstellungen „Stems einrichten“ tippen (oder die Stems am PC rechnen)")
            time.sleep(30)
            continue
        if not einstellung_an():
            schreiben(pause=True, grund=warum_pause(), aktuell="", prozent=0.0, warteschlange=len(warteschlange()))
            time.sleep(30)
            continue
        if dauertest_laeuft():
            # Im Dauertest rechnet der Zynthian keine Stems selbst: Demucs braucht fast zwei Kerne und 2,5 GB – das
            # verfälschte den Test und bremste die Programmwechsel (Dauertest 6.12.: ständig 170 %). Der PC darf weiter.
            schreiben(pause=True, grund="Dauertest läuft – Stems am Zynthian danach (der PC darf weiterrechnen)",
                      aktuell="", prozent=0.0, eta_s=None)
            time.sleep(20)
            continue
        if not werkzeug_geprueft:
            # einmal beim Start: geht das Werkzeug, kommen früher daran gescheiterte Titel wieder dran;
            # geht es nicht, wird es repariert, bevor irgendein Titel angefasst wird
            if werkzeug_ok():
                werkzeug_fehler_vergessen()
            else:
                fehler_melden("(Prüfung beim Start)", RuntimeError("Stem-Werkzeug unvollständig"), werkzeug=True)
                auf_werkzeug_warten(repariert)
                repariert = True
            werkzeug_geprueft = True
        knapp = platz_knapp()
        if knapp:
            schreiben(pause=True, grund=knapp, aktuell="", prozent=0.0, eta_s=None)
            if not knapp_gemeldet:
                fehler_melden("(Speicher)", RuntimeError(knapp))
                knapp_gemeldet = True
            time.sleep(120)
            continue
        knapp_gemeldet = False
        q = warteschlange()
        if not q:
            lauf.update(n=0, ok=0, sek=0.0)                     # alles erledigt: der nächste Schwung zählt von vorn
        schreiben(pause=False, grund="", warteschlange=len(q), aktuell="", prozent=0.0, eta_s=None, gescheitert=gescheitert())
        if not q:
            time.sleep(60)
            continue
        quelle = q[0]
        name = os.path.basename(quelle)
        print("Stems für", name, flush=True)
        schreiben(aktuell=name, prozent=0.0, fehler=None)
        schl = schluessel(quelle)
        try:
            t0 = time.monotonic()
            ziel = stem_bauen(quelle)
            e = gemerkt()
            e[schl] = {"ziel": ziel, "t": int(time.time()), "sek": int(time.monotonic() - t0)}
            lauf["n"] += 1
            lauf["ok"] += 1
            lauf["sek"] += time.monotonic() - t0
            status["fertig_heute"] += 1
            status["letzte"] = ([f"✓ {name}"] + status["letzte"])[:5]
            erledigt_jetzt.append(quelle)
            stems_liste.weg([quelle])
            # selbst in den Eingangsordner gelegt: das Original steckt jetzt in der Stem-Datei
            if quelle.startswith(EINGANG + os.sep):
                os.remove(quelle)
        except ZumPC:
            # nichts abhaken: der Titel bleibt in der Warteschlange, der PC holt ihn sich
            print("An den PC abgegeben:", name, flush=True)
            status["letzte"] = ([f"↷ {name}: an den PC abgegeben"] + status["letzte"])[:5]
            schreiben(aktuell="", prozent=0.0, eta_s=None, pause=True, grund="der PC rechnet die Stems")
            continue
        except Exception as ex:
            print("Fehler:", ex, flush=True)
            if ist_werkzeug_fehler(ex):
                # nicht der Titel ist schuld: nichts abhaken, Werkzeug reparieren, dann denselben Titel nochmal
                fehler_melden(name, ex, werkzeug=True)
                status["letzte"] = ([f"✕ Stem-Werkzeug: {str(ex)[:80]}"] + status["letzte"])[:5]
                auf_werkzeug_warten(repariert)
                repariert = True
                continue
            e = gemerkt()
            e[schl] = {"fehler": str(ex)[:200], "t": int(time.time())}
            lauf["n"] += 1                                # zählt als erledigt (fliegt aus der Warteschlange), ohne Zeit
            fehler_melden(name, ex)
            status["letzte"] = ([f"✕ {name}: {str(ex)[:80]}"] + status["letzte"])[:5]
            schreiben(fehler=f"{name}: {ex}")
        merken(e)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as ex:
        schreiben(aktiv=False, fehler=str(ex))
        print("Stem-Arbeiter:", ex, file=sys.stderr)
        sys.exit(1)
