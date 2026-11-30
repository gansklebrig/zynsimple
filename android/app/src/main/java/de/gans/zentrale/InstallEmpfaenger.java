package de.gans.zentrale;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;

/** Rückmeldung von Androids Installer: Bestätigung zeigen („Aktualisieren?“) oder den Fehler an die App melden. */
public class InstallEmpfaenger extends BroadcastReceiver {

    @Override
    @SuppressWarnings("deprecation")
    public void onReceive(Context ctx, Intent intent) {
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        Aktualisierer a = Aktualisierer.einziger;
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent frage = intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if (frage == null) {
                return;
            }
            frage.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            boolean gezeigt = false;
            if (Aktualisierer.sichtbar) {                 // aus dem Hintergrund darf Android kein Fenster öffnen
                try {
                    ctx.startActivity(frage);
                    gezeigt = true;
                } catch (RuntimeException e) {
                    gezeigt = false;
                }
            }
            if (!gezeigt) {
                Aktualisierer.wartendeBestaetigung = frage;   // kommt beim nächsten Öffnen der App
            }
        } else if (status == PackageInstaller.STATUS_SUCCESS || status == PackageInstaller.STATUS_FAILURE_ABORTED) {
            if (a != null) {
                a.installerMeldet("");
            }
        } else if (a != null) {
            String text = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
            a.installerMeldet("Update fehlgeschlagen: " + (text == null ? "unbekannter Fehler" : text));
        }
    }
}
