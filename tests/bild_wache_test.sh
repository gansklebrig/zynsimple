#!/bin/bash
# Prüft bild_pruefen aus dj/zynsimple-wache.sh mit Attrappen (xset, Xorg-Prozess, /sys/class/backlight, cpufreq):
# Sind Bildschirmschoner/DPMS wieder an, das Hintergrundlicht aus oder der Prozessor auf Sparflamme (so hinterlässt
# es das Energiesparen des Zynthian), schaltet die Wache alles wieder an und sagt, was los war (Zeile BILD im Protokoll).
# Hat jemand „Bild aus nach …“ gewählt (Marke .bild-darf-aus), lässt sie alles in Ruhe.
set -u
HIER="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fehler=0
pruef() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FEHLER $1"; echo "   ist:  $2"; echo "   soll: $3"; fehler=$((fehler + 1)); fi; }
enthaelt() { case "$2" in *"$3"*) echo "ok   $1" ;; *) echo "FEHLER $1"; echo "   in: $2"; echo "   fehlt: $3"; fehler=$((fehler + 1)) ;; esac; }

# Attrappe xset: merkt sich die Aufrufe; „q“ liefert den Zustand aus $T/zustand
mkdir -p "$T/bin"
cat > "$T/bin/xset" <<'X'
#!/bin/bash
echo "$DISPLAY|$XAUTHORITY|$*" >> "$XSET_LOG"
case "$*" in
  q) cat "$XSET_ZUSTAND" ;;
  "s off -dpms s noblank") printf 'Screen Saver:\n  prefer blanking:  no    allow exposures:  yes\n  timeout:  0    cycle:  600\nDPMS (Energy Star):\n  Standby: 600    Suspend: 600    Off: 600\n  DPMS is Disabled\n' > "$XSET_ZUSTAND" ;;
esac
exit 0
X
chmod +x "$T/bin/xset"
export PATH="$T/bin:$PATH" XSET_LOG="$T/xset.log" XSET_ZUSTAND="$T/zustand"
pgrep() { echo "812 /usr/lib/xorg/Xorg :0 vt1 -keeptty -auth /tmp/serverauth.Ab12 -nocursor"; }

DIR="$T"
eval "$(sed -n '/^BILD_MARKE=/,/^BILD_CPU=/p' "$HIER/dj/zynsimple-wache.sh")"
eval "$(sed -n '/^bild_x() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
eval "$(sed -n '/^bild_pruefen() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
BILD_MARKE="$T/.bild-darf-aus"; BILD_LICHT="$T/backlight"; BILD_CPU="$T/cpu"

zustand_schlecht() {
  printf 'Screen Saver:\n  prefer blanking:  yes    allow exposures:  yes\n  timeout:  600    cycle:  600\nDPMS (Energy Star):\n  Standby: 600    Suspend: 600    Off: 600\n  DPMS is Enabled\n  Monitor is Off\n' > "$T/zustand"
  mkdir -p "$T/backlight/11-0045" "$T/cpu/cpu0/cpufreq" "$T/cpu/cpu1/cpufreq"
  echo 1 > "$T/backlight/11-0045/bl_power"; echo 0 > "$T/backlight/11-0045/brightness"; echo 31 > "$T/backlight/11-0045/max_brightness"
  echo powersave > "$T/cpu/cpu0/cpufreq/scaling_governor"; echo powersave > "$T/cpu/cpu1/cpufreq/scaling_governor"
  : > "$T/xset.log"
}

# 1) Energiesparen des Zynthian hat zugeschlagen → alles wieder an
zustand_schlecht
aus=$(bild_pruefen)
enthaelt "DPMS erkannt" "$aus" "DPMS an"
enthaelt "Bildschirm aus erkannt" "$aus" "Bildschirm war aus"
enthaelt "Schoner erkannt" "$aus" "Bildschirmschoner nach 600 s"
enthaelt "Hintergrundlicht erkannt" "$aus" "Hintergrundlicht aus (bl_power=1)"
enthaelt "Helligkeit 0 erkannt" "$aus" "Helligkeit 0 (jetzt 31)"
enthaelt "Sparflamme erkannt" "$aus" "Prozessor auf Sparflamme"
enthaelt "Wache setzt DPMS zurück (s off -dpms s noblank)" "$(cat "$T/xset.log")" ":0|/tmp/serverauth.Ab12|s off -dpms s noblank"
enthaelt "Bildschirm wieder eingeschaltet" "$(cat "$T/xset.log")" "dpms force on"
pruef "Hintergrundlicht an" "$(cat "$T/backlight/11-0045/bl_power")" "0"
pruef "Helligkeit voll" "$(cat "$T/backlight/11-0045/brightness")" "31"
pruef "Prozessor wieder auf Leistung" "$(cat "$T/cpu/cpu0/cpufreq/scaling_governor") $(cat "$T/cpu/cpu1/cpufreq/scaling_governor")" "performance performance"
pruef "Sparflamme nur einmal genannt" "$(echo "$aus" | grep -o Sparflamme | wc -l)" "1"

# 2) Danach ist alles gut → nichts zu melden, kein zweites Umschalten
: > "$T/xset.log"
aus=$(bild_pruefen)
pruef "alles an: keine Meldung" "$aus" ""
pruef "alles an: nur nachgesehen (xset q)" "$(cut -d'|' -f3 "$T/xset.log" | tr '\n' ' ')" "q "

# 3) „Bild aus nach …“ gewählt → Wache lässt alles in Ruhe
zustand_schlecht; echo 30 > "$BILD_MARKE"
aus=$(bild_pruefen)
pruef "gewählt: keine Meldung" "$aus" ""
pruef "gewählt: xset nicht angefasst" "$(cat "$T/xset.log")" ""
pruef "gewählt: Licht bleibt, wie es ist" "$(cat "$T/backlight/11-0045/bl_power")" "1"
rm -f "$BILD_MARKE"

# 4) Kein X-Server (zwischen zwei Programmen) → kein xset, Licht wird trotzdem geprüft
pgrep() { return 1; }
zustand_schlecht
aus=$(bild_pruefen)
pruef "ohne X: kein xset" "$(cat "$T/xset.log")" ""
enthaelt "ohne X: Hintergrundlicht trotzdem an" "$aus" "Hintergrundlicht aus"

# 5) Die Schleife ruft die Prüfung auf und schreibt die Zeile BILD
grep -q 'b=$(bild_pruefen)' "$HIER/dj/zynsimple-wache.sh" && grep -q 'BILD war aus' "$HIER/dj/zynsimple-wache.sh" \
  && echo "ok   Wache prüft jede Minute und protokolliert BILD" || { echo "FEHLER Aufruf in der Schleife fehlt"; fehler=$((fehler + 1)); }
bash -n "$HIER/dj/zynsimple-wache.sh" || fehler=$((fehler + 1))

[ "$fehler" -eq 0 ] && echo "Bild-Wache-Test: alles in Ordnung" || echo "$fehler Fehler"
exit "$fehler"
