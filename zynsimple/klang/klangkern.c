/*
 * ZynSimple – Klangkern des Klangteppichs
 *
 * Ein kleines JACK-Programm: hört die Handpan (MIDI) direkt und spielt dazu bis zu vier „Plätze“ (Klänge/Vibes) mit je
 * drei Schichten und einer Atmosphäre, gemischt nach Gewichten (Überblenden, Morph-Feld). Dazu Hall und Echo.
 * Die Oberfläche (zynsimple/klangteppich.py) schickt nur Befehle als Text-Datagramme; der Ton entsteht allein hier.
 *
 * Grundsätze (Auftritt): im Ton-Faden kein Dateizugriff, kein Netz, kein Speicher anfordern, keine Sperre.
 * Befehle kommen über einen Ring (ein Schreiber, ein Leser). Wird es zu eng, spielt der Kern mit weniger Stimmen.
 * Kommt 30 s lang kein Lebenszeichen von der Oberfläche, blendet er aus und beendet sich.
 *
 * Bauen:  gcc -O2 -o klangkern klangkern.c -ljack -lm -lpthread
 * Probe ohne JACK (Tests):  gcc -O2 -DOHNE_JACK -o klangkern-probe klangkern.c -lm
 *                           klangkern-probe --probe befehle.txt aus.wav 12
 *
 * Befehle (ein Datagramm = ein Befehl):
 *   L c s p0..p24   Schicht s (0–2) auf Platz c (0–3): 25 Werte (siehe P_… unten)
 *   A c typ pegel farbe bewegung reaktion   Atmosphäre auf Platz c (typ 0 = aus)
 *   W w0 w1 w2 w3 zeit                      Ziel-Gewichte der Plätze, erreicht nach „zeit“ Sekunden
 *   F hall groesse daempfung echo echozeit echorueck breite
 *   V lautstaerke   R grundton maske   K kanal (-1 = alle)   N note vel   O note
 *   H (Lebenszeichen)   X (Panik)   Z 0|1 (Halten)   S 0|1 (stumm)   Q (beenden)
 *   D x (jeder x-te)   G vel (ab Anschlag)   E m0..m7 (ausgenommene Töne)   Y n s0..sn-1 lebendig (Rhythmus)
 *   P atempause nur_neue tupfer   C takt_an raster weiter_takte echo_ticks (Takt; takt_an 2 = auch Tempo aus der Handpan)   T byte (Clock-Byte, Probe)
 *   I bpm [eins] (getippter Takt, 0 = aus; nur solange keine Clock von außen kommt)
 * MIDI: midi_in = Handpan (Töne), takt_in = Clock/Start/Stop der Drum-Machine.
 * Antwort alle 0,5 s an den Antwort-Socket:  STAT last stimmen spitzeL spitzeR noten grenze handpanBPM sicherheit
 */
#define _GNU_SOURCE
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>
#include <stdatomic.h>
#ifndef OHNE_JACK
#include <jack/jack.h>
#include <jack/midiport.h>
#include <pthread.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <signal.h>
#include <errno.h>
#endif

#define PLAETZE 4
#define SCHICHTEN 3
#define NP 25
#define MAXV 64
#define KSLEN 4096
#define TAB 4096
#define TWO_PI 6.283185307179586f

/* Werte einer Schicht */
enum {
    P_TYP, P_PEGEL, P_OKT, P_ART, P_A, P_D, P_S, P_R, P_CUT, P_RES, P_FENV, P_VERST, P_VIB, P_VIBRATE,
    P_TA, P_TB, P_HAUCH, P_VEL, P_BREITE, P_ARTWERT, P_LFO, P_LFORATE, P_HALT, P_HALL, P_ECHO
};
/* Klang-Arten */
enum { T_SAEGE, T_PULS, T_ORGEL, T_FM, T_ZUPF, T_PFEIF, T_CHOR, T_GLOCKE, T_PROBE };
/* Verhalten */
enum { V_FOLGEN, V_BORDUN, V_FUNKEN, V_AKKORD, V_SCHWEBEN, V_ECHO, V_TIEF, V_HOCH };
/* Atmosphären */
enum { A_AUS, A_WIND, A_REGEN, A_MEER, A_KNISTERN, A_GROLLEN, A_TROPFEN, A_AUFNAHME };

/* Echte Aufnahmen: Sätze (ein Instrument = mehrere Töne, „Zonen“), vom Socket-Faden geladen, vom Ton-Faden nur gelesen,
   sobald „bereit“ gesetzt ist. Einmal bereit, ändert sich ein Satz nie mehr (keine Sperre nötig). Dateien: 16 bit, mono,
   48 kHz, roh (die Oberfläche bereitet sie aus den Aufnahmen von Barden Beats vor, mit eingebackener Schleife). */
#define SAETZE 64
#define ZONEN 24
typedef struct { int16_t *d; int n; float root, korr; int ls, le; } Zone;
typedef struct { Zone z[ZONEN]; int nz; atomic_int bereit; } Satz;
static Satz saetze[SAETZE];

typedef struct { float p[NP]; } Schicht;

typedef struct {
    int typ; float pegel, farbe, bew, reakt;
    /* Zustand */
    float n1[2], n2[2], b1[2], b2[2], lfo, lfo2, schub, welle;
    float tropf_ph, tropf_f, tropf_env;
    int satz; double kopf[2];
    uint32_t rnd;
} Atmo;

typedef struct {
    Schicht s[SCHICHTEN];
    Atmo a;
    float w, wziel, wtau;
    int bordun_v[SCHICHTEN][2];
    float bordun_note[SCHICHTEN];
} Platz;

typedef struct {
    int aktiv, platz, schicht, notenr, gehalten, bordun;
    float p[NP];
    float note, freq, amp, env, fenv, alter, t, halt_bis, rel_t;
    int stufe;               /* 0 Anschlag, 1 Abfall, 2 Halten, 3 Ausklang */
    long warte;              /* Samples bis zum Einsatz (Funken, Echo) */
    float ph[5], phm, lfo, vib;
    float ic1, ic2;          /* Filter */
    float f1[3], f2[3];      /* Formanten */
    int kspos; float kslen, kslp;
    float glocke[6];
    float panl, panr;
    int zone; double pos; float rate;    /* Aufnahme */
    uint32_t rnd;
} Stimme;

/* ----------------------------------------------------------------------------------------------------------------- */
static float SR = 48000.f;
static float sinus_tab[TAB + 1];
static Platz plaetze[PLAETZE];
static Stimme stimmen[MAXV];
static float ksbuf[MAXV][KSLEN];
static int grenze = MAXV;
static float grundton = 50.f;   /* D3 */
static int maske = 0;
static int kanal = -1;
static int halten = 0;
static float stumm_ziel = 1.f, stumm = 1.f;
static float laut_ziel = 0.8f, laut = 0.8f;
static double jetzt = 0.0;      /* Sekunden seit Start */
static long noten_gesamt = 0;
static float spitze[2];
static float last_mittel = 0.f;
static atomic_int sterben;      /* 1 = ausblenden und beenden */
static float sterbe_pegel = 1.f;

/* Hall (FDN, 8 Leitungen) und Echo */
#define HL 8
static float *hall_buf[HL]; static int hall_len[HL], hall_pos[HL]; static float hall_lp[HL], hall_g[HL];
static float hall_mix = 0.35f, hall_groesse = 0.6f, hall_daempf = 0.4f;
static float *vorhall; static int vorhall_len, vorhall_pos;
static float *echo_buf[2]; static int echo_len, echo_pos; static float echo_lp[2];
static float echo_mix = 0.f, echo_zeit = 0.45f, echo_rueck = 0.35f, breite = 1.f;

/* ----------------------------------------------------------------------------------------------------------------- */
static inline uint32_t zufall(uint32_t *s) { *s ^= *s << 13; *s ^= *s >> 17; *s ^= *s << 5; return *s; }
static inline float zufall_f(uint32_t *s) { return (zufall(s) & 0xFFFFFF) / 16777216.f; }        /* 0..1 */
static inline float rausch(uint32_t *s) { return zufall_f(s) * 2.f - 1.f; }
static uint32_t global_rnd = 0x9E3779B9u;

static inline float sinus(float ph) {      /* ph in Umdrehungen */
    ph -= floorf(ph);
    float x = ph * TAB; int i = (int)x; float f = x - i;
    return sinus_tab[i] + (sinus_tab[i + 1] - sinus_tab[i]) * f;
}
static inline float blep(float t, float dt) {
    if (t < dt) { t /= dt; return t + t - t * t - 1.f; }
    if (t > 1.f - dt) { t = (t - 1.f) / dt; return t * t + t + t + 1.f; }
    return 0.f;
}
static inline float saege(float *ph, float dt) {
    float y = 2.f * *ph - 1.f - blep(*ph, dt);
    *ph += dt; if (*ph >= 1.f) *ph -= 1.f;
    return y;
}
static inline float mtof(float n) { return 440.f * powf(2.f, (n - 69.f) / 12.f); }
static inline float klemme(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }
static inline float weich(float x) {       /* sanfte Begrenzung */
    if (x > 3.f) return 1.f;
    if (x < -3.f) return -1.f;
    return x * (27.f + x * x) / (27.f + 9.f * x * x);
}

/* Formanten der Vokale a e i o u (Hz) */
static const float VOKAL[5][3] = {{800, 1150, 2900}, {400, 1600, 2700}, {350, 2300, 3000}, {450, 800, 2830}, {325, 700, 2530}};
/* Teiltöne der Glocken: Glocke, Glas, Klangschale */
static const float GLOCKE_R[3][6] = {{1.f, 2.0f, 2.76f, 5.40f, 8.93f, 13.3f}, {1.f, 2.32f, 4.25f, 6.63f, 9.38f, 12.6f},
                                     {1.f, 1.006f, 2.71f, 2.725f, 5.15f, 8.5f}};

/* ----------------------------------------------------------------------------------------------------------------- */
static void hall_bauen(void) {
    static const int basis[HL] = {1557, 1617, 1491, 1422, 1277, 1356, 1188, 1116};
    for (int i = 0; i < HL; i++) {
        int n = (int)(basis[i] * SR / 44100.f * 1.6f) + 8;
        hall_buf[i] = calloc((size_t)n, sizeof(float));
        hall_len[i] = n; hall_pos[i] = 0; hall_lp[i] = 0.f;
    }
    vorhall_len = (int)(0.03f * SR) + 1; vorhall = calloc((size_t)vorhall_len, sizeof(float)); vorhall_pos = 0;
    echo_len = (int)(2.1f * SR); echo_pos = 0;
    echo_buf[0] = calloc((size_t)echo_len, sizeof(float)); echo_buf[1] = calloc((size_t)echo_len, sizeof(float));
}
static int hall_aktiv_len[HL];
static void hall_stellen(void) {
    static const int basis[HL] = {1557, 1617, 1491, 1422, 1277, 1356, 1188, 1116};
    float f = 0.5f + 1.1f * klemme(hall_groesse, 0.f, 1.f);
    float t60 = 1.2f + 9.f * hall_groesse * hall_groesse;
    for (int i = 0; i < HL; i++) {
        int n = (int)(basis[i] * SR / 44100.f * f);
        if (n > hall_len[i] - 2) n = hall_len[i] - 2;
        if (n < 16) n = 16;
        hall_aktiv_len[i] = n;
        hall_g[i] = powf(10.f, -3.f * n / (t60 * SR));
    }
}

static void stimme_aus(Stimme *v) { v->aktiv = 0; }

/* „M satz zone grundton korr schleife_an schleife_ende pfad“ – eine Zone laden (nie im Ton-Faden).
   „B satz anzahl“ – Satz freigeben. Ein bereiter Satz wird nicht mehr verändert. → 1 = ok */
static int satz_befehl(const char *z) {
    if (z[0] == 'M') {
        int s, k, ls, le; float root, korr; char pfad[400];
        if (sscanf(z + 1, "%d %d %f %f %d %d %399s", &s, &k, &root, &korr, &ls, &le, pfad) != 7) return 0;
        if (s < 0 || s >= SAETZE || k < 0 || k >= ZONEN || atomic_load(&saetze[s].bereit)) return 0;
        FILE *f = fopen(pfad, "rb");
        if (!f) return 0;
        fseek(f, 0, SEEK_END); long len = ftell(f); fseek(f, 0, SEEK_SET);
        if (len < 64 || len > 64L * 1024 * 1024) { fclose(f); return 0; }
        int16_t *d = malloc((size_t)len);
        if (!d) { fclose(f); return 0; }
        size_t got = fread(d, 1, (size_t)len, f);
        fclose(f);
        Zone *zo = &saetze[s].z[k];
        free(zo->d);
        zo->d = d; zo->n = (int)(got / 2); zo->root = root; zo->korr = korr;
        zo->ls = ls > 0 && ls < zo->n ? ls : 0; zo->le = le > zo->ls && le <= zo->n ? le : 0;
        return 1;
    }
    if (z[0] == 'B') {
        int s, n;
        if (sscanf(z + 1, "%d %d", &s, &n) != 2 || s < 0 || s >= SAETZE || n < 1 || n > ZONEN) return 0;
        for (int k = 0; k < n; k++) if (!saetze[s].z[k].d) return 0;
        saetze[s].nz = n;
        atomic_store_explicit(&saetze[s].bereit, 1, memory_order_release);
        return 1;
    }
    return 0;
}

static int stimme_frei(void) {
    int aktive = 0, beste = -1; float bwert = -1.f;
    for (int i = 0; i < MAXV; i++) {
        if (!stimmen[i].aktiv) { if (aktive < grenze) return i; continue; }
        aktive++;
    }
    /* stehlen: am liebsten eine ausklingende, leise, alte Stimme – nie den Bordun */
    for (int i = 0; i < MAXV; i++) {
        Stimme *v = &stimmen[i];
        if (!v->aktiv || v->bordun) continue;
        float w = v->alter + (v->stufe == 3 ? 100.f : 0.f) + (1.f - v->env) * 10.f;
        if (w > bwert) { bwert = w; beste = i; }
    }
    if (beste < 0) {
        for (int i = 0; i < MAXV; i++) if (!stimmen[i].aktiv) return i;
    }
    return beste;
}

static float tupfer = 0.f;      /* Befehl P: > 0 = Teppich-Töne nur kurz (Sekunden), siehe unten */
static float ton_faktor = 1.f;  /* Rhythmus: leise Schritte klingen leiser – unabhängig von der Anschlag-Empfindlichkeit */
static int ton_frei = 0;        /* Takt: der Ton kommt später als der Anschlag – nicht auf dessen Loslassen warten */

static int stimme_start(int platz, int schicht, float note, float vel, int notenr, long warte, int bordun) {
    Schicht *s = &plaetze[platz].s[schicht];
    int i = stimme_frei();
    if (i < 0) return -1;
    Stimme *v = &stimmen[i];
    memset(v, 0, sizeof(*v));
    memcpy(v->p, s->p, sizeof(v->p));
    v->aktiv = 1; v->platz = platz; v->schicht = schicht; v->notenr = notenr; v->gehalten = notenr >= 0 || bordun;
    v->bordun = bordun;
    v->note = note; v->freq = mtof(note);
    float sens = klemme(v->p[P_VEL], 0.f, 1.f);
    v->amp = v->p[P_PEGEL] * (1.f - sens + sens * klemme(vel / 127.f, 0.f, 1.f));
    v->warte = warte;
    v->halt_bis = (float)(jetzt + (warte / SR)) + fmaxf(0.05f, v->p[P_HALT]);
    if (bordun) v->halt_bis = 1e9f;
    else v->amp *= ton_faktor;
    if (!bordun && ton_frei) v->gehalten = 0;
    if (!bordun && tupfer > 0.f) {                       /* Tupfer: kurz anklingen, nicht halten */
        v->gehalten = 0;
        v->halt_bis = (float)(jetzt + (warte / SR)) + tupfer;
        v->p[P_R] = fminf(v->p[P_R], 0.15f + 1.5f * tupfer);
    }
    v->rnd = zufall(&global_rnd) | 1u;
    for (int k = 0; k < 5; k++) v->ph[k] = zufall_f(&v->rnd);
    v->vib = zufall_f(&v->rnd); v->lfo = zufall_f(&v->rnd);
    float br = klemme(v->p[P_BREITE], 0.f, 1.f);
    float pan = 0.5f + (zufall_f(&v->rnd) - 0.5f) * br;
    v->panl = cosf(pan * 1.5707963f) * 1.41421f; v->panr = sinf(pan * 1.5707963f) * 1.41421f;
    if ((int)v->p[P_TYP] == T_ZUPF) {
        float len = SR / v->freq;
        if (len > KSLEN - 4) len = KSLEN - 4;
        if (len < 4) len = 4;
        v->kslen = len; v->kspos = 0;
        float hell = klemme(v->p[P_TB], 0.f, 1.f), lp = 0.f;
        for (int k = 0; k < KSLEN; k++) {
            float r = rausch(&v->rnd);
            lp += (r - lp) * (0.15f + 0.85f * hell);
            ksbuf[i][k] = lp;
        }
    }
    if ((int)v->p[P_TYP] == T_GLOCKE) for (int k = 0; k < 6; k++) v->glocke[k] = 1.f / (1.f + k * 0.9f);
    if ((int)v->p[P_TYP] == T_PROBE) {
        int si = (int)v->p[P_TA];
        Satz *st = (si >= 0 && si < SAETZE) ? &saetze[si] : NULL;
        if (!st || !atomic_load_explicit(&st->bereit, memory_order_acquire) || st->nz <= 0) { v->aktiv = 0; return -1; }
        /* nächstliegende Zone (lieber etwas tiefer: hochstimmen klingt natürlicher als runter) */
        int beste = 0; float bd = 1e9f;
        for (int k = 0; k < st->nz; k++) {
            float d = note - st->z[k].root;
            float wert = d >= 0 ? d : -d * 1.3f;
            if (wert < bd) { bd = wert; beste = k; }
        }
        Zone *z = &st->z[beste];
        v->zone = beste; v->pos = 0.0;
        v->rate = powf(2.f, (note - z->root) / 12.f - z->korr / 1200.f) * (48000.f / SR);
    }
    noten_gesamt++;
    return i;
}

/* Tonleiter: nächster Ton der Maske über n (Halbtöne Abstand), sonst Vorgabe */
static int leiter_schritt(int n, int von, int bis, int vorgabe) {
    if (!maske) return vorgabe;
    int g = ((int)grundton) % 12;
    for (int d = von; d <= bis; d++) {
        int st = ((n + d - g) % 12 + 12) % 12;
        if (maske & (1 << st)) return d;
    }
    return vorgabe;
}

static int jeder = 1, mindest_vel = 0;            /* Ausdünnen (Befehle D und G) */
static unsigned aus_maske[8];                     /* ausgenommene Töne (Befehl E) */
static unsigned noten_zaehler = 0;
/* Rhythmus (Befehl Y): ein Muster über die Handpan-Anschläge. Je Schritt: 0 Pause · 1 leise · 2 voll · 3 vielleicht.
   „Lebendig“ (0–1) lockert es: ein voller Schritt fällt manchmal aus, eine Pause klingt manchmal leise.
   Nach einer Spielpause (MUSTER_NEU_S ohne Anschlag) beginnt das Muster wieder bei Schritt 1 – die Phrase startet betont. */
#define MUSTER_MAX 16
#define MUSTER_NEU_S 2.5
static int muster[MUSTER_MAX] = {2}, muster_n = 1, muster_pos = 0;
static float lebendig = 0.f;
static double letzter_anschlag = -1e9;
/* Befehl P: Atempause (s, nach einem Teppich-Ton keine weiteren), nur neue Töne (gleicher Ton nochmal zählt nicht),
   Tupfer (s; > 0 = jeder Teppich-Ton kurz statt gehalten, wie ein Akzent) */
static float atem = 0.f;
static int nur_neue = 0, letzte_note = -1;
static double atem_bis = 0;

static int takt_kommt(void);
static float echo_im_takt(float frei);

static void note_an(int n, int vel) {
    for (int c = 0; c < PLAETZE; c++) {
        Platz *pl = &plaetze[c];
        if (pl->wziel < 0.01f && pl->w < 0.05f) continue;
        /* Atmosphäre reagiert auf kräftige Schläge */
        if (pl->a.typ && vel > 20) pl->a.schub = fminf(1.5f, pl->a.schub + pl->a.reakt * (vel / 127.f));
        for (int s = 0; s < SCHICHTEN; s++) {
            float *p = pl->s[s].p;
            if (p[P_PEGEL] <= 0.001f) continue;
            float okt = 12.f * roundf(p[P_OKT]);
            int art = (int)p[P_ART];
            float nn = n + okt;
            switch (art) {
            case V_FOLGEN: stimme_start(c, s, nn, vel, n, 0, 0); break;
            case V_SCHWEBEN: stimme_start(c, s, nn, vel, -1, 0, 0); break;
            case V_TIEF: if (n <= p[P_ARTWERT]) stimme_start(c, s, nn, vel, n, 0, 0); break;
            case V_HOCH: if (n >= p[P_ARTWERT]) stimme_start(c, s, nn, vel, n, 0, 0); break;
            case V_FUNKEN:
                if (zufall_f(&global_rnd) < klemme(p[P_ARTWERT], 0.f, 1.f)) {
                    float extra = zufall_f(&global_rnd) < 0.45f ? 12.f : 0.f;
                    long w = (long)(zufall_f(&global_rnd) * 0.35f * SR);
                    stimme_start(c, s, nn + extra, vel, -1, w, 0);
                }
                break;
            case V_AKKORD: {
                stimme_start(c, s, nn, vel, n, 0, 0);
                int q = leiter_schritt(n, 6, 8, 7);
                stimme_start(c, s, nn + q, vel * 0.8f, n, 0, 0);
                if (p[P_ARTWERT] >= 0.5f) {
                    int t = leiter_schritt(n, 3, 4, 4);
                    stimme_start(c, s, nn + t, vel * 0.7f, n, 0, 0);
                }
                break;
            }
            case V_ECHO: {
                float z = echo_im_takt(fmaxf(0.1f, p[P_ARTWERT]));
                stimme_start(c, s, nn, vel, -1, 0, 0);
                stimme_start(c, s, nn, vel * 0.6f, -1, (long)(z * SR), 0);
                stimme_start(c, s, nn + 12.f, vel * 0.35f, -1, (long)(2.f * z * SR), 0);
                break;
            }
            case V_BORDUN: {
                float soll = grundton + okt;
                while (soll > n + okt + 12.f) soll -= 12.f;
                int v0 = pl->bordun_v[s][0];
                int laeuft = v0 >= 0 && stimmen[v0].aktiv && stimmen[v0].bordun && stimmen[v0].platz == c
                             && stimmen[v0].schicht == s && stimmen[v0].stufe != 3;
                if (!(laeuft && fabsf(pl->bordun_note[s] - soll) < 0.1f)) {
                    for (int k = 0; k < 2; k++) {
                        int vi = pl->bordun_v[s][k];
                        if (vi >= 0 && stimmen[vi].aktiv && stimmen[vi].bordun && stimmen[vi].platz == c) stimmen[vi].gehalten = 0;
                        pl->bordun_v[s][k] = -1;
                    }
                    pl->bordun_v[s][0] = stimme_start(c, s, soll, 100.f, -2, 0, 1);
                    if (p[P_ARTWERT] >= 0.5f) pl->bordun_v[s][1] = stimme_start(c, s, soll + 7.f, 90.f, -2, 0, 1);
                    pl->bordun_note[s] = soll;
                }
                /* Bordun lebt, solange gespielt wird: Ausklang erst nach „Haltezeit“ ohne Ton */
                for (int k = 0; k < 2; k++) {
                    int vi = pl->bordun_v[s][k];
                    if (vi >= 0 && stimmen[vi].aktiv) stimmen[vi].rel_t = (float)jetzt + fmaxf(2.f, p[P_HALT]);
                }
                break;
            }
            default: stimme_start(c, s, nn, vel, n, 0, 0);
            }
        }
    }
}

/* Ein Ton der Handpan (MIDI-Eingang, in der Probe Befehl H): Ausdünnen – zu leise Anschläge zählen nicht, von den
   übrigen klingt nur jeder x-te (1 = alle). note_aus kommt immer; eine nie gestartete Stimme ist davon nicht betroffen. */
/* Schritt-Art → Faktor für die Lautstärke (0 = schweigt), mit „Lebendig“ */
static float art_faktor(int art) {
    float z = zufall_f(&global_rnd), l = klemme(lebendig, 0.f, 1.f);
    switch (art) {
    case 0: return z < 0.35f * l ? 0.45f : 0.f;
    case 1: return z < 0.25f * l ? 0.f : 0.45f;
    case 3: return z < 0.5f ? 0.8f : 0.f;
    default: return z < 0.3f * l ? 0.f : 1.f;
    }
}

/* ----- Takt (MIDI-Clock: 24 Ticks je Viertel, Eingang takt_in; in der Probe Befehl T) -----------------------------
   Folgt der Teppich dem Takt (Befehl C), zählt das Muster nicht mehr die Anschläge, sondern Rasterschritte im Takt
   (1/16, 1/8 …, ab „Start“ der Drum-Machine). Ein Handpan-Ton wartet auf den nächsten Schritt, der klingt (höchstens
   einen Takt) – die Handpan selbst bleibt frei, der Teppich landet auf dem Schlag. „Weiterpulsen“: ohne neue Töne
   spielt er die letzten noch so viele Takte im Muster weiter. Das Echo kann sich nach dem Tempo richten. */
static int takt_an = 0, raster = 12, weiter_takte = 0, echo_teil = 0;
static long takt_tick = -1;
static double takt_letzt = -1e9, tick_dauer = 0.5 / 24.0;
static int takt_laeuft = 1;
#define WARTE_MAX 4
static struct { int n, vel; double t; } warte[WARTE_MAX];
static int warte_n = 0;
static int puls_note[3], puls_vel[3], puls_n = 0;

static int takt_kommt(void) { return jetzt - takt_letzt < 0.5; }
static int takt_da(void) { return takt_an && takt_laeuft && takt_kommt() && takt_tick >= 0; }

static void takt_spielen(int n, int vel, float f) {
    ton_frei = 1; ton_faktor = f;
    note_an(n, vel);
    ton_frei = 0; ton_faktor = 1.f;
}

static void takt_ereignis(int b);

/* Getippter Takt (Befehl I): kommt keine MIDI-Clock von außen, erzeugt der Kern die Ticks selbst im getippten Tempo –
   Rhythmus, Weiterpulsen und Echo laufen dann genauso im Takt. Eine echte Clock hat immer Vorrang. */
static float intern_bpm = 0.f, getippt_bpm = 0.f;
static double intern_rest = 0, ext_letzt = -1e9;

static void takt_von_aussen(int b) { ext_letzt = jetzt; takt_ereignis(b); }

static void tempo_folgen(void);
static void intern_takt(int n) {
    tempo_folgen();
    if (intern_bpm <= 0.f || jetzt - ext_letzt < 1.0) return;
    double d = 60.0 / intern_bpm / 24.0;
    intern_rest -= n / SR;
    for (int k = 0; intern_rest <= 0 && k < 64; k++) {
        tick_dauer = d;                                             /* genau, nicht aus dem Block-Raster gemessen */
        takt_letzt = jetzt - d;
        takt_ereignis(0xF8);
        tick_dauer = d;
        intern_rest += d;
    }
}

/* ----- Tempo aus der Handpan (15.12.: „BPM, die man mit der Handpan spielt, erkennen, damit schnelle Noten dazwischen
   den Teppich nicht jedes Mal anstoßen“). Kommt keine MIDI-Clock, schätzt der Kern das Tempo aus den letzten Anschlägen:
   für jedes Tempo 70–170 BPM, wie gut die Anschläge auf Viertel, Achtel und Sechzehntel fallen (kräftige Schläge zählen
   auf der Viertel mehr). Erst bei einer klaren Antwort folgt der innere Takt – im Tempo und in der Lage der Schläge.
   Ein getipptes Tempo (Befehl I) ist der Startwert und hält die Schätzung in seiner Oktave. Freies Spiel ohne Puls:
   keine klare Antwort, der Teppich zählt wie bisher die Anschläge. */
#define ON_MAX 64
static double on_t[ON_MAX]; static float on_w[ON_MAX]; static int on_n = 0, on_i = 0;
static int auto_an = 0;                       /* Ton-Faden: Erkennung eingeschaltet (Befehl C 2) */
/* Ab hier gehört alles dem Rechen-Faden „tempo“: die Bewertung kostet bis zu 1–2 ms und hat im Ton-Faden nichts zu
   suchen. Der Ton-Faden meldet Anschläge und Befehle über eine Schlange (tempo_melden) und liest das Ergebnis über
   tempo_lesen. In der Probe (ohne JACK) rechnet die Probe selbst zwischen den Blöcken. */
static double tj = 0.0;                       /* Zeit des gerade bearbeiteten Ereignisses */
static int auto_an_w = 0, auto_neu = 0, auto_gleich = 0, auto_ref_fest = 0;
static unsigned auto_neu_zaehler = 0;
static float auto_bpm = 0.f, auto_sicher = 0.f, auto_vorschlag = 0.f;
static double auto_phase_t = 0.0;             /* ein Zeitpunkt, an dem ein Schlag liegt */
static float auto_ref = 110.f;                /* Mitte der Suche (zuletzt erkannt oder getippt) */
static double auto_letzt = -1e9, auto_rechnung = -1e9, auto_schwach = -1.0, auto_seit = 0.0;
static void tempo_los(void) {                         /* kein Puls mehr: zurück zum Zählen der Anschläge */
    auto_bpm = 0.f; auto_vorschlag = 0.f; auto_gleich = 0; auto_schwach = -1.0;
}

#ifndef GEW_V
#define GEW_V 0.45f
#define GEW_A 0.35f
#define GEW_S 0.2f
#define SCHWELLE 0.36f
#define HALB_SPIELRAUM 0.14f
#endif
#ifndef WIRBEL_S
#define WIRBEL_S 0.11
#endif
static float tempo_bewerten(float bpm, int von, int n, double *phase) {
    static const float teil[3] = {1.f, 2.f, 4.f}, gew[3] = {GEW_V, GEW_A, GEW_S};
    float P = 60.f / bpm, score = 0.f;
    for (int g = 0; g < 3; g++) {
        float re = 0.f, im = 0.f, sw = 0.f, per = P / teil[g];
        for (int k = 0; k < n; k++) {
            int i = (von + k) % ON_MAX;
            float w = on_w[i];
            float ph = (float)fmod(on_t[i] / per, 1.0);
            re += w * sinus(ph + 0.25f); im += w * sinus(ph); sw += w;
        }
        float R = sw > 0.f ? sqrtf(re * re + im * im) / sw : 0.f;
        score += gew[g] * R;
        if (g == 1 && phase) *phase = (double)per * (atan2f(im, re) / (2.f * (float)M_PI));   /* Achtel-Lage */
    }
    return score - 0.12f * fabsf(log2f(bpm / auto_ref));                       /* in der Nähe bleiben */
}

static void tempo_ton(int vel) {                   /* Rechen-Faden */
    int letzt = (on_i + ON_MAX - 1) % ON_MAX;
    float w = powf(klemme(vel / 127.f, 0.05f, 1.f), 1.5f);
    if (on_n && tj - on_t[letzt] < 0.045) { if (w > on_w[letzt]) on_w[letzt] = w; return; }   /* Doppelschlag = einer */
    if (on_n && tj - on_t[letzt] < WIRBEL_S) w *= 0.3f;        /* schneller Wirbel: zählt kaum fürs Tempo */
    on_t[on_i] = tj; on_w[on_i] = w; on_i = (on_i + 1) % ON_MAX; if (on_n < ON_MAX) on_n++;
    auto_letzt = tj;
    if (!auto_an_w || tj - auto_rechnung < 0.25) return;      /* höchstens viermal je Sekunde rechnen */
    auto_rechnung = tj;
#ifdef TEMPO_PROTOKOLL
    struct timespec t0_, t1_; clock_gettime(CLOCK_MONOTONIC, &t0_);
#endif
    int n = 0;                                                                     /* nur die letzten 12 s */
    while (n < on_n && tj - on_t[(on_i + ON_MAX - 1 - n) % ON_MAX] < 12.0) n++;
    int von = (on_i + ON_MAX - n) % ON_MAX;
    if (n < 8 || tj - on_t[von] < 3.0) return;
    float best = -1.f, bb = 0.f;
    for (float b = 70.f; b <= 170.f; b += 0.5f) { float sc = tempo_bewerten(b, von, n, NULL); if (sc > best) { best = sc; bb = b; } }
    for (float b = bb - 0.45f; b <= bb + 0.45f; b += 0.05f) { float sc = tempo_bewerten(b, von, n, NULL); if (sc > best) { best = sc; bb = b; } }
    if (bb >= 140.f) {                    /* halbes Tempo, wenn es fast genauso gut passt (ruhiger Puls) – außer getippt/erkannt */
        float h = bb * 0.5f, sh = tempo_bewerten(h, von, n, NULL);
        if (sh >= best - (auto_ref_fest ? 0.f : HALB_SPIELRAUM)) bb = h;
    }
    if (!auto_ref_fest && bb * 0.5f >= 70.f) {
        /* Doppelt so schnell erkannt? Liegen die kräftigen Schläge klar auf jedem zweiten Schlag (halbes Tempo), und die
           dazwischen sind seltener und leiser, ist das halbe Tempo der Puls (Sechzehntel-Spiel sieht sonst aus wie Achtel). */
        double P2 = 120.0 / bb, re = 0, im = 0;
        for (int k = 0; k < n; k++) { int i = (von + k) % ON_MAX; double ph = 2 * M_PI * fmod(on_t[i] / P2, 1.0);
            re += on_w[i] * cos(ph); im += on_w[i] * sin(ph); }
        double ph0 = atan2(im, re) / (2 * M_PI), auf = 0, ab = 0;
        for (int k = 0; k < n; k++) {
            int i = (von + k) % ON_MAX;
            double x = fmod(on_t[i] / P2 - ph0, 1.0); if (x < 0) x += 1.0;
            if (x < 0.12 || x > 0.88) auf += on_w[i]; else if (fabs(x - 0.5) < 0.12) ab += on_w[i];
        }
#ifdef TEMPO_PROTOKOLL
        fprintf(stderr, "H %.1f auf %.2f ab %.2f\n", bb, auf, ab);
#endif
        if (auf > 2.0 * ab + 1e-6) bb *= 0.5f;
    }
    double ph8, sw = 0, sw2 = 0;
    float roh = tempo_bewerten(bb, von, n, &ph8) + 0.12f * fabsf(log2f(bb / auto_ref));
    for (int k = 0; k < n; k++) { int i = (von + k) % ON_MAX; sw += on_w[i]; sw2 += on_w[i] * on_w[i]; }
    double neff = sw2 > 0 ? sw * sw / sw2 : 0;                  /* wie viele gleich starke Anschläge das sind */
    /* Wie gut die Anschläge im Raster liegen, abzüglich dessen, was auch Zufall bei so wenigen Anschlägen erreicht.
       Gemessen (16 Grooves 72–165 BPM mit Wirbeln und Wackeln, 16-mal freies Spiel): Grooves 0,36–0,6, freies Spiel
       höchstens 0,34. */
    float sicher = roh - 0.6f / sqrtf((float)(neff > 1 ? neff : 1));
    auto_sicher = sicher;
#ifdef TEMPO_PROTOKOLL
    clock_gettime(CLOCK_MONOTONIC, &t1_);
    fprintf(stderr, "Z %.3f ms\n", (t1_.tv_sec - t0_.tv_sec) * 1e3 + (t1_.tv_nsec - t0_.tv_nsec) / 1e6);
    fprintf(stderr, "T %.2f bb %.1f s %.2f auto %.1f n %d neff %.1f\n", tj, bb, sicher, auto_bpm, n, neff);
#endif
    if (auto_bpm > 0.f) {
        /* eingerastet: ein Sprung aufs Doppelte, die Hälfte oder 3:2 ist dasselbe Spiel anders gezählt – beim erkannten
           Tempo bleiben (nur dort fein nachführen). Echte Tempowechsel (z. B. 100 → 120) gehen weiter durch. */
        float r = bb / auto_bpm;
        if (fabsf(r - 2.f) < 0.08f || fabsf(r - 0.5f) < 0.03f || fabsf(r - 1.5f) < 0.06f || fabsf(r - 0.6667f) < 0.03f) {
            float b2 = auto_bpm, s2 = -9.f;
            for (float b = auto_bpm * 0.97f; b <= auto_bpm * 1.03f; b += 0.1f) {
                float sc = tempo_bewerten(b, von, n, NULL); if (sc > s2) { s2 = sc; b2 = b; } }
            bb = b2; tempo_bewerten(bb, von, n, &ph8);
            if (fabsf(bb / auto_bpm - 1.f) >= 0.04f) bb = auto_bpm;
        }
    }
    if (auto_bpm > 0.f) {                                 /* eingerastet: erst nach 6 s ohne erkennbaren Puls loslassen */
        if (sicher < 0.15f) { if (auto_schwach < 0) auto_schwach = tj; else if (tj - auto_schwach > 6.0) tempo_los(); return; }
        auto_schwach = -1.0;
        if (sicher < 0.25f) return;                       /* unsicher: Tempo halten, nicht nachführen */
    } else {
        /* Einrasten: zweimal hintereinander dasselbe Tempo, klar im Raster, mit genug Anschlägen */
        int gut = neff >= 14.0 && sicher >= SCHWELLE;
        if (gut && auto_vorschlag > 0.f && fabsf(bb / auto_vorschlag - 1.f) < 0.015f) auto_gleich++; else auto_gleich = 0;
        auto_vorschlag = gut ? bb : 0.f;
        if (auto_gleich < 1) return;
    }
    if (auto_bpm <= 0.f) { auto_bpm = bb; auto_neu = 1; auto_vorschlag = 0.f; auto_gleich = 0; auto_seit = tj; }
    else if (fabsf(bb / auto_bpm - 1.f) < 0.04f) auto_bpm += (bb - auto_bpm) * 0.3f;  /* kleine Schwankung: mitgehen */
    else if (auto_vorschlag > 0.f && fabsf(bb / auto_vorschlag - 1.f) < 0.03f) { auto_bpm = bb; auto_vorschlag = 0.f; }
    else { auto_vorschlag = bb; return; }                                          /* großer Sprung: erst beim zweiten Mal */
    auto_ref = auto_bpm; auto_ref_fest = 1;
    /* Lage der Schläge: Achtel-Lage, davon die Hälfte, auf der die kräftigeren Schläge liegen */
    float P = 60.f / auto_bpm; double a = 0, c = 0;
    for (int k = 0; k < n; k++) {
        int i = (von + k) % ON_MAX;
        double x = fmod(on_t[i] - ph8, (double)P) / P; if (x < 0) x += 1.0;
        if (x < 0.25 || x >= 0.75) a += on_w[i]; else c += on_w[i];
    }
    auto_phase_t = ph8 + (c > a * 1.15 ? P * 0.5 : 0.0);
    if (auto_neu) {                                   /* beim Einrasten: die Eins = der Schlag mit den kräftigsten Anschlägen */
        double z[4] = {0, 0, 0, 0};
        for (int k = 0; k < n; k++) {
            int i = (von + k) % ON_MAX;
            double x = (on_t[i] - auto_phase_t) / P;
            long b = lround(x); if (fabs(x - b) > 0.2) continue;
            z[((b % 4) + 4) % 4] += on_w[i];
        }
        int e = 0; for (int k = 1; k < 4; k++) if (z[k] > z[e] * 1.1) e = k;
        auto_phase_t += e * P;
        auto_neu = 0; auto_neu_zaehler++;             /* der Ton-Faden setzt die Eins beim nächsten Block */
    }
}

/* Schlange Ton-Faden → Rechen-Faden (ein Schreiber, ein Leser, ohne Sperre) */
typedef struct { double t; float w; int art; } TempoEreignis;   /* art 0 Anschlag (w = Anschlagstärke), 1 an/aus, 2 getippt */
#define TQ 256
static TempoEreignis tq[TQ];
static atomic_uint tq_kopf, tq_schwanz;
static void tempo_melden(int art, float w) {                     /* Ton-Faden */
    unsigned k = atomic_load_explicit(&tq_kopf, memory_order_relaxed);
    if (k - atomic_load_explicit(&tq_schwanz, memory_order_acquire) >= TQ) return;   /* voll: lieber verlieren */
    tq[k % TQ].t = jetzt; tq[k % TQ].w = w; tq[k % TQ].art = art;
    atomic_store_explicit(&tq_kopf, k + 1, memory_order_release);
}
/* Ergebnis Rechen-Faden → Ton-Faden (Sequenzzähler: ungerade = wird gerade geschrieben) */
static atomic_uint pub_seq;
static volatile float pub_bpm = 0.f;
static volatile double pub_phase = 0.0;
static volatile unsigned pub_neu = 0;
static void tempo_veroeffentlichen(void) {
    unsigned q = atomic_load_explicit(&pub_seq, memory_order_relaxed);
    atomic_store_explicit(&pub_seq, q + 1, memory_order_relaxed);
    atomic_thread_fence(memory_order_release);
    pub_bpm = auto_bpm; pub_phase = auto_phase_t; pub_neu = auto_neu_zaehler;
    atomic_store_explicit(&pub_seq, q + 2, memory_order_release);
}
static int tempo_lesen(float *bpm, double *phase, unsigned *neu) {   /* Ton-Faden; 0 = gerade nicht lesbar */
    unsigned a = atomic_load_explicit(&pub_seq, memory_order_acquire);
    if (a & 1u) return 0;
    *bpm = pub_bpm; *phase = pub_phase; *neu = pub_neu;
    atomic_thread_fence(memory_order_acquire);
    return atomic_load_explicit(&pub_seq, memory_order_relaxed) == a;
}
static void tempo_arbeit(void) {                                 /* Rechen-Faden: alles Gemeldete abarbeiten */
    unsigned s = atomic_load_explicit(&tq_schwanz, memory_order_relaxed), k = atomic_load_explicit(&tq_kopf, memory_order_acquire);
    if (s == k) return;
    for (; s != k; s++) {
        TempoEreignis e = tq[s % TQ];
        tj = e.t;
        if (e.art == 0) tempo_ton((int)e.w);
        else if (e.art == 1) { auto_an_w = e.w > 0.5f; if (!auto_an_w) tempo_los(); }
        else if (e.art == 2 && e.w > 0.f) {                       /* neu getippt: Startwert, gilt auch eingerastet */
            float b = e.w; while (b < 70.f) b *= 2.f; while (b > 170.f) b /= 2.f;
            auto_ref = b; auto_ref_fest = 1; if (auto_bpm > 0.f) auto_bpm = e.w;
        }
    }
    atomic_store_explicit(&tq_schwanz, s, memory_order_release);
    tempo_veroeffentlichen();
}

/* Den inneren Takt nach der Schätzung stellen (im Block, vor den Ticks): Tempo übernehmen, Lage sanft nachziehen.
   Beim ersten Einrasten ist der nächste Schlag die Eins. */
static float folge_bpm = 0.f;                 /* Ton-Faden: zuletzt übernommenes erkanntes Tempo */
static unsigned folge_neu = 0;
static void tempo_folgen(void) {
    float bpm; double phase; unsigned neu;
    if (!auto_an || jetzt - ext_letzt < 1.0 || !tempo_lesen(&bpm, &phase, &neu)) return;
    if (bpm <= 0.f) {                                                              /* kein Puls (mehr) */
        if (folge_bpm > 0.f) { folge_bpm = 0.f; intern_bpm = getippt_bpm; }       /* Getipptes läuft weiter, sonst Zählen */
        folge_neu = neu;
        return;
    }
    double P = 60.0 / bpm, d = P / 24.0;
    folge_bpm = bpm; intern_bpm = bpm;
    if (neu != folge_neu) {                                                        /* frisch eingerastet: nächste Eins */
        folge_neu = neu;
        double ne = phase + 4.0 * P * ceil((jetzt - phase) / (4.0 * P));
        takt_tick = -1; takt_laeuft = 1; intern_rest = ne - jetzt;
        return;
    }
    double nb = phase + P * ceil((jetzt - phase) / P);                            /* nächster erkannter Schlag */
    long nk = takt_tick + 1, bt = ((nk + 23) / 24) * 24;                           /* nächster Schlag im inneren Takt */
    double t_int = jetzt + intern_rest + (double)(bt - nk) * d;
    double fehler = fmod(t_int - nb, P); if (fehler > P / 2) fehler -= P; if (fehler < -P / 2) fehler += P;
    intern_rest -= klemme((float)(fehler * 0.02), (float)(-d), (float)d);         /* je Block ein kleines Stück */
}

static void takt_ereignis(int b) {
    if (b == 0xFA) { takt_tick = -1; takt_laeuft = 1; warte_n = 0; return; }   /* Start: der nächste Tick ist die Eins */
    if (b == 0xFB) { takt_laeuft = 1; return; }
    if (b == 0xFC) { takt_laeuft = 0; warte_n = 0; return; }
    if (b != 0xF8) return;
    double d = jetzt - takt_letzt;
    if (d > 0.004 && d < 0.2) tick_dauer += (d - tick_dauer) * 0.08;
    takt_letzt = jetzt;
    takt_tick++;
    if (!takt_an || !takt_laeuft) return;
    int rs = raster > 0 ? raster : 12;
    if (takt_tick % rs) return;
    long schritt = takt_tick / rs;
    int k = 0;                                                     /* zu alte Wartende (über einen Takt) verwerfen */
    /* ein Ton wartet bis zum nächsten Schritt, aber höchstens 4 Takte (bei „alle 16 Takte“ klingt sonst ein alter Ton) */
    double frist = tick_dauer * (rs < 96 ? 96 : rs > 384 ? 384 : rs) + 0.01;
    for (int i = 0; i < warte_n; i++) if (jetzt - warte[i].t < frist) warte[k++] = warte[i];
    warte_n = k;
    float f = art_faktor(muster[schritt % (muster_n > 0 ? muster_n : 1)]);
    if (f <= 0.f || jetzt < atem_bis) return;
    int gespielt = 0;
    if (warte_n) {
        puls_n = 0;
        for (int i = 0; i < warte_n; i++) {
            takt_spielen(warte[i].n, warte[i].vel, f);
            if (puls_n < 3) { puls_note[puls_n] = warte[i].n; puls_vel[puls_n] = warte[i].vel; puls_n++; }
        }
        warte_n = 0; gespielt = 1;
    } else if (weiter_takte > 0 && puls_n && jetzt - letzter_anschlag < weiter_takte * 96.0 * tick_dauer) {
        for (int i = 0; i < puls_n; i++) takt_spielen(puls_note[i], (int)(puls_vel[i] * 0.8f), f * 0.8f);
        gespielt = 1;
    }
    if (gespielt && atem > 0.f) atem_bis = jetzt + atem;
}

static float echo_im_takt(float frei) {
    return echo_teil > 0 && takt_kommt() ? klemme((float)(tick_dauer * echo_teil), 0.05f, 2.f) : frei;
}

/* Echo-Zeit: frei (Befehl F) oder im Tempo (Ticks: 24 = 1/4, 18 = 1/8 punktiert, 12 = 1/8 …), weich nachgeführt */
static float echo_takt_zeit(float frei) {
    static float glatt = 0.f;
    float soll = echo_im_takt(frei);
    if (glatt <= 0.f || fabsf(glatt - soll) > 0.5f) glatt = soll;
    glatt += (soll - glatt) * 0.05f;
    return glatt;
}

/* → Faktor für die Anschlagstärke (0 = dieser Schritt schweigt) und rückt das Muster weiter */
static float muster_schritt(void) {
    if (jetzt - letzter_anschlag > MUSTER_NEU_S) muster_pos = 0;
    letzter_anschlag = jetzt;
    int art = muster[muster_pos % (muster_n > 0 ? muster_n : 1)];
    muster_pos = (muster_pos + 1) % (muster_n > 0 ? muster_n : 1);
    return art_faktor(art);
}

static void handpan_ton(int n, int vel) {
    if (auto_an) tempo_melden(0, (float)vel);        /* jedes Spiel zählt fürs Tempo – auch leise und ausgenommene Töne */
    if (vel < mindest_vel) return;
    if (n >= 0 && n < 128 && (aus_maske[n >> 4] >> (n & 15) & 1u)) return;      /* ausgenommener Ton: zählt gar nicht */
    if (nur_neue && n == letzte_note) return;                                   /* derselbe Ton nochmal: Teppich ruht */
    letzte_note = n;
    if (takt_da()) {                                                            /* im Takt: auf den nächsten Schritt warten */
        if ((noten_zaehler++ % (unsigned)(jeder > 0 ? jeder : 1)) != 0) return;
        letzter_anschlag = jetzt;
        for (int i = 0; i < warte_n; i++) if (warte[i].n == n) { warte[i].vel = vel > warte[i].vel ? vel : warte[i].vel; return; }
        if (warte_n == WARTE_MAX) { memmove(warte, warte + 1, sizeof(warte[0]) * (WARTE_MAX - 1)); warte_n--; }
        warte[warte_n].n = n; warte[warte_n].vel = vel; warte[warte_n].t = jetzt; warte_n++;
        return;
    }
    if (jetzt < atem_bis) return;                                               /* Atempause nach dem letzten Teppich-Ton */
    if ((noten_zaehler++ % (unsigned)(jeder > 0 ? jeder : 1)) != 0) return;
    float f = muster_n > 1 || muster[0] != 2 || lebendig > 0.f ? muster_schritt() : 1.f;
    if (f <= 0.f) return;
    ton_faktor = f;
    note_an(n, vel);
    ton_faktor = 1.f;
    if (atem > 0.f) atem_bis = jetzt + atem;
}

static void note_aus(int n) {
    for (int i = 0; i < MAXV; i++) {
        Stimme *v = &stimmen[i];
        if (v->aktiv && v->notenr == n && !v->bordun) v->gehalten = 0;
    }
}

static void panik(void) {
    for (int i = 0; i < MAXV; i++) if (stimmen[i].aktiv) { stimmen[i].gehalten = 0; stimmen[i].halt_bis = 0; stimmen[i].bordun = 0; stimmen[i].p[P_R] = fminf(stimmen[i].p[P_R], 0.3f); }
    halten = 0;
    for (int c = 0; c < PLAETZE; c++) plaetze[c].a.schub = 0;
}

/* ----------------------------------------------------------------------------------------------------------------- */
/* Eine Stimme für n Samples rechnen, in die Busse mischen */
static void stimme_rechnen(int vi, int n, float *dl, float *dr, float *hl, float *hr, float *el, float *er) {
    Stimme *v = &stimmen[vi];
    float *p = v->p;
    Platz *pl = &plaetze[v->platz];
    int typ = (int)p[P_TYP];
    float a = fmaxf(0.002f, p[P_A]), d = fmaxf(0.01f, p[P_D]), sus = klemme(p[P_S], 0.f, 1.f), r = fmaxf(0.01f, p[P_R]);
    float dt1 = 1.f / SR;
    float vib_tiefe = p[P_VIB] / 1200.f, vib_rate = p[P_VIBRATE];
    float lfo_tiefe = p[P_LFO], lfo_rate = p[P_LFORATE];
    float send_h = p[P_HALL], send_e = p[P_ECHO];
    float res = klemme(p[P_RES], 0.f, 0.97f);
    float k_res = 2.f - 2.f * res;
    float hauch = p[P_HAUCH];
    float d_coef = expf(-1.f / (d * SR)), r_coef = expf(-1.f / (r * SR));
    int bloecke = (n + 31) / 32;
    int idx = 0;
    for (int b = 0; b < bloecke && v->aktiv; b++) {
        int m = n - idx < 32 ? n - idx : 32;
        /* Gewicht des Platzes (Morph, Überblenden) und Stummschalten */
        float g = pl->w;
        /* Tonhöhe mit Vibrato (sanft einsetzend) */
        float vein = klemme(v->t / 1.2f, 0.f, 1.f);
        float vibf = powf(2.f, vib_tiefe * vein * sinus(v->vib));
        v->vib += vib_rate * m * dt1;
        float f = v->freq * vibf;
        /* Filter: Grenze mit Hüllkurve, LFO, Anschlag */
        float lfo = sinus(v->lfo); v->lfo += lfo_rate * m * dt1;
        float cut = p[P_CUT] * powf(2.f, p[P_FENV] * v->env + lfo_tiefe * lfo);
        cut = klemme(cut, 30.f, SR * 0.45f);
        float gk = tanf(3.14159265f * cut / SR);
        float a1 = 1.f / (1.f + gk * (gk + k_res)), a2 = gk * a1, a3 = gk * a2;
        float dph = f / SR;
        for (int j = 0; j < m; j++, idx++) {
            if (v->warte > 0) { v->warte--; continue; }
            /* Hüllkurve */
            switch (v->stufe) {
            case 0: v->env += dt1 / a; if (v->env >= 1.f) { v->env = 1.f; v->stufe = 1; } break;
            case 1: v->env = sus + (v->env - sus) * d_coef; if (v->env - sus < 0.001f) v->stufe = 2; break;
            case 2: break;
            default: v->env *= r_coef; break;
            }
            v->t += dt1;
            float x = 0.f;
            switch (typ) {
            case T_SAEGE: {
                int nz = (int)klemme(roundf(p[P_TB]), 1.f, 5.f);
                float sp = p[P_VERST] / 1200.f;
                for (int k = 0; k < nz; k++) {
                    float off = nz > 1 ? ((float)k / (nz - 1) - 0.5f) * 2.f * sp : 0.f;
                    float dk = dph * (1.f + off * 0.693f);
                    x += saege(&v->ph[k], dk);
                }
                x *= 0.7f / sqrtf((float)nz);
                break;
            }
            case T_PULS: {
                float pw = klemme(p[P_TA], 0.05f, 0.5f);
                float p2 = v->ph[0] + pw; if (p2 >= 1.f) p2 -= 1.f;
                float s1 = 2.f * v->ph[0] - 1.f - blep(v->ph[0], dph);
                float s2 = 2.f * p2 - 1.f - blep(p2, dph);
                x = 0.5f * (s1 - s2);
                v->ph[0] += dph; if (v->ph[0] >= 1.f) v->ph[0] -= 1.f;
                break;
            }
            case T_ORGEL: {
                float hell = klemme(p[P_TA], 0.f, 0.95f), amp = 1.f, sum = 0.f;
                int ungerade = p[P_TB] >= 0.5f;
                for (int k = 1; k <= 8; k++) {
                    if (ungerade && !(k & 1)) continue;
                    if (f * k > SR * 0.45f) break;
                    x += amp * sinus(v->ph[0] * k); sum += amp; amp *= hell;
                }
                v->ph[0] += dph; if (v->ph[0] >= 1.f) v->ph[0] -= 1.f;
                x /= fmaxf(1.f, sum * 0.7f);
                break;
            }
            case T_FM: {
                float idx_fm = p[P_TB] * (0.25f + 0.75f * v->fenv);
                v->fenv = v->stufe == 0 ? 1.f : v->fenv * d_coef;
                if (v->stufe == 0) v->fenv = 1.f;
                float mod = sinus(v->phm) * idx_fm;
                x = sinus(v->ph[0] + mod);
                v->ph[0] += dph; if (v->ph[0] >= 1.f) v->ph[0] -= 1.f;
                v->phm += dph * p[P_TA]; if (v->phm >= 1.f) v->phm -= floorf(v->phm);
                break;
            }
            case T_ZUPF: {
                float len = v->kslen;
                float pos = (float)v->kspos;
                float lese = pos - len; while (lese < 0) lese += KSLEN;
                int i0 = (int)lese; float fr = lese - i0;
                float y = ksbuf[vi][i0 % KSLEN] * (1.f - fr) + ksbuf[vi][(i0 + 1) % KSLEN] * fr;
                float verlust = klemme(p[P_TA], 0.9f, 0.99995f);
                v->kslp += (y - v->kslp) * (0.3f + 0.7f * klemme(p[P_TB], 0.f, 1.f));
                float neu = v->kslp * verlust;
                if (hauch > 0.f) neu += hauch * 0.02f * (tanhf(4.f * neu) - neu);     /* Jawari-Schnarren */
                ksbuf[vi][v->kspos] = neu;
                v->kspos = (v->kspos + 1) % KSLEN;
                x = y * 3.f;
                break;
            }
            case T_PFEIF: {
                float rr = rausch(&v->rnd);
                float q = 0.004f + 0.05f * (1.f - klemme(p[P_TA], 0.f, 1.f));
                float gq = tanf(3.14159265f * klemme(f, 20.f, SR * 0.45f) / SR);
                float b1 = 1.f / (1.f + gq * (gq + q)), b2 = gq * b1, b3 = gq * b2;
                float v3 = rr - v->f2[0];
                float v1 = b1 * v->f1[0] + b2 * v3;
                float v2 = v->f2[0] + b2 * v->f1[0] + b3 * v3;
                v->f1[0] = 2.f * v1 - v->f1[0]; v->f2[0] = 2.f * v2 - v->f2[0];
                x = v1 * (2.f + 30.f * (1.f - q * 18.f)) * 0.03f + sinus(v->ph[0]) * 0.12f * p[P_TB];
                v->ph[0] += dph; if (v->ph[0] >= 1.f) v->ph[0] -= 1.f;
                break;
            }
            case T_CHOR: {
                float sp = p[P_VERST] / 1200.f, roh = 0.f;
                for (int k = 0; k < 3; k++) {
                    float dk = dph * (1.f + (k - 1) * sp * 0.693f);
                    roh += saege(&v->ph[k], dk);
                }
                roh *= 0.4f;
                float vk = klemme(p[P_TA], 0.f, 4.f);
                int v0 = (int)vk; int v1i = v0 < 4 ? v0 + 1 : 4; float vf = vk - v0;
                for (int k = 0; k < 3; k++) {
                    float fo = VOKAL[v0][k] * (1.f - vf) + VOKAL[v1i][k] * vf;
                    float gq = tanf(3.14159265f * klemme(fo, 50.f, SR * 0.45f) / SR);
                    float q = 0.12f;
                    float b1 = 1.f / (1.f + gq * (gq + q)), b2 = gq * b1, b3 = gq * b2;
                    float v3 = roh - v->f2[k];
                    float y1 = b1 * v->f1[k] + b2 * v3;
                    float y2 = v->f2[k] + b2 * v->f1[k] + b3 * v3;
                    v->f1[k] = 2.f * y1 - v->f1[k]; v->f2[k] = 2.f * y2 - v->f2[k];
                    x += y1 * (k == 0 ? 0.9f : k == 1 ? 0.6f : 0.35f);
                }
                x *= 0.9f;
                break;
            }
            case T_GLOCKE: {
                int satz = (int)klemme(roundf(p[P_TA]), 0.f, 2.f);
                float dauer = fmaxf(0.2f, p[P_D]);
                for (int k = 0; k < 6; k++) {
                    float fk = f * GLOCKE_R[satz][k];
                    if (fk > SR * 0.45f) continue;
                    x += v->glocke[k] * sinus(v->ph[k < 5 ? k : 4] * GLOCKE_R[satz][k] / GLOCKE_R[satz][k < 5 ? k : 4]);
                    v->glocke[k] *= expf(-(1.f + k * 0.8f * klemme(p[P_TB], 0.f, 2.f)) / (dauer * SR));
                }
                for (int k = 0; k < 5; k++) { v->ph[k] += dph * GLOCKE_R[satz][k]; if (v->ph[k] >= 1.f) v->ph[k] -= floorf(v->ph[k]); }
                x *= 0.45f;
                break;
            }
            case T_PROBE: {
                Satz *st = &saetze[(int)p[P_TA] & (SAETZE - 1)];
                Zone *z = &st->z[v->zone];
                int i0 = (int)v->pos;
                if (i0 + 1 >= z->n) { x = 0.f; v->env = 0.f; v->stufe = 3; break; }
                float fr = (float)(v->pos - i0);
                x = (z->d[i0] + (z->d[i0 + 1] - z->d[i0]) * fr) * (1.f / 32768.f);
                v->pos += v->rate * vibf;
                if (z->le > z->ls + 64 && v->pos >= z->le) v->pos -= (z->le - z->ls);
                break;
            }
            default: break;
            }
            if (hauch > 0.f && typ != T_ZUPF && typ != T_PROBE) x += rausch(&v->rnd) * hauch * 0.3f * (0.4f + 0.6f * v->env);
            /* Tiefpass (TPT-SVF) */
            if (p[P_CUT] < 17000.f) {
                float v3 = x - v->ic2;
                float y1 = a1 * v->ic1 + a2 * v3;
                float y2 = v->ic2 + a2 * v->ic1 + a3 * v3;
                v->ic1 = 2.f * y1 - v->ic1; v->ic2 = 2.f * y2 - v->ic2;
                x = y2;
            }
            float y = x * v->env * v->amp * g * 0.22f;
            float l = y * v->panl, rr2 = y * v->panr;
            dl[idx] += l; dr[idx] += rr2;
            hl[idx] += l * send_h; hr[idx] += rr2 * send_h;
            el[idx] += l * send_e; er[idx] += rr2 * send_e;
        }
        /* Ausklang auslösen */
        if (v->stufe != 3) {
            int los = 0;
            if (v->bordun) los = (v->rel_t > 0.f && jetzt > v->rel_t && !halten) || !v->gehalten;
            else if (!halten && !v->gehalten && jetzt >= v->halt_bis) los = 1;
            if (los) v->stufe = 3;
        }
        if (v->stufe == 3 && v->env < 0.0004f) stimme_aus(v);
        if (typ == T_GLOCKE && v->t > 0.5f && v->glocke[0] < 0.0005f) stimme_aus(v);
        if (typ == T_ZUPF && v->t > 0.5f && v->stufe >= 1 && v->env < 0.0004f) stimme_aus(v);
        if (!isfinite(v->ic1) || !isfinite(v->ic2) || !isfinite(v->env)) stimme_aus(v);
    }
    v->alter += n / SR;
}

/* Atmosphäre eines Platzes */
static void atmo_rechnen(Atmo *at, float g, int n, float *dl, float *dr, float *hl, float *hr) {
    if (!at->typ || g < 0.0005f || at->pegel <= 0.f) return;
    if (!at->rnd) at->rnd = 0x1234567u;
    float bew = klemme(at->bew, 0.f, 1.f), farbe = klemme(at->farbe, 0.f, 1.f);
    float pegel = at->pegel * g;
    for (int j = 0; j < n; j++) {
        float l = 0.f, r = 0.f;
        float nl = rausch(&at->rnd), nr = rausch(&at->rnd);
        at->schub *= 0.99998f;
        switch (at->typ) {
        case A_WIND: {
            at->lfo += (0.02f + 0.15f * bew) / SR; if (at->lfo > 1.f) at->lfo -= 1.f;
            at->lfo2 += (0.031f + 0.11f * bew) / SR; if (at->lfo2 > 1.f) at->lfo2 -= 1.f;
            float m = 0.5f + 0.5f * sinus(at->lfo) * sinus(at->lfo2 + 0.3f);
            float fz = (200.f + 1600.f * farbe) * (0.5f + m);
            float gq = tanf(3.14159265f * fz / SR), q = 0.25f;
            for (int k = 0; k < 2; k++) {
                float in = k ? nr : nl;
                float b1 = 1.f / (1.f + gq * (gq + q)), b2 = gq * b1, b3 = gq * b2;
                float v3 = in - at->n2[k];
                float y1 = b1 * at->n1[k] + b2 * v3, y2 = at->n2[k] + b2 * at->n1[k] + b3 * v3;
                at->n1[k] = 2.f * y1 - at->n1[k]; at->n2[k] = 2.f * y2 - at->n2[k];
                if (k) r = y1; else l = y1;
            }
            float amp = (0.25f + 0.75f * m) * (1.f + at->schub);
            l *= amp * 0.9f; r *= amp * 0.9f;
            break;
        }
        case A_REGEN: {
            float hp = 0.02f + 0.1f * farbe;
            at->n1[0] += (nl - at->n1[0]) * hp; at->n1[1] += (nr - at->n1[1]) * hp;
            l = (nl - at->n1[0]) * 0.18f; r = (nr - at->n1[1]) * 0.18f;
            if (zufall_f(&at->rnd) < (0.0006f + 0.003f * bew) * (1.f + at->schub)) at->b1[0] = 0.6f * zufall_f(&at->rnd);
            if (zufall_f(&at->rnd) < (0.0006f + 0.003f * bew) * (1.f + at->schub)) at->b1[1] = 0.6f * zufall_f(&at->rnd);
            l += at->b1[0] * nl; r += at->b1[1] * nr;
            at->b1[0] *= 0.993f; at->b1[1] *= 0.993f;
            break;
        }
        case A_MEER: {
            at->welle += (0.06f + 0.08f * bew) / SR; if (at->welle > 1.f) at->welle -= 1.f;
            float w = 0.5f - 0.5f * sinus(at->welle + 0.25f);
            w = w * w * (1.f + 0.6f * at->schub);
            float lp = 0.01f + 0.05f * farbe * (0.3f + w);
            at->n1[0] += (nl - at->n1[0]) * lp; at->n1[1] += (nr - at->n1[1]) * lp;
            l = at->n1[0] * w * 3.f; r = at->n1[1] * (0.3f + 0.7f * w) * 3.f;
            break;
        }
        case A_KNISTERN: {
            at->n1[0] += (nl - at->n1[0]) * 0.02f;
            l = r = at->n1[0] * 0.15f;
            if (zufall_f(&at->rnd) < (0.0002f + 0.0012f * bew) * (1.f + at->schub)) {
                at->b1[0] = (0.3f + 0.7f * zufall_f(&at->rnd)); at->b2[0] = zufall_f(&at->rnd);
            }
            float k = at->b1[0] * nl; at->b1[0] *= 0.9f + 0.08f * farbe;
            l += k * (1.f - at->b2[0]); r += k * at->b2[0];
            break;
        }
        case A_GROLLEN: {
            float lp = 0.0015f + 0.004f * farbe;
            at->n1[0] += (nl - at->n1[0]) * lp; at->n2[0] += (at->n1[0] - at->n2[0]) * lp;
            at->n1[1] += (nr - at->n1[1]) * lp; at->n2[1] += (at->n1[1] - at->n2[1]) * lp;
            at->lfo += (0.03f + 0.07f * bew) / SR; if (at->lfo > 1.f) at->lfo -= 1.f;
            float sw = 0.35f + 0.65f * (0.5f + 0.5f * sinus(at->lfo));
            sw = sw * (0.4f + at->schub);
            l = at->n2[0] * 14.f * sw; r = at->n2[1] * 14.f * sw;
            break;
        }
        case A_AUFNAHME: {
            Satz *st = &saetze[at->satz & (SAETZE - 1)];
            if (!atomic_load_explicit(&st->bereit, memory_order_acquire) || st->nz <= 0) break;
            Zone *z = &st->z[0];
            if (z->n < 1024) break;
            float tempo = 48000.f / SR;
            for (int k = 0; k < 2; k++) {                 /* zwei Leseköpfe, halb versetzt: breit statt mono */
                if (at->kopf[k] <= 0.0) at->kopf[k] = k ? z->n * 0.5 : 1.0;
                int i0 = (int)at->kopf[k];
                if (i0 + 1 >= z->n) { at->kopf[k] = 1.0; i0 = 1; }
                float y = z->d[i0] * (1.f / 32768.f);
                at->kopf[k] += tempo;
                if (at->kopf[k] >= z->n - 1) at->kopf[k] -= (z->n - 2);
                float lp = 0.05f + 0.95f * farbe;            /* „Farbe“: dunkler ↔ heller */
                at->n1[k] += (y - at->n1[k]) * lp;
                if (k) r = at->n1[k]; else l = at->n1[k];
            }
            float sw = 1.f + 0.6f * at->schub;
            l *= sw; r *= sw;
            break;
        }
        case A_TROPFEN: {
            if (at->tropf_env < 0.001f && zufall_f(&at->rnd) < (0.00005f + 0.0003f * bew) * (1.f + at->schub)) {
                int st[7] = {0, 2, 3, 5, 7, 8, 10}, z = st[zufall(&at->rnd) % 7];
                if (maske) { for (int t = 0; t < 12; t++) { int q = (z + t) % 12; if (maske & (1 << q)) { z = q; break; } } }
                at->tropf_f = mtof(grundton + 24.f + 12.f * (zufall_f(&at->rnd) < 0.4f) + z);
                at->tropf_env = 1.f; at->b2[0] = zufall_f(&at->rnd);
            }
            float s = sinus(at->tropf_ph) * at->tropf_env;
            at->tropf_ph += at->tropf_f * (1.f + 0.3f * at->tropf_env) / SR; if (at->tropf_ph > 1.f) at->tropf_ph -= 1.f;
            at->tropf_env *= 0.99965f - 0.0003f * farbe;
            l = s * (1.f - at->b2[0]) * 0.5f; r = s * at->b2[0] * 0.5f;
            break;
        }
        default: break;
        }
        dl[j] += l * pegel; dr[j] += r * pegel;
        hl[j] += l * pegel * 0.5f; hr[j] += r * pegel * 0.5f;
    }
}

/* Hall und Echo auf die Sende-Busse, Ergebnis in die trockenen Busse */
static void effekte(int n, float *dl, float *dr, float *hl, float *hr, float *el, float *er) {
    int el_len = (int)klemme(echo_takt_zeit(echo_zeit) * SR, 64.f, echo_len - 2);
    for (int j = 0; j < n; j++) {
        /* Echo (Ping-Pong) – sein Ausgang geht auch in den Hall */
        int rp = echo_pos - el_len; if (rp < 0) rp += echo_len;
        float yl = echo_buf[0][rp], yr = echo_buf[1][rp];
        echo_lp[0] += (yl - echo_lp[0]) * 0.35f; echo_lp[1] += (yr - echo_lp[1]) * 0.35f;
        echo_buf[0][echo_pos] = el[j] + echo_lp[1] * echo_rueck;
        echo_buf[1][echo_pos] = er[j] + echo_lp[0] * echo_rueck;
        echo_pos = (echo_pos + 1) % echo_len;
        float eol = yl * echo_mix, eor = yr * echo_mix;
        /* Hall (FDN) */
        float ein = (hl[j] + hr[j] + 0.3f * (eol + eor)) * 0.35f;
        float vh = vorhall[vorhall_pos]; vorhall[vorhall_pos] = ein; vorhall_pos = (vorhall_pos + 1) % vorhall_len;
        float o[HL];
        for (int i = 0; i < HL; i++) {
            int rp2 = hall_pos[i] - hall_aktiv_len[i]; if (rp2 < 0) rp2 += hall_len[i];
            float y = hall_buf[i][rp2];
            hall_lp[i] += (y - hall_lp[i]) * (1.f - 0.85f * hall_daempf);
            o[i] = hall_lp[i] * hall_g[i];
        }
        /* Hadamard 8 */
        float h[HL];
        for (int i = 0; i < HL; i++) h[i] = o[i];
        for (int s = 1; s < HL; s <<= 1)
            for (int i = 0; i < HL; i += 2 * s)
                for (int k = i; k < i + s; k++) { float a = h[k], b = h[k + s]; h[k] = a + b; h[k + s] = a - b; }
        for (int i = 0; i < HL; i++) {
            float zu = h[i] * 0.35355339f + vh * ((i & 1) ? -1.f : 1.f);
            if (!isfinite(zu)) zu = 0.f;
            hall_buf[i][hall_pos[i]] = zu;
            hall_pos[i] = (hall_pos[i] + 1) % hall_len[i];
        }
        float wl = (o[0] + o[2] + o[4] + o[6]) * 0.5f, wr = (o[1] + o[3] + o[5] + o[7]) * 0.5f;
        float mitte = 0.5f * (wl + wr), seite = 0.5f * (wl - wr) * breite;
        dl[j] += (mitte + seite) * hall_mix + eol;
        dr[j] += (mitte - seite) * hall_mix + eor;
    }
}

/* ----------------------------------------------------------------------------------------------------------------- */
/* Befehle */
static void befehl(const char *z) {
    char c0 = z[0];
    const char *q = z + 1;
    char *e;
    float w[NP + 2];
    int nw = 0;
    while (nw < NP + 2) {
        float x = strtof(q, &e);
        if (e == q) break;
        if (!isfinite(x)) x = 0.f;
        w[nw++] = x; q = e;
    }
    switch (c0) {
    case 'L': {
        if (nw < 2 + NP) return;
        int c = (int)w[0], s = (int)w[1];
        if (c < 0 || c >= PLAETZE || s < 0 || s >= SCHICHTEN) return;
        /* Bordun der Schicht auslaufen lassen, wenn sie sich ändert */
        for (int k = 0; k < 2; k++) {
            int vi = plaetze[c].bordun_v[s][k];
            if (vi >= 0 && stimmen[vi].aktiv && stimmen[vi].bordun && stimmen[vi].platz == c) { stimmen[vi].gehalten = 0; }
            plaetze[c].bordun_v[s][k] = -1;
        }
        memcpy(plaetze[c].s[s].p, w + 2, sizeof(float) * NP);
        break;
    }
    case 'A': {
        if (nw < 6) return;
        int c = (int)w[0];
        if (c < 0 || c >= PLAETZE) return;
        Atmo *a = &plaetze[c].a;
        a->typ = (int)w[1]; a->pegel = klemme(w[2], 0.f, 1.5f); a->farbe = w[3]; a->bew = w[4]; a->reakt = w[5];
        if (nw >= 7) a->satz = (int)w[6] & (SAETZE - 1);
        break;
    }
    case 'W': {
        if (nw < 5) return;
        float tau = fmaxf(0.02f, w[4]);
        for (int c = 0; c < PLAETZE; c++) { plaetze[c].wziel = klemme(w[c], 0.f, 1.f); plaetze[c].wtau = tau; }
        break;
    }
    case 'F':
        if (nw < 7) return;
        hall_mix = klemme(w[0], 0.f, 1.5f); hall_groesse = klemme(w[1], 0.f, 1.f); hall_daempf = klemme(w[2], 0.f, 1.f);
        echo_mix = klemme(w[3], 0.f, 1.f); echo_zeit = klemme(w[4], 0.05f, 2.f); echo_rueck = klemme(w[5], 0.f, 0.9f);
        breite = klemme(w[6], 0.f, 1.5f);
        hall_stellen();
        break;
    case 'V': if (nw >= 1) laut_ziel = klemme(w[0], 0.f, 1.5f); break;
    case 'R': if (nw >= 2) { grundton = klemme(w[0], 24.f, 84.f); maske = (int)w[1] & 0xFFF; } break;
    case 'K': if (nw >= 1) kanal = (int)w[0]; break;
    case 'D': if (nw >= 1) jeder = (int)klemme(w[0], 1.f, 16.f); break;          /* nur jeder x-te Handpan-Ton */
    case 'G': if (nw >= 1) mindest_vel = (int)klemme(w[0], 0.f, 127.f); break;   /* nur ab dieser Anschlagstärke */
    case 'Y':                                                                       /* Rhythmus: Länge, Schritte …, lebendig */
        if (nw >= 2) {
            int n = (int)klemme(w[0], 1.f, MUSTER_MAX);
            if (nw < 1 + n) return;
            int gleich = n == muster_n;
            for (int k = 0; k < n; k++) { int a = (int)klemme(w[1 + k], 0.f, 3.f); gleich &= muster[k] == a; muster[k] = a; }
            if (!gleich) muster_pos = 0;                                            /* neues Muster: vorn anfangen */
            muster_n = n;
            lebendig = nw >= 2 + n ? klemme(w[1 + n], 0.f, 1.f) : 0.f;
        }
        break;
    case 'C':                                                                       /* Takt: an, Raster, weiter, Echo */
        if (nw >= 1) { takt_an = w[0] > 0.5f; if (!takt_an) warte_n = 0;
            int a = w[0] > 1.5f; if (!a && auto_an && folge_bpm > 0.f) { folge_bpm = 0.f; intern_bpm = getippt_bpm; }
            if (a != auto_an) tempo_melden(1, (float)a);
            auto_an = a; }
        if (nw >= 2) raster = (int)klemme(w[1], 1.f, 1536.f);
        if (nw >= 3) weiter_takte = (int)klemme(w[2], 0.f, 16.f);
        if (nw >= 4) echo_teil = (int)klemme(w[3], 0.f, 96.f);
        break;
    case 'T': if (nw >= 1) takt_von_aussen((int)w[0]); break;                      /* Clock-Byte (Probe/Tests) */
    case 'I':                                                                       /* getippter Takt: BPM, 1 = hier ist die Eins */
        if (nw >= 1) {
            float g = w[0] < 20.f ? 0.f : klemme(w[0], 20.f, 400.f);
            int neu = fabsf(g - getippt_bpm) > 0.05f;
            getippt_bpm = g;
            if (g > 0.f && neu) {                     /* neu getippt: gilt sofort und ist der Startwert der Erkennung */
                intern_bpm = g; tempo_melden(2, g);
            } else if (folge_bpm <= 0.f || !auto_an) intern_bpm = g;   /* (wiederholt gesendet: erkanntes Tempo bleibt) */
        }
        if (nw >= 2 && w[1] > 0.5f && jetzt - ext_letzt >= 1.0) { takt_tick = -1; intern_rest = 0; takt_laeuft = 1; }
        break;
    case 'P':                                                                       /* Atempause, nur neue, Tupfer */
        if (nw >= 1) atem = klemme(w[0], 0.f, 4.f);
        if (nw >= 2) { nur_neue = w[1] > 0.5f; if (!nur_neue) letzte_note = -1; }
        if (nw >= 3) tupfer = klemme(w[2], 0.f, 3.f);
        break;
    case 'E':                                                                       /* diese Töne nie: 8 × 16 Bit */
        for (int k = 0; k < 8; k++) aus_maske[k] = k < nw ? (unsigned)klemme(w[k], 0.f, 65535.f) : 0u;
        break;
    case 'N': if (nw >= 2) note_an((int)w[0], (int)w[1]); break;
    case 'H': if (nw >= 2) handpan_ton((int)w[0], (int)w[1]); break;              /* wie vom MIDI-Eingang */
    case 'O': if (nw >= 1) note_aus((int)w[0]); break;
    case 'X': panik(); break;
    case 'Z':
        if (nw >= 1) {
            int alt = halten; halten = w[0] > 0.5f;
            if (alt && !halten) for (int i = 0; i < MAXV; i++) if (stimmen[i].aktiv && !stimmen[i].bordun) stimmen[i].halt_bis = (float)jetzt;
        }
        break;
    case 'S': if (nw >= 1) stumm_ziel = w[0] > 0.5f ? 0.f : 1.f; break;
    default: break;
    }
}

#define ZEILE 512
#ifndef OHNE_JACK
/* Ring für Befehle (ein Schreiber: Socket-Faden · ein Leser: Ton-Faden) */
#define RING 256
static char ring[RING][ZEILE];
static atomic_uint ring_kopf, ring_schwanz;
static int ring_rein(const char *z, size_t n) {
    unsigned k = atomic_load_explicit(&ring_kopf, memory_order_relaxed);
    unsigned s = atomic_load_explicit(&ring_schwanz, memory_order_acquire);
    if (k - s >= RING) return 0;
    if (n >= ZEILE) n = ZEILE - 1;
    memcpy(ring[k % RING], z, n); ring[k % RING][n] = 0;
    atomic_store_explicit(&ring_kopf, k + 1, memory_order_release);
    return 1;
}
static void ring_abarbeiten(int max) {
    for (int i = 0; i < max; i++) {
        unsigned s = atomic_load_explicit(&ring_schwanz, memory_order_relaxed);
        unsigned k = atomic_load_explicit(&ring_kopf, memory_order_acquire);
        if (s == k) return;
        befehl(ring[s % RING]);
        atomic_store_explicit(&ring_schwanz, s + 1, memory_order_release);
    }
}
#endif

/* ----------------------------------------------------------------------------------------------------------------- */
/* Ein Block Ton */
#define BLOCK_MAX 8192
static float bus[6][BLOCK_MAX];

static void block(int n, float *outl, float *outr, double *dauer) {
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (int k = 0; k < 6; k++) memset(bus[k], 0, sizeof(float) * (size_t)n);
    intern_takt(n);
    /* Gewichte nachführen */
    for (int c = 0; c < PLAETZE; c++) {
        Platz *pl = &plaetze[c];
        float k = 1.f - expf(-(float)n / (fmaxf(0.02f, pl->wtau) * SR * 0.35f));
        pl->w += (pl->wziel - pl->w) * k;
        if (fabsf(pl->w - pl->wziel) < 0.0005f) pl->w = pl->wziel;
    }
    for (int i = 0; i < MAXV; i++)
        if (stimmen[i].aktiv) stimme_rechnen(i, n, bus[0], bus[1], bus[2], bus[3], bus[4], bus[5]);
    for (int c = 0; c < PLAETZE; c++) atmo_rechnen(&plaetze[c].a, plaetze[c].w, n, bus[0], bus[1], bus[2], bus[3]);
    effekte(n, bus[0], bus[1], bus[2], bus[3], bus[4], bus[5]);
    float sl = 0.f, sr = 0.f;
    for (int j = 0; j < n; j++) {
        laut += (laut_ziel - laut) * 0.0005f;
        stumm += (stumm_ziel - stumm) * 0.0004f;
        if (atomic_load_explicit(&sterben, memory_order_relaxed)) sterbe_pegel *= 0.99985f;
        float g = laut * stumm * sterbe_pegel;
        float l = weich(bus[0][j] * g), r = weich(bus[1][j] * g);
        if (!isfinite(l)) l = 0.f;
        if (!isfinite(r)) r = 0.f;
        outl[j] = l; outr[j] = r;
        if (fabsf(l) > sl) sl = fabsf(l);
        if (fabsf(r) > sr) sr = fabsf(r);
    }
    if (sl > spitze[0]) spitze[0] = sl;
    if (sr > spitze[1]) spitze[1] = sr;
    jetzt += n / SR;
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double d = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
    if (dauer) *dauer = d;
    /* Leistung: wird es eng, weniger Stimmen (nie unter 12) – wird es wieder locker, langsam mehr */
    float anteil = (float)(d / (n / SR));
    last_mittel += (anteil - last_mittel) * 0.05f;
    if (last_mittel > 0.60f && grenze > 12) { grenze -= 4; last_mittel = 0.5f; }
    else if (last_mittel < 0.30f && grenze < MAXV) grenze++;
}

static void grundstellung(void) {
    for (int i = 0; i <= TAB; i++) sinus_tab[i] = sinf(TWO_PI * i / TAB);
    memset(plaetze, 0, sizeof(plaetze));
    for (int c = 0; c < PLAETZE; c++) {
        plaetze[c].wtau = 1.f;
        for (int s = 0; s < SCHICHTEN; s++) { plaetze[c].bordun_v[s][0] = plaetze[c].bordun_v[s][1] = -1; }
        plaetze[c].a.rnd = 0x51ED27u + (uint32_t)c * 977u;
    }
    hall_bauen();
    hall_stellen();
}

/* ----------------------------------------------------------------------------------------------------------------- */
/* Probe ohne JACK: Befehle mit Zeitstempel abspielen, WAV schreiben, Messwerte ausgeben */
static int probe(const char *befehle, const char *wav, float sek) {
    FILE *f = fopen(befehle, "r");
    if (!f) { fprintf(stderr, "Befehle fehlen\n"); return 2; }
    static float zeiten[4096]; static char zeilen[4096][ZEILE]; int nz = 0;
    char z[ZEILE + 32];
    while (nz < 4096 && fgets(z, sizeof z, f)) {
        char *e; float t = strtof(z, &e);
        if (e == z) continue;
        while (*e == ' ') e++;
        size_t l = strlen(e); while (l && (e[l - 1] == '\n' || e[l - 1] == '\r')) e[--l] = 0;
        if (!l) continue;
        zeiten[nz] = t; snprintf(zeilen[nz], ZEILE, "%s", e); nz++;
    }
    fclose(f);
    FILE *w = fopen(wav, "wb");
    if (!w) return 2;
    long frames = (long)(sek * SR);
    uint32_t daten = (uint32_t)(frames * 4), u32; uint16_t u16;
    fwrite("RIFF", 1, 4, w); u32 = 36 + daten; fwrite(&u32, 4, 1, w); fwrite("WAVEfmt ", 1, 8, w);
    u32 = 16; fwrite(&u32, 4, 1, w); u16 = 1; fwrite(&u16, 2, 1, w); u16 = 2; fwrite(&u16, 2, 1, w);
    u32 = (uint32_t)SR; fwrite(&u32, 4, 1, w); u32 = (uint32_t)SR * 4; fwrite(&u32, 4, 1, w);
    u16 = 4; fwrite(&u16, 2, 1, w); u16 = 16; fwrite(&u16, 2, 1, w); fwrite("data", 1, 4, w); fwrite(&daten, 4, 1, w);
    static float l[256], r[256];
    int naechste = 0; double summe = 0.0, quad = 0.0, maxd = 0.0; float pk = 0.f; long nan = 0;
    int max_stimmen = 0;
    for (long pos = 0; pos < frames; pos += 256) {
        int n = (int)(frames - pos < 256 ? frames - pos : 256);
        double t = pos / SR;
        long vorher = noten_gesamt;
        while (naechste < nz && zeiten[naechste] <= t) {
            const char *bz = zeilen[naechste++];
            if (bz[0] == 'M' || bz[0] == 'B') satz_befehl(bz); else befehl(bz);
        }
        tempo_arbeit();                                              /* im Gerät: eigener Faden */
        double d;
        block(n, l, r, &d);
        if (noten_gesamt != vorher) printf("TON %.4f\n", t);           /* der Teppich setzt ein (für die Tests) */
        summe += d; if (d > maxd) maxd = d;
        int akt = 0; for (int i = 0; i < MAXV; i++) akt += stimmen[i].aktiv;
        if (akt > max_stimmen) max_stimmen = akt;
        for (int j = 0; j < n; j++) {
            if (!isfinite(l[j]) || !isfinite(r[j])) nan++;
            float a = fmaxf(fabsf(l[j]), fabsf(r[j])); if (a > pk) pk = a;
            quad += 0.5 * (l[j] * l[j] + r[j] * r[j]);
            int16_t s[2] = {(int16_t)(klemme(l[j], -1.f, 1.f) * 32000.f), (int16_t)(klemme(r[j], -1.f, 1.f) * 32000.f)};
            fwrite(s, 2, 2, w);
        }
    }
    fclose(w);
    printf("SPITZE %.4f RMS %.4f NAN %ld ANTEIL %.4f MAXBLOCK %.4f STIMMEN %d NOTEN %ld\n", pk, sqrt(quad / frames), nan,
           summe / (frames / SR), maxd / (256.0 / SR), max_stimmen, noten_gesamt);
    printf("TEMPO %.2f %.3f %.2f\n", auto_bpm, auto_sicher, auto_seit);
    return 0;
}

/* ----------------------------------------------------------------------------------------------------------------- */
#ifndef OHNE_JACK
static jack_client_t *jc;
static jack_port_t *p_midi, *p_takt, *p_l, *p_r;
static atomic_long lebenszeichen;     /* Sekunden (monoton) des letzten „H“ */
static atomic_int laeuft = 1;
static float last_anzeige;

static int antwort_fd = -1;
static struct sockaddr_un antwort_adr;
static long mono_s(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (long)t.tv_sec; }

static int ton(jack_nframes_t n, void *arg) {
    (void)arg;
    float *l = jack_port_get_buffer(p_l, n), *r = jack_port_get_buffer(p_r, n);
    void *mb = jack_port_get_buffer(p_midi, n);
    void *tb = p_takt ? jack_port_get_buffer(p_takt, n) : NULL;
    ring_abarbeiten(24);
    jack_nframes_t ne = jack_midi_get_event_count(mb), nt = tb ? jack_midi_get_event_count(tb) : 0, it = 0;
    for (jack_nframes_t i = 0; i <= ne; i++) {
        jack_midi_event_t ev;
        int da = i < ne && !jack_midi_event_get(&ev, mb, i);
        /* Takt-Eingang (nur Clock/Start/Stop) zeitlich davor einsortieren */
        while (it < nt) {
            jack_midi_event_t te;
            if (jack_midi_event_get(&te, tb, it)) { it++; continue; }
            if (da && te.time > ev.time) break;
            if (te.size >= 1 && te.buffer[0] >= 0xF8) takt_von_aussen(te.buffer[0]);
            it++;
        }
        if (!da || ev.size < 2) continue;
        int st = ev.buffer[0] & 0xF0, ch = ev.buffer[0] & 0x0F;
        if (kanal >= 0 && ch != kanal) continue;
        if (st == 0x90 && ev.size >= 3 && ev.buffer[2] > 0) handpan_ton(ev.buffer[1], ev.buffer[2]);
        else if (st == 0x80 || (st == 0x90 && ev.size >= 3)) note_aus(ev.buffer[1]);
        else if (st == 0xB0 && ev.size >= 3 && (ev.buffer[1] == 123 || ev.buffer[1] == 120)) panik();
    }
    if (n > BLOCK_MAX) { memset(l, 0, n * sizeof(float)); memset(r, 0, n * sizeof(float)); return 0; }
    double d;
    block((int)n, l, r, &d);
    last_anzeige = last_mittel;
    return 0;
}

static void beenden(int sig) { (void)sig; atomic_store(&laeuft, 0); }

static void *tempo_faden(void *arg) {           /* rechnet das Handpan-Tempo, außerhalb des Ton-Fadens */
    (void)arg;
    while (atomic_load(&laeuft)) { tempo_arbeit(); usleep(10000); }
    return NULL;
}

static void *hoeren(void *arg) {
    int fd = *(int *)arg;
    char z[ZEILE];
    while (atomic_load(&laeuft)) {
        ssize_t n = recv(fd, z, sizeof z - 1, 0);
        if (n <= 0) { if (n < 0 && errno != EINTR && errno != EAGAIN) usleep(20000); continue; }
        z[n] = 0;
        if (z[0] == 'H') { atomic_store(&lebenszeichen, mono_s()); continue; }
        if (z[0] == 'M' || z[0] == 'B') {                 /* Aufnahmen laden: hier, nie im Ton-Faden */
            int ok = satz_befehl(z);
            if (z[0] == 'B' && antwort_fd >= 0) {
                char a[64]; int s = -1; sscanf(z + 1, "%d", &s);
                int n = snprintf(a, sizeof a, "%s %d", ok ? "GELADEN" : "FEHLT", s);
                sendto(antwort_fd, a, (size_t)n, MSG_DONTWAIT, (struct sockaddr *)&antwort_adr, sizeof antwort_adr);
            }
            continue;
        }
        if (z[0] == 'Q') { atomic_store(&laeuft, 0); continue; }
        atomic_store(&lebenszeichen, mono_s());
        if (!ring_rein(z, (size_t)n)) { /* voll: lieber verwerfen als warten */ }
    }
    return NULL;
}

int main(int argc, char **argv) {
    if (argc >= 5 && !strcmp(argv[1], "--probe")) { grundstellung(); return probe(argv[2], argv[3], strtof(argv[4], NULL)); }
    const char *sock = "/tmp/zs-klang.sock", *antwort = "/tmp/zs-klang-antwort.sock", *name = "klangkern";
    for (int i = 1; i + 1 < argc; i++) {
        if (!strcmp(argv[i], "--sock")) sock = argv[++i];
        else if (!strcmp(argv[i], "--antwort")) antwort = argv[++i];
        else if (!strcmp(argv[i], "--name")) name = argv[++i];
    }
    signal(SIGTERM, beenden); signal(SIGINT, beenden); signal(SIGPIPE, SIG_IGN);
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    struct sockaddr_un a; memset(&a, 0, sizeof a); a.sun_family = AF_UNIX;
    snprintf(a.sun_path, sizeof a.sun_path, "%s", sock);
    unlink(sock);
    if (fd < 0 || bind(fd, (struct sockaddr *)&a, sizeof a) < 0) { fprintf(stderr, "Socket %s geht nicht\n", sock); return 3; }
    struct timeval tv = {0, 200000}; setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    jack_status_t js;
    jc = jack_client_open(name, JackNoStartServer, &js);
    if (!jc) { fprintf(stderr, "JACK nicht erreichbar\n"); unlink(sock); return 4; }
    SR = (float)jack_get_sample_rate(jc);
    grundstellung();
    p_midi = jack_port_register(jc, "midi_in", JACK_DEFAULT_MIDI_TYPE, JackPortIsInput, 0);
    p_takt = jack_port_register(jc, "takt_in", JACK_DEFAULT_MIDI_TYPE, JackPortIsInput, 0);
    p_l = jack_port_register(jc, "out_1", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    p_r = jack_port_register(jc, "out_2", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    jack_set_process_callback(jc, ton, NULL);
    atomic_store(&lebenszeichen, mono_s());
    if (jack_activate(jc)) { fprintf(stderr, "JACK-Start ging nicht\n"); unlink(sock); return 4; }
    int afd = socket(AF_UNIX, SOCK_DGRAM, 0);
    struct sockaddr_un b; memset(&b, 0, sizeof b); b.sun_family = AF_UNIX;
    snprintf(b.sun_path, sizeof b.sun_path, "%s", antwort);
    antwort_adr = b; antwort_fd = afd;
    pthread_t th; pthread_create(&th, NULL, hoeren, &fd);
    pthread_t tth; pthread_create(&tth, NULL, tempo_faden, NULL);
    fprintf(stderr, "Klangkern läuft (%.0f Hz)\n", SR);
    int sterbe_takte = 0;
    while (atomic_load(&laeuft)) {
        usleep(500000);
        int akt = 0; for (int i = 0; i < MAXV; i++) akt += stimmen[i].aktiv;
        char z[160];
        int n = snprintf(z, sizeof z, "STAT %.1f %d %.3f %.3f %ld %d %.1f %.2f", last_anzeige * 100.f, akt, spitze[0], spitze[1], noten_gesamt,
                         grenze, auto_an && jetzt - ext_letzt >= 1.0 ? folge_bpm : 0.f, auto_sicher);
        spitze[0] = spitze[1] = 0.f;
        if (afd >= 0) sendto(afd, z, (size_t)n, MSG_DONTWAIT, (struct sockaddr *)&b, sizeof b);
        if (mono_s() - atomic_load(&lebenszeichen) > 30) atomic_store(&sterben, 1);
        if (atomic_load(&sterben) && ++sterbe_takte > 8) break;
    }
    atomic_store(&laeuft, 0);
    jack_deactivate(jc);
    jack_client_close(jc);
    pthread_join(th, NULL);
    pthread_join(tth, NULL);
    close(fd); if (afd >= 0) close(afd);
    unlink(sock);
    return 0;
}
#else
int main(int argc, char **argv) {
    if (argc >= 5 && !strcmp(argv[1], "--probe")) { grundstellung(); return probe(argv[2], argv[3], strtof(argv[4], NULL)); }
    fprintf(stderr, "Diese Fassung kann nur --probe (ohne JACK gebaut)\n");
    return 1;
}
#endif
