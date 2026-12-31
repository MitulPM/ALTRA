#!/usr/bin/env python3
"""Native ordinary separate-draft controls on an explicit derived Tiny Q4K draft."""
import argparse, hashlib, json, pathlib, subprocess, tempfile
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
MODE="q4k-converted-ffn-down"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    p=argparse.ArgumentParser()
    for k in ("binary","target","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
    a=p.parse_args();b=a.binary.resolve(strict=True);m=a.target.resolve(strict=True);assert digest(m)==SHA
    def run(*args,ok=True):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(args[:8],r.returncode,r.stderr[-800:])
        if not ok:assert not r.stdout
        return r
    def ids(p,sha,prompt,n):return list(map(int,run("generate","--model",p,"--sha256",sha,"--context",128,"--max-tokens",n,"--ids",*prompt).stdout.split()))
    prompt=[1,9038,2501];n=8;expected=ids(m,SHA,prompt,n);assert expected==[263,931,29892,727,471,263,2217,7826]
    with tempfile.TemporaryDirectory(prefix="altra-draft-control-") as td:
        draft=pathlib.Path(td)/"draft.gguf";converted=json.loads(run("tiny-draft-convert",m,SHA,draft).stdout);dsha=digest(draft)
        assert converted["draft_sha256"]==dsha and converted["source_sha256"]==SHA and converted["profile"]==MODE
        base=["generate","--model",m,"--sha256",SHA,"--context",128,"--max-tokens",n]
        common=["--spec-type","separate","--draft-model",draft,"--draft-sha256",dsha,"--draft-depth",4,"--draft-device","cpu","--draft-kv","f32"]
        tail=["--ids",*prompt]
        def witness(context,cap=1024**3):
            r=run(*base,*common,"--draft-quant",MODE,"--draft-context",context,"--draft-threads",1,"--trace","true","--ram-limit",cap,*tail)
            events=[json.loads(x) for x in r.stdout.splitlines()]
            cfg,finish=events[0],events[-1]
            state=[json.loads(x.split("ALTRA draft-state ",1)[1]) for x in r.stderr.decode().splitlines() if x.startswith("ALTRA draft-state ")]
            assert len(state)==1;state=state[0]
            size=6*context*288*8
            assert cfg["draft_context"]==context and cfg["draft_state_bytes"]==cfg["draft_trial_state_reserved_bytes"]==size and cfg["target_state_bytes"]==6*128*288*8
            assert state["actual_draft_state_bytes"]==state["trial_reserved_bytes"]==size and state["draft_threads"]==1 and state["draft_device"]=="cpu" and state["quant_verified"]==MODE
            assert state["joint_admitted_bytes"]==cfg["joint_admitted_bytes"]<=cap
            assert cfg["converted_draft_verified"] and cfg["draft_quant"]==MODE and cfg["draft_sha256"]==dsha
            assert finish["token_ids"]==expected and finish["proposed_tokens"]>0 and not finish["speed_claimed"] and not finish["fallback_occurred"]
            prefix=list(prompt);proposed=accepted=0
            for e in events[1:-1]:
                if e["proposed_ids"]:assert e["proposed_ids"]==ids(draft,dsha,prefix,len(e["proposed_ids"]))
                assert e["proposed_ids"][:e["accepted_prefix"]]==e["committed_ids"][:e["accepted_prefix"]]
                proposed+=len(e["proposed_ids"]);accepted+=e["accepted_prefix"];prefix+=e["committed_ids"]
            assert proposed==finish["proposed_tokens"] and accepted==finish["accepted_tokens"] and prefix==prompt+expected
            return cfg,finish,state
        wide=witness(128);tight=witness(11)
        assert wide[1]==tight[1]
        saved=2*6*(128-11)*288*8
        assert wide[0]["joint_admitted_bytes"]-tight[0]["joint_admitted_bytes"]==saved
        cap=tight[0]["joint_admitted_bytes"]
        exact=witness(11,cap);assert exact==tight
        for flag,val in [("--draft-context",0),("--draft-context",10),("--draft-context",129),("--draft-threads",2),("--draft-quant","q4"),("--draft-quant","q8-tokenizer-exact"),("--draft-kv","f16")]:
            if flag=="--draft-kv":opts=common[:-2]+[flag,val]
            else:opts=common+[flag,val]
            r=run(*base,*opts,"--trace","true",*tail,ok=False)
            assert b"ALTRA draft-state " not in r.stderr
        for flag,val in [("--draft-context",11),("--draft-threads",1),("--draft-quant",MODE)]:
            r=run(*base,flag,val,*tail,ok=False);assert b"ALTRA draft-state " not in r.stderr
        r=run(*base,*common,"--draft-quant",MODE,"--draft-context",11,"--ram-limit",cap-1,*tail,ok=False)
        assert b"joint-memory-admission" in r.stderr and b"ALTRA draft-state " not in r.stderr
        r=run(*base,*common,"--draft-quant",MODE,"--draft-context",11,"--draft-context",11,*tail,ok=False)
        assert b"duplicate" in r.stderr
        plain=run(*base,*common,"--draft-quant",MODE,"--draft-context",11,"--draft-threads",1,*tail)
        assert list(map(int,plain.stdout.split()))==expected and b"ALTRA draft-state " in plain.stderr
        assert digest(draft)==dsha and digest(m)==SHA
    result={"binary_sha256":digest(b),"target_sha256":SHA,"derived_draft_sha256":dsha,"actual_target_ids":expected,"actual_wide_state":wide[2],"actual_tight_state":tight[2],"exact_joint_cap_replay":True,"reserved_bytes_saved":saved,"independent_proposal_oracle":True,"actual_proposed":tight[1]["proposed_tokens"],"actual_accepted":tight[1]["accepted_tokens"],"refusals":12,"ordinary_untraced_output_exact":True,"source_unchanged":True,"speed_claimed":False,"physical_device_claimed":False}
    a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
if __name__=="__main__":main()
