#!/usr/bin/env python3
"""Qualify recorded actual Haswell comparator gate/QK ranges, not native failure origin."""
import argparse,csv,json,hashlib,pathlib
p=argparse.ArgumentParser()
for f in ("trace","final-logits","output"):p.add_argument("--"+f,type=pathlib.Path,required=True)
a=p.parse_args();assert not a.output.exists()
r=[]
with a.trace.open() as f:
    for row in csv.reader(f,delimiter="\t"):
        phase,kind,name,count,lo,hi,outside,spread,rows=row
        r.append(dict(phase=int(phase),kind=kind,name=name,count=int(count),minimum=float(lo),maximum=float(hi),outside80=int(outside),attention_spread=float(spread),attention_rows_outside80=int(rows)))
gate=[x for x in r if x["kind"]=="gate"];q=[x for x in r if x["kind"]=="qk"]
result={"scope":"Actual controlled Haswell exact Qwen3 frozen prefill/35 forced previous tokens; observed full gate values and visible attention row spread. Not native failure localization.","trace_sha256":hashlib.sha256(a.trace.read_bytes()).hexdigest(),"records":len(r),
        "gate_values":sum(x["count"]for x in gate),"gate_outside80":sum(x["outside80"]for x in gate),"max_gate":max(gate,key=lambda x:max(abs(x["minimum"]),abs(x["maximum"]))),"first_gate_exceed80":next((x for x in gate if x["outside80"]),None),"attention_rows_outside80":sum(x["attention_rows_outside80"]for x in q),"max_attention_spread":max(q,key=lambda x:x["attention_spread"]),"first_attention_exceed80":next((x for x in q if x["attention_rows_outside80"]),None),"final_logits":json.loads(a.final_logits.read_text())}
a.output.write_text(json.dumps(result,indent=2)+"\n")
assert result["records"]==2016 and result["gate_values"]==4506624 and result["gate_outside80"]==247 and result["attention_rows_outside80"]==0
assert result["max_gate"]["minimum"]<-160 and result["final_logits"]["greedy"]==220 and result["final_logits"]["logits_sha256"]=="7351e971279c9610022ffecfb2c06ffbd281176f174adbda5f1ecd96444f6341"
