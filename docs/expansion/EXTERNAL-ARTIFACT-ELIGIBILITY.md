# External artifact eligibility (exact CPU reference scope)

`altra artifact-compatibility BASE.gguf BASE_SHA ROLE FORMAT ARTIFACT ARTIFACT_SHA`

The read-only query independently verifies each exact local artifact identity and identifies the base architecture and variant from the retained GGUF header, not its name or size. Positive eligibility requires the exact pinned TinyStories graph, complete native role/shape validation, and a second SHA-bound model snapshot checked by the same implementation used for native execution. The only positively supported roles are:

- `lora safetensors`: exact output-head F32 LoRA v1, rank 1–4, alpha 1–16, scale 0–20000bp, exact base revision and finite bounded payload.
- `separate-draft gguf`: separately stored complete Tiny model, exact semantic header/tokenizer values and tensor geometry. This is not an external draft/MTP head and no speed claim is made.

For adapter, draft-head, vision-projector, audio-projector and PLE artifacts, exact identity checking is not graph compatibility. Those roles have no admitted executable graph in the current text-only reference; they are refused, with an explicit receipt distinguishing verified identity from unchecked role geometry. Other architecture/variant/revision profiles remain ineligible for this interface. Artifact input ≤64 MiB; base identity streaming ≤64 GiB. Malformed inputs, wrong pins, unsupported argument combinations and unsafe paths return status 2 without a receipt. Well-formed exact-identity ineligible observations return status 2 and a JSON receipt. Eligible observations return status 0, not an activation ticket; execution always rechecks artifacts and runtime constraints separately. No files are written, no download or network fallback, no path-derived inferential authority.

This is a scoped C03-R5 increment only: positive independent compatibility with actual projector, external draft-head/MTP and PLE architectures remains unqualified.
