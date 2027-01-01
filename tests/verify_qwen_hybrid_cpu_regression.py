"""Independent source-bound ordinary Qwen scalar regression across dispatch refactor."""
import argparse, hashlib, json, pathlib, subprocess, time

PIN = "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

p=argparse.ArgumentParser(description=__doc__)
for arg in ("baseline","candidate","model","receipt"):
    p.add_argument("--"+arg, type=pathlib.Path, required=True)
p.add_argument("--baseline-sha", required=True)
p.add_argument("--candidate-sha", required=True)
a=p.parse_args()
assert digest(a.baseline)==a.baseline_sha and digest(a.candidate)==a.candidate_sha
assert a.model.stat().st_size==675710816 and digest(a.model)==PIN
assert a.baseline_sha!=a.candidate_sha
rows=[]
report=dict(schema=1,qualified=False,model_sha256=PIN,baseline_sha256=a.baseline_sha,
            candidate_sha256=a.candidate_sha,scope="CPU-only scalar full printed logits and generated IDs; no GPU claim",
            cases=rows)
def save():a.receipt.write_text(json.dumps(report,indent=2)+"\n")
def run(binary,args):
    start=time.monotonic_ns()
    proc=subprocess.run([binary,*args],capture_output=True,timeout=120)
    return proc,time.monotonic_ns()-start
cases=(
    ("full-first-scalar-logits",["llama-score-ids",a.model,"1","scalar","151643"],151936),
    ("full-multi-position-scalar-logits",["llama-score-ids",a.model,"4","scalar","151643","9707"],151936),
    ("ordinary-scalar-ids",["generate","--model",a.model,"--sha256",PIN,"--context","8","--max-tokens","3","--mode","scalar","--ids","151643","9707"],None),
    ("ordinary-text-as-ids",["generate","--model",a.model,"--sha256",PIN,"--context","12","--max-tokens","2","--mode","scalar","--output","ids","--prompt","Hello"],None),
    ("ordinary-text-json",["generate","--model",a.model,"--sha256",PIN,"--context","12","--max-tokens","2","--mode","scalar","--output","json","--prompt","Hello"],None),
    ("ordinary-text-utf8",["generate","--model",a.model,"--sha256",PIN,"--context","12","--max-tokens","2","--mode","scalar","--output","text","--prompt","Hello"],None),

)
for name,command,count in cases:
    old,t0=run(a.baseline,command);new,t1=run(a.candidate,command)
    row=dict(case=name,baseline_exit=old.returncode,candidate_exit=new.returncode,
             baseline_stdout_sha256=hashlib.sha256(old.stdout).hexdigest(),
             candidate_stdout_sha256=hashlib.sha256(new.stdout).hexdigest(),
             exact_stdout=old.stdout==new.stdout,baseline_ns=t0,candidate_ns=t1,
             baseline_stderr=old.stderr.decode(errors="replace")[:2048],candidate_stderr=new.stderr.decode(errors="replace")[:2048])
    if count is not None:
        observed=new.stdout.splitlines()
        row["logit_count"]=len(observed)
        row["ordered_indices"]=len(observed)==count and all(int(line.split()[0])==i for i,line in enumerate(observed))
    elif name=="ordinary-text-json":
        row["generated_ids"]=json.loads(new.stdout)["token_ids"]
    elif name=="ordinary-text-utf8":
        row["text_sha256"]=hashlib.sha256(new.stdout).hexdigest()
        new.stdout.decode("utf-8","strict")
    else:
        row["generated_ids"]=[int(line) for line in new.stdout.splitlines()]
    rows.append(row);save()
    assert old.returncode==new.returncode==0 and row["exact_stdout"] and old.stdout
    assert row.get("ordered_indices", True)
assert digest(a.model)==PIN and digest(a.baseline)==a.baseline_sha and digest(a.candidate)==a.candidate_sha
assert rows[-2]["generated_ids"]==rows[-3]["generated_ids"]
report["qualified"]=True;report["source_unchanged"]=True;save()
print(json.dumps({"status":"passed","cases":len(rows),"exact_full_printed_logits":303872,"ordinary_ids":rows[2]["generated_ids"],"ordinary_typed_ids":rows[-3]["generated_ids"],"ordinary_utf8_sha256":rows[-1]["text_sha256"],"gpu_claimed":False}))
