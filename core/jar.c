/* SPDX-License-Identifier: GPL-3.0-only */
/* 小壺的普通情景原石。用法：
     jar dump 種子 位置 個數           從這個位置連續買
     jar used 種子 位置 個數           每個位置買一顆會用掉幾個亂數
     jar locate 種子 lo hi 遺物.txt     每行：綠 | 詞條 | 詞條（照抽出的順序）
   舊池（有「至 1.02」小字）用 dump-old、locate-old；兩池用掉的個數相同，used 不分 */
#define main solve_main
#include "solve.c"
#undef main
#include "jar.h"
#ifdef TOOL                       /* 網頁版把各個工具合成一個檔，main 改用別的名字（web/build.py） */
#define main TOOL
#endif
int main(int argc, char **argv) {
  static const char *SH[3] = {"水晶", "巢狀", "樹枝"}, *SZ[4] = {"", "小", "中", "大"};
  B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100);
  if (argc < 5) { puts("用法見檔案開頭"); return 1; }
  int old = !strcmp(argv[1], "dump-old") || !strcmp(argv[1], "locate-old");
  uint32_t seed = strtoul(argv[2], 0, 0), p = strtoul(argv[3], 0, 0), n = strtoul(argv[4], 0, 0);
  if (!strncmp(argv[1], "dump", 4)) {
    uint32_t *a = stream(seed, p + n * 4 + 8);
    for (uint32_t i = 0; i < n; i++) { Jar r; jar_roll(a + p, old, &r); printf("R|%u|%s|%s|%s|", p, SZ[r.n], COL[r.color], SH[r.shape]);
      for (int j = 0; j < r.n; j++) printf("%s%s", j ? "／" : "", NAMES[r.name[j]]);
      printf("|%d\n", 1 + r.n); p += 1 + r.n; }
    return 0;
  }
  if (!strcmp(argv[1], "used")) { uint32_t *a = stream(seed, p + n + 8); for (uint32_t i = 0; i < n; i++) putchar('1' + jar_size(a[p + i])); puts(""); return 0; }
  if (strncmp(argv[1], "locate", 6) || argc != 6) { puts("用法見檔案開頭"); return 1; }
  FILE *f = fopen(argv[5], "r"); if (!f) { printf("打不開 %s\n", argv[5]); return 1; }
  Jar w[40]; int nw = 0; char line[1024];
  while (fgets(line, sizeof line, f) && nw < 40) {
    char *s = trim(line), *part[5] = {0}; int np = 0, c = -1;
    if (!strncmp(s, "\xef\xbb\xbf", 3)) s += 3;
    for (char *q = strtok(s, "|"); q && np < 5; q = strtok(0, "|")) part[np++] = trim(q);
    for (int k = 0; np && k < 4; k++) if (!strcmp(part[0], COL[k])) c = k;
    if (c < 0) continue;
    if (np < 2 || np > 4) { puts("每顆要有 1～3 條詞條"); return 1; }
    w[nw].color = c; w[nw].n = np - 1; for (int k = 1; k < np; k++) w[nw].name[k - 1] = find_name(part[k]); nw++;
  }
  if (!nw) { puts("沒有遺物"); return 1; }
  uint32_t *a = stream(seed, n + nw * 4 + 8);
  for (uint32_t o = p; o < n; o++) {
    uint32_t q = o; int k = 0;
    for (; k < nw; k++) { if (jar_size(a[q]) != w[k].n) break; Jar r; jar_roll(a + q, old, &r); if (r.color != w[k].color) break;
      int ok = 1; for (int i = 0; i < r.n; i++) { int h = 0; for (int j = 0; j < r.n; j++) h |= r.name[j] == w[k].name[i]; ok &= h; }
      if (!ok) break; q += 1 + r.n; }
    if (k == nw) printf("AT jar %u %u\n", o, q);
  }
  return 0;
}
