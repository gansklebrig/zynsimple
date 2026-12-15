package de.gans.zentrale;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.util.Log;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Zynthian-Zentrale als Handy-App: sucht den Zynthian im WLAN und zeigt dann seine Zentrale (Musik, Hochladen,
 * Aufnahmen, Speicher, Tasten, Sichern, Stabilität, Updates). Hochladen geht mit der Dateiauswahl des Handys,
 * Herunterladen (Sicherungen, Aufnahmen, Berichte) landet im Ordner „Download“. Eigene Update-Funktion.
 */
public class MainActivity extends Activity {

    private static final String TAG = "Zentrale";
    private static final String START = "file:///android_asset/start.html";
    private static final int DATEIEN = 7;

    private WebView web;
    private SharedPreferences merker;
    private Sucher sucher;
    private Bote bote;                                   // 📲 Update übers Handy
    private static final long BOTE_ALLE_MS = 3L * 3600 * 1000;
    private Aktualisierer update;
    private ValueCallback<Uri[]> dateiRueck;
    private volatile String zynthian = "";
    /** Lädt die Zentrale nach „gefunden“ nicht binnen dieser Zeit, kommt eine klare Meldung statt endlosem Laden. */
    private static final long LADE_GRENZE_MS = 15000;
    private final android.os.Handler uhr = new android.os.Handler(android.os.Looper.getMainLooper());
    private Runnable ladeWache;

    @Override
    protected void onCreate(Bundle zustand) {
        super.onCreate(zustand);
        merker = getSharedPreferences("zentrale", MODE_PRIVATE);
        sucher = new Sucher(this);
        boteEinrichten();
        web = new WebView(this);
        web.setBackgroundColor(0xFF0B0908);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);              // PIN und gemerkte Ansichten der Zentrale
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setTextZoom(100);

        update = new Aktualisierer(this);
        Aktualisierer.internetNetz = this::internetNetz;
        update.melderSetzen(json -> rufen("window.appUpdate && window.appUpdate(" + json + ")"));
        web.addJavascriptInterface(new Bruecke(), "ZentraleApp");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String h = u.getHost() == null ? "" : u.getHost();
                if ("file".equals(u.getScheme()) || h.equals(zynthian)) {
                    return false;
                }
                try {                                  // fremde Seiten (z. B. GitHub) im Browser öffnen
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignoriert) {
                    // kein Browser – dann eben nicht
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError fehler) {
                if (r.isForMainFrame() && !"file".equals(r.getUrl().getScheme())) {
                    ladeWacheAus();
                    v.loadUrl(START + "?weg=1");       // Verbindung weg → neu suchen
                }
            }

            @Override
            public void onPageCommitVisible(WebView v, String adresse) {
                if (adresse != null && adresse.startsWith("http")) {
                    ladeWacheAus();                    // die Seite kommt an
                }
            }

            @Override
            public void onPageFinished(WebView v, String adresse) {
                if (adresse != null && adresse.startsWith("http")) {
                    ladeWacheAus();
                    v.evaluateJavascript(ZUSATZ, null);
                    update.suchen(true);
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                Log.i(TAG, m.message() + " (" + m.sourceId() + ":" + m.lineNumber() + ")");
                return true;
            }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> rueck, FileChooserParams p) {
                if (dateiRueck != null) {
                    dateiRueck.onReceiveValue(null);
                }
                dateiRueck = rueck;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try {
                    startActivityForResult(Intent.createChooser(i, "Dateien wählen"), DATEIEN);
                } catch (Exception e) {
                    dateiRueck = null;
                    return false;
                }
                return true;
            }
        });
        web.setDownloadListener((adresse, agent, inhalt, typ, laenge) -> herunterladen(adresse, inhalt, typ));

        // Nach einem Neuaufbau (Android hat die App im Hintergrund beendet) immer neu suchen statt die alte Seite
        // wiederherzustellen: die Bindung ans WLAN gilt nur für den alten Prozess – die wiederhergestellte Seite ginge
        // über den Mobilfunk und lüde endlos (bis 1.3). Die Suche fragt die letzte Adresse zuerst (unter 1 s).
        web.loadUrl(START);
    }

    private void ladeWacheAus() {
        if (ladeWache != null) {
            uhr.removeCallbacks(ladeWache);
            ladeWache = null;
        }
    }

    /** Im UI-Faden: nach LADE_GRENZE_MS ohne Seite zurück zur Startseite, mit Klartext, woran es liegt. */
    private void ladeWacheStellen(final String host) {
        ladeWacheAus();
        ladeWache = () -> {
            ladeWache = null;
            web.stopLoading();
            String lage = sucher.netzLage() + (sucher.gebunden() ? " · App ans WLAN gebunden" : " · App nicht ans WLAN gebunden");
            web.loadUrl(START + "?lahm=" + Uri.encode(host) + "&lage=" + Uri.encode(lage));
        };
        uhr.postDelayed(ladeWache, LADE_GRENZE_MS);
    }

    /** Kleiner Knopf in der Zentrale: zurück zur Suche (anderer Zynthian, neu verbinden) – und der Update-Hinweis. */
    private static final String ZUSATZ =
            "(function(){if(document.getElementById('app-knopf'))return;" +
            "var b=document.createElement('button');b.id='app-knopf';b.textContent='⇄';b.title='Verbindung';" +
            "b.style.cssText='position:fixed;right:10px;bottom:10px;z-index:20;width:42px;height:42px;border-radius:21px;" +
            "background:#2a2119;border:1px solid #5a4524;color:#e8b04a;font-size:18px;padding:0';" +
            "b.onclick=function(){ZentraleApp.startseite()};document.body.appendChild(b);" +
            "window.appUpdate=function(s){var u=document.getElementById('app-update');if(!s.neu){if(u)u.remove();return;}" +
            "if(!u){u=document.createElement('button');u.id='app-update';u.style.cssText='position:fixed;left:10px;bottom:10px;z-index:20;" +
            "background:#e8b04a;color:#000;border:0;border-radius:10px;padding:9px 12px;font-weight:700';" +
            "u.onclick=function(){ZentraleApp.updateStarten()};document.body.appendChild(u);}" +
            "u.textContent=s.laeuft?s.laeuft:(s.fehler?'⚠ '+s.fehler:'⬇ App-Update '+s.neu+(s.bereit?' installieren':''));};" +
            "window.appUpdate(JSON.parse(ZentraleApp.updateStand()));" +
            // im Heimnetz die Adresse für unterwegs (Tailscale Funnel) lernen – dann klappt es draußen ohne Eintippen
            "if(location.protocol==='http:'&&ZentraleApp.boteZynthian){ZentraleApp.boteZynthian(location.origin,localStorage.getItem('zs_pin')||'');}" +
            "if(location.protocol==='http:'){fetch('/api/fern').then(function(r){return r.json()}).then(function(d){" +
            "if(d&&d.adresse)ZentraleApp.unterwegsMerken(d.adresse,!!d.offen)}).catch(function(){});}})();";

    private void herunterladen(String adresse, String inhalt, String typ) {
        try {
            String name = URLUtil.guessFileName(adresse, inhalt, typ);
            DownloadManager.Request r = new DownloadManager.Request(Uri.parse(adresse));
            r.setTitle(name);
            r.setDescription("vom Zynthian");
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
            geholtMerken(dm, dm.enqueue(r), name);
            Toast.makeText(this, "⬇ " + name + " → Ordner „Download“", Toast.LENGTH_LONG).show();
        } catch (Exception e) {
            Toast.makeText(this, "Herunterladen ging nicht: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    @Override
    protected void onActivityResult(int code, int ergebnis, Intent daten) {
        if (code == DATEIEN && dateiRueck != null) {
            Uri[] wahl = null;
            if (ergebnis == RESULT_OK && daten != null) {
                if (daten.getClipData() != null) {
                    int n = daten.getClipData().getItemCount();
                    wahl = new Uri[n];
                    for (int i = 0; i < n; i++) {
                        wahl[i] = daten.getClipData().getItemAt(i).getUri();
                    }
                } else if (daten.getData() != null) {
                    wahl = new Uri[]{daten.getData()};
                }
            }
            dateiRueck.onReceiveValue(wahl);
            dateiRueck = null;
            return;
        }
        super.onActivityResult(code, ergebnis, daten);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        Aktualisierer.sichtbar = true;
        Intent frage = Aktualisierer.wartendeBestaetigung;
        if (frage != null) {
            Aktualisierer.wartendeBestaetigung = null;
            try {
                startActivity(frage);
            } catch (RuntimeException e) {
                Log.w(TAG, "Installations-Frage: " + e);
            }
        }
        update.altesWegraeumen();
        update.suchen(true);
        boteVonSelbst();
    }

    @Override
    protected void onPause() {
        super.onPause();
        Aktualisierer.sichtbar = false;
    }

    @Override
    protected void onSaveInstanceState(Bundle zustand) {
        super.onSaveInstanceState(zustand);
        web.saveState(zustand);
        zustand.putString("zynthian", zynthian);
    }

    @Override
    protected void onDestroy() {
        ladeWacheAus();
        sucher.abbrechen();
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }

    // ---- 📲 Update übers Handy -------------------------------------------------------------------------------
    /** Ein Netz mit Internet (auch Mobilfunk, wenn die App an das WLAN „Zynthian“ gebunden ist) – sonst der Standardweg. */
    private Network internetNetz() {
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            Network gebunden = cm.getBoundNetworkForProcess();
            Network ersatz = null;
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities nc = cm.getNetworkCapabilities(n);
                if (nc == null || !nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                        || !nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) {
                    continue;
                }
                if (!n.equals(gebunden)) {
                    return n;
                }
                ersatz = n;
            }
            return ersatz;
        } catch (Exception e) {
            return null;
        }
    }

    private void boteEinrichten() {
        Bote.Netz internet = url -> {
            Network n = internetNetz();
            URL u = new URL(url);
            return (HttpURLConnection) (n != null ? n.openConnection(u) : u.openConnection());
        };
        Bote.Netz zyn = url -> (HttpURLConnection) new URL(url).openConnection();
        bote = new Bote(new File(getFilesDir(), "bote"), internet, zyn);
        bote.melderSetzen(json -> rufen("window.boteStand && window.boteStand(" + json + ")"));
        try {                                            // Internet da (WLAN oder Mobilfunk) → von selbst vorladen
            ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            cm.registerNetworkCallback(new NetworkRequest.Builder()
                    .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).build(), new ConnectivityManager.NetworkCallback() {
                @Override
                public void onAvailable(Network n) {
                    boteVonSelbst();
                }
            });
        } catch (Exception e) {
            Log.w(TAG, "Netz-Melder: " + e);
        }
    }

    /** Beim Start und wenn Internet kommt: aufräumen; höchstens alle 3 Stunden vorladen (GitHub zählt Anfragen). */
    private void boteVonSelbst() {
        new Thread(() -> {
            bote.aufraeumen();
            long zuletzt = new File(new File(getFilesDir(), "bote"), "zuletzt").lastModified();
            if (merker.getBoolean("bote_auto", true) && !bote.laeuft() && System.currentTimeMillis() - zuletzt > BOTE_ALLE_MS) {
                bote.vorladen();
            }
        }, "bote-selbst").start();
    }

    /** Sicherungen und Protokolle vom Zynthian: nur die letzten 3 im Ordner „Download“ behalten. */
    private void geholtMerken(DownloadManager dm, long id, String name) {
        if (!name.toLowerCase(java.util.Locale.ROOT).matches(".*(sicherung|protokoll|diagnose|bericht|\\.log|\\.txt).*")) {
            return;
        }
        String alt = merker.getString("geholt", "");
        java.util.List<String> ids = new java.util.ArrayList<>(java.util.Arrays.asList(alt.isEmpty() ? new String[0] : alt.split(",")));
        ids.add(Long.toString(id));
        while (ids.size() > 3) {
            try {
                dm.remove(Long.parseLong(ids.remove(0)));
            } catch (Exception ignoriert) {
                // schon weg
            }
        }
        merker.edit().putString("geholt", String.join(",", ids)).apply();
    }

    private void rufen(final String js) {
        runOnUiThread(() -> web.evaluateJavascript(js, null));
    }

    private void verbinden(final String host) {
        zynthian = host;
        merker.edit().putString("zuletzt", host).apply();
        runOnUiThread(() -> {
            web.loadUrl("http://" + host + ":" + Sucher.PORT + "/");
            ladeWacheStellen(host);
        });
    }

    /** Fernzugriff von unterwegs: https://name.tailnet.ts.net (Tailscale Funnel der Zentrale, mit Anmeldung) */
    static String fernAdresse(String eingabe) {
        String e = eingabe == null ? "" : eingabe.trim().toLowerCase(java.util.Locale.ROOT);
        String h = e.replaceAll("^https?://", "").replaceAll("[:/?#].*$", "");
        boolean fern = e.startsWith("https://") || h.endsWith(".ts.net");
        if (!fern || !h.matches("[a-z0-9.-]+\\.[a-z]{2,}")) {
            return "";
        }
        return "https://" + h;
    }

    private void verbindenFern(final String url) {
        zynthian = Uri.parse(url).getHost();
        runOnUiThread(() -> {
            ladeWacheAus();
            web.loadUrl(url + "/");
        });
    }

    private void fernVersuchen(final String url) {
        sucher.abbrechen();
        sucher.bindungLoesen();                        // unterwegs braucht Internet – nie über das WLAN „Zynthian“
        new Thread(() -> {
            if (Sucher.istZentraleFern(url, 6000)) {
                merker.edit().putString("unterwegs", url).apply();
                verbindenFern(url);
            } else {
                rufen("window.sucheNichts && window.sucheNichts(" + js("Von unterwegs antwortet unter „" + url
                        + "“ keine Zentrale – ist am Zynthian der Fernzugriff an (Zentrale → Fernzugriff) und hat das Handy Internet?")
                        + ", true)");
            }
        }, "zentrale-fern").start();
    }

    private static String js(String s) {
        return JSONObject.quote(s == null ? "" : s);
    }

    private final class Bruecke {
        @JavascriptInterface
        public String zuletzt() {
            return merker.getString("zuletzt", "");
        }

        @JavascriptInterface
        public void suchen() {
            sucher.abbrechen();
            sucher.suchen(merker.getString("zuletzt", ""), new Sucher.Ergebnis() {
                @Override
                public void stand(String text, int geprueft, int gesamt) {
                    rufen("window.sucheStand && window.sucheStand(" + js(text) + "," + geprueft + "," + gesamt + ")");
                }

                @Override
                public void gefunden(String adresse) {
                    rufen("window.sucheGefunden && window.sucheGefunden(" + js(adresse) + ")");
                    verbinden(adresse);
                }

                @Override
                public void nichts(String grund) {
                    rufen("window.sucheNichts && window.sucheNichts(" + js(grund) + ")");
                }
            });
        }

        /** gemerkte Adresse für unterwegs („“ = noch keine) */
        @JavascriptInterface
        public String unterwegs() {
            return merker.getString("unterwegs", "");
        }

        @JavascriptInterface
        public void unterwegsMerken(String adresse, boolean offen) {
            String u = fernAdresse(adresse);
            if (!u.isEmpty()) {
                merker.edit().putString("unterwegs", u).putBoolean("unterwegs_offen", offen).apply();
            }
        }

        @JavascriptInterface
        public boolean unterwegsOffen() {
            return merker.getBoolean("unterwegs_offen", true);
        }

        @JavascriptInterface
        public void fern(String eingabe) {
            String u = fernAdresse(eingabe == null || eingabe.isEmpty() ? merker.getString("unterwegs", "") : eingabe);
            if (u.isEmpty()) {
                rufen("window.sucheNichts && window.sucheNichts(" + js("Noch keine Adresse für unterwegs – einmal im WLAN verbinden, dann merkt die App sie sich.") + ", true)");
                return;
            }
            fernVersuchen(u);
        }

        /** Adresse von Hand (falls die Suche ihn nicht findet, z. B. in einem anderen Teilnetz) – oder die https-Adresse für unterwegs */
        @JavascriptInterface
        public void adresse(final String eingabe) {
            String fern = fernAdresse(eingabe);
            if (!fern.isEmpty()) {
                fernVersuchen(fern);
                return;
            }
            final String h = eingabe.trim().replaceAll("^https?://", "").replaceAll("[:/].*$", "");
            if (h.isEmpty()) {
                return;
            }
            sucher.abbrechen();
            new Thread(() -> {
                if (sucher.pruefenUndBinden(h)) {
                    verbinden(h);
                } else {
                    rufen("window.sucheNichts && window.sucheNichts(" + js("Unter „" + h + "“ antwortet keine Zynthian-Zentrale.") + ")");
                }
            }, "zentrale-adresse").start();
        }

        // ---- 📲 Update übers Handy
        @JavascriptInterface
        public String boteStand() {
            return bote.stand();
        }

        @JavascriptInterface
        public void boteZynthian(String basis, String pin) {
            bote.zynthianSetzen(basis, pin);
        }

        @JavascriptInterface
        public void boteVorladen() {
            new Thread(bote::vorladen, "bote-vorladen").start();
        }

        @JavascriptInterface
        public void boteUebertragen() {
            new Thread(bote::uebertragen, "bote-uebertragen").start();
        }

        @JavascriptInterface
        public void boteAufraeumen() {
            new Thread(() -> {
                long frei = bote.aufraeumen();
                rufen("window.boteStand && window.boteStand(" + bote.stand() + ", " + frei + ")");
            }, "bote-aufraeumen").start();
        }

        @JavascriptInterface
        public boolean boteAutomatisch() {
            return merker.getBoolean("bote_auto", true);
        }

        @JavascriptInterface
        public void boteAutomatischSetzen(boolean an) {
            merker.edit().putBoolean("bote_auto", an).apply();
            if (an) {
                boteVonSelbst();
            }
        }

        @JavascriptInterface
        public void startseite() {
            sucher.abbrechen();
            runOnUiThread(() -> {
                ladeWacheAus();
                web.loadUrl(START + "?wahl=1");
            });
        }

        @JavascriptInterface
        public String version() {
            return update.installierteVersion();
        }

        // ---- Update
        @JavascriptInterface
        public String updateStand() {
            return update.stand();
        }

        @JavascriptInterface
        public void updateSuchen() {
            update.suchen(false);
        }

        @JavascriptInterface
        public void updateStarten() {
            if (!update.darfInstallieren()) {
                runOnUiThread(() -> Aktualisierer.erlaubnisOeffnen(MainActivity.this));
                return;
            }
            update.aktualisieren();
        }

        @JavascriptInterface
        public void updateAufraeumen() {
            update.aufraeumen();
        }

        @JavascriptInterface
        public void updateEinstellen(String was, boolean an) {
            update.einstellen(was, an);
        }
    }
}
