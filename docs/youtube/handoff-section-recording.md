# Handoff: section-wise recording in the video pipeline

**For:** the agent or session that changes `episodes/` (`produce.py` + `pipeline/`) and `~/tools/obs/obsctl.py`.
**Goal:** let the presenter record an episode one section at a time: redo a whole section, re-record one later, and check the take against the script. Keep the pipeline's rules: no LLM in the edit, every step can be re-run, video files stay outside the repo.

## Read this first
- `episodes/README.md` covers the record → produce flow and the keys (Super+F9 start/stop, Super+F10 chapter, "cut, cut" retake).
- `episodes/pipeline/edit.py`: `build_timeline(total, words, silences, freezes)` → `{"source_duration", "segments": [{start,end,speed}], "retakes": [...]}`. `map_time()` maps raw time to final time. A time inside a removed part maps to the next kept frame.
- `episodes/pipeline/package.py`: `chapters(raw, timeline)` reads OBS chapter markers (`media.chapters`, ffprobe) and applies YouTube's rules (first at 0:00, each ≥ 10 s, at least 3). Names the presenter gave win over LLM names.
- `~/tools/obs/obsctl.py`: `chapter [NAME]` → obs-websocket `CreateRecordChapter`.
- First real script: `docs/youtube/episode-01-deterministic-random-probabilistic.md`. Its scenes are in `episode-01-scenes.excalidraw`.
- Machine limits (from the setup notes): CPU only, no hardware H.264 encode, whisper `small.en` at about 1× realtime. Avoid any step that re-encodes or re-transcribes more than it needs to.

## Housekeeping before you start
`episodes/` is **not tracked in git**. It exists only in the main checkout (`/home/bitaron/Projects/personal/agentic-coding-guide/episodes`). Ask the user whether to commit it on a branch first, so these changes have a diff and history. Don't commit anything under `~/Videos`.

## Features (in priority order)

### 1. Whole-section retake (must have)
Today "cut, cut" removes only the last sentence. When a whole section goes wrong, the presenter needs to throw it away and start that section again without stopping the recording.

- **Trigger: a hotkey, not a spoken word.** Speech detection is fragile (whisper already writes "cut-cut" in two ways), and a hotkey gives an exact timestamp. Add `obsctl.py retake`, which creates a chapter with a reserved name, e.g. `__retake__`. Bind it to **Super+F11**, next to the existing GNOME shortcuts.
- **Edit rule:** for each retake marker at time `r`, remove `[c, r]`, where `c` is the start of the most recent *real* chapter before `r` (or `0.0` if there is none). Several retakes in a row each remove back to the same `c`, so the last take wins.
- **Implementation:** pass the chapter list into `build_timeline` (new argument; `produce.py` gets it from `media.chapters(raw)` in the edit step). Add the removed spans to `removed` the same way retakes are. Record them in the timeline as `"section_retakes": [{"start","end","chapter"}]` and list them in `edit-report.txt` under their own heading.
- **Chapters:** `package.chapters()` must skip `__retake__` markers. The real chapter keeps its name. Its start maps automatically to the first frame after the removed span (because of how `map_time` handles removed parts). Check this with a test.
- The removed span must also be excluded from transcript and caption text (check that `package.py` builds captions from kept words only).

### 2. Record a section in its own file and splice it in (must have)
The presenter may stop after each section, or re-record section 3 the next day.

- New first step **`assemble`**: `produce.py ep01 --parts a.mp4 b.mp4 c.mp4` (or `--parts-dir DIR`, sorted by name). It joins the parts in order into `work/ep01/source.mp4` with the **ffmpeg concat demuxer and stream copy** (all parts come from the same OBS profile). It writes one chapter per part, using the part's file stem as the chapter name, plus any chapters already inside each part, shifted by offset. `source.txt` then points to `source.mp4`, and the rest of the pipeline runs unchanged.
- If stream copy fails (OBS hybrid MP4 parts sometimes don't concat cleanly), fall back to one re-encode at the OBS settings, and log it.
- **Replacing a section:** `produce.py ep01 --replace-part 3 new.mp4` swaps part 3 in the saved part list (`parts.json` in the work folder) and re-runs from `assemble`.
- **Cache transcription per part**, keyed by file hash, so replacing one part only re-transcribes that part. On this CPU, re-transcribing a 15-minute episode costs about 15 minutes. Join the per-part `words.json` files with time offsets.

### 3. Script-driven chapters and a coverage check (should have)
`--script PATH.md`:

- **Chapter names:** use the script's `##` headings in order as chapter names for unnamed chapters. Presenter-given names still win, and the LLM only fills whatever is still unnamed.
- **Coverage report:** for each section, compare the spoken words (kept segments only, after retakes) with the script text using `difflib` on normalised words. Add a "Script coverage" block to `edit-report.txt` with each section's % match and its **skipped sentences** (script sentences with no match). No LLM.
- **Ignore text that isn't spoken:** fenced code blocks, italic stage cues such as `*(Excalidraw: …)*`, the `# title` line, blockquote meta lines at the top, and everything from `## Scenes` onwards. Section-to-chapter matching is by order; warn when the counts differ.

### 4. Keep short silent motion at normal speed (should have)
In an Excalidraw episode, the presenter drags a ball or pans to the next frame, sometimes without talking. Today any silent stretch where the screen moves, ≥ `SILENCE_MIN` (2 s), is fast-forwarded at ≥ 2×, which makes the key moment flicker past.

- Add `BUSY_KEEP_MAX = 4.0` to `config.py`: busy stretches shorter than this stay at speed 1. Longer ones (an agent working) are still squeezed as now.
- Mention in the README that talking during motion is still the best practice.

### 5. Feedback during recording (nice to have)
- `obsctl.py chapter`: the desktop notification shows the section number and the length of the previous section, and **warns if the previous section was < 10 s** (YouTube would merge it).
- `obsctl.py retake`: the notification says "Section N discarded, start again".

## Tests
There's a synthetic TTS test setup in `~/tools/pipeline-test`. Use it, or make short clips with `ffmpeg` (a colour source plus TTS audio, with chapters injected through an ffmetadata file). Cover these cases:

1. Two retakes inside one chapter: only the last take is kept, the chapter name survives, and its start equals the first kept frame of the last take.
2. A retake before any chapter removes from 0:00.
3. `--parts` with 3 files: correct order, chapters at part boundaries, total duration equal to the sum of the parts (± 1 frame).
4. `--replace-part 2`: only part 2 is re-transcribed (check the cache hits in the log).
5. Script coverage: a take that skips one sentence lists exactly that sentence.
6. A 3 s silent pan stays at 1×, and a 30 s silent agent run is still squeezed.
7. A regression run of the existing single-file flow (`produce.py latest`) gives the same `timeline.json` as before when there are no retake markers.

## Done when
- All tests above pass.
- `episodes/README.md` documents Super+F11, `--parts`, `--replace-part` and `--script`.
- Episode 1 can be produced with:
  `episodes/produce.py latest --name ep01-determinism --script docs/youtube/episode-01-deterministic-random-probabilistic.md --until edit`
  and its `edit-report.txt` shows section retakes and script coverage.

## Out of scope
The YouTube upload step and thumbnails (tracked separately in the setup notes), and any LLM use in the edit decisions.
