#define _POSIX_C_SOURCE 200809L
/* Independent test consumer only. Exact pinned llama.cpp CPU serial mode. */
#include "llama.h"
#include <openssl/sha.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <math.h>
#include <inttypes.h>
static uint64_t now(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))abort();return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;}
static int best(float *x){int j=0;for(int i=0;i<128000;i++){if(!isfinite(x[i]))return -1;if(x[i]>x[j])j=i;}return j;}
int main(int argc,char **argv){
 if(argc<4||argc>131)return 2;int n=argc-3,steps=atoi(argv[2]);if(steps<=0||steps>128||n+steps>129)return 2;
 llama_token ids[128],out[128];uint64_t intervals[128];int emitted=0,nd=0;
 for(int i=0;i<n;i++){char *e=NULL;long v=strtol(argv[i+3],&e,10);if(!e||*e||v<0||v>=128000)return 2;ids[i]=v;}
 uint64_t begin=now();
 ggml_backend_load_all();llama_backend_init();struct llama_model_params mp=llama_model_default_params();mp.n_gpu_layers=0;
 struct llama_model*m=llama_model_load_from_file(argv[1],mp);if(!m)return 3;
 struct llama_context_params cp=llama_context_default_params();cp.n_ctx=128;cp.n_batch=32;cp.n_ubatch=1;cp.n_seq_max=1;cp.n_threads=1;cp.n_threads_batch=1;cp.type_k=GGML_TYPE_F32;cp.type_v=GGML_TYPE_F32;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.offload_kqv=false;cp.op_offload=false;
 struct llama_context*ctx=llama_init_from_model(m,cp);if(!ctx)return 4;
 uint64_t prefill=now();
 for(int i=0;i<n;i++){int8_t logit=i+1==n;struct llama_batch b=llama_batch_get_one(ids+i,1);b.logits=&logit;if(llama_decode(ctx,b)!=0)return 5;}
 uint64_t pref_end=now();float*logits=llama_get_logits(ctx);if(!logits)return 6;
 unsigned char hash[32];SHA256((const unsigned char*)logits,128000*4,hash);
 uint64_t dec_begin=now();
 for(int i=0;i<steps;i++){int id=best(logits);if(id<0)return 7;out[emitted++]=id;if(id==124900||i+1==steps)break;llama_token token=id;int8_t logit=1;struct llama_batch b=llama_batch_get_one(&token,1);b.logits=&logit;uint64_t t=now();if(llama_decode(ctx,b)!=0)return 8;intervals[nd++]=now()-t;logits=llama_get_logits(ctx);if(!logits)return 9;}
 uint64_t dec_end=now();
 printf("{\"schema\":1,\"scope\":\"fresh-process-setup-and-model-resident-serial-inference\",\"context\":128,\"workers\":1,\"prompt_tokens\":%d,\"requested_tokens\":%d,\"setup_ns\":%"PRIu64",\"prefill_ns\":%"PRIu64",\"first_logits_ready_ns\":%"PRIu64",\"first_logits_export_ns\":%"PRIu64",\"decode_loop_ns\":%"PRIu64",\"final_identity_verify_ns\":null,\"internal_total_ns\":%"PRIu64",\"decode_step_ns\":[",n,steps,prefill-begin,pref_end-prefill,pref_end-begin,dec_begin-pref_end,dec_end-dec_begin,dec_end-begin);
 for(int i=0;i<nd;i++)printf("%s%"PRIu64,i?",":"",intervals[i]);
 printf("],\"generated_ids\":[");for(int i=0;i<emitted;i++)printf("%s%d",i?",":"",out[i]);
 printf("],\"first_logits_f32le_sha256\":\"");for(int i=0;i<32;i++)printf("%02x",hash[i]);
 printf("\",\"finish_reason\":\"%s\",\"process_reuse\":false,\"os_cache_controlled\":false}\n",out[emitted-1]==124900?"eos":"length");
 llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
}
