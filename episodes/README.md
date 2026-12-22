# Episodes: recording → YouTube pipeline

Production tooling for the video series. Not part of the website build.
Video files live outside the repo in `~/Videos/agentic-coding/` and are never committed.

## Record

1. Open OBS (profile `AgenticCoding`, scene `Screen`). Close personal tabs and windows.
2. **Super+F9** to start. Do Not Disturb turns on, so notifications stay out of the video.
3. **Super+F10** at each new section. These become YouTube chapters (each must be ≥10 s, at least 3).
   Name one from a terminal with `~/tools/obs/obsctl.py chapter "Reviewing the diff"`.
   A notification shows the new section's number and how long the previous one was,
   and warns when it was under 10 s (YouTube would merge it).
4. Made a mistake? Say **"cut, cut"** and repeat the sentence. The sentence before the marker is removed.
5. A whole section went wrong? Press **Super+F11** and start the section again, without stopping.
   Everything back to the last Super+F10 (or the start, before the first one) is removed;
   press it as often as needed, the last take wins. The section keeps its chapter name.
   (`obsctl.py retake` drops a chapter marker named `__retake__`.)
6. Let the agent work in silence. Silent stretches where the screen moves for longer than 4 s
   are fast-forwarded; shorter ones (dragging a ball, panning to the next Excalidraw frame) stay
   at normal speed. Silent stretches where nothing moves are cut down to a short pause.
   Talking while you move things is still best: it keeps the moment at full speed whatever its length.
7. **Super+F9** to stop.

The notifications for Super+F10 and Super+F11 briefly turn banners back on during Do Not Disturb,
so they show up in the recording for about 2 s; keep that in mind when you start talking again.

### One file per section

You can also stop after each section and record the next one into a new file
(or re-record section 3 the next day). Name the files so they sort in order;
the name becomes the chapter title (`03-probability.mp4` → "probability").

## Produce

```sh
episodes/produce.py latest --name ep01-intro --until edit   # transcribe + decide the edit
cat ~/Videos/agentic-coding/work/ep01-intro/edit-report.txt  # check what gets cut
episodes/produce.py ep01-intro                               # render + captions + metadata
```

From one file per section:

```sh
episodes/produce.py ep01 --parts 01-intro.mp4 02-setup.mp4 03-review.mp4 --until edit
episodes/produce.py ep01 --parts-dir ~/Videos/agentic-coding/raw/ep01 --until edit  # every .mp4, by name
episodes/produce.py ep01 --replace-part 2 02-setup-take2.mp4 --until edit  # swap part 2, redo from assemble
```

Parts are joined with ffmpeg's concat demuxer without re-encoding (one re-encode if that fails;
the log says so). Each part is transcribed on its own and cached by file hash in
`work/<name>/parts-cache/`, so replacing one part only re-transcribes that part.
Delete that folder to force a fresh transcription.

Against the script:

```sh
episodes/produce.py latest --name ep01-determinism \
  --script docs/youtube/episode-01-deterministic-random-probabilistic.md --until edit
```

- The script's `##` headings name the chapters the presenter did not name (the LLM names the rest).
  Text before the first `##` is the intro, the first chapter. Sections match chapters by order.
- `edit-report.txt` gets a **Script coverage** block: % of each section's words that were said
  (kept takes only) and the sentences that were skipped. No LLM, just `difflib`.
- Not compared: the `# title`, the `>` lines at the top, code blocks, `*(stage cues)*`, and
  everything from `## Scenes` on.
- The script path is remembered; giving a new one refreshes the report. Run `--redo package`
  to use its chapter names in an episode that was already packaged.

| Step | Output | Uses an LLM? |
|---|---|---|
| assemble (only with `--parts`) | `source.mp4`, `assemble.json` | no |
| transcribe | `words.json` (whisper.cpp, local) | no |
| analyze | `analysis.json` (silence + frozen screen) | no |
| edit | `timeline.json`, `edit-report.txt` (retakes, section retakes, script coverage) | no |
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
- `~/tools/obs/obsctl.py`: start/stop/chapter/retake over obs-websocket.
  GNOME shortcuts: Super+F9 `toggle`, Super+F10 `chapter`, Super+F11 `retake`

## Tests

```sh
python3 -m unittest discover -s episodes/tests -p 'test_logic.py'        # editing rules, instant
python3 -m unittest discover -s episodes/tests -p 'test_integration.py'  # ffmpeg + espeak-ng + whisper, minutes
```
