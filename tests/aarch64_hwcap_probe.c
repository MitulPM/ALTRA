/* Independent kernel UAPI header oracle; not part of engine runtime. */
#include <asm/hwcap.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/auxv.h>
int main(void) {
    uint64_t h = getauxval(AT_HWCAP), h2 = getauxval(AT_HWCAP2);
#define B(v, f) ((v & f) ? "true" : "false")
    printf("{\"hwcap\":%" PRIu64 ",\"hwcap2\":%" PRIu64 ",\"features\":{\"fp\":%s,\"neon\":%s,\"dotprod\":%s,\"sve\":%s,\"sve2\":%s,\"i8mm\":%s,\"bf16\":%s}}\n",
           h,h2,B(h,HWCAP_FP),B(h,HWCAP_ASIMD),B(h,HWCAP_ASIMDDP),B(h,HWCAP_SVE),
           B(h2,HWCAP2_SVE2),B(h2,HWCAP2_I8MM),B(h2,HWCAP2_BF16));
    return 0;
}
