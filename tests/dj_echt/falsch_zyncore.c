/* libzyncore-Ersatz: Tasten und Drehregler kommen aus einer Datei (mmap) – der Test schreibt hinein.
 * int32: [0..31] gedrückt? · [32..63] losgelassen seit (µs, wird einmal gemeldet) · [64..67] Drehschritte */
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>
static volatile int32_t *m;
int init_zyncontrol(void) {
    const char *p = getenv("ZSECHT_TASTEN"); int fd = open(p ? p : "/tmp/zsecht/tasten", O_RDWR | O_CREAT, 0666);
    if (fd < 0 || ftruncate(fd, 4096)) return 0;
    m = mmap(0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); return m != MAP_FAILED;
}
int get_num_zynpots(void) { return 4; }
int setup_behaviour_zynpot(int i, int s) { return 1; }
int get_last_zynswitch_index(void) { return 27; }
int get_zynswitch(int i, long lang) { if (m[i]) return 0; return __sync_lock_test_and_set(&m[32 + i], 0) ? 100000 : -1; }
int32_t get_value_zynpot(int i) { return __sync_lock_test_and_set(&m[64 + i], 0); }
