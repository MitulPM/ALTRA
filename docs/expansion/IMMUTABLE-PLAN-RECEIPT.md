# Immutable explainable CPU plan receipts (C13-R3)

The stable native plan identity binds the exact model SHA-256, exact
executable SHA-256 and BLOOD toolchain pin, observed Linux CPU hardware class
(including affinity, kernel, cgroup resource limits), requested context,
workers, arithmetic mode, output limit, prompt token count and effective CPU
worker budget. CPU uses no accelerator driver; GPU driver, VRAM and actual
residency are explicitly unknown; no accelerator allocation is promised.
The receipt exposes model, state, scratch and headroom allocations, estimated
total and reasons. This is a conservative estimate, not a kernel execution
or numerical/driver qualification.

Use the author-published model digest and an explicit request. For example
on the pinned TinyStories model with one input token and three output tokens:

```sh
altra plan-receipt /private/model.gguf MODEL_SHA 128 1 scalar 3 1 > /private/new-plan.json
sha256sum /private/new-plan.json
altra plan-check /private/new-plan.json RECEIPT_SHA /private/model.gguf MODEL_SHA 128 1 scalar 3 1
altra plan-run /private/new-plan.json RECEIPT_SHA /private/model.gguf MODEL_SHA 128 1 scalar 3 1 1
```

The five numeric/mode request arguments are context, requested workers,
mode, maximum output tokens and input token count. The last argument of
plan-run is one token ID, with additional IDs allowed only if the count
matches the approved plan. Actual prompt content/IDs are deliberately not
stored because they are not used by the allocation estimate. The ordinary
native generator still checks model, token IDs, admission and arithmetic
semantics; no fallback is selected by the receipt.

The machine-readable receipt contains a deterministic SHA-256 over the
canonical nested plan; an independently trusted SHA-256 over the full
receipt is required to check or run it. The prior available-memory
observation is not part of the stable plan ID because availability changes
over time. Reuse recomputes the canonical plan and all identities, checks
the exact supplied receipt bytes, refuses a plan which did not fit at
creation, and checks **current** available upper-bound memory. The check
command returns a fresh receipt with the same plan ID and refreshed
availability. Unknown availability emits null and refuses fit. Estimated
total gives the required conservative RAM budget; if unavailable or
insufficient, choose a separate explicit smaller context/model or free
resources rather than silently changing settings. New output should go to
a fresh file (use shell noclobber where preservation matters).

CPU only. Tiny reference, dense LFM and admitted experimental single-file
Llama/Qwen graph planning reuse existing native fit contracts. Unsupported
ordinary model families, unknown device identity, MoE resident graph
planning, incompatible modes and unqualified accelerator placement refuse.
No universal GPU driver support claim and no actual physical device
qualification: those are separate requirements. Plan integrity is
content-addressed, not an authenticity signature. It cannot stop a hostile
OS from changing state during execution; ordinary admission and retained
model validation still apply. The actual narrow receipt witness is
TinyStories, not every family. No raw host identifiers, credentials or
path/prompt fields are persisted.

Independent verification:
```sh
python3 tests/verify_plan_receipt.py /absolute/altra /absolute/stories15M-q8_0.gguf
```
