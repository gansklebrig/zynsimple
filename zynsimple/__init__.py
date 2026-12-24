# -*- coding: utf-8 -*-
"""
ZynSimple – einfache Mischer-Ansicht für Zynthian (Oram & Vangelis).

Wird über zynsimple_boot.py beim Start der Zynthian-Oberfläche eingehängt.
"""

import logging
import os
import threading

log = logging.getLogger("zynsimple")

HOME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _version_lesen():
    """Die Version steht in der Datei VERSION (eine Stelle für alles – Update-Prüfung, Anzeige, Handy-Seite)."""
    for pfad in (os.path.join(HOME_DIR, "VERSION"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION")):
        try:
            with open(pfad, encoding="utf-8") as f:
                v = f.read().strip()
            if v:
                return v
        except OSError:
            pass
    return "6.37"


VERSION = _version_lesen()
CONFIG_FILE = os.path.join(HOME_DIR, "zynsimple.json")

DEFAULTS = {
    "web_enabled": True,
    "web_port": 8090,
    "pin": "",
    "screen_enabled": True,
    "replace_home": True,
    "strip_min_width": 130,
    "led_recolor": True,
    "led_colors": {},
    "autosave": True,
    "haenger_neustart": True,
    "haenger_auftritt_s": 90,
    "autosave_seconds": 20,
    "handpan_inputs": [1],
    "update_check": True,
    "idle_seconds": 45,
    "bild_aus_min": 0,               # Bild nie von selbst aus (Zynthians Energiesparen aus) – siehe bild_an.py
    "splash": True,
    "xy_spring": False,
    "synth_midi_chan": 0,
    "update_repo": "gansklebrig/zynsimple",
    "update_kanal": "stabil",
    "help_seen": False,
    "tonart": "",
    "master_limiter": False,
    "dj_auto_rec": False,
    "auftritt_schutz": False,
    "dj_lautstaerke": 100,
    "dj_schutz": True,
    "auftritt_auto_rec": False,
    "dj_clock": True,
    "takt": "senden",
    "start_modus": "letztes",
    "mix_ansicht": "start",          # Mischpult: „start“ = Startseite mit Funktionen (11.11) · „spuren“ = alle Kanalzüge
    "delay_im_takt": "1/8.",         # neue Delays gleich im Takt (11.53)
    "klang_aufbau": "a",             # Klangteppich: a · b · c (drei Varianten zum Vergleichen, 11.11)
    "ton_anzeige": "keytar",
    "boot_gans": True,
    "boot_animation": False,
    "bsp_an": False,
    "bsp_drums": False,
    "keytar_geraet": None,
    "keytar_kanal": None,
    "handpan_geraet": None,
    "handpan_kanal": None,
    "thru_ziel": "",
    "thru_kanal_ein": 0,             # MIDI-Thru: nur dieser Kanal (0 = alle)
    "thru_kanal_aus": 0,             # MIDI-Thru: auf diesen Kanal umschreiben (0 = wie gekommen)
    "din_thru": True,                # MIDI-Thru an der DIN-Buchse: was am DIN-Eingang ankommt (Handpan, Keytar), geht an den DIN-Ausgang
    "dj_ansicht": "pult",             # DJ-Pult: „pult“ = große Decks (Variante C) · „liste“ = schmale Decks, mehr Titel (B)
    "dj_handpan_fx": False,          # Handpan-Eingang im DJ-Pult: aus spart Rechenzeit (seit 6.61 Standard aus)
    "dj_stems": True,
    "geraet_melden": True,
    "dj_analyse": True,
}

SCREEN_NAME = "zynsimple"
HOME_NAMES = ("audio_mixer", "mixer", "root")


def load_settings():
    s = dict(DEFAULTS)
    try:
        from . import sicher                       # halbe/kaputte Datei → letzte gute .bak (dj/sicher_schreiben.py)
        gespeichert = sicher.json_lesen(CONFIG_FILE, None)
        if isinstance(gespeichert, dict):
            s.update(gespeichert)
            if not gespeichert.get("start_modus_v2"):
                s["start_modus"] = "letztes"       # seit 6.56: Standard = das zuletzt offene Programm
            if "takt" not in gespeichert and gespeichert.get("dj_clock") is False:
                s["takt"] = "aus"
        elif os.path.exists(CONFIG_FILE):
            log.error("ZynSimple: Einstellungen fehlerhaft (auch keine gute .bak), nutze Standardwerte")
    except Exception as e:
        log.error(f"ZynSimple: Einstellungen fehlerhaft ({e}), nutze Standardwerte")
    try:                                           # MIDI-Kanäle gelten für alle Apps: gemeinsame Datei (zyngemeinsam.kanaele)
        from . import zg
        kg = zg.modul("kanaele")
        if kg is not None:
            d = kg.laden()
            for k in ("din_thru", "thru_kanal_ein", "thru_kanal_aus"):
                s[k] = d[k]
    except Exception as e:
        log.warning(f"ZynSimple: gemeinsame MIDI-Einstellungen nicht lesbar ({e})")
    if s.get("takt") not in ("senden", "folgen", "aus"):
        s["takt"] = "senden" if s.get("dj_clock", True) else "aus"
    return s


def setup(zyngui):
    """Wird nach create_screens() im Hauptthread aufgerufen."""
    settings = load_settings()
    from .core import Bridge
    bridge = Bridge(zyngui)
    zyngui._zs_bridge = bridge
    zyngui._zs_settings = settings
    bridge.settings = settings
    _titel_zeitgeber_zaehmen()                     # muss beim START geschehen (siehe dort), nicht erst beim Beenden
    try:
        from . import faeden                         # vor dem Laden des letzten Stands: Sperren, an denen sich Fäden verklemmten
        faeden.einrichten(zyngui, bridge.sm)
    except Exception as e:
        log.warning(f"ZynSimple: Faden-Schutz nicht aktiv ({e})")
    try:
        from . import updater
        updater.start_background_check(settings)
    except Exception as e:
        log.warning(f"ZynSimple: Update-Prüfung nicht gestartet ({e})")
    try:
        from . import snapshot_schutz                # vor dem Laden von last_state.zss (läuft erst nach setup im Start-Faden)
        from .extras import HOME_DIR as _hd
        snapshot_schutz.einhaengen(bridge.sm, _hd)
    except Exception as e:
        log.warning(f"ZynSimple: Snapshot-Schutz nicht aktiv ({e})")
    try:
        from .extras import Extras
        bridge.extras = Extras(bridge, settings)
        from .perform import Perform
        bridge.perform = Perform(bridge, bridge.extras)
        from .tracks import Tracks
        from .extras import HOME_DIR
        bridge.tracks = Tracks(bridge, HOME_DIR)
        from zyngui import zynthian_gui_config
        bridge.extras.start_autosave(zynthian_gui_config.top)
        _hook_exit(zyngui, bridge.extras)
    except Exception as e:
        log.exception(f"ZynSimple: Extras fehlgeschlagen: {e}")
    try:
        from . import ladebild                       # Lade-Bild des Zynthian bleibt nie mehr stehen (06.12.)
        from .extras import HOME_DIR as _hd2
        from zyngui import zynthian_gui_config as _cfg
        ladebild.starten(zyngui, _cfg.top, _hd2)
    except Exception as e:
        log.warning(f"ZynSimple: Lade-Bild-Wächter nicht aktiv ({e})")
    try:
        from .geraete import Geraete
        bridge.geraete = Geraete(bridge, settings)
        if settings.get("keytar_geraet") or settings.get("bsp_an") or settings.get("ton_anzeige") == "alle" \
                or settings.get("thru_ziel") or settings.get("handpan_geraet") or settings.get("din_thru", True):
            bridge.geraete.start()
    except Exception as e:
        bridge.geraete = None
        log.warning(f"ZynSimple: MIDI-Geräte nicht verfügbar ({e})")
    try:
        from . import begleitung                    # war sie schon einmal an: weiter zuhören
        if begleitung.schon_benutzt():
            begleitung.holen(bridge, settings)
    except Exception as e:
        log.warning(f"ZynSimple: Begleitung: {e}")
    try:
        from . import klangteppich                  # war er schon einmal in Gebrauch: Zustand und Gesten wieder aufnehmen
        if klangteppich.schon_benutzt():
            klangteppich.holen(bridge, settings)
    except Exception as e:
        log.warning(f"ZynSimple: Klangteppich: {e}")
    try:
        from . import gesang                        # schon einmal benutzt: so weiter, wie er zuletzt war
        if gesang.schon_benutzt():
            gesang.holen(bridge, settings)
    except Exception as e:
        log.warning(f"ZynSimple: Gesang: {e}")
    _buehne(zyngui, bridge, settings)
    absturz_stapel_einrichten()
    _waechter(zyngui, settings)
    try:                                   # Ruhebild bleibt für immer: Zynthians Energiesparen und X-Schoner aus
        from . import bild_an
        bild_an.anwenden(zyngui, settings)
    except Exception as e:
        log.warning(f"ZynSimple: Bild bleibt an: {e}")
    try:
        from . import bootbild
        bootbild.im_hintergrund(settings, os.path.join(HOME_DIR, ".bootbild.json"))
    except Exception as e:
        log.debug(f"ZynSimple: Startbild: {e}")

    if True:                               # nie Blau – immer warme LED-Farben
        try:
            from . import leds
            leds.apply(zyngui, settings.get("led_colors") or {})
        except Exception as e:
            log.exception(f"ZynSimple: LED-Farben fehlgeschlagen: {e}")

    if settings.get("web_enabled", True):
        from . import web
        web.start(bridge, settings.get("web_port", 8090), settings.get("pin", ""))

    if settings.get("screen_enabled", True):
        try:
            from .screen import zynsimple_screen
            zyngui.screens[SCREEN_NAME] = zynsimple_screen(bridge, settings)
            log.info("ZynSimple: Touchscreen-Ansicht angelegt")
        except Exception as e:
            log.exception(f"ZynSimple: Touchscreen-Ansicht fehlgeschlagen: {e}")
        _add_menu_entry(zyngui)
    _hook_power(zyngui)
    _start_aktion(zyngui)
    _update_fertig_zeigen(zyngui)
    _selbstheilung_zeigen(zyngui)
    _vorladen()


# Was die Oberfläche erst später braucht (Seiten, Wechsel, Update, Ruhebild …), lädt ein Hintergrund-Faden gleich nach
# dem Start. Ein „from . import …“ im Tk-Faden liest sonst beim ersten Mal von der SD-Karte – ist sie gerade langsam
# (ein Update schreibt; 04.12.: 27 s für eine kleine Datei), stünde die Oberfläche (so geschehen in der Tekk-Maschine).
VORLADEN = ("dj", "helfer", "fortschritt", "hintergrund", "dauertest", "updater", "imres", "auftritt", "spiel", "sicher",
            "sperre", "faeden", "takt", "ruhebild", "gans", "stick", "playlists", "bluetooth_seite", "wlan_seite", "zeichen", "hilfe",
            "effekte", "werkzeuge")
VORLADEN_STD = ("zipfile", "tempfile", "shutil", "subprocess", "fcntl", "array", "io", "json", "re")


def _vorladen():
    import importlib
    import threading

    def lauf():
        for name in VORLADEN_STD:
            try:
                importlib.import_module(name)
            except Exception:
                pass
        for name in VORLADEN:
            try:
                importlib.import_module(f"{__name__}.{name}")
            except Exception as e:
                log.debug(f"ZynSimple: vorladen {name}: {e}")
    threading.Thread(target=lauf, daemon=True, name="zs-vorladen").start()


START_AKTION = "/run/zynsimple-start-aktion"
STARTZIEL_OFFEN = "/run/zynsimple-start-wartet"   # gleich startet das zuletzt offene Programm
GESTARTET = "/run/zynsimple-gestartet"
STARTZIEL = "/run/zynsimple-startziel"   # wohin der Start gerade führt (die Wache merkt sich vorher nichts)


SPIELT = "/run/zynsimple-spielt"      # „im Mischpult klingt gerade etwas“ – lesen analyse-/stems-arbeiter.py


def _wird_gespielt(bridge, schwelle=-42.0):
    """Liegt an einem Kanal Ton an (Pegel über -42 dB) oder kam in den letzten 15 s eine MIDI-Note?
    (-42 statt früher -50 dB: das Grundrauschen eines offenen Eingangs hielt sonst die Titel-Analyse für immer an)"""
    g = getattr(bridge, "geraete", None)
    if g is not None and getattr(g, "zuletzt", None):
        import time
        if time.monotonic() - max(g.zuletzt.values()) < 15:
            return True
    for s in (bridge.snapshot().get("strips") or []):
        m = s.get("meter")
        if m and max(m[0], m[1]) > schwelle:
            return True
    return False


def _buehne(zyngui, bridge, settings):
    """Für den Auftritt: Takt (MIDI-Clock) halten, Unterspannung melden und sichern, Startmodus nach dem Einschalten."""
    try:
        from zyngui import zynthian_gui_config
        top = zynthian_gui_config.top
    except Exception:
        return
    try:
        from . import dauertest
        dauertest.einhaengen(zyngui, top, SCREEN_NAME)
    except Exception as e:
        log.debug(f"ZynSimple: Dauertest: {e}")
    zustand = {"n": 0, "gesichert": 0.0}

    def schleife():
        import time
        zustand["n"] += 1
        try:
            from . import takt
            if takt.wert(settings) != "aus":
                takt.anwenden(settings)          # auch, wenn die TR-8S erst später eingesteckt wird
        except Exception as e:
            log.debug(f"ZynSimple: Takt: {e}")
        # Ganzen Auftritt aufnehmen: 20 s nach dem Start automatisch (Einstellungen → Spielen)
        if zustand["n"] == 2 and settings.get("auftritt_auto_rec"):
            try:
                import shutil
                from . import helfer
                frei = shutil.disk_usage(helfer.CAPTURE_DIR if os.path.isdir(helfer.CAPTURE_DIR) else "/").free
                if not helfer.aufnahme_laeuft(bridge) and frei > 2e9:
                    log.info("ZynSimple: " + helfer.aufnahme_umschalten(bridge))
                    scr = zyngui.screens.get(SCREEN_NAME)
                    if scr is not None:
                        scr.rec_on = True
                        scr._flash("● Der Auftritt wird aufgenommen – ADMIN + REC 5 s halten beendet und speichert")
            except Exception as e:
                log.warning(f"ZynSimple: Auftritt aufnehmen: {e}")
        # Wird gerade gespielt? Dann ruhen Titel-Analyse und Stem-Trennung (sie lesen diese Datei) –
        # sonst rechnen sie mitten im Spiel mit und es knackst.
        try:
            if _wird_gespielt(bridge):
                with open(SPIELT, "w"):
                    pass
        except Exception as e:
            log.debug(f"ZynSimple: Spiel-Meldung: {e}")
        # Neues Instrument eingesteckt (USB-MIDI)? → im Mischpult anbieten, eine Spur dafür anzulegen
        try:
            import zynautoconnect as za
            from .geraete import RX_NICHT, RX_DDJ, _name, _text
            jetzt_da = {_name(p) for p in list(za.devices_in or [])
                        if p is not None and not RX_NICHT.search(_text(p)) and not RX_DDJ.search(_text(p))}
            if "midi_da" in zustand:
                for neu_ in sorted(jetzt_da - zustand["midi_da"]):
                    scr = zyngui.screens.get(SCREEN_NAME)
                    if scr is not None and settings.get("geraet_melden", True):
                        scr.neues_geraet(neu_)
            zustand["midi_da"] = jetzt_da
        except Exception as e:
            log.debug(f"ZynSimple: Geräte-Wache: {e}")
        try:
            from . import dj
            stick = dj.musik_stick_gepuffert() if dj.eingerichtet() else None      # lsblk/Stick: nie im Tk-Faden warten
            if stick and stick != zustand.get("stick"):
                scr = zyngui.screens.get(SCREEN_NAME)
                if scr is not None:
                    scr._flash(f"„{stick}“ mit Musik erkannt · ⋯ → ⇩ Musik übernehmen")
            zustand["stick"] = stick
        except Exception:
            pass
        try:
            from . import helfer
            st = helfer.strom_gepuffert()          # vcgencmd im Hintergrund – hier nur der letzte Messwert
            if isinstance(st, dict) and st["jetzt"]:
                scr = zyngui.screens.get(SCREEN_NAME)
                if scr is not None:
                    scr._warn("⚡ Strom zu schwach – Netzteil/Akku prüfen · alles ist gesichert")
                if time.monotonic() - zustand["gesichert"] > 60 and getattr(bridge, "extras", None):
                    zustand["gesichert"] = time.monotonic()
                    bridge.extras.save_now("Unterspannung")
                    from . import hintergrund
                    hintergrund.ausfuehren(os.sync, name="zs-sync")      # sync kann Sekunden dauern
        except Exception as e:
            log.debug(f"ZynSimple: Strom: {e}")
        top.after(10000, schleife)

    top.after(12000, schleife)

    # Startmodus: nur beim ersten Start der Oberfläche nach dem Einschalten
    if os.path.exists(GESTARTET):
        return
    try:
        open(GESTARTET, "w").close()
    except OSError:
        return
    modus = settings.get("start_modus", "letztes")
    try:                                   # „zuletzt offen“ (Standard) oder Auftritts-Modus: zurück in das Programm, in dem man zuletzt war
        from . import auftritt
        letztes = auftritt.letztes_programm()
        if (modus == "letztes" or auftritt.an()) and letztes in ("mischpult", "dj", "imres", "bardhero", "tekk"):
            modus = {"mischpult": "zynthian"}.get(letztes, letztes)
    except Exception as e:
        log.debug(f"ZynSimple: zuletzt offenes Programm beim Start: {e}")
    if modus == "letztes":
        modus = "zynthian"
    try:                                   # der Wache sagen, wohin es gleich geht – bis dahin merkt sie sich nichts
        with open(STARTZIEL, "w", encoding="utf-8") as f:
            f.write({"zynthian": "mischpult"}.get(modus, modus) + "\n")
    except OSError:
        pass
    if modus in ("imres", "bardhero", "dj", "tekk"):
        _start_ankuendigen(zyngui, top, modus)
        return


ABSTURZ_LOG = os.environ.get("ZS_ABSTURZ_LOG", os.path.join(os.environ.get("ZS_DATEN", "/zynthian/zynthian-my-data/zynsimple"),
                                                              "absturz-stapel.log"))
_ABSTURZ = {"datei": None}


def absturz_stapel_einrichten(pfad=None):
    """Bricht die Oberfläche hart ab (SIGABRT/SIGSEGV in einer C-Bibliothek), schreibt Python vorher die Stapel aller Fäden
    nach absturz-stapel.log (faulthandler – kostet im Betrieb nichts). Dauertest 9.12.2026 18:22: „jack_port_flags called
    an incorrect port 65534“ → Assertion in JackGraphManager → Oberfläche weg; welcher Faden die JACK-Abfrage machte,
    stand nirgends. Eine Kopfzeile je Start (mit Zeit) ordnet den Stapel zu. → Pfad oder None"""
    import faulthandler
    import signal
    import time
    pfad = pfad or ABSTURZ_LOG
    try:
        if os.path.exists(pfad) and os.path.getsize(pfad) > 256 * 1024:
            with open(pfad, "rb") as f:
                rest = f.read()[-64 * 1024:]
            with open(pfad, "wb") as f:
                f.write(rest)
        f = open(pfad, "a", encoding="utf-8")
        f.write(f"=== Oberfläche gestartet {time.strftime('%Y-%m-%d %H:%M:%S')} · PID {os.getpid()} · ZynSimple {VERSION} ===\n")
        f.flush()
        faulthandler.enable(file=f, all_threads=True)
        _ABSTURZ["datei"] = f
        try:                                       # dj/zynthian-stopp.sh fragt so, wo sie steht – geht auch, wenn der Hauptfaden hängt
            faulthandler.register(signal.SIGUSR2, file=f, all_threads=True)
        except Exception as e:
            log.debug(f"ZynSimple: Stapel auf Anfrage: {e}")

        def nochmal():
            # Dauertest 19.12.2026 13:55: wieder „jack_port_flags called an incorrect port“ + Assertion – aber kein Stapel in der
            # Datei. Was beim Start der Oberfläche danach geladen wird (Zynthian-Kern, Treiber), kann den SIGABRT-Abfänger
            # ersetzt haben. Darum, wenn alles läuft, noch einmal einschalten (gleiche Datei, kostet nichts).
            try:
                if _ABSTURZ["datei"] is f and not f.closed:
                    faulthandler.disable()                     # (enable() allein setzt den Abfänger nicht neu, solange
                    faulthandler.enable(file=f, all_threads=True)   #  Python ihn noch für eingeschaltet hält)
            except Exception:
                pass

        import threading
        t = threading.Timer(float(os.environ.get("ZS_ABSTURZ_NOCHMAL_S", "20")), nochmal)
        t.daemon = True
        t.start()
        return pfad
    except Exception as e:
        log.debug(f"ZynSimple: Absturz-Stapel nicht eingerichtet: {e}")
        return None


def _waechter(zyngui, settings):
    """Hänger-Wächter: merkt, wenn der Tk-Faden steht, schreibt den Stapel nach haenger.log (siehe waechter.py).
    Nach einem Neustart durch den Wächter zeigt das Mischpult kurz, was passiert ist."""
    try:
        from zyngui import zynthian_gui_config
        top = zynthian_gui_config.top
        from . import waechter, hintergrund
        sm = getattr(zyngui, "state_manager", None)

        def beschaeftigt():                       # lädt der Zynthian gerade einen Snapshot? (nur lesen, im Wächter-Faden)
            return bool(sm is not None and sm.is_busy())
        waechter.starten(top, settings=settings, beschaeftigt=beschaeftigt if sm is not None and hasattr(sm, "is_busy") else None)
        # Beendet sich die Oberfläche (Programmwechsel, Ausschalten), schweigt der Wächter – das ist kein Hänger
        waechter.signal_einhaengen()
        _exit = getattr(zyngui, "exit", None)
        if callable(_exit) and not getattr(_exit, "_zs_waechter", False):
            def exit_mit_waechter(*a, **k):
                waechter.beenden("Oberfläche beendet sich (zyngui.exit)")
                return _exit(*a, **k)
            exit_mit_waechter._zs_waechter = True
            zyngui.exit = exit_mit_waechter
    except Exception as e:
        log.warning(f"ZynSimple: Hänger-Wächter: {e}")
        return

    def zeigen(ok, text):
        scr = zyngui.screens.get(SCREEN_NAME)
        if ok and text and scr is not None:
            scr._flash(text)
            if hasattr(scr, "_warn"):
                scr._warn(text)

    try:
        top.after(7000, lambda: hintergrund.ausfuehren(waechter.neustart_meldung, zeigen, name="zs-haenger-meldung"))
    except Exception:
        pass


PROGRAMM_DIENSTE = ("zynsimple-dj", "imres-buehne", "bard-hero", "tekk-maschine")
START_NAMEN = {"dj": "DJ-Pult", "imres": "Barden Beats", "bardhero": "Bard Hero", "tekk": "Tekk-Maschine"}


def _programm_laeuft():
    """Läuft oder startet gerade schon ein Vollbild-Programm? (dann nicht noch eins hinterher starten)"""
    import subprocess
    try:
        r = subprocess.run(["systemctl", "is-active"] + list(PROGRAMM_DIENSTE), capture_output=True, text=True, timeout=4)
        return any(z.strip() in ("active", "activating", "reloading") for z in r.stdout.splitlines())
    except Exception:
        return False


def _start_ankuendigen(zyngui, top, modus):
    """Nach dem Einschalten ins zuletzt offene Programm: 6 s sichtbar ankündigen – antippen oder eine Taste = im
    Mischpult bleiben. Gestartet wird nur, wenn bis dahin nichts anderes gestartet wurde (z. B. über ⇄ Apps)."""
    name = START_NAMEN.get(modus, modus)
    text = f"Gleich: {name}"
    scr = zyngui.screens.get(SCREEN_NAME)
    try:
        open(STARTZIEL_OFFEN, "w").close()
    except OSError:
        pass

    def anzeigen():
        if scr is not None:
            try:
                scr.show_update(text, "zuletzt offen · antippen oder eine Taste = im Mischpult bleiben", abbrechbar=True)
            except Exception:
                pass

    def los():
        try:
            os.remove(STARTZIEL_OFFEN)
        except OSError:
            pass
        if scr is not None and (getattr(scr, "mode", "") != "update" or getattr(scr, "upd", {}).get("text") != text):
            log.info(f"ZynSimple: Start von {name} abgebrochen – bleibt im Mischpult")
            try:
                with open(STARTZIEL, "w", encoding="utf-8") as f:
                    f.write("mischpult\n")
            except OSError:
                pass
            return
        def starten():                      # im eigenen Faden – die Abfrage bei systemd darf das Bild nicht anhalten
            if _programm_laeuft():
                log.info(f"ZynSimple: {name} nicht gestartet – es läuft schon ein anderes Programm")
                return
            try:
                if modus == "imres":
                    from . import imres
                    if imres.installed():
                        imres.system("imres")
                elif modus == "dj":
                    start_dj(zyngui)
                else:
                    from . import spiel
                    if spiel.eingerichtet(modus if modus == "tekk" else "bardhero"):
                        start_spiel(zyngui, wer=modus)
            except Exception as e:
                log.warning(f"ZynSimple: {name} beim Start: {e}")
        import threading
        threading.Thread(target=starten, name="zynsimple-start-letztes", daemon=True).start()

    top.after(3000, anzeigen)
    top.after(9000, los)


def system_menue(zyngui):
    """Das Zynthian-Power-Menü (Abbrechen · Ausschalten · Neu starten), erweitert um Updates und die Apps."""
    import threading
    from . import dauertest
    if dauertest.gesperrt("System-Menü"):
        return
    adm = zyngui.screens.get("admin")
    items = [
        {"icon": "cancel.png", "title": "Abbrechen", "action": lambda *a, **k: zyngui.close_screen()},
        {"icon": "poweroff.png", "title": "Ausschalten", "action": lambda *a, **k: adm.power_off_confirmed()},
        {"icon": "reboot.png", "title": "Neu starten", "action": lambda *a, **k: adm.reboot_confirmed()},
    ]
    try:
        from . import updater
        neu = updater.status.get("available") and updater.status.get("latest")
    except Exception:
        neu = None
    items.append({"icon": "settings.png", "title": f"ZynSimple-Update {neu} bereit" if neu else "ZynSimple aktualisieren",
                  "action": lambda *a, **k: start_update(zyngui)})
    if adm is not None and hasattr(adm, "update_software"):
        items.append({"icon": "zynthian_logo.png", "title": "Zynthian aktualisieren",
                      "action": lambda *a, **k: adm.update_software()})
    try:
        from . import imres
        if imres.installed():
            def bb_update(*a, **k):
                imres.system_update()
                _info(zyngui, "Barden Beats wird im Hintergrund aktualisiert")
                zyngui.close_screen()
            items.append({"icon": "audio.png", "title": "Barden Beats aktualisieren", "action": bb_update})
            items.append({"icon": "special_chain.png", "title": "Barden Beats",
                          "action": lambda *a, **k: threading.Thread(target=imres.system, args=("imres",), daemon=True).start()})
    except Exception:
        pass
    items.append({"icon": "midi_input.png", "title": "Bard Hero",
                  "action": lambda *a, **k: start_spiel(zyngui)})
    items.append({"icon": "mixer.png", "title": "Mischpult",
                  "action": lambda *a, **k: zyngui.show_screen_reset(SCREEN_NAME)})
    zyngui.screens["grid_sel"].setup("System", items, cols=3)
    zyngui.show_screen("grid_sel")


def _ist_back(cfg_eintrag):
    try:
        return str(cfg_eintrag.get("S") or "").strip().upper().split(" ")[0] == "BACK"
    except Exception:
        return False


def _hook_power(zyngui):
    """BACK 3 s halten (Zynthians „lang“) und das Power-Menü → erweitertes System-Menü."""
    try:
        adm = zyngui.screens.get("admin")
        if adm is not None and not getattr(adm, "_zs_power", False):
            adm.power = lambda *a, **k: system_menue(zyngui)
            adm._zs_power = True
        orig = getattr(zyngui, "custom_switch_ui_action", None)
        if callable(orig) and not getattr(zyngui, "_zs_back_long", False):
            from zyngui import zynthian_gui_config as cfg

            def custom_switch_ui_action(i, t, *a, **k):
                try:
                    if t == "L" and _ist_back(cfg.custom_switch_ui_actions[i]):
                        from . import dauertest
                        if dauertest.aktiv():           # BACK lange halten beendet den Dauertest
                            dauertest.stoppen()
                            scr = zyngui.screens.get(SCREEN_NAME)
                            if scr is not None:
                                scr._flash("Dauertest wird beendet – der Bericht kommt gleich")
                            return True
                        system_menue(zyngui)
                        return True
                except Exception as e:
                    log.debug(f"ZynSimple: BACK lang: {e}")
                return orig(i, t, *a, **k)

            zyngui.custom_switch_ui_action = custom_switch_ui_action
            zyngui._zs_back_long = True
        log.info("ZynSimple: BACK 3 s → System-Menü")
    except Exception as e:
        log.warning(f"ZynSimple: System-Menü nicht eingehängt: {e}")


def _rueckfall_zeigen(zyngui):
    """Ging ein Update schief und hat die Wache automatisch die vorige Version zurückgeholt (dj/update_rueckfall.py)?
    Dann einmal groß zeigen: „Update auf X ging schief – zurück auf Y, Bericht gespeichert“. True = wird gezeigt."""
    try:
        from . import updater
        rf = updater.rueckfall_modul()
        e = rf.meldung(max_alter=86400)
        if not e or e.get("gezeigt"):
            return False
        threading.Thread(target=rf.als_gezeigt, name="zynsimple-rueckfall-gezeigt", daemon=True).start()
    except Exception as ex:
        log.debug(f"ZynSimple: Rückfall-Meldung: {ex}")
        return False
    try:
        os.remove(os.path.join(HOME_DIR, ".update_fertig"))     # nicht zusätzlich „Update fertig“ zeigen
    except OSError:
        pass
    text = e.get("text") or f"Update auf {e.get('neu')} ging schief – zurück auf {e.get('alt')}, Bericht gespeichert"
    sub = f"Grund: {e.get('grund', '?')} · Bericht: {e.get('bericht') or 'Diagnose-Ordner'} · antippen schließt"

    def zeigen():
        scr = zyngui.screens.get(SCREEN_NAME)
        if scr is not None:
            scr.show_update(text, sub, error=True, abbrechbar=True)
    try:
        from zyngui import zynthian_gui_config
        zynthian_gui_config.top.after(4500, zeigen)
    except Exception:
        pass
    return True


def _selbstheilung_zeigen(zyngui):
    """Hat die Selbstheilung beim Start etwas repariert (dj/selbstheilung.py)? Dann einmal kurz oben zeigen.
    Gelesen wird im Hintergrund, angezeigt im Tk-Faden – hier wartet nichts."""
    p = os.path.join(HOME_DIR, ".selbstheilung-meldung")

    def lesen():  # hintergrund
        from . import sicher
        d = sicher.json_lesen(p, None)
        try:
            os.remove(p)
        except OSError:
            pass
        return (d or {}).get("text") if isinstance(d, dict) else None

    def zeigen(ok, text):
        if not ok or not text:
            return
        try:
            from zyngui import zynthian_gui_config

            def flash():
                scr = zyngui.screens.get(SCREEN_NAME)
                if scr is not None and hasattr(scr, "_flash"):
                    scr._flash(str(text)[:120])
            zynthian_gui_config.top.after(9000, flash)
        except Exception:
            pass
    if os.path.exists(p):
        from . import hintergrund
        hintergrund.ausfuehren(lesen, zeigen, name="zs-selbstheilung")


def _update_fertig_zeigen(zyngui):
    """War das ein Neustart nach einem Update? Dann kurz zeigen, dass alles geklappt hat."""
    if _rueckfall_zeigen(zyngui):
        return
    p = os.path.join(HOME_DIR, ".update_fertig")
    try:
        with open(p, encoding="utf-8") as f:
            ver = f.read().strip()
        os.remove(p)
    except OSError:
        return
    from . import fortschritt as fs
    from .updater import UPDATE_SCHRITTE

    def zeigen():
        scr = zyngui.screens.get(SCREEN_NAME)
        if scr is None:
            return
        fs.start(f"Update auf {ver}", UPDATE_SCHRITTE)
        fs.fertig(f"ZynSimple {ver} läuft – alles erledigt")
        scr.show_update(f"Update auf {ver} fertig", "Antippen zum Schließen", done=True)
        zynthian_gui_config.top.after(7000, lambda: (fs.ende(), scr.mode == "update" and setattr(scr, "mode", "mix"),
                                                     setattr(scr, "sig", None)))
    try:
        from zyngui import zynthian_gui_config
        zynthian_gui_config.top.after(4500, zeigen)
    except Exception:
        pass


def _start_aktion(zyngui):
    """Kommt die Oberfläche aus dem DJ-Pult oder Barden Beats mit einem Auftrag (z. B. Update)?"""
    try:
        with open(START_AKTION, encoding="utf-8") as f:
            aktion = f.read().strip()
        os.remove(START_AKTION)
    except OSError:
        return

    def los():
        if aktion == "zynsimple-update":
            start_update(zyngui)
        elif aktion == "zynthian-update":
            adm = zyngui.screens.get("admin")
            if adm is not None and hasattr(adm, "update_software"):
                adm.update_software()
        elif aktion == "menue":
            system_menue(zyngui)
        elif aktion in ("bardhero", "tekk"):          # aus DJ-Pult/Barden Beats: App laden/einrichten, dann starten
            start_spiel(zyngui, wer=aktion)
    try:
        from zyngui import zynthian_gui_config
        zynthian_gui_config.top.after(6000, los)
    except Exception:
        pass


_NOTBREMSE = {"an": False, "ende": None, "ui": False}

# Merker „das Beenden hat angefangen“ – wird ganz am Anfang von exit_and_save und exit_ui gesetzt, also noch bevor die
# Tk-Schleife endet. Daran erkennen Zeitgeber, dass sie nichts mehr in Tk schreiben dürfen (siehe _titel_zeitgeber_zaehmen).
_BEENDEN = {"laeuft": False}


def beenden_laeuft():
    """True, sobald das Beenden der Oberfläche angefangen hat (für alles, was dann nichts mehr in Tk schreiben darf)."""
    return _BEENDEN["laeuft"]


def _titel_zeitgeber_zaehmen():
    """Zynthian stellt den Seitentitel mit einem threading.Timer zurück (zynthian_gui_base.on_title_timeout →
    set_title → select_path.set → Tk). Läuft der ab, NACHDEM die Tk-Schleife schon beendet ist, blockiert der
    Tk-Aufruf für immer – und weil ein threading.Timer kein Dämon ist, wartet Python beim Programmende ewig auf ihn.
    Dauertest 15./16.12.2026 (alles-2026-12-16_104748): 3 von 6 Notbremsen standen genau so da (Hauptfaden in
    threading._shutdown, „Thread-152/157/160“ in on_title_timeout).
    Darum bekommt die Methode hier einen Mantel, der nach dem Beginn des Beendens nichts mehr tut. Zynthians Code
    bleibt unverändert, er wird nur zur Laufzeit übergangen – genau wie bei zyngui.exit.
    Wichtig: Das muss beim START geschehen, nicht erst beim Beenden – ein threading.Timer merkt sich die gebundene
    Methode schon bei seiner Erzeugung, ein späteres Umhängen der Klasse erreicht ihn nicht mehr."""
    try:
        from zyngui import zynthian_gui_base as basis
    except Exception as e:
        log.debug(f"ZynSimple: Titel-Zeitgeber nicht gezähmt ({e})")
        return
    klasse = getattr(basis, "zynthian_gui_base", None)
    orig = getattr(klasse, "on_title_timeout", None)
    if klasse is None or not callable(orig) or getattr(klasse, "_zs_titel_gezaehmt", False):
        return

    def on_title_timeout(self, *args, **kwargs):
        if _BEENDEN["laeuft"]:
            return                                 # Tk ist gleich weg oder schon weg – ein Schreiben käme nie zurück
        return orig(self, *args, **kwargs)

    klasse.on_title_timeout = on_title_timeout
    klasse._zs_titel_gezaehmt = True


def _zeitgeber_abbestellen():
    """Beim Beenden alle noch wartenden threading.Timer abbestellen – sie sind keine Dämonen, auf einen abgelaufenen
    wartet Python beim Programmende. → Anzahl der abbestellten Zeitgeber"""
    wie_viele = 0
    for t in list(threading.enumerate()):
        if isinstance(t, threading.Timer):
            try:
                if t.is_alive():
                    t.cancel()
                    wie_viele += 1
            except Exception:
                pass
    return wie_viele


def _beenden_beginnt():
    """Ganz am Anfang jedes Beendens: Merker setzen und wartende Zeitgeber abbestellen."""
    _BEENDEN["laeuft"] = True
    try:
        n = _zeitgeber_abbestellen()
        if n:
            log.info(f"ZynSimple: beim Beenden {n} wartende Zeitgeber abbestellt")
    except Exception as e:
        log.debug(f"ZynSimple: Zeitgeber abbestellen: {e}")


# Wohin die Notbremse schreibt, wo das Beenden hing (Datenordner, geht mit „Alle Meldungen senden“ mit) und die Zeile für
# den Dauertest („Mischpult hing beim Beenden – Notbremse …“ statt „ging selbst nach 7,3 s“)
NOTBREMSE_LOG = os.environ.get("ZS_NOTBREMSE_LOG", os.path.join(os.environ.get("ZS_DATEN", "/zynthian/zynthian-my-data/zynsimple"),
                                                                "beenden-haenger.log"))
STOPP_LOG = os.environ.get("ZS_STOPP_LOG", "/run/zynsimple-stopp.log")
# Beim Programmwechsel (EXIT_UI) wird die Notbremse gleich zu Beginn gespannt: auch das Sichern selbst darf hängen.
# Dauertest 8./9.12.2026: 5× in 5½ h „abgeschossen nach 13 s“, weil die Notbremse erst NACH dem Sichern gespannt wurde
# und der Stopp vorher aufgab. So lange darf das Sichern (letzter Stand + ZynSimple) höchstens dauern:
NOTBREMSE_SICHERN_S = float(os.environ.get("ZS_NOTBREMSE_SICHERN_S", "6.5"))
# Und so lange danach noch Zynthians eigener Abbau. Gesichert ist zu dem Zeitpunkt schon alles (extras.save_now +
# schreiber_warten(3.0) laufen davor), die Notbremse schützt nur noch vor Zynthians Abbau – und der kommt beim Wechsel
# oft gar nicht zurück (Dauertest 15./16.12.2026: removeStrip in der Mischer-C-Bibliothek, 3 von 6 Notbremsen). Früher
# galten 6,5 s fürs Ganze, dadurch war jeder zweite Wechsel ins DJ-Pult 3–7 s länger („vorige App beenden 7,3 s“).
# Der Weg über das echte exit() (Ausschalten, Neustart) behält seine 7,0 s, damit Zynthian dort sauber fertig wird.
NOTBREMSE_UI_S = float(os.environ.get("ZS_NOTBREMSE_S", "2.0"))


def _notbremse_protokoll(nach, pfad=None, stopp_log=None):
    """Vor dem harten Ende festhalten, WO das Beenden hing: Stapel aller Fäden nach beenden-haenger.log (nur das Ende
    bleibt, höchstens ~100 KB) und eine Zeile „… NOTBREMSE <s> <zeit> <wo>“ ins Stopp-Protokoll. → „wo“ (Hauptfaden)"""
    import sys
    import time
    import traceback
    wo = "?"
    zeilen = [f"{time.strftime('%Y-%m-%d %H:%M:%S')} NOTBREMSE nach {nach:.1f} s – Beenden hing (PID {os.getpid()})"]
    try:
        haupt = threading.main_thread().ident
        namen = {t.ident: t.name for t in threading.enumerate()}
        for ident, rahmen in sorted(sys._current_frames().items(), key=lambda x: x[0] != haupt):
            stapel = traceback.extract_stack(rahmen)[-25:]
            if ident == haupt and stapel:
                letzt = stapel[-1]
                wo = f"{os.path.basename(letzt.filename)}:{letzt.lineno} {letzt.name}"
            zeilen.append(f"  --- Faden {namen.get(ident, ident)}{' (Hauptfaden)' if ident == haupt else ''} ---")
            zeilen += ["    " + z.rstrip().replace("\n", "\n    ") for z in traceback.format_list(stapel)]
    except Exception as e:
        zeilen.append(f"  Stapel nicht lesbar: {e}")
    try:
        pfad = pfad or NOTBREMSE_LOG
        alt = b""
        try:
            with open(pfad, "rb") as f:
                alt = f.read()[-100_000:]
        except OSError:
            pass
        with open(pfad, "wb") as f:
            f.write(alt + ("\n".join(zeilen) + "\n\n").encode("utf-8", "replace"))
    except OSError:
        pass
    try:
        with open(stopp_log or STOPP_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} NOTBREMSE {nach:.2f} {time.time():.2f} {wo}\n")
    except OSError:
        pass
    return wo


# Wie lange der Hauptfaden in threading._shutdown stehen darf, bevor die Notbremse sofort zieht. Normal sind dort
# wenige Millisekunden (alle Nebenfäden sind Dämonen); hängt ein fremder Zeitgeber-Faden, kommt er nie zurück.
NEBENFADEN_GNADE_S = float(os.environ.get("ZS_NEBENFADEN_GNADE_S", "1.0"))


def _hauptfaden_wartet_auf_nebenfaeden():
    """True, wenn der Hauptfaden schon in threading._shutdown steht (Programm fertig, wartet nur auf Nebenfäden)."""
    import sys
    try:
        rahmen = sys._current_frames().get(threading.main_thread().ident)
        while rahmen is not None:
            if rahmen.f_code.co_name == "_shutdown" and rahmen.f_code.co_filename.endswith("threading.py"):
                return True
            rahmen = rahmen.f_back
    except Exception:
        pass
    return False


def _notbremse(code, nach=7.0):
    """Hängt das Beenden der Oberfläche (verklemmte Fäden, Ton-Server weg), endet der Prozess nach 7 s trotzdem –
    mit dem richtigen Rückgabewert, damit Zynthians Startskript weiß, was gemeint war (101 = beenden,
    102 = neu starten, 0 = ausschalten, 100 = Neustart). Ohne das wartete systemd bis zu 40 s und schoss dann ab.
    Vorher steht in beenden-haenger.log, wo es hing (siehe _notbremse_protokoll)."""
    if _NOTBREMSE["an"]:
        return
    _NOTBREMSE["an"] = True
    import threading
    import time
    _NOTBREMSE["ende"] = time.monotonic() + nach

    def los():
        nonlocal nach
        anfang = time.monotonic()
        seit = None
        while True:
            jetzt = time.monotonic()
            if jetzt >= _NOTBREMSE["ende"]:           # Frist kann unterwegs kürzer werden (siehe _notbremse_kuerzen)
                nach = _NOTBREMSE["ende"] - anfang
                break
            # Python ist schon fertig und wartet nur noch auf Nebenfäden (threading._shutdown)? Dann gibt es nichts mehr
            # zu sichern – nach kurzer Gnadenfrist sofort gehen statt die volle Notbremse abzuwarten. Dauertest
            # 12./13.12.2026: 3 von 7 Notbremsen hingen dort, weil ein Zynthian-Zeitgeber (on_title_timeout) aus seinem
            # Faden noch in Tk schreiben wollte, obwohl die Tk-Schleife schon beendet war – der wartet für immer.
            if _hauptfaden_wartet_auf_nebenfaeden():
                seit = seit or jetzt
                if jetzt - seit >= NEBENFADEN_GNADE_S:
                    nach = jetzt - anfang
                    break
            else:
                seit = None
            time.sleep(0.1)
        try:
            _klangerzeuger_abschiessen()              # sonst hält ein verwaister Synth den Dienst bis zu 18 s fest
        except Exception:
            pass
        try:
            wo = _notbremse_protokoll(nach)
            log.warning(f"ZynSimple: Beenden hing länger als {nach:.1f} s (in {wo}) – Prozess endet jetzt (Stand ist gesichert)")
        except Exception:
            pass
        os._exit(int(code) if isinstance(code, int) else 0)

    threading.Thread(target=los, daemon=True, name="zs-notbremse").start()


def _notbremse_kuerzen(rest):
    """Die schon gespannte Notbremse früher ziehen lassen: ab jetzt nur noch <rest> Sekunden (nie später als bisher).
    Beim Programmwechsel ist nach dem Sichern alles Wichtige geschrieben – ab da wartet die Bremse nur noch auf
    Zynthians eigenen Abbau, und der braucht keine 6,5 s mehr (Kommentar bei NOTBREMSE_UI_S)."""
    import time
    if not _NOTBREMSE["an"] or _NOTBREMSE["ende"] is None:
        return
    neu = time.monotonic() + max(0.0, float(rest))
    if neu < _NOTBREMSE["ende"]:
        _NOTBREMSE["ende"] = neu


# Wie lange Zynthian beim Beenden auf seine Klangerzeuger warten darf, bevor ZynSimple sie selbst beendet.
# Zynthian beendet sie nacheinander und wartet je bis zu 5 s (zynthian_engine_jalv.stop → communicate(timeout=5)):
# Dauertest 15./16.12.2026 – 9 Notbremsen, 6 davon hingen genau dort; ein Wechsel ins DJ-Pult dauerte so bis zu 25 s.
KLANGERZEUGER_GNADE_S = float(os.environ.get("ZS_KLANGERZEUGER_GNADE_S", os.environ.get("ZS_JALV_GNADE_S", "1.0")))


def _klangerzeuger_prozesse(zyngui):
    """Die noch laufenden Kindprozesse ALLER Klangerzeuger (jalv, fluidsynth, sfizz, Pianoteq …) – nur gelesen,
    an Zynthian wird nichts geändert."""
    procs = []
    for cm in (getattr(zyngui, "chain_manager", None), getattr(getattr(zyngui, "state_manager", None), "chain_manager", None)):
        try:
            for eng in list(getattr(cm, "zyngines", {}).values()):
                p = getattr(eng, "proc", None)
                if p is not None and _prozess_laeuft(p) and p not in procs:
                    procs.append(p)
        except Exception:
            pass
    return procs


def _prozess_laeuft(p):
    """Läuft dieser Kindprozess noch? (subprocess.Popen oder pexpect-Prozess, wie Zynthian beides benutzt)"""
    try:
        if hasattr(p, "poll"):
            return p.poll() is None
        if hasattr(p, "isalive"):
            return bool(p.isalive())
    except Exception:
        return False
    return False


def _prozess_beenden(p, hart=False):
    """TERM (oder KILL) an einen Kindprozess schicken – gleich welcher Art, Fehler sind egal."""
    try:
        if hart:
            try:
                p.kill()                            # subprocess.Popen
            except TypeError:
                p.kill(9)                           # pexpect: kill(sig)
        else:
            p.terminate()
    except Exception:
        pass


def _klangerzeuger_abraeumen(zyngui, gnade=None):
    """Nach kurzer Gnadenfrist alle noch laufenden Klangerzeuger-Prozesse gemeinsam beenden (TERM, dann KILL).
    Zynthians eigenes Beenden findet sie dann schon beendet und muss nicht je 5 s warten – und wird sein Abbau
    unterwegs abgeschnitten (Notbremse, weil removeStrip in der Mischer-C-Bibliothek hängt, Dauertest 15./16.12.2026),
    bleibt trotzdem kein verwaister Synth übrig, der JACK-Anschlüsse und die Tonkarte festhält.
    Läuft im eigenen Dämon-Faden, blockiert nichts."""
    gnade = KLANGERZEUGER_GNADE_S if gnade is None else gnade
    import threading
    import time

    def los():
        time.sleep(gnade)
        procs = _klangerzeuger_prozesse(zyngui)
        if not procs:
            return
        for p in procs:
            _prozess_beenden(p)
        ende = time.monotonic() + 0.4
        while time.monotonic() < ende and any(_prozess_laeuft(p) for p in procs):
            time.sleep(0.05)
        hart = [p for p in procs if _prozess_laeuft(p)]
        for p in hart:
            _prozess_beenden(p, hart=True)
        try:
            log.info(f"ZynSimple: beim Beenden {len(procs)} Klangerzeuger selbst beendet, {len(hart)} davon hart")
        except Exception:
            pass

    threading.Thread(target=los, daemon=True, name="zs-klang-ende").start()


def _klangerzeuger_abschiessen():
    """Unmittelbar vor dem harten Ende: Klangerzeuger, Klangkern und Gesangskern sofort beenden. Zieht die Notbremse schon beim
    Sichern (die Karte schreibt zu langsam), lief _klangerzeuger_abraeumen noch gar nicht: die Prozesse blieben im Dienst
    zurück, und der nächste Start wartete die vollen 25 s (Dauertest 22.–24.12.2026: 5× „vorige App beenden 25,1 s“)."""
    zyngui = _NOTBREMSE.get("zyngui")
    procs = _klangerzeuger_prozesse(zyngui)
    b = getattr(zyngui, "_zs_bridge", None)
    for name in ("klang", "gesang"):
        p = getattr(getattr(b, name, None), "kern", None)
        if p is not None and p not in procs and _prozess_laeuft(p):
            procs.append(p)
    for p in procs:
        _prozess_beenden(p, hart=True)
    return len(procs)


# Zeichen für dj/zynthian-stopp.sh: „die Bitte ist angekommen, es wird gesichert“. Fehlt es, hängt die Oberfläche schon vorher –
# dann lohnt das volle Warten nicht.
ANGENOMMEN = os.environ.get("ZS_ENDE_ANGENOMMEN", "/run/zynsimple-ende-angenommen")


def _hook_exit(zyngui, extras):
    """Vor dem Beenden/Herunterfahren noch einmal alles speichern – und dafür sorgen, dass das Beenden nie hängt."""
    orig = getattr(zyngui, "exit", None)
    if not callable(orig) or getattr(zyngui, "_zs_exit_hooked", False):
        return

    def exit_and_save(*args, **kwargs):
        _beenden_beginnt()                          # ab hier schreibt kein Titel-Zeitgeber mehr in Tk
        try:
            if not getattr(zyngui, "_zs_saved_on_exit", False):
                zyngui._zs_saved_on_exit = True
                extras.save_now("Beenden")
                from . import hintergrund               # geschrieben wird im Hintergrund – höchstens 3 s darauf warten
                if not hintergrund.schreiber_warten(3.0):
                    log.warning("ZynSimple: Speichern beim Beenden dauert länger als 3 s")
        except Exception as e:
            log.warning(f"ZynSimple: Speichern beim Beenden fehlgeschlagen ({e})")
        # eigene Hintergrund-Arbeit anhalten, dann erst die Notbremse scharf schalten (Speichern ist schon durch)
        try:
            g = getattr(getattr(zyngui, "_zs_bridge", None), "geraete", None)
            if g is not None:
                g.stop()
        except Exception as e:
            log.debug(f"ZynSimple: MIDI-Mithören beim Beenden: {e}")
        try:
            k = getattr(getattr(zyngui, "_zs_bridge", None), "klang", None)
            if k is not None:
                k.stoppen()                         # Klangkern sofort beenden (nicht erst nach 30 s ohne Lebenszeichen)
        except Exception as e:
            log.debug(f"ZynSimple: Klangteppich beim Beenden: {e}")
        try:
            gs = getattr(getattr(zyngui, "_zs_bridge", None), "gesang", None)
            if gs is not None:
                gs.stoppen()
        except Exception as e:
            log.debug(f"ZynSimple: Gesang beim Beenden: {e}")
        code = args[0] if args else kwargs.get("code", 0)
        _notbremse(code)
        if _NOTBREMSE["ui"]:
            # Programmwechsel: gesichert ist jetzt alles, es fehlt nur noch Zynthians eigener Abbau – dafür reichen
            # 2 s (siehe NOTBREMSE_UI_S). Das Ausschalten/Neustarten über das echte exit() behält seine 7,0 s.
            _notbremse_kuerzen(NOTBREMSE_UI_S)
        try:
            _klangerzeuger_abraeumen(zyngui)        # Zynthian wartet sonst je Klangerzeuger bis zu 5 s
        except Exception as e:
            log.debug(f"ZynSimple: Klangerzeuger beim Beenden: {e}")
        return orig(*args, **kwargs)

    def exit_ui(params=None):
        """EXIT_UI (damit beendet systemd die Oberfläche bei jedem Programmwechsel) ohne Zynthians „Exiting“-Bild:
        das nahm aus einem Nebenfaden die Bildschirm-Sperre und zeichnete – verklemmte sich das mit der Oberfläche,
        hing das Beenden. Hier nur: Stand sichern (wie das Original) und gehen. Die Notbremse ist ab hier gespannt:
        erst NOTBREMSE_SICHERN_S fürs Sichern, danach nur noch NOTBREMSE_UI_S für Zynthians Abbau."""
        _beenden_beginnt()                          # ab hier schreibt kein Titel-Zeitgeber mehr in Tk
        _NOTBREMSE["ui"] = True
        try:
            with open(ANGENOMMEN, "w") as f:
                f.write(str(os.getpid()))
        except OSError:
            pass
        _notbremse(101, nach=NOTBREMSE_SICHERN_S)
        try:
            zyngui.screens["admin"].last_state_action()
        except Exception as e:
            log.warning(f"ZynSimple: letzter Stand beim Beenden: {e}")
        zyngui.exit(101)

    _NOTBREMSE["zyngui"] = zyngui
    zyngui.exit = exit_and_save
    zyngui.cuia_exit_ui = exit_ui
    zyngui._zs_exit_hooked = True


def _info(zyngui, text):
    try:
        zyngui.show_info(text, 3000)
    except Exception:
        log.info(f"ZynSimple: {text}")


def _add_menu_entry(zyngui):
    """Eintrag „Mischpult“ ins Zynthian-Hauptmenü."""
    try:
        menu = zyngui.screens.get("main_menu")
        orig = getattr(menu, "get_config", None)
        if not callable(orig) or getattr(menu, "_zs_menu", False):
            return

        def open_simple(*args, **kwargs):
            zyngui.show_screen_reset(SCREEN_NAME)

        def get_config():
            config = list(orig() or [])
            entries = [{
                "title": "Misch-\npult",
                "icon": "mixer.png",
                "action": open_simple,
            }]
            try:
                from . import imres
                if imres.installed():
                    entries.append({
                        "title": "Barden\nBeats",
                        "icon": "playing.png",
                        "action": lambda *a, **k: __import__("threading").Thread(
                            target=imres.system, args=("imres",), daemon=True).start(),
                    })
            except Exception:
                pass
            entries.append({"title": "Bard\nHero", "icon": "midi_input.png",
                            "action": lambda *a, **k: start_spiel(zyngui)})

            def settings_page(*a, **k):
                zyngui.show_screen_reset(SCREEN_NAME)
                scr = zyngui.screens.get(SCREEN_NAME)
                if scr is not None:
                    scr.open_settings()

            entries.append({"title": "Einstellungen\n& Update", "icon": "settings.png", "action": settings_page})
            return entries + config

        menu.get_config = get_config
        menu._zs_menu = True
        log.info("ZynSimple: Eintrag im Hauptmenü angelegt")
    except Exception as e:
        log.warning(f"ZynSimple: Hauptmenü-Eintrag fehlgeschlagen: {e}")


def start_update(zyngui, *a, **k):
    """Update suchen und installieren – GitHub zuerst, sonst USB-Stick, mit Animation."""
    from . import auftritt as _au
    from . import updater as _up
    scr = zyngui.screens.get(SCREEN_NAME)
    if _au.an():
        # nie still: groß zeigen und ins Update-Protokoll (geht mit den Diagnose-Meldungen mit)
        _up.protokoll("Update nicht gestartet: Auftritts-Modus ist an")
        if scr is not None:
            zyngui.show_screen_reset(SCREEN_NAME)
            scr.show_update("Kein Update: Auftritts-Modus ist an", "Ausschalten: ⇄ Apps → 🎤 · Antippen zum Schließen",
                            error=True, abbrechbar=True)
        return
    from . import dauertest as _dt
    dt_zustand = _dt.zustand()
    if dt_zustand == "laeuft":
        # Während des Tests drückt er selbst wahllos Tasten – nie ein Update; aber nie still: sagen und protokollieren
        _dt.gesperrt("Update")
        _up.protokoll("Update nicht gestartet: Dauertest läuft (erst beenden)")
        if scr is not None and hasattr(scr, "_flash"):
            scr._flash("Dauertest läuft – erst beenden (BACK lange halten), dann updaten")
        return
    _up.protokoll("Update gewünscht")
    if dt_zustand == "raeumt_auf":
        # Der Test räumt gerade auf und beendet dabei womöglich auch das Mischpult: den Auftrag merken, damit das Update
        # nach dem Neustart des Mischpults von selbst weiterläuft (die Wache räumt den Auftrag nach 10 min weg)
        try:
            with open(START_AKTION, "w", encoding="utf-8") as f:
                f.write("zynsimple-update\n")
        except OSError:
            pass

    def show(text, sub="", done=False, error=False):
        if scr is not None:
            scr.show_update(text, sub, done, error)
        elif done or error:
            _info(zyngui, f"{text} {sub}")

    def run():
        from . import updater, web
        from . import fortschritt as fs
        fs.start("ZynSimple-Update", updater.UPDATE_SCHRITTE)
        try:
            if _dt.zustand() != "aus":
                show("Update wartet …", "wartet, bis der Dauertest aufgeräumt hat …")
            updater.dauertest_abwarten()
        except Exception as e:
            fs.fehler(f"{e}")
            updater.protokoll(f"Update abgebrochen: {e}")
            show("Update ging nicht", f"{e} · Antippen zum Schließen", error=True)
            return
        finally:
            try:
                os.remove(START_AKTION)
            except OSError:
                pass
        fs.schritt(0, "GitHub wird gefragt")
        show("Suche nach Updates …", "GitHub wird gefragt")
        st = updater.check(zyngui._zs_settings)
        updater.protokoll(f"gefragt: {st.get('kanal')} → online {st.get('latest') or '?'}, installiert {st.get('current')}"
                          + (f", Fehler: {st['error']}" if st.get("error") else "")
                          + (f", {st['gesperrt']} war zurückgenommen – neuer Versuch" if st.get("gesperrt") else ""))
        grund = ""
        # Von Hand gewählt: auch eine Version, die beim letzten Mal zurückgenommen wurde (der Rückfall schützt weiter)
        neu = st.get("latest") if (st.get("available") or st.get("gesperrt")) else None
        if neu:
            try:
                fs.teil(anteil=1.0, detail=f"Version {neu} gefunden (du hast {st.get('current')})"
                        + (" · ging zuletzt schief – neuer Versuch" if st.get("gesperrt") else ""))
                fs.STAND["titel"] = f"Update {st.get('current')} → {neu}"
                show(f"Update {neu} wird geladen …", "von GitHub · bitte nicht ausschalten")
                updater.install(zyngui._zs_settings)
                show(f"Update {neu} wird installiert …", "Die Oberfläche startet gleich neu")
                return
            except Exception as e:
                grund = str(e)
                log.warning(f"ZynSimple: GitHub-Update: {e}")
        try:
            local = web.find_local_update()
            if local:
                show("Update vom USB-Stick …", os.path.basename(local))
                web.install_local_update()
                show("Update wird installiert …", "Die Oberfläche startet gleich neu")
                return
            raise FileNotFoundError
        except Exception:
            if grund:
                updater.protokoll(f"Update abgebrochen: {grund}")
                fs.fehler(f"Update abgebrochen – nochmal versuchen ({grund})")
                show("Update abgebrochen – nochmal versuchen", f"{grund} · Antippen zum Schließen", error=True)
                return
            fs.ende()
            if st.get("error"):
                updater.protokoll(f"kein Update: {st['error']}")
                show("Kein Update gefunden", f"{st['error']} – und kein USB-Stick mit neuerer Version. Antippen zum Schließen.",
                     error=True)
            else:
                updater.protokoll(f"kein Update: {st.get('current')} ist aktuell ({st.get('kanal')})")
                show(f"ZynSimple {st.get('current')} ist aktuell", f"gefragt: {st.get('kanal') or '?'} · Antippen zum Schließen",
                     done=True)

    if scr is not None:
        zyngui.show_screen_reset(SCREEN_NAME)
    import threading
    threading.Thread(target=run, daemon=True).start()


START_WARTEN_S = float(os.environ.get("ZS_START_WARTEN_S", "90"))


def _start_abwarten_hintergrund(scr, text, name, nach=None):
    """Läuft im Start-Faden, nachdem ein anderes Programm angestoßen wurde: übernimmt es, endet diese Oberfläche und
    damit der Faden. Steht nach 90 s immer noch „… startet …“ da, hat es nicht geklappt – dann sagen, statt für immer
    stehen zu bleiben (bis 11.56 blieb „DJ-Pult startet …“ ohne Ende stehen, BACK und Antippen taten nichts)."""
    import time
    time.sleep(START_WARTEN_S if nach is None else nach)
    try:
        if scr is not None and getattr(scr, "mode", "") == "update" and getattr(scr, "upd", {}).get("text") == text:
            log.warning(f"ZynSimple: {name} hat nach dem Start nicht übernommen")
            scr.show_update(f"{name} ist nicht gestartet", "noch einmal versuchen · Antippen oder BACK schließt",
                            error=True)
    except Exception as e:
        log.debug(f"ZynSimple: Start abwarten: {e}")


def start_dj(zyngui, *a, **k):
    """DJ-Pult starten – beim ersten Mal wird Mixxx installiert (mit Anzeige)."""
    from . import dauertest as _dt
    if _dt.gesperrt("DJ-Pult starten"):
        return
    scr = zyngui.screens.get(SCREEN_NAME)

    def show(text, sub="", done=False, error=False):
        if scr is not None:
            scr.show_update(text, sub, done, error)
        else:
            _info(zyngui, f"{text} {sub}")

    def run():
        from . import dj
        if not dj.eingerichtet():
            show("DJ-Pult fehlt", "ZynSimple einmal neu installieren. Antippen zum Schließen.", error=True)
            return
        if not dj.mixxx_da():
            show("DJ-Pult wird eingerichtet …", "Mixxx wird einmalig installiert · braucht Internet · einige Minuten")
            ok, msg = dj.installieren()
            if not ok:
                show("Mixxx fehlt noch", f"{msg} Antippen zum Schließen.", error=True)
                return
        text = "DJ-Pult startet …"
        show(text, "Zurück: Mixxx beenden oder BACK 3 s halten → System-Menü")
        try:
            dj.system("dj")
        except Exception as e:
            show("DJ-Pult startet nicht", f"{e} · Antippen zum Schließen", error=True)
            return
        _start_abwarten_hintergrund(scr, text, "Das DJ-Pult")

    if scr is not None:
        # im Tk-Hauptthread umschalten (der Aufruf kann auch vom Handy-Webserver kommen)
        try:
            from zyngui import zynthian_gui_config
            zynthian_gui_config.top.after(0, lambda: zyngui.show_screen_reset(SCREEN_NAME))
        except Exception:
            pass
    import threading
    threading.Thread(target=run, daemon=True).start()


def start_spiel(zyngui, *a, wer="bardhero", **k):
    """Bard Hero oder die Tekk-Maschine starten – beim ersten Mal werden sie geladen und eingerichtet (mit Anzeige)."""
    from . import dauertest as _dt
    if _dt.gesperrt("anderes Programm starten"):
        return
    scr = zyngui.screens.get(SCREEN_NAME)
    from . import spiel as _sp
    name = _sp.APPS[wer]["name"]
    zurueck = ("im Spiel „Zum Mischpult“ oder BACK 3 s halten" if wer == "bardhero"
               else "in der Tekk-Maschine ⋯ → Mischpult")

    def show(text, sub="", done=False, error=False):
        if scr is not None:
            scr.show_update(text, sub, done, error)
        else:
            _info(zyngui, f"{text} {sub}")

    def run():
        from . import spiel
        if not spiel.eingerichtet(wer):
            show(f"{name} wird geladen …", "einmalig von GitHub · braucht Internet")
            ok, msg = spiel.app_laden(wer)
            if not ok:
                show(f"{name} ließ sich nicht laden", f"{msg} Antippen zum Schließen.", error=True)
                return
        if not spiel.bereit(wer):
            show(f"{name} wird eingerichtet …", "einmalig · braucht Internet · einige Minuten")
            ok, msg = spiel.installieren(wer)
            if not ok:
                show(f"{name} fehlt noch", f"{msg} Antippen zum Schließen.", error=True)
                return
        text = f"{name} startet …"
        show(text, "Zurück: " + zurueck)
        try:
            spiel.system("start", wer)
        except Exception as e:
            show(f"{name} startet nicht", f"{e} · Antippen zum Schließen", error=True)
            return
        _start_abwarten_hintergrund(scr, text, name)

    if scr is not None:
        try:
            from zyngui import zynthian_gui_config
            zynthian_gui_config.top.after(0, lambda: zyngui.show_screen_reset(SCREEN_NAME))
        except Exception:
            pass
    import threading
    threading.Thread(target=run, daemon=True).start()


def start_import(zyngui, *a, auswahl=None, **k):
    """Musik vom USB-Stick auf den Zynthian kopieren – mit Fortschritt auf dem Display.
    auswahl: Ordner/Titel aus dem Stick-Browser; ohne = jede Musikdatei auf dem Stick."""
    scr = zyngui.screens.get(SCREEN_NAME)

    def show(text, sub="", done=False, error=False):
        if scr is not None:
            scr.show_update(text, sub, done, error)

    def run():
        import time
        from . import dj
        from . import fortschritt as fs
        fs.start("Musik vom USB-Stick übernehmen", [("Stick prüfen", 5), ("Kopieren", 92), ("Fertig", 3)])
        fs.schritt(0, "Auswahl wird geprüft" if auswahl else "Musik auf dem Stick wird gesucht")
        show("Musik wird übernommen …", "deine Auswahl vom Stick" if auswahl else "alle Musik vom USB-Stick")
        try:
            dj.import_starten(auswahl)
        except Exception as e:
            fs.fehler(str(e))
            show("Import ging nicht", f"{e} Antippen zum Schließen.", error=True)
            return
        t0 = time.monotonic()
        while time.monotonic() - t0 < 4 * 3600:
            time.sleep(0.4)
            st = dj.import_stand()
            if st["phase"] == "fertig":
                extra = ""
                fs.fertig(st["text"] + " · der Stick kann raus")
                show("Musik übernommen", "Antippen zum Schließen." + extra, done=True)
                return
            if st["phase"] == "fehler":
                fs.fehler(st["text"])
                show("Import ging nicht", st["text"] + ". Antippen zum Schließen.", error=True)
                return
            if st.get("gesamt"):
                if fs.STAND.get("schritt", 0) < 1:
                    fs.schritt(1)
                fs.teil(bytes_=st.get("bytes", 0), total=st.get("gesamt_b") or None,
                        detail=f"{st['n']} von {st['gesamt']} Dateien",
                        zeile=("kopiere: " if st.get("kopiert") else "schon da: ") + st.get("datei", ""))

    if scr is not None:
        try:
            from zyngui import zynthian_gui_config
            zynthian_gui_config.top.after(0, lambda: zyngui.show_screen_reset(SCREEN_NAME))
        except Exception:
            pass
    import threading
    threading.Thread(target=run, daemon=True).start()


AUFGABEN = {
    "mixxx26": "Mixxx 2.6 mit Stems wird eingebaut",
    "stems-einrichten": "Stem-Werkzeug wird eingerichtet",
    "stems": "Stems vorbereiten",
}


def start_aufgabe(zyngui, art, starten=False):
    """Lange Hintergrund-Aufgabe anzeigen (und ggf. starten). Antippen schließt nur die Anzeige – die Aufgabe läuft weiter."""
    import threading
    import time
    from . import dj
    from . import fortschritt as fs
    scr = zyngui.screens.get(SCREEN_NAME)
    if starten:
        if art == "mixxx26":
            dj.mixxx26_starten()
        elif art == "stems-einrichten":
            dj.stems_einrichten()
    if scr is None:
        return

    def stand():
        if art == "mixxx26":
            return dj.mixxx26_stand()
        if art == "stems-einrichten":
            return dj.stems_install_stand()
        d = dj.stems_status()
        n = d.get("warteschlange", 0)
        st = {"schritte": [("Warten", 5), ("Trennen (Demucs)", 90), ("Stem-Datei", 5)], "schritt": 0, "teil": 0.0,
              "detail": "", "zeile": " · ".join(d.get("letzte", [])[:2]), "fertig": False, "fehler": d.get("fehler"),
              "titel": f"Stems vorbereiten · {n} in der Warteschlange" if n else "Stems vorbereiten"}
        if d.get("pause"):
            st["detail"] = "pausiert – " + (d.get("grund") or "das DJ-Pult läuft oder „Stems“ ist ausgeschaltet")
        elif d.get("aktuell"):
            pz = d.get("prozent", 0.0)
            st["schritt"], st["teil"] = (2, 0.5) if pz >= 99 else (1, pz / 100)
            eta = d.get("eta_s")
            st["detail"] = f"„{d['aktuell']}“" + (f" · noch ca. {eta // 60 + 1} min" if eta else "")
        elif not n:
            st["detail"] = "Nichts zu tun – Tracks in die Mixxx-Kiste „Stems vorbereiten“ ziehen"
            st["fertig"] = True
        return st

    def fuellen(s):
        if not fs.STAND.get("aktiv") or fs.STAND.get("aufgabe") != art:
            fs.start(s.get("titel") or AUFGABEN[art], s["schritte"])
            fs.STAND["aufgabe"] = art
            fs.STAND["hintergrund"] = True
        if s.get("titel"):
            fs.STAND["titel"] = s["titel"]
        if s.get("fehler"):
            fs.fehler(s["fehler"])
            return
        if s.get("fertig"):
            fs.fertig(s.get("detail", ""))
            return
        fs.STAND["fertig"] = False
        if s["schritt"] != fs.STAND.get("schritt"):
            fs.schritt(s["schritt"])
        fs.STAND["teil"] = s["teil"]
        fs.teil(detail=s.get("detail", ""), zeile=s.get("zeile", ""))

    def lauf():
        time.sleep(0.6 if starten else 0)
        while True:
            try:
                fuellen(stand())
            except Exception as e:
                log.debug(f"Aufgabe {art}: {e}")
            time.sleep(0.6)
            if scr.mode != "update" or fs.STAND.get("aufgabe") != art:
                return

    fs.start(AUFGABEN[art], [("Start", 1)])
    fs.STAND["aufgabe"] = art
    fs.STAND["hintergrund"] = True
    scr.show_update(AUFGABEN[art], "Antippen schließt die Anzeige – die Aufgabe läuft weiter")
    try:
        from zyngui import zynthian_gui_config
        zynthian_gui_config.top.after(0, lambda: zyngui.show_screen_reset(SCREEN_NAME))
    except Exception:
        pass
    threading.Thread(target=lauf, daemon=True).start()


def redirect(zyngui, screen, hmode=None):
    """Entscheidet, ob ein Startbildschirm-Aufruf auf die einfache Ansicht umgeleitet wird."""
    try:
        settings = getattr(zyngui, "_zs_settings", None)
        if not settings:
            return screen
        if SCREEN_NAME not in zyngui.screens:
            return screen
        if screen not in HOME_NAMES:
            return screen
        # Der klassische Zynthian-Mischer wird nie gebraucht: immer das Mischpult zeigen
        zyngui._zs_modus = "simple"
        return SCREEN_NAME
    except Exception:
        return screen
