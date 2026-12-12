# -*- coding: utf-8 -*-
"""
ZynSimple – Stick-Fenster und Speicher-Seite

Stick-Browser (Inhalt von USB-Stick/SD-Karte: Alben und Titel antippen, gesammelt übernehmen, Regler-/Pfeil-
Bedienung) und die 💾 Speicher-Seite (was braucht Platz, mit zwei Tipps frei machen).

Baustein der Mischpult-Oberfläche: zynsimple_screen (screen.py) erbt StickBaustein; die Methoden laufen im
Tk-Hauptfaden mit self = der Oberfläche und dürfen nicht blockieren.
"""

import math
import os
import threading
import time

from .zeichen import P


class StickBaustein:
    """Stick-Fenster und Speicher-Seite."""

    # ------------------------------------------------------------------
    # Stick-Browser: Inhalt von USB-Stick / SD-Karte, Alben und Titel antippen, gesammelt übernehmen
    # ------------------------------------------------------------------
    def open_stick(self, pfad=None, bereich=None):
        """Stick durchblättern (Musik übernehmen) – oder mit bereich („musik“/„aufnahmen“) Eigenes zum Löschen."""
        self.stick = {"pfad": pfad, "daten": None, "wahl": set(), "seite": 0, "fehler": None, "neu": False,
                      "summe": None, "erst": pfad is None, "bereich": bereich, "frage": None, "cur": 0, "start": 0}
        self.mode = "stick"
        self.fokus_i = 0
        self._stick_laden(pfad)
        self.draw_stick()

    def _stick_laden(self, pfad):
        st = self.stick
        st["daten"], st["fehler"], st["pfad"], st["seite"] = None, None, pfad, 0
        st["cur"], st["start"] = 0, 0

        def lauf():
            try:
                from . import dj
                if st.get("bereich"):
                    st["daten"] = dj.speicher_modul().liste(st["bereich"], pfad)
                    st["pfad"] = st["daten"]["pfad"]
                    st["neu"] = True
                    return
                d = dj.stick_modul().liste(pfad)
                # nur ein Stick steckt → gleich hinein
                if pfad is None and len(d["eintraege"]) == 1 and st.get("erst"):
                    st["erst"] = False
                    st["pfad"] = d["eintraege"][0]["pfad"]
                    d = dj.stick_modul().liste(st["pfad"])
                st["daten"] = d
            except Exception as e:
                st["fehler"] = str(e)
            st["neu"] = True
        threading.Thread(target=lauf, daemon=True).start()

    def _stick_summe(self):
        """Größe der Auswahl – im Hintergrund (große Ordner zu zählen dauert, die Bedienung soll nicht hängen)."""
        st = self.stick
        wahl = set(st["wahl"])
        if not wahl:
            st["summe"] = None
            return
        st["summe"] = {"rechnet": True}
        st["summe_nr"] = st.get("summe_nr", 0) + 1
        nr = st["summe_nr"]

        def lauf():
            try:
                from . import dj
                if st.get("bereich"):
                    r = dj.speicher_modul().summe(st["bereich"], wahl)
                else:
                    r = dj.stick_modul().summe(wahl)
            except Exception:
                r = None
            if st.get("summe_nr") == nr:           # nur das Neueste zeigen
                st["summe"] = r
                st["neu"] = True
        threading.Thread(target=lauf, daemon=True).start()

    def _stick_gewaehlt(self, pfad):
        """Gewählt – selbst oder weil ein Ordner darüber gewählt ist."""
        return any(pfad == w or pfad.startswith(w + os.sep) for w in self.stick["wahl"])

    def draw_stick(self):
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        st = self.stick
        from . import dj
        gr = dj.stick_modul().groesse
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        loesch = bool(st.get("bereich"))
        cv.create_text(20, 28, anchor="w", text=("🗑 Musik löschen" if st.get("bereich") == "musik" else "🗑 Aufnahmen löschen")
                       if loesch else "⇩ Musik übernehmen", font=self.f_big, fill=P["rose"] if loesch else P["gold"])
        self._tbtn(W - 170, 8, W - 12, 50, "✕ Schließen", "k_close", font=self.f_small)
        d = st["daten"]
        if st["fehler"] or d is None:
            text = st["fehler"] or "Stick wird gelesen …"
            cv.create_text(W / 2, H / 2, text=text, font=self.f_mid, fill=P["rose"] if st["fehler"] else P["tx2"],
                           width=W - 80, justify="center")
            if st["fehler"]:
                self._tbtn(W / 2 - 110, H / 2 + 40, W / 2 + 110, H / 2 + 90, "⟳ Nochmal", "k_neu", font=self.f_small)
            return
        cv.create_text(20, 66, anchor="w", text=self._clip_text(d["name"], W - 40, self.f_small), font=self.f_small,
                       fill=P["tx2"])
        zeilen = []
        if loesch:
            zeilen.append(("hoch", None))       # ganz oben: zurück zur Speicher-Übersicht
        elif d["eltern"] is not None and not (d["eltern"] == "" and dj.sticks_anzahl_gepuffert() <= 1):
            zeilen.append(("hoch", None))
        zeilen += [("eintrag", e) for e in d["eintraege"]]
        y0, y1 = 84, H - 74
        rh = max(46, int(H / 9.5))
        pro = max(1, int((y1 - y0) // rh))
        seiten = max(1, math.ceil(len(zeilen) / pro))
        # Liste rollt zeilenweise mit dem Cursor mit (statt seitenweise umzuschalten)
        st["n_zeilen"], st["pro"] = len(zeilen), pro
        ziel = st.pop("ziel_pfad", None)        # nach „hoch“: der Cursor steht wieder auf dem Ordner, aus dem man kam
        if ziel:
            for i, (a_, e_) in enumerate(zeilen):
                if a_ == "eintrag" and e_["pfad"] == ziel:
                    st["cur"] = i
                    break
        cur = st.get("cur", 0)
        start = min(st.get("start", 0), max(0, len(zeilen) - pro))
        if cur < len(zeilen):
            if cur < start:
                start = cur
            elif cur >= start + pro:
                start = cur - pro + 1
        st["start"] = max(0, start)
        st["seite"] = st["start"] // pro
        st["zeilen_rect"] = {}
        st["zeilen_art"] = [(a, e) for a, e in zeilen]
        if not d["eintraege"] and loesch:
            cv.create_text(W / 2, (y0 + y1) / 2, text="Hier ist nichts (mehr).", font=self.f_mid, fill=P["tx2"])
        elif not d["eintraege"]:
            diag = d.get("diagnose") or ["Hier ist keine Musik (mp3, flac, wav, m4a, ogg …)"]
            cv.create_text(W / 2, y0 + 40, text="Keine Musik gefunden – das sieht der Zynthian:" if d.get("diagnose")
                           else "", font=self.f_mid, fill=P["gold"])
            cv.create_text(W / 2, (y0 + y1) / 2 + 10, text="\n\n".join(diag), font=self.f_small, fill=P["champ"],
                           width=W - 80, justify="center")
            self._tbtn(W / 2 - 110, y1 - 52, W / 2 + 110, y1 - 4, "⟳ Nochmal suchen", "k_neu", font=self.f_small)
        for k, (art, e) in enumerate(zeilen[st["start"]:st["start"] + pro]):
            ya, yb = y0 + k * rh + 2, y0 + (k + 1) * rh - 2
            st["zeilen_rect"][st["start"] + k] = (14, ya, W - 14, yb)
            if art == "hoch":
                self._tbtn(14, ya, W - 14, yb, "⟵  zurück zum Speicher" if loesch and d.get("eltern") is None
                           else "⟵  eine Ebene hoch", "k_hoch", font=self.f_small)
                continue
            an = self._stick_gewaehlt(e["pfad"])
            self.rrect(14, ya, W - 14, yb, 12, fill="#2a2014" if an else P["card"],
                       outline=P["gold"] if an else P["line"], width=2 if an else 1)
            # Auswahl-Kästchen
            bw = yb - ya - 8
            self.rrect(22, ya + 4, 22 + bw, yb - 4, 8, fill=P["gold"] if an else P["card2"],
                       outline=P["gold"] if an else P["gold_dim"], width=2)
            cv.create_text(22 + bw / 2, (ya + yb) / 2, text="✓" if an else "", font=self.f_mid, fill=P["black"])
            self.trk_hits.append((14, ya, 30 + bw, yb, "k_wahl", e["pfad"]))
            # Name und Angaben
            tx = 36 + bw
            name = ("▸ " if e["ordner"] else "♪ ") + e["name"]
            cv.create_text(tx, ya + (yb - ya) * 0.36, anchor="w", font=self.f_small, fill=P["champ"],
                           text=self._clip_text(name, W - tx - 70, self.f_small))
            info = (f"{e['titel']} Titel · " if e["ordner"] else "") + gr(e["bytes"])
            if e["da"] and e["da"] >= e["titel"]:
                info += " · ✓ schon auf dem Zynthian"
            elif e["da"]:
                info += f" · {e['da']} schon da"
            cv.create_text(tx, ya + (yb - ya) * 0.72, anchor="w", font=self.f_tiny,
                           fill=P["emerald"] if e["da"] and e["da"] >= e["titel"] else P["tx2"], text=info)
            if e["ordner"]:
                cv.create_text(W - 34, (ya + yb) / 2, text="›", font=self.f_big, fill=P["gold"])
                self.trk_hits.append((30 + bw, ya, W - 14, yb, "k_auf", e["pfad"]))
            else:
                self.trk_hits.append((30 + bw, ya, W - 14, yb, "k_wahl", e["pfad"]))
        # Leiste unten
        by0, by1 = H - 64, H - 10
        bx = 14
        if seiten > 1:
            self._tbtn(bx, by0, bx + 56, by1, "▲", "k_seite", -1, font=self.f_small)
            bis = min(len(zeilen), st["start"] + pro)
            cv.create_text(bx + 92, (by0 + by1) / 2, text=f"{st['start'] + 1}–{bis}\nvon {len(zeilen)}", font=self.f_tiny,
                           fill=P["tx2"], justify="center")
            self._tbtn(bx + 128, by0, bx + 184, by1, "▼", "k_seite", 1, font=self.f_small)
            bx += 196
        leiste_ab = len(self.trk_hits)
        self._tbtn(bx, by0, bx + 130, by1, "Alle hier", "k_alle", font=self.f_small)
        bx += 138
        su = st.get("summe")
        if st["wahl"]:
            self._tbtn(bx, by0, bx + 100, by1, "Nichts", "k_nichts", font=self.f_small)
            bx += 108
        lw = 230
        if su and su.get("rechnet"):
            cv.create_text((bx + W - lw - 20) / 2, (by0 + by1) / 2, text="zähle …", font=self.f_tiny, fill=P["tx2"])
        elif su:
            txt = f"{su['titel']} Titel · {gr(su['bytes'])}" + (f"\n{su['neu']} neu" if su["da"] else "")
            cv.create_text((bx + W - lw - 20) / 2, (by0 + by1) / 2, text=txt, font=self.f_tiny, fill=P["champ"],
                           justify="center")
        else:
            cv.create_text((bx + W - lw - 20) / 2, (by0 + by1) / 2, text="Alben/Titel antippen ☐",
                           font=self.f_tiny, fill=P["tx2"])
        knopf = "🗑 Löschen" if loesch else "⇩ Übernehmen"
        if loesch and st.get("frage") and time.monotonic() < st["frage"]:
            self._tbtn(W - lw - 14, by0, W - 14, by1, "Wirklich löschen?", "k_los", fill=P["rose"], fg="#ffffff",
                       font=self.f_small)
        elif st["wahl"]:
            self._tbtn(W - lw - 14, by0, W - 14, by1, knopf, "k_los", fill=P["rose"] if loesch else P["gold"],
                       fg="#ffffff" if loesch else P["black"], font=self.f_mid)
        else:
            self.rrect(W - lw - 14, by0, W - 14, by1, 14, fill=P["card"], outline=P["line"])
            cv.create_text(W - lw / 2 - 14, (by0 + by1) / 2, text=knopf, font=self.f_mid, fill=P["tx2"])
        # Knöpfe unten (ohne ▲ ▼ – das macht der Cursor selbst) für die Bedienung mit Regler/Pfeilen
        st["leiste"] = [h for h in self.trk_hits[leiste_ab:] if h[4] != "k_seite"]
        self._stick_rahmen()

    # ---- Bedienung mit Regler/Pfeilen: Cursor über die Zeilen, dann die Knöpfe unten; nur der Rahmen wandert
    def _stick_rahmen(self):
        st = self.stick
        self.canvas.delete("fokusrahmen")
        if not getattr(self, "fokus_aktiv", False) or not st.get("daten"):
            return
        cur, n = st.get("cur", 0), st.get("n_zeilen", 0)
        if cur < n:
            r = st.get("zeilen_rect", {}).get(cur)
        else:
            leiste = st.get("leiste") or []
            r = leiste[min(cur - n, len(leiste) - 1)][:4] if leiste else None
        if r:
            x0, y0, x1, y1 = r
            self.rrect(x0 - 3, y0 - 3, x1 + 3, y1 + 3, 12, fill="", outline=P["gold2"], width=4, tags="fokusrahmen")

    def stick_nav(self, was):
        """was: +1/-1 (Regler, ▲▼), "LEFT", "RIGHT", "SEL"."""
        st = self.stick
        if not st.get("daten"):
            return
        if not getattr(self, "fokus_aktiv", False):
            self.fokus_aktiv = True
            return self._stick_rahmen()
        n, leiste = st.get("n_zeilen", 0), st.get("leiste") or []
        gesamt = n + len(leiste)
        cur = max(0, min(st.get("cur", 0), gesamt - 1))   # nie negativ, auch bei leerer Liste
        za = st.get("zeilen_art") or []                 # fehlt, solange die Liste noch nie gezeichnet wurde
        zeile = za[cur] if 0 <= cur < min(n, len(za)) else None
        if was in (1, -1):
            neu = max(0, min(gesamt - 1, cur + was))
            if neu == cur:
                return
            st["cur"] = neu
            alt_start = st.get("start", 0)
            if neu < n and not (alt_start <= neu < alt_start + st.get("pro", 1)):
                return self.draw_stick()            # Liste rollt um eine Zeile
            return self._stick_rahmen()             # sonst wandert nur der Rahmen
        if was == "LEFT":
            if cur >= n and cur > n:
                st["cur"] = cur - 1
                return self._stick_rahmen()
            return self._stick_hoch()
        if was == "RIGHT":
            if cur >= n:
                st["cur"] = max(0, min(gesamt - 1, cur + 1))
                return self._stick_rahmen()
            if zeile and zeile[0] == "eintrag" and zeile[1]["ordner"]:
                return self._stick_tippen("k_auf", zeile[1]["pfad"])
            return
        if was == "SEL":
            if cur >= n:
                h = leiste[cur - n]
                return self._stick_tippen(h[4], h[5])
            if not zeile:
                return
            if zeile[0] == "hoch":
                return self._stick_hoch()
            return self._stick_tippen("k_wahl", zeile[1]["pfad"])

    def _stick_tippen(self, art, extra):
        class E:
            pass
        e = E()
        self.trk_hits = [(0, 0, 10, 10, art, extra)]
        e.x, e.y = 5, 5
        self.stick_press(e)

    def stick_press(self, ev):
        h = None
        for hh in reversed(getattr(self, "trk_hits", [])):
            if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]:
                h = hh
                break
        if not h:
            return
        art, extra = h[4], h[5]
        st = self.stick
        if art == "k_close":
            return self.close_stick()
        if art == "k_neu":
            self._stick_laden(st["pfad"])
        elif art == "k_hoch":
            self._stick_hoch()
        elif art == "k_auf":
            self.fokus_i = 0
            self._stick_laden(extra)
        elif art == "k_seite":
            pro = st.get("pro", 1)
            st["start"] = max(0, min(st.get("n_zeilen", 0) - pro, st.get("start", 0) + extra * pro))
            st["cur"] = st["start"]
        elif art == "k_wahl":
            from . import dj
            st["frage"] = None
            if st.get("bereich"):
                sp = dj.speicher_modul()
                st["wahl"] = set(sp.abwaehlen(st["bereich"], st["wahl"], extra) if self._stick_gewaehlt(extra)
                                 else sp.waehlen(st["wahl"], extra))
            else:
                sm = dj.stick_modul()
                if self._stick_gewaehlt(extra):
                    st["wahl"] = set(sm.abwaehlen(st["wahl"], extra))
                else:
                    st["wahl"] = set(sm.waehlen(st["wahl"], extra))
            self._stick_summe()
        elif art == "k_alle":
            for e in (st["daten"] or {}).get("eintraege", []):
                if not self._stick_gewaehlt(e["pfad"]):
                    st["wahl"].add(e["pfad"])
            self._stick_summe()
        elif art == "k_nichts":
            st["wahl"].clear()
            st["summe"] = None
        elif art == "k_los" and st.get("bereich"):
            # Löschen: erst nachfragen (4 s), beim zweiten Tipp wirklich
            if not (st.get("frage") and time.monotonic() < st["frage"]):
                st["frage"] = time.monotonic() + 4
            else:
                st["frage"] = None
                auswahl, bereich = sorted(st["wahl"]), st["bereich"]
                st["wahl"], st["summe"] = set(), None

                def weg():
                    try:
                        from . import dj
                        res = dj.speicher_modul().loeschen(bereich, auswahl)
                        self.spaet_meldung = res["text"]
                    except Exception as e:
                        self.spaet_meldung = str(e)
                    self._stick_laden(st["pfad"])
                threading.Thread(target=weg, daemon=True).start()
        elif art == "k_los":
            from . import start_import
            auswahl = sorted(st["wahl"])
            try:
                from . import dj
                dj.stick_modul().auswahl_vorbereiten(auswahl)      # prüft Platz, bevor es losgeht
            except Exception as e:
                self._flash(str(e))
                return
            start_import(self.zyngui, auswahl=auswahl)
            return
        self.draw_stick()

    def _stick_hoch(self):
        d = self.stick.get("daten") or {}
        if self.stick.get("bereich"):
            if d.get("eltern"):
                self.fokus_i = 0
                von = self.stick.get("pfad")
                self._stick_laden(d["eltern"])
                self.stick["ziel_pfad"] = von
                return self.draw_stick()
            return self.open_speicher()
        if d.get("eltern") is None:
            return self.close_stick()
        if d.get("eltern") == "":
            try:
                from . import dj
                if dj.sticks_anzahl_gepuffert() <= 1:
                    return self.close_stick()
            except Exception:
                return self.close_stick()
        self.fokus_i = 0
        von = self.stick.get("pfad")
        self._stick_laden(d["eltern"] or None)
        self.stick["ziel_pfad"] = von
        self.draw_stick()

    # ------------------------------------------------------------------
    # 💾 Speicher: was braucht Platz – mit zwei Tipps frei machen
    # ------------------------------------------------------------------

    def open_speicher(self):
        alt = getattr(self, "speicher", {}) or {}
        self.speicher = {"daten": alt.get("daten"), "fehler": None, "neu": False, "frage": None, "laeuft": None}
        self.mode = "speicher"
        self.fokus_i = 0
        self._speicher_laden()
        self.draw_speicher()

    def _speicher_laden(self, frisch=False):
        sp = self.speicher

        def lauf():
            try:
                from . import dj
                m = dj.speicher_modul()
                sp["daten"], sp["platte"], sp["fehler"] = m.bereiche(frisch), m.platte(), None
            except Exception as e:
                sp["fehler"] = str(e)
            sp["neu"] = True
        threading.Thread(target=lauf, daemon=True).start()

    def close_speicher(self):
        self.mode = "mix"
        self.sig = None

    def draw_speicher(self):
        cv = self.canvas
        cv.delete("all")
        self.trk_hits = []
        W, H = self._geom()
        sp = self.speicher
        from . import dj
        gr = dj.speicher_modul().groesse
        cv.create_rectangle(0, 0, W, H, fill=P["bg"], outline="")
        cv.create_text(20, 28, anchor="w", text="💾 Speicher", font=self.f_big, fill=P["gold"])
        self._tbtn(W - 170, 8, W - 12, 50, "✕ Schließen", "s_close", font=self.f_small)
        pl = sp.get("platte") or {}
        if pl.get("gesamt"):
            # Balken: belegt / frei
            x0, x1, y = 20, W - 20, 66
            anteil = pl["belegt"] / pl["gesamt"]
            self.rrect(x0, y, x1, y + 14, 7, fill=P["card2"], outline=P["line"])
            voll = P["rose"] if pl["frei"] < 3 * 2 ** 30 else P["gold"]
            self.rrect(x0, y, x0 + max(14, (x1 - x0) * anteil), y + 14, 7, fill=voll, outline="")
            cv.create_text(x0, y + 28, anchor="w", font=self.f_small, fill=P["champ"],
                           text=f"{gr(pl['frei'])} frei von {gr(pl['gesamt'])}")
            if pl["frei"] < 3 * 2 ** 30:
                cv.create_text(x1, y + 28, anchor="e", font=self.f_tiny, fill=P["rose"],
                               text="knapp – Updates brauchen bis zu 1,5 GB")
        if sp.get("fehler") or sp.get("daten") is None:
            cv.create_text(W / 2, H / 2, text=sp.get("fehler") or "Wird gemessen …", font=self.f_mid,
                           fill=P["rose"] if sp.get("fehler") else P["tx2"], width=W - 80, justify="center")
            return
        liste = sp["daten"]
        y0, y1 = 112, H - 12
        if not liste:
            cv.create_text(W / 2, (y0 + y1) / 2, text="Nichts zum Aufräumen gefunden.", font=self.f_mid, fill=P["tx2"])
            return
        rh = min(max(58, int(H / 7.5)), (y1 - y0) / len(liste))
        for k, b in enumerate(liste):
            ya, yb = y0 + k * rh + 3, y0 + (k + 1) * rh - 3
            self.rrect(14, ya, W - 14, yb, 12, fill=P["card"], outline=P["line"])
            bw = 230
            cv.create_text(28, ya + (yb - ya) * 0.34, anchor="w", font=self.f_small, fill=P["champ"],
                           text=self._clip_text(f"{b['name']}  ·  {gr(b['bytes'])}", W - bw - 60, self.f_small))
            cv.create_text(28, ya + (yb - ya) * 0.72, anchor="w", font=self.f_tiny, fill=P["tx2"],
                           text=self._clip_text(b["text"], W - bw - 60, self.f_tiny))
            bx0, bx1 = W - bw - 22, W - 22
            if sp.get("laeuft") == b["id"]:
                cv.create_text((bx0 + bx1) / 2, (ya + yb) / 2, text="Wird gelöscht …", font=self.f_small, fill=P["gold"])
            elif b["art"] == "durchsehen":
                self._tbtn(bx0, ya + 6, bx1, yb - 6, "Durchsehen ›", "s_auf", b["id"], font=self.f_small)
            elif b["leer"]:
                cv.create_text((bx0 + bx1) / 2, (ya + yb) / 2, text="leer", font=self.f_small, fill=P["tx2"])
            elif sp.get("frage") and sp["frage"][0] == b["id"] and time.monotonic() < sp["frage"][1]:
                self._tbtn(bx0, ya + 6, bx1, yb - 6, "Wirklich leeren?", "s_leeren", b["id"], fill=P["rose"],
                           fg="#ffffff", font=self.f_small)
            else:
                self._tbtn(bx0, ya + 6, bx1, yb - 6, "🗑 Leeren", "s_leeren", b["id"], font=self.f_small)

    def speicher_press(self, ev):
        h = None
        for hh in reversed(getattr(self, "trk_hits", [])):
            if hh[0] <= ev.x <= hh[2] and hh[1] <= ev.y <= hh[3]:
                h = hh
                break
        if not h:
            return
        art, extra = h[4], h[5]
        sp = self.speicher
        if art == "s_close":
            return self.close_speicher()
        if art == "s_auf":
            return self.open_stick(None, bereich=extra)
        if art == "s_leeren":
            if not (sp.get("frage") and sp["frage"][0] == extra and time.monotonic() < sp["frage"][1]):
                sp["frage"] = (extra, time.monotonic() + 4)
            else:
                sp["frage"], sp["laeuft"] = None, extra

                def weg():
                    try:
                        from . import dj
                        self.spaet_meldung = dj.speicher_modul().leeren(extra)["text"]
                    except Exception as e:
                        self.spaet_meldung = str(e)
                    sp["laeuft"] = None
                    self._speicher_laden(frisch=True)
                threading.Thread(target=weg, daemon=True).start()
        self.draw_speicher()

    def close_stick(self):
        self.mode = "mix"
        self.sig = None
