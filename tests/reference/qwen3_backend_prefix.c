/* Independent exact-model comparator diagnostic; no ALTRA native runtime link. */
#include "llama.h"
#include "ggml-backend.h"
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
int main(int argc,char**argv){
    if(argc!=3 || ggml_backend_reg_count()!=0)return 2;
    ggml_backend_reg_t reg=ggml_backend_load(argv[2]);if(!reg)return 3;
    llama_backend_init();
    if(ggml_backend_reg_count()!=1||ggml_backend_dev_count()!=1||ggml_backend_dev_type(ggml_backend_dev_get(0))!=GGML_BACKEND_DEVICE_TYPE_CPU)return 4;
    fprintf(stderr,"explicit comparator CPU registration=%s devices=%zu\n",ggml_backend_reg_name(reg),ggml_backend_dev_count());
    struct llama_model_params mp=llama_model_default_params();mp.n_gpu_layers=0;
    struct llama_model*m=llama_model_load_from_file(argv[1],mp);if(!m)return 5;
    struct llama_context_params cp=llama_context_default_params();
    cp.n_ctx=512;cp.n_batch=32;cp.n_ubatch=32;cp.n_seq_max=1;cp.n_threads=1;cp.n_threads_batch=1;
    cp.type_k=GGML_TYPE_F32;cp.type_v=GGML_TYPE_F32;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;
    cp.offload_kqv=false;cp.op_offload=false;
    struct llama_context*ctx=llama_init_from_model(m,cp);if(!ctx)return 6;
    llama_token prompt[]={151644,872,198,3838,374,220,16,10,16,30,21806,26753,13,151645,198,151644,77091,198};
    struct llama_batch b=llama_batch_get_one(prompt,sizeof(prompt)/sizeof(prompt[0]));
    if(llama_decode(ctx,b)!=0)return 7;
    float *logits=llama_get_logits_ith(ctx,-1);if(!logits)return 8;
    /* Exactly first 40 sampled IDs; decisive frozen hosted/local split at 35. */
    for(int k=0;k<40;k++){
        int best=0;for(int i=0;i<151936;i++){if(!isfinite(logits[i]))return 9;if(logits[i]>logits[best])best=i;}
        printf("%d\n",best);fflush(stdout);
        if(best==151645||best==151643||k+1==40)break;
        llama_token id=best;b=llama_batch_get_one(&id,1);
        if(llama_decode(ctx,b)!=0)return 10;logits=llama_get_logits_ith(ctx,-1);if(!logits)return 11;
    }
    llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
}
