"""Dauertest im Mischpult: drückt wahllos Tasten, dreht Regler und tippt aufs Bild – so wie tests/fuzz.py,
nur am echten Gerät. Jede Ausnahme, die dabei auftritt, landet in dauertest-fehler.log (einmal je Fehlerstelle)
und im Bericht des Dauertests (dj/dauertest.py).

Solange der Dauertest läuft (Marke /run/zynsimple-dauertest.laeuft, alle 10 s erneuert), gilt eine Sperre:
kein Programmwechsel, kein Ausschalten, kein Update, keine Aufnahme, nichts löschen – siehe gesperrt().
Einstellungen und Spuren sichert der Dauertest vorher und stellt sie danach wieder her.
BACK lange halten beendet den Test.
"""
import collections
import json
import logging
import os
import random
import time
import traceback

log = logging.getLogger("zynsimple")
HOME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKE = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")
STOPP = os.environ.get("ZS_DT_STOPP", "/run/zynsimple-dauertest.stopp")
FEHLER_LOG = os.path.join(HOME_DIR, "dauertest-fehler.log")
# Nach dem Test: Stand zurückspielen, Mischpult starten – „<bis>“ (Merker mit Ablaufzeit, siehe dj/merker.py)
AUFRAEUMEN = os.environ.get("ZS_DT_AUFRAEUMEN", "/run/zynsimple-dauertest.aufraeumen")
# Nur in diesen Ansichten wird wahllos gedrückt. Alle anderen (Einstellungen, Speicher, USB-Stick, Tasten belegen,
# ⇄ Apps, Playlists, Neue Spur …) verlässt der Test sofort wieder: dort könnte ein Zufallstipp etwas löschen,
# umstellen oder ein anderes Programm starten.
# Klang-Zustand für die Töne des Dauertests (dj/dauertest.py liest ihn): welche Spur die Töne hören soll, auf welchem
# MIDI-Kanal, was dafür zurückgestellt wurde – oder warum kein Ton kommen kann. JSON, im Arbeitsspeicher (/run).
TON = os.environ.get("ZS_DT_TON", "/run/zynsimple-dauertest.ton")
KLANG_ALLE_S = 12          # so oft stellt der Test den Klang-Zustand wieder her (die Zufallstasten verstellen ihn)
ERLAUBT = ("mix", "track", "xy", "fxview", "help", "edit", "browse", "lernen", "tuner", "looper", "autogain")
TASTEN = list(range(4, 36))
_gesehen = set()
_zustand = {"schritte": 0, "fehler": 0}
_letzte = collections.deque(maxlen=12)      # die letzten Eingaben (für den Hänger-Bericht: was lief kurz davor?)


def letzte_eingaben():
    """→ [„hh:mm:ss.s Eingabe“] – die letzten Zufalls-Eingaben (liest zynsimple/waechter.py, nur lesen)."""
    return [time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t * 10) % 10} {w}" for t, w in list(_letzte)]


def aktiv():
    """Läuft gerade ein Dauertest? (Die Marke zählt nur 90 s – stirbt der Test, endet die Sperre von selbst.)"""
    try:
        return time.time() - os.path.getmtime(MARKE) < 90
    except OSError:
        return False


def zustand(jetzt=None):
    """„aus“ · „laeuft“ (Test läuft, niemand will ihn beenden) · „raeumt_auf“ (BACK gehalten oder Test vorbei: der Stand
    wird zurückgespielt, danach startet das Mischpult). Gleiche Regeln wie dj/merker.dauertest_zustand()."""
    jetzt = time.time() if jetzt is None else jetzt
    try:
        if jetzt - os.path.getmtime(MARKE) < 90:
            return "raeumt_auf" if os.path.exists(STOPP) else "laeuft"
    except OSError:
        pass
    try:
        with open(AUFRAEUMEN, encoding="utf-8") as f:
            bis = float(f.read(40).split()[0])
        if jetzt < bis <= jetzt + 3600:
            return "raeumt_auf"
    except (OSError, ValueError, IndexError):
        pass
    return "aus"


def warten_bis_aufgeraeumt(max_s=300, schlaf=time.sleep, uhr=time.time):
    """Wartet, solange der Dauertest aufräumt. True = jetzt ist er aus; False = läuft noch / Zeit um."""
    t0 = uhr()
    while uhr() - t0 < max_s:
        z = zustand(uhr())
        if z == "aus":
            return True
        if z == "laeuft" and uhr() - t0 >= 20:      # niemand hat ihn beendet – nicht ewig warten
            return False
        schlaf(1)
    return zustand(uhr()) == "aus"


def gesperrt(was=""):
    """True = diese Aktion ist während des Dauertests nicht erlaubt (und wird still übergangen)."""
    if not aktiv():
        return False
    log.info(f"ZynSimple: Dauertest – übergangen: {was}")
    return True


def stoppen():
    try:
        open(STOPP, "w").close()
    except OSError:
        pass


class _Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y


def _treffer(scr):
    out = []
    for n in dir(scr):
        if n.endswith("hits"):
            v = getattr(scr, n, None)
            if isinstance(v, list):
                for h in v:
                    if isinstance(h, (tuple, list)) and len(h) >= 4 and all(isinstance(z, (int, float)) for z in h[:4]):
                        out.append(h)
    return out


def _merken(was):
    """Ausnahme aufschreiben – jede Fehlerstelle nur einmal, mit dem, was gerade gedrückt wurde."""
    _zustand["fehler"] += 1
    tb = traceback.format_exc()
    stelle = tb.strip().splitlines()[-3:] if tb else [was]
    schluessel = "|".join(stelle)
    if schluessel in _gesehen:
        return
    _gesehen.add(schluessel)
    try:
        with open(FEHLER_LOG, "a", encoding="utf-8") as f:
            f.write(f"=== {time.strftime('%F %T')} · bei: {was}\n{tb}\n")
    except OSError:
        pass


def schritt(scr, zyngui, zufall=random):
    """Eine wahllose Eingabe. Läuft im Faden der Oberfläche (per after), genau wie eine echte Taste."""
    _zustand["schritte"] += 1
    was = "?"
    try:
        # Lade-Bild des Zynthian (Spur/Synth wird gerade angelegt): abwarten, nicht mitten im Umbau zurückspringen
        if getattr(zyngui, "current_screen", None) == "loading":
            was = "Lade-Bild – abwarten"
            return
        # Ist eine fremde (Zynthian-)Seite vorne oder eine Ansicht, in der nicht gedrückt werden soll? → zurück ins Mischpult
        if getattr(zyngui, "current_screen", None) not in (None, "zynsimple") and hasattr(zyngui, "show_screen_reset"):
            was = "zurück ins Mischpult"
            # nur, wenn die Bildschirm-Sperre des Zynthian gerade frei ist: show_screen wartet sonst ohne Grenze darauf
            # (Dauertest 2026-12-07, 02:39: 44 s Hänger der Oberfläche in show_screen → screen_lock.acquire)
            lk = getattr(zyngui, "screen_lock", None)
            if lk is not None and hasattr(lk, "acquire"):
                try:
                    if not lk.acquire(False):
                        was = "zurück ins Mischpult: Bildschirm-Sperre belegt – nächster Schritt"
                        return
                    lk.release()
                except (TypeError, RuntimeError):
                    pass
            zyngui.show_screen_reset("zynsimple")
            return
        if scr.mode not in ERLAUBT:
            was = f"Ansicht {scr.mode} verlassen"
            if scr.mode in ("splash", "idle", "wechsel", "update"):
                return                          # Startbild, Ruhebild, laufender Wechsel: einfach abwarten
            scr.back_action()
            if scr.mode not in ERLAUBT:
                scr.mode = "mix"
                scr.sig = None
            return
        r = zufall.random()
        if r < 0.40:
            hits = _treffer(scr)
            if hits:
                h = zufall.choice(hits)
                x, y = (h[0] + h[2]) / 2, (h[1] + h[3]) / 2
            else:
                x, y = zufall.uniform(0, 800), zufall.uniform(0, 480)
            was = f"Tipp {scr.mode} {x:.0f},{y:.0f}"
            scr.on_press(_Ev(x, y))
            if zufall.random() < 0.15 and hasattr(scr, "on_motion"):
                scr.on_motion(_Ev(x + zufall.uniform(-80, 80), y + zufall.uniform(-80, 80)))
            scr.on_release(_Ev(x, y))
        elif r < 0.52:
            # mehrere Tasten zusammen (eigene Hotkeys, ALT-Ebene), manchmal mit Drehregler dazu
            tasten = zufall.sample(TASTEN[:20], zufall.choice([2, 2, 3]))
            for i in tasten:
                was = f"Kombination {scr.mode} {tasten} (drücken {i})"
                scr.switch(i, "P")
            if zufall.random() < 0.3:
                was = f"Kombination {scr.mode} {tasten} + Regler"
                scr.zynpot_cb(zufall.randrange(4), zufall.choice([-3, 1, 2]))
            for i in reversed(tasten):
                was = f"Kombination {scr.mode} {tasten} (los {i})"
                scr.switch(i, zufall.choice("SSBL"))
        elif r < 0.70:
            i = zufall.choice(TASTEN)
            for t in zufall.choice([["P", "S"], ["P", "B"], ["P", "L"], ["S"], ["P"], ["B"], ["L"]]):
                was = f"Taste {scr.mode} {i} {t}"
                scr.switch(i, t)
        elif r < 0.85:
            i, d = zufall.randrange(4), zufall.choice([-5, -1, 1, 1, 3, 12])
            was = f"Regler {scr.mode} {i} {d:+d}"
            scr.zynpot_cb(i, d)
        elif r < 0.91:
            p = [zufall.randrange(4), zufall.choice("SBL")]
            was = f"Regler drücken {scr.mode} {p}"
            scr.cuia_v5_zynpot_switch(p)
        elif r < 0.96:
            t = zufall.choice(["S", "B", "L"])
            was = f"SEL {scr.mode} {t}"
            scr.switch_select(t)
        else:
            was = f"BACK {scr.mode}"
            scr.back_action()
    except Exception:
        _merken(was)
    finally:
        _letzte.append((time.time(), was))


def _db(m):
    try:
        return round(max(float(m[0]), float(m[1])), 1)
    except Exception:
        return None


# Die eigene Aufstellung im Mischpult hat oft gar keinen Synth (Handpan, Didgeridoo, Gesang sind Eingänge). Bis 11.49 lief die
# Ton-Prüfung dann ins Leere – in etwa der Hälfte der Abschnitte „übersprungen“ (Dauertest 7./8.12.2026), und nur, wenn der Zufall
# gerade selbst einen Synth angelegt hatte, wurde geprüft. Jetzt legt der Test sich einen leichten Prüf-Synth an (über denselben
# Weg wie „＋ Neue Spur → Synth“, im Hintergrund). Er verschwindet mit dem Zurückspielen des Stands nach dem Test.
PRUEF_SYNTHS = ["JV/padthv1", "JV/String machine", "JV/Vaporizer2", "JV/Obxd", "ZY"]
PRUEF_TITEL = "Dauertest-Synth"
PRUEF_ABSTAND_S = 60.0       # höchstens so oft einen neuen Versuch
_pruef = {"t": -1e9, "fehler": ""}
# Spitzenpegel der Prüf-Spur seit dem Start dieser Oberfläche (jeder Mischpult-Abschnitt startet sie neu) – gemessen an den
# Pegeln, die das Mischpult ohnehin anzeigt (scr.strips), also ohne zusätzliche Abfrage
_pegel = {"id": None, "max": None}


def _pruef_synth_anlegen(scr, b, strips=()):
    """→ Text für den Grund. Startet das Anlegen im Hintergrund (nie im Tk-Faden warten)."""
    jetzt = time.monotonic()
    if getattr(scr, "track_busy", None):
        return "Prüf-Synth: das Mischpult baut gerade um – nächster Versuch gleich"
    # Dauertest 9.12.2026 18:22–18:35: nach einem Neustart der Oberfläche legte der Test einen zweiten Prüf-Synth an
    # („Dauertest-Synth 2“, blieb stumm), weil der gesicherte erste noch gar nicht wieder geladen war. Darum: nie, solange
    # der Zynthian startet oder einen Stand lädt, und nie, wenn es eine Spur mit dem Namen schon gibt (egal welcher Art).
    try:
        if callable(getattr(b, "zynthian_bereit", None)) and not b.zynthian_bereit():
            return "Prüf-Synth: der Zynthian lädt noch – nächster Versuch gleich"
    except Exception:
        pass
    try:
        if any(str(x.get("name") or "").startswith(PRUEF_TITEL) for x in strips or []):
            return "Prüf-Synth ist da, lädt aber noch"
    except Exception:
        pass
    if jetzt - _pruef["t"] < PRUEF_ABSTAND_S:
        return ("Prüf-Synth ließ sich nicht anlegen: " + _pruef["fehler"]) if _pruef["fehler"] else "Prüf-Synth wird angelegt"
    info = getattr(getattr(b, "cm", None), "engine_info", None) or {}
    eng = next((e for e in PRUEF_SYNTHS if e in info), None)
    if eng is None:
        return "kein Prüf-Synth auf diesem Zynthian gefunden"
    _pruef.update(t=jetzt, fehler="")

    def fertig(res):
        if isinstance(res, dict) and "e" in res:
            _pruef["fehler"] = str(res["e"])[:80]
    try:
        if hasattr(scr, "_run_track"):
            scr._run_track(lambda: b.action(None, "track_add", {"template": "synth", "eng": eng, "title": PRUEF_TITEL}),
                           "Dauertest: Prüf-Synth angelegt", fertig)
        else:
            return "Prüf-Synth: diese Ansicht kann keine Spur anlegen"
    except Exception as e:
        _pruef["fehler"] = str(e)[:80]
        return "Prüf-Synth ließ sich nicht anlegen: " + _pruef["fehler"]
    return f"Prüf-Synth „{eng.replace('JV/', '')}“ wird angelegt"


def pegel_merken(scr):
    """Spitzenpegel der Prüf-Spur mitschreiben (nur lesen, was das Mischpult schon hat – kostet nichts)."""
    sid = _pegel.get("id")
    if sid is None:
        return
    for s_ in list(getattr(scr, "strips", None) or []):
        if s_.get("id") == sid:
            db = _db(s_.get("meter") or [])
            if db is not None and (_pegel["max"] is None or db > _pegel["max"]):
                _pegel["max"] = db
            return


def klang_herstellen(scr, zyngui):
    """Definierter Zustand für die Töne des Dauertests (im Tk-Faden, nur schnelle Aufrufe): eine Spur mit Klangerzeuger
    wählen (bevorzugt die gewählte), Solo überall aus, Stumm aus und Fader mindestens 0,5 – für diese Spur und die
    Summe –, die Spur im Zynthian aktiv setzen (dorthin gehen Töne von MIDI-Geräten). Die Zufallstasten verstellen
    das immer wieder (Stumm, Fader, Solo, andere Spur …) – darum alle KLANG_ALLE_S neu.
    → Wörterbuch für TON: spur, kanal (MIDI 0–15 oder None), getan [...], grund ("" = bereit), pegel (dB)."""
    b = scr.bridge
    strips = list((b.snapshot() or {}).get("strips") or [])
    synths = [x for x in strips if x.get("kind") == "synth"]
    if not synths:
        _pegel.update(id=None)
        return {"t": time.time(), "spur": "", "kanal": None, "getan": [], "pegel": None, "pegel_max": None,
                "spuren": [f"{x.get('name')} ({x.get('kind')})" for x in strips][:8],
                "grund": "keine Spur mit Klangerzeuger (Synth) – die Töne haben kein Ziel · " + _pruef_synth_anlegen(scr, b, strips)}
    sel = strips[scr.selected] if 0 <= getattr(scr, "selected", -1) < len(strips) else None
    # der eigene Prüf-Synth zuerst (genau der Name, dann „Dauertest-Synth 2“ …) – andere Synths können stumm geschaltet,
    # leise oder ein Klang ohne Ton sein; erst wenn es ihn nicht gibt, die gewählte oder erste Spur mit Synth
    eigene = sorted((x for x in synths if str(x.get("name") or "").startswith(PRUEF_TITEL)),
                    key=lambda x: (str(x.get("name") or "") != PRUEF_TITEL, str(x.get("name") or "")))
    s = eigene[0] if eigene else (sel if sel in synths else synths[0])
    getan = []
    for x in strips:
        if x.get("solo"):
            b.action(x["id"], "solo", False)
            getan.append(f"Solo aus ({x.get('name')})")
    for x in [s] + [y for y in strips if y.get("kind") == "main"]:
        if x.get("mute"):
            b.action(x["id"], "mute", False)
            getan.append(f"Stumm aus ({x.get('name')})")
        if x.get("level") is not None and x["level"] < 0.5:
            b.action(x["id"], "level", 0.7)
            getan.append(f"Fader {x['level']:.2f}→0,70 ({x.get('name')})")
    kanal = None
    try:
        mc = getattr(b._chain(s["id"]), "midi_chan", None)
        kanal = mc if isinstance(mc, int) and 0 <= mc < 16 else None
    except Exception:
        pass
    try:
        zyngui.chain_manager.set_active_chain_by_id(s["id"])
    except Exception:
        pass
    if sel is not s:
        scr.selected = strips.index(s)
        getan.append(f"Spur gewählt ({s.get('name')})")
    if _pegel.get("id") != s["id"]:
        _pegel.update(id=s["id"], max=None)
    jetzt_db = _db(s.get("meter") or [-99, -99])
    if jetzt_db is not None and (_pegel["max"] is None or jetzt_db > _pegel["max"]):
        _pegel["max"] = jetzt_db
    return {"t": time.time(), "spur": str(s.get("name") or ""), "kanal": kanal, "getan": getan, "grund": "",
            "pegel": jetzt_db, "pegel_max": _pegel["max"]}


def _ton_schreiben(d):
    """TON schreiben – im Hintergrund (nie Dateien im Tk-Faden)."""
    def tu():
        tmp = f"{TON}.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, TON)
    try:
        from . import hintergrund
        hintergrund.ausfuehren(tu, name="zs-dauertest-ton")
    except Exception:
        pass


def einhaengen(zyngui, top, screen_name):
    """Sieht alle 2 s nach, ob ein Dauertest läuft; wenn ja: etwa drei Eingaben pro Sekunde."""
    klang = {"t": 0.0}

    def runde():
        warte = 2000
        try:
            if aktiv():
                scr = zyngui.screens.get(screen_name)
                if scr is not None:
                    if time.monotonic() - klang["t"] >= KLANG_ALLE_S and getattr(scr, "mode", "") in ERLAUBT:
                        klang["t"] = time.monotonic()
                        try:
                            _ton_schreiben(klang_herstellen(scr, zyngui))
                        except Exception:
                            _merken("Klang-Zustand herstellen")
                    schritt(scr, zyngui)
                    try:
                        pegel_merken(scr)
                    except Exception:
                        pass
                    warte = random.choice([120, 250, 400, 900])
        except Exception:
            _merken("Runde")
        top.after(warte, runde)
    top.after(8000, runde)
