/* SPDX-License-Identifier: GPL-3.0-only */
/* 把 core/ 的命令列工具合成一個 WebAssembly：第一個參數是工具名稱，其餘照原本用法。輸入檔改從標準輸入讀。 */
#include <stdio.h>
#include <string.h>
#include <pthread.h>
int solve_tool(int, char **), find_tool(int, char **), jar_tool(int, char **), deep_tool(int, char **), locate_tool(int, char **);
int pthread_create(pthread_t *t, const pthread_attr_t *a, void *(*fn)(void *), void *arg) { (void)t; (void)a; fn(arg); return 0; }
int pthread_join(pthread_t t, void **r) { (void)t; (void)r; return 0; }
FILE *web_open(const char *path, const char *mode) { (void)path; return mode[0] == 'r' ? stdin : 0; }
int main(int c, char **v) {
  if (c < 2) return 1;
  if (!strcmp(v[1], "solve")) return solve_tool(c - 1, v + 1);
  if (!strcmp(v[1], "find")) return find_tool(c - 1, v + 1);
  if (!strcmp(v[1], "jar")) return jar_tool(c - 1, v + 1);
  if (!strcmp(v[1], "deep")) return deep_tool(c - 1, v + 1);
  if (!strcmp(v[1], "scan_deep")) return locate_tool(c - 1, v + 1);
  return 1;
}
