import hashlib,json,os,platform,subprocess,sys
from pathlib import Path
binary=Path(sys.argv[1]);out=Path(sys.argv[2]);digest=hashlib.sha256(binary.read_bytes()).hexdigest()
arch=platform.machine();assert arch in ("x86_64","aarch64")
if arch=="x86_64":
    base="lm fpu cx8 cmov mmx fxsr sse sse2 syscall".split()
    extra="cx16 lahf_lm popcnt pni ssse3 sse4_1 sse4_2 avx avx2 bmi1 bmi2 f16c fma abm movbe xsave".split()
    opt="aes pclmulqdq sha_ni avx512f avx512dq avx512cd avx512bw avx512vl avx512pf avx512er".split()
    extended="avx_vnni avx512_vnni avx512_bf16 avx512_fp16 avx512ifma avx512vbmi avx512_vbmi2 avx512_bitalg avx512_vpopcntdq amx_tile amx_int8 amx_bf16 amx_fp16".split()
    gen_policy="x86-64-baseline-visible";opt_policy="x86-64-v3-visible";field="flags"
else:
    base="fp asimd".split();extra="crc32 atomics asimddp asimdrdm".split()
    opt="aes pmull sha1 sha2 sha3 sve sve2 fphp asimdhp cpuid".split()
    extended="i8mm bf16 svei8mm svebf16 svef32mm svef64mm sme sme2".split()
    gen_policy="aarch64-default-visible-fp-asimd";opt_policy="armv8.2-a-dotprod-lse-visible-subset";field="Features"
def independent(ids):
    expected={}
    for stanza in Path("/proc/cpuinfo").read_text().split("\n\n"):
        fields={k.strip():v.strip() for line in stanza.splitlines() if ":" in line for k,v in [line.split(":",1)]}
        if "processor" not in fields:continue
        cpu=int(fields["processor"])
        if cpu not in ids:continue
        assert cpu not in expected and field in fields
        flags=set(fields[field].split())
        if "lzcnt" in flags:flags.add("abm")
        expected[cpu]=flags
    assert set(expected)==set(ids)
    shared=set.intersection(*expected.values())
    return [x for x in base+extra+opt if x in shared], [x for x in base if x not in shared], [x for x in base+extra if x not in shared], [x for x in extended if x in shared]
def check(ids,prefix):
    values=subprocess.check_output([*prefix,str(binary),"doctor","--json"],timeout=30)
    response=json.loads(values)
    assert response["build"]["sha256"]==digest
    floor=response["runtime_floor"];have,gen,opt,ext=independent(ids)
    expected={"schema":1,"scope":"linux-allowed-CPU-feature-intersection","available":True,"allowed_cpu_count":len(ids),"observed_features":have,"kernel_reported_extended_features":ext,"extended_execution_qualified":False,"generic_policy":gen_policy,"optimized_policy":opt_policy,"generic_missing":gen,"optimized_missing":opt,"compiled_profile":None,"binary_execution_qualified":False,"gpu_execution_qualified":False}
    assert floor==expected,(floor,expected)
    assert response["qualification"]["gpu_execution_tested"] is False
    return floor
ids=sorted(os.sched_getaffinity(0));assert ids
r={"schema":1,"kind":"actual-native-linux-runtime-floor-independent","binary_sha256":digest,"target_arch":arch,"normal":check(ids,[]),"restricted":check([ids[0]],["taskset","-c",str(ids[0])]),"independent_kernel_feature_intersection_exact":True,"package_provenance_asserted":False,"physical_older_cpu_qualified":False,"cross_os_qualified":False,"gpu_execution_qualified":False}
with out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
print(json.dumps(r,sort_keys=True))
