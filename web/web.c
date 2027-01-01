/* SPDX-License-Identifier: GPL-3.0-only */
/* 網頁版的引擎：直接用 core/scan.c 的規則，編成 WebAssembly。建置方式見 build.py。 */
#define _WASI_EMULATED_SIGNAL
#define SCAN_LIB
#include "../core/scan.c"
#define X(n) __attribute__((export_name(#n)))
/* 每個 Worker 自己是一個執行緒，所以這裡直接執行 */
int pthread_create(pthread_t *t, const pthread_attr_t *a, void *(*fn)(void *), void *arg) { (void)t; (void)a; fn(arg); return 0; }
int pthread_join(pthread_t t, void **r) { (void)t; (void)r; return 0; }
static char text[16384]; static uint32_t packed[2 + 64 * 8]; static int ready;
X(text) char *text_(void) { return text; }
/* 讀 text 裡的遺物，整理成篩選條件。回傳線索位元數；0 表示有錯，原因在標準輸出 */
X(prep) int prep_(int kind) {
  setvbuf(stdout, 0, _IONBF, 0);
  if (!ready) { deep_init(); B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100); ready = 1; }
  K = kind; NW = NC = TOT = 0; FILE *f = fmemopen(text, strlen(text), "r"); int bad = !f || read_relics(f); if (f) fclose(f);
  if (bad) return 0;
  double bits = prepare_all(); packed[0] = NC; packed[1] = TOT;
  for (int i = 0; i < NC; i++) { uint32_t *p = packed + 2 + i * 8; p[0] = C[i].off; p[1] = C[i].k; for (int k = 0; k < 3; k++) p[2 + k] = C[i].lo[k], p[5 + k] = C[i].w[k]; }
  return (int)bits;
}
X(cons) uint32_t *cons_(void) { return packed; }
/* 掃 [from, from+n) 的種子，找到就印 FOUND */
X(scan) void scan_(uint32_t from, uint32_t n, uint32_t lo, uint32_t hi) {
  nfound = 0; next_seed = from; SB = (unsigned long long)from + n; LO = lo; HI = hi; job(0);
}
/* 顯示卡只檢查篩選條件，候選在這裡用完整規則核對。符合就回傳用掉幾個亂數，並印出每顆的外形 */
X(verify) int verify_(uint32_t seed, uint32_t pos) {
  uint32_t *a = stream(seed, pos + TOT + 16); int n = all(a + pos);
  if (n && (k_jar() || k_deep())) for (int i = 0, p = pos; i < NW; i++) {
    if (!k_deep()) { Jar r; jar_roll(a + p, k_old(), &r); printf("%s ", SHAPE[r.shape]); p += 1 + r.n; }
    else { Deep d; deep_roll(a + p, k_shop(), &d); printf("%s ", SHAPE[d.shape]); p += d.used; }
  }
  free(a); return n;
}
