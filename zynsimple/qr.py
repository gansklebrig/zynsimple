# -*- coding: utf-8 -*-
"""
ZynSimple – QR-Codes ohne Zusatzpaket (für 📶 WLAN: „mit dem WLAN verbinden“ und „Zentrale öffnen“)

    from .qr import qr_matrix, qr_streifen
    m = qr_matrix("http://10.42.0.1:8091/")      # Liste von Zeilen, True = dunkel (ohne Rand)
    for zeile, von, bis in qr_streifen(m): ...      # zusammenhängende dunkle Stücke je Zeile – wenige Canvas-Elemente

Byte-Modus, Fehlerkorrektur M, Version 1–10 (bis 213 Zeichen – reicht für Adressen und WLAN-Zugang), beste Maske nach
den Strafpunkten der Norm. Nur Standardbibliothek; rechnet ein paar Millisekunden, das Ergebnis wird gemerkt.
"""
import functools

# Version → (Codewörter gesamt, Korrektur-Codewörter je Block, Blöcke) für Stufe M
_TAB_M = {1: (26, 10, 1), 2: (44, 16, 1), 3: (70, 26, 1), 4: (100, 18, 2), 5: (134, 24, 2), 6: (172, 16, 4),
          7: (196, 18, 4), 8: (242, 22, 4), 9: (292, 22, 5), 10: (346, 26, 5)}
_AUSRICHTUNG = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
                9: [6, 26, 46], 10: [6, 28, 50]}
_MASKEN = (lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
           lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
           lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
           lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0)


def _mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_teiler(grad):
    erg = [0] * (grad - 1) + [1]
    wurzel = 1
    for _ in range(grad):
        for j in range(grad):
            erg[j] = _mul(erg[j], wurzel)
            if j + 1 < grad:
                erg[j] ^= erg[j + 1]
        wurzel = _mul(wurzel, 0x02)
    return erg


def _rs_rest(daten, teiler):
    erg = [0] * len(teiler)
    for b in daten:
        f = b ^ erg.pop(0)
        erg.append(0)
        for i, c in enumerate(teiler):
            erg[i] ^= _mul(c, f)
    return erg


def _kapazitaet(v):
    gesamt, ec, bloecke = _TAB_M[v]
    return gesamt - ec * bloecke


def _version(laenge):
    for v in range(1, 11):
        bits = 4 + (8 if v < 10 else 16) + 8 * laenge
        if bits <= _kapazitaet(v) * 8:
            return v
    raise ValueError("Text zu lang für den QR-Code")


def _codewoerter(daten, v):
    cap = _kapazitaet(v)
    bits = [0, 1, 0, 0]
    n = 8 if v < 10 else 16
    bits += [(len(daten) >> i) & 1 for i in range(n - 1, -1, -1)]
    for b in daten:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, cap * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    woerter = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(woerter) < cap:
        woerter.append(pad)
        pad ^= 0xEC ^ 0x11
    gesamt, ec, nb = _TAB_M[v]
    kurz, lang_n = cap // nb, cap % nb
    teiler = _rs_teiler(ec)
    bloecke, ecs, i = [], [], 0
    for b in range(nb):
        laenge = kurz + (1 if b >= nb - lang_n else 0)
        blk = woerter[i:i + laenge]
        i += laenge
        bloecke.append(blk)
        ecs.append(_rs_rest(blk, teiler))
    erg = []
    for k in range(kurz + 1):
        for blk in bloecke:
            if k < len(blk):
                erg.append(blk[k])
    for k in range(ec):
        for e in ecs:
            erg.append(e[k])
    return erg


class _Bild:
    def __init__(self, v):
        self.v = v
        self.n = n = 17 + 4 * v
        self.m = [[False] * n for _ in range(n)]
        self.fest = [[False] * n for _ in range(n)]

    def setzen(self, x, y, dunkel):
        self.m[y][x] = bool(dunkel)
        self.fest[y][x] = True

    def muster(self):
        n = self.n
        for i in range(n):
            self.setzen(6, i, i % 2 == 0)
            self.setzen(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        d = max(abs(dx), abs(dy))
                        self.setzen(x, y, d not in (2, 4))
        pos = _AUSRICHTUNG[self.v]
        for i, a in enumerate(pos):
            for j, b in enumerate(pos):
                if (i == 0 and j == 0) or (i == 0 and j == len(pos) - 1) or (i == len(pos) - 1 and j == 0):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.setzen(a + dx, b + dy, max(abs(dx), abs(dy)) != 1)
        self.format(0)
        if self.v >= 7:
            rest = self.v
            for _ in range(12):
                rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
            bits = self.v << 12 | rest
            for i in range(18):
                bit = (bits >> i) & 1
                a, b = n - 11 + i % 3, i // 3
                self.setzen(a, b, bit)
                self.setzen(b, a, bit)

    def format(self, maske):
        n = self.n
        daten = (0 << 3) | maske                      # Stufe M = 00
        rest = daten
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = (daten << 10 | rest) ^ 0x5412
        b = lambda i: (bits >> i) & 1  # noqa: E731
        for i in range(6):
            self.setzen(8, i, b(i))
        self.setzen(8, 7, b(6))
        self.setzen(8, 8, b(7))
        self.setzen(7, 8, b(8))
        for i in range(9, 15):
            self.setzen(14 - i, 8, b(i))
        for i in range(8):
            self.setzen(n - 1 - i, 8, b(i))
        for i in range(8, 15):
            self.setzen(8, n - 15 + i, b(i))
        self.setzen(8, n - 8, True)

    def daten(self, woerter):
        n, i, gesamt = self.n, 0, len(woerter) * 8
        rechts = n - 1
        while rechts >= 1:
            if rechts == 6:
                rechts = 5
            for vert in range(n):
                for j in range(2):
                    x = rechts - j
                    hoch = ((rechts + 1) & 2) == 0
                    y = n - 1 - vert if hoch else vert
                    if not self.fest[y][x] and i < gesamt:
                        self.m[y][x] = bool((woerter[i >> 3] >> (7 - (i & 7))) & 1)
                        i += 1
            rechts -= 2

    def maskieren(self, k):
        f = _MASKEN[k]
        for y in range(self.n):
            for x in range(self.n):
                if not self.fest[y][x] and f(x, y):
                    self.m[y][x] = not self.m[y][x]


def _strafe(m):
    n, s = len(m), 0
    for zeilen in (m, [list(r) for r in zip(*m)]):
        for r in zeilen:
            lauf, farbe = 0, None
            for c in r:
                if c == farbe:
                    lauf += 1
                else:
                    if lauf >= 5:
                        s += lauf - 2
                    farbe, lauf = c, 1
            if lauf >= 5:
                s += lauf - 2
            t = "".join("1" if c else "0" for c in r)
            for muster in ("00001011101", "10111010000"):
                s += 40 * sum(1 for i in range(len(t) - 10) if t[i:i + 11] == muster)
    for y in range(n - 1):
        for x in range(n - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                s += 3
    dunkel = sum(sum(r) for r in m)
    s += 10 * (abs(dunkel * 20 - n * n * 10) // (n * n))
    return s


@functools.lru_cache(maxsize=16)
def _berechnen(text, maske):
    daten = text.encode("utf-8")
    v = _version(len(daten))
    woerter = _codewoerter(daten, v)
    beste = None
    for k in (range(8) if maske is None else (maske,)):
        b = _Bild(v)
        b.muster()
        b.daten(woerter)
        b.maskieren(k)
        b.format(k)
        s = _strafe(b.m) if maske is None else 0
        if beste is None or s < beste[0]:
            beste = (s, b.m)
    return tuple(tuple(r) for r in beste[1])


def qr_matrix(text, maske=None):
    """→ Zeilen (Tupel von bool, True = dunkel), ohne Ruhezone. maske=None: die beste der acht."""
    return _berechnen(str(text), maske)


def qr_streifen(m):
    """Dunkle Stücke je Zeile → [(zeile, von, bis_ausschliesslich)] – ein Rechteck je Stück statt je Modul."""
    erg = []
    for y, r in enumerate(m):
        x = 0
        while x < len(r):
            if r[x]:
                a = x
                while x < len(r) and r[x]:
                    x += 1
                erg.append((y, a, x))
            else:
                x += 1
    return erg
