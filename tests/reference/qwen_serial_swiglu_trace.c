/* Independent test consumer only; no ALTRA engine dependency. */
#include "llama.h"
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
struct state { FILE *out; int token; int count; };
static bool trace(struct ggml_tensor *t,bool ask,void *data){
 struct state *s=data;
 const char *name=ggml_get_name(t);
 if (t->type!=GGML_TYPE_F32 || !ggml_is_contiguous(t) || ggml_nelements(t)>151936 || ggml_nelements(t)<16) return ask?false:true;
 if(!strstr(name,"ffn_gate-")&&!strstr(name,"ffn_up-")&&!strstr(name,"ffn_swiglu-"))return ask?false:true;
 if (ask) return true;
 size_t n=ggml_nelements(t);float *v=malloc(n*4);if(!v) abort();
 ggml_backend_tensor_get(t,v,0,n*4);
 fprintf(s->out,"%d\t%d\t%s\t%zu\t",s->token,s->count++,name,n);
 for(size_t i=0;i<n;i++){ unsigned char *x=(unsigned char*)&v[i]; for(int j=0;j<4;j++)fprintf(s->out,"%02x",x[j]); }
 fputc('\n',s->out); free(v); return true;
}
int main(int argc,char**argv){
 if(argc!=3)return 2;
 ggml_backend_load_all();llama_backend_init();
 struct llama_model_params mp=llama_model_default_params(); mp.n_gpu_layers=0;
 struct llama_model *m=llama_model_load_from_file(argv[1],mp); if(!m)return 3;
 struct state s={fopen(argv[2],"wx"),0,0}; if(!s.out)return 4;
 struct llama_context_params cp=llama_context_default_params();cp.n_ctx=128;cp.n_batch=32;cp.n_ubatch=1;cp.n_seq_max=1;cp.n_threads=1;cp.n_threads_batch=1;cp.type_k=GGML_TYPE_F32;cp.type_v=GGML_TYPE_F32;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.offload_kqv=false;cp.op_offload=false;cp.cb_eval=trace;cp.cb_eval_user_data=&s;
 struct llama_context *ctx=llama_init_from_model(m,cp);if(!ctx)return 5;
 llama_token ids[]={151644,8948,198,5598};
 for(int i=0;i<4;i++){s.token=i; s.count=0; struct llama_batch b=llama_batch_get_one(ids+i,1); if(llama_decode(ctx,b)!=0)return 6;
 float *logits=llama_get_logits(ctx); if(!logits)return 7;int best=0;for(int j=1;j<151936;j++)if(logits[j]>logits[best])best=j;
 fprintf(stdout,"%d %d\n",i,best);fflush(stdout);fflush(s.out);}
 fclose(s.out);llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
}
