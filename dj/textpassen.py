# -*- coding: utf-8 -*-
"""Texte passend machen – für alle Tk-Seiten des DJ-Pults (Menü, WLAN, Bluetooth …).

Misst mit dem echten Tk (tkinter.font), wie breit ein Text wird, bricht ihn auf höchstens n Zeilen um und kürzt den
Rest mit „…“. So steht nie Text über Text oder ragt aus seiner Kachel. Ohne Tk (Tests mit der Attrappe) wird die Breite
geschätzt – eher etwas zu breit, damit es am Gerät sicher passt.
"""

_SCHMAL = set("iIjl1.,:;!·'|")
_HALB = set(" ()[]-–+frt*\"")
_BREIT = set("mwMW%★→▶■●✓⇄")
_schriften = {}
_kaputt = []
_cache = {}


def _schluessel(font):
    return tuple(font) if isinstance(font, list) else font


def _schaetzen(text, font):
    try:
        pt = abs(int(font[1]))
    except Exception:
        pt = 10
    fett = 1.15 if isinstance(font, (tuple, list)) and "bold" in font[2:] else 1.0
    if isinstance(font, (tuple, list)) and "DejaVu" in str(font[0]):
        fett *= 0.9                                    # DejaVu ist etwas schmaler als Audiowide
    b = 0.0
    for c in text:
        b += 0.4 if c in _SCHMAL else 0.7 if c in _HALB else 1.3 if c in _BREIT else \
            1.05 if (c.isupper() or c.isdigit() or ord(c) > 0x2000) else 0.88
    return b * pt * fett


def breite(cv, text, font):
    """Breite in Pixeln."""
    font = _schluessel(font)
    if not _kaputt:
        try:
            import tkinter.font as tf
            f = _schriften.get(font)
            if f is None:
                f = _schriften[font] = tf.Font(root=cv, font=font)
            return f.measure(text)
        except Exception:
            _kaputt.append(True)
    return _schaetzen(text, font)


def zeilenhoehe(cv, font):
    """Abstand zweier Zeilen in Pixeln."""
    font = _schluessel(font)
    if not _kaputt:
        try:
            breite(cv, "", font)
            return _schriften[font].metrics("linespace")
        except Exception:
            pass
    try:
        return int(abs(int(font[1])) * 1.75 + 1)
    except Exception:
        return 18


def passend(cv, text, br, font, zeilen=1):
    """Text auf höchstens `zeilen` Zeilen der Breite `br` umbrechen, sonst am Ende mit … kürzen.
    Gibt den Text mit Zeilenumbrüchen zurück – create_text braucht dann kein width=."""
    text = str(text or "")
    if not text or br <= 0 or zeilen < 1:
        return "" if zeilen < 1 else text
    font = _schluessel(font)
    k = (text, int(br), font, zeilen)
    if k in _cache:
        return _cache[k]
    mess = lambda s: breite(cv, s, font)  # noqa: E731
    aus = []
    voll = False
    absaetze = text.split("\n")
    for ai, absatz in enumerate(absaetze):
        woerter = absatz.split(" ")
        zeile = ""
        wi = 0
        while wi < len(woerter):
            w = woerter[wi]
            probe = (zeile + " " + w) if zeile else w
            if mess(probe) <= br:
                zeile = probe
                wi += 1
                continue
            if not zeile:                             # ein Wort allein ist zu breit: mit Trennstrich teilen
                n = len(w) - 1
                while n > 1 and mess(w[:n] + "-") > br:
                    n -= 1
                zeile, woerter[wi] = (w[:n] + "-", w[n:]) if n > 2 else (w[:max(1, n)], w[max(1, n):])
            aus.append(zeile)
            zeile = ""
            if len(aus) >= zeilen:
                voll = True
                break
        if voll:
            break
        aus.append(zeile)
        if len(aus) >= zeilen and ai < len(absaetze) - 1:
            voll = True
            break
    if voll:
        letzte = aus[zeilen - 1].rstrip(" ,;:–-·")
        while letzte and mess(letzte + "…") > br:
            letzte = letzte[:-1].rstrip(" ,;:–-·")
        aus = aus[:zeilen - 1] + [letzte + "…"]
    out = "\n".join(aus)
    if len(_cache) > 4000:
        _cache.clear()
    _cache[k] = out
    return out


def kuerzen(cv, text, br, font):
    """Eine Zeile, notfalls mit …"""
    return passend(cv, text, br, font, 1)


def knapp(cv, text, br, font):
    """Eine Zeile, Zeichen für Zeichen gekürzt („ALT: Vorverstär…“ statt nur „ALT:…“) – für kurze Beschriftungen."""
    text = str(text or "")
    font = _schluessel(font)
    k = ("knapp", text, int(br), font)
    if k not in _cache:
        t = text
        if breite(cv, t, font) > br:
            while t and breite(cv, t.rstrip(" ,;:–-·") + "…", font) > br:
                t = t[:-1]
            t = t.rstrip(" ,;:–-·") + "…" if t else ""
        _cache[k] = t
    return _cache[k]


def einpassen(cv, text, br, hoehe, font, kleinste=7, max_zeilen=3):
    """Größte Schrift (bis `kleinste` Punkt) suchen, mit der der Text in br × hoehe passt.
    Gibt (font, text, hoehe_in_px) zurück; passt er auch klein nicht, wird er gekürzt."""
    font = list(_schluessel(font)) if isinstance(font, (tuple, list)) else [font, 10]
    groesse = abs(int(font[1]))
    while True:
        f = tuple([font[0], groesse] + list(font[2:]))
        lh = zeilenhoehe(cv, f)
        nz = max(1, min(max_zeilen, int(hoehe // lh)))
        t = passend(cv, text, br, f, nz)
        ganz = all(w in t.replace("\n", " ").split(" ") for w in text.split())   # kein Wort gekürzt oder geteilt
        if ganz or groesse <= kleinste:
            return f, t, (t.count("\n") + 1) * lh
        groesse -= 1
