#!/usr/bin/env python3
"""Detached local Ed25519 candidate envelopes; never release or model deletion."""
import argparse, hashlib, importlib.util, json, os, pathlib, re, stat, subprocess, sys
from pathlib import Path

spec=importlib.util.spec_from_file_location("portable_installer",Path(__file__).with_name("install-portable.py"))
portable=importlib.util.module_from_spec(spec);spec.loader.exec_module(portable)
SHA=re.compile(r"[0-9a-f]{64}\Z")
SPKI=bytes.fromhex("302a300506032b6570032100")
MAX_DOC=1024*1024
FILES={"MANIFEST.json","SIGNATURE.ed25519","SBOM.cdx.json","DEPENDENCIES.json","QUALIFICATION-RECEIPT.json","QUALIFICATION-LOG.json"}
ZERO="0"*64
PROVENANCE_FILES={"BUILD-PROVENANCE.json","BUILD-LOG.txt"}
MAX_BUILD_LOG=16*1024*1024

def require(condition,message):
    if not condition:raise ValueError(message)
def digest(data):return hashlib.sha256(data).hexdigest()
def canonical(obj):return (json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
def obj(raw):
    def pairs(xs):
        result={}
        for k,v in xs:
            require(k not in result,"duplicate JSON key");result[k]=v
        return result
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON constant")))
def valid_sha(s):return isinstance(s,str) and SHA.fullmatch(s) is not None
def private(st):return st.st_uid==os.geteuid() and not st.st_mode&0o077
def safe_regular(path,limit,*,owner_private=False):
    p=portable.plain_path(path)
    before=p.lstat();require(stat.S_ISREG(before.st_mode) and 0<before.st_size<=limit,"unsafe file or size")
    if owner_private:require(private(before) and before.st_nlink==1,"owner-private single-link file required")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        require(os.path.samestat(before,os.fstat(f.fileno())),"file changed before read")
        raw=f.read(limit+1);after=os.fstat(f.fileno())
    require(len(raw)==before.st_size and len(raw)<=limit and os.path.samestat(before,after) and before.st_mtime_ns==after.st_mtime_ns and before.st_ctime_ns==after.st_ctime_ns and os.path.samestat(before,p.lstat()),"file changed during read")
    return raw
def private_dir(path):
    p=portable.plain_path(path);st=p.lstat()
    require(stat.S_ISDIR(st.st_mode) and private(st),"owner-private directory required")
    return p
def new_dir(path):
    p=portable.plain_path(path,final_missing=True)
    private_dir(p.parent);p.mkdir(mode=0o700)
    return p
def write_new(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def call(args,timeout=90):
    r=subprocess.run(list(map(str,args)),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    require(r.returncode==0,"verification or packaging tool refused (status %s)"%r.returncode)
    return r.stdout
def archive_data(path):
    data=safe_regular(path,portable.MAX_ARCHIVE)
    archive_sha=digest(data);files,exe,target=portable.validate(data,archive_sha)
    return data,archive_sha,files,exe,target

def receipt_check(raw,log,archive_sha,data,files,exe):
    r=obj(raw);meta=obj(files["BUILD-METADATA.json"])
    require(set(r)=={"schema","archive_sha256","archive_bytes","binary_sha256","source_manifest_sha256","qualification_log_sha256","qualification_log_bytes","baseline_archive_sha256","installed_comparison","signed","published"},"candidate receipt fields")
    require(r["schema"]==1 and r["archive_sha256"]==archive_sha and r["archive_bytes"]==len(data) and r["binary_sha256"]==digest(files[exe]) and r["source_manifest_sha256"]==meta["source_manifest_sha256"] and r["qualification_log_sha256"]==digest(log) and r["qualification_log_bytes"]==len(log),"candidate receipt does not bind exact archive/log")
    require(valid_sha(r["baseline_archive_sha256"]) and r["baseline_archive_sha256"]!=archive_sha and r["installed_comparison"]=="passed-owner-reviewed" and r["signed"] is False and r["published"] is False,"unreviewed candidate")
    return r

def license_hashes(files):
    return {k:digest(v) for k,v in sorted(files.items()) if k in ("LICENSE","NOTICE") or k.startswith("licenses/")}
def sbom(files,exe,target,lock_raw):
    lock=obj(lock_raw);require(lock.get("schema")==1 and isinstance(lock.get("licenses"),dict),"dependency inventory schema")
    notices=license_hashes(files)
    for name,h in notices.items():
        key="docs/"+name if name.startswith("licenses/") else name
        require(lock["licenses"].get(key)==h,"license manifest diverges from dependency inventory")
    # Standard CycloneDX 1.6 document with explicitly scoped declared
    # inputs; this is not a complete OS-transitive or binary dependency walk.
    def comp(name,ref,kind,h=None,scope="contained-archive-file",license=None):
        d={"type":kind,"bom-ref":ref,"name":name,"properties":[{"name":"altra:declared-scope","value":scope}]}
        if h is not None:require(valid_sha(h),"invalid dependency hash");d["hashes"]=[{"alg":"SHA-256","content":h}]
        if license:d["properties"].append({"name":"altra:declared-license","value":license})
        return d
    components=[comp(k,"archive:"+k,"file",digest(v)) for k,v in sorted(files.items())]
    for i,x in enumerate(lock.get("artifacts",[])):
        components.append(comp(x["url"],f"declared-artifact:{i}","file",x["sha256"],x["scope"]+"; not represented as bundled",x.get("license")))
    for i,x in enumerate(lock.get("actions",[])):
        components.append(comp(x["pin"],f"declared-action:{i}","application",scope="CI only; not bundled",license=x.get("license")))
    for category,entries in lock.get("build",{}).items():
        if isinstance(entries,list):
            for i,x in enumerate(entries):components.append(comp(x["requirement"],f"declared-build:{category}:{i}","library",x["sha256"],category+"; not bundled",x.get("license")))
    return canonical({"bomFormat":"CycloneDX","specVersion":"1.6","version":1,
      "metadata":{"component":{"type":"application","bom-ref":"altra-native-dev","name":"ALTRA","version":"0.0.1-dev","hashes":[{"alg":"SHA-256","content":digest(files[exe])}],"licenses":[{"license":{"id":"Apache-2.0"}}]},
       "properties":[{"name":"altra:target","value":target},{"name":"altra:scope","value":"exact archive members and repository-declared inputs only; OS transitive dependencies not inventoried"},{"name":"altra:runtime-declarations","value":json.dumps(lock.get("runtime",{}),sort_keys=True)}]},
      "components":components})
def build_provenance_check(raw,build_log,files,exe,target,lock_raw):
    p=obj(raw)
    require(raw==canonical(p),"observed build receipt must be canonical")
    require(p.get("schema")==1 and p.get("kind")=="altra-local-observed-build-provenance" and p.get("target")==target,"observed build receipt schema/target")
    require(p.get("build_invocation_observed") is True and p.get("exit_status")==0 and p.get("source_unchanged") is True and p.get("toolchain_unchanged") is True,"actual successful unchanged build observation required")
    require(p.get("command")==["blood","build","-o","<new-private-output>/altra"] and type(p.get("elapsed_ns")) is int and p["elapsed_ns"]>0,"build invocation evidence")
    require(p.get("compiler_rebuild_reproducible") is False and p.get("complete_os_transitive_sbom") is False and p.get("release_authority") is False and p.get("published") is False,"invented release/reproducibility authority")
    source=p["source"];require(source["source_manifest_sha256"]==digest(files["SOURCE-SHA256SUMS"]) and source["dependency_lock_sha256"]==digest(lock_raw),"observed build source/inventory mismatch")
    require(p["binary"]=={"sha256":digest(files[exe]),"bytes":len(files[exe])} and p["build_log"]=={"sha256":digest(build_log),"bytes":len(build_log)},"observed binary/build-log binding mismatch")
    known={"linux-x64":"6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b","linux-arm64":"657610f36a2c0b04148a651f2f1308f58ef304e11f2991a4b7e0ad2207db1bce"}
    require(target in known and p["official_blood_archive"]["sha256"]==known[target] and valid_sha(p["official_blood_installed_tree_sha256"]) and type(p["official_blood_member_count"]) is int and p["official_blood_member_count"]>0,"official toolchain binding absent")
    cfg=p["configuration"];require(cfg["offline"] is True and cfg["ambient_environment_inherited"] is False and cfg["fresh_cache_not_asserted"] is True and cfg["cpu_profile"] in ("generic","optimized"),"observed build configuration")
    require(set(p["tools"])=={"blood","clang","linker"},"observed tool identities incomplete")
    for t in p["tools"].values():
        require(valid_sha(t["executable"]["sha256"]) and type(t["executable"]["bytes"]) is int and t["executable"]["bytes"]>0 and valid_sha(t["version"]["output_sha256"]) and isinstance(t["linked_libraries"]["files"],dict),"observed tool fingerprint invalid")
        for f in t["linked_libraries"]["files"].values():require(valid_sha(f["sha256"]) and type(f["bytes"]) is int and f["bytes"]>0,"observed linked library fingerprint invalid")
    require("0.0.28" in p["tools"]["blood"]["version"]["first_line"],"observed compiler version")
    return p

def envelope_limit(name):
    if name=="SIGNATURE.ed25519":return 64
    if name=="BUILD-LOG.txt":return MAX_BUILD_LOG
    return MAX_DOC
def manifest(data,archive_sha,files,exe,target,receipt,log,lock_raw,sbom_raw,provenance=None,build_log=None):
    meta=obj(files["BUILD-METADATA.json"]);r=receipt_check(receipt,log,archive_sha,data,files,exe)
    result={"schema":1,"kind":"altra-detached-local-development-candidate","algorithm":"Ed25519",
        "archive_sha256":archive_sha,"archive_bytes":len(data),"target":target,"version":meta["version"],
        "binary_sha256":digest(files[exe]),"source_manifest_sha256":digest(files["SOURCE-SHA256SUMS"]),
        "declared_blood_toolchain":meta["declared_blood_toolchain"],"license_files_sha256":license_hashes(files),
        "dependencies_sha256":digest(lock_raw),"sbom_sha256":digest(sbom_raw),"qualification_receipt_sha256":digest(receipt),
        "qualification_log_sha256":digest(log),"baseline_archive_sha256":r["baseline_archive_sha256"],
        "source_to_binary_rebuild_verified":False,"complete_os_transitive_sbom":False,"release_authority":False,
        "published":False,"weights_bundled":False}
    require((provenance is None)==(build_log is None),"observed receipt and log must be supplied together")
    if provenance is not None:
        build_provenance_check(provenance,build_log,files,exe,target,lock_raw)
        result.update({"schema":2,"build_provenance_sha256":digest(provenance),"build_log_sha256":digest(build_log),"observed_source_to_binary_build":True,"independent_attestation":False})
    return canonical(result)
def check_source(source,files):
    src=portable.plain_path(source);require(src.is_dir(),"source checkout expected")
    paths=sorted([*src.joinpath("src").glob("*.blood"),src/"package.blood"])
    expected="".join(f"{digest(safe_regular(p,MAX_DOC))}  {p.relative_to(src).as_posix()}\n" for p in paths).encode()
    require(expected==files["SOURCE-SHA256SUMS"],"source checkout differs from archive manifest")
    return safe_regular(src/"docs/dependencies.lock.json",MAX_DOC)

def sign(a):
    data,archive_sha,files,exe,target=archive_data(a.archive)
    receipt=safe_regular(a.receipt,MAX_DOC,owner_private=True);log=safe_regular(a.log,MAX_DOC,owner_private=True)
    lock=check_source(a.source,files);sb=sbom(files,exe,target,lock)
    require((a.build_provenance is None)==(a.build_log is None),"observed receipt and log required together")
    prov=safe_regular(a.build_provenance,MAX_DOC,owner_private=True) if a.build_provenance else None
    blog=safe_regular(a.build_log,MAX_BUILD_LOG,owner_private=True) if a.build_log else None
    m=manifest(data,archive_sha,files,exe,target,receipt,log,lock,sb,prov,blog)
    key=portable.plain_path(a.private_key);safe_regular(key,16384,owner_private=True)
    # Explicit operator-provided local key. Never generate or export a
    # private key, never create a production signing identity.
    der=call(["openssl","pkey","-in",key,"-pubout","-outform","DER"],20)
    require(len(der)==44 and der.startswith(SPKI),"Ed25519 key required")
    out=new_dir(a.envelope)
    for name,raw in (("MANIFEST.json",m),("DEPENDENCIES.json",lock),("SBOM.cdx.json",sb),("QUALIFICATION-RECEIPT.json",receipt),("QUALIFICATION-LOG.json",log)):
        write_new(out/name,raw)
    if prov is not None:
        write_new(out/"BUILD-PROVENANCE.json",prov);write_new(out/"BUILD-LOG.txt",blog)
    sig=call(["openssl","pkeyutl","-sign","-rawin","-inkey",key,"-in",out/"MANIFEST.json"],20)
    require(len(sig)==64,"invalid Ed25519 signature")
    write_new(out/"SIGNATURE.ed25519",sig)
    return {"status":"local-detached-signed","manifest_sha256":digest(m),"public_key_hex":der[len(SPKI):].hex(),"release_authority":False,"published":False,"observed_build_provenance":prov is not None}

def verified(a):
    require(valid_sha(a.public_key),"independently trusted raw Ed25519 public key required")
    envelope=private_dir(a.envelope);names={p.name for p in envelope.iterdir()}
    require(names in (FILES,FILES|PROVENANCE_FILES),"unexpected/incomplete envelope")
    raw={k:safe_regular(envelope/k,envelope_limit(k),owner_private=True) for k in names}
    data,archive_sha,files,exe,target=archive_data(a.archive)
    expected_sbom=sbom(files,exe,target,raw["DEPENDENCIES.json"])
    require(expected_sbom==raw["SBOM.cdx.json"],"SBOM does not match exact archive/inventory")
    expected=manifest(data,archive_sha,files,exe,target,raw["QUALIFICATION-RECEIPT.json"],raw["QUALIFICATION-LOG.json"],raw["DEPENDENCIES.json"],expected_sbom,raw.get("BUILD-PROVENANCE.json"),raw.get("BUILD-LOG.txt"))
    require(expected==raw["MANIFEST.json"] and len(raw["SIGNATURE.ed25519"])==64,"manifest binding mismatch")
    native=portable.plain_path(a.native);require(stat.S_ISREG(native.lstat().st_mode),"trusted native verifier required")
    proof=obj(call([native,"candidate-verify-signature",envelope/"MANIFEST.json",digest(expected),a.public_key,envelope/"SIGNATURE.ed25519"]))
    require(proof=={"schema":1,"algorithm":"Ed25519","manifest_sha256":digest(expected),"trusted_public_key_sha256":digest(bytes.fromhex(a.public_key)),"signature_verified":True,"release_authority":False},"unexpected native verification proof")
    # Re-read exact signed material after external verifier returns.
    require(all(safe_regular(envelope/k,envelope_limit(k),owner_private=True)==v for k,v in raw.items()),"signed material changed")
    return envelope,archive_sha,files,exe,target,proof,raw

def receipt(out):
    envelope,sha,files,exe,target,proof,raw=out
    r={"schema":1,"archive_sha256":sha,"binary_sha256":digest(files[exe]),"target":target,"executable":exe,"manifest_sha256":proof["manifest_sha256"],"trusted_public_key_sha256":proof["trusted_public_key_sha256"],"detached_signature_verified":True,"release_authority":False,"published":False,"model_cache_preservation":"always"}
    if "BUILD-PROVENANCE.json" in raw:r.update({"schema":2,"observed_build_provenance_sha256":digest(raw["BUILD-PROVENANCE.json"]),"observed_build_log_sha256":digest(raw["BUILD-LOG.txt"]),"independent_attestation":False})
    return r
def exact_install_receipt(out):
    _,sha,files,exe,target,_,_=out
    return {"schema":1,"archive_sha256":sha,"binary_sha256":digest(files[exe]),"target":target,"executable":exe,"network_used":False,"signed":False,"published":False}
def install(a,out):
    expected=exact_install_receipt(out);actual=portable.install(a.archive,out[1],a.destination,False)
    require(actual==expected,"ordinary install receipt mismatch")
    dest=private_dir(a.destination);r=receipt(out)
    # The legacy unsigned installer writes this receipt last; normalize only
    # that newly created exact file to owner-only using a nofollow fd.
    fd=os.open(dest/"INSTALL-RECEIPT.json",os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno());require(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and obj(f.read(MAX_DOC))==expected,"unexpected install receipt identity")
        os.fchmod(f.fileno(),0o600);os.fsync(f.fileno())
    write_new(dest/"SIGNED-INSTALL.json",canonical(r))
    return {"status":"installed-local-detached-verified",**r}

def files_at(fd):
    return set(os.listdir(fd))
def file_at(fd,name,expected,*,json_expected=False,mode=0o600):
    st=os.stat(name,dir_fd=fd,follow_symlinks=False)
    require(stat.S_ISREG(st.st_mode) and private(st) and stat.S_IMODE(st.st_mode)==mode and st.st_nlink==1 and 0<st.st_size<=portable.MAX_MEMBER,"unsafe or changed installed file")
    f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    with os.fdopen(f,"rb") as stream:
        require(os.path.samestat(st,os.fstat(stream.fileno())),"installed file identity changed")
        raw=stream.read(portable.MAX_MEMBER+1)
        after=os.fstat(stream.fileno())
    require(len(raw)==st.st_size and os.path.samestat(st,after) and st.st_mtime_ns==after.st_mtime_ns and st.st_ctime_ns==after.st_ctime_ns,"installed file changed")
    require((obj(raw)==expected if json_expected else raw==expected),"installed content differs")
    return st
def uninstall(a,out):
    require(a.confirm_preserve_model_cache,"explicit preserve-model-cache uninstall confirmation required")
    dest=private_dir(a.destination);parent=portable.plain_path(dest.parent)
    require(private(parent.stat()) or (parent.stat().st_uid==os.geteuid() and not parent.stat().st_mode&0o022),"unsafe install parent")
    expected={k:(v,False,0o700 if k==out[3] else 0o600) for k,v in out[2].items()}
    expected["INSTALL-RECEIPT.json"]=(exact_install_receipt(out),True,0o600)
    expected["SIGNED-INSTALL.json"]=(receipt(out),True,0o600)
    groups={"":{}}
    for rel,value in expected.items():
        parts=rel.split("/");require(len(parts)<=2,"unexpected nested package path")
        group=parts[0] if len(parts)==2 else "";groups.setdefault(group,{})[parts[-1]]=value
    parent_fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    opened={}
    try:
        root_fd=os.open(dest.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent_fd);opened[""]=root_fd
        root_st=os.fstat(root_fd);require(private(root_st) and stat.S_IMODE(root_st.st_mode)==0o700 and os.path.samestat(root_st,dest.lstat()),"install root changed")
        require(files_at(root_fd)==set(groups[""])|(set(groups)-{""}),"extra installed data; uninstall refused before deletion")
        snapshots={}
        for group,entries in groups.items():
            if group:
                fd=os.open(group,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=root_fd);opened[group]=fd
                require(private(os.fstat(fd)) and stat.S_IMODE(os.fstat(fd).st_mode)==0o700 and files_at(fd)==set(entries),"extra nested installed data")
            else:fd=root_fd
            for name,(v,is_json,mode) in entries.items():snapshots[group,name]=file_at(fd,name,v,json_expected=is_json,mode=mode)
        # Only known exact files, anchored directory descriptors. Never
        # recursively traverse/delete arbitrary data. Same-owner concurrent
        # mutation is outside the cooperative installer threat model.
        for group,entries in groups.items():
            fd=opened[group]
            for name,(v,is_json,mode) in entries.items():
                now=file_at(fd,name,v,json_expected=is_json,mode=mode)
                require(os.path.samestat(snapshots[group,name],now),"installed file replaced before deletion")
                os.unlink(name,dir_fd=fd)
            os.fsync(fd)
        for group in sorted(set(groups)-{""}):
            require(os.path.samestat(os.fstat(opened[group]),os.stat(group,dir_fd=root_fd,follow_symlinks=False)),"installed directory replaced")
            os.rmdir(group,dir_fd=root_fd)
        require(os.path.samestat(root_st,os.stat(dest.name,dir_fd=parent_fd,follow_symlinks=False)),"install root replaced")
        os.rmdir(dest.name,dir_fd=parent_fd);os.fsync(parent_fd)
    finally:
        for fd in opened.values():os.close(fd)
        os.close(parent_fd)
    return {"status":"uninstalled-exact-local-candidate","archive_sha256":out[1],"model_cache_preserved":True,"published":False}
def candidate_action(a,out):
    envelope,archive,_,_,_,_,raw=out
    require(valid_sha(a.head),"exact candidate-store head required")
    native=portable.plain_path(a.native);store=private_dir(a.store)
    receipt_sha=digest(raw["QUALIFICATION-RECEIPT.json"])
    if a.command=="stage":
        args=[native,"candidate-stage",store,a.head,a.archive,envelope/"QUALIFICATION-RECEIPT.json",envelope/"QUALIFICATION-LOG.json",receipt_sha]
    else:
        # Existing immutable native store must contain exact signed archive;
        # native compare-and-swap checks revalidate historical receipt/blob.
        require(digest(safe_regular(store/"blobs"/archive,portable.MAX_ARCHIVE,owner_private=True))==archive,"stored archive not exact signed candidate")
        args=[native,"candidate-"+a.command,store,a.head,receipt_sha]
    result=obj(call(args));require(result["archive_sha256"]==archive and result["receipt_sha256"]==receipt_sha and result["published_release"] is False,"candidate action proof mismatch")
    return {"status":"local-detached-verified-"+a.command,"signature_verified":True,"native_candidate_journal":result}

def main():
    require(os.name=="posix" and hasattr(os,"O_NOFOLLOW"),"signed local lifecycle currently qualified only on POSIX")
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    s=sub.add_parser("sign");s.add_argument("--archive",required=True,type=Path);s.add_argument("--envelope",required=True,type=Path)
    for flag in ("source","private-key","receipt","log"):s.add_argument("--"+flag,required=True,type=Path)
    s.add_argument("--build-provenance",type=Path);s.add_argument("--build-log",type=Path)
    for cmd in ("verify","install","uninstall","stage","promote","rollback"):
        q=sub.add_parser(cmd)
        for flag in ("archive","envelope","native"):q.add_argument("--"+flag,required=True,type=Path)
        q.add_argument("--public-key",required=True)
        if cmd in ("install","uninstall"):q.add_argument("--destination",required=True,type=Path)
        if cmd=="uninstall":q.add_argument("--confirm-preserve-model-cache",action="store_true")
        if cmd in ("stage","promote","rollback"):
            q.add_argument("--store",required=True,type=Path);q.add_argument("--head",required=True)
    a=p.parse_args()
    if a.command=="sign":result=sign(a)
    else:
        out=verified(a)
        if a.command=="verify":result={"status":"local-detached-signature-verified",**receipt(out)}
        elif a.command=="install":result=install(a,out)
        elif a.command=="uninstall":result=uninstall(a,out)
        else:result=candidate_action(a,out)
    print(json.dumps(result,sort_keys=True));return 0
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError,portable.zipfile.BadZipFile) as e:
        print("ALTRA signed local candidate refused: "+str(e),file=sys.stderr);sys.exit(2)
