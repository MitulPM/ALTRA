# Development setup

Initial experimental language: [BLOOD](https://blood-lang.org/), pinned v0.0.28. Target Linux x86-64 with a qualified Clang toolchain and one actual GPU backend.

Before implementation, inspect the upstream release checksum and bundled skill; record compiler and backend versions. The project does not have an ALTRA install command or released executable yet.

Use branch-level work with explicit requirement IDs and baseline commit. Establish correct reference execution before optimizing; scope work to a reproducible increment. Test actual compiled behavior and native GPU execution where relevant, not only pseudocode. Maintain the acceptance criteria and report limitations.

See [development conventions](https://github.com/MitulPM/ALTRA/blob/main/docs/DEVELOPMENT.md), [governance](https://github.com/MitulPM/ALTRA/blob/main/GOVERNANCE.md) and [contribution policy](https://github.com/MitulPM/ALTRA/blob/main/CONTRIBUTING.md). External contributions are closed.
