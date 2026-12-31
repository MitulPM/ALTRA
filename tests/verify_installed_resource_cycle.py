#!/usr/bin/env python3
"""Actual installed CPU resource cycle; timings observed, not performance gates."""
import argparse, hashlib, http.client, json, os, pathlib, platform, re, secrets
import select, signal, subprocess, tarfile, tempfile, time
from verify_cancel import live_cancel, completed, deadline, MODEL_SHA, EXPECTED

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def snapshot(pid):
    stat=pathlib.Path(f"/proc/{pid}/stat").read_text()
    fields=stat[stat.rfind(")")+2:].split()
    status=pathlib.Path(f"/proc/{pid}/status").read_text()
    rss=int(re.search(r"^VmRSS:\s+(\d+) kB$",status,re.M)[1])
    hwm=int(re.search(r"^VmHWM:\s+(\d+) kB$",status,re.M)[1])
    threads=int(re.search(r"^Threads:\s+(\d+)$",status,re.M)[1])
    return {"cpu_ticks":int(fields[11])+int(fields[12]),"rss_kib":rss,
            "peak_rss_kib":hwm,"threads":threads,"sample_ns":time.monotonic_ns()}

def idle(pid,seconds=2):
    a=snapshot(pid);time.sleep(seconds);b=snapshot(pid)
    assert b["cpu_ticks"]>=a["cpu_ticks"] and b["sample_ns"]>a["sample_ns"]
    return {"elapsed_ns":b["sample_ns"]-a["sample_ns"],
            "cpu_ticks":b["cpu_ticks"]-a["cpu_ticks"],
            "rss_kib":[a["rss_kib"],b["rss_kib"]],"peak_rss_kib":[a["peak_rss_kib"],b["peak_rss_kib"]],
            "threads":[a["threads"],b["threads"]]}

def run(binary,model):
    assert platform.system()=="Linux" and digest(model)==MODEL_SHA
    initial=digest(binary)
    with tempfile.TemporaryDirectory(prefix="altra-installed-resources-") as tmp:
        d=pathlib.Path(tmp);pack=d/"package";root=pathlib.Path(__file__).resolve().parents[1]
        subprocess.run(["/bin/bash",root/"scripts/package-linux.sh",binary,pack],
                       check=True,capture_output=True,timeout=90)
        archive,=pack.glob("*.tar.gz");installed=d/"installed";installed.mkdir()
        with tarfile.open(archive,"r:gz") as f:
            assert all(x.isfile() or x.isdir() for x in f.getmembers())
            f.extractall(installed,filter="data")
        exe,=installed.glob("*/bin/altra")
        assert digest(exe)==initial
        subprocess.run(["/usr/bin/sha256sum","--check","SHA256SUMS"],
                       cwd=exe.parent.parent,check=True,capture_output=True,timeout=30)
        home=d/"home";home.mkdir(mode=0o700)
        env={"HOME":str(home),"PATH":"/usr/bin:/bin","LC_ALL":"C"}
        def measured(label,args,expected):
            start=time.monotonic_ns()
            with tempfile.TemporaryFile(dir=d) as out, tempfile.TemporaryFile(dir=d) as err:
                p=subprocess.Popen([exe,*args],cwd=home,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
                while True:
                    pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                    if pid:break
                    if time.monotonic_ns()-start>60_000_000_000:
                        p.kill();pid,status,usage=os.wait4(p.pid,0)
                        p.returncode=os.waitstatus_to_exitcode(status)
                        raise TimeoutError(label)
                    time.sleep(.001)
                p.returncode=os.waitstatus_to_exitcode(status)
                elapsed=time.monotonic_ns()-start
                out.seek(0);err.seek(0);stdout=out.read(65536);stderr=err.read(65536)
                assert p.returncode==0 and expected(stdout),(label,p.returncode,stdout[:200],stderr[:200])
                return {"label":label,"wall_ns":elapsed,"cpu_user_seconds":usage.ru_utime,
                        "cpu_system_seconds":usage.ru_stime,"peak_rss_kib":usage.ru_maxrss}
        startup=[measured(f"startup-{i}",["version"],lambda b: b"ALTRA" in b.upper()) for i in range(6)]
        args=["generate","--model",str(model),"--sha256",MODEL_SHA,"--max-tokens","8","--ids","1","9038","2501"]
        generation=[measured(f"generation-{i}",args,lambda b:[int(v) for v in b.splitlines()]==EXPECTED)
                    for i in range(8)]
        token=secrets.token_hex(32);env["ALTRA_HTTP_TOKEN"]=token
        start=time.monotonic_ns();p=subprocess.Popen([exe,"serve","tiny",model,"0","8"],cwd=home,env=env,
                                   stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],30)[0]
            line=p.stderr.readline().decode();match=re.search(r"http://127\.0\.0\.1:(\d+)",line)
            assert match,(line,p.poll())
            port=int(match[1]);listener_ns=time.monotonic_ns()-start
            def request(path,body=None):
                con=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
                try:
                    headers={"Authorization":"Bearer "+token}
                    raw=None if body is None else json.dumps(body).encode()
                    if raw is not None:headers["Content-Type"]="application/json"
                    con.request("GET" if raw is None else "POST",path,raw,headers)
                    response=con.getresponse();assert response.status==200,(path,response.status)
                    return json.loads(response.read())
                finally:con.close()
            healthy=request("/health")
            before=idle(p.pid)
            answer=request("/altra/v1/generate",{"input_ids":[1,9038,2501],"max_tokens":8})
            assert answer["token_ids"]==EXPECTED,answer
            after=idle(p.pid)
            sent=time.monotonic_ns();p.send_signal(signal.SIGINT)
            out,err=p.communicate(timeout=10);server_stop_ns=time.monotonic_ns()-sent
            assert p.returncode in (-signal.SIGINT,130),(p.returncode,err)
            server_exit=p.returncode
            assert token.encode() not in out+err
        finally:
            if p.poll() is None:p.kill();p.wait()
        cancels=[live_cancel(exe,model,"loading",signal.SIGTERM,["1","9038","2501"]),
                 live_cancel(exe,model,"prefill",signal.SIGTERM,["1"]+["9038","2501"]*24),
                 live_cancel(exe,model,"decode",signal.SIGINT,["1","9038","2501"])]
        assert all(x["status"]=="cooperative_cancel" for x in cancels),cancels
        timeout=deadline(exe,model);restart=completed(exe,model)
        assert timeout["status"]=="deadline" and restart["status"]=="completed"
        assert not list(home.iterdir()),"unexpected persisted private-home content"
        assert digest(model)==MODEL_SHA and digest(exe)==initial
        return {"schema":1,"status":"passed","binary_sha256":initial,"model_sha256":MODEL_SHA,
                "archive_sha256":digest(archive),"archive_bytes":archive.stat().st_size,
                "installed_binary_bytes":exe.stat().st_size,"observed_arch":platform.machine(),
                "clock_ticks_per_second":os.sysconf("SC_CLK_TCK"),"startup_repeats":startup,
                "generation_repeats":generation,"expected_ids":EXPECTED,
                "server_listener_start_ns":listener_ns,"server_idle_before_generation":before,
                "server_idle_after_generation":after,"server_sigint_to_exit_ns":server_stop_ns,"server_sigint_exit":server_exit,
                "cooperative_cancel":[{k:v for k,v in x.items() if k!="stderr"} for x in cancels],
                "deadline_exit":timeout["exit"],"clean_restart":restart["tokens"],
                "clean_private_home":True,"model_unchanged":True,
                "os_cache_controlled":False,"physical_laptop_or_thermal_claim":False,
                "scope":"actual installed Linux CPU resource cycle; observed timings on shared host"}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=pathlib.Path,required=True)
    p.add_argument("--tiny",type=pathlib.Path,required=True);a=p.parse_args()
    print(json.dumps(run(a.binary.resolve(strict=True),a.tiny.resolve(strict=True)),indent=2))
