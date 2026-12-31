#!/usr/bin/env python3
"""Rank a small owner-supplied local document set with ALTRA's native MiniLM.

Accepts JSON from stdin, returns IDs and scores only. No remote service,
document storage, arbitrary command execution, or generated answer.
"""
import argparse
import json
import math
import os
import sys
from altra_client import LocalEngine, LoopbackClient

def read_request():
    raw=sys.stdin.buffer.read(65537)
    if len(raw)>65536:raise ValueError("Request exceeds 64 KiB")
    def unique(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError("Duplicate JSON key")
            out[k]=v
        return out
    request=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(request,dict) or set(request)!={"query","documents","top_n"}:raise ValueError("Expected query, documents, top_n")
    docs=request["documents"];query=request["query"];top=request["top_n"]
    if not isinstance(query,str) or not query or len(query.encode("utf-8"))>4096:raise ValueError("Invalid query")
    if not isinstance(docs,list) or not 1<=len(docs)<=16 or type(top) is not int or not 1<=top<=len(docs):raise ValueError("Invalid document count or top_n")
    seen=set()
    for d in docs:
        if not isinstance(d,dict) or set(d)!={"id","text"}:raise ValueError("Expected document id and text")
        if not isinstance(d["id"],str) or not 1<=len(d["id"])<=128 or d["id"] in seen:raise ValueError("Invalid or duplicate document ID")
        if not isinstance(d["text"],str) or not d["text"] or len(d["text"].encode("utf-8"))>4096:raise ValueError("Invalid text")
        seen.add(d["id"])
    return query,docs,top

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary");p.add_argument("--bundle")
    p.add_argument("--port",type=int,help="Explicit IPv4 loopback MiniLM port; bearer from ALTRA_HTTP_TOKEN")
    a=p.parse_args()
    if (a.port is None)==(a.binary is None):p.error("Select --binary/--bundle or --port")
    if a.port is None and a.bundle is None:p.error("Local mode needs --bundle")
    if a.port is not None and a.bundle is not None:p.error("Local bundle is not used with loopback")
    try:
        query,docs,top=read_request()
        texts=[d["text"] for d in docs]
        if a.port is None:
            out=LocalEngine(a.binary).minilm_rerank(a.bundle,query,texts)
        else:
            out=LoopbackClient(a.port,os.environ.get("ALTRA_HTTP_TOKEN",""),timeout=120).rerank(query,texts,top_n=top)
        result=[];seen=set()
        for row in out["results"][:top]:
            i=row["index"];score=row["cosine"]
            if type(i) is not int or not 0<=i<len(docs) or i in seen or type(score) not in (int,float) or not math.isfinite(score) or not -1<=score<=1:raise ValueError("Invalid native ranking row")
            seen.add(i);result.append({"id":docs[i]["id"],"cosine":score})
        if len(result)!=top:raise ValueError("Incomplete native ranking")
        print(json.dumps({"schema":1,"model_sha256":out["model_sha256"],"ranking":"bi-encoder-cosine","results":result,"calibrated_relevance":False},separators=(",",":"),allow_nan=False))
    except (ValueError,KeyError,OSError,RuntimeError,TypeError):
        print("Local search refused; check input, exact model, and service authorization.",file=sys.stderr);return 2
    return 0

if __name__=="__main__":raise SystemExit(main())
