package de.gans.zentrale;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.net.ConnectivityManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Update direkt aus der App: fragt die Releases auf GitHub ab, lädt Zynthian-Zentrale.apk und übergibt sie Androids
 * Installer (die Verbindung zum Zynthian bleiben erhalten).
 *
 *  • sucht beim Öffnen und danach alle 6 Stunden (abschaltbar), nie blockierend
 *  • lädt im WLAN schon im Hintergrund vor (abschaltbar) – dann ist das Update ein Tipp
 *  • ein abgebrochener Download wird an der Stelle fortgesetzt, an der er stehen blieb
 *  • eine fertig geladene, noch nicht installierte Version wird ohne neuen Download angeboten („Installation fortsetzen“)
 *  • räumt auf: Reste anderer Versionen, beschädigte und überholte Installationsdateien
 *
 * Die Oberfläche (Menü → Update) fragt den Stand als JSON ab und bekommt jede Änderung über {@link Melder}.
 */
public final class Aktualisierer {
    /** liefert ein Netz mit Internet (oder null = Standardweg) – von der MainActivity gesetzt */
    static volatile java.util.function.Supplier<android.net.Network> internetNetz;


    /** bekommt jede Änderung des Stands (läuft auf einem Hintergrund-Faden) */
    public interface Melder {
        void stand(String json);
    }

    private static final String REPO = "gansklebrig/zynsimple";
    private static final String API = "https://api.github.com/repos/" + REPO + "/releases?per_page=30";
    private static final String DATEI = "Zynthian-Zentrale.apk";
    private static final Pattern TAG = Pattern.compile("^zentrale-app-v(\\d+(?:\\.\\d+)*)\\.(\\d+)$");
    private static final long SUCH_ABSTAND_MS = 6L * 60 * 60 * 1000;
    private static final int VERSIONSCODE_GRUND = 1000;          // versionCode = 1000 + Lauf-Nummer (siehe build.gradle.kts)

    private final Context ctx;
    private final SharedPreferences merker;
    private volatile Melder melder;

    private volatile boolean beschaeftigt;
    private volatile String laeuft = "";
    private volatile float fortschritt = -1f;
    private volatile String fehler = "";

    /** Ist die App gerade sichtbar? Nur dann darf Androids Bestätigung direkt erscheinen. */
    static volatile boolean sichtbar;
    /** Bestätigung, die ankam, während die App im Hintergrund war – wird beim nächsten Öffnen gezeigt. */
    static volatile Intent wartendeBestaetigung;
    static volatile Aktualisierer einziger;

    public Aktualisierer(Context c) {
        ctx = c.getApplicationContext();
        merker = ctx.getSharedPreferences("update", Context.MODE_PRIVATE);
        einziger = this;
    }

    public void melderSetzen(Melder m) {
        melder = m;
    }

    // ------------------------------------------------------------------ Versionen

    @SuppressWarnings("deprecation")
    private PackageInfo paket() throws Exception {
        return ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0);
    }

    /** Lauf-Nummer der installierten Version (die letzte Zahl der Version, z. B. 6 bei 1.1.6) */
    @SuppressWarnings("deprecation")
    public int installierterLauf() {
        try {
            PackageInfo p = paket();
            long code = Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode;
            return (int) code - VERSIONSCODE_GRUND;
        } catch (Exception e) {
            return 0;
        }
    }

    public String installierteVersion() {
        try {
            String n = paket().versionName;
            return n == null ? "?" : n;
        } catch (Exception e) {
            return "?";
        }
    }

    private int neuLauf() {
        return merker.getInt("neuLauf", 0);
    }

    private boolean neuesDa() {
        return neuLauf() > installierterLauf();
    }

    // ------------------------------------------------------------------ Dateien

    private File ordner() {
        File o = new File(ctx.getCacheDir(), "update");
        //noinspection ResultOfMethodCallIgnored
        o.mkdirs();
        return o;
    }

    private File apk(int lauf) {
        return new File(ordner(), "Zentrale-" + lauf + ".apk");
    }

    private File teil(int lauf) {
        return new File(ordner(), "Zentrale-" + lauf + ".apk.teil");
    }

    private static String sha256(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        try (InputStream rein = new FileInputStream(f)) {
            byte[] p = new byte[65536];
            int n;
            while ((n = rein.read(p)) > 0) {
                md.update(p, 0, n);
            }
        }
        StringBuilder s = new StringBuilder();
        for (byte b : md.digest()) {
            s.append(String.format("%02x", b));
        }
        return s.toString();
    }

    /** Passt die Datei genau zum Release (Größe und – falls bekannt – Prüfsumme)? */
    private boolean passt(File f, long groesse, String sha) {
        try {
            if (!f.isFile() || f.length() == 0) {
                return false;
            }
            if (groesse > 0 && f.length() != groesse) {
                return false;
            }
            return sha == null || sha.isEmpty() || sha.equals(sha256(f));
        } catch (Exception e) {
            return false;
        }
    }

    /** Liegt die neueste Version schon vollständig und unversehrt auf dem Gerät? (geprüft wird nur, wenn sich die Datei geändert hat) */
    private boolean bereit() {
        if (!neuesDa()) {
            return false;
        }
        File f = apk(neuLauf());
        if (!f.isFile()) {
            return false;
        }
        String marke = f.length() + "/" + f.lastModified() + "/" + neuLauf();
        if (marke.equals(merker.getString("geprueft", ""))) {
            return true;
        }
        if (passt(f, merker.getLong("neuGroesse", -1), merker.getString("neuSha", ""))) {
            merker.edit().putString("geprueft", marke).apply();
            return true;
        }
        return false;
    }

    /** Was weg kann: Reste anderer Versionen, beschädigte Dateien, Installationsdateien schon installierter Versionen. */
    private File[] reste() {
        File[] alle = ordner().listFiles();
        if (alle == null) {
            return new File[0];
        }
        java.util.ArrayList<File> weg = new java.util.ArrayList<>();
        boolean neu = neuesDa();
        File gut = neu ? apk(neuLauf()) : null;
        File halb = neu ? teil(neuLauf()) : null;
        for (File f : alle) {
            if (f.equals(halb)) {
                continue;                                   // angefangener Download der neuesten Version: wird fortgesetzt
            }
            if (f.equals(gut) && bereit()) {
                continue;                                   // fertig geladen, wartet auf die Installation
            }
            weg.add(f);
        }
        return weg.toArray(new File[0]);
    }

    /** Nach einem gelungenen Update (oder wenn nichts Neues ansteht) brauchen die Installationsdateien nur noch Platz. */
    public void altesWegraeumen() {
        if (!beschaeftigt && !neuesDa()) {
            for (File f : reste()) {
                //noinspection ResultOfMethodCallIgnored
                f.delete();
            }
        }
    }

    public void aufraeumen() {
        for (File f : reste()) {
            //noinspection ResultOfMethodCallIgnored
            f.delete();
        }
        melden();
    }

    // ------------------------------------------------------------------ Stand für die Oberfläche

    public String stand() {
        try {
            JSONObject j = new JSONObject();
            j.put("installiert", installierteVersion());
            j.put("neu", neuesDa() ? merker.getString("neuVersion", "") : "");
            j.put("neuerungen", neuesDa() ? merker.getString("neuText", "") : "");
            j.put("groesse", merker.getLong("neuGroesse", -1));
            boolean bereit = !beschaeftigt && bereit();
            j.put("bereit", bereit);
            File halb = teil(neuLauf());
            j.put("angefangen", neuesDa() && !bereit && halb.isFile() ? halb.length() : 0);
            j.put("laeuft", laeuft);
            j.put("fortschritt", fortschritt);
            j.put("fehler", fehler);
            long bytes = 0;
            File[] r = beschaeftigt ? new File[0] : reste();
            for (File f : r) {
                bytes += f.length();
            }
            j.put("reste", r.length);
            j.put("resteBytes", bytes);
            j.put("auto", merker.getBoolean("auto", true));
            j.put("vorladen", merker.getBoolean("vorladen", true));
            j.put("gesucht", merker.getLong("gesucht", 0));
            j.put("darf", darfInstallieren());
            return j.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    private void melden() {
        Melder m = melder;
        if (m != null) {
            m.stand(stand());
        }
    }

    public void einstellen(String was, boolean an) {
        if ("auto".equals(was) || "vorladen".equals(was)) {
            merker.edit().putBoolean(was, an).apply();
        }
        melden();
    }

    // ------------------------------------------------------------------ Suchen

    private static HttpURLConnection oeffnen(String adresse, String annehmen) throws Exception {
        // Ist die App an das WLAN „Zynthian“ gebunden (kein Internet), geht die Update-Suche über ein Netz mit Internet.
        android.net.Network n = internetNetz == null ? null : internetNetz.get();
        URL u = new URL(adresse);
        HttpURLConnection c = (HttpURLConnection) (n != null ? n.openConnection(u) : u.openConnection());
        c.setConnectTimeout(15000);
        c.setReadTimeout(30000);
        c.setInstanceFollowRedirects(true);
        c.setRequestProperty("Accept", annehmen);
        c.setRequestProperty("User-Agent", "Zynthian-Zentrale-App");
        return c;
    }

    private static String lesen(InputStream rein) throws Exception {
        ByteArrayOutputStream p = new ByteArrayOutputStream();
        byte[] s = new byte[16384];
        int n;
        while ((n = rein.read(s)) > 0) {
            p.write(s, 0, n);
        }
        return new String(p.toByteArray(), StandardCharsets.UTF_8);
    }

    /** Neuestes Release abfragen (blockiert). Merkt sich Version, Größe, Prüfsumme und Adresse. */
    private void abfragen() throws Exception {
        HttpURLConnection c = oeffnen(API, "application/vnd.github+json");
        String text;
        try {
            int code = c.getResponseCode();
            if (code == 403 || code == 429) {
                throw new Exception("GitHub hat die Abfrage gerade begrenzt – später noch einmal");
            }
            if (code != 200) {
                throw new Exception("GitHub antwortet mit Fehler " + code);
            }
            text = lesen(c.getInputStream());
        } finally {
            c.disconnect();
        }
        JSONArray liste = new JSONArray(text);
        int besterLauf = 0;
        SharedPreferences.Editor e = merker.edit().putLong("gesucht", System.currentTimeMillis());
        for (int i = 0; i < liste.length(); i++) {
            JSONObject r = liste.getJSONObject(i);
            if (r.optBoolean("draft") || r.optBoolean("prerelease")) {
                continue;
            }
            Matcher m = TAG.matcher(r.optString("tag_name"));
            if (!m.matches()) {
                continue;
            }
            int lauf = Integer.parseInt(m.group(2));
            if (lauf <= besterLauf) {
                continue;
            }
            JSONArray dateien = r.optJSONArray("assets");
            for (int k = 0; dateien != null && k < dateien.length(); k++) {
                JSONObject a = dateien.getJSONObject(k);
                if (!DATEI.equals(a.optString("name"))) {
                    continue;
                }
                besterLauf = lauf;
                String sha = a.optString("digest");
                String notiz = r.optString("body");
                int ende = notiz.indexOf("Installieren:");
                e.putInt("neuLauf", lauf)
                        .putString("neuVersion", m.group(1) + "." + lauf)
                        .putString("neuAdresse", a.optString("browser_download_url"))
                        .putLong("neuGroesse", a.optLong("size", -1))
                        .putString("neuSha", sha.startsWith("sha256:") ? sha.substring(7).toLowerCase() : "")
                        .putString("neuText", (ende >= 0 ? notiz.substring(0, ende) : notiz).trim());
            }
        }
        e.apply();
    }

    /** Knopf „Nach Update suchen“ – und die stille Suche beim Öffnen (still = nur, wenn sie fällig ist; Fehler bleiben stumm). */
    public void suchen(final boolean still) {
        if (beschaeftigt) {
            return;
        }
        if (still && (!merker.getBoolean("auto", true) || System.currentTimeMillis() - merker.getLong("gesucht", 0) < SUCH_ABSTAND_MS)) {
            if (still) {
                vorladenFallsErlaubt();
            }
            return;
        }
        beschaeftigt = true;
        laeuft = still ? "" : "Suche nach Update …";
        fehler = "";
        melden();
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    abfragen();
                } catch (Exception e) {
                    if (!still) {
                        fehler = e instanceof java.io.IOException ? "Kein Internet oder GitHub nicht erreichbar" : String.valueOf(e.getMessage());
                    }
                }
                beschaeftigt = false;
                laeuft = "";
                melden();
                if (still) {
                    vorladenFallsErlaubt();
                }
            }
        }, "zentrale-update-suche").start();
    }

    private boolean imWlan() {
        try {
            ConnectivityManager cm = (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            return cm != null && cm.getActiveNetworkInfo() != null && !cm.isActiveNetworkMetered();
        } catch (Exception e) {
            return false;
        }
    }

    /** Im WLAN die neue Version schon mal holen – installiert wird erst auf Tipp. */
    private void vorladenFallsErlaubt() {
        if (beschaeftigt || !neuesDa() || !merker.getBoolean("vorladen", true) || !imWlan() || bereit()) {
            return;
        }
        starten(false);
    }

    // ------------------------------------------------------------------ Laden und Installieren

    public boolean darfInstallieren() {
        return ctx.getPackageManager().canRequestPackageInstalls();
    }

    public static void erlaubnisOeffnen(Activity a) {
        try {
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.getPackageName())));
        } catch (Exception ignoriert) {
            // manche Geräte kennen die Seite nicht – dann fragt Androids Installer selbst
        }
    }

    /** Knopf „Jetzt aktualisieren“ / „Installation fortsetzen“. */
    public void aktualisieren() {
        starten(true);
    }

    private void starten(final boolean installieren) {
        if (beschaeftigt || !neuesDa()) {
            return;
        }
        beschaeftigt = true;
        fehler = "";
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    File datei = laden();
                    if (installieren) {
                        laeuft = "Wird installiert …";
                        fortschritt = -1f;
                        melden();
                        uebergeben(datei);
                    }
                } catch (Exception e) {
                    if (installieren) {
                        fehler = e instanceof java.io.IOException
                                ? "Download unterbrochen – beim nächsten Versuch geht es an derselben Stelle weiter" : String.valueOf(e.getMessage());
                    }
                }
                beschaeftigt = false;
                laeuft = "";
                fortschritt = -1f;
                melden();
            }
        }, "zentrale-update").start();
    }

    /** Lädt die neueste Version (blockiert). Liegt sie schon da, kommt sie sofort zurück; ein Rest wird fortgesetzt. */
    private File laden() throws Exception {
        int lauf = neuLauf();
        long groesse = merker.getLong("neuGroesse", -1);
        String sha = merker.getString("neuSha", "");
        File ziel = apk(lauf);
        if (bereit()) {
            return ziel;
        }
        //noinspection ResultOfMethodCallIgnored
        ziel.delete();
        File halb = teil(lauf);
        File[] alle = ordner().listFiles();
        for (int i = 0; alle != null && i < alle.length; i++) {      // Reste anderer Versionen brauchen nur Platz
            if (!alle[i].equals(halb)) {
                //noinspection ResultOfMethodCallIgnored
                alle[i].delete();
            }
        }
        long da = halb.isFile() ? halb.length() : 0;
        if (groesse > 0 && da >= groesse) {
            //noinspection ResultOfMethodCallIgnored
            halb.delete();
            da = 0;
        }
        laeuft = da > 0 ? "Download wird fortgesetzt …" : "Wird geladen …";
        fortschritt = groesse > 0 ? (float) da / groesse : -1f;
        melden();
        HttpURLConnection c = oeffnen(merker.getString("neuAdresse", ""), "application/octet-stream");
        try {
            if (da > 0) {
                c.setRequestProperty("Range", "bytes=" + da + "-");
            }
            int code = c.getResponseCode();
            if (code == 200) {
                da = 0;                                     // der Server schickt alles neu
            } else if (code != 206) {
                throw new Exception("Download fehlgeschlagen (Fehler " + code + ")");
            }
            long zuletzt = 0;
            try (InputStream rein = c.getInputStream(); OutputStream raus = new FileOutputStream(halb, da > 0)) {
                byte[] p = new byte[65536];
                int n;
                while ((n = rein.read(p)) > 0) {
                    raus.write(p, 0, n);
                    da += n;
                    long jetzt = System.currentTimeMillis();
                    if (jetzt - zuletzt > 250) {
                        zuletzt = jetzt;
                        fortschritt = groesse > 0 ? Math.min(1f, (float) da / groesse) : -1f;
                        melden();
                    }
                }
            }
        } finally {
            c.disconnect();
        }
        if (groesse > 0 && da < groesse) {
            throw new java.io.IOException("unvollständig");       // Rest bleibt liegen: nächstes Mal weiter
        }
        laeuft = "Wird geprüft …";
        fortschritt = -1f;
        melden();
        if (!passt(halb, groesse, sha)) {
            //noinspection ResultOfMethodCallIgnored
            halb.delete();
            throw new Exception("Die geladene Datei ist beschädigt – bitte noch einmal versuchen");
        }
        if (!halb.renameTo(ziel)) {
            throw new Exception("Die Datei ließ sich nicht speichern");
        }
        return ziel;
    }

    /** Übergibt die APK an Androids Installer; Android fragt dann „Aktualisieren?“. */
    private void uebergeben(File datei) throws Exception {
        PackageInstaller pi = ctx.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        sp.setAppPackageName(ctx.getPackageName());
        if (Build.VERSION.SDK_INT >= 31) {
            sp.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        }
        int id = pi.createSession(sp);
        try (PackageInstaller.Session s = pi.openSession(id)) {
            try (OutputStream raus = s.openWrite(DATEI, 0, datei.length()); InputStream rein = new FileInputStream(datei)) {
                byte[] p = new byte[65536];
                int n;
                while ((n = rein.read(p)) > 0) {
                    raus.write(p, 0, n);
                }
                s.fsync(raus);
            }
            int flaggen = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            Intent rueck = new Intent(ctx, InstallEmpfaenger.class);
            s.commit(PendingIntent.getBroadcast(ctx, id, rueck, flaggen).getIntentSender());
        } catch (Exception e) {
            try {
                pi.abandonSession(id);
            } catch (Exception ignoriert) {
                // schon weg
            }
            throw new Exception("Die Installation ließ sich nicht starten: " + e.getMessage());
        }
    }

    /** Rückmeldung von Androids Installer (über {@link InstallEmpfaenger}). */
    void installerMeldet(String text) {
        fehler = text == null ? "" : text;
        melden();
    }
}
