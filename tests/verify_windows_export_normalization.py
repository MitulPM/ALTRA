#!/usr/bin/env python3
"""Independent real COFF linker fixture; no engine code or runtime claims."""
import argparse
import importlib.util
import re
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("normalize", ROOT / "scripts/normalize-windows-abi.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def read_names(path, objdump):
    content = subprocess.check_output([objdump, "-p", str(path)], text=True)
    table = content.split("[Ordinal/Name Pointer] Table", 1)[1].split("\n\n", 1)[0]
    return set(re.findall(r"^\s*\[\s*\d+\]\s+\+base\[\s*\d+\]\s+[0-9a-fA-F]+\s+(\S+)\s*$", table, re.M))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clang", default="clang")
    parser.add_argument("--lld-link", default="lld-link")
    parser.add_argument("--objdump", default="objdump")
    parser.add_argument("--abi", choices=("v1","v2"), default="v1")
    args = parser.parse_args()
    api,expected,aliases,dll_name=(module.API,module.EXPECTED,module.ALIASES,"altra.dll") if args.abi=="v1" else (module.API_V2,module.EXPECTED_V2,module.ALIASES_V2,"altra_v2.dll")
    public=len(expected);raw_count=public+len(aliases)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        source = work / "export.c"
        obj = work / "export.obj"
        dll = work / dll_name
        output = work / "normalized.dll"
        names = sorted(api | set(aliases))
        source.write_text("\n".join(f"__declspec(dllexport) int {n}(void) {{ return {i}; }}" for i, n in enumerate(names)))
        subprocess.run([args.clang, "--target=x86_64-pc-windows-msvc", "-c", str(source), "-o", str(obj)], check=True)
        subprocess.run([args.lld_link, "/dll", "/noentry", "/nodefaultlib", f"/out:{dll}", str(obj),
                        *[f"/export:{p}={a}" for a,p in sorted(aliases.items())]], check=True)
        raw = dll.read_bytes()
        assert read_names(dll, args.objdump) == expected | set(aliases)
        normalized, receipt = module.normalize(raw,args.abi)
        output.write_bytes(normalized)
        assert read_names(output, args.objdump) == expected
        assert receipt["removed_ordinals"] == list(range(public+1,raw_count+1))
        assert receipt["after"] == receipt["before"][:public]
        assert module.normalize(normalized,args.abi)[0] == normalized
        parsed = module.ExportDirectory(raw,args.abi)
        pe, = struct.unpack_from("<I", raw, 0x3c)
        corruption = [
            (pe+24+64, 1),  # nonzero checksum
            (pe+24+112+4*8, 1),  # purported signed image
            (parsed.offset+20, raw_count+1),  # unexpected export count
            (parsed.offset+16, 2),  # unexpected ordinal base
            (parsed.names+public*4, 1),  # invalid name RVA
            (parsed.ordinals+public*2, 0),  # non-identity ordinal
            (parsed.addresses+public*4, parsed.entries[0][2]),  # alias points to wrong function
        ]
        for offset, value in corruption:
            changed = bytearray(raw)
            struct.pack_into("<H" if offset == parsed.ordinals+public*2 else "<I", changed, offset, value)
            try:
                module.normalize(bytes(changed),args.abi)
            except ValueError:
                pass
            else:
                raise AssertionError(f"Corruption accepted at {offset}")
        print(f"Actual linked COFF: independent objdump {raw_count}→{public}; unchanged public mappings, {len(corruption)} corruptions refused; {receipt['modified_bytes']} metadata bytes changed")


if __name__ == "__main__":
    main()
