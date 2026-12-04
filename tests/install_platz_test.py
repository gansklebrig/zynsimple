#!/usr/bin/env python3
"""install.sh bei voller Karte: Platz wird vorher geprüft (min. 3× Größe), die neue Fassung entsteht erst in
zynsimple.neu / dj.neu und wird per mv getauscht. Geht Kopieren mittendrin schief, bleibt die alte Version heil.
Ohne Root, ohne tmpfs: Attrappen für df (meldet „fast voll“) und cp (scheitert mitten im Kopieren von dj).
Schreibt nur in einen Testordner (nie unter /zynthian).  Aufruf: python3 tests/install_platz_test.py"""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="install-platz-test-")
DEST = os.path.join(T, "zynthian-my-data", "zynsimple")
BIN = os.path.join(T, "bin")
os.makedirs(DEST)
os.makedirs(BIN)
fehler = 0


def pruef(text, ok, mehr=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not mehr else f"   [{mehr}]"))
    fehler += 0 if ok else 1


def attrappe(name, text):
    p = os.path.join(BIN, name)
    with open(p, "w") as f:
        f.write(text)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)


ECHT_CP, ECHT_DF = shutil.which("cp"), shutil.which("df")
# df: meldet nur 1 MB frei, solange die Datei „voll“ da ist
attrappe("df", f"""#!/bin/bash
if [ -f "{T}/voll" ]; then echo "Filesystem 1024-blocks Used Available Capacity Mounted on"; echo "/dev/mmcblk0p3 100000 99000 1000 99% /"; exit 0; fi
exec {ECHT_DF} "$@"
""")
# cp: scheitert mitten im Kopieren von dj (ein Teil liegt schon da), solange „cp-kaputt“ da ist
attrappe("cp", f"""#!/bin/bash
ZIEL="${{@: -1}}"
if [ -f "{T}/cp-kaputt" ] && [[ "$ZIEL" == *dj.neu ]]; then
    mkdir -p "$ZIEL" && {ECHT_CP} "$2/zentrale.py" "$ZIEL/" 2>/dev/null
    echo "cp: Schreibfehler: Auf dem Gerät ist kein Speicherplatz mehr verfügbar" >&2; exit 1
fi
exec {ECHT_CP} "$@"
""")

subprocess.run([sys.executable, "-m", "venv", "--without-pip", os.path.join(T, "venv")], check=True)
PY = os.path.join(T, "venv", "bin", "python3")
ENV = dict(os.environ, ZS_DIR=DEST, PYTHON=PY, ZS_NO_RESTART="1", ZS_OHNE_SYSTEM="1", ZS_RF_OHNE_SYSTEM="1",
           ZS_DIAG_ORDNER=os.path.join(T, "diag"), ZS_HERZSCHLAG=os.path.join(T, "herz"), ZS_RF_ZENTRALE="",
           ZS_AUFTRITT=os.path.join(T, "auftritt"), PATH=BIN + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"))
ENV.pop("PYTHONPATH", None)


def fassung(version):
    src = os.path.join(T, f"quelle-{version}")
    os.makedirs(src)
    for n in ("zynsimple", "dj"):
        shutil.copytree(os.path.join(HIER, n), os.path.join(src, n), ignore=shutil.ignore_patterns("__pycache__"))
    for n in ("zynsimple_boot.py", "install.sh", "uninstall.sh", "ANLEITUNG.md"):
        shutil.copy(os.path.join(HIER, n), src)
    with open(os.path.join(src, "VERSION"), "w") as f:
        f.write(version + "\n")
    with open(os.path.join(src, "zynsimple", "kennung.txt"), "w") as f:
        f.write(version)
    return src


def installieren(src):
    r = subprocess.run(["bash", os.path.join(src, "install.sh")], env=ENV, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def fingerabdruck():
    """Prüfsumme über zynsimple/, dj/ und die Dateien daneben – ohne __pycache__"""
    h = hashlib.sha256()
    for wurzel in ("zynsimple", "dj"):
        for d, ds, fs in sorted(os.walk(os.path.join(DEST, wurzel))):
            ds[:] = sorted(x for x in ds if x != "__pycache__")
            for f in sorted(fs):
                if f.endswith(".pyc"):
                    continue
                p = os.path.join(d, f)
                h.update(os.path.relpath(p, DEST).encode())
                h.update(open(p, "rb").read())
    for f in ("zynsimple_boot.py", "install.sh", "VERSION"):
        h.update(open(os.path.join(DEST, f), "rb").read())
    return h.hexdigest()


def lesen(*teile):
    try:
        return open(os.path.join(DEST, *teile)).read().strip()
    except OSError:
        return None


def reste():
    return sorted(n for n in os.listdir(DEST) if n.endswith((".neu", ".alt")))


A, B, C = fassung("8.200"), fassung("8.201"), fassung("8.202")
rc, aus = installieren(A)
pruef("A installiert", rc == 0 and lesen("VERSION") == "8.200" and "Fertig! Version 8.200" in aus, aus[-500:])
vorher = fingerabdruck()

# 1) zu wenig Platz: klarer Abbruch, nichts angefasst
open(os.path.join(T, "voll"), "w").close()
rc, aus = installieren(B)
os.remove(os.path.join(T, "voll"))
pruef("fast volle Karte: Abbruch mit „Zu wenig Platz – nichts geändert“", rc != 0 and "Zu wenig Platz – nichts geändert" in aus, aus[-400:])
pruef("fast volle Karte: alte Version unverändert, keine Reste, kein „Fertig!“",
      fingerabdruck() == vorher and lesen("zynsimple", "kennung.txt") == "8.200" and not reste() and "Fertig!" not in aus, reste())

# 2) cp scheitert mittendrin: alte Version bleibt intakt
open(os.path.join(T, "cp-kaputt"), "w").close()
rc, aus = installieren(B)
os.remove(os.path.join(T, "cp-kaputt"))
pruef("Kopieren scheitert mittendrin: Abbruch „nichts geändert“", rc != 0 and "nichts geändert" in aus and "Fertig!" not in aus, aus[-400:])
pruef("Kopieren scheitert mittendrin: alte Version unverändert (Dateien, VERSION), keine .neu-Reste",
      fingerabdruck() == vorher and lesen("VERSION") == "8.200" and not reste(), reste())
pruef("Kopieren scheitert mittendrin: keine Update-Prüfung scharf", lesen("update-probe.json") is None)

# 3) gesundes Update: getauscht, Vorversion gesichert, keine Reste
rc, aus = installieren(B)
pruef("B installiert (Tausch per mv)", rc == 0 and lesen("VERSION") == "8.201" and lesen("zynsimple", "kennung.txt") == "8.201"
      and os.path.isfile(os.path.join(DEST, "dj", "zentrale.py")), aus[-500:])
pruef("B: Vorversion A in .vorher, keine .neu/.alt-Reste", lesen(".vorher", "VERSION") == "8.200"
      and lesen(".vorher", "zynsimple", "kennung.txt") == "8.200" and not reste(), reste())

# 4) halber Tausch von früher (Strom weg zwischen den beiden mv) → repariert sich beim nächsten Aufruf
os.rename(os.path.join(DEST, "zynsimple"), os.path.join(DEST, "zynsimple.alt"))
os.makedirs(os.path.join(DEST, "dj.neu"))
rc, aus = installieren(C)
pruef("halber Tausch: repariert, danach C installiert", rc == 0 and "Halbes Update repariert: zynsimple" in aus
      and lesen("zynsimple", "kennung.txt") == "8.202" and lesen(".vorher", "zynsimple", "kennung.txt") == "8.201" and not reste(), aus[-500:])

# 5) install.sh: Dienste, Altlasten und .update_fertig dürfen die Installation nicht abbrechen
s = open(os.path.join(HIER, "install.sh"), encoding="utf-8").read()
pruef("install.sh: daemon-reload, enable, restart, altlasten.sh und .update_fertig mit „|| true“",
      "systemctl daemon-reload || true" in s and ">/dev/null 2>&1 || true\n    # Selbstheilung" in s
      and 'zynsimple-leistung.service >/dev/null 2>&1 || true' in s and 'altlasten.sh" "$DEST" 2>/dev/null || true' in s
      and '.update_fertig"; } 2>/dev/null || true' in s and "systemctl restart zynthian || true" in s)

shutil.rmtree(T, ignore_errors=True)
print("\nInstall-Platz-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
