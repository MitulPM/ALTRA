import csv,json,collections,pathlib,hashlib,struct,sys,gzip
p=pathlib.Path(sys.argv[1])
def sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
def rows(n):
 f=p/(n+".tsv.gz")
 with gzip.open(f,"rt") as g:return list(csv.reader(g,delimiter="\t"))
a,b=rows("haswell"),rows("zen4");assert len(a)==len(b)==1796 and all(x[:5]==y[:5] for x,y in zip(a,b))
report={"scope":"Actual independent Qwen3 forced identical public prompt and previous 35 generated token IDs, selected full tensor hashes + first64 logical F32 values; same model and b13368, explicit single CPU plugin. Captures original 18-token batched prefill and first divergent next-token distribution, not full native intermediate parity.",
"trace_digests":{x:sha(p/(x+".tsv.gz"))for x in ("haswell","zen4")},"traced_records":len(a),"phases":[]}
for phase in ('0','35'):
 aa=[r for r in a if r[0]==phase];bb=[r for r in b if r[0]==phase];assert len(aa)==len(bb)==898
 idx=next(i for i,(x,y)in enumerate(zip(aa,bb))if x[-1]!=y[-1]);assert idx==19
 x,y=aa[idx],bb[idx];assert x[2]=="kq-0" and x[3]=="MUL_MAT"
 u=struct.unpack('<64I',bytes.fromhex(x[5]));v=struct.unpack('<64I',bytes.fromhex(y[5]))
 report["phases"].append({"phase":phase,"records":len(aa),"first_exact_tensors":idx,"first_differing_tensor":x[:5],"haswell_hash":x[-1],"zen4_hash":y[-1],"preceding_exact_nodes":[r[2:5] for r in aa[:idx]],"sample_bits_differ":[[i,hex(uu),hex(vv)]for i,(uu,vv)in enumerate(zip(u,v))if uu!=vv]})
f={x:json.loads((p/(x+"-final.json")).read_text()) for x in ("haswell","zen4")}
assert f["haswell"]["greedy"]==220 and f["zen4"]["greedy"]==30339
report["frozen_teacher_forced_final_logits"]=f
pathlib.Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+"\n");print("aligned tensor count",len(a),"first difference",[(r["phase"],r["first_differing_tensor"]) for r in report["phases"]])
