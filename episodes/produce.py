#!/usr/bin/env python3
"""Raw OBS recording -> YouTube-ready episode.

  episodes/produce.py latest                  newest recording in ~/Videos/agentic-coding/raw
  episodes/produce.py RAW.mp4 --name ep01     choose the work-folder name
  episodes/produce.py ep01 --redo render      re-run from a step (after editing timeline.json)
  episodes/produce.py ep01 --llm haiku        choose who writes title/description (local|opencode|haiku)

Steps (each is skipped when its output already exists):
  transcribe  whisper.cpp -> words.json                          no LLM
  analyze     silence + frozen-screen detection -> analysis.json no LLM
  edit        retakes + dead time -> timeline.json, edit-report.txt   no LLM
  render      ffmpeg -> final.mp4 (1080p, -14 LUFS)              no LLM
  package     captions.srt, chapters, metadata.json              LLM (title/description only)
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline import config, edit, media, package, render, transcribe  # noqa: E402

STEPS = ["transcribe", "analyze", "edit", "render", "package"]
OUTPUT = {"transcribe": "words.json", "analyze": "analysis.json", "edit": "timeline.json",
          "render": "final.mp4", "package": "metadata.json"}


def resolve(arg, name):
    """Accept 'latest', a path to a raw file, or the name of an existing work folder."""
    if arg == "latest":
        raws = sorted(config.RAW_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
        if not raws:
            raise SystemExit(f"no recordings in {config.RAW_DIR}")
        raw = raws[-1]
    elif (config.WORK_DIR / arg / "source.txt").exists():
        raw = Path((config.WORK_DIR / arg / "source.txt").read_text().strip())
        name = name or arg
    else:
        raw = Path(arg).expanduser().resolve()
    if not raw.exists():
        raise SystemExit(f"not found: {raw}")
    work = config.WORK_DIR / (name or raw.stem)
    work.mkdir(parents=True, exist_ok=True)
    (work / "source.txt").write_text(str(raw) + "\n")
    return raw, work


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="'latest', a raw .mp4, or an existing episode name")
    ap.add_argument("--name", help="work folder name, e.g. ep01-intro")
    ap.add_argument("--redo", choices=STEPS, help="re-run this step and every step after it")
    ap.add_argument("--until", choices=STEPS, help="stop after this step (e.g. edit, to review first)")
    ap.add_argument("--llm", choices=["local", "opencode", "haiku"], help="overrides $LLM")
    args = ap.parse_args()

    raw, work = resolve(args.source, args.name)
    print(f"source: {raw}\nwork:   {work}\n")
    if args.redo:
        for step in STEPS[STEPS.index(args.redo):]:
            (work / OUTPUT[step]).unlink(missing_ok=True)

    def load(f):
        return json.loads((work / f).read_text())

    for step in STEPS:
        if (work / OUTPUT[step]).exists():
            print(f"[skip] {step}")
        else:
            print(f"[run]  {step} ...", flush=True)
            t = time.time()
            if step == "transcribe":
                transcribe.transcribe(raw, work)
            elif step == "analyze":
                (work / "analysis.json").write_text(json.dumps({
                    "duration": media.duration(raw),
                    "silences": media.silences(raw, config.SILENCE_DB, config.SILENCE_MIN),
                    "freezes": media.freezes(raw, config.FREEZE_MIN)}))
            elif step == "edit":
                a = load("analysis.json")
                tl = edit.build_timeline(a["duration"], load("words.json"), a["silences"], a["freezes"])
                edit.save(tl, work)
                print("\n" + (work / "edit-report.txt").read_text())
            elif step == "render":
                render.render(raw, work, load("timeline.json"))
            elif step == "package":
                meta = package.package(raw, work, load("timeline.json"), load("words.json"), args.llm)
                print(f"\n  title: {meta['title']}")
            print(f"       done in {time.time() - t:.0f}s")
        if step == args.until:
            break

    print(f"\nOutputs in {work}")


if __name__ == "__main__":
    main()
