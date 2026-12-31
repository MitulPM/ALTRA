#!/usr/bin/env python3
"""Independent machine registry/probe contract; real local models optional.

Do not infer runtime support from catalog, architecture or row-codec metadata.
All queried dimensions must match an evidence record exactly; negatives may
remain unqualified, not automatically classified as implementation absent.
"""
import argparse, hashlib, json, subprocess
from pathlib import Path

TINY='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
QWEN='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('--tiny',type=Path);p.add_argument('--qwen',type=Path);a=p.parse_args();b=a.binary.resolve()
    root=Path(__file__).resolve().parents[1]
    def cli(*args):
        r=subprocess.run([b,*map(str,args)],capture_output=True,timeout=120);assert r.returncode==0,(args,r.returncode,r.stderr[-1500:]);return json.loads(r.stdout)
    m=cli('support-matrix');assert m['schema']==1 and m['registry_version']==2 and m['runtime_availability_checked'] is False
    assert cli('capabilities')['support_matrix']==m
    d=m['domains']
    for k,v in (('architecture_registry','architecture-registry'),('official_catalog','catalog-official'),('scalar_row_codecs','quant-formats'),('format_policy','format-policy'),('feature_flags','feature-flags')):
        assert d[k]==cli(v),k
    assert d['device_observations'] is None and d['device_enumeration_is_not_support']
    assert not d['scalar_row_codecs']['gpu_supported'] and not d['scalar_row_codecs']['whole_model_support']
    assert d['backend_contracts']['opencl']['status']=='hardware-access-blocked' and d['backend_contracts']['opencl']['driver_version'] is None
    assert not d['backend_contracts']['opencl']['plugin_abi_available']
    assert {x['weight_dtype'] for x in d['backend_contracts']['opencl']['operators']}=={'F32','Q8_0','Q4_K'}
    catalog={x['id']:x for x in d['official_catalog']['models']};records={x['id']:x for x in m['records']}
    assert len(records)==len(m['records']) and set(catalog)<= {r['model'] for r in records.values()}
    def query(args):
        result=cli('support-matrix','--probe',*args)
        assert result['schema']==1 and result['registry_version']==2 and result['execution_authorized'] is False and result['runtime_availability_checked'] is False
        assert result['requested']['configured_context']==int(args[-1]);return result
    probes=0
    for r in records.values():
        if r['model']:
            rec=catalog[r['model']];assert r['artifact_sha256']==rec['sha256'] and r['quant']==rec['quant']
            assert any(x['architecture']==r['architecture'] for x in d['architecture_registry']['entries'])
        if r['evidence'].startswith(('docs/','src/')):assert (root/r['evidence']).is_file(),r['evidence']
        else:assert r['evidence'].startswith('https://github.com/MitulPM/ALTRA/actions/runs/')
        for target in r['target_selectors']:
            for backend in r['backend_selectors']:
                for selector in r['operation_selectors']:
                    args=[r['model'] or '-',r['artifact_sha256'] or '-',r['architecture'],r['quant'] or '-',target,backend,selector['operation'],selector['api'],r['mode'],str(r['configured_context_limit'])]
                    q=query(args);matching={x['record_id']:x for x in q['matching_records']}
                    assert r['id'] in matching and matching[r['id']]['status']==r['status'] and matching[r['id']]['evidence']==r['evidence'],(r['id'],q)
                    assert q['status']==r['status']
                    probes+=1
    base=['stories15m-q8',TINY,'llama','Q8_0','linux-x64','cpu','raw-generation','cli','scalar-reference','128']
    negatives={0:'smollm135m-q8',1:'0'*64,2:'qwen2',3:'Q4_K',4:'windows-arm64',5:'unknown-device',6:'vision',7:'anthropic-messages',8:'compat',9:'129'}
    for i,v in negatives.items():
        args=base.copy();args[i]=v;q=query(args)
        assert q['status']=='unqualified' and q['matching_records']==[],(i,q)
    for backend in d['backend_contracts']['unsupported_gpu_backends']:
        args=base.copy();args[5]=backend;q=query(args)
        assert q['status']=='unsupported' and q['matching_records']==[]
    malformed=subprocess.run([b,'support-matrix','--probe','x'],capture_output=True,timeout=10)
    assert malformed.returncode==2 and not malformed.stdout
    # Hosted Windows/macOS receipts must be actual portable archive + exact
    # model token witnesses, not merely compile-only records.
    hosted=[]
    for target in ('windows-x64','macos-arm64'):
        row=records['tiny-'+target]
        receipt=json.loads((root/f'docs/evidence/sprint-18-portable-{target}.json').read_text())
        assert receipt['target']==target and receipt['passed'] and receipt['model_sha256']==TINY
        assert len(receipt['binary_sha256'])==64 and receipt['quality_tokens']==[263,931,29892,727,471,263,2217,7826]
        assert row['status']=='verified-real-installed' and row['evidence'].endswith(str(receipt['workflow_run']))
        hosted.append({'target':target,'historical_binary_sha256':receipt['binary_sha256'],'workflow_run':receipt['workflow_run']})
    abi=json.loads((root/'docs/evidence/sprint-30-hosted-windows-abi.json').read_text())
    assert abi['windows_x64_shared']=='passed' and abi['windows_static']=='unqualified' and abi['macos_arm64_shared_static']=='passed'
    assert records['windows-abi-exports']['status']=='verified-real-source-build' and records['windows-abi-static']['status']=='experimental-partial'
    # Independent actual artifact header + admitted CLI proof, not fabricated
    # execution of any unknown cross-product.
    actual=[]
    for name,path,sha,arch,args in [('tiny',a.tiny,TINY,'llama',['--mode','scalar']),('qwen',a.qwen,QWEN,'qwen2',['--mode','q8zen4'])]:
        if not path:continue
        assert digest(path)==sha
        inspected=cli('inspect-gguf',path,'--hash')
        assert inspected['architecture']==arch and inspected['actual_availability']['file_sha256']==sha and inspected['generation_admitted'] is False
        ids=['1'] if name=='tiny' else ['9707']
        r=subprocess.run([b,'generate','--model',str(path),'--sha256',sha,'--max-tokens','1','--context','128',*args,'--ids',*ids],capture_output=True,timeout=120)
        assert r.returncode==0,(name,r.returncode,r.stderr[-1500:]);token=int(r.stdout.strip())
        assert token==(9038 if name=='tiny' else 271),(name,token)
        assert digest(path)==sha
        actual.append({'model':name,'sha256':sha,'architecture':arch,'token':token})
    doctor=cli('doctor','--json');gpu=doctor['opencl']
    assert gpu['execution_tested'] is False
    if gpu['status']!='driver-reports-gpu':assert gpu['first_device'] is None
    print(json.dumps({'status':'passed','binary_sha256':digest(b),'registry_version':2,'records':len(records),'exact_probes':probes,'unknown_single_dimension_refusals':len(negatives),'unsupported_backend_refusals':len(d['backend_contracts']['unsupported_gpu_backends']),'source_registry_contracts_exact':5,'hosted_os_receipts':hosted,'actual_native_model_checks':actual,'observed_opencl_status':gpu['status'],'gpu_execution_qualified':False,'external_backend_plugin_abi_qualified':False}))

if __name__=='__main__':main()
