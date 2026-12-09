# -*- coding: utf-8 -*-
"""Bildschirm-Sperre: der Tk-Faden wartet nie auf zyngui.screen_lock.

Hänger-Berichte 7.12.2026 (02:39 und 15:38): ein Nebenfaden des Zynthian („Busy“, „start“) hielt screen_lock und rief
dabei Tk auf – Tk-Aufrufe aus Nebenfäden warten auf den Tk-Faden. Der stand aber in show_screen (Lade-Bild schließen)
und wartete auf genau diese Sperre: Stillstand bis zu 44 s. Jetzt: ist die Sperre belegt, kommt der Wechsel kurz
darauf noch einmal dran; die Oberfläche läuft solange weiter."""
import os
import sys
import threading
import time
import types

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, ".."))
import zynsimple_boot as B  # noqa: E402

fehler = []


def pruefe(ok, text):
    print(("  ✓ " if ok else "  ✗ ") + text)
    if not ok:
        fehler.append(text)


spaeter = []


class Top:
    def after(self, ms, f):
        spaeter.append((ms, f))
        return "id%d" % len(spaeter)


gezeigt = []


class Gui:
    def __init__(self):
        self.screen_lock = threading.Lock()

    def create_screens(self):
        pass

    def show_screen(self, screen=None, hmode=None):
        if self.screen_lock is None:
            gezeigt.append(screen)
            return
        with self.screen_lock:
            gezeigt.append(screen)


modul = types.SimpleNamespace(zynthian_gui=Gui)
# wie am Gerät: die Tk-Wurzel steht in zyngui.zynthian_gui_config – ein Modul „zynthian_gui_config“ gibt es dort nicht
# (bis 11.56 stellte der Test genau dieses falsche Modul bereit und verdeckte so, dass der Schutz am Gerät nie griff)
sys.modules.pop("zynthian_gui_config", None)
sys.modules.setdefault("zyngui", types.ModuleType("zyngui"))
sys.modules["zyngui.zynthian_gui_config"] = types.SimpleNamespace(top=Top())
sys.modules["zynsimple"] = types.SimpleNamespace(redirect=lambda gui, s, h: s)   # kein echtes ZynSimple nötig
B._patch(modul)
g = Gui()

# 1. Sperre frei: wie bisher sofort
g.show_screen("mixer")
pruefe(gezeigt == ["mixer"] and not spaeter, "Sperre frei: Bild wechselt sofort")

# 2. Sperre von einem Nebenfaden belegt: der Tk-Faden kehrt sofort zurück und versucht es gleich nochmal
gezeigt.clear()
belegt, frei = threading.Event(), threading.Event()


def nebenfaden():
    with g.screen_lock:
        belegt.set()
        frei.wait(5)


t = threading.Thread(target=nebenfaden)
t.start()
belegt.wait(2)
ab = time.monotonic()
g.show_screen("zynsimple")
dauer = time.monotonic() - ab
pruefe(dauer < 0.2, "Sperre belegt: Tk-Faden wartet nicht (%.2f s)" % dauer)
pruefe(not gezeigt and len(spaeter) == 1 and spaeter[0][0] <= 100, "Wechsel kommt kurz darauf noch einmal dran (%s)" % spaeter)
# noch belegt: der zweite Versuch plant wieder ein
_, f = spaeter.pop()
f()
pruefe(not gezeigt and len(spaeter) == 1, "immer noch belegt: wieder später, nichts doppelt")
frei.set()
t.join(2)
_, f = spaeter.pop()
f()
pruefe(gezeigt == ["zynsimple"] and not spaeter, "Sperre frei: Bild wechselt (%s)" % gezeigt)

# 3. Nebenfäden warten wie bisher (Zynthian verlässt sich dort darauf)
gezeigt.clear()
belegt.clear(); frei.clear()
t = threading.Thread(target=nebenfaden)
t.start()
belegt.wait(2)
r = []
t2 = threading.Thread(target=lambda: r.append(g.show_screen("audio")))
t2.start()
time.sleep(0.2)
pruefe(t2.is_alive() and not gezeigt, "Nebenfaden wartet weiter auf die Sperre")
frei.set()
t.join(2); t2.join(2)
pruefe(gezeigt == ["audio"] and not spaeter, "danach zeigt der Nebenfaden sein Bild")

# 4. Sperre ohne acquire (ältere Zynthian-Fassung): einfach weiter wie bisher
gezeigt.clear()
g.screen_lock = None
try:
    g.show_screen("x")
except Exception as e:
    pruefe(False, "ohne Sperre: %s" % e)
else:
    pruefe(gezeigt == ["x"], "ohne Sperre geht es wie bisher")

# 5. Kein Modul unter falschem Namen: der Schutz darf nichts importieren, was es am Gerät nicht gibt
pruefe("zynthian_gui_config" not in sys.modules, "kein Import von „zynthian_gui_config“ (am Gerät: zyngui.zynthian_gui_config)")
quelle = open(os.path.join(HIER, "..", "zynsimple_boot.py"), encoding="utf-8").read()
pruefe("import zynthian_gui_config" not in quelle.replace("„import zynthian_gui_config“", ""),
       "zynsimple_boot.py importiert zynthian_gui_config nicht unter falschem Namen")

# 6. Ohne Tk-Wurzel (Zynthian ohne Bildschirm): wie bisher warten statt abzustürzen
sys.modules["zyngui.zynthian_gui_config"] = types.SimpleNamespace(top=None)
gezeigt.clear()
g.screen_lock = threading.Lock()
g.show_screen("y")
pruefe(gezeigt == ["y"], "ohne Tk-Wurzel und freie Sperre: Bild wechselt")

if fehler:
    print("bildschirm_sperre_test: %d Fehler" % len(fehler))
    sys.exit(1)
print("bildschirm_sperre_test: ok")
