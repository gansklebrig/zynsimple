# -*- coding: utf-8 -*-
"""
ZynSimple – flüssig zeichnen: nur ändern, was sich geändert hat

Viele Seiten zeichnen der Einfachheit halber bei jeder Änderung alles neu (canvas.delete("all") + create_*). Auf dem
Zynthian sieht man das: das Bild „blinkt“ bei jedem Tipp, weil hunderte Elemente weggeworfen und neu gebaut werden.

Hier bleibt das Zeichnen genauso einfach, nur flüssig:

    from . import glatt
    with glatt.Zeichnung(self, "klang") as z:     # self.canvas zeigt solange auf eine Aufnahme
        ... wie immer zeichnen (cv = self.canvas; cv.create_text(...); self.rrect(...)) ...

Am Ende vergleicht der Abgleich die neue Liste mit der vorigen: gleiche Elemente bleiben stehen, verschobene bekommen
coords(), geänderte itemconfig() – nur wirklich Neues wird angelegt (an der richtigen Stelle der Stapelfolge), Übriges
gelöscht. Ändert sich der Aufbau stark (andere Seite), wird einmal ganz neu gezeichnet.

Gilt für alle neuen Seiten und Apps: nie bei jedem Tipp alles löschen (siehe Skill „Flüssig“).
"""
import logging

log = logging.getLogger("zynsimple")

ARTEN = ("text", "rectangle", "oval", "line", "polygon", "arc")


class _Aufnahme:
    """Steht beim Zeichnen anstelle des Canvas: merkt sich jedes create_* (Art, Punkte, Optionen)."""

    def __init__(self, cv):
        self._cv = cv
        self.liste = []

    def _neu(self, art, args, kw):
        if len(args) == 1 and isinstance(args[0], (list, tuple)):
            args = tuple(args[0])
        self.liste.append((art, tuple(float(a) for a in args), kw))
        return -len(self.liste)                      # Platzhalter-Nummer (nur für „del“ o. ä.)

    def create_text(self, *a, **kw):
        return self._neu("text", a, kw)

    def create_rectangle(self, *a, **kw):
        return self._neu("rectangle", a, kw)

    def create_oval(self, *a, **kw):
        return self._neu("oval", a, kw)

    def create_line(self, *a, **kw):
        return self._neu("line", a, kw)

    def create_polygon(self, *a, **kw):
        return self._neu("polygon", a, kw)

    def create_arc(self, *a, **kw):
        return self._neu("arc", a, kw)

    def delete(self, *a):
        pass                                         # beim Abgleich erledigt

    def __getattr__(self, n):
        return getattr(self._cv, n)


def _anlegen(cv, art, p, kw):
    return getattr(cv, "create_" + art)(*p, **kw)


def abgleichen(cv, alt, neu, schwelle=0.55):
    """alt: [(id, art, punkte, optionen)] vom letzten Mal (oder None) · neu: [(art, punkte, optionen)].
    → neue Liste mit ids. Zeichnet nur, was sich geändert hat."""
    gueltig = bool(alt)
    if gueltig:
        try:                                         # wurde zwischendurch alles gelöscht (andere Seite)?
            gueltig = cv.type(alt[0][0]) is not None and cv.type(alt[-1][0]) is not None
        except Exception:
            gueltig = False
    if gueltig:                                      # ganz anderer Aufbau (andere Seite)? dann einmal neu
        arten_alt = {}
        for a in alt:
            arten_alt[a[1]] = arten_alt.get(a[1], 0) + 1
        gleich = 0
        for n in neu:
            if arten_alt.get(n[0], 0) > 0:
                arten_alt[n[0]] -= 1
                gleich += 1
        if gleich < schwelle * max(len(alt), len(neu)):
            gueltig = False
    if not gueltig:
        try:
            cv.delete("all")
        except Exception:
            pass
        return [(_anlegen(cv, art, p, kw), art, p, kw) for art, p, kw in neu]
    # 1) Unverändertes wiederfinden (gleiche Art, Punkte, Optionen) – egal, an welcher Stelle es jetzt steht
    def schl(art, p, kw):
        return (art, p, tuple(sorted((k, repr(v)) for k, v in kw.items())))
    frei = {}
    for k, a in enumerate(alt):
        frei.setdefault(schl(a[1], a[2], a[3]), []).append(k)
    zuordnung = [None] * len(neu)
    benutzt = set()
    for k, (art, p, kw) in enumerate(neu):
        lst = frei.get(schl(art, p, kw))
        if lst:
            j = lst.pop(0)
            zuordnung[k] = j
            benutzt.add(j)
    # 2) Übriges der Reihe nach an Übriges derselben Art (verschieben/umfärben statt neu bauen)
    rest_alt = {}
    for k, a in enumerate(alt):
        if k not in benutzt:
            rest_alt.setdefault((a[1], frozenset(a[3])), []).append(k)
    for k, (art, p, kw) in enumerate(neu):
        if zuordnung[k] is None:
            lst = rest_alt.get((art, frozenset(kw)))
            if lst:
                zuordnung[k] = lst.pop(0)
                benutzt.add(zuordnung[k])
    # 3) Anwenden, Stapelfolge wie in der neuen Liste
    out = []
    vorher_id, vorher_alt = None, -1
    for k, (art, p, kw) in enumerate(neu):
        j = zuordnung[k]
        if j is not None:
            a = alt[j]
            i = a[0]
            if a[2] != p:
                cv.coords(i, *p)
            diff = {s: v for s, v in kw.items() if a[3].get(s) != v}
            if diff:
                cv.itemconfig(i, **diff)
            falsch = j < vorher_alt
            vorher_alt = max(vorher_alt, j)
        else:
            i = _anlegen(cv, art, p, kw)
            falsch = True
        if falsch:
            try:
                if vorher_id is not None:
                    cv.tag_raise(i, vorher_id)
                else:
                    cv.tag_lower(i)
            except Exception:
                pass
        out.append((i, art, p, kw))
        vorher_id = i
    for k, a in enumerate(alt):
        if k not in benutzt:
            try:
                cv.delete(a[0])
            except Exception:
                pass
    return out


class Zeichnung:
    """with Zeichnung(seite, "name"): … – während des Blocks zeichnet seite.canvas in eine Aufnahme."""

    def __init__(self, seite, name):
        self.s = seite
        self.name = name

    def __enter__(self):
        self.echt = self.s.canvas
        self.auf = _Aufnahme(self.echt)
        self.s.canvas = self.auf
        return self

    def __exit__(self, typ, wert, tb):
        self.s.canvas = self.echt
        if typ is not None:
            return False                             # Fehler beim Zeichnen: nichts verändern, weiterreichen
        merker = self.s.__dict__.setdefault("_glatt", {})
        try:
            merker[self.name] = abgleichen(self.echt, merker.get(self.name), self.auf.liste)
        except Exception as e:
            log.warning(f"Flüssig zeichnen ({self.name}): {e} – zeichne neu")
            merker[self.name] = abgleichen(self.echt, None, self.auf.liste)
        return False


def vergessen(seite, name=None):
    """Beim Verlassen einer Seite: nächstes Mal ganz neu."""
    m = seite.__dict__.get("_glatt") or {}
    if name is None:
        m.clear()
    else:
        m.pop(name, None)
