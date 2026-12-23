/* PortMidi-Ersatz für den Echt-Test des DJ-Pults (LD_PRELOAD in Mixxx): statt ALSA-MIDI drei Geräte über
 * Pseudo-Terminals (socat):  /tmp/zsecht/mx-virmidi  /tmp/zsecht/mx-ddj  /tmp/zsecht/mx-test
 * Nur, was da ist, wird gemeldet. Bauen: gcc -shared -fPIC -O1 -o falsch_midi.so falsch_midi.c */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <portmidi.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct { const char *name, *pfad; } Ger;
static const Ger ALLE[] = {{"VirMIDI 1-0", "/tmp/zsecht/mx-virmidi"}, {"DDJ-400 MIDI 1", "/tmp/zsecht/mx-ddj"},
                           {"ZSTEST", "/tmp/zsecht/mx-test"}};
static PmDeviceInfo info[8];
static int zahl, fds[8];
typedef struct { int fd, dev; unsigned char m[3]; int n, soll, sysex; unsigned char sx[4]; int sn; } Str;

PmError Pm_Initialize(void) {
    zahl = 0;
    for (int i = 0; i < 3; i++) {
        if (access(ALLE[i].pfad, F_OK)) continue;
        for (int aus = 0; aus < 2; aus++) {
            memset(&info[zahl], 0, sizeof info[0]);
            info[zahl].structVersion = 200; info[zahl].interf = "ALSA"; info[zahl].name = (char *)ALLE[i].name;
            info[zahl].input = !aus; info[zahl].output = aus; fds[zahl] = i; zahl++;
        }
    }
    return pmNoError;
}
PmError Pm_Terminate(void) { return pmNoError; }
int Pm_CountDevices(void) { return zahl; }
const PmDeviceInfo *Pm_GetDeviceInfo(PmDeviceID id) { return id >= 0 && id < zahl ? &info[id] : NULL; }
const char *Pm_GetErrorText(PmError e) { return "zs-echt"; }
int Pm_HasHostError(PortMidiStream *s) { return 0; }
void Pm_GetHostErrorText(char *m, unsigned n) { if (n) m[0] = 0; }
static PmError oeffnen(PortMidiStream **s, PmDeviceID id) {
    Str *t = calloc(1, sizeof *t);
    t->dev = fds[id];
    t->fd = open(ALLE[t->dev].pfad, O_RDWR | O_NONBLOCK | O_NOCTTY);
    if (t->fd < 0) { free(t); return pmInvalidDeviceId; }
    info[id].opened = 1; *s = t; return pmNoError;
}
PmError Pm_OpenInput(PortMidiStream **s, PmDeviceID id, void *d, int32_t b, PmTimeProcPtr p, void *pi) { return oeffnen(s, id); }
PmError Pm_OpenOutput(PortMidiStream **s, PmDeviceID id, void *d, int32_t b, PmTimeProcPtr p, void *pi, int32_t l) { return oeffnen(s, id); }
PmError Pm_Close(PortMidiStream *s) { Str *t = s; if (t) { close(t->fd); free(t); } return pmNoError; }
PmError Pm_SetFilter(PortMidiStream *s, int32_t f) { return pmNoError; }
PmError Pm_Poll(PortMidiStream *s) { return pmGotData; }
int Pm_Read(PortMidiStream *s, PmEvent *b, int32_t len) {
    Str *t = s; int k = 0; unsigned char c;
    while (k < len && read(t->fd, &c, 1) == 1) {
        if (c == 0xF0) { t->sysex = 1; t->sn = 0; }
        if (t->sysex) {                                   /* SysEx: je vier Bytes eine Nachricht, wie PortMidi */
            t->sx[t->sn++] = c;
            if (t->sn == 4 || c == 0xF7) {
                uint32_t m = 0; for (int i = 0; i < t->sn; i++) m |= (uint32_t)t->sx[i] << (8 * i);
                b[k].message = m; b[k++].timestamp = 0; t->sn = 0;
            }
            if (c == 0xF7) t->sysex = 0;
            continue;
        }
        if (c & 0x80) { t->m[0] = c; t->n = 1; } else if (t->n) t->m[t->n++] = c; else continue;
        t->soll = (t->m[0] & 0xE0) == 0xC0 ? 2 : 3;
        if (t->n == t->soll) { b[k].message = Pm_Message(t->m[0], t->m[1], t->n > 2 ? t->m[2] : 0); b[k++].timestamp = 0; t->n = 1; }
    }
    return k;
}
static void raus(int fd, const unsigned char *p, int n) {
    int v = 0;
    while (n > 0 && v < 2000) { ssize_t w = write(fd, p, n); if (w > 0) { p += w; n -= w; } else { usleep(500); v++; } }
}
PmError Pm_WriteShort(PortMidiStream *s, PmTimestamp w, int32_t m) {
    unsigned char b[3] = {m & 0xFF, (m >> 8) & 0xFF, (m >> 16) & 0xFF}; raus(((Str *)s)->fd, b, 3); return pmNoError;
}
PmError Pm_Write(PortMidiStream *s, PmEvent *b, int32_t n) { for (int i = 0; i < n; i++) Pm_WriteShort(s, 0, b[i].message); return pmNoError; }
PmError Pm_WriteSysEx(PortMidiStream *s, PmTimestamp w, unsigned char *m) {
    int n = 0; while (m[n] != 0xF7) n++; raus(((Str *)s)->fd, m, n + 1); return pmNoError;
}
