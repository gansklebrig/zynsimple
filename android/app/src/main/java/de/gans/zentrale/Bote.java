package de.gans.zentrale;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * 📲 Update übers Handy – der „Bote“. Ohne Android-Teile (läuft auch im Java-Test mit nachgestelltem GitHub).
 *
 * Vorladen (sobald das Handy Internet hat, WLAN oder Mobilfunk): je Programm den neuesten Stand des Zweigs von
 * api.github.com (Commit + Dateiliste mit git-Prüfsummen), VERSION vergleichen, und nur Dateien laden, die der Zynthian
 * noch nicht hat (beim letzten Kontakt gefragt; sonst alle). Dateien über raw.githubusercontent.com am festen Commit,
 * jede für sich, mit Fortsetzen (Range) und Prüfsumme. Nie große Klang-Dateien (Ton-Formate, über 8 MB).
 * Zeitgrenzen überall: bei 17 kB/s geht es geduldig weiter, aber nichts hängt.
 *
 * Übertragen (im WLAN des Zynthian): je Programm fragen, was fehlt, die Dateien schicken (PUT, jede einzeln – ein
 * Abbruch kostet nur eine), dann installieren lassen und warten, bis die neue Version läuft. ZynSimple zuletzt.
 *
 * Aufräumen (nach jeder Übertragung und beim Start): je Programm nur die neueste Fassung, installierte und überholte
 * weg, halbe Downloads älter als 2 Tage weg, Obergrenze 100 MB (Ältestes zuerst).
 */
final class Bote {

    interface Netz {
        HttpURLConnection oeffnen(String url) throws IOException;
    }

    interface Melder {
        void stand(String json);
    }

    /** Programm · Name · Repo · Zweige · Hauptdatei – Reihenfolge = Übertragung (ZynSimple zuletzt, startet die Zentrale neu) */
    static final String[][] APPS = {
            {"tekk", "Tekk-Maschine", "gansklebrig/tekkkeee", "stabil,main", "maschine.py"},
            {"bardhero", "Bard Hero", "gansklebrig/Bard-Hero", "stabil,main", "bardhero.py"},
            {"zynsimple", "ZynSimple", "gansklebrig/zynsimple", "stabil,main", "zynsimple_boot.py"},
    };
    static final String[] AUSLASSEN = {"tests/", ".github/", "android/"};
    static final String[] TON = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".aif", ".aiff", ".m4a", ".sf2", ".sfz"};
    static final long GROSS_AB = 8L * 1024 * 1024;
    static final long TEIL_ALTER_MS = 2L * 24 * 3600 * 1000;

    String api = "https://api.github.com";
    String raw = "https://raw.githubusercontent.com";
    long grenze = 100L * 1024 * 1024;
    long pauseMs = 2000;                                  // Grundpause zwischen Wiederholungen (Test: kürzer)
    int versuche = 4;
    long wartenMaxMs = 15 * 60 * 1000;                    // so lange höchstens auf eine Installation warten

    private final File ordner;
    private final File blobs;
    private final File pakete;
    private final Netz internet;
    private final Netz zynthian;
    private volatile Melder melder;
    private volatile String basis = "";                   // http://10.42.0.1:8091
    private volatile String pin = "";
    private volatile String text = "";
    private volatile boolean laeuft;
    private volatile String aktuell = "";                 // was gerade geladen/übertragen wird
    private volatile long ladeBytes;
    private volatile long ladeGesamt;

    Bote(File ordner, Netz internet, Netz zynthian) {
        this.ordner = ordner;
        this.blobs = new File(ordner, "blobs");
        this.pakete = new File(ordner, "pakete");
        this.internet = internet;
        this.zynthian = zynthian;
        blobs.mkdirs();
        pakete.mkdirs();
    }

    void melderSetzen(Melder m) {
        melder = m;
    }

    void zynthianSetzen(String b, String p) {
        basis = b == null ? "" : b.replaceAll("/+$", "");
        pin = p == null ? "" : p;
    }

    boolean laeuft() {
        return laeuft;
    }

    // ------------------------------------------------------------------------------------------------
    // Hilfen
    // ------------------------------------------------------------------------------------------------
    static boolean ausgelassen(String pfad) {
        for (String a : AUSLASSEN) {
            if (pfad.startsWith(a)) {
                return true;
            }
        }
        return false;
    }

    static boolean gross(String pfad, long groesse) {
        String p = pfad.toLowerCase(java.util.Locale.ROOT);
        for (String t : TON) {
            if (p.endsWith(t)) {
                return true;
            }
        }
        return groesse > GROSS_AB;
    }

    static String gitSha(byte[] daten) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-1");
            md.update(("blob " + daten.length + "\0").getBytes(StandardCharsets.US_ASCII));
            md.update(daten);
            return hex(md.digest());
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    static String gitSha(File f) throws IOException {
        try (InputStream rein = new FileInputStream(f)) {
            MessageDigest md = MessageDigest.getInstance("SHA-1");
            md.update(("blob " + f.length() + "\0").getBytes(StandardCharsets.US_ASCII));
            byte[] b = new byte[65536];
            int n;
            while ((n = rein.read(b)) > 0) {
                md.update(b, 0, n);
            }
            return hex(md.digest());
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String hex(byte[] d) {
        StringBuilder s = new StringBuilder();
        for (byte x : d) {
            s.append(String.format("%02x", x & 255));
        }
        return s.toString();
    }

    static int vergleiche(String a, String b) {
        String[] x = (a == null ? "0" : a).replaceAll("[^0-9.]", "").split("\\.");
        String[] y = (b == null ? "0" : b).replaceAll("[^0-9.]", "").split("\\.");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            long p = i < x.length && !x[i].isEmpty() ? Long.parseLong(x[i]) : 0;
            long q = i < y.length && !y[i].isEmpty() ? Long.parseLong(y[i]) : 0;
            if (p != q) {
                return Long.compare(p, q);
            }
        }
        return 0;
    }

    private static String pfadKodieren(String pfad) throws IOException {
        StringBuilder b = new StringBuilder();
        for (String t : pfad.split("/")) {
            if (b.length() > 0) {
                b.append('/');
            }
            b.append(URLEncoder.encode(t, "UTF-8").replace("+", "%20"));
        }
        return b.toString();
    }

    private static byte[] lesenAlles(InputStream rein, long max) throws IOException {
        ByteArrayOutputStream p = new ByteArrayOutputStream();
        byte[] b = new byte[16384];
        int n;
        while ((n = rein.read(b)) > 0) {
            p.write(b, 0, n);
            if (p.size() > max) {
                throw new IOException("Antwort zu groß");
            }
        }
        return p.toByteArray();
    }

    private HttpURLConnection oeffnen(Netz n, String url, int verbindenMs, int lesenMs) throws IOException {
        HttpURLConnection c = n.oeffnen(url);
        c.setConnectTimeout(verbindenMs);
        c.setReadTimeout(lesenMs);                        // nie hängen: kommt 30 s nichts, gibt es einen Fehler
        c.setRequestProperty("User-Agent", "Zynthian-Zentrale-App");
        return c;
    }

    private String holen(String url) throws IOException {
        HttpURLConnection c = oeffnen(internet, url, 20000, 30000);
        try {
            c.setRequestProperty("Accept", "application/vnd.github+json");
            int code = c.getResponseCode();
            if (code != 200) {
                throw new IOException("GitHub antwortet " + code + (code == 403 ? " (zu viele Anfragen – später nochmal)" : ""));
            }
            try (InputStream rein = c.getInputStream()) {
                return new String(lesenAlles(rein, 32L * 1024 * 1024), StandardCharsets.UTF_8);
            }
        } finally {
            c.disconnect();
        }
    }

    /** Mit dem Zynthian reden (JSON hin, JSON zurück). methode GET/POST, körper JSON oder null */
    private Map<String, Object> zyn(String methode, String pfad, Object koerper, int lesenMs) throws IOException {
        if (basis.isEmpty()) {
            throw new IOException("Zynthian nicht verbunden");
        }
        HttpURLConnection c = oeffnen(zynthian, basis + pfad, 5000, lesenMs);
        try {
            c.setRequestMethod(methode);
            if (!pin.isEmpty()) {
                c.setRequestProperty("X-Zynsimple-Pin", pin);
            }
            if (koerper != null) {
                byte[] b = Json.schreiben(koerper).getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                c.setFixedLengthStreamingMode(b.length);
                try (OutputStream aus = c.getOutputStream()) {
                    aus.write(b);
                }
            }
            int code = c.getResponseCode();
            InputStream rein = code < 400 ? c.getInputStream() : c.getErrorStream();
            String t = rein == null ? "{}" : new String(lesenAlles(rein, 16L * 1024 * 1024), StandardCharsets.UTF_8);
            Map<String, Object> j;
            try {
                j = Json.objekt(t);
            } catch (Exception e) {
                j = new LinkedHashMap<>();
            }
            if (code >= 400 || j.get("fehler") != null) {
                throw new IOException(j.get("fehler") != null ? Json.str(j.get("fehler")) : ("Zynthian antwortet " + code));
            }
            return j;
        } finally {
            c.disconnect();
        }
    }

    // ------------------------------------------------------------------------------------------------
    // Speicher: Pakete (je Programm eins) und Dateien (nach Prüfsumme)
    // ------------------------------------------------------------------------------------------------
    private File paketDatei(String app) {
        return new File(pakete, app + ".json");
    }

    Map<String, Object> paket(String app) {
        File f = paketDatei(app);
        if (!f.isFile()) {
            return null;
        }
        try {
            return Json.objekt(new String(java.nio.file.Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
        } catch (Exception e) {
            f.delete();                                   // kaputt → weg
            return null;
        }
    }

    private void paketSchreiben(String app, Map<String, Object> p) throws IOException {
        File neu = new File(pakete, app + ".json.neu");
        try (OutputStream aus = new FileOutputStream(neu)) {
            aus.write(Json.schreiben(p).getBytes(StandardCharsets.UTF_8));
        }
        if (!neu.renameTo(paketDatei(app))) {
            throw new IOException("Paket ließ sich nicht speichern");
        }
    }

    private void paketLoeschen(String app) {
        paketDatei(app).delete();
    }

    private File blob(String sha) {
        return new File(blobs, sha);
    }

    @SuppressWarnings("unchecked")
    private static List<Map<String, Object>> baum(Map<String, Object> p) {
        Object b = p == null ? null : p.get("baum");
        return b instanceof List ? (List<Map<String, Object>>) b : new ArrayList<>();
    }

    @SuppressWarnings("unchecked")
    private static List<Object> liste(Object o) {
        return o instanceof List ? (List<Object>) o : new ArrayList<>();
    }

    /** gemerkter Stand des Zynthian (was er hat, Repo und Zweig je Programm) */
    Map<String, Object> zynthianStand() {
        File f = new File(ordner, "zynthian.json");
        try {
            return Json.objekt(new String(java.nio.file.Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new LinkedHashMap<>();
        }
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> zApp(Map<String, Object> zs, String app) {
        Object a = zs.get("apps");
        Object x = a instanceof Map ? ((Map<String, Object>) a).get(app) : null;
        return x instanceof Map ? (Map<String, Object>) x : new LinkedHashMap<>();
    }

    /** Stand des Zynthian holen und merken (wenn erreichbar). → true = erreichbar */
    boolean zynthianFragen() {
        try {
            Map<String, Object> j = zyn("GET", "/api/update/handy", null, 10000);
            j.put("gefragt", (double) System.currentTimeMillis());
            try (OutputStream aus = new FileOutputStream(new File(ordner, "zynthian.json"))) {
                aus.write(Json.schreiben(j).getBytes(StandardCharsets.UTF_8));
            }
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    long belegt() {
        long n = 0;
        for (File d : new File[]{blobs, pakete}) {
            File[] fs = d.listFiles();
            if (fs != null) {
                for (File f : fs) {
                    n += f.length();
                }
            }
        }
        return n;
    }

    /** VERSION-Inhalt je Prüfsumme merken – ein unveränderter Stand kostet dann keine Datei-Anfrage */
    private String versionGemerkt(String sha) {
        Object v = merker("versionen").get(sha);
        return v == null ? null : Json.str(v);
    }

    private void versionMerken(String sha, String version) {
        Map<String, Object> m = merker("versionen");
        if (m.size() > 50) {
            m.clear();
        }
        m.put(sha, version);
        try (OutputStream aus = new FileOutputStream(new File(ordner, "versionen.json"))) {
            aus.write(Json.schreiben(m).getBytes(StandardCharsets.UTF_8));
        } catch (IOException ignoriert) {
            // nur ein Merker
        }
    }

    private Map<String, Object> merker(String name) {
        try {
            return Json.objekt(new String(java.nio.file.Files.readAllBytes(new File(ordner, name + ".json").toPath()), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new LinkedHashMap<>();
        }
    }

    // ------------------------------------------------------------------------------------------------
    // Vorladen
    // ------------------------------------------------------------------------------------------------
    private void melden(String t) {
        text = t;
        Melder m = melder;
        if (m != null) {
            try {
                m.stand(stand());
            } catch (Exception ignoriert) {
                // Anzeige darf nie stören
            }
        }
    }

    /** Neuester Commit eines Zweigs (stabil, sonst main) → {commit, zweig} */
    private String[] commit(String repo, String[] zweige) throws IOException {
        IOException letzter = null;
        for (String z : zweige) {
            try {
                Map<String, Object> j = Json.objekt(holen(api + "/repos/" + repo + "/branches/" + z));
                Object c = j.get("commit");
                if (c instanceof Map) {
                    return new String[]{Json.str(((Map<?, ?>) c).get("sha")), z};
                }
            } catch (IOException e) {
                letzter = e;
            }
        }
        throw letzter != null ? letzter : new IOException("Zweig nicht gefunden");
    }

    /** Eine Datei laden (fortsetzbar, geprüft). → geladene Bytes */
    private long dateiLaden(String repo, String commit, String pfad, String sha) throws IOException {
        File ziel = blob(sha);
        if (ziel.isFile()) {
            return 0;
        }
        File teil = new File(blobs, sha + ".teil");
        String url = raw + "/" + repo + "/" + commit + "/" + pfadKodieren(pfad);
        IOException letzter = null;
        for (int v = 0; v < versuche; v++) {
            if (v > 0) {
                try {
                    Thread.sleep(pauseMs * (1L << (v - 1)));
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new IOException("abgebrochen");
                }
            }
            long schon = teil.isFile() ? teil.length() : 0;
            HttpURLConnection c = null;
            try {
                c = oeffnen(internet, url, 20000, 30000);
                if (schon > 0) {
                    c.setRequestProperty("Range", "bytes=" + schon + "-");
                }
                int code = c.getResponseCode();
                boolean anhaengen = code == 206 && schon > 0;
                if (code != 200 && code != 206) {
                    if (code == 416) {
                        teil.delete();
                    }
                    throw new IOException("GitHub antwortet " + code + " für " + pfad);
                }
                long n = 0;
                long erwartet = c.getContentLengthLong();
                try (InputStream rein = c.getInputStream(); OutputStream aus = new FileOutputStream(teil, anhaengen)) {
                    byte[] b = new byte[16384];
                    int k;
                    while ((k = rein.read(b)) > 0) {
                        aus.write(b, 0, k);
                        n += k;
                        ladeBytes += k;
                    }
                }
                if (erwartet > 0 && n < erwartet) {
                    throw new IOException("Verbindung abgerissen bei " + pfad + " – geht mit dem Rest weiter");
                }
                if (!gitSha(teil).equals(sha)) {
                    teil.delete();
                    throw new IOException("Prüfsumme passt nicht: " + pfad);
                }
                if (!teil.renameTo(ziel)) {
                    throw new IOException("Speichern ging nicht: " + pfad);
                }
                return n;
            } catch (IOException e) {
                letzter = e;
            } finally {
                if (c != null) {
                    c.disconnect();
                }
            }
        }
        throw letzter;
    }

    /** Alle Programme vorladen (im eigenen Faden aufrufen). */
    void vorladen() {
        synchronized (this) {
            if (laeuft) {
                return;
            }
            laeuft = true;
        }
        try {
            boolean zynDa = zynthianFragen();
            Map<String, Object> zs = zynthianStand();
            List<String> fehler = new ArrayList<>();
            for (String[] a : APPS) {
                try {
                    vorladenApp(a, zs, zynDa);
                } catch (IOException e) {
                    fehler.add(a[1] + ": " + e.getMessage());
                }
            }
            try (OutputStream aus = new FileOutputStream(new File(ordner, "zuletzt"))) {
                aus.write(Long.toString(System.currentTimeMillis()).getBytes(StandardCharsets.US_ASCII));
            } catch (IOException ignoriert) {
                // nur ein Merker
            }
            aufraeumen();
            aktuell = "";
            melden(fehler.isEmpty() ? "✓ Vorladen fertig" : "Noch nicht alles: " + String.join(" · ", fehler)
                    + " – geht beim nächsten Mal weiter");
        } finally {
            laeuft = false;
            melden(text);
        }
    }

    private void vorladenApp(String[] a, Map<String, Object> zs, boolean zynDa) throws IOException {
        String app = a[0];
        Map<String, Object> za = zApp(zs, app);
        String repo = za.get("repo") != null ? Json.str(za.get("repo")) : a[2];
        List<Object> zw = liste(za.get("zweige"));
        String[] zweige = zw.isEmpty() ? a[3].split(",") : zw.stream().map(Json::str).toArray(String[]::new);
        aktuell = a[1];
        melden("Frage GitHub nach " + a[1] + " …");
        String[] cz = commit(repo, zweige);
        Map<String, Object> p = paket(app);
        String zVersion = za.get("version") == null ? null : Json.str(za.get("version"));
        if (p != null && cz[0].equals(Json.str(p.get("commit"))) && Boolean.TRUE.equals(p.get("fertig")) && !zynDa) {
            return;                                       // schon fertig vorgeladen
        }
        Map<String, Object> t = Json.objekt(holen(api + "/repos/" + repo + "/git/trees/" + cz[0] + "?recursive=1"));
        List<Map<String, Object>> b = new ArrayList<>();
        String versionSha = null;
        for (Object o : liste(t.get("tree"))) {
            Map<?, ?> e = (Map<?, ?>) o;
            if (!"blob".equals(e.get("type"))) {
                continue;
            }
            String pfad = Json.str(e.get("path"));
            if (ausgelassen(pfad)) {
                continue;
            }
            Map<String, Object> x = new LinkedHashMap<>();
            x.put("pfad", pfad);
            x.put("sha", Json.str(e.get("sha")));
            x.put("groesse", (double) Json.zahl(e.get("size")));
            x.put("modus", Json.str(e.get("mode")));
            b.add(x);
            if (pfad.equals("VERSION")) {
                versionSha = Json.str(e.get("sha"));
            }
        }
        if (versionSha == null) {
            throw new IOException("keine VERSION im Repo");
        }
        String version = versionGemerkt(versionSha);
        if (version == null) {
            dateiLaden(repo, cz[0], "VERSION", versionSha);
            version = new String(java.nio.file.Files.readAllBytes(blob(versionSha).toPath()), StandardCharsets.UTF_8).trim();
            versionMerken(versionSha, version);
        }
        if (zVersion != null && !zVersion.isEmpty() && vergleiche(version, zVersion) <= 0) {
            paketLoeschen(app);                           // der Zynthian hat sie schon (oder neuer)
            return;
        }
        // Was braucht der Zynthian? Beim letzten Kontakt gefragt – sonst alles (ohne große Klang-Dateien)
        Set<String> brauche = new HashSet<>();
        boolean gefragt = false;
        if (zynDa) {
            try {
                Map<String, Object> q = new LinkedHashMap<>();
                q.put("app", app);
                q.put("commit", cz[0]);
                q.put("baum", b);
                Map<String, Object> v = zyn("POST", "/api/update/handy/vergleich", q, 60000);
                for (Object s : liste(v.get("fehlt"))) {
                    brauche.add(Json.str(s));
                }
                gefragt = true;
            } catch (IOException ignoriert) {
                // dann alles
            }
        }
        if (!gefragt) {
            if (p != null && cz[0].equals(Json.str(p.get("commit")))) {
                for (Object s : liste(p.get("brauche"))) {
                    brauche.add(Json.str(s));
                }
            } else {
                for (Map<String, Object> e : b) {
                    if (!gross(Json.str(e.get("pfad")), Json.zahl(e.get("groesse")))) {
                        brauche.add(Json.str(e.get("sha")));
                    }
                }
            }
        }
        Map<String, Object> neu = new LinkedHashMap<>();
        neu.put("app", app);
        neu.put("name", a[1]);
        neu.put("repo", repo);
        neu.put("zweig", cz[1]);
        neu.put("commit", cz[0]);
        neu.put("version", version);
        neu.put("baum", b);
        neu.put("brauche", new ArrayList<>(brauche));
        neu.put("fertig", false);
        neu.put("zeit", (double) System.currentTimeMillis());
        paketSchreiben(app, neu);                         // überholte Fassung ist damit ersetzt
        ladeGesamt = 0;
        ladeBytes = 0;
        for (Map<String, Object> e : b) {
            if (brauche.contains(Json.str(e.get("sha"))) && !blob(Json.str(e.get("sha"))).isFile()) {
                ladeGesamt += Json.zahl(e.get("groesse"));
            }
        }
        int i = 0;
        for (Map<String, Object> e : b) {
            String sha = Json.str(e.get("sha"));
            if (!brauche.contains(sha)) {
                continue;
            }
            i++;
            if (i % 5 == 1) {
                melden("Lädt " + a[1] + " " + version + " … " + (ladeGesamt > 0 ? (100 * ladeBytes / ladeGesamt) : 100) + " %");
            }
            dateiLaden(repo, cz[0], Json.str(e.get("pfad")), sha);
        }
        neu.put("fertig", true);
        long bytes = 0;
        for (String sha : brauche) {
            bytes += blob(sha).length();
        }
        neu.put("bytes", (double) bytes);
        paketSchreiben(app, neu);
    }

    // ------------------------------------------------------------------------------------------------
    // Übertragen
    // ------------------------------------------------------------------------------------------------
    void uebertragen() {
        synchronized (this) {
            if (laeuft) {
                return;
            }
            laeuft = true;
        }
        List<String> erg = new ArrayList<>();
        try {
            if (!zynthianFragen()) {
                melden("Zynthian nicht erreichbar – mit dem WLAN „Zynthian“ verbinden");
                return;
            }
            for (String[] a : APPS) {
                Map<String, Object> p = paket(a[0]);
                if (p == null || !Boolean.TRUE.equals(p.get("fertig"))) {
                    continue;
                }
                try {
                    erg.add(uebertragenApp(a, p));
                } catch (IOException e) {
                    erg.add(a[1] + ": " + e.getMessage());
                }
            }
            zynthianFragen();
            aufraeumen();
            aktuell = "";
            melden(erg.isEmpty() ? "Nichts zu übertragen – der Zynthian ist aktuell" : String.join(" · ", erg));
        } finally {
            laeuft = false;
            melden(text);
        }
    }

    private String uebertragenApp(String[] a, Map<String, Object> p) throws IOException {
        String app = a[0];
        String version = Json.str(p.get("version"));
        String zv = Json.str(zApp(zynthianStand(), app).get("version"));
        if (!zv.isEmpty() && vergleiche(version, zv) <= 0) {
            paketLoeschen(app);
            return a[1] + " ist schon " + zv;
        }
        aktuell = a[1];
        Map<String, Object> q = new LinkedHashMap<>();
        q.put("app", app);
        q.put("commit", p.get("commit"));
        q.put("baum", p.get("baum"));
        Map<String, Object> v = zyn("POST", "/api/update/handy/vergleich", q, 120000);
        List<Object> fehlt = liste(v.get("fehlt"));
        if (!liste(v.get("gross_fehlt")).isEmpty()) {
            throw new IOException("braucht große Klang-Dateien – dieses Update nur mit Internet am Zynthian");
        }
        int i = 0;
        for (Object s : fehlt) {
            String sha = Json.str(s);
            File f = blob(sha);
            if (!f.isFile()) {
                for (Map<String, Object> e : baum(p)) {      // fehlt auf dem Handy: mit Internet nachladen
                    if (sha.equals(Json.str(e.get("sha")))) {
                        dateiLaden(Json.str(p.get("repo")), Json.str(p.get("commit")), Json.str(e.get("pfad")), sha);
                        break;
                    }
                }
            }
            melden("Überträgt " + a[1] + " " + version + " … " + (++i) + "/" + fehlt.size());
            schicken(app, sha, f);
        }
        melden("Zynthian installiert " + a[1] + " " + version + " …");
        Map<String, Object> inst = new LinkedHashMap<>();
        inst.put("app", app);
        inst.put("version", version);
        inst.put("zweig", p.get("zweig"));
        inst.put("commit", p.get("commit"));
        inst.put("baum", p.get("baum"));
        zyn("POST", "/api/update/handy/installieren", inst, 120000);
        long ende = System.currentTimeMillis() + wartenMaxMs;
        String fehler = "";
        while (System.currentTimeMillis() < ende) {
            try {
                Thread.sleep(Math.max(50, pauseMs));
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                break;
            }
            if (!zynthianFragen()) {
                continue;                                 // ZynSimple startet die Zentrale neu – geduldig weiter fragen
            }
            Map<String, Object> za = zApp(zynthianStand(), app);
            fehler = Json.str(za.get("fehler"));
            if (vergleiche(Json.str(za.get("version")), version) >= 0) {
                paketLoeschen(app);                       // installiert → weg vom Handy
                return "✓ " + a[1] + " " + version;
            }
            if (Json.str(za.get("laeuft")).isEmpty() && !fehler.isEmpty()) {
                break;
            }
        }
        throw new IOException(fehler.isEmpty() ? "Installation nicht bestätigt" : fehler);
    }

    private void schicken(String app, String sha, File f) throws IOException {
        IOException letzter = null;
        for (int v = 0; v < versuche; v++) {
            HttpURLConnection c = null;
            try {
                c = oeffnen(zynthian, basis + "/api/update/handy/datei?app=" + app + "&sha=" + sha, 5000, 60000);
                c.setRequestMethod("PUT");
                if (!pin.isEmpty()) {
                    c.setRequestProperty("X-Zynsimple-Pin", pin);
                }
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(f.length());
                try (OutputStream aus = c.getOutputStream(); InputStream rein = new FileInputStream(f)) {
                    byte[] b = new byte[65536];
                    int n;
                    while ((n = rein.read(b)) > 0) {
                        aus.write(b, 0, n);
                    }
                }
                int code = c.getResponseCode();
                if (code == 200) {
                    return;
                }
                InputStream e = c.getErrorStream();
                String t = e == null ? "" : new String(lesenAlles(e, 65536), StandardCharsets.UTF_8);
                throw new IOException("Zynthian lehnt ab (" + code + "): " + t);
            } catch (IOException e) {
                letzter = e;
            } finally {
                if (c != null) {
                    c.disconnect();
                }
            }
            try {
                Thread.sleep(pauseMs);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                break;
            }
        }
        throw letzter != null ? letzter : new IOException("abgebrochen");
    }

    // ------------------------------------------------------------------------------------------------
    // Aufräumen und Anzeige
    // ------------------------------------------------------------------------------------------------
    /** → wie viele Bytes frei wurden */
    long aufraeumen() {
        long vorher = belegt();
        Map<String, Object> zs = zynthianStand();
        List<Map<String, Object>> alle = new ArrayList<>();
        for (String[] a : APPS) {
            Map<String, Object> p = paket(a[0]);
            if (p == null) {
                continue;
            }
            String zv = Json.str(zApp(zs, a[0]).get("version"));
            if (!zv.isEmpty() && vergleiche(Json.str(p.get("version")), zv) <= 0) {
                paketLoeschen(a[0]);                      // installiert oder überholt
                continue;
            }
            alle.add(p);
        }
        File[] fremd = pakete.listFiles();                // Pakete von Programmen, die es nicht mehr gibt
        if (fremd != null) {
            Set<String> bekannt = new HashSet<>();
            for (String[] a : APPS) {
                bekannt.add(a[0] + ".json");
            }
            for (File f : fremd) {
                if (!bekannt.contains(f.getName())) {
                    f.delete();
                }
            }
        }
        // Obergrenze: Ältestes zuerst
        alle.sort(Comparator.comparingLong(p -> Json.zahl(p.get("zeit"))));
        while (true) {
            Set<String> gebraucht = new HashSet<>();
            for (Map<String, Object> p : alle) {
                for (Map<String, Object> e : baum(p)) {
                    gebraucht.add(Json.str(e.get("sha")));
                }
            }
            long jetzt = System.currentTimeMillis();
            File[] fs = blobs.listFiles();
            long summe = 0;
            if (fs != null) {
                for (File f : fs) {
                    String n = f.getName();
                    boolean teil = n.endsWith(".teil");
                    String sha = teil ? n.substring(0, n.length() - 5) : n;
                    if (!gebraucht.contains(sha) || (teil && jetzt - f.lastModified() > TEIL_ALTER_MS)) {
                        f.delete();
                    } else {
                        summe += f.length();
                    }
                }
            }
            if (summe <= grenze || alle.isEmpty()) {
                break;
            }
            paketLoeschen(Json.str(alle.remove(0).get("app")));
        }
        return Math.max(0, vorher - belegt());
    }

    String stand() {
        Map<String, Object> s = new LinkedHashMap<>();
        s.put("laeuft", laeuft);
        s.put("text", text);
        s.put("aktuell", aktuell);
        s.put("belegt", (double) belegt());
        s.put("grenze", (double) grenze);
        s.put("verbunden", !basis.isEmpty());
        File z = new File(ordner, "zuletzt");
        s.put("zuletzt", (double) (z.isFile() ? z.lastModified() : 0));
        Map<String, Object> zs = zynthianStand();
        s.put("zynthian_gefragt", zs.get("gefragt"));
        List<Object> apps = new ArrayList<>();
        long bereit = 0;
        List<String> bereitText = new ArrayList<>();
        List<String[]> alle = new ArrayList<>(Arrays.asList(APPS));
        alle.add(new String[]{"barden", "Barden Beats", "", "main", ""});
        for (String[] a : alle) {
            Map<String, Object> x = new LinkedHashMap<>();
            Map<String, Object> za = zApp(zs, a[0]);
            Map<String, Object> p = a[0].equals("barden") ? null : paket(a[0]);
            x.put("app", a[0]);
            x.put("name", a[1]);
            x.put("zynthian", za.get("version"));
            x.put("handy", p == null ? null : p.get("version"));
            boolean fertig = p != null && Boolean.TRUE.equals(p.get("fertig"));
            x.put("fertig", fertig);
            x.put("bytes", p == null ? 0.0 : p.get("bytes"));
            String zustand;
            if (a[0].equals("barden")) {
                zustand = "kommt per git – Update nur mit Internet am Zynthian";
            } else if (fertig) {
                zustand = "bereit zum Übertragen";
                bereit += Json.zahl(p.get("bytes"));
                bereitText.add(a[1] + " " + Json.str(p.get("version")));
            } else if (p != null) {
                zustand = "lädt noch …";
            } else {
                zustand = "aktuell";
            }
            x.put("zustand", zustand);
            apps.add(x);
        }
        s.put("apps", apps);
        s.put("bereit", bereitText.isEmpty() ? "" : "bereit zum Übertragen: " + String.join(", ", bereitText)
                + String.format(java.util.Locale.GERMANY, " (%.1f MB)", bereit / 1e6));
        return Json.schreiben(s);
    }
}
