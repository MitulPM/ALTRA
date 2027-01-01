#!/usr/bin/env python3
"""Whole official Qwen BF16 -> disposable official CPU NF4 state -> native GGUF.

Offline only: caller supplies exact source, locked oracle and pinned comparator.
No remote code, model download, weights in receipts, or upstream NF4 claim.
Every matrix is independently reconstructed; original unquantized roles survive.
"""
import argparse
import hashlib
import json
import math
import mmap
import re
import secrets
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import bitsandbytes as bnb
import numpy as np
import torch
from verify_dense_reference_score import BASE, FLAGS, identity
from verify_gguf_defensive_admission import enc, parse
from verify_hf_qwen_full import PINS, REV, ROLES, source_identity

CODES = np.array([-1.0, -0.6961928009986877, -0.5250730514526367,
 -0.39491748809814453, -0.28444138169288635, -0.18477343022823334,
 -0.09105003625154495, 0.0, 0.07958029955625534, 0.16093020141124725,
 0.24611230194568634, 0.33791524171829224, 0.44070982933044434,
 0.5626170039176941, 0.7229568362236023, 1.0], dtype='<f4')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def canonical(obj):
    return json.dumps(obj, separators=(',', ':'), sort_keys=True).encode()


def prepare(source, checkpoint, work, receipt, save):
    """Stream a real complete state dict; memory bounded by one matrix."""
    header = {}
    records = []
    payload = work / 'payload.tmp'
    offset = 0
    with source.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as raw, payload.open('xb') as sink:
        base = 8 + struct.unpack_from('<Q', raw)[0]
        original = json.loads(raw[8:base]); original.pop('__metadata__', None)
        assert set(original) == set(ROLES)

        def put(name, dtype, shape, data):
            nonlocal offset
            assert name not in header
            header[name] = dict(dtype=dtype, shape=list(shape), data_offsets=[offset, offset + len(data)])
            sink.write(data); offset += len(data)

        for name, (target, shape) in sorted(ROLES.items()):
            t = original[name]
            a, b = t['data_offsets']
            assert t['dtype'] == 'BF16' and t['shape'] == list(shape) and b-a == math.prod(shape)*2
            data = raw[base+a:base+b]
            row = dict(source=name, target=target, shape=list(shape), original_bf16_sha256=digest(data), values=math.prod(shape))
            if name == 'model.embed_tokens.weight' or len(shape) == 1:
                put(name, 'BF16', shape, data)
                expected = data if len(shape) == 2 else (np.frombuffer(data, '<u2').astype('<u4') << 16).tobytes()
                row.update(kind='preserved-bf16' if len(shape) == 2 else 'lossless-vector', expected_sha256=digest(expected))
            else:
                values = (np.frombuffer(data, '<u2').astype('<u4') << 16).view('<f4').reshape(shape)
                assert np.isfinite(values).all()
                packed, state = bnb.functional.quantize_nf4(torch.from_numpy(values.copy()), blocksize=64, compress_statistics=False, quant_storage=torch.uint8)
                assert not state.nested and state.dtype == torch.float32 and state.blocksize == 64
                assert packed.shape == (math.prod(shape)//2, 1)
                assert state.absmax.shape == (math.prod(shape)//64,)
                assert state.code.numpy().tobytes() == CODES.tobytes()
                official = bnb.functional.dequantize_nf4(packed, state).contiguous().numpy()
                q = packed.numpy().reshape(-1)
                indexes = np.empty(q.size*2, np.uint8); indexes[::2] = q >> 4; indexes[1::2] = q & 15
                independent = (CODES[indexes] * np.repeat(state.absmax.numpy(), 64)).reshape(shape)
                assert np.array_equal(official.view('<u4'), independent.view('<u4')), name
                state_dict = {name: packed, **{name+'.'+k: v for k, v in state.as_dict(packed=True).items()}}
                assert set(state_dict) == {name, name+'.absmax', name+'.quant_map', name+'.quant_state.bitsandbytes__nf4'}
                for key, tensor in sorted(state_dict.items()):
                    tensor = tensor.contiguous().cpu()
                    put(key, {torch.uint8: 'U8', torch.float32: 'F32'}[tensor.dtype], tensor.shape, tensor.numpy().tobytes())
                row.update(kind='nf4', expected_sha256=digest(independent.tobytes()), official_dequant_sha256=digest(official.tobytes()), packed_sha256=digest(packed.numpy().tobytes()), absmax_sha256=digest(state.absmax.numpy().tobytes()))
            records.append(row)
            receipt['prepared_roles'] = len(records)
            if len(records) % 30 == 0:
                save()
    assert len(header) == 794 and len(records) == 290
    h = canonical(header); h += b' ' * (-len(h) % 8)
    assert len(h) < 256*1024
    with checkpoint.open('xb') as out, payload.open('rb') as inp:
        out.write(struct.pack('<Q', len(h))); out.write(h); shutil.copyfileobj(inp, out, 1024*1024)
    payload.unlink()
    receipt.update(checkpoint_sha256=sha(checkpoint), checkpoint_bytes=checkpoint.stat().st_size, tensors=records, official_cpu_vs_independent_all_exact=True)
    save()
    return records


def check_output(output, checkpoint, records, bundle_sha, metadata_dir):
    with output.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        md, ts, _, _, base, _ = parse(raw)
        assert len(md) == 30 and set(ts) == {v[0] for v in ROLES.values()}
        assert md['altra.import.scope'][:2] == (8, enc(8, 'full-owner-pinned-nf4-f32-tied'))
        assert md['altra.import.hf_source_sha256'][:2] == (8, enc(8, bundle_sha))
        for row in records:
            dims, code, off = ts[row['target']]
            assert dims == tuple(reversed(row['shape'])) and code == (30 if row['kind'] == 'preserved-bf16' else 0)
            n = row['values'] * (2 if code == 30 else 4)
            row['native_sha256'] = digest(raw[base+off:base+off+n])
            assert row['native_sha256'] == row['expected_sha256'], row['source']
        cfg = json.loads((metadata_dir/'config.json').read_bytes())
        tok = json.loads((metadata_dir/'tokenizer.json').read_bytes())
        tc = json.loads((metadata_dir/'tokenizer_config.json').read_bytes())
        pieces = [None]*cfg['vocab_size']
        for s, i in tok['model']['vocab'].items(): pieces[i] = s
        for t in tok['added_tokens']: pieces[t['id']] = t['content']
        for i in range(151665, len(pieces)): pieces[i] = f'[PAD{i}]'
        types = [1 if i<151643 else 5 if i>=151665 else 4 if i in (151657,151658) else 3 for i in range(len(pieces))]
        expected = {'tokenizer.ggml.tokens': (9, (8, pieces)), 'tokenizer.ggml.merges': (9, (8, tok['model']['merges'])), 'tokenizer.ggml.token_type': (9, (5, types)), 'tokenizer.chat_template': (8, tc['chat_template'])}
        for key, (code, value) in expected.items(): assert md[key][:2] == (code, enc(code, value)), key
    assert len({r['packed_sha256'] for r in records if r['kind']=='nf4'}) == 168
    return dict(native_roles=len(ts), quantized_matrices=168, preserved_vectors=121, preserved_bf16_tied_embedding=True, exact_values=sum(r['values'] for r in records), tokenizer_arrays_and_verbatim_template=True, all_roles_independent_exact=True)


def reference(server, output, cases, save):
    with tempfile.TemporaryFile() as log:
        sock = socket.socket(); sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]; sock.close()
        key = secrets.token_hex(32)
        proc = subprocess.Popen([server, '-m', output, '--host', '127.0.0.1', '--port', str(port), '--api-key', key, *FLAGS], stdout=log, stderr=log)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def get(path, data=None):
            req = urllib.request.Request(f'http://127.0.0.1:{port}'+path, data=None if data is None else json.dumps(data).encode(), headers={'Authorization': 'Bearer '+key, 'Content-Type': 'application/json'})
            with opener.open(req, timeout=180) as f: return json.load(f)
        try:
            for _ in range(180):
                if proc.poll() is not None:
                    log.seek(0); raise RuntimeError(log.read()[-3000:].decode(errors='replace'))
                try:
                    if get('/health').get('status') == 'ok': break
                except OSError: time.sleep(1)
            else: raise RuntimeError('comparator timeout')
            for row in cases:
                row['reference_ids'] = get('/completion', {**BASE, 'prompt': row['ids'], 'n_predict': 2})['tokens']
                row['exact'] = row['native_ids'] == row['reference_ids']; save()
        finally:
            proc.terminate()
            try: proc.wait(timeout=15)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['binary', 'bundle', 'server', 'work', 'output']: p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--source-revision', required=True)
    a = p.parse_args()
    assert re.fullmatch('[0-9a-f]{40}', a.source_revision)
    assert bnb.__version__ == '0.51.0' and torch.__version__ == '2.16.0+cpu'
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    a.work.mkdir(mode=0o700)
    r = dict(schema=1, source_revision=a.source_revision, publisher_revision=REV, source_pins=source_identity(a.bundle), bitsandbytes=bnb.__version__, torch=torch.__version__, numpy=np.__version__, device='cpu', blocksize=64, nested=False, state_dtype='float32', runtime_dependencies_added=False, qualification='hold', scope='complete disposable NF4 checkpoint derived from exact official BF16 source; not a publisher NF4 release', cases=[])
    def save(): a.output.write_text(json.dumps(r, indent=2, sort_keys=True)+'\n')
    save()
    src = a.work/'checkpoint.safetensors'; out = a.work/'converted.gguf'
    rows = prepare(a.bundle/'model.safetensors', src, a.work, r, save)
    r['binary_sha256'] = sha(a.binary); r['reference'] = identity(a.server); save()
    bundle_sha = sha(src)
    base = [src, bundle_sha, a.bundle/'config.json', a.bundle/'tokenizer.json', a.bundle/'tokenizer_config.json']
    def call(command, *args, ok=True, timeout=1200):
        q = subprocess.run([a.binary, command, *map(str, args)], capture_output=True, timeout=timeout)
        assert (q.returncode==0)==ok, (command, q.returncode, q.stderr[-1000:], q.stdout[-1000:])
        if not ok: assert q.returncode==2 and not q.stdout
        return q.stdout
    r['native'] = json.loads(call('nf4-convert-full', *base, out, 2*1024**3))
    assert not r['native']['publisher_source_identity_verified'] and not r['native']['generation_qualified']
    assert r['native']['sha256'] == sha(out)
    r['payload'] = check_output(out, src, rows, bundle_sha, a.bundle); save()
    refusals = []
    def refuse(label, command, *args):
        call(command, *args, ok=False); refusals.append(label)
    refused = a.work/'refused.gguf'
    refuse('wrong bundle digest', 'nf4-convert-full', src, '0'*64, *base[2:], refused, 2*1024**3)
    refuse('output budget', 'nf4-convert-full', *base, refused, 1024)
    refuse('no overwrite', 'nf4-convert-full', *base, out, 2*1024**3)
    refuse('ordinary generation held', 'llama-run-ids', out, 128, 1, 'scalar', 9707)
    refuse('wrong output digest', 'nf4-run-ids', *base, out, '0'*64, 128, 1, 9707)
    refuse('context bound', 'nf4-run-ids', *base, out, sha(out), 129, 1, 9707)
    # Actual complete malformed checkpoints with caller digests matching each
    # mutation: rejection must come from semantics, not a stale identity pin.
    with src.open('r+b') as f:
        baseoff = 8+struct.unpack('<Q', f.read(8))[0]; f.seek(8); head = json.loads(f.read(baseoff-8))
        prefix = 'model.layers.0.self_attn.q_proj.weight'
        mutations = [
            ('nonstandard codebook', prefix+'.quant_map', 0, struct.pack('<f', -0.9)),
            ('NaN scale', prefix+'.absmax', 0, struct.pack('<f', float('nan'))),
            ('negative zero scale', prefix+'.absmax', 0, struct.pack('<I', 0x80000000)),
            ('nonfinite preserved vector', 'model.norm.weight', 0, struct.pack('<H', 0x7f80)),
        ]
        for label, name, off, replacement in mutations:
            at = baseoff+head[name]['data_offsets'][0]+off; f.seek(at); old = f.read(len(replacement))
            try:
                f.seek(at); f.write(replacement); f.flush()
                refuse(label, 'nf4-convert-full', src, sha(src), *base[2:], refused, 2*1024**3)
                assert not refused.exists()
            finally:
                f.seek(at); f.write(old); f.flush()
        state = prefix+'.quant_state.bitsandbytes__nf4'; start, end = head[state]['data_offsets']; f.seek(baseoff+start); original_state = f.read(end-start)
        for label, before, after in [('wrong state dtype', b'float32', b'float16'), ('wrong quant type', b'nf4', b'fp4'), ('wrong block size', b'64', b'32'), ('nested state marker', b'blocksize', b'nested_at')]:
            assert before in original_state
            replacement = original_state.replace(before, after, 1); assert len(replacement)==len(original_state)
            try:
                f.seek(baseoff+start); f.write(replacement); f.flush()
                refuse(label, 'nf4-convert-full', src, sha(src), *base[2:], refused, 2*1024**3)
                assert not refused.exists()
            finally:
                f.seek(baseoff+start); f.write(original_state); f.flush()
        # Rename one packed role in-place without changing header length.
        f.seek(8); old_header = f.read(baseoff-8)
        replacement = old_header.replace((prefix+'.absmax').encode(), (prefix+'.absmay').encode(), 1)
        assert replacement != old_header and len(replacement) == len(old_header)
        try:
            f.seek(8); f.write(replacement); f.flush()
            refuse('missing expected and extra unknown role', 'nf4-convert-full', src, sha(src), *base[2:], refused, 2*1024**3)
            assert not refused.exists()
        finally:
            f.seek(8); f.write(old_header); f.flush()
    assert sha(src) == bundle_sha and not refused.exists()
    r['refusals'] = refusals; save()
    for ids in [[9707], [785,6722,315,9625,374], [16,488,220,16,284]]:
        got = [int(x) for x in call('nf4-run-ids', *base, out, sha(out), 128, 2, *ids).splitlines()]
        assert 0 < len(got) <= 2 and all(0 <= n < 151936 for n in got)
        r['cases'].append(dict(ids=ids, native_ids=got)); save()
    reference(a.server, out, r['cases'], save)
    assert source_identity(a.bundle) == PINS and sha(src) == bundle_sha and sha(out) == r['native']['sha256']
    r['source_unchanged'] = True
    r['qualification'] = 'pass' if all(x['exact'] for x in r['cases']) else 'hold'
    save(); print(json.dumps({k:v for k,v in r.items() if k!='tensors'}, sort_keys=True))
    return 0 if r['qualification']=='pass' else 2


if __name__ == '__main__':
    raise SystemExit(main())
