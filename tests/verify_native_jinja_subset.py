#!/usr/bin/env python3
"""Actual pinned GGUF template bytes and named variants vs independent Jinja sandbox."""
import hashlib,importlib.metadata,json,os,subprocess,sys,tempfile
from pathlib import Path
from jinja2.sandbox import SandboxedEnvironment
from verify_token_api import read_metadata
QSHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e';SSHA='a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220';TSHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(x):return hashlib.sha256(x).hexdigest()
def flatten(msgs):return [x for m in msgs for x in m]
def oracle(env,tpl,msgs,gen):return env.from_string(tpl).render(messages=[{'role':r,'content':c} for r,c in msgs],tools=[],add_generation_prompt=gen).encode()
def verify(binary,qwen,smol,tiny):
    binary,qwen,smol,tiny=map(lambda p:Path(p).resolve(strict=True),(binary,qwen,smol,tiny));env=SandboxedEnvironment(autoescape=False,keep_trailing_newline=False,trim_blocks=False,lstrip_blocks=False)
    def cli(*a,ok=True):
        r=subprocess.run([str(binary),*map(str,a)],capture_output=True,timeout=120);assert (r.returncode==0)==ok,(a[0],r.returncode,r.stderr[-800:],r.stdout[-800:]);assert ok or not r.stdout;return r.stdout
    cases=[([('user','Hi')],True),([('system',''),('user','Hello')],True),([('system','Keep concise.'),('user','Question\r\n  12\t'),('assistant','Answer'),('user','Next')],True),([('user',''),('assistant','Hi')],False),([('user','世界 🌍'),('assistant','नमस्ते'),('user','مرحبا')],True),([('user','literal {{ 1+1 }} and {% if true %}')],True),([('system','A\nB\n'),('user','a\u00a0b\u202fc'),('assistant','a\x01b'),('user','12³')],True),([('user','Question'),('assistant','Answer')],False)]
    proof=[]
    for kind,model,sha,tsha in [('qwen',qwen,QSHA,'d5495a1e5db0611132a97e46a65dbb64a642a499421228b9c8b93229097fa9a4'),('smol',smol,SSHA,'153280e3ff55d19da1398bdb3914ee2a51b80429bfaedde11d7d216c39db80f3')]:
        assert hashlib.file_digest(model.open('rb'),'sha256').hexdigest()==sha
        md,rev,_=read_metadata(model);tpl=md['tokenizer.chat_template'];assert digest(tpl.encode())==tsha
        results=[]
        for msgs,gen in cases:
            expected=oracle(env,tpl,msgs,gen);mode='generate' if gen else 'complete';native=cli(kind+'-chat-render',model,mode,*flatten(msgs));assert native==expected,(kind,msgs,gen,native,expected)
            ids=list(map(int,cli(kind+'-chat-tokenize',model,mode,*flatten(msgs)).split()));actual=cli(kind+'-detokenize',model,'include',*ids);assert actual==expected,(kind,actual,expected)
            results.append({'messages':len(msgs),'generation':gen,'render_sha256':digest(native),'token_count':len(ids),'exact_render_and_decoded_ids':True})
        assert cli('template-render',model,sha,'metadata','-','-','generate','user','Hi')==oracle(env,tpl,[('user','Hi')],True)
        cli(kind+'-chat-render',model,'generate','user','<|im_start|>',ok=False)
        cli(kind+'-chat-render',model,'generate','tool','result',ok=False)
        proof.append({'model':kind,'model_sha256':sha,'metadata_template_sha256':tsha,'actual_ordinary_cases':results,'explicit_metadata_selector_exact':True})
    with tempfile.TemporaryDirectory(prefix='altra-jinja-variants-') as d:
        d=Path(d);manifest=d/'variants.json';msgs=[('system',''),('user','Hi {{ cycler.__init__ }} 世界'),('assistant','yes'),('user','Next')]
        variants={'compact':"start \r\n {%- for message in messages %}{% if loop.first %}{{'[' + message.role + ']'}}{% else %}{{'|' + message['role']}}{% endif %}{{':' + message.content}}{% endfor %}{% if add_generation_prompt %} READY{% endif %}\n",
                  'role-filter':"{% for message in messages -%}\n  {% if message.role == 'user' and not loop.first %}{{message['content'] + '\\n'}}{% elif message.role == 'assistant' %}{{'A=' + message.content}}{% else %}{{'S'}}{% endif %}\n{%- endfor %}{# ignored #}"}
        def write(v):manifest.write_text(json.dumps({'schema':1,'variants':v},ensure_ascii=False));return digest(manifest.read_bytes())
        msha=write(variants);rendered=[]
        for name,tpl in variants.items():
            for gen in [True,False]:
                native=cli('template-render',smol,SSHA,name,manifest,msha,'generate' if gen else 'complete',*flatten(msgs));expected=oracle(env,tpl,msgs,gen);assert native==expected,(name,gen,native,expected);rendered.append({'variant':name,'generation':gen,'sha256':digest(native),'exact':True})
        cli('template-render',smol,SSHA,'missing',manifest,msha,'generate',*flatten(msgs),ok=False)
        cli('template-render',smol,SSHA,'compact',manifest,'0'*64,'generate',*flatten(msgs),ok=False)
        cli('template-render',smol,SSHA,'metadata',manifest,msha,'generate',*flatten(msgs),ok=False)
        cli('template-render',smol,SSHA,'compact',manifest,msha,'generate','user','<|im_start|>',ok=False)
        link=d/'link.json';link.symlink_to(manifest);cli('template-render',smol,SSHA,'compact',link,msha,'generate',*flatten(msgs),ok=False)
        hostile=["{% include '/etc/passwd' %}","{% import 'external' as x %}","{{ cycler.__init__.__globals__.os.popen('echo bad').read() }}","{{ message.__class__ }}","{{ 'a' | upper }}","{% if false %}{% set x=123 %}{% endif %}","{% for message in messages %}"+'A'*8000+"{% endfor %}"]
        for tpl in hostile:
            badsha=write({'bad':tpl});cli('template-render',smol,SSHA,'bad',manifest,badsha,'generate',*flatten(msgs),ok=False)
        manifest.write_text('{"schema":1,"variants":{"v":"a","v":"b"}}');cli('template-render',smol,SSHA,'v',manifest,digest(manifest.read_bytes()),'generate','user','Hi',ok=False)
        cli('template-render',tiny,TSHA,'metadata','-','-','generate','user','Hi',ok=False)
    return {'schema':1,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'oracle':{'jinja2':importlib.metadata.version('Jinja2'),'markupsafe':importlib.metadata.version('MarkupSafe'),'environment':'SandboxedEnvironment, default newline behavior, tools=[]'},'actual_metadata_profiles':proof,'actual_named_variant_render_cases':rendered,'native_hostile_refusals':len(hostile),'other_identity_duplicate_symlink_control_refusals':6,'ordinary_role_control_refusals':4,'tiny_no_admitted_template_refused':True,'arbitrary_jinja_or_tool_execution_claimed':False,'override_generation_supported':False,'source_contract_model_weights_mapped_by_template_command':False}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:]),indent=2))
