// Test für das Mixxx-Mapping der Zynthian-Tasten (ohne Mixxx): node tests/mapping_test.js [schritte]
// Ein nachgebautes „engine“ mit allen Reglern, die das Mapping benutzen darf. Prüft:
//  - keine Skriptfehler (Mixxx zeigt sonst ein Fehlerfenster und die Tasten sind tot)
//  - nur bekannte Mixxx-Regler werden angefasst (Tippfehler = stiller Ausfall)
//  - Zufalls-Bedienung: Werte bleiben in ihren Grenzen
//  - Szenarien: Effekte mit CTRL, Ton-Wächter, STOP/Zurücksetzen, ohne DDJ Überblenden
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const BEKANNT = [
    /^\[Master\],(gain|headGain|balance|crossfader|num_decks)$/, /^\[Main\],peak_indicator$/,
    /^\[Channel[12]\],(play|pfl|volume|mute|pregain|orientation|track_loaded|LoadSelectedTrack|stem_count|loop_enabled|beatloop_size|beatloop_(4|8|16)_toggle|reloop_toggle|beatsync|beatsync_tempo|bpm_tap|bpm|sync_enabled|beat_active|stars_up|stars_down|start_stop|rate|jog|duration|playposition|file_bpm|CloneFromDeck|eject)$/,
    /^\[Channel[34]\],(play|beat_active|volume|orientation|bpm)$/,
    /^\[Channel[12]\],(quantize|keylock|key)$/,
    /^\[Channel[12]_Stem[1-4]\],(mute|volume)$/,
    /^\[QuickEffectRack1_\[Channel[12]\]\],super1$/,
    /^\[EqualizerRack1_\[Channel[12]\]_Effect1\],(parameter[123]|button_parameter[123])$/,
    /^\[Channel[12]\],(beatlooproll_(0\.03125|0\.0625|0\.125|0\.25|0\.5|1|2|4)_activate|reverseroll)$/,
    /^\[EffectRack1_EffectUnit4\],(enabled|mix|mix_mode|group_\[Channel[12](_Stem[1-4])?\]_enable)$/,
    /^\[EffectRack1_EffectUnit4_Effect[23]\],(loaded_effect|enabled|parameter[1-5]|button_parameter[12])$/,
    /^\[QuickEffectRack1_\[Channel[12]_Stem[1-4]\]\],super1$/, /^\[Channel[12]\],beat_distance$/,
    /^\[EffectRack1_EffectUnit[1-3]\],(enabled|mix|super1|focused_effect|group_\[(Channel[12]|Master|Auxiliary1)\]_enable)$/,
    /^\[EffectRack1_EffectUnit[1-3]_Effect1\],(effect_selector|loaded_effect|enabled|loaded)$/,
    /^\[Sampler[1-4]\],(play|play_indicator|track_loaded|cue_gotoandstop|cue_gotoandplay)$/,
    /^\[Auxiliary1\],(talkover|main_mix|master|pregain|input_configured)$/,
    /^\[Library\],(MoveVertical|MoveUp|MoveDown|MoveFocusForward|MoveFocusBackward|focused_widget)$/,
    /^\[Recording\],(status|toggle_recording)$/,
    /^\[ReplayGain\],(ReplayGainEnabled|ReplayGainBoost)$/,
    /^\[AutoDJ\],enabled$/, /^\[Skin\],(show_maximized_library|zs_pult)$/, /^\[InternalClock\],(bpm|sync_leader)$/,
];
const START = {
    "[Master],gain": 1, "[Master],headGain": 1, "[Master],num_decks": 2, "[Master],crossfader": 0,
    "[Channel1],volume": 1, "[Channel2],volume": 1, "[Channel1],orientation": 1, "[Channel2],orientation": 1,
    "[Channel1],pregain": 1, "[Channel2],pregain": 1,
    "[QuickEffectRack1_[Channel1]],super1": 0.5, "[QuickEffectRack1_[Channel2]],super1": 0.5,
    "[EffectRack1_EffectUnit1],mix": 1, "[EffectRack1_EffectUnit2],mix": 1, "[EffectRack1_EffectUnit3],mix": 1,
    "[Auxiliary1],input_configured": 1, "[Auxiliary1],pregain": 1, "[Skin],zs_pult": 1,
};
for (const d of [1, 2]) { for (const k of [1, 2, 3]) { START["[EqualizerRack1_[Channel" + d + "]_Effect1],parameter" + k] = 1; } }
const GRENZEN = {
    "[Master],gain": [0, 5], "[Master],headGain": [0, 5], "[Master],crossfader": [-1, 1],
    "[QuickEffectRack1_[Channel1]],super1": [0, 1], "[QuickEffectRack1_[Channel2]],super1": [0, 1],
    "[EffectRack1_EffectUnit1],mix": [0, 1], "[EffectRack1_EffectUnit2],mix": [0, 1], "[EffectRack1_EffectUnit3],mix": [0, 1],
    "[Auxiliary1],pregain": [0, 4], "[Channel1],rate": [-1, 1], "[Channel2],rate": [-1, 1],
    "[EqualizerRack1_[Channel1]_Effect1],parameter1": [0, 4], "[EqualizerRack1_[Channel2]_Effect1],parameter3": [0, 4],
};

const BENUTZT = new Set();
function neueWelt(cfg, fxReihe) {
    if (cfg && cfg.handpanFx === undefined) { cfg = Object.assign({ handpanFx: true }, cfg); }   // ohne Angabe: Handpan-Eingang an (alle vier Ebenen)
    const werte = Object.assign({}, START), fehler = [], texte = [], unbekannt = new Set(), timer = [];
    let jetzt = 1000000, tid = 0;
    const pruefe = (g, k) => { const s = g + "," + k; BENUTZT.add(s); if (!BEKANNT.some(r => r.test(s))) { unbekannt.add(s); } return s; };
    const engine = {
        getValue: (g, k) => { const s = pruefe(g, k); return werte[s] || 0; },
        setValue: (g, k, v) => {
            const s = pruefe(g, k);
            if (typeof v !== "number" || !isFinite(v)) { fehler.push("kein Zahlenwert für " + s + ": " + v); }
            // ein paar Mixxx-Eigenheiten nachbauen
            if (k === "LoadSelectedTrack" && v) { werte[g + ",track_loaded"] = 1; return; }
            if (/beatloop_\d+_toggle/.test(k)) { werte[g + ",loop_enabled"] = werte[g + ",loop_enabled"] ? 0 : 1; werte[g + ",beatloop_size"] = +k.match(/\d+/)[0]; return; }
            if (k === "reloop_toggle") { werte[g + ",loop_enabled"] = 0; return; }
            if (k === "loaded_effect") { werte[g + ",loaded"] = 1; }
            if (k === "toggle_recording") { werte["[Recording],status"] = werte["[Recording],status"] ? 0 : 2; return; }
            werte[s] = v;
        },
        makeConnection: (g, k, fn) => { pruefe(g, k); return { trigger: () => fn(werte[g + "," + k] || 0, g, k), disconnect: () => {} }; },
        beginTimer: (ms, fn, einmal) => { tid++; timer.push({ id: tid, ms, fn, einmal, faellig: jetzt + ms }); return tid; },
        stopTimer: (id) => { const i = timer.findIndex(t => t.id === id); if (i >= 0) { timer.splice(i, 1); } },
        brake() {}, spinback() {},
    };
    const midi = {
        sendShortMsg() {},
        sendSysexMsg: (d) => {
            const roh = d.slice(2, -1); let s = "";
            for (let i = 0; i + 1 < roh.length; i += 2) { s += String.fromCharCode((roh[i] << 7) | roh[i + 1]); }
            texte.push(s);
        },
    };
    const ctx = { engine, midi, print: (s) => fehler.push("print: " + s), Date: { now: () => jetzt }, Math, ZynV5Config: cfg,
                  ZynSimpleWiederauf: null, ZynSimpleFxReihe: fxReihe };
    vm.createContext(ctx);
    vm.runInContext(fs.readFileSync(path.join(__dirname, "..", "dj", "mixxx", "Zynthian-V5-ZynSimple.js"), "utf8") + "\nthis.ZynV5 = ZynV5;", ctx);
    const Z = ctx.ZynV5;
    const welt = {
        Z, werte, fehler, texte, unbekannt,
        zeit(ms) {
            const ende = jetzt + ms;
            for (;;) {
                timer.sort((a, b) => a.faellig - b.faellig);
                const t = timer[0];
                if (!t || t.faellig > ende) { break; }
                jetzt = t.faellig;
                if (t.einmal) { timer.shift(); } else { t.faellig += t.ms; }
                try { t.fn(); } catch (e) { fehler.push("Timer: " + e.stack); }
            }
            jetzt = ende;
        },
        taste(nr, an) { try { Z.taste(0, nr, an ? 127 : 0, an ? 0x90 : 0x80, "[Master]"); } catch (e) { fehler.push("taste: " + e.stack); } },
        tippe(nr) { welt.taste(nr, true); welt.zeit(30); welt.taste(nr, false); welt.zeit(30); },
        ebene() { welt.taste(5, true); welt.tippe(2); welt.taste(5, false); },   // ALT + MIXER = Ebene weiter (MIXER allein = Übergang)
        dreh(nr, d) { try { Z.regler(0, nr, 64 + d, 0xB0, "[Master]"); } catch (e) { fehler.push("regler: " + e.stack); } },
        befehl(cc, v) { try { Z.befehl(0, cc, v, 0xB0, "[Master]"); } catch (e) { fehler.push("befehl: " + e.stack); } },
        letzte(art) { for (let i = texte.length - 1; i >= 0; i--) { if (texte[i].startsWith(art + "|")) { return texte[i].slice(2); } } return null; },
    };
    try { Z.init("t", false); } catch (e) { fehler.push("init: " + e.stack); }
    welt.zeit(2000);
    return welt;
}

let probleme = 0;
function soll(bed, text) { if (!bed) { probleme++; console.log("✗ " + text); } else { console.log("✓ " + text); } }
const N = { MENU: 1, MIXER: 2, CTRL: 3, ZS3: 4, ALT: 5, TEMPO: 6, PAD: 7, F1: 8, REC: 9, STOP: 10, PLAY: 11, F2: 12,
    BACK: 13, UP: 14, SEL: 15, F3: 16, LEFT: 17, DOWN: 18, RIGHT: 19, F4: 20, DREH1: 21, DREH2: 22, DREH3: 23, DREH4: 24 };

// ---- 1. Ohne DDJ, ohne Kopfhörer: CTRL halten = Effekte
{
    const w = neueWelt({ ddj: false, kopfhoerer: false, lautstaerke: 100 }, true);
    soll(w.letzte("B").startsWith("MISCHEN"), "Start: Ebene Mischen");
    soll(w.letzte("B").includes("Überblenden"), "ohne DDJ: R2 = Überblenden");
    w.taste(N.CTRL, true); w.zeit(50);
    soll(w.letzte("B").startsWith("EFFEKTE"), "CTRL gehalten: Leiste zeigt EFFEKTE");
    for (let i = 0; i < 10; i++) { w.dreh(1, 1); }
    soll(w.werte["[EffectRack1_EffectUnit1],enabled"] === 1, "Stärke aufdrehen schaltet Effekt 1 an");
    for (let i = 0; i < 25; i++) { w.dreh(2, 1); w.zeit(20); }       // schnell durchdrehen
    const vorher = w.texte.length;
    w.zeit(500);
    const geladen = w.texte.slice(vorher).filter(t => t.startsWith("T|Effekt 1:") && !t.endsWith("…"));
    soll(geladen.length === 1, "schnelles Durchdrehen lädt genau EINEN Effekt (" + geladen.join(", ") + ")");
    soll(w.Z.fxWahl[0] === (0 + 25) % 8, "richtiger Effekt nach 25 Schritten: " + w.Z.fxName(0));
    w.taste(N.CTRL, false); w.zeit(50);
    soll(w.letzte("B").startsWith("MISCHEN"), "CTRL los: zurück zu Mischen");
    soll(!w.letzte("T").includes("Vorhören A"), "nach Effekt-Benutzung kein Vorhören-Umschalten");
    w.tippe(N.CTRL);
    soll(w.letzte("T").includes("CTRL halten"), "CTRL kurz ohne Kopfhörer: erklärt, wie Effekte gehen");
    for (let i = 0; i < 30; i++) { w.dreh(1, 1); w.dreh(1, -1); }
    for (let i = 0; i < 20; i++) { w.dreh(2, 3); }
    soll(w.werte["[Master],crossfader"] > 0.9, "R2 dreht den Crossfader");
    w.taste(N.DREH2, true); w.taste(N.DREH2, false);
    soll(w.werte["[Master],crossfader"] === 0, "R2 drücken: Crossfader Mitte");
    for (let i = 0; i < 30; i++) { w.dreh(2, -2); }
    w.werte["[Channel1],track_loaded"] = 1; w.werte["[Channel2],track_loaded"] = 1;
    w.werte["[Channel2],play"] = 1;
    w.zeit(1200);
    soll((w.letzte("W") || "").includes("Deck B ist weggeblendet"), "Ton-Wächter: Deck B weggeblendet");
    w.tippe(N.STOP); w.befehl(115, 2); w.zeit(1200);
    soll(w.letzte("W") === "", "„Alles auf normal“: Warnung weg");
    if (w.fehler.length) { console.log(w.fehler.join("\n")); }
    soll(!w.fehler.length, "keine Skriptfehler (Szenario 1)");
}

// ---- 2. Stems alle stumm → Warnung → STOP behebt
{
    const w = neueWelt({ ddj: true, kopfhoerer: true }, true);
    w.werte["[Channel1],stem_count"] = 4; w.werte["[Channel1],track_loaded"] = 1; w.werte["[Channel1],play"] = 1;
    w.ebene();                                  // Spuren schalten jetzt in der Ebene DECK A (Mischen = Pad-Effekte)
    [N.F1, N.F2, N.F3, N.F4].forEach(f => w.tippe(f));
    w.zeit(1100);
    soll((w.letzte("W") || "").includes("alle Spuren stumm"), "Ton-Wächter: alle Spuren stumm");
    w.tippe(N.STOP); w.zeit(1100);
    soll(w.letzte("W") === "" && !w.werte["[Channel1_Stem1],mute"], "STOP: Spuren wieder an, Warnung weg");
    w.ebene(); w.ebene(); w.ebene();   // zurück zu Mischen
    for (let i = 0; i < 60; i++) { w.dreh(3, -1); }
    w.zeit(1100);
    soll((w.letzte("W") || "").includes("Filter ganz zu"), "Ton-Wächter: Filter ganz zu");
    w.tippe(N.CTRL);
    soll(w.werte["[Channel1],pfl"] === 1, "mit Kopfhörer: CTRL kurz = Vorhören A");
    w.ebene();
    soll(w.letzte("B").startsWith("DECK A"), "mit DDJ: MIXER → Deck A (Höhen, Mitten, Tiefen)");
    soll(w.letzte("B").includes("Bass A (Spur)") && w.letzte("B").includes("Gesang A (Spur)"), "Deck A mit Stem-Titel: Regler = Spuren Bass, Melodie, Gesang");
    w.ebene();
    soll(w.letzte("B").startsWith("DECK B"), "MIXER: Deck B");
    w.ebene();
    soll(w.letzte("B").startsWith("HANDPAN"), "MIXER: Handpan-Ebene");
    w.ebene();
    soll(w.letzte("B").startsWith("MISCHEN"), "MIXER nochmal: zurück zu Mischen");
    w.werte["[Channel2],track_loaded"] = 1; w.werte["[Channel2],play"] = 1;
    const vorher = w.werte["[Channel1],track_loaded"];
    w.tippe(N.SEL);
    soll(w.letzte("T").includes("Beide Decks spielen"), "SEL bei zwei laufenden Decks lädt nichts (keine Musik weg)");
    soll(!w.fehler.length, "keine Skriptfehler (Szenario 2)" + (w.fehler.length ? "\n" + w.fehler.join("\n") : ""));
}

// ---- 1b2. Stem-Titel: Höhen/Mitten/Tiefen regeln die Spuren (Gesang, Melodie, Bass), nicht den Equalizer
{
    const w = neueWelt({ ddj: false, kopfhoerer: false }, true);
    Object.assign(w.werte, { "[Channel1],stem_count": 4, "[Channel1],track_loaded": 1 });
    w.ebene();                                           // Ebene Deck A: R1 Tiefen, R2 Mitten, R3 Höhen
    for (let s = 1; s <= 4; s++) { w.werte["[Channel1_Stem" + s + "],volume"] = 1; }
    for (let i = 0; i < 5; i++) { w.dreh(1, -1); }
    soll(w.werte["[Channel1_Stem2],volume"] < 0.85 && w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter1"] === 1, "Stem-Titel: Tiefen-Regler = Bass-Spur (Equalizer bleibt)");
    soll(w.letzte("T").includes("Spur Bass"), "Leiste sagt „Spur Bass“");
    soll(w.letzte("B").includes("Bass A (Spur)") && w.letzte("B").includes("Gesang A (Spur)"), "Reglernamen zeigen die Spuren");
    w.dreh(3, -2);
    soll(w.werte["[Channel1_Stem4],volume"] < 1 && w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter3"] === 1, "Höhen-Regler = Gesang-Spur");
    w.werte["[Channel1],stem_count"] = 0;
    w.dreh(1, -1);
    soll(w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter1"] < 1, "ohne Stems: wieder Equalizer");
    soll(!w.fehler.length, "keine Skriptfehler (Stems)" + (w.fehler.length ? "\n" + w.fehler.join("\n") : ""));
}

// ---- 1c. Handpan-Eingang aus: keine Handpan-Ebene, keine Handpan-Regler, PAD erklärt; ◀ ▶ laden mit Rückfrage
{
    const w = neueWelt({ ddj: false, kopfhoerer: false, handpanFx: false }, true);
    w.ebene(); w.ebene(); w.ebene();
    soll(w.letzte("B").startsWith("MISCHEN"), "Handpan aus: drei Ebenen, keine Handpan-Ebene");
    w.tippe(N.PAD);
    soll(w.letzte("T").includes("Seite 2/3") && w.letzte("B").includes("Flächen"), "PAD: Pad-Seite 2 (Flächen)");
    w.taste(N.F1, true);
    soll(w.werte["[EffectRack1_EffectUnit4_Effect2],loaded_effect"] === 3, "Seite 2: F1 = Eis (Hall)");
    w.taste(N.F1, false);
    w.tippe(N.PAD); w.tippe(N.PAD);
    soll(w.letzte("T").includes("Seite 1/3"), "PAD dreimal: wieder Seite 1");
    w.werte["[Channel2],play"] = 1;
    w.tippe(N.LEFT);
    soll(w.werte["[Channel1],track_loaded"] === 1, "◀ lädt in Deck A");
    w.werte["[Channel2],track_loaded"] = 0;
    w.tippe(N.RIGHT);
    soll(!w.werte["[Channel2],track_loaded"] && w.letzte("T").includes("nochmal ▶"), "▶ bei laufendem Deck B: erst Rückfrage");
    w.tippe(N.RIGHT);
    soll(w.werte["[Channel2],track_loaded"] === 1, "▶ nochmal: lädt trotzdem in Deck B");
    soll(!w.fehler.length, "keine Skriptfehler (Handpan aus)" + (w.fehler.length ? "\n" + w.fehler.join("\n") : ""));
}

// ---- 1d. Übergang (MIXER): im Takt starten, überblenden, Bässe tauschen, altes Deck aufräumen; zurücknehmen; Länge
{
    const w = neueWelt({ ddj: false, kopfhoerer: false }, true);
    const eq = (d) => w.werte["[EqualizerRack1_[Channel" + d + "]_Effect1],parameter1"];
    w.tippe(N.MIXER);
    soll(w.letzte("T").includes("erst ein Deck starten"), "Übergang ohne laufendes Deck: erklärt");
    Object.assign(w.werte, { "[Channel1],play": 1, "[Channel1],track_loaded": 1, "[Channel1],bpm": 120, "[Master],crossfader": -1,
        "[Channel1],key": 1, "[Channel2],key": 2 });   // C-Dur (8B) → Des-Dur (3B)
    w.tippe(N.MIXER);
    soll(w.letzte("T").includes("Deck B ist leer"), "Übergang: leeres Ziel-Deck wird gemeldet");
    w.werte["[Channel2],track_loaded"] = 1; w.werte["[Channel2],bpm"] = 122;
    w.tippe(N.MIXER);
    soll(w.werte["[Channel2],play"] === 1 && w.werte["[Channel2],quantize"] === 1, "Übergang: Deck B startet quantisiert");
    soll(eq(2) === 0, "Übergang: Deck B startet ohne Bass");
    soll(w.letzte("T").includes("A → B") && w.letzte("T").includes("8 Takte"), "Übergang angekündigt (A → B, 8 Takte)");
    soll(w.letzte("T").includes("Tonarten beißen sich"), "Übergang warnt bei unpassender Tonart");
    w.zeit(200);
    soll(w.werte["[Channel2],beatsync"] === 1, "Übergang: Beat-Sync auf Deck B");
    w.zeit(16000 * 0.45 - 200);
    soll(eq(2) < 0.05 && eq(1) > 0.95, "vor der Mitte: Bass noch bei A");
    soll(w.werte["[Master],crossfader"] > -0.4 && w.werte["[Master],crossfader"] < 0, "erste Hälfte: Überblender kommt zur Mitte");
    w.zeit(16000 * 0.12);
    soll(eq(2) > 0.95 && eq(1) < 0.05, "nach der Mitte: Bässe getauscht");
    w.zeit(16000 * 0.3);
    soll(w.werte["[QuickEffectRack1_[Channel1]],super1"] > 0.55, "zweite Hälfte: altes Deck wird ausgedünnt");
    w.zeit(16000 * 0.2 + 600);
    soll(Math.abs(w.werte["[Master],crossfader"] - 1) < 1e-6, "Ende: Überblender ganz bei B");
    soll(w.werte["[Channel1],play"] === 0, "Ende: Deck A hält an");
    soll(eq(1) === 1 && Math.abs(w.werte["[QuickEffectRack1_[Channel1]],super1"] - 0.5) < 1e-6, "Ende: Deck A wieder normal (Bass, Filter)");
    soll(w.letzte("T").includes("Übergang fertig"), "Ende gemeldet");
    // zurücknehmen: B → A starten, nach 3 s MIXER
    w.werte["[Channel1],track_loaded"] = 1;
    w.tippe(N.MIXER);
    soll(w.werte["[Channel1],play"] === 1, "zweiter Übergang B → A startet");
    w.zeit(3000);
    w.tippe(N.MIXER);
    soll(w.werte["[Channel1],play"] === 0 && Math.abs(w.werte["[Master],crossfader"] - 1) < 1e-6 && eq(2) === 1, "MIXER nochmal: zurückgenommen, B spielt wie vorher");
    soll(w.letzte("T").includes("zurückgenommen"), "Zurücknehmen gemeldet");
    // Länge: MIXER halten + Regler drehen
    w.taste(N.MIXER, true); w.dreh(1, 1); w.taste(N.MIXER, false);
    soll(w.texte.some(t => t === "U|16"), "MIXER halten + drehen: 16 Takte, gespeichert");
    soll(w.werte["[Channel1],play"] === 0, "Länge einstellen startet keinen Übergang");
    // ohne Überblender (steht in der Mitte): über die Lautstärken
    Object.assign(w.werte, { "[Master],crossfader": 0, "[Channel1],play": 0 });
    w.tippe(N.MIXER);
    soll(w.werte["[Channel1],volume"] === 0, "Überblender in der Mitte: neues Deck startet leise (Lautstärke)");
    w.tippe(N.STOP);
    soll(w.werte["[Channel1],play"] === 0 && w.werte["[Channel1],volume"] === 1, "STOP nimmt einen laufenden Übergang zurück");
    soll(!w.fehler.length, "keine Skriptfehler (Übergang)" + (w.fehler.length ? "\n" + w.fehler.join("\n") : ""));
}

// ---- 2b. Ohne DDJ: Ebenen Deck A/B mit Höhen/Mitten/Tiefen, ALT-Funktionen, Regler umbelegen
{
    const w = neueWelt({ ddj: false, kopfhoerer: false }, true);
    w.ebene();
    soll(w.letzte("B").startsWith("DECK A") && w.letzte("B").includes("Tiefen A"), "MIXER: Ebene Deck A mit Tiefen/Mitten/Höhen");
    soll(w.letzte("B").includes("ALT: Tempo A"), "Leiste zeigt die ALT-Funktion an");
    for (let i = 0; i < 50; i++) { w.dreh(1, -1); }
    soll(w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter1"] === 0, "R1 ganz runter: Tiefen A aus");
    w.tippe(N.DREH1);
    soll(w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter1"] === 1, "R1 drücken: Tiefen zurück");
    w.tippe(N.DREH1);
    soll(w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter1"] === 0, "R1 nochmal drücken: Bass weg");
    w.tippe(N.DREH1);
    for (let i = 0; i < 5; i++) { w.dreh(3, 1); }
    soll(w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter3"] > 1, "R3: Höhen A rauf");
    w.taste(N.ALT, true);
    w.dreh(1, 2);
    soll(w.werte["[Channel1],rate"] > 0, "ALT + R1 in Deck A: Tempo");
    w.taste(N.ALT, false);
    // R4 gedrückt halten und drehen: neuer Inhalt
    w.taste(N.DREH4, true); w.dreh(4, 1); w.dreh(4, 1);
    w.taste(N.DREH4, false);
    const k = w.letzte("K");
    soll(k && k.includes("DECK A"), "Umbelegung wird zum Speichern gemeldet: " + k);
    soll(w.werte["[Channel1],volume"] === 1, "Umbelegen löst keinen Druck aus");
    const id = w.Z.reglerIds("DECK A", false)[3];
    soll(id !== "lautA", "R4 hat jetzt einen anderen Inhalt: " + id);
    w.taste(N.DREH4, true); w.dreh(4, -1); w.dreh(4, -1); w.taste(N.DREH4, false);
    soll(w.Z.reglerIds("DECK A", false)[3] === "lautA", "zurückdrehen: wieder Standard");
    w.ebene(); w.ebene(); w.ebene();
    soll(w.letzte("B").startsWith("MISCHEN"), "vier Ebenen ohne DDJ, dann wieder Mischen");
    soll(!w.fehler.length, "keine Skriptfehler (Szenario 2b)" + (w.fehler.length ? "\n" + w.fehler.join("\n") : ""));
}

// ---- 2c. Eine Ansicht: ZS3 macht die Liste groß/klein, Titel wählen schaltet nichts um
{
    const w = neueWelt({ ddj: false, kopfhoerer: false }, true);
    w.dreh(1, 1); w.zeit(9500);
    soll(!w.werte["[Skin],show_maximized_library"] && w.werte["[Skin],zs_pult"] === 1, "Titel wählen: Ansicht bleibt (Liste ist immer da)");
    w.tippe(N.SEL); w.zeit(1000);
    soll(w.werte["[Channel1],track_loaded"] === 1, "SEL lädt ins freie Deck");
    w.tippe(N.ZS3);
    soll(w.werte["[Skin],show_maximized_library"] === 1 && w.letzte("T").includes("groß"), "ZS3: Liste groß");
    w.tippe(N.ZS3);
    soll(w.werte["[Skin],show_maximized_library"] === 0, "ZS3 nochmal: Liste klein");
    w.befehl(118, 0);
    soll(w.werte["[Skin],zs_pult"] === 0, "Menü: Ansicht Liste (Variante B)");
    w.befehl(118, 1);
    soll(w.werte["[Skin],zs_pult"] === 1, "Menü: Ansicht Pult (Variante C)");
    soll(!w.fehler.length, "keine Skriptfehler (Szenario 2c)");
}

// ---- 3. Effekt-Reihenfolge unbekannt (erster Start): nur einzelne Schritte
{
    const w = neueWelt({ ddj: false, kopfhoerer: false }, false);
    w.taste(N.CTRL, true);
    for (let i = 0; i < 12; i++) { w.dreh(4, 1); }
    w.zeit(500);
    soll(w.werte["[EffectRack1_EffectUnit2_Effect1],effect_selector"] === 1, "ohne Reihenfolge: ein Schritt weiter");
    w.taste(N.CTRL, false);
    soll(!w.fehler.length, "keine Skriptfehler (Szenario 3)");
}

// ---- 4. Zufalls-Bedienung
{
    const schritte = +(process.argv[2] || 20000);
    for (const cfg of [{ ddj: false, kopfhoerer: false }, { ddj: true, kopfhoerer: true }, {}]) {
        const w = neueWelt(cfg, Math.random() < 0.7);
        let r = 7;
        const zufall = (n) => { r = (r * 1103515245 + 12345) & 0x7fffffff; return r % n; };
        const gedrueckt = new Set();
        for (let i = 0; i < schritte; i++) {
            const a = zufall(10);
            if (a < 4) { w.dreh(1 + zufall(4), zufall(2) ? 1 + zufall(5) : -1 - zufall(5)); }
            else if (a < 8) {
                const t = 1 + zufall(24);
                if (gedrueckt.has(t)) { gedrueckt.delete(t); w.taste(t, false); } else { gedrueckt.add(t); w.taste(t, true); }
            } else if (a < 9) { w.befehl([112, 113, 114, 115][zufall(4)], zufall(3)); }
            else {
                const k = ["[Channel1],play", "[Channel2],play", "[Channel1],stem_count", "[Channel2],track_loaded"][zufall(4)];
                w.werte[k] = k.includes("stem_count") ? zufall(5) : zufall(2);
            }
            w.zeit(zufall(200));
            for (const k in GRENZEN) {
                const v = w.werte[k] || 0;
                if (v < GRENZEN[k][0] - 1e-9 || v > GRENZEN[k][1] + 1e-9) { w.fehler.push("außerhalb: " + k + " = " + v); }
            }
            if (w.fehler.length) { break; }
        }
        const lang = w.texte.filter(t => t.length > 380);
        soll(!lang.length, "Texte an die Leiste passen in die Nachricht (" + JSON.stringify(cfg) + ")");
        soll(!w.fehler.length, "Zufall " + schritte + " Schritte " + JSON.stringify(cfg) + (w.fehler.length ? ":\n" + w.fehler.slice(0, 5).join("\n") : ""));
        soll(!w.unbekannt.size, "nur bekannte Mixxx-Regler" + (w.unbekannt.size ? ": " + [...w.unbekannt].join(", ") : ""));
    }
}

// ---- Eigene Tasten-Kombinationen: jede Aktion aus dj/kombis.py tut etwas und wirft keinen Fehler
{
    const katalog = JSON.parse(require("child_process").execFileSync("python3", ["-c",
        "import sys,json; sys.path.insert(0,'dj'); import kombis; print(json.dumps(kombis.KATALOG['dj']))"],
        { cwd: path.join(__dirname, ".."), encoding: "utf8" }));
    const ids = katalog.map(a => a.id);
    const w = neueWelt({ ddj: false, kopfhoerer: true, kombiIds: ids }, true);
    w.werte["[Channel1],track_loaded"] = 1; w.werte["[Channel2],track_loaded"] = 1; w.werte["[Channel1],play"] = 1;
    w.werte["[Channel1],stem_count"] = 4; w.werte["[Channel2],stem_count"] = 4;
    const stumm = [];
    katalog.forEach((a, i) => {
        const vorher = JSON.stringify(w.werte), t0 = w.texte.length;
        if (a.art === "drehen") { w.befehl(122, i); w.befehl(123, 64 + 3); w.befehl(123, 64 - 1); }
        else { w.befehl(119, i); w.zeit(400); w.befehl(120, i); }
        w.zeit(400);
        if (JSON.stringify(w.werte) === vorher && w.texte.length === t0) { stumm.push(a.id); }
    });
    soll(!stumm.length, "jede Hotkey-Aktion tut etwas" + (stumm.length ? ": " + stumm.join(", ") : ""));
    w.werte["[Channel1],play"] = 1;
    const p = ids.indexOf("playA");
    w.befehl(119, p); w.befehl(120, p);
    soll(w.werte["[Channel1],play"] === 0, "Hotkey „Deck A ▶/❚❚“ stoppt Deck A");
    w.taste(N.MIXER, true); w.befehl(121, N.MIXER); w.taste(N.MIXER, false); w.zeit(100);
    soll(!w.Z.ueb, "MIXER als Teil einer Kombination startet keinen Übergang");
    if (w.fehler.length) { console.log(w.fehler.join("\n")); }
    soll(!w.fehler.length && !w.unbekannt.size, "Hotkeys: keine Skriptfehler, nur bekannte Regler" + (w.unbekannt.size ? ": " + [...w.unbekannt].join(", ") : ""));
}

// ---- TEMPO 1 s halten: Deck A ans Tempo von B (ALT: B an A) – nur ein stehendes Deck
{
    const w = neueWelt({});
    const N = w.Z.N;
    w.werte["[Channel1],track_loaded"] = 1; w.werte["[Channel2],track_loaded"] = 1;
    w.werte["[Channel1],bpm"] = 120; w.werte["[Channel2],bpm"] = 128;
    w.taste(N.TEMPO, true); w.zeit(1100); w.taste(N.TEMPO, false); w.zeit(200);
    soll(w.werte["[Channel1],beatsync_tempo"] === 1 && !w.werte["[Channel2],beatsync_tempo"], "TEMPO 1 s: Deck A wird an B angepasst");
    w.werte["[Channel1],beatsync_tempo"] = 0;
    w.taste(N.ALT, true); w.taste(N.TEMPO, true); w.zeit(1100); w.taste(N.TEMPO, false); w.taste(N.ALT, false); w.zeit(200);
    soll(w.werte["[Channel2],beatsync_tempo"] === 1 && !w.werte["[Channel1],beatsync_tempo"] && !w.werte["[Channel2],beatsync"], "ALT + TEMPO 1 s: Deck B an A (kein Takt-Sync obendrauf)");
    w.werte["[Channel2],beatsync_tempo"] = 0; w.werte["[Channel1],play"] = 1;
    w.taste(N.TEMPO, true); w.zeit(1100); w.taste(N.TEMPO, false); w.zeit(200);
    soll(!w.werte["[Channel1],beatsync_tempo"] && /läuft gerade/.test(w.letzte("T") || w.texte.join("|")), "läuft Deck A, wird es nicht angefasst – mit Hinweis");
    w.werte["[Channel1],play"] = 0;
    w.taste(N.TEMPO, true); w.zeit(200); w.taste(N.TEMPO, false); w.zeit(1500);
    soll(!w.werte["[Channel1],beatsync_tempo"], "TEMPO kurz getippt passt nichts an (Tempo tippen wie bisher)");
    w.taste(N.ALT, true); w.taste(N.TEMPO, true); w.zeit(200); w.taste(N.TEMPO, false); w.taste(N.ALT, false); w.zeit(200);
    soll(w.werte["[Channel" + w.Z.vorne() + "],beatsync"] === 1, "ALT + TEMPO kurz: wie bisher Takt-Sync des vorderen Decks");
    soll(!w.fehler.length, "Tempo halten: keine Skriptfehler" + (w.fehler.length ? ": " + w.fehler.join("; ") : ""));
}

// ---- ▲ ▼ halten: durch die Titel rollen, in Stufen immer schneller; Loslassen hält sofort an
{
    const w = neueWelt({});
    const N = w.Z.N;
    let schritte = 0;
    const alt = w.Z.setze;
    w.Z.setze = function(g, k, v) {
        if (g === "[Library]" && k === "MoveDown") { schritte += v; }
        if (g === "[Library]" && k === "MoveUp") { schritte -= v; }
        if (g === "[Library]" && k === "MoveVertical") { schritte += v; }
        return alt(g, k, v);
    };
    w.tippe(N.DOWN);
    soll(schritte === 1, "▼ kurz getippt = genau ein Titel weiter (" + schritte + ")");
    schritte = 0;
    w.taste(N.DOWN, true); w.zeit(1000);
    const nach1 = schritte;
    w.zeit(2000);
    const nach3 = schritte;
    w.zeit(3000);
    const nach6 = schritte;
    w.taste(N.DOWN, false);
    w.zeit(1000);
    soll(nach1 >= 4 && nach1 <= 10, "▼ 1 s gehalten: gemächlich (" + nach1 + " Titel)");
    soll(nach3 - nach1 > nach1 && nach6 - nach3 > (nach3 - nach1) * 2, "je länger gehalten, desto schneller (" + [nach1, nach3, nach6].join(" → ") + ")");
    soll(schritte === nach6, "Loslassen hält sofort an");
    schritte = 0;
    w.taste(N.UP, true); w.zeit(2000); w.taste(N.UP, false); w.zeit(500);
    soll(schritte < -10, "▲ gehalten rollt nach oben (" + schritte + ")");
    const vorher = schritte;
    w.taste(N.UP, true); w.zeit(800); w.tippe(N.SEL); w.zeit(800);
    soll(schritte - vorher > -12, "eine andere Taste hält das Rollen an");
    w.taste(N.UP, false);
    soll(!w.fehler.length, "Rollen: keine Skriptfehler" + (w.fehler.length ? ": " + w.fehler.join("; ") : ""));
}

// ---- Pad-Effekte durchdrehen: nichts bleibt hängen (früher lief Wirbel/Stotter weiter, bis man weit weggedreht hatte)
{
    const quelle = fs.readFileSync(path.join(__dirname, "..", "dj", "pads.py"), "utf8");
    const padListe = [...quelle.slice(quelle.indexOf("EFFEKTE = ["), quelle.indexOf("IDS = ")).matchAll(/\("([a-z0-9]*)", "([^"]+)",/g)].map(m => [m[1], m[2]]);
    const w = neueWelt({ ddj: false, kopfhoerer: false, padListe }, true);
    Object.assign(w.werte, { "[Channel1],track_loaded": 1, "[Channel1],play": 1, "[Channel1],bpm": 120 });
    const rollen = () => Object.keys(w.werte).filter(k => /beatlooproll_.*_activate|reverseroll/.test(k) && w.werte[k]);
    const kills = () => [1, 2, 3].filter(k => w.werte["[EqualizerRack1_[Channel1]_Effect1],button_parameter" + k]);
    soll(padListe.length >= 25 && padListe.some(p => p[0] === "dubecho"), "Pad-Liste aus dj/pads.py gelesen (" + padListe.length + ")");
    // jeden Effekt einmal spielen (Belegung direkt setzen), danach nichts hängen lassen
    for (const pause of [400, 40]) {
        let ok = true;
        for (const [id] of padListe) {
            w.Z.padBelegung[0] = id;
            w.taste(N.F1, true); w.zeit(pause); w.taste(N.F1, false); w.zeit(30);
            if (rollen().length) { ok = false; console.log("  hängt nach " + id + ": " + rollen()); }
        }
        w.zeit(1000);
        soll(ok, "Jeder Pad-Effekt (" + pause + " ms gehalten): nach dem Loslassen hängt kein Stotter");
        soll(!rollen().length && !kills().length && w.werte["[QuickEffectRack1_[Channel1]],super1"] === 0.5,
            "Loslassen: alles wieder normal (" + rollen().concat(kills()) + " Filter " + w.werte["[QuickEffectRack1_[Channel1]],super1"] + ")");
        w.zeit(30000);
        soll(!rollen().length && !kills().length && !w.werte["[EffectRack1_EffectUnit4_Effect2],enabled"], "… und bleibt es, auch 30 s später");
    }
    // Pad gehalten + Regler: der Regler tut seine normale Arbeit, das Pad bleibt, wie es ist
    w.Z.padBelegung[0] = "wirbel";
    const filterVor = w.werte["[QuickEffectRack1_[Channel1]],super1"];
    w.taste(N.F1, true); w.zeit(1600);
    soll(rollen().length >= 1, "Wirbel läuft und wird schneller");
    for (let i = 0; i < 5; i++) { w.dreh(3, -1); }
    soll(w.Z.padBelegung[0] === "wirbel" && w.werte["[QuickEffectRack1_[Channel1]],super1"] < filterVor, "Pad gehalten + Regler 3: Filter dreht, Pad bleibt Wirbel");
    w.taste(N.F1, false); w.zeit(100);
    soll(!rollen().length, "Wirbel losgelassen: aus");
    w.befehl(115, 2); w.zeit(5000);
    // PAD halten + F1 halten: Regler 1 = Effekt, Regler 2 = Spur – dabei klingt nichts, loslassen = gespeichert
    const vorTexte = w.texte.length;
    w.taste(N.PAD, true); w.zeit(50); w.taste(N.F1, true); w.zeit(50);
    w.dreh(1, 1); w.dreh(1, 1); w.zeit(300);
    soll(!rollen().length && !w.werte["[EffectRack1_EffectUnit4_Effect2],enabled"], "Einstellen: nichts klingt");
    const neuId = w.Z.padTeile(w.Z.padBelegung[0]).id;
    soll(neuId !== "wirbel", "Regler 1 = anderer Effekt (" + neuId + ")");
    w.Z.padBelegung[0] = "hall";
    w.dreh(2, 1); w.dreh(2, 1); w.dreh(2, 1); w.dreh(2, 1);
    soll(w.Z.padBelegung[0] === "hall@4", "Regler 2 = Spur: Hall nur auf den Gesang (" + w.Z.padBelegung[0] + ")");
    w.taste(N.F1, false); w.zeit(50); w.taste(N.PAD, false); w.zeit(50);
    const neueTexte = w.texte.slice(vorTexte);
    soll(neueTexte.some(t => t.startsWith("P|") && JSON.parse(t.slice(2))[0] === "hall@4"), "Pad losgelassen: gespeichert");
    soll(w.Z.padSeite === 0 && !w.werte["[AutoDJ],enabled"], "PAD als Griff benutzt: keine Seite weiter, kein Auto-DJ");
    w.taste(N.ALT, true); w.taste(N.PAD, true); w.zeit(50); w.taste(N.F2, true); w.dreh(1, 1); w.taste(N.F2, false);
    w.taste(N.PAD, false); w.taste(N.ALT, false); w.zeit(50);
    soll(!w.werte["[AutoDJ],enabled"] && w.Z.padBelegung[5] !== w.Z.PAD_STANDARD[5], "ALT + PAD + F2: stellt ALT + F2 ein, Auto-DJ bleibt aus");
    w.Z.padBelegung[5] = w.Z.PAD_STANDARD[5];
    w.tippe(N.PAD);
    soll(w.Z.padSeite === 1, "PAD kurz: nächste Seite");
    w.tippe(N.PAD); w.tippe(N.PAD);
    w.taste(N.ALT, true); w.tippe(N.PAD); w.taste(N.ALT, false);
    soll(w.werte["[AutoDJ],enabled"] === 1, "ALT + PAD kurz: Auto-DJ");
    w.taste(N.ALT, true); w.tippe(N.PAD); w.taste(N.ALT, false);
    // Hall auf den Gesang: bei Stem-Titel nur die Spur, sonst der ganze Titel
    w.werte["[Channel1],stem_count"] = 4;
    w.taste(N.F1, true); w.zeit(200);
    soll(w.werte["[EffectRack1_EffectUnit4],group_[Channel1_Stem4]_enable"] === 1 && !w.werte["[EffectRack1_EffectUnit4],group_[Channel1]_enable"],
        "Hall@Gesang auf Stem-Titel: nur die Gesangsspur geht in den Hall");
    w.taste(N.F1, false); w.zeit(100);
    w.Z.padBelegung[0] = "bassweg@4";
    w.taste(N.F1, true); w.zeit(100);
    soll(w.werte["[Channel1_Stem4],mute"] === 1 && !kills().length, "Bass weg@Gesang: Gesang stumm, Equalizer bleibt");
    w.taste(N.F1, false); w.zeit(100);
    soll(!w.werte["[Channel1_Stem4],mute"], "… loslassen: Gesang wieder da");
    w.Z.padBelegung[0] = "hall@4";
    w.taste(N.F1, true); w.zeit(200);
    w.werte["[Channel1],stem_count"] = 0;
    w.taste(N.F1, false); w.zeit(100);
    w.taste(N.F1, true); w.zeit(200);
    soll(w.werte["[EffectRack1_EffectUnit4],group_[Channel1]_enable"] === 1 && !w.werte["[EffectRack1_EffectUnit4],group_[Channel1_Stem4]_enable"],
        "Hall@Gesang ohne Stems: ganzer Titel, Spur-Schaltung gelöst");
    w.taste(N.F1, false); w.zeit(10000);
    // Stille: sofort weg, zurück genau auf dem nächsten Schlag
    w.Z.padBelegung[0] = "stille";
    w.werte["[Channel1],beat_distance"] = 0.5;
    w.taste(N.F1, true); w.zeit(100);
    soll(kills().length === 3, "Stille: sofort alles weg");
    w.taste(N.F1, false); w.zeit(100);
    soll(kills().length === 3, "losgelassen: noch still bis zum Schlag");
    w.zeit(300);
    soll(!kills().length, "… auf dem Schlag wieder da");
    w.taste(N.F1, true); w.taste(N.F1, false); w.zeit(50); w.taste(N.F1, true); w.zeit(1000); w.taste(N.F1, false); w.zeit(1000);
    soll(!kills().length, "Stille schnell zweimal: am Ende nichts mehr weg");
    w.Z.padBelegung[0] = "stotter";
    // Echo: Titel bleibt voll (Trocken + Effekt), klingt nach dem Loslassen aus
    w.Z.padBelegung[1] = "echo";
    w.taste(N.F2, true); w.zeit(200);
    const slot = "[EffectRack1_EffectUnit4_Effect2]";
    soll(w.werte["[EffectRack1_EffectUnit4],mix_mode"] === 1 && w.werte[slot + ",loaded_effect"] === 1 && w.werte[slot + ",parameter4"] === 1,
        "Echo: Trocken + Echo, Send offen");
    w.taste(N.F2, false); w.zeit(100);
    soll(w.werte[slot + ",enabled"] === 1 && w.werte[slot + ",parameter4"] === 0, "Echo losgelassen: nichts Neues mehr hinein, klingt aus");
    w.zeit(4000);
    soll(!w.werte[slot + ",enabled"], "… nach ein paar Schlägen aus");
    w.taste(N.F2, true); w.zeit(200); w.taste(N.F2, false); w.zeit(1000);
    w.taste(N.F2, true); w.zeit(1000);
    soll(w.werte[slot + ",enabled"] === 1, "neues Echo während der alten Fahne: die alte schaltet das neue nicht ab");
    w.taste(N.F2, false); w.zeit(10000);
    // Echo-Ausstieg: nach einem Schlag ist der Titel weg (alle Bänder aus), Loslassen = wieder da
    w.Z.padBelegung[2] = "echoraus";
    w.taste(N.F3, true); w.zeit(700);
    soll(kills().length === 3, "Echo-Ausstieg: nach einem Schlag nur noch das Echo");
    w.taste(N.F3, false); w.zeit(100);
    soll(!kills().length, "Echo-Ausstieg losgelassen: Titel wieder da");
    // Aufbau: Filter und Rauschen steigen, Loslassen = Drop
    w.Z.padBelegung[3] = "aufbau";
    w.taste(N.F4, true); w.zeit(4000);
    const mitte = w.werte["[QuickEffectRack1_[Channel1]],super1"];
    w.zeit(4500);
    soll(mitte > 0.5 && w.werte["[QuickEffectRack1_[Channel1]],super1"] > mitte && w.werte[slot + ",parameter1"] > 0.3, "Aufbau: Hochpass und Rauschen steigen");
    w.taste(N.F4, false); w.zeit(100);
    soll(w.werte["[QuickEffectRack1_[Channel1]],super1"] === 0.5 && !w.werte[slot + ",enabled"], "Aufbau losgelassen: der Drop – alles sofort wieder voll");
    soll(!w.fehler.length, "Pads: keine Skriptfehler" + (w.fehler.length ? ": " + w.fehler.join("; ") : ""));
}

// ---- Lautstärke angleichen / Zielpegel aus ☰ → ⚙ (CC 124) wirken sofort
{
    const w = neueWelt({ ddj: false, kopfhoerer: false }, true);
    w.befehl(124, 8);
    soll(w.werte["[ReplayGain],ReplayGainEnabled"] === 0 && w.letzte("T") === "Lautstärke angleichen: aus", "CC 124 = 8: angleichen aus");
    w.befehl(124, 9);
    soll(w.werte["[ReplayGain],ReplayGainEnabled"] === 1, "CC 124 = 9: angleichen an");
    w.befehl(124, 32);
    soll(Math.abs(w.werte["[ReplayGain],ReplayGainBoost"] - Math.pow(10, 4 / 20)) < 1e-9
         && w.letzte("T").includes("-14 LUFS"), "CC 124 = 32: Zielpegel +4 dB (−14 LUFS)");
    w.befehl(124, 30);
    soll(Math.abs(w.werte["[ReplayGain],ReplayGainBoost"] - Math.pow(10, 2 / 20)) < 1e-9, "CC 124 = 30: Zielpegel leiser (+2 dB)");
    const uebVorher = w.Z.uebTakte;
    w.befehl(124, 12);
    soll(w.Z.uebTakte === uebVorher && w.werte["[ReplayGain],ReplayGainBoost"] === Math.pow(10, 2 / 20), "CC 124 = 12 (frei): ändert nichts");
    soll(!w.fehler.length && !w.unbekannt.size, "Lautstärke angleichen: keine Skriptfehler, nur bekannte Regler"
         + (w.unbekannt.size ? ": " + [...w.unbekannt].join(", ") : "") + (w.fehler.length ? ": " + w.fehler.join("; ") : ""));
}

// ---- Regler-Belegung (Regler halten + drehen): A ohne ALT, B mit ALT – Laden nach B (auch mit ALT) ändert nichts daran
{
    const w = neueWelt({ ddj: false, kopfhoerer: false }, true), Z = w.Z;
    const setze = (i, ziel, alt) => {
        if (alt) { w.taste(N.ALT, true); }
        w.taste(N.DREH1 + i, true);
        for (let n = 0; n < 80 && Z.reglerIds(Z.ansicht(), alt)[i] !== ziel; n++) { w.dreh(i + 1, 1); }
        w.taste(N.DREH1 + i, false); if (alt) { w.taste(N.ALT, false); } w.zeit(50);
    };
    const A = ["hoehenA", "mittenA", "tiefenA", "fx1"], B = ["hoehenB", "mittenB", "tiefenB", "fx2"];
    A.forEach((z, i) => setze(i, z, false)); B.forEach((z, i) => setze(i, z, true));
    w.werte["[Channel2],track_loaded"] = 1;
    w.taste(N.ALT, true); w.tippe(N.RIGHT); w.taste(N.ALT, false); w.zeit(1000);
    w.tippe(N.RIGHT); w.zeit(1000);
    soll(w.Z.ansicht() === "MISCHEN", "ALT + ▶ lädt nach B und wechselt nie die Regler-Ebene");
    const vorA = w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter3"], vorB = w.werte["[EqualizerRack1_[Channel2]_Effect1],parameter3"];
    w.dreh(1, -2);
    soll(w.werte["[EqualizerRack1_[Channel1]_Effect1],parameter3"] < vorA && w.werte["[EqualizerRack1_[Channel2]_Effect1],parameter3"] === vorB,
        "nach dem Laden auf B: R1 ohne ALT bleibt Höhen A");
    w.taste(N.ALT, true); w.dreh(1, -2); w.taste(N.ALT, false);
    soll(w.werte["[EqualizerRack1_[Channel2]_Effect1],parameter3"] < vorB, "R1 mit ALT = Höhen B");
    soll(!w.fehler.length, "Regler-Belegung: keine Skriptfehler" + (w.fehler.length ? ": " + w.fehler.join("; ") : ""));
}

if (process.env.REGLER_LISTE) { fs.writeFileSync(process.env.REGLER_LISTE, [...BENUTZT].sort().join("\n")); }
console.log(probleme ? `\n${probleme} Problem(e)` : "\nalles gut");
process.exit(probleme ? 1 : 0);
