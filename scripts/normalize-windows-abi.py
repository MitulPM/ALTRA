#!/usr/bin/env python3
"""Offline packaging workaround for pinned BLOOD's Windows runtime-export bug.

Never rewrites source DLLs, signatures, code, imports, or relocation data.
Only the exact known trailing export aliases may be removed, on unsigned
fresh x64 DLLs. The named ABI and its existing ordinals stay unchanged.
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

# Also supported when loaded by independent fixture tests via importlib.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_v2_contract import API_V2, EXPECTED_V2, ALIASES_V2

API = {"altra_abi_version_v1", "altra_engine_version_v1", "altra_codec_flags_v1",
       "altra_row_bytes_v1", "altra_decode_row_v1", "altra_encode_row_v1", "altra_gguf_preflight_v1"}
HOOKS = {"thread_enter", "thread_leave", "last_trap_code", "last_trap_msg", "cdylib_last_trap"}
EXPECTED = API | {"altra_v1_" + hook for hook in HOOKS}
ALIASES = {"blood_" + hook: "altra_v1_" + hook for hook in HOOKS}


def require(ok, message):
    if not ok:
        raise ValueError(message)


class ExportDirectory:
    def __init__(self, data, abi="v1"):
        self.data = data
        require(abi in ("v1","v2"), "Unknown ABI contract")
        expected,aliases,dll_name=(EXPECTED,ALIASES,"altra.dll") if abi=="v1" else (EXPECTED_V2,ALIASES_V2,"altra_v2.dll")
        self.public_count=len(expected);self.alias_count=len(aliases)
        def unpack(fmt, start):
            require(0 <= start <= len(data) - struct.calcsize(fmt), "Truncated PE")
            return struct.unpack_from(fmt, data, start)
        require(len(data) <= 512 * 1024 * 1024 and data[:2] == b"MZ", "Not a bounded PE")
        pe, = unpack("<I", 0x3c)
        require(data[pe:pe+4] == b"PE\0\0", "Invalid PE signature")
        machine, nsects, _, _, _, optlen, flags = unpack("<HHIIIHH", pe+4)
        require(machine == 0x8664 and flags & 0x2000 and 0 < nsects <= 96, "Expected x64 DLL")
        opt = pe + 24
        require(optlen >= 240 and unpack("<H", opt)[0] == 0x20b, "Expected PE32+")
        require(unpack("<I", opt+108)[0] == 16, "Missing PE data directories")
        require(unpack("<I", opt+64)[0] == 0 and unpack("<II", opt+112+4*8) == (0, 0),
                "Refusing checksummed or signed image")
        self.rva, self.size = unpack("<II", opt+112)
        require(self.rva > 0 and self.size >= 40, "Missing export directory")
        for i in range(1, 16):
            rva, size = unpack("<II", opt+112+i*8)
            if rva and size:
                require(rva+size <= self.rva or self.rva+self.size <= rva,
                        "Export directory overlaps another PE data directory")
        sections = []
        header_size, = unpack("<I", opt+60)
        require(opt+optlen+nsects*40 <= header_size <= len(data), "Invalid PE headers extent")
        for i in range(nsects):
            off = opt + optlen + i*40
            vs, va, rs, rp = unpack("<IIII", off+8)
            characteristics, = unpack("<I", off+36)
            if rs:
                require(rp >= header_size and rp + rs <= len(data), "Invalid section extent")
                sections.append((va, min(vs, rs), rp, rs, characteristics))
        for i, a in enumerate(sections):
            for b in sections[i+1:]:
                require(a[0]+a[1] <= b[0] or b[0]+b[1] <= a[0], "Overlapping virtual sections")
                require(a[2]+a[3] <= b[2] or b[2]+b[3] <= a[2], "Overlapping file sections")
        def resolve(rva, size, executable=False):
            matches = [s for s in sections if s[0] <= rva and rva+size <= s[0]+s[1]
                       and (not executable or s[4] & 0x20000000)]
            require(size > 0 and len(matches) == 1, "Invalid PE RVA")
            return matches[0][2] + rva - matches[0][0]
        def export_offset(rva, size):
            require(self.rva <= rva and rva+size <= self.rva+self.size, "Export RVA outside directory")
            return resolve(rva, size)
        self.offset = export_offset(self.rva, self.size)
        flags, _, _, _, name_rva, base, self.nfunc, self.nname, arva, nrva, orva = unpack("<IIHHIIIIIII", self.offset)
        require(flags == 0 and base == 1 and self.nfunc == self.nname and self.nfunc in (self.public_count, self.public_count+self.alias_count),
                "Unexpected directory counts or ordinal base")
        self.addresses = export_offset(arva, self.nfunc*4)
        self.names = export_offset(nrva, self.nname*4)
        self.ordinals = export_offset(orva, self.nname*2)
        def cstring(rva):
            start = export_offset(rva, 1)
            end = data.find(b"\0", start, min(self.offset+self.size, start+128))
            require(end > start, "Invalid export name")
            return data[start:end].decode("ascii"), (start, end+1)
        dll, dll_extent = cstring(name_rva)
        require(dll.lower() == dll_name, "Not an ALTRA DLL")
        extents = [(self.offset, self.offset+40), (self.addresses, self.addresses+self.nfunc*4),
                   (self.names, self.names+self.nname*4), (self.ordinals, self.ordinals+self.nname*2), dll_extent]
        self.entries = []
        for i in range(self.nname):
            nr, = unpack("<I", self.names+i*4)
            ordinal, = unpack("<H", self.ordinals+i*2)
            require(ordinal == i, "Unexpected export ordinal order")
            name, extent = cstring(nr)
            extents.append(extent)
            target, = unpack("<I", self.addresses+ordinal*4)
            require(not (self.rva <= target < self.rva+self.size), "Unexpected forwarded export")
            resolve(target, 1, executable=True)
            self.entries.append((name, ordinal+base, target))
        for i, a in enumerate(extents):
            for b in extents[i+1:]:
                require(a[1] <= b[0] or b[1] <= a[0], "Overlapping export objects")
        names = [n for n, _, _ in self.entries]
        require(names == sorted(set(names)), "Unsorted or duplicate names")
        require(set(names[:self.public_count]) == expected, "Unexpected public export set")
        require(set(names[self.public_count:]) == (set(aliases) if self.nfunc == self.public_count+self.alias_count else set()), "Unexpected trailing exports")
        by_name = {name: rva for name, _, rva in self.entries}
        require(all(by_name[alias] == by_name[preferred] for alias, preferred in aliases.items() if alias in by_name),
                "Runtime aliases are not the documented target addresses")


def normalize(data, abi="v1"):
    before = ExportDirectory(data,abi)
    public=before.public_count
    output = bytearray(data)
    if before.nfunc == public+before.alias_count:
        struct.pack_into("<II", output, before.offset+20, public, public)
        for offset, width in ((before.addresses, 4), (before.names, 4), (before.ordinals, 2)):
            output[offset+public*width:offset+before.nfunc*width] = bytes(before.alias_count*width)
    after = ExportDirectory(bytes(output),abi)
    require(after.entries == before.entries[:public], "Public function/ordinal/address changed")
    changed = sum(a != b for a, b in zip(data, output))
    permitted = set(range(before.offset+20, before.offset+28))
    for offset, width in ((before.addresses, 4), (before.names, 4), (before.ordinals, 2)):
        permitted.update(range(offset+public*width, offset+before.nfunc*width))
    require(all(a == b or i in permitted for i, (a, b) in enumerate(zip(data, output))), "Unrelated PE bytes changed")
    def receipt(entries):
        return [{"name": n, "ordinal": o, "rva": r} for n, o, r in entries]
    return bytes(output), {"schema": 1, "source_sha256": hashlib.sha256(data).hexdigest(),
        "library_sha256": hashlib.sha256(output).hexdigest(), "before": receipt(before.entries),
        "after": receipt(after.entries), "removed_names": [n for n, _, _ in before.entries[public:]],
        "removed_ordinals": [o for _, o, _ in before.entries[public:]], "modified_bytes": changed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fresh_unsigned_dll", type=Path)
    parser.add_argument("new_output_dll", type=Path)
    parser.add_argument("--abi", choices=("v1","v2"), default="v1")
    args = parser.parse_args()
    require(args.fresh_unsigned_dll.is_file() and not args.fresh_unsigned_dll.is_symlink(), "Regular input required")
    require(args.fresh_unsigned_dll.stat().st_size <= 512 * 1024 * 1024, "Oversized image")
    output, receipt = normalize(args.fresh_unsigned_dll.read_bytes(),args.abi)
    with args.new_output_dll.open("xb") as f:
        f.write(output)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
