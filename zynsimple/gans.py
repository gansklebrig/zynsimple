# -*- coding: utf-8 -*-
"""
Nacht-Bild: Während der Nacht-Analyse sitzt im Mischpult eine schick behängte Gans mit Kopfhörer, hört jeden Titel
an und schiebt ihn ins passende Fach im Regal. Daneben ganz schlicht: welcher Titel, wie viele von allen, ein Balken.

Nur Tk-Grundformen (Linien, Ovale, Vielecke), etwa 120 Teile, 8 Bilder pro Sekunde – kostet kaum Rechenzeit.
Farben aus der Glut-Familie, kein Blau.
"""
import math

GANS = "#f3e9d8"
GANS2 = "#d9cbb2"
SCHNABEL = "#ff9000"
GOLD = "#e8b04a"
GOLD2 = "#ffd98a"
DUNKEL = "#1d1712"
SAMT = "#6b2a7a"
RUBIN = "#e5484d"
KISTE = "#3a2a1a"
KISTE2 = "#5a4524"


def _ov(cv, x, y, rx, ry, **kw):
    return cv.create_oval(x - rx, y - ry, x + rx, y + ry, **kw)


def zeichnen(cv, x0, y0, w, h, t, kisten=("8A", "124", "♫"), arbeitet=True):
    """kisten: Aufschriften der oberen drei Fächer (unten: 9A, 128, ★)."""
    """Szene in das Rechteck (x0, y0, w, h) zeichnen. t = Zeit in Sekunden (für die Bewegung)."""
    s = min(w / 420.0, h / 400.0)
    gx, gy = x0 + w * 0.25, y0 + h * 0.80            # Fußpunkt der Gans

    def P(dx, dy):
        return gx + dx * s, gy + dy * s

    takt = math.sin(t * 2 * math.pi * 1.05) if arbeitet else 0.0   # Kopfnicken zur Musik (~63 BPM)
    nick = takt * 4

    # Boden und Schatten
    cv.create_line(x0 + 10, gy + 4 * s, x0 + w - 10, gy + 4 * s, fill=KISTE, width=2)
    _ov(cv, *P(0, 2), 70 * s, 9 * s, fill="#15110d", outline="")

    # Regal (rechts): zwei Böden mit je drei Fächern – jedes Fach eine Ordnung (Tonart, Tempo, Stimmung)
    zyklus = 3.2
    phase = (t % zyklus) / zyklus
    ziel = int(t // zyklus) % 6
    rx0, rx1 = gx + 104 * s, gx + 318 * s
    ry1 = gy                                          # Regal steht auf dem Boden
    ry0 = gy - 200 * s
    fw, fh = (rx1 - rx0) / 3, (ry1 - ry0) / 2
    cv.create_rectangle(rx0 - 6 * s, ry0 - 6 * s, rx1 + 6 * s, ry1, fill=KISTE, outline="#6a5232", width=2)
    fach_mitte = []
    for i in range(6):
        zeile, spalte = divmod(i, 3)
        fx0, fy0 = rx0 + spalte * fw, ry0 + zeile * fh
        voll = i == ziel and phase > 0.78
        cv.create_rectangle(fx0 + 3 * s, fy0 + 3 * s, fx0 + fw - 3 * s, fy0 + fh - 3 * s, fill=KISTE2 if voll else "#241a12",
                            outline=GOLD if voll else KISTE, width=2 if voll else 1)
        # Platten-Rücken, leicht schräg – je Fach ein paar, im Fach, das gerade dran war, eine mehr
        n = 3 + (i * 2) % 4 + (1 if voll else 0)
        for k in range(n):
            bx = fx0 + 10 * s + k * 7 * s
            if bx > fx0 + fw - 12 * s:
                break
            farbe = (GOLD, RUBIN, SAMT, "#0b0908", SCHNABEL)[(i + k) % 5]
            cv.create_line(bx, fy0 + fh - 6 * s, bx + 3 * s, fy0 + 26 * s, fill=farbe, width=max(2, int(5 * s)))
        lab = kisten[i % len(kisten)] if i < len(kisten) else ("9A", "128", "★")[i - 3] if i >= 3 else ""
        cv.create_rectangle(fx0 + fw / 2 - 18 * s, fy0 + 6 * s, fx0 + fw / 2 + 18 * s, fy0 + 20 * s, fill="#0b0908", outline="")
        cv.create_text(fx0 + fw / 2, fy0 + 13 * s, text=lab, fill=GOLD2 if voll else GOLD, font=("DejaVu Sans", max(7, int(10 * s)), "bold"))
        fach_mitte.append((fx0 + fw * 0.7, fy0 + fh * 0.55))

    # Beine und Füße
    for dx in (-18, 14):
        cv.create_line(*P(dx, -46), *P(dx + 2, -6), fill=SCHNABEL, width=max(3, int(6 * s)))
        cv.create_polygon(*P(dx - 10, 0), *P(dx + 2, -8), *P(dx + 18, 0), fill=SCHNABEL, outline="")

    # Körper mit Schwanz
    cv.create_polygon(*P(-78, -92), *P(-104, -118), *P(-72, -112), fill=GANS2, outline="")
    _ov(cv, *P(-6, -88), 76 * s, 56 * s, fill=GANS, outline=GANS2, width=2)
    # Samtweste mit Goldknöpfen
    cv.create_polygon(*P(-20, -138), *P(34, -132), *P(52, -70), *P(10, -38), *P(-30, -52), fill=SAMT, outline="#8c3fa0",
                      width=2, smooth=True)
    for k in range(3):
        _ov(cv, *P(18 - k * 4, -118 + k * 24), 3.5 * s, 3.5 * s, fill=GOLD, outline="")

    # Hals (leicht im Takt)
    hx, hy = 24 + nick * 0.4, -232 + abs(nick) * 0.6
    cv.create_line(*P(6, -132), *P(2, -170), *P(10, -205), *P(hx - 4, hy + 18), fill=GANS, width=max(10, int(26 * s)),
                   smooth=True, capstyle="round")
    # Goldkette mit Rubin
    pts = []
    for k in range(9):
        a = math.pi * (0.15 + 0.7 * k / 8)
        pts.append(P(6 + math.cos(a) * 20, -146 + math.sin(a) * 9))
    for (px, py) in pts:
        _ov(cv, px, py, 3 * s, 3 * s, fill=GOLD, outline="")
    _ov(cv, *P(6, -133), 5 * s, 6 * s, fill=RUBIN, outline=GOLD2, width=1)

    # Kopf
    kx, ky = P(hx, hy)
    _ov(cv, kx, ky, 30 * s, 24 * s, fill=GANS, outline=GANS2, width=2)
    # Schnabel mit Höcker
    cv.create_polygon(kx + 22 * s, ky - 8 * s, kx + 58 * s, ky + 2 * s, kx + 22 * s, ky + 10 * s, fill=SCHNABEL, outline="#c96a00")
    _ov(cv, kx + 22 * s, ky - 9 * s, 7 * s, 6 * s, fill="#2a1a10", outline="")
    # Auge mit langen Wimpern (geschlossen, genießt die Musik – blinzelt ab und zu)
    offen = arbeitet and (t % 5.0) > 4.6
    if offen:
        _ov(cv, kx + 6 * s, ky - 6 * s, 4 * s, 4 * s, fill=DUNKEL, outline="")
    else:
        cv.create_arc(kx, ky - 11 * s, kx + 14 * s, ky - 1 * s, start=200, extent=140, style="arc", outline=DUNKEL, width=2)
    for k in range(3):
        cv.create_line(kx + (3 + k * 4) * s, ky - 6 * s, kx + (1 + k * 5) * s, ky - 13 * s, fill=DUNKEL, width=1)
    # kleine schiefe Krone
    cv.create_polygon(kx - 22 * s, ky - 22 * s, kx - 18 * s, ky - 40 * s, kx - 10 * s, ky - 28 * s, kx - 2 * s, ky - 44 * s,
                      kx + 4 * s, ky - 29 * s, kx + 12 * s, ky - 40 * s, kx + 12 * s, ky - 22 * s, fill=GOLD, outline=GOLD2)
    _ov(cv, kx - 3 * s, ky - 27 * s, 2.5 * s, 2.5 * s, fill=RUBIN, outline="")
    # Kopfhörer: Bügel und Muscheln
    cv.create_arc(kx - 30 * s, ky - 34 * s, kx + 26 * s, ky + 20 * s, start=20, extent=150, style="arc", outline="#2a2119",
                  width=max(3, int(7 * s)))
    _ov(cv, kx - 24 * s, ky + 2 * s, 9 * s, 13 * s, fill="#2a2119", outline=GOLD, width=2)
    _ov(cv, kx + 18 * s, ky - 13 * s, 6 * s, 9 * s, fill="#2a2119", outline=GOLD, width=1)

    # Flügel-Arm hält einen Titel (Platte) – fliegt dann im Bogen in die Kiste
    sx, sy = P(52, -112)
    zx, zy = fach_mitte[ziel]
    if phase < 0.45:                                  # hält und hört
        px, py = sx + math.sin(t * 3) * 2 * s, sy
    elif phase < 0.8:                                 # wirft
        u = (phase - 0.45) / 0.35
        px = sx + (zx - sx) * u
        py = sy + (zy - sy) * u - math.sin(u * math.pi) * 60 * s
    else:
        px, py = None, None
    cv.create_polygon(*P(28, -122), *P(54, -116), *P(62, -98), *P(30, -96), fill=GANS2, outline=GANS2, smooth=True)
    if px is not None:
        _ov(cv, px, py, 17 * s, 17 * s, fill="#0b0908", outline="#3a2e24", width=2)
        _ov(cv, px, py, 6 * s, 6 * s, fill=GOLD, outline="")

    # Noten steigen aus dem Kopfhörer
    if arbeitet:
        for k in range(3):
            u = ((t * 0.45 + k / 3.0) % 1.0)
            nx = kx - 30 * s - u * 40 * s + math.sin(u * 6 + k) * 6 * s
            ny = ky - 10 * s - u * 90 * s
            farbe = _misch(GOLD, "#0b0908", u)
            cv.create_text(nx, ny, text="♪♫♪"[k], fill=farbe, font=("DejaVu Sans", max(8, int(14 * s))))


def _misch(a, b, f):
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * f) for x, y in zip(a, b))
