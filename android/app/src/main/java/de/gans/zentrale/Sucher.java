package de.gans.zentrale;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Findet den Zynthian im WLAN: zuerst die zuletzt benutzte Adresse, dann „zynthian.local“, dann das ganze eigene
 * Netz (/24, 48 Anfragen gleichzeitig, je 400 ms). Erkannt wird er an der Zentrale auf Port 8091.
 */
final class Sucher {

    interface Ergebnis {
        void stand(String text, int geprueft, int gesamt);

        void gefunden(String adresse);

        void nichts(String grund);
    }

    static final int PORT = 8091;

    private final Context ctx;
    private volatile boolean abbrechen;

    Sucher(Context c) {
        ctx = c.getApplicationContext();
    }

    void abbrechen() {
        abbrechen = true;
    }

    /** Antwortet unter dieser Adresse die Zynthian-Zentrale? */
    /** Zentrale über den Fernzugriff (https, Tailscale Funnel): die Anmeldeseite ist offen, das Manifest auch */
    static boolean istZentraleFern(String url, int zeitMs) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url + "/manifest.webmanifest").openConnection();
            c.setConnectTimeout(zeitMs);
            c.setReadTimeout(zeitMs);
            if (c.getResponseCode() != 200) {
                return false;
            }
            try (InputStream rein = c.getInputStream()) {
                ByteArrayOutputStream p = new ByteArrayOutputStream();
                byte[] b = new byte[4096];
                int n;
                while ((n = rein.read(b)) > 0 && p.size() < 16384) {
                    p.write(b, 0, n);
                }
                return new String(p.toByteArray(), StandardCharsets.UTF_8).contains("Zynthian-Zentrale");
            }
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) {
                c.disconnect();
            }
        }
    }

    static boolean istZentrale(String host, int zeitMs) {
        // erst nur den Anschluss prüfen (schnell), dann die Seite
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress(host, PORT), zeitMs);
        } catch (Exception e) {
            return false;
        }
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL("http://" + host + ":" + PORT + "/manifest.webmanifest").openConnection();
            c.setConnectTimeout(zeitMs * 3);
            c.setReadTimeout(zeitMs * 5);
            if (c.getResponseCode() != 200) {
                return false;
            }
            try (InputStream rein = c.getInputStream()) {
                ByteArrayOutputStream p = new ByteArrayOutputStream();
                byte[] b = new byte[4096];
                int n;
                while ((n = rein.read(b)) > 0 && p.size() < 16384) {
                    p.write(b, 0, n);
                }
                return new String(p.toByteArray(), StandardCharsets.UTF_8).contains("Zynthian-Zentrale");
            }
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) {
                c.disconnect();
            }
        }
    }

    /** Eigene IPv4-Adressen im WLAN/LAN (mit Präfixlänge). */
    private List<LinkAddress> eigeneNetze() {
        List<LinkAddress> erg = new ArrayList<>();
        try {
            ConnectivityManager cm = (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            Network[] netze = cm.getAllNetworks();
            for (Network n : netze) {
                LinkProperties lp = cm.getLinkProperties(n);
                if (lp == null) {
                    continue;
                }
                String name = lp.getInterfaceName() == null ? "" : lp.getInterfaceName();
                if (name.startsWith("rmnet") || name.startsWith("ccmni")) {
                    continue;                                   // Mobilfunk: dort ist kein Zynthian
                }
                for (LinkAddress la : lp.getLinkAddresses()) {
                    if (la.getAddress() instanceof Inet4Address && !la.getAddress().isLoopbackAddress()) {
                        erg.add(la);
                    }
                }
            }
        } catch (Exception ignoriert) {
            // ohne Netzinfo: nur die Namen versuchen
        }
        return erg;
    }

    void suchen(final String zuletzt, final Ergebnis e) {
        abbrechen = false;
        new Thread(() -> {
            if (zuletzt != null && !zuletzt.isEmpty()) {
                e.stand("Versuche " + zuletzt + " …", 0, 0);
                if (istZentrale(zuletzt, 900)) {
                    e.gefunden(zuletzt);
                    return;
                }
            }
            e.stand("Frage nach „zynthian.local“ …", 0, 0);
            for (String name : new String[]{"zynthian.local", "zynthian"}) {
                if (abbrechen) {
                    return;
                }
                try {
                    InetAddress[] a = InetAddress.getAllByName(name);
                    for (InetAddress x : a) {
                        if (x instanceof Inet4Address && istZentrale(x.getHostAddress(), 900)) {
                            e.gefunden(x.getHostAddress());
                            return;
                        }
                    }
                } catch (Exception ignoriert) {
                    // Name im Netz unbekannt – dann durchsuchen
                }
            }
            List<LinkAddress> netze = eigeneNetze();
            if (netze.isEmpty()) {
                e.nichts("Kein WLAN – das Handy muss im selben WLAN sein wie der Zynthian.");
                return;
            }
            List<String> ziele = new ArrayList<>();
            for (LinkAddress la : netze) {
                byte[] b = la.getAddress().getAddress();
                String eigen = la.getAddress().getHostAddress();
                String basis = (b[0] & 255) + "." + (b[1] & 255) + "." + (b[2] & 255) + ".";
                for (int i = 1; i < 255; i++) {
                    String h = basis + i;
                    if (!h.equals(eigen) && !ziele.contains(h)) {
                        ziele.add(h);
                    }
                }
            }
            final int gesamt = ziele.size();
            final AtomicInteger geprueft = new AtomicInteger();
            final AtomicReference<String> treffer = new AtomicReference<>();
            ExecutorService pool = Executors.newFixedThreadPool(48);
            for (final String h : ziele) {
                pool.execute(() -> {
                    if (abbrechen || treffer.get() != null) {
                        return;
                    }
                    if (istZentrale(h, 400)) {
                        treffer.compareAndSet(null, h);
                    }
                    int n = geprueft.incrementAndGet();
                    if (n % 16 == 0) {
                        e.stand("Durchsuche das WLAN …", n, gesamt);
                    }
                });
            }
            pool.shutdown();
            try {
                while (!pool.awaitTermination(200, TimeUnit.MILLISECONDS)) {
                    if (treffer.get() != null || abbrechen) {
                        pool.shutdownNow();
                        break;
                    }
                }
            } catch (InterruptedException ignoriert) {
                pool.shutdownNow();
            }
            if (abbrechen) {
                return;
            }
            if (treffer.get() != null) {
                e.gefunden(treffer.get());
            } else {
                e.nichts("Kein Zynthian gefunden. Ist er an und im selben WLAN? (Die Zentrale läuft auf Port 8091.)");
            }
        }, "zentrale-suche").start();
    }
}
