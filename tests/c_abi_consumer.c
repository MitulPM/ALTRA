// Independent C11 consumer of the BLOOD-generated interface; no engine code.
#define _POSIX_C_SOURCE 200809L
#include "altra_abi.h"
#include <assert.h>
#include <math.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

enum { ABI_OK=1, ABI_SHAPE=2, ABI_UNSUPPORTED=3, ABI_INVALID_VALUE=4,
       ABI_LIMIT=5, ABI_INVALID_HEADER=6 };

static void row_roundtrip(void) {
    float input[64], output[64];
    uint8_t packed[68];
    for(size_t i=0;i<64;i++) {input[i]=1.0f; output[i]=-100.0f;}
    memset(packed,0,sizeof packed);
    assert(altra_encode_row_v1(8,input,64,packed,sizeof packed)==ABI_OK);
    assert(altra_v1_last_trap_code()==0);
    assert(altra_decode_row_v1(8,packed,sizeof packed,output,64)==ABI_OK);
    assert(altra_v1_last_trap_code()==0);
    for(size_t i=0;i<64;i++) assert(fabsf(output[i]-1.0f)<0.001f);

    packed[35]=124;  // invalid exponent in later block
    for(size_t i=0;i<64;i++) output[i]=-321.0f;
    assert(altra_decode_row_v1(8,packed,sizeof packed,output,64)==ABI_INVALID_VALUE);
    for(size_t i=0;i<64;i++) assert(output[i]==-321.0f);
    assert(altra_decode_row_v1(8,packed,sizeof packed-1,output,64)==ABI_SHAPE);
    assert(altra_decode_row_v1(4,packed,sizeof packed,output,64)==ABI_UNSUPPORTED);
    input[35]=NAN;
    memset(packed,77,sizeof packed);
    assert(altra_encode_row_v1(8,input,64,packed,sizeof packed)==ABI_INVALID_VALUE);
    for(size_t i=0;i<sizeof packed;i++) assert(packed[i]==77);
    assert(altra_encode_row_v1(20,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_encode_row_v1(21,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_encode_row_v1(16,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_encode_row_v1(17,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_encode_row_v1(22,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_encode_row_v1(18,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_encode_row_v1(19,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_encode_row_v1(29,input,64,packed,sizeof packed)==ABI_UNSUPPORTED);
    assert(altra_decode_row_v1(8,NULL,0,NULL,0)==ABI_SHAPE);
    assert(altra_v1_last_trap_code()==0);
}

static void *worker(void *unused) {
    (void)unused;
    assert(altra_v1_thread_enter()==0);
    for(int i=0;i<10;i++) row_roundtrip();
    altra_v1_thread_leave();
    return NULL;
}

static void preflight(const char *path) {
    struct stat st;
    assert(stat(path,&st)==0&&st.st_size>0);
    size_t cap=(uint64_t)st.st_size < 16777216 ? (size_t)st.st_size : 16777216;
    uint8_t *prefix=malloc(cap);
    assert(prefix);
    FILE *f=fopen(path,"rb");
    assert(f);
    assert(fread(prefix,1,cap,f)==cap);
    assert(fclose(f)==0);
    assert(altra_gguf_preflight_v1(prefix,cap,(uint64_t)st.st_size)==ABI_OK);
    assert(altra_gguf_preflight_v1(prefix,4,(uint64_t)st.st_size)==ABI_INVALID_HEADER);
    assert(altra_gguf_preflight_v1(prefix,cap,cap-1)==ABI_SHAPE);
    assert(altra_gguf_preflight_v1(prefix,cap,cap)==ABI_INVALID_HEADER);
    prefix[0]=0;
    assert(altra_gguf_preflight_v1(prefix,cap,(uint64_t)st.st_size)==ABI_INVALID_HEADER);
    free(prefix);
}

int main(int argc,char **argv) {
    assert(altra_v1_thread_enter()==0);
    if(argc==2 && !strcmp(argv[1],"null")) {
        float output[32];
        uint32_t status=altra_decode_row_v1(8,NULL,34,output,32);
        assert(status==0 && altra_v1_last_trap_code()!=0 && altra_v1_last_trap_msg()!=NULL);
        puts("null nonempty slice trap witness passed");
        altra_v1_thread_leave();
        return 0;
    }
    if(argc==2 && !strcmp(argv[1],"overlap")) {
        union {float f[64]; uint8_t b[256];} shared={0};
        uint32_t status=altra_decode_row_v1(8,shared.b,34,shared.f,32);
        assert(status==0 && altra_v1_last_trap_code()!=0 && altra_v1_last_trap_msg()!=NULL);
        puts("aliased writable slices trap witness passed");
        altra_v1_thread_leave();
        return 0;
    }
    assert(argc==2);
    assert(altra_abi_version_v1()==0x00010000);
    assert(altra_engine_version_v1()==1);
    assert(altra_codec_flags_v1(8)==3 && altra_codec_flags_v1(12)==3 && altra_codec_flags_v1(20)==1 && altra_codec_flags_v1(4)==0);
    assert(altra_row_bytes_v1(8,64)==68 && altra_row_bytes_v1(8,63)==0);
    assert(altra_row_bytes_v1(4,32)==0 && altra_row_bytes_v1(0,UINT64_MAX)==0);
    row_roundtrip();
    // Newly admitted K-block row codecs traverse the same ABI.
    float k_input[256],k_output[256];
    uint8_t k_packed[144];
    for(size_t i=0;i<256;i++) k_input[i]=1.0f;
    assert(altra_row_bytes_v1(12,256)==sizeof k_packed);
    assert(altra_encode_row_v1(12,k_input,256,k_packed,sizeof k_packed)==ABI_OK);
    assert(altra_decode_row_v1(12,k_packed,sizeof k_packed,k_output,256)==ABI_OK);
    for(size_t i=0;i<256;i++) assert(fabsf(k_output[i]-1.0f)<0.05f);
    size_t over=1048577;
    float *large=malloc(over*sizeof(float));
    uint8_t tiny[34]={0};
    assert(large);
    assert(altra_decode_row_v1(8,tiny,sizeof tiny,large,over)==ABI_LIMIT);
    free(large);
    preflight(argv[1]);
    pthread_t threads[4];
    for(int i=0;i<4;i++) assert(pthread_create(&threads[i],NULL,worker,NULL)==0);
    for(int i=0;i<4;i++) assert(pthread_join(threads[i],NULL)==0);
    assert(altra_v1_last_trap_code()==0);
    altra_v1_thread_leave();
    puts("C11 ABI v1: version, codec support, 40 threaded roundtrips, transactional failure, shape/limit, real GGUF header preflight passed");
    return 0;
}
