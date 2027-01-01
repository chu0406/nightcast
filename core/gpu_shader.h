/* SPDX-License-Identifier: GPL-3.0-only */
/* Mac 顯示卡（Metal）用的掃描程式，依這組遺物的條件（scan.c 的 C、NC）產生。做法和網頁版的 fastWGSL（web/api.js）相同：
   ① 只開 size 個執行緒，每個輪流算很多個種子，顯示卡的快取才放得下  ② 一次讀寫 4 組
   ③ 最嚴格的幾個條件直接寫進程式，用位元記錄最近 32 個亂數符不符合，都符合才完整檢查 */
#define KEEP 65536                 /* 一批最多記幾個候選，超過就切小重算 */
typedef struct { uint32_t seed, lo, hi, nc, size, count; } Job;
typedef struct { uint32_t off, k, lo[3], w[3]; } GCon;
static const char SHADER[] =
"struct Job { uint seed, lo, hi, nc, size, count; };\n"
"struct Con { uint off, k, lo[3], w[3]; };\n"
"inline uint4 rec(uint4 a, uint4 b, uint4 c, uint4 d) {\n"
"  return a ^ (a << 8u) ^ (uint4(0u, a.xyz) >> 24u) ^ ((b >> 11u) & uint4(0xdfffffefu, 0xddfecb7fu, 0xbffaffffu, 0xbffffff6u))\n"
"       ^ (c >> 8u) ^ (uint4(c.yzw, 0u) << 24u) ^ (d << 18u);\n"
"}\n"
"inline uint next(uint z, uint i) { return 1812433253u * (z ^ (z >> 30u)) + i; }\n"
"kernel void scan(constant Job &job [[buffer(0)]], constant Con *con [[buffer(1)]], device atomic_uint *count [[buffer(2)]],\n"
"                 device uint2 *found [[buffer(3)]], uint id [[thread_position_in_grid]]) {\n"
"  uint4 st[156];\n"
"  const uint blocks = ((job.hi + LAST) >> 2u) + 1u;\n"
"  for (uint n = id; n < job.count; n += job.size) {\n"
"    const uint seed = job.seed + n;\n"
"    uint z = seed, k = 0u; uint4 c = uint4(0u), d = uint4(0u); HISTORY\n"
"    for (uint i = 0u; i < 156u; i++) {\n"
"      uint4 v; const uint j = i * 4u;\n"
"      if (i > 0u) z = next(z, j);\n"
"      v.x = z; z = next(z, j + 1u); v.y = z; z = next(z, j + 2u); v.z = z; z = next(z, j + 3u); v.w = z;\n"
"      if (i == 0u && ((popcount(v.x & 1u) + popcount(v.w & 0x13c9e684u)) & 1u) == 0u) v.x ^= 1u;\n"
"      st[i] = v; c = d; d = v;\n"
"    }\n"
"    for (uint b = 0u; b < blocks; b += 4u) {\n"
"      const uint m = k >= 34u ? k - 34u : k + 122u;\n"                       /* k 是 4 的倍數，所以 m 可能跨過結尾，下面各自判斷 */
"      const uint4 a0 = st[k], a1 = st[k + 1u], a2 = st[k + 2u], a3 = st[k + 3u];\n"
"      const uint4 m0 = st[m], m1 = st[m + 1u], m2 = st[m == 154u ? 0u : m + 2u], m3 = st[m == 154u ? 1u : m + 3u];\n"
"      const uint4 r0 = rec(a0, m0, c, d), r1 = rec(a1, m1, d, r0), r2 = rec(a2, m2, r0, r1), r3 = rec(a3, m3, r1, r2);\n"
"      st[k] = r0; st[k + 1u] = r1; st[k + 2u] = r2; st[k + 3u] = r3; c = r2; d = r3;\n"
"      uint hit = 0u; STEP(r0) STEP(r1) STEP(r2) STEP(r3)\n"
"      while (hit != 0u) {\n"
"        const uint end = b * 4u + 15u - ctz(hit); hit &= hit - 1u;\n"
"        if (end < job.lo + LAST || end > job.hi + LAST) continue;\n"
"        const uint o = end - LAST; bool good = true;\n"
"        for (uint i = 0u; i < job.nc && good; i++) {\n"
"          const uint w = o + con[i].off, x = st[(w >> 2u) % 156u][w & 3u];\n"
"          good = (x - con[i].lo[0] < con[i].w[0]) || (x - con[i].lo[1] < con[i].w[1]) || (x - con[i].lo[2] < con[i].w[2]);\n"
"        }\n"
"        if (good) { const uint h = atomic_fetch_add_explicit(count, 1u, memory_order_relaxed); if (h < KEEP) found[h] = uint2(seed, o); }\n"
"      }\n"
"      k = k == 152u ? 0u : k + 4u;\n"
"    }\n"
"  }\n"
"}\n";
/* 條件依機率排過，最嚴格的在前。回傳整份程式，用完不必釋放 */
static const char *shader(void) {
  static char s[sizeof SHADER + 8192]; char *p = s; int last = 0, pick[4], np = 0; double chance = 1;
  for (int i = 0; i < NC; i++) if (C[i].off > last) last = C[i].off;
  for (int i = 0; i < NC; i++) if (last - C[i].off <= 28 && np < 4 && chance > 1e-5) { pick[np++] = i; chance *= C[i].p; }
  p += sprintf(p, "#include <metal_stdlib>\nusing namespace metal;\n#define KEEP %du\n#define LAST %du\n", KEEP, last);
  for (int j = 0; j < np; j++) {
    const Con *c = &C[pick[j]]; p += sprintf(p, "inline uint ok%d(uint4 x) { const uint4 v = select(uint4(0u), uint4(8u, 4u, 2u, 1u), ", j);
    for (int k = 0; k < c->k; k++) p += sprintf(p, "%s((x - %uu) < uint4(%uu))", k ? " | " : "", c->lo[k], c->w[k]);
    p += sprintf(p, "); return v.x | v.y | v.z | v.w; }\n");
  }
  p += sprintf(p, "#define HISTORY uint ");
  for (int j = 0; j < np; j++) p += sprintf(p, "%sh%d = 0u", j ? ", " : "", j);
  p += sprintf(p, ";\n#define STEP(r) ");
  for (int j = 0; j < np; j++) p += sprintf(p, "h%d = (h%d << 4u) | ok%d(r); ", j, j, j);
  p += sprintf(p, "hit = (hit << 4u) | (");
  for (int j = 0; j < np; j++) p += sprintf(p, "(h%d >> %du) & ", j, last - C[pick[j]].off);
  strcpy(p + sprintf(p, "15u);\n"), SHADER);
  return s;
}
static void pack(GCon *g) { for (int i = 0; i < NC; i++) { g[i].off = C[i].off; g[i].k = C[i].k; memcpy(g[i].lo, C[i].lo, 12); memcpy(g[i].w, C[i].w, 12); } }
