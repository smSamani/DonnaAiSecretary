# Offline Telegram voice notes

Donna supports an optional local [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
speech-recognition engine alongside the existing OpenAI transcription API. Both
feed the same conversation controller. Local mode sends no audio to a provider,
requires no transcription API key, and incurs no speech API reservation.
A configured conversation model still receives the resulting transcript; zero
audio API calls does not establish a fully offline end-to-end assistant.

## Install and configure

On macOS, install the CLI and converter, then download a multilingual quantized
model separately (weights are not included in this repository):

```sh
brew install whisper-cpp ffmpeg
mkdir -p ~/donna-models
curl -fL https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny-q5_1.bin \
  -o ~/donna-models/ggml-tiny-q5_1.bin
shasum ~/donna-models/ggml-tiny-q5_1.bin
```

The expected SHA-1 for this model is
`2827a03e495b1ed3048ef28a6a4620537db4ee51`.
See [upstream model notes](https://github.com/ggml-org/whisper.cpp/tree/master/models)
for model size/accuracy choices and instructions for building on other platforms.
Use an absolute model path in the environment file:

```dotenv
DONNA_ENABLE_VOICE=true
DONNA_TRANSCRIPTION_BACKEND=whisper_cpp
DONNA_WHISPER_MODEL_PATH=/absolute/path/to/ggml-tiny-q5_1.bin
DONNA_WHISPER_LANGUAGE=auto
```

The default backend is still OpenAI; voice is disabled by default. Use a
multilingual model, not an English-only model, for Persian or multilingual notes.
Auto language detection is helpful but not reliably validated for Persian and
mixed-language speech. Consider a larger model on better-equipped systems.

## Isolation and bounds

The local adapter accepts only an Ogg payload of at most 8 MB; caps decoding to
121 seconds and rejects decoded duration above 120 seconds; uses a temporary,
private input/output directory; converts to mono 16 kHz PCM with a fixed local
file protocol; and invokes whisper.cpp on CPU, with two threads and greedy
decoding. It never uses user-supplied paths, shell commands or URLs. One local
transcription runs at a time. Timeout, invalid media, oversized transcript
(16 KiB), or missing dependencies produce a controlled error. Temporary audio
and transcript files are removed on completion/error. Near-digital silence
skips model inference.

The adapter does not guarantee accurate transcription or prevent hallucinations
in noisy audio. Donna's existing approval boundaries still apply to actions
inferred from a transcript; verify names, dates and tasks. Keep media tools and
model packages updated. Operators should size isolation and compute resources
for their deployment.

## Reproducible synthetic smoke test

Apple M1 Pro, whisper.cpp 1.9.5, CPU-only, multilingual tiny-q5_1 model (31 MiB
on disk):

- macOS Samantha generated: “Call Alex tomorrow morning at ten. Buy some
  groceries in the afternoon.”
- 4.372 s Ogg/Opus clip, 40,006 bytes.
- Transcript: “Call Alex tomorrow morning at 10, buy some groceries in the
  afternoon.”
- 2.126 s elapsed end-to-end, including FFmpeg and model startup.
- Child-process peak RSS reported by macOS: 199,360,512 bytes (~190 MiB).
- Two seconds of generated silence returned an empty string in 0.05 s.

One smoke test is not a general accuracy benchmark, and no Persian voice was
available on this host for empirical testing. The 12 offline regression tests
cover Unicode retention, input/output bounds, actual duration validation,
single-worker concurrency, timeouts, cleanup, digital silence and startup
requirements. Testing against Telegram's live Bot API remains separate.

Reproduce without Telegram, a microphone, or real user material:

```sh
tmp=$(mktemp -d)
say -v Samantha -o "$tmp/note.aiff" "Call Alex tomorrow morning at ten. Buy some groceries in the afternoon."
ffmpeg -nostdin -loglevel error -i "$tmp/note.aiff" -c:a libopus "$tmp/note.ogg"
python - "$tmp/note.ogg" "$HOME/donna-models/ggml-tiny-q5_1.bin" <<'PY'
from pathlib import Path
import resource, time, sys
from donna.speech import WhisperSpeech
start = time.monotonic()
print(WhisperSpeech(sys.argv[2]).transcribe_sync(Path(sys.argv[1]).read_bytes()))
print("elapsed seconds:", time.monotonic() - start)
print("child maxrss:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
PY
rm -r "$tmp"
```

On macOS maxrss is bytes; on Linux this metric is KiB. This result is specific to
the tested hardware and is not a server RAM guarantee. The existing bot's
416 MiB host should leave this feature disabled until it has enough measured
headroom to run its database, bot and speech decoder together.
