"""One function, three swappable backends. Pick with LLM=local|opencode|haiku.

  local     llama.cpp on this laptop. Free, private, slow (minutes).
  opencode  OpenCode's free hosted models (OPENCODE_MODEL). Free, fast.
  haiku     `claude -p` (CLAUDE_MODEL). Uses your Claude plan's limits. Best quality.
"""
import json
import os
import subprocess
import tempfile

from . import config

BACKENDS = ("local", "opencode", "haiku")


def _local(prompt):
    if not config.LLAMA_MODEL.exists():
        raise RuntimeError(f"no local model at {config.LLAMA_MODEL} (see episodes/README.md)")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(prompt)
    try:
        res = subprocess.run(
            [str(config.LLAMA_BIN), "-m", str(config.LLAMA_MODEL), "-f", f.name,
             "-cnv", "-st", "--jinja",            # one chat turn using the model's template
             "-c", "8192",                        # must be set: the default is the model's full 262k context (~18 GB)
             "--temp", "0.3", "-n", "1500", "-t", str(config.THREADS),
             "--no-display-prompt", "--simple-io"],
            capture_output=True, text=True, stdin=subprocess.DEVNULL)
    finally:
        os.unlink(f.name)
    if res.returncode != 0:
        raise RuntimeError(res.stderr[-2000:])
    return res.stdout


def _opencode(prompt):
    res = subprocess.run(["opencode", "run", "-m", config.OPENCODE_MODEL, "--format", "json", prompt],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if res.returncode != 0:
        raise RuntimeError(res.stderr[-2000:])
    # --format json streams one event per line; collect the text parts.
    text = []
    for line in res.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        part = ev.get("part") or {}
        if part.get("type") == "text" and part.get("text"):
            text.append(part["text"])
    return "".join(text) or res.stdout


def _haiku(prompt):
    res = subprocess.run(["claude", "-p", "--model", config.CLAUDE_MODEL, "--output-format", "text"],
                         input=prompt, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr[-2000:])
    return res.stdout


def complete(prompt, backend=None):
    backend = backend or os.environ.get("LLM", "local")
    fn = {"local": _local, "opencode": _opencode, "haiku": _haiku}.get(backend)
    if not fn:
        raise SystemExit(f"LLM must be one of {BACKENDS}, got {backend!r}")
    return fn(prompt)


def complete_json(prompt, backend=None):
    """Ask for JSON; tolerate chatter or code fences around it. One retry."""
    for attempt in range(2):
        text = complete(prompt, backend)
        try:
            return json.loads(text[text.index("{"):text.rindex("}") + 1])
        except ValueError:
            if attempt:
                raise RuntimeError(f"model did not return JSON:\n{text[:1500]}")
            prompt += "\n\nReturn ONLY the JSON object, nothing else."
