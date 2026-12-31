/* SPDX-License-Identifier: GPL-3.0-only */
/* Nightreign relic seed finder.  cc -O3 -mcpu=native -pthread solve.c -o solve */
#include <stdint.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#ifndef _WIN32
#include <pthread.h>
#endif
#include <stdatomic.h>
#include <sys/time.h>
#include <unistd.h>
#ifdef _WIN32
#include <windows.h>
typedef HANDLE pthread_t;
typedef struct { void *(*fn)(void *); void *arg; } Boot;
static DWORD WINAPI boot(LPVOID p) { Boot *b = p; b->fn(b->arg); free(b); return 0; }
static int pthread_create(pthread_t *t, void *a, void *(*fn)(void *), void *arg) {
  Boot *b = malloc(sizeof *b); b->fn = fn; b->arg = arg; (void)a;
  *t = CreateThread(0, 0, boot, b, 0, 0); return !*t; }
static int pthread_join(pthread_t t, void **r) { (void)r; WaitForSingleObject(t, INFINITE); CloseHandle(t); return 0; }
#define sleep(s) Sleep((s) * 1000)
static int ncpu(void) { SYSTEM_INFO i; GetSystemInfo(&i); return (int)i.dwNumberOfProcessors; }
#else
static int ncpu(void) { return (int)sysconf(_SC_NPROCESSORS_ONLN); }
#endif

#if defined(__aarch64__)
#include <arm_neon.h>
typedef uint32x4_t V;
static inline V rec(V a, V b, V c, V d) {
  const uint32_t m[4] = {0xdfffffefu, 0xddfecb7fu, 0xbffaffffu, 0xbffffff6u};
  uint8x16_t o = vdupq_n_u8(0);
  V x  = vreinterpretq_u32_u8(vextq_u8(o, vreinterpretq_u8_u32(a), 15));  /* a << 8 bits (128) */
  V cr = vreinterpretq_u32_u8(vextq_u8(vreinterpretq_u8_u32(c), o, 1));   /* c >> 8 bits (128) */
  V y  = vandq_u32(vshrq_n_u32(b, 11), vld1q_u32(m));
  return veorq_u32(veorq_u32(veorq_u32(a, x), veorq_u32(y, cr)), vshlq_n_u32(d, 18));
}
#elif defined(__wasm_simd128__)
#include <wasm_simd128.h>
typedef v128_t V;
static inline V rec(V a, V b, V c, V d) {
  const V o = wasm_i32x4_const_splat(0), m = wasm_i32x4_const(0xdfffffef, 0xddfecb7f, 0xbffaffff, 0xbffffff6);
  V x = wasm_i8x16_shuffle(o, a, 15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30);   /* a << 8 bits (128) */
  V cr = wasm_i8x16_shuffle(c, o, 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16);           /* c >> 8 bits (128) */
  V y = wasm_v128_and(wasm_u32x4_shr(b, 11), m);
  return wasm_v128_xor(wasm_v128_xor(wasm_v128_xor(a, x), wasm_v128_xor(y, cr)), wasm_i32x4_shl(d, 18));
}
#else
#include <emmintrin.h>
typedef __m128i V;
static inline V rec(V a, V b, V c, V d) {
  const V m = _mm_set_epi32(0xbffffff6, 0xbffaffff, 0xddfecb7f, 0xdfffffef);
  V x = _mm_slli_si128(a, 1), cr = _mm_srli_si128(c, 1);
  V y = _mm_and_si128(_mm_srli_epi32(b, 11), m);
  return _mm_xor_si128(_mm_xor_si128(_mm_xor_si128(a, x), _mm_xor_si128(y, cr)), _mm_slli_epi32(d, 18));
}
#endif

typedef union { uint32_t u[624]; V x[156]; } S;

static void init(S *s, uint32_t seed) {
  uint32_t *p = s->u; p[0] = seed;
  for (int i = 1; i < 624; i++) p[i] = 1812433253u * (p[i-1] ^ (p[i-1] >> 30)) + i;
  const uint32_t par[4] = {1, 0, 0, 0x13c9e684u};
  uint32_t in = 0;
  for (int i = 0; i < 4; i++) in ^= p[i] & par[i];
  for (int i = 16; i; i >>= 1) in ^= in >> i;
  if (!(in & 1)) p[0] ^= 1;
}
static void gen(S *s) {
  V c = s->x[154], d = s->x[155];
  for (int i = 0; i < 156; i++) {
    V r = rec(s->x[i], s->x[(i + 122) % 156], c, d);
    s->x[i] = r; c = d; d = r;
  }
}

#include <string.h>
#include <time.h>
#include <signal.h>
#include "data.h"

#define MAXC 1024
typedef struct { const E *t; int n; uint32_t total; uint16_t *lut, *gid; uint32_t *start;
  uint16_t *list; int gfirst[MAXC], gn[MAXC]; uint32_t gw[MAXC]; } Tab;
static int compat_ids[MAXC], ncompat;
static int gid_of(int c) {
  for (int i = 0; i < ncompat; i++) if (compat_ids[i] == c) return i;
  if (ncompat == MAXC) { puts("互斥群組過多"); exit(1); }
  compat_ids[ncompat] = c; return ncompat++;
}
static Tab TB[2][3];               /* pool 0 = new, 1 = old */
static const char *COL[4] = {"紅", "藍", "黃", "綠"};
typedef struct { int color, n, name[3]; } R;
static R got[64], want[64];
static int ngot, nwant, pool = 0;
static uint32_t window_len = 14976;
static uint32_t max_dist = 20000;
static long at_pos = -1;  /* >=0: only test start positions at_pos-at_span .. at_pos+at_span */
static long at_span = 0;  /* farther than this: not worth flipping by hand */

static void build(Tab *x, const E *t, int n) {
  x->t = t; x->n = n; x->total = 0;
  x->gid = malloc(n * sizeof *x->gid); x->start = malloc(n * sizeof *x->start); x->list = malloc(n * sizeof *x->list);
  for (int i = 0; i < n; i++) { x->start[i] = x->total; x->total += t[i].w; x->gid[i] = gid_of(t[i].compat); }
  x->lut = malloc(x->total * sizeof *x->lut);
  uint32_t k = 0;
  for (int i = 0; i < n; i++) for (int j = 0; j < t[i].w; j++) x->lut[k++] = i;
  int pos = 0;
  for (int g = 0; g < MAXC; g++) {
    x->gfirst[g] = pos; x->gn[g] = 0; x->gw[g] = 0;
    for (int i = 0; i < n; i++) if (x->gid[i] == g) { x->list[pos++] = i; x->gn[g]++; x->gw[g] += t[i].w; }
  }
}
#define B(p, s, T) build(&TB[p][s], T, (int)(sizeof T / sizeof *T))

/* draw one effect, skipping compatibility groups already used (used[] holds compat ids) */
static int draw(const Tab *x, uint32_t u, const int *used, int nu) {
  if (!nu) return x->lut[((uint64_t)u * x->total) >> 32];
  const uint16_t *p[2] = {0, 0}, *e[2] = {0, 0};
  uint32_t total = x->total;
  for (int k = 0; k < nu; k++) {
    int g = used[k];
    total -= x->gw[g]; p[k] = x->list + x->gfirst[g]; e[k] = p[k] + x->gn[g];
  }
  uint32_t r = ((uint64_t)u * total) >> 32;
  for (;;) {  /* walk excluded entries in table order */
    int k = -1;
    if (p[0] < e[0]) k = 0;
    if (p[1] < e[1] && (k < 0 || *p[1] < *p[0])) k = 1;
    if (k < 0 || r < x->start[*p[k]]) break;
    r += x->t[*p[k]].w; p[k]++;
  }
  return x->lut[r];
}
static void roll(int p, const uint32_t *u, int *color, int *name) {
  int used[3];
  *color = u[0] >> 30;
  for (int j = 0; j < 3; j++) {
    int i = draw(&TB[p][j], u[1 + j], used, j);
    name[j] = TB[p][j].t[i].name; used[j] = TB[p][j].gid[i];
  }
}
static int has(const int *a, int v) { return a[0] == v || a[1] == v || a[2] == v; }
static int same(const R *g, const uint32_t *u) {
  if ((int)(u[0] >> 30) != g->color) return 0;
  /* quick reject on the first effect */
  int first = TB[pool][0].t[TB[pool][0].lut[((uint64_t)u[1] * TB[pool][0].total) >> 32]].name;
  if (!has(g->name, first)) return 0;
  int used[3];
  for (int j = 0; j < 3; j++) {  /* stop at the first effect that does not fit */
    int i = draw(&TB[pool][j], u[1 + j], used, j);
    if (!has(g->name, TB[pool][j].t[i].name)) return 0;
    used[j] = TB[pool][j].gid[i];
  }
  int c, n[3]; roll(pool, u, &c, n);
  return has(n, g->name[0]) && has(n, g->name[1]) && has(n, g->name[2]);
}
/* 每一格要配到一條不同的詞條。m[i]：第 i 格可以用哪幾條（位元）。先配的那格可能占走別格唯一能用的，所以每種配法都要試 */
static int assign(const int *m, int n, int used) {
  if (!n) return 1;
  for (int j = 0; j < 3; j++) if ((m[0] & ~used) >> j & 1 && assign(m + 1, n - 1, used | 1 << j)) return 1;
  return 0;
}
static uint32_t *stream(uint32_t seed, uint32_t len) {
  uint32_t blocks = len / 624 + 1;
  uint32_t *a = malloc((size_t)blocks * 624 * 4);
  S s; init(&s, seed);
  for (uint32_t b = 0; b < blocks; b++) { gen(&s); memcpy(a + b * 624, s.u, 2496); }
  return a;
}

static int find_name(const char *q) {
  int hit = -1, n = 0;
  for (int i = 0; i < NNAMES; i++) if (!strcmp(NAMES[i], q)) return i;
  for (int i = 0; i < NNAMES; i++) if (strstr(NAMES[i], q)) { hit = i; n++; }
  if (n == 1) return hit;
  if (!n) printf("找不到詞條：「%s」，請對照 詞條清單.txt\n", q);
  else {
    printf("「%s」符合多個詞條，請寫完整一點：\n", q);
    for (int i = 0; i < NNAMES; i++) if (strstr(NAMES[i], q)) printf("  %s\n", NAMES[i]);
  }
  exit(1);
}
static char *trim(char *s) {
  while (*s == ' ' || *s == '\t') s++;
  char *e = s + strlen(s);
  while (e > s && strchr(" \t\r\n", e[-1])) *--e = 0;
  return s;
}
static void load(const char *path) {
  FILE *f = fopen(path, "r");
  if (!f) { printf("打不開 %s\n", path); exit(1); }
  char line[1024];
  while (fgets(line, sizeof line, f)) {
    char *s = trim(line);
    if (!strncmp(s, "\xef\xbb\xbf", 3)) s += 3;
    if (!*s || *s == '#') continue;
    if (!strncmp(s, "池", strlen("池"))) { pool = strstr(s, "舊") != 0; continue; }
    char *part[5] = {0}; int np = 0;
    for (char *p = strtok(s, "|"); p && np < 5; p = strtok(0, "|")) part[np++] = trim(p);
    if (!np) continue;
    R r = {-1, 0, {-1, -1, -1}};
    int target = !strncmp(part[0], "目標", strlen("目標"));
    if (!target) {
      for (int c = 0; c < 4; c++) if (!strcmp(part[0], COL[c])) r.color = c;
      if (r.color < 0 || np != 4) { printf("這行格式不對（要：顏色 | 詞條 | 詞條 | 詞條）：%s\n", part[0]); exit(1); }
    } else if (np < 2) continue;
    for (int i = 1; i < np && i < 4; i++) r.name[r.n++] = find_name(part[i]);
    if (target) { if (nwant < 64) want[nwant++] = r; }
    else if (ngot < 64) got[ngot++] = r;
  }
  fclose(f);
}

static void report_targets(uint32_t seed, uint32_t pos) {
  if (!nwant) return;
  uint32_t range = max_dist, hits = 0;
  uint32_t *a = stream(seed, pos + range + 4);
  printf("\n從位置 %u 往後找目標（%u 個位置內，列出全部，由近到遠）：\n", pos, range);
  for (uint32_t o = pos; o < pos + range; o++) for (int p = 0; p < 2; p++) {
    int c, n[3]; roll(p, a + o, &c, n);
    for (int t = 0; t < nwant; t++) {
      int ok = 1;
      for (int i = 0; i < want[t].n; i++) if (!has(n, want[t].name[i])) ok = 0;
      if (!ok) continue;
      printf("  %s池 位置 %u（還要消耗 %u）%s | %s | %s | %s\n", p ? "舊" : "新", o, o - pos, COL[c], NAMES[n[0]], NAMES[n[1]], NAMES[n[2]]);
      hits++; break;
    }
  }
  free(a);
  if (hits) printf("共 %u 個。\n", hits);
  else printf("\n建議：%u 個位置內沒有任何目標，重開遊戲換種子（或用 --max 放寬）。\n", max_dist);
}

static atomic_ullong next_seed;
static atomic_int found, quit;
static uint32_t found_seed, found_pos;
static unsigned long long range_end = 4294967296ull;
static unsigned long long cur[64];
static void on_int(int s) { (void)s; quit = 1; }

/* top 14 bits of the draw -> could it give one of the first relic's effects? */
static uint8_t bucket[1 << 14];
static void prepare(void) {
  const Tab *x = &TB[pool][0]; uint64_t acc = 0, T = x->total;
  for (int i = 0; i < x->n; i++) {
    if (x->t[i].w && has(got[0].name, x->t[i].name)) {
      uint64_t a = ((acc << 32) + T - 1) / T, b = (((acc + x->t[i].w) << 32) + T - 1) / T;
      for (uint64_t k = a >> 18; k <= (b - 1) >> 18; k++) bucket[k] = 1;
    }
    acc += x->t[i].w;
  }
}

static void *scan(void *arg) {
  int id = (int)(intptr_t)arg;
  uint32_t len = (at_pos >= 0 ? (uint32_t)(at_pos + at_span + 1) : window_len) + 4 * ngot + 8;
  uint32_t blocks = len / 624 + 1;
  uint32_t *a = malloc((size_t)blocks * 624 * 4), *cand = malloc(((size_t)window_len + 2 * at_span + 2) * 4);
  uint32_t color = got[0].color;
  while (!found && !quit) {
    unsigned long long base = atomic_fetch_add(&next_seed, 64);
    if (base >= range_end) break;
    cur[id] = base;
    for (unsigned long long k = base; k < base + 64 && k < range_end && !found; k++) {
      S s; init(&s, (uint32_t)k);
      for (uint32_t b = 0; b < blocks; b++) { gen(&s); memcpy(a + b * 624, s.u, 2496); }
      /* branch-free prefilter: keep offsets whose colour and first effect can match */
      uint32_t ncand = 0;
      uint32_t lo = at_pos > at_span ? (uint32_t)(at_pos - at_span) : 0, hi = at_pos >= 0 ? (uint32_t)(at_pos + at_span + 1) : window_len;
      for (uint32_t o = lo; o < hi; o++) {
        cand[ncand] = o;
        ncand += ((a[o] >> 30) == color) & bucket[a[o + 1] >> 18];
      }
      for (uint32_t c = 0; c < ncand; c++) {
        uint32_t o = cand[c];
        int i = 0;
        while (i < ngot && same(&got[i], a + o + 4 * i)) i++;
        if (i == ngot) {
          int zero = 0;
          if (atomic_compare_exchange_strong(&found, &zero, 1)) { found_seed = (uint32_t)k; found_pos = o; }
          break;
        }
      }
    }
    if (!found) cur[id] = base + 64;
  }
  if (!quit) cur[id] = range_end;
  free(a); free(cand); return 0;
}

static void print_relic(const char *tag, int p, const uint32_t *a, uint32_t pos) {
  int c, n[3]; roll(p, a + pos, &c, n);
  printf("%s|%d|%u|%s|%s|%s|%s\n", tag, p, pos, COL[c], NAMES[n[0]], NAMES[n[1]], NAMES[n[2]]);
}
/* machine-readable queries used by the app */
static int query(const char *mode, uint32_t seed, int argc, char **argv) {
  if (!strcmp(mode, "--hits")) {          /* SEED FROM */
    uint32_t from = strtoul(argv[0], 0, 0), *a = stream(seed, from + max_dist + 4);
    int count = 0;
    for (uint32_t o = from; o < from + max_dist && count < 200; o++) for (int p = 0; p < 2; p++) {
      int c, n[3]; roll(p, a + o, &c, n);
      for (int t = 0; t < nwant; t++) {
        int ok = 1;
        for (int i = 0; i < want[t].n; i++) if (!has(n, want[t].name[i])) ok = 0;
        if (ok) { print_relic("HIT", p, a, o); count++; break; }
      }
    }
  } else if (!strcmp(mode, "--dump")) {   /* SEED POOL POS... */
    int p = atoi(argv[0]) != 0; uint32_t top = 0;
    for (int i = 1; i < argc; i++) { uint32_t v = strtoul(argv[i], 0, 0); if (v > top) top = v; }
    uint32_t *a = stream(seed, top + 4);
    for (int i = 1; i < argc; i++) print_relic("R", p, a, strtoul(argv[i], 0, 0));
  } else {                                /* --locate SEED FROM LEN */
    uint32_t from = strtoul(argv[0], 0, 0), len = strtoul(argv[1], 0, 0);
    uint32_t *a = stream(seed, from + len + 4 * ngot + 8);
    for (pool = 0; pool < 2; pool++) for (uint32_t o = from; o < from + len; o++) {
      int i = 0;
      while (i < ngot && same(&got[i], a + o + 4 * i)) i++;
      if (ngot && i == ngot) printf("AT|%d|%u\n", pool, o);
    }
  }
  return 0;
}

int main(int argc, char **argv) {
  B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100);
  S t; init(&t, 1234); gen(&t);
  if (t.u[0] != 3440181298u || t.u[3] != 2930277156u) { puts("自我檢查失敗"); return 1; }

  const char *file = "抽到的遺物.txt";
  unsigned long long start = 0; int have_start = 0, have_seed = 0, demo = 0; uint32_t seed = 0, pos = 0;
  for (int i = 1; i < argc; i++) {
    if (!strcmp(argv[i], "--window") && i + 1 < argc) window_len = strtoul(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--from") && i + 1 < argc) { start = strtoull(argv[++i], 0, 0); have_start = 1; }
    else if (!strcmp(argv[i], "--seed") && i + 2 < argc) { seed = strtoul(argv[++i], 0, 0); pos = strtoul(argv[++i], 0, 0); have_seed = 1; }
    else if (!strcmp(argv[i], "--demo")) demo = 1;
    else if (!strcmp(argv[i], "--max") && i + 1 < argc) max_dist = strtoul(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--to") && i + 1 < argc) range_end = strtoull(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--at") && i + 1 < argc) at_pos = strtol(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--span") && i + 1 < argc) at_span = strtol(argv[++i], 0, 0);
    else if ((!strcmp(argv[i], "--hits") || !strcmp(argv[i], "--dump") || !strcmp(argv[i], "--locate")) && i + 2 < argc) {
      load(file);
      return query(argv[i], strtoul(argv[i + 1], 0, 0), argc - i - 2, argv + i + 2);
    }
    else file = argv[i];
  }
  if (window_len < 1 || window_len > 1000000) { puts("--window 要在 1 到 1000000 之間"); return 1; }
  if (demo) {  /* make a fake 10-pull: seed 0x00003039, position 5000 */
    uint32_t *a = stream(0x3039, 5100);
    FILE *f = fopen("demo.txt", "w");
    fputs("# 模擬資料，正確答案：種子 0x00003039 位置 5000\n池: 新\n", f);
    for (int r = 0; r < 10; r++) {
      int c, n[3]; roll(0, a + 5000 + 4 * r, &c, n);
      fprintf(f, "%s | %s | %s | %s\n", COL[c], NAMES[n[0]], NAMES[n[1]], NAMES[n[2]]);
    }
    fclose(f); puts("已產生 demo.txt，執行 ./solve demo.txt 測試"); return 0;
  }
  if (max_dist < 1 || max_dist > 1000000) { puts("--max 要在 1 到 1000000 之間"); return 1; }
  load(file);
  if (ngot) prepare();
  if (have_seed) { report_targets(seed, pos); return 0; }
  if (ngot < 3) { puts("至少要輸入 3 顆遺物（建議 10 顆）"); return 1; }

  /* resume: progress file is tied to the input */
  unsigned long long key = 1469598103934665603ull;
  const unsigned char *pb = (const unsigned char *)got;
  for (size_t i = 0; i < ngot * sizeof(R); i++) key = (key ^ pb[i]) * 1099511628211ull;
  key ^= window_len * 31ull + pool;
  key ^= (start * 1000003ull) ^ (range_end * 7919ull) ^ ((unsigned long long)(at_pos + 1) << 40) ^ ((unsigned long long)at_span << 24);
  unsigned long long begin = start;
  unsigned long long k2 = 0, p2 = 0;
  FILE *f = fopen("progress.dat", "r");
  if (f) { if (fscanf(f, "%llx %llu", &k2, &p2) == 2 && k2 == key && p2 >= begin) { start = p2; printf("接續上次進度 %.1f%%\n", p2 / 42949672.96); } fclose(f); }

  int nt = ncpu(); if (nt > 64) nt = 64;
  setvbuf(stdout, 0, _IONBF, 0);
  printf("%s池，%d 顆遺物，每個種子查 %u 個位置，%d 執行緒。按 Ctrl+C 可暫停。\n", pool ? "舊" : "新", ngot, window_len, nt);
  signal(SIGINT, on_int);
  next_seed = start;
  for (int i = 0; i < nt; i++) cur[i] = start;
  pthread_t th[64]; double t0 = time(0);
  for (int i = 0; i < nt; i++) pthread_create(&th[i], 0, scan, (void *)(intptr_t)i);
  int tick = 0;
  for (;;) {
    sleep(1);
    unsigned long long low = range_end, n = next_seed;
    if (n < range_end) low = n;
    for (int i = 0; i < nt; i++) if (cur[i] < low) low = cur[i];
    int end = found || quit || low >= range_end;
    if (end || ++tick % 10 == 0) {
      if (!found && (f = fopen("progress.dat", "w"))) { fprintf(f, "%llx %llu\n", key, low); fclose(f); }
      double el = time(0) - t0, done = low - start;
      if (!end && done > 0) { printf("\r已掃 %.2f%%，最多再 %.1f 小時   ", low / 42949672.96, (range_end - low) / (done / el) / 3600); fflush(stdout); }
    }
    if (end) break;
  }
  for (int i = 0; i < nt; i++) pthread_join(th[i], 0);
  if (!found) {
    if (quit) puts("\n已暫停，再執行一次同樣的指令會接續。");
    else puts("\n全部掃完沒有吻合。請檢查輸入順序和新舊池，或用 --window 29952 再試。");
    return 2;
  }
  remove("progress.dat");
  uint32_t after = found_pos + 4 * ngot;
  printf("\n找到了！種子 0x%08X，這批第一顆在位置 %u，抽完後在位置 %u\n", found_seed, found_pos, after);
  printf("（十連後回到商品列表還會再消耗亂數：小壺 69、收藏家 141）\n");
  report_targets(found_seed, after);
  return 0;
}
