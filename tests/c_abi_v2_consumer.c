/* Independent C11 embedding witness; no implementation or fallback here. */
#include "altra_abi_v2.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct {
    uint64_t model, seq, sampler, seen[3];
    unsigned count, mode;
} CallbackState;
static uint32_t notify(uint64_t token, uint64_t index, uint64_t user) {
    CallbackState *state=(CallbackState *)(uintptr_t)user;
    assert(index==state->count && index<3);
    state->seen[state->count++]=token;
    if (index==0) {
        uint64_t pos=999;
        assert(altra_sequence_position_v2(state->seq,&pos)==6 && pos==999);
        assert(altra_sequence_close_v2(state->seq)==6);
        assert(altra_sampler_reset_v2(state->sampler)==6);
        assert(altra_model_close_v2(state->model)==6);
    }
    if(index==1) return state->mode;
    return 0;
}
static void exercise_encoder(const char *path,uint64_t tiny_model) {
    FILE *f=fopen(path,"rb");assert(f);
    assert(fseek(f,0,SEEK_END)==0);long n=ftell(f);assert(n==69569488);rewind(f);
    uint8_t *bytes=malloc((size_t)n);assert(bytes);
    assert(fread(bytes,1,(size_t)n,f)==(size_t)n);assert(fclose(f)==0);
    uint64_t encoder=999,count=999;
    assert(altra_encoder_open_v2(bytes,1,&encoder)==2 && encoder==999);
    assert(altra_encoder_open_v2(bytes,(size_t)n,&encoder)==1 && encoder!=999 && encoder!=tiny_model);
    memset(bytes,0,(size_t)n);free(bytes);
    altra_c_abi_v2_EncoderConfig cfg={sizeof(cfg),0x20000u,0,0,0,0};
    assert(altra_encoder_config_v2(encoder,&cfg)==1 && cfg.dimensions==384 && cfg.max_context==128 && cfg.pooling_flags==3);
    assert(altra_encoder_close_v2(tiny_model)==6 && altra_model_close_v2(encoder)==6);
    float out[386];for(unsigned i=0;i<386;i++) out[i]=999.f;
    const uint64_t ids[]={101,7592,1010,2088,999,102};
    assert(altra_encoder_embed_v2(encoder,ids,6,1,out,383,&count)==8 && count==999 && out[0]==999.f);
    assert(altra_encoder_embed_v2(encoder,ids,6,1,out,386,&count)==1 && count==384 && out[384]==999.f && out[385]==999.f);
    double norm=0.;for(unsigned i=0;i<384;i++) norm+=(double)out[i]*out[i];
    assert(norm>.999998 && norm<1.000002);
    assert(altra_encoder_close_v2(encoder)==1 && altra_encoder_close_v2(encoder)==6);
    count=999;out[0]=999.f;
    assert(altra_encoder_embed_v2(encoder,ids,6,1,out,386,&count)==6 && count==999 && out[0]==999.f);
}
static void exercise_chat_template(const char *path,uint64_t tiny_model) {
    const uint64_t prefix_len=altra_chat_template_metadata_bytes_v2();assert(prefix_len==5951136);
    FILE *f=fopen(path,"rb");assert(f);uint8_t *prefix=malloc((size_t)prefix_len);assert(prefix);
    assert(fread(prefix,1,(size_t)prefix_len,f)==prefix_len);assert(fclose(f)==0);
    uint64_t chat=999,nt=999,ni=999;
    assert(altra_chat_template_open_v2(prefix,1,&chat)==2 && chat==999);
    assert(altra_chat_template_open_v2(prefix,(size_t)prefix_len,&chat)==1 && chat!=999 && chat!=tiny_model);
    memset(prefix,0,(size_t)prefix_len);free(prefix);
    altra_c_abi_v2_ChatTemplateConfig cfg={sizeof(cfg),0x20000u,0,0,0,0,0,0};
    assert(altra_chat_template_config_v2(chat,&cfg)==1 && cfg.max_messages==16 && cfg.max_request_bytes==8192 && cfg.flags==3);
    assert(altra_chat_template_close_v2(tiny_model)==6 && altra_model_close_v2(chat)==6);
    const uint8_t request[]="{\"messages\":[{\"role\":\"user\",\"content\":\"Hello!\"}],\"enable_thinking\":false,\"add_generation_prompt\":true}";
    const char expected[]="<|im_start|>user\nHello!<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n";
    const uint64_t expected_ids[]={151644,872,198,9707,0,151645,198,151644,77091,198,151667,271,151668,271};
    uint8_t text[256];uint64_t ids[32];memset(text,177,sizeof(text));for(unsigned i=0;i<32;i++)ids[i]=999;
    assert(altra_chat_template_count_v2(chat,request,sizeof(request)-1,&nt,&ni)==1 && nt==sizeof(expected)-1 && ni==14);
    nt=999;ni=999;
    assert(altra_chat_template_render_v2(chat,request,sizeof(request)-1,text,1,ids,32,&nt,&ni)==8 && nt==999 && ni==999 && text[0]==177 && ids[0]==999);
    assert(altra_chat_template_render_v2(chat,request,sizeof(request)-1,text,256,ids,32,&nt,&ni)==1 && nt==sizeof(expected)-1 && ni==14);
    assert(!memcmp(text,expected,(size_t)nt) && !memcmp(ids,expected_ids,sizeof(expected_ids)) && text[nt]==177 && ids[ni]==999);
    assert(altra_chat_template_close_v2(chat)==1 && altra_chat_template_close_v2(chat)==6);
    nt=999;ni=999;
    assert(altra_chat_template_count_v2(chat,request,sizeof(request)-1,&nt,&ni)==6 && nt==999 && ni==999);
}
static void exercise_provider(const uint8_t *model_bytes,size_t length,uint64_t tiny_model) {
    uint8_t manifest[]="ALTRA_ADAPTER_V1:gguf-scalar-metadata-projection\nid=abi_inventory\nfield=architecture:general.architecture\nfield=context:llama.context_length\n";
    const uint8_t manifest_sha[]="786fe028b242097b1affcd26d90e522e9dfa5d16d98db86cfb98a3415cd0ce7d";
    const uint8_t model_sha[]="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6";
    uint64_t provider=999,count=999;
    assert(altra_provider_open_v2(manifest,sizeof(manifest)-1,manifest_sha,64,&provider)==1 && provider!=999);
    memset(manifest,0,sizeof(manifest));
    altra_c_abi_v2_ProviderConfig cfg={0};cfg.size=sizeof(cfg);cfg.version=0x20000u;
    assert(altra_provider_config_v2(provider,&cfg)==1 && cfg.provider_abi==1 && cfg.kind==1 && cfg.field_count==2 && cfg.flags==1);
    assert(altra_provider_close_v2(tiny_model)==6 && altra_model_close_v2(provider)==6);
    uint8_t out[4096];memset(out,177,sizeof(out));
    assert(altra_provider_describe_v2(provider,out,sizeof(out),&count)==1 && count<sizeof(out) && out[count]==177);
    out[count]=0;assert(strstr((const char *)out,"abi_inventory") && strstr((const char *)out,"\"executable_extension\":false"));
    memset(out,177,sizeof(out));count=999;
    assert(altra_provider_project_v2(provider,model_bytes,length,model_sha,64,out,1,&count)==8 && count==999 && out[0]==177);
    assert(altra_provider_project_v2(provider,model_bytes,length,model_sha,64,out,sizeof(out),&count)==1 && count<sizeof(out) && out[count]==177);
    out[count]=0;assert(strstr((const char *)out,"\"adapter_abi\":1") && strstr((const char *)out,"general.architecture") && strstr((const char *)out,"llama.context_length"));
    assert(altra_provider_close_v2(provider)==1 && altra_provider_close_v2(provider)==6);
}
int main(int argc, char **argv) {
    assert(argc >= 2 && argc <= 4);
    assert(altra_v2_thread_enter() == 0);
    assert(altra_abi_version_v2() == 0x20000u);
    FILE *f=fopen(argv[1],"rb");assert(f);
    assert(fseek(f,0,SEEK_END)==0);long n=ftell(f);assert(n==26671328);rewind(f);
    uint8_t *bytes=malloc((size_t)n);assert(bytes);
    assert(fread(bytes,1,(size_t)n,f)==(size_t)n);assert(fclose(f)==0);
    uint64_t model=0,context=0,count=999,pos=999;
    assert(altra_model_open_v2(bytes,(size_t)n,&model)==1 && model);
    exercise_provider(bytes,(size_t)n,model);
    if(argc>=3) exercise_encoder(argv[2],model);
    if(argc==4) exercise_chat_template(argv[3],model);
    memset(bytes,0,(size_t)n);free(bytes);
    altra_c_abi_v2_ContextConfig cfg={sizeof(cfg),0x20000u,16,0};
    assert(altra_context_open_v2(model,&cfg,&context)==1 && context);
    const uint8_t text[]="Hello";uint64_t ids[128];
    assert(altra_token_count_v2(model,text,5,1,&count)==1 && count==2);
    assert(altra_tokenize_v2(model,text,5,1,ids,128,&count)==1 && count==2);
    assert(ids[0]==1 && ids[1]==15043);
    uint8_t decoded[16];assert(altra_detokenize_v2(model,ids,2,decoded,16,&count)==1);
    assert(count==6 && memcmp(decoded," Hello",6)==0);
    const uint64_t prompt[]={1,9038};
    uint64_t out[]={999,999,999,999};
    count=999;
    assert(altra_generate_v2(context,prompt,2,3,out,2,&count)==8);
    assert(count==999 && out[0]==999);
    assert(altra_context_position_v2(context,&pos)==1 && pos==0);
    assert(altra_generate_v2(context,prompt,2,3,out,4,&count)==1 && count==3);
    assert(out[0]==2501 && out[1]==263 && out[2]==931 && out[3]==999);
    assert(altra_context_position_v2(context,&pos)==1 && pos==5);
    assert(altra_context_reset_v2(context)==1);
    assert(altra_context_position_v2(context,&pos)==1 && pos==0);
    assert(altra_context_close_v2(context)==1 && altra_context_close_v2(context)==6);
    assert(altra_capabilities_v2()==1023);
    uint64_t seq=0,seq2=0,sampler=0,sampler2=0;
    altra_c_abi_v2_SamplerConfig sample_cfg={sizeof(sample_cfg),0x20000u,42,40,2.5,.98,.01,1.1,64,0};
    assert(altra_sequence_open_v2(model,&cfg,&seq)==1);
    assert(altra_sequence_open_v2(model,&cfg,&seq2)==1 && seq2!=seq);
    assert(altra_sampler_open_v2(&sample_cfg,&sampler)==1);
    assert(altra_sampler_open_v2(&sample_cfg,&sampler2)==1 && sampler2!=sampler);
    altra_c_abi_v2_ContextConfig inspected={sizeof(inspected),0x20000u,0,99};
    altra_c_abi_v2_SamplerConfig inspected_s={0};inspected_s.size=sizeof(inspected_s);inspected_s.version=0x20000u;
    assert(altra_sequence_config_v2(seq,&inspected)==1 && inspected.max_context==16 && inspected.arithmetic==0);
    assert(altra_sampler_config_v2(sampler,&inspected_s)==1 && inspected_s.seed==42 && inspected_s.top_k==40);
    assert(altra_sequence_generate_v2(seq,sampler,prompt,2,3,out,4,&count)==1 && count==3);
    assert(out[0]==727 && out[1]==471 && out[2]==263 && out[3]==999);
    assert(altra_sequence_position_v2(seq,&pos)==1 && pos==5);
    assert(altra_sequence_position_v2(seq2,&pos)==1 && pos==0);
    assert(altra_sequence_generate_v2(seq2,sampler2,prompt,2,1,out,4,&count)==1 && count==1 && out[0]==727);
    assert(altra_sequence_position_v2(seq2,&pos)==1 && pos==3);
    assert(altra_sequence_cancel_v2(seq2)==1);
    out[0]=999;count=999;
    assert(altra_sequence_generate_v2(seq2,sampler2,NULL,0,1,out,4,&count)==10 && count==999 && out[0]==999);
    assert(altra_sequence_position_v2(seq2,&pos)==1 && pos==3);
    assert(altra_sequence_reset_v2(seq2)==1 && altra_sampler_reset_v2(sampler2)==1);
    assert(altra_sequence_generate_v2(seq2,sampler2,prompt,2,3,out,4,&count)==1 && count==3);
    assert(out[0]==727 && out[1]==471 && out[2]==263);
    CallbackState cb={.model=model,.seq=seq,.sampler=sampler,.mode=1};
    assert(altra_sequence_reset_v2(seq)==1 && altra_sampler_reset_v2(sampler)==1);
    for(unsigned i=0;i<4;i++) out[i]=999;
    count=999;
    assert(altra_sequence_generate_callback_v2(seq,sampler,prompt,2,3,0,(uint64_t)(uintptr_t)&cb,out,4,&count)==4);
    assert(count==999 && out[0]==999 && cb.count==0);
    const uint64_t callback=(uint64_t)(uintptr_t)notify;
    assert(altra_sequence_generate_callback_v2(seq,sampler,prompt,2,3,callback,(uint64_t)(uintptr_t)&cb,out,4,&count)==10);
    assert(count==2 && out[0]==727 && out[1]==471 && out[2]==999 && cb.count==2 && cb.seen[0]==727 && cb.seen[1]==471);
    assert(altra_sequence_position_v2(seq,&pos)==1 && pos==4);
    assert(altra_sequence_reset_v2(seq)==1 && altra_sampler_reset_v2(sampler)==1);
    cb.count=0;cb.mode=99;count=999;
    for(unsigned i=0;i<4;i++) out[i]=999;
    assert(altra_sequence_generate_callback_v2(seq,sampler,prompt,2,3,callback,(uint64_t)(uintptr_t)&cb,out,4,&count)==11);
    assert(count==999 && out[0]==999 && cb.count==2);
    assert(altra_sequence_position_v2(seq,&pos)==1 && pos==0);
    cb.count=0;cb.mode=0;
    assert(altra_sequence_generate_callback_v2(seq,sampler,prompt,2,3,callback,(uint64_t)(uintptr_t)&cb,out,4,&count)==1);
    assert(count==3 && out[0]==727 && out[1]==471 && out[2]==263 && out[3]==999 && cb.count==3);
    assert(altra_sequence_reset_v2(seq)==1 && altra_sequence_reset_v2(seq2)==1);
    assert(altra_sampler_reset_v2(sampler)==1 && altra_sampler_reset_v2(sampler2)==1);
    const uint64_t seqs[]={seq,seq2},samplers[]={sampler,sampler2};
    const uint64_t prompts[]={1,9038,1,15043},lengths[]={2,2};
    const uint32_t steps[]={3,2};
    uint64_t batch_out[]={999,999,999,999,999,999},counts[]={999,999};
    const uint64_t wrong_samplers[]={sampler,seq2};
    assert(altra_sequence_generate_batch_v2(seqs,2,wrong_samplers,2,prompts,4,lengths,2,steps,2,batch_out,6,counts,2)==6);
    assert(counts[0]==999 && counts[1]==999 && batch_out[0]==999);
    assert(altra_sequence_position_v2(seq,&pos)==1 && pos==0);
    assert(altra_sequence_position_v2(seq2,&pos)==1 && pos==0);
    assert(altra_sequence_generate_batch_v2(seqs,2,samplers,2,prompts,4,lengths,2,steps,2,batch_out,6,counts,2)==1);
    assert(counts[0]==3 && counts[1]==2 && batch_out[0]==727 && batch_out[1]==471 && batch_out[2]==263 && batch_out[5]==999);
    assert(altra_sequence_position_v2(seq,&pos)==1 && pos==5);
    assert(altra_sequence_position_v2(seq2,&pos)==1 && pos==4);
    assert(altra_sequence_reset_v2(seq2)==1 && altra_sampler_reset_v2(sampler2)==1);
    assert(altra_sequence_generate_v2(seq2,sampler2,prompts+2,2,2,out,4,&count)==1);
    assert(count==2 && batch_out[3]==out[0] && batch_out[4]==out[1]);
    assert(altra_sequence_close_v2(seq)==1 && altra_sequence_close_v2(seq)==6);
    assert(altra_sampler_close_v2(sampler)==1 && altra_sampler_close_v2(sampler)==6);
    assert(altra_sampler_close_v2(sampler2)==1);
    assert(altra_model_close_v2(model)==1 && altra_model_close_v2(model)==6);
    assert(altra_sequence_reset_v2(seq2)==6 && altra_sequence_close_v2(seq2)==1);
    assert(altra_v2_last_trap_code()==0);
    altra_v2_thread_leave();
    puts("C11 native model/context/token/generation and sequence/sampler/pull cancel/callback/batch lifecycle PASS");
    return 0;
}
