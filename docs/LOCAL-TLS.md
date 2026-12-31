# Optional authenticated local TLS transport

ALTRA runs offline by default, with no telemetry or cloud fallback. The native
BLOOD HTTP service listens on numeric IPv4 loopback only; every route requires
its own local bearer. There is no built-in TLS, automatic certificate
generation, remote listener, or hidden proxy.

For a program that needs authenticated TLS even on the same machine, use the
optional `scripts/altra_tls_proxy.py` relay. It uses CPython's standard `ssl`
module and installed OpenSSL for TLS, not custom cryptography or a new HTTP
parser. Linux and Python 3.11+ with TLS 1.3 support are required. This is
separately launched operations tooling, not an engine dependency.

## Explicit setup

Supply your own local server certificate chain and matching private key, plus
the CA certificate that authorizes client certificates. Keep the CA signing key
offline. The server certificate must match the TLS hostname/IP used by the
client; for the example below its SAN must include IP 127.0.0.1. Client
certificates require the client authentication EKU. Keep the server key and
certificate directory owner-controlled; no key symlink or group/world-readable
key is accepted. A password-protected server key is not supported by this
noninteractive example.

1. Start the native engine normally with a random local bearer:

   ```sh
   export ALTRA_HTTP_TOKEN="$(openssl rand -hex 32)"
   ./altra serve-local /absolute/verified/stories15M-q8_0.gguf 8080 64
   ```

2. In a separate local terminal start the opt-in relay:

   ```sh
   python3 scripts/altra_tls_proxy.py \
     --listen-port 8443 --upstream-port 8080 \
     --server-cert /private/server-chain.pem \
     --server-key /private/server.key \
     --client-ca /private/trusted-client-ca.pem \
     --max-connections 64
   ```

   The relay accepts TLS 1.3 only, requires a client certificate chained to the
   explicitly supplied CA, and does not load other client trust roots. Failed
   TLS handshakes never connect to the native backend. The relay itself does
   not accept or store bearer secrets.

3. Call it with both credentials: verify the server using your trusted
   server CA and present the authorized client certificate/private key.
   The exact native Host header is preserved, including its original backend
   port. Do not use `--insecure` or turn off client/server verification.

   ```sh
   printf 'header = "Authorization: Bearer %s"\n' "$ALTRA_HTTP_TOKEN" |
     curl --config - --fail --noproxy '*' \
       --cacert /private/trusted-server-ca.pem \
       --cert /private/client-chain.pem --key /private/client.key \
       --header 'Host: 127.0.0.1:8080' \
       https://127.0.0.1:8443/health
   ```

The native server still checks the bearer, exact Host, declared body length,
origin, request bounds, selected model identity, and endpoint rules. No
credential is injected, rewritten, removed, or logged by the relay. Native
JSON and SSE bytes are relayed incrementally without interpreting protocol
events. A TLS peer disconnect closes the native loopback connection and
propagates its existing cancellation boundary.

## Scope and safeguards

- Both listener and target are hardcoded numeric 127.0.0.1; no DNS lookup,
  nonloopback binding, alternate upstream, downgrade, external request,
  telemetry, certificate provisioning or remote exposure is enabled.
- One accepted tunnel at a time, finite connection cap (1–1024), 5s TLS
  handshake and upstream-connect limits, 45s tunnel deadline and 2s shutdown.
  Standard asyncio flow control bounds buffers; a 64 KiB client byte ceiling
  and 2 MiB response ceiling provide additional transport containment. Native
  HTTP retains its stricter request limits. No detached inference or automatic
  retry on relay failure.
- TLS terminates at the relay: traffic between relay and native engine is
  ordinary loopback HTTP. This is not protection against a compromised local
  administrator, process or CA. The engine remains a same-machine bearer
  service; other local clients with the bearer can reach its HTTP listener.
- No production nonloopback/private-network deployment or public-service
  hardening is asserted. To expose the engine beyond the machine, a separately
  approved, audited reverse proxy and access-control configuration, actual
  endpoint qualification, and operational review would be required. The
  supplied relay does not have a bind-host option and rejects such attempts.

## Actual qualification

`python3 tests/verify_tls_proxy.py /absolute/altra /absolute/stories15M-q8_0.gguf`
generates two disposable CAs/leaf certificates locally using the installed
OpenSSL CLI, exercises an actual pinned native TinyStories service through the
relay, and deletes the certificate directory. The test verifies both OS
listener addresses, wrong/missing client certificate, wrong server CA and
hostname, TLS 1.2/plaintext refusal, insecure key/nonloopback config refusal,
native bearer/Host/origin enforcement, actual greedy generation parity, live
SSE before native completion, and TLS disconnect propagation with next-request
health. This is a local integration witness, not an externally deployed
service.

Primary TLS references: [Python ssl](https://docs.python.org/3/library/ssl.html)
and [OpenSSL TLS introduction](https://docs.openssl.org/3.5/man7/ossl-guide-tls-introduction/).
