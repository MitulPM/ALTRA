#!/usr/bin/env python3
"""Deterministic native Jinja grammar/negative corpus, actual pinned model metadata."""
import argparse, hashlib, itertools, json, os, subprocess, tempfile
from pathlib import Path
from jinja2.sandbox import SandboxedEnvironment

SHA="a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def run(b,m):
    assert digest(m)==SHA
    env=SandboxedEnvironment(autoescape=False,keep_trailing_newline=False,trim_blocks=False,lstrip_blocks=False)
    messages=[("system",""),("user","Hi {{ 1+1 }} 世界"),("assistant","A\nB "),("user","inert {% include 'x' %}")]
    flatten=[x for pair in messages for x in pair]
    data=[{"role":r,"content":c} for r,c in messages]
    with tempfile.TemporaryDirectory(prefix="altra-jinja-fuzz-") as tmp:
        d=Path(tmp);sentinel=d/"sentinel.txt";sentinel.write_bytes(b"untouched\n")
        manifest=d/"variants.json"
        def request(tpl,gen=True,success=True):
            manifest.write_text(json.dumps({"schema":1,"variants":{"candidate":tpl}},ensure_ascii=False))
            pin=digest(manifest)
            args=[str(b),"template-render",str(m),SHA,"candidate",str(manifest),pin,"generate" if gen else "complete",*flatten]
            r=subprocess.run(args,capture_output=True,timeout=30)
            assert (r.returncode==0)==success and (success or not r.stdout),(tpl[:100],r.returncode,r.stderr[-200:])
            assert digest(manifest)==pin and sentinel.read_bytes()==b"untouched\n"
            return r.stdout
        good=[]
        # Systematic supported grammar combinations; independent Jinja oracle
        # is never used to execute any hostile template.
        for trim,cond,field,gen in itertools.product((False,True),("loop.first","message.role == 'user'"),("message.content","message['role']"),(False,True)):
            opening="{%- for message in messages %}" if trim else "{% for message in messages %}"
            closing="{%- endfor %}" if trim else "{% endfor %}"
            t="lead\r\n "+opening+"{% if "+cond+" %}{{'甲:' + "+field+"}}{% else %}{{'|' + message.role}}{% endif %} "+closing+"{% if add_generation_prompt %} <ready>{% endif %}\n"
            expected=env.from_string(t).render(messages=data,tools=[],add_generation_prompt=gen).encode()
            actual=request(t,gen);assert actual==expected,(t,gen,actual,expected)
            good.append({"template_sha256":hashlib.sha256(t.encode()).hexdigest(),"generation":gen,"output_sha256":hashlib.sha256(actual).hexdigest()})
        hostile=[
            "{{", "{%", "{#", "{% if true %}x", "{% for message in messages %}x",
            "{% else %}x", "{% endif %}", "{% endfor %}", "{% if true %}x{% else %}y{% else %}z{% endif %}",
            "{% for other in messages %}x{% endfor %}", "{% for message in range(1000000) %}x{% endfor %}",
            "{{ message.__class__ }}", "{{ messages[999999] }}", "{{ message.content|safe }}",
            "{{ 1 + 2 }}", "{{ 'x' * 999999 }}", "{{ loop.cycle('x') }}",
            "{% include '"+str(sentinel)+"' %}", "{% import '"+str(sentinel)+"' as x %}",
            "{% extends '"+str(sentinel)+"' %}", "{% macro x() %}yes{% endmacro %}",
            "{% call x() %}yes{% endcall %}", "{% block x %}yes{% endblock %}",
            "{% set x = 'y' %}", "{% if false %}{% include '"+str(sentinel)+"' %}{% endif %}",
            "{% for message in messages %}"+("y"*7000)+"{% endfor %}",
            ("{% if true %}"*48)+"x"+("{% endif %}"*48),
            "{{ 'x }}", "{{ message.content + }}", "{% if %}x{% endif %}",
        ]
        rejected=[]
        for t in hostile:
            request(t,success=False);rejected.append(hashlib.sha256(t.encode()).hexdigest())
        # Repeating a legitimate request following hostile corpus verifies
        # no retained parser error/state or persistent side effect.
        exact=request("{{messages[0].content}}|{% for message in messages %}{{message.role}};{% endfor %}")
        assert exact==b"|system;user;assistant;user;"
    assert digest(m)==SHA
    return {"schema":1,"binary_sha256":digest(b),"model_sha256":SHA,"actual_supported_cases":good,"actual_hostile_refusals":rejected,
            "supported_cases":len(good),"hostile_cases":len(rejected),"post_refusal_recovery":True,"sentinel_unchanged":True,
            "original_model_unchanged":True,"arbitrary_template_execution":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("smol",type=Path);a=p.parse_args()
    print(json.dumps(run(a.binary.resolve(),a.smol.resolve()),indent=2))
