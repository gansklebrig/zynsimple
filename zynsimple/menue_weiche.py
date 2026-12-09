# -*- coding: utf-8 -*-
"""
ZynSimple – „Der Beat bleibt in der Hand“: Hotkeys und Regler gelten auch, während ein Menü offen ist

Ist ein Menü, eine Liste oder eine Einstellungsseite offen (MENUE_MODI), wirken alle Tasten und Regler wie auf der
zuletzt benutzten normalen Seite (Mischer oder Klangteppich) – nur die Tasten, die das Menü selbst braucht, bleiben beim
Menü: ▲ ▼ ◀ ▶, SEL, BACK (kurz zurück, 3 s System, 10 s Notausgang), MENU (schließt) und Regler 1 (drehen = wählen,
drücken = antippen). Eine Fenster-Taste (MIXER, CTRL, ZS3, PAD) nur anzutippen tut im Menü nichts; gehalten + eine
andere Taste wirkt sie wie auf der Seite (Hotkeys). Die Regel selbst steht in zyngemeinsam.tasten (MenueWeiche,
menue_durchreichen) – Tekk-Maschine, Barden Beats und Bard Hero nutzen dieselbe.

Eine Quelle für Licht und Tastenkarte: karte_menue() = menue_durchreichen(karte der letzten Seite, Menü-Tasten).
Dazu: Tastenkarte im Bild, solange eine Fenster-Taste im Menü länger als 0,22 s gehalten wird, und ein Tasten-Echo
(oben kurz, was die Taste hier ausgelöst hat).

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt MenueWeicheBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import logging

from .zeichen import P

log = logging.getLogger("zynsimple")

# Menüs, Listen und Einstellungsseiten – hier gelten die Hotkeys der letzten Seite weiter.
# Nicht dabei: Bildschirm-Tastatur (wlanpw), Hotkey anlernen (hklernen: braucht rohe Tasten), Effekt-Regler (edit: alle
# vier Regler stellen Werte), MIDI-Weg und Bühnen-Check (eigene Fenster auf PAD mit eigener Karte), XY, Ruhebild.
MENUE_MODI = ("more", "settings", "track", "newtrack", "stick", "speicher", "playlists", "wlan", "bluetooth", "anschluesse", "tasten",
              "hotkeys", "lernen", "browse", "help", "update", "autogain", "tuner", "looper")
SEITEN_MODI = ("mix", "klang", "gesang")          # normale Seiten, deren Hotkeys im Menü weiter gelten
TASTENKARTE_S = 0.22                     # so lange eine Fenster-Taste halten → Tastenkarte im Bild

# Funktion (wie _pad_role sie nennt) → Name in der Tastenkarte
_ROLLE = {"TAP": "TEMPO"}


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(x))) for x in rgb[:3])


class MenueWeicheBaustein:
    """Hotkeys der letzten Seite in Menüs, Karte für Licht und Tastenkarte, Tasten-Echo."""

    MENUE_MODI = MENUE_MODI
    SEITEN_MODI = SEITEN_MODI

    # ------------------------------------------------------------------
    def _menue_weiche(self):
        """Die Weiche aus zyngemeinsam.tasten (API 2.2) – None bei älterer Bibliothek (dann wie bisher)."""
        w = getattr(self, "_weiche", None)
        if w is not None:
            return w
        tg = self._zg2("tasten")
        if tg is None or not getattr(tg, "HAT_MENUE_DURCHREICHEN", False):
            return None
        self._weiche = tg.MenueWeiche()
        return self._weiche

    def _im_menue(self):
        return self.mode in MENUE_MODI and self._menue_weiche() is not None

    def _seite_merken(self):
        """Welche normale Seite zuletzt offen war (Mischer oder Klangteppich)."""
        if getattr(self, "_durchreichen", False):
            # Eine Taste wird gerade an die letzte Seite durchgereicht (_als_seite stellt self.mode dafür kurz um): das
            # Menü ist NICHT zugegangen. Bis 11.56 vergaß die Weiche hier alles – eine gehaltene Fenster-Taste galt nach
            # der ersten Taste als losgelassen (Tastenkarte weg, die zweite Pfeil-/SEL-Taste ging ans Menü statt an die Seite).
            return
        if self.mode in SEITEN_MODI:
            self._letzte_seite = self.mode
        elif self.mode not in MENUE_MODI:
            self._letzte_seite = "mix"          # andere Fenster (Effekte, MIDI-Weg …): zurück gilt der Mischer
        w = getattr(self, "_weiche", None)
        im = self.mode in MENUE_MODI
        if w is not None and im != getattr(self, "_weiche_im_menue", False):
            # Menü geht auf oder zu: die Weiche fängt frisch an (ein verlorenes Loslassen hängt so nie fest)
            w.zuruecksetzen(alles=True)
            self._tastenkarte_weg()
        self._weiche_im_menue = im

    def letzte_seite(self):
        s = getattr(self, "_letzte_seite", "mix")
        if s == "klang" and getattr(self, "kl", None) is None:
            return "mix"
        if s == "gesang" and getattr(self, "gs", None) is None:
            return "mix"
        return s

    def _weiche_name(self, i):
        """Name der Taste für die Weiche: die Funktion (eigene Tastenbelegung beachtet) oder die Taste selbst.
        None = nicht weichen (ALT und Regler-Tasten wertet der Zynthian selbst aus)."""
        try:
            from . import dj
            name = dj.kombis_modul().NUMMER.get(i - 3)
        except Exception:
            return None
        if not name or name == "ALT" or name.startswith("DREH"):
            return None
        rolle = self._pad_role(i)
        if rolle and rolle != "BACK":
            return _ROLLE.get(rolle, rolle)
        return name

    def _weiche_index(self, name):
        for i in range(4, 24):
            if self._weiche_name(i) == name:
                return i
        return None

    def _als_seite(self, fn, *a):
        """fn so ausführen, als wäre die letzte normale Seite offen – gezeichnet wird dabei nichts von ihr. Öffnet die
        Aktion selbst etwas anderes (z. B. den Effekt-Regler), bleibt das offen; sonst bleibt das Menü."""
        menue, seite = self.mode, self.letzte_seite()
        self.mode = seite
        self._durchreichen = True
        try:
            return fn(*a)
        except Exception as e:
            log.warning(f"Taste im Menü: {e}")
            return True
        finally:
            self._durchreichen = False
            if self.mode == seite:
                self.mode = menue

    # ------------------------------------------------------------------
    # Tasten und Regler im Menü
    # ------------------------------------------------------------------
    def _menue_taste(self, i, t):
        """→ None: die Taste gehört dem Menü (normale Menü-Bedienung) · True: erledigt (an die Seite oder nur angetippt)."""
        w = self._menue_weiche()
        name = self._weiche_name(i) if w is not None else None
        if name is None:
            return None
        ev = w.druck(name) if t == "P" else w.los(name)
        eigen_menue = False
        for ziel, n, an in ev:
            if ziel == "menue":
                eigen_menue = eigen_menue or n == name
            elif ziel == "seite":
                idx = i if n == name else self._weiche_index(n)
                if idx is None:
                    continue
                if n == name:
                    tt = t
                    if not an and n in ("MIXER", "CTRL", "ZS3", "PAD"):
                        tt = "L"                     # Fenster-Taste war Ebene: Loslassen ist nie ein Antippen
                else:
                    tt = "P" if an else "L"
                if an:
                    self.tasten_echo(n)
                self._als_seite(self.switch, idx, tt)
            elif ziel == "angetippt":
                self._flash(f"{n}: im Menü nur halten + Taste · ADMIN schließt das Menü")
        if t == "P" and w.wartend:
            self.canvas.after(int(TASTENKARTE_S * 1000), self._tastenkarte_pruefen)
        elif w.ebene_gehalten() is None:
            self._tastenkarte_weg()
        return None if eigen_menue else True

    def _menue_regler(self, i, role, dval):
        """Regler im Menü: Regler 1 = Menü (None zurück), Regler 2–4 (oder jeder mit gehaltener Fenster-Taste) = Seite."""
        w = self._menue_weiche()
        if w is None:
            return None
        ev = w.drehen(role + 1)
        if ev[-1][0] != "seite":
            return None
        for ziel, n, an in ev[:-1]:                     # Druck einer gehaltenen Fenster-Taste nachholen
            idx = self._weiche_index(n)
            if idx is not None:
                self._als_seite(self.switch, idx, "P")
        self._regler_echo(role)
        return self._als_seite(self.zynpot_cb, i, dval)

    def _menue_regler_druck(self, i, params):
        """Regler drücken im Menü: Regler 1 = antippen (Menü), Regler 2–4 wie auf der Seite."""
        w = self._menue_weiche()
        if w is None:
            return None
        ev = w.drehen(i + 1)
        if ev[-1][0] != "seite":
            return None
        for ziel, n, an in ev[:-1]:
            idx = self._weiche_index(n)
            if idx is not None:
                self._als_seite(self.switch, idx, "P")
        return self._als_seite(self.cuia_v5_zynpot_switch, params)

    # ------------------------------------------------------------------
    # EINE Karte für Licht und Tastenkarte
    # ------------------------------------------------------------------
    def karte_letzte_seite(self):
        if self.letzte_seite() == "gesang":
            return self.gesang_karte()
        return self.klang_karte() if self.letzte_seite() == "klang" else self.karte_mischer()

    def karte_menue(self):
        """karte() bei offenem Menü: Menü-Tasten + alles andere wie auf der letzten Seite."""
        tg = self._zg2("tasten")
        w = self._menue_weiche()
        if tg is None or w is None:
            return {}
        texte = {}
        if self.mode == "browse":
            texte = {"LEFT": "◀ Seite", "RIGHT": "▶ Seite", "UP": "▲ blättern", "DOWN": "▼ blättern", "DREH1": "blättern"}
        elif self.mode == "help":
            texte = {"SEL": "weiter"}
        return tg.menue_durchreichen(self.karte_letzte_seite(), tg.menue_karte(texte), gehalten=w.ebene_gehalten())

    def _karte_malen(self, ws, col, karte, nur=None):
        """LEDs aus einer Karte setzen. nur=None: alle 20 (fehlende = aus) · nur=Menge: nur diese Tasten."""
        try:
            from . import dj
            nr = dj.tasten_modul().LED_NR
        except Exception:
            tg = self._zg2("tasten")
            nr = tg.LED_NR if tg is not None else {}
        for name, led_ in nr.items():
            if nur is not None and name not in nur:
                continue
            led = self._led(name) if name in self.LED_INDEX else led_
            if led is None or led >= ws.num_leds:
                continue
            e = karte.get(name)
            rgb = e[1] if e else (0, 0, 0)
            ws.wsleds[led] = col(*(int(x) for x in rgb[:3]))

    # ------------------------------------------------------------------
    # Tasten-Echo und Tastenkarte im Bild
    # ------------------------------------------------------------------
    def tasten_echo(self, name):
        """Was diese Taste hier gerade auslöst – kurz oben (Text aus derselben Karte wie das Licht)."""
        if not self.settings.get("tasten_echo", True):
            return
        try:
            e = self.karte_letzte_seite().get(name)
        except Exception:
            e = None
        if e and e[0]:
            self._flash(f"{name}: {e[0]}")

    def _regler_echo(self, role):
        if not self.settings.get("tasten_echo", True):
            return
        try:
            e = self.karte_letzte_seite().get(f"DREH{role + 1}")
        except Exception:
            e = None
        if e and e[0]:
            self._flash(f"Regler {role + 1}: {e[0]}")

    def _tastenkarte_pruefen(self):
        w = getattr(self, "_weiche", None)
        if w is None or not w.wartend or self.mode not in MENUE_MODI:
            return
        self.tastenkarte_zeichnen(self.karte_menue(), titel=f"{w.ebene_gehalten()} gehalten – so wirken die Tasten")

    def _tastenkarte_weg(self):
        items, self._tk_items = getattr(self, "_tk_items", None) or [], []
        if items:
            try:
                self.canvas.delete(*items)
            except Exception:
                pass

    def tastenkarte_zeichnen(self, karte, titel=""):
        """Die Tasten so, wie sie am V5 sitzen, mit Farbe und Beschriftung aus der Karte (Tag „tastenkarte“)."""
        tg = self._zg2("tasten")
        if tg is None:
            return
        self._tastenkarte_weg()
        echt = self.canvas
        W, H = self._geom()
        items = self._tk_items = []

        class _Mit:                                     # merkt sich jedes Element, damit es gezielt wieder weg kann
            def __getattr__(_s, n):
                f = getattr(echt, n)
                return lambda *a, **k: items.append(f(*a, **k)) or items[-1]
        cv = _Mit()
        tag = ("tastenkarte",)
        bw, bh = min(150, W * 0.17), min(58, H * 0.11)
        x0 = (W - 4 * bw) / 2 - 60
        y0 = max(30, (H - 5 * bh) / 2)
        cv.create_rectangle(x0 - 12, y0 - 34, x0 + 4 * bw + 132, y0 + 5 * bh + 12, fill=P["bg"], outline=P["gold"],
                            width=2, tags=tag)
        cv.create_text(x0, y0 - 18, anchor="w", text=titel, font=self.f_small, fill=P["gold2"], tags=tag)
        for zi, reihe in enumerate(tg.LAGE):
            for si, name in enumerate(reihe):
                e = karte.get(name)
                bx, by = x0 + si * bw, y0 + zi * bh
                rgb = e[1] if e else (0, 0, 0)
                fill = _hex(tuple(min(255, x * 1.4) for x in rgb)) if e else P["card"]
                cv.create_rectangle(bx + 2, by + 2, bx + bw - 2, by + bh - 2, fill=fill, outline=P["line"], tags=tag)
                # Tastenname wie aufgedruckt: die Taste oben links heißt im Bild überall ADMIN (Aufdruck „OPT / ADMIN“),
                # intern weiter MENU – vorher drei Namen für eine Taste (Bedien-Test 7.12.2026)
                cv.create_text(bx + 6, by + 5, anchor="nw", text="ADMIN" if name == "MENU" else name, font=self.f_tiny,
                               fill=P["champ"], tags=tag)
                if e:
                    cv.create_text(bx + bw / 2, by + bh * 0.62, text=str(e[0])[:40], font=self.f_tiny, width=bw - 10,
                                   fill="#ffffff", tags=tag)
        rx = x0 + 4 * bw + 10
        for k in range(4):
            e = karte.get(f"DREH{k + 1}")
            cv.create_text(rx, y0 + 10 + k * bh * 1.2, anchor="nw", text=f"R{k + 1}: {e[0] if e else '–'}", font=self.f_tiny,
                           width=112, fill=P["gold"] if e else P["tx2"], tags=tag)
