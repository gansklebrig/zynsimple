# -*- coding: utf-8 -*-
"""
ZynSimple – Playlist abspielen (Übergabe ans DJ-Pult)

♫-Seite: Playlists aus der Mixxx-Bibliothek zeigen; die gewählte wird für Auto-DJ hinterlegt und das DJ-Pult
gestartet (Schreiben im Hintergrund-Faden).

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt PlaylistBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import math
import os
import threading
import time

from .zeichen import P


class PlaylistBaustein:
    """Playlist abspielen (Übergabe ans DJ-Pult)."""

    # ------------------------------------------------------------------
    # ♫ Playlist abspielen: Playlists aus der Mixxx-Bibliothek → DJ-Pult mit Auto-DJ
    # ------------------------------------------------------------------
    def open_playlists(self):
        self.mode = "playlists"
        self.fokus_i = 0
        pl = self.pl = {"liste": None, "zufall": False, "fehler": None, "neu": False}

        def lauf():                     # Mixxx-Datenbank (sqlite, kann gesperrt sein) – nie im Tk-Faden
            try:
                from . import dj
                pl["liste"] = dj.zentrale_modul().playlists()
            except Exception as e:
                pl["fehler"] = str(e)
            pl["neu"] = True
        threading.Thread(target=lauf, name="zs-playlists", daemon=True).start()
        self.draw_playlists()

    def draw_playlists(self):
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        pl = self.pl
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(20, 28, anchor="w", text="♫ Playlist abspielen", font=self.f_big, fill=P["gold"])
        self._tbtn(W - 170, 8, W - 12, 50, "✕ Schließen", "p_close", font=self.f_small)
        self._tbtn(W - 400, 8, W - 180, 50, ("🔀 zufällig: an" if pl["zufall"] else "🔀 zufällig: aus"), "p_zufall",
                   font=self.f_small, outline=P["gold"] if pl["zufall"] else None)
        liste = pl.get("liste") or []
        if not liste:
            text = pl.get("fehler") or ("Playlists werden gelesen …" if pl.get("liste") is None else None) or ("Noch keine Playlists.\n\nAm PC in der Zynthian-Zentrale (" + self._zentrale_adresse() +
                                        ") unter ♪ Musik Titel wählen → „＋ In Playlist“.")
            cv.create_text(W / 2, H / 2, text=text, font=self.f_mid, fill=P["tx2"], width=W - 80, justify="center")
            return
        cols = 2 if len(liste) > 4 else 1
        rows = max(1, min(6, math.ceil(len(liste) / cols)))
        gw, gh = (W - 24) / cols, (H - 90) / rows
        for k, e in enumerate(liste[:cols * rows]):
            x0, y0 = 12 + (k % cols) * gw, 64 + (k // cols) * gh
            self._tbtn(x0 + 4, y0 + 4, x0 + gw - 4, y0 + gh - 4, "▶ " + e["name"], "p_spielen", e["id"],
                       sub=f"{e['anzahl']} Titel", font=self.f_small)
        cv.create_text(W / 2, H - 12, text="startet das DJ-Pult – Auto-DJ spielt die Titel und blendet über · "
                       "ALT + PAD im DJ-Pult = Auto-DJ aus", font=self.f_tiny, fill=P["tx2"])

    def playlists_press(self, ev):
        h = None
        for hh in reversed(getattr(self, "trk_hits", [])):
            if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]:
                h = hh
                break
        if not h:
            return
        art, extra = h[4], h[5]
        if art == "p_close":
            self.mode, self.sig = "mix", None
            return
        if art == "p_zufall":
            self.pl["zufall"] = not self.pl["zufall"]
            return self.draw_playlists()
        if art == "p_spielen":
            # Auftrag fürs DJ-Pult atomar schreiben (im Hintergrund – die Karte darf hier nie warten lassen), danach starten
            auftrag = {"playlist": int(extra), "zufall": self.pl["zufall"], "t": int(time.time())}

            def schreiben():  # hintergrund
                from . import dj, sicher
                z = dj.zentrale_modul()
                os.makedirs(z.DATEN, exist_ok=True)
                sicher.json_schreiben(z.AUTODJ_START, auftrag, sichern=False)

            def fertig(ok, fehler):
                if not ok:
                    return self._flash(f"Playlist: {fehler}")
                from . import start_dj
                start_dj(self.zyngui)
            from . import hintergrund
            hintergrund.ausfuehren(schreiben, fertig, name="zs-autodj")
