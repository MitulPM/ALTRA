#!/usr/bin/env python3
"""Actual independently packed native converted draft + separate verifier."""
import argparse,ctypes as C,hashlib,json,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import decoder,encoder,read
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
REF_SHA="7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157"
MODE="q4k-converted-ffn-down"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,base,reference):
    assert digest(base)==SHA and digest(reference)==REF_SHA
    lib=C.CDLL(str(reference));raw=base.read_bytes();md,ts,_,_,offset,_=parse(raw)
    roles={f"blk.{i}.ffn_down.weight" for i in range(6)}
    def cli(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
        assert (r.returncode==0)==ok,(args[:3],r.returncode,r.stdout[:100],r.stderr[-500:])
        if not ok:assert not r.stdout
        return r.stdout
    def ids(p,sha,prompt,steps):return list(map(int,cli("generate","--model",p,"--sha256",sha,"--mode","scalar","--context",128,"--max-tokens",steps,"--ids",*prompt).split()))
    with tempfile.TemporaryDirectory(prefix="altra-real-draft-convert-") as d:
        d=Path(d);draft=d/"draft.gguf"
        receipt=json.loads(cli("tiny-draft-convert",base,SHA,draft));dsha=digest(draft)
        assert receipt["profile"]==MODE and receipt["source_sha256"]==SHA and receipt["draft_sha256"]==dsha and receipt["changed_tensors"]==6 and receipt["preserved_tensors"]==51 and receipt["target_type"]==12
        assert receipt["draft_bytes"]==draft.stat().st_size<receipt["source_bytes"]==base.stat().st_size and receipt["durable"] and receipt["temp_clean"] and receipt["source_unchanged"] and not receipt["draft_trained"]
        converted=draft.read_bytes();dm,dt,_,_,db,_=parse(converted)
        assert set(ts)==set(dt)
        for k,v in md.items():
            if k!="general.file_type":assert dm[k][:2]==v[:2]
        assert "general.file_type" not in dm and dm["altra.requant.source_sha256"][1][8:].decode()==SHA
        checked_rows=0;checked_blocks=0
        for n,(dims,code,_) in ts.items():
            assert dt[n][0]==dims
            source=read(raw,ts,offset,n);actual=read(converted,dt,db,n)
            if n in roles:
                assert code==8 and dt[n][1]==12 and dims==(768,288)
                expected=encoder(lib,12,decoder(lib,8,dims,source));assert actual==expected
                checked_rows+=288;checked_blocks+=288*3
            else:assert dt[n][1]==code and source==actual
        prompt=[1,9038,2501];steps=8
        target=ids(base,SHA,prompt,steps);assert target==[263,931,29892,727,471,263,2217,7826]
        draft_plain=ids(draft,dsha,prompt,steps)
        args=[base,SHA,draft,dsha,128,steps,4,0,"cpu",1,"f32",MODE,1024**3,"refuse",*prompt]
        events=[json.loads(x) for x in cli("tiny-draft-verify",*args).splitlines()]
        cfg,finish=events[0],events[-1]
        assert cfg["converted_draft_verified"] and cfg["draft_quant"]==MODE and cfg["draft_sha256"]==dsha and not cfg["semantic_descriptive_exclusions"]
        assert finish["token_ids"]==target and finish["proposed_tokens"]>0 and not finish["speed_claimed"] and not finish["fallback_occurred"]
        prefix=list(prompt);count=0;accepted=0
        for ev in events[1:-1]:
            proposals=ev["proposed_ids"];count+=len(proposals);accepted+=ev["accepted_prefix"]
            if proposals:assert proposals==ids(draft,dsha,prefix,len(proposals))
            assert proposals[:ev["accepted_prefix"]]==ev["committed_ids"][:ev["accepted_prefix"]]
            prefix+=ev["committed_ids"]
        assert prefix==prompt+target and count==finish["proposed_tokens"] and accepted==finish["accepted_tokens"]
        exact=args.copy();exact[11]="q8-tokenizer-exact";cli("tiny-draft-verify",*exact,ok=False)
        cli("tiny-draft-convert",base,SHA,draft,ok=False)
        cli("tiny-draft-convert",base,"0"*64,d/"new.gguf",ok=False)
        wrong=args.copy();wrong[3]="0"*64;cli("tiny-draft-verify",*wrong,ok=False)
        # Valid GGUF with one altered selected packed byte and unselected byte:
        # owner-authorized digest alone cannot approve false derivation.
        offsets=[db+dt["blk.0.ffn_down.weight"][2]+5,db+dt["output_norm.weight"][2]+4,dm["tokenizer.ggml.model"][3]-1]
        for at in offsets:
            with draft.open("r+b") as f:
                f.seek(at);old=f.read(1);f.seek(at);f.write(bytes([old[0]^1]))
            altered=args.copy();altered[3]=digest(draft);cli("tiny-draft-verify",*altered,ok=False)
            with draft.open("r+b") as f:f.seek(at);f.write(old)
            assert digest(draft)==dsha
        # Canonical repeat after removing only disposable draft.
        draft.unlink();again=json.loads(cli("tiny-draft-convert",base,SHA,draft));assert again==receipt and digest(draft)==dsha
        assert set(p.name for p in d.iterdir())=={draft.name}
    assert digest(base)==SHA
    return dict(schema=1,binary_sha256=digest(binary),base_sha256=SHA,draft_sha256=dsha,reference_sha256=REF_SHA,source_bytes=receipt["source_bytes"],draft_bytes=receipt["draft_bytes"],changed_roles=6,preserved_roles=51,independent_packed_rows=checked_rows,independent_packed_blocks=checked_blocks,canonical_repeat=True,target_token_ids=target,draft_token_ids=draft_plain,actual_proposed=finish["proposed_tokens"],actual_accepted=finish["accepted_tokens"],mismatch_windows=finish["mismatch_windows"],independent_proposal_oracle=True,refusals=7,source_unchanged=True,draft_trained=False,speed_claimed=False,auxiliary_multimodal_conversion=False)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("altra","model","reference","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.altra.resolve(),a.model.resolve(),a.reference.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
