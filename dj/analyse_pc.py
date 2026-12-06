#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZynSimple – Analyse am PC (Zynthian-Seite, hängt sich in die Zentrale ein).

Tempo, Beatgrid, Tonart und Lautheit aller Titel rechnet sonst der Analyse-Dienst des Zynthian (dj/analyse-arbeiter.py),
ein Titel nach dem anderen, nur wenn nichts gespielt wird. Ein PC schafft dasselbe viel schneller – mit genau demselben
Rechenweg: dieselbe Quelle (dj/analyse/zs-analyse.cpp + qm-dsp) für Windows übersetzt (dj/pc/bin/zs-analyse-<abdruck>.exe),
derselbe ffmpeg-Befehl und dieselbe Stem-Regel (dj/mixxx_analyse.py, das der PC ebenfalls von hier lädt).
Das PC-Programm ist dj/pc/zynanalyse.py, gestartet von Zynthian-Stems (dj/pc/zynstems.py).

Ablauf (nur im Heimnetz, nie über den Fernzugriff):
  GET  /api/analyse/pc/liste?wer=&anzahl=&halten=   Arbeitsliste: dieselbe Auswahl wie der Arbeiter auf dem Pi. Die
                                                     Titel werden für diesen PC vorgemerkt (Ablaufzeit VORMERK_S, jede
                                                     Abfrage verlängert die, die er in „halten“ nennt). Der Pi-Arbeiter
                                                     überspringt vorgemerkte Titel – nichts läuft doppelt.
  GET  /api/analyse/pc/datei?kennung=                die Musikdatei (mit Range – Abbruch = weiterladen)
  POST /api/analyse/pc/ergebnis                      bpm, erster_schlag, tonart, wechsel, frames, rate, lufs, verfahren
  POST /api/analyse/pc/abgeben                       der PC kam nicht zurecht → der Zynthian macht es selbst
  GET  /pc/zynanalyse.py, /pc/mixxx_analyse.py, /pc/zs-analyse.exe   das Programm für den PC

Die Zentrale prüft jedes Ergebnis (gleiches Verfahren, Datei unverändert, Werte im möglichen Bereich, Länge passt) und
schreibt es über DENSELBEN Weg wie der Arbeiter (analyse-arbeiter.ergebnis_schreiben) – Beatgrid und Tonart baut sie
selbst in Mixxx' Format. Läuft das DJ-Pult (dann gehört Mixxx die Bibliothek), der Dauertest oder ist der Auftritts-Modus
an, wird das Ergebnis nur vorgemerkt (je Titel eine Datei im Ordner <PC_ERGEBNISSE>.d, atomar – auch tausende Titel einer
Nacht kosten so je Ergebnis nur eine kleine Datei) und später eingespielt: vom Arbeiter, sobald Mixxx zu ist und kein Dauertest
läuft, und von dj-einrichten vor dem nächsten Mixxx-Start. Der Dauertest spielt am Ende seinen Stand zurück und nimmt erst
DANACH die Sperre weg – die vorgemerkten Ergebnisse kommen also immer nach dem Zurückspielen hinein und gehen nie verloren.
Im Auftritts-Modus, bei „Pausieren“ und solange gespielt wird, bekommt der PC keine neue Arbeit – AUSSER während des
Dauertests: dann spielt nur der Test, und der Zynthian verteilt bloß Dateien und nimmt Ergebnisse an (die Bibliothek liest
er dabei ohne Sperre, damit Mixxx nie warten muss)."""
import hashlib
import importlib.util
import ipaddress
import json
import os
import threading
import time
from urllib.parse import parse_qs, urlparse

import mixxx_analyse as ma
import sicher_schreiben as sicher

HIER = os.path.dirname(os.path.abspath(__file__))
PC_ORDNER = os.path.join(HIER, "pc")
BIN = os.path.join(PC_ORDNER, "bin")
AKTIV = os.environ.get("ZS_ANALYSE_PC_AKTIV", "/run/zynsimple-analyse-pc")      # der PC meldet sich
AKTIV_S = 150
VORMERK_S = 20 * 60          # so lange gehört ein Titel dem PC, ohne dass er sich meldet
ANZAHL_MAX = 32
PC_DATEIEN = ("zynanalyse.py", "mixxx_analyse.py")
_modul = {}
_schloss = threading.Lock()


class Fehler(ValueError):
    pass


def arbeiter():
    """dj/analyse-arbeiter.py als Modul (Auswahl, Pausen-Regeln, Schreiben) – einmal geladen."""
    if "a" not in _modul:
        spec = importlib.util.spec_from_file_location("zs_analyse_arbeiter", os.path.join(HIER, "analyse-arbeiter.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _modul["a"] = m
    return _modul["a"]


# ---------------------------------------------------------------------------------------------
# Das Programm für den PC
# ---------------------------------------------------------------------------------------------
def version():
    """Version von dj/pc/zynanalyse.py – hat der PC eine andere, holt er sich die neue (Update von selbst)."""
    try:
        with open(os.path.join(PC_ORDNER, "zynanalyse.py"), encoding="utf-8") as f:
            for z in f:
                if z.startswith("VERSION"):
                    return z.split("=", 1)[1].strip().strip('"\'')
    except OSError:
        pass
    return ""


def verfahren():
    """Kennung des Rechenwegs: Abdruck der Quelle (zs-analyse.cpp + qm-dsp). Nur Ergebnisse mit derselben Kennung
    werden angenommen."""
    if "abdruck" not in _modul:
        _modul["abdruck"] = ma._fingerabdruck()
    return _modul["abdruck"]


def exe_pfad():
    """Die zur Quelle passende Windows-Fassung – oder None (dann bekommt der PC keine Arbeit)."""
    p = os.path.join(BIN, f"zs-analyse-{verfahren()}.exe")
    return p if os.path.isfile(p) else None


def exe_info():
    p = exe_pfad()
    if not p:
        return None
    st = os.stat(p)
    gemerkt = _modul.get("exe")
    if not gemerkt or gemerkt[0] != (p, st.st_size, st.st_mtime):
        with open(p, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()
        _modul["exe"] = gemerkt = ((p, st.st_size, st.st_mtime), {"verfahren": verfahren(), "groesse": st.st_size, "sha256": h})
    return gemerkt[1]


def pc_datei(name):
    """Pfad einer Datei, die der PC laden darf (nichts Geheimes)."""
    if name == "zs-analyse.exe":
        p = exe_pfad()
        if not p:
            raise Fehler("Für diese Version gibt es das Analyse-Programm für Windows noch nicht")
        return p
    if name == "mixxx_analyse.py":
        return os.path.join(HIER, name)
    if name in PC_DATEIEN:
        return os.path.join(PC_ORDNER, name)
    raise Fehler("unbekannt")


# ---------------------------------------------------------------------------------------------
# Vormerkungen
# ---------------------------------------------------------------------------------------------
def _vormerkung_datei():
    return arbeiter().PC_VORMERKUNG


def _ergebnis_datei():
    """alte Sammeldatei (bis 10.93) – wird beim Einspielen noch gelesen und dann gelöscht"""
    return arbeiter().PC_ERGEBNISSE


def _ergebnis_ordner():
    return os.path.splitext(arbeiter().PC_ERGEBNISSE)[0] + ".d"


def wartende_ids():
    """Kennungen der Titel, deren Ergebnis vorgemerkt wartet (nur die Dateinamen – billig, auch bei tausenden)."""
    try:
        ids = {n[:-5] for n in os.listdir(_ergebnis_ordner()) if n.endswith(".json")}
    except OSError:
        ids = set()
    if os.path.exists(_ergebnis_datei()):
        try:
            ids |= set((sicher.json_lesen(_ergebnis_datei(), {}) or {}).keys())
        except Exception:
            pass
    return ids


def wartende():
    """{kennung: eintrag} aller vorgemerkten Ergebnisse (liest jede Datei – nur zum Einspielen)."""
    d = {}
    if os.path.exists(_ergebnis_datei()):
        try:
            d.update(sicher.json_lesen(_ergebnis_datei(), {}) or {})
        except Exception:
            pass
    try:
        namen = sorted(n for n in os.listdir(_ergebnis_ordner()) if n.endswith(".json"))
    except OSError:
        namen = []
    for n in namen:
        try:
            with open(os.path.join(_ergebnis_ordner(), n), encoding="utf-8") as f:
                d[n[:-5]] = json.load(f)
        except (OSError, ValueError):
            pass
    return d


def _bibliothek_lesen():
    """Lesende Verbindung zur Bibliothek. Läuft Mixxx (z. B. im Dauertest), ohne jede Sperre („immutable“): Mixxx muss
    dann nie auf uns warten; im schlimmsten Fall lesen wir einen halb geschriebenen Stand und versuchen es später."""
    a = arbeiter()
    if sicher.mixxx_laeuft():
        import sqlite3
        return sqlite3.connect(f"file:{a.DB}?mode=ro&immutable=1", uri=True, timeout=5)
    return sicher.db_verbinden(a.DB, zeitgrenze=10)


def _vormerkungen(jetzt):
    d = sicher.json_lesen(_vormerkung_datei(), {}) or {}
    return {k: v for k, v in d.items() if isinstance(v, dict) and float(v.get("bis", 0)) > jetzt}


def _melden(wer):
    try:
        with open(AKTIV, "w", encoding="utf-8") as f:
            f.write(str(wer or "PC")[:60])
    except OSError:
        pass


def aktiv():
    try:
        return time.time() - os.path.getmtime(AKTIV) < AKTIV_S
    except OSError:
        return False


def _pi_aktuell():
    """Den Titel, an dem der Zynthian gerade selbst rechnet, bekommt der PC nicht."""
    try:
        with open(arbeiter().STATUS, encoding="utf-8") as f:
            st = json.load(f)
        if not st.get("pause") and time.time() - float(st.get("t", 0)) < 600:
            return st.get("aktuell_pfad") or ""
    except (OSError, ValueError):
        pass
    return ""


def warum_pause():
    """Grund, warum der PC gerade keine Arbeit bekommt – leer = es darf gerechnet werden."""
    a = arbeiter()
    if os.path.exists(a.AUFTRITT):
        return "Auftritts-Modus – heute Abend wird nicht analysiert"
    bis = a.hand_pause()
    if bis is not None:
        return a.hand_pause_text(bis) + " (Zentrale → Im Hintergrund)"
    if not a.einstellung_an():
        return "„Titel automatisch analysieren“ ist am Zynthian ausgeschaltet"
    if not os.path.exists(a.DB):
        return "keine DJ-Bibliothek (DJ-Pult noch nie gestartet)"
    if not exe_pfad():
        return "das Analyse-Programm für Windows fehlt in dieser Version – der Zynthian rechnet selbst"
    if a.wird_gespielt() and not _dauertest_laeuft():
        return "am Zynthian wird gerade gespielt"       # im Dauertest spielt nur der Test – der PC darf weiterrechnen
    return ""


def liste(wer="", anzahl=1, halten=()):
    """Arbeitsliste für einen PC. → {"titel": [...], "pause", "offen", "version", "werkzeug"}"""
    wer = str(wer or "PC")[:60]
    _melden(wer)
    a = arbeiter()
    anzahl = max(0, min(ANZAHL_MAX, int(anzahl or 0)))
    halten = {str(k) for k in halten if k}
    antwort = {"titel": [], "pause": "", "offen": 0, "version": version(), "werkzeug": exe_info(), "verfahren": verfahren()}
    with _schloss, sicher.sperre(_vormerkung_datei()):
        jetzt = time.time()
        vm = _vormerkungen(jetzt)
        for k in halten:                             # was der PC gerade rechnet, bleibt seins
            if k in vm and vm[k].get("wer") == wer:
                vm[k]["bis"] = jetzt + VORMERK_S
        grund = warum_pause()
        antwort["pause"] = grund
        if grund:
            sicher.json_schreiben(_vormerkung_datei(), vm, sichern=False)
            return antwort
        try:
            con = _bibliothek_lesen()
            try:
                offen = a.offene(con, a.gemerkt_lesen(), a.lautheit_an())
            finally:
                con.close()
        except Exception:
            antwort["pause"] = "die DJ-Bibliothek ist gerade beschäftigt – gleich nochmal"
            sicher.json_schreiben(_vormerkung_datei(), vm, sichern=False)
            return antwort
        einst = ma.mixxx_einstellungen()
        wartend = wartende_ids()
        selbst = _pi_aktuell()
        fremd = {v["pfad"] for k, v in vm.items() if v.get("wer") != wer or k in halten}
        neu, rest = [], 0
        for tid, pfad, rate, b, k, sig, rg in offen:
            mit_b, mit_k = bool(b and einst["bpm"]), bool(k and einst["key"])
            if not (mit_b or mit_k or rg) or str(tid) in wartend or pfad == selbst or pfad in fremd:
                continue
            if len(neu) >= anzahl:
                rest += 1
                continue
            alt = vm.get(str(tid))
            if alt and alt.get("wer") == wer and alt.get("sig") == sig:
                eintrag = alt                       # war schon seins (Programm neu gestartet) → weiter, gleiche Angaben
            else:
                try:
                    rate = rate or ma._abtastrate(pfad)
                    if not rate:
                        continue
                    b_sp, k_sp = ma.spuren_fuer(pfad, einst)
                    eintrag = {"pfad": pfad, "sig": sig, "rate": int(rate), "bpm": mit_b, "tonart": mit_k, "lautheit": bool(rg),
                               "b_spuren": b_sp, "k_spuren": k_sp, "groesse": os.path.getsize(pfad), "abdruck": ma.abdruck(pfad)}
                except Exception:
                    continue
            eintrag.update(wer=wer, bis=jetzt + VORMERK_S)
            vm[str(tid)] = eintrag
            neu.append(dict({k_: v for k_, v in eintrag.items() if k_ not in ("pfad", "wer", "bis")},
                            kennung=str(tid), name=os.path.basename(pfad), endung=os.path.splitext(pfad)[1].lower()))
        sicher.json_schreiben(_vormerkung_datei(), vm, sichern=False)
    antwort["titel"] = neu
    antwort["offen"] = rest + len(neu)
    return antwort


def _vorgemerkt(kennung):
    v = _vormerkungen(time.time()).get(str(kennung))
    if not v:
        raise Fehler("Diesen Titel hat gerade kein PC (Vormerkung abgelaufen?)")
    return v


def datei(kennung):
    """Pfad der Musikdatei für den PC – nur für vorgemerkte Titel."""
    v = _vorgemerkt(kennung)
    try:
        st = os.stat(v["pfad"])
    except OSError:
        raise Fehler("Den Titel gibt es nicht mehr")
    if f"{st.st_size}|{int(st.st_mtime)}" != v.get("sig"):
        raise Fehler("Der Titel wurde inzwischen geändert")
    return v["pfad"]


def _loesen(kennung):
    with _schloss, sicher.sperre(_vormerkung_datei()):
        vm = sicher.json_lesen(_vormerkung_datei(), {}) or {}
        if vm.pop(str(kennung), None) is not None:
            sicher.json_schreiben(_vormerkung_datei(), vm, sichern=False)


def abgeben(kennung, grund=""):
    _loesen(kennung)
    return "zurückgegeben – der Zynthian rechnet diesen Titel selbst"


# ---------------------------------------------------------------------------------------------
# Ergebnis prüfen und schreiben
# ---------------------------------------------------------------------------------------------
def _zahl(x, name):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or x in (float("inf"), float("-inf")):
        raise Fehler(f"Ergebnis unbrauchbar ({name})")
    return x


def pruefen(v, d):
    """Ist das Ergebnis plausibel und mit demselben Verfahren gerechnet? → erg (nur die gefragten Teile), lufs"""
    if str(d.get("verfahren", "")) != verfahren():
        raise Fehler("Anderes Rechenverfahren als auf dem Zynthian – bitte das PC-Programm neu starten (holt sich die neue Fassung)")
    if int(_zahl(d.get("rate"), "Abtastrate")) != int(v["rate"]):
        raise Fehler("Falsche Abtastrate – so rechnet der Zynthian nicht")
    erg = {}
    frames = int(_zahl(d.get("frames", 0), "Länge"))
    if v.get("bpm") or v.get("tonart"):
        if frames <= 0:
            raise Fehler("Ergebnis unbrauchbar (keine Länge)")
        dauer = _dauer(v)
        if dauer and abs(frames / v["rate"] - dauer) > max(3.0, 0.03 * dauer):
            raise Fehler("Die Länge passt nicht zum Titel – Datei kam wohl unvollständig an")
        erg["frames"] = frames
    if v.get("bpm"):
        bpm = float(_zahl(d.get("bpm"), "BPM"))
        schlag = float(_zahl(d.get("erster_schlag", 0), "erster Schlag"))
        if bpm and not (20.0 <= bpm <= 400.0):
            raise Fehler("BPM außerhalb des möglichen Bereichs")
        if bpm and not (0 <= schlag <= frames):
            raise Fehler("Erster Schlag liegt außerhalb des Titels")
        erg.update(bpm=bpm, erster_schlag=schlag)
    if v.get("tonart"):
        t = _zahl(d.get("tonart"), "Tonart")
        w = d.get("wechsel") or []
        if int(t) != t or not 0 <= t <= 24 or not isinstance(w, list) or len(w) > 20000:
            raise Fehler("Tonart unbrauchbar")
        for x in w:
            if (not isinstance(x, list) or len(x) != 2 or int(_zahl(x[0], "Tonart")) != x[0] or not 1 <= x[0] <= 24
                    or not 0 <= _zahl(x[1], "Stelle") <= frames):
                raise Fehler("Tonart-Wechsel unbrauchbar")
        if t and (not w or t not in {x[0] for x in w}):
            raise Fehler("Tonart passt nicht zu den Wechseln")
        erg.update(tonart=int(t), wechsel=[[int(a_), int(b_)] for a_, b_ in w])
    lufs = d.get("lufs")
    if v.get("lautheit") and lufs is not None:
        lufs = float(_zahl(lufs, "Lautheit"))
        if not -70.0 < lufs < 0.0:
            raise Fehler("Lautheit außerhalb des möglichen Bereichs")
    else:
        lufs = None
    return erg, lufs


def _dauer(v):
    """Länge laut Bibliothek (Sekunden) – zum Gegenprüfen; 0 = unbekannt."""
    try:
        con = _bibliothek_lesen()
        try:
            z = con.execute("SELECT l.duration FROM library l JOIN track_locations t ON l.location = t.id WHERE t.location = ?",
                            (v["pfad"],)).fetchone()
        finally:
            con.close()
        return float(z[0] or 0) if z else 0.0
    except Exception:
        return 0.0


def ergebnis(d):
    """Ein Ergebnis vom PC annehmen. → {"geschrieben": [...]} oder {"vorgemerkt": True}"""
    kennung = str(d.get("kennung", ""))
    v = _vorgemerkt(kennung)
    try:
        st = os.stat(v["pfad"])
        geaendert = f"{st.st_size}|{int(st.st_mtime)}" != v["sig"] or str(d.get("sig", v["sig"])) != v["sig"]
    except OSError:
        geaendert = True
    if geaendert:
        _loesen(kennung)
        raise Fehler("Der Titel wurde inzwischen geändert oder gelöscht")
    try:
        erg, lufs = pruefen(v, d)
    except Fehler:
        _loesen(kennung)                     # unbrauchbar → der Zynthian rechnet ihn selbst
        raise
    rg = ma.lufs_zu_replaygain(lufs) if lufs is not None else None
    zeiten_merken(v, d)
    eintrag = {"tid": int(kennung), "pfad": v["pfad"], "sig": v["sig"], "erg": erg, "rg": rg, "gefragt_rg": bool(v.get("lautheit")),
               "verfahren": verfahren(), "t": int(time.time()), "wer": v.get("wer", "")}
    a = arbeiter()
    if os.path.exists(a.AUFTRITT) or sicher.mixxx_laeuft() or _dauertest_laeuft():
        _vormerken(kennung, eintrag)
        return {"vorgemerkt": True, "text": "vorgemerkt – wird eingetragen, sobald das DJ-Pult zu ist und kein Dauertest läuft"}
    try:
        r = a.ergebnis_schreiben(eintrag["tid"], v["pfad"], v["sig"], erg, rg, eintrag["gefragt_rg"])
    except sicher.MixxxLaeuft:
        _vormerken(kennung, eintrag)
        return {"vorgemerkt": True, "text": "vorgemerkt – wird eingetragen, sobald das DJ-Pult zu ist"}
    _loesen(kennung)
    return {"geschrieben": r["geschrieben"], "gemerkt": r["gemerkt"]}


def _zeiten_log():
    return os.environ.get("ZS_ANALYSE_PC_LOG") or os.path.join(os.path.dirname(arbeiter().PC_VORMERKUNG), "analyse-pc.log")


def zeiten_merken(v, d):
    """Eine Zeile je Titel ins Protokoll dj/analyse-pc.log (kommt mit der Gesamt-Diagnose): wie lange Laden, Warten und
    Rechnen am PC dauerten und wie viele zugleich liefen – damit „schneller oder nicht?“ nachprüfbar ist. Nie blockierend
    für das Ergebnis: Fehler hier werden verschluckt; die Datei bleibt unter 3000 Zeilen."""
    z = d.get("zeiten")
    if not isinstance(z, dict):
        return
    try:
        def zahl(k):
            try:
                return float(z.get(k) or 0)
            except (TypeError, ValueError):
                return 0.0
        zeile = (time.strftime("%Y-%m-%d %H:%M:%S") + f" PC {str(v.get('wer', '?'))[:30]} · Fassung {str(d.get('programm', '?'))[:5]}"
                 + f" · {os.path.basename(v.get('pfad', ''))[:60]} · "
                 + ("lag am PC" if z.get("lokal") else f"laden {zahl('laden_s'):.1f} s ({zahl('mb'):.0f} MB)")
                 + f" · warten {zahl('warten_s'):.1f} s · rechnen {zahl('rechnen_s'):.1f} s"
                 + f" · {int(zahl('zugleich'))} zugleich (Ziel {int(zahl('ziel'))}, {int(zahl('echt'))} echte / "
                 + f"{int(zahl('kerne'))} logische Kerne)" + (" · Stems am Prozessor" if z.get("stems_cpu") else "") + "\n")
        p = _zeiten_log()
        with open(p, "a", encoding="utf-8") as f:
            f.write(zeile)
        if os.path.getsize(p) > 600_000:
            with open(p, encoding="utf-8", errors="replace") as f:
                rest = f.readlines()[-3000:]
            with open(p + ".neu", "w", encoding="utf-8") as f:
                f.writelines(rest)
            os.replace(p + ".neu", p)
    except Exception:
        pass


def _dauertest_laeuft():
    """Läuft gerade ein Dauertest (Marke jünger als 90 s)? Dann nichts in die Bibliothek schreiben – der Test spielt am
    Ende seinen Stand zurück; die Ergebnisse warten und kommen danach hinein."""
    try:
        return time.time() - os.path.getmtime(os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")) < 90
    except OSError:
        return False


def _vormerken(kennung, eintrag):
    """Ergebnis aufheben (DJ-Pult, Dauertest oder Auftritt) – eine Datei je Titel, atomar; die Vormerkung wird frei."""
    ordner = _ergebnis_ordner()
    os.makedirs(ordner, exist_ok=True)
    ziel = os.path.join(ordner, f"{int(kennung)}.json")
    with open(ziel + ".neu", "w", encoding="utf-8") as f:
        json.dump(eintrag, f, ensure_ascii=False)
    os.replace(ziel + ".neu", ziel)
    _loesen(kennung)


def einspielen(zeitgrenze=20.0):
    """Vorgemerkte Ergebnisse in die Bibliothek – nur, wenn Mixxx nicht läuft und kein Auftritt ist. Was sich inzwischen
    geändert hat (Datei, Verfahren) oder was Mixxx inzwischen selbst analysiert hat, fällt weg. → Zahl der Titel"""
    a = arbeiter()
    datei_ = _ergebnis_datei()
    if not wartende_ids() or os.path.exists(a.AUFTRITT) or sicher.mixxx_laeuft() or _dauertest_laeuft():
        return 0
    ende = time.time() + zeitgrenze
    n = 0
    with sicher.sperre(datei_):
        if os.path.exists(datei_):                  # alte Sammeldatei (bis 10.93): in den Ordner umziehen
            for k, e in (sicher.json_lesen(datei_, {}) or {}).items():
                try:
                    _vormerken_still(k, e)
                except (OSError, ValueError):
                    pass
            try:
                os.remove(datei_)
            except OSError:
                pass
        d = wartende()
        erledigt = []
        for k in list(d):
            if time.time() > ende:
                break
            e = d[k]
            try:
                st = os.stat(e["pfad"])
                gueltig = f"{st.st_size}|{int(st.st_mtime)}" == e["sig"] and e.get("verfahren") == verfahren()
            except (OSError, KeyError, TypeError):
                gueltig = False
            if gueltig:
                try:
                    if a.ergebnis_schreiben(int(e["tid"]), e["pfad"], e["sig"], e.get("erg") or {}, e.get("rg"),
                                            bool(e.get("gefragt_rg")))["geschrieben"]:
                        n += 1
                except sicher.MixxxLaeuft:
                    break
                except Exception:
                    pass
            erledigt.append(k)
        for k in erledigt:                          # eingetragen oder ungültig: Datei weg
            try:
                os.remove(os.path.join(_ergebnis_ordner(), f"{int(k)}.json"))
            except (OSError, ValueError):
                pass
        if not os.path.exists(datei_):
            try:
                os.remove(datei_ + ".bak")          # Rest der alten Sammeldatei
            except OSError:
                pass
    return n


def _vormerken_still(kennung, eintrag):
    """wie _vormerken, aber ohne die Vormerkung zu lösen (beim Umzug der alten Sammeldatei)"""
    ordner = _ergebnis_ordner()
    os.makedirs(ordner, exist_ok=True)
    ziel = os.path.join(ordner, f"{int(kennung)}.json")
    with open(ziel + ".neu", "w", encoding="utf-8") as f:
        json.dump(eintrag, f, ensure_ascii=False)
    os.replace(ziel + ".neu", ziel)


def stand():
    jetzt = time.time()
    try:
        vm = _vormerkungen(jetzt)
    except Exception:
        vm = {}
    try:
        warten = len(wartende_ids())
    except Exception:
        warten = 0
    wer = ""
    if aktiv():
        try:
            with open(AKTIV, encoding="utf-8") as f:
                wer = f.read().strip()
        except OSError:
            pass
    return {"aktiv": aktiv(), "wer": wer, "beim_pc": len(vm), "vorgemerkt": warten, "programm_da": bool(exe_pfad()),
            "version": version()}


# ---------------------------------------------------------------------------------------------
# In die Zentrale einhängen
# ---------------------------------------------------------------------------------------------
def heimnetz(ip):
    """Nur aus dem eigenen Netz (privat, Link-Local, das Gerät selbst) – nicht über Tailscale (100.64/10) o. Ä."""
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
        if getattr(a, "ipv4_mapped", None):
            a = a.ipv4_mapped
        if a in ipaddress.ip_network("100.64.0.0/10"):
            return False
        if a.version == 6 and a in ipaddress.ip_network("fd7a:115c:a1e0::/48"):     # Tailscale über IPv6
            return False
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


def einhaengen(klasse):
    """Endpunkte vor do_GET/do_POST der Zentrale hängen. Mehrfach aufrufen schadet nicht."""
    if klasse.__dict__.get("_analyse_pc_eingehaengt"):
        return klasse
    vorher_get, vorher_post = klasse.do_GET, klasse.do_POST

    def _darf(self, p):
        if getattr(self, "AUSSEN", False) or not heimnetz(self.client_address[0]):
            self.antwort(403, {"fehler": "Das geht nur im Heimnetz"})
            return False
        if not p.startswith("/pc/") and not self.erlaubt():
            self.antwort(401, {"fehler": "pin"})
            return False
        return True

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if not (p.startswith("/api/analyse/pc/") or p in ("/pc/zynanalyse.py", "/pc/mixxx_analyse.py", "/pc/zs-analyse.exe")):
            return vorher_get(self)
        if not _darf(self, p):
            return
        q = parse_qs(u.query)
        try:
            if p.startswith("/pc/"):
                pfad = pc_datei(p.split("/")[-1])
                if p.endswith(".exe"):
                    return self.datei_senden(pfad, "application/octet-stream")
                with open(pfad, "rb") as f:
                    return self.antwort(200, f.read(), "application/octet-stream")
            if p == "/api/analyse/pc/liste":
                halten = [x for x in q.get("halten", [""])[0].split(",") if x]
                return self.antwort(200, liste(q.get("wer", [""])[0], int(q.get("anzahl", ["1"])[0] or 0), halten))
            if p == "/api/analyse/pc/datei":
                return self.datei_senden(datei(q.get("kennung", [""])[0]), "application/octet-stream")
            if p == "/api/analyse/pc/stand":
                return self.antwort(200, stand())
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except (ValueError, RuntimeError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        p = urlparse(self.path).path
        if not p.startswith("/api/analyse/pc/"):
            return vorher_post(self)
        if not _darf(self, p):
            return
        try:
            d = self.daten()
            if p == "/api/analyse/pc/ergebnis":
                return self.antwort(200, dict(ergebnis(d), ok=True))
            if p == "/api/analyse/pc/abgeben":
                return self.antwort(200, {"ok": True, "text": abgeben(str(d.get("kennung", "")), str(d.get("grund", "")))})
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except (ValueError, RuntimeError, KeyError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    klasse.do_GET = do_GET
    klasse.do_POST = do_POST
    klasse._analyse_pc_eingehaengt = True
    return klasse
