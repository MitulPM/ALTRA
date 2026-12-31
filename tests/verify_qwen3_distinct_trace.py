#!/usr/bin/env python3
"""Fixed 2+3 decisive teacher-forced raw-logit and selected full-tensor parity."""
import argparse,csv,gzip,hashlib,json,pathlib,subprocess,struct,math
SHA="9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031";PLUGIN="7ab1392367056d0cedb1295921cc2ede1008a1a09e737c9145587a2387d4b225"
def sha(p):
    with open(p,"rb")as f:return hashlib.file_digest(f,"sha256").hexdigest()
def full_metrics(a,b):
    assert len(a)==len(b)==151936*4
    x=struct.unpack("<151936f",a);y=struct.unpack("<151936f",b)
    assert all(math.isfinite(v) for v in x) and all(math.isfinite(v) for v in y)
    return {"exact_f32_values":sum(a[i:i+4]==b[i:i+4]for i in range(0,len(a),4)),"total":len(x),"exact_bytes":a==b,
        "max_abs":max(abs(u-v)for u,v in zip(x,y)),"greedy_a":max(range(len(x)),key=x.__getitem__),"greedy_b":max(range(len(y)),key=y.__getitem__),
        "margin_a_220_minus5256":x[220]-x[5256],"margin_b_220_minus5256":y[220]-y[5256]}
def read_rows(p):
    if p.suffix==".gz":
        with gzip.open(p,"rt")as f:return list(csv.reader(f,delimiter="\t"))
    with p.open()as f:return list(csv.reader(f,delimiter="\t"))
def aligned_reference(r):
    return {(x[2],x[3]):x for x in r}
def native_ref_key(layer,stage):
    suffix="-"+str(layer);m={
      "attn-norm":("attn_norm","MUL"),"q-proj":("Qcur","MUL_MAT"),"k-proj":("Kcur","MUL_MAT"),"v-proj":("Vcur","MUL_MAT"),
      "q-norm":("Qcur_normed","MUL"),"k-norm":("Kcur_normed","MUL"),"q-rope":("Qcur","ROPE"),"k-rope":("Kcur","ROPE"),
      "kq-visible":("kq","MUL_MAT"),"softmax-visible":("kq_soft_max","SOFT_MAX"),"attention-values":("kqv_out","CONT"),
      "ffn-inp":("ffn_inp","ADD"),"ffn-norm":("ffn_norm","MUL"),"ffn-gate":("ffn_gate","MUL_MAT"),"ffn-up":("ffn_up","MUL_MAT"),
      "ffn-swiglu":("ffn_swiglu","GLU"),"ffn-down":("ffn_out","MUL_MAT"),"layer-out":("l_out","ADD")}
    return (m[stage][0]+suffix,m[stage][1]) if stage in m else None
p=argparse.ArgumentParser()
for k in ("consumer","model","haswell-plugin","frozen-distinct","output-dir"):p.add_argument("--"+k,type=pathlib.Path,required=True)
p.add_argument("--binary",type=pathlib.Path);p.add_argument("--binary-sha");p.add_argument("--reuse-reference",action="store_true");a=p.parse_args()
assert sha(a.model)==SHA and sha(a.haswell_plugin)==PLUGIN
d=json.loads(a.frozen_distinct.read_text());row=d["tasks"][0];assert row["id"]=="distinct-2+3" and row["common_prefix"]==22 and row["native"]["token_ids"][22]==220 and row["reference"]["token_ids"][22]==5256
a.output_dir.mkdir(exist_ok=True);out=a.output_dir
report={"scope":"Fixed 18+22 teacher-forced input IDs; explicit same Haswell CPU DSO, compare physical ubatch32 vs1 before native operation trace. Actual raw full-vocab logits, no default/threshold adjustment, frozen distinct failure unchanged.","model_sha256":SHA,"plugin_sha256":PLUGIN,"consumer_sha256":sha(a.consumer),"frozen_distinct_sha256":sha(a.frozen_distinct),"reference":{}}
for ub in (32,1):
    name=f"haswell-ub{ub}";raw=out/(name+".f32le");tsv=out/(name+".tsv");zipfile=out/(name+".tsv.gz");j=out/(name+".json")
    if not a.reuse_reference:
        assert not any(x.exists()for x in(raw,tsv,zipfile,j))
        run=subprocess.run([str(a.consumer.resolve()),str(a.model.resolve()),str(a.haswell_plugin.resolve()),str(ub),str(tsv.resolve()),str(raw.resolve())],capture_output=True,timeout=300)
        assert run.returncode==0,(ub,run.returncode,run.stderr[-1000:])
        log=run.stderr.decode(errors="replace");assert "loaded CPU backend from "+str(a.haswell_plugin.resolve()) in log
        j.write_bytes(run.stdout);zipfile.write_bytes(gzip.compress(tsv.read_bytes(),mtime=0));tsv.unlink()
    ref=json.loads(j.read_text());assert sha(raw)==ref["logits_sha256"]
    report["reference"][str(ub)]={**ref,"trace_sha256":sha(zipfile),"trace_rows":len(read_rows(zipfile))}
    print(name,ref,flush=True)
x=(out/"haswell-ub32.f32le").read_bytes();y=(out/"haswell-ub1.f32le").read_bytes()
report["reference_batch_factor"]=full_metrics(x,y)
assert report["reference_batch_factor"]["greedy_a"]==5256,report
print("reference batch factor",report["reference_batch_factor"],flush=True)
if a.binary:
    assert a.binary_sha and sha(a.binary)==a.binary_sha
    j=out/"native-avx2.json";assert not j.exists()
    run=subprocess.run([str(a.binary.resolve()),"qwen3-avx2-distinct-trace",str(a.model.resolve()),SHA],capture_output=True,timeout=300)
    report["native_exit"]=run.returncode;report["native_stderr"]=run.stderr.decode(errors="replace")
    if run.returncode==0:
        j.write_bytes(run.stdout);n=json.loads(run.stdout);raw=bytes.fromhex(n["logits_f32le_hex"]);assert hashlib.sha256(raw).hexdigest()==n["logits_sha256"]
        report["native"]={"binary_sha256":a.binary_sha,"logits_sha256":n["logits_sha256"],"greedy":n["greedy"],"position":n["position"],"trace_count":len(n["trace"])}
        report["native_vs_ub32"]=full_metrics(raw,x);report["native_vs_ub1"]=full_metrics(raw,y)
        for ub in(32,1):
            ref=aligned_reference(read_rows(out/f"haswell-ub{ub}.tsv.gz"));align=[]
            for t in n["trace"]:
                key=native_ref_key(t["layer"],t["stage"])
                if not key or key not in ref:continue
                v=ref[key];h=v[-1] if t["stage"]in("kq-visible","softmax-visible")else v[-2]
                align.append({"layer":t["layer"],"stage":t["stage"],"reference_name":key,"exact_hash":t["sha256"]==h,"native_sha":t["sha256"],"reference_sha":h})
            report[f"native_trace_vs_ub{ub}"]={"aligned":len(align),"first_difference":next((z for z in align if not z["exact_hash"]),None),"exact_count":sum(z["exact_hash"]for z in align)}
        assert sha(a.binary)==a.binary_sha
assert sha(a.model)==SHA and sha(a.haswell_plugin)==PLUGIN
report["unchanged"]=True
(out/("actual-native.json" if a.binary else "actual-reference-batch.json")).write_text(json.dumps(report,indent=2)+"\n")
