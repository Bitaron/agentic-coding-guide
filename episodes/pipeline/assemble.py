"""Join recordings of single sections ("parts") into one source.mp4.

Each part becomes a chapter named after its file (03-probability.mp4 -> "probability").
Chapter markers inside a part (Super+F10, and Super+F11 retakes) are kept, shifted to
where the part starts. Parts are joined by stream copy, so nothing is re-encoded; if that
fails, they are re-encoded once at the OBS settings.
"""
import json
import re

from . import config, media

FRAME_TOLERANCE = 0.25   # s; a joined file further than this from the sum of its parts is broken


def part_title(path):
    """'03-probability.mp4' -> 'probability'. A name without letters stays as it is
    (and so counts as unnamed later on)."""
    stem = re.sub(r"^[\d\s._-]+(?=[A-Za-z])", "", path.stem)
    return re.sub(r"[_-]+", " ", stem).strip()


def _escape(text):
    return re.sub(r"([=;#\\\n])", r"\\\1", text)


def write_ffmetadata(chapters, total, path):
    lines = [";FFMETADATA1"]
    for i, c in enumerate(chapters):
        end = chapters[i + 1]["start"] if i + 1 < len(chapters) else total
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={round(c['start'] * 1000)}",
                  f"END={round(end * 1000)}", f"title={_escape(c['title'])}"]
    path.write_text("\n".join(lines) + "\n")


def plan(parts):
    """Offsets, durations and chapters of the joined file, from the parts alone."""
    info, chapters, offset = [], [], 0.0
    for p in parts:
        dur = media.duration(p)
        info.append({"path": str(p), "offset": round(offset, 3), "duration": dur})
        chapters.append({"start": offset, "title": part_title(p)})
        for c in media.chapters(p):
            # A marker at the very start is OBS's own "Start": the part's chapter covers it.
            if c["start"] < 0.5 and c["title"] != config.RETAKE_CHAPTER:
                continue
            chapters.append({"start": offset + c["start"], "title": c["title"]})
        offset += dur
    return info, chapters, offset


def _concat_copy(parts, meta, out):
    lst = out.with_name("parts.txt")
    lst.write_text("".join("file '" + str(p).replace("'", "'\\''") + "'\n" for p in parts))
    media.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
               "-f", "concat", "-safe", "0", "-i", lst, "-f", "ffmetadata", "-i", meta,
               "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "1", "-map_chapters", "1",
               "-c", "copy", "-movflags", "+faststart", out])


def _concat_reencode(parts, meta, out):
    """Decode every part and encode once, at the first part's size, frame rate and bitrate."""
    v = next(s for s in media.probe(parts[0])["streams"] if s["codec_type"] == "video")
    w, h, fps = v["width"], v["height"], v["r_frame_rate"]
    bitrate = v.get("bit_rate") or "6000000"
    inputs, chains = [], []
    for i, p in enumerate(parts):
        inputs += ["-i", p]
        chains.append(f"[{i}:v:0]scale={w}:{h},fps={fps},setsar=1[v{i}];"
                      f"[{i}:a:0]aresample=48000[a{i}]")
    pairs = "".join(f"[v{i}][a{i}]" for i in range(len(parts)))
    graph = ";".join(chains) + f";{pairs}concat=n={len(parts)}:v=1:a=1[v][a]"
    n = len(parts)
    media.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs,
               "-f", "ffmetadata", "-i", meta, "-filter_complex", graph,
               "-map", "[v]", "-map", "[a]", "-map_metadata", str(n), "-map_chapters", str(n),
               "-c:v", "libopenh264", "-b:v", str(bitrate), "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", out])


def assemble(parts, work):
    """Writes work/source.mp4 and work/assemble.json. Returns the assemble info."""
    info, chapters, total = plan(parts)
    meta = work / "chapters.ffmeta"
    write_ffmetadata(chapters, total, meta)
    out, tmp = work / "source.mp4", work / "source.tmp.mp4"

    reencoded = False
    try:
        _concat_copy(parts, meta, tmp)
        got = media.duration(tmp)
        if abs(got - total) > FRAME_TOLERANCE:
            raise RuntimeError(f"joined file is {got:.2f}s, parts add up to {total:.2f}s")
    except RuntimeError as e:
        print(f"       stream copy failed, re-encoding the parts once instead:\n       {e}")
        _concat_reencode(parts, meta, tmp)
        reencoded = True
    tmp.replace(out)
    # The render step caches loudness of the old source.
    (work / "loudness.json").unlink(missing_ok=True)

    result = {"parts": info, "duration": total, "reencoded": reencoded, "chapters": chapters}
    (work / "assemble.json").write_text(json.dumps(result, indent=1))
    print(f"       {len(parts)} parts, {total:.1f}s, "
          f"{'re-encoded' if reencoded else 'stream copy'}, {len(chapters)} chapters")
    return result
