"""The episode script (Markdown): chapter names and a check of what was said. No LLM.

Only text the presenter speaks counts. Ignored: the `# title` line, the blockquote meta
lines at the top, fenced code blocks, italic stage cues like *(Excalidraw: ...)*, horizontal
rules, and everything from `## Scenes` on. Text before the first `##` is the intro section.
Sections are matched to chapters by order.
"""
import difflib
import re
from pathlib import Path

from . import edit

FENCE = re.compile(r"^\s*(```|~~~)")
RULE = re.compile(r"^[-*_]{3,}$")
CUE = re.compile(r"\*\(.*?\)\*")                       # *(Excalidraw: add the ball)*
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
SENTENCE = re.compile(r"(?<=[.?!])[\"'”’)*_]*\s+")
END_SECTIONS = {"scenes"}
SKIPPED_BELOW = 0.5                                     # a sentence counts as skipped below this match
NUMBERS = dict(enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                         "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty"
                         .split()))


def _clean(line):
    line = re.sub(r"^>\s?", "", line)                   # blockquote in the body is spoken
    line = re.sub(r"^(\d+\.|[-*+])\s+", "", line)       # list markers
    line = CUE.sub(" ", line)
    line = LINK.sub(r"\1", line)
    return re.sub(r"[*`]", "", line).strip()


def parse(path):
    """[{"title": heading or None for the intro, "sentences": [str]}], spoken text only."""
    sections = [{"title": None, "paras": [[]]}]
    in_code, at_top = False, True
    for line in Path(path).read_text().splitlines():
        st = line.strip()
        if FENCE.match(st):
            in_code = not in_code
            continue
        if in_code:
            continue
        if st.startswith("## "):
            title = _clean(st[3:])
            if title.lower() in END_SECTIONS:
                break
            sections.append({"title": title, "paras": [[]]})
            at_top = False
        elif st.startswith("# ") or (at_top and st.startswith(">")):
            continue
        elif not st or RULE.match(st):
            sections[-1]["paras"].append([])
        else:
            at_top = False
            text = _clean(st)
            if text:
                sections[-1]["paras"][-1].append(text)

    out = []
    for sec in sections:
        sentences = [s.strip() for p in sec["paras"] if p
                     for s in SENTENCE.split(" ".join(p)) if _tokens(s)]
        if sentences or sec["title"] is not None:
            out.append({"title": sec["title"], "sentences": sentences})
    return out


def _tokens(text):
    out = []
    for t in re.split(r"[\s\-–—/]+", text.lower()):
        t = re.sub(r"[^a-z0-9]", "", t.replace("’", "'"))
        if t:
            out.append(NUMBERS.get(int(t), t) if t.isdigit() else t)
    return out


def chapter_names(sections):
    """Script headings in order, one per chapter (None for the intro)."""
    return [s["title"] for s in sections]


def spoken_by_chapter(words, chapters, timeline):
    """For each real chapter: the words kept in the final video (retakes removed)."""
    real = edit.real_chapters(chapters)
    bounds = [c["start"] for c in real] + [float("inf")]
    out = [[] for _ in real]
    for w in words:
        if not (edit.map_time(timeline, w["t0"])[1] or edit.map_time(timeline, w["t1"])[1]):
            continue
        for i in range(len(real)):
            if bounds[i] <= w["t0"] < bounds[i + 1]:
                out[i].append(w["w"])
                break
    return out


def coverage(sections, spoken):
    """Compare each script section with the words spoken in the matching chapter.

    Returns [{"title", "match": 0..1, "skipped": [sentence]}]."""
    results = []
    for i, sec in enumerate(sections):
        script, owner = [], []
        for n, sentence in enumerate(sec["sentences"]):
            toks = _tokens(sentence)
            script += toks
            owner += [n] * len(toks)
        said = _tokens(" ".join(spoken[i])) if i < len(spoken) else []
        sm = difflib.SequenceMatcher(None, script, said, autojunk=False)
        matched = set()
        for b in sm.get_matching_blocks():
            matched.update(range(b.a, b.a + b.size))
        skipped = []
        for n, sentence in enumerate(sec["sentences"]):
            idx = [k for k, o in enumerate(owner) if o == n]
            if sum(k in matched for k in idx) / len(idx) < SKIPPED_BELOW:
                skipped.append(sentence)
        results.append({"title": sec["title"], "match": len(matched) / len(script) if script else 1.0,
                        "skipped": skipped})
    return results


def report(path, sections, spoken):
    lines = [f"Script coverage ({Path(path).name}):"]
    if len(sections) != len(spoken):
        lines.append(f"  ! {len(sections)} script sections but {len(spoken)} chapters in the "
                     f"recording; matched by order")
    for i, r in enumerate(coverage(sections, spoken), 1):
        lines.append(f"  {i}. {r['title'] or '(intro)':<40} {r['match']:4.0%}")
        for s in r["skipped"]:
            lines.append(f"       skipped: \"{s}\"")
    return "\n".join(lines) + "\n"
