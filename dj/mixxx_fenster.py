# -*- coding: utf-8 -*-
"""Ist das Mixxx-Fenster da? – für Hinweisleiste, ☰-Knopf und Startbild des DJ-Pults (ein eigener Faden schaut nach,
die Oberfläche liest nur noch „da“)."""
import threading
import time

import x11


def mixxx_da():
    try:
        f = x11.mixxx_haupt()
        return bool(f and f["b"] >= 600 and f["h"] >= 350)
    except Exception:
        return False


def dialog_name():
    """Titel des Dialogs, den Mixxx gerade zeigt („“ = keiner)."""
    try:
        x = x11.x11()
        d = x11.dialog_aus(x.fenster("mixxx")) if x else None
        return d["name"] if d else ""
    except Exception:
        return ""


class MixxxWache(threading.Thread):
    def __init__(self, takt=3.0):
        super().__init__(daemon=True, name="mixxx-wache")
        self.da, self.takt = False, takt

    def run(self):
        while True:
            self.da = mixxx_da()
            time.sleep(self.takt if self.da else 1.0)
