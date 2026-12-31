/* Independent pinned Haswell b13368 CPU consumer, no ALTRA engine dependencies. */
#include "llama.h"
#include "ggml-backend.h"
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
int main(int argc,char**argv){
    if(argc!=4||ggml_backend_reg_count()!=0)return 2;
    const char*question=argv[3];
    if(strcmp(question,"What is 1+1? Answer briefly.")&&strcmp(question,"What is 2+3? Answer briefly."))return 2;
    ggml_backend_reg_t r=ggml_backend_load(argv[2]);if(!r)return 3;llama_backend_init();
    if(ggml_backend_reg_count()!=1||ggml_backend_dev_count()!=1||ggml_backend_dev_type(ggml_backend_dev_get(0))!=GGML_BACKEND_DEVICE_TYPE_CPU)return 4;
    fprintf(stderr,"explicit comparator CPU registration=%s devices=%zu\n",ggml_backend_reg_name(r),ggml_backend_dev_count());
    struct llama_model_params mp=llama_model_default_params();mp.n_gpu_layers=0;
    struct llama_model*m=llama_model_load_from_file(argv[1],mp);if(!m)return 5;
    const struct llama_vocab*v=llama_model_get_vocab(m);
    char text[512];int len=snprintf(text,sizeof(text),"<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n",question);
    if(len<0||len>=(int)sizeof(text))return 6;
    llama_token prompt[128],out[160];int n=llama_tokenize(v,text,len,prompt,128,false,true);
    if(n<=0||n>128)return 6;
    struct llama_context_params cp=llama_context_default_params();cp.n_ctx=512;cp.n_batch=32;cp.n_ubatch=32;cp.n_seq_max=1;cp.n_threads=1;cp.n_threads_batch=1;
    cp.type_k=GGML_TYPE_F32;cp.type_v=GGML_TYPE_F32;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.offload_kqv=false;cp.op_offload=false;
    struct llama_context*ctx=llama_init_from_model(m,cp);if(!ctx)return 7;
    struct llama_batch b=llama_batch_get_one(prompt,n);if(llama_decode(ctx,b)!=0)return 8;
    float*logits=llama_get_logits_ith(ctx,-1);if(!logits)return 9;
    int count=0,eos=0;
    for(int k=0;k<160;k++){
        int best=0;for(int i=0;i<151936;i++){if(!isfinite(logits[i]))return 10;if(logits[i]>logits[best])best=i;}
        out[count++]=best;
        if(best==151645||best==151643){eos=1;break;}
        if(k+1==160)break;
        llama_token id=best;b=llama_batch_get_one(&id,1);if(llama_decode(ctx,b)!=0)return 11;logits=llama_get_logits_ith(ctx,-1);if(!logits)return 12;
    }
    printf("{\"prompt_ids\":[");for(int i=0;i<n;i++)printf("%s%d",i?",":"",prompt[i]);printf("],\"token_ids\":[");
    for(int i=0;i<count;i++)printf("%s%d",i?",":"",out[i]);
    int closed=-1,open=(count>0&&out[0]==151667);
    for(int i=1;i<count;i++)if(out[i]==151668){closed=i;break;}
    printf("],\"finish_reason\":\"%s\",\"reasoning_state\":\"%s\",\"answer_bytes_hex\":\"",eos?"eos":"length",open?(closed>=0?"closed":"open"):"missing");
    if(open&&closed>=0){
        for(int i=closed+1;i<count;i++){
            if(out[i]==151645||out[i]==151643)break;
            char piece[4096];int k=llama_token_to_piece(v,out[i],piece,sizeof(piece),0,false);if(k<0)return 13;
            for(int j=0;j<k;j++)printf("%02x",(unsigned char)piece[j]);
        }
    }
    printf("\",\"answer_complete\":%s}\n",eos&&open&&closed>=0?"true":"false");
    llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
}
