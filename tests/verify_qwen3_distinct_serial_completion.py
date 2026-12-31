#!/usr/bin/env python3
"""Separate native serial vs explicit Haswell physical ubatch1 full completion."""
import argparse,hashlib,json,pathlib,subprocess,tempfile,re
SHA="9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031";PLUGIN="7ab1392367056d0cedb1295921cc2ede1008a1a09e737c9145587a2387d4b225"
def sha(p):
    with open(p,"rb")as f:return hashlib.file_digest(f,"sha256").hexdigest()
p=argparse.ArgumentParser()
for k in ("consumer","binary","model","haswell-plugin","frozen-distinct","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
p.add_argument("--binary-sha",required=True);a=p.parse_args()
assert not a.output.exists() and sha(a.model)==SHA and sha(a.haswell_plugin)==PLUGIN and sha(a.binary)==a.binary_sha
d=json.loads(a.frozen_distinct.read_text());v=d["tasks"][0];assert v["id"]=="distinct-2+3" and v["common_prefix"]==22 and not v["exact_output_ids"]
r={"scope":"Separate predeclared physical ubatch1 explicit Haswell comparator matched native serial Qwen3 AVX2. Same distinct 2+3 question/context512/F32/greedy/cap160. Prior independently observed batch32 full-sequence mismatch remains negative.","model_sha256":SHA,"plugin_sha256":PLUGIN,"consumer_sha256":sha(a.consumer),"binary_sha256":a.binary_sha,"frozen_distinct_sha256":sha(a.frozen_distinct)}
ref=subprocess.run([str(a.consumer.resolve()),str(a.model.resolve()),str(a.haswell_plugin.resolve()),"What is 2+3? Answer briefly."],capture_output=True,timeout=300)
assert ref.returncode==0 and ("loaded CPU backend from "+str(a.haswell_plugin.resolve())) in ref.stderr.decode(errors="replace") and "devices=1" in ref.stderr.decode(errors="replace")
r["reference"]=json.loads(ref.stdout);r["reference_text"]=bytes.fromhex(r["reference"]["answer_bytes_hex"]).decode("utf8")
a.output.write_text(json.dumps(r,indent=2)+"\n")
with tempfile.TemporaryDirectory()as t:
    req=pathlib.Path(t)/"request.json";req.write_text(json.dumps({"messages":[{"role":"user","content":"What is 2+3? Answer briefly."}],"enable_thinking":True,"add_generation_prompt":True}))
    n=subprocess.run([str(a.binary.resolve()),"qwen3-reasoning-avx2",str(a.model.resolve()),SHA,str(req),"512","160"],capture_output=True,timeout=300)
    r["native_exit"]=n.returncode;r["native_stderr"]=n.stderr.decode(errors="replace");r["native"]=json.loads(n.stdout)if n.returncode==0 else None
n=r["native"];e=r["reference"];ni=n["token_ids"]if n else []
r["exact_prompt"]=bool(n and n["prompt_ids"]==e["prompt_ids"]);r["exact_ids"]=ni==e["token_ids"];r["common_prefix"]=next((i for i,(x,y)in enumerate(zip(ni,e["token_ids"]))if x!=y),min(len(ni),len(e["token_ids"])))
r["prior_native_stream_preserved"]=ni==v["native"]["token_ids"]
good=lambda x: re.sub(r"\s+","",x) in ("5","5.","2+3=5","2+3=5.")
r["complete_correct_answer"]=bool(n and n["final_answer_complete"] and e["answer_complete"] and n["reasoning_state"]==e["reasoning_state"]=="closed" and n["finish_reason"]==e["finish_reason"]=="eos" and good(n["text"]) and good(r["reference_text"]))
r["exact_decoded_answer"]=bool(n and n["text"]==r["reference_text"])
assert sha(a.model)==SHA and sha(a.binary)==a.binary_sha and sha(a.haswell_plugin)==PLUGIN
r["unchanged"]=True;r["matched_serial_scope_pass"]=all(r[k]for k in("exact_prompt","exact_ids","complete_correct_answer","exact_decoded_answer","prior_native_stream_preserved"))
a.output.write_text(json.dumps(r,indent=2)+"\n")
print(json.dumps({k:r[k]for k in("exact_prompt","exact_ids","common_prefix","prior_native_stream_preserved","complete_correct_answer","exact_decoded_answer","matched_serial_scope_pass")}))
