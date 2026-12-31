#!/usr/bin/env python3
"""Actual pinned context estimates, native larger-context CPU execution, explicit refusals."""
import argparse,hashlib,json,math,re,struct,subprocess,tempfile,shutil
from pathlib import Path
from verify_gguf_defensive_admission import parse,rewrite
SHA={
"tiny":"2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6",
"qwen":"ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e",
"smol":"a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220",
"dense":"1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9",
}
M=1024*1024
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def header(path):
    with path.open("rb") as f:return parse(f.read(16*M))[0]
def val(md,key,default=None):
    if key not in md:return default
    t,b,*_=md[key]
    if t==8:return b[8:].decode()
    return struct.unpack({4:"<I",5:"<i",6:"<f",10:"<Q",11:"<q",12:"<d"}[t],b)[0]
def expected(profile,md,model_size,ctx):
    if profile=="tiny":state=6*128*288*8;kv=state;rec=0;scratch=16*M
    elif profile=="dense":
        kv=math.ceil(ctx/16)*16*8*512*8;rec=30*3*2048*4;state=kv+rec;scratch=256*M
    else:
        arch=val(md,"general.architecture");emb=val(md,arch+".embedding_length");ff=val(md,arch+".feed_forward_length")
        layers=val(md,arch+".block_count");heads=val(md,arch+".attention.head_count");kvheads=val(md,arch+".attention.head_count_kv",heads)
        vocab=struct.unpack_from("<IQ",md["tokenizer.ggml.tokens"][1])[1]
        state=math.ceil(ctx/16)*16*layers*kvheads*(emb//heads)*8;kv=state;rec=0
        scratch=16*M+(emb*20+ff*6+vocab*3+ctx*4)*8
        if state>512*M or scratch>128*M:return None
    return {"mapped_weight_reserve_bytes":model_size,"kv_reserved_bytes":kv,"recurrent_reserved_bytes":rec,"state_reserved_bytes":state,"scratch_reserved_bytes":scratch,"headroom_bytes":256*M,"host_total_reserve_bytes":model_size+state+scratch+256*M,"streamed_weight_path":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path)
    for k in SHA:p.add_argument("--"+k,type=Path)
    a=p.parse_args();b=a.binary.resolve();profiles=[];generation=[]
    if not any(getattr(a,k) for k in SHA):p.error("at least one exact pinned model is required")
    def raw(*args,code=0,input=None):
        r=subprocess.run([str(b),*map(str,args)],input=input,capture_output=True,timeout=360)
        assert r.returncode==code,(args[:8],r.returncode,r.stdout[:700],r.stderr[-1000:])
        return r
    def budget(path,sha,mode,ctx,prompt,limit,rope="original",code=0):
        return json.loads(raw("context-budget",path,sha,mode,ctx,prompt,limit,rope,code=code).stdout)
    def validate(profile,path,ctx,prompt,limit,mode,row):
        md=header(path);arch=val(md,"general.architecture");model_cap=val(md,arch+".context_length")
        mode_cap=128 if profile=="tiny" or (profile=="dense" and mode=="compat") else 8192
        cap=min(model_cap,mode_cap);available=row["available_host_upper_bound_bytes"]
        assert row["model_declared_context"]==model_cap and row["engine_mode_context_cap"]==mode_cap and row["metadata_and_mode_cap"]==cap
        assert row["artifact_digest_verified"] and row["artifact_sha256"]==SHA[profile] and row["model_file_bytes"]==path.stat().st_size
        assert row["rope_effective"]=="original-unscaled" and row["rope_model_scaling_factor"]==1 and row["rope_frequency_base"]==val(md,arch+".rope.freq_base",10000)
        assert not any(row[k] for k in ("weights_mapped","runtime_admitted","inference_run","network_requests","input_truncated","context_reset","rope_extrapolation_supported","swap_counted_as_ram","long_context_quality_verified"))
        assert row["requested_plan"]==(expected(profile,md,path.stat().st_size,ctx) if ctx<=cap else None)
        maxfit=0
        if available is not None:
            for n in range(1,cap+1):
                x=expected(profile,md,path.stat().st_size,n)
                if x is None or x["host_total_reserve_bytes"]>available:break
                maxfit=n
            assert row["max_fitting_context"]==maxfit and row["max_output_for_prompt_at_fitting_context"]==max(0,maxfit-prompt)
            assert row["max_fitting_plan"]==(expected(profile,md,path.stat().st_size,maxfit) if maxfit else None)
        else:assert row["max_fitting_context"] is None
        assert row["requested_prompt_tokens"]==prompt and row["requested_max_output"]==limit and row["reserved_prompt_plus_output"]==prompt+limit
        return {"profile":profile,"mode":mode,"requested_context":ctx,"declared_context":model_cap,"hardware_fitting_max":maxfit,"state_reserved_bytes":row["requested_plan"]["state_reserved_bytes"] if row["requested_plan"] else None,"status":row["status"],"reason":row["reason"]}
    for profile in SHA:
        m=getattr(a,profile)
        if m is None:continue
        assert digest(m)==SHA[profile]
        if profile=="tiny":ctx,prompt,limit,mode=128,3,2,"scalar"
        elif profile=="dense":ctx,prompt,limit,mode=128,1,1,"compat"
        elif profile=="qwen":ctx,prompt,limit,mode=256,144,1,"q8zen4"
        else:ctx,prompt,limit,mode=1024,512,1,"q8zen4"
        plan=budget(m,SHA[profile],mode,ctx,prompt,limit)
        profiles.append(validate(profile,m,ctx,prompt,limit,mode,plan))
        assert plan["status"]=="estimated-fit"
        # Actual smaller budget refusal preserves input and context.
        too=budget(m,SHA[profile],mode,prompt,prompt,limit,code=2)
        assert too["reason"]=="prompt-plus-output-exceeds-context" and not too["input_truncated"]
        over=budget(m,SHA[profile],mode,plan["metadata_and_mode_cap"]+1,prompt,limit,code=2)
        assert over["reason"]=="context-exceeds-model-mode-cap"
        if profile in ("qwen","smol"):
            tokenized=[int(x) for x in raw("tokenize-model",m,"A small village had many trees, birds, rivers, people, stories, numbers and questions.").stdout.splitlines()]
            distinct=list(dict.fromkeys(tokenized));assert len(distinct)>5
            ids=(tokenized*((prompt+len(tokenized)-1)//len(tokenized)))[:prompt]
            # Use real model-tokenized IDs, both repetition and a distinct
            # suffix, not a semantic long-context quality evaluation.
            ids[-len(distinct):]=distinct;assert len(ids)==prompt and len(set(ids))>5
            unit=["generate","--model",m,"--sha256",SHA[profile],"--mode",mode,"--max-tokens",str(limit),"--threads","1"]
            default=raw(*unit,"--ids",*ids)
            explicit=raw(*unit,"--context",ctx,"--ids-stdin",input=(" ".join(map(str,ids))).encode())
            assert default.stdout==explicit.stdout and len(default.stdout.splitlines())==limit
            def receipt(r,expected_context,predicted):
                text=r.stderr.decode()
                match=re.search(r"ALTRA feature-state (\{[^\n]+\})",text);assert match,text[-1000:]
                q=json.loads(match.group(1));assert q["requested"]["prompt_count"]==prompt and q["requested"]["context"]==expected_context and q["requested"]["max_tokens"]==limit
                assert q["active"]["context_capacity"]==expected_context and q["active"]["generation_limit"]==limit
                match=re.search(r"Llama reference plan: (\{[^\n]+\}); mode=",text);assert match
                rplan=json.loads(match.group(1))
                assert rplan["sha256"]==SHA[profile] and rplan["state_reserved_bytes"]==predicted["requested_plan"]["state_reserved_bytes"]
                assert rplan["workspace_reserved_bytes"]==predicted["requested_plan"]["state_reserved_bytes"]+predicted["requested_plan"]["scratch_reserved_bytes"]
                return q
            default_plan=budget(m,SHA[profile],mode,prompt+limit,prompt,limit,"none")
            d=receipt(default,prompt+limit,default_plan);e=receipt(explicit,ctx,plan)
            bad=raw(*unit,"--context",prompt,"--ids",*ids,code=2);assert not bad.stdout
            generation.append({"profile":profile,"actual_prompt_tokens":len(ids),"distinct_actual_token_ids":len(set(ids)),"default_requested_context":d["requested"]["context"],"explicit_requested_context":e["requested"]["context"],"default_active_context":d["active"]["context_capacity"],"explicit_active_context":e["active"]["context_capacity"],"output_ids":[int(x) for x in default.stdout.splitlines()],"default_explicit_exact":True,"too_small_refused":True,"quality_claim":False})
        elif profile=="dense":
            r=raw("generate","--model",m,"--sha256",SHA[profile],"--mode","compat","--context",128,"--max-tokens",1,"--ids",124894)
            q=json.loads(re.search(r"ALTRA feature-state (\{[^\n]+\})",r.stderr.decode()).group(1))
            assert q["active"]["context_capacity"]==128 and len(r.stdout.splitlines())==1
            assert not raw("generate","--model",m,"--sha256",SHA[profile],"--mode","compat","--context",129,"--max-tokens",1,"--ids",124894,code=2).stdout
            generation.append({"profile":"dense","actual_prompt_tokens":1,"active_context":128,"output_ids":[int(x) for x in r.stdout.splitlines()],"compat_above128_refused":True,"quality_claim":False})
        assert digest(m)==SHA[profile]
    selected=next(k for k in SHA if getattr(a,k) is not None)
    invalid=budget("/definitely/nonexistent/altra.gguf",SHA[selected],"scalar",128,3,1,"yarn",code=2)
    assert invalid["reason"]=="unsupported-rope-policy" and not invalid["weights_mapped"]
    if a.tiny is not None:
        tiny=a.tiny.resolve()
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);changed=d/"scaled.gguf"
            rope_keys=("llama.rope.scaling.type","llama.rope.scaling.factor")
            drop=tuple(k for k in rope_keys if k in header(tiny))
            changed.write_bytes(rewrite(tiny.read_bytes(),[(rope_keys[0],8,"linear"),(rope_keys[1],6,2.0)],drop=drop))
            # Prove the changed GGUF remains structurally readable, not a
            # malformed-header false positive for an unsupported policy.
            inspection=json.loads(raw("inspect-gguf",changed).stdout)
            assert inspection["status"]=="structurally-verified"
            assert val(header(changed),rope_keys[0])=="linear" and val(header(changed),rope_keys[1])==2.0
            invalid=budget(changed,SHA["tiny"],"scalar",128,3,1,code=2)
            assert invalid["reason"]=="unsupported-model-rope-scaling" and not invalid["weights_mapped"]
            assert not raw("generate","--model",changed,"--context",128,"--max-tokens",1,"--ids",1,code=2).stdout
            bad=d/"wrong.gguf";shutil.copyfile(tiny,bad)
            with bad.open("r+b") as f:f.seek(-1,2);v=f.read(1);f.seek(-1,2);f.write(bytes([v[0]^1]))
            invalid=budget(bad,SHA["tiny"],"scalar",128,3,1,code=2)
            assert invalid["reason"]=="artifact-digest-mismatch"
    print(json.dumps({"status":"pass","binary_sha256":digest(b),"actual_profiles":profiles,"actual_generations":generation,"unsupported_rope_before_file_read":True,"unsupported_scaled_metadata_refused":True if a.tiny is not None else None,"tampered_exact_size_refused":True if a.tiny is not None else None,"originals_unchanged":True,"long_context_quality_claim":False}))
if __name__=="__main__":main()
