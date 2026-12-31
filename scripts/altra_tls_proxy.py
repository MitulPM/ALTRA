#!/usr/bin/env python3
"""Explicit local TLS 1.3 transport for ALTRA; TLS via CPython/OpenSSL.

Not an HTTP parser, public proxy, authentication bypass, or engine dependency.
Only one loopback peer/tunnel is processed at a time; bearer remains mandatory
in the native server. No automatic certificate creation/loading or networking.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import socket
import ssl
import stat
import sys

HOST = "127.0.0.1"
HANDSHAKE_SECONDS = 5
IDLE_SECONDS = 60
TUNNEL_SECONDS = 45
SHUTDOWN_SECONDS = 2
BUFFER = 16 * 1024
CHUNK = 4096
MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 2 * 1024 * 1024

def bounded(value, low, high):
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("integer required") from None
    if not low <= n <= high or str(n) != value:
        raise argparse.ArgumentTypeError(f"integer must be within {low}..{high}")
    return n

def regular(path, private=False):
    """Reject symlinks, nonfiles and group/world-readable private keys."""
    p = Path(path)
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("certificate/key input is not a regular file")
    if private and (st.st_uid != os.geteuid() or st.st_mode & 0o077):
        raise ValueError("server private key must be owner-only")
    return str(p)

def tls_context(args):
    if not ssl.HAS_TLSv1_3:
        raise ValueError("installed OpenSSL lacks TLS 1.3")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    # No system roots, no fallback certificates: explicit client CA only.
    ctx.load_verify_locations(cafile=regular(args.client_ca))
    ctx.load_cert_chain(regular(args.server_cert), regular(args.server_key, private=True), password=lambda: b"")
    ctx.options |= ssl.OP_NO_COMPRESSION
    # No resumption that obscures fresh client certificate authentication.
    ctx.num_tickets = 0
    ctx.set_alpn_protocols(["http/1.1"])
    return ctx

async def close(writer):
    if writer is None:
        return
    writer.close()
    try:
        await asyncio.wait_for(writer.wait_closed(), SHUTDOWN_SECONDS)
    except (OSError, ssl.SSLError, asyncio.TimeoutError, ConnectionError):
        writer.transport.abort()

async def copy(reader,writer,limit):
    total = 0
    while True:
        data = await reader.read(CHUNK)
        if not data:
            return total
        total += len(data)
        if total > limit:
            raise ValueError("transport byte ceiling exceeded")
        writer.write(data)
        # Backpressure is applied through the standard transport, not an
        # unbounded queue or collecting a complete model response.
        await writer.drain()

async def tunnel(client, ctx, upstream):
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader(limit=BUFFER)
    protocol = asyncio.StreamReaderProtocol(reader)
    downstream = None
    backend = None
    tasks = []
    try:
        # Handshake first. Invalid/absent client certificates cannot reach
        # the backend or consume an engine connection.
        transport, _ = await loop.connect_accepted_socket(
            lambda: protocol, client, ssl=ctx,
            ssl_handshake_timeout=HANDSHAKE_SECONDS,
            ssl_shutdown_timeout=SHUTDOWN_SECONDS,
        )
        downstream = asyncio.StreamWriter(transport, protocol, reader, loop)
        transport.set_write_buffer_limits(high=BUFFER, low=CHUNK)
        tls = downstream.get_extra_info("ssl_object")
        if tls is None or tls.version() != "TLSv1.3" or not tls.getpeercert():
            raise ValueError("verified TLS 1.3 peer required")
        backend_reader, backend = await asyncio.wait_for(
            asyncio.open_connection(HOST, upstream, limit=BUFFER, family=socket.AF_INET),
            HANDSHAKE_SECONDS,
        )
        backend.transport.set_write_buffer_limits(high=BUFFER, low=CHUNK)
        tasks = [asyncio.create_task(copy(reader,backend,MAX_REQUEST_BYTES)),
                 asyncio.create_task(copy(backend_reader,downstream,MAX_RESPONSE_BYTES))]
        done, _ = await asyncio.wait(tasks, timeout=TUNNEL_SECONDS, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            raise asyncio.TimeoutError
        for task in done:
            task.result()
    except (OSError, ssl.SSLError, asyncio.TimeoutError, ConnectionError, ValueError):
        # Logs never contain certificate subjects, keys, bearer, payload or
        # exception strings. No alternate upstream or plaintext downgrade.
        return False
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        # Close upstream first: a TLS peer disconnect propagates to native
        # boundary cancellation instead of leaving an inference running.
        await close(backend)
        await close(downstream)
        if downstream is None:
            client.close()
    return True

async def serve(args):
    ctx = tls_context(args)
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind((HOST,args.listen_port))
        listener.listen(4)
        listener.setblocking(False)
        selected = listener.getsockname()[1]
        if selected == args.upstream_port:
            raise ValueError("upstream and relay ports must differ")
        print(json.dumps({"schema":1,"status":"ready","listen_host":HOST,"listen_port":selected,
                          "upstream_host":HOST,"upstream_port":args.upstream_port,
                          "tls":"1.3","client_certificate_required":True,"native_bearer_preserved":True,
                          "concurrent_tunnels":1,"max_connections":args.max_connections}),flush=True)
        accepted = 0
        forwarded = 0
        while accepted < args.max_connections:
            try:
                client, address = await asyncio.wait_for(loop.sock_accept(listener),IDLE_SECONDS)
            except asyncio.TimeoutError:
                break
            accepted += 1
            if address[0] != HOST:
                client.close()
                continue
            if await tunnel(client,ctx,args.upstream_port):
                forwarded += 1
        print(json.dumps({"schema":1,"status":"stopped","accepted":accepted,
                          "completed_tunnels":forwarded}),flush=True)

def main():
    p = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument("--listen-port",type=lambda x:bounded(x,0,65535),required=True)
    p.add_argument("--upstream-port",type=lambda x:bounded(x,1,65535),required=True)
    p.add_argument("--server-cert",required=True)
    p.add_argument("--server-key",required=True)
    p.add_argument("--client-ca",required=True)
    p.add_argument("--max-connections",type=lambda x:bounded(x,1,1024),required=True)
    args=p.parse_args()
    if args.listen_port and args.listen_port==args.upstream_port:
        p.error("upstream and relay ports must differ")
    if sys.platform!="linux" or sys.version_info<(3,11):
        p.error("relay requires Linux and Python 3.11 or newer")
    try:
        asyncio.run(serve(args))
    except (OSError,ssl.SSLError,ValueError):
        print("ALTRA TLS relay refused setup or transport.",file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
