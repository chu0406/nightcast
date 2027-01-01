/* SPDX-License-Identifier: GPL-3.0-only */
/* 小壺的普通「情景原石」。old：舊池，有「至 1.02」小字。規則在 PS5 上驗證過：
   1 個亂數抽顏色×外形×大小（小 45%、中 35%、大 20%），接著每條詞條各 1 個（同群組排除）。
   詞條表和收藏家相同：大＝310、210、110，中＝210、110，小＝110；舊池換成 300、200、100。要先引入 solve.c 並建好 TB。 */
typedef struct { int color, shape, n, name[3]; } Jar;
static int jar_size(uint32_t u) { int f = (int)(((uint64_t)u * 1200) >> 32) % 100; return f < 45 ? 1 : f < 80 ? 2 : 3; }
static void jar_roll(const uint32_t *a, int old, Jar *r) {
  int g = (int)(((uint64_t)a[0] * 1200) >> 32) / 100, used[3];
  r->color = g / 3; r->shape = g % 3; r->n = jar_size(a[0]);
  for (int j = 0; j < r->n; j++) {
    int s = 3 - r->n + j, i = draw(&TB[old][s], a[1 + j], used, j);
    used[j] = TB[old][s].gid[i]; r->name[j] = TB[old][s].t[i].name;
  }
}
