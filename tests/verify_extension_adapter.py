#!/usr/bin/env python3
"""Actual fixed-worker declarative adapter and process/protocol failures."""
import argparse,hashlib,json,os,struct,subprocess,tempfile,time
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
MAGIC="ALTRA_ADAPTER_V1:gguf-scalar-metadata-projection"
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def verify(binary,model):
    assert digest(model)==SHA
    md,*_=parse(model.read_bytes())
    def run(*args,ok=True):
        p=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=40,env={**os.environ,"ALTRA_ADAPTER_TEST_SENTINEL":"not-for-worker"})
        assert (p.returncode==0)==ok,(args,p.returncode,p.stderr[-500:],p.stdout[:100])
        if not ok:assert not p.stdout
        return p
    def j(*args,ok=True):
        p=run(*args,ok=ok);return json.loads(p.stdout) if ok else None
    with tempfile.TemporaryDirectory(prefix="altra-declarative-adapter-") as temp:
        d=Path(temp)
        def manifest(name,text,mode=0o600):
            p=d/name;p.write_text(text);p.chmod(mode);return p,digest(p)
        fields={"architecture":"general.architecture","context":"llama.context_length","tokenizer":"tokenizer.ggml.model"}
        a,ash=manifest("inventory.adapter",MAGIC+"\nid=inventory\n"+"".join(f"field={k}:{v}\n" for k,v in fields.items()))
        b,bsh=manifest("alternate.adapter",MAGIC+"\nid=alternate\nfield=ctx:llama.context_length\nfield=kind:general.architecture\n")
        for p,h,n in [(a,ash,3),(b,bsh,2)]:
            reg=j("extension-adapter-register",p,h)
            assert reg["sha256"]==h and reg["adapter_abi"]==1 and reg["fields"]==n and not reg["automatic_discovery"] and not reg["persistent_registration"] and not reg["executable_extension"]
        actual=j("extension-adapter-run",a,ash,model,SHA,10000)
        assert actual["adapter_abi"]==1 and actual["adapter_id"]=="inventory" and actual["adapter_sha256"]==ash and actual["model_sha256"]==SHA and actual["metadata_only"] and not actual["runtime_admission"]
        assert set(actual["fields"])==set(fields)
        for alias,key in fields.items():
            native=j("metadata-get",model,key,0,1);row=actual["fields"][alias]
            assert row==native and row["typed"]["type"]==md[key][0]
            c,raw,*_=md[key]
            expected=raw[8:].decode() if c==8 else str(struct.unpack("<I",raw)[0])
            assert row["typed"]["value"]==expected
        second=j("extension-adapter-run",b,bsh,model,SHA,10000)
        assert second["adapter_id"]=="alternate" and second["fields"]=={"ctx":actual["fields"]["context"],"kind":actual["fields"]["architecture"]}
        assert j("extension-adapter-run",a,ash,model,SHA,10000)==actual
        refusals=0
        for args in [
            ("extension-adapter-register",a,"0"*64),
            ("extension-adapter-run",a,"0"*64,model,SHA,10000),
            ("extension-adapter-run",a,ash,model,"0"*64,10000),
            ("extension-adapter-run",a,ash,model,SHA,0),
            ("extension-adapter-run",a,ash,model,SHA,30001),
            ("extension-adapter-run",a,ash,model,SHA,1),
        ]:run(*args,ok=False);refusals+=1
        for name,body in [("abi","ALTRA_ADAPTER_V2:gguf-scalar-metadata-projection\nid=bad\nfield=a:general.architecture\n"),("command",MAGIC+"\nid=bad\ncommand=/bin/sh\n"),("duplicate",MAGIC+"\nid=bad\nfield=a:general.architecture\nfield=a:llama.context_length\n"),("traversal",MAGIC+"\nid=bad\nfield=a:../../etc/passwd\n"),("unknown-field",MAGIC+"\nid=bad\nfield=a:other.secret\n"),("large",MAGIC+"\nid=bad\nfield=a:general."+("x"*5000)+"\n")]:
            p,h=manifest(name,body);run("extension-adapter-register",p,h,ok=False);refusals+=1
        p,h=manifest("public",MAGIC+"\nid=public\nfield=x:general.architecture\n",0o666);run("extension-adapter-register",p,h,ok=False);refusals+=1
        link=d/"link";link.symlink_to(a);run("extension-adapter-register",link,ash,ok=False);refusals+=1
        for name,key in [("missing","general.not_present"),("array","tokenizer.ggml.tokens")]:
            p,h=manifest(name,MAGIC+f"\nid={name}\nfield=x:{key}\n")
            j("extension-adapter-register",p,h)
            run("extension-adapter-run",p,h,model,SHA,10000,ok=False);refusals+=1
        # Direct independent observation of actual abrupt signal death.
        death=subprocess.run([binary,"extension-adapter-probe-worker","death"],capture_output=True,timeout=5)
        assert death.returncode==-9 and death.stdout==b"probe-started\n"
        start=time.monotonic();direct_timeout=subprocess.run([binary,"extension-adapter-probe-worker","timeout"],capture_output=True,timeout=4)
        direct_elapsed=time.monotonic()-start
        assert direct_timeout.returncode==2 and direct_timeout.stdout==b"probe-started\n" and direct_elapsed>=1.8
        probes=[]
        for mode in ("death","timeout","invalid"):
            start=time.monotonic();r=j("extension-adapter-probe",mode);elapsed=time.monotonic()-start
            assert r["controlled_probe"]==mode and r["parent_alive"] and not r["fallback"] and not r["arbitrary_plugin_executed"]
            assert r["child_terminated"]==(mode=="death") and r["child_timed_out"]==(mode=="timeout") and r["invalid_protocol"]==(mode=="invalid")
            assert elapsed<2.0
            if mode=="timeout":assert .15<=elapsed<1.0 and elapsed<direct_elapsed/2
            if mode=="death":assert r["start_marker_retained"]
            probes.append(r)
            # Each isolated failure is followed by an actual ordinary adapter
            # response, preserving the parent/core contract and artifact bytes.
            assert j("extension-adapter-run",a,ash,model,SHA,10000)==actual
        assert digest(a)==ash and digest(b)==bsh and digest(model)==SHA
        return {"schema":1,"binary_sha256":digest(binary),"source_sha256":SHA,"module_sha256":[ash,bsh],"actual_projected_scalars":5,"actual_typed_metadata_match":True,"actual_direct_child_signal":death.returncode,"direct_timeout_worker_seconds":direct_elapsed,"controlled_worker_probes":probes,"refusals":refusals,"ordinary_recovery_after_each":True,"model_and_modules_unchanged":True,"scope":"trusted declarative metadata-only API projection using existing native parser in fixed Linux process, no arbitrary executable extension, general architecture/backend plugin or filesystem confidentiality sandbox"}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args();r=verify(a.altra.resolve(),a.tiny.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r,indent=2))
