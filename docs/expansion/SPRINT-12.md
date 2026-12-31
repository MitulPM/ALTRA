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
