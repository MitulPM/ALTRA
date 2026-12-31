#!/usr/bin/env python3
"""Publisher artifact import, not reproduction of unpublished UD quantization."""
import argparse, collections, ctypes, hashlib, json, math, os, secrets, socket, struct, subprocess,tempfile,time,urllib.request
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import FORMATS,decoder,encoder
from verify_dense_reference_score import identity,FLAGS,BASE
FORMATS[23]=(256,136,"iq4_xs")
SHA="b9c5cabd4572a8baa0025d40692f92c6bc16f1898f425438be292fb625b246f0"
REV="233b3855f89029f46416b3e8fe5970c79b2ad25d"
SIZE=405372608
COUNTS={0:113,12:110,13:30,14:37,23:20}
PROMPTS=[[9707],[785,6722,315,9625,374],[16,488,220,16,284]]
def hs(raw):return hashlib.sha256(raw).hexdigest()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    p=argparse.ArgumentParser()
    for k in ("binary","model","reference","server","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();b=a.binary.resolve();m=a.model.resolve();ref=a.reference.resolve();server=a.server.resolve()
    assert m.stat().st_size==SIZE and sha(m)==SHA and sha(ref)=="7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157"
    rec={"status":"held","publisher":"Unsloth","publisher_revision":REV,"publisher_license":"Apache-2.0","artifact_sha256":SHA,"artifact_bytes":SIZE,"binary_sha256":sha(b),"reference_library_sha256":sha(ref),"comparator":identity(server),"official_ud_generation":False,"storage_and_import_only":True,"cases":[]}
    def save():a.output.write_text(json.dumps(rec,sort_keys=True,indent=2)+"\n")
    def call(*args,ok=True):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=480)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr[-2000:],r.stdout[:500])
        if not ok:assert not r.stdout
        return r.stdout
    try:
        raw=m.read_bytes();md,ts,_,_,base,_=parse(raw)
        assert len(ts)==310 and len(md)==32 and base==5952192
        assert collections.Counter(c for _,c,_ in ts.values())==COUNTS
        for k,val in [("general.quantized_by","Unsloth"),("quantize.imatrix.file","Qwen3-0.6B-GGUF/imatrix_unsloth.dat"),("quantize.imatrix.dataset","unsloth_calibration_Qwen3-0.6B.txt")]:
            assert md[k][0]==8 and md[k][1][8:].decode()==val
        assert struct.unpack("<i",md["quantize.imatrix.entries_count"][1])[0]==196
        assert struct.unpack("<i",md["quantize.imatrix.chunks_count"][1])[0]==685
        wanted={f"blk.{i}.{name}.weight" for i in range(3,8) for name in ("attn_q","attn_k","ffn_gate","ffn_up")}
        assert {name for name,(_,c,_) in ts.items() if c==23}==wanted
        report=json.loads(call("qwen3-ud-role-audit",m,SHA,16));assert report["architecture"]=="qwen3-pinned-unsloth-ud-reference" and report["tensor_count"]==310 and report["all_required_roles_validated"] and not report["inference_run"]
        lib=ctypes.CDLL(str(ref));rows_checked=0;dot_rows=collections.Counter();dot_max_error=0.0
        assert set(t["name"] for t in report["tensors"])==set(ts)
        for row in report["tensors"]:
            dims,c,off=ts[row["name"]];cols=dims[0];rows=math.prod(dims)//cols;el,by,_=FORMATS[c];stride=cols//el*by
            assert row["type_code"]==c and row["logical_cols"]==cols and row["logical_rows"]==rows and row["packed_row_bytes"]==stride
            assert [r["row"] for r in row["rows"]]==([0] if rows==1 else [0,rows-1])
            for r in row["rows"]:
                at=base+off+r["row"]*stride;packed=raw[at:at+stride]
                values=decoder(lib,c,(cols,),packed).astype("<f4",copy=False);values[values==0]=0
                assert r["packed_sha256"]==hs(packed) and r["decoded_f32_sha256"]==hs(values.tobytes()),(row["name"],r["row"])
                rows_checked+=1
                if c in (12,13,14,23):
                    x=((np.arange(cols)%31).astype(np.int32)-15).astype(np.float32)/np.float32(16)
                    activation=encoder(lib,15,x)
                    assert r["q8k_activation_sha256"]==hs(activation)
                    aq=decoder(lib,15,(cols,),activation)
                    terms=values.astype(np.float64)*aq.astype(np.float64)
                    expected=math.fsum(terms);error=abs(r["q8k_dot"]-expected)
                    # Independent decoded dot uses FP64 accumulation; bound
                    # only packed-row arithmetic roundoff, not model quality.
                    assert error<=1e-5+2e-6*math.fsum(map(abs,terms)),(row["name"],r["row"],error)
                    dot_rows[c]+=1;dot_max_error=max(dot_max_error,error)
        assert rows_checked==507
        del raw,md,ts
        assert set(dot_rows)=={12,13,14,23}
        rec["independent_q8k_activation_exact_dot_rows"]=dict(dot_rows);rec["decoded_q8k_dot_max_abs_error"]=dot_max_error
        rec["actual_storage_counts"]=COUNTS;rec["all_310_roles"]=True;rec["independent_exact_rows"]=rows_checked;rec["publisher_imatrix_metadata_retained"]=True;save()
        # Ordinary default, altered source, wrong pin, over-cap and invalid ID refuse.
        call("llama-run-ids",m,128,1,"scalar",9707,ok=False)
        call("qwen3-ud-role-audit",m,"0"*64,16,ok=False)
        call("qwen3-ud-run-ids",m,SHA,129,1,9707,ok=False)
        call("qwen3-ud-run-ids",m,SHA,128,1,151936,ok=False)
        with tempfile.TemporaryDirectory() as td:
            bad=Path(td)/"altered.gguf"
            # Same size, single changed byte; exact whole SHA must refuse.
            import shutil
            shutil.copyfile(m,bad)
            with bad.open("r+b") as f:f.seek(-1,os.SEEK_END);v=f.read(1);f.seek(-1,os.SEEK_END);f.write(bytes([v[0]^1]))
            call("qwen3-ud-role-audit",bad,SHA,16,ok=False)
        rec["refusals"]=5;save()
        for ids in PROMPTS:
            native=[int(x) for x in call("qwen3-ud-run-ids",m,SHA,128,2,*ids).splitlines()]
            assert native and len(native)<=2
            candidate=[int(x) for x in call("qwen3-ud-run-ids-q8k",m,SHA,128,2,*ids).splitlines()]
            assert candidate and len(candidate)<=2
            rec["cases"].append({"ids":ids,"native_ids":native,"q8k_candidate_ids":candidate});save()
        with tempfile.TemporaryFile() as log:
            sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
            proc=subprocess.Popen([server,"-m",m,"--host","127.0.0.1","--port",str(port),"--api-key",key,*FLAGS],stdout=log,stderr=log)
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def query(path,payload=None):
                req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if payload is None else json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
                with opener.open(req,timeout=180) as f:return json.load(f)
            try:
                for _ in range(180):
                    if proc.poll() is not None:log.seek(0);raise RuntimeError(log.read()[-4000:].decode(errors="replace"))
                    try:
                        if query("/health").get("status")=="ok":break
                    except OSError:time.sleep(1)
                else:raise RuntimeError("comparator startup timeout")
                for row in rec["cases"]:
                    row["reference_ids"]=query("/completion",{**BASE,"prompt":row["ids"],"n_predict":2})["tokens"];row["exact"]=row["native_ids"]==row["reference_ids"]
                    row["q8k_candidate_exact"]=row["q8k_candidate_ids"]==row["reference_ids"];save()
                # Preserve old divergence and compare full aligned teacher-
                # forced distributions at each original prompt and the
                # comparator's first committed continuation for the held case.
                prefixes=[r["ids"] for r in rec["cases"]]
                for row in rec["cases"]:
                    if not row["exact"]:prefixes.append(row["ids"]+row["reference_ids"][:1])
                rec["teacher_forced_scores"]=[]
                def normalize(vec):
                    peak=max(vec);z=peak+math.log(math.fsum(math.exp(x-peak) for x in vec))
                    return [x-z for x in vec]
                for prefix in prefixes:
                    response=query("/completion",{**BASE,"prompt":prefix,"n_predict":1,"n_probs":151936,"post_sampling_probs":False})
                    entries=response["completion_probabilities"][0]["top_logprobs"]
                    assert len(entries)==151936
                    ref_scores=[None]*151936
                    for e in entries:
                        i=e["id"];v=e["logprob"];assert 0<=i<151936 and ref_scores[i] is None and math.isfinite(v);ref_scores[i]=v
                    assert all(x is not None for x in ref_scores);reference_lp=normalize(ref_scores)
                    row={"prefix_ids":prefix,"reference_greedy":response["tokens"][0],"modes":{}}
                    for mode in ("scalar","q8k-generic"):
                        lines=call("qwen3-ud-score-ids",m,SHA,128,mode,*prefix).splitlines()
                        assert len(lines)==151936
                        native=[]
                        for i,line in enumerate(lines):
                            ix,val=line.split();assert int(ix)==i and math.isfinite(float(val));native.append(float(val))
                        actual_lp=normalize(native);delta=[x-y for x,y in zip(reference_lp,actual_lp)]
                        row["modes"][mode]={"greedy":max(range(len(native)),key=native.__getitem__),"reference_to_native_kl":max(0,math.fsum(math.exp(x)*d for x,d in zip(reference_lp,delta))),"normalized_logprob_max_abs":max(map(abs,delta)),"normalized_logprob_mse":math.fsum(d*d for d in delta)/len(delta),"native_raw_score_f32_sha256":hs(np.asarray(native,dtype="<f4").tobytes())}
                    rec["teacher_forced_scores"].append(row);save()
            finally:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        assert sha(m)==SHA
        rec["source_unchanged"]=True
        rec["q8k_candidate_all_exact"]=all(x["q8k_candidate_exact"] for x in rec["cases"])
        rec["status"]="passed" if all(x["exact"] for x in rec["cases"]) else "held"
        return 0 if rec["status"]=="passed" else 2
    finally:save();print(json.dumps(rec,sort_keys=True))
if __name__=="__main__":raise SystemExit(main())
