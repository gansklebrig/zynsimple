/* ZynSimple – Tonhelfer: alles, was das Mischpult selbst IM Ton-Takt tut (JACK-Rückrufe), in C statt in Python.
 *
 * Warum: Der Ton-Server wartet in jedem Takt (2,7 ms) auf jedes angemeldete Programm. Ein Rückruf in Python braucht dafür
 * die Sperre des Interpreters – beim Hochfahren rechnen dort viele Fäden, und er wartete bis zu 60 ms und mehr. Solange stand
 * der Ton des GANZEN Geräts (Dauertest 26.–29.12.2026: 23 Mal, fast immer Sekunden nach dem Start des Mischpults).
 * Hier drin: keine Sperre, kein Speicher anfordern, kein Python. Python stellt Werte ein und holt Ergebnisse ab (tonhelfer.py).
 *
 *   mh_…  Mithörer: Noten der MIDI-Eingänge → Ring, Weitergabe an den Thru-Ausgang, Ausgänge der Begleitung
 *   ah_…  Audio: Spitzenwerte zweier Eingänge (Eingangsmesser) und die letzten Werte des ersten (Stimmgerät) */
#include <jack/jack.h>
#include <jack/midiport.h>
#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define EIN 64           /* MIDI-Eingänge */
#define AUS 17           /* 0 = Thru, 1–16 = Begleitung */
#define NEIN 1024        /* Ring der gehörten Noten */
#define NAUS 512         /* Ring je Ausgang */

typedef struct { uint8_t n, d[3]; } Nachricht;
typedef struct { _Atomic uint32_t schreib, lies; Nachricht m[NAUS]; } Ring;
typedef struct {
    _Atomic(jack_port_t *) ein[EIN], aus[AUS];
    _Atomic int ddj[EIN];
    _Atomic uint32_t zahl[EIN], takt[EIN];
    _Atomic int hp, k_ein, k_aus, direkt, takt_durch;
    _Atomic uint32_t thru_n;
    _Atomic uint32_t schreib, lies;
    uint8_t gehoert[NEIN][4];
    Ring raus[AUS];
} Mithoerer;

Mithoerer *mh_neu(void) { Mithoerer *m = calloc(1, sizeof *m); if (m) atomic_store(&m->hp, -1); return m; }
void mh_frei(Mithoerer *m) { free(m); }
void mh_ein(Mithoerer *m, int i, jack_port_t *p, int ddj) { if (i >= 0 && i < EIN) { atomic_store(&m->ddj[i], ddj); atomic_store(&m->ein[i], p); } }
void mh_aus(Mithoerer *m, int i, jack_port_t *p) { if (i >= 0 && i < AUS) atomic_store(&m->aus[i], p); }
void mh_stellen(Mithoerer *m, int hp, int k_ein, int k_aus, int direkt, int takt_durch) {
    atomic_store(&m->k_ein, k_ein); atomic_store(&m->k_aus, k_aus); atomic_store(&m->direkt, direkt);
    atomic_store(&m->takt_durch, takt_durch); atomic_store(&m->hp, hp);
}
int mh_senden(Mithoerer *m, int i, const uint8_t *d, int n) {      /* Python hält dabei eine Sperre: ein Schreiber */
    if (i < 0 || i >= AUS || n < 1 || n > 3) return 0;
    Ring *r = &m->raus[i];
    uint32_t s = atomic_load(&r->schreib);
    if (s - atomic_load(&r->lies) >= NAUS) return 0;
    r->m[s % NAUS].n = (uint8_t)n; memcpy(r->m[s % NAUS].d, d, (size_t)n);
    atomic_store(&r->schreib, s + 1);
    return 1;
}
int mh_abholen(Mithoerer *m, uint8_t *ziel, int max) {             /* je Note vier Werte: Eingang, Status, Note, Stärke */
    uint32_t l = atomic_load(&m->lies), s = atomic_load(&m->schreib); int k = 0;
    while (l != s && k < max) { memcpy(ziel + 4 * k++, m->gehoert[l % NEIN], 4); l++; }
    atomic_store(&m->lies, l);
    return k;
}
uint32_t mh_zahl(Mithoerer *m, int i) { return atomic_load(&m->zahl[i]); }
uint32_t mh_takt(Mithoerer *m, int i) { return atomic_exchange(&m->takt[i], 0); }
uint32_t mh_thru(Mithoerer *m) { return atomic_load(&m->thru_n); }

int mh_ton(jack_nframes_t frames, void *arg) {
    Mithoerer *m = arg;
    void *thru = NULL;
    for (int i = 0; i < AUS; i++) {
        jack_port_t *p = atomic_load(&m->aus[i]);
        if (!p) continue;
        void *b = jack_port_get_buffer(p, frames);
        if (!b) continue;
        jack_midi_clear_buffer(b);
        if (i == 0) thru = b;
        Ring *r = &m->raus[i];
        uint32_t l = atomic_load(&r->lies), s = atomic_load(&r->schreib);
        for (; l != s; l++) jack_midi_event_write(b, 0, r->m[l % NAUS].d, r->m[l % NAUS].n);
        atomic_store(&r->lies, l);
    }
    int hp = atomic_load(&m->hp), k_ein = atomic_load(&m->k_ein), k_aus = atomic_load(&m->k_aus);
    int direkt = atomic_load(&m->direkt), durch = atomic_load(&m->takt_durch);
    for (int i = 0; i < EIN; i++) {
        jack_port_t *p = atomic_load(&m->ein[i]);
        if (!p) continue;
        void *b = jack_port_get_buffer(p, frames);
        if (!b) continue;
        int ddj = atomic_load(&m->ddj[i]), weiter = thru && i == hp;
        uint32_t n = jack_midi_get_event_count(b);
        for (uint32_t k = 0; k < n; k++) {
            jack_midi_event_t e;
            if (jack_midi_event_get(&e, b, k) || !e.size) break;
            uint8_t st = e.buffer[0];
            if (e.size == 1 && st >= 0xF8) {
                if (st == 0xF8) atomic_fetch_add(&m->takt[i], 1);
                /* Takt durchreichen wie eine Thru-Buchse (bei „direkt in JACK“ geht er schon mit hinüber) */
                if (weiter && durch && !direkt && (st == 0xF8 || st == 0xFA || st == 0xFB || st == 0xFC)) jack_midi_event_write(thru, e.time, e.buffer, 1);
                continue;
            }
            atomic_fetch_add(&m->zahl[i], 1);
            if (weiter && e.size >= 2 && st >= 0x80 && st < 0xF0 && (!k_ein || (st & 0x0F) == k_ein - 1)) {
                int ok = 1;
                if (!direkt) {                                     /* sonst verbindet JACK Eingang und Ausgang selbst: nur zählen */
                    jack_midi_data_t *z = jack_midi_event_reserve(thru, e.time, e.size);
                    if (z) { memcpy(z, e.buffer, e.size); if (k_aus) z[0] = (jack_midi_data_t)((st & 0xF0) | (k_aus - 1)); } else ok = 0;
                }
                if (ok) atomic_fetch_add(&m->thru_n, 1);
            }
            if (e.size < 3 || ddj || st < 0x80 || st >= 0xA0) continue;
            uint32_t s = atomic_load(&m->schreib);
            if (s - atomic_load(&m->lies) >= NEIN) continue;       /* Python kommt nicht nach: lieber eine Anzeige verlieren als warten */
            uint8_t *g = m->gehoert[s % NEIN];
            g[0] = (uint8_t)i; g[1] = st; g[2] = e.buffer[1]; g[3] = e.buffer[2];
            atomic_store(&m->schreib, s + 1);
        }
    }
    return 0;
}

#define WERTE 16384
typedef struct { jack_port_t *ein[2]; _Atomic uint32_t spitze[2], pos; float puffer[WERTE]; } Audio;
Audio *ah_neu(jack_port_t *a, jack_port_t *b) { Audio *h = calloc(1, sizeof *h); if (h) { h->ein[0] = a; h->ein[1] = b; } return h; }
void ah_frei(Audio *h) { free(h); }
float ah_spitze(Audio *h, int k) { union { uint32_t i; float f; } u; u.i = atomic_exchange(&h->spitze[k & 1], 0); return u.f; }
int ah_letzte(Audio *h, float *ziel, int n) {                      /* die letzten n Werte des ersten Eingangs, älteste zuerst */
    uint32_t p = atomic_load(&h->pos);
    if (n > WERTE / 2) n = WERTE / 2;
    if (p < (uint32_t)n) n = (int)p;
    for (int i = 0; i < n; i++) ziel[i] = h->puffer[(p - (uint32_t)n + (uint32_t)i) % WERTE];
    return n;
}
int ah_ton(jack_nframes_t frames, void *arg) {
    Audio *h = arg;
    for (int k = 0; k < 2; k++) {
        if (!h->ein[k]) continue;
        const float *x = jack_port_get_buffer(h->ein[k], frames);
        if (!x) continue;
        union { uint32_t i; float f; } u; u.i = atomic_load(&h->spitze[k]);
        float s = u.f;
        for (jack_nframes_t i = 0; i < frames; i++) { float a = fabsf(x[i]); if (a > s) s = a; }
        u.f = s; atomic_store(&h->spitze[k], u.i);
        if (k == 0) {
            uint32_t p = atomic_load(&h->pos);
            for (jack_nframes_t i = 0; i < frames; i++) h->puffer[(p + i) % WERTE] = x[i];
            p += frames; if (p > 0xF0000000u) p = WERTE + p % WERTE;
            atomic_store(&h->pos, p);
        }
    }
    return 0;
}
