# Twelfth pass — portable packages and security reporting

Native CLI remains pure BLOOD. A cross-platform, build-time-only packager
assembles a deterministic unsigned archive of the exact already-built
native binary, license notices and source/build SHA256 manifests; no
Python/Node runtime, native dependency install, model weights or public
release. [Actual Linux x64 installed archive proof](../evidence/sprint-18-portable-linux.json)
builds two equal archives, verifies manifest and executable hash,
extracts into a new private disposable directory, and runs exact official
TinyStories generation. Mac/Windows hosted CPU lanes now exercise the same
portable workflow; actual gates pending.

[Threat model](../THREAT-MODEL.md) specifies assets, operator authority, trust
boundaries, actual entry-point controls and remaining risk across all
required surfaces. Unsupported media, arbitrary executable templates,
untrusted plugins, deserialization and remote model code are explicitly
not exposed by current supported paths. Fuzz/sanitizer and security audits
remain separate. C23-R3 accepted for the threat model and present controls.

A dedicated public compatibility issue form distinguishes unsupported
model/format, tokenizer/template, platform/backend, memory/config, API,
package/ABI and verified regression, requiring exact revision, artifact,
redacted reproducible commands and evidence tier. Contribution freeze and
private security reporting retained. C30-R6 accepted.

No application engine or frozen spec changes in this pass; no public
release or main branch change.

The [macOS ARM64 portable install](https://github.com/MitulPM/ALTRA/actions/runs/52922609684)
and [Windows x64 portable install](https://github.com/MitulPM/ALTRA/actions/runs/52922609682)
both passed actual native exact eight-token generation plus independent
same-binary archive reproducibility and every-file SHA. Archives
1,344,445 bytes (Mac) and 1,534,518 bytes (Win); no weights or interpreter
runtime needed. C25-R6 accepted in the qualified CPU distribution scope.
Raw receipts: [Mac](../evidence/sprint-18-portable-macos-arm64.json) and
[Windows](../evidence/sprint-18-portable-windows-x64.json).
