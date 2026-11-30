#!/bin/bash
# Mixxx 2.6 (mit Stems) einbauen – aufgerufen von „zynsimple-dj mixxx26“.
#
# Weg 1 (Normalfall, wenige Minuten): das bei GitHub fertig gebaute Paket laden, prüfen, auspacken, kurz starten.
#   Das Paket baut die GitHub-Action „Mixxx 2.6 bauen“ für Raspberry Pi 5 / Debian trixie (64 Bit).
# Weg 2 (nur wenn es für dieses System kein fertiges Paket gibt): selbst aus dem Quellcode bauen (1–2 Stunden).
#
# Das Protokoll liegt auf der Karte (nicht in /tmp: das ist nach einem Neustart weg). Geht etwas schief, landet ein
# Bericht mit dem Ende des Protokolls im Diagnose-Ordner und geht mit den anderen Meldungen an GitHub.
# Zeilen, die die Anzeige auswertet: „WEG fertig|bauen“, „PHASE name“, „LADEN prozent MB MBgesamt“,
# „HINWEIS text“, „FEHLER text“, „GRUND text“, „FERTIG text“.

DATEN="${ZS_DJ_DATEN:-/zynthian/zynthian-my-data/dj}"
PREFIX="${ZS_M26_PREFIX:-/opt/mixxx-2.6}"
MLOG="${ZS_M26_LOG:-/zynthian/zynthian-my-data/zynsimple/mixxx26.log}"
ZW="${ZS_M26_ZW:-$DATEN/.mixxx26-paket}"          # Download-Ordner auf der Karte
QUELLE="${ZS_M26_QUELLE:-$DATEN/.mixxx-quelle}"   # Quellcode + Bau-Ordner (nur Weg 2; mehrere GB)
URL="${ZS_M26_URL:-https://github.com/gansklebrig/zynsimple/releases/download/mixxx-2.6-fertig}"
SPERRE="${ZS_M26_SPERRE:-/run/zynsimple-mixxx26.lock}"
AUFTRITT="${ZS_AUFTRITT:-/zynthian/zynthian-my-data/auftritt-modus}"
DIAG="${ZS_M26_DIAG:-$DATEN/MUSIK gekauft/_Diagnose}"

exec 9>"$SPERRE"; flock -n 9 || { echo "Läuft schon."; exit 0; }
mkdir -p "$(dirname "$MLOG")"

system() { ( . /etc/os-release 2>/dev/null; echo "${ZS_M26_SYSTEM:-${VERSION_CODENAME:-unbekannt} $(uname -m)}" ); }
PAKET="mixxx-2.6-$(system | sed 's/ aarch64$/ arm64/; s/ /-/').tar.xz"

fehler() {   # $1 = Meldung für die Anzeige
  echo "FEHLER $1"
  G=$(grep -E "error:|Error |FAILED|No space left|Killed|^E: |curl: " "$MLOG" 2>/dev/null | tail -n 1 | cut -c1-200)
  [ -n "$G" ] && echo "GRUND $G"
  mkdir -p "$DIAG" 2>/dev/null
  { echo "Mixxx 2.6 ließ sich nicht einbauen: $(date '+%F %T') · $1"
    echo "System: $(system) · Paket: $PAKET"
    echo "--- Platz ---"; df -h / /opt "$DATEN" 2>/dev/null
    echo "--- Speicher/Strom ---"; free -m 2>/dev/null | head -3; vcgencmd get_throttled 2>/dev/null; vcgencmd measure_temp 2>/dev/null
    echo "--- Fehlerzeilen ---"; grep -n -E "error:|Error |FAILED|No space left|Killed|^E: |curl: " "$MLOG" 2>/dev/null | tail -n 40
    echo "--- Protokoll (Ende) ---"; tail -n 200 "$MLOG" 2>/dev/null; } \
    > "$DIAG/mixxx26-fehler-$(date '+%F_%H%M%S').txt" 2>/dev/null
  exit 1
}

# „mixxx --version“ ohne Bildschirm; die Ausgabe beginnt mit einer Leerzeile, darum die erste Zeile mit „Mixxx“
version_von() { QT_QPA_PLATFORM=offscreen HOME="${HOME:-/root}" "$1" --version 2>/dev/null | grep -m1 -i "mixxx"; }

holen() { curl -fsSL --retry 3 --retry-delay 3 --connect-timeout 20 "$@"; }

# ------------------------------------------------------------------ Weg 1: fertiges Paket
fertig_laden() {
  echo "WEG fertig"
  echo "PHASE f-suchen"
  mkdir -p "$ZW"; rm -rf "$PREFIX.neu"
  holen -o "$ZW/stand.txt" "$URL/stand.txt" 2>"$ZW/.fehler" || {
    # 404 = für dieses System gibt es (noch) kein Paket; alles andere = kein Netz
    if grep -q -E "404|Couldn't open file|No such file" "$ZW/.fehler"; then echo "HINWEIS Kein fertiges Paket für dieses System ($(system))"; return 2; fi
    fehler "Kein Internet oder GitHub nicht erreichbar"
  }
  grep -q "^system=$(system | sed 's/ aarch64$/ arm64/')\$" "$ZW/stand.txt" || { echo "HINWEIS Das fertige Paket passt nicht zu diesem System ($(system))"; return 2; }
  holen -o "$ZW/soll.sha256" "$URL/$PAKET.sha256" || fehler "Kein Internet oder GitHub nicht erreichbar"
  holen -o "$ZW/pakete.txt" "$URL/pakete.txt" || fehler "Kein Internet oder GitHub nicht erreichbar"
  SOLL=$(tr -d '[:space:]' < "$ZW/soll.sha256")
  echo "Stand: $(tr '\n' ' ' < "$ZW/stand.txt")"

  echo "PHASE f-laden"
  FREI=$(df -Pk "$ZW" | awk 'NR==2{print $4}'); FREI_OPT=$(df -Pk "$(dirname "$PREFIX")" | awk 'NR==2{print $4}')
  [ "${FREI:-0}" -lt 400000 ] || [ "${FREI_OPT:-0}" -lt 900000 ] && fehler "Zu wenig Platz auf der Karte (mind. 1 GB frei nötig) – unter „Speicher“ Platz schaffen"
  # Rest eines abgebrochenen Downloads nur weiterverwenden, wenn er zum selben Paket gehört
  [ "$(cat "$ZW/teil.sha256" 2>/dev/null)" = "$SOLL" ] || rm -f "$ZW/$PAKET.teil" "$ZW/$PAKET"
  echo "$SOLL" > "$ZW/teil.sha256"
  find "$ZW" -maxdepth 1 -name "mixxx-2.6-*.tar.xz*" ! -name "$PAKET" ! -name "$PAKET.teil" -delete 2>/dev/null
  GES=$(sed -n 's/^groesse=//p' "$ZW/stand.txt")
  [ -n "$GES" ] || GES=$(curl -sIL --connect-timeout 20 "$URL/$PAKET" 2>/dev/null | tr -d '\r' | awk 'tolower($1)=="content-length:"{v=$2} END{print v+0}')
  for VERSUCH in 1 2; do
    if [ ! -f "$ZW/$PAKET" ]; then
      [ -f "$ZW/$PAKET.teil" ] && echo "HINWEIS Abgebrochener Download wird fortgesetzt"
      curl -fsSL -C - --retry 5 --retry-delay 5 --connect-timeout 20 -o "$ZW/$PAKET.teil" "$URL/$PAKET" &
      CP=$!
      while kill -0 $CP 2>/dev/null; do
        DA=$(stat -c %s "$ZW/$PAKET.teil" 2>/dev/null || echo 0)
        if [ "${GES:-0}" -gt 0 ] 2>/dev/null; then echo "LADEN $(( DA * 100 / GES )) $(( DA / 1048576 )) $(( GES / 1048576 ))"; else echo "LADEN 0 $(( DA / 1048576 )) 0"; fi
        sleep "${ZS_M26_TAKT:-2}"
      done
      # (ein schon vollständiger Rest lässt curl scheitern – dann zählt die Prüfsumme)
      wait $CP || [ "$(sha256sum "$ZW/$PAKET.teil" 2>/dev/null | cut -d' ' -f1)" = "$SOLL" ] \
        || fehler "Download abgebrochen (Internet?) – nochmal tippen setzt ihn fort"
      mv "$ZW/$PAKET.teil" "$ZW/$PAKET"
    fi
    [ "$(sha256sum "$ZW/$PAKET" | cut -d' ' -f1)" = "$SOLL" ] && break
    echo "HINWEIS Paket beschädigt – wird neu geladen"; rm -f "$ZW/$PAKET"
    [ "$VERSUCH" = 2 ] && fehler "Das geladene Paket ist beschädigt (Prüfsumme falsch)"
  done
  echo "LADEN 100 0 0"

  echo "PHASE f-pakete"
  # nur ordentliche Paketnamen annehmen
  LISTE=$(grep -E '^[a-z0-9][a-z0-9.+-]+$' "$ZW/pakete.txt" | tr '\n' ' ')
  if [ -z "$ZS_M26_OHNE_APT" ]; then
    export DEBIAN_FRONTEND=noninteractive
    # ohne „APT::Status-Fd=1“: damit scheitern Pakete, die beim Einrichten etwas ausgeben (fontconfig: „printf: I/O error“)
    AO="-o Dpkg::Use-Pty=0"
    LANG=C apt-get install -y --no-install-recommends $AO $LISTE \
      || { apt-get update $AO; LANG=C apt-get install -y --no-install-recommends $AO $LISTE; } \
      || fehler "Pakete für Mixxx 2.6 ließen sich nicht installieren"
  fi

  echo "PHASE f-auspacken"
  mkdir -p "$PREFIX.neu"
  tar -C "$PREFIX.neu" --strip-components=1 -xJf "$ZW/$PAKET" || { rm -rf "$PREFIX.neu"; fehler "Paket ließ sich nicht auspacken"; }

  echo "PHASE f-probe"
  FEHLT=$(ldd "$PREFIX.neu/bin/mixxx" 2>&1 | grep "not found" | awk '{print $1}' | tr '\n' ' ')
  [ -n "$FEHLT" ] && { rm -rf "$PREFIX.neu"; echo "error: fehlende Bibliotheken: $FEHLT"; fehler "Dem fertigen Paket fehlen Bibliotheken auf diesem System"; }
  V=$(version_von "$PREFIX.neu/bin/mixxx")
  [ -n "$V" ] || { echo "error: Startprobe: $(QT_QPA_PLATFORM=offscreen "$PREFIX.neu/bin/mixxx" --version 2>&1 | tail -n 3 | tr '\n' ' ')"
                   rm -rf "$PREFIX.neu"; fehler "Das fertige Mixxx 2.6 startet auf diesem System nicht"; }
  # tauschen: die alte Fassung erst weg, wenn die neue steht
  rm -rf "$PREFIX.alt"; [ -e "$PREFIX" ] && mv "$PREFIX" "$PREFIX.alt"
  mv "$PREFIX.neu" "$PREFIX" || { [ -e "$PREFIX.alt" ] && mv "$PREFIX.alt" "$PREFIX"; fehler "Einbau nach $PREFIX gescheitert"; }
  rm -rf "$PREFIX.alt"
  # aufräumen: Installationsdatei und (falls vorhanden) der Quellcode vom Selbstbau – mehrere GB
  rm -rf "$ZW" "$QUELLE" /tmp/zynsimple-mixxx26.log
  echo "FERTIG $V"
  return 0
}

# ------------------------------------------------------------------ Weg 2: selbst bauen
selbst_bauen() {
  echo "WEG bauen"
  echo "PHASE platz"
  FREI=$(df -Pk "$DATEN" | awk 'NR==2{print $4}')
  [ "${FREI:-0}" -lt 6000000 ] && fehler "Zu wenig Platz auf der SD-Karte (mind. 6 GB frei nötig)"
  echo "PHASE quelle"
  if [ -d "$QUELLE/.git" ]; then
    git -C "$QUELLE" fetch --progress --depth 1 origin 2.6 && git -C "$QUELLE" reset --hard FETCH_HEAD
  else
    rm -rf "$QUELLE"; git clone --progress --depth 1 --branch 2.6 https://github.com/mixxxdj/mixxx "$QUELLE"
  fi || fehler "Quellcode nicht ladbar (Internet?)"
  echo "PHASE pakete"
  export DEBIAN_FRONTEND=noninteractive
  command -v sudo >/dev/null || apt-get install -y -q sudo
  (cd "$QUELLE" && LANG=C bash tools/debian_buildenv.sh setup) || fehler "Bau-Pakete ließen sich nicht installieren"
  apt-get install -y -q --no-install-recommends libavformat-dev libavcodec-dev libavutil-dev libswresample-dev 2>/dev/null
  echo "PHASE konfigurieren"
  # ENGINEPRIME=OFF: der Denon-Export (libdjinterop) lässt sich unter trixie nicht übersetzen – daran scheiterte der Bau bis 6.72
  cmake -S "$QUELLE" -B "$QUELLE/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DOPTIMIZE=native -DFFMPEG=ON -DSTEM=ON -DBATTERY=OFF -DQT6=ON -DENGINEPRIME=OFF || fehler "Konfigurieren (cmake) gescheitert"
  echo "PHASE bauen"
  MEM=$(awk '/MemTotal/{print int($2/1024/1024)}' /proc/meminfo); J=2; [ "${MEM:-4}" -ge 7 ] && J=3
  if ! nice -n 15 cmake --build "$QUELLE/build" --parallel $J; then
    # zweiter Anlauf einzeln: hilft, wenn der Speicher knapp war, und zeigt sonst die Fehlerstelle ohne Durcheinander
    echo "HINWEIS Bau abgebrochen – zweiter Anlauf mit einer Datei gleichzeitig"
    nice -n 15 cmake --build "$QUELLE/build" --parallel 1 || fehler "Bau abgebrochen"
  fi
  echo "PHASE installieren"
  cmake --install "$QUELLE/build" || fehler "Installation gescheitert"
  rm -rf "$QUELLE/build/CMakeFiles" "$ZW" 2>/dev/null
  echo "FERTIG $(version_von "$PREFIX/bin/mixxx")"
}

{
  echo "START $(date '+%F %T') · $(system)"
  [ -e "$AUFTRITT" ] && { echo "FEHLER Auftritts-Modus ist an – erst ausschalten, dann einbauen"; exit 1; }
  if [ -n "$ZS_M26_NUR_BAUEN" ]; then selbst_bauen; else fertig_laden; [ $? = 2 ] && selbst_bauen; fi
} > "$MLOG" 2>&1
tail -1 "$MLOG"
