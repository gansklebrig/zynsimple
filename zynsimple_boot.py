# -*- coding: utf-8 -*-
"""
ZynSimple Boot-Haken.

Wird über eine .pth-Datei bei jedem Python-Start geladen, tut aber nur
etwas, wenn die Zynthian-Oberfläche (zyngui.zynthian_gui) importiert wird.
So bleibt der Zynthian-Code unverändert und Updates überschreiben nichts.

Notbremse: Datei  zynsimple.disabled  neben dieser Datei anlegen.

Geht beim Einhängen oder beim Start von ZynSimple etwas schief (Import-Fehler nach einem Update …), startet die
Zynthian-Oberfläche trotzdem – der Fehler landet in boot-fehler.json neben dieser Datei. Daran erkennt der
Update-Rückfall (dj/update_rueckfall.py) eine kaputte Version und geht auf die vorige zurück.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_TARGET = "zyngui.zynthian_gui"
_FEHLER = os.environ.get("ZS_BOOT_FEHLER", os.path.join(_HERE, "boot-fehler.json"))


def _fehler_merken(wo):
    """Den laufenden Fehler festhalten (für den Update-Rückfall und die Fehlersuche) – darf selbst nie scheitern."""
    try:
        import json
        import time
        import traceback
        try:
            with open(os.path.join(_HERE, "VERSION"), encoding="utf-8") as f:
                ver = f.read().strip()
        except OSError:
            ver = "?"
        tmp = _FEHLER + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "zeit": time.strftime("%Y-%m-%d %H:%M:%S"), "wo": wo, "version": ver,
                       "fehler": traceback.format_exc()[-4000:]}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _FEHLER)
    except Exception:
        pass


def _tk_wurzel():
    """Zynthians Tk-Wurzel (zyngui.zynthian_gui_config.top) oder None. Nur nachsehen, nie neu importieren: ein zweiter
    Import unter anderem Namen legte eine zweite Tk-Wurzel an."""
    for name in ("zyngui.zynthian_gui_config", "zynthian_gui_config"):
        m = sys.modules.get(name)
        top = getattr(m, "top", None)
        if top is not None and hasattr(top, "after"):
            return top
    return None


def _patch(module):
    import logging
    log = logging.getLogger("zynsimple")
    try:
        cls = module.zynthian_gui
    except AttributeError:
        log.error("ZynSimple: zynthian_gui-Klasse nicht gefunden")
        return

    orig_create = cls.create_screens
    orig_show = cls.show_screen
    import threading
    import time
    _warten_seit, _gemeldet = {}, {}

    def create_screens(self, *args, **kwargs):
        result = orig_create(self, *args, **kwargs)
        try:
            import zynsimple
            zynsimple.setup(self)
        except Exception as e:
            log.exception(f"ZynSimple: Start fehlgeschlagen: {e}")
            _fehler_merken("start")
        return result

    def show_screen(self, *args, **kwargs):
        try:
            import zynsimple
            hmode = args[1] if len(args) > 1 else kwargs.get("hmode")
            if args:
                args = (zynsimple.redirect(self, args[0], hmode),) + tuple(args[1:])
            elif "screen" in kwargs:
                kwargs["screen"] = zynsimple.redirect(self, kwargs["screen"], hmode)
        except Exception:
            pass
        # Der Tk-Faden wartet nie auf screen_lock: hält ein Nebenfaden des Zynthian die Sperre und ruft dabei Tk auf,
        # wartet er seinerseits auf den Tk-Faden – Stillstand (Hänger-Berichte 7.12.2026: 44 s beim Schließen des
        # Lade-Bilds). Belegt → kurz darauf noch einmal versuchen, die Oberfläche läuft solange weiter.
        if threading.current_thread() is threading.main_thread():
            lk = getattr(self, "screen_lock", None)
            try:
                frei = lk.acquire(False) if lk is not None else True
            except Exception:
                frei = True
            if not frei:
                try:
                    # Die Tk-Wurzel des Zynthian – aus dem schon geladenen Modul. Bis 11.56 stand hier
                    # „import zynthian_gui_config“: das gibt es am Gerät nicht (dort heißt es zyngui.zynthian_gui_config),
                    # der Import scheiterte still und der Tk-Faden wartete doch wieder ohne Grenze auf die Sperre.
                    top = _tk_wurzel()
                    if top is None:
                        raise RuntimeError("keine Tk-Wurzel")
                    _warten_seit.setdefault(id(self), time.monotonic())
                    if time.monotonic() - _warten_seit[id(self)] > 5.0 and not _gemeldet.get(id(self)):
                        _gemeldet[id(self)] = True
                        log.warning("ZynSimple: Bildschirm-Sperre seit über 5 s belegt – Wechsel wartet, Oberfläche läuft weiter")
                    top.after(30, lambda: show_screen(self, *args, **kwargs))
                    return None
                except Exception:
                    pass                              # ohne Tk-Wurzel: wie bisher warten
            else:
                lk.release() if lk is not None else None
            _warten_seit.pop(id(self), None)
            _gemeldet.pop(id(self), None)
        return orig_show(self, *args, **kwargs)

    cls.create_screens = create_screens
    cls.show_screen = show_screen
    log.info("ZynSimple: in Zynthian-Oberfläche eingehängt")


class _Finder:
    """Meta-Path-Finder, der nur auf zyngui.zynthian_gui reagiert."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname != _TARGET:
            return None
        import importlib.machinery
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None or not hasattr(spec.loader, "exec_module"):
            return spec
        loader = spec.loader
        orig_exec = loader.exec_module

        def exec_module(module):
            orig_exec(module)
            try:
                _patch(module)
            except Exception:
                _fehler_merken("einhaengen")

        loader.exec_module = exec_module
        return spec


def _install():
    if os.path.exists(os.path.join(_HERE, "zynsimple.disabled")):
        return
    if _HERE not in sys.path:
        sys.path.append(_HERE)
    if not any(isinstance(f, _Finder) for f in sys.meta_path):
        sys.meta_path.insert(0, _Finder())


try:
    _install()
except Exception:
    _fehler_merken("boot")
