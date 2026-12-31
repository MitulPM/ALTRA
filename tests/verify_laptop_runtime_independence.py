#!/usr/bin/env python3
"""Actual offline laptop archive: no mandatory distributed or accelerator runtime."""
import argparse, hashlib, json, os, pathlib, platform, re, subprocess, tarfile, tempfile

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=pathlib.Path,required=True);p.add_argument('--tiny',type=pathlib.Path,required=True);x=p.parse_args();b=x.binary.resolve();m=x.tiny.resolve()
    assert platform.system()=='Linux' and digest(m)=='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
    package=pathlib.Path(__file__).resolve().parents[1]/'scripts/package-linux.sh'
    with tempfile.TemporaryDirectory(prefix='altra-independent-runtime-') as d:
        d=pathlib.Path(d);out=d/'package';subprocess.run(['/bin/bash',str(package),str(b),str(out)],check=True,capture_output=True,timeout=90)
        archive,=out.glob('*.tar.gz');installed=d/'installed';installed.mkdir();
        with tarfile.open(archive,'r:gz') as tf:
            members=tf.getmembers();assert all((v.isfile() or v.isdir()) and not pathlib.Path(v.name).is_absolute() and '..' not in pathlib.Path(v.name).parts for v in members)
            assert not any(re.search(r'\.(gguf|safetensors|so|dll|dylib|whl|py|js)$',v.name,re.I) for v in members)
            tf.extractall(installed,filter='data')
        exe,=installed.glob('*/bin/altra');assert digest(exe)==digest(b)
        subprocess.run(['/usr/bin/sha256sum','--check','SHA256SUMS'],cwd=exe.parent.parent,check=True,capture_output=True,timeout=20)
        elf=subprocess.check_output(['/usr/bin/readelf','-d',exe],text=True,timeout=20)
        deps=sorted(set(re.findall(r'Shared library: \[([^\]]+)\]',elf)))
        assert deps and set(deps)<= {'libc.so.6','libm.so.6','libpthread.so.0','libdl.so.2','librt.so.1','libgcc_s.so.1'},deps
        imports=subprocess.check_output(['/usr/bin/readelf','--dyn-syms','--wide',exe],text=True,timeout=20)
        assert not re.search(r'\b(?:MPI_|nccl|NCCL_|rccl|RCCL_|ucp_|rdma_|ibv_)[A-Za-z0-9_]*',imports), 'unexpected distributed import'
        home=d/'home';home.mkdir(mode=0o700);empty=d/'empty-path';empty.mkdir(mode=0o700)
        env={'HOME':str(home),'PATH':str(empty),'LC_ALL':'C'}
        result=subprocess.run([str(exe),'generate','--model',str(m),'--sha256',digest(m),'--max-tokens','8','--ids','1','9038','2501'],env=env,cwd=home,capture_output=True,check=True,timeout=90)
        ids=[int(v) for v in result.stdout.splitlines()];assert ids==[263,931,29892,727,471,263,2217,7826]
        assert list(home.iterdir())==[], 'ordinary generation unexpectedly persisted files'
        print(json.dumps({'schema':1,'status':'pass','arch':platform.machine(),'installed_binary_sha256':digest(exe),'archive_sha256':digest(archive),'model_sha256':digest(m),'actual_token_ids':ids,'declared_dynamic_dependencies':deps,'distributed_symbol_imports':False,'empty_executable_path':True,'synthetic_private_clean_home_unchanged':True,'archive_contains_only_native_binary_and_metadata_no_weights_or_distributed_modules':True,'distributed_runtime_execution_qualified':False},sort_keys=True))
if __name__=='__main__':main()
