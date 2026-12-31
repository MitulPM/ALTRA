#!/usr/bin/env python3
"""Actual independent local package/install/run plus refusal cases."""
import argparse, hashlib, io, json, os, subprocess, sys, tempfile, zipfile, stat
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
MODEL_SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run(binary,model):
    assert sha(model)==MODEL_SHA
    with tempfile.TemporaryDirectory(prefix='altra-installer-proof-') as tmp:
        root=Path(tmp).resolve(); out=root/'package'; inst=root/'installed'
        subprocess.run([sys.executable,str(ROOT/'scripts/package-portable.py'),str(binary),str(out)],check=True,timeout=60)
        archive=next(out.glob('*.zip')); digest=sha(archive)
        def invoke(src,dest,h=digest,download=False):
            return subprocess.run([sys.executable,str(ROOT/'scripts/install-portable.py'),str(src),'--sha256',h,'--destination',str(dest)]+(['--download'] if download else []),capture_output=True,text=True,timeout=60)
        p=invoke(archive,inst); assert p.returncode==0,p.stderr
        receipt=json.loads(p.stdout); exe=inst/receipt['executable']; assert sha(exe)==sha(binary) and receipt['archive_sha256']==digest and not receipt['network_used'] and receipt['signed'] is False
        assert json.loads((inst/'INSTALL-RECEIPT.json').read_text())==receipt
        env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','ALTRA_HTTP_TOKEN')}
        version=subprocess.check_output([str(exe),'version'],env=env,timeout=15,text=True).strip()
        assert version=='ALTRA 0.0.1 (development build)'
        ids=list(map(int,subprocess.check_output([str(exe),'run-ids',str(model),'8','1','9038','2501'],env=env,timeout=120,text=True).split()))
        assert ids==[263,931,29892,727,471,263,2217,7826]
        before={str(p.relative_to(inst)):sha(p) for p in inst.rglob('*') if p.is_file()}
        cases=[]
        def refuse(label,source=archive,dest=None,h=digest,download=False):
            d=dest or root/label; r=invoke(source,d,h,download);assert r.returncode==2,(label,r.stdout,r.stderr)
            if dest is None:assert not d.exists(),label
            cases.append(label)
        refuse('wrong-sha',h='0'*64);refuse('bad-digest',h='x');refuse('existing',dest=inst)
        refuse('missing-source',source=root/'missing.zip');refuse('wrong-URL',source='https://example.com/not-altra.zip',download=True)
        refuse('plain-http',source='http://github.com/MitulPM/ALTRA/releases/download/v0/a.zip',download=True)
        refuse('URL-with-token',source='https://name:pass@github.com/MitulPM/ALTRA/releases/download/v0/a.zip',download=True)
        refuse('offline-url',source='https://github.com/MitulPM/ALTRA/releases/download/v0/a.zip')
        altered=root/'changed.zip';altered.write_bytes(archive.read_bytes()+b'altered');refuse('tampered-archive',source=altered)
        with zipfile.ZipFile(archive) as original:
            entries=[(i,original.read(i)) for i in original.infolist()]
        # Outer digest intentionally recomputed to exercise validation beyond hash check.
        for label,variant in [('wrong-inner-hash','payload'),('path-traversal','path'),('symlink-member','link'),('duplicate-member','duplicate')]:
            fresh=root/(label+'.zip')
            with zipfile.ZipFile(fresh,'w',compression=zipfile.ZIP_DEFLATED) as z:
                for idx,(i,b) in enumerate(entries):
                    meta=zipfile.ZipInfo(i.filename);meta.external_attr=i.external_attr;meta.create_system=3
                    if idx==0 and variant=='payload':b+=b'changed'
                    if idx==0 and variant=='path':meta.filename='../escape'
                    if idx==0 and variant=='link':meta.external_attr=(stat.S_IFLNK|0o777)<<16
                    if idx==0 and variant=='duplicate':meta.filename=entries[1][0].filename
                    z.writestr(meta,b)
            refuse(label,source=fresh,h=sha(fresh))
        if os.name!='nt':
            alias=root/'alias.zip';alias.symlink_to(archive);refuse('symlink-source',source=alias)
            parent=root/'parent';parent.symlink_to(inst,target_is_directory=True);refuse('symlink-destination',dest=parent/'invalid')
        assert {str(p.relative_to(inst)):sha(p) for p in inst.rglob('*') if p.is_file()}==before
        assert sha(model)==MODEL_SHA and sha(archive)==digest and not (root/'escape').exists()
        return {'schema':1,'binary_sha256':sha(binary),'model_sha256':MODEL_SHA,'archive_sha256':digest,'target':receipt['target'],'actual_ids':ids,'refusals':cases,'network_used':False,'model_archive_unchanged':True,'unsigned_unpublished':True}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('model',type=Path);a=p.parse_args();print(json.dumps(run(a.binary.resolve(),a.model.resolve()),sort_keys=True))
