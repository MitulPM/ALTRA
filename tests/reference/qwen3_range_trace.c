/* Test-only, exact CPU DSO selection, frozen public synthetic prompt. */
#include "llama.h"
#include "ggml-backend.h"
#include <openssl/sha.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
struct witness{FILE*out;int phase,node;};
static int important(struct ggml_tensor*t){const char*n=ggml_get_name(t);return strstr(n,"Qcur")||strstr(n,"Kcur")||strstr(n,"Vcur")||strstr(n,"kq")||strstr(n,"ffn")||strstr(n,"norm")||strstr(n,"l_out")||t->op==GGML_OP_ROPE||t->op==GGML_OP_SOFT_MAX;}
static bool trace(struct ggml_tensor*t,bool ask,void*data){
    struct witness*w=data;const char*name=ggml_get_name(t);
    bool gate=strncmp(name,"ffn_gate-",9)==0&&t->op==GGML_OP_MUL_MAT;
    bool qk=strncmp(name,"kq-",3)==0&&t->op==GGML_OP_MUL_MAT;
    if((!gate&&!qk)||t->type!=GGML_TYPE_F32)return ask?false:true;
    if(ask)return true;
    size_t bytes=ggml_nbytes(t);unsigned char*raw=malloc(bytes);if(!raw)abort();
    ggml_backend_tensor_get(t,raw,0,bytes);
    double min=INFINITY,max=-INFINITY,spread=0;size_t outside=0,observed=0,rows_outside=0;
    for(int64_t i3=0;i3<t->ne[3];i3++)for(int64_t i2=0;i2<t->ne[2];i2++)for(int64_t i1=0;i1<t->ne[1];i1++){
        int64_t limit=t->ne[0];if(qk){int64_t visible=w->phase==0?i1+1:18+w->phase;if(visible<limit)limit=visible;}
        double rmin=INFINITY,rmax=-INFINITY;
        for(int64_t i0=0;i0<limit;i0++){
            size_t i=i3*t->nb[3]+i2*t->nb[2]+i1*t->nb[1]+i0*t->nb[0];if(i+4>bytes)abort();
            float v;memcpy(&v,raw+i,4);if(!isfinite(v))abort();
            double a=v;if(qk)a*=1./sqrt(128.0);
            if(a<rmin)rmin=a;if(a>rmax)rmax=a;if(a<min)min=a;if(a>max)max=a;observed++;if(gate&&fabs(a)>80.)outside++;
        }
        if(qk&&rmax-rmin>spread)spread=rmax-rmin;
        if(qk&&rmax-rmin>80.0)rows_outside++;
    }
    fprintf(w->out,"%d\t%s\t%s\t%zu\t%.9g\t%.9g\t%zu\t%.9g\t%zu\n",w->phase,gate?"gate":"qk",name,observed,min,max,outside,spread,rows_outside);
    free(raw);return true;
}
int main(int argc,char**argv){
    if(argc!=4||ggml_backend_reg_count()!=0)return 2;
    ggml_backend_reg_t reg=ggml_backend_load(argv[2]);if(!reg)return 3;
    llama_backend_init();if(ggml_backend_reg_count()!=1||ggml_backend_dev_count()!=1||ggml_backend_dev_type(ggml_backend_dev_get(0))!=GGML_BACKEND_DEVICE_TYPE_CPU)return 4;
    struct llama_model_params mp=llama_model_default_params();mp.n_gpu_layers=0;
    struct llama_model*m=llama_model_load_from_file(argv[1],mp);if(!m)return 5;
    struct witness w={fopen(argv[3],"wx"),0,0};if(!w.out)return 6;
    struct llama_context_params cp=llama_context_default_params();cp.n_ctx=512;cp.n_batch=32;cp.n_ubatch=32;cp.n_seq_max=1;cp.n_threads=1;cp.n_threads_batch=1;cp.type_k=GGML_TYPE_F32;cp.type_v=GGML_TYPE_F32;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.offload_kqv=false;cp.op_offload=false;cp.cb_eval=trace;cp.cb_eval_user_data=&w;
    struct llama_context*ctx=llama_init_from_model(m,cp);if(!ctx)return 7;
    llama_token prompt[]={151644,872,198,3838,374,220,16,10,16,30,21806,26753,13,151645,198,151644,77091,198};
    llama_token forced[]={151667,198,32313,11,279,1196,374,10161,11,330,3838,374,220,16,10,16,7521,323,6801,264,9814,4226,13,6771,752,1744,13,8325,11,220,16,5519,220,16,374};
    struct llama_batch b=llama_batch_get_one(prompt,sizeof(prompt)/sizeof(prompt[0]));
    if(llama_decode(ctx,b)!=0)return 8;
    /* Capture full batched prefill and only the final teacher-forced decisive
       state to bound trace bytes. Keep same callback registration and compute. */
    for(int i=0;i<35;i++){w.phase=i+1;w.node=0;b=llama_batch_get_one(&forced[i],1);if(llama_decode(ctx,b)!=0)return 9;}
    float*logits=llama_get_logits_ith(ctx,-1);if(!logits)return 10;
    int best=0;for(int i=0;i<151936;i++){if(!isfinite(logits[i]))return 11;if(logits[i]>logits[best])best=i;}
    unsigned char h[32];SHA256((const unsigned char*)logits,151936*4,h);
    printf("{\"greedy\":%d,\"logit_220_raw\":%.9g,\"logit_30339_raw\":%.9g,\"logits_sha256\":\"",best,logits[220],logits[30339]);for(int j=0;j<32;j++)printf("%02x",h[j]);puts("\"}");
    fclose(w.out);llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
}
