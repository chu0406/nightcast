/* SPDX-License-Identifier: GPL-3.0-only */
/* 找目標：可限定顏色，範圍可到數千萬。
   用法：find 種子 起始位置 個數 目標.txt
   目標每行：目標 | 顏色 | 詞條 | 詞條 | 詞條   （顏色可寫「任意」或多個字如「紅綠」；詞條 1～3 條；一格可以寫「A 或 B」，抽到任一個都算）
   輸出：HIT|第幾個目標|新/舊|位置|顏色|詞條|詞條|詞條，以及 HIT|第幾個目標|壺/壺舊|位置|顏色|詞條…（小壺的普通情景原石，1～3 條） */
#define main solve_main
#include "solve.c"
#undef main
#include "jar.h"
typedef struct { int mask, n, na[3], name[3][8]; } Goal;
static int covers(const Goal *w, const int *n, int k) {        /* 每一格都要有一條符合，而且不能共用同一條 */
  int m[3] = {0};
  for (int i = 0; i < w->n; i++) {
    for (int j = 0; j < k; j++) for (int a = 0; a < w->na[i]; a++) if (n[j] == w->name[i][a]) { m[i] |= 1 << j; break; }
    if (!m[i]) return 0;
  }
  return assign(m, w->n, 0);
}
#ifdef TOOL                       /* 網頁版把各個工具合成一個檔，main 改用別的名字（web/build.py） */
#define main TOOL
#endif
int main(int argc, char **argv) {
  B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100);
  if (argc != 5) { puts("用法：find 種子 起始位置 個數 目標.txt"); return 1; }
  uint32_t seed = strtoul(argv[1], 0, 0), from = strtoul(argv[2], 0, 0), len = strtoul(argv[3], 0, 0);
  if (len > 50000000) { puts("個數最多 50000000"); return 1; }
  FILE *f = fopen(argv[4], "r"); if (!f) { printf("打不開 %s\n", argv[4]); return 1; }
  static Goal w[64]; int nw = 0; char line[4096];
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
    for (int i = 2; i < np; i++) for (char *q = part[i]; q; ) {
      char *e = strstr(q, " 或 "); if (e) { *e = 0; e += strlen(" 或 "); }
      if (w[nw].na[i - 2] == 8) { puts("一格最多 8 個詞條"); return 1; }
      w[nw].name[i - 2][w[nw].na[i - 2]++] = find_name(trim(q)); q = e;
    }
    nw++;
  }
  if (!nw) { puts("沒有目標"); return 1; }
  uint32_t *a = stream(seed, from + len + 8);
  int any = 0; for (int t = 0; t < nw; t++) any |= w[t].mask;
  for (uint32_t o = from; o < from + len; o++) { if (!(any >> (a[o] >> 30) & 1)) continue; Jar was; for (int p = 0; p < 2; p++) {
    int c, n[3]; roll(p, a + o, &c, n);
    for (int t = 0; t < nw; t++) {
      if ((w[t].mask >> c & 1) && covers(&w[t], n, 3)) printf("HIT|%d|%s|%u|%s|%s|%s|%s\n", t + 1, p ? "舊" : "新", o, COL[c], NAMES[n[0]], NAMES[n[1]], NAMES[n[2]]);
    }
    Jar j; jar_roll(a + o, p, &j);
    if (!p) was = j; else if (!memcmp(j.name, was.name, j.n * sizeof *j.name)) continue;      /* 新池也出同一顆，就只列新池 */
    for (int t = 0; t < nw; t++) {
      if (!(w[t].mask >> j.color & 1) || w[t].n > j.n) continue;
      if (!covers(&w[t], j.name, j.n)) continue;
      printf("HIT|%d|%s|%u|%s", t + 1, p ? "壺舊" : "壺", o, COL[j.color]); for (int k = 0; k < j.n; k++) printf("|%s", NAMES[j.name[k]]); puts("");
    }
  } }
  return 0;
}
