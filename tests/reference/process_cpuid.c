/* Independent test-only x86-64 baseline CPU probe, not linked into ALTRA. */
#include <cpuid.h>
#include <stdint.h>
#include <stdio.h>
struct feature {const char *name; unsigned leaf, reg, bit;};
static const struct feature features[]={
 {"fpu",1,3,0},{"cx8",1,3,8},{"cmov",1,3,15},{"mmx",1,3,23},
 {"fxsr",1,3,24},{"sse",1,3,25},{"sse2",1,3,26},{"syscall",0x80000001,3,11},{"lm",0x80000001,3,29},
 {"sse3",1,2,0},{"ssse3",1,2,9},{"cx16",1,2,13},{"sse4_1",1,2,19},{"sse4_2",1,2,20},{"popcnt",1,2,23},
 {"xsave",1,2,26},{"osxsave",1,2,27},{"avx",1,2,28},{"fma",1,2,12},{"f16c",1,2,29},{"avx2",7,1,5},
 {"bmi1",7,1,3},{"bmi2",7,1,8},{"movbe",1,2,22},{"lahf_lm",0x80000001,2,0},{"lzcnt",0x80000001,2,5}};
static int has(struct feature f){
 unsigned a,b,c,d;
 if(!__get_cpuid_count(f.leaf,0,&a,&b,&c,&d))return 0;
 unsigned r[]={a,b,c,d};return (r[f.reg]>>f.bit)&1u;
}
int main(void){
 unsigned a,b,c,d;uint64_t xcr0=0;int have_xcr0=0;
 if(__get_cpuid(1,&a,&b,&c,&d) && (c&(1u<<27))){
     /* XGETBV only when CPUID.OSXSAVE says OS supports XGETBV. */
     unsigned lo,hi;__asm__ volatile("xgetbv":"=a"(lo),"=d"(hi):"c"(0));
     xcr0=((uint64_t)hi<<32)|lo;have_xcr0=1;
 }
 printf("{\"schema\":1,\"present_features\":[");
 int first=1;
 for(unsigned i=0;i<sizeof(features)/sizeof(features[0]);i++)if(has(features[i])){
   printf("%s\"%s\"",first?"":",",features[i].name);first=0;
 }
 printf("],\"xcr0\":");
 if(have_xcr0)printf("%llu",(unsigned long long)xcr0);else printf("null");
 puts("}");return 0;
}
