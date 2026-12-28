/* SPDX-License-Identifier: GPL-3.0-only */
/* 加速版掃描（需要支援 AVX-512 的 x86-64 Linux）：一次算 16 個種子。
   用法：scan_avx512 遺物.txt 種子起 種子迄 位置起 位置迄 [0新池|1舊池]
   輸出：FOUND 種子 第一顆的位置，或 NONE */
#define main old_main
#include "solve.c"
#undef main
#include <immintrin.h>
typedef __m512i Z;
static uint32_t LO=4000,HI=6000; static uint32_t rl[3],rn[3];
static unsigned long long A0,B0; static atomic_int nf;
static inline Z rec4(Z a,Z b,Z c,Z d,Z m){
  Z x=_mm512_ternarylogic_epi32(a,_mm512_bslli_epi128(a,1),_mm512_bsrli_epi128(c,1),0x96);
  return _mm512_ternarylogic_epi32(x,_mm512_and_si512(_mm512_srli_epi32(b,11),m),_mm512_slli_epi32(d,18),0x96);
}
static void*work(void*v){(void)v;
  uint32_t end=HI+4*ngot+8, nb=(end/4+2+155)/156; Z*r=aligned_alloc(64,(size_t)nb*156*64*4+64);
  const Z m=_mm512_broadcast_i32x4(_mm_set_epi32(0xbffffff6,0xbffaffff,0xddfecb7f,0xdfffffef));
  Z col=_mm512_set1_epi32(got[0].color); Z L[3],N[3];for(int k=0;k<3;k++){L[k]=_mm512_set1_epi32(rl[k]);N[k]=_mm512_set1_epi32(rn[k]);}
  size_t tot=(size_t)nb*156;
  while(!nf&&!quit){unsigned long long b0=atomic_fetch_add(&next_seed,4096); if(b0>=B0)break;
   for(unsigned long long b=b0;b<b0+4096&&!quit;b+=16){
    Z p=_mm512_add_epi32(_mm512_set1_epi32((uint32_t)b),_mm512_set_epi32(15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0));
    Z q[4]; Z mul=_mm512_set1_epi32(1812433253);
    Z first=p,in=_mm512_and_si512(p,_mm512_set1_epi32(1));
    for(int i=0;i<156;i++){
      for(int k=0;k<4;k++){ if(i|k) p=_mm512_add_epi32(_mm512_mullo_epi32(mul,_mm512_xor_si512(p,_mm512_srli_epi32(p,30))),_mm512_set1_epi32(4*i+k)); q[k]=p; }
      if(!i){ in=_mm512_xor_si512(in,_mm512_and_si512(q[3],_mm512_set1_epi32(0x13c9e684)));
        for(int s=16;s;s>>=1) in=_mm512_xor_si512(in,_mm512_srli_epi32(in,s));
        q[0]=_mm512_xor_si512(first,_mm512_andnot_si512(in,_mm512_set1_epi32(1))); }
      Z a=_mm512_unpacklo_epi32(q[0],q[1]),bb=_mm512_unpackhi_epi32(q[0],q[1]),c=_mm512_unpacklo_epi32(q[2],q[3]),d=_mm512_unpackhi_epi32(q[2],q[3]);
      /* lane j of result t = seeds 4j+t */
      r[i]=_mm512_unpacklo_epi64(a,c); r[tot+i]=_mm512_unpackhi_epi64(a,c); r[2*tot+i]=_mm512_unpacklo_epi64(bb,d); r[3*tot+i]=_mm512_unpackhi_epi64(bb,d);
    }
    for(int g=0;g<4;g++){ Z*x=r+g*tot; 
      /* first block overwrites state in place, later blocks run linearly */
      Z c=x[154],d=x[155];
      for(int i=0;i<156;i++){Z t=rec4(x[i],x[(i+122)%156],c,d,m);x[i]=t;c=d;d=t;}
      for(size_t i=156;i<tot;i++){Z t=rec4(x[i-156],x[i-34],c,d,m);x[i]=t;c=d;d=t;}
      uint32_t pc=0;
      for(uint32_t i=LO/4;i<=HI/4+1;i++){Z v=x[i];
        uint32_t e=0;for(int k=0;k<3;k++)e|=_mm512_cmplt_epu32_mask(_mm512_sub_epi32(v,L[k]),N[k]);
        uint32_t cc=_mm512_cmpeq_epi32_mask(_mm512_srli_epi32(v,30),col);
        uint32_t M=(cc&(e>>1)&0x7777), M2=(pc>>3)&e&0x1111; pc=cc;
        if(M|M2){
          uint32_t h=M; while(h){int z=__builtin_ctz(h);h&=h-1;int l=z>>2;uint32_t o=i*4+(z&3);const uint32_t*w=(uint32_t*)x;
            int n=0;for(;n<ngot;n++){uint32_t t[4];for(int k=0;k<4;k++){uint32_t P=o+4*n+k;t[k]=w[(P>>2)*16+l*4+(P&3)];}if(!same(&got[n],t))break;}
            if(n==ngot){printf("FOUND 0x%08X %u\n",(uint32_t)b+4*l+g,o);nf++;}}
          h=M2; while(h){int z=__builtin_ctz(h);h&=h-1;int l=z>>2;uint32_t o=i*4-1;const uint32_t*w=(uint32_t*)x;
            int n=0;for(;n<ngot;n++){uint32_t t[4];for(int k=0;k<4;k++){uint32_t P=o+4*n+k;t[k]=w[(P>>2)*16+l*4+(P&3)];}if(!same(&got[n],t))break;}
            if(n==ngot){printf("FOUND 0x%08X %u\n",(uint32_t)b+4*l+g,o);nf++;}}
        }}
    }}}
  return 0;}
int main(int c,char**v){(void)c;B(0,0,T310);B(0,1,T210);B(0,2,T110);B(1,0,T300);B(1,1,T200);B(1,2,T100);
  setvbuf(stdout,0,_IONBF,0);load(v[1]);A0=strtoull(v[2],0,0);B0=strtoull(v[3],0,0);LO=atoi(v[4]);HI=atoi(v[5]);if(c>6)pool=atoi(v[6]);
  const Tab*x=&TB[pool][0];uint64_t acc=0,T=x->total;int k=0;
  for(int i=0;i<x->n;i++){if(x->t[i].w&&has(got[0].name,x->t[i].name)&&k<3){uint64_t a=((acc<<32)+T-1)/T,b=(((acc+x->t[i].w)<<32)+T-1)/T;rl[k]=a;rn[k++]=b-a;}acc+=x->t[i].w;}
  next_seed=A0&~4095ull;int nt=ncpu();if(nt>64)nt=64;pthread_t t[64];for(int i=0;i<nt;i++)pthread_create(&t[i],0,work,0);for(int i=0;i<nt;i++)pthread_join(t[i],0);
  if(!nf)puts("NONE");return 0;}
