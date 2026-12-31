#!/usr/bin/env python3
"""Actual native registry candidates + independent mutation refusals."""
import argparse,json,subprocess,tempfile
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--tiny",type=Path);p.add_argument("--dense",type=Path);p.add_argument("--qwen",type=Path);p.add_argument("--qwen3",type=Path);p.add_argument("--moe",type=Path);p.add_argument("--smol",type=Path);a=p.parse_args()
    binary=a.altra.resolve()
    def run(*args,ok=True):
        r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=90)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr)
        return json.loads(r.stdout)
    doc=run("architecture-registry")
    assert doc["registry_version"]==1 and doc["unknown_architecture"]=="refuse"
    rows={x["family"]:x for x in doc["entries"]}
    assert len(rows)==6 and not doc["runtime_admission"]
    assert all(x["authoritative_validator"] and x["graph_primitive_family"] and x["classification_not_execution"] for x in rows.values())
    cases=[
        (a.tiny,"tinystories-llama-reference",True),
        (a.dense,"lfm2.5-dense-q8-reference",True),
        (a.qwen,"qwen2-pinned-raw-experimental",True),
        (a.qwen3,"qwen3-pinned-raw-experimental",True),
        (a.moe,"lfm2-moe-pinned-q8",False),
        (a.smol,"llama-dense-experimental",True),
    ]
    observed=[]
    for model,family,preflight in cases:
        if model is None:continue
        r=run("architecture-check",model,"128")
        assert r["family"]==family and r["core_roles_passed"] and r["additional_header_preflight_passed"]==preflight
        assert not r["runtime_validated"] and not r["numerical_execution"]
        observed.append({"family":family,"observed_header_preflight":preflight})
    negative=0
    if a.tiny:
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);source=a.tiny.read_bytes()
            info=run("inspect-gguf",a.tiny)
            metadata_end=max(m["offset"]+m["bytes"] for m in info["metadata"])
            architecture=next(m for m in info["metadata"] if m["key"]=="general.architecture")
            for old,new in [(b"token_embd.weight",b"roken_embd.weight"),(b"llama",b"other")]:
                assert len(old)==len(new)
                path=d/"bad.gguf"
                if old==b"llama":
                    at=source.index(old,architecture["offset"],architecture["offset"]+architecture["bytes"])
                else:
                    at=source.index(old,metadata_end,info["data_offset"])
                path.write_bytes(source[:at]+new+source[at+len(old):])
                r=run("architecture-check",path,"128",ok=False)
                assert not r["core_roles_passed"] and not r["runtime_validated"]
                negative+=1
            r=run("architecture-check",a.tiny,"129",ok=False)
            assert r["core_roles_passed"] and not r["additional_header_preflight_passed"];negative+=1
    print(json.dumps({"status":"pass","registry_entries":len(rows),"actual_model_checks":observed,"negative_header_cases":negative,"runtime_qualification_inferred":False}))
if __name__=="__main__":main()
