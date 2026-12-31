#!/usr/bin/env python3
"""Independently measured codec and frozen real Tiny calibration/held-out qualification."""
import hashlib,json,math,os,random,statistics,struct,subprocess,sys,tempfile,time
from pathlib import Path
from verify_kv_block import encode as original_encode
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
Q8="kv-q8-block8-mse";F="f32"
LAYOUTS=((Q8,F),(F,Q8),(Q8,Q8))
CALIBRATION=[1,306,1724]*5+[306,1724]
HELDOUT={"short":[1,9038,2501],"long":[1]+[9038,263,931]*8}
STEPS=4
MAX_LOGIT_ABS=0.1
def f32(x):return struct.unpack("<f",struct.pack("<f",x))[0]
def bits(x):return struct.unpack("<I",struct.pack("<f",x))[0]
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def codes(x,d):
    out=[]
    for v in x:
        q=f32(v/d);out.append(max(-127,min(127,math.floor(q+.5) if q>=0 else math.ceil(q-.5))))
    return out
def loss(x,d):
    return sum((v-f32(q*d))**2 for v,q in zip(x,codes(x,d)))
def encode(x):
    packed=[];scales=[];decoded=[];initial=final=0.;wins=0
    for i in range(0,len(x),8):
        row=x[i:i+8];high=max(map(abs,row));d=f32(high/127) if high else 1.
        q=codes(row,d);xx=sum(v*v for v in q)
        before=loss(row,d);initial+=before
        refit=f32(sum(v*k for v,k in zip(row,q))/xx) if xx else d
        if math.isfinite(refit) and refit>0 and loss(row,refit)<before:d=refit;wins+=1
        final+=loss(row,d);q=codes(row,d)
        scales.append(bits(d));packed.extend(k+127 for k in q);decoded.extend(bits(f32(k*d)) for k in q)
    return bytes(packed).hex(),scales,decoded,initial,final,wins
def reserve(context,k,v):
    n=((context+15)//16)*6*288*16
    return int(n*sum(4 if p==F else 1.5 for p in (k,v)))
def verify(binary,model):
    bd=digest(binary);assert digest(model)==SHA
    cpu=min(os.sched_getaffinity(0));base=["taskset","-c",str(cpu),str(binary)]
    def native(*args,refuse=False):
        cmd=[*base,*map(str,args)]
        with tempfile.TemporaryDirectory(prefix="altra-kvblock8") as d:
            stdout=Path(d)/"stdout";stderr=Path(d)/"stderr"
            with stdout.open("wb") as out,stderr.open("wb") as err:
                start=time.monotonic();p=subprocess.Popen(cmd,stdout=out,stderr=err)
                while True:
                    pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                    if pid:break
                    if time.monotonic()-start>180:
                        p.kill();_,status,usage=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status)
                        raise TimeoutError(cmd[:5])
                    time.sleep(.01)
                p.returncode=os.waitstatus_to_exitcode(status);wall=time.monotonic()-start
            output=stdout.read_bytes();error=stderr.read_bytes()
        if refuse:
            assert p.returncode!=0 and not output,(p.returncode,output[:200],error[-500:])
            return
        assert p.returncode==0,(p.returncode,output[:200],error[-1000:])
        return json.loads(output),wall,usage.ru_maxrss
    rng=random.Random(836)
    x=[0.]*32+[f32(rng.uniform(-4,7)) for _ in range(64)]+[f32(i/15) for i in range(-16,16)]
    out,_,_=native("kv-block-codec",Q8,*map(bits,x))
    p,s,d,before,after,wins=encode(x)
    assert (out["packed_hex"],out["scale_f32_bits"],out["decoded_f32_bits"])==(p,s,d) and after<before and wins>0
    for old in ("kv-q8-block32","kv-q4-block32"):
        oldout,_,_=native("kv-block-codec",old,*map(bits,x))
        assert (oldout["packed_hex"],oldout["scale_f32_bits"],oldout["decoded_f32_bits"])==original_encode(x,old)
    native("kv-block-codec",Q8,0x7f800000,*([0]*31),refuse=True)
    native("llama-kv-run-ids",model,SHA,33,STEPS,Q8,F,1,refuse=True)
    native("llama-kv-block-run",model,"0"*64,33,STEPS,Q8,F,1,refuse=True)
    native("llama-kv-block-run",model,SHA,33,STEPS,"unknown",F,1,refuse=True)
    def callrun(ids,layout):
        k,v=layout;ctx=len(ids)+STEPS
        command="llama-kv-run-ids" if layout==(F,F) else "llama-kv-block-run"
        r,wall,rss=native(command,model,SHA,ctx,STEPS,k,v,*ids)
        assert r["k_precision"]==k and r["v_precision"]==v
        assert r["reserved_kv_payload_bytes"]==reserve(ctx,k,v)
        assert r["allocated_kv_payload_bytes"]==reserve(r["committed_positions"],k,v)
        return {"result":r,"wall_seconds":wall,"observed_max_rss_kib":rss}
    def assess(ids,layout):
        k,v=layout;ctx=len(ids)+STEPS
        r,_,_=native("llama-kv-block-compare",model,SHA,ctx,STEPS,k,v,*ids)
        g=callrun(ids,layout)
        assert r["changed_dtype_refused"] and r["changed_model_identity_refused"] and r["cached_continuation_exact_logits"]
        assert r["reserved_kv_payload_bytes"]==reserve(ctx,k,v)
        assert r["allocated_kv_payload_bytes"]==reserve(r["committed_positions"],k,v)
        maxerr=max(z["max_abs_logit_error"] for z in r["per_token"])
        assert math.isfinite(maxerr)
        ok=all(z["same_argmax"] for z in r["per_token"]) and g["result"]["token_ids"]==r["baseline_decode_ids"] and maxerr<=MAX_LOGIT_ABS
        return {"layout":layout,"quality_pass":ok,"max_abs_logits":maxerr,"comparison":r,"free_generation":g}
    calibration=[assess(CALIBRATION,layout) for layout in LAYOUTS]
    feasible=[x for x in calibration if x["quality_pass"]]
    # No held-out fitting: strict quality then actual allocation, logit error,
    # and lexicographic fixed tuple break ties. If no admitted calibration,
    # still evaluate predeclared K-only as negative-control, never qualify.
    selected=tuple(min(feasible,key=lambda x:(x["comparison"]["reserved_kv_payload_bytes"],x["max_abs_logits"],x["layout"]))["layout"]) if feasible else LAYOUTS[0]
    print(f"calibration pass {[x['quality_pass'] for x in calibration]}, selected {selected}",file=sys.stderr,flush=True)
    cases=[]
    for name,ids in HELDOUT.items():
        assessment=assess(ids,selected);pairs=[]
        for order in [("reference","candidate"),("candidate","reference")]:
            values={k:callrun(ids,(F,F) if k=="reference" else selected) for k in order}
            pairs.append({"order":order,**values})
        assert all(p["reference"]["result"]["token_ids"]==assessment["comparison"]["baseline_decode_ids"] for p in pairs)
        assert all(p["candidate"]["result"]["token_ids"]==assessment["free_generation"]["result"]["token_ids"] for p in pairs)
        ratio=statistics.median(p["candidate"]["wall_seconds"] for p in pairs)/statistics.median(p["reference"]["wall_seconds"] for p in pairs)
        reduction=1-reserve(len(ids)+STEPS,*selected)/reserve(len(ids)+STEPS,F,F)
        perf=ratio<=1.05 and all(p["candidate"]["wall_seconds"]<=1.05*p["reference"]["wall_seconds"] for p in pairs) and reduction>=.25
        cases.append({"name":name,"prompt":ids,"quality":assessment,"pairs":pairs,"candidate_to_reference_median_fresh_wall":ratio,"reserved_reduction_fraction":reduction,"performance_pass":perf})
        print(f"{name}: quality {assessment['quality_pass']}, maxerr {assessment['max_abs_logits']}, ratio {ratio:.3f}",file=sys.stderr,flush=True)
    accepted=bool(feasible) and all(c["quality"]["quality_pass"] and c["performance_pass"] for c in cases)
    assert digest(model)==SHA and digest(binary)==bd
    return {"schema":1,"binary_sha256":bd,"model_sha256":SHA,"cpu_affinity":[cpu],"codec_independent_exact_values":len(x),"codec_refitted_blocks":wins,"codec_initial_squared_error":before,"codec_final_squared_error":after,"legacy_codec_exact":True,"refusals":4,"calibration_prompt":CALIBRATION,"calibration":calibration,"selected_before_heldout":selected,"calibration_qualified":bool(feasible),"heldout":cases,"max_abs_logit_threshold":MAX_LOGIT_ABS,"native_f32_always_selectable":True,"candidate_qualification":accepted,"decision":"eligible-scoped-only" if accepted else "retain-experiment-reject-promotion","default_changed":False,"host_noise_controlled":False,"full_f32_shadow":False,"physical_gpu_claimed":False,"source_unchanged":True}
if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
