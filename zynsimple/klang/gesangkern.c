/*
 * ZynSimple – Gesangskern
 *
 * Ein kleines JACK-Programm neben dem Klangkern: ein Mikrofon rein, die bearbeitete Stimme (stereo) raus. Beide laufen als
 * eigene Programme gleichzeitig – JACK rechnet sie auf verschiedenen Kernen, ein Fehler im einen berührt den anderen nicht.
 *
 * Weg:  Mikro → Verstärkung → Low-Cut → Rausch-Tor → Kompressor → Enhance ─┬─ Tonhöhe erkennen (YIN, alle 5 ms)
 *       ├─ Hauptstimme: Autotune · höher/tiefer (Tonleiter-Schritte) · Formant · Talk Box/Vocoder/Whistle/Robot/Deep/Child
 *       ├─ Zusatzstimmen: Harmonie 1+2 · Octave tief/hoch · Unison links/rechts
 *       └─ Farbe: Distortion · Telephone · Beat Box · Chorus → Echo → Hall → Begrenzer
 *
 * Tonhöhe verschieben (nach Lent): ein bis zwei Schwingungen lange Stücke der Stimme werden im neuen Abstand
 * aneinandergesetzt. Die Stücke selbst bleiben, wie sie sind – darum klingt eine höhere Stimme nicht nach Micky Maus.
 * Verzögerung: 1–2 Schwingungen. Ohne Tonhöhen-Effekt geht die Stimme ohne zusätzliche Verzögerung durch.
 *
 * Grundsätze (Auftritt) wie im Klangkern: im Ton-Faden kein Dateizugriff, kein Speicher anfordern, keine Sperre. Kommt 30 s
 * lang kein Lebenszeichen von der Oberfläche, blendet er aus und beendet sich.
 *
 * Bauen:  gcc -O2 -o gesangkern gesangkern.c -ljack -lm -lpthread
 * Probe ohne JACK (Tests):  gcc -O2 -DOHNE_JACK -o gesangkern-probe gesangkern.c -lm
 *                           gesangkern-probe --probe befehle.txt ein.wav aus.wav [blockgröße]
 *
 * Befehle (ein Datagramm = ein Befehl):
 *   P nr wert      Einstellung nr (Reihenfolge W_… unten = gesang.py KERN_WERTE)
 *   R grund maske  Tonleiter: Grundton (0–11) und 12 Bit relativ zum Grundton (0 = alle Halbtöne)
 *   K kanal        MIDI-Kanal der Handpan (-1 = alle)   N note vel / O note   Handpan-Ton (Probe)   T byte  Clock (Probe)
 *   I bpm          getippter Takt (0 = keiner; eine MIDI-Clock hat Vorrang)
 *   H Lebenszeichen   X Panik (Hall, Echo, Stimmen still)   Q beenden
 * Antwort alle 0,1 s:  STAT last einDb torAuf redDb stimmhaft noteIst noteZiel spitze handpanToene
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

#define PI_F 3.14159265358979f
#define TAB 4096

/* Einstellungen – Reihenfolge = gesang.py KERN_WERTE */
enum {
    W_AN, W_GAIN, W_LOWCUT, W_TOR, W_COMP, W_ENHANCE, W_LAUT,
    W_TUNE, W_TUNE_MS, W_CHROM, W_SCHRITTE, W_FORMANT,
    W_ART, W_ART_ST,
    W_H1, W_H1_SCHRITT, W_H2, W_H2_SCHRITT,
    W_OKT, W_OKT_BAL, W_UNISON,
    W_DIST, W_TEL, W_BEAT, W_CHOR,
    W_ECHO, W_ECHO_ZEIT, W_ECHO_RUECK, W_ECHO_TEIL,
    W_HALL, W_HALL_GR, W_TRAEGER,
    W_ANZAHL
};
enum { A_KEINE, A_TALK, A_VOCODER, A_WHISTLE, A_ROBOT, A_DEEP, A_CHILD };
#define FEST 99                    /* Harmonie-Schritt „fest“: immer der Grundton */

static const float GRUND[W_ANZAHL] = {1, 0, 90, 0.3f, 0.4f, 0, 1,  0, 40, 0, 0, 0,  0, 1,  0, 2, 0, -2,  0, 0.5f, 0,
                                      0, 0, 0, 0,  0, 0.35f, 0.35f, 0,  0, 0.5f, 0};
static float wert[W_ANZAHL];       /* Ziel, vom Befehl gesetzt */

static float SR = 48000.f;
static float sinus_tab[TAB + 1];
static double jetzt_s = 0.0;
static atomic_int sterben;
static float sterbe_pegel = 1.f;

static inline float klemme(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }
static inline float sinus(float ph) {
    ph -= floorf(ph);
    float x = ph * TAB; int i = (int)x;
    return sinus_tab[i] + (sinus_tab[i + 1] - sinus_tab[i]) * (x - i);
}
static inline float mtof(float n) { return 440.f * exp2f((n - 69.f) / 12.f); }
static inline float db(float d) { return powf(10.f, d / 20.f); }
static uint32_t rnd = 0x9E3779B9u;
static inline float rausch(void) { rnd ^= rnd << 13; rnd ^= rnd >> 17; rnd ^= rnd << 5; return (rnd & 0xFFFFFF) / 8388608.f - 1.f; }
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

/* Filter (TPT-SVF): ein Zustand, drei Ausgänge */
typedef struct { float a1, a2, a3, k, s1, s2; } Svf;
static void svf_stellen(Svf *f, float hz, float q) {
    float g = tanf(PI_F * klemme(hz, 10.f, SR * 0.45f) / SR);
    f->k = 1.f / q; f->a1 = 1.f / (1.f + g * (g + f->k)); f->a2 = g * f->a1; f->a3 = g * f->a2;
}
static inline void svf(Svf *f, float x, float *tief, float *band, float *hoch) {
    float v3 = x - f->s2, v1 = f->a1 * f->s1 + f->a2 * v3, v2 = f->s2 + f->a2 * f->s1 + f->a3 * v3;
    f->s1 = 2.f * v1 - f->s1 + 1e-20f; f->s2 = 2.f * v2 - f->s2 + 1e-20f;
    *tief = v2; *band = v1 * f->k; *hoch = x - f->k * v1 - v2;
}

/* ===== Tonleiter ================================================================================================== */
static int grundton = 2, maske = 0xFFF;
static inline int in_leiter(int n) { return (maske >> ((((n - grundton) % 12) + 12) % 12)) & 1; }
static int naechster(float n, int chrom) {                    /* nächster Ton der Leiter (chrom: Halbton) */
    int m = (int)floorf(n + 0.5f);
    if (chrom) return m;
    int best = m; float bd = 99.f;
    for (int k = m - 7; k <= m + 7; k++) if (in_leiter(k) && fabsf(k - n) < bd) { bd = fabsf(k - n); best = k; }
    return best;
}
static int schritt(int n, int k) {                            /* k Leiterstufen weiter (n liegt in der Leiter) */
    int d = k > 0 ? 1 : -1;
    for (int i = 0; i < abs(k); i++) { int s = 0; do { n += d; s++; } while (!in_leiter(n) && s < 13); }
    return n;
}
static int fester_ton(float n) {                              /* Grundton in der Lage der Stimme */
    int g = grundton + 12 * (int)roundf((n - grundton) / 12.f);
    return g;
}
/* Harmonie-Ton zum gesungenen Leiterton: in Leiterstufen. Bei Leitern mit weniger als 7 Tönen (Handpan-Töne, Pentatonik)
   sind die Stufen größer – dann zählt, wie weit der Ton in einer 7-stufigen Leiter wäre, und der nächste passende klingt. */
static int harmonie_ton(int t, int k) {
    int n7 = 0; for (int i = 0; i < 12; i++) n7 += (maske >> i) & 1;
    if (n7 == 7) return schritt(t, k);
    static const float HT[8] = {0, 1.7f, 3.5f, 5.f, 7.f, 8.6f, 10.4f, 12.f};
    int a = abs(k) > 7 ? 7 : abs(k);
    if (a == 0) return t;
    int z = naechster(t + (k > 0 ? HT[a] : -HT[a]), 0);
    if (z == t) z = schritt(t, k > 0 ? 1 : -1);
    return z;
}

/* ===== Eingang: Low-Cut, Tor, Kompressor, Enhance ================================================================= */
static Svf f_low1, f_low2, f_enh, f_matsch;
static float tor_env, tor_g, tor_halt, komp_env, komp_g = 1.f, ein_spitze, gain_g = 1.f;
static int tor_auf;

/* ===== Aufzeichnung der Stimme (Ring) und Tonhöhe ================================================================= */
#define RING_N 16384
#define RING_M (RING_N - 1)
static float ring_x[RING_N];
static int64_t zeit = 0;                     /* absolute Position: ring_x[zeit & M] wird als Nächstes geschrieben */

#define DEZ_MAX 8
static int DEZ = 4;                          /* Herunterrechnen auf rund 12 kHz (48 kHz: 4, 96 kHz: 8) */
#define DRING 1024
#define YIN_W 220
#define YIN_MAX 190
#define YIN_MIN 10
static float dring[DRING]; static int dpos, dzaehl, dhop;
static Svf f_dez1, f_dez2;
static int stimmhaft; static float periode = 400.f, ist_note = 57.f, sicherheit;
static double still_seit = 0;

static void tonhoehe(void) {
    static float x[YIN_W + YIN_MAX + 2], d[YIN_MAX + 2];
    int n = YIN_W + YIN_MAX + 1;
    for (int i = 0; i < n; i++) x[i] = dring[(dpos - n + i) & (DRING - 1)];
    /* Differenz-Funktion; Fenster = die neuesten Werte */
    const float *a = x + YIN_MAX + 1;
    float energie = 0.f; for (int j = 0; j < YIN_W; j++) energie += a[j] * a[j];
    int vorher = stimmhaft;
    if (energie / YIN_W < 1e-6f || !tor_auf) { stimmhaft = 0; goto ende; }
    float summe = 0.f; d[0] = 1.f;
    for (int t = 1; t <= YIN_MAX; t++) {
        float s = 0.f; const float *b = a - t;
        for (int j = 0; j < YIN_W; j++) { float e = a[j] - b[j]; s += e * e; }
        summe += s; d[t] = summe > 0.f ? s * t / summe : 1.f;
    }
    int best = -1; float schwelle = vorher ? 0.22f : 0.14f;
    for (int t = YIN_MIN; t < YIN_MAX; t++)
        if (d[t] < schwelle) { while (t + 1 < YIN_MAX && d[t + 1] < d[t]) t++; best = t; break; }
    if (best < 0) {
        float m = 9.f; for (int t = YIN_MIN; t < YIN_MAX; t++) if (d[t] < m) { m = d[t]; best = t; }
        if (m > (vorher ? 0.38f : 0.2f)) { stimmhaft = 0; goto ende; }
    }
    sicherheit = 1.f - d[best];
    /* Feinsuche in voller Auflösung */
    int mitte = best * DEZ, v = mitte - DEZ - 1, nb = 2 * DEZ + 3; float q[2 * DEZ_MAX + 3]; int qi = 0;
    int W = (int)klemme(mitte * 2.f, 0.0146f * SR, 0.025f * SR);
    for (int i = 0; i < nb; i++) {
        float s = 0.f; int lag = v + i;
        for (int j = 1; j <= W; j++) { float e = ring_x[(zeit - j) & RING_M] - ring_x[(zeit - j - lag) & RING_M]; s += e * e; }
        q[i] = s; if (s < q[qi]) qi = i;
    }
    float p = (float)(v + qi);
    if (qi > 0 && qi < nb - 1) { float n2 = q[qi - 1] - 2.f * q[qi] + q[qi + 1]; if (n2 > 0.f) p += 0.5f * (q[qi - 1] - q[qi + 1]) / n2; }
    float hz = SR / p;
    if (hz < 60.f || hz > 1300.f) { stimmhaft = 0; goto ende; }
    float note = 69.f + 12.f * log2f(hz / 440.f);
    /* Ausreißer (Oktav-Sprung für einen Schritt) einmal abwarten */
    static int sprung = 0;
    if (vorher && fabsf(note - ist_note) > 5.f && sprung < 2) { sprung++; return; }
    sprung = 0;
    stimmhaft = 1; periode = p; ist_note = note;
ende:
    if (!stimmhaft && vorher) still_seit = jetzt_s;
}

/* Marken: eine je Schwingung, darauf sitzen die Stücke */
#define MARKEN 64
static double marke[MARKEN]; static float marke_p[MARKEN]; static uint8_t marke_v[MARKEN]; static int marke_i;
#define P_STUMM 240.f                        /* stimmlos: feste Stücke von 5 ms (bei 48 kHz) */
static void marken_setzen(void) {
    for (int schutz = 0; schutz < 8; schutz++) {
        float p = stimmhaft ? periode : P_STUMM * SR / 48000.f;
        double m = marke[marke_i] + p;
        if (m > (double)zeit - 2.0) return;
        if (m < (double)zeit - 4.0 * p - 64.0) m = (double)zeit - 2.0 - p;       /* abgehängt (nach Pause): neu aufsetzen */
        if (stimmhaft) {                     /* sanft zur lautesten Stelle der Schwingung ziehen (höchstens 0,4 % je Schritt) */
            int h = (int)(p * 0.5f), bi = 0; float bw = -1.f;
            int64_t c = (int64_t)marke[marke_i];
            for (int k = -h; k <= h; k += 2) {
                if (c + k >= zeit) break;
                float a = fabsf(ring_x[(c + k) & RING_M]); if (a > bw) { bw = a; bi = k; }
            }
            m += klemme(bi * 0.05f, -0.004f * p, 0.004f * p);
        }
        marke_i = (marke_i + 1) % MARKEN;
        marke[marke_i] = m; marke_p[marke_i] = p; marke_v[marke_i] = (uint8_t)stimmhaft;
    }
}

/* ===== Verschobene Stimmen ======================================================================================== */
#define KOERNER 10
typedef struct { double start; float lese0, laenge, rate, g; int64_t basis; int an; } Korn;
typedef struct {
    Korn k[KOERNER]; double naechste;
    float note, note_ziel, formant;          /* Ziel-Tonhöhe (MIDI), gleitet; formant = Lesetempo */
    float pegel, pegel_ziel, stumm_anteil;   /* stumm_anteil: wie laut Zischlaute mitkommen */
    int laeuft;
} Schieber;
enum { S_HAUPT, S_H1, S_H2, S_OT, S_OH, S_U1, S_U2, S_ANZ };
static Schieber sch[S_ANZ];

static inline float lesen(int64_t i, float f) {               /* Hermite, 4 Punkte */
    float a = ring_x[(i - 1) & RING_M], b = ring_x[i & RING_M], c = ring_x[(i + 1) & RING_M], d = ring_x[(i + 2) & RING_M];
    float c1 = 0.5f * (c - a), c2 = a - 2.5f * b + 2.f * c - 0.5f * d, c3 = 0.5f * (d - a) + 1.5f * (b - c);
    return ((c3 * f + c2) * f + c1) * f + b;
}

static float schieber_rechnen(Schieber *s) {
    if (!s->laeuft) return 0.f;
    while (s->naechste <= (double)zeit) {
        /* jüngste Marke, deren Stück bis zum Ende rechtzeitig da ist */
        float f = s->formant; int mi = marke_i; int gefunden = -1;
        for (int n = 0; n < 12; n++) {
            float p = marke_p[mi]; double c = marke[mi];
            if (c + p + 3.0 <= s->naechste + 2.0 * p / f && c - p + 3.0 <= s->naechste) { gefunden = mi; break; }
            mi = (mi + MARKEN - 1) % MARKEN;
        }
        if (gefunden < 0) { s->naechste += 64.0; continue; }
        float p = marke_p[gefunden];
        float po = marke_v[gefunden] ? SR / mtof(s->note) : p;
        po = klemme(po, 24.f, 2400.f);
        int frei = -1; for (int i = 0; i < KOERNER; i++) if (!s->k[i].an) { frei = i; break; }
        if (frei >= 0) {
            Korn *k = &s->k[frei];
            double von = marke[gefunden] - p;
            k->start = s->naechste; k->basis = (int64_t)floor(von); k->lese0 = (float)(von - floor(von));
            k->laenge = 2.f * p / f; k->rate = f; k->an = 1;
            k->g = sqrtf(klemme(f * po / p, 0.1f, 4.f)) * (marke_v[gefunden] ? 1.f : s->stumm_anteil);
        }
        s->naechste += po;
    }
    float y = 0.f;
    for (int i = 0; i < KOERNER; i++) {
        Korn *k = &s->k[i]; if (!k->an) continue;
        float t = (float)((double)zeit - k->start);
        if (t < 0.f) continue;
        if (t >= k->laenge) { k->an = 0; continue; }
        float l = k->lese0 + t * k->rate; int li = (int)l;
        y += lesen(k->basis + li, l - li) * k->g * (0.5f - 0.5f * sinus(t / k->laenge + 0.25f));
    }
    return y;
}

/* ===== Vocoder / Talk Box ========================================================================================= */
#define BAENDER 22
static Svf v_ana[BAENDER][2], v_syn[BAENDER][2]; static float v_env[BAENDER], v_hz[BAENDER];
static Svf f_zisch;
#define TRAEGER_MAX 6
static float tr_ph[TRAEGER_MAX][2], tr_note[TRAEGER_MAX], tr_g[TRAEGER_MAX]; static int tr_ziel[TRAEGER_MAX];
/* Handpan-Töne (die letzten vier, verklingen nach 6 s) */
static int hp_note[4]; static double hp_zeit[4] = {-99, -99, -99, -99}; static int hp_i, hp_kanal = -1;
static void handpan_an(int n) {
    for (int i = 0; i < 4; i++) if (hp_note[i] == n && jetzt_s - hp_zeit[i] < 6.0) { hp_zeit[i] = jetzt_s; return; }
    hp_note[hp_i] = n; hp_zeit[hp_i] = jetzt_s; hp_i = (hp_i + 1) % 4;
}
static int handpan_toene(void) { int c = 0; for (int i = 0; i < 4; i++) c += jetzt_s - hp_zeit[i] < 6.0; return c; }

static float vocoder_band(float stimme, float traeger) {
    float y = 0.f, t, b, h;
    float an = 1.f - expf(-1.f / (0.004f * SR)), ab = 1.f - expf(-1.f / (0.022f * SR));
    static float ak = -1.f, abk; if (ak < 0.f) { ak = an; abk = ab; }
    for (int i = 0; i < BAENDER; i++) {
        svf(&v_ana[i][0], stimme, &t, &b, &h); svf(&v_ana[i][1], b, &t, &b, &h);
        float e = fabsf(b); v_env[i] += (e - v_env[i]) * (e > v_env[i] ? ak : abk);
        svf(&v_syn[i][0], traeger, &t, &b, &h); svf(&v_syn[i][1], b, &t, &b, &h);
        y += b * v_env[i];
    }
    return y;
}

/* ===== Farben, Echo, Hall ========================================================================================= */
static Svf f_dist[2], f_tel_h[2], f_tel_l[2], f_bb_l, f_bb_h;
static float bb_l1, bb_l2, bb_kick, bb_ph, bb_hz, bb_h1, bb_h2, bb_snap, bb_sperre;
#define CH_N 4096
static float ch_buf[2][CH_N]; static int ch_pos; static float ch_lfo;
static float u_buf[2][CH_N];

#define HL 8
static float *hall_buf[HL]; static int hall_len[HL], hall_pos[HL], hall_akt[HL]; static float hall_lp[HL], hall_g[HL];
static float *vorhall; static int vorhall_len, vorhall_pos;
static float *echo_buf[2]; static int echo_len, echo_pos; static float echo_lp[2], echo_z = 0.35f, echo_hp[2];
static const int HBASIS[HL] = {1557, 1617, 1491, 1422, 1277, 1356, 1188, 1116};
static void hall_stellen(void) {
    float gr = klemme(wert[W_HALL_GR], 0.f, 1.f), f = 0.5f + 1.1f * gr, t60 = 0.7f + 5.5f * gr * gr;
    for (int i = 0; i < HL; i++) {
        int n = (int)(HBASIS[i] * SR / 44100.f * f);
        if (n > hall_len[i] - 2) n = hall_len[i] - 2;
        hall_akt[i] = n < 16 ? 16 : n; hall_g[i] = powf(10.f, -3.f * hall_akt[i] / (t60 * SR));
    }
}

/* Takt (MIDI-Clock, 24 Ticks je Viertel) für das Echo */
static double takt_letzt = -1e9, tick_dauer = 0.5 / 24.0; static float tipp_bpm = 0.f;
static void takt(int b) {
    if (b != 0xF8) return;
    double d = jetzt_s - takt_letzt; if (d > 0.004 && d < 0.2) tick_dauer += (d - tick_dauer) * 0.08;
    takt_letzt = jetzt_s;
}
static float echo_soll(void) {
    float teil = wert[W_ECHO_TEIL];
    if (teil > 0.f && jetzt_s - takt_letzt < 0.5) return klemme((float)tick_dauer * teil, 0.05f, 2.f);
    if (teil > 0.f && tipp_bpm > 20.f) return klemme(60.f / tipp_bpm / 24.f * teil, 0.05f, 2.f);
    return klemme(wert[W_ECHO_ZEIT], 0.05f, 2.f);
}

/* ===== Aufbau, Befehle ============================================================================================ */
static void panik(void) {
    for (int i = 0; i < HL; i++) { memset(hall_buf[i], 0, sizeof(float) * (size_t)hall_len[i]); hall_lp[i] = 0.f; }
    memset(vorhall, 0, sizeof(float) * (size_t)vorhall_len);
    for (int c = 0; c < 2; c++) { memset(echo_buf[c], 0, sizeof(float) * (size_t)echo_len); echo_lp[c] = echo_hp[c] = 0.f;
        memset(ch_buf[c], 0, sizeof ch_buf[c]); memset(u_buf[c], 0, sizeof u_buf[c]); }
    bb_kick = bb_snap = 0.f;
    for (int i = 0; i < 4; i++) hp_zeit[i] = -99.0;
}
static void filter_stellen(void) {
    svf_stellen(&f_low1, klemme(wert[W_LOWCUT], 20.f, 400.f), 0.5412f);
    svf_stellen(&f_low2, klemme(wert[W_LOWCUT], 20.f, 400.f), 1.3066f);
    for (int c = 0; c < 2; c++) {
        svf_stellen(&f_tel_h[c], 300.f + 350.f * wert[W_TEL], 0.9f);
        svf_stellen(&f_tel_l[c], 3800.f - 1500.f * wert[W_TEL], 0.9f);
        svf_stellen(&f_dist[c], 6500.f - 2500.f * wert[W_DIST], 0.7f);
    }
}
static void grundstellung(void) {
    DEZ = (int)klemme(roundf(SR / 12000.f), 1.f, DEZ_MAX);
    for (int i = 0; i <= TAB; i++) sinus_tab[i] = sinf(2.f * PI_F * i / TAB);
    memcpy(wert, GRUND, sizeof wert);
    for (int i = 0; i < HL; i++) { hall_len[i] = (int)(HBASIS[i] * SR / 44100.f * 1.65f) + 8; hall_buf[i] = calloc((size_t)hall_len[i], sizeof(float)); }
    vorhall_len = (int)(0.025f * SR) + 1; vorhall = calloc((size_t)vorhall_len, sizeof(float));
    echo_len = (int)(2.1f * SR); for (int c = 0; c < 2; c++) echo_buf[c] = calloc((size_t)echo_len, sizeof(float));
    svf_stellen(&f_dez1, 2600.f, 0.5412f); svf_stellen(&f_dez2, 2600.f, 1.3066f);
    svf_stellen(&f_enh, 3800.f, 0.7f); svf_stellen(&f_matsch, 300.f, 0.8f); svf_stellen(&f_zisch, 4000.f, 0.7f);
    svf_stellen(&f_bb_l, 140.f, 0.7f); svf_stellen(&f_bb_h, 5000.f, 0.7f);
    for (int i = 0; i < BAENDER; i++) {
        v_hz[i] = 110.f * powf(8200.f / 110.f, (float)i / (BAENDER - 1));
        for (int k = 0; k < 2; k++) { svf_stellen(&v_ana[i][k], v_hz[i], 3.6f); svf_stellen(&v_syn[i][k], v_hz[i], 3.6f); }
    }
    for (int i = 0; i < S_ANZ; i++) { sch[i].note = 57.f; sch[i].formant = 1.f; sch[i].stumm_anteil = i == S_HAUPT ? 1.f : 0.35f; }
    filter_stellen(); hall_stellen();
}

static void befehl(const char *z) {
    float w[3] = {0, 0, 0}; int nw = 0; const char *q = z + 1; char *e;
    while (nw < 3) { float x = strtof(q, &e); if (e == q) break; if (!isfinite(x)) x = 0.f; w[nw++] = x; q = e; }
    switch (z[0]) {
    case 'P': {
        int i = (int)w[0]; if (nw < 2 || i < 0 || i >= W_ANZAHL) return;
        wert[i] = w[1];
        if (i == W_LOWCUT || i == W_TEL || i == W_DIST) filter_stellen();
        if (i == W_HALL_GR) hall_stellen();
        break; }
    case 'R': if (nw >= 2) { grundton = (((int)w[0] % 12) + 12) % 12; maske = (int)w[1] & 0xFFF; if (!maske) maske = 0xFFF; } break;
    case 'K': if (nw >= 1) hp_kanal = (int)w[0]; break;
    case 'N': if (nw >= 2 && w[1] > 0.f) handpan_an((int)w[0]); break;
    case 'T': if (nw >= 1) takt((int)w[0]); break;
    case 'I': if (nw >= 1) tipp_bpm = w[0]; break;
    case 'X': panik(); break;
    default: break;
    }
}

/* ===== Steuerung: alle 64 Samples (1,3 ms) – was soll jede Stimme singen? ========================================= */
#define TEIL 64
static int leiter_ton = 57, tune_ton = 57, war_still = 1; static float korrektur, ziel_note = 57.f, voll_note = 57.f;
static float haupt_mix, art_mix, g_h1, g_h2, g_ot, g_oh, g_u, g_dist, g_tel, g_bb, g_ch, g_echo, g_hall, g_laut, g_an, g_enh;
static float robot_note = 45.f; static int art_jetzt;
static float pan_l[S_ANZ] = {1, .95f, .35f, .85f, .85f, 1.f, .15f}, pan_r[S_ANZ] = {1, .35f, .95f, .85f, .85f, .15f, 1.f};

static inline void gleite(float *x, float z, float ms) { *x += (z - *x) * (1.f - expf(-(float)TEIL / (ms * 0.001f * SR))); if (fabsf(*x - z) < 1e-5f) *x = z; }

static void schalten(Schieber *s, int an) {
    if (an && !s->laeuft) { memset(s->k, 0, sizeof s->k); s->naechste = (double)zeit; s->note = s->note_ziel; s->laeuft = 1; }
    else if (!an && s->laeuft && s->pegel < 0.0005f) s->laeuft = 0;
}

static void steuern(void) {
    float n = ist_note, tune = klemme(wert[W_TUNE], 0.f, 1.f);
    int chrom = wert[W_CHROM] > 0.5f, art = (int)wert[W_ART];
    float st = klemme(wert[W_ART_ST], 0.f, 1.f);
    int neu_da = 0;
    if (stimmhaft) {
        int frisch = neu_da = war_still && jetzt_s - still_seit > 0.06;
        war_still = 0;
        /* Zielton mit etwas Haftung: erst wechseln, wenn der neue deutlich näher liegt */
        int l = naechster(n, 0), t = naechster(n, chrom);
        if (frisch || !in_leiter(leiter_ton) || fabsf(n - l) + 0.2f < fabsf(n - leiter_ton)) leiter_ton = l;
        if (frisch || (!chrom && !in_leiter(tune_ton)) || fabsf(n - t) + 0.2f < fabsf(n - tune_ton)) tune_ton = t;
        float soll = tune * (tune_ton - n);
        if (frisch) korrektur = soll;
        else { float ms = klemme(wert[W_TUNE_MS], 0.f, 600.f); if (ms < 2.f) korrektur = soll; else gleite(&korrektur, soll, ms); }
    } else war_still = 1;
    float gesungen = n + korrektur;                         /* nach Autotune */
    int ks = (int)roundf(wert[W_SCHRITTE]);
    /* Deep / Child: in Leiterstufen, damit es in der Tonart bleibt */
    float form = klemme(wert[W_FORMANT], -1.f, 1.f) * 6.f;  /* Halbtöne, um die der Stimmcharakter wandert */
    if (art == A_DEEP) { ks -= 2 + (int)roundf(3.f * st); form -= 1.5f + 3.5f * st; }
    if (art == A_CHILD) { ks += 3 + (int)roundf(4.f * st); form += 2.f + 4.f * st; }
    float versatz = ks ? (float)(harmonie_ton(leiter_ton, ks) - leiter_ton) : 0.f;
    if (abs(ks) > 7) versatz = ks > 0 ? 12.f + (harmonie_ton(leiter_ton, ks - 7) - leiter_ton) : -12.f + (harmonie_ton(leiter_ton, ks + 7) - leiter_ton);
    float haupt = gesungen + versatz;
    if (art == A_ROBOT) {                                   /* ein fester Ton: Grundton in der Lage der Stimme, plus Schritte */
        if ((int)robot_note % 12 != grundton || (neu_da && fabsf(n - robot_note) > 9.f)) robot_note = (float)fester_ton(klemme(n, 40.f, 64.f));
        haupt = (float)harmonie_ton((int)robot_note, (int)roundf(wert[W_SCHRITTE]));
    }
    ziel_note = haupt; voll_note = (float)tune_ton + versatz;      /* ganz gestimmt: für Talk Box */
    int schieben = tune > 0.001f || ks != 0 || fabsf(form) > 0.05f || art == A_ROBOT;
    Schieber *h = &sch[S_HAUPT];
    float ff = exp2f(form / 12.f);
    h->note_ziel = haupt; gleite(&h->formant, ff, 30.f);
    gleite(&haupt_mix, schieben ? 1.f : 0.f, 12.f); h->pegel = haupt_mix;
    /* Harmonien: auf dem Leiterton, mit der Hälfte der eigenen Schwankung (Vibrato lebt mit, Schiefes nicht) */
    float leben = klemme(gesungen - (float)leiter_ton, -0.6f, 0.6f) * 0.5f;
    int hs[2] = {(int)roundf(wert[W_H1_SCHRITT]), (int)roundf(wert[W_H2_SCHRITT])};
    for (int i = 0; i < 2; i++) {
        int basis = leiter_ton + (int)roundf(versatz);
        float z = hs[i] == FEST ? (float)fester_ton((float)basis) : (float)harmonie_ton(in_leiter(basis) ? basis : naechster((float)basis, 0), hs[i]) + leben;
        sch[S_H1 + i].note_ziel = z; sch[S_H1 + i].formant = 1.f + 0.5f * (ff - 1.f);
    }
    sch[S_OT].note_ziel = haupt - 12.f; sch[S_OH].note_ziel = haupt + 12.f; sch[S_OT].formant = 0.94f * ff; sch[S_OH].formant = 1.05f * ff;
    float un = wert[W_UNISON], cent = 0.06f + 0.16f * un;
    sch[S_U1].note_ziel = haupt + cent; sch[S_U2].note_ziel = haupt - cent; sch[S_U1].formant = 1.02f * ff; sch[S_U2].formant = 0.98f * ff;
    gleite(&g_h1, klemme(wert[W_H1], 0.f, 1.2f), 25.f); gleite(&g_h2, klemme(wert[W_H2], 0.f, 1.2f), 25.f);
    float o = klemme(wert[W_OKT], 0.f, 1.2f), ob = klemme(wert[W_OKT_BAL], 0.f, 1.f);
    gleite(&g_ot, o * klemme(2.f - 2.f * ob, 0.f, 1.f), 25.f); gleite(&g_oh, o * 0.8f * klemme(2.f * ob, 0.f, 1.f), 25.f);
    gleite(&g_u, un > 0.f ? 0.45f + 0.35f * un : 0.f, 25.f);
    float p[S_ANZ] = {haupt_mix, g_h1, g_h2, g_ot, g_oh, g_u, g_u};
    int soll_an[S_ANZ] = {schieben, wert[W_H1] > 0.f, wert[W_H2] > 0.f, o > 0.f && ob < 0.999f, o > 0.f && ob > 0.001f, un > 0.f, un > 0.f};
    for (int i = 0; i < S_ANZ; i++) {
        Schieber *s = &sch[i];
        s->pegel_ziel = p[i]; s->pegel = p[i];
        s->formant = klemme(s->formant, 0.5f, 2.f);
        schalten(s, soll_an[i]);
        if (war_still || fabsf(s->note - s->note_ziel) > 14.f) s->note = s->note_ziel;
        else gleite(&s->note, s->note_ziel, i == S_HAUPT && wert[W_TUNE_MS] < 2.f ? 1.f : i == S_HAUPT ? 4.f : 14.f);
    }
    /* Stimm-Art mit eigenem Klangerzeuger (Talk Box, Vocoder, Whistle): weich ein- und ausblenden, dann erst wechseln */
    int eigen = art >= A_TALK && art <= A_WHISTLE ? art : 0;
    if (art_jetzt != eigen) { gleite(&art_mix, 0.f, 8.f); if (art_mix < 0.002f) art_jetzt = eigen; }
    else gleite(&art_mix, eigen ? st : 0.f, 15.f);
    /* Träger-Töne */
    int tz[TRAEGER_MAX] = {0}; float tg[TRAEGER_MAX] = {0};
    if (art_jetzt == A_VOCODER) {
        int c = 0, b = leiter_ton + (int)roundf(versatz);
        if (wert[W_TRAEGER] > 0.5f && handpan_toene() > 0) {
            for (int i = 0; i < 4; i++) if (jetzt_s - hp_zeit[i] < 6.0) { int m = hp_note[i]; while (m > 72) m -= 12; while (m < 48) m += 12; tz[c] = m; tg[c++] = 1.f; }
            tz[c] = tz[0] - 12; tg[c++] = 0.7f;
        } else {
            while (b > 67) b -= 12;
            while (b < 48) b += 12;
            if (!in_leiter(b)) b = naechster((float)b, 0);
            tz[0] = b; tz[1] = harmonie_ton(b, 2); tz[2] = harmonie_ton(b, 4); tz[3] = b - 12;
            tg[0] = tg[1] = tg[2] = 1.f; tg[3] = 0.8f;
        }
    }
    for (int i = 0; i < TRAEGER_MAX; i++) {
        if (tg[i] > 0.f && tz[i] != tr_ziel[i]) { gleite(&tr_g[i], 0.f, 5.f); if (tr_g[i] < 0.03f) tr_ziel[i] = tz[i]; }
        else gleite(&tr_g[i], tg[i], 12.f);
        tr_note[i] = (float)tr_ziel[i];
    }
    gleite(&g_dist, wert[W_DIST], 20.f); gleite(&g_tel, wert[W_TEL] > 0.f ? 1.f : 0.f, 20.f); gleite(&g_bb, wert[W_BEAT], 20.f);
    gleite(&g_ch, wert[W_CHOR], 20.f); gleite(&g_echo, klemme(wert[W_ECHO], 0.f, 1.f), 30.f); gleite(&g_hall, klemme(wert[W_HALL], 0.f, 1.f), 30.f);
    gleite(&g_laut, klemme(wert[W_LAUT], 0.f, 1.5f), 20.f); gleite(&g_an, wert[W_AN] > 0.5f ? 1.f : 0.f, 25.f); gleite(&g_enh, wert[W_ENHANCE], 20.f);
    gleite(&gain_g, db(klemme(wert[W_GAIN], -24.f, 40.f)), 20.f);
    float ez = echo_soll(); if (fabsf(ez - echo_z) > 0.4f) echo_z = ez; else gleite(&echo_z, ez, 120.f);
}

/* ===== Ein Block ================================================================================================== */
static float spitze_aus, last_mittel; static int teil_zaehl;
static float v_ein, v_aus, art_huell, whistle_ph, whistle_note = 81.f, talk_ph, talk_ph2, talk_note = 57.f, zisch_env, stumm_env;

static inline float begrenzen(float x) {                      /* bis 0,7 unverändert, darüber weich bis 1 */
    float a = fabsf(x); if (a <= 0.7f) return x;
    float y = 0.7f + 0.3f * tanhf((a - 0.7f) / 0.3f); return x < 0 ? -y : y;
}

static void block(int n, const float *ein, float *outl, float *outr, double *dauer) {
    struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
    const float tor_db = -62.f + 30.f * klemme(wert[W_TOR], 0.f, 1.f);
    const float tor_hoch = wert[W_TOR] > 0.001f ? db(tor_db) : 0.f, tor_runter = tor_hoch * 0.5f;
    const float comp = klemme(wert[W_COMP], 0.f, 1.f), c_db = -14.f - 20.f * comp, c_r = 1.f - 1.f / (1.f + 5.f * comp), makeup = db(-c_db * c_r * 0.45f);
    const float k1 = 1.f - expf(-1.f / (0.002f * SR)), k2 = expf(-1.f / (0.09f * SR)), k_auf = 1.f - expf(-1.f / (0.003f * SR)), k_zu = 1.f - expf(-1.f / (0.07f * SR));
    const float ka = 1.f - expf(-1.f / (0.005f * SR)), kr = 1.f - expf(-1.f / (0.12f * SR));
    const float bb_fk = expf(-1.f / (0.0008f * SR)), bb_sk = expf(-1.f / (0.04f * SR)), bb_kk = expf(-1.f / (0.11f * SR)), bb_snk = expf(-1.f / (0.035f * SR));
    const float kh = 1.f - expf(-1.f / (0.006f * SR));
    for (int j = 0; j < n; j++) {
        if (teil_zaehl-- <= 0) { teil_zaehl = TEIL - 1; marken_setzen(); steuern(); }
        float x = ein ? ein[j] : 0.f; if (!isfinite(x)) x = 0.f;
        x *= gain_g;
        float t, b, h;
        if (wert[W_LOWCUT] > 21.f) { svf(&f_low1, x, &t, &b, &h); svf(&f_low2, h, &t, &b, &h); x = h; }
        float ax = fabsf(x); if (ax > ein_spitze) ein_spitze = ax;
        /* Rausch-Tor: öffnet schnell, hält 0,15 s, schließt weich */
        tor_env = ax > tor_env ? tor_env + (ax - tor_env) * k1 : tor_env * k2;
        if (tor_env > tor_hoch || tor_hoch == 0.f) { tor_auf = 1; tor_halt = 0.15f * SR; }
        else if (tor_env < tor_runter) { if (tor_halt > 0) tor_halt -= 1.f; else tor_auf = 0; }
        tor_g += ((tor_auf ? 1.f : 0.f) - tor_g) * (tor_auf ? k_auf : k_zu);
        x *= tor_g;
        /* Kompressor */
        if (comp > 0.f) {
            float e = fabsf(x); komp_env += (e - komp_env) * (e > komp_env ? ka : kr);
            if ((j & 15) == 0) { float ueber = 20.f * log10f(komp_env + 1e-6f) - c_db; komp_g = ueber > 0.f ? db(-ueber * c_r) : 1.f; }
            x *= komp_g * makeup;
        }
        if (g_enh > 0.f) {                                    /* Enhance: weniger Dröhnen, mehr Glanz (Obertöne dazu) */
            svf(&f_matsch, x, &t, &b, &h); x -= 0.25f * g_enh * b;
            svf(&f_enh, x, &t, &b, &h); x += g_enh * (0.45f * h + 0.35f * tanhf(4.f * h) * 0.25f);
        }
        ring_x[zeit & RING_M] = x;
        /* Tonhöhe: heruntergerechnet auf 12 kHz */
        svf(&f_dez1, x, &t, &b, &h); svf(&f_dez2, t, &t, &b, &h);
        if (++dzaehl >= DEZ) { dzaehl = 0; dring[dpos] = t; dpos = (dpos + 1) & (DRING - 1);
            if (++dhop >= 64) { dhop = 0; zeit++; tonhoehe(); zeit--; } }
        stumm_env += ((stimmhaft ? 0.f : 1.f) - stumm_env) * kh;
        /* ---- Hauptstimme */
        zeit++;
        float haupt = x * (1.f - haupt_mix);
        if (sch[S_HAUPT].laeuft) haupt += schieber_rechnen(&sch[S_HAUPT]) * haupt_mix;
        float huell = fabsf(x); art_huell += (huell - art_huell) * (huell > art_huell ? k1 : kh);
        if (art_jetzt && art_mix > 0.0005f) {
            float y = 0.f;
            svf(&f_zisch, x, &t, &b, &h); zisch_env += (fabsf(h) - zisch_env) * kh;
            if (art_jetzt == A_WHISTLE) {
                float z = sch[S_HAUPT].note_ziel; while (z < 79.f) z += 12.f; while (z > 98.f) z -= 12.f;
                whistle_note += (z - whistle_note) * 0.0012f;
                whistle_ph += mtof(whistle_note + 0.12f * sinus((float)(jetzt_s * 5.3))) / SR; if (whistle_ph >= 1.f) whistle_ph -= 1.f;
                y = sinus(whistle_ph) * art_huell * 1.1f * (1.f - stumm_env) + h * 0.12f;
            } else if (art_jetzt == A_TALK) {
                talk_note += (voll_note - talk_note) * 0.0022f;
                float f1 = mtof(talk_note) / SR;
                float tr = saege(&talk_ph, f1) + 0.6f * saege(&talk_ph2, f1 * 1.004f);
                y = vocoder_band(x, tanhf(tr * 1.6f)) * 7.f + h * 0.25f;
            } else {
                float tr = 0.f;
                for (int i = 0; i < TRAEGER_MAX; i++) if (tr_g[i] > 0.001f) {
                    float f1 = mtof(tr_note[i]) / SR;
                    tr += tr_g[i] * (saege(&tr_ph[i][0], f1 * 1.003f) + saege(&tr_ph[i][1], f1 * 0.997f));
                }
                y = vocoder_band(x, tr * 0.4f + rausch() * (0.04f + 0.5f * stumm_env)) * 7.f + h * 0.2f;
            }
            if (art_jetzt != A_WHISTLE) {                     /* so laut wie die Stimme selbst – egal welche Tonhöhe */
                v_ein += (x * x - v_ein) * 0.0006f; v_aus += (y * y - v_aus) * 0.0006f;
                y *= klemme(sqrtf((v_ein + 1e-9f) / (v_aus + 1e-8f)), 0.2f, 3.f);
            }
            haupt = haupt * (1.f - art_mix) + y * art_mix;
        }
        float l = haupt, r = haupt;
        for (int i = S_H1; i <= S_OH; i++) if (sch[i].laeuft) { float y = schieber_rechnen(&sch[i]) * sch[i].pegel; l += y * pan_l[i]; r += y * pan_r[i]; }
        if (sch[S_U1].laeuft) {                               /* Unison: zwei leicht verstimmte, versetzte Sänger links/rechts */
            u_buf[0][ch_pos] = schieber_rechnen(&sch[S_U1]) * g_u; u_buf[1][ch_pos] = schieber_rechnen(&sch[S_U2]) * g_u;
            float a = u_buf[0][(ch_pos - (int)(0.011f * SR)) & (CH_N - 1)], c = u_buf[1][(ch_pos - (int)(0.019f * SR)) & (CH_N - 1)];
            l += a * pan_l[S_U1] + c * pan_l[S_U2]; r += a * pan_r[S_U1] + c * pan_r[S_U2];
        }
        /* ---- Farben */
        if (g_dist > 0.001f) {
            float v = 1.f + 24.f * g_dist * g_dist + 5.f * g_dist, a = 1.f / (0.55f + 0.45f * sqrtf(v)), m = klemme(g_dist * 4.f, 0.f, 1.f);
            float yl = tanhf(l * v) * a, yr = tanhf(r * v) * a;
            svf(&f_dist[0], yl, &yl, &b, &h); svf(&f_dist[1], yr, &yr, &b, &h);
            l += (yl - l) * m; r += (yr - r) * m;
        }
        if (g_tel > 0.001f) {
            float yl, yr; svf(&f_tel_h[0], l, &t, &b, &yl); svf(&f_tel_h[1], r, &t, &b, &yr);
            svf(&f_tel_l[0], yl, &yl, &b, &h); svf(&f_tel_l[1], yr, &yr, &b, &h);
            yl = tanhf(yl * 3.f) * 0.6f; yr = tanhf(yr * 3.f) * 0.6f;
            l += (yl - l) * g_tel; r += (yr - r) * g_tel;
        }
        if (g_bb > 0.001f) {                                  /* Beat Box: tiefe Stöße → Kick, helle Stöße → Snare/Hat */
            float tl, hh; svf(&f_bb_l, x, &tl, &b, &h); svf(&f_bb_h, x, &t, &b, &hh);
            tl = fabsf(tl); hh = fabsf(hh);
            bb_l1 = tl > bb_l1 ? tl : bb_l1 * bb_fk; bb_h1 = hh > bb_h1 ? hh : bb_h1 * bb_fk;
            if (bb_sperre > 0) bb_sperre -= 1.f;
            else if (bb_l1 > 0.05f && bb_l1 > 2.5f * bb_l2) { bb_kick = klemme(bb_l1 * 2.2f, 0.f, 1.f); bb_hz = 150.f; bb_ph = 0.f; bb_sperre = 0.09f * SR; }
            else if (bb_h1 > 0.03f && bb_h1 > 2.5f * bb_h2) { bb_snap = klemme(bb_h1 * 2.5f, 0.f, 1.f); bb_sperre = 0.06f * SR; }
            bb_l2 = bb_l1 + (bb_l2 - bb_l1) * bb_sk; bb_h2 = bb_h1 + (bb_h2 - bb_h1) * bb_sk;
            bb_hz += (48.f - bb_hz) * 0.0011f; bb_ph += bb_hz / SR; if (bb_ph >= 1.f) bb_ph -= 1.f;
            float y = (sinus(bb_ph) * bb_kick * 0.9f + rausch() * bb_snap * 0.35f) * g_bb;
            bb_kick *= bb_kk; bb_snap *= bb_snk; l += y; r += y;
        }
        ch_buf[0][ch_pos] = l; ch_buf[1][ch_pos] = r;
        if (g_ch > 0.001f) {
            ch_lfo += 0.55f / SR; if (ch_lfo >= 1.f) ch_lfo -= 1.f;
            float yl = 0.f, yr = 0.f;
            for (int k = 0; k < 2; k++) for (int c = 0; c < 2; c++) {
                float d = (0.013f + 0.007f * k + (0.0015f + 0.0022f * g_ch) * sinus(ch_lfo + 0.25f * k + 0.5f * c)) * SR; int di = (int)d; float df = d - di;
                float y = ch_buf[c][(ch_pos - di) & (CH_N - 1)] * (1.f - df) + ch_buf[c][(ch_pos - di - 1) & (CH_N - 1)] * df;
                if (c) yr += y; else yl += y;
            }
            l = l * (1.f - 0.25f * g_ch) + yl * 0.45f * g_ch; r = r * (1.f - 0.25f * g_ch) + yr * 0.45f * g_ch;
        }
        ch_pos = (ch_pos + 1) & (CH_N - 1);
        /* ---- an/aus VOR Echo und Hall: beim Ausschalten klingt der Raum natürlich aus */
        l *= g_an; r *= g_an;
        /* Echo (Ping-Pong), dunkler bei jeder Wiederholung */
        float ed = klemme(echo_z * SR, 64.f, echo_len - 3.f); int edi = (int)ed; float edf = ed - edi;
        int rp = echo_pos - edi; if (rp < 0) rp += echo_len;
        int rq = rp ? rp - 1 : echo_len - 1;
        float el = echo_buf[0][rp] * (1.f - edf) + echo_buf[0][rq] * edf, er = echo_buf[1][rp] * (1.f - edf) + echo_buf[1][rq] * edf;
        echo_lp[0] += (el - echo_lp[0]) * 0.42f; echo_lp[1] += (er - echo_lp[1]) * 0.42f;
        echo_hp[0] += (echo_lp[0] - echo_hp[0]) * 0.016f; echo_hp[1] += (echo_lp[1] - echo_hp[1]) * 0.016f;
        float rk = klemme(wert[W_ECHO_RUECK], 0.f, 0.85f);
        echo_buf[0][echo_pos] = (l + r) * 0.5f + (echo_lp[1] - echo_hp[1]) * rk + 1e-20f; echo_buf[1][echo_pos] = (echo_lp[0] - echo_hp[0]) * (rk > 0.3f ? rk : 0.3f) + 1e-20f;
        echo_pos = (echo_pos + 1) % echo_len;
        float eol = el * g_echo * 0.8f, eor = er * g_echo * 0.8f;
        /* Hall (FDN) */
        float vh = vorhall[vorhall_pos]; vorhall[vorhall_pos] = ((l + r) * 0.5f + 0.4f * (eol + eor)) * 0.4f + 1e-20f; vorhall_pos = (vorhall_pos + 1) % vorhall_len;
        float o[HL], hd[HL];
        for (int i = 0; i < HL; i++) { int p2 = hall_pos[i] - hall_akt[i]; if (p2 < 0) p2 += hall_len[i];
            hall_lp[i] += (hall_buf[i][p2] - hall_lp[i]) * 0.6f; hd[i] = o[i] = hall_lp[i] * hall_g[i]; }
        for (int s = 1; s < HL; s <<= 1) for (int i = 0; i < HL; i += 2 * s) for (int k = i; k < i + s; k++) { float a = hd[k], c = hd[k + s]; hd[k] = a + c; hd[k + s] = a - c; }
        for (int i = 0; i < HL; i++) { float zu = hd[i] * 0.35355339f + vh * ((i & 1) ? -1.f : 1.f); hall_buf[i][hall_pos[i]] = isfinite(zu) ? zu : 0.f; hall_pos[i] = (hall_pos[i] + 1) % hall_len[i]; }
        float wl = (o[0] + o[2] + o[4] + o[6]) * 0.5f, wr = (o[1] + o[3] + o[5] + o[7]) * 0.5f;
        l += eol + wl * g_hall * 1.3f; r += eor + wr * g_hall * 1.3f;
        if (atomic_load_explicit(&sterben, memory_order_relaxed)) sterbe_pegel *= 0.99985f;
        float g = g_laut * sterbe_pegel; l = begrenzen(l * g); r = begrenzen(r * g);
        if (!isfinite(l)) l = 0.f;
        if (!isfinite(r)) r = 0.f;
        outl[j] = l; outr[j] = r;
        float sp = fmaxf(fabsf(l), fabsf(r)); if (sp > spitze_aus) spitze_aus = sp;
    }
    jetzt_s += n / SR;
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double d = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
    if (dauer) *dauer = d;
    last_mittel += ((float)(d / (n / SR)) - last_mittel) * 0.05f;
}

#define ZEILE 128
/* ===== Probe ohne JACK: WAV (16 bit, mono) durch den Kern, Befehle mit Zeitstempel ================================ */
static int probe(const char *bef, const char *rein, const char *raus, int bl) {
    FILE *f = fopen(bef, "r"); if (!f) return 2;
    static float zeiten[2048]; static char zeilen[2048][ZEILE]; int nz = 0; char z[ZEILE + 32];
    while (nz < 2048 && fgets(z, sizeof z, f)) { char *e; float t = strtof(z, &e); if (e == z) continue; while (*e == ' ') e++; e[strcspn(e, "\r\n")] = 0; if (!*e) continue; zeiten[nz] = t; snprintf(zeilen[nz++], ZEILE, "%.120s", e); }
    fclose(f);
    FILE *r = fopen(rein, "rb"), *w = fopen(raus, "wb"); if (!r || !w) return 2;
    fseek(r, 44, SEEK_SET);
    uint8_t kopf[44] = {0}; fwrite(kopf, 1, 44, w);
    static int16_t s[8192]; static float ein[8192], l[8192], rr[8192]; int n, nb = 0; long frames = 0, nan = 0; double summe = 0, maxd = 0; float pk = 0;
    while ((n = (int)fread(s, 2, (size_t)bl, r)) > 0) {
        while (nb < nz && zeiten[nb] <= frames / SR) befehl(zeilen[nb++]);
        for (int j = 0; j < n; j++) ein[j] = s[j] / 32768.f;
        double d; block(n, ein, l, rr, &d); summe += d; if (d > maxd) maxd = d;
        for (int j = 0; j < n; j++) { if (!isfinite(l[j])) nan++; pk = fmaxf(pk, fmaxf(fabsf(l[j]), fabsf(rr[j]))); int16_t a[2] = {(int16_t)(klemme(l[j], -1, 1) * 32767), (int16_t)(klemme(rr[j], -1, 1) * 32767)}; fwrite(a, 2, 2, w); }
        if (frames / 4800 != (frames + n) / 4800) printf("T %.2f %d %.3f %.3f\n", frames / SR, stimmhaft, ist_note, ziel_note);
        frames += n;
    }
    uint32_t u; uint16_t k; fseek(w, 0, SEEK_SET);
    fwrite("RIFF", 1, 4, w); u = 36 + (uint32_t)frames * 4; fwrite(&u, 4, 1, w); fwrite("WAVEfmt ", 1, 8, w); u = 16; fwrite(&u, 4, 1, w); k = 1; fwrite(&k, 2, 1, w); k = 2; fwrite(&k, 2, 1, w);
    u = (uint32_t)SR; fwrite(&u, 4, 1, w); u *= 4; fwrite(&u, 4, 1, w); k = 4; fwrite(&k, 2, 1, w); k = 16; fwrite(&k, 2, 1, w); fwrite("data", 1, 4, w); u = (uint32_t)frames * 4; fwrite(&u, 4, 1, w);
    fclose(w); fclose(r);
    printf("SPITZE %.4f NAN %ld ANTEIL %.4f MAXBLOCK %.4f\n", pk, nan, summe / (frames / SR), maxd / (bl / SR));
    return 0;
}

#ifndef OHNE_JACK
/* ===== JACK ======================================================================================================= */
#define RING 256
static char bring[RING][ZEILE]; static atomic_uint br_kopf, br_schwanz;
static void ring_rein(const char *z, size_t n) {
    unsigned k = atomic_load_explicit(&br_kopf, memory_order_relaxed), s = atomic_load_explicit(&br_schwanz, memory_order_acquire);
    if (k - s >= RING) return;                              /* voll: lieber verwerfen als warten */
    if (n >= ZEILE) n = ZEILE - 1;
    memcpy(bring[k % RING], z, n); bring[k % RING][n] = 0; atomic_store_explicit(&br_kopf, k + 1, memory_order_release);
}
static void ring_abarbeiten(int max) {
    for (int i = 0; i < max; i++) {
        unsigned s = atomic_load_explicit(&br_schwanz, memory_order_relaxed), k = atomic_load_explicit(&br_kopf, memory_order_acquire);
        if (s == k) return;
        befehl(bring[s % RING]); atomic_store_explicit(&br_schwanz, s + 1, memory_order_release);
    }
}
static jack_client_t *jc; static jack_port_t *p_ein, *p_midi, *p_takt, *p_l, *p_r;
static atomic_long lebenszeichen; static atomic_int laeuft = 1;
static long mono_s(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (long)t.tv_sec; }

static int ton(jack_nframes_t n, void *arg) {
    (void)arg;
    float *l = jack_port_get_buffer(p_l, n), *r = jack_port_get_buffer(p_r, n), *x = jack_port_get_buffer(p_ein, n);
    void *mb = jack_port_get_buffer(p_midi, n), *tb = jack_port_get_buffer(p_takt, n);
    ring_abarbeiten(40);
    jack_midi_event_t ev;
    for (jack_nframes_t i = 0, c = jack_midi_get_event_count(tb); i < c; i++) if (!jack_midi_event_get(&ev, tb, i) && ev.size >= 1) takt(ev.buffer[0]);
    for (jack_nframes_t i = 0, c = jack_midi_get_event_count(mb); i < c; i++)
        if (!jack_midi_event_get(&ev, mb, i) && ev.size >= 3 && (ev.buffer[0] & 0xF0) == 0x90 && ev.buffer[2] > 0 && (hp_kanal < 0 || (ev.buffer[0] & 0x0F) == hp_kanal)) handpan_an(ev.buffer[1]);
    block((int)n, x, l, r, NULL);
    return 0;
}
static void beenden(int sig) { (void)sig; atomic_store(&laeuft, 0); }
static void *hoeren(void *arg) {
    int fd = *(int *)arg; char z[ZEILE];
    while (atomic_load(&laeuft)) {
        ssize_t n = recv(fd, z, sizeof z - 1, 0);
        if (n <= 0) { if (n < 0 && errno != EINTR && errno != EAGAIN) usleep(20000); continue; }
        z[n] = 0; atomic_store(&lebenszeichen, mono_s());
        if (z[0] == 'Q') atomic_store(&laeuft, 0); else if (z[0] != 'H') ring_rein(z, (size_t)n);
    }
    return NULL;
}
int main(int argc, char **argv) {
    if (argc >= 5 && !strcmp(argv[1], "--probe")) { grundstellung(); return probe(argv[2], argv[3], argv[4], argc > 5 ? atoi(argv[5]) : 256); }
    const char *sock = "/tmp/zs-gesang.sock", *antwort = "/tmp/zs-gesang-antwort.sock", *name = "gesangkern";
    for (int i = 1; i + 1 < argc; i++) { if (!strcmp(argv[i], "--sock")) sock = argv[++i]; else if (!strcmp(argv[i], "--antwort")) antwort = argv[++i]; else if (!strcmp(argv[i], "--name")) name = argv[++i]; }
    signal(SIGTERM, beenden); signal(SIGINT, beenden); signal(SIGPIPE, SIG_IGN);
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0); struct sockaddr_un a = {.sun_family = AF_UNIX}; snprintf(a.sun_path, sizeof a.sun_path, "%s", sock); unlink(sock);
    if (fd < 0 || bind(fd, (struct sockaddr *)&a, sizeof a) < 0) { fprintf(stderr, "Socket %s geht nicht\n", sock); return 3; }
    struct timeval tv = {0, 200000}; setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    jack_status_t js; jc = jack_client_open(name, JackNoStartServer, &js);
    if (!jc) { fprintf(stderr, "JACK nicht erreichbar\n"); unlink(sock); return 4; }
    SR = (float)jack_get_sample_rate(jc); grundstellung(); wert[W_AN] = 0.f;        /* still, bis die Oberfläche alles geschickt hat */
    p_ein = jack_port_register(jc, "mikro_in", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    p_midi = jack_port_register(jc, "midi_in", JACK_DEFAULT_MIDI_TYPE, JackPortIsInput, 0);
    p_takt = jack_port_register(jc, "takt_in", JACK_DEFAULT_MIDI_TYPE, JackPortIsInput, 0);
    p_l = jack_port_register(jc, "out_1", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    p_r = jack_port_register(jc, "out_2", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    jack_set_process_callback(jc, ton, NULL); atomic_store(&lebenszeichen, mono_s());
    if (jack_activate(jc)) { fprintf(stderr, "JACK-Start ging nicht\n"); unlink(sock); return 4; }
    int afd = socket(AF_UNIX, SOCK_DGRAM, 0); struct sockaddr_un b = {.sun_family = AF_UNIX}; snprintf(b.sun_path, sizeof b.sun_path, "%s", antwort);
    pthread_t th; pthread_create(&th, NULL, hoeren, &fd);
    fprintf(stderr, "Gesangskern läuft (%.0f Hz)\n", SR);
    int sterbe_takte = 0;
    while (atomic_load(&laeuft)) {
        usleep(100000);
        char z[160]; int n = snprintf(z, sizeof z, "STAT %.1f %.1f %d %.1f %d %.2f %.2f %.3f %d", last_mittel * 100.f, 20.f * log10f(ein_spitze + 1e-6f), tor_auf,
                                      -20.f * log10f(komp_g + 1e-6f), stimmhaft, ist_note, ziel_note, spitze_aus, handpan_toene());
        ein_spitze = spitze_aus = 0.f;
        if (afd >= 0) sendto(afd, z, (size_t)n, MSG_DONTWAIT, (struct sockaddr *)&b, sizeof b);
        if (mono_s() - atomic_load(&lebenszeichen) > 30) atomic_store(&sterben, 1);
        if (atomic_load(&sterben) && ++sterbe_takte > 40) break;
    }
    atomic_store(&laeuft, 0); jack_deactivate(jc); jack_client_close(jc); pthread_join(th, NULL);
    close(fd); if (afd >= 0) close(afd);
    unlink(sock);
    return 0;
}
#else
int main(int argc, char **argv) {
    if (argc >= 5 && !strcmp(argv[1], "--probe")) { grundstellung(); return probe(argv[2], argv[3], argv[4], argc > 5 ? atoi(argv[5]) : 256); }
    fprintf(stderr, "Diese Fassung kann nur --probe (ohne JACK gebaut)\n"); return 1;
}
#endif
