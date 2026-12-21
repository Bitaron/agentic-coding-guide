"""Synthetic recordings for the tests: a colour screen (or a moving test pattern), espeak-ng
speech, and OBS-style chapter markers written through an ffmetadata file."""
import subprocess
from pathlib import Path

from pipeline import assemble, config, media

SIZE, FPS = "640x360", 30


def _ff(*args):
    media.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args])


def _segment(out, video, audio_args, dur=None):
    t = ["-t", f"{dur:.3f}"] if dur else ["-shortest"]
    _ff("-f", "lavfi", "-i", f"{video}=s={SIZE}:r={FPS}" + (":c=0x203040" if video == "color" else ""),
        *audio_args, *t, "-c:v", "libopenh264", "-b:v", "500k", "-g", str(FPS),
        "-c:a", "aac", "-ar", "48000", "-ac", "1", out)


def make_clip(out, pieces, tmp):
    """pieces, in order:
      ("say", text)        speech on a still screen, with a short pause after it
      ("idle", secs)       silence, still screen
      ("busy", secs)       silence, moving screen (an agent working, a pan)
      ("chapter", title)   chapter marker here ("" for an unnamed one)
      ("retake",)          Super+F11 retake marker here
    Returns {"duration", "chapters": [{"start", "title"}], "marks": {label: time}}.
    """
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    segs, chapters, t = [], [], 0.0
    for i, piece in enumerate(pieces):
        kind = piece[0]
        if kind in ("chapter", "retake"):
            title = piece[1] if kind == "chapter" else config.RETAKE_CHAPTER
            chapters.append({"start": t, "title": title})
            continue
        seg = tmp / f"seg{i:03d}.mp4"
        if kind == "say":
            wav = tmp / f"say{i:03d}.wav"
            subprocess.run(["espeak-ng", "-s", "150", "-w", str(wav), piece[1]], check=True)
            padded = tmp / f"say{i:03d}.pad.wav"
            _ff("-i", wav, "-af", "apad=pad_dur=0.6", "-ar", "48000", padded)
            _segment(seg, "color", ["-i", str(padded)])
        else:
            _segment(seg, "color" if kind == "idle" else "testsrc2",
                     ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"], piece[1])
        segs.append(seg)
        t += media.duration(seg)

    # MP4 moves the first chapter to 0:00. OBS writes a "Start" chapter there; so do we.
    if not chapters or chapters[0]["start"] > 0:
        chapters.insert(0, {"start": 0.0, "title": "Start"})
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    total = sum(media.duration(s) for s in segs)
    meta = tmp / "chapters.ffmeta"
    assemble.write_ffmetadata(chapters, total, meta)
    _ff("-f", "concat", "-safe", "0", "-i", lst, "-f", "ffmetadata", "-i", meta,
        "-map", "0", "-map_metadata", "1", "-map_chapters", "1", "-c", "copy", out)
    return {"duration": media.duration(out), "chapters": media.chapters(out)}
