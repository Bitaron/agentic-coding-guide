"""Speech to word-level timestamps with local whisper.cpp."""
import hashlib
import json

from . import config, media


def transcribe(raw, work):
    """Writes work/words.json: [{"t0": sec, "t1": sec, "w": "word"}, ...]."""
    wav = work / "speech16k.wav"
    media.extract_speech_audio(raw, wav)
    media.run([config.WHISPER_BIN, "-m", config.WHISPER_MODEL, "-f", wav,
               "-t", config.THREADS, "-ml", "1", "-sow",   # one segment per word
               "-oj", "-of", work / "whisper"])
    wav.unlink()

    segments = json.loads((work / "whisper.json").read_text())["transcription"]
    words = []
    for seg in segments:
        text = seg["text"].strip()
        if not text or text[0] in "[(":            # [BLANK_AUDIO], (keyboard clicking), ...
            continue
        words.append({"t0": seg["offsets"]["from"] / 1000,
                      "t1": seg["offsets"]["to"] / 1000, "w": text})
    (work / "words.json").write_text(json.dumps(words, indent=0))
    return words


def file_hash(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()[:16]


def transcribe_parts(parts, work):
    """Transcribe each part on its own, cached by file hash, and join with time offsets.

    parts: [{"path", "offset"}] from assemble.json. Replacing one part re-transcribes only it.
    """
    cache = work / "parts-cache"
    words = []
    for i, part in enumerate(parts, 1):
        path = part["path"]
        folder = cache / file_hash(path)
        name = path.rsplit("/", 1)[-1]
        if (folder / "words.json").exists():
            print(f"       part {i} ({name}): cache hit", flush=True)
            part_words = json.loads((folder / "words.json").read_text())
        else:
            print(f"       part {i} ({name}): transcribing", flush=True)
            folder.mkdir(parents=True, exist_ok=True)
            part_words = transcribe(path, folder)
        off = part["offset"]
        words += [{"t0": round(w["t0"] + off, 3), "t1": round(w["t1"] + off, 3), "w": w["w"]}
                  for w in part_words]
    (work / "words.json").write_text(json.dumps(words, indent=0))
    return words
