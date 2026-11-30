plugins {
    id("com.android.application")
}

// Versionsnummer an einer Stelle: android/VERSION (z. B. 1.0). Auf GitHub hängt der Workflow die Lauf-Nummer an
// (1.0.17), damit Android jeden Bau als Update erkennt.
val grundVersion = rootProject.file("VERSION").readText().trim()
val lauf = (System.getenv("ZENTRALE_LAUF") ?: "0").toInt()

android {
    namespace = "de.gans.zentrale"
    compileSdk = 34

    defaultConfig {
        applicationId = "de.gans.zentrale"
        minSdk = 26
        targetSdk = 34
        versionCode = 1000 + lauf
        versionName = "$grundVersion.$lauf"
    }

    // Fester Schlüssel: liegt verschlüsselt im Repo (keystore/zentrale.jks.enc) und wird auf GitHub mit dem Secret
    // „ZENTRALEAPP“ entschlüsselt. Fehlt er (z. B. lokal), wird mit dem Debug-Schlüssel signiert.
    val schluessel = rootProject.file("keystore/zentrale.jks")
    signingConfigs {
        create("zentrale") {
            storeFile = schluessel
            storePassword = "zynthian-zentrale-glut"
            keyAlias = "zentrale"
            keyPassword = "zynthian-zentrale-glut"
        }
    }

    buildTypes {
        debug {
            if (schluessel.exists()) signingConfig = signingConfigs.getByName("zentrale")
        }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (schluessel.exists()) "zentrale" else "debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    lint {
        abortOnError = false
        checkReleaseBuilds = false
    }
}
// Keine externen Bibliotheken – nur das Android-Framework.
