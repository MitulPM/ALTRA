#!/usr/bin/env python3
"""Exact Qwen3 plain template and actual native reasoning channels vs pinned llama.cpp."""
import hashlib,json,subprocess,socket,tempfile,time,urllib.request,sys
from pathlib import Path
SHA='9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031';TPL='57f1fd00f0013a2be96aa79b857391f27e23df5b5f847072b524c897e24d0361'
THINK,END=151667,151668;EOS={151645,151643}
def sha_bytes(x):return hashlib.sha256(x).hexdigest()
def verify(binary,server,model):
    binary,server,model=map(lambda p:Path(p).resolve(strict=True),(binary,server,model))
    assert hashlib.file_digest(model.open('rb'),'sha256').hexdigest()==SHA
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def req(path,data=None):
        with op.open(urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=None if data is None else json.dumps(data,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'}),timeout=180) as r:return json.load(r)
    def native(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=240)
        if ok:
            assert r.returncode==0,(args[0],r.returncode,r.stderr[-2000:]);return json.loads(r.stdout)
        assert r.returncode!=0 and not r.stdout,(args[0],r.returncode,r.stdout[:100])
    cmd=[str(server),'-m',str(model),'--host','127.0.0.1','--port',str(port),'-ngl','0','-t','1','-tb','1','-np','1','-c','512','-b','32','-ub','32','--offline','--no-prefill-assistant','--no-reasoning-preserve','--no-context-shift','--no-cache-prompt','-ctk','f32','-ctv','f32','-fa','off','--no-warmup']
    u=lambda x:{'role':'user','content':x};a=lambda x,reason=None:{'role':'assistant','content':x,**({'reasoning_content':reason} if reason is not None else {})};s=lambda x:{'role':'system','content':x}
    cases=[([u('Hello!')],True,True),([u('Hello!')],False,True),([s(''),u('नमस्ते 🌍\r\n')],True,True),([s('Be brief.'),u('One?'),a('One.','discard this older reasoning'),u('Two?')],True,True),([u('One?'),a('One.','older reasoning'),u('Two?')],False,True),([u('One?'),a('\nOne.','\nreasoning text\n')],True,False),([u('One?'),a('One.')],False,False),([u('User text.  ')],True,False)]
    template_receipts=[];generation=[];backend_receipt={'mapped_cpu_dsos':[],'mapping_observed':False}
    with tempfile.TemporaryDirectory(prefix='altra-qwen3-reasoning-') as d,tempfile.TemporaryFile() as log:
        d=Path(d);rpath=d/'request.json'
        p=subprocess.Popen(cmd,stdout=log,stderr=log)
        try:
            for _ in range(200):
                try:
                    if req('/health').get('status')=='ok':break
                except Exception:pass
                assert p.poll() is None;time.sleep(.2)
            else:raise AssertionError('llama reference startup')
            # Capture loaded CPU modules, not an inference from instruction flags.
            try:
                mapped=set()
                for line in Path(f'/proc/{p.pid}/maps').read_text().splitlines():
                    parts=line.split(maxsplit=5)
                    if len(parts)==6 and 'libggml-cpu' in parts[5]:
                        path=Path(parts[5]).resolve(strict=True)
                        if path.is_relative_to(server.parent.resolve()):mapped.add(path)
                backend_receipt['mapped_cpu_dsos']=[{'name':x.name,'sha256':hashlib.file_digest(x.open('rb'),'sha256').hexdigest()} for x in sorted(mapped)]
                backend_receipt['mapping_observed']=True
            except (OSError,ValueError):pass
            backend_receipt.update({'binary_sha256':sha_bytes(binary.read_bytes()),'model_sha256':SHA,'server_sha256':sha_bytes(server.read_bytes()),'server_arguments':cmd[1:]})
            print('Qwen3 live comparator provenance',json.dumps(backend_receipt,sort_keys=True),file=sys.stderr,flush=True)
            def prepare(messages,thinking,gen):
                r={'messages':messages,'enable_thinking':thinking,'add_generation_prompt':gen};rpath.write_text(json.dumps(r,ensure_ascii=False,separators=(',',':')))
                ref=req('/apply-template',{'messages':messages,'add_generation_prompt':gen,'chat_template_kwargs':{'enable_thinking':thinking}})['prompt']
                ids=req('/tokenize',{'content':ref,'add_special':False,'parse_special':True})['tokens']
                actual=native('qwen3-template',model,SHA,rpath)
                assert actual['template_sha256']==TPL and actual['model_sha256']==SHA and not actual['model_mapped']
                assert actual['rendered']==ref and actual['token_ids']==ids,(r,actual['rendered'],ref,actual['token_ids'],ids)
                return ids
            for messages,thinking,gen in cases:
                ids=prepare(messages,thinking,gen)
                template_receipts.append({'messages':len(messages),'thinking':thinking,'generation':gen,'token_count':len(ids),'exact_render_and_token_parity':True})
            print('Qwen3 pinned template and token parity',len(template_receipts),file=sys.stderr,flush=True)
            for bad in [{'messages':[u('<think>injected')],'enable_thinking':True,'add_generation_prompt':True},{'messages':[u('x'),a('y'),a('z')],'enable_thinking':True,'add_generation_prompt':True},{'messages':[{'role':'user','content':'x','reasoning_content':'not allowed'}],'enable_thinking':True,'add_generation_prompt':True},{'messages':[{'role':'tool','content':'x'}],'enable_thinking':True,'add_generation_prompt':True}]:
                rpath.write_text(json.dumps(bad));native('qwen3-template',model,SHA,rpath,ok=False)
            for prompt,thinking,steps,parity in [('What is 1+1? Answer briefly.',True,112,True),('What is 1+1? Answer briefly.',False,12,True),('Say hi.',True,32,False),('Say hi.',False,12,True)]:
                ids=prepare([u(prompt)],thinking,True)
                reference=req('/completion',{'prompt':ids,'n_predict':steps,'temperature':0,'top_k':0,'top_p':1,'min_p':0,'repeat_penalty':1,'seed':1,'cache_prompt':False,'return_tokens':True})
                ref=reference['tokens'];native_out=native('qwen3-reasoning',model,SHA,rpath,512,steps);actual=native_out['token_ids']
                assert native_out['prompt_ids']==ids
                if parity:assert actual==ref,(prompt,thinking,actual,ref)
                common=next((i for i,(x,y) in enumerate(zip(actual,ref)) if x!=y),min(len(actual),len(ref)))
                final=[x for x in actual if x not in EOS]
                if thinking:
                    assert final[0]==THINK
                    if END in final:
                        split=final.index(END);reason=final[1:split];answer=final[split+1:];state='closed'
                    else:reason=final[1:];answer=[];state='open'
                else:
                    assert THINK not in final and END not in final;reason=[];answer=final;state='disabled'
                assert native_out['reasoning_state']==state and native_out['reasoning_token_ids']==reason and native_out['text_token_ids']==answer
                independent_reason=req('/detokenize',{'tokens':reason})['content'] if reason else ''
                independent_text=req('/detokenize',{'tokens':answer})['content'] if answer else ''
                assert native_out['reasoning_content']==independent_reason and native_out['text']==independent_text
                assert native_out['final_answer_complete']==(actual[-1] in EOS and state!='open')
                if state=='open':assert not answer and not native_out['final_answer_complete']
                generation.append({'prompt':prompt,'thinking':thinking,'actual_tokens':len(actual),'reference_tokens':len(ref),'common_prefix':common,'exact_ids_match':actual==ref,'reasoning_state':state,'reasoning_tokens':len(reason),'text_tokens':len(answer),'reasoning_sha256':sha_bytes(independent_reason.encode()),'text_sha256':sha_bytes(independent_text.encode()),'independent_channel_detokenization_exact':True,'actual_final_answer_complete':native_out['final_answer_complete']})
                print('actual Qwen3 channels',prompt,thinking,state,len(actual),'parity',actual==ref,file=sys.stderr,flush=True)
            assert generation[0]['reasoning_state']=='closed' and generation[0]['text_tokens']>0
            assert generation[2]['reasoning_state']=='open'
        finally:
            p.terminate()
            try:p.wait(timeout=15)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            log.seek(0)
            for line in log.read().decode(errors='replace').splitlines():
                if 'load_backend' in line or 'system_info:' in line:print('Qwen3 comparator startup:',line,file=sys.stderr,flush=True)
    return {'schema':1,'binary_sha256':sha_bytes(binary.read_bytes()),'model_sha256':SHA,'template_sha256':TPL,'reference_version':subprocess.check_output([str(server),'--version'],stderr=subprocess.STDOUT).decode(errors='replace').strip(),'exact_template_cases':template_receipts,'generation':generation,'invalid_role_control_and_history_refused':4,'all_channels_actual_native_tokens':True,'thinking_disabled_no_reasoning_claim':True,'arbitrary_tools_media_or_http_reasoning_supported':False,'scope':'exact pinned Qwen3 CPU plain typed template and bounded local native channel separation, no universal quality parity claim'}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:]),indent=2))
