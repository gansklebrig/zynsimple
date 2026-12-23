// ZynSimple: Tasten und Drehregler des Zynthian V5 als Zusatz-Controller für Mixxx.
// Der DJ-Helfer schickt: Tasten als Note 1–24 (an/aus), Drehregler als CC 1–4 (relativ, 64 = Mitte).
// Zurück an den Helfer: Note n = LED-Farbe (0 aus, 1 glimmen, 2 gold, 3 rot, 4 grün, 5 gelb),
// CC 100/101 = Tempo × 10, CC 102 = Schlag, CC 103 = läuft (Takt), CC 104 = Musik läuft,
// SysEx = Text für die Hinweisleiste: T|Einblendung · B|Belegung der Regler · V|Werte · W|Warnung · S|Decks.
// Befehle an Mixxx (vom Helfer, von ZynSimple oder vom Handy): CC 110/111 = Tempo von außen × 10,
// CC 112 = Bibliothek-Bereich, CC 113 = gefundenen Titel in Deck 1/2 laden, CC 114 = Deck ▶/❚❚,
// CC 115 = Ton zurücksetzen (1 = Panik, 2 = alles auf normal) · 3 = alles anhalten (vor dem Beenden).
//
// MIXER = ÜBERGANG zum anderen Deck (im Takt, 8 Takte, Bässe getauscht) · MIXER halten + Regler = Länge
// EBENEN (ALT + MIXER wechselt) – und EFFEKTE, solange CTRL gehalten wird:
//   MISCHEN   R1 Titel wählen (drücken: ins freie Deck laden)
//             R2 ohne DDJ: Überblenden A ⇄ B (drücken: Mitte) · mit DDJ: Gesamtlautstärke (drücken: normal)
//             R3 Filter Deck A (drücken: aus) · R4 Filter Deck B (drücken: aus)
//             F1–F4 und ALT + F1–F4 = 8 PAD-EFFEKTE (halten = an, loslassen = aus): Stotter, Echo, Hall,
//             Bandbremse, Wirbel, Tauchen, Steigen, Bass weg … – Pad halten + Regler drehen = anderer Effekt
//             (Liste und Belegung: dj/pads.py, ☰ → „Pads“) · PAD blättert durch 3 Seiten (Live, Flächen, Breaks) · PAD halten + Pad halten: Regler 1 = Effekt, Regler 2 = Spur
//   DECK A / DECK B  (nur ohne DDJ – sonst hat der DDJ seine eigenen Regler)
//             R1 Tiefen (drücken: Bass weg/zurück) · R2 Mitten · R3 Höhen (drücken: normal) · R4 Lautstärke
//             F1–F4 Spuren dieses Decks: Drums · Bass · Melodie · Vocals
//   HANDPAN   R1 Handpan-Lautstärke · R2 Handpan-Effekt Stärke (drücken: an/aus)
//             R3 Gesamtlautstärke (drücken: normal) · R4 Handpan-Effekt wählen (mit Kopfhörer am DDJ: Kopfhörer)
//             F1 Handpan an/aus · F2 Effekt an/aus · F3 nächster Effekt · F4 Durchsage
//   CTRL HALTEN = EFFEKTE
//             R1 Effekt 1 Stärke (ganz links = aus) · drücken: an/aus
//             R2 Effekt 1 wählen (Echo, Hall, Flanger …) · drücken: wirkt auf A+B → A → B
//             R3/R4 dasselbe für Effekt 2 · F1–F4 Loop 4 · 8 · 16 Schläge · Loop aus
//             CTRL kurz tippen: Vorhören A → B → aus (nur mit Kopfhörer am DDJ)
// IMMER
//   SEL Titel ins freie Deck · ▲ ▼ Titel · ◀ in Deck A · ▶ in Deck B (spielt das Deck: nochmal drücken) · PLAY Deck A ▶/❚❚ (ALT: B) · ADMIN + REC 5 s halten = Aufnahme
//   (das wertet der DJ-Helfer aus – dj/rec_halten.py – und schickt nach 5 s die Hotkey-Aktion „aufnahme“)
//   ALT + SEL = „Passt als Nächstes“ · ALT + ZS3 = Ordner
//   PAD Pad-Seite weiter (ALT: Auto-DJ) · TEMPO tippen (ALT: Sync) · ZS3 große Liste · ALT + ▲ ▼ Sterne
//   STOP Panik: Effekte, Filter, Loops aus, alle Spuren wieder an

var ZynV5 = {};
ZynV5.cfg = (typeof ZynV5Config !== "undefined") ? ZynV5Config : { autoRec: false, clock: true, handpanFx: false, folgen: false };
ZynV5.N = { MENU: 1, MIXER: 2, CTRL: 3, ZS3: 4, ALT: 5, TEMPO: 6, PAD: 7, F1: 8, REC: 9, STOP: 10, PLAY: 11, F2: 12,
    BACK: 13, UP: 14, SEL: 15, F3: 16, LEFT: 17, DOWN: 18, RIGHT: 19, F4: 20, DREH1: 21, DREH2: 22, DREH3: 23, DREH4: 24 };
ZynV5.F = [8, 12, 16, 20];
// Mit DDJ: Mischen und Handpan. Ohne DDJ zusätzlich je Deck eine Ebene mit Höhen/Mitten/Tiefen und Lautstärke.
// Höhen/Mitten/Tiefen von Deck A und B auch mit DDJ an den Zynthian-Reglern (MIXER schaltet durch)
// Handpan-Ebene nur, wenn der Handpan-Eingang eingeschaltet ist (☰ → Handpan-Eingang)
ZynV5.ebenen = function() { return ZynV5.hpAn() ? ["MISCHEN", "DECK A", "DECK B", "HANDPAN"] : ["MISCHEN", "DECK A", "DECK B"]; };
ZynV5.hpAn = function() { return !!ZynV5.cfg.handpanFx && ZynV5.auxDa(); };
ZynV5.EBENE_FARBE = { "MISCHEN": 2, "DECK A": 5, "DECK B": 5, "HANDPAN": 3 };   // MIXER-LED (Effekte: grün, solange CTRL)
ZynV5.EBENE_TEXT = { "MISCHEN": "Mischen", "DECK A": "Deck A (Höhen, Mitten, Tiefen)", "DECK B": "Deck B (Höhen, Mitten, Tiefen)", "HANDPAN": "Handpan" };
ZynV5.EQ_NAME = ["Tiefen", "Mitten", "Höhen"];
ZynV5.bassVorher = [1, 1];
ZynV5.STEM_FARBE = [3, 2, 4, 5];        // Drums rot, Bass gold, Melodie grün, Vocals gelb
ZynV5.STEM_NAME = ["Drums", "Bass", "Melodie", "Vocals"];
ZynV5.LOOPS = [4, 8, 16];
ZynV5.HANDPAN_FX = "[EffectRack1_EffectUnit3]";
// Effekte zum Durchschalten – Nummer in der Mixxx-Liste (dj-einrichten.py legt die Reihenfolge fest)
// art = Grundstellung des Charakter-Reglers (Mixxx lädt jeden Effekt so, dass man ihn NICHT hört: Echo und Hall mit „Send“ 0 …)
// plus = der Titel bleibt voll, Echo und Hall kommen dazu – sonst wird überblendet
ZynV5.FX = [{ nr: 1, name: "Echo", art: 0.6, plus: true }, { nr: 3, name: "Hall", art: 0.6, plus: true }, { nr: 2, name: "Flanger", art: 0.8 },
    { nr: 4, name: "Phaser", art: 0.8 }, { nr: 6, name: "Tremolo", art: 0.7 }, { nr: 7, name: "Autopan", art: 0.8 },
    { nr: 5, name: "Bitcrusher", art: 0.3 }, { nr: 8, name: "Verzerrung", art: 0.4 }];
ZynV5.ZIEL_TEXT = ["Deck A", "Deck B", "A + B"];

ZynV5.ddj = function() { return ZynV5.cfg.ddj !== false; };
ZynV5.kh = function() { return ZynV5.cfg.kopfhoerer !== false; };
ZynV5.reiheOk = function() { return typeof ZynSimpleFxReihe !== "undefined" && ZynSimpleFxReihe === true; };
ZynV5.auxDa = function() { return ZynV5.hole("[Auxiliary1]", "input_configured") > 0; };
ZynV5.auxUm = function(key, text) {
    if (!ZynV5.hpAn()) { ZynV5.zeige("Handpan-Eingang ist aus – einschalten: ☰ → „Handpan-Eingang“"); return 0; }
    var v = ZynV5.umschalten("[Auxiliary1]", key); ZynV5.zeige(text + (v ? " an" : " aus")); return v;
};
ZynV5.ebene = 0;
ZynV5.alt = false;
ZynV5.fx = false;                       // CTRL gehalten → Regler und F1–F4 = Effekte
ZynV5.fxBenutzt = false;
ZynV5.fuehrend = 0;
ZynV5.ziel = [2, 2];                    // Effekt 1/2: 0 = Deck A, 1 = Deck B, 2 = beide
ZynV5.fxWahl = [0, 1, 0];               // Index in ZynV5.FX für Effekt 1, 2 und die Handpan
ZynV5.fxDreh = [0, 0, 0];               // gesammelte Drehschritte (Effektwechsel entprellt)
ZynV5.fxTimer = [0, 0, 0];
ZynV5.verbindungen = [];
ZynV5.extMsb = 0;
ZynV5.extBpm = 0;
ZynV5.gesendet = {};

// ---------------------------------------------------------------------------------------------
// Grundlagen
// ---------------------------------------------------------------------------------------------
ZynV5.led = function(nr, code) { midi.sendShortMsg(0x90, nr, code); };
ZynV5.setze = function(g, k, v) { try { engine.setValue(g, k, v); } catch (e) { } };
ZynV5.hole = function(g, k) { try { var v = engine.getValue(g, k); return (typeof v === "number" && isFinite(v)) ? v : 0; } catch (e) { return 0; } };
ZynV5.umschalten = function(g, k) { ZynV5.setze(g, k, ZynV5.hole(g, k) ? 0 : 1); return ZynV5.hole(g, k); };
ZynV5.verbinde = function(g, k, fn) {
    try { var c = engine.makeConnection(g, k, ZynV5.sicher(fn)); if (c) { c.trigger(); ZynV5.verbindungen.push(c); } } catch (e) { }
};
// Fehler im Skript dürfen Mixxx nie anhalten (sonst erscheint ein Fehlerfenster und die Tasten tun nichts mehr)
ZynV5.sicher = function(fn) {
    return function() {
        try { return fn.apply(null, arguments); } catch (e) { try { print("ZynV5: " + e); } catch (e2) { } }
    };
};
ZynV5.timer = function(ms, fn, einmal) { try { return engine.beginTimer(ms, ZynV5.sicher(fn), !!einmal); } catch (e) { return 0; } };
ZynV5.pz = function(v) { return Math.round(v * 100) + " %"; };
ZynV5.deckName = function(d) { return d === 1 ? "A" : "B"; };

// Text an die Hinweisleiste (über den DJ-Helfer): jedes Zeichen als zwei 7-Bit-Bytes (Umlaute bleiben erhalten)
ZynV5.sage = function(art, text) {
    var s = art + "|" + text, d = [0xF0, 0x7D];
    for (var i = 0; i < s.length && i < 400; i++) { var c = s.charCodeAt(i); d.push((c >> 7) & 0x7F, c & 0x7F); }
    d.push(0xF7);
    try { midi.sendSysexMsg(d, d.length); } catch (e) { }
};
// nur senden, wenn sich etwas geändert hat (Belegung, Werte, Warnung)
ZynV5.sageNeu = function(art, text) {
    if (ZynV5.gesendet[art] === text) { return; }
    ZynV5.gesendet[art] = text;
    ZynV5.sage(art, text);
};
ZynV5.zeige = function(text) { ZynV5.sage("T", text); };

ZynV5.stemDeck = function() { return ZynV5.alt ? 2 : 1; };
ZynV5.hatStems = function(deck) { return ZynV5.hole("[Channel" + deck + "]", "stem_count") > 0; };
ZynV5.vorne = function() { return ZynV5.fuehrend || 1; };
ZynV5.unit = function(e) { return e === 2 ? ZynV5.HANDPAN_FX : "[EffectRack1_EffectUnit" + (e + 1) + "]"; };
ZynV5.slot = function(e) { return ZynV5.unit(e).replace("]", "_Effect1]"); };

// ---------------------------------------------------------------------------------------------
// Was die Regler gerade tun – für die Hinweisleiste (Name ~ drücken ~ Mitte-Markierung)
// ---------------------------------------------------------------------------------------------
ZynV5.ansicht = function() {
    if (ZynV5.fx) { return "EFFEKTE"; }
    var e = ZynV5.ebenen();
    return e[Math.min(ZynV5.ebene, e.length - 1)];
};
ZynV5.ebeneDeck = function() { var a = ZynV5.ansicht(); return a === "DECK A" ? 1 : (a === "DECK B" ? 2 : 0); };
ZynV5.eqGruppe = function(d) { return "[EqualizerRack1_[Channel" + d + "]_Effect1]"; };
// EQ-Wert 0…4 (1 = normal) ⇄ Reglerstellung 0…1 (Mitte = normal): unten fein bis „aus“, oben bis +12 dB
ZynV5.eqPos = function(v) { return v <= 1 ? Math.sqrt(Math.max(0, v)) * 0.5 : 0.5 + (Math.min(4, v) - 1) / 6; };
ZynV5.eqWert = function(p) { p = Math.max(0, Math.min(1, p)); return p <= 0.5 ? Math.pow(p / 0.5, 2) : 1 + (p - 0.5) * 6; };
ZynV5.eqText = function(v) { return v < 0.02 ? "aus" : (Math.abs(v - 1) < 1e-6 ? "normal" : (v > 1 ? "+" : "") + (20 * Math.log(v) / Math.LN10).toFixed(1) + " dB"); };

ZynV5.belegung = function() {
    var a = ZynV5.ansicht(), f, ids = ZynV5.reglerIds(a, ZynV5.alt), altIds = ZynV5.reglerIds(a, !ZynV5.alt);
    var r = ids.map(function(id, i) {
        var k = ZynV5.KAT[id];
        return [ZynV5.kName(id), k.druck || "", k.mitte ? 1 : 0, altIds[i] !== id ? (ZynV5.alt ? "sonst: " : "ALT: ") + ZynV5.kName(altIds[i]) : ""];
    });
    if (a === "EFFEKTE") {
        f = "F1 Loop 4 · F2 Loop 8 · F3 Loop 16 · F4 Loop aus";
    } else if (a === "DECK A" || a === "DECK B") {
        f = ZynV5.hatStems(ZynV5.ebeneDeck()) ? "F1–F4 Spuren: Drums · Bass · Melodie · Vocals" : "F1–F4 Spuren an/aus – nur bei Stem-Titeln";
    } else if (a === "HANDPAN") {
        f = "F1 Handpan an/aus · F2 Effekt an/aus · F3 nächster Effekt · F4 Durchsage";
    } else {
        var b0 = ZynV5.padBasis(), nm = [];
        for (var pi = 0; pi < 4; pi++) { nm.push("F" + (pi + 1) + " " + ZynV5.padName(ZynV5.padBelegung[b0 + pi])); }
        f = "S" + (ZynV5.padSeite + 1) + " " + ZynV5.PAD_SEITEN[ZynV5.padSeite] + ": " + nm.join(" · ") +
            (ZynV5.alt ? "" : " · ALT: 4 weitere") + " · PAD: Seite";
    }
    return { r: r, f: f };
};

// Wert jedes Reglers 0…1 (−1 = kein Balken)
ZynV5.werte = function() {
    return ZynV5.reglerIds(ZynV5.ansicht(), ZynV5.alt).map(function(id) { return ZynV5.KAT[id].wert(); });
};

ZynV5.ebeneMelden = function() {
    var b = ZynV5.belegung();
    var teile = [ZynV5.ansicht(), ZynV5.alt ? 1 : 0, ZynV5.fx ? (ZynV5.fxBenutzt ? 2 : 1) : 0];
    b.r.forEach(function(x) { teile.push(x.join("~")); });
    teile.push(b.f);
    ZynV5.sageNeu("B", teile.join("|"));
    ZynV5.werteMelden();
};

ZynV5.werteMelden = function() {
    ZynV5.sageNeu("V", ZynV5.werte().map(function(w) { return w < 0 ? "-" : Math.max(0, Math.min(1, w)).toFixed(2); }).join("|"));
};

// ---------------------------------------------------------------------------------------------
// Ton-Wächter: Warum ist nichts zu hören? (steht dauerhaft unten, bis es behoben ist)
// ---------------------------------------------------------------------------------------------
// Gewarnt wird nur, wenn wirklich nichts zu hören ist: ist ein Deck da, das man hört, darf das andere leise, weggeblendet
// oder zugefiltert sein – so bereitet man ja den nächsten Titel vor (vorher stand dann dauernd die rote Zeile da).
// stop: STOP (Panik) behebt es · sonst braucht es „☰ → Kein Ton?“ (alles auf normal).
ZynV5.deckProbleme = function(d) {
    var p = [], H = ZynV5.hole, xf = H("[Master]", "crossfader"), g = "[Channel" + d + "]", n = "Deck " + ZynV5.deckName(d);
    var dazu = function(text, stop) { p.push({ text: n + text, stop: !!stop }); };
    if (H(g, "mute")) { dazu(" ist stummgeschaltet"); }
    if (!ZynV5.ddj() && H(g, "volume") < 0.05) { dazu(": Lautstärke 0"); }
    if (!ZynV5.ddj() && ((d === 1 && xf > 0.97) || (d === 2 && xf < -0.97))) { dazu(" ist weggeblendet (Überblenden)"); }
    var sc = Math.min(4, H(g, "stem_count")), s, stumm = 0, leise = 0;
    for (s = 1; s <= sc; s++) {
        if (H("[Channel" + d + "_Stem" + s + "]", "mute")) { stumm++; }
        else if (H("[Channel" + d + "_Stem" + s + "]", "volume") < 0.02) { leise++; }
    }
    if (sc > 0 && stumm + leise === sc) { dazu(": alle Spuren stumm", !leise); }
    var eqg = ZynV5.eqGruppe(d);
    if (H(eqg, "parameter1") < 0.02 && H(eqg, "parameter2") < 0.02 && H(eqg, "parameter3") < 0.02) { dazu(": Höhen, Mitten und Tiefen ganz unten"); }
    var fl = H("[QuickEffectRack1_" + g + "]", "super1");
    if (fl < 0.06 || fl > 0.94) { dazu(": Filter ganz zu", true); }
    return p;
};
ZynV5.tonProbleme = function() {
    var p = [], laeuft = 0, hoerbar = false;
    if (ZynV5.hole("[Master]", "gain") < 0.05) { p.push({ text: "Gesamtlautstärke steht auf 0", stop: false }); }
    if (!ZynV5.ueb) {                      // im Übergang ist ein Deck mit Absicht leise
        for (var d = 1; d <= 2; d++) {
            if (!ZynV5.hole("[Channel" + d + "]", "play")) { continue; }
            var q = ZynV5.deckProbleme(d);
            laeuft++;
            if (!q.length) { hoerbar = true; }
            p = p.concat(q.map(function(x) { x.deck = true; return x; }));
        }
        if (hoerbar) { p = p.filter(function(x) { return !x.deck; }); }
    }
    if (ZynV5.hole("[Auxiliary1]", "talkover")) { p.push({ text: "Durchsage an – Musik wird leiser", stop: true }); }
    return p;
};

ZynV5.tonPruefen = function() {
    var p = ZynV5.tonProbleme();
    var stop = p.every(function(x) { return x.stop; });
    ZynV5.sageNeu("W", p.length ? "⚠ Kein Ton? " + p.slice(0, 2).map(function(x) { return x.text; }).join(" · ") +
        (stop ? "  →  STOP = alles wieder an" : "  →  ☰ → „Kein Ton?“ stellt alles auf normal") : "");
};

// ---------------------------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------------------------
ZynV5.init = function(id, debugging) {
    ZynV5.seitenOrdnen();
    ZynV5.verbinde("[Library]", "focused_widget", function(v) { ZynV5.sage("F", v); });
    // ☰ → ⚙ Einstellungen: Keylock und Quantize für beide Decks (nur, wenn dort etwas eingestellt wurde)
    ["keylock", "quantize"].forEach(function(was) {
        if (typeof ZynV5.cfg[was] === "boolean") {
            ZynV5.setze("[Channel1]", was, ZynV5.cfg[was] ? 1 : 0); ZynV5.setze("[Channel2]", was, ZynV5.cfg[was] ? 1 : 0);
        }
    });
    // Handpan/Mikro (Zynthian-Eingänge) in den Mix, mit eigener Effekt-Einheit 3
    // Handpan-Eingang nur anfassen, wenn Mixxx dafür wirklich ein Eingangsgerät hat – sonst öffnet Mixxx eine
    // Rückfrage („kein Eingabegerät für diesen Aux“), die am Zynthian niemand wegtippen kann
    // Das steht erst fest, wenn Mixxx die Soundkarte öffnet – und das kommt NACH init. Bis 11.82 schauten wir nur hier nach:
    // die Handpan blieb stumm, obwohl sie in ☰ „AN“ war, bis jemand in der Handpan-Ebene F1 drückte.
    if (ZynV5.cfg.handpanFx) {
        ZynV5.verbinde("[Auxiliary1]", "input_configured", function(v) {
            if (!v) { return; }
            ZynV5.setze("[Auxiliary1]", "main_mix", 1);
            ZynV5.setze("[Auxiliary1]", "master", 1);
            ZynV5.setze("[EffectRack1_EffectUnit2]", "group_[Auxiliary1]_enable", 0);
            ZynV5.setze(ZynV5.HANDPAN_FX, "group_[Auxiliary1]_enable", 1);
            ZynV5.ebeneMelden(); ZynV5.fLeds();
        });
    }
    // Lautstärke am Zynthian-Ausgang (Einstellungen → DJ-Pult); der MASTER-Regler am DDJ ist reine Hardware
    if (ZynV5.cfg.lautstaerke) { ZynV5.setze("[Master]", "gain", Math.max(0, Math.min(5, ZynV5.cfg.lautstaerke / 100))); }
    // Effekte: ohne DDJ wirken beide auf beide Decks (einfach). Mit DDJ: Effekt 1 auf A, Effekt 2 auf B –
    // aber nur, wenn noch nichts zugeordnet ist (am DDJ bestimmt CH SELECT, wohin BEAT FX wirkt)
    [0, 1].forEach(function(e) {
        var u = ZynV5.unit(e);
        if (!ZynV5.ddj()) { ZynV5.zielSetzen(e, 2); return; }
        if (!ZynV5.hole(u, "group_[Channel1]_enable") && !ZynV5.hole(u, "group_[Channel2]_enable")
            && !ZynV5.hole(u, "group_[Master]_enable")) { ZynV5.zielSetzen(e, e); }
        else { ZynV5.ziel[e] = ZynV5.hole(u, "group_[Channel1]_enable") ? (ZynV5.hole(u, "group_[Channel2]_enable") ? 2 : 0) : 1; }
    });
    // Mixxx schaltet beim Start alle Effekt-Einheiten ein, mit vollem Anteil – die Musik soll aber trocken anfangen:
    // „Stärke“ ganz links = aus, aufdrehen = an
    [0, 1, 2].forEach(function(e) {
        ZynV5.fxSchalten(e, false);
        if (!ZynV5.ddj() || e === 2) { ZynV5.setze(ZynV5.unit(e), "mix", 0.5); }
    });
    // Welcher Effekt ist geladen? (Nummer in der Liste → unser Name) – sonst Echo/Hall laden
    ZynV5.timer(1500, function() {
        if (ZynV5.reiheOk()) { ZynV5.padVorladen(); }
        [0, 1, 2].forEach(function(e) {
            var nr = ZynV5.hole(ZynV5.slot(e), "loaded_effect"), i;
            for (i = 0; i < ZynV5.FX.length; i++) { if (ZynV5.FX[i].nr === nr) { ZynV5.fxWahl[e] = i; ZynV5.fxGrundstellung(e); return; } }
            if (ZynV5.reiheOk() && (e < 2 || !ZynV5.hole(ZynV5.slot(e), "loaded"))) { ZynV5.fxLaden(e, ZynV5.fxWahl[e]); }
            else { ZynV5.fxWahl[e] = -1; }
        });
        // BEAT FX am DDJ: ON/OFF schaltet den „fokussierten“ Effekt – ohne Fokus (0) tat es gar nichts
        var u = "[EffectRack1_EffectUnit1]";
        if (!ZynV5.hole(u, "focused_effect")) { ZynV5.setze(u, "focused_effect", 1); }
        if (!ZynV5.hole(ZynV5.slot(0), "loaded")) { ZynV5.setze(ZynV5.slot(0), "effect_selector", 1); }
        ZynV5.ebeneMelden();
    }, true);
    // LEDs
    ZynV5.F.forEach(function(nr, i) {
        ZynV5.verbinde("[Sampler" + (i + 1) + "]", "play_indicator", function() { ZynV5.fLeds(); });
        ZynV5.verbinde("[Sampler" + (i + 1) + "]", "track_loaded", function() { ZynV5.fLeds(); });
    });
    for (var dk = 1; dk <= 2; dk++) {
        ZynV5.verbinde("[Channel" + dk + "]", "stem_count", function() { ZynV5.fLeds(); ZynV5.ebeneMelden(); });
        ZynV5.verbinde("[Channel" + dk + "]", "loop_enabled", function() { ZynV5.fLeds(); });
        for (var st = 1; st <= 4; st++) {
            ZynV5.verbinde("[Channel" + dk + "_Stem" + st + "]", "mute", function() { ZynV5.fLeds(); });
        }
    }
    ZynV5.verbinde("[Channel1]", "play", function() { ZynV5.playLed(); });
    ZynV5.verbinde("[Channel2]", "play", function() { ZynV5.playLed(); });
    ZynV5.verbinde("[Recording]", "status", function(v) { ZynV5.sage("R", v === 2 ? 1 : 0); ZynV5.led(ZynV5.N.REC, v === 2 ? 3 : (v === 1 ? 5 : 1)); });
    ZynV5.verbinde("[Auxiliary1]", "main_mix", function() { ZynV5.fLeds(); });
    ZynV5.verbinde("[Channel1]", "pfl", function() { ZynV5.ctrlLed(); });
    ZynV5.verbinde("[Channel2]", "pfl", function() { ZynV5.ctrlLed(); });
    ZynV5.verbinde("[EffectRack1_EffectUnit1]", "enabled", function() { ZynV5.fLeds(); });
    ZynV5.verbinde("[EffectRack1_EffectUnit2]", "enabled", function() { ZynV5.fLeds(); });
    ZynV5.verbinde(ZynV5.HANDPAN_FX, "enabled", function() { ZynV5.fLeds(); });
    [ZynV5.N.TEMPO, ZynV5.N.UP, ZynV5.N.DOWN, ZynV5.N.LEFT, ZynV5.N.RIGHT, ZynV5.N.SEL, ZynV5.N.ZS3, ZynV5.N.ALT]
        .forEach(function(n) { ZynV5.led(n, 1); });
    ZynV5.led(ZynV5.N.MIXER, 1);                      // MIXER = Übergang: glimmt, grün solange er läuft
    ZynV5.led(ZynV5.N.PAD, ZynV5.PAD_SEITE_FARBE[ZynV5.padSeite]);   // PAD = Pad-Seite (Farbe der Seite)
    // Takt für die TR-8S
    for (var d = 1; d <= Math.max(2, Math.min(4, ZynV5.hole("[Master]", "num_decks") || 2)); d++) {
        (function(deck) {
            ZynV5.verbinde("[Channel" + deck + "]", "beat_active", function(v) {
                if (v > 0 && deck === ZynV5.fuehrend && ZynV5.cfg.clock) { midi.sendShortMsg(0xB0, 102, 127); }
            });
        })(d);
    }
    // Takt kommt von außen (TR-8S oder Zynthian): neu geladene Titel laufen sofort im Takt mit
    if (ZynV5.cfg.folgen) {
        for (var s = 1; s <= 2; s++) {
            (function(deck) {
                ZynV5.verbinde("[Channel" + deck + "]", "track_loaded", function(v) {
                    if (v) { ZynV5.setze("[Channel" + deck + "]", "sync_enabled", 1); }
                });
            })(s);
        }
    }
    ZynV5.takt = ZynV5.timer(100, ZynV5.tempoSenden);
    if (ZynV5.cfg.autoRec) {
        ZynV5.timer(5000, function() {
            if (!ZynV5.hole("[Recording]", "status")) { ZynV5.setze("[Recording]", "toggle_recording", 1); }
        }, true);
    }
    ZynV5.timer(1500, function() { ZynV5.ebeneMelden(); ZynV5.fLeds(); ZynV5.ctrlLed(); }, true);
    // Playlist aus der Zentrale oder dem Menü: Auto-DJ spielt sie ab
    if (ZynV5.cfg.autoDjStart) {
        ZynV5.timer(3500, function() {
            ZynV5.setze("[AutoDJ]", "enabled", 1);
            ZynV5.zeige("▶ Playlist läuft (Auto-DJ) · ALT + PAD = Auto-DJ aus");
        }, true);
    }
    ZynV5.wiederaufnehmen();
    // Übersteuerungs-Schutz: übersteuert der Ausgang, nimmt das DJ-Pult die Gesamtlautstärke
    // schrittweise etwas zurück (höchstens alle 2 s um 1 dB) – Mixxx 2.4 hat keinen eigenen Limiter
    if (ZynV5.cfg.schutz !== false) {
        ZynV5.schutzZeit = 0;
        // Mixxx 2.4+: [Main],peak_indicator ([Master],peak_indicator gab es nie – der Schutz hat vorher nie ausgelöst)
        ZynV5.verbinde("[Main]", "peak_indicator", function(v) {
            if (!v) { return; }
            var jetzt = Date.now();
            if (jetzt - ZynV5.schutzZeit < 2000) { return; }
            ZynV5.schutzZeit = jetzt;
            var g = ZynV5.hole("[Master]", "gain");
            if (g > 0.25) {
                ZynV5.setze("[Master]", "gain", g * 0.89);
                ZynV5.zeige("⚠ Übersteuert – Gesamtlautstärke etwas zurück (" + Math.round(g * 89) + " %)");
            }
        });
    }
};

ZynV5.shutdown = function() {
    for (var n = 1; n <= 24; n++) { ZynV5.led(n, 0); }
    midi.sendShortMsg(0xB0, 103, 0);
};

// ---------------------------------------------------------------------------------------------
// LEDs
// ---------------------------------------------------------------------------------------------
ZynV5.ctrlLed = function() {
    if (ZynV5.fx) { ZynV5.led(ZynV5.N.CTRL, 4); return; }
    var a = ZynV5.hole("[Channel1]", "pfl"), b = ZynV5.hole("[Channel2]", "pfl");
    ZynV5.led(ZynV5.N.CTRL, a ? 2 : (b ? 5 : 1));
};
ZynV5.pflLed = ZynV5.ctrlLed;

ZynV5.fLeds = function() {
    var i, a = ZynV5.ansicht();
    if (a === "MISCHEN") {
        ZynV5.padLeds();
    } else if (ZynV5.ebeneDeck()) {
        var deck = ZynV5.ebeneDeck();
        var n = ZynV5.hatStems(deck) ? Math.min(4, ZynV5.hole("[Channel" + deck + "]", "stem_count")) : 0;
        for (i = 0; i < 4; i++) {
            if (i >= n) { ZynV5.led(ZynV5.F[i], 0); continue; }
            ZynV5.led(ZynV5.F[i], ZynV5.hole("[Channel" + deck + "_Stem" + (i + 1) + "]", "mute") ? 1 : ZynV5.STEM_FARBE[i]);
        }
    } else if (a === "EFFEKTE") {
        var dg = "[Channel" + ZynV5.vorne() + "]", an = ZynV5.hole(dg, "loop_enabled");
        for (i = 0; i < 3; i++) {
            ZynV5.led(ZynV5.F[i], an && Math.abs(ZynV5.hole(dg, "beatloop_size") - ZynV5.LOOPS[i]) < 0.01 ? 4 : 1);
        }
        ZynV5.led(ZynV5.F[3], an ? 3 : 1);
    } else {
        ZynV5.led(ZynV5.F[0], ZynV5.hole("[Auxiliary1]", "main_mix") ? 2 : 1);
        ZynV5.led(ZynV5.F[1], ZynV5.hole(ZynV5.HANDPAN_FX, "enabled") ? 4 : 1);
        ZynV5.led(ZynV5.F[2], 1);
        ZynV5.led(ZynV5.F[3], ZynV5.hole("[Auxiliary1]", "talkover") ? 3 : 1);
    }
};

// ---------------------------------------------------------------------------------------------
// Tempo/Takt für die TR-8S, regelmäßige Meldungen
// ---------------------------------------------------------------------------------------------
ZynV5.waehleDeck = function() {
    var best = 0, bestW = 0, xf = ZynV5.hole("[Master]", "crossfader");
    var decks = Math.max(2, Math.min(4, ZynV5.hole("[Master]", "num_decks") || 2));   // nur vorhandene Decks (sonst Log-Flut)
    for (var d = 1; d <= decks; d++) {
        var g = "[Channel" + d + "]";
        if (!ZynV5.hole(g, "play")) { continue; }
        var o = ZynV5.hole(g, "orientation");
        var w = ZynV5.hole(g, "volume") * (o === 0 ? Math.min(1, 1 - xf) : (o === 2 ? Math.min(1, 1 + xf) : 1));
        if (w > bestW) { bestW = w; best = d; }
    }
    return best;
};

// Für die Wiederaufnahme nach einem Absturz: jede Sekunde Länge, Stelle, Play und Tempo beider Decks melden
ZynV5.decksMelden = function() {
    var t = [];
    for (var d = 1; d <= 2; d++) {
        var g = "[Channel" + d + "]";
        if (!ZynV5.hole(g, "track_loaded")) { t.push(d + "|0|0|0|0"); continue; }
        t.push(d + "|" + ZynV5.hole(g, "duration").toFixed(2) + "|" + ZynV5.hole(g, "playposition").toFixed(5) + "|"
               + (ZynV5.hole(g, "play") > 0 ? 1 : 0) + "|" + ZynV5.hole(g, "file_bpm").toFixed(2) + "|" + ZynV5.hole(g, "bpm").toFixed(2));
    }
    ZynV5.sage("S", t.join(";"));
};

// Nach einem Absturz: Titel stehen schon in den Decks (beim Start übergeben) – Stelle und Play wiederherstellen.
// tausch: nur Deck B hatte einen Titel → er wurde in Deck A geladen und wird nach B geklont.
ZynV5.wiederaufnehmen = function() {
    if (typeof ZynSimpleWiederauf === "undefined" || !ZynSimpleWiederauf) { return; }
    var w = ZynSimpleWiederauf, versuche = 0, t = 0;
    t = ZynV5.timer(500, function() {
        versuche++;
        var fertig = true;
        if (w.tausch && ZynV5.hole("[Channel1]", "track_loaded") && !ZynV5.hole("[Channel2]", "track_loaded")) {
            ZynV5.setze("[Channel2]", "CloneFromDeck", 1);
            fertig = false;
        } else if (w.tausch && ZynV5.hole("[Channel2]", "track_loaded") && ZynV5.hole("[Channel1]", "track_loaded")) {
            ZynV5.setze("[Channel1]", "eject", 1);
            w.tausch = false;
            fertig = false;
        } else {
            [1, 2].forEach(function(d) {
                var z = w["d" + d], g = "[Channel" + d + "]";
                if (!z || z.erledigt) { return; }
                if (!ZynV5.hole(g, "track_loaded")) { fertig = false; return; }
                if (z.tempo) { ZynV5.setze(g, "bpm", z.tempo); }      // sonst liefen zwei angeglichene Decks danach auseinander
                ZynV5.setze(g, "playposition", z.pos);
                if (z.play) { ZynV5.setze(g, "play", 1); }
                z.erledigt = true;
            });
        }
        if (fertig || versuche > 40) {
            try { engine.stopTimer(t); } catch (e) { }
            ZynV5.zeige(fertig ? "↺ Nach dem Absturz weiter – Titel und Stelle wiederhergestellt" : "↺ Wiederaufnahme unvollständig");
        }
    });
};

ZynV5.tempoSenden = function() {
    ZynV5.melden = (ZynV5.melden || 0) + 1;
    if (ZynV5.melden % 10 === 0) { ZynV5.decksMelden(); }
    if (ZynV5.melden % 10 === 5) { ZynV5.tonPruefen(); ZynV5.pultPruefen(false); }
    if (ZynV5.melden % 3 === 0) { ZynV5.werteMelden(); }
    var alt = ZynV5.fuehrend;
    ZynV5.fuehrend = ZynV5.waehleDeck();
    if (alt !== ZynV5.fuehrend && ZynV5.fx) { ZynV5.fLeds(); }
    // CC 104: läuft gerade Musik? (für die Nachfrage vor einem Wechsel – unabhängig vom Takt-Senden)
    var musik = (ZynV5.hole("[Channel1]", "play") > 0 || ZynV5.hole("[Channel2]", "play") > 0) ? 127 : 0;
    if (musik !== ZynV5.musikAlt) { ZynV5.musikAlt = musik; midi.sendShortMsg(0xB0, 104, musik); }
    if (!ZynV5.cfg.clock) { return; }
    if (!ZynV5.fuehrend) { midi.sendShortMsg(0xB0, 103, 0); return; }
    var v = Math.max(0, Math.min(16383, Math.round(ZynV5.hole("[Channel" + ZynV5.fuehrend + "]", "bpm") * 10)));
    midi.sendShortMsg(0xB0, 100, (v >> 7) & 0x7F);
    midi.sendShortMsg(0xB0, 101, v & 0x7F);
    midi.sendShortMsg(0xB0, 103, 127);
};

// ---------------------------------------------------------------------------------------------
// Effekte
// ---------------------------------------------------------------------------------------------
ZynV5.zielSetzen = function(e, z) {
    var u = ZynV5.unit(e);
    ZynV5.ziel[e] = z;
    ZynV5.setze(u, "group_[Channel1]_enable", z === 0 || z === 2 ? 1 : 0);
    ZynV5.setze(u, "group_[Channel2]_enable", z === 1 || z === 2 ? 1 : 0);
};

ZynV5.fxName = function(e) {
    var i = ZynV5.fxWahl[e];
    return (i >= 0 && i < ZynV5.FX.length) ? ZynV5.FX[i].name : "wählen";
};

ZynV5.fxLaden = function(e, i) {
    i = ((i % ZynV5.FX.length) + ZynV5.FX.length) % ZynV5.FX.length;
    ZynV5.fxWahl[e] = i;
    // ohne DDJ entscheidet die Einheit über an/aus (der Effekt darin ist immer an), mit DDJ der Effekt selbst
    var war = !(ZynV5.ddj() && e < 2) || !!ZynV5.hole(ZynV5.slot(e), "enabled") || !!ZynV5.fxWarAn[e];
    ZynV5.fxWarAn[e] = war;                            // beim schnellen Weiterdrehen nicht vergessen
    ZynV5.effektLaden(ZynV5.slot(e), ZynV5.FX[i].nr, function() {
        ZynV5.fxGrundstellung(e);
        ZynV5.setze(ZynV5.slot(e), "enabled", war ? 1 : 0);
        ZynV5.fxWarAn[e] = false;
    });
};
ZynV5.fxWarAn = [false, false, false];
ZynV5.fxGrundstellung = function(e) {
    var f = ZynV5.FX[ZynV5.fxWahl[e]], u = ZynV5.unit(e);
    if (!f) { return; }
    ZynV5.setze(u, "mix_mode", f.plus ? 1 : 0);
    ZynV5.setze(u, "super1", f.art);
    ZynV5.setze(ZynV5.slot(e), "meta", f.art);         // der Charakter-Regler wirkt erst beim Drehen auf den Effekt – hier gleich
};
// Mixxx lädt einen Effekt nicht sofort, sondern gleich danach in seinem Oberflächen-Faden – und stellt dabei alle Regler auf
// die Mixxx-Grundwerte. Wer sie direkt nach „loaded_effect“ setzt, wird also überschrieben: Echo und Hall blieben so stumm
// („Send“ = 0). „loaded_effect“ zeigt die neue Nummer erst, wenn der Effekt da ist: darauf warten, dann einstellen.
ZynV5.effektLaden = function(slot, nr, fertig) {
    if (ZynV5.hole(slot, "loaded_effect") === nr) { fertig(); return; }
    ZynV5.setze(slot, "enabled", 0);
    ZynV5.setze(slot, "loaded_effect", nr);
    ZynV5.ladeNr = ZynV5.ladeNr || {};
    var ich = ZynV5.ladeNr[slot] = (ZynV5.ladeNr[slot] || 0) + 1, versuche = 0;
    var warten = function() {
        if (ZynV5.ladeNr[slot] !== ich) { return; }    // inzwischen wurde schon der nächste bestellt
        if (ZynV5.hole(slot, "loaded_effect") === nr) { ZynV5.timer(20, function() { if (ZynV5.ladeNr[slot] === ich) { fertig(); } }, true); return; }
        if (++versuche < 100) { ZynV5.timer(20, warten, true); }
    };
    ZynV5.timer(20, warten, true);
};
// Ist Effekt e an? Die Einheit UND der Effekt darin müssen an sein. Am DDJ schaltet BEAT FX ON/OFF nur den Effekt darin –
// darum bleibt mit DDJ die Einheit immer an (sonst täte die Taste nach einem STOP nichts mehr).
ZynV5.fxAn = function(e) { return !!ZynV5.hole(ZynV5.unit(e), "enabled") && !!ZynV5.hole(ZynV5.slot(e), "enabled"); };
ZynV5.fxSchalten = function(e, an) {
    var ddjFx = ZynV5.ddj() && e < 2;
    if (an || ddjFx) { ZynV5.setze(ZynV5.unit(e), "enabled", 1); } else { ZynV5.setze(ZynV5.unit(e), "enabled", 0); }
    if (an) { ZynV5.setze(ZynV5.slot(e), "enabled", 1); } else if (ddjFx) { ZynV5.setze(ZynV5.slot(e), "enabled", 0); }
};

// Drehen am Effekt-Wähler: Schritte sammeln und erst nach einer kurzen Pause EINEN Effekt laden.
// (Schnelles Durchdrehen lud vorher dutzende Effekte hintereinander – das kann Mixxx abstürzen lassen.)
ZynV5.fxDrehen = function(e, d) {
    ZynV5.fxDreh[e] += d > 0 ? 1 : -1;
    var vorschau = ZynV5.fxWahl[e] < 0 ? 0 : ZynV5.fxWahl[e] + ZynV5.fxDreh[e];
    vorschau = ((vorschau % ZynV5.FX.length) + ZynV5.FX.length) % ZynV5.FX.length;
    var wer = e === 2 ? "Handpan-Effekt" : "Effekt " + (e + 1);
    ZynV5.zeige(wer + ": " + (ZynV5.reiheOk() ? ZynV5.FX[vorschau].name : (d > 0 ? "nächster" : "voriger")) + " …");
    if (ZynV5.fxTimer[e]) { try { engine.stopTimer(ZynV5.fxTimer[e]); } catch (x) { } }
    ZynV5.fxTimer[e] = ZynV5.timer(350, function() {
        ZynV5.fxTimer[e] = 0;
        var schritte = ZynV5.fxDreh[e];
        ZynV5.fxDreh[e] = 0;
        if (!schritte) { return; }
        if (ZynV5.reiheOk()) {
            ZynV5.fxLaden(e, (ZynV5.fxWahl[e] < 0 ? 0 : ZynV5.fxWahl[e]) + schritte);
            ZynV5.zeige(wer + ": " + ZynV5.fxName(e));
        } else {
            ZynV5.setze(ZynV5.slot(e), "effect_selector", schritte > 0 ? 1 : -1);   // nur ein Schritt
            ZynV5.fxWahl[e] = -1;
            ZynV5.zeige(wer + ": anderer Effekt (Name oben im Bild)");
        }
        ZynV5.ebeneMelden();
    }, true);
};

// Stärke = Anteil des Effekts (mix). Ganz links ist der Effekt aus, sobald man aufdreht, ist er an.
ZynV5.fxStaerke = function(e, d, fein) {
    var u = ZynV5.unit(e), an = ZynV5.fxAn(e);
    var v = an ? ZynV5.hole(u, "mix") : 0;
    v = Math.max(0, Math.min(1, v + d * 0.03 * (fein || 1)));
    ZynV5.setze(u, "mix", v);
    if (v > 0.001 && !an) { ZynV5.fxSchalten(e, true); }
    if (v <= 0.001 && an) { ZynV5.fxSchalten(e, false); }
    var wer = e === 2 ? "Handpan-Effekt" : "Effekt " + (e + 1) + " (" + ZynV5.fxName(e) + ")";
    ZynV5.zeige(wer + ": " + (v <= 0.001 ? "aus" : ZynV5.pz(v)));
    ZynV5.werteMelden();
};

ZynV5.fxAnAus = function(e) {
    var u = ZynV5.unit(e), v = !ZynV5.fxAn(e);
    if (v && ZynV5.hole(u, "mix") < 0.05) { ZynV5.setze(u, "mix", 0.5); }
    ZynV5.fxSchalten(e, v);
    var wer = e === 2 ? "Handpan-Effekt" : "Effekt " + (e + 1) + " (" + ZynV5.fxName(e) + ")";
    ZynV5.zeige(wer + (v ? " an" : " aus"));
    ZynV5.werteMelden();
};

// Hotkeys „Echo an/aus“ und „Hall an/aus“: schalten wirklich Echo bzw. Hall – auch wenn in der Einheit gerade ein anderer
// Effekt gewählt ist (vorher ging dann z. B. der Flanger an)
ZynV5.fxFest = function(e, wahl) {
    if (ZynV5.fxWahl[e] === wahl || !ZynV5.reiheOk()) { ZynV5.fxAnAus(e); return; }
    ZynV5.fxSchalten(e, false);
    ZynV5.fxLaden(e, wahl);
    ZynV5.timer(60, function() { if (!ZynV5.fxAn(e)) { ZynV5.fxAnAus(e); } ZynV5.ebeneMelden(); }, true);
};

ZynV5.ebeneWechseln = function(schritt) {
    var e = ZynV5.ebenen();
    ZynV5.ebene = (Math.min(ZynV5.ebene, e.length - 1) + schritt + e.length) % e.length;
    ZynV5.ebeneMelden();
    ZynV5.fLeds();
    var text = ZynV5.EBENE_TEXT[e[ZynV5.ebene]], dk = ZynV5.ebeneDeck();
    if (/^DECK/.test(e[ZynV5.ebene]) && ZynV5.hatStems(dk)) { text = "Deck " + (dk === 2 ? "B" : "A") + " – Stem-Titel: Regler = Spuren"; }
    ZynV5.zeige("Ebene: " + text + "  ·  ALT + MIXER = weiter · CTRL halten = Effekte");
};

// ---------------------------------------------------------------------------------------------
// Höhen, Mitten, Tiefen (ohne DDJ)
// ---------------------------------------------------------------------------------------------
// Stem-Titel (in Spuren zerlegt): dann regeln Höhen/Mitten/Tiefen die SPUREN statt des Equalizers –
// Höhen = Gesang, Mitten = Melodie, Tiefen = Bass (Drums: eigener Regler „Drums“). So bleibt jede Spur ganz,
// statt dem Gesang die Höhen oder dem Bass die Tiefen wegzunehmen.
ZynV5.STEM_ZU_BAND = { 1: 2, 2: 3, 3: 4 };                 // Band (1 Tiefen, 2 Mitten, 3 Höhen) → Spur-Nummer
ZynV5.STEM_BAND_NAME = { 1: "Bass", 2: "Melodie", 3: "Gesang" };
ZynV5.stemGruppe = function(dk, spur) { return "[Channel" + dk + "_Stem" + spur + "]"; };
// Spur-Lautstärke 0…1 ⇄ Reglerstellung 0…1: Mitte = voll (wie „normal“ beim Equalizer), darunter leiser
ZynV5.stemPos = function(v) { return Math.max(0, Math.min(1, v)) * 0.5; };
ZynV5.stemDrehen = function(dk, spur, name, d) {
    var g = ZynV5.stemGruppe(dk, spur), v = ZynV5.hole(g, "volume");
    v = Math.max(0, Math.min(1, v + d * 0.04));
    ZynV5.setze(g, "volume", v);
    if (v > 0 && ZynV5.hole(g, "mute")) { ZynV5.setze(g, "mute", 0); }
    ZynV5.zeige("Deck " + ZynV5.deckName(dk) + " Spur " + name + ": " + (v < 0.01 ? "aus" : Math.round(v * 100) + " %"));
    ZynV5.werteMelden();
    ZynV5.fLeds();
};
ZynV5.eqDrehen = function(dk, band, d, fein) {
    if (ZynV5.hatStems(dk)) { ZynV5.stemDrehen(dk, ZynV5.STEM_ZU_BAND[band], ZynV5.STEM_BAND_NAME[band], d); return; }
    var g = ZynV5.eqGruppe(dk), k = "parameter" + band, alt = ZynV5.hole(g, k);
    var p0 = ZynV5.eqPos(alt), p = Math.max(0, Math.min(1, p0 + d * 0.025 * (fein || 1)));
    if ((p0 - 0.5) * (p - 0.5) < 0) { p = 0.5; }          // „normal“ rastet ein
    var v = Math.abs(p - 0.5) < 1e-6 ? 1 : ZynV5.eqWert(p);
    ZynV5.setze(g, k, v);
    ZynV5.zeige("Deck " + ZynV5.deckName(dk) + " " + ZynV5.EQ_NAME[band - 1] + ": " + ZynV5.eqText(v));
    ZynV5.werteMelden();
};

// Tiefen weg/zurück auf Knopfdruck – fürs Überblenden: beim neuen Titel den Bass raus, dann tauschen
ZynV5.bassWeg = function(dk) {
    if (ZynV5.hatStems(dk)) {                          // Stem-Titel: Bass-Spur aus/an
        var m = ZynV5.umschalten(ZynV5.stemGruppe(dk, 2), "mute");
        ZynV5.zeige("Deck " + ZynV5.deckName(dk) + " Spur Bass: " + (m ? "aus (nochmal drücken = zurück)" : "zurück"));
        ZynV5.werteMelden(); ZynV5.fLeds();
        return;
    }
    var g = ZynV5.eqGruppe(dk), v = ZynV5.hole(g, "parameter1");
    if (v > 0.02) { ZynV5.bassVorher[dk - 1] = v; ZynV5.setze(g, "parameter1", 0); }
    else { ZynV5.setze(g, "parameter1", ZynV5.bassVorher[dk - 1] > 0.02 ? ZynV5.bassVorher[dk - 1] : 1); }
    ZynV5.zeige("Deck " + ZynV5.deckName(dk) + " Tiefen: " + (v > 0.02 ? "weg (nochmal drücken = zurück)" : "zurück"));
    ZynV5.werteMelden();
};

ZynV5.eqNormal = function(dk, band) {
    if (ZynV5.hatStems(dk)) {
        var sg = ZynV5.stemGruppe(dk, ZynV5.STEM_ZU_BAND[band]);
        ZynV5.setze(sg, "volume", 1); ZynV5.setze(sg, "mute", 0);
        ZynV5.zeige("Deck " + ZynV5.deckName(dk) + " Spur " + ZynV5.STEM_BAND_NAME[band] + ": voll");
        ZynV5.werteMelden(); ZynV5.fLeds();
        return;
    }
    ZynV5.setze(ZynV5.eqGruppe(dk), "parameter" + band, 1);
    ZynV5.zeige("Deck " + ZynV5.deckName(dk) + " " + ZynV5.EQ_NAME[band - 1] + ": normal");
    ZynV5.werteMelden();
};

// ---------------------------------------------------------------------------------------------
// Regler nach rechts = schneller. Mixxx' „rate“ läuft ab Werk andersherum (wie der Tempo-Schieber am Plattenspieler: nach unten =
// schneller, rate_dir = −1) – bis 11.82 wurde der Titel beim Rechtsdrehen darum langsamer.
ZynV5.schneller = function(g) { return ZynV5.hole(g, "rate_dir") < 0 ? -1 : 1; };

// Tonart eines Titels verschieben (in Halbtönen, das Tempo bleibt) – z. B. damit er zur Handpan passt.
// cfg.handpanTon = Tonarten, die zur eingestellten Handpan passen (dj-einrichten.py: gleiche, ±1 Quinte, Parallele)
// ---------------------------------------------------------------------------------------------
ZynV5.TON = ["C", "D♭", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "H"];
ZynV5.tonVersatz = function(dk) { return Math.max(-6, Math.min(6, Math.round(ZynV5.hole("[Channel" + dk + "]", "pitch_adjust")))); };
ZynV5.tonPlus = function(k, n) { return k < 1 ? 0 : (k <= 12 ? 0 : 12) + (((k - 1) % 12 + n) % 12 + 12) % 12 + 1; };
ZynV5.tonText = function(k) { return k < 1 ? "Tonart unbekannt" : ZynV5.TON[(k - 1) % 12] + (k > 12 ? "-Moll" : "-Dur") + " (" + ZynV5.camelotText(k) + ")"; };
ZynV5.tonSetzen = function(dk, n, dazu) {
    var g = "[Channel" + dk + "]";
    if (!ZynV5.hole(g, "track_loaded")) { ZynV5.zeige("Deck " + ZynV5.deckName(dk) + " ist leer"); return; }
    n = Math.max(-6, Math.min(6, n));
    ZynV5.setze(g, "pitch_adjust", n);
    var k = Math.round(ZynV5.hole(g, "file_key")), hp = ZynV5.cfg.handpanTon, neu = ZynV5.tonPlus(k, n);
    ZynV5.zeige("Tonart Deck " + ZynV5.deckName(dk) + ": " + ZynV5.tonText(neu) + (n ? "  " + (n > 0 ? "+" : "−") + Math.abs(n) : "  original") +
        (dazu || (hp && neu && hp.indexOf(neu) >= 0 ? "  ·  ✓ passt zur Handpan" : "")));
    ZynV5.werteMelden();
};
// Kleinster Sprung, mit dem der Titel zur Handpan passt (0 = passt schon) – null = Tonart oder Handpan unbekannt
ZynV5.tonFuerHandpan = function(dk) {
    var k = Math.round(ZynV5.hole("[Channel" + dk + "]", "file_key")), hp = ZynV5.cfg.handpanTon, i;
    if (k < 1 || k > 24 || !hp || !hp.length) { return null; }
    for (i = 0; i <= 6; i++) {
        if (hp.indexOf(ZynV5.tonPlus(k, -i)) >= 0) { return i ? -i : 0; }
        if (hp.indexOf(ZynV5.tonPlus(k, i)) >= 0) { return i; }
    }
    return null;
};
// Regler drücken / Hotkey: passend zur Handpan ⇄ original
ZynV5.tonHandpan = function(dk) {
    var jetzt = ZynV5.tonVersatz(dk), z = ZynV5.tonFuerHandpan(dk);
    if (jetzt || z === null) {
        ZynV5.tonSetzen(dk, 0, z === null && !jetzt ? (ZynV5.cfg.handpanTon ? "" : "  ·  Handpan-Tonart im Mischpult einstellen, dann passt ein Druck sie an") : "");
        return;
    }
    if (!z) { ZynV5.tonSetzen(dk, 0, "  ·  ✓ passt schon zur Handpan"); return; }
    ZynV5.tonSetzen(dk, z);
};

// ---------------------------------------------------------------------------------------------
// Was ein Drehregler tun kann (Katalog). Jede Ebene legt fest, welche 4 Funktionen auf R1–R4 liegen –
// und welche mit ALT. Regler GEDRÜCKT HALTEN und drehen = anderen Inhalt für diesen Regler wählen
// (wird gespeichert). Erster Eintrag beim Durchschalten: „Standard“.
// ---------------------------------------------------------------------------------------------
ZynV5.KAT = {};
ZynV5.KAT_LISTE = [];
ZynV5.def = function(id, o) { o.id = id; ZynV5.KAT[id] = o; ZynV5.KAT_LISTE.push(id); };
// Pegelregler (Gesamt, Kopfhörer, Handpan): Mixxx zählt 0…5, 1 = unverändert. Angezeigt wird, was auch in den Einstellungen
// steht: 100 % = unverändert (bis 11.80 stand „normal“ als 20 % da). Mitte des Balkens = normal, beim Überqueren rastet es ein.
ZynV5.pegelPos = function(v, normal, max) { return v <= normal ? 0.5 * v / normal : 0.5 + 0.5 * (v - normal) / Math.max(0.01, max - normal); };
ZynV5.pegelDrehen = function(g, k, d, max, schritt, name, normal) {
    var alt = ZynV5.hole(g, k), v = Math.max(0, Math.min(max, alt + d * schritt));
    if ((alt - normal) * (v - normal) < 0) { v = normal; }
    ZynV5.setze(g, k, v);
    ZynV5.zeige(name + ": " + (Math.abs(v - normal) < 1e-6 ? "normal (" + ZynV5.pz(v) + ")" : (v < 0.005 ? "aus" : ZynV5.pz(v))));
    ZynV5.werteMelden();
    return v;
};
ZynV5.normalGain = function() { return Math.max(0.2, Math.min(5, (ZynV5.cfg.lautstaerke || 100) / 100)); };

ZynV5.def("titel", { name: "Titel wählen", druck: "laden", wert: function() { return -1; },
    dreh: function(d) { ZynV5.listeKurz(); ZynV5.setze("[Library]", "MoveVertical", d); }, drueck: function() { ZynV5.laden(); } });
ZynV5.def("titel10", { name: "Titel schnell (10er)", druck: "laden", wert: function() { return -1; },
    dreh: function(d) { ZynV5.listeKurz(); ZynV5.setze("[Library]", "MoveVertical", d * 10); }, drueck: function() { ZynV5.laden(); } });
ZynV5.def("xfade", { name: "Überblenden A ⇄ B", druck: "Mitte", mitte: 1, nur: function() { return !ZynV5.ddj(); },
    wert: function() { return (ZynV5.hole("[Master]", "crossfader") + 1) / 2; },
    dreh: function(d) {
        var v = ZynV5.drehen("[Master]", "crossfader", d, -1, 1, 0.04, "Überblenden", 0);
        ZynV5.zeige(v === 0 ? "Überblenden: Mitte (A und B gleich laut)" : "Überblenden: " + (v < 0 ? "mehr A " : "mehr B ") + Math.round(Math.abs(v) * 100) + " %");
    },
    drueck: function() { ZynV5.setze("[Master]", "crossfader", 0); ZynV5.zeige("Überblenden: Mitte (A und B gleich laut)"); } });
ZynV5.def("master", { name: "Gesamtlautstärke", druck: "normal", mitte: 1,
    wert: function() { return ZynV5.pegelPos(ZynV5.hole("[Master]", "gain"), ZynV5.normalGain(), 5); },
    dreh: function(d) { ZynV5.pegelDrehen("[Master]", "gain", d, 5, 0.03, "Gesamtlautstärke", ZynV5.normalGain()); },
    drueck: function() { ZynV5.setze("[Master]", "gain", ZynV5.normalGain()); ZynV5.zeige("Gesamtlautstärke: normal"); } });
ZynV5.def("kopfhoerer", { name: "Kopfhörer", druck: "normal", mitte: 1, nur: function() { return ZynV5.kh(); },
    wert: function() { return ZynV5.pegelPos(ZynV5.hole("[Master]", "headGain"), 1, 5); },
    dreh: function(d) { ZynV5.pegelDrehen("[Master]", "headGain", d, 5, 0.05, "Kopfhörer-Lautstärke", 1); },
    drueck: function() { ZynV5.setze("[Master]", "headGain", 1); ZynV5.zeige("Kopfhörer: normal"); } });

[1, 2].forEach(function(dk) {
    var L = ZynV5.deckName(dk), g = "[Channel" + dk + "]", q = "[QuickEffectRack1_" + g + "]";
    ZynV5.def("filter" + L, { name: "Filter " + L, druck: "aus", mitte: 1, wert: function() { return ZynV5.hole(q, "super1"); },
        dreh: function(d) { var v = ZynV5.drehen(q, "super1", d, 0, 1, 0.02, "Filter " + L, 0.5); ZynV5.zeige("Filter " + L + ": " + ZynV5.filterText(v)); },
        drueck: function() { ZynV5.setze(q, "super1", 0.5); ZynV5.zeige("Filter " + L + ": aus (Mitte)"); } });
    ZynV5.def("tiefen" + L, { name: function() { return ZynV5.hatStems(dk) ? "Bass " + L + " (Spur)" : "Tiefen " + L; }, druck: "Bass weg", mitte: 1,
        wert: function() { return ZynV5.hatStems(dk) ? ZynV5.hole(ZynV5.stemGruppe(dk, 2), "mute") ? 0 : ZynV5.stemPos(ZynV5.hole(ZynV5.stemGruppe(dk, 2), "volume"))
                                         : ZynV5.eqPos(ZynV5.hole(ZynV5.eqGruppe(dk), "parameter1")); },
        dreh: function(d) { ZynV5.eqDrehen(dk, 1, d); }, drueck: function() { ZynV5.bassWeg(dk); } });
    ZynV5.def("mitten" + L, { name: function() { return ZynV5.hatStems(dk) ? "Melodie " + L + " (Spur)" : "Mitten " + L; }, druck: "normal", mitte: 1,
        wert: function() { return ZynV5.hatStems(dk) ? ZynV5.hole(ZynV5.stemGruppe(dk, 3), "mute") ? 0 : ZynV5.stemPos(ZynV5.hole(ZynV5.stemGruppe(dk, 3), "volume"))
                                         : ZynV5.eqPos(ZynV5.hole(ZynV5.eqGruppe(dk), "parameter2")); },
        dreh: function(d) { ZynV5.eqDrehen(dk, 2, d); }, drueck: function() { ZynV5.eqNormal(dk, 2); } });
    ZynV5.def("hoehen" + L, { name: function() { return ZynV5.hatStems(dk) ? "Gesang " + L + " (Spur)" : "Höhen " + L; }, druck: "normal", mitte: 1,
        wert: function() { return ZynV5.hatStems(dk) ? ZynV5.hole(ZynV5.stemGruppe(dk, 4), "mute") ? 0 : ZynV5.stemPos(ZynV5.hole(ZynV5.stemGruppe(dk, 4), "volume"))
                                         : ZynV5.eqPos(ZynV5.hole(ZynV5.eqGruppe(dk), "parameter3")); },
        dreh: function(d) { ZynV5.eqDrehen(dk, 3, d); }, drueck: function() { ZynV5.eqNormal(dk, 3); } });
    ZynV5.def("drums" + L, { name: "Drums " + L + " (Spur)", druck: "aus/an", nur: function() { return ZynV5.hatStems(dk); },
        wert: function() { var sg = ZynV5.stemGruppe(dk, 1); return ZynV5.hole(sg, "mute") ? 0 : ZynV5.stemPos(ZynV5.hole(sg, "volume")); },
        dreh: function(d) { ZynV5.stemDrehen(dk, 1, "Drums", d); },
        drueck: function() { var m = ZynV5.umschalten(ZynV5.stemGruppe(dk, 1), "mute"); ZynV5.zeige("Deck " + L + " Spur Drums: " + (m ? "aus" : "an")); ZynV5.fLeds(); } });
    ZynV5.def("laut" + L, { name: "Lautstärke " + L, druck: "100 %", nur: function() { return !ZynV5.ddj(); },
        wert: function() { return ZynV5.hole(g, "volume"); },
        dreh: function(d) { ZynV5.drehen(g, "volume", d, 0, 1, 0.02, "Lautstärke Deck " + L); },
        drueck: function() { ZynV5.setze(g, "volume", 1); ZynV5.zeige("Lautstärke Deck " + L + ": 100 %"); } });
    ZynV5.def("tempo" + L, { name: "Tempo " + L, druck: "original", mitte: 1, wert: function() { return (ZynV5.hole(g, "rate") * ZynV5.schneller(g) + 1) / 2; },
        dreh: function(d) {
            ZynV5.drehen(g, "rate", d * ZynV5.schneller(g), -1, 1, 0.0125, "Tempo " + L, 0);
            ZynV5.zeige("Tempo Deck " + L + ": " + ZynV5.hole(g, "bpm").toFixed(1) + " BPM" + (ZynV5.hole(g, "rate") === 0 ? " (original)" : ""));
        },
        drueck: function() { ZynV5.setze(g, "rate", 0); ZynV5.zeige("Tempo Deck " + L + ": original"); } });
    ZynV5.def("ton" + L, { name: "Tonart " + L, druck: ZynV5.cfg.handpanTon ? "→ Handpan / original" : "original", mitte: 1,
        wert: function() { return (ZynV5.tonVersatz(dk) + 6) / 12; },
        dreh: function(d) { ZynV5.tonSetzen(dk, ZynV5.tonVersatz(dk) + (d > 0 ? 1 : -1)); },
        drueck: function() { ZynV5.tonHandpan(dk); } });
    ZynV5.def("schieben" + L, { name: "Takt anschieben " + L, druck: "Sync", wert: function() { return -1; },
        dreh: function(d) { ZynV5.setze(g, "jog", d > 0 ? 1.5 : -1.5); ZynV5.zeige("Deck " + L + (d > 0 ? " schneller ▸" : " ◂ langsamer") + " (kurz anschieben)"); },
        drueck: function() { ZynV5.setze(g, "beatsync", 1); ZynV5.zeige("Sync: Deck " + L + " läuft im Takt"); } });
    ZynV5.def("vorverst" + L, { name: "Vorverstärkung " + L, druck: "normal", mitte: 1,
        wert: function() { return ZynV5.hole(g, "pregain") / 2; },
        dreh: function(d) { ZynV5.drehen(g, "pregain", d, 0, 2, 0.02, "Vorverstärkung " + L, 1); },
        drueck: function() { ZynV5.setze(g, "pregain", 1); ZynV5.zeige("Vorverstärkung " + L + ": normal"); } });
});

[0, 1].forEach(function(e) {
    var n = "Effekt " + (e + 1);
    ZynV5.def("fx" + (e + 1), { name: function() { return n + ": Stärke"; }, druck: "an/aus",
        wert: function() { return ZynV5.fxAn(e) ? ZynV5.hole(ZynV5.unit(e), "mix") : 0; },
        dreh: function(d) { ZynV5.fxStaerke(e, d, 1); }, drueck: function() { ZynV5.fxAnAus(e); } });
    ZynV5.def("fx" + (e + 1) + "wahl", { name: function() { return n + ": " + ZynV5.fxName(e); }, druck: "wirkt auf …",
        wert: function() { return -1; }, dreh: function(d) { ZynV5.fxDrehen(e, d); },
        drueck: function() { ZynV5.zielSetzen(e, (ZynV5.ziel[e] + 1) % 3); ZynV5.zeige(n + " wirkt auf " + ZynV5.ZIEL_TEXT[ZynV5.ziel[e]]); } });
    ZynV5.def("fx" + (e + 1) + "art", { name: function() { return n + ": Charakter"; }, druck: "Grundstellung", mitte: 1,
        wert: function() { return ZynV5.hole(ZynV5.unit(e), "super1"); },
        dreh: function(d) { ZynV5.drehen(ZynV5.unit(e), "super1", d, 0, 1, 0.02, n + " (" + ZynV5.fxName(e) + ") Charakter", 0.5); },
        drueck: function() { ZynV5.fxGrundstellung(e); ZynV5.zeige(n + " (" + ZynV5.fxName(e) + ") Charakter: Grundstellung"); } });
});

ZynV5.def("handpan", { nur: function() { return ZynV5.hpAn(); }, name: "Handpan laut", druck: "normal", mitte: 1, wert: function() { return ZynV5.pegelPos(ZynV5.hole("[Auxiliary1]", "pregain"), 1, 4); },
    dreh: function(d) { ZynV5.pegelDrehen("[Auxiliary1]", "pregain", d, 4, 0.05, "Handpan-Lautstärke", 1); },
    drueck: function() { ZynV5.setze("[Auxiliary1]", "pregain", 1); ZynV5.zeige("Handpan-Lautstärke: normal"); } });
ZynV5.def("hpfx", { nur: function() { return ZynV5.hpAn(); }, name: "Handpan-Effekt", druck: "an/aus",
    wert: function() { return ZynV5.fxAn(2) ? ZynV5.hole(ZynV5.HANDPAN_FX, "mix") : 0; },
    dreh: function(d) { ZynV5.fxStaerke(2, d, 1); }, drueck: function() { ZynV5.fxAnAus(2); } });
ZynV5.def("hpfxwahl", { nur: function() { return ZynV5.hpAn(); }, name: function() { return "Handpan: " + ZynV5.fxName(2); }, druck: "an/aus", wert: function() { return -1; },
    dreh: function(d) { ZynV5.fxDrehen(2, d); }, drueck: function() { ZynV5.fxAnAus(2); } });
ZynV5.def("hpart", { nur: function() { return ZynV5.hpAn(); }, name: "Handpan-Effekt Charakter", druck: "Grundstellung", mitte: 1, wert: function() { return ZynV5.hole(ZynV5.HANDPAN_FX, "super1"); },
    dreh: function(d) { ZynV5.drehen(ZynV5.HANDPAN_FX, "super1", d, 0, 1, 0.02, "Handpan-Effekt Charakter", 0.5); },
    drueck: function() { ZynV5.fxGrundstellung(2); ZynV5.zeige("Handpan-Effekt Charakter: Grundstellung"); } });

// Standard-Belegung je Ebene: [ohne ALT, mit ALT]
ZynV5.standard = function(ansicht) {
    var ddj = ZynV5.ddj(), kh = ZynV5.kh();
    switch (ansicht) {
    case "EFFEKTE": return [["fx1", "fx1wahl", "fx2", "fx2wahl"], ["fx1art", "fx1wahl", "fx2art", "fx2wahl"]];
    // mit DDJ macht dessen Kanal-Fader die Lautstärke → Regler 4 ist dann der Filter
    case "DECK A": return [["tiefenA", "mittenA", "hoehenA", ddj ? "filterA" : "lautA"], ["tempoA", "vorverstA", "filterA", "schiebenA"]];
    case "DECK B": return [["tiefenB", "mittenB", "hoehenB", ddj ? "filterB" : "lautB"], ["tempoB", "vorverstB", "filterB", "schiebenB"]];
    case "HANDPAN": return [["handpan", "hpfx", "master", kh ? "kopfhoerer" : "hpfxwahl"], ["handpan", "hpart", "master", "hpfxwahl"]];
    default: return [["titel", ddj ? "master" : "xfade", "filterA", "filterB"], ["titel10", ddj ? (kh ? "kopfhoerer" : "master") : "master", "tempoA", "tempoB"]];
    }
};
ZynV5.eigen = (ZynV5.cfg.regler && typeof ZynV5.cfg.regler === "object") ? ZynV5.cfg.regler : {};
ZynV5.schluessel = function(ansicht, alt) { return ansicht + (alt ? "/ALT" : ""); };
ZynV5.reglerIds = function(ansicht, alt) {
    var s = ZynV5.standard(ansicht)[alt ? 1 : 0].slice(), e = ZynV5.eigen[ZynV5.schluessel(ansicht, alt)] || {};
    for (var i = 0; i < 4; i++) { var id = e[i]; if (id && ZynV5.KAT[id] && ZynV5.verfuegbar(id)) { s[i] = id; } }
    return s;
};
ZynV5.verfuegbar = function(id) { var k = ZynV5.KAT[id]; return !!k && (!k.nur || k.nur()); };
ZynV5.kName = function(id) { var k = ZynV5.KAT[id]; return typeof k.name === "function" ? k.name() : k.name; };
ZynV5.aktuell = function(i) { return ZynV5.KAT[ZynV5.reglerIds(ZynV5.ansicht(), ZynV5.alt)[i]]; };

// Regler gedrückt halten + drehen: Inhalt dieses Reglers durchschalten
ZynV5.gedrueckt = [null, null, null, null];
ZynV5.umbelegen = function(i, d) {
    // Die Ebene (und ob ALT gilt) steht beim ersten Schritt fest: wer ALT vor dem Regler loslässt, stellt nicht
    // plötzlich die andere Belegung um
    var gr = ZynV5.gedrueckt[i];
    if (gr && !gr.ebene) { gr.ebene = { a: ZynV5.ansicht(), alt: ZynV5.alt }; }
    var a = gr ? gr.ebene.a : ZynV5.ansicht(), mitAlt = gr ? gr.ebene.alt : ZynV5.alt, sk = ZynV5.schluessel(a, mitAlt);
    var liste = ["*"].concat(ZynV5.KAT_LISTE.filter(ZynV5.verfuegbar));
    var e = ZynV5.eigen[sk] || {}, jetzt = e[i] && ZynV5.KAT[e[i]] ? e[i] : "*";
    var pos = (liste.indexOf(jetzt) + (d > 0 ? 1 : -1) + liste.length) % liste.length, neu = liste[pos];
    if (neu === "*") { delete e[i]; } else { e[i] = neu; }
    var leer = true;
    for (var k in e) { if (e.hasOwnProperty(k)) { leer = false; } }
    if (leer) { delete ZynV5.eigen[sk]; } else { ZynV5.eigen[sk] = e; }
    var id = ZynV5.reglerIds(a, mitAlt)[i];
    ZynV5.zeige((a !== "MISCHEN" ? "Ebene " + (ZynV5.EBENE_TEXT[a] || "Effekte (CTRL)") + " · " : "") + "R" + (i + 1) + (mitAlt ? " mit ALT" : "") + " steuert jetzt: " + ZynV5.kName(id) +
        (neu === "*" ? " (Standard)" : "") + "  ·  loslassen = fertig");
    ZynV5.ebeneMelden();
};
ZynV5.belegungSpeichern = function() { ZynV5.sage("K", JSON.stringify(ZynV5.eigen)); };

ZynV5.reglerDruck = function(i, an) {
    // Was der Druck tut, steht beim Drücken fest – ALT oder CTRL dürfen vor dem Regler losgelassen werden
    if (an) { ZynV5.gedrueckt[i] = { gedreht: false, ebene: null, k: ZynV5.aktuell(i) }; return; }
    var g = ZynV5.gedrueckt[i];
    ZynV5.gedrueckt[i] = null;
    if (!g) { return; }
    if (g.gedreht) { ZynV5.belegungSpeichern(); return; }
    if (g.k && g.k.drueck) { g.k.drueck(); ZynV5.werteMelden(); }
};

// ---------------------------------------------------------------------------------------------
// Ton zurücksetzen: STOP = Panik, Menü „Kein Ton?“ = alles auf normal
// ---------------------------------------------------------------------------------------------
ZynV5.panik = function() {
    var e, d, s, g;
    ZynV5.padAlleAus();
    if (ZynV5.ueb) { ZynV5.uebergangZurueck("Panik"); }
    for (e = 0; e < 3; e++) { ZynV5.fxSchalten(e, false); }
    for (d = 1; d <= 2; d++) {
        g = "[Channel" + d + "]";
        ZynV5.setze("[QuickEffectRack1_" + g + "]", "super1", 0.5);
        if (ZynV5.hole(g, "loop_enabled")) { ZynV5.setze(g, "reloop_toggle", 1); }
        for (s = 1; s <= 4; s++) { if (ZynV5.hole("[Channel" + d + "_Stem" + s + "]", "mute")) { ZynV5.setze("[Channel" + d + "_Stem" + s + "]", "mute", 0); } }
    }
    if (ZynV5.hole("[Auxiliary1]", "talkover")) { ZynV5.setze("[Auxiliary1]", "talkover", 0); }
    ZynV5.fLeds();
};

// Deck A gehört auf die linke, Deck B auf die rechte Seite des Crossfaders. Bis 11.81 stellte „Kein Ton?“ beide auf „Mitte“, und Mixxx
// merkte sich das für immer: Überblenden A ⇄ B tat dann nichts mehr, und der Auto-DJ nahm die unsichtbaren Decks 3 und 4 –
// Musik, die man weder sah noch anhalten konnte. Darum auch bei jedem Start.
ZynV5.seitenOrdnen = function() {
    ZynV5.setze("[Channel1]", "orientation", 0);
    ZynV5.setze("[Channel2]", "orientation", 2);
};

ZynV5.allesNormal = function() {
    ZynV5.panik();
    var d, g, k;
    ZynV5.setze("[Master]", "gain", Math.max(0.2, Math.min(5, (ZynV5.cfg.lautstaerke || 100) / 100)));
    ZynV5.setze("[Master]", "balance", 0);
    ZynV5.setze("[Master]", "headGain", 1);
    for (d = 1; d <= 2; d++) {
        g = "[Channel" + d + "]";
        ZynV5.setze(g, "mute", 0);
        ZynV5.setze(g, "pregain", 1);
        for (k = 1; k <= 4; k++) { ZynV5.setze("[Channel" + d + "_Stem" + k + "]", "volume", 1); }
        // Equalizer auch mit DDJ: die Ebenen Deck A/B der Zynthian-Regler verstellen ihn genauso
        for (k = 1; k <= 3; k++) { ZynV5.setze("[EqualizerRack1_" + g + "_Effect1]", "parameter" + k, 1); }
        if (!ZynV5.ddj()) {          // mit DDJ bestimmen dessen Fader – nichts dagegen verstellen
            ZynV5.setze(g, "volume", 1);
        }
    }
    ZynV5.seitenOrdnen();
    if (!ZynV5.ddj()) { ZynV5.setze("[Master]", "crossfader", 0); }
    ZynV5.ebeneMelden();
    ZynV5.tonPruefen();
};

// ---------------------------------------------------------------------------------------------
// Tasten
// ---------------------------------------------------------------------------------------------
ZynV5.freiesDeck = function() {
    var a = ZynV5.hole("[Channel1]", "play"), b = ZynV5.hole("[Channel2]", "play");
    if (a && !b) { return 2; }
    if (b && !a) { return 1; }
    if (!ZynV5.hole("[Channel1]", "track_loaded")) { return 1; }
    if (!ZynV5.hole("[Channel2]", "track_loaded")) { return 2; }
    return a && b ? 0 : 1;
};

// Ansicht: PULT (große Decks + Mischpult wie am CDJ) ⇄ LISTE (Titelliste). ZS3 oder Knopf „≡ Liste“.
ZynV5.pultZurueck = 0;
// ZS3: Titelliste groß ⇄ normal. Es gibt nur noch eine Ansicht (Regler außen, Decks oben, Liste darunter) –
// groß blendet Decks und Lautstärken aus, die Regler bleiben stehen.
ZynV5.ansichtWechseln = function() {
    var gross = ZynV5.hole("[Skin]", "show_maximized_library") ? 0 : 1;
    ZynV5.setze("[Skin]", "show_maximized_library", gross);
    ZynV5.zeige(gross ? "Titelliste groß · ◀ in Deck A · ▶ in Deck B · ZS3 = wieder klein" : "Titelliste klein · Decks und Lautstärken sichtbar · ZS3 = groß");
};
// (früher: Liste kurz einblenden – jetzt ist sie immer zu sehen)
ZynV5.listeKurz = function() { };
ZynV5.pultPruefen = function() { };

ZynV5.ladenFrage = { deck: 0, bis: 0 };
ZynV5.ladenIn = function(deck) {
    var g = "[Channel" + deck + "]", pfeil = deck === 1 ? "◀" : "▶";
    if (ZynV5.hole(g, "play") && !(ZynV5.ladenFrage.deck === deck && Date.now() < ZynV5.ladenFrage.bis)) {
        ZynV5.ladenFrage = { deck: deck, bis: Date.now() + 3000 };
        ZynV5.zeige("Deck " + ZynV5.deckName(deck) + " spielt gerade – nochmal " + pfeil + " = trotzdem diesen Titel laden");
        return;
    }
    ZynV5.ladenFrage = { deck: 0, bis: 0 };
    // Mixxx selbst lädt (Einstellung „In ein laufendes Deck laden: nie“) gar nichts in ein spielendes Deck – auch nicht
    // nach der Rückfrage. Zweimal gedrückt ist aber eindeutig: dann hält das Deck an und der Titel kommt.
    if (ZynV5.hole(g, "play") && String(ZynV5.cfg.ladenLaufend) !== "1") {
        ZynV5.setze(g, "play", 0);
        ZynV5.timer(80, function() { ZynV5.setze(g, "LoadSelectedTrack", 1); }, true);
    } else { ZynV5.setze(g, "LoadSelectedTrack", 1); }
    if (ZynV5.pultZurueck) { ZynV5.timer(700, function() { ZynV5.pultPruefen(true); }, true); }
    ZynV5.zeige("Titel → Deck " + ZynV5.deckName(deck) + "  ·  PLAY" + (deck === 2 ? " mit ALT" : "") + " startet");
};

ZynV5.laden = function() {
    var f = ZynV5.freiesDeck();
    if (!f) { ZynV5.zeige("Beide Decks spielen – erst eins stoppen (PLAY / ALT + PLAY), dann laden"); return; }
    ZynV5.setze("[Channel" + f + "]", "LoadSelectedTrack", 1);
    if (ZynV5.pultZurueck) { ZynV5.timer(700, function() { ZynV5.pultPruefen(true); }, true); }
    ZynV5.zeige("Titel → Deck " + ZynV5.deckName(f) + "  ·  PLAY" + (f === 2 ? " mit ALT" : "") + " startet");
};

ZynV5.taste = function(channel, control, value, status, group) {
    try { ZynV5._taste(control, (status & 0xF0) === 0x90 && value > 0); } catch (e) { try { print("ZynV5 Taste: " + e); } catch (e2) { } }
};

// ▲ ▼ gedrückt halten = durch die Titel rollen, in Stufen immer schneller (wie am Handy):
//   bis 0,4 s ein Schritt · bis 1,5 s ~9 Titel/s · bis 3 s ~18/s · bis 5 s ~55/s · danach ~180/s. Loslassen hält sofort an.
ZynV5.ROLL_STUFEN = [[400, 110, 1], [1500, 55, 1], [3000, 55, 3], [5000, 55, 10]];   // [ab ms, Takt ms, Titel je Takt]
ZynV5.rollen = null;
ZynV5.rollenStopp = function() {
    var r = ZynV5.rollen;
    ZynV5.rollen = null;
    if (r && r.timer) { try { engine.stopTimer(r.timer); } catch (e) { } }
};
ZynV5.rollenStart = function(richtung) {
    ZynV5.rollenStopp();
    ZynV5.setze("[Library]", richtung < 0 ? "MoveUp" : "MoveDown", 1);       // der erste Schritt sofort
    var r = { richtung: richtung, seit: Date.now(), stufe: -1, timer: 0, gezeigt: -1 };
    ZynV5.rollen = r;
    var takt = function() {
        if (ZynV5.rollen !== r) { return; }
        var t = Date.now() - r.seit, st = -1, i;
        for (i = 0; i < ZynV5.ROLL_STUFEN.length; i++) { if (t >= ZynV5.ROLL_STUFEN[i][0]) { st = i; } }
        if (st >= 0) {
            ZynV5.setze("[Library]", "MoveVertical", r.richtung * ZynV5.ROLL_STUFEN[st][2]);
            if (st >= 2 && st !== r.gezeigt) { r.gezeigt = st; ZynV5.zeige((r.richtung < 0 ? "▲" : "▼") + " schnell" + (st >= 3 ? "er" : "") + " – loslassen hält an"); }
        }
        if (st !== r.stufe) {                                 // nächste Stufe: Takt umstellen
            r.stufe = st;
            try { engine.stopTimer(r.timer); } catch (e) { }
            r.timer = ZynV5.timer(st < 0 ? 50 : ZynV5.ROLL_STUFEN[st][1], takt, false);
        }
    };
    r.timer = ZynV5.timer(50, takt, false);
};

ZynV5.tempoDruck = null;
ZynV5.tempoLos = function() {
    var d = ZynV5.tempoDruck, g;
    ZynV5.tempoDruck = null;
    if (!d) { return; }
    if (d.timer) { try { engine.stopTimer(d.timer); } catch (e) { } }
    if (!d.erledigt && d.alt) {                            // ALT + kurz: wie bisher das vordere Deck in den Takt
        g = "[Channel" + ZynV5.vorne() + "]";
        ZynV5.setze(g, "beatsync", 1);
        ZynV5.zeige("Sync: Deck " + ZynV5.deckName(ZynV5.vorne()) + " im Takt · ALT + 1 s halten = B an A");
    }
};
// Tempo tippen: ab dem 4. Tippen spielt das vordere Deck im getippten Tempo. Bis 11.80 ging hier „bpm_tap“ an Mixxx – das
// ändert NICHT das Spieltempo, sondern schreibt das getippte Tempo dauerhaft als BPM des Titels in die Bibliothek und
// verschiebt sein Taktraster: danach stimmten Anzeige, Sync und Übergang dieses Titels nie mehr.
ZynV5.tipp = { zahl: 0, zeit: 0, deck: 0 };
ZynV5.tempoTippen = function(rest) {
    var d = ZynV5.vorne(), g = "[Channel" + d + "]", t = ZynV5.tipp, jetzt = Date.now(), n = ZynV5.deckName(d);
    if (!ZynV5.hole(g, "track_loaded")) { ZynV5.zeige("Tempo tippen: erst einen Titel laden"); return; }
    t.zahl = (t.deck === d && jetzt - t.zeit < 2000) ? t.zahl + 1 : 1;      // Mixxx fängt nach 2 s Pause neu an
    t.zeit = jetzt; t.deck = d;
    ZynV5.setze(g, "tempo_tap", 1);
    if (t.zahl < 4) { ZynV5.zeige("Tempo tippen (Deck " + n + "): " + t.zahl + " von 4 – im Takt weiter" + rest); return; }
    ZynV5.timer(60, function() { ZynV5.zeige("Tempo Deck " + n + ": " + ZynV5.hole(g, "bpm").toFixed(1) + " BPM (getippt)"); }, true);
};
// Deck „ziel“ ans Tempo von Deck „quelle“ anpassen – aber nie ein Deck, das gerade spielt (kein Ruck im Mix)
ZynV5.tempoAngleichen = function(ziel, quelle) {
    var gz = "[Channel" + ziel + "]", gq = "[Channel" + quelle + "]", A = ZynV5.deckName;
    if (!ZynV5.hole(gz, "track_loaded") || !ZynV5.hole(gq, "track_loaded")) { ZynV5.zeige("Erst in beide Decks einen Titel laden"); return; }
    if (ZynV5.hole(gz, "play")) { ZynV5.zeige("Deck " + A(ziel) + " läuft gerade – angepasst wird nur ein stehendes Deck"); return; }
    ZynV5.setze(gz, "beatsync_tempo", 1);
    ZynV5.timer(120, function() {
        ZynV5.zeige("Deck " + A(ziel) + " → Tempo von Deck " + A(quelle) + ": " + ZynV5.hole(gz, "bpm").toFixed(1) + " BPM");
    }, true);
};

ZynV5._taste = function(control, an) {
    var N = ZynV5.N, e, v, f, g;
    if ((control === N.UP || control === N.DOWN) && !an) { ZynV5.rollenStopp(); }
    if (control === N.TEMPO && !an) { ZynV5.tempoLos(); return; }
    if (ZynV5.rollen && an && control !== N.UP && control !== N.DOWN) { ZynV5.rollenStopp(); }
    if (control === N.ALT) {
        ZynV5.alt = an;
        ZynV5.led(N.ALT, an ? 2 : 1);
        ZynV5.fLeds();
        ZynV5.ebeneMelden();
        return;
    }
    if (control === N.CTRL) {
        if (an) {
            ZynV5.fx = true;
            ZynV5.fxBenutzt = false;
            ZynV5.ctrlZeit = Date.now();
        } else {
            ZynV5.fx = false;
            // nur kurz getippt (ohne Regler) → Vorhören bzw. Hinweis
            if (!ZynV5.fxBenutzt && Date.now() - (ZynV5.ctrlZeit || 0) < 600) { ZynV5.vorhoeren(); }
        }
        ZynV5.ctrlLed();
        ZynV5.fLeds();
        ZynV5.ebeneMelden();
        return;
    }
    if (control >= N.DREH1 && control <= N.DREH4) {        // Regler drücken: wirkt beim Loslassen (halten + drehen = umbelegen)
        if (ZynV5.fx && !ZynV5.fxBenutzt) { ZynV5.fxBenutzt = true; ZynV5.ebeneMelden(); }
        ZynV5.reglerDruck(control - N.DREH1, an);
        return;
    }
    // MIXER = Übergang: antippen startet (oder nimmt ihn zurück), halten + Regler drehen = Länge. ALT + MIXER = Ebene weiter
    if (control === N.MIXER && !ZynV5.alt) { ZynV5.mixerTaste(an); return; }
    // PAD: kurz = nächste Seite (ALT: Auto-DJ), halten = Pads einstellen
    if (control === N.PAD) { ZynV5.padTasteDruck(an); return; }
    // Pads (Ebene MISCHEN): brauchen Drücken UND Loslassen
    f = ZynV5.F.indexOf(control);
    if ((f >= 0 && an && ZynV5.padGriff) || (!an && ZynV5.padEdit[control])) { ZynV5.padEditTaste(control, f, an); return; }
    if ((f >= 0 && ZynV5.ansicht() === "MISCHEN") || (!an && ZynV5.padAktiv[control])) { ZynV5.padTaste(control, f, an); return; }
    if (!an) { return; }
    if (ZynV5.fx && !ZynV5.fxBenutzt) { ZynV5.fxBenutzt = true; ZynV5.ebeneMelden(); }
    switch (control) {
    // ---- immer gleich
    case N.MIXER: ZynV5.ebeneWechseln(1); return;
    // ◀ = gewählten Titel in Deck A, ▶ = in Deck B – auch mit ALT (früher wechselte ALT + ◀ ▶ die Regler-Ebene: wer B
    // „mit ALT“ lud, hatte danach unbemerkt die Ebene Deck B auf den Reglern). Läuft das Deck: nochmal = trotzdem laden
    case N.LEFT: ZynV5.ladenIn(1); return;
    case N.RIGHT: ZynV5.ladenIn(2); return;
    case N.UP:
    case N.DOWN:
        if (ZynV5.alt) {
            g = "[Channel" + ZynV5.vorne() + "]";
            if (!ZynV5.hole(g, "track_loaded")) { ZynV5.zeige("Erst einen Titel laden – dann ALT + ▲ ▼ = Sterne"); return; }
            ZynV5.setze(g, control === N.UP ? "stars_up" : "stars_down", 1);
            ZynV5.zeige((control === N.UP ? "★ +1" : "★ −1") + " für Deck " + ZynV5.deckName(ZynV5.vorne()) +
                " · ab ★★★★ in „★ Favoriten“");
            return;
        }
        ZynV5.rollenStart(control === N.UP ? -1 : 1);
        return;
    case N.SEL: if (ZynV5.alt) { ZynV5.sage("O", "naechster"); } else { ZynV5.laden(); } return;   // ALT + SEL = Passt als Nächstes
    case N.PLAY:
        // PLAY = Deck A starten/stoppen · ALT + PLAY = Deck B
        f = ZynV5.alt ? 2 : 1;
        g = "[Channel" + f + "]";
        if (!ZynV5.hole(g, "track_loaded")) { ZynV5.zeige("Deck " + ZynV5.deckName(f) + " ist leer – erst einen Titel laden (SEL)"); return; }
        v = ZynV5.umschalten(g, "play");
        ZynV5.zeige((v ? "▶ " : "❚❚ ") + "Deck " + ZynV5.deckName(f) + (f === 1 ? "  ·  ALT + PLAY = Deck B" : ""));
        return;
    case N.REC:
        // Nie mehr mit einem Druck: ADMIN + REC 5 s halten (das zählt der DJ-Helfer und schickt dann „aufnahme“)
        ZynV5.zeige("● ADMIN + REC 5 s halten = Aufnahme " + (ZynV5.hole("[Recording]", "status") ? "beenden" : "starten"));
        return;
    case N.TEMPO:
        // antippen = Tempo tippen (ALT: vorderes Deck in den Takt) · 1 s halten = Deck A ans Tempo von B anpassen
        // (ALT + 1 s halten = Deck B an A) – nur, wenn das anzupassende Deck gerade nicht läuft
        g = "[Channel" + ZynV5.vorne() + "]";
        ZynV5.tempoDruck = { alt: ZynV5.alt, erledigt: false };
        (function(d) {
            d.timer = ZynV5.timer(1000, function() {
                if (ZynV5.tempoDruck !== d) { return; }
                d.erledigt = true;
                ZynV5.tempoAngleichen(d.alt ? 2 : 1, d.alt ? 1 : 2);
            }, true);
        })(ZynV5.tempoDruck);
        if (!ZynV5.alt) { ZynV5.tempoTippen(" · 1 s halten = A an B"); }
        return;
    case N.ZS3: if (ZynV5.alt) { ZynV5.sage("O", ""); } else { ZynV5.ansichtWechseln(); } return;   // ALT + ZS3 = 📁 Ordner
    case N.STOP:
        ZynV5.panik();
        ZynV5.zeige("Panik: Effekte, Filter und Loops aus · alle Spuren wieder an");
        return;
    }
    // ---- F1–F4 je nach Ansicht
    f = ZynV5.F.indexOf(control);
    if (f < 0) { return; }
    var a = ZynV5.ansicht();
    if (ZynV5.ebeneDeck()) {
        var deck = ZynV5.ebeneDeck();
        if (!ZynV5.hatStems(deck)) {
            ZynV5.zeige("Deck " + ZynV5.deckName(deck) + ": dieser Titel hat keine Spuren (Stems) – nur Stem-Titel lassen sich zerlegen");
            return;
        }
        if (f >= Math.min(4, ZynV5.hole("[Channel" + deck + "]", "stem_count"))) { return; }
        v = ZynV5.umschalten("[Channel" + deck + "_Stem" + (f + 1) + "]", "mute");
        ZynV5.zeige(ZynV5.deckName(deck) + ": " + ZynV5.STEM_NAME[f] + (v ? " stumm" : " an"));
    } else if (a === "EFFEKTE") {
        g = "[Channel" + ZynV5.vorne() + "]";
        if (!ZynV5.hole(g, "play")) { ZynV5.zeige("Loops gehen auf das laufende Deck – gerade läuft keins"); return; }
        if (f < 3) {
            ZynV5.setze(g, "beatloop_" + ZynV5.LOOPS[f] + "_toggle", 1);
            ZynV5.zeige("Loop " + ZynV5.LOOPS[f] + " Schläge auf Deck " + ZynV5.deckName(ZynV5.vorne()) + "  ·  F4 = Loop aus");
        } else if (ZynV5.hole(g, "loop_enabled")) {
            ZynV5.setze(g, "reloop_toggle", 1);
            ZynV5.zeige("Loop aus");
        }
        ZynV5.fLeds();
    } else {
        if (f === 0) { ZynV5.auxUm("main_mix", "Handpan im Mix"); }
        else if (f === 1) { ZynV5.fxAnAus(2); }
        else if (f === 2) { ZynV5.fxDrehen(2, 1); }
        else { ZynV5.auxUm("talkover", "Durchsage (Talkover)"); }
        ZynV5.fLeds();
    }
};

// ---------------------------------------------------------------------------------------------
// PADS: in der Ebene MISCHEN sind F1–F4 und ALT + F1–F4 acht Live-Effekte – halten = an, loslassen = aus.
// Wirken auf die Decks, die gerade laufen (beide, wenn beide laufen). Liste und Belegung kommen aus dj/pads.py.
// Pad halten + Regler drehen = anderer Effekt (man hört ihn gleich), loslassen = gespeichert.
// ---------------------------------------------------------------------------------------------
ZynV5.PAD_STANDARD = ["stotter", "echo", "hall", "bremse", "wirbel", "tauchen", "steigen", "bassweg",
    "eis", "weltraum", "wolke", "ferne", "dubecho", "gate", "flanger", "phaser",
    "stille", "bass1", "echoraus", "aufbau", "gate16", "break", "rueck", "spinback"];
ZynV5.PAD_SEITEN = (ZynV5.cfg.padSeiten && ZynV5.cfg.padSeiten.length === 3) ? ZynV5.cfg.padSeiten : ["Live", "Flächen", "Breaks"];
ZynV5.PAD_SEITE_FARBE = [3, 2, 5];      // PAD-Taste: Seite 1 rot · 2 gold · 3 gelb
ZynV5.padSeite = 0;
ZynV5.PAD_LISTE = (ZynV5.cfg.padListe && ZynV5.cfg.padListe.length) ? ZynV5.cfg.padListe :
    [["stotter", "Stotter"], ["echo", "Echo"], ["hall", "Hall"], ["bremse", "Bandbremse"], ["wirbel", "Wirbel"],
     ["tauchen", "Tauchen"], ["steigen", "Steigen"], ["bassweg", "Bass weg"], ["", "frei"]];
// Wie jeder Effekt gemacht wird (Kennungen wie in dj/pads.py).
// fx = Nummer in der Effekt-Liste (dj-einrichten.py EFFEKT_REIHE: 1 Echo, 2 Flanger, 3 Hall, 4 Phaser, 5 Bitcrusher,
//      6 Tremolo, 7 Autopan, 8 Verzerrung, 9 Filter, 10 Moog-Filter, 11 Tonhöhe, 12 Rauschen)
// plus = trockenes Signal bleibt voll, der Effekt kommt dazu (Echo, Hall) – sonst wird überblendet (mix)
// regler/knopf = Effekt-Regler parameterN / button_parameterN in ECHTEN Einheiten (bis 11.81 hielten wir sie für 0…1 – das
//      Echo lief so mit ⅜ statt ¾ Schlag und das Gate viermal zu langsam); null = lassen, wie Mixxx es lädt
// fahne = beim Loslassen nichts Neues mehr hineinschicken (Regler „Send“), aber noch so viele Schläge ausklingen lassen
// Echo: 1 Zeit in Schlägen (0…2), 2 Rückkopplung, 3 Ping-Pong, 4 Send · Knopf 1 im Takt. Hall: 1 Länge, 2 Bandbreite, 3 Dämpfung, 4 Send.
// Tremolo: 1 Tiefe, 2 Schwingungen je Schlag (¼…8), 3 Breite (0,1…0,9), 4 Form (0,005 = eckig), 5 Phase · Knopf 1 im Takt.
// Rauschen: 1 Anteil. Phaser: 1 Dauer in Schlägen (0…4), 2 Rückkopplung (−1…1), 3 Bereich, 4 Stufen (1…12), 5 Tiefe (0,5…1).
// Flanger: 1 Dauer in Schlägen, 2 Breite ms, 3 Mitte ms, 4 Rückkopplung, 5 Anteil.
ZynV5.PAD_ART = {
    // Schleifen zählen in Schlägen: ein Achtel = ½ Schlag, ein Sechzehntel = ¼ (bis 11.81 stand hier ⅛ und 1/16 – das war
    // kein Stottern mehr, sondern ein Brummton)
    "stotter": { roll: 0.5 }, "stotter16": { roll: 0.25 }, "roll1": { roll: 1 }, "wirbel": { wirbel: true },
    "echo": { fx: 1, plus: true, mix: 0.75, regler: [0.75, 0.5, 0.25, 1], knopf: [1], fahne: { regler: 4, schlaege: 6 } },
    "dubecho": { fx: 1, plus: true, mix: 0.8, regler: [1.5, 0.78, 0.6, 0.8], knopf: [1], fahne: { regler: 4, schlaege: 16 } },
    "echoraus": { fx: 1, plus: true, mix: 0.85, regler: [0.75, 0.62, 0.35, 1], knopf: [1], fahne: { regler: 4, schlaege: 8 }, raus: true },
    "hall": { fx: 3, plus: true, mix: 0.8, regler: [0.85, 1, 0.2, 0.9], fahne: { regler: 4, schlaege: 8 } },
    "ferne": { fx: 3, plus: true, mix: 0.9, regler: [0.97, 0.6, 0.5, 1], fahne: { regler: 4, schlaege: 12 }, fahrt: 0.22, fahrtSchlaege: 2 },
    "aufbau": { fx: 12, mix: 1, regler: [0], aufbau: { schlaege: 16, rauschen: 0.35, filter: 0.88 } },
    "gate": { fx: 6, mix: 1, regler: [1, 2, 0.45, 0.005, 0], knopf: [1] },
    "gate16": { fx: 6, mix: 1, regler: [1, 4, 0.5, 0.005, 0], knopf: [1] },
    // Flächen: Eis friert den letzten Schlag als Hall-Fläche ein (der Titel ist weg, solange gehalten);
    // Weltraum = langes Echo in großen Hall; Wolke = Hall durch einen langsamen Phaser (zweiter Effekt-Platz)
    "eis": { fx: 3, plus: true, mix: 1, regler: [0.98, 0.8, 0.3, 1], raus: true, fahne: { regler: 4, schlaege: 8, setze: [0.6] } },
    "weltraum": { fx: 1, fx2: 3, plus: true, mix: 0.85, regler: [2, 0.7, 0.5, 1], knopf: [1], regler2: [0.92, 0.7, 0.2, 1],
                  fahne: { regler: 4, schlaege: 16 } },
    "wolke": { fx: 3, fx2: 4, plus: true, mix: 0.9, regler: [0.92, 0.5, 0.4, 1], regler2: [4, 0.7, 1, 6, 1],
               fahne: { regler: 4, schlaege: 12 } },
    // harte Breaks: sofort weg, beim Loslassen genau auf dem nächsten Schlag wieder da
    "stille": { kill: [1, 2, 3], aufSchlag: true }, "bass1": { kill: [1], aufSchlag: true },
    "flanger": { fx: 2, mix: 1, regler: [4, null, null, 0.75, 1] }, "phaser": { fx: 4, mix: 1, regler: [2, 0.6, 1, 8, 1] },
    "bitcrusher": { fx: 5, stark: 0.4 }, "tremolo": { fx: 6, mix: 1 }, "autopan": { fx: 7, mix: 1 }, "zerre": { fx: 8, stark: 0.5 },
    "tauchen": { fahrt: 0.06 }, "steigen": { fahrt: 0.94 }, "bassweg": { kill: [1] }, "break": { kill: [1, 2] },
    "rueck": { rueck: true }, "bremse": { brems: true }, "spinback": { spin: true }, "": {}
};
ZynV5.WIRBEL = [0.5, 0.25, 0.125, 0.0625];             // Achtel → Sechzehntel → 32stel → 64stel
ZynV5.ROLLEN = [1, 0.5, 0.25, 0.125, 0.0625];     // alle Größen, die ein Pad je anfasst
ZynV5.padGen = 0;             // jede gestartete Pad-Wirkung bekommt eine Nummer – alte Zeitgeber merken so, dass sie vorbei sind
ZynV5.PAD_UNIT = "[EffectRack1_EffectUnit4]";
// Vier Plätze hintereinander: 1 gehört den PAD FX am DDJ-400, 2 ist immer Echo, 3 immer Hall (so sind die wichtigsten Pads
// sofort da und klingen auch zusammen), 4 nimmt den Rest (Flanger, Phaser, Tremolo, Rauschen … – wird beim Drücken geladen)
ZynV5.PAD_FEST = { 1: 2, 3: 3 };
ZynV5.PAD_PLAETZE = [2, 3, 4];
ZynV5.padSlot = function(nr) { return "[EffectRack1_EffectUnit4_Effect" + (ZynV5.PAD_FEST[nr] || 4) + "]"; };
ZynV5.padSlotGen = {};        // Platz → Nummer der letzten Wirkung (darf eine ausklingende Fahne ihn noch abschalten?)
ZynV5.padVorladen = function() {
    [1, 3].forEach(function(nr) { ZynV5.effektLaden(ZynV5.padSlot(nr), nr, function() { }); });
    ZynV5.PAD_PLAETZE.forEach(function(p) { ZynV5.setze("[EffectRack1_EffectUnit4_Effect" + p + "]", "enabled", 0); });
};
// Welche Plätze braucht ein Pad, mit welchen Einstellungen?
ZynV5.padPlaetze = function(art) {
    var p = [{ nr: art.fx, regler: art.regler, knopf: art.knopf }];
    if (art.fx2) { p.push({ nr: art.fx2, regler: art.regler2 }); }
    return p.map(function(x) { x.slot = ZynV5.padSlot(x.nr); return x; });
};
ZynV5.padFxStellen = function(art, x) {
    (x.regler || []).forEach(function(v, i) { if (v !== null) { ZynV5.setze(x.slot, "parameter" + (i + 1), v); } });
    (x.knopf || []).forEach(function(v, i) { ZynV5.setze(x.slot, "button_parameter" + (i + 1), v); });
    if (!x.regler) { ZynV5.setze(x.slot, "meta", art.stark || 0.8); }        // ohne eigene Werte: kräftig (Mixxx lädt sie fast unhörbar)
};
// Anteil und Art der Mischung gelten für die ganze Einheit – sie richten sich nach dem zuletzt gedrückten Pad
ZynV5.padMischung = function(art) {
    ZynV5.setze(ZynV5.PAD_UNIT, "mix_mode", art.plus ? 1 : 0);
    ZynV5.setze(ZynV5.PAD_UNIT, "mix", art.mix !== undefined ? art.mix : 0.7);
};
// Alle gerade gehaltenen Effekt-Pads (Tasten und Hotkeys) außer e, das neueste zuletzt
ZynV5.padAndere = function(e) {
    var l = [];
    [ZynV5.padAktiv, ZynV5.kombiPads].forEach(function(m) {
        for (var k in m) { if (m.hasOwnProperty(k) && m[k] !== e && m[k].laeuft && (ZynV5.PAD_ART[m[k].id] || {}).fx) { l.push(m[k]); } }
    });
    return l.sort(function(a, b) { return a.gen - b.gen; });
};
// Spur, auf die ein Pad wirkt (Belegung „hall@4“ = Hall nur auf den Gesang) – nur bei Stem-Titeln, sonst der ganze Titel
ZynV5.PAD_SPUR = ["ganzer Titel", "Drums", "Bass", "Melodie", "Gesang"];
ZynV5.padTeile = function(s) {
    s = s || "";
    var i = s.indexOf("@"), spur = i >= 0 ? parseInt(s.slice(i + 1), 10) : 0;
    return { id: i >= 0 ? s.slice(0, i) : s, spur: spur >= 1 && spur <= 4 ? spur : 0 };
};
ZynV5.padText = function(id, spur) { return id && spur ? id + "@" + spur : (id || ""); };
// Wirkt dieser Effekt auf eine einzelne Spur? (Schleifen, Bremse, Rückwärts gehen immer aufs ganze Deck)
ZynV5.padSpurFaehig = function(id) { var a = ZynV5.PAD_ART[id] || {}; return !!(a.fx || a.kill || a.fahrt || a.aufbau || a.raus); };
ZynV5.killOffen = {};         // Bänder/Spuren, die auf den nächsten Schlag zurückkommen: Schlüssel → { g, k, wert, nr }
ZynV5.killNr = 0;
ZynV5.padStemGruppen = [];    // Spuren, auf die der Pad-Effekt gerade geschaltet ist
ZynV5.padBelegung = (function() {
    var p = ZynV5.cfg.pads, erg = ZynV5.PAD_STANDARD.slice();
    if (p && p.length) { for (var i = 0; i < erg.length && i < p.length; i++) { if (ZynV5.PAD_ART.hasOwnProperty(ZynV5.padTeile(p[i]).id)) { erg[i] = p[i]; } } }
    return erg;
})();
ZynV5.padAktiv = {};          // Taste (Note) → laufender Effekt
ZynV5.kombiPads = {};         // Pad-Effekt auf eigenem Hotkey: Kennung → laufender Effekt
ZynV5.padZiel = 0;

ZynV5.padName = function(s) {
    var t = ZynV5.padTeile(s), id = t.id;
    if (t.spur && id) { return ZynV5.padName(id) + " · " + ZynV5.PAD_SPUR[t.spur]; }
    for (var i = 0; i < ZynV5.PAD_LISTE.length; i++) { if (ZynV5.PAD_LISTE[i][0] === id) { return ZynV5.PAD_LISTE[i][1]; } }
    return id || "frei";
};
ZynV5.padDecks = function() {
    var d = [];
    if (ZynV5.hole("[Channel1]", "play")) { d.push(1); }
    if (ZynV5.hole("[Channel2]", "play")) { d.push(2); }
    return d.length ? d : [ZynV5.vorne()];
};
ZynV5.padFarbe = function(s) {
    var a = ZynV5.PAD_ART[ZynV5.padTeile(s).id] || {};
    if (a.roll || a.wirbel || a.brems || a.spin || a.rueck) { return 3; }
    if (a.fx) { return 2; }
    if (a.fahrt || a.kill) { return 5; }
    return 0;
};
ZynV5.padBasis = function() { return ZynV5.padSeite * 8 + (ZynV5.alt ? 4 : 0); };
// PAD: nächste Seite (Live → Flächen → Breaks → Live)
ZynV5.padSeiteWeiter = function() {
    ZynV5.padSeite = (ZynV5.padSeite + 1) % 3;
    ZynV5.led(ZynV5.N.PAD, ZynV5.PAD_SEITE_FARBE[ZynV5.padSeite]);
    var b = ZynV5.padSeite * 8, nm = [];
    for (var i = 0; i < 4; i++) { nm.push(ZynV5.padName(ZynV5.padBelegung[b + i])); }
    ZynV5.zeige("Pads Seite " + (ZynV5.padSeite + 1) + "/3 „" + ZynV5.PAD_SEITEN[ZynV5.padSeite] + "“: " + nm.join(" · ") + " · ALT: 4 weitere");
    ZynV5.padLeds();
    ZynV5.ebeneMelden();
};
ZynV5.padLeds = function() {
    var b0 = ZynV5.padBasis(), an = {}, k;
    for (k in ZynV5.padAktiv) { if (ZynV5.padAktiv.hasOwnProperty(k)) { an[ZynV5.padAktiv[k].nr] = true; } }
    for (var i = 0; i < 4; i++) { ZynV5.led(ZynV5.F[i], an[b0 + i] ? 4 : ZynV5.padFarbe(ZynV5.padBelegung[b0 + i])); }
};

// Ziele eines Pads je Deck: ganzer Titel oder (bei Stem-Titeln) nur eine Spur
ZynV5.padOrte = function(e) {
    return e.decks.map(function(d) {
        var g = "[Channel" + d + "]", stem = e.spur && ZynV5.hole(g, "stem_count") >= e.spur ? "[Channel" + d + "_Stem" + e.spur + "]" : null;
        return { d: d, g: g, stem: stem, quick: "[QuickEffectRack1_" + (stem || g) + "]" };
    });
};
// „weg“ schalten: ganzer Titel = Equalizer-Bänder aus (vor den Effekten – Echo und Hall klingen weiter), Spur = stumm
ZynV5.padWeg = function(e, o, baender) {
    var liste = o.stem ? [[o.stem, "mute"]] : baender.map(function(k) { return ["[EqualizerRack1_" + o.g + "_Effect1]", "button_parameter" + k]; });
    liste.forEach(function(x) {
        var key = x[0] + x[1], offen = ZynV5.killOffen[key];
        // kommt dieses Band gerade erst auf den nächsten Schlag zurück? Dann gilt der Wert von davor
        if (offen) { e.alt[key] = offen.wert; delete ZynV5.killOffen[key]; }
        else if (e.alt[key] === undefined) { e.alt[key] = ZynV5.hole(x[0], x[1]); }
        ZynV5.setze(x[0], x[1], 1);
    });
};
ZynV5.padZurueck = function(e, aufSchlag) {
    var k, nr, warte = 0;
    if (aufSchlag) {                       // genau auf dem nächsten Schlag wieder da
        var g0 = "[Channel" + e.decks[0] + "]", rest = 1 - (ZynV5.hole(g0, "beat_distance") || 0);
        warte = ZynV5.hole(g0, "play") ? Math.round(rest * ZynV5.padSchlag(e)) : 0;
    }
    for (k in e.alt) {
        if (!e.alt.hasOwnProperty(k) || k.indexOf("]") < 0) { continue; }
        var gr = k.slice(0, k.lastIndexOf("]") + 1), key = k.slice(gr.length);
        if (warte < 15) { ZynV5.setze(gr, key, e.alt[k] ? 1 : 0); continue; }
        nr = ++ZynV5.killNr;
        ZynV5.killOffen[k] = { g: gr, k: key, wert: e.alt[k], nr: nr };
        (function(k2, n2) {
            ZynV5.timer(warte, function() {
                var o = ZynV5.killOffen[k2];
                if (o && o.nr === n2) { ZynV5.setze(o.g, o.k, o.wert ? 1 : 0); delete ZynV5.killOffen[k2]; }
            }, true);
        })(k, nr);
    }
};
ZynV5.killAlleZurueck = function() {
    for (var k in ZynV5.killOffen) {
        if (ZynV5.killOffen.hasOwnProperty(k)) { ZynV5.setze(ZynV5.killOffen[k].g, ZynV5.killOffen[k].k, ZynV5.killOffen[k].wert ? 1 : 0); }
    }
    ZynV5.killOffen = {};
};

ZynV5.padStart = function(e) {
    var art = ZynV5.PAD_ART[e.id] || {};
    var gen = e.gen = ++ZynV5.padGen;
    var lebt = function() { return e.laeuft && e.gen === gen; };       // gilt dieser Zeitgeber noch?
    e.alt = {};
    e.qalt = {};
    e.stufe = 0;
    if (!ZynV5.padSpurFaehig(e.id)) { e.spur = 0; }
    var orte = e.orte = ZynV5.padOrte(e);
    orte.forEach(function(o) {
        var g = o.g;
        if (art.roll || art.wirbel) { e.rolle = true; }
        if (art.roll) { ZynV5.setze(g, "beatlooproll_" + art.roll + "_activate", 1); }
        else if (art.wirbel) { ZynV5.setze(g, "beatlooproll_" + ZynV5.WIRBEL[0] + "_activate", 1); }
        else if (art.rueck) { ZynV5.setze(g, "reverseroll", 1); }
        else if (art.brems) { engine.brake(o.d, true); }
        else if (art.spin) { engine.spinback(o.d, true); }
        else if (art.kill) { ZynV5.padWeg(e, o, art.kill); }
        if (art.fahrt || art.aufbau) { e.qalt[o.quick] = ZynV5.hole(o.quick, "super1"); }
    });
    e.laeuft = true;
    if (art.fx) {
        if (!ZynV5.reiheOk()) { ZynV5.zeige("Pad-Effekte mit Echo, Hall … brauchen einmal einen Neustart des DJ-Pults"); return; }
        // wohin: ganze Decks oder einzelne Spuren (vorher geschaltete Spuren erst wieder lösen)
        ZynV5.padStemGruppen.forEach(function(sg) { ZynV5.setze(ZynV5.PAD_UNIT, "group_" + sg + "_enable", 0); });
        ZynV5.padStemGruppen = [];
        [1, 2].forEach(function(d) {
            var o = null;
            orte.forEach(function(x) { if (x.d === d) { o = x; } });
            ZynV5.setze(ZynV5.PAD_UNIT, "group_[Channel" + d + "]_enable", o && !o.stem ? 1 : 0);
            if (o && o.stem) { ZynV5.setze(ZynV5.PAD_UNIT, "group_" + o.stem + "_enable", 1); ZynV5.padStemGruppen.push(o.stem); }
        });
        ZynV5.padMischung(art);
        ZynV5.setze(ZynV5.PAD_UNIT, "enabled", 1);
        // Ein Platz, der gleich denselben Effekt behält, wird nicht neu geladen – eine Fahne, die noch ausklingt, bricht nicht ab
        ZynV5.padPlaetze(art).forEach(function(x) {
            ZynV5.padSlotGen[x.slot] = gen;
            ZynV5.effektLaden(x.slot, x.nr, function() {
                if (!lebt() || ZynV5.padSlotGen[x.slot] !== gen) { return; }
                ZynV5.padFxStellen(art, x);
                ZynV5.setze(x.slot, "enabled", 1);
            });
        });
    }
    if (art.wirbel) {                      // jede Zählzeit eine Stufe schneller
        var weiter = function() {
            if (!lebt() || e.stufe >= ZynV5.WIRBEL.length - 1) { return; }
            e.stufe++;
            e.decks.forEach(function(d) { ZynV5.setze("[Channel" + d + "]", "beatlooproll_" + ZynV5.WIRBEL[e.stufe] + "_activate", 1); });
            ZynV5.timer(ZynV5.padSchlag(e), weiter, true);
        };
        ZynV5.timer(ZynV5.padSchlag(e), weiter, true);
    }
    if (art.raus) {                        // Echo-Ausstieg, Eis: einen Schlag lang hinein, dann ist der Titel (die Spur) weg
        ZynV5.timer(ZynV5.padSchlag(e), function() {
            if (!lebt()) { return; }
            orte.forEach(function(o) { ZynV5.padWeg(e, o, [1, 2, 3]); });
        }, true);
    }
    if (art.fahrt || art.aufbau) {         // Filter langsam zu bzw. auf (Aufbau: dazu Rauschen, über mehrere Takte)
        var t0 = Date.now();
        var dauer = art.aufbau ? art.aufbau.schlaege * ZynV5.padSchlag(e) : (art.fahrtSchlaege ? art.fahrtSchlaege * ZynV5.padSchlag(e) : 1500);
        var ziel = art.aufbau ? art.aufbau.filter : art.fahrt;
        var fahren = function() {
            if (!lebt()) { return; }
            var x = Math.min(1, (Date.now() - t0) / dauer);
            orte.forEach(function(o) {
                var von = e.qalt[o.quick] !== undefined ? e.qalt[o.quick] : 0.5;
                ZynV5.setze(o.quick, "super1", von + (ziel - von) * (art.aufbau ? x * x : x));
            });
            if (art.aufbau && art.fx) { ZynV5.setze(ZynV5.padSlot(art.fx), "parameter1", art.aufbau.rauschen * x * x); }
            if (x < 1) { ZynV5.timer(40, fahren, true); }
        };
        fahren();
    }
};
ZynV5.padSchlag = function(e) {
    var bpm = ZynV5.hole("[Channel" + e.decks[0] + "]", "bpm") || 120;
    return Math.max(120, Math.round(60000 / Math.max(40, Math.min(240, bpm))));
};
ZynV5.padStopp = function(e) {
    var art = ZynV5.PAD_ART[e.id] || {};
    e.laeuft = false;
    e.war = e.gen;
    e.gen = -1;                            // alle Zeitgeber dieser Wirkung sind ab jetzt vorbei
    (e.orte || []).forEach(function(o) {
        var g = o.g;
        if (e.rolle) {                     // Stotter, Wirbel, Schleifen: wirklich alle Größen lösen, die es gibt
            ZynV5.ROLLEN.forEach(function(r) { ZynV5.setze(g, "beatlooproll_" + r + "_activate", 0); });
        }
        if (art.rueck) { ZynV5.setze(g, "reverseroll", 0); }
        else if (art.brems) { engine.brake(o.d, false); }
        else if (art.spin) { engine.spinback(o.d, false); }
        if (art.fahrt || art.aufbau) { ZynV5.setze(o.quick, "super1", e.qalt[o.quick] !== undefined ? e.qalt[o.quick] : 0.5); }
    });
    ZynV5.padZurueck(e, art.aufSchlag);
    e.alt = {};
    e.rolle = false;
    if (art.fx) {
        var andere = ZynV5.padAndere(e), plaetze = ZynV5.padPlaetze(art);
        plaetze.forEach(function(x, i) {
            var gen = ++ZynV5.padGen, wer = null;
            andere.forEach(function(o) { ZynV5.padPlaetze(ZynV5.PAD_ART[o.id]).forEach(function(y) { if (y.slot === x.slot && y.nr === x.nr) { wer = [o, y]; } }); });
            if (wer) { ZynV5.padFxStellen(ZynV5.PAD_ART[wer[0].id], wer[1]); ZynV5.padSlotGen[x.slot] = wer[0].gen; return; }   // ein anderes Pad braucht ihn noch
            if (ZynV5.padSlotGen[x.slot] > e.war) { return; }        // der Platz gehört inzwischen einem neueren Pad
            ZynV5.padSlotGen[x.slot] = gen;
            if (!art.fahne) { ZynV5.setze(x.slot, "enabled", 0); return; }
            // nichts Neues mehr ins Echo/den Hall, das Vorhandene klingt aus – dann aus (wenn inzwischen nichts Neues kam)
            if (i === 0) {
                ZynV5.setze(x.slot, "parameter" + art.fahne.regler, 0);
                (art.fahne.setze || []).forEach(function(v, k) { ZynV5.setze(x.slot, "parameter" + (k + 1), v); });
            }
            ZynV5.timer(art.fahne.schlaege * ZynV5.padSchlag(e), function() {
                if (ZynV5.padSlotGen[x.slot] === gen) { ZynV5.setze(x.slot, "enabled", 0); }
            }, true);
        });
        if (andere.length) { ZynV5.padMischung(ZynV5.PAD_ART[andere[andere.length - 1].id]); }
    }
};

ZynV5.padTaste = function(control, f, an) {
    if (an) {
        if (ZynV5.padAktiv[control]) { return; }
        var nr = ZynV5.padBasis() + f, t = ZynV5.padTeile(ZynV5.padBelegung[nr]);
        var e = { nr: nr, id: t.id, spur: t.spur, decks: ZynV5.padDecks() };
        ZynV5.padAktiv[control] = e;
        if (!t.id) {
            ZynV5.zeige(ZynV5.padTasteName(nr) + " ist frei – PAD halten + Pad halten + Regler 1 = Effekt wählen");
        } else {
            ZynV5.padStart(e);
            var ohneSpur = t.spur && !e.spur ? " (ganzer Titel – dieser Effekt geht nicht auf eine Spur)" :
                (t.spur && e.orte.every(function(o) { return !o.stem; }) ? " (kein Stem-Titel – wirkt auf den ganzen Titel)" : "");
            ZynV5.zeige("◉ " + ZynV5.padName(ZynV5.padBelegung[nr]) + " auf Deck " + e.decks.map(ZynV5.deckName).join(" + ") + ohneSpur);
        }
    } else {
        var g = ZynV5.padAktiv[control];
        if (!g) { return; }
        delete ZynV5.padAktiv[control];
        if (g.laeuft) { ZynV5.padStopp(g); }
    }
    ZynV5.padLeds();
};
ZynV5.padTasteName = function(nr) { return "Seite " + (Math.floor(nr / 8) + 1) + " · " + (nr % 8 >= 4 ? "ALT + F" : "F") + (nr % 4 + 1); };

// ---------------------------------------------------------------------------------------------
// PAD halten = Pads einstellen (nichts klingt): PAD halten, dazu F1–F4 halten (mit ALT: die Pads ALT + F1–F4),
// Regler 1 = Effekt, Regler 2 = Spur (ganzer Titel, Drums, Bass, Melodie, Gesang). Pad loslassen = gespeichert.
// Ohne PAD tun die Regler, während ein Pad gehalten wird, ganz normal ihre Arbeit.
// PAD nur kurz getippt = nächste Pad-Seite, ALT + PAD getippt = Auto-DJ.
// ---------------------------------------------------------------------------------------------
ZynV5.padGriff = null;        // PAD gedrückt: { alt, benutzt }
ZynV5.padEdit = {};           // F-Taste (Note) → { nr, geaendert }
ZynV5.padTasteDruck = function(an) {
    if (an) {
        ZynV5.padGriff = { alt: ZynV5.alt, benutzt: false };
        var gr = ZynV5.padGriff;
        ZynV5.timer(350, function() {
            if (ZynV5.padGriff === gr && !gr.benutzt) {
                ZynV5.zeige("PAD gehalten: F1–F4 halten (ALT: die vier weiteren) · Regler 1 = Effekt · Regler 2 = Spur");
            }
        }, true);
        return;
    }
    var g = ZynV5.padGriff;
    ZynV5.padGriff = null;
    if (!g || g.benutzt) { return; }
    if (g.alt || ZynV5.alt) {                          // ALT + PAD = Auto-DJ
        var v = ZynV5.umschalten("[AutoDJ]", "enabled");
        ZynV5.zeige(v ? "Auto-DJ an – mischt selbst weiter" : "Auto-DJ aus");
        return;
    }
    ZynV5.padSeiteWeiter();
};
ZynV5.padEditTaste = function(control, f, an) {
    if (an) {
        if (ZynV5.padGriff) { ZynV5.padGriff.benutzt = true; }
        var nr = ZynV5.padBasis() + f;
        ZynV5.padEdit[control] = { nr: nr, geaendert: false };
        ZynV5.padEditZeigen(nr, "Regler 1 = Effekt · Regler 2 = Spur · loslassen = gespeichert");
    } else {
        var e = ZynV5.padEdit[control];
        delete ZynV5.padEdit[control];
        if (e && e.geaendert) {
            ZynV5.sage("P", JSON.stringify(ZynV5.padBelegung));
            ZynV5.padEditZeigen(e.nr, "gespeichert");
            ZynV5.ebeneMelden();
        }
    }
    ZynV5.padLeds();
};
ZynV5.padEditZeigen = function(nr, rest) {
    var t = ZynV5.padTeile(ZynV5.padBelegung[nr]);
    var spur = !t.id ? "" : (ZynV5.padSpurFaehig(t.id) ? " · auf: " + ZynV5.PAD_SPUR[t.spur] : " · ganzer Titel");
    ZynV5.zeige(ZynV5.padTasteName(nr) + " = " + ZynV5.padName(t.id) + spur + "  ·  " + rest);
};
// Regler im Einstell-Griff: true = erledigt (der Regler tut dann nichts anderes)
ZynV5.padUmbelegen = function(regler, d) {
    var k, e = null;
    for (k in ZynV5.padEdit) { if (ZynV5.padEdit.hasOwnProperty(k)) { e = ZynV5.padEdit[k]; } }
    if (!e) { return !!ZynV5.padGriff; }               // PAD allein gehalten: Regler tun nichts (nichts verstellt sich aus Versehen)
    var t = ZynV5.padTeile(ZynV5.padBelegung[e.nr]);
    if (regler === 0) {
        var ids = ZynV5.PAD_LISTE.map(function(x) { return x[0]; });
        t.id = ids[(ids.indexOf(t.id) + (d > 0 ? 1 : -1) + ids.length) % ids.length];
    } else if (regler === 1) {
        if (!t.id || !ZynV5.padSpurFaehig(t.id)) { ZynV5.padEditZeigen(e.nr, "dieser Effekt geht immer aufs ganze Deck"); return true; }
        t.spur = (t.spur + (d > 0 ? 1 : -1) + 5) % 5;
    } else { return true; }
    ZynV5.padBelegung[e.nr] = ZynV5.padText(t.id, t.spur);
    e.geaendert = true;
    ZynV5.padEditZeigen(e.nr, "loslassen = gespeichert");
    ZynV5.padLeds();
    return true;
};
ZynV5.padAlleAus = function() {
    for (var k in ZynV5.padAktiv) {
        if (ZynV5.padAktiv.hasOwnProperty(k) && ZynV5.padAktiv[k].laeuft) { ZynV5.padStopp(ZynV5.padAktiv[k]); }
    }
    ZynV5.padAktiv = {};
    for (k in ZynV5.kombiPads) {                       // dieselben Effekte auf eigenen Hotkeys
        if (ZynV5.kombiPads.hasOwnProperty(k) && ZynV5.kombiPads[k].laeuft) { ZynV5.padStopp(ZynV5.kombiPads[k]); }
    }
    ZynV5.kombiPads = {};
    ZynV5.killAlleZurueck();
    ZynV5.PAD_PLAETZE.forEach(function(p) {
        var sl = "[EffectRack1_EffectUnit4_Effect" + p + "]";
        ZynV5.padSlotGen[sl] = ++ZynV5.padGen;
        ZynV5.setze(sl, "enabled", 0);
    });
};

// ---------------------------------------------------------------------------------------------
// ÜBERGANG (MIXER): vom laufenden Deck sauber zum anderen – so, wie man es von Hand macht:
//   1. das neue Deck startet auf der nächsten Eins, genau auf dem Schlag und im Tempo des laufenden (Quantisieren + Beat-Sync),
//      leise und ohne Bässe;
//   2. in der ersten Hälfte kommt es hoch (Überblender bzw. Lautstärke), Höhen und Mitten mischen sich;
//   3. in der Mitte werden die Bässe getauscht (über einen Schlag – nie zwei Bassläufe übereinander);
//   4. in der zweiten Hälfte geht das alte Deck weg und wird dabei mit dem Filter leicht ausgedünnt;
//   5. am Ende hält das alte Deck an, Lautstärke, Bass und Filter stehen wieder auf normal (bereit für den nächsten Titel).
// Länge: 8 Takte (MIXER halten + Regler drehen: 4 · 8 · 16 · 32). MIXER während des Übergangs = zurück zum alten Deck.
// ---------------------------------------------------------------------------------------------
ZynV5.UEB_TAKTE = [4, 8, 16, 32];
ZynV5.uebTakte = (ZynV5.cfg.uebergangTakte && ZynV5.UEB_TAKTE.indexOf(ZynV5.cfg.uebergangTakte) >= 0) ? ZynV5.cfg.uebergangTakte : 8;
ZynV5.ueb = null;
ZynV5.mixerGehalten = false;

ZynV5.mixerTaste = function(an) {
    if (an) { ZynV5.mixerGehalten = { gedreht: false, t: Date.now() }; return; }
    var g = ZynV5.mixerGehalten;
    ZynV5.mixerGehalten = false;
    if (g && g.benutzt) { return; }                    // MIXER war Teil einer eigenen Tasten-Kombination
    if (g && g.gedreht) { ZynV5.sage("U", String(ZynV5.uebTakte)); return; }
    if (ZynV5.ueb) { ZynV5.uebergangZurueck("MIXER"); } else { ZynV5.uebergangStart(); }
};
ZynV5.uebergangLaenge = function(d) {
    var i = ZynV5.UEB_TAKTE.indexOf(ZynV5.uebTakte);
    i = Math.max(0, Math.min(ZynV5.UEB_TAKTE.length - 1, (i < 0 ? 1 : i) + (d > 0 ? 1 : -1)));
    ZynV5.uebTakte = ZynV5.UEB_TAKTE[i];
    ZynV5.mixerGehalten.gedreht = true;
    ZynV5.zeige("Übergang: " + ZynV5.uebTakte + " Takte  ·  loslassen = gemerkt");
};
// Welches Deck ist gerade zu hören? (das, von dem der Übergang weggeht)
ZynV5.hoerbaresDeck = function() {
    var p1 = ZynV5.hole("[Channel1]", "play"), p2 = ZynV5.hole("[Channel2]", "play"), x = ZynV5.hole("[Master]", "crossfader");
    if (p1 && !p2) { return 1; }
    if (p2 && !p1) { return 2; }
    if (!p1 && !p2) { return 0; }
    if (x < -0.3) { return 1; }
    if (x > 0.3) { return 2; }
    return ZynV5.hole("[Channel1]", "volume") >= ZynV5.hole("[Channel2]", "volume") ? 1 : 2;
};
// Camelot-Nummer aus Mixxx' Tonart (1–12 Dur C…B, 13–24 Moll c…b) → passen die beiden zusammen?
ZynV5.CAMELOT = [8, 3, 10, 5, 12, 7, 2, 9, 4, 11, 6, 1];
ZynV5.camelot = function(k) {
    k = Math.round(k);
    if (k < 1 || k > 24) { return null; }
    var dur = k <= 12, ton = (k - 1) % 12;
    return { n: dur ? ZynV5.CAMELOT[ton] : ((ZynV5.CAMELOT[ton] + 8) % 12) + 1, b: dur };
};
ZynV5.tonartPasst = function(a, b) {
    var x = ZynV5.camelot(a), y = ZynV5.camelot(b);
    if (!x || !y) { return null; }
    var abst = Math.min((x.n - y.n + 12) % 12, (y.n - x.n + 12) % 12);
    return (x.b === y.b && abst <= 1) || (abst === 0);
};
ZynV5.camelotText = function(k) { var c = ZynV5.camelot(k); return c ? c.n + (c.b ? "B" : "A") : "?"; };

// Wie lange läuft Deck d noch? (ms bei jetzigem Tempo)
ZynV5.restMs = function(d) {
    var g = "[Channel" + d + "]", lang = ZynV5.hole(g, "duration"), soll = ZynV5.hole(g, "file_bpm"), ist = ZynV5.hole(g, "bpm");
    if (!lang) { return Infinity; }
    var tempo = soll > 0 && ist > 0 ? ist / soll : 1;
    return Math.max(0, lang * (1 - ZynV5.hole(g, "playposition")) / tempo * 1000);
};

// Wo im Takt ist Deck d gerade? → Schläge seit der letzten „Eins“ (0…takte*4) oder −1, wenn Mixxx kein Taktraster hat.
// Mixxx kennt nur Schläge, keine Takte: als Eins gilt der Schlag, der dem Anfang der Musik (Intro-Marke, von Mixxx beim
// Analysieren gesetzt) am nächsten liegt – so fangen gebaute Titel an.
ZynV5.taktLage = function(d, schlaege) {
    var g = "[Channel" + d + "]", H = ZynV5.hole, sr = H(g, "track_samplerate"), fb = H(g, "file_bpm");
    var vor = H(g, "beat_prev"), lang = H(g, "track_samples");
    if (!sr || !fb || !lang || vor < 0) { return -1; }
    var schlag = 60 / fb * sr * 2, intro = H(g, "intro_start_position");
    if (intro < 0) { intro = 0; }
    var eins = vor - Math.round((vor - intro) / schlag) * schlag;
    var n = (H(g, "playposition") * lang - eins) / schlag;
    return ((n % schlaege) + schlaege) % schlaege;
};
// Wie lange warten, bis das neue Deck so einsetzt, dass Takt auf Takt (bzw. Viertakter auf Viertakter) liegt? (ms)
ZynV5.UEB_START = ["sofort", "eins", "phrase"];
ZynV5.uebStart = ZynV5.UEB_START.indexOf(ZynV5.cfg.uebergangStart) >= 0 ? ZynV5.cfg.uebergangStart : "eins";
ZynV5.warteAufEins = function(von, zu) {
    if (ZynV5.uebStart === "sofort") { return 0; }
    var n = ZynV5.uebStart === "phrase" ? 16 : 4, a = ZynV5.taktLage(von, n), b = ZynV5.taktLage(zu, n);
    if (a < 0 || b < 0) { return 0; }
    var schlag = 60000 / (ZynV5.hole("[Channel" + von + "]", "bpm") || 120), w = ((b - a) % n + n) % n;
    if (w > n - 0.12) { w = 0; }                       // gerade eben vorbei: Quantisieren holt das auf
    return Math.round(w * schlag);
};

ZynV5.uebergangStart = function() {
    if (ZynV5.hole("[AutoDJ]", "enabled")) {           // Auto-DJ mischt selbst: er blendet jetzt sofort über (zwei Mischer
        ZynV5.setze("[AutoDJ]", "fade_now", 1);        // zugleich würden sich die Regler wegnehmen)
        ZynV5.zeige("⇄ Auto-DJ blendet jetzt zum nächsten Titel über  ·  ALT + PAD = Auto-DJ aus");
        return;
    }
    var von = ZynV5.hoerbaresDeck();
    if (!von) { ZynV5.zeige("Übergang: erst ein Deck starten (PLAY) – MIXER blendet dann zum anderen über"); return; }
    var zu = von === 1 ? 2 : 1, gv = "[Channel" + von + "]", gz = "[Channel" + zu + "]";
    if (!ZynV5.hole(gz, "track_loaded")) {
        ZynV5.zeige("Übergang: Deck " + ZynV5.deckName(zu) + " ist leer – erst einen Titel laden (" + (zu === 1 ? "◀" : "▶") + ")");
        return;
    }
    var bpm = ZynV5.hole(gv, "bpm") || 120, bpmZu = ZynV5.hole(gz, "file_bpm") || ZynV5.hole(gz, "bpm") || bpm;
    var x = ZynV5.hole("[Master]", "crossfader"), seite = von === 1 ? -1 : 1;
    // Endet der laufende Titel vorher? Dann so viele ganze Takte nehmen, wie noch da sind (mindestens einer)
    var takt = 4 * 60000 / Math.max(60, Math.min(200, bpm)), takte = ZynV5.uebTakte, rest = ZynV5.restMs(von);
    if (takte * takt > rest - 500) { takte = Math.max(1, Math.floor((rest - 500) / takt)); }
    var u = {
        von: von, zu: zu, t0: Date.now(), dauer: Math.round(takte * takt),
        qVon: ZynV5.hole(gv, "quantize"), qZu: ZynV5.hole(gz, "quantize"),
        // per Überblender, wenn er gerade auf der Seite des alten Decks steht – sonst über die Lautstärken
        xfader: x * seite > 0.5, x0: x, seite: seite,
        alt: { volZu: ZynV5.hole(gz, "volume") || 1, volVon: ZynV5.hole(gv, "volume") || 1,
               bassZu: ZynV5.hole("[EqualizerRack1_" + gz + "_Effect1]", "parameter1"), filterVon: ZynV5.hole("[QuickEffectRack1_" + gv + "]", "super1") },
        lief: !!ZynV5.hole(gz, "play"), getauscht: false
    };
    if (u.alt.bassZu <= 0.01) { u.alt.bassZu = 1; }
    ZynV5.ueb = u;
    ZynV5.led(ZynV5.N.MIXER, 4);
    var warte = u.lief ? 0 : ZynV5.warteAufEins(von, zu);
    if (warte > rest - 2500) { warte = 0; }            // der Titel endet gleich: nicht mehr warten
    if (warte > 40) {
        u.wartet = true;
        ZynV5.zeige("⇄ Übergang " + ZynV5.deckName(von) + " → " + ZynV5.deckName(zu) + " beginnt auf der nächsten " +
            (ZynV5.uebStart === "phrase" ? "Phrase" : "Eins") + (warte > 2200 ? " (" + Math.round(warte / 1000) + " s)" : "") + "  ·  MIXER = doch nicht");
        ZynV5.timer(warte, function() { if (ZynV5.ueb === u) { u.wartet = false; u.t0 = Date.now(); ZynV5.uebergangLos(u, bpm, bpmZu, takte); } }, true);
        return;
    }
    ZynV5.uebergangLos(u, bpm, bpmZu, takte);
};

ZynV5.uebergangLos = function(u, bpm, bpmZu, takte) {
    var von = u.von, zu = u.zu, gv = "[Channel" + von + "]", gz = "[Channel" + zu + "]";
    // 1. neues Deck vorbereiten: ohne Bass, leise (Überblender: steht ohnehin auf der anderen Seite), im Takt starten
    ZynV5.setze("[EqualizerRack1_" + gz + "_Effect1]", "parameter1", 0);
    if (!u.xfader) { ZynV5.setze(gz, "volume", 0); } else { ZynV5.setze(gz, "volume", u.alt.volZu); }
    if (!u.lief) {
        ZynV5.setze(gz, "quantize", 1);
        ZynV5.setze(gv, "quantize", 1);
        ZynV5.setze(gz, "play", 1);
    }
    ZynV5.timer(60, function() { if (ZynV5.ueb === u) { ZynV5.setze(gz, "beatsync", 1); } }, true);
    var hinweis = [];
    if (Math.abs(bpmZu - bpm) / bpm > 0.08) { hinweis.push("Tempo weit auseinander (" + Math.round(bpmZu) + " → " + Math.round(bpm) + " BPM)"); }
    var passt = ZynV5.tonartPasst(ZynV5.hole(gv, "key"), ZynV5.hole(gz, "key"));
    if (takte < ZynV5.uebTakte) { hinweis.push("Titel endet gleich – verkürzt"); }
    if (passt === false) { hinweis.push("Tonarten beißen sich (" + ZynV5.camelotText(ZynV5.hole(gv, "key")) + " → " + ZynV5.camelotText(ZynV5.hole(gz, "key")) + ")"); }
    ZynV5.zeige("⇄ Übergang " + ZynV5.deckName(von) + " → " + ZynV5.deckName(zu) + " · " + takte + (takte === 1 ? " Takt" : " Takte") +
        (hinweis.length ? "  ·  ⚠ " + hinweis.join(" · ") : "") + "  ·  MIXER = zurück");
    ZynV5.uebergangSchritt();
};

ZynV5.uebergangSchritt = function() {
    var u = ZynV5.ueb;
    if (!u) { return; }
    var gv = "[Channel" + u.von + "]", gz = "[Channel" + u.zu + "]";
    var p = Math.min(1, (Date.now() - u.t0) / u.dauer);
    // Neues Deck steht (Titel zu Ende oder angehalten)? Dann nicht in die Stille blenden: zurück zum alten
    if (!ZynV5.hole(gz, "play") && Date.now() - u.t0 > 400) { ZynV5.uebergangZurueck("steht"); return; }
    // Altes Deck steht schon? Den Rest in 1 ½ Sekunden zu Ende bringen, damit keine leise Lücke entsteht
    if (!ZynV5.hole(gv, "play") && !u.eilig && p < 1) {
        u.eilig = true;
        u.dauer = Math.min(u.dauer * (1 - p), 1500) / (1 - p);
        u.t0 = Date.now() - p * u.dauer;
    }
    var erste = Math.min(1, p * 2), zweite = Math.max(0, p * 2 - 1);
    // sanfte Kurve (Kosinus): kein Knick am Anfang und am Ende
    var weich = function(v) { return 0.5 - 0.5 * Math.cos(Math.PI * v); };
    if (u.xfader) {
        // Überblender: von der alten Seite über die Mitte zur neuen
        var ziel = -u.seite, pos = u.x0 + (0 - u.x0) * weich(erste) + (ziel - 0) * weich(zweite);
        ZynV5.setze("[Master]", "crossfader", pos);
    } else {
        ZynV5.setze(gz, "volume", u.alt.volZu * weich(erste));
        ZynV5.setze(gv, "volume", u.alt.volVon * (1 - weich(zweite)));
    }
    // Bässe in der Mitte tauschen – über einen Schlag
    var schlag = 60000 / Math.max(60, ZynV5.hole(gv, "bpm") || 120) / u.dauer;
    var b = Math.max(0, Math.min(1, (p - 0.5 + schlag / 2) / Math.max(0.001, schlag)));
    ZynV5.setze("[EqualizerRack1_" + gz + "_Effect1]", "parameter1", u.alt.bassZu * b);
    ZynV5.setze("[EqualizerRack1_" + gv + "_Effect1]", "parameter1", 1 - b);
    if (b >= 1 && !u.getauscht) { u.getauscht = true; ZynV5.zeige("⇄ Bässe getauscht – jetzt trägt Deck " + ZynV5.deckName(u.zu)); }
    // altes Deck in der zweiten Hälfte leicht ausdünnen (Filter nach oben)
    ZynV5.setze("[QuickEffectRack1_" + gv + "]", "super1", u.alt.filterVon + (Math.min(0.78, u.alt.filterVon + 0.28) - u.alt.filterVon) * weich(zweite));
    if (p >= 1) { ZynV5.uebergangEnde(); return; }
    ZynV5.timer(40, ZynV5.uebergangSchritt, true);
};

// Quantisieren hat der Übergang nur geborgt (Einstellung ☰ → ⚙ „Auf den Takt einrasten“ bleibt, wie sie war)
ZynV5.quantizeZurueck = function(u) {
    if (u.lief) { return; }
    ZynV5.setze("[Channel" + u.von + "]", "quantize", u.qVon ? 1 : 0);
    ZynV5.setze("[Channel" + u.zu + "]", "quantize", u.qZu ? 1 : 0);
};
ZynV5.uebergangEnde = function() {
    var u = ZynV5.ueb;
    if (!u) { return; }
    var gv = "[Channel" + u.von + "]", gz = "[Channel" + u.zu + "]";
    ZynV5.ueb = null;
    ZynV5.setze(gv, "play", 0);
    ZynV5.quantizeZurueck(u);
    // altes Deck für den nächsten Titel wieder normal (hört man nicht mehr: Überblender bzw. Lautstärke steht auf neu)
    ZynV5.timer(300, function() {
        ZynV5.setze("[EqualizerRack1_" + gv + "_Effect1]", "parameter1", 1);
        ZynV5.setze("[QuickEffectRack1_" + gv + "]", "super1", u.alt.filterVon);
        ZynV5.setze(gv, "volume", u.alt.volVon);
    }, true);
    ZynV5.setze("[EqualizerRack1_" + gz + "_Effect1]", "parameter1", u.alt.bassZu);
    if (!u.xfader) { ZynV5.setze(gz, "volume", u.alt.volZu); }
    ZynV5.led(ZynV5.N.MIXER, 1);
    ZynV5.zeige("✓ Übergang fertig – Deck " + ZynV5.deckName(u.zu) + " spielt  ·  nächsten Titel in Deck " + ZynV5.deckName(u.von) +
        " laden (" + (u.von === 1 ? "◀" : "▶") + "), dann wieder MIXER");
    ZynV5.playLed();
};

ZynV5.uebergangZurueck = function(warum) {
    var u = ZynV5.ueb;
    if (!u) { return; }
    var gv = "[Channel" + u.von + "]", gz = "[Channel" + u.zu + "]";
    ZynV5.ueb = null;
    if (u.wartet) {                        // hatte noch gar nicht begonnen: nichts verstellt
        ZynV5.led(ZynV5.N.MIXER, 1);
        if (warum !== "Panik") { ZynV5.zeige("↩ Übergang abgesagt – Deck " + ZynV5.deckName(u.von) + " spielt weiter"); }
        return;
    }
    if (u.xfader) { ZynV5.setze("[Master]", "crossfader", u.x0); } else { ZynV5.setze(gv, "volume", u.alt.volVon); }
    ZynV5.setze("[EqualizerRack1_" + gv + "_Effect1]", "parameter1", 1);
    ZynV5.setze("[QuickEffectRack1_" + gv + "]", "super1", u.alt.filterVon);
    if (!u.lief) { ZynV5.setze(gz, "play", 0); }
    ZynV5.quantizeZurueck(u);
    ZynV5.setze("[EqualizerRack1_" + gz + "_Effect1]", "parameter1", u.alt.bassZu);
    ZynV5.setze(gz, "volume", u.alt.volZu);
    ZynV5.led(ZynV5.N.MIXER, 1);
    if (warum === "steht") { ZynV5.zeige("↩ Übergang abgebrochen – Deck " + ZynV5.deckName(u.zu) + " steht" + (ZynV5.hole(gv, "play") ? ", Deck " + ZynV5.deckName(u.von) + " spielt weiter" : "")); }
    else if (warum !== "Panik") { ZynV5.zeige("↩ Übergang zurückgenommen – Deck " + ZynV5.deckName(u.von) + " spielt weiter"); }
};

ZynV5.vorhoeren = function() {
    if (!ZynV5.kh()) {
        ZynV5.zeige("CTRL halten + Regler drehen = Effekte  ·  Vorhören geht nur mit Kopfhörer am DDJ");
        return;
    }
    var a = ZynV5.hole("[Channel1]", "pfl"), b = ZynV5.hole("[Channel2]", "pfl");
    var neu = a ? 2 : (b ? 0 : 1);           // A → B → aus → A
    ZynV5.setze("[Channel1]", "pfl", neu === 1 ? 1 : 0);
    ZynV5.setze("[Channel2]", "pfl", neu === 2 ? 1 : 0);
    ZynV5.zeige("Vorhören im Kopfhörer: " + ["aus", "Deck A", "Deck B"][neu] + "  ·  CTRL halten = Effekte");
};

// ---------------------------------------------------------------------------------------------
// Regler
// ---------------------------------------------------------------------------------------------
ZynV5.drehen = function(g, k, d, min, max, schritt, name, mitte) {
    var alt = ZynV5.hole(g, k), v = Math.max(min, Math.min(max, alt + d * schritt));
    // Mitte (Filter aus, Überblenden Mitte) rastet ein: beim Überqueren kurz stehen bleiben
    if (mitte !== undefined && (alt - mitte) * (v - mitte) < 0) { v = mitte; }
    ZynV5.setze(g, k, v);
    var text;
    if (mitte !== undefined && Math.abs(v - mitte) < 1e-6) { text = "Mitte"; }
    else { text = ZynV5.pz((v - min) / (max - min)); }
    ZynV5.zeige(name + ": " + text);
    ZynV5.werteMelden();
    return v;
};

ZynV5.filterText = function(v) { return Math.abs(v - 0.5) < 1e-6 ? "aus" : (v < 0.5 ? "dumpf (Tiefpass) " : "dünn (Hochpass) ") + Math.round(Math.abs(v - 0.5) * 200) + " %"; };

ZynV5.regler = function(channel, control, value, status, group) {
    try { ZynV5._regler(control, value - 64); } catch (e) { try { print("ZynV5 Regler: " + e); } catch (e2) { } }
};

ZynV5._regler = function(control, d) {
    var i = control - 1;
    if (!d || i < 0 || i > 3) { return; }
    if (ZynV5.fx && !ZynV5.fxBenutzt) { ZynV5.fxBenutzt = true; ZynV5.ebeneMelden(); }
    if (ZynV5.gedrueckt[i]) { ZynV5.gedrueckt[i].gedreht = true; ZynV5.umbelegen(i, d); return; }
    if (ZynV5.padUmbelegen(i, d)) { return; }
    if (ZynV5.mixerGehalten) { ZynV5.uebergangLaenge(d); return; }
    var k = ZynV5.aktuell(i);
    if (k) { k.dreh(d); }
};

// ---------------------------------------------------------------------------------------------
// Befehle von außen (DJ-Helfer, DJ-Menü, Handy-Bibliothek)
// ---------------------------------------------------------------------------------------------
// ---------------------------------------------------------------------------------------------
// Eigene Tasten-Kombinationen (Zentrale → Tasten oder ☰ → Hotkeys). Der DJ-Helfer erkennt sie und schickt
// CC 119 (an) / 120 (aus) / 122+123 (Regler) mit der Nummer der Aktion – Liste: dj/kombis.py (KATALOG["dj"]).
// ---------------------------------------------------------------------------------------------
ZynV5.KOMBI_IDS = (ZynV5.cfg.kombiIds && ZynV5.cfg.kombiIds.length) ? ZynV5.cfg.kombiIds : [];
ZynV5.kombiDrehId = null;

ZynV5.kombiBenutzt = function(note) {
    if (note === ZynV5.N.MIXER && ZynV5.mixerGehalten) { ZynV5.mixerGehalten.benutzt = true; }
    if (note === ZynV5.N.CTRL) { ZynV5.fxBenutzt = true; }
};

ZynV5.stemUm = function(dk, s) {
    if (!ZynV5.hatStems(dk)) { ZynV5.zeige("Deck " + ZynV5.deckName(dk) + ": kein Stem-Titel – Spuren gibt es nur bei Stem-Titeln"); return; }
    var v = ZynV5.umschalten(ZynV5.stemGruppe(dk, s), "mute");
    ZynV5.zeige(ZynV5.deckName(dk) + ": " + ZynV5.STEM_NAME[s - 1] + (v ? " stumm" : " an"));
    ZynV5.fLeds();
};

ZynV5.kombi = function(id, an) {
    if (!id) { return; }
    var g, v, d;
    if (id.indexOf("pad:") === 0) {                   // Pad-Effekt: solange gehalten
        var pid = id.substring(4);
        if (an) {
            if (ZynV5.kombiPads[pid]) { return; }
            var e = { nr: -1, id: pid, decks: ZynV5.padDecks(), gedreht: false };
            ZynV5.kombiPads[pid] = e;
            ZynV5.padStart(e);
            ZynV5.zeige("◉ " + ZynV5.padName(pid) + " auf Deck " + e.decks.map(ZynV5.deckName).join(" + "));
        } else if (ZynV5.kombiPads[pid]) {
            var los = ZynV5.kombiPads[pid];
            delete ZynV5.kombiPads[pid];
            if (los.laeuft) { ZynV5.padStopp(los); }
        }
        return;
    }
    if (!an) { return; }
    d = id.charAt(id.length - 1) === "B" ? 2 : 1;
    g = "[Channel" + d + "]";
    switch (id) {
    case "playA": case "playB":
        if (!ZynV5.hole(g, "track_loaded")) { ZynV5.zeige("Deck " + ZynV5.deckName(d) + " ist leer"); return; }
        v = ZynV5.umschalten(g, "play");
        ZynV5.zeige((v ? "▶ " : "❚❚ ") + "Deck " + ZynV5.deckName(d));
        return;
    case "cueA": case "cueB": ZynV5.setze(g, "start_stop", 1); ZynV5.zeige("Deck " + ZynV5.deckName(d) + " an den Anfang"); return;
    case "tonA": case "tonB": ZynV5.tonHandpan(d); return;
    case "naechster": ZynV5.sage("O", "naechster"); return;
    case "syncA": case "syncB": ZynV5.setze(g, "beatsync", 1); ZynV5.zeige("Sync: Deck " + ZynV5.deckName(d) + " im Takt"); return;
    case "tap":
        ZynV5.tempoTippen(""); return;
    case "ladenA": ZynV5.ladenIn(1); return;
    case "ladenB": ZynV5.ladenIn(2); return;
    case "laden": ZynV5.laden(); return;
    case "hoch": ZynV5.setze("[Library]", "MoveUp", 1); return;
    case "runter": ZynV5.setze("[Library]", "MoveDown", 1); return;
    case "hoch10": ZynV5.setze("[Library]", "MoveVertical", -10); return;
    case "runter10": ZynV5.setze("[Library]", "MoveVertical", 10); return;
    case "sterne_plus": case "sterne_minus":
        g = "[Channel" + ZynV5.vorne() + "]";
        if (!ZynV5.hole(g, "track_loaded")) { ZynV5.zeige("Erst einen Titel laden"); return; }
        ZynV5.setze(g, id === "sterne_plus" ? "stars_up" : "stars_down", 1);
        ZynV5.zeige((id === "sterne_plus" ? "★ +1" : "★ −1") + " für Deck " + ZynV5.deckName(ZynV5.vorne()));
        return;
    case "liste": ZynV5.ansichtWechseln(); return;
    case "ordner": ZynV5.sage("O", ""); return;
    case "uebergang": if (ZynV5.ueb) { ZynV5.uebergangZurueck("Hotkey"); } else { ZynV5.uebergangStart(); } return;
    case "autodj": v = ZynV5.umschalten("[AutoDJ]", "enabled"); ZynV5.zeige(v ? "Auto-DJ an" : "Auto-DJ aus"); return;
    case "vorhoeren": ZynV5.vorhoeren(); return;
    case "bassA": ZynV5.bassWeg(1); return;
    case "bassB": ZynV5.bassWeg(2); return;
    case "loop4": case "loop8": case "loop16":
        g = "[Channel" + ZynV5.vorne() + "]";
        if (!ZynV5.hole(g, "play")) { ZynV5.zeige("Loops gehen auf das laufende Deck – gerade läuft keins"); return; }
        ZynV5.setze(g, "beatloop_" + id.substring(4) + "_toggle", 1);
        ZynV5.zeige("Loop " + id.substring(4) + " Schläge auf Deck " + ZynV5.deckName(ZynV5.vorne()));
        ZynV5.fLeds();
        return;
    case "loop_aus":
        g = "[Channel" + ZynV5.vorne() + "]";
        if (ZynV5.hole(g, "loop_enabled")) { ZynV5.setze(g, "reloop_toggle", 1); }
        ZynV5.zeige("Loop aus");
        ZynV5.fLeds();
        return;
    case "echo": ZynV5.fxFest(0, 0); return;
    case "hall": ZynV5.fxFest(1, 1); return;
    case "padseite": ZynV5.padSeiteWeiter(); return;
    case "ebene_vor": ZynV5.ebeneWechseln(1); return;
    case "ebene_zurueck": ZynV5.ebeneWechseln(-1); return;
    case "handpan": ZynV5.auxUm("main_mix", "Handpan im Mix"); return;
    case "durchsage": ZynV5.auxUm("talkover", "Durchsage (Talkover)"); return;
    case "aufnahme":
        // kommt vom DJ-Helfer erst nach 5 s ADMIN + REC halten (oder 5 s am eigenen Hotkey)
        ZynV5.setze("[Recording]", "toggle_recording", 1);
        ZynV5.timer(300, function() {
            ZynV5.zeige(ZynV5.hole("[Recording]", "status") ? "● Aufnahme läuft (ADMIN + REC 5 s halten = Ende)" : "■ Aufnahme beendet – gespeichert unter DJ-Sets");
        }, true);
        return;
    case "panik": ZynV5.panik(); ZynV5.zeige("Panik: Effekte, Filter und Loops aus · alle Spuren wieder an"); return;
    case "normal": ZynV5.allesNormal(); ZynV5.zeige("↺ Alles auf normal"); return;
    }
    if (id.indexOf("stem") === 0) { ZynV5.stemUm(id.charAt(4) === "B" ? 2 : 1, parseInt(id.charAt(5), 10)); }
};

ZynV5.kombiDrehen = function(id, d) {
    if (!id || !d) { return; }
    var dk = id.charAt(id.length - 1) === "B" ? 2 : 1, g = "[Channel" + dk + "]";
    switch (id) {
    case "d_lautA": case "d_lautB": ZynV5.drehen(g, "volume", d, 0, 1, 0.02, "Lautstärke Deck " + ZynV5.deckName(dk)); return;
    case "d_filterA": case "d_filterB":
        ZynV5.drehen("[QuickEffectRack1_" + g + "]", "super1", d, 0, 1, 0.02, "Filter Deck " + ZynV5.deckName(dk), 0.5); return;
    case "d_tempoA": case "d_tempoB": ZynV5.drehen(g, "rate", d * ZynV5.schneller(g), -1, 1, 0.005, "Tempo Deck " + ZynV5.deckName(dk), 0); return;
    case "d_tonA": case "d_tonB": ZynV5.tonSetzen(dk, ZynV5.tonVersatz(dk) + (d > 0 ? 1 : -1)); return;
    case "d_ueber": ZynV5.drehen("[Master]", "crossfader", d, -1, 1, 0.04, "Überblenden", 0); return;
    case "d_summe": ZynV5.pegelDrehen("[Master]", "gain", d, 5, 0.05, "Gesamtlautstärke", ZynV5.normalGain()); return;
    case "d_kopf": ZynV5.pegelDrehen("[Master]", "headGain", d, 5, 0.05, "Kopfhörer", 1); return;
    case "d_liste": ZynV5.setze("[Library]", "MoveVertical", d); return;
    case "d_echo": ZynV5.fxStaerke(0, d); return;
    case "d_hall": ZynV5.fxStaerke(1, d); return;
    }
};

ZynV5.befehl = function(channel, control, value, status, group) {
    try { ZynV5._befehl(control, value); } catch (e) { try { print("ZynV5 Befehl: " + e); } catch (e2) { } }
};

ZynV5._befehl = function(control, value) {
    if (control === 119 || control === 120) { ZynV5.kombi(ZynV5.KOMBI_IDS[value], control === 119); return; }
    if (control === 121) { ZynV5.kombiBenutzt(value); return; }
    if (control === 122) { ZynV5.kombiDrehId = ZynV5.KOMBI_IDS[value]; return; }
    if (control === 123) { ZynV5.kombiDrehen(ZynV5.kombiDrehId, value - 64); return; }
    if (control === 110) { ZynV5.extMsb = value; return; }
    if (control === 111) {
        var bpm = ((ZynV5.extMsb << 7) | value) / 10;
        if (bpm < 30 || bpm > 300) { return; }
        ZynV5.setze("[InternalClock]", "bpm", bpm);
        if (ZynV5.hole("[InternalClock]", "sync_leader") !== 2) { ZynV5.setze("[InternalClock]", "sync_leader", 2); }
        if (Math.abs(bpm - ZynV5.extBpm) >= 0.5) { ZynV5.zeige("Takt von außen: " + bpm.toFixed(1) + " BPM · SYNC-Decks folgen"); }
        ZynV5.extBpm = bpm;
        return;
    }
    if (control === 124) {                 // DJ-Menü → ⚙ Einstellungen: wirkt sofort, ohne Neustart
        if (value <= 3) {
            var was = value <= 1 ? "keylock" : "quantize", an = value % 2;
            ZynV5.setze("[Channel1]", was, an); ZynV5.setze("[Channel2]", was, an);
            ZynV5.zeige((was === "keylock" ? "Tonhöhe halten (Keylock)" : "Auf den Takt einrasten (Quantize)") + (an ? ": an" : ": aus"));
        } else if (value === 8 || value === 9) {          // Lautstärke angleichen (ReplayGain) aus/an
            ZynV5.setze("[ReplayGain]", "ReplayGainEnabled", value - 8);
            ZynV5.zeige("Lautstärke angleichen: " + (value === 9 ? "an" : "aus"));
        } else if (value >= 16 && value <= 40) {          // Zielpegel: ReplayGain-Anhebung in dB = Wert − 28
            var db = value - 28;
            ZynV5.setze("[ReplayGain]", "ReplayGainBoost", Math.pow(10, db / 20));
            ZynV5.zeige("Zielpegel: " + (db >= 0 ? "+" : "") + db + " dB (" + (db - 18) + " LUFS)");
        } else if (value >= 10 && value <= 12) {          // Übergang beginnt sofort / auf der Eins / auf der Phrase
            ZynV5.uebStart = ZynV5.UEB_START[value - 10];
            ZynV5.zeige("Übergang beginnt " + ["sofort", "auf der nächsten Eins", "auf der nächsten Phrase (4 Takte)"][value - 10]);
        } else if (value - 4 < ZynV5.UEB_TAKTE.length) {
            ZynV5.uebTakte = ZynV5.UEB_TAKTE[value - 4];
            ZynV5.zeige("Übergang auf MIXER: " + ZynV5.uebTakte + " Takte");
        }
        return;
    }
    if (control === 118) {                 // DJ-Menü: Ansicht Pult (1) oder Liste (0) – sofort, ohne Neustart
        ZynV5.setze("[Skin]", "zs_pult", value ? 1 : 0);
        ZynV5.setze("[Skin]", "show_maximized_library", 0);
        return;
    }
    if (control === 125) {                 // DJ-Menü: Spur des Pads (0 = ganzer Titel, 1–4 Drums, Bass, Melodie, Gesang)
        var tz = ZynV5.padTeile(ZynV5.padBelegung[ZynV5.padZiel]);
        ZynV5.padBelegung[ZynV5.padZiel] = ZynV5.padText(tz.id, value >= 1 && value <= 4 ? value : 0);
        ZynV5.fLeds(); ZynV5.ebeneMelden();
        return;
    }
    if (control === 116) { ZynV5.padZiel = Math.max(0, Math.min(ZynV5.padBelegung.length - 1, value)); return; }
    if (control === 117) {
        if (value < ZynV5.PAD_LISTE.length) {
            ZynV5.padBelegung[ZynV5.padZiel] = ZynV5.padText(ZynV5.PAD_LISTE[value][0], ZynV5.padTeile(ZynV5.padBelegung[ZynV5.padZiel]).spur);
            ZynV5.fLeds(); ZynV5.ebeneMelden();
        }
        return;
    }
    if (control === 112) {
        // Rückmeldung „F|<Bereich>“, sobald der Bereich wirklich die Tastatur hat – erst dann tippt bibliothek.py
        // (Änderungen meldet die Verbindung in init; hatte er sie schon, melden wir es hier)
        ZynV5.listeKurz();
        if (ZynV5.hole("[Library]", "focused_widget") === value) { ZynV5.sage("F", value); }
        ZynV5.setze("[Library]", "focused_widget", value);
        return;
    }
    if (control === 114) {
        var gp = "[Channel" + (value === 2 ? 2 : 1) + "]";
        if (ZynV5.hole(gp, "track_loaded")) { ZynV5.setze(gp, "play", ZynV5.hole(gp, "play") ? 0 : 1); }
        return;
    }
    if (control === 115) {
        if (value === 2) { ZynV5.allesNormal(); ZynV5.zeige("↺ Alles auf normal: Lautstärken, Filter, Spuren, Effekte"); }
        else if (value === 3) {            // DJ-Pult wird beendet: alles anhalten – sonst fragt Mixxx nach und bleibt offen
            if (ZynV5.ueb) { ZynV5.uebergangZurueck("Panik"); }
            ZynV5.setze("[AutoDJ]", "enabled", 0);
            ZynV5.setze("[Channel1]", "play", 0); ZynV5.setze("[Channel2]", "play", 0);
        }
        else { ZynV5.panik(); ZynV5.zeige("Panik: Effekte, Filter und Loops aus · alle Spuren wieder an"); }
        return;
    }
    if (control === 113) {
        // 1/2 = Deck A/B (Handy) · 11/12/13 = Deck A/B/freies Deck aus 📁 Ordner: nie in ein Deck, das gerade spielt
        var sicher = value >= 11, deck = value === 13 ? ZynV5.freiesDeck() : ((value % 10) === 2 ? 2 : 1);
        if (sicher && (!deck || ZynV5.hole("[Channel" + deck + "]", "play"))) {
            ZynV5.zeige(deck ? "Deck " + ZynV5.deckName(deck) + " spielt gerade – nicht geladen. Der Titel steht oben in der Liste: "
                + (deck === 1 ? "◀" : "▶") + " zweimal = trotzdem" : "Beide Decks spielen – erst eins stoppen, dann laden");
            ZynV5.setze("[Library]", "focused_widget", 3);
            ZynV5.setze("[Library]", "MoveDown", 1);
            ZynV5.setze("[Library]", "MoveVertical", -10000);
            return;
        }
        ZynV5.setze("[Library]", "focused_widget", 3);
        ZynV5.setze("[Library]", "MoveDown", 1);
        ZynV5.setze("[Library]", "MoveVertical", -10000);
        ZynV5.timer(80, function() {
            ZynV5.setze("[Channel" + deck + "]", "LoadSelectedTrack", 1);
            ZynV5.timer(350, ZynV5.decksMelden, true);         // Rückmeldung fürs Menü: liegt wirklich der richtige Titel im Deck?
            ZynV5.timer(700, ZynV5.decksMelden, true);
            ZynV5.zeige((sicher ? "Aus dem Menü → Deck " : "Vom Handy → Deck ") + ZynV5.deckName(deck));
            if (ZynV5.pultZurueck) { ZynV5.timer(800, function() { ZynV5.pultPruefen(true); }, true); }
        }, true);
    }
};

ZynV5.playLed = function() {
    ZynV5.led(ZynV5.N.PLAY, ZynV5.hole("[Channel1]", "play") ? 4 : (ZynV5.hole("[Channel2]", "play") ? 2 : 1));
};
