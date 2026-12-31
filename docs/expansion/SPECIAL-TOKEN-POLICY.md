# Explicit tokenizer special-token boundaries

Use `tokenizer-info` to obtain the exact tokenizer revision, then
`tokenizer-special-policy <model> <revision> describe`, `encode model|bos|no-bos <text>`,
or `decode include|skip <IDs...>`. Every declared nonordinary token is
listed literally, including unused tokens, padding and unknown tokens.
End-of-text, end-of-turn, chat start and FIM roles are separately identified
from admitted vocabulary markers. Missing/sentinel PAD is not invented.
Raw literal controls are explicitly refused; text never adds EOS/PAD or
an implicit special token besides requested/model-default BOS. Decode
returns bytes and exact special/skipped IDs, so omission is deliberate.
Metadata-only inspection does not authenticate model weights. Existing
typed chat and Qwen FIM adapters are independent; no new FIM generation
quality, generic tokenizer or template execution is claimed.
