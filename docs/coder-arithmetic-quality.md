# Restricted code semantics witness for official Coder FIM

The publisher's exact Qwen2.5-Coder-Instruct Q8 artifact, not an
unqualified base FIM model, is admitted through the existing explicit
native FIM route. Three predeclared synthetic functions have four
input/output examples each. The test evaluates actual generated
insertion text and independently generated pinned b13368 comparator
text, with unchanged PSM tokens, greedy CPU configuration, exact
output IDs and genuine terminal model stop separately recorded.

Generated source is parsed as AST data, never executed as arbitrary
Python and never passed to shell or tools. One function, exact
parameters, one integer return expression, allowlisted arithmetic
operations, small bounded values and a fixed AST size are the only
admitted semantics. Imports, arbitrary calls, attributes, loops,
lambdas, indexing and all file/network/process access are refused.
The interpreter and nine hostile shape refusals run independently
of ALTRA. Code correctness is tested over finite predeclared examples,
not proven for all inputs. Failures and incomplete generation are
retained; this neither certifies arbitrary code execution nor broad
coding-agent quality. The separate original task and LP failures
remain visible.

Run tests/verify_coder_arithmetic_quality.py with --binary,
--binary-sha, --server (pinned llama.cpp b13368), --model (exact
official Coder GGUF), and --output (new JSON receipt).
