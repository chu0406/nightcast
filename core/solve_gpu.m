/* SPDX-License-Identifier: GPL-3.0-only */
/* GPU (Metal) seed search.
   clang -O3 -fobjc-arc -framework Foundation -framework Metal solve_gpu.m -o solve_gpu */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#define main cpu_main
#include "solve.c"
#undef main
#include "msl.h"

#define CAP (1u << 20)
typedef struct { uint32_t base, window, c0, c1, c2, first; } Par;
static uint8_t bk[3][1 << 14];

static void make_buckets(void) {
  const Tab *x = &TB[pool][0];
  memset(bk, 0, sizeof bk);
  for (int k = 0; k < 3; k++) {
    uint64_t acc = 0, T = x->total;
    for (int i = 0; i < x->n; i++) {
      if (x->t[i].w && has(got[k].name, x->t[i].name)) {
        uint64_t a = ((acc << 32) + T - 1) / T, b = (((acc + x->t[i].w) << 32) + T - 1) / T;
        for (uint64_t q = a >> 18; q <= (b - 1) >> 18; q++) bk[k][q] = 1;
      }
      acc += x->t[i].w;
    }
  }
}

static id<MTLDevice> dev;
static id<MTLCommandQueue> queue;
static id<MTLComputePipelineState> pso;
static id<MTLBuffer> bbuf, obuf, sbuf;
#define MAXBATCH (1u << 16)

static void gpu_setup(void) {
  dev = MTLCreateSystemDefaultDevice();
  if (!dev) { puts("找不到 GPU"); exit(1); }
  NSMutableString *src = [NSMutableString stringWithFormat:@"#define CAP %uu\n", CAP];
  for (int i = 0; MSL_LINES[i]; i++) [src appendString:[NSString stringWithUTF8String:MSL_LINES[i]]];
  NSError *err = nil;
  id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
  if (!lib) { printf("Metal 編譯失敗：%s\n", err.localizedDescription.UTF8String); exit(1); }
  pso = [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"search"] error:&err];
  if (!pso) { printf("Metal 建立失敗：%s\n", err.localizedDescription.UTF8String); exit(1); }
  queue = [dev newCommandQueue];
  bbuf = [dev newBufferWithLength:sizeof bk options:MTLResourceStorageModeShared];
  obuf = [dev newBufferWithLength:(2 * (size_t)CAP + 1) * 4 options:MTLResourceStorageModeShared];
  sbuf = [dev newBufferWithLength:(size_t)MAXBATCH * 156 * 16 options:MTLResourceStorageModePrivate];
  if (!sbuf || !obuf) { puts("GPU 記憶體不足"); exit(1); }
}

/* run seeds [base, base+count); returns number of candidates, pairs in *hits */
static uint32_t gpu_run(uint32_t base, uint32_t count, uint32_t window, const uint32_t *color, const uint32_t **hits) {
  @autoreleasepool {
    Par p = {base, window, color[0], color[1], color[2], at_pos > at_span ? (uint32_t)(at_pos - at_span) : 0};
    *(uint32_t *)obuf.contents = 0;
    id<MTLCommandBuffer> cb = [queue commandBuffer];
    id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
    [e setComputePipelineState:pso];
    [e setBytes:&p length:sizeof p atIndex:0];
    [e setBuffer:bbuf offset:0 atIndex:1];
    [e setBuffer:obuf offset:0 atIndex:2];
    [e setBuffer:sbuf offset:0 atIndex:3];
    NSUInteger tg = MIN(pso.maxTotalThreadsPerThreadgroup, (NSUInteger)pso.threadExecutionWidth * 4);
    [e dispatchThreads:MTLSizeMake(count, 1, 1) threadsPerThreadgroup:MTLSizeMake(tg, 1, 1)];
    [e endEncoding];
    [cb commit];
    [cb waitUntilCompleted];
    if (cb.status != MTLCommandBufferStatusCompleted) {
      printf("\nGPU 執行失敗：%s\n", cb.error.localizedDescription.UTF8String); exit(1); }
  }
  const uint32_t *o = obuf.contents;
  if (o[0] > CAP) { puts("\n候選過多，請檢查輸入"); exit(1); }
  *hits = o + 1;
  return o[0];
}

/* GPU result must equal a plain CPU calculation on a few seeds */
static void self_test(void) {
  const uint32_t first = 1000, count = 64, window = 3000;
  uint32_t color[3] = {0, 1, 2};
  memset(bbuf.contents, 1, sizeof bk);  /* accept every effect: colours only */
  const uint32_t *h; uint32_t n = gpu_run(first, count, window, color, &h);
  uint32_t expect = 0; unsigned long long sum = 0, gsum = 0;
  for (uint32_t s = first; s < first + count; s++) {
    uint32_t *a = stream(s, window + 16);
    for (uint32_t o = 0; o < window; o++)
      if ((a[o] >> 30) == color[0] && (a[o+4] >> 30) == color[1] && (a[o+8] >> 30) == color[2]) {
        expect++; sum += (unsigned long long)s * 1000003u + o; }
    free(a);
  }
  for (uint32_t i = 0; i < n; i++) gsum += (unsigned long long)h[2*i] * 1000003u + h[2*i+1];
  if (n != expect || sum != gsum) { printf("GPU 自我檢查失敗（GPU %u / CPU %u）\n", n, expect); exit(1); }
  puts("GPU 自我檢查 OK（向量版）");
}

int main(int argc, char **argv) {
  B(0,0,T310); B(0,1,T210); B(0,2,T110); B(1,0,T300); B(1,1,T200); B(1,2,T100);
  const char *file = "抽到的遺物.txt";
  unsigned long long start = 0; int have_start = 0;
  setvbuf(stdout, 0, _IONBF, 0);
  for (int i = 1; i < argc; i++) {
    if (!strcmp(argv[i], "--window") && i + 1 < argc) window_len = strtoul(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--max") && i + 1 < argc) max_dist = strtoul(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--from") && i + 1 < argc) { start = strtoull(argv[++i], 0, 0); have_start = 1; }
    else if (!strcmp(argv[i], "--to") && i + 1 < argc) range_end = strtoull(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--at") && i + 1 < argc) at_pos = strtol(argv[++i], 0, 0);
    else if (!strcmp(argv[i], "--span") && i + 1 < argc) at_span = strtol(argv[++i], 0, 0);
    else file = argv[i];
  }
  if (window_len < 1 || window_len > 100000 || max_dist < 1 || max_dist > 1000000) { puts("--window 或 --max 超出範圍"); return 1; }
  load(file);
  if (ngot < 3) { puts("至少要輸入 3 顆遺物"); return 1; }
  gpu_setup();
  long keep = at_pos; at_pos = -1; self_test(); at_pos = keep;
  if (at_pos >= 0) window_len = (uint32_t)(at_pos + at_span + 1);
  make_buckets();
  memcpy(bbuf.contents, bk, sizeof bk);
  uint32_t color[3] = {(uint32_t)got[0].color, (uint32_t)got[1].color, (uint32_t)got[2].color};

  unsigned long long key = 1469598103934665603ull;
  const unsigned char *pb = (const unsigned char *)got;
  for (size_t i = 0; i < ngot * sizeof(R); i++) key = (key ^ pb[i]) * 1099511628211ull;
  key ^= window_len * 31ull + pool;
  key ^= (start * 1000003ull) ^ (range_end * 7919ull) ^ ((unsigned long long)(at_pos + 1) << 40) ^ ((unsigned long long)at_span << 24);
  unsigned long long begin = start;
  (void)have_start;
  unsigned long long k2 = 0, p2 = 0;
  FILE *f = fopen("progress_gpu.dat", "r");
  if (f) { if (fscanf(f, "%llx %llu", &k2, &p2) == 2 && k2 == key && p2 >= begin) { start = p2; printf("接續上次進度 %.1f%%\n", p2 / 42949672.96); } fclose(f); }

  printf("%s池，%d 顆遺物，查 %u 個位置，GPU：%s。按 Ctrl+C 可暫停。\n", pool ? "舊" : "新", ngot, window_len, dev.name.UTF8String);
  signal(SIGINT, on_int);
  unsigned long long next = start;
  uint32_t batch = 4096;
  double t0 = [NSDate date].timeIntervalSince1970, shown = t0;
  while (next < range_end && !quit) {
    unsigned long long left = range_end - next;
    uint32_t count = left < batch ? (uint32_t)left : batch;
    double a0 = [NSDate date].timeIntervalSince1970;
    const uint32_t *h; uint32_t n = gpu_run((uint32_t)next, count, window_len, color, &h);
    double a1 = [NSDate date].timeIntervalSince1970;
    for (uint32_t c = 0; c < n; c++) {
      uint32_t seed = h[2*c], o = h[2*c+1];
      uint32_t *a = stream(seed, o + 4 * ngot + 8);
      int i = 0;
      while (i < ngot && same(&got[i], a + o + 4 * i)) i++;
      free(a);
      if (i == ngot) {
        remove("progress_gpu.dat");
        uint32_t after = o + 4 * ngot;
        printf("\n找到了！種子 0x%08X，這批第一顆在位置 %u，抽完後在位置 %u\n", seed, o, after);
        printf("花費 %.1f 分鐘\n", (a1 - t0) / 60);
        report_targets(seed, after);
        return 0;
      }
    }
    next += count;
    /* keep each GPU job near 0.3 s so the screen stays responsive */
    if (a1 - a0 < 0.25 && batch < MAXBATCH) batch *= 2;
    else if (a1 - a0 > 0.6 && batch > 1024) batch /= 2;
    if (a1 - shown > 5 || quit) {
      shown = a1;
      if ((f = fopen("progress_gpu.dat", "w"))) { fprintf(f, "%llx %llu\n", key, next); fclose(f); }
      double rate = (next - start) / (a1 - t0);
      printf("\r已掃 %.2f%%，最多再 %.0f 分鐘   ", next / 42949672.96, ((double)range_end - next) / rate / 60); fflush(stdout);
    }
  }
  if (quit) { if ((f = fopen("progress_gpu.dat", "w"))) { fprintf(f, "%llx %llu\n", key, next); fclose(f); } puts("\n已暫停，再執行一次同樣的指令會接續。"); }
  else puts("\n全部掃完沒有吻合。請檢查輸入順序和新舊池，或用 --window 29952 再試。");
  return 2;
}
