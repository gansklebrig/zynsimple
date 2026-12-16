# -*- coding: utf-8 -*-
"""
ZynSimple – Einstellungs-Seiten und Update

Reiter und Zeilen der Einstellungen (SET_PAGES), Aktionen (_set_action, auch Update, Rückfall, Auftritt …),
Auswahl-Liste (_draw_picker) und Antippen; Langes läuft über _hinten im Hintergrund.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt EinstellungenBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import math
import threading
import time

from . import hintergrund
from .zeichen import P


class EinstellungenBaustein:
    """Einstellungs-Seiten und Update."""

    def _hinten(self, fn):
        """fn im Hintergrund; ihr Satz (oder der Fehler) erscheint danach als Meldung – im Tk-Faden."""
        def fertig(ok, wert):
            if wert is not None:
                self._flash(str(wert))
            if self.mode == "settings":
                self.draw_settings()
        hintergrund.ausfuehren(fn, fertig, name="zs-aktion")

    # ------------------------------------------------------------------
    # Einstellungen & Update
    # ------------------------------------------------------------------

    def _gemeinsam_speichern(self, **werte):
        """MIDI-Kanal-Einstellungen gelten für alle Apps: in die gemeinsame Datei (zyngemeinsam.kanaele) – im Hintergrund."""
        from . import zg
        kg = zg.modul("kanaele")
        if kg is not None:
            hintergrund.ausfuehren(lambda: kg.speichern(**werte) and None, lambda ok, w: None, name="zs-kanaele")

    def open_settings(self):
        self.mode = "settings"
        self.set_pick = None
        self.edit_tick = 0
        self.set_armed = {}
        try:
            from . import settings as st
            self.set_addr = st.address(self.settings)
        except Exception:
            self.set_addr = {}
        self.draw_settings()

    def tick_settings(self):
        try:
            from . import updater
            sig = repr(updater.status) + f"|{hintergrund.stand_nr()}|{self._wlan_nr()}|{self._bt_nr()}"     # neue Messwerte aus dem Hintergrund
        except Exception:
            sig = None
        if sig != getattr(self, "set_sig", None):
            self.draw_settings()

    # Aufbau der Einstellungen: Reiter → Zeilen. ("set", Schlüssel, Symbol) oder ("act", Aktion, Symbol)
    SET_PAGES = [
        ("buehne", "Spielen", [("act", "s_auftritt", "🎤"), ("act", "s_buehnencheck", "✓"), ("set", "tonart", "♯"), ("act", "s_takt", "⏱"), ("set", "delay_im_takt", "🔁"), ("set", "start_modus", "⏻"),
                               ("set", "auftritt_auto_rec", "●"), ("act", "s_gig_merken", "✓"), ("act", "s_gig_laden", "↺"), ("act", "s_tasten", "⌨"), ("act", "s_hotkeys", "⌨")]),
        ("auftritt", "Auftritt", [("act", "s_auftritt", "🎤"), ("act", "s_buehnencheck", "✓"), ("set", "auftritt_schutz", "🔒"), ("act", "s_a_strom", "⚡"), ("act", "s_a_waerme", "♨"), ("act", "s_a_platz", "💾"),
                                  ("act", "s_a_ton", "♪"), ("act", "s_a_geraete", "🎹"), ("act", "s_a_wachhund", "↻")]),
        ("geraete", "Geräte", [("act", "s_anschluesse", "⇄"), ("act", "s_midiweg", "⇄"), ("set", "geraet_melden", "🎹"), ("act", "s_keytar", "🎸"), ("act", "s_handpan", "◎"), ("act", "s_thru", "⇢"), ("act", "s_dinthru", "⇄"), ("act", "s_thruk_ein", "⇥"), ("act", "s_thruk_aus", "↦"), ("act", "s_verteiler", "⇶"), ("act", "s_bsp", "🎛"),
                               ("set", "bsp_drums", "🥁"), ("set", "ton_anzeige", "♪")]),
        ("dj", "DJ-Pult", [("act", "s_dj", "♪"), ("set", "dj_lautstaerke", "🔊"), ("set", "dj_schutz", "▣"), ("act", "s_djimport", "⇩"),
                           ("set", "dj_analyse", "♯"), ("set", "dj_auto_rec", "●"), ("act", "s_djhandy", "⌕")]),
        ("anzeige", "Anzeige", [("set", "idle_seconds", "◐"), ("set", "bild_aus_min", "☀"), ("act", "s_theme", "◑"), ("set", "splash", "✦"),
                                ("set", "boot_gans", "🪿"), ("set", "mix_ansicht", "▦"), ("set", "klang_aufbau", "≈")]),
        ("system", "System", [("act", "s_wlan", "📶"), ("act", "s_bluetooth", "🎧"), ("act", "s_imres", "♫"), ("act", "s_bardhero", "🎸"), ("set", "update_kanal", "⟳"), ("set", "aufraeumen_auto", "🧹"), ("act", "s_vorher", "↶"), ("act", "s_sichern", "⇩"),
                              ("act", "s_zurueck", "⇧"), ("act", "s_handy", "▤"), ("act", "s_strom", "⚡"), ("act", "s_dauertest", "∞")]),
        ("mehr", "Erweitert", [("set", "autosave", "↺"), ("act", "s_save", "✓"), ("set", "haenger_neustart", "⟲"), ("set", "haenger_auftritt_s", "🎤"), ("set", "master_limiter", "▣"),
                               ("set", "xy_spring", "✥"), ("set", "synth_midi_chan", "♪"), ("set", "strip_min_width", "▥"),
                               ("set", "boot_animation", "✺"), ("set", "update_check", "⟳"),
                               ("set", "dj_ansicht", "▦"), ("set", "dj_handpan_fx", "◎"), ("act", "s_djordner", "▤"), ("act", "s_mixxx26", "◆"),
                               ("act", "s_stems", "≋"), 
                               ("act", "s_admin", "⚙")]),
    ]

    def _set_action(self, art, now):
        """Titel, Erklärung, Knopf-Text (None = nur Info) und ob die Zeile sichtbar ist."""
        if art == "s_theme":
            try:
                from . import theme
                active = theme.status().get("active")
            except Exception:
                active = False
            armed = self.set_armed.get("theme", 0) > now
            return ("Farbschema „Glut“", "warme Farben für die ganze Zynthian-Oberfläche · sie startet dafür neu",
                    "Wirklich?" if armed else ("Ausschalten" if active else "Einschalten"), True, armed)
        if art == "s_save":
            armed = self.set_armed.get("save", 0) > now
            return ("Jetzt speichern", "Mischer, Effekte und Spuren sofort sichern",
                    "✓ Gesichert" if armed else "Speichern", True, False)
        if art == "s_dj":
            return ("DJ-Pult", "Mixxx im Vollbild mit dem DDJ · beim ersten Mal wird Mixxx "
                    "installiert (einige Minuten)", "Starten", getattr(self, "dj_installed", False), False)
        if art == "s_bardhero":
            return ("Bard Hero", "Rhythmusspiel: Melodie mit der Keytar, die Band spielt den Rest · auch am Beamer · "
                    "beim ersten Mal von GitHub geladen und eingerichtet · eigene Updates im Spiel", "Starten", True, False)
        if art == "s_imres":
            return ("Barden Beats", "Bühne & Klangwelten im Vollbild · zurück: BACK 3 s → System-Menü", "Starten",
                    getattr(self, "imres_installed", False), False)
        if art == "s_wlan":
            return ("WLAN", self._wlan_kurz() + " · Netz wechseln, Passwort – der Ton läuft weiter", "Öffnen", True, False)
        if art == "s_bluetooth":
            return ("Bluetooth", self._bt_kurz() + " · Musik zusätzlich an Lautsprecher/Anlage – der Ton läuft weiter",
                    "Öffnen", True, False)
        if art == "s_handy":
            a = getattr(self, "set_addr", {}) or {}
            url = (a.get("url") or a.get("name") or "–") + ("  · mit PIN" if a.get("pin") else "")
            return ("Am Handy bedienen", f"im Browser öffnen:  {url}", None, True, False)
        if art == "s_admin":
            return ("Zynthian-Admin", "WLAN, Audio, Neustart, Ausschalten", "Öffnen", True, False)
        if art == "s_sichern":
            return ("Sicherung auf USB-Stick", "alle Einstellungen, Szenen und der Mischer als eine Datei",
                    "Sichern", True, False)
        if art == "s_zurueck":
            armed = self.set_armed.get("zurueck", 0) > now
            return ("Sicherung einspielen", "holt die neueste Sicherung vom USB-Stick zurück · startet neu",
                    "Wirklich?" if armed else "Einspielen", True, armed)
        if art in ("s_mixxx26", "s_stems"):
            try:
                from . import dj
                if not dj.eingerichtet():
                    return ("", "", None, False, False)
                if art == "s_mixxx26":
                    if dj.mixxx26_da():
                        return ("Mixxx 2.6 mit Stems", "eingebaut · bei Stem-Tracks schalten F1–F4 Drums, Bass, Melodie, Vocals",
                                None, True, False)
                    st = dj.mixxx26_stand()
                    if st["laeuft"]:
                        g = [w for _, w in st["schritte"]]
                        p = 100 * (sum(g[:st["schritt"]]) + g[st["schritt"]] * st["teil"]) / sum(g)
                        return ("Mixxx 2.6 wird eingebaut", f"{int(p)} % · {st['schritte'][st['schritt']][0]} · {st['detail']}",
                                "Anzeigen", True, False)
                    return ("Mixxx 2.6 mit Stems (Beta)", "fertiges Paket laden · wenige Minuten · Internet, 1 GB frei"
                            + (f" · letzter Versuch: {st['fehler']}" + (f" ({st['grund']})" if st.get("grund") else "") if st.get("fehler") else ""), "Einbauen", True, False)
                if not dj.stems_bereit():
                    st = dj.stems_install_stand()
                    if st["laeuft"]:
                        return ("Stem-Werkzeug wird eingerichtet", st["detail"] or "läuft …", "Anzeigen", True, False)
                    return ("Stems vorbereiten", "KI-Werkzeug einrichten (≈ 1 GB, Internet) – trennt Drums, Bass, Melodie, Vocals",
                            "Einrichten", True, False)
                d = dj.stems_status_gepuffert()          # systemctl im Hintergrund – das Bild wartet nie
                an = self.settings.get("dj_stems", True)
                if not an:
                    text = "ausgeschaltet"
                elif d.get("pause"):
                    text = "pausiert" + (f" – {d['grund']}" if d.get("grund") else ", solange das DJ-Pult läuft")
                elif d.get("aktuell"):
                    text = f"{int(d.get('prozent', 0))} % „{d['aktuell']}“ · {d.get('warteschlange', 1)} in der Warteschlange"
                else:
                    text = "nichts zu tun · Tracks in die Kiste „Stems vorbereiten“ ziehen"
                return ("Stems vorbereiten", text, "Anzeigen" if (an and d.get("aktuell")) else ("Pause" if an else "Weiter"),
                        True, False)
            except Exception as e:
                return ("Stems", str(e), None, True, False)
        if art == "s_hotkeys":
            try:
                from . import dj
                km = dj.kombis_modul()
                n = sum(len(km.laden(p_)) for p_ in km.PROGRAMME)
            except Exception:
                n = 0
            return ("Hotkeys", "eigene Tasten-Kombinationen für alle Programme: Funktion wählen, Tasten drücken – "
                    "bis zu 3 zusammen, auch Tasten + Drehregler" + (f" · {n} belegt" if n else ""), "Öffnen", True, False)
        if art == "s_tasten":
            try:
                from . import dj
                tb = dj.tasten_modul()
                n = sum(1 for m in tb.TASTEN for r in tb.liste(m) if r["geaendert"])
            except Exception:
                n = 0
            return ("Tasten belegen", "alle Tasten von Mischer, DJ-Pult und Barden Beats · jede Funktion auf jede Taste"
                    + (f" · {n} umbelegt" if n else ""), "Öffnen", True, False)
        if art == "s_handpan":
            g_, k_ = self.settings.get("handpan_geraet"), self.settings.get("handpan_kanal")
            if g_:
                return ("Handpan (MIDI)", f"„{g_}“, " + ("jeder Kanal" if k_ is None else f"Kanal {int(k_) + 1}") +
                        " · ein Synth spielt mit · neu: Ton spielen",
                        "Neu anlernen", True, False)
            return ("Handpan (MIDI) anlernen", "z. B. Neotone · einen Ton spielen – danach spielt ein Synth mit",
                    "Anlernen", True, False)
        if art == "s_thru":
            z = self.settings.get("thru_ziel") or ""
            return ("Handpan-Töne weitergeben an", (f"„{z}“" if z else "aus") +
                    " · z. B. an den Streichfett (MIDI-Ausgang) · tippen = nächstes Gerät", "Wechseln", True, False)
        if art == "s_verteiler":
            from . import zg
            kg, m = zg.modul("kanaele"), zg.modul("midi")
            if kg is None or m is None:
                return ("Gemeinsamer MIDI-Verteiler", "gemeinsame Bibliothek fehlt – bisheriger Weg", None, True, False)
            an = bool(kg.laden().get("midi_verteiler"))
            armed = self.set_armed.get("verteiler", 0) > now
            rf = m.rueckfall_aktiv()
            if an:
                st = m.stand_lesen()
                text = ("RÜCKFALL: lief nicht, bisheriger Weg ist an · " if rf else "") + \
                    (f"DIN: {st.get('din')} · {len(st.get('apps', []))} Programme angemeldet" if st else "startet …")
                return ("Gemeinsamer MIDI-Verteiler ist AN", text + " · aus = bisheriger Weg",
                        "Sicher? Nochmal" if armed else "Ausschalten", True, False)
            return ("Gemeinsamer MIDI-Verteiler", "aus (bisheriger Weg) · an: EIN Dienst liest die DIN-Buchse für alle Programme, "
                    "Thru inklusive · fällt er aus, geht es von selbst zurück", "Sicher? Nochmal" if armed else "Einschalten", True, False)
        if art in ("s_thruk_ein", "s_thruk_aus"):
            k = int(self.settings.get("thru_kanal_ein" if art == "s_thruk_ein" else "thru_kanal_aus", 0) or 0)
            if art == "s_thruk_ein":
                return ("MIDI-Thru: Kanal rein", ("alle Kanäle" if not k else f"nur Kanal {k}") + " werden weitergegeben · antippen = nächster",
                        "▸", True, False)
            return ("MIDI-Thru: Kanal raus", ("wie gekommen" if not k else f"alles auf Kanal {k}") +
                    " · z. B. Handpan Kanal 1 → Streichfett Kanal 5 · antippen = nächster", "▸", True, False)
        if art == "s_dinthru":
            an = self.settings.get("din_thru", True)
            eigen = bool(self.settings.get("thru_ziel") and self.settings.get("handpan_geraet"))
            return ("MIDI-Thru an der DIN-Buchse", ("an" if an else "aus") + " · was am DIN-Eingang ankommt (Handpan, Keytar), geht an den DIN-Ausgang"
                    + (" · gerade gilt „Handpan-Töne weitergeben“" if an and eigen else "") + "",
                    "Aus" if an else "An", True, False)
        if art == "s_keytar":
            g_, k_ = self.settings.get("keytar_geraet"), self.settings.get("keytar_kanal")
            if g_:
                return ("Keytar", f"„{g_}“, " + ("jeder Kanal" if k_ is None else f"MIDI-Kanal {int(k_) + 1}") +
                        " · neu anlernen: Taste drücken",
                        "Neu anlernen", True, False)
            return ("Keytar anlernen", "MIDI-Kabel an den DIN-Eingang · eine Taste drücken – Kanal wird erkannt",
                    "Anlernen", True, False)
        if art == "s_vorher":
            from . import updater
            v = updater.vorher_version()
            armed = self.set_armed.get("vorher", 0) > now
            if not v:
                return ("Vorherige Version", "gibt es erst nach dem nächsten Update", None, True, False)
            return ("Vorherige Version wiederherstellen", f"zurück zu Version {v} – falls ein Update etwas verschlechtert hat",
                    "Sicher? Nochmal" if armed else f"Zurück zu {v}", True, False)
        if art == "s_anschluesse":
            return ("Ein- & Ausgänge", "was an welchem Eingang hängt – erkannt oder von Hand gewählt · wer den Klangteppich "
                    "lenkt", "Öffnen", True, False)
        if art == "s_midiweg":
            return ("MIDI-Weg", "Handpan, Keytar, TR-8S, BeatStep → Streichfett, Mischpult · Kanäle, Thru, Takt-Quelle · gilt in "
                    "jedem Programm · auch mit PAD", "Öffnen", True, False)
        if art == "s_takt":
            t = None
            mw = self._zg2("midiweg")
            if mw is not None:
                try:
                    t = mw.takt()
                except Exception:
                    t = None
            modus = t["modus"] if t else {"senden": "app", "folgen": "extern", "aus": "aus"}.get(self.settings.get("takt"), "aus")
            wert = mw.takt_wort(modus, name=t["name"]) if t and hasattr(mw, "takt_wort") else \
                {"extern": "TR-8S gibt den Takt", "app": "Zynthian gibt den Takt", "aus": "aus"}[modus]
            return (f"Takt: {wert}", "TR-8S gibt den Takt · Zynthian gibt den Takt (Master, Clock an DIN-Out) · aus – "
                    "umschalten im MIDI-Weg, gilt für alle Programme", "Umschalten ▸", True, False)
        if art == "s_buehnencheck":
            return ("Bühnen-Check", "prüft die ganze Kette echt: Handpan, Testnote Streichfett, Takt, Ton, Rechner, Platz · "
                    "am Ende Auftritts-Modus an", "Prüfen", True, False)
        if art == "s_auftritt":
            from . import auftritt
            if auftritt.an():
                return ("Auftritts-Modus ist AN", "keine Updates, keine Hintergrund-Arbeit · nach einem Neustart zurück ins "
                        "letzte Programm · gilt in allen Programmen", "Ausschalten", True, False)
            return ("Auftritts-Modus", "für den Abend: keine Updates, keine Hintergrund-Arbeit, nach einem Neustart zurück "
                    "ins letzte Programm · darunter: ist alles bereit?", "Einschalten", True, False)
        if art.startswith("s_a_"):
            from . import auftritt
            name = {k: n for k, n, _ in auftritt.PUNKTE}.get(art[4:], art[4:])
            z, text = auftritt.check().get(art[4:], ("…", "wird geprüft"))
            return (f"{z} {name}", text, None, True, False)
        if art == "s_dauertest":
            from . import dauertest as _dt
            d = self._dauertest("stand")
            if d.get("laeuft") and _dt.aktiv():
                return ("Dauertest läuft", f"gerade: {d.get('jetzt', '…')} · Abschnitt {d.get('nr', '?')} · "
                        f"{d.get('bisher') or 'noch keine Zahlen'} · Ende: BACK lange halten", "Stoppen", True, False)
            armed = self.set_armed.get("dauertest", 0) > now
            letzt = d.get("ergebnis")
            return ("Dauertest (z. B. über Nacht)", f"letzter: {letzt}" if letzt else
                    "6 Stunden: wechselt alle 5 Minuten das Programm, drückt wahllos Tasten, schreibt Abstürze und "
                    "Ton-Aussetzer mit · Boxen leise! · Ende: BACK lange halten", "Sicher? Nochmal" if armed else "Starten",
                    True, False)
        if art == "s_bsp":
            g = getattr(self.bridge, "geraete", None)
            da = g.bsp_da() if g is not None else None
            return ("BeatStep Pro", (f"„{da}“ steckt · " if da else "per USB anstecken · ")
                    + "legt Bass (Kanal 1) und Melodie (Kanal 2) an" +
                    (" + Drums (Kanal 10)" if self.settings.get("bsp_drums") else ""), "Spuren anlegen", True, False)
        if art == "s_djhandy":
            a = getattr(self, "set_addr", {}) or {}
            url = (a.get("url") or a.get("name") or "http://zynthian.local:8090") + "/bibliothek"
            return ("Musik am Handy suchen", f"{url} · Titel antippen → A/B = ins Deck laden · ★ Favoriten",
                    None, getattr(self, "dj_installed", False), False)
        if art == "s_gig_merken":
            from . import helfer
            armed = self.set_armed.get("gig", 0) > now
            w = helfer.auftritt_info()
            return ("Auftritts-Stand merken", f"Spuren, Effekte, Szenen wie jetzt sichern · gemerkt: {w}" if w else
                    "Spuren, Effekte, Szenen wie jetzt sichern – vor dem Auftritt", "✓ Gemerkt" if armed else "Merken",
                    True, False)
        if art == "s_gig_laden":
            from . import helfer
            armed = self.set_armed.get("gigladen", 0) > now
            return ("Auftritts-Stand zurückholen", "falls etwas verstellt ist: alles wie beim Merken",
                    "Wirklich?" if armed else "Zurückholen", helfer.auftritt_info() is not None, armed)
        if art == "s_strom":
            from . import helfer
            st_ = helfer.strom_gepuffert()             # vcgencmd im Hintergrund
            if st_ == "…":
                return ("Strom", "wird gemessen …", None, True, False)
            if st_ is None:
                return ("Strom", "nicht messbar", None, False, False)
            if st_["jetzt"]:
                return ("⚡ Strom zu schwach!", "Netzteil (5 V / 5 A) oder Akku prüfen · ZynSimple sichert alles sofort",
                        None, True, True)
            if st_["seit_start"]:
                return ("Strom: war kurz zu schwach", "seit dem Einschalten mindestens einmal · stärkeres Netzteil nehmen",
                        None, True, False)
            return ("Strom: in Ordnung", "bei Unterspannung warnt der Zynthian und sichert alles", None, True, False)
        if art == "s_djimport":
            from . import dj
            stick = dj.musik_stick_gepuffert()
            return ("Musik übernehmen",
                    (f"„{stick}“ steckt – Alben und Titel auswählen" if stick else
                     "USB-Stick oder SD-Karte (Kartenleser) einstecken · Alben und Titel auswählen")
                    + " · nur Neues wird kopiert", "Auswählen", getattr(self, "dj_installed", False), False)
        if art == "s_djordner":
            a = getattr(self, "set_addr", {}) or {}
            ip = a.get("ip") or "zynthian"
            try:
                from . import dj
                an = dj.samba_an()
            except Exception:
                an = False
            if an:
                return ("Musik per WLAN", f"am PC: \\\\{ip}\\MUSIK gekauft · Benutzer musik · Passwort gekauft",
                        None, True, False)
            return ("Musik per WLAN", "WLAN-Ordner ist noch nicht eingerichtet – braucht einmal Internet",
                    "Einrichten", True, False)
        return (art, "", None, False, False)

    def draw_settings(self):
        from . import settings as st
        from . import VERSION
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        try:
            from . import updater
            us = dict(updater.status)
            self.set_sig = repr(updater.status) + f"|{hintergrund.stand_nr()}|{self._wlan_nr()}|{self._bt_nr()}"
        except Exception:
            us = {}
        now = time.monotonic()
        page = getattr(self, "set_page", None) or "buehne"
        if page not in [p[0] for p in self.SET_PAGES]:
            page = self.set_page = "buehne"

        # Kopf: Titel + Fertig
        hh = max(40, int(H * 0.09))
        cv.create_text(18, hh / 2 + 2, anchor="w", text="⚙ Einstellungen", font=self.f_big, fill=P["gold"])
        self._tbtn(W - 150, 6, W - 8, hh, "✓ Fertig", "close", fill=P["gold"], fg=P["black"], font=self.f_small)

        # Update – immer sichtbar, wie „Bühne aktualisieren“ bei Barden Beats
        avail = us.get("available")
        y0, y1 = hh + 8, hh + 8 + max(64, int(H * 0.16))
        self.rrect(10, y0, W - 10, y1, 14, fill="#2a2014" if avail else P["card"],
                   outline=P["gold"] if avail else P["gold_dim"], width=2)
        if avail:
            title, sub = f"Neue Version {us.get('latest')} ist da", f"du hast {VERSION} · antippen zum Installieren, die Oberfläche startet danach neu"
        elif us.get("gesperrt"):
            title, sub = (f"ZynSimple {VERSION}", f"Version {us.get('gesperrt')} ging beim letzten Mal schief (automatisch "
                          "zurückgeholt) – sie wird nicht nochmal installiert, die nächste schon")
        elif us.get("error"):
            title, sub = f"ZynSimple {VERSION}", "kein Internet? Update geht auch per USB-Stick (zynsimple….zip)"
        elif us.get("latest"):
            title, sub = f"ZynSimple {VERSION} – aktuell", "holt die neueste Version aus dem Internet (oder vom USB-Stick)"
        else:
            title, sub = f"ZynSimple {VERSION}", "holt die neueste Version aus dem Internet (oder vom USB-Stick)"
        bw = max(170, int(W * 0.27))
        tw = W - 50 - bw
        cv.create_text(28, y0 + (y1 - y0) * 0.36, anchor="w", text="⬇ " + title, font=self.f_mid, fill=P["champ"])
        cv.create_text(28, y0 + (y1 - y0) * 0.70, anchor="w", text=self._clip_text(sub, tw, self.f_tiny),
                       font=self.f_tiny, fill=P["tx2"])
        self._tbtn(W - 22 - bw, y0 + 9, W - 22, y1 - 9, "Jetzt aktualisieren" if avail else "Nach Updates suchen",
                   "s_update", fill=P["gold"] if avail else None, fg=P["black"] if avail else P["gold"],
                   font=self.f_small, outline=None if avail else P["gold_dim"])
        # ganze Karte antippbar
        self.trk_hits.insert(0, (10, y0, W - 10, y1, "s_update", None))

        # Reiter
        ty0, ty1 = y1 + 8, y1 + 8 + max(34, int(H * 0.08))
        n = len(self.SET_PAGES)
        tw = (W - 20) / n
        for k, (pid, ptitle, _) in enumerate(self.SET_PAGES):
            x0 = 10 + k * tw
            on = pid == page
            self._tbtn(x0 + 3, ty0, x0 + tw - 3, ty1, ptitle, "s_page", pid, fill="#2a2014" if on else P["card"],
                       fg=P["gold"] if on else P["tx2"], outline=P["gold"] if on else None, font=self.f_small)

        # Zeilen der Seite (zwei Spalten)
        rows = []
        items = {it["key"]: it for it in st.items(self.settings)}
        for kind, key, sym in next(p for p in self.SET_PAGES if p[0] == page)[2]:
            if kind == "set" and key in items:
                rows.append((kind, key, sym, items[key]))
            elif kind == "act":
                t = self._set_action(key, now)
                if t[3]:
                    rows.append((kind, key, sym, t))
        gy0, gy1 = ty1 + 8, H - 6
        per_col = max(1, math.ceil(len(rows) / 2))
        gw = (W - 20) / 2
        gh = min((gy1 - gy0) / per_col, H * 0.22)
        for k, (kind, key, sym, d) in enumerate(rows):
            col, r = k // per_col, k % per_col
            x0, yy = 10 + col * gw, gy0 + r * gh
            x1, yb = x0 + gw - 4, yy + gh - 4
            armed = kind == "act" and d[4]
            self.rrect(x0 + 2, yy, x1, yb, 12, fill=P["card2"], outline=P["rose"] if armed else P["line"],
                       width=2 if armed else 1)
            cv.create_text(x0 + 24, (yy + yb) / 2, text=sym, font=self.f_big, fill=P["gold"])
            rw = gw * (0.38 if kind == "set" and d["kind"] == "choice" else 0.30)   # rechts: Schalter / Wert / Knopf
            textw = gw - 46 - rw - 14
            if kind == "set":
                title, hint = d["title"], d["hint"] or ""
            else:
                title, hint = d[0], d[1]
            # Titel und Hinweis gemeinsam mittig in der Karte; der Hinweis bekommt so viele Zeilen, wie Platz ist
            lh_t, lh_h = self._zeilenhoehe(self.f_small), self._zeilenhoehe(self.f_tiny)
            platz = (yb - yy) - 8 - lh_t
            nz = max(0, min(3, int(platz // lh_h))) if hint else 0
            htext = self._passend(hint, textw, self.f_tiny, nz) if nz else ""
            nzh = htext.count("\n") + 1 if htext else 0
            ty = (yy + yb) / 2 - (lh_t + nzh * lh_h) / 2
            cv.create_text(x0 + 46, ty, anchor="nw", font=self.f_small, fill=P["champ"],
                           text=self._clip_text(title, textw, self.f_small))
            if htext:
                cv.create_text(x0 + 46, ty + lh_t, anchor="nw", font=self.f_tiny, fill=P["tx2"], text=htext)
            cx1 = x1 - 12
            cy = (yy + yb) / 2
            if kind == "set" and d["kind"] == "bool":
                on = bool(d["value"])
                pw, ph = min(rw * 0.62, 70), min(gh * 0.36, 30)
                px0 = cx1 - pw
                self.rrect(px0, cy - ph / 2, cx1, cy + ph / 2, 99, fill=P["gold"] if on else P["bg"], outline=P["line"])
                kr = ph / 2 - 4
                kx = cx1 - kr - 4 if on else px0 + kr + 4
                cv.create_oval(kx - kr, cy - kr, kx + kr, cy + kr, fill=P["black"] if on else P["tx2"], outline="")
                cv.create_text(px0 - 8, cy, anchor="e", text="an" if on else "aus", font=self.f_tiny,
                               fill=P["gold"] if on else P["tx2"])
                self.trk_hits.append((x0 + 2, yy, x1, yb, "s_cycle", key))
            elif kind == "set":
                cv.create_text(cx1, cy, anchor="e", text="›", font=self.f_big, fill=P["gold_dim"])
                cv.create_text(cx1 - 18, cy, anchor="e", font=self.f_small, fill=P["gold"],
                               text=self._clip_text(d["text"], rw - 20, self.f_small))
                self.trk_hits.append((x0 + 2, yy, x1, yb, "s_cycle", key))
            elif d[2]:
                bh = min(gh * 0.5, 40)
                self._tbtn(cx1 - rw, cy - bh / 2, cx1, cy + bh / 2, d[2], key,
                           fill=P["rose"] if armed else None, fg="#ffffff" if armed else P["gold"],
                           outline=None if armed else P["gold_dim"], font=self.f_tiny)
                self.trk_hits.insert(0, (x0 + 2, yy, x1, yb, key, None))
        if getattr(self, "set_pick", None):
            self._draw_picker(W, H)

    def _draw_picker(self, W, H):
        """Auswahl für lange Listen (Tonart, MIDI-Kanal): alles auf einen Blick statt 25× tippen."""
        from . import settings as st
        cv = self.canvas
        key = self.set_pick
        ch = st.choices_of(key)
        title = next((t for k, t, *_ in st.SPEC if k == key), key)
        self.trk_hits = []
        cv.delete("all")
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        self.rrect(14, 14, W - 14, H - 14, 16, fill=P["card"], outline=P["gold"], width=2)
        cv.create_text(34, 40, anchor="w", text=title, font=self.f_big, fill=P["gold"])
        self._tbtn(W - 170, 22, W - 26, 58, "✕ Abbrechen", "s_pickclose", font=self.f_small)
        cols = 6 if len(ch) > 16 else 4
        rows = math.ceil(len(ch) / cols)
        gx0, gy0, gx1, gy1 = 26, 72, W - 26, H - 26
        gw, gh = (gx1 - gx0) / cols, (gy1 - gy0) / rows
        cur = self.settings.get(key)
        for k, (val, text) in enumerate(ch):
            x0, y0 = gx0 + (k % cols) * gw, gy0 + (k // cols) * gh
            on = val == cur
            self._tbtn(x0 + 3, y0 + 3, x0 + gw - 3, y0 + gh - 3, text, "s_pickval", val,
                       fill=P["gold"] if on else None, fg=P["black"] if on else None, font=self.f_small)

    def settings_press(self, ev):
        h = None
        for hh in reversed(getattr(self, "trk_hits", [])):
            if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]:
                h = hh
                break
        if not h:
            return
        art, extra = h[4], h[5]
        try:
            if art == "close":
                self.mode = "mix"
                self.sig = None
                return
            if art == "s_page":
                self.set_page = extra
                self.set_pick = None
            elif art == "s_pickval":
                from . import settings as st
                key, val = self.set_pick, extra
                self.set_pick = None
                st.save(self.settings, {key: val})
                st.apply_live(self.bridge, key)
            elif art == "s_pickclose":
                self.set_pick = None
            elif art == "s_cycle" and len(__import__("zynsimple.settings", fromlist=["x"]).choices_of(extra)) > 6:
                self.set_pick = extra
            elif art == "s_cycle":
                from . import settings as st
                st.save(self.settings, {extra: st.cycle(self.settings, extra)})
                st.apply_live(self.bridge, extra)
                if extra == "strip_min_width":
                    self.sig = None
            elif art == "s_update":
                from . import start_update
                start_update(self.zyngui)
                return
            elif art == "s_vorher":
                if self.set_armed.get("vorher", 0) > time.monotonic():
                    self.set_armed.pop("vorher", None)
                    from . import updater
                    self._flash("Vorherige Version wird zurückgeholt …")
                    self._hinten(updater.zurueck)                      # kopiert einen ganzen Ordner
                else:
                    self.set_armed["vorher"] = time.monotonic() + 3
            elif art == "s_anschluesse":
                return self.open_anschluesse(zurueck="settings")
            elif art == "s_midiweg":
                return self.open_midiweg()
            elif art == "s_takt":
                return self.open_midiweg(fokus="takt")
            elif art == "s_buehnencheck":
                return self.open_buehnencheck()
            elif art == "s_auftritt":
                from . import auftritt
                if getattr(auftritt, "ABGESCHALTET", False):
                    return self._flash("Auftritts-Modus ist vorerst abgeschaltet")
                an = auftritt.setzen(not auftritt.an())
                self._flash("🎤 Auftritts-Modus an – viel Spaß heute Abend" if an else
                            "Auftritts-Modus aus – Updates und Hintergrund-Arbeit laufen wieder")
            elif art == "s_dauertest":
                from . import auftritt as _au
                from . import dauertest as _dt
                if not _dt.aktiv() and _au.an():
                    self._flash("🎤 Auftritts-Modus ist an – kein Dauertest. Erst ausschalten (Einstellungen → 🎤)")
                elif _dt.aktiv():
                    _dt.stoppen()
                    self._flash("Dauertest wird beendet – der Bericht kommt gleich")
                elif self.set_armed.get("dauertest", 0) > time.monotonic():
                    self.set_armed.pop("dauertest", None)
                    self._flash("Dauertest startet …")
                    self._hinten(lambda: self._dauertest("start"))     # Befehl mit bis zu 20 s – nie im Tk-Faden
                else:
                    self.set_armed["dauertest"] = time.monotonic() + 3
            elif art == "s_admin":
                self.mode = "mix"
                self.zyngui.show_screen("admin")
                return
            elif art == "s_dj":
                from . import start_dj
                start_dj(self.zyngui)
                return
            elif art == "s_bardhero":
                from . import start_spiel
                start_spiel(self.zyngui)
                return
            elif art == "s_imres":
                from . import imres
                threading.Thread(target=imres.system, args=("imres",), daemon=True).start()
                self.mode = "mix"
                self.sig = None
                self._flash("Barden Beats startet …")
                return
            elif art == "s_handy":
                pass
            elif art == "s_wlan":
                return self.open_wlan()
            elif art == "s_bluetooth":
                return self.open_bluetooth()
            elif art == "s_keytar":
                return self.open_lernen()
            elif art == "s_handpan":
                return self.open_lernen("handpan")
            elif art == "s_thru":
                g_ = getattr(self.bridge, "geraete", None)
                ziele = [""] + (g_.ausgaenge() if g_ else [])
                z = self.settings.get("thru_ziel") or ""
                neu = ziele[(ziele.index(z) + 1) % len(ziele)] if z in ziele else (ziele[1] if len(ziele) > 1 else "")
                from . import settings as st_
                st_.save(self.settings, {"thru_ziel": neu})
                if g_:
                    g_.start()
                self._flash(f"Handpan-Töne → „{neu}“" if neu else "Handpan-Töne werden nicht weitergegeben")
                self.sig = None
                return
            elif art in ("s_thruk_ein", "s_thruk_aus"):
                from . import settings as st_
                schl = "thru_kanal_ein" if art == "s_thruk_ein" else "thru_kanal_aus"
                k = (int(self.settings.get(schl, 0) or 0) + 1) % 17
                st_.save_intern(self.settings, schl, k)      # kein Eintrag der Liste: intern merken (save() lehnte ab)
                self._gemeinsam_speichern(**{schl: k})
                g_ = getattr(self.bridge, "geraete", None)
                if g_:
                    g_.start()
                self._flash(("MIDI-Thru: Kanal rein: " + ("alle" if not k else str(k))) if art == "s_thruk_ein"
                            else ("MIDI-Thru: Kanal raus: " + ("wie gekommen" if not k else str(k))))
                self.sig = None
                return
            elif art == "s_dinthru":
                from . import settings as st_
                an = not self.settings.get("din_thru", True)
                st_.save_intern(self.settings, "din_thru", an)
                self._gemeinsam_speichern(din_thru=an)
                g_ = getattr(self.bridge, "geraete", None)
                if g_:
                    g_.start()
                self._flash("MIDI-Thru an der DIN-Buchse: " + ("an" if an else "aus"))
                self.sig = None
                return
            elif art == "s_verteiler":
                from . import zg
                kg, m = zg.modul("kanaele"), zg.modul("midi")
                if kg is None or m is None:
                    return
                if self.set_armed.get("verteiler", 0) > time.monotonic():
                    self.set_armed["verteiler"] = 0
                    an = not bool(kg.laden().get("midi_verteiler"))
                    self._flash("MIDI-Verteiler wird " + ("eingeschaltet …" if an else "ausgeschaltet …"))
                    self._hinten(lambda: m.verteiler_schalten(an))
                else:
                    self.set_armed["verteiler"] = time.monotonic() + 3
                    self.canvas.after(3100, lambda: self.mode == "settings" and self.draw_settings())
                self.sig = None
                self.draw_settings()
                return
            elif art == "s_tasten":
                return self.open_tasten()
            elif art == "s_hotkeys":
                return self.open_hotkeys()
            elif art == "s_bsp":
                from . import settings as st_
                st_.save(self.settings, {"bsp_an": True})
                if getattr(self.bridge, "geraete", None):
                    self.bridge.geraete.start()
                drums = bool(self.settings.get("bsp_drums"))
                self.mode = "mix"
                self.sig = None
                self._run_track(lambda: {"chain": self.x.create_beatstep(drums)},
                                "BeatStep Pro ist da: Bass auf Kanal 1, Melodie auf Kanal 2" +
                                (", Drums auf Kanal 10" if drums else ""))
                return
            elif art == "s_gig_merken":
                from . import helfer
                self._flash("Auftritts-Stand wird gemerkt …")
                self._hinten(lambda: helfer.auftritt_merken(self.bridge))   # schreibt und zwingt auf die Karte (sync)
                self.set_armed["gig"] = time.monotonic() + 2
                self.canvas.after(2100, lambda: self.mode == "settings" and self.draw_settings())
            elif art == "s_gig_laden":
                if self.set_armed.get("gigladen", 0) > time.monotonic():
                    from . import helfer
                    self.set_armed["gigladen"] = 0
                    self._hinten(lambda: helfer.auftritt_laden(self.bridge))
                    self._flash("Auftritts-Stand wird geladen …")
                else:
                    self.set_armed["gigladen"] = time.monotonic() + 3
                    self.canvas.after(3100, lambda: self.mode == "settings" and self.draw_settings())
            elif art == "s_djordner":
                from . import dj
                if not hintergrund.vorhanden("samba"):
                    dj.samba_an()
                    self._flash("WLAN-Ordner wird geprüft … gleich nochmal tippen")
                elif not dj.samba_an():
                    dj.samba_einrichten()
                    self._flash("WLAN-Ordner wird eingerichtet – dauert beim ersten Mal 1–2 Minuten")
            elif art == "s_djimport":
                return self.open_stick()
            elif art == "s_mixxx26":
                from . import dj, start_aufgabe
                if not dj.mixxx26_da():
                    st = dj.mixxx26_stand()
                    if not st["laeuft"] and self.set_armed.get("m26", 0) < time.monotonic():
                        self.set_armed["m26"] = time.monotonic() + 4
                        self._flash("Lädt das fertige Paket (wenige Minuten, braucht Internet) – zum Starten nochmal tippen")
                    else:
                        start_aufgabe(self.zyngui, "mixxx26", starten=not st["laeuft"])
                        return
            elif art == "s_stems":
                from . import dj, start_aufgabe
                from . import settings as st_
                if not dj.stems_bereit():
                    start_aufgabe(self.zyngui, "stems-einrichten", starten=not dj.stems_install_stand()["laeuft"])
                    return
                d = dj.stems_status_gepuffert()
                if self.settings.get("dj_stems", True) and d.get("aktuell"):
                    start_aufgabe(self.zyngui, "stems")
                    return
                st_.save_intern(self.settings, "dj_stems", not self.settings.get("dj_stems", True))
            elif art == "s_sichern":
                from . import helfer
                self._flash("Sicherung wird auf den Stick geschrieben …")
                self._hinten(lambda: helfer.sicherung_auf_stick(self.bridge))   # USB-Stick + sync
            elif art == "s_zurueck":
                if self.set_armed.get("zurueck", 0) > time.monotonic():
                    from . import helfer
                    self._flash("Sicherung wird vom Stick gelesen …")
                    self._hinten(lambda: helfer.sicherung_vom_stick(self.bridge))
                else:
                    self.set_armed["zurueck"] = time.monotonic() + 3
                    self.canvas.after(3100, lambda: self.mode == "settings" and self.draw_settings())
            elif art == "s_save":
                self.x.save_now("Einstellungen")
                self.set_armed["save"] = time.monotonic() + 2
                self.canvas.after(2100, lambda: self.mode == "settings" and self.draw_settings())
            elif art == "s_theme":
                if self.set_armed.get("theme", 0) > time.monotonic():
                    from . import theme
                    msg = theme.revert() if theme.status().get("active") else theme.apply()
                    self._flash(msg)
                else:
                    self.set_armed["theme"] = time.monotonic() + 3
                    self.canvas.after(3100, lambda: self.mode == "settings" and self.draw_settings())
        except Exception as e:
            self._flash(str(e))
        self.draw_settings()
