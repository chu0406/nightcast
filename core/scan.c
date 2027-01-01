/* SPDX-License-Identifier: GPL-3.0-only */
/* 找種子：小壺或收藏家、普通或深夜、新池或舊池的原石都可以。
   用法：scan 種類 遺物.txt 種子起 種子迄 位置起 位置迄
   種類：小壺普通、小壺深夜、收藏家新、收藏家舊、收藏家深夜、小壺普通舊、小壺深夜舊、收藏家深夜舊
   遺物每行照抽出順序：顏色 | 詞條 | 詞條 | 詞條     （有幾條寫幾條；深夜的外形、負面效果不用寫）
   輸出：FOUND 種子 第一顆位置 抽完後位置，或 NONE */
#define DEEP_LIB
#include "deep.c"
#include "jar.h"
#include <math.h>
#if defined(__AVX512F__) && defined(__AVX512BW__)
#include <immintrin.h>
#define V16 1
#endif
enum { JN, JD, BN, BO, BD, JNO, JDO, BDO, KINDS };              /* 順序要和 web/api.js 的 SOURCES 相同 */
static const char *KIND[] = {"小壺普通", "小壺深夜", "收藏家新", "收藏家舊", "收藏家深夜", "小壺普通舊", "小壺深夜舊", "收藏家深夜舊"};
typedef struct { int color, n, ns, s[3], e[3]; } Want;           /* 深夜：s＝是不是強詞條、e＝表內編號；普通：e＝名稱編號 */
typedef struct { int off, k; uint32_t lo[3], w[3]; double p; } Con; /* 第一顆位置 + off 的亂數要落在這幾段之一 */
static Want W[20]; static int NW, K, TOT; static uint32_t LO, HI; static unsigned long long SB; static atomic_int nfound; static Con C[64]; static int NC;

static int k_old(void) { return K == BO || K >= JNO; }
static int k_deep(void) { return K == JD || K == BD || K == JDO || K == BDO; }
static int k_jar(void) { return K == JN || K == JD || K == JNO || K == JDO; }
static int k_shop(void) { return (k_jar() ? 0 : BOARD_BIT) | (k_old() ? OLD_BIT : 0); }      /* 給 deep_roll */

static int all(const uint32_t *a) {
  int p = 0;
  for (int i = 0; i < NW; i++) {
    const Want *w = &W[i];
    if (k_deep()) {
      Deep d; deep_roll(a + p, k_shop(), &d);
      if (d.n != w->n || d.ns != w->ns || d.color != w->color) return 0;
      for (int j = 0; j < w->n; j++) { int ok = 0; for (int k = 0; k < d.n; k++) ok |= d.strong[k] == w->s[j] && same_entry(w->s[j] ? DS : DW, d.e[k], w->e[j]); if (!ok) return 0; }
      p += d.used;
    } else {
      int c, n = 3, nm[3];
      if (k_jar()) { Jar r; if (jar_size(a[p]) != w->n) return 0; jar_roll(a + p, k_old(), &r); c = r.color; n = r.n; memcpy(nm, r.name, sizeof nm); }
      else roll(k_old(), a + p, &c, nm);
      if (c != w->color || n != w->n) return 0;
      for (int j = 0; j < n; j++) { int ok = 0; for (int k = 0; k < n; k++) ok |= nm[k] == w->e[j]; if (!ok) return 0; }
      p += 1 + n;
    }
  }
  return p;
}
static void add(Con *c, uint64_t a, uint64_t b, uint64_t T) {
  uint64_t x = ((a << 32) + T - 1) / T, y = ((b << 32) + T - 1) / T;
  if (c->k == 3) return;
  c->lo[c->k] = (uint32_t)x; c->w[c->k++] = (uint32_t)(y - x); c->p += (double)(b - a) / T;
}
static int inside(const Con *c, uint32_t u) { for (int i = 0; i < c->k; i++) if (u - c->lo[i] < c->w[i]) return 1; return 0; }
static Con *con(int off) { Con *c = &C[NC++]; memset(c, 0, sizeof *c); c->off = off; return c; }
static int bycost(const void *a, const void *b) { double x = ((const Con *)a)->p, y = ((const Con *)b)->p; return x < y ? -1 : x > y; }

/* 每顆有幾條詞條已知，所以每個亂數的相對位置固定；把固定範圍的都列成條件，最嚴格的先查 */
static void constraints(void) {
  static const int WS[] = {0,100,600,1000}, W1[] = {0,100,200}, W2[] = {0,300,800,1000}, W3[] = {0,400,700,900,1000}, F[] = {0,45,80,100};
  int p = 0;
  for (int i = 0; i < NW; i++) {
    const Want *w = &W[i]; Con *c;
    if (k_deep()) {
      const int *t = w->n == 1 ? W1 : w->n == 2 ? W2 : W3; const DE *q = w->ns ? DS : DW; const int o = !w->ns && k_old(); uint64_t T = 0, acc = 0;
#define QW(k) (o ? DWO[k] : q[k].w)
      if (k_jar()) add(con(p), WS[w->n - 1], WS[w->n], 1000);
      add(con(p + 1), t[w->ns], t[w->ns + 1], w->n == 1 ? 200 : 1000);
      add(con(p + 2), w->color, w->color + 1, 4);
      for (int k = 0; q[k].w; k++) T += QW(k);
      int seen = 0; c = con(p + 3);
      for (int k = 0; q[k].w; acc += QW(k), k++) for (int j = 0; j < w->n; j++) if (w->s[j] == (w->ns > 0) && QW(k) && same_entry(q, w->e[j], k)) { add(c, acc, acc + QW(k), T); seen++; }
      if (seen > 3) NC--;
      p += 3 + w->n + w->ns;
    } else {
      if (k_jar()) { c = con(p); for (int s = 0; s < 3; s++) { int g = (w->color * 3 + s) * 100; add(c, g + F[w->n - 1], g + F[w->n], 1200); } }
      else add(con(p), w->color, w->color + 1, 4);
      const Tab *t = &TB[k_old()][3 - w->n]; int seen = 0; c = con(p + 1);
      for (int k = 0; k < t->n; k++) for (int j = 0; j < w->n; j++) if (t->t[k].name == w->e[j]) { add(c, t->start[k], t->start[k] + t->t[k].w, t->total); seen++; }
      if (seen > 3 || !seen) NC--;                            /* 同名詞條太多段就不拿來篩 */
      p += 1 + w->n;
    }
  }
  TOT = p; qsort(C, NC, sizeof *C, bycost);
}
static void report(uint32_t seed, uint32_t o, int len) { printf("FOUND 0x%08X %u %u\n", seed, o, o + len); nfound++; }
/* a[0] 是位置 LO */
static inline void check(const uint32_t *a, uint32_t i, uint32_t seed) {
  for (int k = 1; k < NC; k++) if (!inside(&C[k], a[i + C[k].off])) return;
  int len = all(a + i); if (len) report(seed, LO + i, len);
}
#ifdef V16
typedef __m512i Z;
static inline Z rec4(Z a, Z b, Z c, Z d, Z m) {
  Z x = _mm512_ternarylogic_epi32(a, _mm512_bslli_epi128(a, 1), _mm512_bsrli_epi128(c, 1), 0x96);
  return _mm512_ternarylogic_epi32(x, _mm512_and_si512(_mm512_srli_epi32(b, 11), m), _mm512_slli_epi32(d, 18), 0x96);
}
static void *job(void *v) { (void)v;
  uint32_t need = HI + TOT + 8; size_t tot = (size_t)(need / 4 + 156) / 156 * 156; Z *r = aligned_alloc(64, tot * 256);
  const Z m = _mm512_broadcast_i32x4(_mm_set_epi32(0xbffffff6, 0xbffaffff, 0xddfecb7f, 0xdfffffef)), mul = _mm512_set1_epi32(1812433253);
  const Con *c0 = &C[0]; Z L[3], N[3]; for (int k = 0; k < 3; k++) L[k] = _mm512_set1_epi32(c0->lo[k]), N[k] = _mm512_set1_epi32(c0->w[k]);
  const uint32_t f = LO + c0->off, g1 = HI + c0->off;
  while (!nfound) { unsigned long long b0 = atomic_fetch_add(&next_seed, 4096); if (b0 >= SB) break;
    for (unsigned long long b = b0; b < b0 + 4096; b += 16) {
      Z p = _mm512_add_epi32(_mm512_set1_epi32((uint32_t)b), _mm512_set_epi32(15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0)), q[4], first = p, in = _mm512_and_si512(p, _mm512_set1_epi32(1));
      for (int i = 0; i < 156; i++) {
        for (int k = 0; k < 4; k++) { if (i | k) p = _mm512_add_epi32(_mm512_mullo_epi32(mul, _mm512_xor_si512(p, _mm512_srli_epi32(p, 30))), _mm512_set1_epi32(4 * i + k)); q[k] = p; }
        if (!i) { in = _mm512_xor_si512(in, _mm512_and_si512(q[3], _mm512_set1_epi32(0x13c9e684))); for (int s = 16; s; s >>= 1) in = _mm512_xor_si512(in, _mm512_srli_epi32(in, s));
          q[0] = _mm512_xor_si512(first, _mm512_andnot_si512(in, _mm512_set1_epi32(1))); }
        Z a = _mm512_unpacklo_epi32(q[0], q[1]), c = _mm512_unpackhi_epi32(q[0], q[1]), d = _mm512_unpacklo_epi32(q[2], q[3]), e = _mm512_unpackhi_epi32(q[2], q[3]);
        r[i] = _mm512_unpacklo_epi64(a, d); r[tot + i] = _mm512_unpackhi_epi64(a, d); r[2 * tot + i] = _mm512_unpacklo_epi64(c, e); r[3 * tot + i] = _mm512_unpackhi_epi64(c, e);
      }
      for (int g = 0; g < 4; g++) { Z *x = r + g * tot, c = x[154], d = x[155];
        for (int i = 0; i < 156; i++) { Z t = rec4(x[i], x[(i + 122) % 156], c, d, m); x[i] = t; c = d; d = t; }
        for (size_t i = 156; i < tot; i++) { Z t = rec4(x[i - 156], x[i - 34], c, d, m); x[i] = t; c = d; d = t; }
        for (uint32_t i = f / 4; i <= g1 / 4; i++) { uint32_t h = 0; for (int k = 0; k < c0->k; k++) h |= _mm512_cmplt_epu32_mask(_mm512_sub_epi32(x[i], L[k]), N[k]);
          while (h) { int z = __builtin_ctz(h); h &= h - 1; int l = z >> 2; uint32_t at = i * 4 + (z & 3); if (at < f || at > g1) continue;
            uint32_t o = at - c0->off, t[200]; const uint32_t *w = (const uint32_t *)x; int k = 1;
#define AT(q) w[((q) >> 2) * 16 + l * 4 + ((q) & 3)]
            for (; k < NC; k++) if (!inside(&C[k], AT(o + C[k].off))) break;
            if (k < NC) continue;
            for (int j = 0; j < TOT + 4; j++) t[j] = AT(o + j);
            int len = all(t); if (len) report((uint32_t)b + 4 * l + g, o, len); }
        } } } }
  free(r); return 0; }
#else
#define NS 8                      /* 同時算 8 個種子，讓處理器不用等上一步的結果 */
typedef uint32_t U4 __attribute__((vector_size(16)));
static void *job(void *v) { (void)v;
  const uint32_t need = HI + TOT + 8, nb = need / 624 + 1, skip = LO / 624; V *s = 0;
  if (posix_memalign((void **)&s, 64, sizeof(V) * 156 * NS)) return 0;
  uint32_t *out = malloc((size_t)(nb - skip) * 624 * 4 * NS), n = HI - LO + 1; uint8_t *h = malloc(n + 64);
  const Con *c0 = &C[0], *c1 = &C[1];
  while (!nfound) { unsigned long long b0 = atomic_fetch_add(&next_seed, 1024); if (b0 >= SB) break;
    for (unsigned long long b = b0; b < b0 + 1024; b += NS) {
      U4 p[NS / 4], q[NS / 4][4];
      for (int g = 0; g < NS / 4; g++) p[g] = (uint32_t)b + 4 * g + (U4){0, 1, 2, 3};
      for (int i = 0; i < 156; i++) {
        for (int k = 0; k < 4; k++) for (int g = 0; g < NS / 4; g++) { if (i | k) p[g] = 1812433253u * (p[g] ^ (p[g] >> 30)) + (uint32_t)(4 * i + k); q[g][k] = p[g]; }
        for (int g = 0; g < NS / 4; g++) for (int l = 0; l < 4; l++) { uint32_t *z = (uint32_t *)&s[i * NS + g * 4 + l]; for (int k = 0; k < 4; k++) z[k] = q[g][k][l]; }
      }
      for (int j = 0; j < NS; j++) { uint32_t *z = (uint32_t *)&s[j], in = (z[0] & 1) ^ (z[3] & 0x13c9e684u); for (int i = 16; i; i >>= 1) in ^= in >> i; if (!(in & 1)) z[0] ^= 1; }
      for (uint32_t k = 0; k < nb; k++) {
        for (int half = 0; half < NS; half += 4) {
          V *x = s + half, c[4], d[4]; for (int j = 0; j < 4; j++) c[j] = x[154 * NS + j], d[j] = x[155 * NS + j];
          for (int i = 0; i < 34; i++) for (int j = 0; j < 4; j++) { V t = rec(x[i * NS + j], x[(i + 122) * NS + j], c[j], d[j]); x[i * NS + j] = t; c[j] = d[j]; d[j] = t; }
          for (int i = 34; i < 156; i++) for (int j = 0; j < 4; j++) { V t = rec(x[i * NS + j], x[(i - 34) * NS + j], c[j], d[j]); x[i * NS + j] = t; c[j] = d[j]; d[j] = t; }
        }
        if (k >= skip) for (int j = 0; j < NS; j++) { uint32_t *w = out + ((size_t)j * (nb - skip) + (k - skip)) * 624;
          for (int i = 0; i < 156; i++) memcpy(w + 4 * i, &s[i * NS + j], 16); }
      }
      for (int j = 0; j < NS; j++) {
        const uint32_t *a = out + (size_t)j * (nb - skip) * 624 + (LO - skip * 624), *u = a + c0->off, *y = a + c1->off;
        const uint32_t l0 = c0->lo[0], l1 = c0->lo[1], l2 = c0->lo[2], w0 = c0->w[0], w1 = c0->w[1], w2 = c0->w[2], m0 = c1->lo[0], m1 = c1->lo[1], m2 = c1->lo[2], n0 = c1->w[0], n1 = c1->w[1], n2 = c1->w[2];
        for (uint32_t i = 0; i < n; i++) h[i] = ((u[i] - l0 < w0) | (u[i] - l1 < w1) | (u[i] - l2 < w2)) & ((y[i] - m0 < n0) | (y[i] - m1 < n1) | (y[i] - m2 < n2));
        memset(h + n, 0, 8);
        for (uint32_t i = 0; i < n; i += 8) { uint64_t z; memcpy(&z, h + i, 8); if (!z) continue; for (uint32_t k = i; k < i + 8 && k < n; k++) if (h[k]) check(a, k, (uint32_t)b + j); }
      }
    } }
  free(s); free(out); free(h); return 0; }
#endif
static int look(const DE *t, const char *s) { int hit = -1, n = 0; for (int i = 0; t[i].w; i++) { if (!strcmp(t[i].name, s)) return i; if (strstr(t[i].name, s)) { hit = i; n++; } } return n == 1 ? hit : n ? -2 : -1; }
/* 讀遺物清單，格式有問題就印原因、回傳 1 */
static int read_relics(FILE *f) {
  char line[2048];
  while (fgets(line, sizeof line, f) && NW < 10) {
    char *s = trim(line), *part[8]; int np = 0, col = -1; if (!strncmp(s, "\xef\xbb\xbf", 3)) s += 3;
    for (int k = 0; k < 4; k++) if (!strncmp(s, COL[k], 3)) col = k;
    if (col < 0) continue;
    for (char *p = strtok(s, "|"); p && np < 8; p = strtok(0, "|")) part[np++] = trim(p);
    Want *w = &W[NW]; memset(w, 0, sizeof *w); w->color = col;
    for (int i = 1; i < np && w->n < 3; i++) {
      if (!strcmp(part[i], "-") || !strcmp(part[i], "水晶") || !strcmp(part[i], "巢狀") || !strcmp(part[i], "樹枝") || !strncmp(part[i], "負", 3)) continue;
      if (k_deep()) {
        int a = look(DS, part[i]), b = look(DW, part[i]), xa = a >= 0 && !strcmp(DS[a].name, part[i]), xb = b >= 0 && !strcmp(DW[b].name, part[i]);
        if (!xa && !xb && (a == -2 || b == -2 || (a >= 0 && b >= 0))) { printf("詞條不只一個符合：%s\n", part[i]); return 1; }
        if (a < 0 && b < 0) { printf("查不到這個深夜詞條：%s\n", part[i]); return 1; }
        int st = xa || (!xb && a >= 0); w->s[w->n] = st; w->e[w->n++] = st ? a : b; w->ns += st;
      } else w->e[w->n++] = find_name(part[i]);
    }
    if (!w->n || (w->n != 3 && !k_jar())) { printf("第 %d 顆的詞條數量不對（收藏家的一定有 3 條）\n", NW + 1); return 1; }
    NW++;
  }
  if (NW < 3) { puts("至少要 3 顆"); return 1; }
  return 0;
}
static double prepare_all(void) {
  constraints(); double bits = 0;                              /* 線索夠不夠：太少會出現很多個假種子 */
  for (int i = 0; i < NC; i++) bits -= log2(C[i].p);
  for (int i = 0; i < NW; i++) bits += (W[i].n - 1) * 6;
  return bits;
}
#ifndef SCAN_LIB
int main(int c, char **v) {
  deep_init();
  B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100);
  K = -1; if (c == 7) for (int k = 0; k < KINDS; k++) if (!strcmp(v[1], KIND[k])) K = k;
  if (K < 0) { puts("用法見檔案開頭"); return 1; }
  setvbuf(stdout, 0, _IONBF, 0); FILE *f = fopen(v[2], "r"); if (!f) { puts("打不開檔案"); return 1; }
  if (read_relics(f)) return 1;
  double bits = prepare_all();
  printf("BITS %.0f\n", bits);
  next_seed = strtoull(v[3], 0, 0) & ~4095ull; SB = strtoull(v[4], 0, 0); LO = strtoul(v[5], 0, 0); HI = strtoul(v[6], 0, 0);
  if (HI < LO) { puts("位置範圍不對"); return 1; }
  int nt = ncpu(); if (nt > 64) nt = 64; pthread_t th[64]; for (int i = 0; i < nt; i++) pthread_create(&th[i], 0, job, 0); for (int i = 0; i < nt; i++) pthread_join(th[i], 0);
  if (!nfound) puts("NONE");
  return 0;
}
#endif
