#!/usr/bin/env python3
"""Measure full-context feasibility without admitting a public full encoder mode.

Use --blood, --model, --config and --output for a fresh offline probe build.
BLOOD_CC can name an existing Clang 16+ compiler. This builds only a disposable
probe with a relaxed position bound and an explicit feasibility scope label.
The repository's runtime source remains unchanged. No weights are copied into
the disposable source tree. --recorded and --probe recheck existing actual probe
outputs instead of repeating native execution. Every reference value is still
independently recomputed. Exit 1 means the unchanged numerical gate is held.
"""
import argparse
import hashlib
import importlib.util
import json
import mmap
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import numpy as np

MODEL_SHA='7ebd0e69e78190ffe1438491fa05cc1f5c1aa3a4c4db3bc1723adbb551ea2395'
CONFIG_SHA='ffdccec4f3211f4c63310f2b7098f309fe70f3952cedc5e4d11e43f5b2379b98'
SOURCE_SHA='9fb55d82af810f7285019cc4050d6eb769a3129e0fac2715d96fe49063f55fe2'
REFERENCE_SHA='7750aa31040cc7ea06726ef4981b326004a034a23c2cec410770422532962e01'
BOUND=.001

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run_probe(probe,model,config,feature,hidden):
    args=[probe,'whisper-encoder',model,MODEL_SHA,config,feature,sha(feature),'1500',hidden]
    start=time.monotonic();p=subprocess.Popen(list(map(str,args)),stdout=subprocess.PIPE,stderr=subprocess.PIPE);peak=0
    while p.poll() is None:
        try:
            status=Path(f'/proc/{p.pid}/status').read_text()
            peak=max(peak,int(next(l.split()[1] for l in status.splitlines() if l.startswith('VmHWM:')))*1024)
        except (FileNotFoundError,StopIteration):pass
        if time.monotonic()-start>180:
            p.kill();p.communicate();raise RuntimeError('full native probe exceeded 180 seconds')
        time.sleep(.1)
    out,err=p.communicate();assert p.returncode==0,(p.returncode,err[-1000:])
    return dict(native_seconds=time.monotonic()-start,observed_peak_rss_bytes=peak,native_receipt=json.loads(out))

def qualify(a,probe):
    spec=importlib.util.spec_from_file_location('independent_prefix',Path(__file__).with_name('qualify_whisper_encoder.py'))
    ref=importlib.util.module_from_spec(spec);spec.loader.exec_module(ref)
    vectors={};receipt=dict(schema=1,qualified=False,status='running',tolerance=BOUND,
        model_sha256=MODEL_SHA,config_sha256=CONFIG_SHA,probe_sha256=sha(probe),numpy=np.__version__,
        native_full_mode_shipped=False,decoder_qualified=False,asr_qualified=False,cases=[],
        timing_source='existing actual native runs' if a.recorded else 'fresh actual native runs')
    result_path=a.output/'receipt.json'
    def save():result_path.write_text(json.dumps(receipt,indent=2)+'\n')
    save()
    with a.model.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        oracle=ref.Oracle(m)
        cases=[('noise',np.random.default_rng(790).uniform(-1.5,1.5,(80,3000)).astype('<f4')),
               ('silence',np.full((80,3000),-1.5,'<f4'))]
        for label,features in cases:
            feature=a.output/(label+'.features.f32le');hidden=a.output/(label+'.native.f32le');features.tofile(feature)
            if a.recorded:
                record_name='feasibility.json' if label=='noise' else 'baseline-silence-feasibility.json'
                stem='noise' if label=='noise' else 'baseline-silence'
                recorded=json.loads((a.recorded/record_name).read_text())
                assert recorded['native_binary_sha256']==sha(probe)
                shutil.copyfile(a.recorded/(stem+'.hidden.f32le'),hidden)
                measured=dict(native_seconds=recorded['native_seconds'],observed_peak_rss_bytes=recorded['observed_peak_rss_bytes'],
                              native_receipt=recorded['receipt'])
            else:measured=run_probe(probe,a.model,a.config,feature,hidden)
            native=measured.pop('native_receipt')
            assert native['model_sha256']==MODEL_SHA and native['config_sha256']==CONFIG_SHA
            assert native['input_sha256']==sha(feature) and native['output_sha256']==sha(hidden)
            assert native['shape']==[1500,384] and native['encoder_roles']==67
            # Probe stdout labels are recorded evidence. Only this numerical gate admits a result.
            actual=np.fromfile(hidden,'<f4').reshape(1500,384)
            start=time.monotonic();expected=oracle.encode(features,1500);reference_seconds=time.monotonic()-start
            expected.astype('<f4').tofile(a.output/(label+'.reference.f32le'))
            finite=bool(np.isfinite(actual).all());error=float(np.max(abs(actual-expected)))
            vectors[label+'_native']=actual;vectors[label+'_reference']=expected
            receipt['cases'].append(dict(label=label,**measured,reference_seconds=reference_seconds,
                max_abs_error=error,passed=finite and error<=BOUND,input_sha256=sha(feature),output_sha256=sha(hidden),
                native_scope_label=native['scope'],native_scope_label_is_qualification=False))
            save();print(label,measured['native_seconds'],error,flush=True)
        assert len(oracle.used)==67
    assert sha(a.model)==MODEL_SHA and sha(a.config)==CONFIG_SHA
    vector_path=a.output/'vectors.npz';np.savez_compressed(vector_path,**vectors)
    passed=all(c['passed'] for c in receipt['cases'])
    receipt.update(qualified=passed,status='numerical-gate-passed' if passed else 'numerical-gate-held',
                   source_unchanged=True,full_vectors_sha256=sha(vector_path),encoder_roles_exercised=67,
                   supported_native_scope='verified encoder prefix positions 1..32',
                   supported_full_reference='offline independent NumPy encoder, all 1500 positions',
                   next_step='Validate stagewise F32 reduction semantics against a pinned official implementation before native full admission.')
    save();return 0 if passed else 1

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['model','config','output']:p.add_argument('--'+name,type=Path,required=True)
    for name in ['blood','recorded','probe']:p.add_argument('--'+name,type=Path)
    a=p.parse_args();assert __debug__
    for name in ['model','config','output','blood','recorded','probe']:
        if getattr(a,name) is not None:setattr(a,name,getattr(a,name).resolve())
    root=Path(__file__).resolve().parents[1]
    assert sha(root/'src/whisper_encoder.blood')==SOURCE_SHA
    assert sha(root/'tests/qualify_whisper_encoder.py')==REFERENCE_SHA
    assert a.model.stat().st_size==151061672 and sha(a.model)==MODEL_SHA and sha(a.config)==CONFIG_SHA
    assert not a.output.exists();a.output.mkdir(parents=True)
    if a.recorded:
        assert a.probe is not None;return qualify(a,a.probe)
    assert a.blood is not None and a.probe is None
    version=subprocess.check_output([a.blood,'--version'],text=True);assert version.startswith('blood 0.0.28 '),version
    with tempfile.TemporaryDirectory(prefix='altra-whisper-full-feasibility-') as tmp:
        stage=Path(tmp)/'source'
        stage.mkdir()
        names=set(subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0'))-{''}
        names.update(['src/whisper_encoder.blood','tests/qualify_whisper_encoder.py'])
        for name in names:
            original=root/name
            assert original.resolve() not in [a.model,a.config] and not original.is_symlink()
            destination=stage/name;destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(original,destination)
        source=stage/'src/whisper_encoder.blood';text=source.read_text()
        guard='if n==0||n>32{return 2}'
        assert text.count(guard)==1
        text=text.replace(guard,'if n!=1500{return 2}')
        text=text.replace('whisper-tiny-encoder-prefix-attention','whisper-tiny-full-encoder-feasibility-only')
        source.write_text(text)
        probe=Path(tmp)/'probe'
        with (a.output/'build.log').open('w') as log:
            subprocess.run([a.blood,'build','-o',probe],cwd=stage,stdout=log,stderr=subprocess.STDOUT,check=True)
        return qualify(a,probe)

if __name__=='__main__':raise SystemExit(main())
