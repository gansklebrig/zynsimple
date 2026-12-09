# -*- coding: utf-8 -*-
"""ZynSimple – kleiner Webserver für Handy/Tablet."""

import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("zynsimple")

WWW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "www")


def make_handler(bridge, pin):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ZynSimple/1.0"

        def log_message(self, fmt, *args):  # leise
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self):
            if not pin:
                return True
            if self.client_address and self.client_address[0] in ("127.0.0.1", "::1"):
                return True                               # vom Gerät selbst (z. B. der ♪-Knopf oben rechts)
            return self.headers.get("X-Zynsimple-Pin", "") == str(pin)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                try:
                    with open(os.path.join(WWW, "index.html"), "rb") as f:
                        self._send(200, f.read(), "text/html; charset=utf-8")
                except OSError:
                    self._send(500, "index.html fehlt", "text/plain; charset=utf-8")
            elif path == "/api/state":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    data = bridge.snapshot()
                    data["pin"] = bool(pin)
                    try:
                        from . import VERSION
                        data["app_version"] = VERSION
                    except Exception:
                        pass
                    self._send(200, data)
                except Exception as e:
                    self._send(500, {"error": str(e)})
            elif path == "/api/imres":
                from . import imres
                self._send(200, imres.status())
            elif path == "/api/dj":
                from . import dj
                st = dj.status()
                try:
                    with open(dj.INSTALL_LOG, encoding="utf-8", errors="replace") as f:
                        st["log"] = [z.rstrip() for z in f.readlines()[-3:]]
                except OSError:
                    st["log"] = []
                st["import"] = dj.import_stand()
                st["samba"] = dj.samba_an()
                st["mixxx26"] = dj.mixxx26_da()
                m = dj.mixxx26_stand()
                g = [w for _, w in m["schritte"]]
                st["mixxx26_bau"] = {"laeuft": m["laeuft"], "fehler": m["fehler"], "detail": m["detail"], "grund": m.get("grund", ""),
                                     "schritt": m["schritte"][m["schritt"]][0],
                                     "prozent": int(100 * (sum(g[:m["schritt"]]) + g[m["schritt"]] * m["teil"]) / sum(g))}
                st["stems"] = dj.stems_status()
                st["diagnose"] = dj.diagnose_status()
                try:
                    with open("/tmp/zynsimple-analyse.json", encoding="utf-8") as f:
                        st["analyse"] = json.load(f)
                except Exception:
                    st["analyse"] = None
                if not st["stems"]["bereit"]:
                    si = dj.stems_install_stand()
                    st["stems"]["install"] = {"laeuft": si["laeuft"], "detail": si["detail"], "fehler": si["fehler"]}
                st["stems"]["an"] = bool(bridge.settings.get("dj_stems", True))
                try:
                    from . import takt, helfer
                    st["takt"] = takt.quelle_text(bridge.settings)
                    st["auftritt"] = helfer.auftritt_info()
                    st["strom"] = helfer.strom()
                except Exception:
                    pass
                self._send(200, st)
            elif path == "/import":
                with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "www",
                                       "import.html"), "rb") as f:
                    self._send(200, f.read().replace(b"__MODUS__", b"zynthian"), "text/html; charset=utf-8")
            elif path in ("/api/stick", "/api/stick/stand"):
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                from . import dj
                try:
                    if path == "/api/stick/stand":
                        return self._send(200, dj.stick_modul().import_stand())
                    from urllib.parse import parse_qs
                    q = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                    self._send(200, dj.stick_modul().liste(q.get("pfad", [""])[0] or None))
                except Exception as e:
                    self._send(200, {"fehler": str(e)})
            elif path == "/speicher":
                with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj", "www",
                                       "speicher.html"), "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            elif path in ("/api/speicher", "/api/speicher/liste"):
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                from . import dj
                try:
                    sp = dj.speicher_modul()
                    if path == "/api/speicher":
                        return self._send(200, {"platte": sp.platte(), "bereiche": sp.bereiche("frisch" in self.path)})
                    from urllib.parse import parse_qs
                    q = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                    self._send(200, sp.liste(q.get("bereich", [""])[0], q.get("pfad", [""])[0] or None))
                except Exception as e:
                    self._send(200, {"fehler": str(e)})
            elif path == "/api/fortschritt":
                from . import fortschritt as fs
                self._send(200, fs.als_dict())
            elif path == "/datei/wache":
                # Protokoll der Wache (dieser Start + der vorige) – zum Weiterschicken bei Hängern
                teile = []
                for n in ("wache.log.vorher", "wache.log"):
                    try:
                        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), n),
                                  encoding="utf-8", errors="replace") as f:
                            teile.append(f"##### {n}\n" + "".join(f.readlines()[-1500:]))
                    except OSError:
                        pass
                roh = ("\n".join(teile) or "Noch kein Protokoll – nach dem Update einmal neu starten.").encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="zynthian-wache.txt"')
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)
            elif path == "/api/aufnahmen":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                from . import helfer
                self._send(200, {"liste": helfer.aufnahmen(), "laeuft": helfer.aufnahme_laeuft(bridge)})
            elif path in ("/datei/aufnahme", "/datei/sicherung"):
                from urllib.parse import parse_qs
                q = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "").items()}
                if pin and q.get("pin", "") != str(pin):
                    return self._send(401, {"error": "pin"})
                from . import helfer
                try:
                    if path == "/datei/sicherung":
                        body, name, ctype = helfer.sicherung_bauen(bridge), helfer.sicherung_name(), "application/zip"
                        self.send_response(200)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(len(body)))
                        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                        self.end_headers()
                        self.wfile.write(body)
                    else:
                        fp = helfer.aufnahme_pfad(q.get("f", ""))
                        size = os.path.getsize(fp)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/octet-stream")
                        self.send_header("Content-Length", str(size))
                        self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(fp)}"')
                        self.end_headers()
                        with open(fp, "rb") as f:
                            shutil.copyfileobj(f, self.wfile, 256 * 1024)
                except FileNotFoundError:
                    self._send(404, {"error": "nicht gefunden"})
            elif path == "/api/apps":
                from . import spiel
                neu = "force" in self.path
                self._send(200, {"apps": {wer: dict(spiel.stand(wer, neu), ergebnis=spiel._LAEUFT.get(wer + "/ergebnis", "")) for wer in spiel.APPS}})
            elif path == "/api/update_check":
                from . import updater
                force = "force" in self.path
                st = updater.check(bridge.settings) if force or not updater.status["checked"] else dict(updater.status)
                if not st.get("current"):
                    from . import VERSION
                    st["current"] = VERSION
                self._send(200, st)
            elif path == "/api/live":
                from urllib.parse import parse_qs
                q = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "").items()}
                try:
                    chain = bridge._chain(q["chain"])
                    pf = bridge.perform
                    x, y = pf.xy_pos(chain)
                    self._send(200, {"slots": [pf.slot_info(chain, s) for s in pf.live_slots(chain)], "xy": [x, y]})
                except Exception as e:
                    self._send(400, {"error": str(e)})
            elif path == "/api/settings":
                from . import settings as st
                self._send(200, {"items": st.items(bridge.settings), "address": st.address(bridge.settings)})
            elif path == "/api/theme":
                from . import theme
                self._send(200, theme.status())
            elif path == "/api/synth_list":
                x = bridge.extras
                self._send(200, {"tiles": x.synth_tiles(), "all": x.all_synths()})
            elif path == "/api/fx_list":
                x = bridge.extras
                self._send(200, {"tiles": x.fx_tiles(), "all": x.all_fx()})
            elif path in ("/api/fx", "/api/extras"):
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                from urllib.parse import parse_qs
                q = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "").items()}
                try:
                    x = bridge.extras
                    if path == "/api/fx":
                        self._send(200, x.fx_detail(bridge._chain(q["chain"]), int(q["fx"])))
                    else:
                        local = find_local_update()
                        self._send(200, {
                            "foot": x.foot_info(),
                            "autosave": x.autosave_info,
                            "tempo": x.tempo(),
                            "inputs": x.available_inputs(),
                            "handpan_plugins": [n[3:] for _, n in x.plan_handpan()],
                            "local_update": os.path.basename(local) if local else None,
                            "inputs_hw": x.input_levels(),
                        })
                except Exception as e:
                    self._send(400, {"error": str(e)})
            else:
                self._send(404, {"error": "nicht gefunden"})

        def do_POST(self):
            if self.path.split("?", 1)[0] == "/api/imres":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    from . import imres
                    n = min(int(self.headers.get("Content-Length", 0)), 1024)
                    req = json.loads(self.rfile.read(n) or b"{}")
                    imres.system(str(req.get("aktion", "")))
                    self._send(200, {"ok": True})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/dj":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    from . import dj, start_dj
                    n = min(int(self.headers.get("Content-Length", 0)), 1024)
                    req = json.loads(self.rfile.read(n) or b"{}")
                    aktion = str(req.get("aktion", "dj"))
                    if aktion == "dj":
                        start_dj(bridge.zyngui)
                    elif aktion in ("auftritt-merken", "auftritt-laden"):
                        from . import helfer
                        fn = helfer.auftritt_merken if aktion == "auftritt-merken" else helfer.auftritt_laden
                        return self._send(200, {"ok": True, "message": fn(bridge)})
                    elif aktion in ("diagnose-einrichten", "diagnose-jetzt", "diagnose-aus"):
                        return self._send(200, {"ok": True, "message": dj.diagnose(aktion, req)})
                    elif aktion == "import":
                        dj.import_starten()
                    elif aktion == "samba":
                        dj.samba_einrichten()
                    elif aktion == "mixxx26":
                        dj.mixxx26_starten()
                    elif aktion == "stems-einrichten":
                        dj.stems_einrichten()
                    elif aktion == "stems-umschalten":
                        from . import settings as st_
                        st_.save_intern(bridge.settings, "dj_stems", not bridge.settings.get("dj_stems", True))
                    else:
                        dj.system(aktion)
                    self._send(200, {"ok": True, "mixxx": dj.mixxx_da()})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] in ("/api/stick/summe", "/api/stick/abwaehlen", "/api/stick/import"):
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                from . import dj, start_import
                try:
                    n = min(int(self.headers.get("Content-Length", 0)), 4 * 1024 * 1024)
                    req = json.loads(self.rfile.read(n) or b"{}")
                    sm = dj.stick_modul()
                    weg = self.path.split("?", 1)[0]
                    if weg.endswith("summe"):
                        return self._send(200, sm.summe(req.get("pfade") or []))
                    if weg.endswith("abwaehlen"):
                        return self._send(200, {"wahl": sm.abwaehlen(req.get("wahl") or [], req.get("pfad"))})
                    pfade = req.get("pfade") or []
                    sm.auswahl_vorbereiten(pfade)       # prüft Auswahl und Platz
                    start_import(bridge.zyngui, auswahl=pfade)
                    self._send(200, {"text": "Wird übernommen – Fortschritt auch am Zynthian-Display"})
                except Exception as e:
                    self._send(200, {"fehler": str(e)})
                return
            if self.path.split("?", 1)[0].startswith("/api/speicher/"):
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                from . import dj
                try:
                    n = min(int(self.headers.get("Content-Length", 0)), 4 * 1024 * 1024)
                    req = json.loads(self.rfile.read(n) or b"{}")
                    sp = dj.speicher_modul()
                    weg, bereich = self.path.split("?", 1)[0].rsplit("/", 1)[1], str(req.get("bereich", ""))
                    if weg == "summe":
                        return self._send(200, sp.summe(bereich, req.get("pfade") or []))
                    if weg == "abwaehlen":
                        return self._send(200, {"wahl": sp.abwaehlen(bereich, req.get("wahl") or [], req.get("pfad"))})
                    if weg == "loeschen":
                        return self._send(200, sp.loeschen(bereich, req.get("pfade") or []))
                    if weg == "leeren":
                        return self._send(200, sp.leeren(bereich))
                    self._send(404, {"fehler": "gibt es nicht"})
                except Exception as e:
                    self._send(200, {"fehler": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/restore":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    from . import helfer
                    n = int(self.headers.get("Content-Length", 0))
                    if not 0 < n < 30 * 1024 * 1024:
                        raise ValueError("Datei fehlt oder ist zu groß")
                    self._send(200, {"ok": True, "message": helfer.sicherung_einspielen(bridge, self.rfile.read(n))})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/settings":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    from . import settings as st
                    n = min(int(self.headers.get("Content-Length", 0)), 2048)
                    req = json.loads(self.rfile.read(n) or b"{}")
                    st.save(bridge.settings, req)
                    for k in req:
                        st.apply_live(bridge, k)
                    self._send(200, {"ok": True, "items": st.items(bridge.settings)})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/theme":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    from . import theme
                    n = min(int(self.headers.get("Content-Length", 0)), 1024)
                    req = json.loads(self.rfile.read(n) or b"{}")
                    msg = theme.revert() if req.get("action") == "revert" else theme.apply(req.get("font"))
                    self._send(200, {"ok": True, "message": msg})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/apps":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    from . import spiel
                    n = int(self.headers.get("Content-Length", 0))
                    req = json.loads(self.rfile.read(n).decode("utf-8")) if 0 < n < 4096 else {}
                    spiel.aktualisieren(str(req.get("wer", "")))
                    self._send(200, {"ok": True})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/update_github":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    from . import updater
                    self._send(200, {"ok": True, "message": updater.install(bridge.settings)})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/update_anzeigen":
                # Die Zentrale installiert ZynSimple selbst – das Mischpult zeigt nur den Fortschritt aus deren Protokoll
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._send(403, {"error": "nur vom Gerät selbst"})
                try:
                    n = min(int(self.headers.get("Content-Length", 0)), 4096)
                    req = json.loads(self.rfile.read(n) or b"{}")
                    self._send(200, {"ok": True, "message": update_anzeigen(bridge, str(req.get("log", "")))})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/update_local":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    self._send(200, {"ok": True, "message": install_local_update()})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] == "/api/update":
                if not self._authorized():
                    return self._send(401, {"error": "pin"})
                try:
                    n = int(self.headers.get("Content-Length", 0))
                    if not 0 < n < 20 * 1024 * 1024:
                        raise ValueError("Datei fehlt oder ist zu groß")
                    update_erlaubt()
                    msg = install_update(self.rfile.read(n))
                    self._send(200, {"ok": True, "message": msg})
                except Exception as e:
                    self._send(400, {"error": str(e)})
                return
            if self.path.split("?", 1)[0] != "/api/action":
                return self._send(404, {"error": "nicht gefunden"})
            if not self._authorized():
                return self._send(401, {"error": "pin"})
            try:
                n = min(int(self.headers.get("Content-Length", 0)), 4096)
                req = json.loads(self.rfile.read(n) or b"{}")
                res = bridge.action(req.get("chain"), req["op"], req.get("value"))
                self._send(200, {"ok": True, "result": res})
            except Exception as e:
                self._send(400, {"error": str(e)})

    return Handler


def update_erlaubt():
    """Hochgeladenes Update (Handy) und Update vom USB-Stick halten sich an dieselben Sperren wie das Update von GitHub:
    kein Update im Auftritts-Modus, bei „Updates für heute sperren“ und während der Dauertest läuft. Bis 11.58 prüfte
    das nur der GitHub-Weg – vom Handy aus ließ sich mitten im Dauertest oder trotz Sperre ein Update einspielen.
    Wirft ValueError mit dem Grund."""
    from . import auftritt, dauertest
    g, grund = auftritt.updates_gesperrt()
    if g:
        raise ValueError(grund or "Updates sind gerade gesperrt")
    if dauertest.zustand() == "laeuft":
        raise ValueError("Dauertest läuft – erst beenden (BACK lange halten), dann updaten")


def install_update(data, erlaube_gleich=True):
    """Entpackt eine neue zynsimple.zip und startet die Installation im Hintergrund. Eine ältere Version als die laufende
    wird abgelehnt (AeltereVersion) – zurück geht nur ausdrücklich über „Zurück zu …“ (updater.zurueck)."""
    from . import fortschritt as fs
    from .updater import UPDATE_SCHRITTE
    try:
        version_pruefen(zip_version(daten=data), erlaube_gleich)
    except ValueError as e:
        if fs.STAND.get("aktiv"):
            fs.fehler(str(e))
        raise
    if not fs.STAND.get("aktiv"):
        fs.start("ZynSimple-Update", UPDATE_SCHRITTE)
    fs.schritt(2, "Dateien werden ausgepackt")
    tmp = tempfile.mkdtemp(prefix="zynsimple-update-")
    try:
        zpath = os.path.join(tmp, "update.zip")
        with open(zpath, "wb") as f:
            f.write(data)
        if not zipfile.is_zipfile(zpath):
            raise ValueError("Das ist keine ZIP-Datei")
        with zipfile.ZipFile(zpath) as z:
            namen = z.namelist()
            for name in namen:
                if name.startswith("/") or ".." in name.split("/"):
                    raise ValueError("Ungültige ZIP-Datei")
            for k, name in enumerate(namen, 1):
                z.extract(name, tmp)
                fs.teil(anteil=k / len(namen), detail=f"{k} von {len(namen)} Dateien ausgepackt",
                        zeile=name.split("/", 1)[-1])
        src = None
        cands = [os.path.join(tmp, "zynsimple"), tmp] + \
            [os.path.join(tmp, d) for d in sorted(os.listdir(tmp)) if os.path.isdir(os.path.join(tmp, d))]
        for cand in cands:
            if os.path.isfile(os.path.join(cand, "install.sh")) and \
                    os.path.isfile(os.path.join(cand, "zynsimple", "__init__.py")):
                src = cand
                break
        if not src:
            raise ValueError("In der ZIP fehlt install.sh – ist das wirklich ZynSimple?")
    except Exception as e:
        fs.fehler(str(e))
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    try:
        with open(os.path.join(src, "VERSION"), encoding="utf-8") as f:
            neu = f.read().strip()
        fs.teil(detail=f"Version {neu} ausgepackt")
    except OSError:
        neu = "?"
    return install_aus_ordner(src, tmp, neu)


def install_aus_ordner(src, tmp, neu):
    """install.sh aus einem ausgepackten Ordner starten (Update oder „vorherige Version“)."""
    from . import fortschritt as fs
    from .updater import UPDATE_SCHRITTE
    if not fs.STAND.get("aktiv"):
        fs.start("ZynSimple-Update", UPDATE_SCHRITTE)
    script = os.path.join(src, "install.sh")
    logf = os.path.join(tempfile.gettempdir(), "zynsimple-update.log")
    try:
        os.remove(logf)                      # sonst sähe die Verfolgung kurz das „Fertig!“ vom letzten Mal
    except OSError:
        pass
    # Außerhalb des Zynthian-Dienstes starten, damit der Neustart das Update nicht abbricht
    cmd = f"sleep 1; bash '{script}' > '{logf}' 2>&1; rm -rf '{tmp}'"
    einheit = None
    if shutil.which("systemd-run"):
        einheit = f"zynsimple-update-{os.getpid()}-{int(__import__('time').time())}"
        subprocess.Popen(["systemd-run", "--no-block", "--collect", "--unit", einheit,
                          "/bin/bash", "-c", cmd],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        prozess = None
    else:
        prozess = subprocess.Popen(["/bin/bash", "-c", cmd], start_new_session=True,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log.info("ZynSimple: Update wird installiert")
    threading.Thread(target=_installation_verfolgen, args=(logf, neu, einheit, prozess), daemon=True).start()
    return "Update wird installiert. Der Zynthian startet gleich neu."


def update_anzeigen(bridge, logf):
    """Fortschritt eines Updates, das die Zentrale selbst installiert, am Gerät zeigen (dasselbe Update-Bild)."""
    from . import fortschritt as fs
    from .updater import UPDATE_SCHRITTE
    if not logf.endswith(".log") or not os.path.isabs(logf):
        raise ValueError("ungültiges Protokoll")
    fs.start("ZynSimple-Update (aus der Zentrale)", UPDATE_SCHRITTE)
    fs.schritt(2, "Zentrale hat geladen und geprüft")
    try:
        zyngui = getattr(bridge, "zyngui", None)
        scr = zyngui.screens.get("zynsimple") if zyngui is not None else None
        if scr is not None and hasattr(scr, "show_update"):
            scr.show_update("Update wird installiert …", "aus der Zentrale · die Oberfläche startet gleich neu")
    except Exception as e:
        log.debug(f"ZynSimple: Update-Anzeige: {e}")
    threading.Thread(target=_installation_verfolgen, args=(logf, "neu"), daemon=True).start()
    return "wird angezeigt"


HAENGT_S = float(os.environ.get("ZS_UPDATE_HAENGT_S", "600"))     # so lange ohne neue SCHRITT-Zeile = Update hängt


def _laeuft_noch(einheit, prozess):
    """Läuft die Installation noch? (None = weiß nicht)"""
    if prozess is not None:
        return prozess.poll() is None
    if einheit:
        try:
            r = subprocess.run(["systemctl", "is-active", einheit], capture_output=True, text=True, timeout=5)
            return r.stdout.strip() in ("active", "activating")
        except Exception:
            return None
    return None


def _abbrechen(einheit, prozess):
    try:
        if prozess is not None:
            os.killpg(prozess.pid, 15)
        elif einheit:
            subprocess.run(["systemctl", "stop", einheit], capture_output=True, timeout=30)
    except Exception as e:
        log.warning(f"ZynSimple: Update abbrechen: {e}")
    try:                                         # der Merker von install.sh (dj/merker.py) – sonst sperrte er bis zum Ablauf
        os.remove(os.environ.get("ZS_INST_MERKER", "/run/zynsimple-installation"))
    except OSError:
        pass


def _installation_verfolgen(logf, version, einheit=None, prozess=None, uhr=None, schlaf=None):
    """Liest das Protokoll von install.sh mit („SCHRITT n/m …“) – bis die Oberfläche neu startet.
    Bleibt der Fortschritt stehen (HAENGT_S ohne neue SCHRITT-Zeile) oder endet install.sh ohne „Fertig!“, bleibt der
    Bildschirm nicht hängen: Update abbrechen, aufräumen, „Update abgebrochen – nochmal versuchen“ (antippen schließt)."""
    import re
    import time
    from . import fortschritt as fs
    uhr = uhr or time.monotonic
    schlaf = schlaf or time.sleep
    fs.schritt(3, "Installation startet …")
    t0 = uhr()
    letzter_schritt = t0
    gesehen = 0
    schritte = 0
    pruef_t = t0
    letzte = ""
    while True:
        schlaf(0.3)
        jetzt = uhr()
        try:
            with open(logf, encoding="utf-8", errors="replace") as f:
                zeilen = [z.strip() for z in f if z.strip()]
        except OSError:
            zeilen = []
        if len(zeilen) != gesehen:
            gesehen = len(zeilen)
            n_schritte = 0
            for z in zeilen:
                m = re.match(r"SCHRITT (\d+)/(\d+) (.*)", z)
                if m:
                    n_schritte += 1
                    n, von, text = int(m.group(1)), int(m.group(2)), m.group(3)
                    if n >= von:
                        fs.schritt(4, text)
                        fs.teil(anteil=0.5)
                    else:
                        fs.teil(anteil=(n - 1) / max(1, von - 1), detail=text)
                elif not z.startswith("=="):
                    letzte = z
            if n_schritte != schritte:
                schritte = n_schritte
                letzter_schritt = jetzt
            if letzte:
                fs.teil(zeile=letzte)
            if any("Fertig!" in z for z in zeilen):
                fs.fertig(f"Version {version} ist installiert")
                return "fertig"
        if jetzt - letzter_schritt > HAENGT_S:
            _abbrechen(einheit, prozess)
            fs.fehler(f"Update abgebrochen – hing {int(HAENGT_S / 60)} min ohne Fortschritt. Nochmal versuchen: BACK 3 s → Update")
            log.warning("ZynSimple: Update hing ohne Fortschritt – abgebrochen")
            return "haengt"
        if jetzt - pruef_t >= 5 and jetzt - t0 >= 5:
            pruef_t = jetzt
            if _laeuft_noch(einheit, prozess) is False:
                schlaf(1)                          # das letzte Stück Protokoll noch lesen
                try:
                    with open(logf, encoding="utf-8", errors="replace") as f:
                        rest = f.read()
                except OSError:
                    rest = ""
                if "Fertig!" in rest:
                    fs.fertig(f"Version {version} ist installiert")
                    return "fertig"
                fs.fehler("Update abgebrochen – nochmal versuchen" + (f" ({letzte[-120:]})" if letzte else ""))
                log.warning(f"ZynSimple: install.sh endete ohne „Fertig!“: {letzte}")
                return "abgebrochen"


UPDATE_DIRS = ["/media/root", "/media", "/root", "/zynthian/zynthian-my-data"]


def _ver(v):
    try:
        return tuple(int(x) for x in str(v).strip().lstrip("v").split("."))
    except Exception:
        return (0,)


def _installiert():
    from . import VERSION
    return str(VERSION)


def zip_version(pfad=None, daten=None):
    """VERSION in einer zynsimple-ZIP (oben oder im ersten Ordner) – oder None (keine/kaputte ZIP)."""
    import io
    try:
        with zipfile.ZipFile(io.BytesIO(daten) if daten is not None else pfad) as z:
            for n in z.namelist():
                if n.count("/") <= 1 and n.rsplit("/", 1)[-1] == "VERSION":
                    return z.read(n).decode("utf-8", "replace").strip() or None
    except Exception:
        pass
    return None


def find_local_update(alle=False):
    """Sucht eine zynsimple*.zip auf USB-Stick oder im Zynthian. Genommen wird nur eine, die NEUER ist als die installierte
    Version (die neueste davon) – eine alte ZIP, die irgendwo liegt (frühere Sicherung, alter Download), wird nie still
    eingespielt, nur weil gerade kein Internet da ist. Zurück auf Älteres geht nur über „Zurück zu …“.
    alle=True: alle gefundenen [(version, pfad)] (für die Anzeige)."""
    found = []
    for base in UPDATE_DIRS:
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            if root[len(base):].count(os.sep) >= 2:
                dirs[:] = []
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("zynsimple", "imres")]
            for f in files:
                if f.lower().startswith("zynsimple") and f.lower().endswith(".zip"):
                    p = os.path.join(root, f)
                    v = zip_version(p)
                    if v:
                        found.append((_ver(v), v, p))
    if alle:
        return [(v, p) for _, v, p in sorted(found, reverse=True)]
    jetzt = _ver(_installiert())
    neuer = [x for x in found if x[0] > jetzt]
    return max(neuer)[2] if neuer else None


class AeltereVersion(ValueError):
    pass


def version_pruefen(neu, erlaube_gleich=True):
    """Nie eine ältere Version als die laufende installieren (außer „Zurück zu …“, das geht nicht hier durch)."""
    jetzt = _installiert()
    if neu in (None, "", "?"):
        raise ValueError("In der ZIP fehlt die Datei VERSION – ist das wirklich ZynSimple?")
    if _ver(neu) < _ver(jetzt) or (not erlaube_gleich and _ver(neu) == _ver(jetzt)):
        raise AeltereVersion(f"Die ZIP enthält Version {neu} – installiert ist {jetzt}. Ältere Versionen werden nie von selbst "
                             "eingespielt; zurück geht es über Einstellungen → System → „Zurück zu …“")


def install_local_update():
    from . import fortschritt as fs
    from .updater import UPDATE_SCHRITTE
    update_erlaubt()
    p = find_local_update()
    if not p:
        alle = find_local_update(alle=True)
        if alle:
            raise ValueError(f"Nur ältere oder gleiche ZynSimple-ZIPs gefunden ({alle[0][0]}; installiert ist {_installiert()}) "
                             "– die werden nie von selbst eingespielt")
        raise ValueError("Keine zynsimple-ZIP gefunden (USB-Stick eingesteckt?)")
    fs.start("ZynSimple-Update vom USB-Stick", UPDATE_SCHRITTE)
    fs.schritt(1, os.path.basename(p))
    total, teile, n = os.path.getsize(p), [], 0
    with open(p, "rb") as f:
        while True:
            b = f.read(64 * 1024)
            if not b:
                break
            teile.append(b)
            n += len(b)
            fs.teil(bytes_=n, total=total)
    return install_update(b"".join(teile))


def start(bridge, port=8090, pin=""):
    def run():
        try:
            httpd = ThreadingHTTPServer(("0.0.0.0", int(port)), make_handler(bridge, pin))
            httpd.daemon_threads = True
            log.info(f"ZynSimple Web läuft auf Port {port}")
            httpd.serve_forever()
        except Exception as e:
            log.error(f"ZynSimple Web konnte nicht starten: {e}")

    threading.Thread(target=run, name="zynsimple-web", daemon=True).start()
