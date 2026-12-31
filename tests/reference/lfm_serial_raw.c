/* Test-only independent pinned llama.cpp C consumer. */
#include "llama.h"
#include <openssl/sha.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
struct state { FILE *out; int token; int layer; int qnext; };
static int layer(const char *name){const char *p=strrchr(name,'-');return p?atoi(p+1):-1;}
static bool trace(struct ggml_tensor *t,bool ask,void *ptr){
 struct state *s=ptr;
 const char *nm=ggml_get_name(t),*stage=NULL;
 int l=layer(nm);
 if(t->type!=GGML_TYPE_F32||ggml_nelements(t)>128000||ggml_nelements(t)<16)return ask?false:true;
 if(strstr(nm,"operator_norm")&&!strstr(nm," ("))stage="norm";
 else if(strstr(nm,"conv.in_proj-")&&t->op==GGML_OP_MUL_MAT)stage="conv_in";
 else if(strstr(nm,"conv.out_proj-")&&t->op==GGML_OP_MUL_MAT)stage="conv_out";
 else if(strstr(nm,"Qcur-")&&t->op==GGML_OP_MUL_MAT)stage="q";
 else if(strstr(nm,"Kcur-")&&t->op==GGML_OP_MUL_MAT)stage="k";
 else if(strstr(nm,"Vcur-")&&t->op==GGML_OP_MUL_MAT)stage="v";
 else if(t->op==GGML_OP_ROPE){stage=ggml_nelements(t)==2048?"q_rope":"k_rope";l=s->layer;}
 else if(strstr(nm,"kqv_out-")&&t->op==GGML_OP_CONT)stage="attn_values";
 else if(strstr(nm,"self_attn.out_proj-")&&t->op==GGML_OP_MUL_MAT)stage="attn_out";
 else if(strstr(nm,"ffn_out-")&&t->op==GGML_OP_MUL)stage="ffn_norm";
 else if(strstr(nm,"ffn_gate-")&&t->op==GGML_OP_MUL_MAT)stage="ffn_gate";
 else if(strstr(nm,"ffn_up-")&&t->op==GGML_OP_MUL_MAT)stage="ffn_up";
 else if(strstr(nm,"ffn_swiglu-")&&!strstr(nm," ("))stage="swiglu";
 else if(strncmp(nm,"l_out-",6)==0&&!strstr(nm," ("))stage="layer_out";
 else if(strncmp(nm,"result_norm",11)==0&&!strstr(nm," (")){stage="result_norm";l=30;}
 if(ask)return true; // observe each op to preserve same callback boundary behavior.
 if(!stage)return true;
 if(strcmp(stage,"norm")==0)s->layer=l;
 if(l<0||l>30)return true;
 size_t n=ggml_nelements(t),bytes=ggml_nbytes(t);unsigned char *v=malloc(bytes),*canonical=malloc(n*4);if(!v||!canonical)abort();
 ggml_backend_tensor_get(t,v,0,bytes);size_t at=0;
 for(int64_t i3=0;i3<t->ne[3];i3++)for(int64_t i2=0;i2<t->ne[2];i2++)for(int64_t i1=0;i1<t->ne[1];i1++)for(int64_t i0=0;i0<t->ne[0];i0++){
 size_t i=i3*t->nb[3]+i2*t->nb[2]+i1*t->nb[1]+i0*t->nb[0];if(i+4>bytes)abort();uint32_t bits;memcpy(&bits,v+i,4);if((bits&0x7fffffff)==0)bits=0;memcpy(canonical+at,&bits,4);at+=4;}
 unsigned char hash[32];SHA256(canonical,n*4,hash);fprintf(s->out,"%d\t%d\t%s\t%zu\t",s->token,l,stage,n);for(int i=0;i<32;i++)fprintf(s->out,"%02x",hash[i]);fputc('\n',s->out);
 free(v);free(canonical);return true;
}
int main(int argc,char **argv){
 if(argc<5||argc>132)return 2;int n=argc-4;
 llama_token ids[128];for(int i=0;i<n;i++){char *end=NULL;long v=strtol(argv[i+4],&end,10);if(!end||*end||v<0||v>=128000)return 2;ids[i]=v;}
 ggml_backend_load_all();llama_backend_init();
 struct llama_model_params mp=llama_model_default_params();mp.n_gpu_layers=0;
 struct llama_model *m=llama_model_load_from_file(argv[1],mp);if(!m)return 3;
 struct state s={fopen(argv[2],"wx"),0,0,0};if(!s.out)return 4;
 struct llama_context_params cp=llama_context_default_params();cp.n_ctx=128;cp.n_batch=32;cp.n_ubatch=1;cp.n_seq_max=1;cp.n_threads=1;cp.n_threads_batch=1;cp.type_k=GGML_TYPE_F32;cp.type_v=GGML_TYPE_F32;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.offload_kqv=false;cp.op_offload=false;cp.cb_eval=trace;cp.cb_eval_user_data=&s;
 struct llama_context *ctx=llama_init_from_model(m,cp);if(!ctx)return 5;
 for(int i=0;i<n;i++){s.token=i;struct llama_batch b=llama_batch_get_one(ids+i,1);if(llama_decode(ctx,b)!=0)return 6;fflush(s.out);}
 float *logits=llama_get_logits(ctx);if(!logits)return 7;
 int best=0;for(int j=1;j<128000;j++)if(logits[j]>logits[best])best=j;printf("%d\n",best);
 FILE *f=fopen(argv[3],"wbx");if(!f)return 8;if(fwrite(logits,4,128000,f)!=128000)return 9;fclose(f);
 if(best!=124900&&n<128){llama_token next=best;s.token=n;struct llama_batch b=llama_batch_get_one(&next,1);if(llama_decode(ctx,b)!=0)return 10;logits=llama_get_logits(ctx);if(!logits)return 11;best=0;for(int j=1;j<128000;j++)if(logits[j]>logits[best])best=j;printf("%d\n",best);}
 fclose(s.out);
 llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
}
