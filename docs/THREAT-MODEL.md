# ALTRA local inference threat model (development)

Scope: pinned native BLOOD 0.0.28 engine, local GGUF/Safetensors inspection,
selected CPU generation, explicit OpenCL path, CLI/HTTP, conversion,
private catalog/profile/checkpoint files, generated ABI and thin client.
This is not a production security certification.

## Assets, trust and authority

Protect operator files, prompt/token/output data, model integrity, process
memory, device allocations, service credentials and availability. The
operator chooses model, digest, execution mode, exports and whether to
start a localhost listener; no model or content can authorize an OS
command, external tool or network call. Treat model/container/checkpoint
bytes, HTTP bodies, foreign pointers and lengths, tokenizer records,
paths and driver responses as untrusted. The pinned compiler, OS and
explicitly installed driver are the trusted computing base; they have not
been security-audited by ALTRA.

Use a private directory not writable by other users, read-only immutable
model files, and independently known artifact digests. SHA-256 is identity
and corruption detection, not a signature. An uncooperative process with
write access to mapped inodes or ancestor directories is outside the current
containment guarantee. No automatic remote acquisition, arbitrary model
code, pickle, untrusted plugin execution, general Jinja or remote media URL
retrieval. Build/test tooling may explicitly fetch official pinned assets;
ordinary inference does not.

## Entry points and controls

| Surface | Adversary / failure | Implemented control and evidence | Remaining risk or explicit exclusion |
|---|---|---|---|
| GGUF/Safetensors | Crafted counts, offsets, lengths, integer overflow, overlapping tensors, truncation, bad types, large allocation | src/gguf.blood, gguf_portable, safetensors: bounded parsing, validated spans, explicit type/shape refusal. Native gguf_tests, gguf_endian_tests, safetensors_tests and split_inspect_tests. | Only admitted layouts executable. Arbitrary conversions and executable big-endian unsupported. Full fuzzing/sanitizers and compiler audit separate. |
| Model admission | Wrong identity, path replacement, symlink, mutation, capacity exhaustion | local_artifact/session/policy/unified: retained descriptor/stat and digest checks, nofollow regular file, checked allocation ledger/headroom, explicit refusal. Actual installed session and digest negative tests. | Hostile inode truncation can cause host fault; no sandbox or malicious-writer guarantee. |
| Tokenizer/templates | Huge vocab/merges, invalid UTF-8, special-token injection, executable template | tokenizer/lfmtokenizer/smolchat/token_api/openai_sse: bounded admitted variants, exact template policies, unsupported role/template refusal, text/byte separation and invalid UTF-8 termination. Actual three-model witness. | General Jinja, arbitrary tool/reasoning templates and plugins unsupported. Model output remains untrusted. |
| Conversion/export | Destination overwrite/symlinks, malformed header, resource exhaustion, hidden loss | gguf_merge/gguf_split_write/gguf_requant: explicit lossy permission, source digest, bounded formats, no-overwrite staging, byte readback/symlink refusal; actual split and re-quant evidence. | General converters unqualified; no hostile concurrent directory-writer defense. Conversion is not quality equivalence. |
| Plugins, drivers and ABI | Malicious native library, invalid pointer or forged length, device loss | No third-party plugin discovery/model code execution. Explicit installed OpenCL loader with fixed FFI, device/state ledger; generated ABI bounds/null/alias traps, transactional output and independent foreign consumers. | OS library search/native drivers trusted in-process; no hostile plugin sandbox or physical GPU failure evidence. Windows export aliases still fail strict gate. |
| Media | Hostile image/audio/video, SSRF, oversized decoder work | No exposed model media decoding or external URLs; native parser refuses unknown endpoint/field and size violation. | Multimodal/projector/audio/media unsupported, security review required before admission. |
| HTTP/SDK | Missing key, origin/host confusion, smuggling, slow client, remote redirects, excessive concurrency | local_http/http_cli/openai_subset/openai_sse: exact loopback, bearer, strict Host/Origin/framing, absolute deadlines, bounded input/output, serial sessions, no fallback. Real authenticated/SSE/disconnect/mutation tests. SDK only 127.0.0.1, no proxy/DNS/redirect or implicit retry. | No TLS, multi-tenant or LAN auth, admin scopes, robust rate limiter or public service certification. |
| Cache/context/catalog/profile | Stale/tampered state, path replacement, replay, sensitive data disclosure | context/profile_store/model_catalog: private opt-in files, revision/checksum, full model identity including tokenizer/template, exact digest-bound generation, atomic exclusive publication and restart evidence. | No encryption or hostile directory owner protection. Operator must control path permissions/retention. |
| Distribution | Wrong binary/model, bundled secret or executable payload, confused artifact | Pin official compiler and model digests, verify native input/output identity and manifests; no credentials or weights packaged, distinct qualification tiers, no automatic release. | Signed releases, SBOM/dependency scan and formal audit open. |

## Incident and evidence handling

Stop the affected process. Preserve exact commit/toolchain/model digest,
scope, error and minimal disposable reproduction, not prompts, secrets,
private paths or model weights. Never label a synthetic or blocked
test as a verified device run. Report privately under SECURITY.md.
Re-run applicable negative tests and genuine installed workflows before
accepting a fix. Recovery cannot overwrite/delete unrelated user files.
Future work covers platform/plugin isolation (C23-R5), fuzz/sanitizers and
signed release gates (C23-R6), broader network security (C23-R1/R2),
physical GPU failure (C11/C23-R4) and all media (C20).
