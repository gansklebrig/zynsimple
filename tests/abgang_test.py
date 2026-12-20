#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beenden der Oberfläche: Stand sichern, eigene Arbeit anhalten, nie hängen bleiben.

Prüft den Haken aus zynsimple/__init__.py (_hook_exit, _notbremse) ohne Zynthian:
  1. EXIT_UI sichert den Stand und geht mit Rückgabewert 101 – ohne Zynthians „Exiting“-Bild
  2. das MIDI-Mithören wird vorher geschlossen
  3. hängt das Beenden, endet der Prozess nach kurzer Zeit von selbst – mit dem RICHTIGEN Rückgabewert
"""
import os
import subprocess
import sys
import textwrap

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
UMGEBUNG = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HIER, "stub"), WURZEL]))
fehler = 0


def lauf(code, timeout=20):
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], env=UMGEBUNG, capture_output=True,
                          text=True, timeout=timeout)


def soll(ok, text, mehr=""):
    global fehler
    print(("✓ " if ok else "✗ ") + text + ("" if ok else f"   {mehr}"))
    if not ok:
        fehler += 1


# 1 + 2: Reihenfolge beim normalen Beenden
r = lauf("""
    import types, zynsimple
    ablauf = []
    class Adm:
        def last_state_action(self): ablauf.append("stand")
        def exit_to_console(self): ablauf.append("ORIGINAL-mit-Bild")
    class Extras:
        def save_now(self, grund=""): ablauf.append("zs-sichern")
    class Geraete:
        def stop(self): ablauf.append("midi-zu")
    z = types.SimpleNamespace(screens={"admin": Adm()}, _zs_bridge=types.SimpleNamespace(geraete=Geraete()))
    z.exit = lambda code=0: ablauf.append(f"exit{code}")
    z.cuia_exit_ui = lambda p=None: z.screens["admin"].exit_to_console()
    zynsimple._notbremse = lambda code, nach=7.0: ablauf.append(f"bremse{code}")
    zynsimple._hook_exit(z, Extras())
    z.cuia_exit_ui()
    z.exit(102)                      # zweites Beenden: nicht noch einmal sichern
    print(",".join(ablauf))
""")
soll(r.stdout.strip() == "bremse101,stand,zs-sichern,midi-zu,bremse101,exit101,midi-zu,bremse102,exit102",
     "EXIT_UI: Notbremse spannen → Stand sichern → ZynSimple sichern → MIDI schließen → gehen (101), ohne „Exiting“-Bild",
     r.stdout + r.stderr)

# 1b: hängt schon das Sichern des Stands (last_state_action), endet der Prozess trotzdem rechtzeitig – vor dem TERM des
# Stopp-Skripts (8 s). Dauertest 9.12.2026: 5× „abgeschossen nach 13 s“. Vorher steht in beenden-haenger.log, wo es hing,
# und im Stopp-Protokoll eine Zeile NOTBREMSE für den Dauertest-Bericht.
import tempfile, time as _t
tmp = tempfile.mkdtemp()
r = lauf(f"""
    import types, threading, zynsimple
    zynsimple.NOTBREMSE_SICHERN_S = 0.8                 # so lange darf das Sichern selbst höchstens hängen
    zynsimple.NOTBREMSE_LOG = {os.path.join(tmp, "beenden-haenger.log")!r}
    zynsimple.STOPP_LOG = {os.path.join(tmp, "stopp.log")!r}
    class Adm:
        def last_state_action(self):
            l = threading.Lock(); l.acquire(); l.acquire()      # Zynthian sichert und hängt dabei
    class Extras:
        def save_now(self, grund=""): pass
    z = types.SimpleNamespace(screens={{"admin": Adm()}}, _zs_bridge=None)
    z.exit = lambda code=0: None
    zynsimple._hook_exit(z, Extras())
    z.cuia_exit_ui()
""", timeout=15)
hl = open(os.path.join(tmp, "beenden-haenger.log"), encoding="utf-8").read() if os.path.exists(os.path.join(tmp, "beenden-haenger.log")) else ""
sl = open(os.path.join(tmp, "stopp.log"), encoding="utf-8").read() if os.path.exists(os.path.join(tmp, "stopp.log")) else ""
soll(r.returncode == 101, "hängt das Sichern beim Programmwechsel: Prozess endet trotzdem nach der Notbremse (101)", str(r.returncode))
soll("NOTBREMSE nach 0.8 s" in hl and "last_state_action" in hl and "Hauptfaden" in hl,
     "beenden-haenger.log nennt den Stapel des Hauptfadens (wo es hing)", hl[:400])
w = sl.split()
soll(len(w) >= 6 and w[2] == "NOTBREMSE" and "last_state_action" in " ".join(w[5:]) and abs(float(w[4]) - _t.time()) < 30,
     "Stopp-Protokoll: Zeile „NOTBREMSE <s> <zeit> <wo>“ für den Dauertest", sl)

# 3: verklemmtes Beenden – der Prozess endet trotzdem, mit dem Rückgabewert, den Zynthians Startskript erwartet
for code in (101, 102, 0):
    r = lauf(f"""
        import threading, zynsimple
        zynsimple._notbremse({code}, nach=0.4)
        zynsimple._notbremse(55, nach=0.1)        # ein zweiter Aufruf ändert nichts mehr
        l = threading.Lock(); l.acquire(); l.acquire()      # hängt für immer
    """, timeout=15)
    soll(r.returncode == code, f"hängt das Beenden, endet der Prozess von selbst mit Rückgabewert {code}", str(r.returncode))

# 4: Das Programm ist schon fertig, aber ein fremder Nicht-Dämon-Faden hängt (Zynthians on_title_timeout schreibt nach
# dem Ende der Tk-Schleife in Tk – Dauertest 12./13.12.2026, 3 von 7 Notbremsen): nicht die volle Notbremse abwarten,
# sondern nach ~1 s gehen – mit dem richtigen Rückgabewert und einem Eintrag im Protokoll.
tmp4 = tempfile.mkdtemp()
t0 = _t.monotonic()
r = lauf(f"""
    import threading, zynsimple
    zynsimple.NOTBREMSE_LOG = {os.path.join(tmp4, "beenden-haenger.log")!r}
    zynsimple.STOPP_LOG = {os.path.join(tmp4, "stopp.log")!r}
    def zeitgeber():                                   # wie threading.Timer aus zynthian_gui_base: kein Dämon
        l = threading.Lock(); l.acquire(); l.acquire()
    threading.Thread(target=zeitgeber, name="Thread-153").start()
    zynsimple._notbremse(101, nach=8.0)
""", timeout=15)
dauer = _t.monotonic() - t0
sl4 = open(os.path.join(tmp4, "stopp.log"), encoding="utf-8").read() if os.path.exists(os.path.join(tmp4, "stopp.log")) else ""
soll(r.returncode == 101 and dauer < 5.0, f"Programm fertig, nur ein Nebenfaden hängt: endet nach {dauer:.1f} s statt 8 s (101)",
     f"{r.returncode} {r.stderr[-300:]}")
soll("_shutdown" in sl4, "Stopp-Protokoll nennt threading._shutdown als Stelle", sl4)

# 4b: ein normales Beenden ohne hängende Fäden bleibt unberührt (Rückgabewert von sys.exit, kein Notbremsen-Eintrag)
tmp5 = tempfile.mkdtemp()
r = lauf(f"""
    import sys, zynsimple
    zynsimple.STOPP_LOG = {os.path.join(tmp5, "stopp.log")!r}
    zynsimple._notbremse(101, nach=8.0)
    sys.exit(7)
""", timeout=15)
soll(r.returncode == 7 and not os.path.exists(os.path.join(tmp5, "stopp.log")),
     "normales Ende ohne hängenden Faden: eigener Rückgabewert, keine Notbremse", f"{r.returncode}")

# Harter Abbruch (SIGABRT aus einer C-Bibliothek wie JACK, Dauertest 9.12.2026 18:22): die Stapel aller Fäden stehen in
# absturz-stapel.log, und der Dauertest-Bericht holt sie sich
ab = os.path.join(tmp, "absturz-stapel.log")
r = lauf(f"""
    import os, threading, time, zynsimple
    zynsimple.absturz_stapel_einrichten({ab!r})
    def jack_abfrage():
        time.sleep(5)
    threading.Thread(target=jack_abfrage, name="zs-klang-verbinden", daemon=True).start()
    time.sleep(0.2)
    os.abort()
""", timeout=15)
inhalt = open(ab, encoding="utf-8").read() if os.path.exists(ab) else ""
soll(r.returncode != 0 and "Oberfläche gestartet" in inhalt and "Fatal Python error" in inhalt and "jack_abfrage" in inhalt,
     "harter Abbruch: Stapel aller Fäden in absturz-stapel.log (mit Kopfzeile je Start)", inhalt[:300] + r.stderr[-200:])
ab2 = os.path.join(tmp, "absturz-stapel-2.log")
r = lauf(f"""
    import os, signal, threading, time
    os.environ["ZS_ABSTURZ_NOCHMAL_S"] = "0.3"
    import zynsimple
    zynsimple.absturz_stapel_einrichten({ab2!r})
    signal.signal(signal.SIGABRT, signal.SIG_DFL)     # wie eine später geladene Bibliothek: Abfänger ersetzt
    def jack_abfrage2():
        time.sleep(5)
    threading.Thread(target=jack_abfrage2, daemon=True).start()
    time.sleep(0.8)
    os.abort()
""", timeout=15)
inhalt2 = open(ab2, encoding="utf-8").read() if os.path.exists(ab2) else ""
soll("Fatal Python error" in inhalt2 and "jack_abfrage2" in inhalt2,
     "Abfänger ersetzt (19.12.): nach dem zweiten Einschalten steht der Stapel trotzdem in der Datei", inhalt2[:300])
sys.path.insert(0, os.path.join(WURZEL, "dj"))
import importlib.util as _iu
_sp = _iu.spec_from_file_location("dauertest_dj", os.path.join(WURZEL, "dj", "dauertest.py"))
_dt = _iu.module_from_spec(_sp)
_sp.loader.exec_module(_dt)
st = _dt.absturz_stapel(_t.time() - 60, _t.time() + 5, ab)
soll(st and st[0].startswith("Fatal Python error") and any("jack_abfrage" in x for x in st),
     "Dauertest-Bericht: der Absturz-Stapel im Zeitfenster wird gefunden", str(st)[:300])
soll(_dt.absturz_stapel(_t.time() - 7200, _t.time() - 3600, ab) == [], "außerhalb des Zeitfensters: nichts")

# Geräte.stop(): schließt den JACK-Anschluss und kehrt auch zurück, wenn JACK nicht antwortet
r = lauf("""
    import types, time, threading
    from zynsimple.geraete import Geraete
    g = Geraete(types.SimpleNamespace(), {})
    class JC:
        zu = []
        def deactivate(self): self.zu.append("aus")
        def close(self): self.zu.append("zu")
    g.jc, g.lauf, g.ports = JC(), True, {"x": 1}
    g.stop(); print(JC.zu, g.lauf, g.jc, g.ports)
    class Haengt:
        def deactivate(self): time.sleep(30)
        def close(self): pass
    g.jc = Haengt(); t = time.time(); g.stop(); print(time.time() - t < 3)
    g.stop()
""")
z = r.stdout.strip().splitlines()
soll(len(z) == 2 and z[0] == "['aus', 'zu'] False None {}" and z[1] == "True",
     "MIDI-Mithören: Anschluss wird geschlossen; antwortet JACK nicht, geht es nach 1,5 s trotzdem weiter", r.stdout + r.stderr)

# 5: Klangerzeuger, die beim Beenden trödeln, hält ZynSimple nicht mehr auf. Zynthian beendet sie nacheinander und
# wartet je bis zu 5 s – Dauertest 15./16.12.2026: 6 von 9 Notbremsen hingen genau dort. Seit 11.76 werden ALLE
# Kindprozesse der Klangerzeuger abgeräumt, nicht nur die mit „jalv“ im Befehl: wird Zynthians eigener Abbau von der
# Notbremse abgeschnitten (removeStrip kommt nicht zurück), hält sonst ein verwaister Synth JACK und die Tonkarte fest.
r = lauf("""
    import os, subprocess, sys, time, types, zynsimple
    zynsimple.KLANGERZEUGER_GNADE_S = 0.3
    zaeh = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('bereit', flush=True); time.sleep(60)"
    class Jalv:                                   # wie zynthian_engine_jalv: Prozess, stop() wartet bis zu 5 s
        def __init__(self):
            self.command = ["/usr/bin/jalv", "-n", "x"]
            self.proc = subprocess.Popen([sys.executable, "-c", zaeh], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            self.proc.stdout.readline()
        def stop(self):
            try:
                self.proc.stdin.write("\\n"); self.proc.stdin.flush()
            except Exception:
                pass
            try:
                self.proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
    class Fremd:                                  # kein jalv (z. B. fluidsynth): wird seit 11.76 ebenfalls abgeräumt
        def __init__(self):
            self.command = ["/usr/bin/fluidsynth"]
            self.proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    engs = {"a": Jalv(), "b": Jalv(), "c": Jalv(), "f": Fremd()}
    z = types.SimpleNamespace(screens={}, _zs_bridge=None, chain_manager=types.SimpleNamespace(zyngines=engs))
    def orig_exit(code=0):
        for k in ("a", "b", "c"):
            engs[k].stop()
    z.exit = orig_exit
    class Extras:
        def save_now(self, grund=""): pass
    zynsimple._notbremse = lambda code, nach=7.0: None
    zynsimple._hook_exit(z, Extras())
    t = time.monotonic(); z.exit(101); dauer = time.monotonic() - t
    ende = time.monotonic() + 3                   # der Schein-Synth (kein jalv) wird im eigenen Faden mit abgeräumt
    while time.monotonic() < ende and engs["f"].proc.poll() is None:
        time.sleep(0.05)
    fremd_weg = engs["f"].proc.poll() is not None
    engs["f"].proc.kill()
    print(f"{dauer:.2f}", fremd_weg, all(engs[k].proc.poll() is not None for k in "abc"))
""", timeout=40)
teile = (r.stdout.strip().split() + ["99", "?", "?"])[:3]
soll(float(teile[0]) < 2.5 and teile[2] == "True",
     f"trödelnde LV2-Klangerzeuger (jalv) halten das Beenden nicht auf: 3 Stück in {teile[0]} s statt bis zu 15 s",
     r.stdout + r.stderr[-800:])
soll(teile[1] == "True", "auch Klangerzeuger ohne „jalv“ im Befehl (Schein-Synth) werden abgeräumt – kein verwaister "
     "Prozess hält JACK und die Tonkarte fest", r.stdout + r.stderr[-800:])

# 6: Zynthians Titel-Zeitgeber (threading.Timer → on_title_timeout → set_title → Tk) darf nach dem Beginn des Beendens
# nichts mehr tun: die Tk-Schleife ist dann schon beendet, ein Schreiben darauf kommt nie zurück – und weil ein
# threading.Timer kein Dämon ist, wartet Python beim Programmende ewig auf ihn. Dauertest 15./16.12.2026
# (alles-2026-12-16_104748): 3 von 6 Notbremsen standen genau so da. Wartende Zeitgeber werden außerdem abbestellt.
r = lauf("""
    import threading, time, zynsimple
    from zyngui import zynthian_gui_base as basis
    zynsimple._titel_zeitgeber_zaehmen()                 # beim START umhüllen, nicht erst beim Beenden
    seite = basis.zynthian_gui_base()
    seite.title = "Mischpult"
    seite.on_title_timeout()                             # vor dem Beenden: tut ganz normal seine Arbeit
    vorher = getattr(seite, "titel_gesetzt", 0)
    lang = threading.Timer(30, seite.on_title_timeout)   # merkt sich die gebundene Methode schon jetzt
    lang.start()
    zynsimple._beenden_beginnt()                         # Merker „Beenden läuft“ + wartende Zeitgeber abbestellen
    gleich = threading.Timer(0.2, seite.on_title_timeout)  # erst nach dem Merker erzeugt: nur der Mantel hilft noch
    gleich.start()
    time.sleep(0.6)
    print(vorher, getattr(seite, "titel_gesetzt", 0), lang.is_alive(), gleich.is_alive())
""", timeout=20)
t6 = r.stdout.strip().split()
soll(t6[:2] == ["1", "1"], "Titel-Zeitgeber nach dem Beenden-Merker: schreibt nicht mehr in Tk (vorher sehr wohl)",
     r.stdout + r.stderr[-500:])
soll(t6[2:] == ["False", "False"], "wartende threading.Timer werden beim Beenden abbestellt (keiner hält das Ende auf)",
     r.stdout + r.stderr[-500:])

# 7: Zynthians eigener Abbau kommt nicht zurück (removeStrip in der Mischer-C-Bibliothek – Dauertest 15./16.12.2026,
# 3 von 6 Notbremsen). Gesichert ist zu dem Zeitpunkt schon alles, darum endet der Programmwechsel nach
# NOTBREMSE_UI_S (2 s) statt nach 6,5 s – das waren 3–7 s Wartezeit bei jedem zweiten Wechsel ins DJ-Pult.
tmp7 = tempfile.mkdtemp()
t0 = _t.monotonic()
r = lauf(f"""
    import types, threading, zynsimple
    zynsimple.NOTBREMSE_LOG = {os.path.join(tmp7, "beenden-haenger.log")!r}
    zynsimple.STOPP_LOG = {os.path.join(tmp7, "stopp.log")!r}
    class Adm:
        def last_state_action(self): pass
    class Extras:
        def save_now(self, grund=""): pass
    z = types.SimpleNamespace(screens={{"admin": Adm()}}, _zs_bridge=None)
    def haengt(code=0):
        l = threading.Lock(); l.acquire(); l.acquire()   # wie removeStrip: kommt nie zurück
    z.exit = haengt
    zynsimple._hook_exit(z, Extras())
    z.cuia_exit_ui()
""", timeout=20)
dauer7 = _t.monotonic() - t0
hl7 = open(os.path.join(tmp7, "beenden-haenger.log"), encoding="utf-8").read() \
    if os.path.exists(os.path.join(tmp7, "beenden-haenger.log")) else ""
soll(r.returncode == 101 and 1.5 < dauer7 < 4.5,
     f"hängt Zynthians Abbau beim Programmwechsel: Prozess endet nach {dauer7:.1f} s (2 s nach dem Sichern) statt nach 6,5 s",
     f"{r.returncode} {r.stderr[-300:]}")
soll("NOTBREMSE nach 2.0 s" in hl7, "die Notbremse protokolliert die verkürzte Frist", hl7[:200])

print("\nalles gut" if not fehler else f"\n{fehler} Problem(e)")
sys.exit(1 if fehler else 0)
