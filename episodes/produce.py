#!/usr/bin/env python3
"""Raw OBS recording -> YouTube-ready episode.

  episodes/produce.py latest                  newest recording in ~/Videos/agentic-coding/raw
  episodes/produce.py RAW.mp4 --name ep01     choose the work-folder name
  episodes/produce.py ep01 --redo render      re-run from a step (after editing timeline.json)
  episodes/produce.py ep01 --llm haiku        choose who writes title/description (local|opencode|haiku)

One file per section:
  episodes/produce.py ep01 --parts a.mp4 b.mp4 c.mp4   join the parts in this order
  episodes/produce.py ep01 --parts-dir DIR             every .mp4 in DIR, sorted by name
  episodes/produce.py ep01 --replace-part 3 new.mp4    swap part 3, re-transcribe only it

Check against the script:
  episodes/produce.py ep01 --script docs/youtube/episode-01-....md
    chapter names from its ## headings, and a "Script coverage" block in edit-report.txt

Steps (each is skipped when its output already exists):
  assemble    parts -> source.mp4 (stream copy), one chapter per part   only with --parts
  transcribe  whisper.cpp -> words.json (cached per part)        no LLM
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
from pipeline import assemble, config, edit, media, package, render, script, transcribe  # noqa: E402

STEPS = ["assemble", "transcribe", "analyze", "edit", "render", "package"]
OUTPUT = {"assemble": "source.mp4", "transcribe": "words.json", "analyze": "analysis.json",
          "edit": "timeline.json", "render": "final.mp4", "package": "metadata.json"}


def _abs(p):
    p = Path(p).expanduser().resolve()
    if not p.exists():
        raise SystemExit(f"not found: {p}")
    return p


def _save_parts(work, parts):
    """Returns True if the list changed (so everything from assemble on must be redone)."""
    f = work / "parts.json"
    new = [str(p) for p in parts]
    old = json.loads(f.read_text())["parts"] if f.exists() else None
    f.write_text(json.dumps({"parts": new}, indent=1) + "\n")
    return old != new


def resolve(args):
    """Returns (raw, work, parts, redo). parts is None for a single recording.

    source is 'latest', a path to a raw file, or the name of a work folder (new with --parts).
    """
    if args.parts or args.parts_dir:
        if args.source == "latest":
            raise SystemExit("with --parts, give the episode name instead of 'latest', e.g. ep01")
        parts = ([_abs(p) for p in args.parts] if args.parts
                 else sorted(_abs(args.parts_dir).glob("*.mp4")))
        if not parts:
            raise SystemExit("no parts given")
        work = config.WORK_DIR / (args.name or args.source)
        work.mkdir(parents=True, exist_ok=True)
        raw = work / "source.mp4"
        (work / "source.txt").write_text(str(raw) + "\n")
        return raw, work, parts, "assemble" if _save_parts(work, parts) else None

    if args.source == "latest":
        raws = sorted(config.RAW_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
        if not raws:
            raise SystemExit(f"no recordings in {config.RAW_DIR}")
        raw = raws[-1]
        work = config.WORK_DIR / (args.name or raw.stem)
    elif (config.WORK_DIR / args.source / "source.txt").exists():
        work = config.WORK_DIR / (args.name or args.source)
        raw = Path((config.WORK_DIR / args.source / "source.txt").read_text().strip())
    else:
        raw = _abs(args.source)
        work = config.WORK_DIR / (args.name or raw.stem)
    work.mkdir(parents=True, exist_ok=True)

    parts, redo = None, None
    if (work / "parts.json").exists():
        parts = [Path(p) for p in json.loads((work / "parts.json").read_text())["parts"]]
    if args.replace_part:
        n, new = args.replace_part
        if not parts:
            raise SystemExit(f"{work.name} was not made from --parts; nothing to replace")
        if not n.isdigit() or not 1 <= int(n) <= len(parts):
            raise SystemExit(f"--replace-part: part must be 1..{len(parts)}, got {n}")
        parts[int(n) - 1] = _abs(new)
        redo = "assemble" if _save_parts(work, parts) else None
    if not parts and not raw.exists():
        raise SystemExit(f"not found: {raw}")
    (work / "source.txt").write_text(str(raw) + "\n")
    return raw, work, parts, redo


def resolve_script(args, work):
    """--script is remembered in the work folder. Returns (path or None, changed)."""
    f = work / "script.txt"
    old = f.read_text().strip() if f.exists() else None
    if args.script:
        new = str(_abs(args.script))
        f.write_text(new + "\n")
        return Path(new), new != old
    return (Path(old) if old else None), False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="'latest', a raw .mp4, or an episode name (new with --parts)")
    ap.add_argument("--name", help="work folder name, e.g. ep01-intro")
    ap.add_argument("--parts", nargs="+", metavar="MP4", help="one recording per section, in order")
    ap.add_argument("--parts-dir", metavar="DIR", help="every .mp4 in DIR, sorted by name")
    ap.add_argument("--replace-part", nargs=2, metavar=("N", "MP4"),
                    help="swap part N (from 1) for a new recording and redo from assemble")
    ap.add_argument("--script", metavar="MD", help="episode script: chapter names + coverage check")
    ap.add_argument("--redo", choices=STEPS, help="re-run this step and every step after it")
    ap.add_argument("--until", choices=STEPS, help="stop after this step (e.g. edit, to review first)")
    ap.add_argument("--llm", choices=["local", "opencode", "haiku"], help="overrides $LLM")
    args = ap.parse_args()

    raw, work, parts, redo = resolve(args)
    steps = STEPS if parts else STEPS[1:]
    if args.redo and args.redo not in steps:
        raise SystemExit(f"--redo {args.redo}: this episode was not made from --parts")
    redo = min([s for s in (redo, args.redo) if s], key=STEPS.index, default=None)
    script_path, script_changed = resolve_script(args, work)

    print(f"source: {raw}\nwork:   {work}")
    if parts:
        print("parts:  " + "\n        ".join(f"{i}. {p}" for i, p in enumerate(parts, 1)))
    if script_path:
        print(f"script: {script_path}")
    print()
    if redo:
        for step in steps[steps.index(redo):]:
            (work / OUTPUT[step]).unlink(missing_ok=True)

    def load(f):
        return json.loads((work / f).read_text())

    def coverage(timeline):
        if not script_path:
            return ""
        spoken = script.spoken_by_chapter(load("words.json"), media.chapters(raw), timeline)
        return script.report(script_path, script.parse(script_path), spoken)

    for step in steps:
        if (work / OUTPUT[step]).exists():
            print(f"[skip] {step}")
            if step == "edit" and script_changed:     # new script: refresh the report only
                edit.save(load("timeline.json"), work, coverage(load("timeline.json")))
                print("       script changed: edit-report.txt updated "
                      "(--redo package to use its chapter names)")
                print("\n" + (work / "edit-report.txt").read_text())
        else:
            print(f"[run]  {step} ...", flush=True)
            t = time.time()
            if step == "assemble":
                assemble.assemble(parts, work)
            elif step == "transcribe":
                if parts:
                    transcribe.transcribe_parts(load("assemble.json")["parts"], work)
                else:
                    transcribe.transcribe(raw, work)
            elif step == "analyze":
                (work / "analysis.json").write_text(json.dumps({
                    "duration": media.duration(raw),
                    "silences": media.silences(raw, config.SILENCE_DB, config.SILENCE_MIN),
                    "freezes": media.freezes(raw, config.FREEZE_MIN)}))
            elif step == "edit":
                a = load("analysis.json")
                tl = edit.build_timeline(a["duration"], load("words.json"), a["silences"],
                                         a["freezes"], media.chapters(raw))
                edit.save(tl, work, coverage(tl))
                print("\n" + (work / "edit-report.txt").read_text())
            elif step == "render":
                render.render(raw, work, load("timeline.json"))
            elif step == "package":
                names = script.chapter_names(script.parse(script_path)) if script_path else None
                meta = package.package(raw, work, load("timeline.json"), load("words.json"),
                                       args.llm, names)
                print(f"\n  title: {meta['title']}")
            print(f"       done in {time.time() - t:.0f}s")
        if step == args.until:
            break

    print(f"\nOutputs in {work}")


if __name__ == "__main__":
    main()
