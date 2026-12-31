#!/usr/bin/env python3
"""Actual exact CPU raw-token dry-run, no numerical generation."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
SHA={"tiny":"2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6","dense":"1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9","qwen":"ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e","qwen3":"9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031","smol":"a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True)
    for name in SHA:p.add_argument("--"+name,type=Path)
    a=p.parse_args();binary=a.altra.resolve()
    def run(model,sha,*extra,ids=(1,),ok=True):
        base=["dry-run","--model",str(model),"--max-tokens","2","--context","128"]
        if sha is not None:base+=["--sha256",sha]
        r=subprocess.run([binary,*base,*map(str,extra),"--ids",*map(str,ids)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(r.returncode,r.stderr,r.stdout)
        if not r.stdout:return None
        doc=json.loads(r.stdout);assert doc["inference_run"] is False and doc["network_requests"] is False
        return doc
    observed=[]
    for name,ids,mode in (("tiny",(1,),"scalar"),("dense",(124894,),"scalar"),("qwen",(9707,),"q8zen4"),("qwen3",(9707,),"q8zen4"),("smol",(1,),"q8zen4")):
        model=getattr(a,name)
        if model is None:continue
        with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA[name]
        r=run(model,SHA[name],"--mode",mode,ids=ids)
        assert r["status"]=="validated-no-inference" and r["input_ids_validated"] and r["graph_validation_passed"]
        assert r["driver"]=="none-cpu-only" and r["gpu_execution_qualified"] is False and r["backend"]=="cpu"
        assert r["model_sha256"]==SHA[name] and "recheck" in r["resource_suggestion"]
        assert r["plan_receipt"]["plan"]["allocation"]["estimated_total_bytes"]>model.stat().st_size
        observed.append({"model":name,"sha256":SHA[name],"allocation":r["plan_receipt"]["plan"]["allocation"],"validated_input_ids":r["input_count"]})
    refused=0
    if a.tiny:
        for digest,extra,ids,reason in [
          (None,[],(1,),"trusted-model-digest-required"),
          ("0"*64,[],(1,),"artifact-or-hardware-identity-refused"),
          (SHA["tiny"],[],(32000,),"token-out-of-range"),
          (SHA["tiny"],["--threads","2"],(1,),"unsupported-mode-or-context"),
          (SHA["tiny"],["--mode","fused"],(1,),"unsupported-mode-or-context")]:
            r=run(a.tiny,digest,*extra,ids=ids,ok=False);assert r["reason"]==reason and r["remedy"];refused+=1
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"malformed.gguf";raw=a.tiny.read_bytes();old=b"blk.0.attn_q.weight";new=b"blk.0.attn_x.weight";info=json.loads(subprocess.check_output([binary,"inspect-gguf",str(a.tiny)]));metadata_end=max(m["offset"]+m["bytes"] for m in info["metadata"]);at=raw.index(old,metadata_end,info["data_offset"]);path.write_bytes(raw[:at]+new+raw[at+len(old):])
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            r=run(path,digest,ok=False);assert r["status"]=="graph-validation-refused" and not r["graph_validation_passed"];refused+=1
    print(json.dumps({"status":"pass","actual_official_models":observed,"refusals":refused,"gpu_qualification":False,"inference_run":False}))
if __name__=="__main__":main()
