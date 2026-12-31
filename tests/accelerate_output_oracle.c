/* Independent hosted Apple CBLAS header/ABI and actual output-head oracle. */
#include <Accelerate/Accelerate.h>
#include <dlfcn.h>
#include <mach-o/loader.h>
#include <mach/machine.h>
#include <sys/sysctl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#if !defined(__APPLE__) || !defined(__aarch64__) || defined(ACCELERATE_LAPACK_ILP64) || defined(ACCELERATE_NEW_LAPACK)
#error Exact Apple ARM64 legacy LP64 CBLAS ABI required
#endif
_Static_assert(sizeof(int)==4 && sizeof(float)==4, "LP64 int32 and F32 required");
static void (*const actual_gemv)(enum CBLAS_ORDER,enum CBLAS_TRANSPOSE,int,int,float,const float*,int,const float*,int,float,float*,int)=cblas_sgemv;
static int identity(void){
    Dl_info info;const void *fn=(const void*)actual_gemv;
    if(!dladdr(fn,&info)||!info.dli_fname||!info.dli_fbase)return 2;
    const char *a="/System/Library/Frameworks/Accelerate.framework/Versions/A/Frameworks/vecLib.framework/Versions/A/libBLAS.dylib";
    const char *b="/System/Library/Frameworks/Accelerate.framework/Frameworks/vecLib.framework/Versions/A/libBLAS.dylib";
    const char *c="/System/Library/Frameworks/vecLib.framework/Versions/A/libBLAS.dylib";
    if(strcmp(info.dli_fname,a)&&strcmp(info.dli_fname,b)&&strcmp(info.dli_fname,c))return 2;
    const struct mach_header_64 *h=info.dli_fbase;
    if(h->magic!=MH_MAGIC_64||h->cputype!=CPU_TYPE_ARM64||h->filetype!=MH_DYLIB||!h->ncmds||h->ncmds>4096||h->sizeofcmds>1048576)return 2;
    const unsigned char *start=(const unsigned char*)(h+1);size_t pos=0;const uint8_t *uuid=NULL;
    for(uint32_t i=0;i<h->ncmds;i++){
        if(pos>h->sizeofcmds||h->sizeofcmds-pos<sizeof(struct load_command))return 2;
        const struct load_command *cmd=(const void*)(start+pos);
        if(cmd->cmdsize<sizeof(*cmd)||cmd->cmdsize>h->sizeofcmds-pos||cmd->cmdsize%4)return 2;
        if(cmd->cmd==LC_UUID){if(uuid||cmd->cmdsize!=sizeof(struct uuid_command))return 2;uuid=((const struct uuid_command*)cmd)->uuid;}pos+=cmd->cmdsize;
    }
    if(!uuid||pos!=h->sizeofcmds)return 2;
    char build[64];size_t size=sizeof(build);if(sysctlbyname("kern.osversion",build,&size,NULL,0)||size<4||size>33||build[size-1])return 2;
    for(size_t j=0;j<size-1;j++){char x=build[j];if(!((x>='0'&&x<='9')||(x>='A'&&x<='Z')||(x>='a'&&x<='z')))return 2;}
    printf("{\"macho_uuid\":\"");for(size_t i=0;i<16;i++)printf("%02x",uuid[i]);printf("\",\"os_build\":\"%s\",\"cblas_int_bytes\":%zu,\"system_path_admitted\":true}\n",build,sizeof(int));return 0;
}
static float half(uint16_t x){unsigned e=(x>>10)&31,m=x&1023;float f=e==0?ldexpf((float)m,-24):e==31?NAN:ldexpf((float)(1024+m),(int)e-25);return x&32768?-f:f;}
int main(int argc,char **argv){
    if(argc==2&&!strcmp(argv[1],"identity"))return identity();
    if(argc!=4||strcmp(argv[1],"project"))return 2;
    char *end=NULL;errno=0;unsigned long long offset=strtoull(argv[3],&end,10);if(errno||!end||*end||offset>100000000ULL)return 2;
    FILE *model=fopen(argv[2],"rb");if(!model)return 2;
    float *matrix=malloc((size_t)32000*288*sizeof(float));float *out=malloc((size_t)32000*sizeof(float));float x[288];uint8_t block[34];int rc=2;
    if(!matrix||!out||fseeko(model,(off_t)offset,SEEK_SET))goto done;
    for(size_t i=0;i<32000*9;i++){
        if(fread(block,1,sizeof(block),model)!=sizeof(block))goto done;
        float scale=half((uint16_t)block[0]|((uint16_t)block[1]<<8));if(!isfinite(scale))goto done;
        for(size_t j=0;j<32;j++){int q=block[j+2]<128?block[j+2]:(int)block[j+2]-256;matrix[i*32+j]=scale*(float)q;}
    }
    size_t count=0;while(1){size_t n=fread(x,1,sizeof(x),stdin);if(n==0&&feof(stdin)){rc=count?0:2;break;}if(n!=sizeof(x)||++count>128)goto done;
        for(size_t i=0;i<288;i++)if(!isfinite(x[i]))goto done;
        memset(out,0,32000*sizeof(float));actual_gemv(CblasRowMajor,CblasNoTrans,32000,288,1.0f,matrix,288,x,1,0.0f,out,1);
        for(size_t i=0;i<32000;i++)if(!isfinite(out[i]))goto done;
        if(fwrite(out,sizeof(float),32000,stdout)!=32000)goto done;
    }
 done:free(matrix);free(out);fclose(model);return rc;
}
