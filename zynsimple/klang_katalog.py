# -*- coding: utf-8 -*-
"""
ZynSimple – Klangteppich: das feste Sortiment und der Würfel

Acht Richtungen (Streicher, Stimmen, Glanz, Erde, Luft, Tasten, Tiefe, Natur) mit je acht Einträgen. Ein Eintrag ist
ein Instrument (eine Schicht), ein Vibe (mehrere Schichten, oft mit Atmosphäre) oder ein Geräusch (vor allem
Atmosphäre). Der Klangkern (klang/klangkern.c) kennt nur Zahlen: hier werden die Einträge in seine 25 Werte je Schicht
übersetzt. Der Würfel baut aus denselben Bausteinen neue Vibes und gibt ihnen einen Namen.

Reine Logik ohne Zynthian – getestet in tests/klangteppich_test.py.
"""
import copy
import random

# Reihenfolge der Werte einer Schicht – genau wie P_… in klangkern.c
NAMEN = ["typ", "pegel", "okt", "art", "a", "d", "s", "r", "cut", "res", "fenv", "verst", "vib", "vibrate",
         "ta", "tb", "hauch", "vel", "breite", "artwert", "lfo", "lforate", "halt", "hall", "echo"]
TYP_PROBE = 8
TYP = {"saege": 0, "puls": 1, "orgel": 2, "fm": 3, "zupf": 4, "pfeif": 5, "chor": 6, "glocke": 7}
ART = {"folgen": 0, "bordun": 1, "funken": 2, "akkord": 3, "schweben": 4, "echo": 5, "tief": 6, "hoch": 7}
ATMO = {"aus": 0, "wind": 1, "regen": 2, "meer": 3, "knistern": 4, "grollen": 5, "tropfen": 6, "aufnahme": 7,
        "tempel": 0, "klangschale": 0}           # tempel/klangschale gibt es nur als Aufnahme (sonst still)
ART_TEXT = {"folgen": "spielt jeden Ton mit", "bordun": "hält den Grundton", "funken": "funkelt ab und zu",
            "akkord": "legt Akkordtöne dazu", "schweben": "schwebt lange nach", "echo": "antwortet als Echo",
            "tief": "nur bei tiefen Tönen", "hoch": "nur bei hohen Tönen"}
ATMO_TEXT = {"wind": "Wind", "regen": "Regen", "meer": "Meer", "knistern": "Knistern", "grollen": "Grollen",
             "tropfen": "Tropfen", "tempel": "Tempel", "klangschale": "Klangschale"}
ATMO_AUFNAHME = {"wind": "s_wind", "regen": "s_regen", "meer": "s_wellen", "knistern": "s_feuer", "tropfen": "s_tropfstein",
                 "tempel": "s_tempel", "klangschale": "s_klangschale"}

# probe: Kürzel der echten Aufnahme (klang_proben.py); solange sie nicht bereit ist, spielt die gerechnete Fassung.
# probe_okt: Oktave, in der die Aufnahme am natürlichsten klingt (statt „okt“); probe_cut: Filter für die Aufnahme
PROBE_SCHLUESSEL = ("probe", "probe_okt", "probe_cut")
GRUND = {"typ": "saege", "pegel": 0.7, "okt": 0, "art": "folgen", "a": 1.5, "d": 1.0, "s": 0.8, "r": 3.0, "cut": 2500.0,
         "res": 0.1, "fenv": 0.5, "verst": 12.0, "vib": 0.0, "vibrate": 5.0, "ta": 0.3, "tb": 3.0, "hauch": 0.0,
         "vel": 0.5, "breite": 0.7, "artwert": 0.5, "lfo": 0.0, "lforate": 0.2, "halt": 3.0, "hall": 0.5, "echo": 0.0}
FX_GRUND = {"hall": 0.35, "groesse": 0.6, "daempf": 0.4, "echo": 0.0, "echozeit": 0.45, "echorueck": 0.35, "breite": 1.0}


def S(name, **kw):
    """Ein Grundklang aus KLANG mit Änderungen."""
    d = dict(KLANG[name])
    d.update(kw)
    d["_klang"] = name
    return d


def _k(typ, **kw):
    d = dict(GRUND)
    d["typ"] = typ
    d.update(kw)
    return d


# ---------------------------------------------------------------------------------------------------------------------
# Grundklänge (eine Schicht)
# ---------------------------------------------------------------------------------------------------------------------
KLANG = {
    # Streicher
    "streicher": _k("saege", probe="geige", a=1.2, d=1.0, s=0.85, r=2.5, cut=2200, res=0.1, fenv=0.4, verst=14, tb=5, vib=10, vibrate=5,
                    lfo=0.15, lforate=0.15, halt=3.5, hall=0.55, breite=0.9),
    "cello": _k("saege", probe="vc", okt=-1, a=0.6, d=1.0, s=0.9, r=1.8, cut=1400, res=0.15, fenv=0.6, verst=8, tb=3, vib=14,
                vibrate=5.5, halt=2.5, hall=0.45, breite=0.4),
    "geige": _k("saege", probe="geige", okt=1, a=0.8, s=0.85, r=2.0, cut=3500, verst=10, tb=4, vib=12, vibrate=5.8, halt=3.0, hall=0.6),
    "bratsche": _k("saege", probe="bra", a=0.9, s=0.85, r=2.2, cut=1800, res=0.2, verst=9, tb=3, vib=11, vibrate=5.2, halt=3.0),
    "pizzicato": _k("zupf", probe="pizz", a=0.002, d=2.0, s=0.0, r=0.5, ta=0.996, tb=0.5, cut=4000, halt=0.3, hall=0.5, echo=0.2,
                    vel=0.8),
    # Stimmen
    "chor_aah": _k("chor", probe="aah", ta=0.0, verst=18, a=1.5, s=0.9, r=3.0, cut=3000, vib=8, vibrate=4.8, halt=3.5, hall=0.6),
    "chor_ooh": _k("chor", probe="ooh", ta=3.5, verst=16, a=1.6, s=0.9, r=3.0, cut=1800, vib=7, vibrate=4.6, halt=3.5, hall=0.6),
    "moenche": _k("chor", probe="ooh", ta=3.0, okt=-1, verst=10, a=2.0, s=0.95, r=3.5, cut=1200, vib=4, halt=4.0, hall=0.7),
    "engel": _k("chor", probe="aah", ta=1.8, okt=1, verst=22, a=2.2, s=0.85, r=4.0, cut=4200, hauch=0.15, vib=9, halt=4.0, hall=0.8),
    # Glanz
    "glasharfe": _k("glocke", probe="glas", ta=1, okt=1, a=0.003, d=3.5, s=0.0, r=1.0, tb=0.6, cut=18000, halt=0.2, hall=0.6,
                    echo=0.25, vel=0.8),
    "kristall": _k("glocke", probe="glock", ta=1, okt=2, a=0.002, d=2.5, s=0.0, r=0.8, tb=0.8, cut=18000, halt=0.2, hall=0.7,
                   echo=0.3, art="funken", artwert=0.6),
    "celesta": _k("fm", probe="cel", ta=7.0, tb=1.2, okt=1, a=0.002, d=1.2, s=0.0, r=0.6, cut=9000, halt=0.2, hall=0.5, vel=0.8),
    "kalimba": _k("zupf", probe="kal", probe_okt=1, ta=0.992, tb=0.35, a=0.002, d=1.5, s=0.0, r=0.4, cut=6000, halt=0.2, hall=0.4, echo=0.1,
                  vel=0.8),
    "spieluhr": _k("glocke", probe="spiel", ta=0, okt=2, a=0.002, d=1.5, s=0.0, r=0.6, tb=1.0, cut=18000, halt=0.2, hall=0.55, echo=0.2),
    "vibraphon": _k("fm", probe="mar", ta=4.0, tb=0.8, a=0.002, d=2.5, s=0.0, r=1.0, cut=8000, lfo=0.0, halt=0.3, hall=0.5, vel=0.8),
    # Erde
    "tanpura": _k("zupf", ta=0.9993, tb=0.8, hauch=1.0, a=0.002, d=6.0, s=0.0, r=4.0, cut=5000, art="bordun",
                  artwert=1.0, okt=-1, halt=8.0, hall=0.5),
    "klangschale": _k("glocke", ta=2, a=0.8, d=8.0, s=1.0, r=6.0, tb=0.3, cut=18000, halt=6.0, hall=0.7, vel=0.6),
    "didgeridoo": _k("chor", probe="didge", probe_okt=-1, ta=3.0, okt=-2, verst=4, a=0.4, s=1.0, r=2.0, cut=700, res=0.5, lfo=0.8, lforate=0.4,
                     art="bordun", hauch=0.1, halt=6.0, hall=0.3),
    "hackbrett": _k("zupf", probe="hack", ta=0.998, tb=0.7, a=0.002, d=3.0, s=0.0, r=0.6, cut=7000, halt=0.2, hall=0.45, echo=0.2,
                    vel=0.8),
    "sitar": _k("zupf", probe="sitar", ta=0.999, tb=0.9, hauch=0.8, a=0.002, d=4.0, s=0.0, r=1.0, cut=6000, halt=0.3, hall=0.45),
    "gong": _k("glocke", ta=2, okt=-2, a=0.01, d=10.0, s=0.0, r=3.0, tb=0.2, cut=18000, art="tief", artwert=60,
               halt=1.0, hall=0.8),
    # Luft
    "floete": _k("pfeif", probe="fl", probe_okt=1, ta=0.85, tb=0.9, a=0.15, s=0.9, r=1.2, cut=6000, vib=15, vibrate=5.0, hauch=0.05, halt=2.0,
                 hall=0.55),
    "bansuri": _k("pfeif", probe="shaku", ta=0.75, tb=0.6, a=0.25, s=0.9, r=1.5, cut=5000, vib=20, vibrate=4.5, hauch=0.1, halt=2.2,
                  hall=0.6, echo=0.2),
    "panfloete": _k("orgel", probe="pan", probe_okt=1, ta=0.3, tb=1.0, hauch=0.15, a=0.08, s=0.9, r=1.0, cut=5000, vib=6, halt=1.8, hall=0.55),
    "duduk": _k("puls", probe="eh", ta=0.2, a=0.2, s=0.9, r=1.4, cut=1200, res=0.3, vib=18, vibrate=5.0, halt=2.2, hall=0.5),
    "okarina": _k("orgel", probe="oka", probe_okt=1, ta=0.15, tb=0.0, hauch=0.05, a=0.06, s=0.9, r=0.8, cut=5000, vib=5, halt=1.6, hall=0.5),
    # Tasten
    "rhodes": _k("fm", ta=1.0, tb=1.8, a=0.003, d=1.8, s=0.2, r=0.8, cut=6000, halt=0.8, hall=0.4, vel=0.8),
    "orgel_weich": _k("orgel", probe="orgel", ta=0.6, tb=0.0, a=0.05, s=1.0, r=1.0, cut=4000, lfo=0.1, lforate=6.0, halt=2.5, hall=0.5),
    "harmonium": _k("puls", probe="akk", ta=0.35, a=0.1, s=0.95, r=1.2, cut=1800, res=0.15, halt=2.5, hall=0.45),
    "warmpad": _k("saege", tb=3, verst=16, cut=900, res=0.2, fenv=1.2, a=2.5, r=4.0, lfo=0.4, lforate=0.1, halt=4.0,
                  hall=0.6, breite=1.0),
    "analog_strings": _k("saege", tb=4, verst=20, cut=1600, a=0.9, r=2.5, lfo=0.2, lforate=3.0, halt=3.0, hall=0.55),
    "synthglocke": _k("fm", ta=3.5, tb=2.5, a=0.002, d=2.0, s=0.1, r=1.2, cut=9000, halt=0.4, hall=0.6, echo=0.25),
    # Tiefe
    "subbass": _k("orgel", ta=0.1, tb=0.0, okt=-2, a=0.05, s=1.0, r=0.8, cut=400, art="tief", artwert=62, halt=1.5,
                  hall=0.1, breite=0.0),
    "bassbordun": _k("saege", probe="kb", tb=2, okt=-2, cut=300, res=0.3, a=2.0, s=1.0, r=4.0, art="bordun", halt=6.0, hall=0.3,
                     breite=0.2),
    "dunkler_drone": _k("saege", tb=3, okt=-1, cut=500, res=0.5, a=3.0, s=1.0, r=5.0, lfo=1.0, lforate=0.05,
                        art="bordun", artwert=1.0, halt=8.0, hall=0.7),
    "harfe": _k("zupf", probe="fharfe", ta=0.997, tb=0.6, a=0.002, d=3.0, s=0.0, r=0.8, cut=6000, halt=0.3, hall=0.55,
                echo=0.15, vel=0.8),
    "koto": _k("zupf", probe="koto", ta=0.996, tb=0.75, a=0.002, d=2.5, s=0.0, r=0.6, cut=6000, halt=0.3, hall=0.45, vel=0.8),
    "zither": _k("zupf", probe="zit", ta=0.997, tb=0.8, a=0.002, d=3.0, s=0.0, r=0.8, cut=7000, halt=0.3, hall=0.5, vel=0.8),
    "psalter": _k("zupf", probe="psa", okt=1, ta=0.998, tb=0.9, a=0.002, d=3.0, s=0.0, r=0.8, cut=8000, halt=0.3, hall=0.55),
    "streichpsalter": _k("saege", probe="psab", okt=1, tb=2, verst=6, a=0.9, s=0.9, r=2.5, cut=3000, vib=6, halt=3.0,
                         hall=0.65),
    "mbira": _k("zupf", probe="mbira", ta=0.993, tb=0.4, a=0.002, d=1.8, s=0.0, r=0.5, cut=5000, halt=0.2, hall=0.45,
                echo=0.15, vel=0.8),
    "handglocken": _k("glocke", probe="hglo", ta=0, okt=1, a=0.002, d=3.0, s=0.0, r=1.0, cut=18000, halt=0.3, hall=0.6),
    "roehrenglocken": _k("glocke", probe="rgl", ta=0, a=0.002, d=5.0, s=0.0, r=1.5, cut=18000, halt=0.3, hall=0.7),
    "kontrabass": _k("saege", probe="kb", okt=-2, tb=2, cut=500, res=0.2, a=0.4, s=0.95, r=1.5, halt=2.5, hall=0.3,
                     breite=0.2),
    "cello_tremolo": _k("saege", probe="vctrem", okt=-1, tb=3, verst=10, cut=1600, lfo=0.3, lforate=7.0, a=0.8, s=0.9,
                        r=2.0, halt=3.0, hall=0.5),
    "klarinette": _k("orgel", probe="klar", ta=0.2, tb=1.0, a=0.1, s=0.9, r=1.0, cut=3000, vib=6, halt=2.0, hall=0.5),
    "horn": _k("saege", probe="horn", okt=-1, tb=1, cut=900, res=0.15, a=0.4, s=0.9, r=1.6, halt=2.5, hall=0.6),
    "kirchenorgel": _k("orgel", probe="rorg", ta=0.7, tb=0.0, a=0.08, s=1.0, r=1.5, cut=4000, halt=3.0, hall=0.8),
    "schatten": _k("saege", tb=2, okt=-1, cut=650, res=0.25, fenv=0.8, a=1.8, s=0.9, r=3.5, verst=6, halt=3.5, hall=0.6,
                   breite=0.6),
}

# ---------------------------------------------------------------------------------------------------------------------
# Das Sortiment: 8 Richtungen × 8 Einträge
# Farbe (Bild) und LED (Taste) je Richtung – kein Blau
# ---------------------------------------------------------------------------------------------------------------------


def E(name, kurz, art, schichten, atmo=None, fx=None):
    return {"name": name, "kurz": kurz, "art": art, "schichten": schichten, "atmo": atmo or {}, "fx": fx or {}}


def A(typ, pegel=0.4, farbe=0.5, bew=0.4, reakt=0.4):
    return {"typ": typ, "pegel": pegel, "farbe": farbe, "bew": bew, "reakt": reakt}


RICHTUNGEN = [
    {"key": "streicher", "name": "Streicher", "farbe": "#e8b04a", "led": (150, 100, 20), "eintraege": [
        E("Streicher-Teppich", "breit, langsam", "instrument", [S("streicher")]),
        E("Cello tief", "eine Oktave drunter", "instrument", [S("cello")]),
        E("Geigen hoch", "hell, singend", "instrument", [S("geige", pegel=0.55)]),
        E("Bratsche", "warm, mittig", "instrument", [S("bratsche")]),
        E("Pizzicato", "gezupft, mit Echo", "instrument", [S("pizzicato")], fx={"echo": 0.25}),
        E("Harfe", "gezupft, perlend", "instrument", [S("harfe")]),
        E("Kammer", "Streicher + Bordun", "vibe", [S("streicher", pegel=0.6), S("cello", pegel=0.5, art="tief", artwert=60),
                                                   S("tanpura", pegel=0.35)]),
        E("Nebelwald", "Streicher · Hauch · Wind", "vibe", [S("streicher", pegel=0.65),
                                                              S("floete", okt=1, art="funken", artwert=0.25, pegel=0.3),
                                                              S("bassbordun", pegel=0.35)],
          atmo=A("wind", 0.25, 0.3, 0.3), fx={"hall": 0.5, "groesse": 0.8}),
    ]},
    {"key": "stimmen", "name": "Stimmen", "farbe": "#ff6096", "led": (160, 30, 70), "eintraege": [
        E("Chor Aah", "offen, hell", "instrument", [S("chor_aah")]),
        E("Chor Ooh", "rund, weich", "instrument", [S("chor_ooh")]),
        E("Mönche", "tief, ernst", "instrument", [S("moenche")], fx={"hall": 0.55, "groesse": 0.9}),
        E("Engel", "hoch, hauchig", "instrument", [S("engel", pegel=0.55)], fx={"hall": 0.6, "groesse": 0.9}),
        E("Tempel", "Chor · Schale · Drone", "vibe", [S("chor_ooh", pegel=0.55), S("klangschale", pegel=0.4,
                                                                                   art="funken", artwert=0.35),
                                                    S("dunkler_drone", pegel=0.35)],
          atmo=A("tempel", 0.3, 0.5, 0.3), fx={"hall": 0.6, "groesse": 0.95}),
        E("Kathedrale", "Orgel-Luft, Riesenhall", "vibe", [S("orgel_weich", okt=-1, pegel=0.45),
                                                            S("chor_aah", okt=1, pegel=0.35, a=3.0)],
          fx={"hall": 0.85, "groesse": 1.0, "daempf": 0.25}),
        E("Sirenen", "Stimmen mit Glas-Echo", "vibe", [S("engel", pegel=0.5), S("glasharfe", art="echo", artwert=0.5,
                                                                                 pegel=0.3)],
          fx={"echo": 0.3, "echozeit": 0.5}),
        E("Schatten-Chor", "Ooh mit Bass", "vibe", [S("chor_ooh", pegel=0.55), S("moenche", pegel=0.4, art="tief",
                                                                                artwert=60), S("subbass", pegel=0.3)]),
    ]},
    {"key": "glanz", "name": "Glanz", "farbe": "#ffd98a", "led": (170, 130, 50), "eintraege": [
        E("Glasharfe", "funkelnd, Oktave hoch", "instrument", [S("glasharfe")]),
        E("Kristallglocken", "nur ab und zu", "instrument", [S("kristall", artwert=0.8)]),
        E("Celesta", "Spieldose, zart", "instrument", [S("celesta")]),
        E("Kalimba", "zupft deine Töne nach", "instrument", [S("kalimba")]),
        E("Mbira", "Daumenklavier, warm", "instrument", [S("mbira")]),
        E("Marimba", "Holz, rund", "instrument", [S("vibraphon")]),
        E("Sternenstaub", "Glas · Glitzer · Echo", "vibe", [S("glasharfe", art="funken", artwert=0.5, pegel=0.5),
                                                              S("kristall", art="echo", artwert=0.45, pegel=0.3),
                                                              S("warmpad", pegel=0.3, okt=0)],
          atmo=A("tropfen", 0.25, 0.6, 0.4), fx={"echo": 0.3, "hall": 0.5}),
        E("Windspiel", "Glocken im Wind", "vibe", [S("kristall", okt=2, artwert=0.7, pegel=0.45),
                                                   S("spieluhr", art="funken", artwert=0.3, pegel=0.3)],
          atmo=A("wind", 0.35, 0.6, 0.5)),
    ]},
    {"key": "erde", "name": "Erde", "farbe": "#ff9000", "led": (160, 60, 0), "eintraege": [
        E("Tanpura", "Grundton-Bordun", "instrument", [S("tanpura", pegel=0.6)]),
        E("Klangschale", "gestrichen, schwebend", "instrument", [S("klangschale")], atmo=A("klangschale", 0.25, 0.6, 0.3)),
        E("Didgeridoo-Bordun", "tiefes Brummen", "instrument", [S("didgeridoo", pegel=0.55)]),
        E("Hackbrett", "gezupft, hell", "instrument", [S("hackbrett")]),
        E("Sitar-Summen", "mit Schnarren", "instrument", [S("sitar")]),
        E("Koto", "japanische Zither", "instrument", [S("koto")]),
        E("Wüste", "Sitar · Tanpura · Flöte", "vibe", [S("sitar", pegel=0.45), S("tanpura", pegel=0.4),
                                                       S("bansuri", art="funken", artwert=0.3, pegel=0.35)],
          atmo=A("wind", 0.3, 0.7, 0.4)),
        E("Lagerfeuer", "Hackbrett, Knistern", "vibe", [S("hackbrett", pegel=0.45), S("warmpad", pegel=0.3, cut=700)],
          atmo=A("knistern", 0.5, 0.5, 0.5)),
    ]},
    {"key": "luft", "name": "Luft", "farbe": "#3dd68c", "led": (0, 140, 40), "eintraege": [
        E("Flöte", "klar, singend", "instrument", [S("floete")]),
        E("Shakuhachi", "Bambus, Atem", "instrument", [S("bansuri")], fx={"echo": 0.2}),
        E("Panflöte", "hohl, hauchig", "instrument", [S("panfloete")]),
        E("Englischhorn", "warm, klagend", "instrument", [S("duduk")]),
        E("Okarina", "rund, einfach", "instrument", [S("okarina")]),
        E("Wüstenwind", "Flöte · Sand", "vibe", [S("bansuri", pegel=0.5), S("warmpad", pegel=0.25, cut=600)],
          atmo=A("wind", 0.45, 0.6, 0.6)),
        E("Bergnebel", "Flöte über Fläche", "vibe", [S("floete", pegel=0.45, art="schweben"),
                                                     S("streicher", pegel=0.35, cut=1500)],
          atmo=A("wind", 0.2, 0.3, 0.2), fx={"hall": 0.55, "groesse": 0.85}),
        E("Atem", "nur Hauch", "vibe", [S("floete", pegel=0.35, hauch=0.4, ta=0.4)], atmo=A("wind", 0.35, 0.4, 0.4)),
    ]},
    {"key": "tasten", "name": "Tasten", "farbe": "#f5d90a", "led": (140, 120, 0), "eintraege": [
        E("Rhodes", "weiches E-Piano", "instrument", [S("rhodes")]),
        E("Orgel weich", "luftig", "instrument", [S("orgel_weich", pegel=0.55)]),
        E("Akkordeon", "Balg, warm", "instrument", [S("harmonium")]),
        E("Warme Fläche", "analog, breit", "instrument", [S("warmpad")]),
        E("Analog-Strings", "70er-Schimmer", "instrument", [S("analog_strings")]),
        E("Renaissance-Orgel", "Pfeifen, luftig", "instrument", [S("kirchenorgel", pegel=0.55)],
          fx={"hall": 0.6, "groesse": 0.9}),
        E("Glut", "warme Fläche, Knistern", "vibe", [S("warmpad", pegel=0.6), S("rhodes", pegel=0.3, art="funken",
                                                                                 artwert=0.4)],
          atmo=A("knistern", 0.4, 0.4, 0.4)),
        E("Akkord-Teppich", "legt Akkorde dazu", "vibe", [S("analog_strings", art="akkord", artwert=1.0, pegel=0.45),
                                                          S("bassbordun", pegel=0.3)]),
    ]},
    {"key": "tiefe", "name": "Tiefe", "farbe": "#e5484d", "led": (160, 10, 10), "eintraege": [
        E("Sub-Bass", "nur tiefe Töne", "instrument", [S("subbass", pegel=0.7)]),
        E("Bass-Bordun", "hält den Grundton", "instrument", [S("bassbordun", pegel=0.6)]),
        E("Dunkler Drone", "Grundton + Quinte", "instrument", [S("dunkler_drone", pegel=0.55)]),
        E("Kontrabass", "tief, gestrichen", "instrument", [S("kontrabass")]),
        E("Gewitter", "dunkel, Donner-Sub", "vibe", [S("dunkler_drone", pegel=0.5), S("subbass", pegel=0.45),
                                                    S("schatten", pegel=0.35, art="echo", artwert=0.6)],
          atmo=A("grollen", 0.7, 0.5, 0.4, 1.0)),
        E("Höhle", "Tropfen, tiefe Fläche", "vibe", [S("warmpad", okt=-1, cut=600, pegel=0.5),
                                                    S("glasharfe", art="funken", artwert=0.2, pegel=0.25)],
          atmo=A("tropfen", 0.5, 0.3, 0.5), fx={"hall": 0.7, "groesse": 1.0}),
        E("Unterwasser", "gefiltert, Meer", "vibe", [S("warmpad", cut=450, lfo=1.5, lforate=0.08, pegel=0.55),
                                                     S("glasharfe", art="echo", artwert=0.7, pegel=0.25, cut=2500)],
          atmo=A("meer", 0.45, 0.2, 0.4), fx={"echo": 0.25, "echozeit": 0.7}),
        E("Abgrund", "Drone, Mönche, Grollen", "vibe", [S("dunkler_drone", pegel=0.5), S("moenche", okt=-2, pegel=0.35)],
          atmo=A("grollen", 0.5, 0.3, 0.3, 0.6), fx={"hall": 0.7, "groesse": 1.0}),
    ]},
    {"key": "natur", "name": "Natur", "farbe": "#b04ad0", "led": (110, 20, 140), "eintraege": [
        E("Regen", "sanft, mit Fläche", "geraeusch", [S("warmpad", pegel=0.2, cut=600)], atmo=A("regen", 0.6, 0.5, 0.5)),
        E("Meer", "Wellen", "geraeusch", [S("warmpad", pegel=0.18, cut=500)], atmo=A("meer", 0.7, 0.5, 0.4)),
        E("Wind", "weht mit deinem Spiel", "geraeusch", [], atmo=A("wind", 0.6, 0.5, 0.5, 0.7)),
        E("Feuer", "Knistern", "geraeusch", [S("warmpad", pegel=0.15, cut=500)], atmo=A("knistern", 0.7, 0.5, 0.5)),
        E("Höhlentropfen", "in deiner Tonart", "geraeusch", [], atmo=A("tropfen", 0.7, 0.4, 0.6),
          fx={"hall": 0.7, "groesse": 1.0}),
        E("Donnergrollen", "harte Schläge donnern", "geraeusch", [], atmo=A("grollen", 0.8, 0.5, 0.4, 1.2)),
        E("Regenwald", "Regen, Kalimba", "vibe", [S("kalimba", art="funken", artwert=0.4, pegel=0.4)],
          atmo=A("regen", 0.45, 0.6, 0.6)),
        E("Sternennacht", "Tropfen, Glas, Fläche", "vibe", [S("glasharfe", art="funken", artwert=0.3, pegel=0.3),
                                                             S("warmpad", pegel=0.3)],
          atmo=A("tropfen", 0.35, 0.6, 0.3), fx={"hall": 0.6}),
    ]},
]
EIGENE = {"key": "eigene", "name": "Eigene", "farbe": "#f3e9d8", "led": (120, 110, 90)}


def eintrag(r, e):
    """Eintrag e der Richtung r (Kopie) – oder None."""
    try:
        return copy.deepcopy(RICHTUNGEN[r]["eintraege"][e])
    except (IndexError, TypeError, KeyError):
        return None


def finden(name):
    for ri, r in enumerate(RICHTUNGEN):
        for ei, e in enumerate(r["eintraege"]):
            if e["name"] == name:
                return ri, ei
    return None


# ---------------------------------------------------------------------------------------------------------------------
# Übersetzen für den Klangkern
# ---------------------------------------------------------------------------------------------------------------------
def schicht_werte(s, bereit=None):
    """25 Zahlen einer Schicht (Wörter → Zahlen). bereit: {Kürzel: Satz-Nummer} der geladenen Aufnahmen –
    ist die Aufnahme der Schicht dabei, spielt sie statt der gerechneten Fassung."""
    d = dict(GRUND)
    d.update({k: v for k, v in (s or {}).items() if not k.startswith("_") and k not in PROBE_SCHLUESSEL})
    pr = (s or {}).get("probe")
    if bereit and pr in bereit:
        from . import klang_proben as KP
        halt = KP.INSTRUMENTE.get(pr, {}).get("halt", True)
        d["typ"], d["ta"] = TYP_PROBE, float(bereit[pr])
        if "probe_okt" in s:
            d["okt"] = float(s["probe_okt"]) + float((s or {}).get("_okt_regler", 0))
        d["cut"] = min(18000.0, float(s.get("probe_cut", 16000.0)) * float((s or {}).get("_hell", 1.0)))
        d["res"], d["fenv"], d["lfo"], d["hauch"], d["vib"] = 0.05, 0.0, 0.0, 0.0, 0.0
        if not halt:                         # gezupft/angeschlagen: der natürliche Ausklang der Aufnahme
            d["s"], d["d"] = 1.0, 1.0
            d["halt"] = max(float(d["halt"]), 2.5)
    out = []
    for n in NAMEN:
        v = d[n]
        if n == "typ":
            v = TYP.get(v, v) if isinstance(v, str) else v
        elif n == "art":
            v = ART.get(v, v) if isinstance(v, str) else v
        out.append(float(v))
    return out


def befehle(vibe, platz, lautheit=1.0, bereit=None):
    """Befehle, die den Platz mit diesem Vibe belegen: drei Schichten (leere = Pegel 0) und die Atmosphäre.
    bereit: geladene Aufnahmen {Kürzel: Satz-Nummer} (sonst alles gerechnet)."""
    out = []
    sch = list((vibe or {}).get("schichten") or [])[:3]
    for i in range(3):
        if i < len(sch):
            w = schicht_werte(sch[i], bereit)
            w[1] *= lautheit
        else:
            w = schicht_werte({"pegel": 0.0})
            w[1] = 0.0
        out.append("L %d %d " % (platz, i) + " ".join(_z(x) for x in w))
    a = (vibe or {}).get("atmo") or {}
    name = a.get("typ", "aus")
    typ = ATMO.get(name, 0) if isinstance(name, str) else int(name)
    satz, farbe = 0, a.get("farbe", 0.5)
    if bereit and ATMO_AUFNAHME.get(name) in bereit:        # echte Geräusch-Aufnahme statt gerechnet
        typ, satz, farbe = ATMO["aufnahme"], bereit[ATMO_AUFNAHME[name]], 0.55 + 0.45 * float(farbe)
    out.append("A %d %d %s %s %s %s %d" % (platz, typ, _z(a.get("pegel", 0.0) * lautheit), _z(farbe),
                                           _z(a.get("bew", 0.4)), _z(a.get("reakt", 0.4)), satz))
    return out


def fx_befehl(vibe, hall_regler=1.0, echo_regler=1.0, raum=1.0, breite=1.0, echozeit=1.0):
    f = dict(FX_GRUND)
    f.update((vibe or {}).get("fx") or {})
    return "F %s %s %s %s %s %s %s" % (_z(f["hall"] * hall_regler), _z(min(1.0, f["groesse"] * raum)), _z(f["daempf"]),
                                       _z(f["echo"] * echo_regler), _z(min(2.0, f["echozeit"] * echozeit)),
                                       _z(f["echorueck"]), _z(f["breite"] * breite))


def anpassen(vibe, hell=1.0, oktave=0, atmo=1.0):
    """Regler auf den Klang anwenden: Helligkeit (Filter), Oktave (alle Schichten), Geräusch-Lautstärke."""
    if not vibe or (hell == 1.0 and not oktave and atmo == 1.0):
        return vibe
    v = copy.deepcopy(vibe)
    for s in v.get("schichten") or []:
        if hell != 1.0:
            s["cut"] = max(60.0, min(18000.0, float(s.get("cut", GRUND["cut"])) * hell))
            s["_hell"] = hell
        if oktave:
            s["okt"] = int(round(float(s.get("okt", 0)))) + int(oktave)
            s["_okt_regler"] = int(oktave)
    if v.get("atmo") and atmo != 1.0:
        v["atmo"]["pegel"] = float(v["atmo"].get("pegel", 0.4)) * atmo
    return v


def _z(x):
    return ("%.5f" % float(x)).rstrip("0").rstrip(".") or "0"


def beschreibung(vibe, bereit=None):
    """Kurze Zeilen „was spielt hier“ für die Würfel-Seite: [(klang, verhalten, pegel, okt, echt)] und Atmosphäre."""
    zeilen = []
    for s in (vibe or {}).get("schichten") or []:
        k = s.get("_klang") or s.get("typ", "")
        zeilen.append((KLANG_NAME.get(k, str(k).capitalize()), ART_TEXT.get(s.get("art", "folgen"), ""),
                       float(s.get("pegel", 0.7)), int(round(float(s.get("okt", 0)))),
                       bool(bereit) and s.get("probe") in bereit))
    a = (vibe or {}).get("atmo") or {}
    atmo = ATMO_TEXT.get(a.get("typ")) if a.get("typ") and a.get("typ") != "aus" else None
    return zeilen, atmo


KLANG_NAME = {"streicher": "Streicher", "cello": "Cello", "geige": "Geigen", "bratsche": "Bratsche",
              "pizzicato": "Pizzicato", "chor_aah": "Chor Aah", "chor_ooh": "Chor Ooh", "moenche": "Mönche",
              "engel": "Engel", "glasharfe": "Glasharfe", "kristall": "Kristall", "celesta": "Celesta",
              "kalimba": "Kalimba", "spieluhr": "Spieluhr", "vibraphon": "Vibraphon", "tanpura": "Tanpura",
              "klangschale": "Klangschale", "didgeridoo": "Didgeridoo", "hackbrett": "Hackbrett", "sitar": "Sitar",
              "gong": "Gong", "floete": "Flöte", "bansuri": "Bansuri", "panfloete": "Panflöte", "duduk": "Duduk",
              "okarina": "Okarina", "rhodes": "Rhodes", "orgel_weich": "Orgel", "harmonium": "Harmonium",
              "warmpad": "Warme Fläche", "analog_strings": "Analog-Strings", "synthglocke": "Synth-Glocke",
              "subbass": "Sub-Bass", "bassbordun": "Bass-Bordun", "dunkler_drone": "Dunkler Drone",
              "schatten": "Schatten", "harfe": "Harfe", "koto": "Koto", "zither": "Zither", "psalter": "Psalter",
              "streichpsalter": "Streichpsalter", "mbira": "Mbira", "handglocken": "Handglocken",
              "roehrenglocken": "Röhrenglocken", "kontrabass": "Kontrabass", "cello_tremolo": "Cello Tremolo",
              "klarinette": "Klarinette", "horn": "Horn", "kirchenorgel": "Renaissance-Orgel"}

# ---------------------------------------------------------------------------------------------------------------------
# Würfel
# ---------------------------------------------------------------------------------------------------------------------
# Rollen: Fläche (trägt), Stütze (Grund), Funke (oben drauf)
FLAECHE = ["streichpsalter", "cello_tremolo", "kirchenorgel", "klarinette", "streicher", "chor_aah", "chor_ooh", "engel", "warmpad", "analog_strings", "orgel_weich", "klangschale",
           "floete", "bratsche", "harmonium", "bansuri", "moenche"]
STUETZE = ["kontrabass", "horn", "cello", "bassbordun", "dunkler_drone", "tanpura", "didgeridoo", "subbass", "schatten", "moenche", "gong"]
FUNKE = ["harfe", "koto", "zither", "psalter", "mbira", "handglocken", "roehrenglocken", "glasharfe", "kristall", "celesta", "kalimba", "spieluhr", "vibraphon", "hackbrett", "pizzicato", "rhodes",
         "synthglocke", "sitar", "panfloete"]
WILD_ARTEN = ["echo", "akkord", "schweben", "funken"]

WORT_A = ["Bernstein", "Nebel", "Glut", "Moos", "Kristall", "Wüsten", "Mond", "Sternen", "Rauch", "Silber", "Kupfer",
          "Asche", "Salz", "Honig", "Farn", "Gewitter", "Lehm", "Harz", "Dämmer", "Funken", "Quell", "Wurzel", "Feder",
          "Bronze", "Zimt", "Schilf", "Lava", "Tau", "Rost", "Opal"]
WORT_B = ["höhle", "tal", "garten", "tempel", "see", "wald", "turm", "hain", "grotte", "meer", "pfad", "kammer",
          "insel", "brunnen", "schlucht", "halle", "lichtung", "steppe", "quelle", "feuer", "weide", "nebel", "ufer",
          "tor", "moor"]


def name_wuerfeln(rnd=random):
    a, b = rnd.choice(WORT_A), rnd.choice(WORT_B)
    return f"{a}{b}" if not a.endswith(b[:2]) else f"{a}-{b.capitalize()}"


def _zittern(s, rnd, staerke):
    """Kleine Abweichungen, damit kein Würfeln genau gleich klingt."""
    s = dict(s)
    f = 0.15 + 0.5 * staerke
    for k, (lo, hi) in {"a": (0.002, 6.0), "r": (0.2, 8.0), "cut": (200.0, 9000.0), "verst": (0.0, 30.0),
                        "vib": (0.0, 25.0), "hall": (0.0, 1.0), "lfo": (0.0, 1.5)}.items():
        if k in s and isinstance(s[k], (int, float)):
            v = float(s[k]) * (1.0 + rnd.uniform(-f, f))
            if k == "lfo" and rnd.random() < 0.3 * staerke:
                v += rnd.uniform(0.0, 0.6)
            s[k] = max(lo, min(hi, v))
    return s


def wuerfeln(wildheit=0.4, rnd=None, richtung=None):
    """Neuen Vibe bauen: Fläche + meist eine Stütze + oft ein Funke, manchmal Atmosphäre.
    wildheit 0 = ruhig und vertraut, 1 = mehr Verhalten wie Echo/Akkord, weitere Oktaven, mehr Bewegung.
    richtung (key) bevorzugt Klänge dieser Richtung für die Fläche."""
    rnd = rnd or random.Random()
    w = max(0.0, min(1.0, float(wildheit)))
    flaeche_pool = list(FLAECHE)
    if richtung:
        eig = [s.get("_klang") for r in RICHTUNGEN if r["key"] == richtung for e in r["eintraege"]
               for s in e["schichten"] if s.get("_klang")]
        bevorzugt = [k for k in eig if k in FLAECHE]
        if bevorzugt:
            flaeche_pool = bevorzugt * 3 + flaeche_pool
    schichten = []
    f = rnd.choice(flaeche_pool)
    s1 = S(f, pegel=round(rnd.uniform(0.5, 0.7), 2))
    if rnd.random() < 0.25 * w:
        s1["art"] = "schweben"
    schichten.append(_zittern(s1, rnd, w))
    if rnd.random() < 0.8:
        st = rnd.choice([k for k in STUETZE if k != f])
        s2 = S(st, pegel=round(rnd.uniform(0.3, 0.45), 2))
        if s2.get("art") == "folgen" and rnd.random() < 0.6:
            s2["art"], s2["artwert"] = "tief", 60
        schichten.append(_zittern(s2, rnd, w))
    if rnd.random() < 0.65 + 0.2 * w:
        fu = rnd.choice(FUNKE)
        s3 = S(fu, pegel=round(rnd.uniform(0.25, 0.4), 2))
        if rnd.random() < 0.3 + 0.5 * w:
            s3["art"] = rnd.choice(WILD_ARTEN)
            s3["artwert"] = {"echo": rnd.uniform(0.3, 0.7), "akkord": rnd.choice([0.0, 1.0]),
                             "schweben": 0.5, "funken": rnd.uniform(0.25, 0.6)}[s3["art"]]
        else:
            s3["art"], s3["artwert"] = "funken", rnd.uniform(0.3, 0.6)
        if rnd.random() < 0.3 * w:
            s3["okt"] = int(s3.get("okt", 0)) + rnd.choice([-1, 1])
        schichten.append(_zittern(s3, rnd, w))
    atmo = {}
    if rnd.random() < 0.45:
        typ = rnd.choice(["wind", "regen", "meer", "knistern", "tropfen", "grollen"])
        atmo = A(typ, round(rnd.uniform(0.15, 0.4), 2), round(rnd.uniform(0.2, 0.8), 2), round(rnd.uniform(0.2, 0.7), 2),
                 round(rnd.uniform(0.2, 0.8), 2))
    fx = {"hall": round(rnd.uniform(0.3, 0.6 + 0.2 * w), 2), "groesse": round(rnd.uniform(0.5, 1.0), 2),
          "daempf": round(rnd.uniform(0.2, 0.6), 2)}
    if any(s.get("echo", 0) > 0 or s.get("art") == "echo" for s in schichten) or rnd.random() < 0.3 * w:
        fx.update(echo=round(rnd.uniform(0.15, 0.35), 2), echozeit=round(rnd.choice([0.33, 0.45, 0.6, 0.75]), 2))
        for s in schichten[1:]:
            s["echo"] = max(float(s.get("echo", 0.0)), 0.2)
    return {"name": name_wuerfeln(rnd), "kurz": "gewürfelt", "art": "vibe", "schichten": schichten, "atmo": atmo,
            "fx": fx, "gewuerfelt": True}


def pruefen():
    """Alle Einträge vollständig? (für Tests) → Liste der Fehler"""
    fehler = []
    for r in RICHTUNGEN:
        if not 6 <= len(r["eintraege"]) <= 10:
            fehler.append(f"{r['name']}: {len(r['eintraege'])} Einträge")
        if "blau" in r["farbe"].lower():
            fehler.append(r["name"])
        for e in r["eintraege"]:
            if len(e["schichten"]) > 3:
                fehler.append(f"{e['name']}: zu viele Schichten")
            if not e["schichten"] and not e["atmo"]:
                fehler.append(f"{e['name']}: leer")
            for s in e["schichten"]:
                for k in s:
                    if not k.startswith("_") and k not in GRUND and k not in PROBE_SCHLUESSEL:
                        fehler.append(f"{e['name']}: unbekannter Wert {k}")
                if s.get("typ") not in TYP or s.get("art", "folgen") not in ART:
                    fehler.append(f"{e['name']}: Typ/Art")
            if e["atmo"] and e["atmo"].get("typ") not in ATMO:
                fehler.append(f"{e['name']}: Atmosphäre")
    return fehler


# ---------------------------------------------------------------------------------------------------------------------
# Lautstärke-Ausgleich – gemessen mit klang/lautheit_messen.py (nach Änderungen am Sortiment oder am Klangkern neu messen;
# tests/klangteppich_test.py prüft, dass jeder Eintrag einen Wert hat)
# ---------------------------------------------------------------------------------------------------------------------
LAUT = {
    'Streicher-Teppich': 1.11, 'Cello tief': 1.27, 'Geigen hoch': 1.58, 'Bratsche': 1.11, 'Pizzicato': 1.91,
    'Harfe': 1.6, 'Kammer': 0.78, 'Nebelwald': 0.95, 'Chor Aah': 0.6, 'Chor Ooh': 0.31, 'Mönche': 0.65, 'Engel': 0.91,
    'Tempel': 0.44, 'Kathedrale': 0.32, 'Sirenen': 1.24, 'Schatten-Chor': 0.39, 'Glasharfe': 2.36,
    'Kristallglocken': 2.58, 'Celesta': 2.67, 'Kalimba': 1.75, 'Mbira': 1.81, 'Marimba': 1.49, 'Sternenstaub': 1.72,
    'Windspiel': 1.1, 'Tanpura': 0.53, 'Klangschale': 1.09, 'Didgeridoo-Bordun': 1.5, 'Hackbrett': 1.48,
    'Sitar-Summen': 0.48, 'Koto': 1.53, 'Wüste': 0.5, 'Lagerfeuer': 1.34, 'Flöte': 0.81, 'Shakuhachi': 1.05,
    'Panflöte': 0.57, 'Englischhorn': 1.15, 'Okarina': 0.64, 'Wüstenwind': 0.62, 'Bergnebel': 0.83, 'Atem': 1.27,
    'Rhodes': 1.36, 'Orgel weich': 0.95, 'Akkordeon': 0.85, 'Warme Fläche': 1.06, 'Analog-Strings': 1.13,
    'Renaissance-Orgel': 1.08, 'Glut': 1.07, 'Akkord-Teppich': 1.14, 'Sub-Bass': 1.04, 'Bass-Bordun': 1.68,
    'Dunkler Drone': 2.11, 'Kontrabass': 1.13, 'Gewitter': 0.52, 'Höhle': 1.0, 'Unterwasser': 1.03, 'Abgrund': 0.74,
    'Regen': 1.09, 'Meer': 0.55, 'Wind': 0.55, 'Feuer': 0.98, 'Höhlentropfen': 1.31, 'Donnergrollen': 0.51,
    'Regenwald': 1.41, 'Sternennacht': 1.73,
}
KLANG_LAUT = {
    'streicher': 1.11, 'cello': 1.27, 'geige': 1.24, 'bratsche': 1.11, 'pizzicato': 1.91, 'chor_aah': 0.6,
    'chor_ooh': 0.31, 'moenche': 0.63, 'engel': 0.77, 'glasharfe': 2.36, 'kristall': 2.75, 'celesta': 2.67,
    'kalimba': 1.75, 'spieluhr': 2.8, 'vibraphon': 1.49, 'tanpura': 0.45, 'klangschale': 1.09, 'didgeridoo': 1.18,
    'hackbrett': 1.48, 'sitar': 0.48, 'gong': 1.38, 'floete': 0.81, 'bansuri': 1.04, 'panfloete': 0.57, 'duduk': 1.15,
    'okarina': 0.64, 'rhodes': 1.36, 'orgel_weich': 0.74, 'harmonium': 0.85, 'warmpad': 1.06, 'analog_strings': 1.13,
    'synthglocke': 1.51, 'subbass': 1.04, 'bassbordun': 1.44, 'dunkler_drone': 1.66, 'harfe': 1.6, 'koto': 1.53,
    'zither': 1.4, 'psalter': 1.35, 'streichpsalter': 1.14, 'mbira': 1.81, 'handglocken': 2.22,
    'roehrenglocken': 1.83, 'kontrabass': 1.13, 'cello_tremolo': 1.2, 'klarinette': 0.59, 'horn': 1.17,
    'kirchenorgel': 0.68, 'schatten': 1.16,
}
LAUT_PROBE = {
    'Streicher-Teppich': 1.36, 'Cello tief': 2.03, 'Geigen hoch': 2.63, 'Bratsche': 1.85, 'Pizzicato': 4.22,
    'Harfe': 3.35, 'Kammer': 0.83, 'Nebelwald': 1.26, 'Chor Aah': 1.78, 'Chor Ooh': 1.35, 'Mönche': 1.36,
    'Engel': 1.39, 'Tempel': 0.98, 'Kathedrale': 1.54, 'Sirenen': 2.17, 'Schatten-Chor': 1.36, 'Glasharfe': 4.75,
    'Kristallglocken': 3.93, 'Celesta': 3.92, 'Kalimba': 3.83, 'Mbira': 3.36, 'Marimba': 4.53, 'Sternenstaub': 1.76,
    'Windspiel': 1.43, 'Tanpura': 0.53, 'Klangschale': 0.94, 'Didgeridoo-Bordun': 5.26, 'Hackbrett': 3.58,
    'Sitar-Summen': 3.38, 'Koto': 3.77, 'Wüste': 0.86, 'Lagerfeuer': 1.44, 'Flöte': 1.8, 'Shakuhachi': 2.31,
    'Panflöte': 1.51, 'Englischhorn': 1.91, 'Okarina': 1.89, 'Wüstenwind': 1.14, 'Bergnebel': 1.49, 'Atem': 1.47,
    'Rhodes': 1.36, 'Orgel weich': 1.78, 'Akkordeon': 2.2, 'Warme Fläche': 1.06, 'Analog-Strings': 1.13,
    'Renaissance-Orgel': 1.38, 'Glut': 1.14, 'Akkord-Teppich': 1.17, 'Sub-Bass': 1.04, 'Bass-Bordun': 6.0,
    'Dunkler Drone': 2.11, 'Kontrabass': 3.57, 'Gewitter': 0.52, 'Höhle': 0.76, 'Unterwasser': 1.17, 'Abgrund': 0.71,
    'Regen': 1.07, 'Meer': 0.73, 'Wind': 0.77, 'Feuer': 1.03, 'Höhlentropfen': 0.84, 'Donnergrollen': 0.51,
    'Regenwald': 1.31, 'Sternennacht': 1.36,
}
KLANG_LAUT_PROBE = {
    'streicher': 1.36, 'cello': 2.03, 'geige': 2.07, 'bratsche': 1.85, 'pizzicato': 4.23, 'chor_aah': 1.78,
    'chor_ooh': 1.35, 'moenche': 1.59, 'engel': 1.59, 'glasharfe': 4.75, 'kristall': 4.05, 'celesta': 3.92,
    'kalimba': 3.83, 'spieluhr': 3.79, 'vibraphon': 4.53, 'tanpura': 0.45, 'klangschale': 1.09, 'didgeridoo': 4.17,
    'hackbrett': 3.58, 'sitar': 3.38, 'gong': 1.38, 'floete': 1.8, 'bansuri': 2.33, 'panfloete': 1.51, 'duduk': 1.91,
    'okarina': 1.89, 'rhodes': 1.36, 'orgel_weich': 1.4, 'harmonium': 2.2, 'warmpad': 1.06, 'analog_strings': 1.13,
    'synthglocke': 1.51, 'subbass': 1.04, 'bassbordun': 6.0, 'dunkler_drone': 1.66, 'harfe': 3.35, 'koto': 3.77,
    'zither': 3.27, 'psalter': 3.49, 'streichpsalter': 2.61, 'mbira': 3.36, 'handglocken': 2.26,
    'roehrenglocken': 3.33, 'kontrabass': 3.57, 'cello_tremolo': 4.11, 'klarinette': 1.51, 'horn': 1.3,
    'kirchenorgel': 0.72, 'schatten': 1.16,
}


# Echte Aufnahmen höchstens so weit hochziehen (+6 dB): leise Aufnahmen (Sitar, Didgeridoo, Bass-Bordun …) wurden bis
# zum 6-Fachen verstärkt – mit ihnen ihr Grundrauschen. Das klang wie ein „viel zu hoher Gain“ (06.12.). Lieber etwas
# leiser als rauschen; nachregeln geht mit der Lautstärke des Klangs.
PROBE_HOCH_MAX = 2.0


def lautheit(vibe, bereit=None):
    """Ausgleichs-Faktor: Sortiment = gemessen (mit echten Aufnahmen bzw. gerechnet, je nachdem, was gerade spielt);
    Gewürfeltes = Mittel der Grundklänge (mehr Schichten = etwas leiser)."""
    v = vibe or {}
    sch = [s for s in v.get("schichten") or [] if float(s.get("pegel", 0.7)) > 0]
    echt = bool(bereit) and any(s.get("probe") in bereit for s in sch)
    tab = LAUT_PROBE if echt else LAUT
    if not v.get("gewuerfelt") and v.get("name") in tab:
        return min(tab[v["name"]], PROBE_HOCH_MAX) if echt else tab[v["name"]]
    import math
    if not sch:
        return 0.8

    def faktor(s):
        if bereit and s.get("probe") in bereit:
            return min(KLANG_LAUT_PROBE.get(s.get("_klang"), 1.0), PROBE_HOCH_MAX)
        return KLANG_LAUT.get(s.get("_klang"), 1.0)
    summe = sum(float(s.get("pegel", 0.7)) for s in sch)
    log_mittel = sum(float(s.get("pegel", 0.7)) * math.log(faktor(s)) for s in sch) / summe
    return max(0.25, min(6.0, math.exp(log_mittel) * (1.0 if len(sch) == 1 else 0.85)))
