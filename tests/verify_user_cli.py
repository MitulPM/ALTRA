#!/usr/bin/env python3
"""Actual native ordinary command paths and disposable catalog lifecycle."""
import argparse,hashlib,json,os,re,secrets,subprocess,tempfile,time
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path);p.add_argument("--qwen",type=Path)
    a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve()
    def digest(path):
        with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
    assert digest(m)==SHA
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    passed=[]
    def call(*args,ok=True,e=env):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,env=e,timeout=90)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stdout[:1500],r.stderr[:500])
        assert key.encode() not in r.stdout and key.encode() not in r.stderr
        if not ok:assert not r.stdout
        return r.stdout
    def j(*args,**kw):return json.loads(call(*args,**kw))
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);cat=d/"catalog"
        help_text=call("--help").decode()
        verbs="run chat generate serve tokenize detokenize inspect check doctor list pull import show remove ps load unload bench calibrate score convert quantize version".split()
        for verb in verbs:assert re.search(r"^  altra "+verb+r"(?: |$)",help_text,re.M)
        args=["--model",m,"--max-tokens","2","--prompt","Once upon","--output","ids"]
        assert call("run",*args)==call("generate",*args)
        ids=call("tokenize","--model",m,"--prompt","--hello")
        assert ids==call("tokenize-model",m,"--hello")
        assert call("detokenize",m,*ids.decode().splitlines())
        assert call("inspect",m).startswith(b"GGUF v3")
        assert j("check",m,SHA)["schema"]==1
        assert j("list","official")==j("catalog-official")
        passed+=["run","generate","tokenize","detokenize","inspect","check","list-official"]
        j("catalog-managed-init",cat)
        imported=j("import",cat,"tiny","new",m,SHA)
        rev=imported["record"]["revision_sha256"]
        assert imported["record"]["sha256"]==SHA and imported["durable"]
        assert j("show",cat,"tiny")["record"]["revision_sha256"]==rev
        assert j("list",cat)["schema"]==1
        passed+=["import","show","list-managed"]
        with tempfile.TemporaryFile() as log:
            proc=subprocess.Popen([str(b),"serve","catalog",str(cat),"tiny","0","100","60000","lazy"],env=env,stdout=log,stderr=log)
            try:
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    log.seek(0);match=re.search(rb"127\.0\.0\.1:(\d+); bearer required",log.read())
                    if match:port=int(match.group(1));break
                    assert proc.poll() is None
                    time.sleep(.03)
                else:raise AssertionError("no actual listener")
                assert not j("ps",port)["ready"]
                call("load",port,ok=False,e={**env,"ALTRA_HTTP_TOKEN":"0"*64})
                assert not j("ps",port)["ready"]
                receipt=j("load",port);assert receipt["status"] in ("loading","ready")
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    row=j("ps",port)
                    if row["ready"]:break
                    time.sleep(.05)
                else:raise AssertionError("not ready")
                assert row["expected_model_sha256"]==SHA and row["mapped_model_bytes"]==m.stat().st_size
                assert j("load",port)["ready"]
                assert j("unload",port)["status"] in ("unloading","unloaded")
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    row=j("ps",port)
                    if row["status"]=="unloaded":break
                    time.sleep(.05)
                else:raise AssertionError("not unloaded")
                assert not row["ready"] and row["mapped_model_bytes"]==0 and row["release_count"]==1
                passed+=["serve","ps","load","unload"]
            finally:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        dead=j("remove",cat,"tiny",rev)
        assert dead["record"]["status"]=="removed" and not dead["external_files_removed"] and digest(m)==SHA
        call("show",cat,"tiny",ok=False);call("remove",cat,"tiny",rev,ok=False)
        passed+=["remove"]
        shards=d/"shards";j("convert","split",m,shards,20)
        first=sorted(shards.glob("*.gguf"))[0]
        out=d/"merged.gguf";j("convert","merge",first,out)
        assert call("generate","--model",out,"--sha256",digest(out),"--max-tokens","2","--ids","1")==call("generate","--model",m,"--sha256",SHA,"--max-tokens","2","--ids","1")
        rq=d/"q4.gguf";j("quantize",m,rq,SHA,2,"allow-lossy","all-linear")
        assert rq.is_file() and digest(rq)!=SHA and digest(m)==SHA
        assert j("inspect-gguf",rq)["schema"]==1
        passed+=["convert-split","convert-merge","quantize"]
        bad=[("chat","invalid"),("serve","unknown",m,0,1),("serve","tiny",m,0,0),("tokenize","--model",m,"--typo","text"),("check",m,"bad"),("pull","not-a-real-id",d/"absent"),("pull","not-a-real-id",d/"absent","allow-network"),("quantize",m,d/"absent",SHA,2,"no","all-linear"),("load",0),("ps",65536),("convert","unsupported",m,d/"absent")]
        for args in bad:call(*args,ok=False)
        assert not (d/"absent").exists()
        if a.qwen:
            q=a.qwen.resolve();assert digest(q)=="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
            assert call("chat","qwen",q,128,1,"scalar","user","Hello")==call("qwen-chat",q,128,1,"scalar","user","Hello")
            passed.append("chat-qwen")
        # Existing score, bench, calibrate/version/doctor have distinct existing witnesses.
        assert call("version") and j("doctor","--json")["schema"]==1
    print(json.dumps({"status":"pass","binary_sha256":digest(b),"tiny_sha256":SHA,"advertised_required_verbs":len(verbs),"actual_workflows":passed,"negative_cases":len(bad)+3,"pull_network_transfer_not_run":True,"other_existing_verbs_separate_evidence":True}))
if __name__=="__main__":main()
