#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: Tempo, Beatgrid, Tonart und Lautheit aller Titel im Hintergrund ermitteln.

Seit 7.9 rechnet der Arbeiter nicht mehr selbst „ungefähr“, sondern genau wie Mixxx beim Laden (dj/mixxx_analyse.py:
dieselben Verfahren, ganzer Titel, Mixxx' Speicherformat für Beatgrid und Tonart). Die Titelliste zeigt dadurch schon
vorher die Werte, die das DJ-Pult beim Laden hat – nichts springt mehr, und Mixxx muss beim Laden nichts nachrechnen.
Was Mixxx selbst schon analysiert hat oder was aus den Dateiangaben stammt und Mixxx so behält, bleibt unangetastet.
Die frühere Schätzung (nur eine BPM-Zahl ohne Beatgrid, Tonart aus 90 Sekunden) wird dabei ersetzt.

Lautheit (seit 7.2, für „Lautstärke angleichen“): ganzer Titel nach EBU R128 (ffmpeg ebur128, dieselbe Messung wie
Mixxx' ReplayGain 2 mit libebur128). Eingetragen wird library.replaygain wie Mixxx selbst: als linearer Faktor
10^((−18 − LUFS) / 20), Bezug −18 LUFS – nur bei Titeln ohne Wert.

Rücksicht: niedrigste Priorität; ruht, solange gespielt wird (DJ-Pult, Barden Beats, Tekk-Maschine, Bard Hero,
oder Ton/MIDI im Mischpult) – und schreibt nur, solange Mixxx nicht läuft.
Abschaltbar: Einstellungen → DJ-Pult → „Titel automatisch analysieren“. Status: /tmp/zynsimple-analyse.json
"""
import json
import os
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mixxx_analyse as ma  # noqa: E402
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

DATEN = "/zynthian/zynthian-my-data/dj"
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
ZS_JSON = "/zynthian/zynthian-my-data/zynsimple/zynsimple.json"
STATUS = "/tmp/zynsimple-analyse.json"
GEMERKT = os.path.join(DATEN, ".analyse-erledigt.json")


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
        return bool(sicher.json_lesen(ZS_JSON, {}).get("dj_analyse", True))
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


GEMERKT_FASSUNG = 5      # erhöhen, wenn sich das Verfahren ändert: dann wird alles Gescheiterte noch einmal versucht


def gemerkt_lesen():
    """Titel, bei denen nichts Brauchbares herauskam (Pfad → Größe|Zeit). Aus einer älteren Fassung: verwerfen."""
    try:
        d = sicher.json_lesen(GEMERKT, {})
        return d if d.get("_fassung") == GEMERKT_FASSUNG else {"_fassung": GEMERKT_FASSUNG}
    except Exception:
        return {"_fassung": GEMERKT_FASSUNG}


gemerkt = gemerkt_lesen           # alter Name


def merken(d):
    try:
        with sicher.sperre(GEMERKT):                 # dieselbe Datei leert/ändert auch die Zentrale
            sicher.json_schreiben(GEMERKT, d)
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------
# Hören
# ---------------------------------------------------------------------------------------------
WerkzeugFehlt = ma.WerkzeugFehlt     # ffmpeg oder das Analyse-Programm fehlt – nicht der Titel ist schuld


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


# ---------------------------------------------------------------------------------------------
# Lautheit (EBU R128)
# ---------------------------------------------------------------------------------------------
RG_BEZUG_LUFS = ma.RG_BEZUG_LUFS          # Mixxx: kReplayGain2ReferenceLUFS (src/analyzer/analyzerebur128.cpp)


def lautheit_an():
    """„Lautstärke angleichen“ (☰ → ⚙ Einstellungen → Ton) – aus: keine Rechenzeit für die Messung."""
    try:
        return str(sicher.json_lesen(ZS_JSON, {}).get("dj_lautheit", "1")) != "0"
    except Exception:
        return True


lufs_lesen = ma.lufs_lesen                  # gemeinsam mit der Analyse am PC (dj/mixxx_analyse.py)
lufs_zu_replaygain = ma.lufs_zu_replaygain


def lautheit(pfad):
    """Ganzen Titel nach EBU R128 messen (niedrigste Priorität). → LUFS oder None."""
    if not ffmpeg_da():
        raise WerkzeugFehlt()
    return ma.lautheit_messen(pfad)


# ---------------------------------------------------------------------------------------------
OFFEN_SQL = ma.OFFEN_SQL


def offene(con, erledigt, mit_lautheit=False):
    """Titel, die Mixxx beim Laden noch analysieren würde (kein Beatgrid, keine gespeicherte Tonart – auch alte
    Schätzungen) – und, wenn angleichen an ist, die ohne Lautheit (replaygain ≤ 0).
    Einträge: (id, pfad, abtastrate, beats?, tonart?, signatur, lautheit?)"""
    rg = " OR IFNULL(l.replaygain, 0) <= 0" if mit_lautheit else ""
    rows = con.execute(
        "SELECT l.id, t.location, l.samplerate, l.beats, l.beats_version, l.beats_sub_version, IFNULL(l.bpm_lock, 0), "
        "l.keys, l.replaygain FROM library l JOIN track_locations t ON l.location = t.id "
        "WHERE l.mixxx_deleted = 0 AND t.fs_deleted = 0 AND (" + OFFEN_SQL + rg + ") "
        "ORDER BY l.datetime_added DESC").fetchall()
    out = []
    for tid, pfad, rate, beats, bv, bsv, lock, keys, rgwert in rows:
        b = ma.braucht_beats(beats, bv, bsv, lock)
        k = ma.braucht_tonart(keys)
        braucht_rg = bool(mit_lautheit and not (rgwert and rgwert > 0))
        if not (b or k or braucht_rg):
            continue
        try:
            st = os.stat(pfad)
        except OSError:
            continue
        if erledigt.get(pfad) == f"{st.st_size}|{int(st.st_mtime)}":
            continue                      # schon versucht (nichts Brauchbares gefunden)
        out.append((tid, pfad, int(rate or 0), b, k, f"{st.st_size}|{int(st.st_mtime)}", braucht_rg))
    return out


def fehlende(con):
    """Titel, die Mixxx beim Laden noch analysieren müsste (auch die, bei denen die Analyse nichts fand)."""
    return con.execute("SELECT COUNT(*) FROM library l JOIN track_locations t ON l.location = t.id WHERE l.mixxx_deleted = 0 "
                       "AND t.fs_deleted = 0 AND (" + OFFEN_SQL + ")").fetchone()[0]


def eintragen(tid, werte, replaygain=None):
    """werte: Spalten aus mixxx_analyse.spalten() – Beatgrid und Tonart in Mixxx' eigenem Format."""
    con = sicher.db_verbinden(DB, schreiben=True, zeitgrenze=10)   # verweigert, falls Mixxx inzwischen läuft
    try:
        _eintragen(con, tid, werte, replaygain)
        con.commit()
    finally:
        con.close()


def _eintragen(con, tid, werte, replaygain):
    if replaygain and replaygain > 0:   # wie Mixxx: linearer Faktor, nur wenn noch keiner da ist
        con.execute("UPDATE library SET replaygain = ? WHERE id = ? AND IFNULL(replaygain, 0) <= 0",
                    (float(replaygain), tid))
    if werte:
        namen = list(werte)
        con.execute("UPDATE library SET " + ", ".join(f"{n} = ?" for n in namen) + " WHERE id = ?",
                    [sqlite3.Binary(werte[n]) if isinstance(werte[n], bytes) else werte[n] for n in namen] + [tid])


def ergebnis_schreiben(tid, pfad, sig, erg, rg, gefragt_rg, erledigt=None, einst=None, mixxx_pruefen=None):
    """Ein fertiges Ergebnis in die Bibliothek – DER gemeinsame Weg für den Zynthian selbst und für die Analyse am PC
    (dj/analyse_pc.py, auch beim Einspielen vorgemerkter Ergebnisse). Liest die Zeile frisch und schreibt nur, was dort
    noch fehlt und was Mixxx' Einstellungen genauso rechnen würden – hat Mixxx inzwischen selbst analysiert, bleibt
    dessen Wert. Was gefragt war, aber nicht bestimmbar ist, kommt in die Liste „versucht“ (erledigt), damit es nicht
    endlos wiederholt wird. Wirft sicher.MixxxLaeuft, solange das DJ-Pult läuft.
    erg: {"bpm", "erster_schlag", "tonart", "wechsel"} (Teile dürfen fehlen) · rg: ReplayGain-Faktor oder None
    → {"geschrieben": [...], "gemerkt": bool}"""
    einst = einst or ma.mixxx_einstellungen()
    erg = erg or {}
    con = sicher.db_verbinden(DB, schreiben=True, zeitgrenze=10, mixxx_pruefen=mixxx_pruefen)
    try:
        z = con.execute("SELECT beats, beats_version, beats_sub_version, IFNULL(bpm_lock, 0), keys, replaygain "
                        "FROM library WHERE id = ?", (tid,)).fetchone()
        if z is None:
            return {"geschrieben": [], "gemerkt": False}
        braucht_b = ma.braucht_beats(z[0], z[1], z[2], z[3])
        braucht_k = ma.braucht_tonart(z[4])
        braucht_rg = bool(gefragt_rg and not (z[5] and z[5] > 0))
        werte = ma.spalten(erg, braucht_b and einst["bpm"] and "bpm" in erg, braucht_k and einst["key"] and "tonart" in erg)
        rg = rg if (braucht_rg and rg and rg > 0) else None
        if werte or rg:
            _eintragen(con, tid, werte, rg)
            con.commit()
    finally:
        con.close()
    geschrieben = (["beats"] if "beats" in werte else []) + (["keys"] if "keys" in werte else []) + (["replaygain"] if rg else [])
    gemerkt = False
    # was sich nicht bestimmen ließ (oder Mixxx anders rechnen würde), nicht endlos wiederholen
    if (braucht_b and "beats" not in werte) or (braucht_k and "keys" not in werte) or (braucht_rg and not rg):
        d = erledigt if erledigt is not None else gemerkt_lesen()
        d[pfad] = sig
        merken(d)
        gemerkt = True
    return {"geschrieben": geschrieben, "gemerkt": gemerkt}


# ---------------------------------------------------------------------------------------------
# Analyse am PC (dj/analyse_pc.py): Titel, die gerade ein PC rechnet, und vorgemerkte Ergebnisse überspringt der
# Zynthian – sonst rechnen beide denselben Titel.
# ---------------------------------------------------------------------------------------------
PC_VORMERKUNG = os.environ.get("ZS_ANALYSE_PC", os.path.join(DATEN, ".analyse-pc.json"))
PC_ERGEBNISSE = os.environ.get("ZS_ANALYSE_PC_ERGEBNISSE", os.path.join(DATEN, ".analyse-pc-ergebnisse.json"))


def beim_pc(jetzt=None):
    """Pfade, die ein PC gerade rechnet (Vormerkung noch nicht abgelaufen) oder deren Ergebnis schon wartet."""
    jetzt = jetzt or time.time()
    pfade = set()
    try:
        for v in (sicher.json_lesen(PC_VORMERKUNG, {}) or {}).values():
            if isinstance(v, dict) and float(v.get("bis", 0)) > jetzt:
                pfade.add(v.get("pfad"))
    except Exception:
        pass
    try:
        for v in (sicher.json_lesen(PC_ERGEBNISSE, {}) or {}).values():
            if isinstance(v, dict):
                pfade.add(v.get("pfad"))
    except Exception:
        pass
    pfade |= _wartende_pfade()
    pfade.discard(None)
    return pfade


_wartend_zwischen = {"stand": None, "pfade": set()}


def _wartende_pfade():
    """Pfade der vorgemerkten PC-Ergebnisse (je Titel eine Datei, siehe analyse_pc) – neu gelesen nur, wenn sich der
    Ordner geändert hat (bei tausenden Titeln einer Nacht sonst zu teuer)."""
    ordner = os.path.splitext(PC_ERGEBNISSE)[0] + ".d"
    try:
        stand = os.stat(ordner).st_mtime_ns
    except OSError:
        return set()
    if stand != _wartend_zwischen["stand"]:
        pfade = set()
        for n in os.listdir(ordner):
            if n.endswith(".json"):
                try:
                    with open(os.path.join(ordner, n), encoding="utf-8") as f:
                        pfade.add(json.load(f).get("pfad"))
                except (OSError, ValueError, AttributeError):
                    pass
        _wartend_zwischen.update(stand=stand, pfade=pfade)
    return set(_wartend_zwischen["pfade"])


def pc_einspielen():
    """Vorgemerkte Ergebnisse vom PC eintragen (dj/analyse_pc.py) – Fehler stören den Arbeiter nicht."""
    try:
        import analyse_pc
        return analyse_pc.einspielen()
    except Exception:
        return 0


def main():
    if "--datei" in sys.argv:                   # zum Ausprobieren: analyse-arbeiter.py --datei titel.mp3
        pfad = sys.argv[sys.argv.index("--datei") + 1]
        e = ma.analysieren(pfad)
        print(json.dumps({k: v for k, v in (e or {}).items() if k != "wechsel"}, ensure_ascii=False),
              "Tonart", ma.KEY_TEXT[e["tonart"]] if e and e.get("tonart") else None)
        return
    erledigt = gemerkt_lesen()
    fertig = 0
    lauf_n, lauf_sek = 0, 0.0          # Gesamtfortschritt: Titel dieses Durchgangs und ihre reine Rechenzeit
    while True:
        if not einstellung_an():
            schreiben(aktiv=False, pause=False, aktuell="")
            time.sleep(60)
            continue
        if not os.path.exists(DB) or besetzt() or hand_pause() is not None:   # der laufende Titel wird noch fertig
            schreiben(aktiv=True, pause=True, aktuell="", grund=warum_pause() if os.path.exists(DB) else "keine Bibliothek")
            time.sleep(30)
            continue
        if not os.path.exists(AUFTRITT):
            pc_einspielen()                   # Ergebnisse, die der PC lieferte, während das DJ-Pult lief
        try:
            con = sicher.db_verbinden(DB, zeitgrenze=10)
            liste = offene(con, erledigt, lautheit_an())
            fehlen = fehlende(con)
            con.close()
        except Exception as e:
            schreiben(fehler=str(e))
            time.sleep(120)
            continue
        pc = beim_pc()
        beim_pc_zahl = sum(1 for e in liste if e[1] in pc)
        liste = [e for e in liste if e[1] not in pc]        # rechnet gerade ein PC (Analyse am PC)
        offen_bt = sum(1 for e in liste if e[3] or e[4])
        if not liste and not beim_pc_zahl:
            lauf_n, lauf_sek = 0, 0.0          # alles erledigt: der nächste Schwung zählt von vorn
        ges = lauf_n + len(liste)
        schreiben(lauf_prozent=round(lauf_n * 100 / ges, 1) if ges else 0, lauf_nr=lauf_n, lauf_von=ges,
                  lauf_rest_s=int(lauf_sek / lauf_n * len(liste)) if lauf_n >= 3 else None)
        schreiben(aktiv=True, pause=False, grund="", offen=len(liste), fertig=fertig, aktuell="", nacht=os.path.exists(NACHT),
                  fehlen=fehlen, unbestimmbar=max(0, fehlen - offen_bt),
                  lautheit_offen=sum(1 for e in liste if e[6]), beim_pc=beim_pc_zahl)
        if not liste and beim_pc_zahl:          # der Rest liegt beim PC: abwarten (nicht schon „fertig“ melden/ausschalten)
            schreiben(grund=f"{beim_pc_zahl} Titel rechnet gerade der PC")
            time.sleep(30)
            continue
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
        tid, pfad, rate, braucht_b, braucht_k, sig, braucht_rg = liste[0]
        schreiben(aktuell=os.path.basename(pfad), aktuell_pfad=pfad)
        t_titel = time.monotonic()
        rg, erg = None, None
        einst = ma.mixxx_einstellungen()
        mit_b, mit_k = braucht_b and einst["bpm"], braucht_k and einst["key"]
        try:
            if mit_b or mit_k:
                if not ffmpeg_da():
                    raise WerkzeugFehlt("ffmpeg fehlt und ließ sich nicht installieren (Internet?)")
                w = ma.werkzeug(lambda text: schreiben(pause=True, grund=text))
                if not w:
                    raise WerkzeugFehlt("Analyse-Werkzeug fehlt: " + (ma._VERSUCH["fehler"] or "wird gebaut"))
                erg = ma.analysieren(pfad, rate, bpm=mit_b, key=mit_k, einst=einst, werkzeug_pfad=w)
        except WerkzeugFehlt as e:
            schreiben(pause=True, aktuell="", grund=str(e) or "ffmpeg fehlt und ließ sich nicht installieren (Internet?)")
            time.sleep(300)
            continue
        except Exception:
            erg = None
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
        if pfad in beim_pc():                   # ein PC war schneller (oder hat ihn inzwischen übernommen)
            continue
        try:
            r = ergebnis_schreiben(tid, pfad, sig, erg or {}, rg, braucht_rg, erledigt, einst)
            if r["geschrieben"]:
                fertig += 1
            lauf_n += 1
            lauf_sek += time.monotonic() - t_titel
        except Exception as e:
            schreiben(fehler=str(e))
            time.sleep(60)
            continue
        time.sleep(1)


if __name__ == "__main__":
    main()
