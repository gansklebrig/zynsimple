# -*- coding: utf-8 -*-
"""
ZynSimple – Einstellungen: eine Liste, die Touchscreen und Handy gleich anzeigen.
Änderungen landen sofort in zynsimple.json und wirken, wo möglich, ohne Neustart.
"""

import logging
import socket
import threading
import time

from . import sicher

log = logging.getLogger("zynsimple")

# (Schlüssel, Titel, Art, Auswahl, Hinweis)
#  Art: "bool" = an/aus · "choice" = Liste von (Wert, Text)
SPEC = [
    ("splash", "Start-Logo", "bool", None, "die Gans beim Hochfahren zeigen"),
    ("idle_seconds", "Bühnenbild nach", "choice", [(0, "nie"), (20, "20 s"), (45, "45 s"), (90, "1½ min"), (180, "3 min")],
     "Animation, wenn eine Weile niemand etwas bedient"),
    ("bild_aus_min", "Bild aus nach", "choice", [(0, "nie"), (10, "10 min"), (30, "30 min"), (60, "1 h")],
     "nie = das Ruhebild bleibt für immer (Standard) · sonst schaltet der Zynthian nach so langer Ruhe Bild, Tastenlicht und Prozessor auf Sparflamme"),
    ("autosave", "Automatisch speichern", "bool", None, "alles bleibt nach dem Ausschalten erhalten"),
    ("haenger_neustart", "Hängt das Bild: neu starten", "bool", None,
     "steht die Oberfläche über 20 s, startet sie von selbst neu (höchstens 3× in 30 min) · Bericht in haenger.log"),
    ("haenger_auftritt_s", "Hänger im Auftritt: neu starten nach", "choice", [(60, "1 min"), (90, "1½ min"), (180, "3 min"), (0, "nie")],
     "im Auftritts-Modus erst so spät neu starten (der Neustart stoppt auch die Klangerzeuger) · vorher nur protokollieren"),
    ("strip_min_width", "Kanalbreite", "choice", [(110, "schmal"), (130, "normal"), (165, "breit")],
     "breiter = leichter zu treffen, weniger Kanäle pro Seite"),
    ("xy_spring", "XY-Feld federt zurück", "bool", None, "nach dem Loslassen zurück zum Startpunkt"),
    ("synth_midi_chan", "MIDI-Kanal neuer Synths", "choice", [(i, f"Kanal {i + 1}") for i in range(16)],
     "auf diesem Kanal hören neu angelegte Synths"),
    ("tonart", "Tonart der Band", "choice", None,
     "für Stimmgerät und DJ-Pult (passende Tracks) · z. B. Handpan-Grundton"),
    ("master_limiter", "Schutz vor Übersteuern", "bool", None, "Limiter am Hauptausgang · fängt laute Spitzen ab"),
    ("geraet_melden", "Neues Instrument melden", "bool", None,
     "Wird ein MIDI-Gerät eingesteckt, fragt das Mischpult, ob es dafür eine Spur anlegen soll"),
    ("dj_analyse", "Titel automatisch analysieren", "bool", None,
     "Tempo (BPM) und Tonart aller Titel im Hintergrund ermitteln – nur wenn Mixxx gerade aus ist"),
    ("dj_auto_rec", "Set automatisch aufnehmen", "bool", None, "jedes DJ-Set landet als Datei auf dem USB-Stick"),
    ("auftritt_schutz", "Auftritts-Modus schützt das Mischpult", "bool", None,
     "an: im Auftritts-Modus nur Fader, Mute, Szenen und Panik (früher „🔒 Sperre“) · aus: nur Updates gesperrt"),
    ("auftritt_auto_rec", "Auftritt automatisch aufnehmen", "bool", None,
     "nimmt ab dem Einschalten den ganzen Mix auf · ADMIN + REC 5 s halten beendet · danach auch auf den USB-Stick (Ordner „Auftritte“)"),
    ("dj_schutz", "Übersteuerungs-Schutz", "bool", None,
     "übersteuert der Ausgang, nimmt das DJ-Pult die Lautstärke selbst etwas zurück"),
    ("dj_lautstaerke", "DJ-Lautstärke (Zynthian-Ausgang)", "choice",
     [(40, "40 %"), (60, "60 %"), (80, "80 %"), (100, "100 %"), (125, "125 %"), (150, "150 %")],
     "Startwert · im DJ-Pult: Regler 2 · der MASTER-Regler am DDJ regelt nur die Buchsen am DDJ"),
    ("takt", "Wer gibt den Takt vor?", "choice",
     [("senden", "Zynthian führt"), ("folgen", "TR-8S führt"), ("aus", "aus")],
     "Zynthian führt: TR-8S läuft mit · TR-8S führt: Zynthian, Looper und Mixxx folgen ihr (MIDI-Clock, USB/DIN)"),
    ("boot_gans", "Gans beim Start", "bool", None, "beim Hochfahren die Gans zeigen statt des Zynthian-Bildes"),
    ("boot_animation", "Gans auch als Lade-Animation", "bool", None,
     "statt des drehenden Zynthian-Logos ganz am Anfang · baut einmal die Startdateien neu (~1 Min., nicht ausschalten)"),
    ("ton_anzeige", "Ton-Anzeige", "choice",
     [("keytar", "nur Keytar"), ("alle", "alle MIDI-Geräte"), ("aus", "aus")],
     "zeigt groß, welcher Ton gerade gespielt wird · grün = passt zur Tonart, rot = nicht"),
    ("bsp_drums", "BeatStep-Drums im Zynthian", "bool", None,
     "an: die Drum-Spur (Kanal 10) spielt ein Drumkit im Zynthian · aus: Drums macht die TR-8S"),
    ("start_modus", "Nach dem Einschalten", "choice",
     [("letztes", "zuletzt offenes Programm"), ("zynthian", "Mischpult"), ("imres", "Barden Beats"), ("bardhero", "Bard Hero"), ("tekk", "Tekk-Maschine")],
     "womit der Zynthian startet · Notausgang: in jeder App BACK 10 s halten = zurück ins Mischpult"),
    ("mix_ansicht", "Mischpult: Ansicht", "choice", [("start", "Startseite mit Funktionen"), ("spuren", "alle Spuren")],
     "Startseite: kleiner Mischer + Klangteppich, Szenen, Aufnehmen, Live-Effekte · MIXER schaltet um"),
    ("delay_im_takt", "Neue Delays im Takt", "choice",
     [("1/8.", "1/8 punktiert"), ("1/4", "1/4"), ("1/8", "1/8"), ("1/4.", "1/4 punktiert"), ("1/16", "1/16"), ("", "aus – frei")],
     "ein neu eingesetztes Delay/Echo richtet seine Zeit nach dem Tempo (MIDI-Clock der TR-8S, sonst Zynthian-Tempo) · "
     "je Effekt umstellbar unter Effekte"),
    ("klang_aufbau", "Klangteppich: Aufbau", "choice",
     [("a", "A · Klar & ruhig"), ("b", "B · Signalweg"), ("c", "C · Übersicht zuerst")],
     "drei Varianten zum Ausprobieren · A: Kacheln mit Richtungen · B: Eingang → Klang → Bewegung → Ausgang · "
     "C: vier erklärte Karten"),
    ("dj_ansicht", "DJ-Pult: Ansicht", "choice", [("pult", "Pult – große Decks"), ("liste", "Liste – schmale Decks, mehr Titel")],
     "beide mit Höhen/Mitten/Tiefen/Filter links (A) und rechts (B) · umschalten auch im DJ-Pult: ☰ → Ansicht"),
    ("dj_handpan_fx", "Handpan-Eingang im DJ-Pult", "bool", None,
     "an: Zynthian-Eingänge 1+2 laufen mit in den Mix, mit Handpan-Reglern · aus: spart Rechenzeit, keine Handpan-Regler"),
    ("update_check", "Updates selbst suchen", "bool", None, "beim Start und alle 6 Stunden · braucht Internet"),
    ("aufraeumen_auto", "Nach Updates aufräumen", "bool", None,
     "alte Installationsdateien kommen nach jedem Update von selbst weg (ZIPs installierter und überholter Versionen, "
     "abgebrochene Downloads, Entpack-Reste, Paket-Zwischenspeicher) · es bleiben die laufende und die vorige Fassung "
     "(„Vorherige Version“ geht weiter) · gilt für alle Programme"),
    ("update_kanal", "Update-Kanal", "choice", [("stabil", "Stabil"), ("test", "Test")],
     "Stabil = nur geprüfte Versionen · Test = immer das Neueste (kann Fehler haben)"),
]


def _choices(key, choices):
    if key == "tonart":
        from .helfer import TONARTEN
        return TONARTEN
    return choices


def _config_file():
    from . import CONFIG_FILE
    return CONFIG_FILE


# Einstellungen, die NICHT in zynsimple.json liegen, sondern einmal für alle Programme in zyngemeinsam
GEMEINSAME = {"aufraeumen_auto": "auto_aufraeumen"}


def _zg_update():
    try:
        from . import zg
        return zg.modul("update", 2)
    except Exception:
        return None


def aufraeumen_hinweis():
    """„zuletzt aufgeräumt: … · X MB frei geworden“ – oder "" """
    m = _zg_update()
    if m is None or not hasattr(m, "aufraeum_bericht"):
        return ""
    try:
        b = m.aufraeum_bericht()
        if not b.get("zeit"):
            return ""
        return (f" · zuletzt aufgeräumt: {time.strftime('%d.%m. %H:%M', time.localtime(b['zeit']))}"
                f"{', ' + b['programm'] if b.get('programm') else ''}, {b.get('frei', 0) / 1e6:.0f} MB frei geworden")
    except Exception:
        return ""


def gemeinsam_lesen(key, vorgabe=None):
    """Wert einer gemeinsamen Einstellung (zyngemeinsam) – ohne Bibliothek die Vorgabe."""
    m = _zg_update()
    if key == "aufraeumen_auto":
        if m is None or not hasattr(m, "auto_aufraeumen_an"):
            return True if vorgabe is None else vorgabe
        try:
            return bool(m.auto_aufraeumen_an())
        except Exception:
            return True
    return vorgabe


def gemeinsam_schreiben(key, wert):
    """Gemeinsame Einstellung speichern (Datei mit Sperre) – nur aus einem Hintergrund-Faden aufrufen."""
    m = _zg_update()
    if key == "aufraeumen_auto" and m is not None and hasattr(m, "auto_aufraeumen_setzen"):
        m.auto_aufraeumen_setzen(bool(wert))


def items(settings):
    out = []
    for key, title, kind, choices, hint in SPEC:
        choices = _choices(key, choices)
        v = gemeinsam_lesen(key, settings.get(key)) if key in GEMEINSAME else settings.get(key)
        if key == "aufraeumen_auto":
            hint += aufraeumen_hinweis()
        if kind == "bool":
            text = "an" if v else "aus"
        else:
            text = next((t for val, t in choices if val == v), str(v))
        out.append({"key": key, "title": title, "kind": kind, "value": v, "text": text, "hint": hint,
                    "choices": [{"v": val, "t": t} for val, t in choices] if choices else None})
    return out


# Einstellungen ohne feste Auswahl (Gerätenamen, Kanäle, Zuordnungen). Bis 11.10 fehlten sie hier: die Zuordnung
# „Handpan = dieses Gerät“ aus Anlernen und MIDI-Weg scheiterte mit „Unbekannte Einstellung“ und ging verloren.
FREIE = {"handpan_geraet", "handpan_kanal", "keytar_geraet", "keytar_kanal", "thru_ziel", "thru_kanal_ein",
         "thru_kanal_aus", "anschluss_typ"}


def save(settings, changes):
    """Übernimmt Änderungen in die laufenden Einstellungen (sofort) und in zynsimple.json (im Hintergrund, atomar,
    mit .bak und Sperre über dj/sicher_schreiben.py – wartet nie im Tk-Faden)."""
    spec = {k: (kind, _choices(k, choices)) for k, _, kind, choices, _ in SPEC}
    werte = {}
    for key, val in changes.items():
        if key not in spec:
            if key in FREIE:                     # Zuordnungen (Gerätename, Kanal, Typen): kein fester Wertebereich
                werte[key] = val
                continue
            raise ValueError(f"Unbekannte Einstellung {key}")
        kind, choices = spec[key]
        if kind == "bool":
            val = bool(val)
        else:
            vals = [c[0] for c in choices]
            match = next((c for c in vals if str(c) == str(val)), None)
            if match is None:
                raise ValueError(f"Ungültiger Wert für {key}")
            val = match
        werte[key] = val
        if key == "start_modus":
            werte["start_modus_v2"] = True       # bewusst gewählt – nicht mehr auf „zuletzt offen“ umstellen
    for key, val in werte.items():
        if key != "start_modus_v2":
            settings[key] = val
    # gemeinsame Einstellungen (gelten für alle Programme) gehen in die Bibliothek, nicht in zynsimple.json –
    # das Schreiben läuft mit Sperre und darf darum nie im Oberflächen-Faden passieren
    gemeinsam = {k: v for k, v in werte.items() if k in GEMEINSAME}
    if gemeinsam:
        from . import hintergrund
        hintergrund.ausfuehren(lambda: [gemeinsam_schreiben(k, v) for k, v in gemeinsam.items()] and None,
                               lambda ok, w: None, name="zs-gemeinsam")
    _vormerken({k: v for k, v in werte.items() if k not in GEMEINSAME})
    log.info(f"ZynSimple: Einstellungen geändert: {changes}")


def save_intern(settings, key, value):
    """Interne Merker (nicht in der Liste), z. B. ob die Hilfe schon gezeigt wurde."""
    settings[key] = value
    _vormerken({key: value})


# Noch nicht geschriebene Änderungen (Schlüssel → Wert). Der Schreib-Faden (hintergrund.schreiben) nimmt immer alle auf
# einmal – so gewinnt je Schlüssel der neueste Wert, egal wie schnell hintereinander geändert wird.
_offen = {}
_offen_sperre = threading.Lock()


def _vormerken(werte):
    path = _config_file()
    with _offen_sperre:
        _offen.update(werte)
    from . import hintergrund
    hintergrund.schreiben(path, lambda: _offenes_schreiben(path))


def _offenes_schreiben(path):  # hintergrund (läuft im Schreib-Faden)
    with _offen_sperre:
        werte = dict(_offen)
        _offen.clear()
    if not werte:
        return

    def einfuegen(gespeichert):
        if not isinstance(gespeichert, dict):
            gespeichert = {}
        gespeichert.update(werte)
        return gespeichert
    try:
        # kaputte zynsimple.json → letzte gute .bak als Grundlage (nie mit {} überschreiben, was noch zu retten ist)
        sicher.json_aendern(path, einfuegen, vorgabe=dict, zeitgrenze=3.0, einrueckung=2)
    except Exception:
        with _offen_sperre:                      # beim nächsten Mal nochmal versuchen (Neueres gewinnt)
            for k, v in werte.items():
                _offen.setdefault(k, v)
        raise


def choices_of(key):
    for k, _, kind, choices, _ in SPEC:
        if k == key:
            return _choices(k, choices) or []
    return []


def cycle(settings, key):
    """Nächster Wert (für den Touchscreen: antippen = weiterschalten)."""
    for k, _, kind, choices, _ in SPEC:
        choices = _choices(k, choices)
        if k == key:
            if kind == "bool":
                return not settings.get(key)
            vals = [c[0] for c in choices]
            cur = settings.get(key)
            i = vals.index(cur) if cur in vals else -1
            return vals[(i + 1) % len(vals)]
    raise ValueError(key)


def apply_live(bridge, key):
    """Was sofort wirken kann, sofort wirken lassen."""
    s = bridge.settings
    try:
        if key == "bild_aus_min":
            from . import bild_an
            bild_an.anwenden(getattr(bridge, "zyngui", None), s)
        if key == "autosave" and bridge.extras:
            bridge.extras.autosave_info["enabled"] = bool(s.get("autosave"))
        if key in ("boot_gans", "boot_animation"):
            from . import bootbild, HOME_DIR
            import os as _os
            bootbild.im_hintergrund(s, _os.path.join(HOME_DIR, ".bootbild.json"))
        if key == "ton_anzeige" and s.get("ton_anzeige") != "aus" and getattr(bridge, "geraete", None):
            bridge.geraete.start()
        if key == "takt":                   # dieselbe Takt-Quelle für alle Programme: in den MIDI-Weg übernehmen
            try:
                from . import zg
                mw = zg.modul("midiweg", 2)
                if mw is not None:
                    import threading
                    modus = {"senden": "app", "folgen": "extern", "aus": "aus"}.get(s.get("takt"))
                    threading.Thread(target=lambda: mw.takt_setzen(modus), name="zs-takt-midiweg", daemon=True).start()
            except Exception:
                pass
            from . import takt
            if s.get("takt") == "aus":
                takt.aufraeumen(s)
            else:
                takt.anwenden(s)
        if key == "master_limiter":
            import threading
            from . import helfer

            def run():
                try:
                    log.info("ZynSimple: " + helfer.limiter_setzen(bridge, bool(s.get("master_limiter"))))
                except Exception as e:
                    log.warning(f"ZynSimple: Limiter: {e}")
            threading.Thread(target=run, daemon=True).start()
    except Exception as e:
        log.debug(f"Einstellung {key}: {e}")


def address(settings):
    ip = None
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.connect(("10.255.255.255", 1))
        ip = sk.getsockname()[0]
        sk.close()
    except Exception:
        pass
    try:                                    # steckt ein Netzwerkkabel: die LAN-Adresse zeigen (dj/lan.py, liest nur /sys)
        from . import dj
        import threading
        if threading.current_thread() is threading.main_thread():
            # Tk-Faden: nie auf das erste Laden des Moduls warten (13.12.2026: 10,8 s Hänger bei „⇄ Apps“) – ist es
            # noch nicht da, gilt dieses eine Mal die Adresse ohne LAN-Vorrang, geladen wird im Hintergrund.
            lan = dj._dj_modul_wenn_da("lan")
        else:
            lan = dj._dj_modul("lan")
        if lan is not None:
            ip = lan.bevorzugte_ip(ip)
    except Exception:
        pass
    port = settings.get("web_port", 8090)
    return {"ip": ip, "url": f"http://{ip}:{port}" if ip else None, "name": f"http://{socket.gethostname()}.local:{port}",
            "pin": bool(settings.get("pin"))}
