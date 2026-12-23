#!/bin/bash
# Echt-Test des DJ-Pults OHNE Zynthian: das richtige Mixxx 2.6, die richtige Sitzung (dj-sitzung.sh mit Helfer, Leiste,
# Knopf, Menü, Einrichten, Handy-Seite), nur Bildschirm (Xvfb 800×480), Ton (JACK-Dummy), Tasten (falsch_zyncore) und
# MIDI (falsch_midi + socat) sind nachgestellt. Bedienen und nachsehen: bedienen.py.
#   start.sh <Musik-Ordner> [ddj]      „ddj“ = ein DDJ-400 hängt dran
#   stopp.sh                           alles beenden
#   ZSECHT_HANDPAN=1                   Handpan-Eingang (Auxiliary 1) ist eingeschaltet
# Braucht: /opt/mixxx-2.6/bin/mixxx, Xvfb, jackd, socat, xdotool, gcc, python3-tk. NUR in einem Wegwerf-Rechner
# laufen lassen: legt /zynthian, /dev/snd und /usr/local/bin/zynsimple-dj an.
set -u
HIER="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HIER/../.." && pwd)"
MUSIK="${1:?Musik-Ordner fehlt}"; DDJ="${2:-}"
[ -d /etc/zynthian-release ] || [ -x /zynthian/zynthian-ui/zynthian.sh ] && { echo "Nicht auf dem Zynthian selbst laufen lassen"; exit 1; }
[ -x /opt/mixxx-2.6/bin/mixxx ] || { echo "Mixxx 2.6 fehlt unter /opt/mixxx-2.6"; exit 0; }
Z=/tmp/zsecht; D=/zynthian/zynthian-my-data/dj
"$HIER/stopp.sh" 2>/dev/null
mkdir -p $Z/bin $D "/zynthian/zyncoder/build" /dev/snd
for n in falsch_midi falsch_zyncore falsch_dateien; do gcc -shared -fPIC -O1 -o $Z/$n.so "$HIER/$n.c" -ldl || exit 1; done
cp $Z/falsch_zyncore.so /zynthian/zyncoder/build/libzyncore.so
ln -sfn "$REPO" /zynthian/zynthian-my-data/zynsimple
[ -e "$D/MUSIK gekauft" ] || ln -sfn "$MUSIK" "$D/MUSIK gekauft"
# Karten wie am Gerät
printf ' 0 [sndrpihifiberry]: RPi-simple - snd_rpi_hifiberry_dacplusadcpro\n                      snd_rpi_hifiberry\n 1 [VirMIDI        ]: VirMIDI - VirMIDI\n                      Virtual MIDI Card 1\n' > $Z/cards
IO="IO  hw:1,0    Virtual Raw MIDI (16 subdevices)"; AC="client 20: 'Virtual Raw MIDI 1-0' [type=kernel,card=1]\n    0 'VirMIDI 1-0     '\n"
if [ -n "$DDJ" ]; then
  printf ' 2 [DDJ400         ]: USB-Audio - DDJ-400\n                      Pioneer DJ DDJ-400\n' >> $Z/cards
  IO="$IO\nIO  hw:2,0,0  DDJ-400 MIDI 1"; AC="$AC""client 24: 'DDJ-400' [type=kernel,card=2]\n    0 'DDJ-400 MIDI 1  '\n"
fi
printf '#!/bin/bash\nprintf "Dir Device    Name\\n%s\\n"\n' "$IO" > $Z/bin/amidi
printf '#!/bin/bash\nprintf "%s"\n' "$AC" > $Z/bin/aconnect
for w in systemctl vcgencmd; do printf '#!/bin/bash\nexit 0\n' > $Z/bin/$w; done
printf '#!/bin/bash\nwhile [ "${1#--}" != "$1" ]; do shift; done\nsetsid "$@" >> /tmp/zsecht/losgeloest.log 2>&1 &\n' > $Z/bin/systemd-run
chmod +x $Z/bin/*
[ -e /usr/local/bin/zynsimple-dj ] || ln -s "$REPO/dj/zynsimple-dj" /usr/local/bin/zynsimple-dj
paar() { socat pty,raw,echo=0,link=$Z/$1 pty,raw,echo=0,link=$Z/$2 & echo $! >> $Z/pids; }
: > $Z/pids
paar mx-virmidi hf-virmidi; paar mx-test t-test
[ -n "$DDJ" ] && paar mx-ddj t-ddj
sleep 0.5
rm -f /dev/snd/midiC*; ln -sf $Z/hf-virmidi /dev/snd/midiC1D0; [ -n "$DDJ" ] && ln -sf $Z/hf-ddj-leer /dev/snd/midiC2D0
# Mixxx-Aufruf: Ton über ALSA „default“ → JACK-Dummy, MIDI-Ersatz, Test-Schnittstelle
M=/opt/mixxx-2.6/echt/mixxx                       # muss auch „mixxx“ heißen (der Helfer sucht den Prozess mit pgrep -x)
[ -e $M ] || { mkdir -p /opt/mixxx-2.6/echt; mv /opt/mixxx-2.6/bin/mixxx $M; }
cat > /opt/mixxx-2.6/bin/mixxx <<'EOS'
#!/bin/bash
[ "${1:-}" = --version ] && exec /opt/mixxx-2.6/echt/mixxx --version
E="$HOME/.mixxx"
cat > "$E/soundconfig.xml" <<X
<!DOCTYPE SoundManagerConfig>
<SoundManagerConfig api="ALSA" samplerate="48000" latency="5" sync_buffers="2" deck_count="4" force_network_clock="0">
 <SoundDevice name="default" alias="default" portAudioIndex="-1">
  <output type="Master" index="0" channel="0" channel_count="2"/>
$([ -f /tmp/zsecht/handpan ] && echo '  <input type="Auxiliary" index="0" channel="0" channel_count="2"/>')
 </SoundDevice>
</SoundManagerConfig>
X
# „default“ wie am Gerät, dahinter statt der Soundkarte der JACK-Dummy (läuft in Echtzeit)
cat > "$HOME/.asoundrc" <<'X'
pcm.zs_jack { type jack playback_ports { 0 system:playback_1 1 system:playback_2 } capture_ports { 0 system:capture_1 1 system:capture_2 } }
pcm.!default { type plug slave.pcm "zs_jack" }
X
cp /tmp/zsecht/zstest.* "$E/controllers/"
python3 - "$E/mixxx.cfg" <<'P'
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
for sek, z in (("Controller", "ZSTEST 1"), ("ControllerPreset", f"ZSTEST {sys.argv[1].rsplit('/', 1)[0]}/controllers/zstest.midi.xml")):
    if z not in s:
        s = s.replace(f"[{sek}]\n", f"[{sek}]\n{z}\n", 1)
open(sys.argv[1], "w", encoding="utf-8").write(s)
P
LD_PRELOAD=/tmp/zsecht/falsch_midi.so exec /opt/mixxx-2.6/echt/mixxx "$@"
EOS
chmod +x /opt/mixxx-2.6/bin/mixxx
cp "$HIER"/zstest.* $Z/
rm -f $Z/handpan; [ -n "${ZSECHT_HANDPAN:-}" ] && touch $Z/handpan
export JACK_DEFAULT_SERVER=zsecht JACK_NO_AUDIO_RESERVATION=1
# ZSECHT_TON_AB=20: der Ton-Server kommt erst nach 20 s (wie eine Soundkarte, die beim Start fehlt)
( [ -n "${ZSECHT_TON_AB:-}" ] && sleep "$ZSECHT_TON_AB"; exec jackd -n zsecht -r -d dummy -r 48000 -p 1024 ) > $Z/jack.log 2>&1 & echo $! >> $Z/pids
Xvfb :0 -screen 0 800x480x24 > $Z/x.log 2>&1 & echo $! >> $Z/pids
sleep 1; export DISPLAY=:0
# Erster Start: Bibliothek anlegen (sonst fragt Mixxx nach dem Musik-Ordner)
if [ ! -s $D/.mixxx/mixxxdb.sqlite ]; then
  mkdir -p $D/.mixxx
  HOME=$D timeout 25 $M --settingsPath $D/.mixxx > $Z/erst.log 2>&1
  python3 -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('INSERT OR IGNORE INTO directories (directory) VALUES (?)', (sys.argv[2],)); c.commit()" $D/.mixxx/mixxxdb.sqlite "$D/MUSIK gekauft"
fi
# wie am Gerät: kein Fenstermanager; die Tk-Teile brauchen ein Python mit tkinter
if [ ! -e /zynthian/venv/bin/python3 ]; then
  for p in /usr/bin/python3 /usr/bin/python3.12 /usr/bin/python3.11; do "$p" -c "import tkinter" 2>/dev/null && { mkdir -p /zynthian/venv/bin
    printf '#!/bin/bash\nexec %s "$@"\n' "$p" > /zynthian/venv/bin/python3; chmod +x /zynthian/venv/bin/python3; break; }; done
fi
rm -f /run/zynsimple-dj*; : > $Z/tasten; truncate -s 4096 $Z/tasten
export PATH=$Z/bin:$PATH HOME=$D DJ_DREHEN=normal ZSECHT_TASTEN=$Z/tasten LANG=C.UTF-8
LD_PRELOAD=$Z/falsch_dateien.so setsid "$REPO/dj/dj-sitzung.sh" > $Z/sitzung.log 2>&1 & echo $! >> $Z/pids
echo "gestartet – Protokoll: $Z/sitzung.log"
