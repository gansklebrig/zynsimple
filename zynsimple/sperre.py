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
  verbinden()      Zynthians request_audio_connect(True)/request_midi_connect(True) – die holen die Sperre selbst und
                   warten ohne Grenze. Nacht-Dauertest 2026-12-07, 04:23:29: Spur-Eingang umgeschaltet, pruefen() war
                   noch frei, danach hielt der Zynthian die Sperre → _reconnect() stand im Tk-Faden 20 s → Neustart der
                   Oberfläche. Darum laufen sie in EINEM Hintergrund-Faden; mehrere Wünsche werden zusammengefasst.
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
    # Das Paket holt sich alles mit „from … import *“ – beim Laden, da ist lock noch None. Die echte Sperre legt start() später
    # im Untermodul an. Bis 11.83 sahen wir nur im Paket nach: am Gerät galt die Sperre darum IMMER als frei, und keine der
    # Prüfungen hier griff (dieselbe Falle wie zynthian_gui_config in zynsimple_boot.py).
    for m in (sys.modules.get("zynautoconnect.zynthian_autoconnect"), za):
        lk = getattr(m, "lock", None)
        if hasattr(lk, "acquire") and hasattr(lk, "release"):
            return lk
    return None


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


# ---------------------------------------------------------------------------
# Liegengebliebene Sperre: an der Quelle verhindern
# ---------------------------------------------------------------------------
# rebuild_audio_graph & Co. nehmen die Sperre ohne try/finally. Fliegt darin eine Ausnahme (ein Anschluss verschwand mitten im
# Umbau), bleibt sie für immer belegt: neue Klänge bleiben stumm, der Autoconnect-Faden steht, und beim Programmwechsel hängt das
# Beenden, bis das Mischpult abgeschossen wird. Dauertests 23./24.12.2026: 3 von 3 Meldungen „Umbau läuft seit 30 s“ – alle
# Fäden warteten auf die Sperre, keiner hielt sie. nach_fehler_freigeben() half nur ZynSimples eigenen Aufrufen.
_halter = {"faden": None}


def _module():
    return [m for m in (sys.modules.get("zynautoconnect.zynthian_autoconnect"), sys.modules.get("zynautoconnect")) if m is not None]


def _aufraeumend(fn):
    """fn aufrufen; endet es mit einer Ausnahme und hält dieser Faden die Sperre seit dem Aufruf, wird sie freigegeben."""
    import functools

    @functools.wraps(fn)
    def mantel(*a, **k):
        ich = threading.get_ident()
        vorher = _halter["faden"] == ich
        try:
            return fn(*a, **k)
        except BaseException as e:
            if not vorher and _halter["faden"] == ich:
                _halter["faden"] = None
                lk = _sperre()
                try:
                    lk.release()
                    log.warning(f"ZynSimple: {fn.__name__} scheiterte ({e!r}) – Autoconnect-Sperre wieder freigegeben")
                except Exception:
                    pass
            raise
    mantel._zs_aufraeumend = True
    return mantel


def schuetzen():
    """Beim Start: merkt sich, wer die Sperre hält, und gibt sie frei, wenn ein Umbau des Zynthian mit einem Fehler abbricht.
    → Zahl der ummantelten Funktionen (0 = unbekannte Zynthian-Fassung, nichts geändert)"""
    module = _module()
    if not module or not all(callable(getattr(module[0], n, None)) for n in ("acquire_lock", "release_lock")):
        return 0
    nehmen, geben = module[0].acquire_lock, module[0].release_lock
    if getattr(nehmen, "_zs_aufraeumend", False):
        return 0

    def acquire_lock():
        ok = nehmen()
        if ok:
            _halter["faden"] = threading.get_ident()
        return ok

    def release_lock():
        _halter["faden"] = None
        return geben()

    acquire_lock._zs_aufraeumend = True
    n = 0
    for m in module:                                # das Paket hat eigene Kopien der Namen
        m.acquire_lock, m.release_lock = acquire_lock, release_lock
    for name in ("audio_autoconnect", "midi_autoconnect", "update_hw_midi_ports"):
        fn = getattr(module[0], name, None)
        if callable(fn):
            neu = _aufraeumend(fn)
            for m in module:
                setattr(m, name, neu)
            n += 1
    kette = getattr(sys.modules.get("zyngine.zynthian_chain"), "zynthian_chain", None)
    for name in ("rebuild_audio_graph", "rebuild_midi_graph"):
        fn = getattr(kette, name, None)
        if callable(fn):
            setattr(kette, name, _aufraeumend(fn))
            n += 1
    return n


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
            # Zynthian-Umbau ohne try/finally (rebuild_audio_graph …) ist mitten in der Sperre gescheitert: dieser Faden
            # hat sie genommen und liegen lassen → wieder freigeben, sonst steht danach jeder Umbau für immer
            try:
                if nach_fehler_freigeben(e):
                    text += " (Sperre wieder freigegeben)"
            except Exception:
                pass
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


_verb = {"audio": False, "midi": False, "laeuft": False}
_verb_lk = threading.Lock()


def verbinden(audio=True, midi=False, grenze=GRENZE_S):
    """Audio-/MIDI-Wege neu verbinden lassen, ohne dass der Aufrufer wartet. Läuft schon ein Verbinden, wird der Wunsch
    nur vorgemerkt (kein Stapel wartender Fäden, wenn die Sperre länger hängt). → der Faden oder None."""
    with _verb_lk:
        _verb["audio"] = _verb["audio"] or bool(audio)
        _verb["midi"] = _verb["midi"] or bool(midi)
        if _verb["laeuft"]:
            return None
        _verb["laeuft"] = True

    def lauf():
        try:
            while True:
                with _verb_lk:
                    a, m = _verb["audio"], _verb["midi"]
                    _verb["audio"] = _verb["midi"] = False
                    if not (a or m):
                        _verb["laeuft"] = False
                        return
                if not frei(grenze):
                    letzte.update(fehler=f"Verbinden: Autoconnect-Sperre seit über {grenze:g} s belegt – aufgegeben",
                                  t=time.time())
                    log.warning("ZynSimple: " + letzte["fehler"])
                    continue
                try:
                    import zynautoconnect as za
                    if a:
                        za.request_audio_connect(True)
                    if m:
                        za.request_midi_connect(True)
                except Exception as e:
                    log.debug(f"ZynSimple: Verbinden: {e}")
        except BaseException:
            with _verb_lk:
                _verb["laeuft"] = False
            raise

    t = threading.Thread(target=lauf, name="zs-verbinden", daemon=True)
    t.start()
    return t
