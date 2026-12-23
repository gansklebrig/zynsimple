// Test-Schnittstelle in Mixxx (nur Echt-Test): Werte lesen/setzen über SysEx.
// F0 7D 'G' gruppe|name F7 → F0 7D 'V' wert F7   ·   F0 7D 'S' gruppe|name|wert F7 → F0 7D 'V' wert F7
var ZSTEST = {};
ZSTEST.init = function() {};
ZSTEST.shutdown = function() {};
ZSTEST.incomingData = function(roh, n) {
    var d = new Uint8Array(roh);                   // Qt 6: kommt als ArrayBuffer an
    if (d[0] !== 0xF0 || d[1] !== 0x7D) { return; }
    var t = "", i;
    for (i = 3; i < n && d[i] !== 0xF7; i++) { t += String.fromCharCode(d[i]); }
    var p = t.split("|"), a = "?";
    try {
        if (d[2] === 0x53) { engine.setValue(p[0], p[1], parseFloat(p[2])); }
        a = String(engine.getValue(p[0], p[1]));
    } catch (e) { a = "FEHLER " + e; }
    var aus = [0xF0, 0x7D, 0x56];
    for (i = 0; i < a.length; i++) { aus.push(a.charCodeAt(i) & 0x7F); }
    aus.push(0xF7);
    midi.sendSysexMsg(aus, aus.length);
};
