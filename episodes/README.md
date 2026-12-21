# Episodes: recording → YouTube pipeline

Production tooling for the video series. Not part of the website build.
Video files live outside the repo in `~/Videos/agentic-coding/` and are never committed.

## Record

1. Open OBS (profile `AgenticCoding`, scene `Screen`). Close personal tabs and windows.
2. **Super+F9** to start. Do Not Disturb turns on, so notifications stay out of the video.
3. **Super+F10** at each new section. These become YouTube chapters (each must be ≥10 s, at least 3).
   Name one from a terminal with `~/tools/obs/obsctl.py chapter "Reviewing the diff"`.
4. Made a mistake? Say **"cut, cut"** and repeat the sentence. The sentence before the marker is removed.
5. Let the agent work in silence. Silent stretches where the screen moves are fast-forwarded;
   silent stretches where nothing moves are cut down to a short pause.
6. **Super+F9** to stop.

## Produce

```sh
episodes/produce.py latest --name ep01-intro --until edit   # transcribe + decide the edit
cat ~/Videos/agentic-coding/work/ep01-intro/edit-report.txt  # check what gets cut
episodes/produce.py ep01-intro                               # render + captions + metadata
```

| Step | Output | Uses an LLM? |
|---|---|---|
| transcribe | `words.json` (whisper.cpp, local) | no |
| analyze | `analysis.json` (silence + frozen screen) | no |
| edit | `timeline.json`, `edit-report.txt` | no |
| render | `final.mp4`: 1080p, −14 LUFS | no |
| package | `captions.srt`, `transcript.txt`, `metadata.json`, `description.txt` | title, description, tags, chapter names |

Steps whose output exists are skipped. To change the edit by hand, edit `timeline.json`
(drop a segment, change a `speed`) and run `--redo render`.

### Choosing the model for the metadata step

`--llm` or the `LLM` environment variable:

| `LLM=` | What | Cost |
|---|---|---|
| `local` (default) | llama.cpp + Qwen3 4B on the CPU, a few minutes | free, offline |
| `opencode` | `OPENCODE_MODEL`, default `opencode/nemotron-3.5-lightning-free` | free, hosted |
| `haiku` | `claude -p --model haiku` | your Claude plan's limits |

Timestamps in the description are written by code, never by the model.

### Tuning

All thresholds (silence level, fast-forward speed, pauses kept) are in `pipeline/config.py`.

## Local tools

Built from source in `~/tools` (Fedora's `whisper-cpp` package pulls in AMD ROCm):

- `~/tools/whisper.cpp`: `cmake -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j4`, model `small.en`
- `~/tools/llama.cpp`: same build, target `llama-completion`; model in `~/tools/llama.cpp-models/`
- `~/tools/obs/obsctl.py`: start/stop/chapter over obs-websocket
