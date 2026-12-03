#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auftritts-Modus außerhalb der Oberfläche: Schalter für Zentrale und DJ-Pult, Durchsetzen über die Wache.

Der Schalter selbst ist zynsimple/auftritt.py (Datei /zynthian/zynthian-my-data/auftritt-modus, atomar geschrieben) –
dieses Modul lädt ihn per Dateipfad, damit es genau eine Stelle gibt.

Was der Modus bewirkt, steht verteilt dort, wo die Arbeit passiert (alle prüfen die Datei): Updates (Mischpult,
Zentrale), Update-Suche, Titel-Analyse und Stems (ruhen; ein laufender Demucs wird per SIGSTOP angehalten und danach
mit SIGCONT fortgesetzt), Bandcamp (der laufende Titel wird fertig, die Warteschlange bleibt), Diagnose-Upload
(aufgeschoben), Dauertest (Start verweigert), Mixxx-2.6-Einbau. Hier dazu:

  wechsel(an)       ruft die Wache beim Umschalten (und einmal beim Start): an → alle Prozesse der
                    Hintergrund-Dienste und den Bandcamp-Lader auf niedrigste Priorität (nice 19, ionice idle);
                    aus → eine wartende Bandcamp-Warteschlange wieder anstoßen (Analyse, Stems, Update-Suche und
                    Diagnose-Upload machen von selbst weiter).
  stand() / befehl(d)        für die Zentrale (/api/auftritt)
  dauertest_pruefen(was)     verweigert den Start eines Dauertests, solange er an ist

Bewusst kein SIGSTOP für ganze Dienste: ein angehaltener Arbeiter kann eine Sperre auf die Mixxx-Bibliothek halten
(dann hinge das DJ-Pult), und Zeitgrenzen laufen weiter (danach bräche er den Titel als „gescheitert“ ab). Die Arbeiter
halten selbst an sicheren Stellen an – das ist die robustere Variante.

Aufruf: auftritt_dienst.py wechsel 0|1 · an · aus · stand
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
ZS = os.path.dirname(HIER)
CGROUP = os.environ.get("ZS_AUFTRITT_CGROUP", "/sys/fs/cgroup/system.slice")
HINTERGRUND = ("zynsimple-analyse.service", "zynsimple-stems.service")


def _laden(name, pfad):
    m = sys.modules.get(name)
    if m is None:
        spec = importlib.util.spec_from_file_location(name, pfad)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.modules[name] = m
    return m


def au():
    return _laden("zs_auftritt", os.path.join(ZS, "zynsimple", "auftritt.py"))


def rf():
    return _laden("zs_update_rueckfall", os.path.join(HIER, "update_rueckfall.py"))


def an():
    return au().an()


# ---------------------------------------------------------------------------------------------------------
# Zentrale
# ---------------------------------------------------------------------------------------------------------
def stand():
    d = dict(au().info())
    try:
        r = rf().meldung()
        d["rueckfall"] = r
        d["gesperrt"] = rf().gesperrt_liste()
    except Exception:
        d["rueckfall"], d["gesperrt"] = None, []
    return d


def befehl(d):
    was = str((d or {}).get("was", "umschalten"))
    if was not in ("an", "aus", "umschalten", "rueckfall_gelesen"):
        raise ValueError("Unbekannt")
    if was == "rueckfall_gelesen":
        rf().als_gezeigt("gezeigt_zentrale")
        return {"text": "✓", "stand": stand()}
    soll = (not an()) if was == "umschalten" else (was == "an")
    au().setzen(soll, von="zentrale", warten=True)
    return {"text": ("🎤 Auftritts-Modus an – keine Updates, nichts im Hintergrund" if soll else
                     "Auftritts-Modus aus – Updates und Hintergrund-Arbeit laufen wieder"), "stand": stand()}


def dauertest_pruefen(was):
    if str(was) in ("start", "abendprobe") and an():
        raise ValueError("Auftritts-Modus ist an – kein Dauertest. Erst den Auftritts-Modus ausschalten")


# ---------------------------------------------------------------------------------------------------------
# Durchsetzen (die Wache)
# ---------------------------------------------------------------------------------------------------------
def _cgroup_pids(dienst):
    pids = []
    wurzel = os.path.join(CGROUP, dienst)
    for ordner, _unter, dateien in os.walk(wurzel):
        if "cgroup.procs" in dateien:
            try:
                with open(os.path.join(ordner, "cgroup.procs")) as f:
                    pids += [int(z) for z in f.read().split() if z.strip().isdigit()]
            except OSError:
                pass
    return pids


def _bandcamp_pids():
    try:
        aus = subprocess.run(["pgrep", "-f", "bandcamp.py arbeiten"], capture_output=True, text=True, timeout=5).stdout
        return [int(z) for z in aus.split() if z.isdigit()]
    except Exception:
        return []


def hintergrund_pids():
    pids = []
    for d in HINTERGRUND:
        pids += _cgroup_pids(d)
    return sorted(set(pids + _bandcamp_pids()) - {os.getpid()})


def leiser(pids=None):
    """Niedrigste Priorität für CPU und Karte – sofort wirksam, sicher (hält nichts an, keine Sperre bleibt hängen)."""
    n = 0
    for pid in (hintergrund_pids() if pids is None else pids):
        try:
            os.setpriority(os.PRIO_PROCESS, pid, 19)
            n += 1
        except (OSError, AttributeError):
            continue
        if shutil.which("ionice"):
            try:
                subprocess.run(["ionice", "-c", "3", "-p", str(pid)], capture_output=True, timeout=3)
            except Exception:
                pass
    return n


def bandcamp_fortsetzen(starten=None):
    """Wartet bei Bandcamp etwas (und lädt niemand), den Lader wieder anstoßen – wie die Zentrale es tut."""
    try:
        sys.path.insert(0, HIER)
        import bandcamp as bc
        if an() or not bc.konto()["angemeldet"] or not bc.stand()["wartend"] or bc.lader_laeuft():
            return False
        cmd = ["nice", "-n", "15", bc.python(), os.path.join(HIER, "bandcamp.py"), "arbeiten"]
        if starten is not None:
            starten(cmd)
        elif shutil.which("systemd-run"):
            subprocess.Popen(["systemd-run", "--no-block", "--collect", "--quiet", "--unit",
                              f"zynsimple-bandcamp-{int(time.time())}"] + cmd,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def wechsel(ist_an):
    if ist_an:
        n = leiser()
        return f"AUFTRITT an · Hintergrund leiser gestellt ({n} Prozesse) · keine Updates, Analyse/Stems/Bandcamp ruhen"
    weiter = bandcamp_fortsetzen()
    return "AUFTRITT aus · Updates und Hintergrund-Arbeit laufen wieder" + (" · Bandcamp lädt weiter" if weiter else "")


def main(argv):
    was = argv[1] if len(argv) > 1 else "stand"
    if was == "wechsel":
        print(wechsel(len(argv) > 2 and argv[2] == "1"))
    elif was in ("an", "aus"):
        print(befehl({"was": was})["text"])
    elif was == "stand":
        print(json.dumps(stand(), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
