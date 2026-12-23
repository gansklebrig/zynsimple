#!/bin/bash
# Nachstell-Test für den Mixxx-2.6-Absturz des DJ-Pults (Dauertest 2.–3.12.2026: in jeder DJ-Phase einmal, kurz
# nach dem ersten Laden eines Titels; Absturz im Oberflächen-Faden, kurz davor im Ton-Faden
# „QObject::killTimer: Timers cannot be stopped from another thread“).
#
# Was er tut: Mixxx ohne Bildschirm (Xvfb) mit JACK-Dummy, unserer Ansicht ZynSimple-Glut und unserem Mapping
# starten, je einen Titel (MP3 320 kbit/s mit „Info“-Rahmen wie der Absturz-Titel, FLAC, Stem-Datei) in die Decks
# laden – über die Kommandozeile, genau wie die Wiederaufnahme in dj-sitzung.sh – und Mixxx unter gdb laufen lassen
# (dj/mixxx-fehlersuche.sh). Ergebnis: Absturz ja/nein, Timer-Warnungen mit Aufrufliste des auslösenden Fadens.
#
# Läuft nur, wenn Mixxx da ist (ZS_MIXXX=/pfad/zu/mixxx oder /opt/mixxx-2.6/bin/mixxx) und gdb, Xvfb, jackd, ffmpeg
# installiert sind – sonst (z. B. in der GitHub-Action) wird er übersprungen (Rückgabe 0).
#   ZS_NACHSTELL_RUNDEN=5  so oft neu starten (der Absturz kam auf dem Zynthian nur beim ersten Laden nach dem Start)
#   ZS_NACHSTELL_ZEIT=45   Sekunden je Runde
# Rückgabe: 0 = kein Absturz (oder übersprungen), 1 = Absturz nachgestellt (Bericht unter $ZS_NACHSTELL_AUS).
cd "$(dirname "$0")/.." || exit 1
REPO=$PWD
MIXXX="${ZS_MIXXX:-/opt/mixxx-2.6/bin/mixxx}"
for w in gdb xvfb-run jackd ffmpeg; do
  command -v "$w" >/dev/null || { echo "Nachstellen übersprungen: $w fehlt"; exit 0; }
done
[ -x "$MIXXX" ] || { echo "Nachstellen übersprungen: kein Mixxx unter $MIXXX (ZS_MIXXX setzen)"; exit 0; }

RUNDEN="${ZS_NACHSTELL_RUNDEN:-5}"; ZEIT="${ZS_NACHSTELL_ZEIT:-45}"
AUS="${ZS_NACHSTELL_AUS:-$(mktemp -d)}"; mkdir -p "$AUS"
HEIM="$AUS/heim"; MUSIK="$HEIM/MUSIK gekauft/Test"; EINST="$HEIM/.mixxx"
mkdir -p "$MUSIK" "$EINST/controllers"
echo "Nachstellen: Mixxx $MIXXX · $RUNDEN Runden à $ZEIT s · Ergebnisse in $AUS"

# --- Titel
if [ ! -f "$MUSIK/01 Wolken.mp3" ]; then
  ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=220:duration=200" -f lavfi -i "anoisesrc=d=200:a=0.05" \
    -filter_complex "[0][1]amix=inputs=2,aformat=channel_layouts=stereo,aresample=44100" \
    -c:a libmp3lame -b:a 320k -metadata artist=Test -metadata title=Wolken "$MUSIK/01 Wolken.mp3"
  ffmpeg -loglevel error -y -i "$MUSIK/01 Wolken.mp3" "$MUSIK/02 Flac.flac"
  W="$AUS/wav"; mkdir -p "$W"
  for i in 0 1 2 3 4; do
    ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=$((110 * (i + 1))):duration=120" -ac 2 -ar 44100 "$W/s$i.wav"
  done
  python3 -I -c "import sys; sys.path.insert(0, sys.argv[1]); import stemdatei
stemdatei.bauen(['ffmpeg'], sys.argv[2] + '/s4.wav', [sys.argv[2] + '/s%d.wav' % i for i in range(4)], sys.argv[3])" \
    "$REPO/dj/pc" "$W" "$MUSIK/03 Stem.stem.mp4" >/dev/null || echo "  (Stem-Datei ließ sich nicht bauen)"
  rm -rf "$W"
fi

# --- Einstellungen: unsere Ansicht, unser Mapping, Ton über JACK (Dummy)
SKINS="$(dirname "$(dirname "$MIXXX")")/share/mixxx/skins"
if [ -d "$SKINS" ] && [ -w "$SKINS" ]; then rm -rf "$SKINS/ZynSimple-Glut"; cp -r dj/mixxx/skin/ZynSimple-Glut "$SKINS/"; fi
cp dj/mixxx/*.js dj/mixxx/*.midi.xml "$EINST/controllers/"
echo "var ZynV5Config = {};" > "$EINST/controllers/Zynthian-V5-ZynSimple-config.js"
cat > "$EINST/mixxx.cfg" <<EOF
[Config]
Skin ZynSimple-Glut
ResizableSkin ZynSimple-Glut
hide_menubar 1
show_menubar_hint 0
Locale de_DE

[Library]
RescanOnStartup 1

[Playlist]
Directory $HEIM/MUSIK gekauft
EOF
cat > "$EINST/soundconfig.xml" <<'EOF'
<!DOCTYPE SoundManagerConfig>
<SoundManagerConfig api="JACK Audio Connection Kit" samplerate="44100" latency="5" sync_buffers="2" deck_count="4" force_network_clock="0">
 <SoundDevice name="system" alias="system" portAudioIndex="-1">
  <output type="Master" index="0" channel="0" channel_count="2"/>
 </SoundDevice>
</SoundManagerConfig>
EOF

. dj/mixxx-fehlersuche.sh
export ZS_DT_MARKE=/nonexistent ZS_AUFTRITT=/nonexistent
jackd -n zs-nachstellen -d dummy -r 44100 -p 1024 >"$AUS/jack.log" 2>&1 &
JACK=$!
trap 'kill $JACK 2>/dev/null' EXIT
export JACK_DEFAULT_SERVER=zs-nachstellen
sleep 2

# Beim allerersten Start fragt Mixxx nach dem Musik-Ordner (Dialog blockiert ohne Bildschirm): einmal kurz starten,
# damit die Bibliothek entsteht, dann den Ordner eintragen – wie dj-einrichten.py
if [ ! -s "$EINST/mixxxdb.sqlite" ] || ! python3 -I -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); sys.exit(0 if c.execute('SELECT count(*) FROM directories').fetchone()[0] else 1)" "$EINST/mixxxdb.sqlite" 2>/dev/null; then
  HOME="$HEIM" timeout 20 xvfb-run -a "$MIXXX" --settingsPath "$EINST" >/dev/null 2>&1
  python3 -I -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('INSERT OR IGNORE INTO directories (directory) VALUES (?)', (sys.argv[2],)); c.commit()" \
    "$EINST/mixxxdb.sqlite" "$HEIM/MUSIK gekauft" || echo "  (Musik-Ordner ließ sich nicht eintragen)"
fi

ABST=0; WARN=0
for R in $(seq 1 "$RUNDEN"); do
  LOG="$AUS/gdb-$R.log"
  # wie dj-sitzung.sh: Titel über die Kommandozeile in die Decks, Log sofort schreiben
  ( sleep "$ZEIT"; pkill -TERM -x mixxx ) &
  STOPPER=$!
  HOME="$HEIM" LV2_PATH=/nonexistent xvfb-run -a -s "-screen 0 1280x720x24" bash -c '
    . "$1/dj/mixxx-fehlersuche.sh"; shift; LOG=$1; shift
    fs_unter_gdb "$LOG" "" "$@"' _ "$REPO" "$LOG" "$MIXXX" --settingsPath "$EINST" --log-flush-level debug \
    "$MUSIK/01 Wolken.mp3" "$MUSIK/03 Stem.stem.mp4"
  RC=$?
  kill $STOPPER 2>/dev/null
  W=$(grep -c "^ZS-WARNUNG " "$LOG" 2>/dev/null); WARN=$((WARN + ${W:-0}))
  echo "  Runde $R: Rückgabe $RC · Timer-Warnungen ${W:-0}"
  cp "$EINST/mixxx.log" "$AUS/mixxx-$R.log" 2>/dev/null
  if [ "$RC" -ge 128 ] && [ "$RC" != 143 ]; then
    ABST=$((ABST + 1))
    fs_gdb_bericht "$LOG" 700 > "$AUS/absturz-$R.txt"
    echo "    → Absturz nachgestellt, Bericht: $AUS/absturz-$R.txt"
    head -n 12 "$AUS/absturz-$R.txt" | sed 's/^/      /'
  elif [ "${W:-0}" -gt 0 ]; then
    fs_gdb_bericht "$LOG" 300 > "$AUS/warnung-$R.txt"
    echo "    → Timer-Warnung ohne Absturz, Aufrufliste: $AUS/warnung-$R.txt"
  fi
done
echo "Nachstellen: $ABST Absturz/Abstürze, $WARN Timer-Warnung(en) in $RUNDEN Runden"
[ "$ABST" = 0 ]
