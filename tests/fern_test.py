#!/usr/bin/env python3
"""Fernzugriff (dj/fern.py + AussenHandler in dj/zentrale.py) ohne Zynthian und ohne Tailscale:
Konten, Anmeldung, Bremsen gegen Raten, Sitzungen, Bestätigen vor Änderungen, Schutz gegen fremde Seiten,
Pfade nur fürs Heimnetz – an einem echten Webserver. Dazu Tailscale Funnel an/aus mit einem nachgestellten
„tailscale“-Befehl (auch: Auftritts-Modus schließt, Freischalt-Link wird erkannt)."""
import http.client
import json
import os
import stat
import sys
import tempfile
import threading
import time

T = tempfile.mkdtemp(prefix="fern-test-")
BIN = os.path.join(T, "bin")
os.makedirs(BIN)
os.environ.update(ZS_FERN_DATEI=os.path.join(T, "fern.json"), ZS_FERN_LOG=os.path.join(T, "fern.log"),
                  ZS_FERN_EINRICHT_LOG=os.path.join(T, "einrichten.log"), ZS_AUFTRITT=os.path.join(T, "auftritt"),
                  ZS_TAILSCALE=os.path.join(BIN, "tailscale"), ZS_FERN_PORT="0", ZS_STEMS_LISTE=os.path.join(T, "sl.json"))
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import fern  # noqa: E402

fern.ITERATIONEN = 2000                      # schneller Test
fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  [{info}]"))
    fehler += 0 if ok else 1


def wirft(f, *a, **k):
    try:
        f(*a, **k)
        return ""
    except fern.Fehler as e:
        return str(e)


# ---- Konten ----
pruef("keine E-Mail → abgelehnt", "E-Mail" in wirft(fern.konto_anlegen, "gans", "sehrgeheim123"))
pruef("zu kurzes Passwort → abgelehnt", "10 Zeichen" in wirft(fern.konto_anlegen, "gans@example.org", "kurz"))
pruef("zu einfaches Passwort → abgelehnt", "einfach" in wirft(fern.konto_anlegen, "gans@example.org", "aaaaaaaaaaaa"))
fern.konto_anlegen("Gans@Example.org", "Feuerinsel-2026!")
pruef("Konto angelegt, E-Mail klein geschrieben", fern.konten() == ["gans@example.org"])
roh = open(os.environ["ZS_FERN_DATEI"]).read()
pruef("Passwort steht nirgends im Klartext", "Feuerinsel" not in roh)
pruef("Datei nur für den Besitzer lesbar", stat.S_IMODE(os.stat(os.environ["ZS_FERN_DATEI"]).st_mode) == 0o600)

# ---- Anmeldung, Bremsen ----
fern.time.sleep = lambda s: None             # die Strafpause bei Fehlversuchen im Test überspringen
t = fern.anmelden("gans@example.org", "Feuerinsel-2026!", "1.1.1.1")
s = fern.sitzung(t)
pruef("Anmeldung klappt, frisch bestätigt", s and s["email"] == "gans@example.org" and s["frisch"])
pruef("falsches Passwort → Fehler", "stimmt nicht" in wirft(fern.anmelden, "gans@example.org", "falsch-falsch", "2.2.2.2"))
for _ in range(4):
    wirft(fern.anmelden, "gans@example.org", "falsch-falsch", "2.2.2.2")
pruef("nach 5 Fehlversuchen: diese Adresse gesperrt – auch mit richtigem Passwort",
      "Zu viele" in wirft(fern.anmelden, "gans@example.org", "Feuerinsel-2026!", "2.2.2.2"))
pruef("andere Adresse kommt weiter rein", bool(fern.anmelden("gans@example.org", "Feuerinsel-2026!", "3.3.3.3")))
for i in range(20):
    wirft(fern.anmelden, "x@example.org", "falsch-falsch", f"9.9.9.{i}")
pruef("20 Fehlversuche von überall → Anmeldung für alle zu",
      "Zu viele" in wirft(fern.anmelden, "gans@example.org", "Feuerinsel-2026!", "4.4.4.4"))
fern._gesperrt_bis["alle"] = 0
fern._fehl_ip.clear()
log = open(os.environ["ZS_FERN_LOG"]).read()
pruef("Protokoll: Erfolg, Fehlversuch und Sperre stehen drin", "Anmeldung ok" in log and "FALSCH" in log and "für alle gesperrt" in log)

# ---- Sitzung läuft ab / Bestätigen ----
d = fern._laden()
k = fern._schluessel(t)
d["sitzungen"][k]["frisch"] -= fern.FRISCH_SEK + 5
fern._speichern(d)
pruef("nach 15 min nicht mehr frisch", fern.sitzung(t)["frisch"] is False)
pruef("Bestätigen mit falschem Passwort scheitert", "stimmt nicht" in wirft(fern.bestaetigen, t, "nein-nein-nein", "1.1.1.1"))
fern.bestaetigen(t, "Feuerinsel-2026!", "1.1.1.1")
pruef("Bestätigen macht wieder frisch", fern.sitzung(t)["frisch"])
d = fern._laden()
d["sitzungen"][k]["zuletzt"] -= fern.UNTAETIG_TAGE * 86400 + 5
fern._speichern(d)
pruef("nach 14 Tagen ohne Nutzung abgemeldet", fern.sitzung(t) is None)

# ---- 1½ h ohne Eingabe → neu anmelden; Nachladen zählt nicht, Eingabe hält wach ----
pruef("Standard: 90 min ohne Eingabe", fern.UNTAETIG_SEK == 90 * 60)
t2 = fern.anmelden("gans@example.org", "Feuerinsel-2026!", "1.1.1.1")
k2 = fern._schluessel(t2)


def zurueckdrehen(sek):
    d = fern._laden()
    d["sitzungen"][k2]["eingabe"] -= sek
    d["sitzungen"][k2]["seit"] -= sek
    fern._speichern(d)
    fern._eingabe[k2] -= sek


zurueckdrehen(80 * 60)
pruef("nach 80 min Nachladen: noch angemeldet", fern.sitzung(t2) is not None)
pruef("Eingabe nach 80 min hält wach", fern.sitzung(t2, eingabe=True) is not None)
zurueckdrehen(80 * 60)
pruef("80 min nach der letzten Eingabe: noch angemeldet", fern.sitzung(t2) is not None)
zurueckdrehen(11 * 60)
pruef("91 min ohne Eingabe → abgemeldet (auch beim Nachladen)", fern.sitzung(t2) is None)
pruef("…und bleibt abgemeldet", fern.sitzung(t2, eingabe=True) is None)
pruef("Passwort ändern meldet überall ab", fern.sitzung(fern.anmelden("gans@example.org", "Feuerinsel-2026!", "1.1.1.1"))
      and (fern.konto_anlegen("gans@example.org", "Neues-Passwort-7") and fern.sitzungen() == []))

# ---- Eingang für draußen: echter Server ----
import zentrale as z  # noqa: E402
z.fern_stand = lambda aussen=False: {"aussen": aussen, "konten": fern.konten()}
fern.soll_offen = lambda: True
srv = z.ThreadingHTTPServer(("127.0.0.1", 0), z.AussenHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_address[1]
lan = z.ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=lan.serve_forever, daemon=True).start()


def anfrage(methode, pfad, daten=None, cookie="", kopf=None, port=None):
    c = http.client.HTTPConnection("127.0.0.1", port or PORT, timeout=10)
    h = {"Host": "zynthian.test.ts.net", "X-Forwarded-For": "5.6.7.8"}
    if cookie:
        h["Cookie"] = f"{fern.COOKIE}={cookie}"
    if daten is not None:
        h["Content-Type"] = "application/json"
    h.update(kopf or {})
    c.request(methode, pfad, json.dumps(daten).encode() if daten is not None else None, h)
    r = c.getresponse()
    roh = r.read()
    try:
        j = json.loads(roh)
    except ValueError:
        j = {}
    return r.status, j, r.getheader("Set-Cookie") or "", r.getheader("Location") or "", r


st, j, _, ort, r = anfrage("GET", "/")
pruef("ohne Anmeldung: Seite leitet zur Anmeldung", st == 302 and ort == "/fern/anmelden")
pruef("Sicherheits-Kopfzeilen gesetzt", r.getheader("X-Frame-Options") == "DENY" and r.getheader("Strict-Transport-Security"))
st, j, *_ = anfrage("GET", "/api/status")
pruef("ohne Anmeldung: Schnittstelle sagt „anmelden“", st == 401 and j.get("fehler") == "anmelden")
st, *_ = anfrage("GET", "/fern/anmelden")
pruef("Anmeldeseite ist ohne Anmeldung erreichbar", st == 200)
st, j, *_ = anfrage("POST", "/fern/anmelden", {"email": "gans@example.org", "passwort": "falsch-falsch"})
pruef("falsches Passwort → kein Cookie", st == 400 and "stimmt nicht" in j.get("fehler", ""))
st, j, ck, *_ = anfrage("POST", "/fern/anmelden", {"email": "gans@example.org", "passwort": "Neues-Passwort-7"})
tok = ck.split(";")[0].split("=", 1)[1] if "=" in ck else ""
pruef("Anmeldung setzt sicheres Cookie (HttpOnly, Secure, SameSite=Strict)",
      st == 200 and tok and "HttpOnly" in ck and "Secure" in ck and "SameSite=Strict" in ck)
pruef("Anmeldung mit der Adresse aus X-Forwarded-For protokolliert", "5.6.7.8" in open(os.environ["ZS_FERN_LOG"]).read())
# Erfundene Adressen vorn in X-Forwarded-For zählen nicht – sonst ließe sich die Sperre je Adresse umgehen
_h = z.AussenHandler.__new__(z.AussenHandler)
_h.client_address = ("127.0.0.1", 1)
_h.headers = {"X-Forwarded-For": "1.2.3.4, 9.9.9.9"}
pruef("Adresse = letzter Eintrag von X-Forwarded-For (den setzt Tailscale)", _h.ip() == "9.9.9.9", _h.ip())
_h.headers = {}
pruef("ohne X-Forwarded-For: Adresse der Verbindung", _h.ip() == "127.0.0.1")
st, j, *_ = anfrage("GET", "/fern/ich", cookie=tok)
pruef("/fern/ich kennt die Anmeldung", j.get("aussen") is True and j.get("email") == "gans@example.org")
st, j, *_ = anfrage("GET", "/api/fern", cookie=tok)
pruef("angemeldet: Schnittstelle antwortet", st == 200 and j.get("aussen") is True)
st, j, *_ = anfrage("GET", "/pc/zynstems.py", cookie=tok)
pruef("Stems-am-PC-Programm nur im Heimnetz", st == 403)
st, j, *_ = anfrage("PUT", "/api/stems/pc/spur?auftrag=x", cookie=tok)
pruef("PC-Schnittstelle nur im Heimnetz", st == 403)
st, j, *_ = anfrage("POST", "/api/fern", {"was": "konto_anlegen", "email": "boese@example.org", "passwort": "xxxxxxxxxxxx1"}, cookie=tok)
pruef("Konten anlegen geht von draußen nicht", st == 400 and "Heimnetz" in j.get("fehler", "") and "boese@example.org" not in fern.konten())
st, j, *_ = anfrage("POST", "/api/fern", {"was": "alle_abmelden"}, cookie=tok, kopf={"Origin": "https://boese.example"})
pruef("Anfrage von fremder Seite abgelehnt", st == 403 and "Fremde" in j.get("fehler", "") and fern.sitzung(tok))
d = fern._laden()
d["sitzungen"][fern._schluessel(tok)]["frisch"] -= fern.FRISCH_SEK + 5
fern._speichern(d)
st, j, *_ = anfrage("POST", "/api/fern", {"was": "auftritt_an"}, cookie=tok)
pruef("Änderung ohne frische Bestätigung → „bestaetigen“", st == 403 and j.get("fehler") == "bestaetigen")
st, j, *_ = anfrage("GET", "/api/sicherung/neu", cookie=tok)
pruef("ganze Sicherung laden braucht ebenfalls Bestätigung", st == 403 and j.get("fehler") == "bestaetigen")
st, j, *_ = anfrage("POST", "/fern/bestaetigen", {"passwort": "Neues-Passwort-7"}, cookie=tok)
pruef("bestätigen klappt", st == 200)
st, j, *_ = anfrage("POST", "/api/fern", {"was": "auftritt_an"}, cookie=tok)
pruef("danach geht die Änderung durch", st == 200 and fern.einstellung()["auftritt"] is True)
st, j, ck, *_ = anfrage("POST", "/fern/abmelden", cookie=tok)
st2, j2, *_ = anfrage("GET", "/api/status", cookie=tok)
pruef("Abmelden beendet die Sitzung und löscht das Cookie", "Max-Age=0" in ck and st2 == 401)
fern.soll_offen = lambda: False
st, j, *_ = anfrage("POST", "/fern/anmelden", {"email": "gans@example.org", "passwort": "Neues-Passwort-7"})
pruef("Fernzugriff geschlossen (z. B. Auftritt) → keine Anmeldung", st == 400 and "geschlossen" in j.get("fehler", ""))

# Heimnetz-Eingang: Konto anlegen geht
st, j, *_ = anfrage("POST", "/api/fern", {"was": "konto_anlegen", "email": "freund@example.org", "passwort": "Drachenstab-99"}, port=lan.server_address[1])
pruef("im Heimnetz lassen sich Konten anlegen", st == 200 and "freund@example.org" in fern.konten())
st, j, *_ = anfrage("GET", "/fern/ich", port=lan.server_address[1])
pruef("im Heimnetz: /fern/ich sagt „nicht draußen“", j.get("aussen") is False)
srv.shutdown()
lan.shutdown()

# ---- Tailscale Funnel an/aus (nachgestelltes tailscale) ----
import importlib  # noqa: E402
importlib.reload(fern)
fern.ITERATIONEN = 2000
ZUSTAND = os.path.join(T, "ts.json")
with open(ZUSTAND, "w") as f:
    json.dump({"state": "Running", "funnel": False, "erlaubt": False}, f)
with open(os.environ["ZS_TAILSCALE"], "w") as f:
    f.write(f"""#!/usr/bin/env python3
import json, sys
Z = {ZUSTAND!r}
z = json.load(open(Z))
a = sys.argv[1:]
port = next((int(x.split("=")[1]) for x in a if x.startswith("--https=")), 443)
if a[:2] == ["status", "--json"]:
    print(json.dumps({{"BackendState": z["state"], "AuthURL": "", "Self": {{"DNSName": "zynthian.gans.ts.net."}}}}))
elif a[:3] == ["funnel", "status", "--json"]:
    k = "zynthian.gans.ts.net:%d" % (z["funnel"] or 0)
    w = {{k: {{"Handlers": {{"/": {{"Proxy": "http://127.0.0.1:8092"}}}}}}}} if z["funnel"] else {{}}
    print(json.dumps({{"Web": w, "AllowFunnel": {{k: True}} if z["funnel"] else {{}}}}))
elif a[:1] == ["funnel"] and "off" in a:
    if z["funnel"] == port:
        z["funnel"] = False
elif a[:2] == ["funnel", "reset"]:
    z["funnel"] = False
elif a[:1] == ["funnel"] and z.get("wartend"):        # wie das echte tailscale: Link zeigen, warten bis freigeschaltet
    import time
    print("Funnel is not enabled on your tailnet.\\nTo enable, visit:\\n\\n         https://login.tailscale.com/f/funnel?node=abc123\\n", flush=True)
    while not json.load(open(Z))["erlaubt"]:
        time.sleep(0.2)
    z = json.load(open(Z))
    z["funnel"] = port
elif a[:1] == ["funnel"]:
    if not z["erlaubt"]:
        print("Funnel is not enabled on your tailnet.\\nTo enable, visit:\\n\\n         https://login.tailscale.com/f/funnel?node=abc123\\n")
        sys.exit(1)
    z["funnel"] = port
if a[:1] == ["funnel"] and a[1:2] != ["status"]:        # nur wer etwas ändert, schreibt (sonst überschreiben sich Aufrufe)
    json.dump(z, open(Z, "w"))
""")
os.chmod(os.environ["ZS_TAILSCALE"], 0o755)
fern.PORT_AUSSEN = 8092
pruef("Tailscale „installiert“ (nachgestellt)", fern.installiert())
fern.einstellen(an=True, auftritt=False)
pruef("Funnel im Tailnet noch nicht erlaubt → Freischalt-Link erkannt",
      fern.soll_anwenden() == "an-fehler" and fern._ts["freischalt_url"] == "https://login.tailscale.com/f/funnel?node=abc123")
z_ = json.load(open(ZUSTAND))
z_["erlaubt"] = True
json.dump(z_, open(ZUSTAND, "w"))
pruef("nach dem Freischalten: Funnel geht auf", fern.soll_anwenden() == "an" and json.load(open(ZUSTAND))["funnel"])
pruef("Fernzugriff auf Port 8443 (443 bleibt für die Zynthian-Webconf frei)", json.load(open(ZUSTAND))["funnel"] == 8443)
st_ = fern.stand()
pruef("Stand: offen, feste Adresse", st_["offen"] and st_["adresse"] == "https://zynthian.gans.ts.net:8443" and st_["zustand"] == "Running")
# Umzug von einer alten Fassung: Funnel hing noch auf 443 → freigeben, danach auf 8443 neu öffnen
z_ = json.load(open(ZUSTAND)); z_["funnel"] = 443; json.dump(z_, open(ZUSTAND, "w"))
pruef("alter Funnel auf 443 wird erkannt", fern._funnel_ports() == {443} and not fern._funnel_an_dran())
pruef("Umzug: 443 frei, danach auf 8443 offen", fern.soll_anwenden() == "an" and json.load(open(ZUSTAND))["funnel"] == 8443)
pruef("nichts zu tun, wenn schon offen", fern.soll_anwenden() == "")
open(os.environ["ZS_AUFTRITT"], "w").close()
pruef("Auftritts-Modus an → Fernzugriff geht zu", fern.soll_anwenden() == "aus" and not json.load(open(ZUSTAND))["funnel"])
fern.einstellen(auftritt=True)
pruef("„auch im Auftritt“ → wieder offen", fern.soll_anwenden() == "an")
# Freischalten im Browser, während der Zynthian wartet: geht danach von selbst auf (kein „Jetzt öffnen“ nötig)
import threading as _th  # noqa: E402               time.sleep ist oben für fern abgeschaltet – echt warten so:


def _warte(s_):
    _th.Event().wait(s_)
fern.funnel_aus()
z_ = json.load(open(ZUSTAND))
z_.update(erlaubt=False, wartend=True, funnel=False)
json.dump(z_, open(ZUSTAND, "w"))
fern.FUNNEL_ERSTE_WARTE = 1
pruef("wartet aufs Freischalten: Link da, Befehl läuft im Hintergrund weiter",
      fern.soll_anwenden() == "an-fehler" and fern._ts["freischalt_url"].endswith("abc123") and fern._funnel_lauf_aktiv())
pruef("Stand zeigt, dass er wartet, und was Tailscale sagt", fern.stand()["funnel_wartet"] and fern.stand()["funnel_ausgabe"])
pruef("„Jetzt öffnen“ startet währenddessen keinen zweiten", fern.funnel_an() is False and fern._funnel_lauf_aktiv())
z_ = json.load(open(ZUSTAND))
z_["erlaubt"] = True
json.dump(z_, open(ZUSTAND, "w"))
for _ in range(50):
    if json.load(open(ZUSTAND))["funnel"] and not fern._funnel_lauf_aktiv():
        break
    _warte(0.2)
_warte(2.5)
pruef("nach dem Bestätigen im Browser von selbst offen, Link weg",
      fern.stand()["offen"] and not fern.stand()["freischalt_url"] and "geöffnet (nach dem Freischalten)" in "".join(fern.protokoll_lesen()))
z_ = json.load(open(ZUSTAND))
z_["wartend"] = False
json.dump(z_, open(ZUSTAND, "w"))
os.remove(os.environ["ZS_AUFTRITT"])
fern.einstellen(an=False)
pruef("Fernzugriff aus → zu", fern.soll_anwenden() == "aus")
fern.einstellen(an=True)
d = fern._laden()
d["konten"] = {}
fern._speichern(d)
pruef("ohne Konto bleibt er zu", fern.soll_anwenden() == "" and not json.load(open(ZUSTAND))["funnel"])
z_ = json.load(open(ZUSTAND))
z_["state"] = "NeedsLogin"
json.dump(z_, open(ZUSTAND, "w"))
pruef("Tailscale nicht angemeldet → nichts anfassen", fern.soll_anwenden() == "")

# ---- Installieren: Paketverwaltung gerade belegt (anderes apt läuft) → warten und neu versuchen ----
ZAEHL = os.path.join(T, "versuche")
fern.INSTALL_BEFEHL = ["bash", "-c", f"n=$(cat {ZAEHL} 2>/dev/null || echo 0); n=$((n+1)); echo $n > {ZAEHL}; "
                       "if [ $n -lt 3 ]; then echo 'E: Could not get lock /var/lib/dpkg/lock-frontend. It is held by process 4367 (apt-get)'; exit 100; fi; "
                       "echo installiert; exit 0"]
_inst = fern.installiert
fern.installiert = lambda: os.path.exists(ZAEHL) and open(ZAEHL).read().strip() == "3"
gewartet_ = []
fern._installieren(pause=0, schlaf=gewartet_.append)
pruef("belegte Paketverwaltung: gewartet und beim 3. Versuch installiert", len(gewartet_) == 2 and fern.installiert())
fern.INSTALL_BEFEHL = ["bash", "-c", "echo 'E: Package tailscale has no installation candidate'; exit 100"]
fern.installiert = lambda: False
pruef("anderer Fehler: klare Meldung, letzte Zeilen für die Seite",
      wirft(fern._installieren, pause=0, schlaf=lambda x: None) and any("no installation candidate" in z for z in fern._ausgabe))
fern.installiert = _inst

# ---- Einrichten: der Anmelde-Link steht nur in der Ausgabe von „tailscale up“ (nicht in status --json) ----
UP = os.path.join(T, "up.json")
with open(UP, "w") as f:
    json.dump({"state": "NeedsLogin"}, f)
with open(os.environ["ZS_TAILSCALE"], "w") as f:
    f.write(f"""#!/usr/bin/env python3
import json, sys, time
Z = {UP!r}
z = json.load(open(Z))
a = sys.argv[1:]
if a[:2] == ["status", "--json"]:
    print(json.dumps({{"BackendState": z["state"], "AuthURL": "", "Self": {{"DNSName": ""}}}}))
elif a[:1] == ["up"]:
    print("", flush=True)
    print("To authenticate, visit:", flush=True)
    print("", flush=True)
    print("\\thttps://login.tailscale.com/a/1a2b3c4d5e", flush=True)
    time.sleep(30)
""")
os.chmod(os.environ["ZS_TAILSCALE"], 0o755)
fern._ts.update(anmelde_url="", fehler="", einrichten=False)
fern._soll_anwenden_bald = lambda: None
t0_ = time.time()
fern.einrichten()
while fern._ts["einrichten"] and time.time() - t0_ < 20:
    time.sleep(0.2)
st_ = fern.stand()
pruef("Einrichten: Anmelde-Link aus der Ausgabe von „tailscale up“ erkannt",
      st_["anmelde_url"] == "https://login.tailscale.com/a/1a2b3c4d5e" and not st_["fehler"], st_["anmelde_url"] or st_["fehler"])
pruef("… und schnell (nicht erst nach Ablauf der Wartezeit)", time.time() - t0_ < 10)
if fern._ts.get("proz"):
    fern._ts["proz"].kill()
with open(os.environ["ZS_TAILSCALE"], "w") as f:
    f.write("""#!/bin/sh
[ "$1" = status ] && echo '{"BackendState": "NeedsLogin"}'
[ "$1" = up ] && echo 'backend error: kaputt'
exit 0
""")
fern._ts.update(anmelde_url="", fehler="")
fern.einrichten()
t0_ = time.time()
while fern._ts["einrichten"] and time.time() - t0_ < 20:
    time.sleep(0.2)
st_ = fern.stand()
pruef("ohne Link: klare Fehlermeldung samt Ausgabe von Tailscale", st_["fehler"] and any("kaputt" in z for z in st_["ausgabe"]), st_)

print("Fernzugriff-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
