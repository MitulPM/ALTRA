# Explicit split GGUF staging and generation

ALTRA's ordinary single-file loader still refuses conventional shards and
big-endian executable artifacts. This explicit command path stages a verified
little-endian shard set as a canonical single GGUF with no dequantization,
external inference engine, model-code execution or source modification. It is
not direct multi-file memory mapping. It is a local, disk-backed alternative.

1. `altra split-identity /absolute/dir/model-00001-of-00004.gguf` reads the
   exact members in order and prints each length and SHA-256, plus an ordered
   set SHA. Compare the individual hashes to a trusted publisher manifest or
   known original. The command does not establish provenance by itself.
2. `altra generate-split /absolute/dir/model-00002-of-00004.gguf /private/new-stage EXPECTED_SET_SHA MAX_STAGE_BYTES --max-tokens 2 --context 16 --ids 1 2`
   requires that exact identity, a maximum additional merged-file size in
   bytes, and a new private directory under a non-shared parent. Ordinary
   generation flags apply; the wrapper alone supplies model and digest.
   It checks the canonical merge size before hashing or creating staging, and
   requires observed space for that full file plus 64 MiB headroom. The existing
   Linux disk-space probe is fail-closed if unavailable; additional OS support
   needs actual qualification. The space observation is not an exclusive disk
   reservation, so write failures still fail closed.
3. The explicit stage is retained for repeated use. Reusing it with the same
   exact shard set recomputes the canonical merged content digest from those
   originals and verifies the staged file hash/size, not merely the editable
   receipt. A private mutation lock prevents concurrent stage mutation.
   Staged file publication is no-replace, verified by full-file readback before
   publication; the original members are rechecked and rehashed before a new
   stage becomes usable. The ordinary loader pins the resulting merged SHA.

Ordered set SHA is SHA-256 of ASCII `ALTRA-SPLIT-SET-v1\n<count>\n` followed by
`<1-based index>:<file bytes>:<lowercase SHA256>\n` for each member. This binds
ordering and complete member contents, independent of absolute paths.

**Recovery:** restore the exact missing/conflicting original members from
trusted copies. A live stage lock refuses reuse while another operation is
active. A killed or failed merge leaves an incomplete marker or an unaccepted
stage; no incomplete state can be reused. Retry using a **new private stage
path** after verifying the same ordered digest. ALTRA never deletes a prior
stage, source, unexpected file, or user directory during recovery. This costs
another merged copy; manually reclaim only the known abandoned staging data
once no process is using it. Successful stage directories are intentional
retained local copies and can be removed by the operator when no longer needed.
An interrupted stage might contain an unpublished temporary file; it is never
admitted. There is no automatic source download or silent conversion.

`inspect-tensor-range <GGUF or any shard> <tensor-name> <relative byte offset>
<bytes 1..1048576>` provides a bounded native positioned read and SHA-256 of that
particular range, with 64-bit file offsets. It performs structural span checks
for the complete container/set and does not map, decode or execute the tensor.
A sparse non-model test proves actual reads beyond 4 GiB without allocating a
4 GiB buffer or claiming huge-tensor inference. Full-sized real model execution
and actual platform-specific disk qualification remain distinct.
