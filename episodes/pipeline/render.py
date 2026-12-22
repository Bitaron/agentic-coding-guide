"""Cut, fast-forward, upscale and level the audio in one ffmpeg pass."""
import json

from . import config, media


def build_filter(timeline, loud):
    segs = timeline["segments"]
    normal = [i for i, g in enumerate(segs) if g["speed"] == 1]
    lines = [f"[0:v]split={len(segs)}" + "".join(f"[vs{i}]" for i in range(len(segs)))]
    if normal:
        lines.append(f"[0:a]asplit={len(normal)}" + "".join(f"[as{i}]" for i in normal))

    for i, g in enumerate(segs):
        s, e, sp = g["start"], g["end"], g["speed"]
        lines.append(f"[vs{i}]trim=start={s}:end={e},setpts=(PTS-STARTPTS)/{sp}[v{i}]")
        if sp == 1:
            lines.append(f"[as{i}]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{i}]")
        else:   # fast-forwarded stretches are silent anyway: replace with clean silence
            lines.append(f"anullsrc=r=48000:cl=mono,atrim=duration={(e - s) / sp:.3f}[a{i}]")

    pairs = "".join(f"[v{i}][a{i}]" for i in range(len(segs)))
    lines.append(f"{pairs}concat=n={len(segs)}:v=1:a=1[vc][ac]")
    lines.append(f"[vc]fps={config.FPS},scale={config.OUT_W}:{config.OUT_H}:flags=lanczos,"
                 f"format=yuv420p[vout]")
    lines.append(
        f"[ac]{config.VOICE_CHAIN + ',' if config.VOICE_CHAIN else ''}loudnorm=I={config.LOUDNESS}:TP={config.TRUE_PEAK}:LRA=11"
        f":measured_I={loud['input_i']}:measured_TP={loud['input_tp']}"
        f":measured_LRA={loud['input_lra']}:measured_thresh={loud['input_thresh']}"
        f":offset={loud['target_offset']}:linear=true,aresample=48000[aout]")
    return ";\n".join(lines)


def render(raw, work, timeline):
    loud_file = work / "loudness.json"
    loud = json.loads(loud_file.read_text()) if loud_file.exists() else None
    if not loud or loud.get("voice_chain", "") != config.VOICE_CHAIN:   # chain changed: measure again
        loud = media.measure_loudness(raw, config.LOUDNESS, config.TRUE_PEAK, config.VOICE_CHAIN)
        loud["voice_chain"] = config.VOICE_CHAIN
        loud_file.write_text(json.dumps(loud))

    graph = work / "filter.txt"
    graph.write_text(build_filter(timeline, loud))
    out = work / "final.mp4"
    media.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-stats",
               "-i", raw, "-/filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
               # raw chapter times are wrong after cutting; YouTube chapters go in the description
               "-map_chapters", "-1", "-map_metadata", "-1",
               "-c:v", "libopenh264", "-profile:v", "high", "-rc_mode", "bitrate",
               "-b:v", config.VIDEO_BITRATE, "-g", str(config.FPS * 2),
               "-c:a", "aac", "-b:a", "192k", "-ac", "2",
               "-movflags", "+faststart", out], capture=False)
    return out
