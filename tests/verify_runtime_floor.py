#!/usr/bin/env python3
"""Actual Linux host/pre-execution floor witness with exact extracted Debian build."""
import argparse, hashlib,json,os,platform,shutil,subprocess,sys,tempfile
from pathlib import Path

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(args,code=0):
    p=subprocess.run(list(map(str,args)),capture_output=True,timeout=30)
    assert p.returncode==code,(args[0],p.returncode,p.stderr.decode(errors="replace"),p.stdout.decode(errors="replace"))
    return json.loads(p.stdout)
def raw_flags(ids):
    key="Features" if platform.machine()=="aarch64" else "flags"
    sets=[]
    for stanza in Path("/proc/cpuinfo").read_text().split("\n\n"):
        fields=dict(line.split(":",1) for line in stanza.splitlines() if ":" in line)
        f={k.strip():v.strip() for k,v in fields.items()}
        if int(f.get("processor","-1")) not in ids:continue
        values=set(f[key].split())
        if "lzcnt" in values:values.add("abm")
        sets.append(values)
    assert len(sets)==len(ids)
    return set.intersection(*sets)
def verify(a):
    root=a.extracted;doc=root/"usr/share/doc/altra-dev";meta=doc/"BUILD-METADATA.json";exe=root/"usr/bin/altra";prov=doc/"BUILD-PROVENANCE.json"
    assert sha(exe)==a.binary_sha256 and sha(prov)==a.provenance_sha256
    original={p.relative_to(root).as_posix():sha(p) for p in root.rglob("*") if p.is_file()}
    profile=json.loads(prov.read_text())["configuration"]["cpu_profile"]
    base=[sys.executable,a.checker,"--extracted",root,"--binary-sha256",a.binary_sha256,"--provenance-sha256",a.provenance_sha256]
    ids=sorted(os.sched_getaffinity(0));arch=platform.machine()
    # Optimize ARM64 full level cannot be established by /proc flags alone,
    # and should fail closed rather than reporting the partial observation as
    # compatible. Actual ARM64 execution is qualified separately.
    held_arm=(arch=="aarch64" and profile=="optimized")
    normal=call([*base,"--require-profile",profile],2 if held_arm else 0)
    assert normal["candidate_executed"] is False and normal["allowed_cpu_count"]==len(ids) and normal["declared_profile"]==profile
    assert normal["status"]==("refused" if held_arm else "observed-floor-consistent-not-execution-qualified")
    assert normal["current_glibc"]==normal["current_loader_version"]
    assert normal["cpu_isa_execution_qualified"] is False and normal["gpu_execution_qualified"] is False
    assert set(normal["observed_cpu_features"])<=raw_flags(ids)
    restricted=call(["taskset","-c",str(ids[0]),*base],2 if held_arm else 0)
    assert restricted["allowed_cpu_count"]==1 and set(restricted["observed_cpu_features"])<=raw_flags([ids[0]])
    assert restricted["candidate_executed"] is False
    negatives={}
    def reject(name,args,expected):
        r=call(args,2);assert r["status"]=="refused" and not r["candidate_executed"]
        assert expected in r.get("reason","") or expected in r.get("reasons",[]),(name,r)
        negatives[name]=r
    reject("wrong-requested-profile",[*base,"--require-profile","generic" if profile=="optimized" else "optimized"],"declared CPU profile does not match")
    reject("unsupported-requested-feature",[*base,"--require-feature","not_a_supported_cpu_flag"],"unsupported or duplicate")
    reject("duplicate-requested-feature",[*base,"--require-feature",normal["observed_cpu_features"][0],"--require-feature",normal["observed_cpu_features"][0]],"unsupported or duplicate")
    reject("actual-host-glibc-below-requested-floor",[*base,"--require-libc","99.0"],"glibc-version-below-required-floor")
    optional=("avx512pf","avx512er","avx512bw","sha_ni") if arch=="x86_64" else ("sve2","sve","sha3","aes")
    absent=next((x for x in optional if x not in raw_flags(ids)),None)
    if absent:reject("actual-host-requested-feature-absent",[*base,"--require-feature",absent],"required-cpu-feature-missing")
    with tempfile.TemporaryDirectory(prefix="altra-floor-refusal-") as tmp:
        copy=Path(tmp)/"copy";shutil.copytree(root,copy);cmeta=copy/"usr/share/doc/altra-dev/BUILD-METADATA.json"
        newbase=list(base);newbase[newbase.index("--extracted")+1]=copy
        original_meta=json.loads(meta.read_text());wrong=dict(original_meta);wrong["observed_cpu_profile"]="generic" if profile=="optimized" else "optimized"
        cmeta.write_text(json.dumps(wrong));reject("tampered-declared-profile",newbase,"declared package identity/profile conflicts")
        wrong=json.loads(meta.read_text());wrong["runtime_contract"]["required_libc6_minimum"]="2.0"
        cmeta.write_text(json.dumps(wrong));reject("tampered-declared-glibc-floor",newbase,"declared ELF dependency floor conflicts")
        cmeta.write_bytes(meta.read_bytes())
        badprov=copy/"usr/share/doc/altra-dev/BUILD-PROVENANCE.json";badprov.write_bytes(prov.read_bytes()+b" ")
        reject("changed-trusted-provenance",newbase,"provenance digest differs")
        badprov.write_bytes(prov.read_bytes())
        bin2=copy/"usr/bin/altra";bin2.write_bytes(b"changed")
        reject("changed-trusted-binary",newbase,"binary digest differs")
        bin2.unlink();bin2.symlink_to(exe)
        reject("symlinked-trusted-binary",newbase,"symlink")
    native=None
    if a.verify_native_doctor:
        native={}
        for label,prefix,wanted in (("normal",[],normal),("restricted",["taskset","-c",str(ids[0])],restricted)):
            docreport=call([*prefix,exe,"doctor","--json"])
            floor=docreport["runtime_floor"]
            assert floor["available"] and floor["allowed_cpu_count"]==wanted["allowed_cpu_count"]
            assert floor["observed_features"]==wanted["observed_cpu_features"]
            assert floor["compiled_profile"] is None and not floor["binary_execution_qualified"] and not floor["gpu_execution_qualified"]
            assert docreport["build"]["sha256"]==a.binary_sha256
            native[label]=floor
    assert original=={p.relative_to(root).as_posix():sha(p) for p in root.rglob("*") if p.is_file()}
    return {"schema":1,"kind":"actual-local-debian-runtime-floor","passed":True,"binary_sha256":a.binary_sha256,"provenance_sha256":a.provenance_sha256,
       "normal":normal,"restricted":restricted,"negative_cases":negatives,"native_doctor":native,"candidate_executed_by_preflight":False,
       "actual_host_flags_independently_crosschecked":True,"source_package_unchanged":True,"physical_older_cpu_gpu_qualified":False,"cross_os_qualified":False,"published":False}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("checker","extracted","output"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--binary-sha256",required=True);p.add_argument("--provenance-sha256",required=True);p.add_argument("--verify-native-doctor",action="store_true")
    a=p.parse_args();o=verify(a)
    with a.output.open("x") as f:json.dump(o,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(o,sort_keys=True))
