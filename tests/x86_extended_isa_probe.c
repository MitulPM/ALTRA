/* Independent public glibc feature macros; test consumer only. */
#include <stdio.h>
#include <sys/platform/x86.h>
#define B(v) ((v) ? "true" : "false")
#define ROW(label, feature, separator) printf("%s\"%s\":{\"present\":%s,\"active\":%s}",separator,label,B(CPU_FEATURE_PRESENT(feature)),B(CPU_FEATURE_ACTIVE(feature)))
int main(void){
    printf("{");
    ROW("avx",AVX,"");ROW("avx2",AVX2,",");
    ROW("avx512f",AVX512F,",");ROW("avx512dq",AVX512DQ,",");
    ROW("avx512bw",AVX512BW,",");ROW("avx512vl",AVX512VL,",");
    ROW("avx512_vnni",AVX512_VNNI,",");ROW("avx_vnni",AVX_VNNI,",");
    ROW("amx_bf16",AMX_BF16,",");ROW("amx_tile",AMX_TILE,",");ROW("amx_int8",AMX_INT8,",");
    printf("}\n");return 0;
}
