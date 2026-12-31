#!/usr/bin/env python3
"""Native role-separated artifact identity: real base and disposable non-executable examples."""
import argparse,copy,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import synth
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def safe(path,tensors):
    h={};data=b""
    for name,shape in tensors:
        count=1
        for n in shape:count*=n
        start=len(data);data+=b"\0"*(4*count)
        h[name]={"shape":shape,"dtype":"F32","data_offsets":[start,len(data)]}
    raw=json.dumps(h,separators=(",",":")).encode()
    raw+=b" "*(-len(raw)%8)
    path.write_bytes(struct.pack("<Q",len(raw))+raw+data)
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path)
    a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve()
    assert sha(m)==TINY_SHA
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);manifest=d/"artifact-roles.json"
        def row(id,role,format,path,parent=TINY_SHA):
            return {"id":id,"role":role,"format":format,"path":str(path),"sha256":sha(path),"bytes":path.stat().st_size,"parent_sha256":parent,"source":"disposable:test-fixture","revision":"test-v1","license":"unknown-not-authorized"}
        base=row("tiny","base","gguf",m,"")
        base.update(source="ggml-org/tiny-llamas",revision="99dd1a73db5a37100bd4ae633f4cfce6560e1567",license="MIT (owner-declared)")
        examples=[
            ("lora","lora",[("layer.lora_A.weight",[1,2]),("layer.lora_B.weight",[2,1])]),
            ("adapter","adapter",[("layer.adapter.weight",[2,2])]),
            ("draft","draft-head",[("draft_head.weight",[2,2])]),
            ("vision","vision-projector",[("vision_projector.weight",[2,2])]),
            ("audio","audio-projector",[("audio_projector.weight",[2,2])]),
        ]
        rows=[base]
        for id,role,tensors in examples:
            dest=d/(id+".safetensors");safe(dest,tensors);rows.append(row(id,role,"safetensors",dest))
        aux=d/"table.bin";aux.write_bytes(b"disposable auxiliary table; not executable")
        rows.append(row("table","auxiliary-table","opaque-table",aux))
        lora=d/"lora.gguf";lora.write_bytes(synth(entries=[("general.architecture",8,"llama"),("general.type",8,"adapter"),("adapter.type",8,"lora"),("general.license",8,"unknown-test-fixture"),("general.source.url",8,"local:test")],tensors=[("layer.lora_a",(1,2),0,0),("layer.lora_b",(2,1),0,32)],payload=40))
        rows.append(row("lora-gguf","lora","gguf",lora))
        source_identity={r["path"]:r["sha256"] for r in rows}
        original_files=set(d.iterdir())
        def call(doc,ok=True,raw=None):
            manifest.write_text(json.dumps(doc) if raw is None else raw)
            before=manifest.read_bytes()
            r=subprocess.run([str(b),"artifact-roles",str(manifest)],capture_output=True,timeout=120)
            assert r.returncode==(0 if ok else 2),(r.returncode,r.stderr[:500],r.stdout[:500])
            assert manifest.read_bytes()==before
            if not ok:assert not r.stdout
            return json.loads(r.stdout) if ok else None
        doc={"schema":1,"artifacts":rows}
        result=call(doc)
        assert result["status"]=="role-inspection-only" and not result["runtime_admitted"]
        assert result["manifest_sha256"]==sha(manifest)
        records=result["role_records"];assert len(records)==8
        assert {r["role"] for r in records}=={"base","lora","adapter","draft-head","vision-projector","audio-projector","auxiliary-table"}
        for expected,actual in zip(rows,records):
            assert actual["id"]==expected["id"] and actual["sha256"]==expected["sha256"] and actual["bytes"]==expected["bytes"] and actual["byte_identity_verified"]
            assert actual["role"]==expected["role"] and actual["format"]==expected["format"]
            assert actual["parent_sha256"]==(expected["parent_sha256"] or None)
            assert actual["parent_identity_bound"]==(expected["role"]!="base")
            assert actual["license_declared_by_owner"]==expected["license"] and not actual["redistribution_authorized"] and not actual["runtime_compatibility_verified"] and not actual["runtime_admitted"] and not actual["provenance_independently_verified"]
            assert "path" not in actual
        assert records[0]["exact_pinned_catalog_byte_identity"]["id"]=="stories15m-q8" and records[0]["declared_origin_matches_pinned_catalog"]
        assert records[0]["catalog_license_evidence"] and all(r["exact_pinned_catalog_byte_identity"] is None for r in records[1:])
        assert records[-1]["license_declared_in_header"]=="unknown-test-fixture" and records[-1]["structural_role_signal"]=="role-header-and-names"
        assert records[-2]["structural_role_signal"]=="declared-only-not-parsed" and records[-2]["tensor_count"]==0
        assert not any(result[k] for k in ("network_requests","source_files_modified","weights_copied_or_bundled","redistribution_authorized"))
        changed=copy.deepcopy(doc);changed["artifacts"][0]["source"]="unverified:other"
        confl=call(changed)["role_records"][0]
        assert confl["exact_pinned_catalog_byte_identity"]["id"]=="stories15m-q8" and not confl["declared_origin_matches_pinned_catalog"] and not confl["provenance_independently_verified"]
        bad=[]
        def alter(index,key,value):
            x=copy.deepcopy(doc);x["artifacts"][index][key]=value;bad.append(x)
        alter(1,"parent_sha256","0"*64);alter(1,"sha256","1"*64);alter(1,"bytes",1)
        alter(1,"role","base");alter(1,"role","audio-projector");alter(4,"role","audio-projector")
        alter(1,"format","gguf");alter(1,"license","");alter(1,"source","bad\norigin")
        alter(1,"id",rows[0]["id"]);alter(1,"path",str(m));alter(1,"sha256",TINY_SHA)
        alter(0,"parent_sha256",TINY_SHA);alter(0,"role","adapter")
        alter(7,"role","vision-projector")
        x=copy.deepcopy(doc);x["unexpected"]=True;bad.append(x)
        x=copy.deepcopy(doc);x["artifacts"][1]["unknown"]=0;bad.append(x)
        x=copy.deepcopy(doc);x["artifacts"].reverse();bad.append(x)
        x=copy.deepcopy(doc);x["artifacts"]=[];bad.append(x)
        link=d/"link.safetensors";link.symlink_to(rows[1]["path"]);alter(1,"path",str(link))
        broken=d/"bad.safetensors";safe(broken,[("x.lora_A.weight",[1,2]),("y.lora_B.weight",[2,1])])
        x=copy.deepcopy(doc);x["artifacts"][1]=row("lora","lora","safetensors",broken);bad.append(x)
        mixed=d/"mixed.safetensors";safe(mixed,[("vision_projector.weight",[1,2]),("ordinary.token_embedding.weight",[2,1])])
        x=copy.deepcopy(doc);x["artifacts"][4]=row("vision","vision-projector","safetensors",mixed);bad.append(x)
        mixed_lora=d/"mixed-lora.safetensors";safe(mixed_lora,[("layer.lora_A.weight",[1,2]),("layer.lora_B.weight",[2,1]),("ordinary.weight",[1,1])])
        x=copy.deepcopy(doc);x["artifacts"][1]=row("lora","lora","safetensors",mixed_lora);bad.append(x)
        for docbad in bad:call(docbad,ok=False)
        call(doc,ok=False,raw='{"schema":1,"schema":1,"artifacts":'+json.dumps(rows)+'}')
        call(doc,ok=False,raw=json.dumps(doc).replace('"role": "base"','"role": "base", "role": "base"',1))
        assert sha(m)==TINY_SHA and all(sha(path)==h for path,h in source_identity.items())
        assert set(d.iterdir())==original_files|{manifest,link,broken,mixed,mixed_lora}
        print(json.dumps({"status":"pass","binary_sha256":sha(b),"real_official_base_sha256":TINY_SHA,"separate_roles":7,"role_records":8,"non_base_records_are_disposable_synthetic":True,"negative_manifest_cases":len(bad)+2,"negative_cli_exit":2,"mixed_role_containers_refused":True,"mismatched_lora_stems_refused":True,"source_path_fields_omitted":True,"source_files_unchanged":True,"no_new_weight_files":True,"runtime_admitted":False,"redistribution_authorized":False}))
if __name__=="__main__":main()
