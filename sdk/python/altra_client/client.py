"""Explicit native process and loopback-only transport; no engine or cloud fallback."""
from pathlib import Path
import http.client
import json
import math
import re
import subprocess
import time

_MAX_RESPONSE = 4 * 1024 * 1024
_MAX_EVENT = 64 * 1024
_API_MAJOR = 1

def _require_version(major):
    if type(major) is not int or major != _API_MAJOR:
        raise AltraError("Requested ALTRA API major is unsupported by this client")

def _negotiate(payload, major, *, http):
    _require_version(major)
    marker = "protocol" if http else "engine"
    expected = f"altra-native-http-v{major}" if http else "ALTRA"
    if (not isinstance(payload,dict) or type(payload.get("schema")) is not int
            or payload["schema"] != major or payload.get(marker) != expected
            or payload.get("network_fallback") is not False):
        raise AltraError("Incompatible ALTRA API contract")
    if http and payload.get("loopback_only") is not True:
        raise AltraError("Incompatible ALTRA API contract")
    return payload


class AltraError(RuntimeError):
    """A native or protocol request failed; no alternative provider was invoked."""
    def __init__(self, message, *, status=None):
        super().__init__(message)
        self.status=status

def _ids(values):
    if not isinstance(values,(list,tuple)) or not 1<=len(values)<=8192:
        raise ValueError("Need a bounded nonempty sequence of token IDs")
    if any(type(v) is not int or not 0<=v<262144 for v in values):
        raise ValueError("Invalid token ID")
    return list(values)

def _integer(value,minimum,maximum,name):
    if type(value) is not int or not minimum<=value<=maximum:
        raise ValueError(f"Invalid {name}")
    return value

def _text(text):
    if not isinstance(text,str) or len(text.encode("utf-8"))>16384 or "\x00" in text:
        raise ValueError("Expected bounded UTF-8 without NUL")
    return text

def _bos(value):
    if value not in ("model","bos","no-bos"):
        raise ValueError("Choose model, bos or no-bos")
    return value

def _special(value):
    if type(value) is not bool: raise ValueError("include_special must be Boolean")
    return value

def _messages(messages,add_generation_prompt):
    if type(add_generation_prompt) is not bool: raise ValueError("add_generation_prompt must be Boolean")
    if not isinstance(messages,(list,tuple)) or not 1<=len(messages)<=16:
        raise ValueError("Need 1..16 plain messages")
    out=[]
    for msg in messages:
        if not isinstance(msg,dict) or set(msg)!={"role","content"} or msg["role"] not in ("system","user","assistant"):
            raise ValueError("Only plain system/user/assistant role-content objects")
        content=_text(msg["content"])
        if len(content.encode("utf-8"))>1024: raise ValueError("Message too large")
        out.append({"role":msg["role"],"content":content})
    return out

_MINILM_MODEL = "sentence-transformers/paraphrase-MiniLM-L3-v2"
_MINILM_SHA = "cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433"

def _minilm_text(value):
    value = _text(value)
    if len(value.encode("utf-8")) > 2048:
        raise ValueError("MiniLM input text too large")
    return value

def _minilm_inputs(values):
    if isinstance(values, str):
        return [_minilm_text(values)]
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 4:
        raise ValueError("MiniLM requires 1..4 bounded text inputs")
    return [_minilm_text(v) for v in values]

def _mini_bundle(folder):
    path = Path(folder).expanduser().resolve(strict=True)
    if not path.is_dir():
        raise ValueError("Need the exact local MiniLM bundle directory")
    return str(path)

def _mini_vector(v):
    if (not isinstance(v, list) or len(v) != 384
            or any(type(x) not in (int, float) or not math.isfinite(x) for x in v)):
        raise AltraError("Unexpected native embedding dimensions or values")
    return v

class LocalEngine:
    """Run a specific locally installed ALTRA executable with explicit model files."""
    def __init__(self,binary,*,timeout=120):
        path=Path(binary).expanduser().resolve(strict=True)
        if not path.is_file() or not 0<timeout<=600:
            raise ValueError("Need a local executable and bounded timeout")
        self.binary=str(path)
        self.timeout=timeout

    def _call(self,args):
        try:
            p=subprocess.run([self.binary,*args],stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                             timeout=self.timeout,check=False)
        except (OSError,subprocess.TimeoutExpired):
            raise AltraError("Local native process failed or exceeded its deadline") from None
        if p.returncode!=0:
            # Never leak a prompt, model location, bearer key or internal stack via SDK errors.
            raise AltraError(f"Native ALTRA command refused (exit {p.returncode})",status=p.returncode)
        if len(p.stdout)>_MAX_RESPONSE:
            raise AltraError("Native response exceeded client bound")
        return p.stdout

    @staticmethod
    def _model(model):
        path=Path(model).expanduser().absolute()
        if not path.is_file(): raise ValueError("Need a regular local model file")
        return str(path)

    def version(self):
        return self._call(["version"]).decode("utf-8").strip()

    def negotiate(self, *, major=1):
        """Explicitly validate the installed CLI's capabilities protocol.

        A successful handshake returns actual capabilities, not universal
        architecture or operation support. Recheck after changing binary.
        """
        _require_version(major)
        try:
            payload=json.loads(self._call(["capabilities"]))
        except (ValueError, UnicodeError):
            raise AltraError("Native capabilities could not be decoded") from None
        return _negotiate(payload,major,http=False)

    def tokenizer_info(self,model):
        return json.loads(self._call(["tokenizer-info",self._model(model)]))

    def tokenize(self,model,text):
        return [int(v) for v in self._call(["tokenize-model",self._model(model),_text(text)]).splitlines()]

    def token_count(self,model,text):
        return int(self._call(["token-count-model",self._model(model),_text(text)]))

    def detokenize(self,model,ids):
        return self._call(["detokenize",self._model(model),*map(str,_ids(ids))])

    def tokenize_qwen(self,model,text,*,bos="model"):
        return [int(v) for v in self._call(["qwen-tokenize",self._model(model),_bos(bos),_text(text)]).splitlines()]

    def token_count_qwen(self,model,text,*,bos="model"):
        return int(self._call(["qwen-token-count",self._model(model),_bos(bos),_text(text)]))

    def detokenize_qwen(self,model,ids,*,include_special=False):
        return self._call(["qwen-detokenize",self._model(model),"include" if _special(include_special) else "skip",*map(str,_ids(ids))])

    def tokenize_lfm(self,model,text,*,bos="model"):
        return [int(v) for v in self._call(["lfm-tokenize-policy",self._model(model),_bos(bos),_text(text)]).splitlines()]

    def token_count_lfm(self,model,text,*,bos="model"):
        return int(self._call(["lfm-token-count-policy",self._model(model),_bos(bos),_text(text)]))

    def detokenize_lfm(self,model,ids,*,include_special=False):
        return self._call(["lfm-detokenize-policy",self._model(model),"include" if _special(include_special) else "skip",*map(str,_ids(ids))])

    def tokenize_smol(self,model,text,*,bos="model"):
        return [int(v) for v in self._call(["smol-tokenize",self._model(model),_bos(bos),_text(text)]).splitlines()]

    def token_count_smol(self,model,text,*,bos="model"):
        return int(self._call(["smol-token-count",self._model(model),_bos(bos),_text(text)]))

    def detokenize_smol(self,model,ids,*,include_special=False):
        return self._call(["smol-detokenize",self._model(model),"include" if _special(include_special) else "skip",*map(str,_ids(ids))])

    def apply_template_local(self,model,messages,*,add_generation_prompt,context=128):
        """Inspectable native pinned-family prompt contract; no model inference."""
        rows=_messages(messages,add_generation_prompt)
        args=["prompt-inspect",self._model(model),str(_integer(context,1,8192,"context")),"0","chat" if add_generation_prompt else "chat-complete"]
        for row in rows: args.extend([row["role"],row["content"]])
        try: result=json.loads(self._call(args))
        except (ValueError,UnicodeError):raise AltraError("Native prompt inspection could not be decoded") from None
        if not isinstance(result,dict) or result.get("schema")!=1 or result.get("kind")!="prompt-inspection" or result.get("generation_admitted") is not False:
            raise AltraError("Unexpected native prompt inspection contract")
        return result

    def apply_template_qwen(self,model,messages,*,add_generation_prompt,token_ids=False):
        rows=_messages(messages,add_generation_prompt)
        if type(token_ids) is not bool: raise ValueError("token_ids must be Boolean")
        args=["qwen-chat-tokenize" if token_ids else "qwen-chat-render",self._model(model),"generate" if add_generation_prompt else "complete"]
        for row in rows: args.extend([row["role"],row["content"]])
        raw=self._call(args)
        return [int(v) for v in raw.splitlines()] if token_ids else raw.decode("utf-8")

    def minilm_embed(self,bundle,texts):
        """Exact local official MiniLM normalized pooled embeddings; no remote fallback."""
        rows=_minilm_inputs(texts)
        result=json.loads(self._call(["minilm-embed-batch",_mini_bundle(bundle),_MINILM_SHA,"mean-l2",*rows]))
        if result.get("model_sha256")!=_MINILM_SHA or result.get("batch_size")!=len(rows) or result.get("l2_normalized") is not True:
            raise AltraError("Unexpected native MiniLM response")
        for row in result["results"]:
            _mini_vector(row["embedding"])
        return result

    def minilm_rerank(self,bundle,query,documents):
        """Exact local MiniLM bi-encoder cosine ranking, not calibrated relevance."""
        docs=_minilm_inputs(documents)
        result=json.loads(self._call(["minilm-rerank",_mini_bundle(bundle),_MINILM_SHA,_minilm_text(query),*docs]))
        if result.get("model_sha256")!=_MINILM_SHA or result.get("candidate_count")!=len(docs) or result.get("ranking")!="bi-encoder-cosine":
            raise AltraError("Unexpected native MiniLM rerank response")
        return result

    def generation_config_schema(self):
        """Read the installed native contract, without loading a model."""
        payload=json.loads(self._call(["generation-config-schema"]))
        if payload.get("schema")!=1 or payload.get("kind")!="altra-generation-config":
            raise AltraError("Incompatible generation configuration contract")
        return payload

    def generate_ids(self,model,ids,*,max_tokens=None,sha256=None,mode=None,context=None,
                     threads=None,profile=None,use_environment=False,k_precision=None,v_precision=None,rope=None):
        """Explicit native CLI wrapper. Environment is ignored unless opted in.

        Legacy no-profile/no-environment defaults remain 16 tokens and scalar.
        With profile or environment, omitted settings follow native precedence.
        """
        ids=_ids(ids)
        if type(use_environment) is not bool:
            raise ValueError("use_environment must be Boolean")
        args=["generate"]
        if use_environment: args.append("--env")
        if profile is not None:
            args.extend(["--config",str(Path(profile).absolute())])
        args.extend(["--model",self._model(model)])
        if not use_environment and profile is None:
            if max_tokens is None: max_tokens=16
            if mode is None: mode="scalar"
        if max_tokens is not None:
            args.extend(["--max-tokens",str(_integer(max_tokens,1,8192,"max_tokens"))])
        if mode is not None:
            if mode not in {"scalar","fast","fused","q8a","compat","q8zen4"}:
                raise ValueError("Unknown native arithmetic mode")
            args.extend(["--mode",mode])
        if sha256 is not None:
            if not isinstance(sha256,str) or not re.fullmatch("[0-9a-f]{64}",sha256):
                raise ValueError("Expected SHA-256 lowercase hex")
            args.extend(["--sha256",sha256])
        if context is not None:
            args.extend(["--context",str(_integer(context,1,8192,"context"))])
        if threads is not None:
            args.extend(["--threads",str(_integer(threads,1,64,"threads"))])
        for name,value,choices in (
            ("--k-precision",k_precision,{"f32","f16","bf16"}),
            ("--v-precision",v_precision,{"f32","f16","bf16"}),
            ("--rope",rope,{"original","none","linear:2","linear:4"}),
        ):
            if value is not None:
                if value not in choices: raise ValueError("Unsupported native generation policy")
                args.extend([name,value])
        args.extend(["--ids",*map(str,ids)])
        return [int(v) for v in self._call(args).splitlines()]

class LoopbackClient:
    """Connect only to explicit IPv4 loopback; no DNS, redirect, proxy or fallback."""
    def __init__(self,port,bearer,*,timeout=30):
        self.port=_integer(port,1,65535,"port")
        if not isinstance(bearer,str) or not re.fullmatch("[0-9a-f]{64}",bearer):
            raise ValueError("Expected explicit local 64-character bearer token")
        if not 0<timeout<=120: raise ValueError("Invalid timeout")
        self._bearer=bearer
        self.timeout=timeout

    def _open(self,method,path,body=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=self.timeout)
        headers={"Authorization":"Bearer "+self._bearer}
        payload=None
        if body is not None:
            headers["Content-Type"]="application/json"
            payload=json.dumps(body,ensure_ascii=True,separators=(",",":")).encode("ascii")
        try:
            conn.request(method,path,payload,headers)
            result=conn.getresponse()
            if result.status!=200:
                raise AltraError(f"Local service refused (HTTP {result.status})",status=result.status)
            return conn,result
        except (OSError,http.client.HTTPException):
            conn.close()
            raise AltraError("Local service connection failed") from None
        except BaseException:
            conn.close()
            raise

    def _json(self,method,path,body=None):
        conn,response=self._open(method,path,body)
        try:
            if response.getheader("Content-Type","").split(";")[0]!="application/json":
                raise AltraError("Unexpected native response media type")
            data=response.read(_MAX_RESPONSE+1)
            if len(data)>_MAX_RESPONSE: raise AltraError("Native response exceeded client bound")
            return json.loads(data)
        except (OSError,http.client.HTTPException,ValueError):
            raise AltraError("Local native response could not be decoded") from None
        finally:
            conn.close()

    def negotiate(self, *, major=1):
        """Authenticate and validate the server protocol before optional operations.

        This performs one explicit connection and no inference or retries.
        Revalidate after server restart; never infer active model support
        from version alone.
        """
        _require_version(major)
        return _negotiate(self._json("GET","/altra/v1/capabilities"),major,http=True)

    def models(self):
        return self._json("GET","/v1/models")

    def health(self):
        return self._json("GET","/health")

    def embeddings(self,texts,*,model=_MINILM_MODEL):
        """Bounded pinned float384, normalized, local embeddings profile."""
        if model != _MINILM_MODEL:
            raise ValueError("Only the explicit pinned MiniLM model is supported")
        rows=_minilm_inputs(texts)
        result=self._json("POST","/v1/embeddings",{"model":model,"input":rows,"encoding_format":"float","dimensions":384})
        if result.get("model")!=model or result.get("altra",{}).get("model_sha256")!=_MINILM_SHA or len(result.get("data",[]))!=len(rows):
            raise AltraError("Unexpected native embedding response")
        for i,row in enumerate(result["data"]):
            if row.get("index")!=i:raise AltraError("Unexpected native embedding index")
            _mini_vector(row.get("embedding"))
        return result

    def rerank(self,query,documents,*,top_n=None,model=_MINILM_MODEL):
        """Bounded native MiniLM cosine rerank endpoint; no external model."""
        if model != _MINILM_MODEL:
            raise ValueError("Only the explicit pinned MiniLM model is supported")
        docs=_minilm_inputs(documents)
        data={"model":model,"query":_minilm_text(query),"documents":docs}
        if top_n is not None:data["top_n"]=_integer(top_n,1,len(docs),"top_n")
        result=self._json("POST","/altra/v1/rerank",data)
        if (result.get("model_sha256")!=_MINILM_SHA or result.get("ranking")!="bi-encoder-cosine"
                or result.get("candidate_count")!=len(docs)):
            raise AltraError("Unexpected native rerank response")
        return result

    @staticmethod
    def _token_text(text,bos):
        text=_text(text)
        if len(text.encode("utf-8"))>1024: raise ValueError("Token text too large")
        return {"text":text,"bos":_bos(bos)}

    def tokenize(self,text,*,bos="model"):
        """Native exact admitted service token IDs and count."""
        return self._json("POST","/altra/v1/tokenize",self._token_text(text,bos))

    def token_count(self,text,*,bos="model"):
        return self._json("POST","/altra/v1/token-count",self._token_text(text,bos))

    def detokenize(self,ids,*,include_special=False):
        ids=_ids(ids)
        if len(ids)>128: raise ValueError("Too many token IDs")
        return self._json("POST","/altra/v1/detokenize",{"input_ids":ids,"include_special":_special(include_special)})

    def apply_template(self,messages,*,add_generation_prompt):
        rows=_messages(messages,add_generation_prompt)
        return self._json("POST","/altra/v1/apply-template",{"messages":rows,"add_generation_prompt":add_generation_prompt})

    def generate_ids(self,ids,*,max_tokens=16):
        ids=_ids(ids)
        if len(ids)>64 or max(ids)>=32000: raise ValueError("Raw TinyStories route requires <=64 in-vocabulary IDs")
        return self._json("POST","/altra/v1/generate",{"input_ids":ids,"max_tokens":_integer(max_tokens,1,16,"max_tokens")})

    @staticmethod
    def _payload(model,prompt,max_tokens,stream):
        if not isinstance(model,str) or not model or len(model)>256:
            raise ValueError("Explicit model ID required")
        p=_text(prompt) if isinstance(prompt,str) else _ids(prompt)
        return {"model":model,"prompt":p,"max_tokens":_integer(max_tokens,1,16,"max_tokens"),"temperature":0,"stream":stream}

    def completion(self,model,prompt,*,max_tokens=16):
        return self._json("POST","/v1/completions",self._payload(model,prompt,max_tokens,False))

    def stream_completion(self,model,prompt,*,max_tokens=16):
        """Yield complete native SSE objects; fail if no normal [DONE] arrived."""
        deadline=time.monotonic()+self.timeout
        conn,response=self._open("POST","/v1/completions",self._payload(model,prompt,max_tokens,True))
        try:
            if response.getheader("Content-Type","").split(";")[0]!="text/event-stream":
                raise AltraError("Unexpected native stream media type")
            # A cap on the whole response and deadline, not an unbounded iterable.
            total=0
            finished=False
            while True:
                if time.monotonic()>=deadline: raise AltraError("Local stream deadline exceeded")
                line=response.readline(_MAX_EVENT+1)
                total+=len(line)
                if not line or len(line)>_MAX_EVENT or total>_MAX_RESPONSE:
                    raise AltraError("Local stream ended early or exceeded client bound")
                if not line.startswith(b"data: ") or not line.endswith(b"\n"):
                    raise AltraError("Unexpected native SSE framing")
                if response.readline(3)!=b"\n":
                    raise AltraError("Unexpected native SSE event boundary")
                event=line[6:].strip()
                if event==b"[DONE]":
                    if not finished: raise AltraError("Native stream ended without a finish reason")
                    return
                obj=json.loads(event)
                if not isinstance(obj,dict) or "error" in obj:
                    raise AltraError("Local stream reported an error")
                choices=obj.get("choices")
                if finished or not isinstance(choices,list) or len(choices)!=1 or not isinstance(choices[0],dict):
                    raise AltraError("Unexpected native stream choice")
                finish=choices[0].get("finish_reason")
                if finish is not None:
                    if finish not in ("stop","length"): raise AltraError("Unexpected native finish reason")
                    finished=True
                yield obj
        except (OSError,http.client.HTTPException,ValueError):
            raise AltraError("Local stream could not be decoded") from None
        finally:
            conn.close()
