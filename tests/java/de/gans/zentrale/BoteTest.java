package de.gans.zentrale;

import java.io.File;
import java.net.HttpURLConnection;
import java.net.URL;

/** Für tests/handy_update_test.py: den Update-Boten ohne Android laufen lassen.
 *  java … BoteTest <befehl> <ordner> <api> <raw> <zynthian> [grenze]   befehl: vorladen · uebertragen · aufraeumen · stand */
public final class BoteTest {
    public static void main(String[] a) throws Exception {
        Bote.Netz netz = url -> (HttpURLConnection) new URL(url).openConnection();
        Bote b = new Bote(new File(a[1]), netz, netz);
        b.api = a[2];
        b.raw = a[3];
        b.pauseMs = 50;
        b.versuche = 3;
        b.wartenMaxMs = 20000;
        if (a.length > 5) {
            b.grenze = Long.parseLong(a[5]);
        }
        if (!a[4].isEmpty()) {
            b.zynthianSetzen(a[4], "");
        }
        switch (a[0]) {
            case "vorladen": b.vorladen(); break;
            case "uebertragen": b.uebertragen(); break;
            case "aufraeumen": b.aufraeumen(); break;
            default: break;
        }
        System.out.println(b.stand());
    }
}
