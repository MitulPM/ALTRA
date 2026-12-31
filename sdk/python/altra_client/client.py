"""Explicit native process and loopback-only transport; no engine or cloud fallback."""
from pathlib import Path
import http.client
import json
import re
import subprocess
import time

_MAX_RESPONSE = 4 * 1024 * 1024
_MAX_EVENT = 64 * 1024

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

    def tokenizer_info(self,model):
        return json.loads(self._call(["tokenizer-info",self._model(model)]))

    def tokenize(self,model,text):
        return [int(v) for v in self._call(["tokenize-model",self._model(model),_text(text)]).splitlines()]

    def token_count(self,model,text):
        return int(self._call(["token-count-model",self._model(model),_text(text)]))

    def detokenize(self,model,ids):
        return self._call(["detokenize",self._model(model),*map(str,_ids(ids))])

    def generate_ids(self,model,ids,*,max_tokens=16,sha256=None,mode="scalar",context=None):
        ids=_ids(ids)
        steps=_integer(max_tokens,1,8192,"max_tokens")
        if mode not in {"scalar","fast","fused","q8a","compat","q8zen4"}:
            raise ValueError("Unknown native arithmetic mode")
        args=["generate","--model",self._model(model),"--max-tokens",str(steps),"--mode",mode]
        if sha256 is not None:
            if not isinstance(sha256,str) or not re.fullmatch("[0-9a-f]{64}",sha256):
                raise ValueError("Expected SHA-256 lowercase hex")
            args.extend(["--sha256",sha256])
        if context is not None:
            args.extend(["--context",str(_integer(context,1,8192,"context"))])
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

    def models(self):
        return self._json("GET","/v1/models")

    def health(self):
        return self._json("GET","/health")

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
