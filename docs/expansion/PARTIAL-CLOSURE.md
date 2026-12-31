# Partial requirement closure campaign

Fixed baseline: Sprint 28, develop `04e809c210a315cb7151aac108273faffaa2e86e` (63 accepted, **83 partial**, 34 open). Do not substitute new scope for this cohort. The authoritative status remains ACCEPTANCE.md. A row leaves the cohort only when its whole requirement is accepted on actual evidence, not when a subfeature is implemented.

| Independent work cluster | Baseline partials | IDs |
|---|---:|---|
| Model formats and quantization | 14 | C01-R5, C02-R2, C02-R3, C02-R4, C02-R5, C02-R6, C03-R2, C03-R3, C03-R4, C04-R2, C04-R4, C05-R1, C05-R2, C05-R4 |
| Tokenizer, templates and sampling | 6 | C06-R1, C06-R2, C06-R3, C07-R2, C07-R6, C08-R5 |
| Context and cache | 4 | C09-R1, C09-R2, C09-R4, C09-R6 |
| CPU, GPU and configuration | 14 | C10-R1, C10-R2, C10-R3, C10-R4, C10-R5, C10-R6, C11-R1, C11-R2, C11-R4, C12-R1, C12-R2, C12-R3, C12-R4, C12-R5 |
| Admission, optimization and tuning | 11 | C13-R2, C13-R4, C13-R5, C13-R6, C28-R1, C28-R2, C28-R3, C28-R4, C28-R5, C28-R6, C29-R3 |
| HTTP, agents, serving and SDK | 13 | C15-R3, C15-R4, C15-R5, C16-R2, C16-R3, C16-R4, C17-R2, C17-R3, C17-R4, C17-R6, C18-R1, C18-R2, C18-R4 |
| Applied inference, benchmarks and telemetry | 7 | C19-R5, C22-R1, C22-R3, C22-R4, C24-R2, C24-R3, C24-R6 |
| Safety, packaging and certification | 14 | C23-R1, C23-R4, C23-R5, C23-R6, C25-R1, C25-R2, C25-R3, C25-R4, C25-R5, C26-R1, C26-R4, C26-R5, C30-R1, C30-R2 |

Closure order: prioritize shared real runtime gates and nearby complete capabilities; advance independent integration work while physical-device or model-access gates are blocked. Track the original 83 separately from any previously OPEN row that moves to PARTIAL. Cross-platform/device/agent credentials, publication or signing are not asserted absent direct evidence or authority.

No new release, model acquisition, unsupported feature fallback or public claims are necessary to complete locally actionable work. Original v8 and 180-bundle requirements remain unchanged.
