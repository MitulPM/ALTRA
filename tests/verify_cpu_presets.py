#!/usr/bin/env python3
"""Actual native CPU preset catalog, file save and applied runtime controls."""
import argparse,json,os,subprocess,tempfile
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);a=p.parse_args()
    binary=a.altra.resolve();model=a.tiny.resolve()
    def run(*args,ok=True):
        r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=90)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr)
        if not ok:assert not r.stdout
        return r
    def state(r):
        return json.loads(next(l.removeprefix(b"ALTRA feature-state ") for l in r.stderr.splitlines() if l.startswith(b"ALTRA feature-state ")))
    doc=json.loads(run("preset-catalog").stdout)
    presets={item["name"]:item for item in doc["profiles"]}
    assert set(presets)=={"balanced","max-performance","quiet","battery","exact","low-memory","manual","fast"}
    assert doc["automatic_selection"] is False and all(not x["performance_certified"] for x in presets.values())
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);os.chmod(d,0o700);actual={}
        for name,item in presets.items():
            assert run("config-example",name).stdout.decode()==item["profile"]
            path=d/(name+".altra-profile")
            run("config-save",name,path)
            assert path.read_text()==item["profile"]
            opts=["generate","--config",path,"--model",model,"--max-tokens",2]
            if name in ("max-performance","fast"):
                run(*opts,"--ids",1,ok=False)
                opts += ["--threads",1]
            r=run(*opts,"--ids",1)
            assert r.stdout==b"9038\n2501\n"
            actual[name]=state(r)["requested"]
            assert actual[name]["threads"]==1
        assert actual["low-memory"]["context"]==64
        assert actual["quiet"]["context"]==128==actual["battery"]["context"]
        assert actual["manual"]["context"]==3
        assert actual["balanced"]["mode"]=="fast" and actual["exact"]["mode"]=="scalar"
        run("config-example","guess-my-device",ok=False)
        path=d/"exact.altra-profile"
        run("generate","--config",path,"--gpu","1","--model",model,"--max-tokens",2,"--ids",1,ok=False)
    print(json.dumps({"status":"passed","catalog_presets":8,"actual_native_applied":8,"unsupported_worker_default_refusals":2,"unknown_preset_and_flag_refused":True,"performance_certification":False}))
if __name__=="__main__":main()
