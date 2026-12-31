#!/usr/bin/env python3
"""Explicit read-only upstream metadata review. No code or weight acquisition."""
import argparse, hashlib, json, re, sys, urllib.request, urllib.error
from pathlib import Path

SOURCES = {"ggml-org/llama.cpp":("b13368","master"),
           "KhronosGroup/OpenCL-Headers":(None,"main"),
           "KhronosGroup/Vulkan-Headers":(None,"main")}
API = "https://api.github.com/repos/"
OID = re.compile(r"[0-9a-f]{40}")
CAP = 16*1024*1024
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None

def fetch(repo, suffix):
    if repo not in SOURCES or not re.fullmatch(r"(commits/[A-Za-z0-9_-]+|git/trees/[0-9a-f]{40}\?recursive=1)",suffix):
        raise ValueError("Unapproved metadata endpoint")
    url=API+repo+"/"+suffix
    req=urllib.request.Request(url,headers={"Accept":"application/vnd.github+json","User-Agent":"ALTRA-read-only-inventory","X-GitHub-Api-Version":"2022-11-28"})
    opener=urllib.request.build_opener(NoRedirect())
    with opener.open(req,timeout=25) as r:
        raw=r.read(CAP+1)
    if len(raw)>CAP: raise ValueError("Response exceeds cap")
    return json.loads(raw)

def category(repo,p):
    if repo=="ggml-org/llama.cpp":
        if p.startswith("src/models/") and p.endswith(".cpp"):return "architecture"
        if p in {"src/llama-arch.cpp","src/llama-arch.h","ggml/include/ggml.h","ggml/include/gguf.h","ggml/src/gguf.cpp"} or p.startswith("gguf-py/"): return "format-or-architecture-contract"
        if re.match(r"ggml/src/ggml-[^/]+/(CMakeLists.txt|[^/]+\.h)$",p): return "backend-contract"
        if re.fullmatch(r"ggml/src/ggml-[^/]+",p): return "backend"
    elif p.startswith(("CL/","include/vulkan/","registry/")) and p.endswith((".h",".hpp",".xml")):return "driver-interface-contract"
    return None

def snapshot(repo,ref,get=fetch):
    commit=get(repo,"commits/"+ref)
    sha=commit["sha"]; tree=commit["commit"]["tree"]["sha"]
    if not OID.fullmatch(sha) or not OID.fullmatch(tree):raise ValueError("Invalid commit identity")
    result=get(repo,"git/trees/"+tree+"?recursive=1")
    if result.get("sha")!=tree or result.get("truncated") is not False:raise ValueError("Incomplete/wrong tree")
    rows={}
    for elem in result["tree"]:
        p=elem["path"]; h=elem["sha"]; c=category(repo,p)
        if c and elem["type"] in ("blob","tree"):
            if p in rows or not OID.fullmatch(h):raise ValueError("Malformed tree row")
            rows[p]={"kind":c,"git_object_sha":h}
    if not rows:raise ValueError("Empty selected metadata")
    return {"repository":repo,"commit":sha,"tree":tree,"records":rows}

def triage(kind):
    return {"architecture":"review tensor roles, graph primitives, mandatory metadata and real official model oracle",
            "format-or-architecture-contract":"review parser, tensor encodings and numerical semantics with exact upstream revision",
            "backend-contract":"review kernel API, admission, transfer and device compatibility; require physical witness",
            "backend":"review backend integration and capability dispatch; require physical witness",
            "driver-interface-contract":"review API/ABI declarations, loader/version constraints and actual driver-device qualification"}[kind]

def changes(before,after):
    a=before["records"]; b=after["records"]
    return [{"path":p,"kind":(b.get(p) or a[p])["kind"],
             "change":"added" if p not in a else "removed" if p not in b else "modified",
             "disposition":triage((b.get(p) or a[p])["kind"]),
             "before":a.get(p),"after":b.get(p)}
            for p in sorted(set(a)|set(b)) if a.get(p)!=b.get(p)]

def refresh(previous,get=fetch):
    rows=[]
    for repo,(pin,branch) in SOURCES.items():
        prior=previous.get(repo)
        if prior is None and pin: prior=snapshot(repo,pin,get)
        now=snapshot(repo,branch,get)
        rows.append({"previous":prior,"observed":now,"changes":changes(prior,now) if prior else [],
                     "initial_inventory":prior is None})
    return {"schema":1,"scope":"public upstream Git tree metadata only; no source or model bytes downloaded",
            "automatic_model_download":False,"automatic_source_change":False,"execution_qualification":False,"sources":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--refresh",action="store_true",help="Explicitly query fixed public official GitHub metadata endpoints")
    p.add_argument("--baseline",type=Path,help="Previous reviewed report to compare; never modified")
    a=p.parse_args()
    if not a.refresh: p.error("explicit --refresh required; no implicit network")
    prev={}
    if a.baseline:
        base=json.loads(a.baseline.read_text())
        if base["schema"]!=1: p.error("unknown baseline schema")
        prev={x["observed"]["repository"]:x["observed"] for x in base["sources"]}
        if set(prev)!=set(SOURCES):p.error("incorrect baseline repository set")
    try: print(json.dumps(refresh(prev),indent=2,sort_keys=True))
    except (ValueError,KeyError,OSError) as e:
        print(f"Metadata refresh refused: {e}",file=sys.stderr);return 2
    return 0
if __name__=="__main__":sys.exit(main())
