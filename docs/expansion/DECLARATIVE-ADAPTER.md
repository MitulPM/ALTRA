# Declarative metadata adapter ABI v1

A local extension module is an explicit, bounded declarative artifact, not a shell command or executable plugin:

```
ALTRA_ADAPTER_V1:gguf-scalar-metadata-projection
id=inventory
field=architecture:general.architecture
field=context:llama.context_length
```

Use `extension-adapter-register ABSOLUTE_MANIFEST TRUSTED_SHA` to validate the ABI and fields; it does not mutate a registry or execute anything. `extension-adapter-run MANIFEST SHA MODEL MODEL_SHA TIMEOUT_MS` runs exactly the Linux kernel-resolved current ALTRA executable in a separate child process, with scrubbed environment, bounded request, output and timeout. The worker uses the existing native typed GGUF metadata parser, validates retained model identity against caller-selected SHA, and emits only the requested scalar data under explicit aliases. The parent independently validates ABI, artifact and model SHA, aliases and typed protocol before returning output; a failed child, invalid response, timeout, changed manifest, unknown ABI or unsupported metadata refuses without fallback. No implicit discovery, model-initiated command, dynamic loading, arbitrary executable or network path is provided.

The module expresses a genuine API projection without copying model/runtime/format code. It is not a security attestation of a third-party manifest, nor a filesystem confidentiality sandbox. The fixed trusted worker is separate process isolation; executable plugins, generalized format conversion, architecture/backends, untrusted code sandbox and non-Linux worker support are not implemented by this adapter.

`extension-adapter-probe death|timeout|invalid` runs fixed diagnostic children to demonstrate abrupt process death, bounded deadline and malformed response rejection without killing the parent or falling back. The internal probe worker has no arbitrary action or file arguments. The parent reports these separate controlled results; the ordinary adapter never invokes the probes.

## Explicit installed catalog and second format

`extension-catalog-init NEW_PRIVATE_DIR` initializes a marked private directory. `extension-catalog-install DIR MANIFEST TRUSTED_SHA` copies a validated manifest into an immutable content-addressed `id.sha.adapter` file with private mode, durable no-replace publish and readback verification. `extension-catalog-list DIR` verifies only explicitly installed files, exact digest/id/ABI and directory identity; unknown or corrupted entries refuse. `extension-catalog-run DIR ID SHA MODEL MODEL_SHA TIMEOUT_MS` resolves an exact revision and uses the same isolated worker, never picks latest or downloads a plugin. Owner may keep multiple versions side by side; no implicit overwrite, deletion, automatic scanning or activation.

A second declarative module uses `ALTRA_ADAPTER_V1:safetensors-structure-projection`. Its allowed source fields are `tensor_count`, `metadata_count`, `payload_bytes`, and `data_offset`; aliases remain caller-selected. The worker reuses the existing native safetensors structural reader, validates exact retained file SHA and header before/after, and emits typed decimal strings. This qualifies a structural API adapter for a second existing format, not safetensors inference, a new parser, arbitrary executable plugin or dynamic backend.
