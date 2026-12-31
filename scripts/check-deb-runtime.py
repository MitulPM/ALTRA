#!/usr/bin/env python3
"""Read-only pre-execution compatibility check for exact extracted local Debian candidates."""
import argparse,importlib.util,json,os,platform,re,subprocess,sys,tempfile
from pathlib import Path

spec=importlib.util.spec_from_file_location("deb_packager",Path(__file__).with_name("package-deb.py"))
deb=importlib.util.module_from_spec(spec);spec.loader.exec_module(deb)
require=deb.require;sha=deb.sha;read=deb.read;canonical=deb.canonical
BASE={"x86_64":("lm","fpu","cx8","cmov","mmx","fxsr","sse","sse2","syscall"),"aarch64":("fp","asimd")}
EXTRA={"x86_64":("cx16","lahf_lm","popcnt","pni","ssse3","sse4_1","sse4_2","avx","avx2","bmi1","bmi2","f16c","fma","abm","movbe","xsave"),"aarch64":("crc32","atomics","asimddp","asimdrdm")}
OPTIONAL={"x86_64":("aes","pclmulqdq","sha_ni","avx512f","avx512dq","avx512cd","avx512bw","avx512vl","avx512pf","avx512er"),"aarch64":("aes","pmull","sha1","sha2","sha3","sve","sve2","fphp","asimdhp","cpuid")}
def feature_intersection(raw,ids,arch):
    require(arch in BASE and ids and len(ids)<=4096 and len(raw)<=8*1024*1024,"invalid bounded CPU observation")
    common=None;seen=set();key="Features" if arch=="aarch64" else "flags"
    for stanza in raw.split("\n\n"):
        fields={}
        for line in stanza.splitlines():
            if ":" not in line:continue
            k,v=(x.strip() for x in line.split(":",1))
            if k in ("processor",key):
                require(k not in fields,"duplicate CPU observation field");fields[k]=v
        if "processor" not in fields:continue
        require(re.fullmatch(r"[0-9]+",fields["processor"]) is not None,"malformed processor ID")
        cpu=int(fields["processor"])
        if cpu not in ids:continue
        require(cpu not in seen and key in fields and 0<len(fields[key])<=16384,"missing/duplicate allowed CPU observation")
        seen.add(cpu);features=set(fields[key].split())
        if "lzcnt" in features:features.add("abm")
        common=features if common is None else common&features
    require(seen==set(ids) and common is not None,"allowed CPU observation incomplete")
    return [f for f in BASE[arch]+EXTRA[arch]+OPTIONAL[arch] if f in common]
def observe_cpu(arch):
    ids=set(os.sched_getaffinity(0))
    with Path("/proc/cpuinfo").open("r",encoding="ascii",errors="strict") as f: raw=f.read(8*1024*1024+1)
    result=feature_intersection(raw,ids,arch)
    require(set(os.sched_getaffinity(0))==ids,"CPU affinity changed while observing")
    return len(ids),result
def ver(s):
    require(isinstance(s,str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){1,2}",s) is not None,"invalid glibc version floor")
    x=tuple(map(int,s.split(".")));return x+(0,)*(3-len(x))
def host_libc(interp):
    require(Path(interp).is_file(),"required ELF loader not present; obtain a native compatible CPU build")
    gc=deb.call(["/usr/bin/getconf","GNU_LIBC_VERSION"]).decode("ascii").strip()
    m=re.fullmatch(r"glibc ([0-9.]+)",gc);require(m is not None,"glibc version unavailable")
    loader=deb.call([interp,"--version"]).decode("ascii",errors="strict").splitlines()[0]
    n=re.search(r"\bstable release version ([0-9]+(?:\.[0-9]+){1,2})\.",loader)
    require(n is not None and ver(n[1])==ver(m[1]),"loader/glibc version mismatch; obtain matching native build")
    return m[1],n[1]
def packet(root,binsha,provsha,arch):
    require(deb.signed.valid_sha(binsha) and deb.signed.valid_sha(provsha),"independently trusted native binary/provenance digests required")
    root=deb.signed.portable.plain_path(root);require(root.is_dir(),"private extracted package directory required")
    doc=root/deb.DOC; binary=read(root/"usr/bin/altra",64*1024*1024)
    require(sha(binary)==binsha,"binary digest differs from independently trusted identity")
    require((root/"usr/bin/altra").stat().st_mode&0o111,"extracted native binary is not executable")
    prov=read(doc/"BUILD-PROVENANCE.json");require(sha(prov)==provsha,"provenance digest differs from independently trusted identity")
    log=read(doc/"BUILD-LOG.txt",16*1024*1024);lock=read(doc/"DEPENDENCIES.json");meta=deb.signed.obj(read(doc/"BUILD-METADATA.json"))
    files={"bin/altra":binary,"SOURCE-SHA256SUMS":read(doc/"SOURCE-SHA256SUMS"),"LICENSE":read(doc/"LICENSE"),"NOTICE":read(doc/"NOTICE")}
    for name in deb.NOTICES:files["licenses/"+name]=read(doc/"licenses"/name)
    inventory=deb.signed.obj(lock)
    for name,digest in deb.signed.license_hashes(files).items():
        key="docs/"+name if name.startswith("licenses/") else name
        require(inventory["licenses"].get(key)==digest,"license digest differs from observed inventory")
    deb_arch,target,machine,interp=deb.ARCH[arch]
    deb.signed.build_provenance_check(prov,log,files,"bin/altra",target,lock)
    profile=deb.signed.obj(prov)["configuration"]["cpu_profile"]
    # Never derive a CPU profile from an ambient env or editable metadata.
    identity={"format":"altra-debian-development-package","architecture":deb_arch,"target":target,"version":deb.VERSION,
       "schema":1,"binary_sha256":binsha,"build_provenance_sha256":provsha,"build_log_sha256":sha(log),"source_manifest_sha256":sha(files["SOURCE-SHA256SUMS"]),
       "dependency_lock_sha256":sha(lock),"observed_cpu_profile":profile,"host_optimized_only":profile=="optimized","cpu_runtime_only":True,
       "model_weights_bundled":False,"signed":False,"release_authority":False,"published":False}
    require(all(meta.get(k)==v and type(meta[k]) is type(v) for k,v in identity.items()),"declared package identity/profile conflicts with trusted observed build")
    # Reinspect exactly the bytes already hashed. No invocation of candidate
    # code (which might be incompatible with the current CPU or loader).
    with tempfile.TemporaryDirectory(prefix="altra-elf-preflight-") as temp:
        path=Path(temp)/"altra";path.write_bytes(binary)
        contract=deb.elf_contract(path,machine,interp)
    require(meta.get("runtime_contract")==contract,"declared ELF dependency floor conflicts with exact inspected binary")
    require(read(root/"usr/bin/altra",64*1024*1024)==binary and read(doc/"BUILD-PROVENANCE.json")==prov,"package changed during inspection")
    return identity,contract
def evaluate(profile,arch,features,requested,libc,elf_floor,requested_floor):
    known=set(BASE[arch]+EXTRA[arch]+OPTIONAL[arch])
    require(all(x in known for x in requested) and len(set(requested))==len(requested),"unsupported or duplicate requested CPU feature")
    needed=BASE[arch]+(EXTRA[arch] if profile=="optimized" else ())
    missing=[x for x in (*needed,*requested) if x not in features]
    missing=list(dict.fromkeys(missing));floor=max([elf_floor,requested_floor] if requested_floor else [elf_floor],key=ver)
    reasons=[]
    if missing:reasons.append("required-cpu-feature-missing")
    if ver(libc)<ver(floor):reasons.append("glibc-version-below-required-floor")
    # Linux AArch64 HWCAP-visible flags alone cannot establish the complete
    # armv8.2-a feature level (e.g. RAS). Never green this optimized profile
    # from this subset observation; a generic target is the conservative path.
    if arch=="aarch64" and profile=="optimized":reasons.append("full-armv8.2-a-level-unverified")
    return missing,floor,reasons
def check(a):
    require(platform.system()=="Linux" and platform.machine() in BASE,"unqualified host platform")
    arch=platform.machine()
    identity,contract=packet(a.extracted,a.binary_sha256,a.provenance_sha256,arch)
    profile=identity["observed_cpu_profile"]
    require(a.require_profile is None or a.require_profile==profile,"declared CPU profile does not match requested profile; obtain the matching exact candidate")
    count,features=observe_cpu(arch)
    libc,loader=host_libc(contract["elf_interpreter"])
    missing,needed,reasons=evaluate(profile,arch,features,a.require_feature,libc,contract["required_libc6_minimum"],a.require_libc)
    remedies=[]
    if "required-cpu-feature-missing" in reasons:remedies.append("Use a verified generic CPU candidate or a host with every required OS-visible CPU feature; do not force missing flags.")
    if "glibc-version-below-required-floor" in reasons:remedies.append("Obtain a verified build linked for this loader/glibc or a compatible host; do not override loader version checks.")
    if "full-armv8.2-a-level-unverified" in reasons:remedies.append("Use a verified generic ARM64 candidate or independently qualify the exact optimized target on the intended host.")
    result={"schema":1,"kind":"altra-debian-runtime-preflight","status":"refused" if reasons else "observed-floor-consistent-not-execution-qualified",
      "binary_sha256":a.binary_sha256,"trusted_build_provenance_sha256":a.provenance_sha256,"declared_profile":profile,"target":identity["target"],
      "allowed_cpu_count":count,"observed_cpu_features":features,"missing_required_cpu_features":missing,"requested_additional_cpu_features":a.require_feature,
      "current_glibc":libc,"current_loader_version":loader,"elf_required_glibc":contract["required_libc6_minimum"],"effective_required_glibc":needed,
      "reasons":reasons,"remediation":remedies,"backend":"cpu","gpu_execution_qualified":False,"candidate_executed":False,"kernel_floor_qualified":False,
      "cpu_isa_execution_qualified":False,"release_authority":False,"published":False}
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--extracted",type=Path,required=True);p.add_argument("--binary-sha256",required=True);p.add_argument("--provenance-sha256",required=True)
    p.add_argument("--require-profile",choices=["generic","optimized"]);p.add_argument("--require-feature",action="append",default=[]);p.add_argument("--require-libc")
    a=p.parse_args()
    try:
        result=check(a);print(canonical(result).decode(),end="");return 2 if result["reasons"] else 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as e:
        # A read, metadata or observation refusal is not qualification. Keep
        # local error details bounded; no raw proc flags/environment dumped.
        print(canonical({"schema":1,"kind":"altra-debian-runtime-preflight","status":"refused","reason":("local artifact or host observation unavailable" if isinstance(e,OSError) else str(e)[:240]),"candidate_executed":False,"release_authority":False,"published":False}).decode(),end="");return 2
if __name__=="__main__":sys.exit(main())
