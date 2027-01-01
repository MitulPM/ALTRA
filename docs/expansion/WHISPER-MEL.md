# C20-R3 local Whisper log-Mel features

This command emits one auxiliary tensor. It runs no encoder, decoder,
model loader, downloader or external media program. It provides no speech
recognition. Inputs and output require absolute local paths without symlinks
or dot components. Use a trusted private directory for the new output.
The command checks the exact WAV SHA-256 and compiled-in table SHA-256,
rechecks input snapshots before publication and links the verified private
temporary file without replacement. A late sync error can leave a complete
output. Inspect its digest before retrying.

Only canonical 44-byte little-endian RIFF/WAVE headers with PCM format 1,
16-bit samples, one or two channels, one fmt chunk and one data chunk are
accepted. Duration must be positive and at most five seconds at 8, 16, 24,
32 or 48 kHz. Extra chunks are refused. Samples are divided by 32768 and
channels averaged. The 16 kHz path preserves samples exactly. Other rates use a deterministic
windowed-sinc filter with radius 32 source samples and a Hann window. Its
cutoff is 0.95 times min(1,16000/source_rate), relative to source Nyquist.
Output positions are exact rational 16 kHz positions with ceiling length.
At boundaries the available taps are normalized to sum to one. This is a
bounded local frontend specification with no FFmpeg parity claim.

After right zero padding to 30 seconds, centered periodic Hann frames use
reflection at the left boundary, FFT size 400 and hop 160. Drop the last
frame. Project unscaled squared magnitudes through Mel80, floor at 1e-10,
take log10, floor at global peak minus eight, add four and divide by four.
Arithmetic uses F64 with a final F32 cast. Output is exactly 960000 bytes
in little-endian band-major [80,3000] order with no header. Preserve the
stdout JSON receipt with the artifact.

## Reproduce on Linux x86-64

Use the official anomalyco/blood v0.0.28 blood-0.0.28-linux-x86_64.tar.gz
with SHA-256 6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b
as pinned in .github/workflows/aider-docker-qualification.yml.
Use a fresh absolute private directory in D. The only network operations
below acquire test assets. The witness checks exact hashes before parsing.
OpenAI Whisper v20250625 (MIT, whisper/audio.py and assets) supplies the
algorithm reference and table. OpenAI whisper-tiny (Apache-2.0) supplies
the independent metadata and table comparison. No assets are vendored.

```sh
set -eu
D=$(mktemp -d)
hf=https://huggingface.co/openai/whisper-tiny/resolve/169d4a4341b33bc18d8881c4b69c2e104e1cc0af
for name in config.json preprocessor_config.json; do
    curl -fsSL "$hf/$name" -o "$D/$name"
done
curl -fsSL https://raw.githubusercontent.com/openai/whisper/31243bad24cc746f07d4c8bfdd2d974872cb1803/whisper/assets/mel_filters.npz -o "$D/mel_filters.npz"
blood check
blood build -o "$D/altra"
OPENBLAS_NUM_THREADS=1 python3 tests/qualify_whisper_mel.py "$D/altra" "$D"
python3 -c 'import numpy as np,sys; np.load(sys.argv[1],allow_pickle=False)["mel_80"].astype("<f4").tofile(sys.argv[2])' "$D/mel_filters.npz" "$D/mel80.f32le"
"$D/altra" whisper-mel "$WAV" "$WAV_SHA256" "$D/mel80.f32le" "$D/features.f32le"
```

Set WAV and WAV_SHA256 for the last command. Synthetic qualification uses
NumPy vectorized sinc filtering, reflection, rFFT and matrix multiplication with
absolute tolerance 2e-6. It measures frontend agreement only.

The revised witness additionally measures native Mel energy for 1 kHz and
10 kHz PCM16 tones at 24/32/48 kHz, away from signal boundaries. Acceptance
requires in-band gain within 0.1 dB of the exact 16 kHz path and stop-band
energy at least 45 dB below in-band energy. Silence runs at all five rates.
An optional third witness argument writes a JSON receipt. These discrete
tone tests establish the reported points, without a complete frequency
response guarantee, particularly close to the transition band.

The official pinned whisper/audio.py source reviewed for the FFT/Hann,
frame slicing and log clamp has SHA-256
36ed287b2de3eaf40207cd2a44a8d45d57ea5c212a39df07401d4fcb4d5a5a1a.
The NPZ, processor metadata and F32 table are digest-checked by the witness.
Only the offline witness uses NumPy. Runtime remains native BLOOD with
its existing standard-library filesystem and arithmetic dependencies.

Actual integrated S77 native witness reconciled with the delegated implementation: 14 independent signals/3,360,000 complete F32 feature values bit-exact, all five sample rates silence, six tone cases and 32 clean refusals. 1kHz gain changed by at most .00134dB; measured 10kHz stopband energy at 24/32/48k was at least64.17dB below the reference. [Integrated receipt](../evidence/whisper-mel-s77-local.json). This is a bounded native frontend only, not ASR or FFmpeg equivalence.
