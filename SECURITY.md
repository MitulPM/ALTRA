# Security

ALTRA is a planning-stage local inference research project. No release or supported production version exists.

Do not place model files, private prompts, secrets, access tokens or identifiable benchmark traces in commits or issues. Report security concerns privately to the repository owner. Do not publish exploit details against unreleased code.

The pinned BLOOD pre-alpha toolchain warns that cryptography and TLS are unaudited; ALTRA will not rely on them for production security. Future implementation must validate model file bounds, preserve immutable weights, check foreign-resource ownership and reject unsupported execution paths.
