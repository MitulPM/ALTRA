#!/usr/bin/env python3
"""Actual immutable installation/revision selection and second structural adapter."""
import argparse,hashlib,json,os,struct,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
GGUF="ALTRA_ADAPTER_V1:gguf-scalar-metadata-projection"
SAFE="ALTRA_ADAPTER_V1:safetensors-structure-projection"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(binary,tiny):
    assert sha(tiny)==SHA
    def run(*args,ok=True):
        r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=40)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr[-500:],r.stdout[:100])
        if not ok:assert not r.stdout
        return json.loads(r.stdout) if ok else None
    with tempfile.TemporaryDirectory(prefix="altra-extension-catalog-") as tmp:
        d=Path(tmp);catalog=d/"modules"
        def module(name,magic,body):
            p=d/name;p.write_text(magic+"\nid=inventory\n"+body);p.chmod(0o600);return p,sha(p)
        a,ash=module("one",GGUF,"field=arch:general.architecture\n")
        b,bsh=module("two",GGUF,"field=ctx:llama.context_length\n")
        c,csh=module("three",SAFE,"field=count:tensor_count\nfield=bytes:payload_bytes\nfield=metadata:metadata_count\nfield=offset:data_offset\n")
        assert run("extension-catalog-init",catalog)["created_private_catalog"] and catalog.stat().st_mode&0o777==0o700
        assert run("extension-catalog-list",catalog)["verified_entries"]==[]
        for mod,h in ((a,ash),(b,bsh),(c,csh)):
            r=run("extension-catalog-install",catalog,mod,h)
            assert r["id"]=="inventory" and r["sha256"]==h and r["durable"] and r["temporary_clean"] and not r["automatic_discovery"]
            copy=catalog/f"inventory.{h}.adapter"
            assert copy.read_bytes()==mod.read_bytes() and copy.stat().st_mode&0o777==0o600
        expected_list={ash:"gguf-scalar-metadata-projection",bsh:"gguf-scalar-metadata-projection",csh:"safetensors-structure-projection"}
        listing=run("extension-catalog-list",catalog)
        assert {r["sha256"]:r["kind"] for r in listing["verified_entries"]}==expected_list
        assert not listing["implicit_latest"] and not listing["automatic_discovery"]
        old=run("extension-catalog-run",catalog,"inventory",ash,tiny,SHA,10000)
        new=run("extension-catalog-run",catalog,"inventory",bsh,tiny,SHA,10000)
        assert old["fields"]=={"arch":run("metadata-get",tiny,"general.architecture",0,1)}
        assert new["fields"]=={"ctx":run("metadata-get",tiny,"llama.context_length",0,1)}
        # Real selected original Tiny F32 rows, not invented model weights.
        raw=tiny.read_bytes();_,ts,_,_,base,_=parse(raw)
        payload=b"";hdr={"__metadata__":{"source":SHA}}
        for name in ("output_norm.weight","blk.0.attn_norm.weight"):
            dims,code,off=ts[name];assert code==0 and len(dims)==1
            start=len(payload);payload+=raw[base+off:base+off+dims[0]*4]
            hdr[name]={"dtype":"F32","shape":list(dims),"data_offsets":[start,len(payload)]}
        header=json.dumps(hdr,separators=(",",":")).encode();header+=b" "*(-len(header)%8)
        model=d/"derived.safetensors";model.write_bytes(struct.pack("<Q",len(header))+header+payload);msha=sha(model)
        expected=run("inspect-safetensors",model)
        safe=run("extension-catalog-run",catalog,"inventory",csh,model,msha,10000)
        assert safe["adapter_sha256"]==csh and safe["model_sha256"]==msha and not safe["runtime_admission"]
        for alias,field in [("count","tensor_count"),("bytes","payload_bytes"),("metadata","metadata_count"),("offset","data_offset")]:
            r=safe["fields"][alias];assert r["key"]==field and r["typed"]["value"]==str(expected[field]) and r["typed"]["type"]=="u64-decimal" and not r["runtime_verified"]
        assert expected["tensor_count"]==2 and expected["payload_bytes"]==len(payload) and expected["data_offset"]==8+len(header)
        # Installation retains exact selected bytes despite disposable source
        # later being edited or removed; no implicit latest alias is used.
        a.write_text("changed disposable source");b.unlink()
        assert run("extension-catalog-run",catalog,"inventory",ash,tiny,SHA,10000)==old
        assert run("extension-catalog-run",catalog,"inventory",bsh,tiny,SHA,10000)==new
        snapshot={p.name:sha(p) for p in catalog.iterdir()}
        zero="0"*64
        refusals=[
            ("extension-catalog-init",catalog),
            ("extension-catalog-install",catalog,c,csh),
            ("extension-catalog-install",catalog,a,ash),
            ("extension-catalog-run",catalog,"inventory",zero,tiny,SHA,10000),
            ("extension-catalog-run",catalog,"missing",ash,tiny,SHA,10000),
            ("extension-catalog-run",catalog,"inventory",ash,tiny,zero,10000),
            ("extension-catalog-run",catalog,"inventory",csh,tiny,SHA,10000),
            ("extension-catalog-run",catalog,"inventory",ash,model,msha,10000),
        ]
        for args in refusals:run(*args,ok=False)
        # Corruption or unrelated entries block discovery and any new install.
        unknown=catalog/"unrelated.txt";unknown.write_text("preserve")
        mod,h=module("four",GGUF,"field=name:general.name\n")
        run("extension-catalog-list",catalog,ok=False)
        run("extension-catalog-install",catalog,mod,h,ok=False)
        assert unknown.read_text()=="preserve";unknown.unlink()
        installed=catalog/f"inventory.{ash}.adapter";content=installed.read_bytes();installed.write_bytes(b"tampered")
        run("extension-catalog-list",catalog,ok=False)
        run("extension-catalog-install",catalog,mod,h,ok=False)
        run("extension-catalog-run",catalog,"inventory",ash,tiny,SHA,10000,ok=False)
        assert installed.read_bytes()==b"tampered";installed.write_bytes(content)
        assert {p.name:sha(p) for p in catalog.iterdir()}==snapshot
        assert run("extension-catalog-list",catalog)==listing
        assert run("extension-catalog-run",catalog,"inventory",ash,tiny,SHA,10000)==old
        assert sha(tiny)==SHA and sha(model)==msha
        return {"schema":1,"binary_sha256":sha(binary),"source_sha256":SHA,"installed_exact_revisions":3,"distinct_module_kinds":2,"actual_safetensors_derived_source_sha256":msha,"actual_safetensors_tensors":2,"actual_selected_gguf_fields":2,"actual_selected_safetensors_fields":4,"refusals":len(refusals)+5,"immutable_catalog_recovered":True,"original_unchanged":True,"scope":"Explicit private persistent owner-pinned declarative modules, existing native GGUF and safetensors structural adapters isolated through same fixed Linux worker; no executable or arbitrary architecture/backend plugin, no safetensors inference."}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args();r=verify(a.altra.resolve(),a.tiny.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r,indent=2))
