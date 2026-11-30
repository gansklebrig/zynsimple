# -*- coding: utf-8 -*-
"""
Nacht-Bild: Während Analyse und Stems laufen, steht im Mischpult eine Gans im schwarzen Anzug – menschliche Gestalt,
lange Arme und Beine, schwere Goldketten und Medaillon. Sie nimmt ein Album, legt die Platte auf den Plattenspieler
(dahinter stehen zwei große Boxen, die im Takt pumpen), hört nickend zu und stellt es dann in ein zufälliges Fach
der Vitrine (Darkpsy, Hiphop, Downtempo, Bands, Jazz, Tekk). Links neben ihr liegt der Stapel, von dem sie jedes Album
nimmt – er schrumpft mit dem Fortschritt: je weniger Alben übrig sind, desto weiter ist die Arbeit.

Nur Tk-Grundformen (Linien, Ovale, Vielecke, Bögen), rund 170 Teile, 8 Bilder pro Sekunde – kostet kaum Rechenzeit.
Farben aus der Glut-Familie, kein Blau.
"""
import math

FEDER = "#f3e9d8"
FEDER2 = "#d9cbb2"
SCHNABEL = "#ff9000"
SCHNABEL2 = "#c96a00"
GOLD = "#e8b04a"
GOLD2 = "#ffd98a"
ANZUG = "#1b1512"
ANZUG_KANTE = "#5e4a34"
HEMD = "#ece2d0"
RUBIN = "#e5484d"
SAMT = "#8c3fa0"
HOLZ = "#3a2a1a"
HOLZ2 = "#5a4524"
BODEN = "#0b0908"
LICHT = "#3a2614"

# Plattenhüllen: (Grundfarbe, Motivfarbe, Motiv) – erkennbar als kleine Album-Cover
HUELLEN = [("#e5484d", GOLD2, "kreis"), (GOLD, "#0b0908", "streifen"), (SAMT, GOLD, "sonne"),
           ("#ff9000", "#3a1210", "welle"), ("#f3e9d8", RUBIN, "punkt"), ("#2a1c10", GOLD, "dreieck")]


def _misch(a, b, f):
    f = max(0.0, min(1.0, f))
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * f) for x, y in zip(a, b))


def _ov(cv, x, y, rx, ry, **kw):
    return cv.create_oval(x - rx, y - ry, x + rx, y + ry, **kw)


def _ellbogen(sx, sy, hx, hy, l1, l2, unten=True):
    """Ellbogen zwischen Schulter und Hand (zwei Glieder) – der Arm knickt nach unten (oder oben)."""
    dx, dy = hx - sx, hy - sy
    d = max(1e-3, math.hypot(dx, dy))
    d2 = min(d, l1 + l2 - 1e-3)
    a = (l1 * l1 - l2 * l2 + d2 * d2) / (2 * d2)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    mx, my = sx + a * dx / d, sy + a * dy / d
    nx, ny = -dy / d, dx / d
    if (ny < 0) == unten:
        nx, ny = -nx, -ny
    return mx + nx * h, my + ny * h


def album(cv, x, y, g, nr, platte=0.45):
    """Albumhülle (Kantenlänge g) mit Schallplatte, die zu „platte“ (0–1) rechts herausschaut."""
    grund, motiv, art = HUELLEN[nr % len(HUELLEN)]
    if platte > 0:
        px = x + g * platte
        _ov(cv, px, y, g * 0.47, g * 0.47, fill="#0b0908", outline="#3a2e24", width=1)
        cv.create_arc(px - g * 0.33, y - g * 0.33, px + g * 0.33, y + g * 0.33, start=20, extent=70, style="arc",
                      outline="#4a3a2a", width=1)
        _ov(cv, px, y, g * 0.13, g * 0.13, fill=motiv if motiv != "#0b0908" else GOLD, outline="")
    h = g / 2
    cv.create_rectangle(x - h, y - h, x + h, y + h, fill=grund, outline=_misch(grund, "#000000", 0.4), width=1)
    if art == "kreis":
        _ov(cv, x, y, g * 0.28, g * 0.28, fill="", outline=motiv, width=max(1, int(g / 10)))
    elif art == "streifen":
        for k in range(3):
            cv.create_line(x - h + 2, y - h * 0.5 + k * h * 0.5, x + h - 2, y - h * 0.5 + k * h * 0.5, fill=motiv,
                           width=max(1, int(g / 12)))
    elif art == "sonne":
        _ov(cv, x, y + h * 0.2, g * 0.2, g * 0.2, fill=motiv, outline="")
        cv.create_line(x - h + 2, y + h * 0.45, x + h - 2, y + h * 0.45, fill=motiv, width=1)
    elif art == "welle":
        pts = []
        for k in range(7):
            pts += [x - h + 2 + k * (g - 4) / 6, y + math.sin(k * 1.3) * g * 0.18]
        cv.create_line(*pts, fill=motiv, width=max(1, int(g / 12)), smooth=True)
    elif art == "punkt":
        _ov(cv, x - h * 0.3, y - h * 0.3, g * 0.12, g * 0.12, fill=motiv, outline="")
        _ov(cv, x + h * 0.3, y + h * 0.3, g * 0.08, g * 0.08, fill=motiv, outline="")
    else:
        cv.create_polygon(x - h * 0.6, y + h * 0.5, x, y - h * 0.6, x + h * 0.6, y + h * 0.5, fill="", outline=motiv,
                          width=max(1, int(g / 14)))


FAECHER = ("Darkpsy", "Hiphop", "Downtempo", "Bands", "Jazz", "Tekk")
ZYKLUS = 8.0            # Sekunden je Album: vom Stapel nehmen, auflegen, anhören, einsortieren
STAPEL_MAX = 16         # so viele Alben liegen am Anfang auf dem Stapel


def _fach(n):
    """Zufälliges Fach (0–5) für das n-te Album – fest je Album, damit das Bild nicht springt; nie zweimal dasselbe."""
    def roh(k):
        x = ((k + 11) * 0x9E3779B1) & 0xFFFFFFFF
        x = ((x ^ (x >> 15)) * 0x85EBCA6B) & 0xFFFFFFFF
        x = ((x ^ (x >> 13)) * 0xC2B2AE35) & 0xFFFFFFFF
        return (x ^ (x >> 16)) >> 3
    f = roh(n) % 6
    if n > 0 and f == roh(n - 1) % 6:
        f = (f + 1 + roh(n) % 4) % 6
    return f


def _weg(p, punkte):
    """Hand-Position zur Phase p (0–1) aus Stützpunkten [(p, (x, y)), …], weich dazwischen."""
    for (p0, a), (p1, b) in zip(punkte, punkte[1:]):
        if p <= p1:
            u = 0.0 if p1 <= p0 else max(0.0, min(1.0, (p - p0) / (p1 - p0)))
            e = u * u * (3 - 2 * u)
            return a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e, e
    return punkte[-1][1][0], punkte[-1][1][1], 1.0


def zeichnen(cv, x0, y0, w, h, t, kisten=FAECHER, arbeitet=True, anteil=None):
    """Szene in das Rechteck (x0, y0, w, h) zeichnen. t = Zeit in Sekunden (für die Bewegung).
    kisten: Aufschriften der sechs Fächer (oben drei, unten drei).
    anteil: Fortschritt 0–1 – so weit ist der Stapel links schon abgetragen (None = halb voll)."""
    s = min(w / 430.0, h / 430.0)
    gx, gy = x0 + w * 0.22, y0 + h * 0.95             # zwischen den Füßen

    def P(dx, dy):
        return gx + dx * s, gy + dy * s

    phase = (t % ZYKLUS) / ZYKLUS if arbeitet else 0.05
    spielt = arbeitet and 0.31 <= phase < 0.68          # die Platte liegt auf und läuft
    takt = math.sin(t * 2 * math.pi * 1.05) if spielt else 0.0     # Kopfnicken und Boxen (~63 BPM)

    # Licht hinter der Figur, damit der schwarze Anzug sich abhebt
    for k in range(5, 0, -1):
        f = k / 5
        _ov(cv, *P(10, -210), 150 * s * f + 20 * s, 190 * s * f + 20 * s, fill=_misch(BODEN, LICHT, (1 - f) * 0.9 + 0.1),
            outline="")
    cv.create_line(x0 + 6, gy, x0 + w - 6, gy, fill=HOLZ, width=2)
    _ov(cv, *P(0, 0), 62 * s, 7 * s, fill="#060504", outline="")

    # ---------------- zwei große Boxen (stehen hinter der Vitrine und ragen darüber hinaus)
    pump = max(0.0, takt) * 2.5 * s
    for bx in (100, 232):
        cv.create_rectangle(*P(bx, -304), *P(bx + 56, 0), fill="#120e0b", outline=ANZUG_KANTE, width=2)
        mx, my = P(bx + 28, -262)
        _ov(cv, mx, my, 21 * s + pump, 21 * s + pump, fill="#060504", outline=GOLD if spielt else HOLZ2, width=2)
        _ov(cv, mx, my, 8 * s + pump * 0.6, 8 * s + pump * 0.6, fill="#2a1c10", outline="")
        _ov(cv, *P(bx + 28, -224), 7 * s, 7 * s, fill="#060504", outline=HOLZ2)

    # ---------------- Vitrine (rechts): 2 Böden × 3 Fächer
    n_album = int(t // ZYKLUS) if arbeitet else 0
    ziel = _fach(n_album)
    rx0, rx1 = gx + 86 * s, gx + 300 * s
    ry0, ry1 = gy - 196 * s, gy
    fw, fh = (rx1 - rx0) / 3, (ry1 - ry0) / 2
    cv.create_rectangle(rx0 - 6 * s, ry0 - 6 * s, rx1 + 6 * s, ry1, fill=HOLZ, outline="#6a5232", width=2)
    mitten = []
    for i in range(6):
        zeile, spalte = divmod(i, 3)
        fx0, fy0 = rx0 + spalte * fw, ry0 + zeile * fh
        neu = arbeitet and i == ziel and 0.86 < phase
        cv.create_rectangle(fx0 + 3 * s, fy0 + 3 * s, fx0 + fw - 3 * s, fy0 + fh - 3 * s,
                            fill=HOLZ2 if neu else "#211810", outline=GOLD if neu else HOLZ, width=2 if neu else 1)
        # stehende Alben (Rücken in Hüllenfarben), vorne eins mit dem Cover nach vorn
        n = 4 + (i * 3) % 4 + (1 if neu else 0)
        for k in range(n):
            bx = fx0 + 9 * s + k * 6 * s
            if bx > fx0 + fw * 0.55:
                break
            grund = HUELLEN[(i + k) % len(HUELLEN)][0]
            cv.create_rectangle(bx, fy0 + 24 * s, bx + 5 * s, fy0 + fh - 5 * s, fill=grund, outline="#0b0908")
        album(cv, fx0 + fw * 0.76, fy0 + fh * 0.58, 26 * s, i + 2 + (n_album // 6 if i == ziel else 0), platte=0)
        lab = kisten[i] if i < len(kisten) else ""
        cv.create_rectangle(fx0 + 5 * s, fy0 + 6 * s, fx0 + fw - 5 * s, fy0 + 19 * s, fill="#0b0908", outline="")
        cv.create_text(fx0 + fw / 2, fy0 + 12.5 * s, text=lab, fill=GOLD2 if neu else GOLD,
                       font=("DejaVu Sans", max(6, int(8 * s)), "bold"))
        mitten.append((fx0 + fw * 0.76, fy0 + fh * 0.58))

    # ---------------- Plattenspieler auf der Vitrine
    cv.create_rectangle(*P(140, -214), *P(214, -202), fill=HOLZ2, outline=GOLD, width=1)
    tx, ty = P(172, -217)
    _ov(cv, tx, ty, 27 * s, 9 * s, fill="#060504", outline=ANZUG_KANTE)                       # Teller
    if 0.31 <= phase < 0.68:
        _ov(cv, tx, ty - 1 * s, 24 * s, 8 * s, fill="#0b0908", outline="#3a2e24")             # die Platte
        _ov(cv, tx, ty - 1 * s, 8 * s, 2.8 * s, fill=HUELLEN[n_album % len(HUELLEN)][0], outline="")
        w_ = t * 2 * math.pi * 0.55 if spielt else 0.6                                       # dreht sich (33 Touren)
        cv.create_line(tx + math.cos(w_) * 9 * s, ty - 1 * s + math.sin(w_) * 3 * s, tx + math.cos(w_) * 22 * s,
                       ty - 1 * s + math.sin(w_) * 7.3 * s, fill="#5e4a34", width=1)
    arm = P(188, -219) if spielt else P(204, -214)                                            # Tonarm: auf der Platte / geparkt
    cv.create_line(*P(207, -228), *arm, fill=GOLD2, width=max(2, int(2.5 * s)), capstyle="round")
    _ov(cv, *P(207, -228), 3 * s, 3 * s, fill=GOLD, outline="")

    # ---------------- Beine (lange Anzughose) und Schuhe
    for dx, fuss in ((-15, -26), (15, 24)):
        cv.create_polygon(*P(dx - 11, -150), *P(dx + 11, -150), *P(dx * 1.25 + 8, -10), *P(dx * 1.25 - 8, -10),
                          fill=ANZUG, outline=ANZUG_KANTE, width=1)
        cv.create_line(*P(dx, -146), *P(dx * 1.25, -14), fill="#241c16", width=1)           # Bügelfalte
        sx_ = dx * 1.25
        cv.create_polygon(*P(sx_ - 10, -12), *P(sx_ + 10 + (fuss > 0) * 12, -12), *P(sx_ + 12 + (fuss > 0) * 14, -2),
                          *P(sx_ - 14 - (fuss < 0) * 12, -2), fill="#0b0908", outline="#3a2e24", smooth=True)
        _ov(cv, *P(sx_ + (6 if fuss > 0 else -6), -8), 3 * s, 1.5 * s, fill=GOLD, outline="")      # Goldschnalle

    # ---------------- der Stapel (links, auf einer Kiste): schrumpft mit dem Fortschritt
    if anteil is None:
        n_stapel = STAPEL_MAX // 2
    else:
        a_ = max(0.0, min(1.0, float(anteil)))
        n_stapel = 0 if a_ >= 1.0 else max(1, int(round((1.0 - a_) * STAPEL_MAX)))
    genommen = arbeitet and n_stapel > 0 and phase >= 0.07            # das oberste ist gerade unterwegs
    cv.create_rectangle(*P(-100, -112), *P(-56, 0), fill=HOLZ, outline="#6a5232", width=2)
    cv.create_line(*P(-100, -74), *P(-56, -74), fill="#6a5232", width=1)
    liegen = n_stapel - (1 if genommen else 0)
    for k in range(liegen):
        v = (k * 7) % 5 - 2
        cv.create_rectangle(*P(-98 + v, -117 - k * 5), *P(-58 + v, -113 - k * 5), fill=HUELLEN[(n_album + n_stapel - k) % len(HUELLEN)][0],
                            outline="#0b0908")
    oben = P(-78, -114 - max(0, n_stapel - 1) * 5 - 6)                # hier greift die Hand zu

    # ---------------- hinterer Arm: greift das nächste Album vom Stapel und reicht es herüber
    shx, shy = P(-34, -262)
    ruhe, ueber = P(-46, -140), P(8, -244)
    if arbeitet and n_stapel > 0:
        hhx, hhy, _ = _weg(phase, [(0.0, ruhe), (0.07, oben), (0.09, oben), (0.17, ueber), (0.19, ueber), (0.27, ruhe), (1.0, ruhe)])
    else:
        hhx, hhy = ruhe
    glied = max(46 * s, min(78 * s, math.hypot(hhx - shx, hhy - shy) * 0.56))   # langer Arm, der sich streckt statt zu knicken
    ex, ey = _ellbogen(shx, shy, hhx, hhy, glied, glied, unten=False)
    cv.create_line(shx, shy, ex, ey, hhx, hhy, fill=ANZUG_KANTE, width=max(8, int(17 * s)), capstyle="round", joinstyle="round")
    cv.create_line(shx, shy, ex, ey, hhx, hhy, fill=ANZUG, width=max(6, int(15 * s)), capstyle="round", joinstyle="round")
    if genommen and phase < 0.18:
        album(cv, hhx + 4 * s, hhy - 14 * s, 34 * s, n_album, platte=0)
    _ov(cv, hhx, hhy, 7 * s, 8 * s, fill=FEDER, outline=FEDER2)
    _ov(cv, hhx + 3 * s, hhy + 2 * s, 2 * s, 2 * s, fill=GOLD, outline="")                    # Ring

    # ---------------- Oberkörper: Sakko, Hemd, Revers
    cv.create_polygon(*P(-40, -268), *P(40, -268), *P(36, -200), *P(30, -146), *P(-30, -146), *P(-36, -200),
                      fill=ANZUG, outline=ANZUG_KANTE, width=2)
    cv.create_polygon(*P(-11, -270), *P(11, -270), *P(0, -222), fill=HEMD, outline="")
    cv.create_polygon(*P(-3, -258), *P(3, -258), *P(5, -236), *P(0, -228), *P(-5, -236), fill="#0b0908", outline="")   # Krawatte
    for sgn in (-1, 1):                                                                       # Revers mit Goldkante
        cv.create_polygon(*P(sgn * 11, -270), *P(sgn * 24, -268), *P(sgn * 8, -205), *P(0, -222),
                          fill="#0f0c0a", outline=GOLD, width=1)
    for k in range(2):
        _ov(cv, *P(0, -192 + k * 18), 2.6 * s, 2.6 * s, fill=GOLD, outline="")
    cv.create_line(*P(18, -186), *P(10, -176), *P(2, -184), fill=GOLD, width=1, smooth=True)   # Taschenuhr-Kette
    # schwere Goldkette mit Medaillon, darunter eine zweite, längere
    for (tief, r, n) in ((26, 2.6, 11), (44, 2.0, 13)):
        for k in range(n):
            a = math.pi * (0.12 + 0.76 * k / (n - 1))
            _ov(cv, *P(math.cos(a) * 25, -266 + math.sin(a) * tief), r * s, r * s, fill=GOLD,
                outline=GOLD2 if k % 3 == 0 else "")
    _ov(cv, *P(0, -236), 9 * s, 9 * s, fill=GOLD, outline=GOLD2, width=2)
    _ov(cv, *P(0, -236), 4 * s, 4 * s, fill=RUBIN, outline="")
    _ov(cv, *P(0, -219), 4 * s, 5 * s, fill=SAMT, outline=GOLD, width=1)

    # ---------------- Hals und Kopf
    nick = takt * 3.5
    kx_, ky_ = 6 + nick * 0.5, -326 + abs(nick) * 0.7
    cv.create_line(*P(0, -262), *P(-10, -282), *P(-6, -302), *P(kx_ - 4, ky_ + 14), fill=FEDER2, width=max(10, int(25 * s)),
                   smooth=True, capstyle="round")
    cv.create_line(*P(0, -262), *P(-10, -282), *P(-6, -302), *P(kx_ - 4, ky_ + 14), fill=FEDER, width=max(8, int(21 * s)),
                   smooth=True, capstyle="round")
    kx, ky = P(kx_, ky_)
    _ov(cv, kx, ky, 28 * s, 22 * s, fill=FEDER, outline=FEDER2, width=1)
    cv.create_polygon(kx + 20 * s, ky - 7 * s, kx + 58 * s, ky + 3 * s, kx + 54 * s, ky + 8 * s, kx + 20 * s, ky + 10 * s,
                      fill=SCHNABEL, outline=SCHNABEL2)
    cv.create_line(kx + 23 * s, ky + 2 * s, kx + 53 * s, ky + 5 * s, fill=SCHNABEL2, width=1)      # Schnabelspalt
    # Auge: beim Zuhören genießerisch geschlossen (mit Wimpern), sonst offen – und ab und zu ein Blinzeln
    zu = (spielt and (t % 4.6) < 4.1) or (arbeitet and not spielt and (t % 3.7) > 3.45)
    if not zu:
        _ov(cv, kx + 8 * s, ky - 6 * s, 4 * s, 4 * s, fill="#0b0908", outline="")
        _ov(cv, kx + 9 * s, ky - 7 * s, 1.2 * s, 1.2 * s, fill=FEDER, outline="")
    else:
        cv.create_arc(kx + 2 * s, ky - 11 * s, kx + 15 * s, ky - 1 * s, start=200, extent=140, style="arc",
                      outline="#0b0908", width=2)
        for k in range(3):                                                                  # lange Wimpern
            cv.create_line(kx + (4 + k * 4) * s, ky - 4 * s, kx + (2 + k * 5) * s, ky - 10 * s, fill="#0b0908", width=1)

    # ---------------- vorderer Arm: Album übernehmen → Platte auflegen → zuhören → Platte zurück → ins Fach → zurück
    sx, sy = P(36, -262)
    nahe = P(44, -240)                                  # Album vor der Brust (hier kommt es von der anderen Hand)
    spieler = P(146, -226)                              # Hand am Plattenspieler
    zx, zy = mitten[ziel]
    weit = (min(zx, sx + 128 * s), zy)                  # so weit reicht der Arm
    hx, hy, _ = _weg(phase, [(0.0, nahe), (0.18, nahe), (0.28, spieler), (0.33, spieler), (0.40, nahe), (0.60, nahe),
                             (0.68, spieler), (0.72, spieler), (0.84, weit), (0.92, weit), (1.0, nahe)])
    if spielt:
        hy += takt * 2 * s
    ax, ay, groesse = hx + 18 * s, hy - 6 * s, 38 * s
    u = 0.0
    if phase < 0.18 or not arbeitet or n_stapel == 0:
        ax = ay = platte = groesse = None               # noch nichts in dieser Hand
    elif phase < 0.28:
        platte = 0.45 * (phase - 0.18) / 0.10           # die Platte schaut immer weiter aus der Hülle
    elif phase < 0.31:
        platte = 0.45 * (1 - (phase - 0.28) / 0.03)     # … und gleitet heraus auf den Teller
    elif phase < 0.68:
        platte = 0.0
    elif phase < 0.72:
        platte = 0.3 * (phase - 0.68) / 0.04            # zurück in die Hülle
    elif phase < 0.84:
        platte = 0.3 * (1 - (phase - 0.72) / 0.12)
    elif phase < 0.92:
        u = (phase - 0.84) / 0.08                       # Hand stupst, Album gleitet ins Fach
        ax, ay = weit[0] + 14 * s + (zx - weit[0] - 14 * s) * u, weit[1] - 4 * s + (zy - weit[1] + 4 * s) * u
        platte, groesse = 0.0, 38 * s - 10 * s * u
    else:
        ax = ay = platte = groesse = None
    ex, ey = _ellbogen(sx, sy, hx, hy, 66 * s, 66 * s, unten=True)
    cv.create_line(sx, sy, ex, ey, hx, hy, fill=ANZUG_KANTE, width=max(8, int(17 * s)), capstyle="round", joinstyle="round")
    cv.create_line(sx, sy, ex, ey, hx, hy, fill=ANZUG, width=max(6, int(15 * s)), capstyle="round", joinstyle="round")
    if ax is not None:
        album(cv, ax, ay, groesse, n_album, platte=platte)
    _ov(cv, hx, hy, 7 * s, 8 * s, fill=FEDER, outline=FEDER2)                                  # Hand (weißer Handschuh)
    cv.create_line(hx - 6 * s, hy - 7 * s, hx + 5 * s, hy - 8 * s, fill=HEMD, width=max(2, int(3 * s)))  # Manschette
    _ov(cv, hx - 2 * s, hy + 3 * s, 2 * s, 2 * s, fill=GOLD, outline="")

    # ---------------- Noten steigen aus der linken Box, solange die Platte läuft
    if spielt:
        nx0, ny0 = P(128, -300)
        for k in range(3):
            v = (t * 0.4 + k / 3.0) % 1.0
            cv.create_text(nx0 + (k - 1) * 16 * s + math.sin(v * 6 + k) * 6 * s, ny0 - v * 60 * s, text="♪♫♩"[k],
                           fill=_misch(GOLD, BODEN, v), font=("DejaVu Sans", max(8, int(15 * s))))
