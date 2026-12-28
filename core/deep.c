/* SPDX-License-Identifier: GPL-3.0-only */
/* 深夜（暗淡情景）遺物。規則在 PS5 上驗證過：
   1 個亂數抽大小（收藏家一定是大，但一樣用掉 1 個）、1 個抽強弱組合、1 個抽顏色與外形，
   每條正面詞條各 1 個（同群組排除），正面全部抽完後每條強詞條各 1 個負面效果（不重複）。
   用法：
     deep dump 種子 jar|board 位置 個數            從這個位置連續買
     deep used 種子 位置 個數
     deep find 種子 起始位置 個數 目標.txt
   目標每行：深夜 | 顏色 | 詞條 | 詞條 | 詞條 | 不要: 負面, 負面     （詞條 1～3 條；「不要」可省略） */
#define main solve_main
#include "solve.c"
#undef main
#include "deep_data.h"
typedef struct { int size, color, shape, n, ns, e[3], strong[3], c[3], used; } Deep;
static const char *SHAPE[3] = {"水晶", "巢狀", "樹枝"}, *SIZE[4] = {"", "小", "中", "大"};
static int pickw(const DE *t, uint32_t u, const int *ban, int nb) {
  uint64_t tot = 0; for (int i = 0; t[i].w; i++) { int s = 0; for (int k = 0; k < nb; k++) s |= t[i].g == ban[k]; if (!s) tot += t[i].w; }
  uint32_t x = (uint64_t)u * tot >> 32;
  for (int i = 0; t[i].w; i++) { int s = 0; for (int k = 0; k < nb; k++) s |= t[i].g == ban[k]; if (s) continue; if (x < (uint32_t)t[i].w) return i; x -= t[i].w; }
  return 0;
}
static int cut(uint32_t u, const int *w) { int tot = 0, i; for (i = 0; w[i]; i++) tot += w[i]; int x = (uint64_t)u * tot >> 32; for (i = 0; x >= w[i]; i++) x -= w[i]; return i; }
static void deep_roll(const uint32_t *a, int board, Deep *d) {
  static const int WS[] = {100,500,400,0}, W1[] = {100,100,0}, W2[] = {300,500,200,0}, W3[] = {400,300,200,100,0};
  int q = 0; d->size = board ? 3 : cut(a[q], WS) + 1; q++;
  d->ns = cut(a[q++], d->size == 1 ? W1 : d->size == 2 ? W2 : W3); d->n = d->size;
  int k = (uint64_t)a[q++] * 12 >> 32; d->color = k / 3; d->shape = k % 3;
  int ban[3];
  for (int i = 0; i < d->n; i++) { d->strong[i] = i < d->ns; const DE *t = d->strong[i] ? DS : DW; d->e[i] = pickw(t, a[q++], ban, i); ban[i] = t[d->e[i]].g; }
  for (int i = 0; i < d->ns; i++) { d->c[i] = pickw(DC, a[q++], ban, i); ban[i] = DC[d->c[i]].g; }
  d->used = q;
}
static const char *dname(const Deep *d, int i) { return (d->strong[i] ? DS : DW)[d->e[i]].name; }
static void show(const char *tag, uint32_t o, const Deep *d) {
  printf("%s|%u|%s|%s|%s|", tag, o, SIZE[d->size], COL[d->color], SHAPE[d->shape]);
  for (int i = 0; i < d->n; i++) printf("%s%s%s%s%s", i ? "／" : "", dname(d, i), i < d->ns ? "（" : "", i < d->ns ? DC[d->c[i]].name : "", i < d->ns ? "）" : "");
  printf("|%d\n", d->used);
}
#ifndef DEEP_LIB
/* 寫的是完整詞條名稱就只比對那一條，否則才用「包含這幾個字」比對 */
static int exact(const DE *t, const char *s) { for (int i = 0; t[i].w; i++) if (!strcmp(t[i].name, s)) return 1; return 0; }
static int match(const char *name, const char *s, int ex) { return ex ? !strcmp(name, s) : !!strstr(name, s); }
int main(int argc, char **argv) {
  if (argc == 6 && !strcmp(argv[1], "dump")) {
    uint32_t p = strtoul(argv[4], 0, 0), n = strtoul(argv[5], 0, 0), *a = stream(strtoul(argv[2], 0, 0), p + n * 9 + 16);
    for (uint32_t i = 0; i < n; i++) { Deep d; deep_roll(a + p, !strcmp(argv[3], "board"), &d); show("R", p, &d); p += d.used; }
    return 0;
  }
  if (argc == 5 && !strcmp(argv[1], "used")) {    /* 每個位置在小壺買一顆會用掉幾個亂數 */
    uint32_t p = strtoul(argv[3], 0, 0), n = strtoul(argv[4], 0, 0), *a = stream(strtoul(argv[2], 0, 0), p + n + 16);
    for (uint32_t i = 0; i < n; i++) { Deep d; deep_roll(a + p + i, 0, &d); putchar('0' + d.used); }
    putchar('\n'); return 0;
  }
  if (argc != 6 || strcmp(argv[1], "find")) { puts("用法見檔案開頭"); return 1; }
  uint32_t from = strtoul(argv[3], 0, 0), len = strtoul(argv[4], 0, 0); if (len > 50000000) len = 50000000;
  FILE *f = fopen(argv[5], "r"); if (!f) { puts("打不開目標檔"); return 1; }
  struct { int mask, n, nb; char w[3][160], bad[24][100];  int wx[3], bx[24]; } t[32]; int nt = 0; char line[2048];
  while (fgets(line, sizeof line, f) && nt < 32) {
    char *s = trim(line), *part[8]; int np = 0; if (strncmp(s, "深夜", strlen("深夜"))) continue;
    for (char *p = strtok(s, "|"); p && np < 8; p = strtok(0, "|")) part[np++] = trim(p);
    memset(&t[nt], 0, sizeof t[nt]); if (np < 3) { puts("這行格式不對"); return 1; }
    for (int c = 0; c < 4; c++) if (strstr(part[1], COL[c])) t[nt].mask |= 1 << c;
    if (strstr(part[1], "任意")) t[nt].mask = 15;
    if (!t[nt].mask) { printf("顏色不對：%s\n", part[1]); return 1; }
    for (int i = 2; i < np; i++) {
      if (!strncmp(part[i], "不要", strlen("不要"))) { char *b = strpbrk(part[i], ":"); if (!b) { puts("「不要」後面要有半形冒號 :"); return 1; }
        for (char *p = strtok(b + 1, ","); p && t[nt].nb < 24; p = strtok(0, ",")) { char *z = trim(p); int ok = 0; for (int k = 0; DC[k].w; k++) ok |= !!strstr(DC[k].name, z); if (!ok) { printf("沒有這個負面效果：%s\n", z); return 1; } t[nt].bx[t[nt].nb] = exact(DC, z); snprintf(t[nt].bad[t[nt].nb++], 100, "%s", z); } }
      else if (t[nt].n < 3) { int ok = 0; for (int k = 0; DS[k].w; k++) ok |= !!strstr(DS[k].name, part[i]); for (int k = 0; DW[k].w; k++) ok |= !!strstr(DW[k].name, part[i]);
        if (!ok) { printf("沒有這個深夜詞條：%s\n", part[i]); return 1; } t[nt].wx[t[nt].n] = exact(DS, part[i]) || exact(DW, part[i]); snprintf(t[nt].w[t[nt].n++], 160, "%s", part[i]); }
    }
    nt++;
  }
  if (!nt) { puts("沒有深夜目標"); return 1; }
  uint32_t *a = stream(strtoul(argv[2], 0, 0), from + len + 16);
  for (uint32_t o = from; o < from + len; o++) for (int board = 0; board < 2; board++) {
    Deep d; deep_roll(a + o, board, &d);
    if (board) { Deep j; deep_roll(a + o, 0, &j); if (j.size == 3) continue; }   /* 小壺也出同一顆，就只列小壺 */
    for (int k = 0; k < nt; k++) {
      if (!(t[k].mask >> d.color & 1)) continue; int hit = 0, bad = 0;
      for (int w = 0; w < t[k].n; w++) for (int i = 0; i < d.n; i++) if (match(dname(&d, i), t[k].w[w], t[k].wx[w])) { hit++; break; }
      for (int b = 0; b < t[k].nb; b++) for (int i = 0; i < d.ns; i++) bad |= match(DC[d.c[i]].name, t[k].bad[b], t[k].bx[b]);
      if (hit < t[k].n || bad) continue;
      char tag[64]; snprintf(tag, 64, "HIT|%d|%s", k + 1, board ? "收藏家" : d.size == 3 ? "皆可" : "小壺"); show(tag, o, &d);
    }
  }
  return 0;
}
#endif
