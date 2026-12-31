#!/usr/bin/env python3
"""Independent typed GGUF fixture: exact row values and no inference fallback."""
import argparse,json,struct,subprocess,tempfile
from pathlib import Path
def fixture(path,endian):
    pack=lambda fmt,*a:struct.pack(endian+fmt,*a)
    def string(s):
        b=s.encode();return pack("Q",len(b))+b
    data=[
        ("aux.i8",24,pack("bb",-128,127)),
        ("aux.i16",25,pack("hh",-32768,32767)),
        ("aux.i32",26,pack("ii",-2147483648,2147483647)),
        ("aux.i64",27,pack("qq",-9223372036854775808,9223372036854775807)),
        ("aux.f64",28,pack("QQ",0x8000000000000000,0x7ff8000000000001)),
        ("f32.weight",0,pack("ff",1.0,2.0)),
        ("f16.weight",1,pack("ee",1.0,2.0)),
        ("bf16.weight",30,pack("HH",0x3f80,0x4000)),
    ]
    header=b"GGUF"+pack("IQQ",3,len(data),2)
    header+=string("general.architecture")+pack("I",8)+string("synthetic-aux")
    header+=string("general.alignment")+pack("II",4,32)
    payload=b""
    for name,code,values in data:
        header+=string(name)+pack("IQQIQ",2,2,1,code,len(payload))
        payload+=values+b"\0"*((-len(values))%32)
    path.write_bytes(header+b"\0"*((-len(header))%32)+payload)

def main():
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);a=p.parse_args()
    binary=a.altra.resolve()
    def run(*args,ok=True):
        p=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=30)
        assert (p.returncode==0)==ok,(args,p.returncode,p.stderr)
        if ok:return json.loads(p.stdout)
        assert not p.stdout
    with tempfile.TemporaryDirectory() as tmp:
        for endian in "<>":
            model=Path(tmp)/("little.gguf" if endian=="<" else "big.gguf")
            fixture(model,endian)
            for name,c,w in (("i8",24,8),("i16",25,16),("i32",26,32),("i64",27,64)):
                row=run("aux-row",model,"aux."+name,0)
                assert row["type_code"]==c and row["dtype"]==name
                assert row["values"]==[str(-(2**(w-1))),str(2**(w-1)-1)]
                assert row["inference_supported"] is False and row["big_endian"]==(endian==">")
            row=run("aux-row",model,"aux.f64",0)
            assert row["values"][0]["bits_u64_decimal"]==str(0x8000000000000000)
            assert row["values"][0]["finite"] and row["values"][0]["value"]==0
            assert row["values"][1]=={"bits_u64_decimal":str(0x7ff8000000000001),"finite":False,"value":None}
            run("aux-row",model,"aux.i8",1,ok=False)
            run("aux-row",model,"f32.weight",0,ok=False)
            run("generate","--model",model,"--max-tokens",1,"--ids",1,ok=False)
            if endian=="<":
                for name in ("f32","f16","bf16"):
                    row=run("quant-row",model,name+".weight",0)
                    assert abs(row["scalar_dot"]-(-2.75))<1e-6
                for name in ("aux.i8","aux.i16","aux.i32","aux.i64","aux.f64"):
                    run("quant-row",model,name,0,ok=False)
    print(json.dumps({"status":"passed","synthetic_little_and_big_endian":True,"exact_integer_extrema":8,"f64_bit_exact_cases":4,"float_row_oracles":3,"negative_admission_and_type_cases":11,"whole_model_or_gpu_claim":False}))
if __name__=="__main__":main()
