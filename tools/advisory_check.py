#!/usr/bin/env python3
"""Explicit read-only OSV query for declared exact dependency coordinates.
No installation, remediation, secrets, user files, or complete-clean claim."""
import argparse, datetime, hashlib, json, os, pathlib, re, subprocess, sys, urllib.error, urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]
URL="https://api.osv.dev/v1/query";MAX=8*1024*1024
HEX40=re.compile(r"[0-9a-f]{40}\Z");PIN=re.compile(r"([A-Za-z0-9_.-]+)==([0-9]+(?:\.[0-9]+){1,3})\Z")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*_args,**_kw):raise urllib.error.HTTPError(URL,403,"redirect refused",{},None)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def targets(lock):
    out=[];unmapped=[]
    for group,entries in sorted(lock["build"].items()):
        if not isinstance(entries,list):continue
        for item in entries:
            m=PIN.fullmatch(item["requirement"]);require(m,"unreviewed dependency coordinate")
            name,version=m.groups();out.append({"scope":group,"name":name,"version":version,"query":{"package":{"ecosystem":"PyPI","name":name},"version":version}})
    cpu=lock["build"].get("bnb_torch_cpu_optional_wheel")
    if cpu is not None:
        require(cpu["version"].endswith("+cpu") and cpu["advisory_coordinate"] is None and cpu["coverage_guaranteed"] is False,"unreviewed CPU-local wheel coordinate")
        unmapped.append({"scope":cpu["scope"],"artifact_sha256":cpu["sha256"],"wheel":cpu["requirement"],"status":"no-reviewed-exact-advisory-coordinate"})
        c=cpu["upstream_candidate"]
        require(c=={"package":{"ecosystem":"PyPI","name":"torch"},"version":cpu["version"].removesuffix("+cpu")},"unreviewed upstream Torch candidate")
        out.append({"scope":"upstream PyPI Torch candidate only; CPU-local wheel advisory equivalence not established","name":"torch","version":c["version"],"query":c})
    aider=lock["build"].get("aider_dynamic_wheelhouse_metadata")
    if aider is not None:
        require(aider["transitive_wheel_hashes_pre_reviewed"] is False and aider["advisory_coverage_guaranteed"] is False,"unreviewed Aider dynamic wheelhouse coverage")
        unmapped.append({"scope":aider["scope"],"publisher_metadata_sha256":aider["sha256"],"metadata_url":aider["metadata_url"],"status":"dynamic-selected-wheel-lock-not-yet-reviewed"})
    for action in lock["actions"]:
        name,commit=action["pin"].rsplit("@",1);require(HEX40.fullmatch(commit),"floating action")
        out.append({"scope":"CI action commit; negative result does not establish ecosystem coverage","name":name,"version":commit,"query":{"commit":commit}})
    for item in lock.get("git_sources",[]):
        commit=item["git_commit"]
        require(item["identity_kind"]=="git-commit" and HEX40.fullmatch(commit) and item["advisory_coordinate"]=={"commit":commit} and item["archive_sha256"] is None,"unreviewed Git source coordinate")
        out.append({"scope":item["scope"]+"; exact Git commit query, negative result does not establish ecosystem coverage","name":item["name"],"version":commit,"query":{"commit":commit}})
    for item in lock.get("oci_images",[]):
        require(item["image"].endswith("@sha256:"+item["manifest_sha256"]) and item["advisory_coordinate"] is None,"unreviewed OCI advisory coordinate")
        unmapped.append({"scope":item["scope"],"image":item["image"],"oci_manifest_sha256":item["manifest_sha256"],"status":"no-reviewed-exact-advisory-coordinate"})
    # BLOOD release asset and model/comparator metadata SHA identify exact
    # bytes but are not interchangeable with OSV-indexed package versions.
    for item in lock["artifacts"]:
        unmapped.append({"scope":item["scope"],"artifact_sha256":item["sha256"],"url":item["url"],"status":"no-reviewed-exact-advisory-coordinate"})
    return out,unmapped
def numeric(s):
    if s=="0":return (0,0,0,0)
    if not isinstance(s,str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",s):return None
    a=tuple(map(int,s.split(".")));return a+(0,)*(4-len(a))
def range_match(v,events):
    """Strict numeric subset only. Unknown PEP440 prerelease/epoch -> review."""
    wanted=numeric(v)
    if wanted is None:return None
    active=False
    for event in events:
        if len(event)!=1:return None
        k,value=next(iter(event.items()));n=numeric(value)
        if n is None:return None
        if k=="introduced":
            if wanted>=n:active=True
        elif k in ("fixed","limit"):
            if wanted>=n:active=False
        elif k=="last_affected":
            if wanted>n:active=False
        else:return None
    return active
def summarize(vuln,target):
    require(isinstance(vuln,dict) and isinstance(vuln.get("id"),str) and isinstance(vuln.get("modified"),str),"malformed OSV advisory")
    ranges=[];matched=False;unknown=False
    package=target["query"].get("package")
    for affected in vuln.get("affected",[]):
        ap=affected.get("package",{})
        if package is not None and (ap.get("ecosystem"),ap.get("name","").lower())!=(package["ecosystem"],package["name"].lower()):continue
        version_list=target["version"] in affected.get("versions",[])
        matched|=version_list
        for rr in affected.get("ranges",[]):
            events=rr.get("events",[]);kind=rr.get("type")
            result=range_match(target["version"],events) if package is not None and kind in ("ECOSYSTEM","SEMVER") else None
            if result is True:matched=True
            if result is None:unknown=True
            ranges.append({"package":ap.get("name"),"ecosystem":ap.get("ecosystem"),"type":kind,"events":events,"numeric_range_match":result,"exact_version_listed":version_list})
    return {"id":vuln["id"],"aliases":vuln.get("aliases",[]),"modified":vuln["modified"],"withdrawn":vuln.get("withdrawn"),"range_recheck":"affected" if matched else "requires-review" if unknown or package is None or not ranges else "not-confirmed-by-numeric-subset","ranges":ranges}
def query(opener,target):
    pages=[];records=[];token=None;seen=set()
    for _ in range(8):
        payload=dict(target["query"])
        if token:payload["page_token"]=token
        raw=json.dumps(payload,sort_keys=True,separators=(",",":")).encode()
        request=urllib.request.Request(URL,data=raw,headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"ALTRA-declared-advisory-check/1"})
        with opener.open(request,timeout=30) as r:
            require(r.status==200 and r.geturl()==URL,"unexpected OSV response")
            data=r.read(MAX+1)
        require(len(data)<=MAX,"oversized advisory response")
        result=json.loads(data)
        require(isinstance(result,dict) and set(result)<= {"vulns","next_page_token"} and isinstance(result.get("vulns",[]),list),"malformed OSV result")
        pages.append({"request_sha256":digest(raw),"response_sha256":digest(data),"http_status":200})
        for v in result.get("vulns",[]):
            rec=summarize(v,target);require(rec["id"] not in seen,"duplicate advisory across pages");seen.add(rec["id"]);records.append(rec)
        token=result.get("next_page_token")
        if not token:break
        require(isinstance(token,str) and len(token)<=4096,"invalid OSV page token")
    else:raise ValueError("OSV page bound reached; incomplete result")
    active=[r for r in records if not r["withdrawn"]]
    return {**target,"status":"advisory-matches" if active else "no-active-matches-returned","pages":pages,"records":records,"coverage_guaranteed":False}
def observed_host():
    out={}
    for key,cmd in {"glibc":["/usr/bin/ldd","--version"],"curl":["/usr/bin/curl","--disable","--version"],"openssl":["/usr/bin/openssl","version"],"coreutils":["/usr/bin/df","--version"]}.items():
        try:
            p=subprocess.run(cmd,capture_output=True,timeout=5,env={"LC_ALL":"C","PATH":"/usr/bin:/bin"})
            if p.returncode==0 and len(p.stdout)<=4096:
                lines=p.stdout.decode("ascii",errors="replace").splitlines()
                if lines:out[key]=lines[0]
                if key=="curl":
                    for line in lines[1:]:
                        m=re.fullmatch(r"Release-Date: [0-9-]+, security patched: ([0-9][A-Za-z0-9.+:~_-]{0,80})",line)
                        if m:out["curl_security_patch_banner"]=m.group(1)
        except (OSError,subprocess.SubprocessError):pass
    out["python"]=sys.version.split()[0]
    # The OS database may be absent in minimal containers, so never infer
    # distro package revisions/backports from an upstream version alone.
    mapping=None
    try:
        p=subprocess.run(["/usr/bin/dpkg-query","-W","-f=${Package}\t${Version}\t${source:Package}\t${source:Version}\n","libc6"],capture_output=True,timeout=5,env={"LC_ALL":"C","PATH":"/usr/bin:/bin"})
        fields=p.stdout.decode().strip().split("\t")
        osrel=pathlib.Path("/etc/os-release").read_text()
        if p.returncode==0 and len(fields)==4 and fields[0]=="libc6" and fields[2]=="glibc" and 'ID=debian' in osrel.splitlines() and 'VERSION_ID="13"' in osrel.splitlines():mapping=fields[3]
    except (OSError,UnicodeError,subprocess.SubprocessError):pass
    # Mapping for exact Debian source package is only promoted when actual
    # package database identifies the installed source revision.
    return out,mapping
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=pathlib.Path,default=ROOT);p.add_argument("--network",action="store_true");p.add_argument("--use-system-proxy",action="store_true");p.add_argument("--host-observations",action="store_true");a=p.parse_args()
    raw=(a.root/"docs/dependencies.lock.json").read_bytes();lock=json.loads(raw);require(lock.get("schema")==1,"dependency inventory schema")
    wanted,unmapped=targets(lock);host={};mapping=None
    if a.host_observations:host,mapping=observed_host()
    if mapping:wanted.append({"scope":"host Debian source package observed from dpkg only","name":"glibc","version":mapping,"query":{"package":{"ecosystem":"Debian:13","name":"glibc"},"version":mapping}})
    # Runtime version banners can identify a candidate distribution source
    # revision even when package metadata is inaccessible. Query that exact
    # candidate, but do not relabel it an authenticated installed package.
    if a.host_observations:
        try:osrel=pathlib.Path("/etc/os-release").read_text().splitlines()
        except OSError:osrel=[]
        if "ID=debian" in osrel and 'VERSION_ID="13"' in osrel:
            glibc=re.fullmatch(r"ldd \(Debian GLIBC ([0-9][A-Za-z0-9.+:~_-]{0,80})\) [0-9.]+",host.get("glibc",""))
            for name,version in (("glibc",glibc.group(1) if glibc and not mapping else None),("curl",host.get("curl_security_patch_banner"))):
                if version:wanted.append({"scope":"host runtime banner candidate Debian source revision; dpkg installation not authenticated","name":name,"version":version,"query":{"package":{"ecosystem":"Debian:13","name":name},"version":version}})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler() if a.use_system_proxy else urllib.request.ProxyHandler({}),NoRedirect())
    rows=[]
    for target in wanted:
        if not a.network:rows.append({**target,"status":"not-queried-network-opt-in-required"});continue
        try:rows.append(query(opener,target))
        except (OSError,ValueError,KeyError,TypeError,urllib.error.URLError) as e:rows.append({**target,"status":"query-incomplete","error_type":type(e).__name__}) # no proxy URLs, credentials or raw response
    state="not-queried" if not a.network else "incomplete" if any(x["status"]=="query-incomplete" for x in rows) else "matches-reported" if any(x["status"]=="advisory-matches" for x in rows) else "no-matches-returned-for-queried-coordinates"
    print(json.dumps({"schema":1,"status":state,"checked_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"dependency_lock_sha256":digest(raw),"endpoint":URL,"network_opt_in":a.network,"system_proxy_enabled":a.use_system_proxy,"queries":rows,"unmapped_artifacts":unmapped,"host_version_observations":host,"host_glibc_source_version_verified":mapping,"whole_product_clean_claim":False,"release_approval":False},sort_keys=True,indent=2))
    return 2 if state=="incomplete" else 1 if state=="matches-reported" else 0
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError) as e:print("Advisory check refused: "+type(e).__name__,file=sys.stderr);sys.exit(2)
