# -*- coding: utf-8 -*-
"""ZynSimple – nie im Tk-Faden auf die Sperre des Zynthian-Autoconnect warten.

Der Zynthian schützt jeden Umbau der Audio-/MIDI-Wege (rebuild_audio_graph, rebuild_graph, autoconnect, Ketten
anlegen/verschieben …) mit einer einzigen Sperre (zynautoconnect.lock). Sie wartet ohne Zeitgrenze. Hält sie jemand
lange fest – oder bleibt sie nach einem Fehler im Zynthian-Code liegen –, steht jeder, der sie will, für immer.

Nacht-Dauertest 2026-12-04, 07:12:32: Spur-Eingang umgeschaltet → set_chain_audio_inputs warf eine Ausnahme → der
Rückfall rief rebuild_audio_graph() im Tk-Faden → wartete 20 s auf die Sperre (der Autoconnect-Faden auch) → der
Hänger-Wächter startete die Oberfläche neu.

Darum, für alles, was im Tk-Faden einen Umbau auslöst:
  pruefen()        vorher kurz (WARTE_S) versuchen, ob die Sperre frei ist – sonst Belegt mit einem Satz für den Nutzer,
                   statt zu warten. (Probe: nehmen und sofort zurückgeben; danach holt der Zynthian sie selbst.)
  im_hintergrund() Umbauten, die nicht sofort klappen müssen (Rückfälle), in einen eigenen Faden – der wartet höchstens
                   GRENZE_S auf die Sperre, sonst gibt er auf und protokolliert. Die Oberfläche wartet nie darauf.
"""
import logging
import sys
import threading
import time

log = logging.getLogger("zynsimple")

WARTE_S = 0.25          # so lange darf der Tk-Faden höchstens auf die Sperre warten
GRENZE_S = 10.0         # so lange wartet ein Hintergrund-Umbau, dann gibt er auf
TEXT_BELEGT = "Audio-Wege sind gerade belegt (der Zynthian baut um) – gleich nochmal versuchen"


class Belegt(RuntimeError):
    pass


def _sperre():
    za = sys.modules.get("zynautoconnect")
    if za is None:
        try:
            import zynautoconnect as za  # noqa: F811
        except Exception:
            return None
    lk = getattr(za, "lock", None)
    return lk if hasattr(lk, "acquire") and hasattr(lk, "release") else None


def frei(warte=WARTE_S):
    """Ist die Autoconnect-Sperre frei (höchstens warte s warten)? Unbekannte Zynthian-Fassung ohne Sperre → True."""
    lk = _sperre()
    if lk is None:
        return True
    try:
        ok = lk.acquire(True, warte) if warte > 0 else lk.acquire(False)
    except TypeError:
        ok = lk.acquire(False)
    if ok:
        try:
            lk.release()
        except RuntimeError:
            pass
    return bool(ok)


def pruefen(warte=WARTE_S, was="Umbau"):
    """Vor einem Umbau im Tk-Faden: wartet höchstens warte s; ist die Sperre belegt → Belegt (Text für den Nutzer)."""
    if not frei(warte):
        log.warning(f"ZynSimple: {was}: Autoconnect-Sperre belegt – nicht gewartet")
        raise Belegt(TEXT_BELEGT)


# Zynthian-Funktionen, die die Sperre ohne try/finally nehmen: fliegt eine Ausnahme aus ihnen heraus, bleibt die
# Sperre belegt – für immer (auch der Autoconnect-Faden steht dann, kein Ton-Weg ändert sich mehr).
OHNE_FINALLY = ("rebuild_audio_graph", "rebuild_midi_graph", "audio_autoconnect", "midi_autoconnect",
                "update_hw_midi_ports")


def nach_fehler_freigeben(fehler):
    """Nach einer Ausnahme aus einem Zynthian-Umbau, den DIESER Faden gerufen hat: lief sie durch eine Funktion aus
    OHNE_FINALLY, hat sie die Sperre liegen lassen → einmal freigeben. → True, wenn freigegeben."""
    tb = getattr(fehler, "__traceback__", None)
    namen = set()
    while tb is not None:
        namen.add(tb.tb_frame.f_code.co_name)
        tb = tb.tb_next
    wo = sorted(namen & set(OHNE_FINALLY))
    if not wo:
        return False
    lk = _sperre()
    if lk is None or frei(0):
        return False
    try:
        lk.release()
    except Exception as e:
        log.warning(f"ZynSimple: liegengebliebene Autoconnect-Sperre ließ sich nicht freigeben ({e})")
        return False
    log.warning(f"ZynSimple: Autoconnect-Sperre nach Fehler in {', '.join(wo)} ({fehler!r}) wieder freigegeben")
    return True


letzte = {"fehler": "", "t": 0.0}     # zuletzt gescheiterter Hintergrund-Umbau (für Anzeige und Tests)


def im_hintergrund(fn, was="Umbau", grenze=GRENZE_S, fertig=None):
    """fn() in einem eigenen Faden, aber erst, wenn die Sperre frei ist (höchstens grenze s). fertig(ok, text) danach
    (im Hintergrund-Faden). → der Faden."""
    def lauf():
        t0 = time.monotonic()
        ok, text = False, ""
        try:
            if not frei(grenze):
                text = f"{was}: Autoconnect-Sperre seit über {grenze:g} s belegt – aufgegeben"
            else:
                fn()
                ok = True
        except Exception as e:
            text = f"{was}: {e}"
        if not ok:
            letzte.update(fehler=text, t=time.time())
            log.warning(f"ZynSimple: {text}")
        else:
            log.debug(f"ZynSimple: {was} im Hintergrund fertig ({time.monotonic() - t0:.1f} s)")
        if fertig is not None:
            try:
                fertig(ok, text)
            except Exception:
                pass
    t = threading.Thread(target=lauf, name="zs-umbau", daemon=True)
    t.start()
    return t
