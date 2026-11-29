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
soll(r.stdout.strip() == "stand,zs-sichern,midi-zu,bremse101,exit101,midi-zu,bremse102,exit102",
     "EXIT_UI: Stand sichern → ZynSimple sichern → MIDI schließen → Notbremse → gehen (101), ohne „Exiting“-Bild",
     r.stdout + r.stderr)

# 3: verklemmtes Beenden – der Prozess endet trotzdem, mit dem Rückgabewert, den Zynthians Startskript erwartet
for code in (101, 102, 0):
    r = lauf(f"""
        import threading, zynsimple
        zynsimple._notbremse({code}, nach=0.4)
        zynsimple._notbremse(55, nach=0.1)        # ein zweiter Aufruf ändert nichts mehr
        l = threading.Lock(); l.acquire(); l.acquire()      # hängt für immer
    """, timeout=15)
    soll(r.returncode == code, f"hängt das Beenden, endet der Prozess von selbst mit Rückgabewert {code}", str(r.returncode))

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

print("\nalles gut" if not fehler else f"\n{fehler} Problem(e)")
sys.exit(1 if fehler else 0)
