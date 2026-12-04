#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – Selbstrettung „nie ohne Oberfläche“.

Die Wache (zynsimple-wache.sh) ruft das hier nur auf, wenn es etwas zu tun geben könnte – also billig:
  • keine Vordergrund-Oberfläche lief bei ihrer letzten Messung (Mischpult, DJ-Pult, Barden Beats, Tekk-Maschine, Bard Hero),
  • oder ein Installations-Merker liegt da (Update könnte hängen),
  • oder einmal je Minute, wenn überhaupt Merker in /run liegen (verwaiste wegräumen).

Was passiert:
  1. Verwaiste Merker (dj/merker.py) werden entfernt – ein liegengebliebener „Update läuft“, „Dauertest läuft“,
     alter Start-Auftrag oder eine alte Ziel-Datei kann so nie länger als seine Frist etwas sperren.
  2. Hängt ein Update (install.sh lebt, aber seit 10 min keine neue SCHRITT-Zeile): abbrechen, aufräumen, Meldung
     „Update abgebrochen – nochmal versuchen“. Ein neues Update ist danach sofort wieder möglich.
  3. Läuft seit über 25 s keine Oberfläche und auch kein gewollter Wechsel, keine Installation, kein Dauertest:
     das Mischpult starten und „RETTUNG: keine Oberfläche seit … → Mischpult“ protokollieren. Das Mischpult zeigt danach
     kurz, was passiert ist. Schleifenschutz: höchstens 3 Rettungen in 10 Minuten, dazwischen mindestens 60 s.

Aufruf (aus der Wache):  rettung.py pruefen <keine-seit-Sekunden|-> [aktive Dienste …]
Rückgabe: eine Zeile für das Wache-Protokoll (oder nichts). Nur Standardbibliothek, alles über Umgebungsvariablen umstellbar.
"""
import json
import os
import subprocess
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.append(HIER)
import merker  # noqa: E402

DATEN = os.environ.get("ZS_DIR", "/zynthian/zynthian-my-data/zynsimple")
STAND = os.environ.get("ZS_RETTUNG_STAND", os.path.join(merker.RUN, "zynsimple-rettung.json"))
MELDUNG = os.path.join(DATEN, ".selbstheilung-meldung")       # zeigt das Mischpult nach dem Start einmal kurz
DIAG = os.environ.get("ZS_DIAG_ORDNER", "/zynthian/zynthian-my-data/dj/MUSIK gekauft/_Diagnose")
OHNE_SYSTEM = bool(os.environ.get("ZS_RETTUNG_OHNE_SYSTEM"))   # Tests: kein systemctl

OBERFLAECHEN = ("zynthian", "zynsimple-dj", "imres-buehne", "imres-hintergrund", "tekk-maschine", "bard-hero")
NACH_S = 25                 # so lange ohne Oberfläche, dann Rettung
JOB_NACH_S = 90             # wartet systemd noch auf den Start einer Oberfläche: länger Geduld
ABSTAND_S = 60              # zwischen zwei Rettungen mindestens
FENSTER_S = 600             # Schleifenschutz: höchstens …
MAX_RETTUNGEN = 3           # … so viele Rettungen in FENSTER_S


def _lesen():
    try:
        with open(STAND, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _schreiben(d):
    try:
        tmp = STAND + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, STAND)
    except OSError:
        pass


def _meldung(text):
    """Kurzer Hinweis, den das Mischpult nach dem Start einmal zeigt (dieselbe Stelle wie die Selbstheilung)."""
    try:
        os.makedirs(DATEN, exist_ok=True)
        tmp = MELDUNG + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"text": text, "zeit": time.time()}, f, ensure_ascii=False)
        os.replace(tmp, MELDUNG)
    except OSError:
        pass


def _sc(*args, zeit=8):
    """systemctl … → (Rückgabe, Ausgabe). In Tests ersetzbar."""
    if OHNE_SYSTEM:
        return 1, ""
    try:
        r = subprocess.run(["systemctl"] + list(args), capture_output=True, text=True, timeout=zeit)
        return r.returncode, r.stdout
    except Exception:
        return 1, ""


def dienst_zustand(name):
    return (_sc("is-active", name, zeit=4)[1].strip() or "?")


def dienst_aktiv(name):
    return dienst_zustand(name) in ("active", "activating", "reloading", "deactivating")


def oberflaeche_laeuft():
    """Genauer als die Wache (die nur „active“ zählt): auch eine gerade startende Oberfläche zählt."""
    return next((d for d in OBERFLAECHEN if dienst_aktiv(d)), "")


def startet_gerade():
    """Wartet systemd auf den Start einer Oberfläche (oder fährt das Gerät herunter)?"""
    rc, aus = _sc("list-jobs", "--no-legend", zeit=4)
    for z in aus.splitlines():
        if any(f"{d}.service" in z for d in OBERFLAECHEN) or "poweroff" in z or "reboot" in z or "shutdown" in z:
            return z.split()[1] if len(z.split()) > 1 else "Job"
    return ""


def faehrt_herunter():
    """Gerät fährt herunter oder gerade erst hoch (dann startet die Oberfläche ohnehin gleich)?"""
    if OHNE_SYSTEM:
        return False
    try:
        with open("/proc/uptime") as f:
            if float(f.read().split()[0]) < 90:
                return True
    except (OSError, ValueError, IndexError):
        pass
    zustand = _sc("is-system-running", zeit=4)[1].strip()
    return zustand in ("stopping", "starting", "initializing")


def system_update_laeuft():
    """Zynthian-System-Update oder Paket-Installation (apt/dpkg) – dabei kann die Oberfläche länger weg sein."""
    if OHNE_SYSTEM:
        return False
    try:
        r = subprocess.run(["pgrep", "-f", "update_zynthian|zynthian_update|dpkg --|apt-get (install|upgrade|dist-upgrade)"],
                           capture_output=True, timeout=4)
        return r.returncode == 0
    except Exception:
        return False


def mischpult_starten():
    _sc("reset-failed", "zynthian.service")
    _sc("start", "--no-block", "jack2.service")
    _sc("start", "--no-block", "zynthian.service")


# ---------------------------------------------------------------------------------------------------------
# Hängendes Update
# ---------------------------------------------------------------------------------------------------------
def _einheit(pid):
    """systemd-Einheit, in der ein Prozess läuft (z. B. zynsimple-update-123-456.service) – oder ""."""
    try:
        with open(f"/proc/{int(pid)}/cgroup", encoding="utf-8") as f:
            for z in f:
                teil = z.strip().rsplit("/", 1)[-1]
                if teil.endswith(".service"):
                    return teil
    except (OSError, ValueError):
        pass
    return ""


def _kinder(pid):
    """Alle Nachfahren eines Prozesses (über /proc)."""
    eltern = {}
    try:
        for n in os.listdir("/proc"):
            if n.isdigit():
                try:
                    with open(f"/proc/{n}/stat", encoding="utf-8", errors="replace") as f:
                        st = f.read()
                    eltern.setdefault(int(st.rsplit(")", 1)[1].split()[1]), []).append(int(n))
                except (OSError, ValueError, IndexError):
                    pass
    except OSError:
        return []
    raus, offen = [], [int(pid)]
    while offen:
        p = offen.pop()
        for k in eltern.get(p, []):
            raus.append(k)
            offen.append(k)
    return raus


def update_abbrechen(info):
    """install.sh hängt: Einheit bzw. Prozessbaum beenden, Merker weg, Meldung."""
    pid = info.get("pid") or 0
    einheit = _einheit(pid) if pid else ""
    if einheit.startswith(("zynsimple-update", "zynsimple-rueckfall")) and not OHNE_SYSTEM:
        _sc("stop", einheit, zeit=30)
    if merker.pid_lebt(pid):
        import signal
        for p in [pid] + _kinder(pid):
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        time.sleep(0.5)
        for p in [pid] + _kinder(pid):
            if merker.pid_lebt(p):
                try:
                    os.kill(p, signal.SIGKILL)
                except OSError:
                    pass
    merker.loeschen(merker.INSTALLATION)
    _meldung("Update abgebrochen (hing 10 min ohne Fortschritt) – nochmal versuchen: BACK 3 s → Update")
    return f"UPDATE abgebrochen: {info.get('was') or 'Installation'} hing 10 min ohne neuen Schritt – aufgeräumt, nochmal versuchen"


# ---------------------------------------------------------------------------------------------------------
# Hauptprüfung
# ---------------------------------------------------------------------------------------------------------
def pruefen(keine_seit, aktive=(), jetzt=None):
    """keine_seit: Sekunden, seit die Wache keine Oberfläche mehr sieht (None = sie sieht eine).
    → Liste von Zeilen fürs Wache-Protokoll."""
    jetzt = time.time() if jetzt is None else jetzt
    zeilen = []
    for datei, grund in merker.aufraeumen(jetzt, dienst_aktiv=lambda d: d in aktive or dienst_aktiv(d)):
        zeilen.append(f"MERKER weg: {datei} ({grund})")
    inst = merker.installation(jetzt)
    if inst and inst["haengt"]:
        zeilen.append(update_abbrechen(inst))
    st = _lesen()
    rettungen = [t for t in st.get("rettungen", []) if jetzt - t < FENSTER_S]
    if keine_seit is None or any(d in OBERFLAECHEN for d in aktive):
        if st and not rettungen:
            merker.loeschen(STAND)
        elif st and (st.get("rettungen") != rettungen or st.get("aufgegeben")):
            _schreiben({"rettungen": rettungen})
        return zeilen
    if keine_seit < NACH_S:
        return zeilen
    if rettungen and jetzt - max(rettungen) < ABSTAND_S:
        return zeilen
    if faehrt_herunter():
        return zeilen
    grund = merker.gewollt(jetzt)
    if grund:
        return zeilen
    laeuft = oberflaeche_laeuft()
    if laeuft:
        return zeilen
    job = startet_gerade()
    if job and keine_seit < JOB_NACH_S:
        return zeilen
    if keine_seit < 20 * 60 and system_update_laeuft():
        return zeilen
    if len(rettungen) >= MAX_RETTUNGEN:
        if not st.get("aufgegeben"):
            _schreiben({"rettungen": rettungen, "aufgegeben": jetzt})
            zeilen.append(f"RETTUNG aufgegeben: {MAX_RETTUNGEN} Versuche in {FENSTER_S // 60} min, das Mischpult kommt nicht hoch "
                          "– Bericht im Diagnose-Ordner; BACK 10 s oder Neustart")
            _bericht(keine_seit)
        return zeilen
    rettungen.append(jetzt)
    _schreiben({"rettungen": rettungen})
    mischpult_starten()
    _meldung("Keine Oberfläche lief – zurück ins Mischpult geholt")
    zeilen.append(f"RETTUNG: keine Oberfläche seit {int(keine_seit)} s → Mischpult ({len(rettungen)}. in {FENSTER_S // 60} min)")
    return zeilen


def _bericht(keine_seit):
    try:
        os.makedirs(DIAG, exist_ok=True)
        teile = [f"Rettung aufgegeben: {time.strftime('%F %T')} · keine Oberfläche seit {int(keine_seit)} s, "
                 f"{MAX_RETTUNGEN} Startversuche des Mischpults in {FENSTER_S // 60} min"]
        if not OHNE_SYSTEM:
            for d in ("zynthian", "jack2"):
                try:
                    teile.append(f"--- journalctl -u {d} ---")
                    teile.append(subprocess.run(["journalctl", "-u", d, "-n", "80", "--no-pager"], capture_output=True,
                                                text=True, timeout=10).stdout)
                except Exception as e:
                    teile.append(f"({e})")
        with open(os.path.join(DIAG, f"rettung-{time.strftime('%Y-%m-%d_%H%M%S')}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(teile) + "\n")
    except OSError:
        pass


def main(argv):
    if len(argv) < 2 or argv[1] != "pruefen":
        print(__doc__)
        return 2
    try:
        keine = None if len(argv) < 3 or argv[2] in ("-", "") else float(argv[2])
    except ValueError:
        keine = None
    for z in pruefen(keine, tuple(argv[3:])):
        print(z, flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as e:                       # die Wache darf nie an der Rettung scheitern
        print(f"RETTUNG Fehler: {e}")
        sys.exit(0)
