"""Decide the edit without any LLM.

The result is a timeline: the parts of the raw recording to keep, each with a speed.
  speed 1   normal
  speed >1  silent stretch where the screen is moving (agent working): fast-forward
Parts not in the timeline are removed: retakes, and silent stretches where nothing moves.
"""
import json
import re

from . import config

SENTENCE_END = re.compile(r"[.?!]['\"]?$")


def _norm(word):
    return re.sub(r"[^a-z]", "", word.lower())


# --- retakes -----------------------------------------------------------------

def find_retakes(words):
    """Each "cut, cut" removes itself and the sentence spoken just before it.

    The sentence starts after the previous full stop or after a long pause.
    Returns [(start, end, removed_text)].
    """
    marker = config.RETAKE_WORD
    norm = [_norm(w["w"]) for w in words]
    cuts, i = [], 0
    while i < len(words):
        if norm[i] == marker * 2:                       # whisper wrote "cut-cut"
            last = i
        elif norm[i] == marker and i + 1 < len(words) and norm[i + 1] == marker:
            last = i + 1
        else:
            i += 1
            continue
        s = i
        while s > 0:
            prev = words[s - 1]
            if s < i and (SENTENCE_END.search(prev["w"])
                          or words[s]["t0"] - prev["t1"] > config.RETAKE_PAUSE):
                break
            s -= 1
        start = words[s - 1]["t1"] + 0.15 if s > 0 else 0.0
        end = words[last + 1]["t0"] - 0.15 if last + 1 < len(words) else words[last]["t1"] + 0.3
        text = " ".join(w["w"] for w in words[s:last + 1])
        cuts.append((start, max(start, end), text))
        i = last + 1
    return cuts


# --- section retakes (Super+F11) ---------------------------------------------------

def real_chapters(chapters):
    """Chapter markers without the retake markers, sorted, always starting at 0:00.

    If the first marker comes later, an unnamed chapter at 0:00 covers what was said before it.
    """
    real = sorted((c for c in chapters or [] if c["title"] != config.RETAKE_CHAPTER),
                  key=lambda c: c["start"])
    if not real or real[0]["start"] > 0:
        real.insert(0, {"start": 0.0, "title": ""})
    return real


def find_section_retakes(chapters):
    """Each retake marker at r removes [c, r], where c is the start of the current section:
    the most recent real chapter before r, or 0:00. Several retakes in a row all reach back
    to the same c, so the last take wins. Returns [(start, end, chapter_title)]."""
    cuts, c, title = [], 0.0, ""
    for ch in sorted(chapters or [], key=lambda c: c["start"]):
        if ch["title"] == config.RETAKE_CHAPTER:
            if ch["start"] > c:
                cuts.append((c, ch["start"], title))
        else:
            c, title = ch["start"], ch["title"]
    return cuts


# --- interval helpers ----------------------------------------------------------

def _intersect(a, b):
    out = []
    for s1, e1 in a:
        for s2, e2 in b:
            s, e = max(s1, s2), min(e1, e2)
            if e > s:
                out.append((s, e))
    return sorted(out)


def _subtract(a, b):
    """Intervals a minus intervals b."""
    out = []
    for s, e in a:
        pieces = [(s, e)]
        for bs, be in b:
            nxt = []
            for ps, pe in pieces:
                if be <= ps or bs >= pe:
                    nxt.append((ps, pe))
                    continue
                if bs > ps:
                    nxt.append((ps, bs))
                if be < pe:
                    nxt.append((be, pe))
            pieces = nxt
        out.extend(pieces)
    return sorted(out)


# --- timeline ----------------------------------------------------------------

def build_timeline(total, words, silences, freezes, chapters=None):
    """chapters: OBS chapter markers [{"start", "title"}], including retake markers."""
    pad = config.SPEECH_PAD
    quiet = [(s + pad, e - pad) for s, e in silences if e - s - 2 * pad >= config.SILENCE_MIN]
    idle = [iv for iv in _intersect(quiet, freezes) if iv[1] - iv[0] >= config.FREEZE_MIN]
    # Short silent motion (a drag, a pan) stays at 1x; only longer stretches are fast-forwarded.
    busy_min = max(config.SILENCE_MIN, config.BUSY_KEEP_MAX)
    busy = [iv for iv in _subtract(quiet, idle) if iv[1] - iv[0] >= busy_min]
    retakes = find_retakes(words)
    section_retakes = find_section_retakes(chapters)

    # Remove: retakes, whole-section retakes, and the middle of idle stretches
    # (keep a short beat at each end).
    half = config.IDLE_KEEP / 2
    removed = ([(s, e) for s, e, _ in retakes] + [(s, e) for s, e, _ in section_retakes]
               + [(s + half, e - half) for s, e in idle])

    segments = []
    for s, e in _subtract([(0.0, total)], removed):
        # Inside each kept piece, fast-forward the busy parts.
        fast = _intersect([(s, e)], busy)
        for fs, fe in _subtract([(s, e)], fast):
            segments.append({"start": fs, "end": fe, "speed": 1.0})
        for fs, fe in fast:
            speed = min(max((fe - fs) / config.BUSY_TARGET, config.BUSY_MIN_SPEED),
                        config.BUSY_MAX_SPEED)
            segments.append({"start": fs, "end": fe, "speed": round(speed, 2)})

    min_len = 2 / config.FPS
    segments = [g for g in sorted(segments, key=lambda g: g["start"])
                if (g["end"] - g["start"]) / g["speed"] >= min_len]
    for g in segments:
        g["start"], g["end"] = round(g["start"], 3), round(g["end"], 3)
    timeline = {"source_duration": total, "segments": segments,
                "retakes": [{"start": s, "end": e, "text": t} for s, e, t in retakes]}
    if section_retakes:     # only when there are any, so older timelines stay byte-identical
        timeline["section_retakes"] = [{"start": round(s, 3), "end": round(e, 3), "chapter": t}
                                       for s, e, t in section_retakes]
    return timeline


def out_duration(timeline):
    return sum((g["end"] - g["start"]) / g["speed"] for g in timeline["segments"])


def map_time(timeline, t):
    """Raw-recording time -> final-video time. Removed parts map to the next kept frame.

    Returns (time, kept) where kept is False if t fell inside a removed part.
    """
    acc = 0.0
    for g in timeline["segments"]:
        if t < g["start"]:
            return acc, False
        if t <= g["end"]:
            return acc + (t - g["start"]) / g["speed"], True
        acc += (g["end"] - g["start"]) / g["speed"]
    return acc, False


def fmt(t):
    m, s = divmod(int(t), 60)
    return f"{m:02d}:{s:02d}"


def report(timeline, extra=""):
    """Human-readable summary, so the edit can be checked before rendering.
    extra: more text to append (the script coverage block)."""
    total = timeline["source_duration"]
    lines = [f"Raw:   {fmt(total)}", f"Final: {fmt(out_duration(timeline))}", ""]
    sections = timeline.get("section_retakes", [])
    lines.append(f"Section retakes removed ({len(sections)}):")
    for r in sections:
        lines.append(f"  {fmt(r['start'])}-{fmt(r['end'])}  section \"{r['chapter'] or '(unnamed)'}\"")
    lines.append(f"\nRetakes removed ({len(timeline['retakes'])}):")
    for r in timeline["retakes"]:
        lines.append(f"  {fmt(r['start'])}-{fmt(r['end'])}  \"{r['text']}\"")
    fast = [g for g in timeline["segments"] if g["speed"] > 1]
    lines.append(f"\nFast-forwarded ({len(fast)}):")
    for g in fast:
        lines.append(f"  {fmt(g['start'])}-{fmt(g['end'])}  x{g['speed']}")
    text = "\n".join(lines) + "\n"
    return text + ("\n" + extra if extra else "")


def save(timeline, work, extra=""):
    (work / "timeline.json").write_text(json.dumps(timeline, indent=1))
    (work / "edit-report.txt").write_text(report(timeline, extra))
