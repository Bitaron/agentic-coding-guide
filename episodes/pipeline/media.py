"""Thin wrappers around ffmpeg/ffprobe."""
import json
import re
import subprocess


def run(cmd, capture=True):
    """Run a command; return stderr+stdout text. Raise with the tail of the log on failure."""
    res = subprocess.run([str(c) for c in cmd], capture_output=capture, text=True)
    out = (res.stdout or "") + (res.stderr or "")
    if res.returncode != 0:
        tail = "\n".join(out.strip().splitlines()[-15:])
        raise RuntimeError(f"command failed: {cmd[0]} ...\n{tail}")
    return out


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-show_chapters",
               "-of", "json", path])
    return json.loads(out[out.index("{"):])


def duration(path):
    return float(probe(path)["format"]["duration"])


def chapters(path):
    return [{"start": float(c["start_time"]), "title": c.get("tags", {}).get("title", "")}
            for c in probe(path).get("chapters", [])]


def extract_speech_audio(src, dst):
    """16 kHz mono WAV, the format whisper expects."""
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vn", "-ac", "1", "-ar", "16000", dst])


def silences(src, noise_db, min_len):
    log = run(["ffmpeg", "-hide_banner", "-nostats", "-i", src, "-vn",
               "-af", f"silencedetect=noise={noise_db}dB:d={min_len}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    if len(ends) < len(starts):               # silence runs to the end of the file
        ends.append(duration(src))
    return list(zip(starts, ends))


def freezes(src, min_len):
    """Spans where the screen does not change. Analysed small and at 5 fps: fast and good enough."""
    log = run(["ffmpeg", "-hide_banner", "-nostats", "-i", src, "-an",
               "-vf", f"fps=5,scale=320:-2,freezedetect=n=0.003:d={min_len}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", log)]
    if len(ends) < len(starts):
        ends.append(duration(src))
    return list(zip(starts, ends))


def measure_loudness(src, target, true_peak, pre=""):
    """First pass of two-pass loudnorm. Returns the measured values for the second pass.
    pre: filters the second pass runs before loudnorm (the voice chain), so they are measured too."""
    log = run(["ffmpeg", "-hide_banner", "-nostats", "-i", src, "-vn",
               "-af", f"{pre + ',' if pre else ''}loudnorm=I={target}:TP={true_peak}:LRA=11:print_format=json",
               "-f", "null", "-"])
    return json.loads(log[log.rindex("{"):log.rindex("}") + 1])
