"""Speech to word-level timestamps with local whisper.cpp."""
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
