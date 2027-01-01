/* SPDX-License-Identifier: GPL-3.0-only */
/* 用 Mac 的顯示卡找種子，規則、輸入格式和 scan.c 相同。
   用法：gpu 種類 遺物.txt
   準備好後印「READY 處理器每秒幾個」，接著從標準輸入每次讀一行「種子起 種子迄 位置起 位置迄」，
   掃完印 FOUND 種子 第一顆位置 抽完後位置（可能多行），最後一行 END。顯示卡不能用就印 FAIL 原因並結束。 */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#undef check
#undef verify
#undef require
#define SCAN_LIB
#include "scan.c"
#include "gpu_shader.h"

static void fail(NSString *why) { printf("FAIL %s\n", [why stringByReplacingOccurrencesOfString:@"\n" withString:@" "].UTF8String); exit(1); }
static double now(void) { return [NSProcessInfo processInfo].systemUptime; }

static id<MTLDevice> dev; static id<MTLCommandQueue> queue; static id<MTLComputePipelineState> pipe_; static id<MTLBuffer> cbuf, nbuf, hbuf;
static void setup(void) {                                       /* 依目前的 C、NC 編譯 */
  NSError *e = nil; id<MTLLibrary> lib = [dev newLibraryWithSource:[NSString stringWithUTF8String:shader()] options:nil error:&e];
  if (!lib) fail([@"編譯失敗：" stringByAppendingString:e.localizedDescription ?: @""]);
  pipe_ = [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"scan"] error:&e];
  if (!pipe_) fail([@"建立失敗：" stringByAppendingString:e.localizedDescription ?: @""]);
  pack(cbuf.contents);
}

/* 掃 count 個種子，候選用完整規則核對，符合就印 FOUND。size：同時開幾個執行緒 */
static int quiet;                                               /* 自我檢查時不印範例的答案 */
static void batch(uint32_t seed, uint32_t count, uint32_t lo, uint32_t hi, uint32_t size) {
  uint32_t n;
  @autoreleasepool {
    Job j = {seed, lo, hi, NC, size < count ? size : count, count};
    *(uint32_t *)nbuf.contents = 0;
    id<MTLCommandBuffer> b = [queue commandBuffer]; id<MTLComputeCommandEncoder> e = [b computeCommandEncoder];
    [e setComputePipelineState:pipe_]; [e setBytes:&j length:sizeof j atIndex:0]; [e setBuffer:cbuf offset:0 atIndex:1]; [e setBuffer:nbuf offset:0 atIndex:2]; [e setBuffer:hbuf offset:0 atIndex:3];
    [e dispatchThreads:MTLSizeMake(j.size, 1, 1) threadsPerThreadgroup:MTLSizeMake(MIN((NSUInteger)64, pipe_.maxTotalThreadsPerThreadgroup), 1, 1)];
    [e endEncoding]; [b commit]; [b waitUntilCompleted];
    if (b.status != MTLCommandBufferStatusCompleted) fail([@"執行失敗：" stringByAppendingString:b.error.localizedDescription ?: @""]);
    n = *(uint32_t *)nbuf.contents;
  }
  if (n > KEEP) {                                               /* 記不下：丟掉的可能就是正確答案，切成兩半重算。先切種子，再切位置 */
    if (count > 1) { batch(seed, count / 2, lo, hi, size); batch(seed + count / 2, count - count / 2, lo, hi, size); }
    else if (lo < hi) { uint32_t m = lo + (hi - lo) / 2; batch(seed, 1, lo, m, size); batch(seed, 1, m + 1, hi, size); }
    else fail(@"候選太多");
    return;
  }
  const uint32_t *h = hbuf.contents;
  for (uint32_t i = 0; i < n; i++) {
    uint32_t *a = stream(h[2 * i], h[2 * i + 1] + TOT + 16); int len = all(a + h[2 * i + 1]); free(a);
    if (len && quiet) nfound++; else if (len) report(h[2 * i], h[2 * i + 1], len);
  }
}

/* 用一組已知答案測顯示卡，算不對就不用，免得漏掉種子 */
static void self_test(void) {
  char t[] = "黃 | 【學者】減緩技藝進行率的下降幅度\n紅 | 強化荊棘的魔法 | 不包含自己，提升周圍我方人物的精力恢復速度 | 集中力＋２\n"
             "綠 | 出擊時，武器戰技改為「風暴足」 ※僅限能使用的武器類別\n紅 | 對陷入凍傷的敵人，能強化攻擊\n綠 | 出擊時，會持有「雷油脂」 | 自然累積絕活量表＋３\n";
  int keep = K; FILE *f = fmemopen(t, strlen(t), "r"); K = JN;
  if (!f || read_relics(f)) fail(@"自我檢查讀不到範例");
  fclose(f); prepare_all(); setup(); nfound = 0; quiet = 1; batch(0xC687D700u, 256, 0, 5000, 64); quiet = 0;
  if (nfound != 1) fail(@"算出來的答案不對");
  K = keep; NW = NC = TOT = 0; nfound = 0;
}

/* 一直從標準輸入拿工作：掃一批並回傳每秒幾個。工作沒了就結束程式 */
static uint32_t per = 8192;
static double step(uint32_t size) {
  static unsigned long long a, b; static unsigned lo, hi;
  while (a >= b) {
    char line[256]; if (!fgets(line, sizeof line, stdin) || sscanf(line, "%llu %llu %u %u", &a, &b, &lo, &hi) != 4 || hi < lo) exit(0);
    nfound = 0; if (a >= b) puts("END");
  }
  uint32_t n = b - a < per ? (uint32_t)(b - a) : per; double t = now(); batch((uint32_t)a, n, lo, hi, size); double d = now() - t;
  a += n; if (nfound) a = b;
  if (a >= b) puts("END");
  if (n == per) { if (d < .12 && per < 1u << 22) per *= 2; else if (d > .35 && per > 4096) per /= 2; }      /* 每批短一點，畫面才不會卡 */
  return n / d;
}
/* 每批大小穩定後，掃兩批取快的 */
static double speed(uint32_t size) {
  uint32_t p; do { p = per; step(size); } while (per > p);
  double x = step(size), y = step(size); return x > y ? x : y;
}

int main(int c, char **v) {
  setvbuf(stdout, 0, _IONBF, 0);
  deep_init(); B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100);
  K = -1; if (c == 3) for (int k = 0; k < KINDS; k++) if (!strcmp(v[1], KIND[k])) K = k;
  if (K < 0) { puts("用法見檔案開頭"); return 1; }
  dev = MTLCreateSystemDefaultDevice(); if (!dev) fail(@"找不到顯示卡");
  queue = [dev newCommandQueue];
  cbuf = [dev newBufferWithLength:sizeof(GCon) * 64 options:MTLResourceStorageModeShared];
  nbuf = [dev newBufferWithLength:4 options:MTLResourceStorageModeShared];
  hbuf = [dev newBufferWithLength:8 * KEEP options:MTLResourceStorageModeShared];
  if (!queue || !cbuf || !nbuf || !hbuf) fail(@"記憶體不足");
  self_test();
  FILE *f = fopen(v[2], "r"); if (!f) { puts("打不開檔案"); return 1; }
  if (read_relics(f)) return 1;
  fclose(f); printf("BITS %.0f\n", prepare_all()); setup();
  /* 有些電腦的顯示卡比處理器慢，先量處理器一個核心的速度，讓 app.py 比較 */
  next_seed = 0; SB = 8192; LO = 0; HI = 5000; double t = now(); job(0); double cpu = 8192 / (now() - t) * MAX(1, ncpu() * .7); nfound = 0;
  printf("READY %.0f\n", cpu);
  /* 同時開幾個執行緒最快，每種顯示卡不一樣，所以邊找邊試（試的時候也是在找）：往上加、往下減，用最快的，每分鐘重試一次 */
  static const uint32_t SIZES[] = {256, 384, 512, 640, 768, 1024, 1280, 1536, 2048, 3072, 4096, 8192, 16384, 32768, 65536}; const int NS_ = sizeof SIZES / sizeof *SIZES;
  for (int at = 6;;) {
    int best = at; double top = speed(SIZES[at]);
    for (int d = 1; d >= -1; d -= 2) for (int i = at + d; i >= 0 && i < NS_ && (d > 0 || best <= at); i += d) {
      double r = speed(SIZES[i]); if (r > top) { top = r; best = i; } else if (r < top * .9) break; }
    at = best; fprintf(stderr, "size %u per %u: %.2fM/s\n", SIZES[at], per, top / 1e6);
    for (double end = now() + 60; now() < end;) step(SIZES[at]);
  }
}
