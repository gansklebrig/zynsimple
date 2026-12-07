#!/usr/bin/env python3
"""📱 Zentrale am Handy: Layout-Prüfung aller Seiten in beiden Handy-Ansichten (Fächer unten · Start-Kacheln),
auf zwei Handy-Größen, mit und ohne die Knöpfe der Android-App (⇄ Verbindung, ⬇ App-Update).

Geprüft wird je Seite:
- nichts ragt seitlich heraus,
- jeder sichtbare Knopf/Link/Schalter lässt sich antippen: in die Mitte gescrollt liegt nichts anderes darüber
  (kein schwebender Knopf, keine Fächer-Leiste, keine Kopfzeile),
- Knöpfe sind groß genug zum Tippen (mindestens 32 px hoch),
- kein JavaScript-Fehler.
Aufruf: python3 tests/zentrale_handy_layout_test.py   (braucht Playwright + Chromium, sonst übersprungen)"""
import os
import shutil
import sys
import tempfile
import threading

T = tempfile.mkdtemp(prefix="zentrale-layout-")
for k, v in dict(ZS_STEMS_LISTE="stems-liste.json", ZS_AUFTRITT="auftritt-modus", ZG_DATEN=".",
                 ZG_EIGENES_WLAN="eigenes-wlan.json", ZG_EIGENES_WLAN_STAND="eigenes-wlan-stand.json",
                 ZG_MIDI_WEG="midi-weg.json", ZG_MIDI_AKTIV="aktiv.json", ZG_CHECK_LOG="check.log",
                 ZS_UPDATE_PROTOKOLL="update.log", ZS_UPDATE_INSTALL_LOG="update-install.log",
                 ZS_SPIELT="spielt", ZS_DT_MARKE="dt").items():
    os.environ.setdefault(k, os.path.join(T, v))
os.environ["ZS_OHNE_FAEDEN"] = "1"
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))

fehler = 0


def pruef(text, ok):
    global fehler
    print(("✓    " if ok else "✗    ") + text)
    if not ok:
        fehler += 1


browser = os.environ.get("ZS_CHROME") or next((shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser")
                                                if shutil.which(n)), None)
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
if sync_playwright is None:
    print("–    Playwright fehlt: Layout-Prüfung übersprungen")
    sys.exit(0)

import zentrale as z  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

STATUS = {"version": "test", "modus": "mischpult", "zeit": 0, "geraet": {"name": "zynthian"}, "auftritt": False}
z.status = lambda: dict(STATUS)
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{srv.server_port}"

# Was die Android-App (android/…/MainActivity.java, ZUSATZ) in die Seite schreibt – hier nachgestellt.
APP_JAVA = open(os.path.join(HIER, "..", "android", "app", "src", "main", "java", "de", "gans", "zentrale",
                             "MainActivity.java"), encoding="utf-8").read()
ZUSATZ = APP_JAVA.split("ZUSATZ =", 1)[1].split(";\n", 1)[0]
ZUSATZ = "".join(s[1:-1].encode("utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8")
                 for s in __import__("re").findall(r'"(?:[^"\\]|\\.)*"', ZUSATZ))
APP_ATTRAPPE = ("window.ZentraleApp={startseite:function(){window.__start=1},updateStarten:function(){},"
                "updateStand:function(){return JSON.stringify({neu:'1.9'})},unterwegsMerken:function(){},"
                "boteZynthian:function(){}};")

# Ein Element gilt als verdeckt, wenn an seiner Mitte (in die Mitte des Bildes gescrollt) etwas anderes liegt,
# das weder es selbst, noch ein Kind, noch ein Vorfahr ist.
PRUEFEN = r"""() => {
  const aus = [];
  const sicht = e => { const s = getComputedStyle(e), r = e.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 2 && r.height > 2 && e.offsetParent !== null
      || (s.position === 'fixed' && r.width > 2); };
  const breite = document.documentElement.scrollWidth, vw = innerWidth;
  if (breite > vw + 1) aus.push({art: 'breit', was: breite + ' px statt ' + vw});
  const ziele = [...document.querySelectorAll('button, a[href], input, select, summary, [data-geh], [data-mob], [data-mobg]')]
    .filter(e => sicht(e) && !e.closest('[hidden]') && !e.closest('#weg') && !e.closest('#toast')
      && !e.closest('#auswahl') && !e.closest('#spieler') && !e.closest('details:not([open]) > :not(summary)')
      && !e.closest('#s-mischpult') && !e.closest('iframe'));
  const name = e => (e.id ? '#' + e.id + ' ' : '') + (e.innerText || e.value || e.title || e.getAttribute('aria-label') || e.tagName).trim().slice(0, 40);
  for (const e of ziele) {
    if (e.type === 'hidden' || e.type === 'file') continue;
    e.scrollIntoView({block: 'center', inline: 'nearest'});
    const r = e.getBoundingClientRect();
    if (r.width < 3 || r.height < 3) continue;
    // nur die sichtbare Fläche (z. B. in seitlich scrollenden Kästen) zählt
    const x = Math.min(Math.max(r.left + r.width / 2, 1), vw - 2), y = Math.min(Math.max(r.top + r.height / 2, 1), innerHeight - 2);
    const oben = document.elementFromPoint(x, y);
    if (oben && oben !== e && !e.contains(oben) && !oben.contains(e) && !(e.tagName === 'INPUT' && oben.tagName === 'LABEL' && oben.control === e)
        && !(oben.tagName === 'LABEL' && oben.contains(e)))
      aus.push({art: 'verdeckt', was: name(e) + ' ← ' + name(oben)});
    if (r.right > vw + 1 && !e.closest('.seitlich')) {
      let s = e.parentElement, scrollt = false;
      while (s && s !== document.body) { if (s.scrollWidth > s.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(s).overflowX)) { scrollt = true; break; } s = s.parentElement; }
      if (!scrollt) aus.push({art: 'rechts raus', was: name(e)});
    }
    if (e.tagName === 'BUTTON' && r.height < 32 && !e.closest('table') && !e.closest('.klein-ok'))
      aus.push({art: 'klein', was: name(e) + ' ' + Math.round(r.height) + ' px'});
  }
  return aus;
}"""


def seiten_von(seite):
    return seite.evaluate("MOB_GRUPPEN.flatMap(g => g.seiten.map(x => x[0])).filter(s => s[0] !== '@')")


GROESSEN = [(360, 740), (412, 915)]
with sync_playwright() as pw:
    br = pw.chromium.launch(**({"executable_path": browser} if browser else {}), headless=True, args=["--no-sandbox"])
    for app in (False, True):
        for (bw, bh) in GROESSEN:
            for layout in ("faecher", "kacheln"):
                ctx = br.new_context(viewport={"width": bw, "height": bh}, is_mobile=True, has_touch=True)
                seite = ctx.new_page()
                js = []
                seite.on("pageerror", lambda ex: js.append(str(ex)))
                seite.add_init_script("try{localStorage.setItem('zs_handy_layout','%s')}catch(e){}" % layout
                                      + (APP_ATTRAPPE if app else ""))
                seite.goto(B + "/")
                seite.wait_for_timeout(600)
                if app:
                    seite.evaluate(ZUSATZ)
                    seite.wait_for_timeout(100)
                if app:
                    wo_k = seite.evaluate("(() => { const k = document.getElementById('app-knopf'), u = document.getElementById('app-update');"
                                          " return [k && k.parentElement.id, k && getComputedStyle(k).position, u && u.parentElement.tagName,"
                                          " u && getComputedStyle(u).position]; })()")
                    pruef(f"App {bw} {layout}: ⇄ sitzt in der Kopfzeile, ⬇ App-Update als Leiste im Inhalt ({wo_k})",
                          wo_k == ["mob-kopf", "static", "MAIN", "static"])
                    seite.click("#app-knopf")
                    pruef(f"App {bw} {layout}: ⇄ führt weiter zur Verbindungs-Suche", seite.evaluate("window.__start") == 1)
                namen = (["start"] if layout == "kacheln" else []) + seiten_von(seite)
                probleme = {}
                for s in namen:
                    if s == "mischpult":
                        continue
                    seite.evaluate(f"geh('{s}')")
                    seite.wait_for_timeout(250)
                    for p in seite.evaluate(PRUEFEN):
                        probleme.setdefault(s, []).append(p["art"] + ": " + p["was"])
                    # ganz nach unten gescrollt: der letzte Inhalt darf nicht unter Leiste oder Knopf liegen
                    unten = seite.evaluate("""() => { const m = document.querySelector('main'); m.scrollTop = m.scrollHeight;
                      const s = document.querySelector('.seite.an'); if (!s) return null;
                      const r = s.getBoundingClientRect(); let deck = innerHeight;
                      for (const id of ['mob-faecher', 'app-knopf', 'app-update']) { const e = document.getElementById(id);
                        if (e && getComputedStyle(e).position === 'fixed' && getComputedStyle(e).display !== 'none') deck = Math.min(deck, e.getBoundingClientRect().top); }
                      return Math.round(deck - r.bottom); }""")
                    if unten is not None and unten < 0:
                        probleme.setdefault(s, []).append(f"unten verdeckt: {-unten} px")
                if os.environ.get("ZS_LAYOUT_BILDER"):
                    os.makedirs(os.environ["ZS_LAYOUT_BILDER"], exist_ok=True)
                    seite.evaluate("geh('%s')" % ("start" if layout == "kacheln" else "uebersicht"))
                    seite.evaluate("document.querySelector('main').scrollTop = 1e6")
                    seite.wait_for_timeout(200)
                    seite.screenshot(path=os.path.join(os.environ["ZS_LAYOUT_BILDER"], f"{layout}-{bw}-{'app' if app else 'web'}.png"))
                wo = f"{'App' if app else 'Browser'} {bw}×{bh} {('Fächer' if layout == 'faecher' else 'Kacheln')}"
                for s, ps in probleme.items():
                    for p in sorted(set(ps))[:12]:
                        print("       ", s, "→", p)
                pruef(f"{wo}: {len(namen)} Seiten ohne Überlappung, Überlauf oder Mini-Knöpfe", not probleme)
                pruef(f"{wo}: keine JavaScript-Fehler", not js or print("       ", js[:3]))
                ctx.close()
    br.close()

print("\n" + ("Alles in Ordnung." if not fehler else f"{fehler} Fehler."))
sys.exit(1 if fehler else 0)
