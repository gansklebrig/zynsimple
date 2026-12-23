/* open()-Umleitung: /proc/asound/cards → /tmp/zsecht/cards (im Test-Rechner gibt es kein ALSA) */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static const char *um(const char *p) { return p && !strcmp(p, "/proc/asound/cards") ? "/tmp/zsecht/cards" : p; }
#define MODUS va_list a; va_start(a, f); mode_t mo = (f & (O_CREAT | O_TMPFILE)) ? va_arg(a, mode_t) : 0; va_end(a)
int open(const char *p, int f, ...) { MODUS; static int (*o)(const char *, int, ...); if (!o) o = dlsym(RTLD_NEXT, "open"); return o(um(p), f, mo); }
int open64(const char *p, int f, ...) { MODUS; static int (*o)(const char *, int, ...); if (!o) o = dlsym(RTLD_NEXT, "open64"); return o(um(p), f, mo); }
int openat(int d, const char *p, int f, ...) { MODUS; static int (*o)(int, const char *, int, ...); if (!o) o = dlsym(RTLD_NEXT, "openat"); return o(d, um(p), f, mo); }
FILE *fopen(const char *p, const char *m) { static FILE *(*o)(const char *, const char *); if (!o) o = dlsym(RTLD_NEXT, "fopen"); return o(um(p), m); }
FILE *fopen64(const char *p, const char *m) { static FILE *(*o)(const char *, const char *); if (!o) o = dlsym(RTLD_NEXT, "fopen64"); return o(um(p), m); }
