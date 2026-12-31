# Security policy

ALTRA is a research-stage local inference engine. There is not yet a supported engine release or production-use guarantee. We welcome good-faith security reports even while external contributions are closed.

## Supported versions

No releases are currently designated as supported. Report issues against the exact public commit or future tagged version that you tested.

## Report privately

Use GitHub's [security advisories page](https://github.com/MitulPM/ALTRA/security/advisories) and the **Report a vulnerability** option if available. If private vulnerability reporting has not been enabled, open a non-sensitive issue asking for a private security contact; do not disclose the vulnerability publicly in that issue.

Include the affected revision, vulnerability class, environment, minimal reproduction, expected and observed behavior, potential impact and any mitigations. Use disposable model data. Do not attach credentials, private model files or real conversation history.

Please allow maintainers an opportunity to investigate before publicly disclosing actionable details. No bug bounty is offered; no response deadline is promised.

## Security boundaries

See the [development threat model](docs/THREAT-MODEL.md) for exact entry-point controls, evidence and unqualified risks.

- Treat model metadata, packed tensors, file lengths, shapes and offsets as untrusted inputs; validate bounds, integer arithmetic and supported formats before use.
- Model files are immutable. Budget RAM/VRAM allocations and protect in-flight device buffers and transaction state.
- Do not bypass operating-system or hardware protections, require root for ordinary execution, or log private prompts by default.
- BLOOD is pre-alpha; its upstream cryptography and TLS are unaudited. ALTRA will not rely on those facilities for production security.
- Third-party code, model and dependency licenses and security assumptions must be reviewed before integration.

The [code of conduct](CODE_OF_CONDUCT.md) applies to public interactions; the contribution freeze does not prevent responsible vulnerability disclosure.
