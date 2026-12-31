#!/usr/bin/env python3
"""Independent finite arithmetic interpreter for real FIM generation.

Generated text is parsed, never eval'd/exec'd or dispatched to a shell.
Only one pure integer function, exact argument list, one return expression,
finite arithmetic AST and bounded data values are permitted.
"""
import argparse,ast,hashlib,json,operator,pathlib,re,socket,subprocess,tempfile,time,urllib.request
SHA="e1a77721fa97d412f121878223eec81fb4ae6f271e18f922d746711f67b344d1"
STOPS={151659,151661,151662,151663,151664,151643,151645}
# No prompts copied from server output; all are predeclared synthetic tasks.
TASKS=[
 {"id":"difference","name":"difference","args":["a","b"],"prefix":"def difference(a, b):\n    return ","suffix":"\n","budget":12,"vectors":[[[9,4],5],[[4,9],-5],[[-3,-8],5],[[0,0],0]]},
 {"id":"triple","name":"triple","args":["x"],"prefix":"def triple(x):\n    return ","suffix":"\n","budget":12,"vectors":[[[3],9],[[-7],-21],[[0],0],[[17],51]]},
 {"id":"rectangle","name":"rectangle_area","args":["width","height"],"prefix":"def rectangle_area(width, height):\n    return ","suffix":"\n","budget":12,"vectors":[[[4,5],20],[[2,9],18],[[0,7],0],[[17,3],51]]},
]
OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
def bound(x):
    if type(x) is not int or abs(x)>1000000:raise ValueError("value bound")
    return x
def execute_expr(n,env):
    if type(n) is ast.Constant:return bound(n.value)
    if type(n) is ast.Name and type(n.ctx) is ast.Load and n.id in env:return bound(env[n.id])
    if type(n) is ast.UnaryOp and type(n.op) in (ast.UAdd,ast.USub):
        val=execute_expr(n.operand,env);return bound(val if type(n.op) is ast.UAdd else -val)
    if type(n) is ast.BinOp and type(n.op) in OPS:
        return bound(OPS[type(n.op)](execute_expr(n.left,env),execute_expr(n.right,env)))
    raise ValueError("unadmitted expression")
def grade(task,insertion):
    try:
        if type(insertion) is not str or len(insertion.encode())>4096:raise ValueError("insertion bound")
        source=task["prefix"]+insertion+task["suffix"]
        tree=ast.parse(source,mode="exec")
        if len(list(ast.walk(tree)))>64 or tree.type_ignores or len(tree.body)!=1:raise ValueError("AST bound")
        f=tree.body[0]
        if type(f) is not ast.FunctionDef or f.name!=task["name"] or f.decorator_list or f.returns is not None or f.type_comment is not None or getattr(f,"type_params",[]):raise ValueError("function shape")
        a=f.args
        if a.posonlyargs or a.vararg or a.kwonlyargs or a.kw_defaults or a.kwarg or a.defaults or any(x.annotation is not None or x.type_comment is not None for x in a.args) or [x.arg for x in a.args]!=task["args"]:raise ValueError("argument shape")
        if len(f.body)!=1 or type(f.body[0]) is not ast.Return:raise ValueError("one expression return only")
        actual=[execute_expr(f.body[0].value,dict(zip(task["args"],values))) for values,_ in task["vectors"]]
        return {"executed_finite_arithmetic":True,"actual":actual,"expected":[n for _,n in task["vectors"]],"correct":actual==[n for _,n in task["vectors"]]}
    except (ValueError,SyntaxError,ArithmeticError,RecursionError,UnicodeError,TypeError) as e:
        return {"executed_finite_arithmetic":False,"correct":False,"refusal":type(e).__name__}
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    p=argparse.ArgumentParser()
    for k in ("binary","server","model","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
    p.add_argument("--binary-sha",required=True);a=p.parse_args();assert sha(a.binary)==a.binary_sha and sha(a.model)==SHA and not a.output.exists()
    ver=subprocess.check_output([a.server,"--version"],stderr=subprocess.STDOUT).decode();assert re.search(r"\b13368\b",ver)
    # Explicitly prove generated source never escapes the finite expression interpreter.
    bad=['__import__("os").getpid()','a.__class__','(lambda: 1)()','a ** 99','a\nimport os','[a][0]','1000001','1/0','1//0']
    assert all(not grade(TASKS[0],v)["executed_finite_arithmetic"] for v in bad)
    assert grade(TASKS[0],"a - b")["correct"]
    report={"binary_sha256":a.binary_sha,"model_sha256":SHA,"reference_version":ver,"protocol_sha256":sha(__file__),"reference_sha256":sha(a.server),
        "scope":"Official pinned Coder-Instruct experimental FIM, not base FIM. Independent finite arithmetic subset interpreted as data, never arbitrary generated Python. Exact per-input answers and genuine model stop required, no retries. Strict per-task quality and reference IDs kept separate.","corpus":TASKS,"safety_refusals":len(bad),"tasks":[]}
    def persist():a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    persist()
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def req(path,body=None):
        q=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if body is None else json.dumps(body).encode(),headers={"Content-Type":"application/json"})
        with op.open(q,timeout=180) as r:return json.load(r)
    cmd=[str(a.server),"-m",str(a.model),"--host","127.0.0.1","--port",str(port),"-ngl","0","-t","1","-tb","1","-np","1","-c","128","-b","32","-ub","32","--offline","--no-prefill-assistant","--no-reasoning-preserve","--no-context-shift","--no-cache-prompt","-ctk","f32","-ctv","f32","-fa","off"]
    with tempfile.TemporaryDirectory(prefix="altra-coder-quality-") as td,tempfile.TemporaryFile() as log:
        d=pathlib.Path(td);prefix=d/"prefix.txt";suffix=d/"suffix.txt"
        proc=subprocess.Popen(cmd,cwd=a.server.parent,stdout=log,stderr=log)
        try:
            for i in range(200):
                if proc.poll() is not None:raise RuntimeError("reference startup failed")
                try:
                    if req("/health").get("status")=="ok":break
                except Exception:pass
                time.sleep(.2)
            else:raise RuntimeError("reference startup timeout")
            for t in TASKS:
                prefix.write_text(t["prefix"]);suffix.write_text(t["suffix"])
                f=("<|fim_prefix|>"+t["prefix"]+"<|fim_suffix|>"+t["suffix"]+"<|fim_middle|>")
                ids=req("/tokenize",{"content":f,"add_special":False,"parse_special":True})["tokens"]
                r=json.loads(subprocess.check_output([a.binary,"qwen-fim-inspect",a.model,SHA,"128",prefix,suffix],timeout=120));assert r["token_ids"]==ids
                expected=req("/completion",{"prompt":ids,"n_predict":t["budget"],"temperature":0,"top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,"seed":1,"cache_prompt":False,"return_tokens":True,"n_probs":16,"post_sampling_probs":False})
                n=subprocess.run([a.binary,"qwen-fim",a.model,SHA,"128",str(t["budget"]),prefix,suffix],capture_output=True,timeout=180)
                native=json.loads(n.stdout) if n.returncode==0 else {}
                ref_ids=[];ref_stop=None
                for v in expected.get("completion_probabilities",[]):
                    token=v["id"]
                    if token in STOPS:ref_stop=token;break
                    ref_ids.append(token)
                ref_finished=ref_stop is not None or expected.get("stopped_eos") or expected.get("stop_type")=="eos"
                native_finished=native.get("finish_reason")=="model-stop" and native.get("stop_id") in STOPS
                ng=grade(t,native.get("insert_text"));rg=grade(t,expected.get("content"))
                row={"id":t["id"],"prompt_ids":ids,"native":native,"native_exit":n.returncode,"native_stderr":n.stderr.decode(errors="replace"),"reference_ids":ref_ids,
                     "reference_stop":ref_stop,"reference_text":expected.get("content"),"reference_finished":bool(ref_finished),"native_finished":bool(native_finished),
                     "native_evaluation":ng,"reference_evaluation":rg,"native_pass":bool(native_finished and ng["correct"]),"reference_pass":bool(ref_finished and rg["correct"]),
                     "exact_ids":native.get("token_ids")==ref_ids,"exact_text":native.get("insert_text")==expected.get("content")}
                report["tasks"].append(row);persist()
                print(json.dumps({k:row[k] for k in ("id","native_pass","reference_pass","native_evaluation","reference_evaluation","exact_ids","native_finished","reference_finished")}),flush=True)
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
    assert sha(a.binary)==a.binary_sha and sha(a.model)==SHA
    report["unchanged"]=True;report["summary"]={"native_pass":sum(r["native_pass"] for r in report["tasks"]),"reference_pass":sum(r["reference_pass"] for r in report["tasks"]),"exact_ids":sum(r["exact_ids"] for r in report["tasks"]),"tasks":len(TASKS)}
    persist();print(report["summary"])
if __name__=="__main__": main()
