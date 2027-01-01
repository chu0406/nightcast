/* SPDX-License-Identifier: GPL-3.0-only */
/* 用小壺的暗淡（深夜）情景原石找種子，不需要王證。
   只找新池的種子；舊池用 scan.c。
   用法：scan_deep 遺物.txt 種子起 種子迄 位置起 位置迄
         scan_deep 遺物.txt locate 種子 位置起 位置迄      （找回位置：輸出 AT jar|board|jar-old|board-old 位置 抽完後位置）
   遺物每行照抽出順序：顏色 | 外形 | 詞條 | 詞條 | 詞條 | 負: 負面, 負面     （外形可寫 -，「負」可省略）
   輸出：FOUND 種子 第一顆位置 抽完後位置，或 NONE */
#define DEEP_LIB
#include "deep.c"
#if defined(__AVX512F__) && defined(__AVX512BW__)
#include <immintrin.h>
#define V16 1
#endif
typedef struct { int color, shape, n, ns, s[3], e[3], nc, c[3]; } Want;
static Want W[20]; static int NW, BOARD; static uint32_t LO, HI, R0[6], RN[6]; static unsigned long long SB; static atomic_int nfound;
static int fmatch(const uint32_t *a, const Want *w, int *used) {
  Deep d; deep_roll(a, BOARD, &d); *used = d.used;
  if (d.n != w->n || d.ns != w->ns || d.color != w->color || (w->shape >= 0 && d.shape != w->shape)) return 0;
  for (int i = 0; i < w->n; i++) { int ok = 0; for (int k = 0; k < d.n; k++) ok |= d.strong[k] == w->s[i] && same_entry(w->s[i] ? DS : DW, d.e[k], w->e[i]); if (!ok) return 0; }
  for (int i = 0; i < w->nc; i++) { int ok = 0; for (int k = 0; k < d.ns; k++) ok |= d.c[k] == w->c[i]; if (!ok) return 0; }
  return 1;
}
static int all(const uint32_t *a) { int p = 0, u; for (int i = 0; i < NW; i++) { if (!fmatch(a + p, &W[i], &u)) return 0; p += u; } return p; }
static int look(const DE *t, const char *s) { int hit = -1, n = 0; for (int i = 0; t[i].w; i++) { if (!strcmp(t[i].name, s)) return i; if (strstr(t[i].name, s)) { hit = i; n++; } } return n == 1 ? hit : n ? -2 : -1; }
static void band(int k, uint64_t a, uint64_t b, uint64_t T) { uint64_t x = ((a << 32) + T - 1) / T, y = ((b << 32) + T - 1) / T; R0[k] = x; RN[k] = y - x; }
static int report(uint32_t seed, uint32_t o, int len) { printf("FOUND 0x%08X %u %u\n", seed, o, o + len); nfound++; return 0; }
#ifdef V16
typedef __m512i Z;
static inline Z rec4(Z a, Z b, Z c, Z d, Z m) {
  Z x = _mm512_ternarylogic_epi32(a, _mm512_bslli_epi128(a, 1), _mm512_bsrli_epi128(c, 1), 0x96);
  return _mm512_ternarylogic_epi32(x, _mm512_and_si512(_mm512_srli_epi32(b, 11), m), _mm512_slli_epi32(d, 18), 0x96);
}
static void *job(void *v) { (void)v;
  uint32_t need = HI + 9 * NW + 16, nb = (need / 4 + 156) / 156; size_t tot = (size_t)nb * 156; Z *r = aligned_alloc(64, tot * 256), L[6], N[6];
  const Z m = _mm512_broadcast_i32x4(_mm_set_epi32(0xbffffff6, 0xbffaffff, 0xddfecb7f, 0xdfffffef)), mul = _mm512_set1_epi32(1812433253);
  for (int k = 0; k < 6; k++) L[k] = _mm512_set1_epi32(R0[k]), N[k] = _mm512_set1_epi32(RN[k]);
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
        uint32_t a0 = 0, a1 = 0, a2 = 0, a3 = 0;
        for (uint32_t i = LO / 4; i <= HI / 4 + 1; i++) { Z v = x[i];
          uint32_t n0 = _mm512_cmplt_epu32_mask(_mm512_sub_epi32(v, L[0]), N[0]), n1 = _mm512_cmplt_epu32_mask(_mm512_sub_epi32(v, L[1]), N[1]), n2 = _mm512_cmplt_epu32_mask(_mm512_sub_epi32(v, L[2]), N[2]), n3 = 0;
          for (int k = 3; k < 6; k++) n3 |= _mm512_cmplt_epu32_mask(_mm512_sub_epi32(v, L[k]), N[k]);
          uint32_t h = a0 & ((a1 >> 1 & 0x7777) | (n1 & 0x1111) << 3) & ((a2 >> 2 & 0x3333) | (n2 & 0x3333) << 2) & ((a3 >> 3 & 0x1111) | (n3 & 0x7777) << 1); a3 = n3; a0 = n0; a1 = n1; a2 = n2;
          while (h) { int z = __builtin_ctz(h); h &= h - 1; int l = z >> 2; uint32_t o = (i - 1) * 4 + (z & 3), *w = (uint32_t *)x, t[200];
            int cnt = 9 * NW; for (int k = 0; k < cnt; k++) t[k] = w[((o + k) >> 2) * 16 + l * 4 + ((o + k) & 3)];
            int len = all(t); if (len) report((uint32_t)b + 4 * l + g, o, len); }
        } } } }
  free(r); return 0; }
#else
static void *job(void *v) { (void)v;
  uint32_t need = HI + 9 * NW + 16, nb = need / 624 + 1; uint32_t *a = malloc((size_t)nb * 2496); uint8_t *h = malloc(HI - LO + 64); S st;
  while (!nfound) { unsigned long long b0 = atomic_fetch_add(&next_seed, 256); if (b0 >= SB) break;
    for (unsigned long long b = b0; b < b0 + 256; b++) {
      init(&st, (uint32_t)b); for (uint32_t k = 0; k < nb; k++) { gen(&st); memcpy(a + k * 624, st.u, 2496); }
      const uint32_t *p = a + LO; uint32_t n = HI - LO + 1; const uint32_t r0 = R0[0], r1 = R0[1], r2 = R0[2], r3 = R0[3], r4 = R0[4], r5 = R0[5], n0 = RN[0], n1 = RN[1], n2 = RN[2], n3 = RN[3], n4 = RN[4], n5 = RN[5];
      for (uint32_t i = 0; i < n; i++) h[i] = (p[i] - r0 < n0) & (p[i + 1] - r1 < n1) & (p[i + 2] - r2 < n2) & ((p[i + 3] - r3 < n3) | (p[i + 3] - r4 < n4) | (p[i + 3] - r5 < n5));
      memset(h + n, 0, 8);
      for (uint32_t i = 0; i < n; i += 8) { uint64_t q; memcpy(&q, h + i, 8); if (!q) continue;
        for (uint32_t k = i; k < i + 8 && k < n; k++) if (h[k]) { int len = all(p + k); if (len) report((uint32_t)b, LO + k, len); } }
    } }
  free(a); free(h); return 0; }
#endif
#ifdef TOOL                       /* 網頁版把各個工具合成一個檔，main 改用別的名字（web/build.py） */
#define main TOOL
#endif
int main(int c, char **v) {
  deep_init();
  if (c != 6) { puts("用法見檔案開頭"); return 1; }
  setvbuf(stdout, 0, _IONBF, 0); FILE *f = fopen(v[1], "r"); if (!f) { puts("打不開檔案"); return 1; } char line[2048];
  while (fgets(line, sizeof line, f) && NW < 20) { char *s = trim(line), *part[8]; int np = 0; if (!strncmp(s, "\xef\xbb\xbf", 3)) s += 3;
    int col = -1; for (int k = 0; k < 4; k++) if (!strncmp(s, COL[k], 3)) col = k; if (col < 0) continue;
    for (char *p = strtok(s, "|"); p && np < 8; p = strtok(0, "|")) part[np++] = trim(p);
    Want *w = &W[NW]; memset(w, 0, sizeof *w); w->color = col; w->shape = -1; if (np < 3) { puts("格式不對"); return 1; }
    for (int k = 0; k < 3; k++) if (strstr(part[1], SHAPE[k])) w->shape = k;
    for (int i = 2; i < np; i++) {
      if (!strncmp(part[i], "負", 3)) { char *b = strpbrk(part[i], ":"); if (!b) { puts("「負」後面要有半形冒號 :"); return 1; } for (char *p = strtok(b + 1, ","); p && w->nc < 3; p = strtok(0, ",")) { char *z = trim(p); int k = look(DC, z); if (k < 0) { printf("負面效果%s：%s\n", k == -2 ? "不只一個符合" : "查不到", z); return 1; } w->c[w->nc++] = k; } }
      else if (strcmp(part[i], "-") && w->n < 3) { int a = look(DS, part[i]), b = look(DW, part[i]); int xa = a >= 0 && !strcmp(DS[a].name, part[i]), xb = b >= 0 && !strcmp(DW[b].name, part[i]);
        if (!xa && !xb && (a == -2 || b == -2 || (a >= 0 && b >= 0))) { printf("詞條不只一個符合：%s\n", part[i]); return 1; } if (a < 0 && b < 0) { printf("查不到這個深夜詞條：%s\n", part[i]); return 1; }
        int st = xa || (!xb && a >= 0); w->s[w->n] = st; w->e[w->n++] = st ? a : b; w->ns += st; } }
    if (w->nc && w->nc != w->ns) { puts("負面效果數量和強詞條數量不同，請核對"); return 1; }
    NW++; }
  if (!strcmp(v[2], "locate")) { uint32_t lo = strtoul(v[4], 0, 0), hi = strtoul(v[5], 0, 0); if (!NW) { puts("沒有遺物"); return 1; }
    uint32_t *a = stream(strtoul(v[3], 0, 0), hi + 9 * NW + 16); int n[4] = {0}; for (uint32_t o = lo; o <= hi; o++) for (int k = 0; k < 4; k++) { if (n[k] == 20) continue; BOARD = k; int len = all(a + o); if (len) { printf("AT %s %u %u\n", SHOP[k], o, o + len); n[k]++; } }   /* 每種都可能出同一顆，都要列 */
    return 0; }
  if (NW < 3) { puts("至少要 3 顆"); return 1; }
  static const int WS[] = {0,100,600,1000}, W1[] = {0,100,200}, W2[] = {0,300,800,1000}, W3[] = {0,400,700,900,1000}; const Want *w = &W[0];
  const int *t = w->n == 1 ? W1 : w->n == 2 ? W2 : W3; band(0, WS[w->n - 1], WS[w->n], 1000); band(1, t[w->ns], t[w->ns + 1], w->n == 1 ? 200 : 1000);
  int s0 = w->shape < 0 ? 0 : w->shape, s1 = w->shape < 0 ? 3 : s0 + 1; band(2, w->color * 3 + s0, w->color * 3 + s1, 12);
  { const DE *q = w->ns ? DS : DW; uint64_t T = 0, acc = 0; int k = 3; for (int i = 0; q[i].w; i++) T += q[i].w;
    for (int i = 0; q[i].w; acc += q[i++].w) for (int j = 0; j < w->n; j++) if (w->s[j] == (w->ns > 0) && same_entry(q, w->e[j], i) && k < 6) band(k++, acc, acc + q[i].w, T); }
  next_seed = strtoull(v[2], 0, 0) & ~4095ull; SB = strtoull(v[3], 0, 0); LO = strtoul(v[4], 0, 0); HI = strtoul(v[5], 0, 0);
  int nt = ncpu(); if (nt > 64) nt = 64; pthread_t th[64]; for (int i = 0; i < nt; i++) pthread_create(&th[i], 0, job, 0); for (int i = 0; i < nt; i++) pthread_join(th[i], 0);
  if (!nfound) puts("NONE"); return 0;
}
