"""Offline synthetic witness. Pass the built altra and pinned asset directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import numpy as np

if not __debug__:
    raise RuntimeError("qualification requires assertions")
binary, assets = map(Path.resolve, map(Path, sys.argv[1:3]))
table_sha = "4f2701b1d287d74a0dc9871026e9519d98cb76426615f2539b0d151a0ae4ec2e"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified(name, digest):
    path = assets / name
    assert sha(path) == digest
    return path


cfg = json.loads(verified("config.json", "ffdccec4f3211f4c63310f2b7098f309fe70f3952cedc5e4d11e43f5b2379b98").read_bytes())
p = json.loads(verified("preprocessor_config.json", "9b5cd03a36fbb8a627c64d98a5b5b126ead95a77720723944487311f0110b666").read_bytes())
with np.load(verified("mel_filters.npz", "7450ae70723a5ef9d341e3cee628c7cb0177f36ce42c44b7ed2bf3325f0f6d4c"), allow_pickle=False) as archive:
    weights = archive["mel_80"].astype("<f4")
np.testing.assert_array_equal(weights, np.asarray(p["mel_filters"], dtype="<f4"))
assert cfg["num_mel_bins"] == p["feature_size"] == 80
assert cfg["max_source_positions"] * 2 == p["nb_max_frames"] == 3000
assert (p["sampling_rate"], p["hop_length"], p["n_fft"], p["n_samples"]) == (16000, 160, 400, 480000)


def oracle(data, rate):
    mono = data.mean(axis=1) / 32768
    if rate == 16000:
        signal = mono.copy()
    else:
        positions = np.arange(0, len(data)*16000, rate) / 16000
        indices = np.floor(positions).astype(np.int64)[:, None] + np.arange(-31, 33)
        delta = indices - positions[:, None]
        cutoff = .95 * min(1, 16000/rate)
        valid = (indices >= 0) & (indices < len(mono)) & (abs(delta) < 32)
        taps = cutoff * np.sinc(cutoff*delta) * (.5+.5*np.cos(np.pi*delta/32)) * valid
        signal = (taps * mono[np.clip(indices, 0, len(mono)-1)]).sum(axis=1) / taps.sum(axis=1)
    padded = np.pad(signal, (0, p["n_samples"] - len(signal)))
    frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(padded, 200, mode="reflect"), 400)[::160][:-1]
    power = abs(np.fft.rfft(frames * np.hanning(401)[:-1])) ** 2
    logs = np.log10(np.maximum(weights @ power.T, 1e-10))
    return len(signal), ((np.maximum(logs, logs.max()-8)+4)/4).astype("<f4")


def write(data, rate):
    with wave.open(str(src), "wb") as f:
        f.setparams((data.shape[1], 2, rate, 0, "NONE", "NONE"))
        f.writeframes(data.astype("<i2").tobytes())


def run(*args, ok=False):
    result = subprocess.run([binary, "whisper-mel", *args], capture_output=True, timeout=30)
    assert result.returncode == (0 if ok else 2), (args, result)
    if ok:
        return json.loads(result.stdout)
    assert not result.stdout


results = []
attenuation = []
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    src, table, out = [root / n for n in ("in.wav", "table.f32le", "out.f32le")]
    table.write_bytes(weights.tobytes())
    assert sha(table) == table_sha
    rng = np.random.default_rng(20)
    cases = [(rate, rng.integers(-32768, 32768, (rate*5 if rate == 48000 and ch == 2 else 1217, ch)))
             for rate in (8000, 16000, 24000, 32000, 48000) for ch in (1, 2)]
    cases.extend([(16000, np.zeros((321, 1))), (8000, np.array([[-32768]])),
                  (16000, np.array([[32767, -32768]])),
                  (16000, np.rint(30000*np.sin(np.arange(4096)*np.pi/8))[:, None])])
    for rate, data in cases:
        write(data, rate)
        digest = sha(src)
        meta = run(src, digest, table, out, ok=True)
        count, expected = oracle(data, rate)
        actual = np.fromfile(out, "<f4").reshape(80, 3000)
        assert meta == dict(schema=1, scope="whisper-log-mel-only", shape=[80, 3000],
                            dtype="f32le", samples_16khz=count, input_sha256=digest,
                            filters_sha256=table_sha, output_sha256=sha(out))
        assert sha(src) == digest and sha(table) == table_sha
        np.testing.assert_allclose(actual, expected, atol=2e-6, rtol=0, equal_nan=False)
        print(rate, data.shape, float(abs(actual-expected).max()), sha(out))
        results.append(dict(rate=rate, shape=list(data.shape), max_abs_error=float(abs(actual-expected).max()), output_sha256=sha(out)))
        out.unlink()

    # Measure native frontend tone energy away from padding and boundary transients.
    def tone(rate, hz):
        data = np.rint(24000*np.sin(2*np.pi*hz*np.arange(rate)/rate))[:, None]
        write(data, rate)
        run(src, sha(src), table, out, ok=True)
        actual = np.fromfile(out, "<f4").reshape(80, 3000)
        _, expected = oracle(data, rate)
        np.testing.assert_allclose(actual, expected, atol=2e-6, rtol=0)
        energy = float(np.median((10.0**(actual[:, 20:80]*4-4)).sum(axis=0)))
        out.unlink()
        return energy

    reference = tone(16000, 1000)
    for rate in (24000, 32000, 48000):
        low, high = tone(rate, 1000), tone(rate, 10000)
        gain_db = float(10*np.log10(low/reference))
        reject_db = float(10*np.log10(high/low))
        assert abs(gain_db) < .1, gain_db
        assert reject_db < -45, reject_db
        attenuation.append(dict(rate=rate, inband_hz=1000, stopband_hz=10000,
                                inband_gain_db=gain_db, stopband_relative_db=reject_db))
    # Silence at every supported rate through the native path.
    for rate in (8000, 16000, 24000, 32000, 48000):
        write(np.zeros((rate, 2)), rate)
        run(src, sha(src), table, out, ok=True)
        assert np.all(np.fromfile(out, "<f4") == -1.5)
        out.unlink()
    digest = sha(src)
    original = src.read_bytes()
    bad = [b"", original[:43], original[:-1], original+b"x", bytes(960045)]
    for pos in (0, 4, 8, 12, 16, 20, 22, 24, 28, 32, 34, 36, 40):
        bad.append(original[:pos]+bytes([original[pos]^1])+original[pos+1:])
    for data in bad:
        src.write_bytes(data)
        run(src, sha(src), table, out)
        assert not out.exists() and src.read_bytes() == data
    for rate, frames, channels in [(44100, 5, 1), (8000, 40001, 1), (16000, 8, 3), (16000, 0, 1)]:
        write(np.zeros((frames, channels)), rate)
        run(src, sha(src), table, out)
        assert not out.exists()
    src.write_bytes(original)
    link = root / "link"
    link.symlink_to(src)
    directory = root / "dir"
    directory.symlink_to(root)
    alias = root / "alias"
    alias.symlink_to(table)
    wrong = root / "wrong"
    wrong.write_bytes(bytes(64320))
    for a, b, c in [(link, digest, table), (directory/src.name, digest, table),
                    ("https://example.invalid/media", digest, table), (src, "0"*64, table),
                    (src, digest, wrong), (src, digest, alias)]:
        run(a, b, c, out)
        assert not out.exists()
    for dest in (directory/out.name, root/"model.gguf", table):
        run(src, digest, table, dest)
        assert not dest.exists() or dest == table
    out.symlink_to(src)
    run(src, digest, table, out)
    assert out.is_symlink() and sha(src) == digest and sha(table) == table_sha
    print("PASS", len(cases), "positive", len(bad)+14, "refusals", np.__version__)

receipt = dict(schema=1, status="passed", numpy=np.__version__, cases=results,
               attenuation=attenuation, silence_rates=[8000,16000,24000,32000,48000],
               original_positive_cases=len(cases), refusals=len(bad)+14,
               tolerance=2e-6, exact_16khz_path=True)
if len(sys.argv) == 4:
    Path(sys.argv[3]).write_text(json.dumps(receipt, indent=2)+"\n")
print(json.dumps(receipt))
