/* SPDX-License-Identifier: GPL-3.0-only */
/* 深夜（暗淡情景）遺物。規則在 PS5 上驗證過：
   1 個亂數抽大小（收藏家一定是大，但一樣用掉 1 個）、1 個抽強弱組合、1 個抽顏色與外形，
   每條正面詞條各 1 個（同群組排除），正面全部抽完後每條強詞條各 1 個負面效果（不重複）。
   用法：
     deep dump 種子 jar|board|jar-old|board-old 位置 個數    從這個位置連續買（old＝舊池，有「至 1.02」小字）
     deep used 種子 位置 個數
     deep find 種子 起始位置 個數 目標.txt
   目標每行：深夜 | 顏色 | 詞條 | 詞條 | 詞條 | 不要: 負面, 負面     （詞條 1～3 條，一格可以寫「A 或 B」；「不要」可省略） */
#define main solve_main
#include "solve.c"
#undef main
#include "deep_data.h"
typedef struct { int size, color, shape, n, ns, e[3], strong[3], c[3], used; } Deep;
static const char *SHAPE[3] = {"水晶", "巢狀", "樹枝"}, *SIZE[4] = {"", "小", "中", "大"};
enum { BOARD_BIT = 1, OLD_BIT = 2 };                  /* 在哪裡買：收藏家、舊池 */
static const char *SHOP[4] = {"jar", "board", "jar-old", "board-old"};
static Tab DT[4];                 /* 強、弱、負、舊池的弱；用查表加速，結果和逐項累加相同 */
static void deep_init(void) {
  static E buf[4][400]; int m = 0; const DE *t[3] = {DS, DW, DC};
  for (int k = 0; k < 3; k++) { int n = 0; for (; t[k][n].w; n++) buf[k][n].w = t[k][n].w, buf[k][n].compat = 1000000 + t[k][n].g, buf[k][n].name = n; build(&DT[k], buf[k], n); }
  for (int i = 0; DW[i].w; i++) if (DWO[i]) { buf[3][m] = buf[1][i]; buf[3][m++].w = DWO[i]; }      /* name 仍是 DW 的編號 */
  build(&DT[3], buf[3], m);
}
static int cut(uint32_t u, const int *w) { int tot = 0, i; for (i = 0; w[i]; i++) tot += w[i]; int x = (uint64_t)u * tot >> 32; for (i = 0; x >= w[i]; i++) x -= w[i]; return i; }
static void deep_roll(const uint32_t *a, int shop, Deep *d) {
  static const int WS[] = {100,500,400,0}, W1[] = {100,100,0}, W2[] = {300,500,200,0}, W3[] = {400,300,200,100,0};
  int q = 0; d->size = shop & BOARD_BIT ? 3 : cut(a[q], WS) + 1; q++;
  d->ns = cut(a[q++], d->size == 1 ? W1 : d->size == 2 ? W2 : W3); d->n = d->size;
  int k = (uint64_t)a[q++] * 12 >> 32; d->color = k / 3; d->shape = k % 3;
  int ban[3];
  for (int i = 0; i < d->n; i++) { d->strong[i] = i < d->ns; const Tab *t = &DT[d->strong[i] ? 0 : shop & OLD_BIT ? 3 : 1]; int x = draw(t, a[q++], ban, i); ban[i] = t->gid[x]; d->e[i] = t->t[x].name; }
  for (int i = 0; i < d->ns; i++) { d->c[i] = draw(&DT[2], a[q++], ban, i); ban[i] = DT[2].gid[d->c[i]]; }
  d->used = q;
}
/* 同一個位置，新舊池抽到完全一樣的遺物（大小、強弱、顏色和負面效果本來就相同） */
static inline int deep_same(const Deep *x, const Deep *y) { for (int i = 0; i < x->n; i++) if (x->e[i] != y->e[i]) return 0; return 1; }
/* 表裡有同名的兩筆（湧綠結晶露滴），所以比名稱不比編號 */
static inline int same_entry(const DE *t, int i, int j) { return i == j || !strcmp(t[i].name, t[j].name); }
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
#ifdef TOOL                       /* 網頁版把各個工具合成一個檔，main 改用別的名字（web/build.py） */
#define main TOOL
#endif
int main(int argc, char **argv) {
  deep_init();
  if (argc == 6 && !strcmp(argv[1], "dump")) {
    uint32_t p = strtoul(argv[4], 0, 0), n = strtoul(argv[5], 0, 0), *a = stream(strtoul(argv[2], 0, 0), p + n * 9 + 16); int shop = -1;
    for (int k = 0; k < 4; k++) if (!strcmp(argv[3], SHOP[k])) shop = k;
    if (shop < 0) { puts("用法見檔案開頭"); return 1; }
    for (uint32_t i = 0; i < n; i++) { Deep d; deep_roll(a + p, shop, &d); show("R", p, &d); p += d.used; }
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
  static struct { int mask, n, nb, na[3]; char w[3][8][160], bad[24][100]; int wx[3][8], bx[24]; } t[64]; int nt = 0; char line[4096];
  while (fgets(line, sizeof line, f) && nt < 64) {
    char *s = trim(line), *part[8]; int np = 0; if (strncmp(s, "深夜", strlen("深夜"))) continue;
    for (char *p = strtok(s, "|"); p && np < 8; p = strtok(0, "|")) part[np++] = trim(p);
    memset(&t[nt], 0, sizeof t[nt]); if (np < 3) { puts("這行格式不對"); return 1; }
    for (int c = 0; c < 4; c++) if (strstr(part[1], COL[c])) t[nt].mask |= 1 << c;
    if (strstr(part[1], "任意")) t[nt].mask = 15;
    if (!t[nt].mask) { printf("顏色不對：%s\n", part[1]); return 1; }
    for (int i = 2; i < np; i++) {
      if (!strncmp(part[i], "不要", strlen("不要"))) { char *b = strpbrk(part[i], ":"); if (!b) { puts("「不要」後面要有半形冒號 :"); return 1; }
        for (char *p = strtok(b + 1, ","); p && t[nt].nb < 24; p = strtok(0, ",")) { char *z = trim(p); int ok = 0; for (int k = 0; DC[k].w; k++) ok |= !!strstr(DC[k].name, z); if (!ok) { printf("沒有這個負面效果：%s\n", z); return 1; } t[nt].bx[t[nt].nb] = exact(DC, z); snprintf(t[nt].bad[t[nt].nb++], 100, "%s", z); } }
      else if (t[nt].n < 3) { int z = t[nt].n++;
        for (char *q = part[i]; q; ) {
          char *e = strstr(q, " 或 "); if (e) { *e = 0; e += strlen(" 或 "); } q = trim(q);
          int ok = 0, m = t[nt].na[z]; for (int k = 0; DS[k].w; k++) ok |= !!strstr(DS[k].name, q); for (int k = 0; DW[k].w; k++) ok |= !!strstr(DW[k].name, q);
          if (!ok) { printf("沒有這個深夜詞條：%s\n", q); return 1; } if (m == 8) { puts("一格最多 8 個詞條"); return 1; }
          t[nt].wx[z][m] = exact(DS, q) || exact(DW, q); snprintf(t[nt].w[z][m], 160, "%s", q); t[nt].na[z]++; q = e; } }
    }
    nt++;
  }
  if (!nt) { puts("沒有深夜目標"); return 1; }
  static uint8_t ok[64][3][2][400], no[64][400];                /* 先算好每個詞條符不符合，後面只查表 */
  for (int k = 0; k < nt; k++) {
    for (int w = 0; w < t[k].n; w++) for (int m = 0; m < t[k].na[w]; m++) for (int s = 0; s < 2; s++) { const DE *q = s ? DS : DW; for (int i = 0; q[i].w; i++) ok[k][w][s][i] |= match(q[i].name, t[k].w[w][m], t[k].wx[w][m]); }
    for (int b = 0; b < t[k].nb; b++) for (int i = 0; DC[i].w; i++) no[k][i] |= match(DC[i].name, t[k].bad[b], t[k].bx[b]);
  }
  uint32_t *a = stream(strtoul(argv[2], 0, 0), from + len + 16);
  int any = 0; for (int k = 0; k < nt; k++) any |= t[k].mask;
  for (uint32_t o = from; o < from + len; o++) { if (!(any >> (a[o + 2] >> 30) & 1)) continue; Deep was[2]; for (int shop = 0; shop < 4; shop++) {
    int board = shop & BOARD_BIT; if (board && cut(a[o], (const int[]){100, 500, 400, 0}) == 2) continue;      /* 小壺也出同一顆，就只列小壺 */
    if (shop & OLD_BIT && was[board].ns == was[board].n) continue;                                             /* 沒有弱詞條，新舊池一定相同 */
    Deep d; deep_roll(a + o, shop, &d);
    if (!(shop & OLD_BIT)) was[board] = d; else if (deep_same(&d, &was[board])) continue;                      /* 新池也出同一顆，就只列新池 */
    for (int k = 0; k < nt; k++) {
      if (!(t[k].mask >> d.color & 1)) continue; int hit = 1, bad = 0, m[3] = {0};
      for (int w = 0; w < t[k].n && hit; w++) { for (int i = 0; i < d.n; i++) m[w] |= ok[k][w][d.strong[i]][d.e[i]] << i; hit = m[w] != 0; }
      for (int i = 0; i < d.ns; i++) bad |= no[k][d.c[i]];
      if (!hit || bad || !assign(m, t[k].n, 0)) continue;
      char tag[64]; snprintf(tag, 64, "HIT|%d|%s%s", k + 1, board ? "收藏家" : d.size == 3 ? "皆可" : "小壺", shop & OLD_BIT ? "舊" : ""); show(tag, o, &d);
    }
  } }
  return 0;
}
#endif
