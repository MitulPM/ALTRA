#!/usr/bin/env python3
"""Explicit SHA-pinned ALTRA portable installation; never part of inference."""
import argparse, hashlib, io, json, os, platform, re, shutil, stat, sys, urllib.parse, urllib.request, zipfile
from pathlib import Path, PurePosixPath

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_MEMBER = 64 * 1024 * 1024
MAX_TOTAL = 70 * 1024 * 1024
SHA = re.compile(r"[0-9a-f]{64}\Z")
TARGETS = {("Linux", "x86_64"): "linux-x64", ("Linux", "aarch64"): "linux-arm64", ("Darwin", "arm64"): "macos-arm64", ("Windows", "AMD64"): "windows-x64"}
NOTICES = {"llama.cpp-MIT.txt", "BLOOD-MIT.txt", "BLOOD-THIRD-PARTY-NOTICES.md", "BLOOD-UNICODE-LICENSE.txt", "Arm-Optimized-Routines-LICENSE.txt"}

def digest(data): return hashlib.sha256(data).hexdigest()
def require(condition, reason):
    if not condition: raise ValueError(reason)

def plain_path(path, *, final_missing=False):
    p = Path(os.path.abspath(path))
    if final_missing:
        require(not os.path.lexists(p), "destination already exists")
        nodes = [p.parent, *p.parent.parents]
    else:
        nodes = [p, *p.parents]
    for node in nodes:
        s = node.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0), "no symlink or reparse path")
    return p

def bounded_read(stream):
    data = stream.read(MAX_ARCHIVE + 1)
    require(0 < len(data) <= MAX_ARCHIVE, "archive outside size bound")
    return data

def approved_url(url, *, redirect=False):
    p = urllib.parse.urlsplit(url)
    require(p.scheme == 'https' and p.username is None and p.password is None and p.port is None and not p.fragment, "HTTPS without credentials required")
    if redirect:
        require(p.hostname == 'release-assets.githubusercontent.com', "unapproved download redirect")
    else:
        require(p.hostname == 'github.com' and p.path.startswith('/MitulPM/ALTRA/releases/download/') and not p.query and len(p.path.split('/')) == 7 and p.path.endswith('.zip'), "expected explicit ALTRA release asset URL")
    return url

class GuardedRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 1
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        approved_url(newurl, redirect=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def acquisition(source, network):
    if network:
        approved_url(source)
        # No ambient HTTP proxy or credentials. Default TLS verification remains enabled.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), GuardedRedirect())
        with opener.open(urllib.request.Request(source, headers={'User-Agent': 'ALTRA-portable-installer/1'}), timeout=30) as f:
            reported = f.headers.get('Content-Length')
            if reported is not None: require(0 < int(reported) <= MAX_ARCHIVE, 'download size outside bound')
            return bounded_read(f)
    p = plain_path(source)
    require(stat.S_ISREG(p.lstat().st_mode), 'expected regular local archive')
    with p.open('rb') as f: return bounded_read(f)

def validate(data, trusted):
    require(SHA.fullmatch(trusted) is not None and digest(data) == trusted, 'archive SHA-256 mismatch')
    target = TARGETS.get((platform.system(), platform.machine()))
    require(target is not None, 'unqualified package target')
    root = 'altra-0.0.1-dev-' + target
    exe = 'bin/altra.exe' if target.startswith('windows') else 'bin/altra'
    expected = {exe, 'LICENSE', 'NOTICE', 'IMPLEMENTATION.md', 'SOURCE-SHA256SUMS', 'BUILD-METADATA.json', 'SHA256SUMS'} | {'licenses/'+x for x in NOTICES}
    files = {}; total = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        require(len(entries) == len(expected), 'unexpected package member count')
        for member in entries:
            name = member.filename; parts = PurePosixPath(name).parts
            require(name == member.orig_filename and len(parts) >= 2 and parts[0] == root and '\\' not in name and not member.is_dir() and '/'.join(parts) == name, 'unsafe archive path')
            rel = '/'.join(parts[1:])
            require(rel in expected and rel not in files and stat.S_ISREG(member.external_attr >> 16) and not member.flag_bits & 1, 'unexpected member or type')
            require(0 < member.file_size <= MAX_MEMBER and total + member.file_size <= MAX_TOTAL, 'member size outside bound')
            total += member.file_size
            payload = z.read(member)
            require(len(payload) == member.file_size, 'member size mismatch')
            files[rel] = payload
    require(files.keys() == expected, 'incomplete package')
    hashes = {}
    for line in files['SHA256SUMS'].decode('utf-8').splitlines():
        sha, rel = line.split('  ', 1)
        require(SHA.fullmatch(sha) is not None and rel not in hashes, 'invalid member manifest')
        hashes[rel] = sha
    require(hashes == {p: digest(b) for p,b in files.items() if p != 'SHA256SUMS'}, 'member hash mismatch')
    meta = json.loads(files['BUILD-METADATA.json'])
    require(meta['schema'] == 1 and meta['format'] == 'altra-portable-dev' and meta['target'] == target and meta['version'] == 'ALTRA 0.0.1 (development build)' and meta['declared_blood_toolchain'] == '0.0.28', 'package target/version mismatch')
    require(meta['binary_sha256'] == digest(files[exe]) and meta['source_manifest_sha256'] == digest(files['SOURCE-SHA256SUMS']), 'package metadata digest mismatch')
    require(meta['model_weights_bundled'] is False and meta['interpreter_required_for_inference'] is False and meta['signed'] is False and meta['publication'] is False, 'unexpected package policy')
    return files, exe, target

def install(source, trusted, destination, network=False):
    dest = plain_path(destination, final_missing=True)
    require(dest.parent.is_dir(), 'destination parent must exist')
    # Check before acquiring, no network unless explicit flag.
    require(SHA.fullmatch(trusted) is not None, 'explicit trusted SHA-256 required')
    require(shutil.disk_usage(dest.parent).free >= MAX_TOTAL + MAX_ARCHIVE, 'insufficient conservative disk reserve')
    parent_before = dest.parent.stat()
    data = acquisition(source, network)
    files, exe, target = validate(data, trusted)
    require(plain_path(dest, final_missing=True) == dest and os.path.samestat(parent_before, dest.parent.stat()), "destination parent changed during acquisition")
    # Exclusive reservation: never replace an existing directory or file.
    dest.mkdir(mode=0o700)
    try:
        for rel, payload in sorted(files.items()):
            path = dest.joinpath(*rel.split('/'))
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.open('xb') as f:
                f.write(payload); f.flush(); os.fsync(f.fileno())
            if os.name != 'nt': path.chmod(0o700 if rel == exe else 0o600)
        receipt = {'schema':1,'archive_sha256':trusted,'binary_sha256':digest(files[exe]),'target':target,'executable':exe,'network_used':network,'signed':False,'published':False}
        with (dest/'INSTALL-RECEIPT.json').open('x', encoding='utf-8') as f:
            json.dump(receipt,f,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
        return receipt
    except BaseException:
        # Only the directory exclusively created by this invocation is removed.
        shutil.rmtree(dest)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source');p.add_argument('--sha256',required=True);p.add_argument('--destination',required=True);p.add_argument('--download',action='store_true',help='Explicitly allow pinned official ALTRA GitHub release asset HTTPS')
    a=p.parse_args()
    try: print(json.dumps(install(a.source,a.sha256,a.destination,a.download),sort_keys=True));return 0
    except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile) as e: print('ALTRA install refused: '+str(e),file=sys.stderr);return 2
if __name__=='__main__': sys.exit(main())
