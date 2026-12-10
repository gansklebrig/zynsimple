# -*- coding: utf-8 -*-
"""
ZynSimple – ⋯-Seite, ⇄ Apps und neues Instrument

Die ⋯-Seite (selten Gebrauchtes) und die Übersicht „⇄ Apps“ (Programmwechsel, Auftritts-Modus, Dauertest,
Zentrale-Adresse) sowie die Seite „Neues Instrument eingesteckt“.

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt MehrBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import math
import os
import threading

from .zeichen import P


class MehrBaustein:
    """⋯-Seite, ⇄ Apps und neues Instrument."""

    # ------------------------------------------------------------------
    # ⋯-Seite (selten Gebrauchtes)
    # ------------------------------------------------------------------

    def open_more(self):
        self.mehr_apps = False
        self.mode = "more"
        self.draw_more()

    def _version(self):
        try:
            from . import VERSION as v_
            return v_
        except Exception:
            return "?"

    def open_apps(self):
        """⇄ Apps: die anderen Programme auf einen Blick – ein Tipp startet."""
        self.mehr_apps = True
        self.mode = "more"
        self.draw_more()

    def draw_more(self):
        cv = self.canvas
        cv.delete("all")
        self.more_hits = []
        W, H = self._geom()
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        apps = getattr(self, "mehr_apps", False)
        cv.create_text(20, 26, anchor="w", text="⇄ Apps" if apps else "Mehr", font=self.f_big, fill=P["gold"])
        try:
            from . import VERSION as _v
            cv.create_text(W - 20, 26, anchor="e", text=f"ZynSimple {_v}", font=self.f_tiny, fill=P["tx2"])
        except Exception:
            pass
        try:
            from . import updater
            upd = updater.status.get("available") and updater.status.get("latest")
        except Exception:
            upd = None
        try:
            from . import dj as _dj
            _sp = _dj.speicher_modul()
            _pl = _sp.platte()
            _frei = f"{_sp.groesse(_pl['frei'])} frei" if _pl["gesamt"] else "Platz schaffen"
        except Exception:
            _frei = "Platz schaffen"
        items = [("update", f"⬇ Update {upd} installieren" if upd else "⬇ Aktualisieren", "ZynSimple · holt die neueste Version"),
                 ("speicher", "💾 Speicher", f"{_frei} · Musik, Aufnahmen, alte Versionen löschen"),
                 ("playlists", "♫ Playlist abspielen", "im DJ-Pult mit Auto-DJ · Playlists macht die Zentrale am PC"),
                 ("help", "? Hilfe", "erklärt Bildschirm und Tasten · am Computer: " + self._zentrale_adresse()),
                 ("klang", "≈ Klangteppich", "Hintergrundklänge zur Handpan · auch ZS3"),
                 ("gesang", "🎤 Gesang", "Mikro mit Autotune, Harmonie, Effekten"),
                 ("anschluesse", "⇄ Ein- & Ausgänge", "was angeschlossen ist · Typ erkennen oder wählen"),
                 ("newtrack", "＋ Neue Spur", "Eingang, Instrument, Gesang, Synth …"),
                 ("fxview", "Alle Effekte", "auch mit der MIXER-Taste"),
                 ("idle", "Bühnenbild", "Animation jetzt zeigen"),
                 ("settings", "⚙ Einstellungen", "Tonart, Takt, Geräte, DJ-Pult, Tasten belegen …"),
                 ("close", "Zurück", "")]
        items.insert(0, ("tekk", "♬ Tekk-Maschine", "Groovebox: Beats, Psy, Tekk"
                         + ("" if getattr(self, "tekk_installed", False) else " · wird beim ersten Mal geladen")))
        items.insert(0, ("bardhero", "🎸 Bard Hero", "Rhythmusspiel mit der Keytar"
                         + ("" if getattr(self, "spiel_installed", False) else " · wird beim ersten Mal geladen")))
        if self.dj_installed:
            items.insert(0, ("djpult", "♪ DJ-Pult", "Mixxx im Vollbild mit dem DDJ"))
            try:
                from . import dj as dj_
                stick_ = dj_.musik_stick()
            except Exception:
                stick_ = None
            if stick_:
                items.insert(0, ("djimport", "⇩ Musik übernehmen", f"„{stick_}“: Alben/Titel auswählen"))
        if apps:
            items = [("mischpult", "🎛 Mischpult", "Instrumente, Effekte, Looper · hier bist du gerade")]
            from . import auftritt as _au
            items.append(("auftritt", "🎤 Auftritts-Modus: AN" if _au.an() else "🎤 Auftritts-Modus",
                          (_au.kurz() + " · tippen: Check und ausschalten") if _au.an() else
                          "für den Abend: keine Updates, nichts im Hintergrund · mit Check"))
            if self._zg2("buehne") is not None:
                items.append(("buehnencheck", "✓ Bühnen-Check", "Handpan → Streichfett, Takt, Ton, Rechner · echt geprüft · "
                              "am Ende Auftritts-Modus an"))
            pk = self.probe_knopf()
            if pk is not None:
                items.append(("probe", pk[0], "schreibt bei der Probe mit, was gespielt und weitergeleitet wird · tippen: "
                              "Probe-Bericht mit Schalter – zeigt, wo die Kette hakt (ohne Internet)"))
            if self._nacht_stand() is not None and os.path.exists(self.NACHT):
                items.append(("nachtende", "■ Nacht-Analyse beenden", "die Gans macht Feierabend · danach wie gewohnt "
                              "nur, wenn nichts gespielt wird" + (" · Ausschalten abgesagt" if os.path.exists(self.NACHT_WAHL) else "")))
            if self.dj_installed:
                items.append(("djpult", "🎧 DJ-Pult", "Mixxx mit dem DDJ"))
            if getattr(self, "imres_installed", False):
                items.append(("imres", "♫ Barden Beats", "Bühne & Klangwelten im Vollbild"))
            items.append(("bardhero", "🎸 Bard Hero", "Rhythmusspiel mit der Keytar"
                          + ("" if getattr(self, "spiel_installed", False) else " · wird beim ersten Mal geladen")))
            items.append(("tekk", "♬ Tekk-Maschine", "Groovebox: Beats, Tekk, Psy"
                          + ("" if getattr(self, "tekk_installed", False) else " · wird beim ersten Mal geladen")))
            items.append(("update", f"⬇ Update {upd}" if upd else "⬇ ZynSimple aktualisieren",
                          f"du hast {self._version()} · holt die neueste Version, startet danach neu"))
        cols = 3 if (apps and len(items) > 4) else 2 if apps else (4 if len(items) > 6 else 3)
        rows = math.ceil(len(items) / cols)
        gw, gh = (W - 40) / cols, (H - 70) / rows
        for k, (art, title, sub) in enumerate(items):
            cx, cy = 20 + (k % cols) * gw, 52 + (k // cols) * gh
            gold = art in ("imres", "djpult", "djimport", "bardhero", "tekk", "mischpult") or (art in ("settings", "update") and upd)
            self.rrect(cx + 5, cy + 5, cx + gw - 5, cy + gh - 5, 14, fill=P["card2"] if not gold else "#2a2014",
                       outline=P["gold"] if gold else P["line"], width=2 if gold else 1)
            # Titel (höchstens 2 Zeilen) und Unterzeile gemessen in die Kachel – mittig, nie übereinander
            ft = self.f_big if apps else self.f_mid
            lt, ls = self._zeilenhoehe(ft), self._zeilenhoehe(self.f_tiny)
            innen = gh - 10 - 12
            tt = self._passend(title, gw - 24, ft, max(1, min(2, int((innen - (ls if sub else 0)) // lt))))
            th = (tt.count("\n") + 1) * lt
            ns = max(0, min(3, int((innen - th - 4) // ls))) if sub else 0
            st = self._passend(sub, gw - 24, self.f_tiny, ns) if ns else ""
            sh = (st.count("\n") + 1) * ls + 4 if st else 0
            ty = cy + gh / 2 - (th + sh) / 2
            cv.create_text(cx + gw / 2, ty, anchor="n", text=tt, font=ft, fill=P["champ"], justify="center")
            if st:
                cv.create_text(cx + gw / 2, ty + th + 4, anchor="n", text=st, font=self.f_tiny, fill=P["tx2"], justify="center")
            self.more_hits.append((cx, cy, cx + gw, cy + gh, art))

    # ------------------------------------------------------------------
    # Neues Instrument eingesteckt
    # ------------------------------------------------------------------
    def neues_geraet(self, name):
        """Ein MIDI-Gerät wurde eingesteckt: im Mischpult fragen, ob es eine eigene Spur bekommen soll."""
        if self.mode != "mix" or self.locked:
            self._flash(f"🎹 „{name}“ eingesteckt · eigene Spur: ⋯ → ＋ Neue Spur")
            return
        self.geraet_neu = name
        self.mode = "geraetneu"
        self.draw_geraetneu()

        def weg():
            if self.mode == "geraetneu" and getattr(self, "geraet_neu", None) == name:
                self.mode = "mix"
                self.sig = None
        self.canvas.after(25000, weg)

    def draw_geraetneu(self):
        cv = self.canvas
        W, H = self._geom()
        cv.delete("all")
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        tw = min(W - 40, 620)
        x0, y0 = (W - tw) / 2, H * 0.16
        self.rrect(x0, y0, x0 + tw, y0 + H * 0.66, 16, fill=P["card"], outline=P["gold"], width=2)
        cv.create_text(W / 2, y0 + 40, text="🎹 Neues Instrument", font=self.f_big, fill=P["gold"])
        cv.create_text(W / 2, y0 + 80, text=f"„{self._clip_text(getattr(self, 'geraet_neu', ''), tw - 40, self.f_mid)}“",
                       font=self.f_mid, fill=P["champ"])
        cv.create_text(W / 2, y0 + 112, font=self.f_small, fill=P["tx2"],
                       text=("BeatStep Pro: Bass-, Melodie- (und Drum-)Spur passend anlegen?"
                             if "beatstep" in str(getattr(self, "geraet_neu", "")).lower() else
                             "Es spielt schon alle Synth-Spuren mit. Eigene Spur mit eigenem Klang anlegen?"))
        bh = 64
        by = y0 + H * 0.66 - bh - 24
        bw = (tw - 60) / 2
        self.gn_ja = (x0 + 20, by, x0 + 20 + bw, by + bh)
        self.gn_nein = (x0 + 40 + bw, by, x0 + 40 + 2 * bw, by + bh)
        self.rrect(*self.gn_ja, 14, fill=P["gold"], outline=P["gold"])
        cv.create_text((self.gn_ja[0] + self.gn_ja[2]) / 2, by + bh / 2, text="＋ Spur anlegen  (SEL)",
                       font=self.f_mid, fill=P["black"])
        self.rrect(*self.gn_nein, 14, fill=P["card2"], outline=P["line"])
        cv.create_text((self.gn_nein[0] + self.gn_nein[2]) / 2, by + bh / 2, text="Nein danke  (BACK)",
                       font=self.f_mid, fill=P["champ"])

    def geraetneu_press(self, ev):
        def drin(r):
            return r[0] <= ev.x <= r[2] and r[1] <= ev.y <= r[3]
        if drin(getattr(self, "gn_ja", (0, 0, 0, 0))):
            self.geraetneu_ja()
        elif drin(getattr(self, "gn_nein", (0, 0, 0, 0))):
            self.mode = "mix"
            self.sig = None

    def geraetneu_ja(self):
        self.mode = "mix"
        if "beatstep" in str(getattr(self, "geraet_neu", "")).lower() and self.x is not None:
            drums = bool(self.settings.get("bsp_drums"))
            self.sig = None
            return self._run_track(lambda: {"chain": self.x.create_beatstep(drums)},
                                   "BeatStep Pro ist da: Bass auf Kanal 1, Melodie auf Kanal 2" +
                                   (", Drums auf Kanal 10" if drums else ""))
        self.open_newtrack()
        self._flash(f"Neue Spur für „{getattr(self, 'geraet_neu', '')}“: Synth wählen")

    def _wechsel_schirm(self, titel, unter):
        """Großer Hinweis während ein Wechsel dauert – damit man sieht, dass der Knopf etwas getan hat."""
        cv = self.canvas
        W, H = self._geom()
        cv.delete("all")
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(W / 2, H * 0.40, text=titel, font=self.f_huge, fill=P["gold"])
        cv.create_text(W / 2, H * 0.55, text=unter, font=self.f_small, fill=P["champ"])
        self.mode = "wechsel"                       # bleibt stehen, bis die andere Oberfläche übernimmt

        def zurueck():
            if self.mode == "wechsel":                 # hat nicht geklappt → wieder ins Mischpult
                self.mode = "mix"
                self.sig = None
                self._flash("Der Wechsel hat nicht geklappt – noch einmal versuchen")
        self.canvas.after(90000, zurueck)

    def _dauertest(self, was):
        """Dauertest (dj/dauertest.py): „stand“ liefert ein Wörterbuch, „start“/„stopp“ einen Satz für die Anzeige."""
        import json
        import subprocess
        skript = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "dauertest.py")
        if was == "stand":                      # nur die Datei lesen – das Bild darf nie auf einen Befehl warten
            try:
                with open(os.path.join(os.path.dirname(os.path.dirname(skript)), "dauertest.json"), encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        try:
            r = subprocess.run(["/usr/bin/python3", skript, was], capture_output=True, text=True, timeout=20)
            return (r.stdout.strip().splitlines() or ["Dauertest: keine Antwort"])[-1]
        except Exception as e:
            return f"Dauertest: {e}"

    def _zentrale_adresse(self):
        """Adresse der Zynthian-Zentrale (Programm für den Computer, Port 8091)."""
        try:
            from . import settings as st
            ip = st.address(self.settings).get("ip")
        except Exception:
            ip = None
        return f"{ip or 'zynthian.local'}:{self.settings.get('zentrale_port', 8091)}"

    def more_press(self, ev):
        for h in self.more_hits:
            if h[0] <= ev.x <= h[2] and h[1] <= ev.y <= h[3]:
                art = h[4]
                self.mode = "mix"
                self.sig = None
                if art == "help":
                    self.open_help()
                elif art == "mischpult":
                    return
                elif art == "nachtende":
                    self._nacht_beenden()
                    self._flash("🌙 Nacht-Analyse beendet")
                    return self.draw()
                elif art == "update":
                    from . import start_update
                    start_update(self.zyngui)
                    return
                elif art == "auftritt":
                    self.set_page = "auftritt"
                    return self.open_settings()
                elif art == "buehnencheck":
                    return self.open_buehnencheck()
                elif art == "probe":
                    return self.open_probe()
                elif art == "imres":
                    from . import imres
                    threading.Thread(target=imres.system, args=("imres",), daemon=True).start()
                    self._wechsel_schirm("Barden Beats startet …", "dauert etwa 20–30 Sekunden · zurück: dort ⚙ → „Zum Mischpult“")
                    return
                elif art == "dj":
                    from . import start_dj
                    start_dj(self.zyngui)
                elif art == "djimport":
                    return self.open_stick()
                elif art == "fxview":
                    return self.open_fxview()
                elif art == "djpult":
                    return self._ctrl_lang()
                elif art == "bardhero":
                    from . import start_spiel
                    return start_spiel(self.zyngui)
                elif art == "tekk":
                    from . import start_spiel
                    return start_spiel(self.zyngui, wer="tekk")
                elif art == "klang":
                    return self.open_klang()
                elif art == "gesang":
                    return self.open_gesang()
                elif art == "anschluesse":
                    return self.open_anschluesse()
                elif art == "newtrack":
                    self.open_newtrack()
                elif art == "idle":
                    self.start_idle()
                elif art == "synth":
                    self.open_synth_browser()
                elif art == "settings":
                    self.open_settings()
                elif art == "speicher":
                    return self.open_speicher()
                elif art == "playlists":
                    return self.open_playlists()
                return
