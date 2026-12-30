"""Reproduce ALTRA's b13368 Unicode category projection (not runtime code).

Input: official https://raw.githubusercontent.com/ggml-org/llama.cpp/b13368/src/unicode-data.cpp
Verify pinned source before processing. Preserve upstream MIT and Unicode notices.
Print the exact planned BLOOD table; no network access or in-place edits.
"""
import bisect
import hashlib
import pathlib
import re
import sys

EXPECTED_SHA256 = "83e7563f59fd92b6a08e09bff60dca3a4909e291a23ad88e06e867990c04e7ee"
raw = pathlib.Path(sys.argv[1]).read_bytes()
if hashlib.sha256(raw).hexdigest() != EXPECTED_SHA256:
    raise SystemExit("unrecognized source digest")
data = raw.decode("utf-8")
rows = data.split("unicode_ranges_flags =", 1)[1].split("};", 1)[0]
pairs = [
    (int(a, 16), int(b, 16))
    for a, b in re.findall(r"\{0x([0-9a-fA-F]+), 0x([0-9a-fA-F]+)\}", rows)
]
assert pairs[0][0] == 0 and pairs[-1][0] == 0x110000
assert all(a[0] < b[0] for a, b in zip(pairs, pairs[1:]))
whitespace = {
    int(a, 16)
    for a in re.findall(
        r"0x([0-9a-fA-F]+)",
        data.split("unicode_set_whitespace =", 1)[1].split("};", 1)[0],
    )
}
starts = [row[0] for row in pairs]
ranges = []
for cp in range(0x110000):
    if 0xD800 <= cp <= 0xDFFF:
        continue
    flags = pairs[bisect.bisect_right(starts, cp) - 1][1]
    kind = 3 if cp in whitespace else 2 if flags & 2 else 1 if flags & 4 else 4
    if ranges and ranges[-1][1] + 1 == cp and ranges[-1][2] == kind:
        ranges[-1] = (ranges[-1][0], cp, kind)
    else:
        ranges.append((cp, cp, kind))
assert sum(end - start + 1 for start, end, _ in ranges) == 1112064
assert len(ranges) == 1565
print("priv fn unicode_full_table() -> Vec<u32> {\n    [")
for start, end, kind in ranges:
    print(f"        0x{start:x}, 0x{end:x}, {kind},")
print("    ]\n}")
