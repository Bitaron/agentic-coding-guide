"""Everything YouTube needs besides the video: captions, chapters, title, description, tags."""
import json
import re

from . import edit, llm, media

# OBS defaults, and names with no letters at all (a part file named by its timestamp)
UNNAMED = re.compile(r"^(start|chapter\s*\d*|unnamed.*|[\W\d_]*)$", re.I)


def final_words(words, timeline):
    """Words that survived the edit, with times in the final video."""
    out = []
    for w in words:
        t0, kept0 = edit.map_time(timeline, w["t0"])
        t1, kept1 = edit.map_time(timeline, w["t1"])
        if kept0 or kept1:
            out.append({"t0": t0, "t1": max(t1, t0 + 0.05), "w": w["w"]})
    return out


def _srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def captions(words, max_chars=42, max_secs=4.0):
    cues, cur = [], []
    for w in words:
        if cur and (len(" ".join(x["w"] for x in cur + [w])) > max_chars
                    or w["t1"] - cur[0]["t0"] > max_secs
                    or w["t0"] - cur[-1]["t1"] > 0.7):
            cues.append(cur)
            cur = []
        cur.append(w)
        if edit.SENTENCE_END.search(w["w"]):
            cues.append(cur)
            cur = []
    if cur:
        cues.append(cur)
    return "\n".join(f"{i}\n{_srt_time(c[0]['t0'])} --> {_srt_time(c[-1]['t1'])}\n"
                     f"{' '.join(x['w'] for x in c)}\n" for i, c in enumerate(cues, 1))


def transcript_text(words):
    """Sentences prefixed with [mm:ss], for the LLM prompt."""
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if edit.SENTENCE_END.search(w["w"]):
            lines.append(f"[{edit.fmt(cur[0]['t0'])}] " + " ".join(x["w"] for x in cur))
            cur = []
    if cur:
        lines.append(f"[{edit.fmt(cur[0]['t0'])}] " + " ".join(x["w"] for x in cur))
    return "\n".join(lines)


def chapters(raw, timeline, names=None):
    """OBS chapter markers (Super+F10) mapped onto the final video, following YouTube's rules:
    first at 00:00, each at least 10 s long, at least 3 in total (otherwise none).

    Retake markers (Super+F11) are not chapters. A chapter whose start was cut by a retake
    starts at the first kept frame after it. names: one per chapter, in order (the script's
    headings); used only where the presenter gave no name.
    """
    out = []
    for i, c in enumerate(edit.real_chapters(media.chapters(raw))):
        t, _ = edit.map_time(timeline, c["start"])
        title = "" if UNNAMED.match(c["title"].strip()) else c["title"].strip()
        if not title and names and i < len(names):
            title = names[i] or ""
        if out and t - out[-1]["start"] < 10:
            out[-1]["title"] = out[-1]["title"] or title
            continue
        out.append({"start": t, "title": title})
    if out:
        out[0]["start"] = 0.0
    return out if len(out) >= 3 else []


PROMPT = """You are writing the YouTube metadata for one episode of a video series about agentic coding (coding with AI agents).
Use only what is in the transcript. Do not invent tools, results, numbers or claims that are not said.

Return a JSON object with exactly these keys:
  "title":       under 70 characters, specific and plain, no clickbait, no emoji
  "description": 2 short paragraphs: what the viewer will learn, then what is shown. No hashtags, no timestamps.
  "tags":        8 to 12 short lowercase tags
  "chapters":    a list of {n} short titles (2 to 5 words), one per chapter, in order

Chapters (start time, and the presenter's own name if they gave one):
{chapter_list}

Transcript:
{transcript}
"""


def metadata(words, chs, backend=None):
    chapter_list = "\n".join(f"{i + 1}. {edit.fmt(c['start'])} {c['title'] or '(unnamed)'}"
                             for i, c in enumerate(chs)) or "(none)"
    prompt = PROMPT.format(n=len(chs), chapter_list=chapter_list,
                           transcript=transcript_text(words))
    meta = llm.complete_json(prompt, backend)

    # Presenter-given chapter names win; the model only fills unnamed ones.
    names = meta.get("chapters") or []
    for i, c in enumerate(chs):
        if not c["title"]:
            c["title"] = names[i] if i < len(names) else f"Part {i + 1}"
    meta["chapters"] = chs

    # Timestamps are added by code, never by the model, so they are always exact.
    desc = meta.get("description", "").strip()
    if chs:
        desc += "\n\nChapters\n" + "\n".join(f"{edit.fmt(c['start'])} {c['title']}" for c in chs)
    meta["description"] = desc
    return meta


def package(raw, work, timeline, words, backend=None, names=None):
    # Captions and transcript use only kept words: retaken sentences and sections are gone.
    fw = final_words(words, timeline)
    (work / "captions.srt").write_text(captions(fw))
    (work / "transcript.txt").write_text(transcript_text(fw) + "\n")
    meta = metadata(fw, chapters(raw, timeline, names), backend)
    (work / "metadata.json").write_text(json.dumps(meta, indent=2))
    (work / "description.txt").write_text(meta["title"] + "\n\n" + meta["description"] + "\n")
    return meta
