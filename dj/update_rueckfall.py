#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – Update mit Rückfall.

Nach einem Update prüft das Gerät in den ersten Minuten, ob die neue Version gesund läuft – außerhalb der Oberfläche
(die Wache ruft „pruefen“ alle 10 s, solange update-probe.json da ist), damit es auch greift, wenn die Oberfläche gar
nicht hochkommt. Gesund heißt:
  • die Mischpult-Oberfläche schlägt ihren Herzschlag (zynsimple/waechter.py schreibt /run/zynsimple-herzschlag mit
    Version und PID) – mit der NEUEN Version, mindestens GESUND_S lang,
  • die Zentrale antwortet (nur über localhost: http://127.0.0.1:8091/fern/ich) – antwortet sie nicht, zählt das nur, wenn ihr
    Dienst nachweislich kaputt ist (systemd „failed“ oder Neustart-Kreislauf), nie wegen fehlendem WLAN/Netz,
  • kein Fehler beim Einhängen (zynsimple_boot.py bzw. die .pth-Zeile schreiben boot-fehler.json),
  • kein Absturz-Neustart-Kreislauf (höchstens 1 Neustart der Oberfläche in 5 Minuten).
Schlägt etwas fehl (Boot-Fehler · 2 Neustarts in 5 min · kein Herzschlag 3 min nach der Installation · Dienst der
Zentrale gescheitert bzw. im Neustart-Kreislauf), geht es automatisch auf die Fassung in .vorher zurück (losgelöst per systemd-run, damit
der Neustart der Wache den Rückfall nicht abbricht): Bericht (Grund + Protokolle) in den Diagnose-Ordner, .vorher
kopieren, dessen install.sh ohne Neustart ausführen, Meldung für die Oberfläche (update-rueckfall.json und
.update_fertig), Oberfläche neu starten. Die schiefgegangene Version wird gemerkt (update-gesperrt.json) und nicht
nochmal angeboten oder automatisch installiert – eine NEUERE Version schon.

Läuft gerade ein anderes Programm (DJ-Pult, Barden Beats …), wartet die Prüfung, bis die Oberfläche wieder läuft;
nach WARTE_MAX_S ohne Urteil hört sie auf, ohne etwas zu ändern.

Aufrufe:
  update_rueckfall.py scharf <neu> <alt>   (install.sh, sobald die neuen Dateien liegen)
  update_rueckfall.py fertig               (install.sh, kurz bevor die Oberfläche neu startet)
  update_rueckfall.py pruefen              (die Wache, alle 10 s, nur solange die Probe-Datei da ist)
  update_rueckfall.py zurueck <grund>      (losgelöst von „pruefen“ gestartet; macht den Rückfall)
  update_rueckfall.py stand                (zeigt den Stand)
Nur Standardbibliothek. Alle Pfade über Umgebungsvariablen umstellbar (Tests).
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.append(HIER)
import merker  # noqa: E402   Dauertest / gewollter Wechsel (Merker mit Ablaufzeit)
DEST = os.environ.get("ZS_DIR", "/zynthian/zynthian-my-data/zynsimple")
PROBE = os.path.join(DEST, "update-probe.json")
ERGEBNIS = os.path.join(DEST, "update-rueckfall.json")
GESPERRT = os.path.join(DEST, "update-gesperrt.json")
BOOT_FEHLER = os.environ.get("ZS_BOOT_FEHLER", os.path.join(DEST, "boot-fehler.json"))
HERZ = os.environ.get("ZS_HERZSCHLAG", "/run/zynsimple-herzschlag")
DIAG = os.environ.get("ZS_DIAG_ORDNER", "/zynthian/zynthian-my-data/dj/MUSIK gekauft/_Diagnose")
PROTOKOLL = os.path.join(DEST, "update-rueckfall.log")
HAENGER_NEUSTART = os.path.join(DEST, "haenger-neustart.json")
ZENTRALE = os.environ.get("ZS_RF_ZENTRALE", "http://127.0.0.1:8091/fern/ich")
if ZENTRALE and urllib.parse.urlparse(ZENTRALE).hostname not in ("127.0.0.1", "localhost", "::1"):
    ZENTRALE = "http://127.0.0.1:8091/fern/ich"            # nur über localhost – das WLAN darf nie mitentscheiden
OHNE_SYSTEM = bool(os.environ.get("ZS_RF_OHNE_SYSTEM"))      # Tests: kein systemctl, kein journalctl, kein Neustart
DIREKT = bool(os.environ.get("ZS_RF_DIREKT"))                # Tests: Rückfall gleich hier statt per systemd-run

HERZ_FRISCH_S = 30          # so alt darf der letzte Herzschlag sein
GESUND_S = 60               # so lange muss die neue Oberfläche schon schlagen
HERZ_FRIST_S = 180          # kein Herzschlag so lange nach der Installation → zurück
ZENTRALE_FRIST_S = 180      # Zentrale antwortet so lange nicht → zurück
NEUSTART_FENSTER_S = 300    # 2 Neustarts in 5 min → zurück
NEUSTART_MAX = 2
WARTE_MAX_S = 30 * 60       # länger als das ohne Urteil (anderes Programm vorne) → aufgeben, nichts ändern
SPERRE_S = 12 * 3600        # eine zurückgenommene Version wird so lange nicht von selbst angeboten (von Hand geht immer)
WECHSEL_NACHLAUF_S = 60     # so lange nach einem gewollten Wechsel / Dauertest zählt eine neue Oberfläche nicht als Absturz
RUECKFALL_VERWAIST_S = 15 * 60   # „Rückfall läuft“ ohne Ergebnis so lange → Prüfung verwaist, wegräumen
ANDERE = ("zynsimple-dj", "imres-buehne", "tekk-maschine", "bard-hero")


def _ver(s):
    try:
        return tuple(int(x) for x in str(s).strip().lstrip("v").split("."))
    except Exception:
        return (0,)


def _lesen(pfad, vorgabe=None):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return vorgabe


def _schreiben(pfad, daten):
    """Atomar (Zwischendatei + fsync + os.replace) – ein Stromausfall lässt die alte oder die neue Fassung."""
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    tmp = f"{pfad}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, pfad)


def _loeschen(pfad):
    try:
        os.remove(pfad)
    except OSError:
        pass


def notiz(text):
    zeile = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}"
    print(zeile, flush=True)
    try:
        with open(PROTOKOLL, "a", encoding="utf-8") as f:
            f.write(zeile + "\n")
        if os.path.getsize(PROTOKOLL) > 200 * 1024:
            with open(PROTOKOLL, encoding="utf-8", errors="replace") as f:
                rest = f.readlines()[-500:]
            with open(PROTOKOLL, "w", encoding="utf-8") as f:
                f.writelines(rest)
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------------------
# Gesperrte Versionen (gingen schief – nicht nochmal automatisch)
# ---------------------------------------------------------------------------------------------------------
def _sperre_bis(d, v):
    """Bis wann gilt die Sperre einer Version? Ältere Einträge ohne „bis“: ab ihrer Zeit SPERRE_S lang."""
    g = (d.get("gruende") or {}).get(v) if isinstance(d.get("gruende"), dict) else None
    if isinstance(g, dict):
        try:
            return float(g["bis"])
        except (KeyError, TypeError, ValueError):
            pass
        try:
            return time.mktime(time.strptime(str(g.get("zeit")), "%Y-%m-%d %H:%M:%S")) + SPERRE_S
        except (TypeError, ValueError, OverflowError):
            pass
    return float("inf")


def gesperrt_liste(jetzt=None):
    """Versionen, die gerade gesperrt sind (die Sperre läuft nach SPERRE_S ab – kein Merker sperrt für immer)."""
    jetzt = time.time() if jetzt is None else jetzt
    d = _lesen(GESPERRT, {})
    if not isinstance(d, dict):
        return []
    return [str(v) for v in (d.get("versionen") or []) if _sperre_bis(d, str(v)) > jetzt]


def gesperrt_bis(version):
    d = _lesen(GESPERRT, {})
    return _sperre_bis(d, str(version)) if isinstance(d, dict) and str(version) in [str(v) for v in d.get("versionen") or []] else None


def gesperrt(version):
    return bool(version) and str(version).strip() in gesperrt_liste()


def sperren(version, grund):
    d = _lesen(GESPERRT, {})
    if not isinstance(d, dict):
        d = {}
    liste = [v for v in d.get("versionen", []) if v != version] + [version]
    d["versionen"] = liste[-20:]
    d.setdefault("gruende", {})[version] = {"grund": grund, "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
                                            "bis": time.time() + SPERRE_S}
    _schreiben(GESPERRT, d)


# ---------------------------------------------------------------------------------------------------------
# Scharf machen (install.sh)
# ---------------------------------------------------------------------------------------------------------
def scharf(neu, alt, jetzt=None):
    """Nur wenn es eine gesicherte vorige Fassung gibt und die neue wirklich neuer ist (ein „Zurück zu …“ oder ein
    Rückfall selbst wird nicht geprüft – sonst ginge es im Kreis)."""
    jetzt = time.time() if jetzt is None else jetzt
    vorher = os.path.join(DEST, ".vorher")
    if not os.path.isfile(os.path.join(vorher, "install.sh")):
        return "keine vorige Fassung – keine Prüfung"
    if _ver(neu) <= _ver(alt):
        _loeschen(PROBE)
        return f"{neu} ist nicht neuer als {alt} – keine Prüfung"
    _schreiben(PROBE, {"neu": str(neu), "alt": str(alt), "start": jetzt, "fertig": None, "n0": None,
                       "herz_erst": None, "herz_zuletzt": None, "zentrale_ok": None, "pruefungen": 0, "notizen": []})
    _loeschen(BOOT_FEHLER)                       # ein alter Boot-Fehler gehört nicht zur neuen Fassung
    notiz(f"SCHARF Update {alt} → {neu}: die ersten Minuten werden geprüft")
    return "scharf"


def fertig(jetzt=None):
    p = _lesen(PROBE)
    if isinstance(p, dict):
        p["fertig"] = time.time() if jetzt is None else jetzt
        p["pid_vorher"] = dienst("zynthian")["pid"]      # die alte Oberfläche – ihr Ende ist kein Absturz
        _schreiben(PROBE, p)


# ---------------------------------------------------------------------------------------------------------
# Messen (in Tests ersetzbar)
# ---------------------------------------------------------------------------------------------------------
def dienst(name="zynthian"):
    """{"aktiv": bool, "zustand": str, "pid": int, "neustarts": int}"""
    if OHNE_SYSTEM:
        return {"aktiv": True, "zustand": "active", "pid": 0, "neustarts": 0}
    try:
        aus = subprocess.run(["systemctl", "show", name, "-p", "ActiveState,MainPID,NRestarts"], capture_output=True,
                             text=True, timeout=5).stdout
    except Exception:
        return {"aktiv": False, "zustand": "?", "pid": 0, "neustarts": 0}
    w = dict(z.split("=", 1) for z in aus.splitlines() if "=" in z)
    zustand = w.get("ActiveState", "?")
    try:
        pid = int(w.get("MainPID") or 0)
    except ValueError:
        pid = 0
    try:
        n = int(w.get("NRestarts") or 0)
    except ValueError:
        n = 0
    return {"aktiv": zustand in ("active", "activating", "reloading"), "zustand": zustand, "pid": pid, "neustarts": n}


def dauertest_oder_wechsel(jetzt=None):
    """→ Grund (Text) oder "": Dauertest läuft/räumt auf oder ein gewollter Programmwechsel ist im Gang."""
    try:
        z = merker.dauertest_zustand(jetzt)
        if z != "aus":
            return "Dauertest" + (" räumt auf" if z == "raeumt_auf" else "")
        if merker.gueltig(merker.WECHSEL, jetzt):
            return "gewollter Wechsel"
    except Exception:
        pass
    return ""


def anderes_programm():
    if OHNE_SYSTEM:
        return ""
    for d in ANDERE:
        try:
            if subprocess.call(["systemctl", "is-active", "-q", d], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=5) == 0:
                return d
        except Exception:
            pass
    return ""


def herzschlag():
    """(zeit, pid, version) des letzten Herzschlags oder None."""
    try:
        with open(HERZ, encoding="utf-8") as f:
            teile = f.read(200).split()
        return float(teile[0]), int(teile[1]), teile[2]
    except Exception:
        return None


def zentrale_antwortet():
    if not ZENTRALE:
        return True
    try:
        ohne_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # localhost nie über einen Proxy
        with ohne_proxy.open(ZENTRALE, timeout=3) as r:
            return r.status < 500
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return False


def haenger_neustarts(seit):
    """Neustarts durch den Hänger-Wächter seit … – ohne die, deren Hänger beim Snapshot-Laden passierte („snapshot“: true):
    langes Laden eines großen Snapshots ist kein Zeichen einer kaputten neuen Version."""
    d = _lesen(HAENGER_NEUSTART, [])
    return sum(1 for e in d if isinstance(e, dict) and float(e.get("t", 0)) >= seit and not e.get("snapshot")) \
        if isinstance(d, list) else 0


# ---------------------------------------------------------------------------------------------------------
# Prüfen (die Wache, alle 10 s)
# ---------------------------------------------------------------------------------------------------------
def aufraeumen_nach_update():
    """Ist ein Update gesund, kommen die alten Installationsdateien weg (gemeinsame Einstellung „Nach Updates
    automatisch aufräumen“, Standard an). Das passiert hier, weil die Installation die Zentrale und die Oberfläche
    neu startet – erst der gesunde Zustand danach ist der richtige Zeitpunkt. Die Kopie `.vorher` bleibt, sonst ginge
    „Zurück zur vorherigen Version“ nicht mehr. Läuft in der Wache, nie in der Oberfläche; Fehler sind nie schlimm.
    Rückgabe: Text für das Protokoll (leer, wenn nichts geschah)."""
    try:
        import zg
        bib = zg.modul("update", 2)
        if bib is None or not hasattr(bib, "auto_aufraeumen"):
            return ""
        r = bib.auto_aufraeumen("ZynSimple", ordner=[os.path.dirname(DEST) or "."],
                                muster=[".zynsimple-update-*", ".zynsimple-zurueck-*", "zynsimple-*.zip.teil"])
        if r.get("frei"):
            notiz(f"AUFGERÄUMT nach dem Update: {r['text']}")
        return r.get("text", "")
    except Exception:
        return ""


def pruefen(jetzt=None):
    """Ein Prüfschritt. Rückgabe: "keine" · "wartet" · "gesund" · "aufgegeben" · "rueckfall:<grund>"."""
    jetzt = time.time() if jetzt is None else jetzt
    p = _lesen(PROBE)
    if not isinstance(p, dict) or not p.get("neu"):
        return "keine"
    if p.get("rueckfall"):                      # Rückfall läuft schon
        try:
            seit = jetzt - float(p["rueckfall"].get("zeit", jetzt))
        except (AttributeError, TypeError, ValueError):
            seit = RUECKFALL_VERWAIST_S + 1
        if seit > RUECKFALL_VERWAIST_S and not os.path.exists(os.path.join(DEST, ".rueckfall-laeuft")):
            notiz(f"VERWAIST Update {p.get('alt')} → {p.get('neu')}: Rückfall seit {int(seit / 60)} min ohne Ergebnis – Prüfung beendet")
            _loeschen(PROBE)
            return "aufgegeben"
        return "wartet"
    p["pruefungen"] = int(p.get("pruefungen", 0)) + 1
    start = float(p.get("start") or jetzt)
    basis = float(p.get("fertig") or start)     # Fristen zählen ab dem Ende der Installation
    grund = None

    # 1) Fehler beim Einhängen (Import-Fehler im .pth-Boot oder beim Start von ZynSimple)
    bf = _lesen(BOOT_FEHLER)
    if isinstance(bf, dict) and float(bf.get("t", 0)) >= start - 1:
        letzte = (str(bf.get("fehler", "")).strip().splitlines() or ["?"])[-1][:160]
        grund = f"ZynSimple lädt nicht ({bf.get('wo', '?')}): {letzte}"

    # 2) Absturz-Neustart-Kreislauf der Oberfläche
    d = dienst("zynthian")
    anders = anderes_programm()
    # Dauertest (läuft oder räumt auf) und gewollte Wechsel beenden und starten die Oberfläche absichtlich – kein Absturz.
    # Die Wache misst nur alle 10 s: darum zählt auch die Minute danach noch als gewollt.
    gewollt = dauertest_oder_wechsel(jetzt)
    if gewollt:
        p["gewollt_zuletzt"] = jetzt
        p["gewollt_grund"] = gewollt
    elif p.get("gewollt_zuletzt") and jetzt - float(p["gewollt_zuletzt"]) <= WECHSEL_NACHLAUF_S:
        gewollt = p.get("gewollt_grund") or "gewollter Wechsel"
    if anders or gewollt:
        p["anders_gesehen"] = True             # Programmwechsel ist kein Absturz
    if p.get("n0") is None:
        p["n0"] = d["neustarts"]
    if p.get("fertig") is not None and d["pid"] and d["pid"] != p.get("pid_vorher") and d["pid"] != p.get("pid_letzt"):
        if p.get("pid_letzt") and not p.get("anders_gesehen"):
            p["abstuerze"] = p.get("abstuerze", []) + [jetzt]      # neue Oberfläche, ohne dass gewechselt wurde
        p["pid_letzt"] = d["pid"]
        p["anders_gesehen"] = False
    hz = herzschlag()
    frisch = hz is not None and jetzt - hz[0] <= HERZ_FRISCH_S and hz[2] == p["neu"]
    if frisch:
        p["herz_zuletzt"] = jetzt
        if not p.get("herz_erst"):
            p["herz_erst"] = jetzt
    # Neustarts: von systemd gezählte (Restart=), vom Hänger-Wächter ausgelöste, neue Oberflächen-Prozesse ohne
    # Programmwechsel dazwischen – dieselben Neustarts tauchen oft in mehreren Zählungen auf, darum das Größte.
    neustarts = max(max(d["neustarts"] - int(p["n0"] or 0), 0), haenger_neustarts(start),
                    sum(1 for t in p.get("abstuerze", []) if jetzt - t <= NEUSTART_FENSTER_S))
    p["neustarts"] = neustarts
    if grund is None and neustarts >= NEUSTART_MAX and jetzt - start <= NEUSTART_FENSTER_S + 120:
        grund = f"die Oberfläche startete {neustarts}× neu in den ersten 5 Minuten (Absturz-Kreislauf)"

    # 3) Zentrale – nur über localhost gefragt, und eine fehlende Antwort allein ist KEIN Grund für einen Rückfall
    #    (WLAN weg, Netz langsam, Zentrale startet noch). Zurück geht es nur, wenn ihr Dienst nachweislich kaputt ist:
    #    systemd meldet „failed“ oder sie startet immer wieder neu (Absturz-Kreislauf der neuen Fassung).
    if zentrale_antwortet():
        p["zentrale_ok"] = jetzt
    else:
        zd = dienst("zynsimple-zentrale")
        if p.get("zn0") is None:
            p["zn0"] = zd["neustarts"]
        z_neu = max(zd["neustarts"] - int(p.get("zn0") or 0), 0)
        if grund is None and not p.get("zentrale_ok") and jetzt - basis > ZENTRALE_FRIST_S and \
                (zd["zustand"] == "failed" or z_neu >= NEUSTART_MAX):
            grund = (f"die Zentrale startet nicht ({'Dienst gescheitert' if zd['zustand'] == 'failed' else f'{z_neu}× neu gestartet'}, "
                     f"seit {int(jetzt - basis)} s keine Antwort)")
        elif jetzt - basis > ZENTRALE_FRIST_S and not p.get("zentrale_hinweis"):
            p["zentrale_hinweis"] = jetzt
            notiz(f"HINWEIS Update {p.get('alt')} → {p.get('neu')}: Zentrale antwortet nicht, ihr Dienst läuft aber – kein Rückfall")

    # 4) Herzschlag
    if grund is None and not p.get("herz_erst") and jetzt - basis > HERZ_FRIST_S:
        if anders or gewollt:
            p["wartet_auf"] = anders or gewollt  # ein anderes Programm ist vorne / Dauertest – kein Urteil möglich
        else:
            grund = f"die Oberfläche meldet sich {int(jetzt - basis)} s nach der Installation nicht (kein Herzschlag)"

    if grund:
        p["rueckfall"] = {"grund": grund, "zeit": jetzt}
        _schreiben(PROBE, p)
        notiz(f"FEHLER Update {p['alt']} → {p['neu']}: {grund} – Rückfall auf {p['alt']}")
        rueckfall_starten(grund)
        return "rueckfall:" + grund

    if p.get("herz_erst") and frisch and jetzt - float(p["herz_erst"]) >= GESUND_S and \
            (p.get("zentrale_ok") or p.get("zentrale_hinweis")):
        notiz(f"GESUND Update {p['alt']} → {p['neu']}: Oberfläche schlägt seit {int(jetzt - float(p['herz_erst']))} s, "
              f"Zentrale antwortet, {neustarts} Neustart(s)")
        _loeschen(PROBE)
        aufraeumen_nach_update()
        return "gesund"
    if jetzt - start > WARTE_MAX_S:
        notiz(f"AUFGEGEBEN Update {p['alt']} → {p['neu']}: nach {int((jetzt - start) / 60)} min kein Urteil "
              f"({'anderes Programm vorne: ' + anders if anders else 'kein stabiler Herzschlag'}) – nichts geändert")
        _loeschen(PROBE)
        return "aufgegeben"
    _schreiben(PROBE, p)
    return "wartet"


# ---------------------------------------------------------------------------------------------------------
# Rückfall
# ---------------------------------------------------------------------------------------------------------
def rueckfall_starten(grund):
    """Losgelöst starten: install.sh der alten Fassung startet die Wache neu – das darf den Rückfall nicht abbrechen."""
    if DIREKT or OHNE_SYSTEM:
        return zurueck(grund)
    befehl = ["/usr/bin/python3", os.path.abspath(__file__), "zurueck", grund]
    try:
        if shutil.which("systemd-run"):
            subprocess.Popen(["systemd-run", "--no-block", "--collect", "--quiet", "--unit",
                              f"zynsimple-rueckfall-{int(time.time())}"] + befehl,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(befehl, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        notiz(f"Rückfall ließ sich nicht starten: {e}")


def _befehl(cmd, zeit=10):
    if OHNE_SYSTEM:
        return ""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=zeit).stdout
    except Exception as e:
        return f"({e})"


def _ende(pfad, n=8000):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read()[-n:]
    except OSError:
        return "(nicht da)"


def bericht(p, grund):
    """Bericht in den Diagnose-Ordner (lädt die Wache später von selbst hoch). Gibt den Pfad zurück."""
    os.makedirs(DIAG, exist_ok=True)
    pfad = os.path.join(DIAG, f"update-rueckfall-{time.strftime('%Y-%m-%d_%H%M%S')}.txt")
    teile = [f"Update auf {p.get('neu')} ging schief – zurück auf {p.get('alt')}",
             f"Zeit: {time.strftime('%Y-%m-%d %H:%M:%S')}", f"Grund: {grund}", "",
             "--- Prüfstand ---", json.dumps(p, ensure_ascii=False, indent=1), "",
             "--- boot-fehler.json ---", _ende(BOOT_FEHLER), "",
             "--- Herzschlag ---", _ende(HERZ, 300), "",
             "--- Rückfall-Protokoll ---", _ende(PROTOKOLL, 4000), "",
             "--- Update-Protokoll (/tmp/zynsimple-update.log) ---", _ende("/tmp/zynsimple-update.log", 6000), "",
             "--- haenger.log (Ende) ---", _ende(os.path.join(DEST, "haenger.log"), 6000), "",
             "--- Zynthian-Oberfläche (journalctl -u zynthian) ---",
             _befehl(["journalctl", "-u", "zynthian", "-n", "200", "--no-pager"]), "",
             "--- Zentrale (journalctl -u zynsimple-zentrale) ---",
             _befehl(["journalctl", "-u", "zynsimple-zentrale", "-n", "60", "--no-pager"]), "",
             "--- Wache (Ende) ---", _ende(os.path.join(DEST, "wache.log"), 4000)]
    with open(pfad, "w", encoding="utf-8") as f:
        f.write("\n".join(teile) + "\n")
    return pfad


def zurueck(grund):
    """Auf .vorher zurück: Bericht, sperren, .vorher kopieren und installieren, Meldung, Oberfläche neu starten."""
    sperre = os.path.join(DEST, ".rueckfall-laeuft")
    try:
        if time.time() - os.path.getmtime(sperre) < 600:
            notiz("Rückfall läuft schon")
            return "laeuft"
    except OSError:
        pass
    with open(sperre, "w") as f:
        f.write(str(os.getpid()))
    try:
        return _zurueck(grund)
    finally:
        _loeschen(sperre)


def _zurueck(grund):
    p = _lesen(PROBE, {}) or {}
    neu, alt = str(p.get("neu", "?")), str(p.get("alt", "?"))
    vorher = os.path.join(DEST, ".vorher")
    try:
        with open(os.path.join(vorher, "VERSION"), encoding="utf-8") as f:
            v_alt = f.read().strip()
    except OSError:
        v_alt = ""
    pfad = ""
    try:
        pfad = bericht(p, grund)
    except Exception as e:
        notiz(f"Bericht ließ sich nicht schreiben: {e}")
    try:
        sperren(neu, grund)
    except Exception as e:
        notiz(f"Version {neu} ließ sich nicht sperren: {e}")
    _loeschen(PROBE)                             # vor der Installation: die alte install.sh macht nichts scharf
    if not os.path.isfile(os.path.join(vorher, "install.sh")) or (v_alt and alt != "?" and v_alt != alt):
        text = f"Update auf {neu} ging schief – keine passende vorige Version da (gefunden: {v_alt or 'keine'})"
        notiz(text)
        _schreiben(ERGEBNIS, {"neu": neu, "alt": alt, "grund": grund, "zeit": time.time(), "ok": False,
                              "bericht": os.path.basename(pfad), "text": text, "gezeigt": False})
        return "ohne-vorher"
    # .vorher kopieren und von der Kopie installieren (install.sh räumt .vorher selbst weg). Auf der Karte, nicht in /tmp.
    tmp = os.path.join(os.path.dirname(DEST.rstrip("/")) or "/", ".zynsimple-rueckfall")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(vorher, os.path.join(tmp, "zynsimple-vorher"))
    env = dict(os.environ, ZS_DIR=DEST, ZS_NO_RESTART="1")
    notiz(f"RÜCKFALL installiere {alt} aus .vorher")
    with open(PROTOKOLL, "a", encoding="utf-8") as logf:
        try:
            rc = subprocess.call(["bash", os.path.join(tmp, "zynsimple-vorher", "install.sh")], stdout=logf,
                                 stderr=subprocess.STDOUT, env=env, timeout=600)
        except Exception as e:
            logf.write(f"install.sh: {e}\n")
            rc = -1
    shutil.rmtree(tmp, ignore_errors=True)
    ok = rc == 0
    text = (f"Update auf {neu} ging schief – zurück auf {alt}, Bericht gespeichert" if ok else
            f"Update auf {neu} ging schief – Rückfall auf {alt} ebenfalls gescheitert (Rückgabe {rc}), Bericht gespeichert")
    notiz(("RÜCKFALL fertig: " if ok else "RÜCKFALL gescheitert: ") + text)
    _schreiben(ERGEBNIS, {"neu": neu, "alt": alt, "grund": grund, "zeit": time.time(), "ok": ok,
                          "bericht": os.path.basename(pfad), "text": text, "gezeigt": False})
    # Ältere Fassungen kennen update-rueckfall.json nicht, zeigen aber „Update auf <Inhalt> fertig“
    try:
        with open(os.path.join(DEST, ".update_fertig"), "w", encoding="utf-8") as f:
            f.write(f"{alt} (zurück – {neu} ging schief, Bericht gespeichert)\n")
    except OSError:
        pass
    if pfad:                                     # die Ergebnis-Zeile auch in den Bericht
        try:
            with open(pfad, "a", encoding="utf-8") as f:
                f.write(f"\n--- Ergebnis ---\n{text}\n\n--- Rückfall-Protokoll (Ende) ---\n{_ende(PROTOKOLL, 6000)}\n")
        except OSError:
            pass
    if not OHNE_SYSTEM and not anderes_programm():
        _befehl(["systemctl", "restart", "--no-block", "zynthian"], 30)
    return "zurueck" if ok else "gescheitert"


# ---------------------------------------------------------------------------------------------------------
# Für die Anzeige (Mischpult, Zentrale)
# ---------------------------------------------------------------------------------------------------------
def meldung(max_alter=7 * 86400):
    """Letzter Rückfall {"text", "neu", "alt", "grund", "zeit", "gezeigt", "bericht"} oder None."""
    e = _lesen(ERGEBNIS)
    if not isinstance(e, dict) or time.time() - float(e.get("zeit", 0)) > max_alter:
        return None
    return e


def als_gezeigt(schluessel="gezeigt"):
    """Meldung gesehen – „gezeigt“ (Mischpult) und „gezeigt_zentrale“ (Zentrale) getrennt, jede Stelle zeigt sie einmal."""
    e = _lesen(ERGEBNIS)
    if isinstance(e, dict) and not e.get(schluessel):
        e[schluessel] = True
        _schreiben(ERGEBNIS, e)


def stand():
    return {"probe": _lesen(PROBE), "rueckfall": meldung(), "gesperrt": gesperrt_liste()}


def main(argv):
    was = argv[1] if len(argv) > 1 else "stand"
    if was == "scharf" and len(argv) >= 4:
        print(scharf(argv[2], argv[3]))
    elif was == "fertig":
        fertig()
    elif was == "pruefen":
        r = pruefen()
        if r != "wartet" and r != "keine":
            print(r)
    elif was == "zurueck":
        print(zurueck(" ".join(argv[2:]) or "von Hand"))
    elif was == "stand":
        print(json.dumps(stand(), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
