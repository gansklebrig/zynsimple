package de.gans.zentrale;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Findet den Zynthian: zuerst die zuletzt benutzte Adresse und die feste Adresse seines eigenen WLANs (10.42.0.1),
 * dann „zynthian.local“, dann die Netze des Handys (/24, 48 Anfragen gleichzeitig, je 400 ms) – auch den eigenen
 * Hotspot des Handys (der steht nicht unter den „Netzen“ von Android, nur unter den Anschlüssen) und typische
 * Hotspot-Netze. Erkannt wird er an der Zentrale auf Port 8091.
 *
 * WLAN ohne Internet (das eigene WLAN „Zynthian“): Android schickt dann alles über den Mobilfunk. Deshalb fragt die
 * Suche über jedes WLAN einzeln und bindet die App an das WLAN, in dem der Zynthian antwortet (nur wenn es kein
 * Internet hat – sonst bleibt alles, wie es ist). Eine neue Suche und „von unterwegs“ lösen die Bindung wieder.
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
    private volatile boolean gebunden;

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

    /** feste Adresse des Zynthian in seinem eigenen WLAN „Zynthian“ */
    static final String EIGENES_WLAN = "10.42.0.1";
    /** typische Hotspot-Netze (ältere Android-Handys, iPhone, NetworkManager) – falls das Handy sie nicht selbst meldet */
    private static final String[] HOTSPOT_NETZE = {"192.168.43.", "172.20.10.", "10.42.0."};

    static boolean istZentrale(String host, int zeitMs) {
        return istZentrale(null, host, zeitMs);
    }

    /** Antwortet unter dieser Adresse die Zynthian-Zentrale? net = über dieses Netz fragen (null = wie Android will) */
    static boolean istZentrale(Network net, String host, int zeitMs) {
        // erst nur den Anschluss prüfen (schnell), dann die Seite
        try (Socket s = net != null ? net.getSocketFactory().createSocket() : new Socket()) {
            s.connect(new InetSocketAddress(host, PORT), zeitMs);
        } catch (Exception e) {
            return false;
        }
        HttpURLConnection c = null;
        try {
            URL u = new URL("http://" + host + ":" + PORT + "/manifest.webmanifest");
            c = (HttpURLConnection) (net != null ? net.openConnection(u) : u.openConnection());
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

    private ConnectivityManager cm() {
        return (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
    }

    /** Bindung an ein WLAN ohne Internet lösen (neue Suche, „von unterwegs“, App-Update) */
    void bindungLoesen() {
        gebunden = false;
        try {
            cm().bindProcessToNetwork(null);
        } catch (Exception ignoriert) {
            // ohne Rechte/alt – nichts zu lösen
        }
    }

    /**
     * Die App an das WLAN binden, über das der Zynthian geantwortet hat – immer (seit 1.4). Bis 1.3 nur, solange
     * Android das WLAN als „ohne Internet“ führte. Galt es als „mit Internet“ (Zynthian teilt sein Internet) und lief am
     * Handy ein VPN, nahm die Seite (WebView) den Standardweg des Handys – der Zynthian war „gefunden“, die Zentrale lud
     * aber nicht. Updates von GitHub gehen über {@code MainActivity.internetNetz()} weiter ins Internet.
     */
    private void binden(Network net) {
        gebunden = false;
        if (net == null) {
            return;
        }
        try {
            gebunden = cm().bindProcessToNetwork(net);
        } catch (Exception ignoriert) {
            // dann eben ohne Bindung
        }
    }

    /** Ist die App gerade an ein WLAN gebunden? (für die Meldung, wenn die Zentrale trotzdem nicht lädt) */
    boolean gebunden() {
        return gebunden;
    }

    /** In Worten, wie das Handy gerade verbunden ist – für die Meldung „gefunden, lädt aber nicht“. */
    String netzLage() {
        StringBuilder t = new StringBuilder();
        try {
            for (Network n : cm().getAllNetworks()) {
                NetworkCapabilities nc = cm().getNetworkCapabilities(n);
                if (nc == null) {
                    continue;
                }
                String art = nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN) ? "VPN"
                        : nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ? "WLAN"
                        : nc.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) ? "Mobilfunk" : "anderes Netz";
                if (t.length() > 0) {
                    t.append(", ");
                }
                t.append(art).append(nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) ? " mit Internet" : " ohne Internet");
            }
        } catch (Exception ignoriert) {
            // ohne Netzinfo
        }
        return t.length() == 0 ? "unbekannt" : t.toString();
    }

    private static boolean mobilfunk(String name) {
        return name.startsWith("rmnet") || name.startsWith("ccmni") || name.startsWith("dummy") || name.startsWith("tun")
                || name.startsWith("lo") || name.startsWith("p2p") || name.startsWith("ipsec") || name.startsWith("clat");
    }

    private static String basis(InetAddress a) {
        byte[] b = a.getAddress();
        return (b[0] & 255) + "." + (b[1] & 255) + "." + (b[2] & 255) + ".";
    }

    /** WLAN-/LAN-Netze von Android (mit Network, um gezielt darüber zu fragen) */
    private List<Network> wlanNetze() {
        List<Network> erg = new ArrayList<>();
        try {
            for (Network n : cm().getAllNetworks()) {
                NetworkCapabilities nc = cm().getNetworkCapabilities(n);
                if (nc != null && (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                        || nc.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))) {
                    erg.add(n);
                }
            }
        } catch (Exception ignoriert) {
            // ohne Netzinfo: nur über den Standardweg
        }
        return erg;
    }

    /** Zu durchsuchende /24-Netze → über welches Network (null = Standardweg, z. B. der eigene Hotspot des Handys). */
    private Map<String, Network> eigeneNetze(List<String> eigen) {
        Map<String, Network> erg = new LinkedHashMap<>();
        try {
            for (Network n : wlanNetze()) {
                LinkProperties lp = cm().getLinkProperties(n);
                if (lp == null) {
                    continue;
                }
                for (LinkAddress la : lp.getLinkAddresses()) {
                    if (la.getAddress() instanceof Inet4Address && !la.getAddress().isLoopbackAddress()) {
                        erg.put(basis(la.getAddress()), n);
                        eigen.add(la.getAddress().getHostAddress());
                    }
                }
            }
        } catch (Exception ignoriert) {
            // weiter mit den Anschlüssen
        }
        // Der eigene Hotspot des Handys ist kein „Netz“ für Android – er steht nur unter den Anschlüssen (ap0, swlan0, wlan1 …)
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                String name = ni.getName() == null ? "" : ni.getName();
                if (!ni.isUp() || ni.isLoopback() || mobilfunk(name)) {
                    continue;
                }
                for (InterfaceAddress ia : ni.getInterfaceAddresses()) {
                    InetAddress a = ia.getAddress();
                    if (a instanceof Inet4Address && !a.isLoopbackAddress() && a.isSiteLocalAddress()) {
                        if (!erg.containsKey(basis(a))) {
                            erg.put(basis(a), null);
                        }
                        eigen.add(a.getHostAddress());
                    }
                }
            }
        } catch (Exception ignoriert) {
            // Anschlüsse nicht lesbar – dann die typischen Hotspot-Netze
        }
        for (String h : HOTSPOT_NETZE) {
            if (!erg.containsKey(h)) {
                erg.put(h, null);
            }
        }
        return erg;
    }

    /** schnell: diese Adresse über jedes WLAN einzeln und über den Standardweg → Network (oder null) bzw. Exception-frei false */
    private boolean schnellPruefen(String host, List<Network> netze, AtomicReference<Network> ueber) {
        // Die feste Adresse des eigenen WLANs bekommt mehr Geduld und einen zweiten Versuch: direkt nach dem Verbinden
        // braucht der erste Verbindungsaufbau oft länger als 700 ms (Stromsparen des Funks, Zynthian unter Last) – und
        // die große Suche danach lässt diese Adresse aus. Bis 1.3 hieß es dann „Kein Zynthian gefunden“.
        boolean eigenes = EIGENES_WLAN.equals(host);
        for (int versuch = 0; versuch < (eigenes ? 2 : 1); versuch++) {
            int zeit = eigenes ? 1500 : 700;
            for (Network n : netze) {
                if (abbrechen) {
                    return false;
                }
                if (istZentrale(n, host, zeit)) {
                    ueber.set(n);
                    return true;
                }
            }
            if (istZentrale(null, host, zeit)) {
                ueber.set(null);
                return true;
            }
        }
        return false;
    }

    /** Adresse von Hand: über jedes WLAN einzeln fragen und bei Erfolg (WLAN ohne Internet) daran binden. Nicht im UI-Faden. */
    boolean pruefenUndBinden(String host) {
        bindungLoesen();
        AtomicReference<Network> ueber = new AtomicReference<>();
        if (schnellPruefen(host, wlanNetze(), ueber)) {
            binden(ueber.get());
            return true;
        }
        return false;
    }

    void suchen(final String zuletzt, final Ergebnis e) {
        abbrechen = false;
        bindungLoesen();
        new Thread(() -> {
            List<Network> wlans = wlanNetze();
            AtomicReference<Network> ueber = new AtomicReference<>();
            List<String> schnell = new ArrayList<>();
            if (zuletzt != null && !zuletzt.isEmpty()) {
                schnell.add(zuletzt);
            }
            if (!schnell.contains(EIGENES_WLAN)) {
                schnell.add(EIGENES_WLAN);
            }
            for (String h : schnell) {
                e.stand("Versuche " + h + (h.equals(EIGENES_WLAN) ? " (eigenes WLAN „Zynthian“)" : "") + " …", 0, 0);
                if (schnellPruefen(h, wlans, ueber)) {
                    binden(ueber.get());
                    e.gefunden(h);
                    return;
                }
                if (abbrechen) {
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
            List<String> eigen = new ArrayList<>();
            Map<String, Network> netze = eigeneNetze(eigen);
            final List<String> ziele = new ArrayList<>();
            final Map<String, Network> wege = new LinkedHashMap<>();
            for (Map.Entry<String, Network> n : netze.entrySet()) {
                for (int i = 1; i < 255; i++) {
                    String h = n.getKey() + i;
                    if (!eigen.contains(h) && !wege.containsKey(h) && !schnell.contains(h)) {
                        ziele.add(h);
                        wege.put(h, n.getValue());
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
                    if (istZentrale(wege.get(h), h, 400)) {
                        if (treffer.compareAndSet(null, h)) {
                            ueber.set(wege.get(h));
                        }
                    }
                    int n = geprueft.incrementAndGet();
                    if (n % 16 == 0) {
                        e.stand("Durchsuche WLAN und Hotspot …", n, gesamt);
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
                binden(ueber.get());
                e.gefunden(treffer.get());
            } else {
                e.nichts("Kein Zynthian gefunden. Ohne WLAN (z. B. im Proberaum): das Handy mit dem WLAN „Zynthian“ verbinden – "
                        + "Passwort und QR-Code stehen am Zynthian unter Einstellungen → 📶 WLAN. Er ist dann immer unter "
                        + EIGENES_WLAN + " erreichbar.");
            }
        }, "zentrale-suche").start();
    }
}
