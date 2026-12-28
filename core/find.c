/* SPDX-License-Identifier: GPL-3.0-only */
/* 找目標：可限定顏色，範圍可到數千萬。
   用法：find 種子 起始位置 個數 目標.txt
   目標每行：目標 | 顏色 | 詞條 | 詞條 | 詞條   （顏色可寫「任意」或多個字如「紅綠」；詞條 1～3 條）
   輸出：HIT|第幾個目標|新/舊|位置|顏色|詞條|詞條|詞條，以及 HIT|第幾個目標|壺|位置|顏色|詞條…（小壺的普通情景原石，1～3 條） */
#define main solve_main
#include "solve.c"
#undef main
#include "jar.h"
int main(int argc, char **argv) {
  B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100);
  if (argc != 5) { puts("用法：find 種子 起始位置 個數 目標.txt"); return 1; }
  uint32_t seed = strtoul(argv[1], 0, 0), from = strtoul(argv[2], 0, 0), len = strtoul(argv[3], 0, 0);
  if (len > 50000000) { puts("個數最多 50000000"); return 1; }
  FILE *f = fopen(argv[4], "r"); if (!f) { printf("打不開 %s\n", argv[4]); return 1; }
  struct { int mask, n, name[3]; } w[64]; int nw = 0; char line[1024];
  while (fgets(line, sizeof line, f) && nw < 64) {
    char *s = trim(line), *part[6] = {0}; int np = 0;
    if (!strncmp(s, "\xef\xbb\xbf", 3)) s += 3;
    if (strncmp(s, "目標", strlen("目標"))) continue;
    for (char *p = strtok(s, "|"); p && np < 6; p = strtok(0, "|")) part[np++] = trim(p);
    if (np < 3 || np > 5) { printf("這行格式不對（要：目標 | 顏色 | 詞條 | …）\n"); return 1; }
    int m = 0; for (int c = 0; c < 4; c++) if (strstr(part[1], COL[c])) m |= 1 << c;
    if (strstr(part[1], "任意")) m = 15;
    if (!m) { printf("顏色不對：%s（可用 紅 藍 黃 綠 或 任意）\n", part[1]); return 1; }
    w[nw].mask = m; w[nw].n = np - 2;
    for (int i = 2; i < np; i++) w[nw].name[i - 2] = find_name(part[i]);
    nw++;
  }
  if (!nw) { puts("沒有目標"); return 1; }
  uint32_t *a = stream(seed, from + len + 8);
  for (uint32_t o = from; o < from + len; o++) for (int p = 0; p < 2; p++) {
    int c, n[3]; roll(p, a + o, &c, n);
    for (int t = 0; t < nw; t++) {
      int ok = w[t].mask >> c & 1;
      for (int i = 0; ok && i < w[t].n; i++) ok = has(n, w[t].name[i]);
      if (ok) printf("HIT|%d|%s|%u|%s|%s|%s|%s\n", t + 1, p ? "舊" : "新", o, COL[c], NAMES[n[0]], NAMES[n[1]], NAMES[n[2]]);
    }
    if (p) continue;
    Jar j; jar_roll(a + o, &j);
    for (int t = 0; t < nw; t++) {
      if (!(w[t].mask >> j.color & 1) || w[t].n > j.n) continue;
      int ok = 1;
      for (int i = 0; ok && i < w[t].n; i++) { ok = 0; for (int k = 0; k < j.n; k++) ok |= j.name[k] == w[t].name[i]; }
      if (!ok) continue;
      printf("HIT|%d|壺|%u|%s", t + 1, o, COL[j.color]); for (int k = 0; k < j.n; k++) printf("|%s", NAMES[j.name[k]]); puts("");
    }
  }
  return 0;
}
