"""All paths and editing rules in one place. Override paths with environment variables."""
import os
from pathlib import Path

HOME = Path.home()

# Where recordings live (outside the repo: video files never get committed)
VIDEO_ROOT = Path(os.environ.get("EPISODES_DIR", HOME / "Videos/agentic-coding"))
RAW_DIR = VIDEO_ROOT / "raw"      # OBS writes here
WORK_DIR = VIDEO_ROOT / "work"    # one folder per episode with every intermediate file

# Local tools (built from source in ~/tools, see episodes/README.md)
WHISPER_BIN = Path(os.environ.get("WHISPER_BIN", HOME / "tools/whisper.cpp/build/bin/whisper-cli"))
WHISPER_MODEL = Path(os.environ.get("WHISPER_MODEL", HOME / "tools/whisper.cpp/models/ggml-small.en.bin"))
LLAMA_BIN = Path(os.environ.get("LLAMA_BIN", HOME / "tools/llama.cpp/build/bin/llama-completion"))
LLAMA_MODEL = Path(os.environ.get(
    "LLAMA_MODEL", HOME / "tools/llama.cpp-models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"))
OPENCODE_MODEL = os.environ.get("OPENCODE_MODEL", "opencode/nemotron-3.5-lightning-free")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "haiku")
THREADS = os.cpu_count() or 4

# --- Editing rules ---------------------------------------------------------
# Say this after a mistake; the sentence before it is removed.
RETAKE_WORD = "cut"            # spoken twice: "cut, cut"
RETAKE_PAUSE = 1.2             # a pause this long (s) also counts as a sentence boundary
# Super+F11 (obsctl.py retake) drops a chapter marker with this name: everything back to the
# start of the current section is removed, so the take that follows replaces it.
RETAKE_CHAPTER = "__retake__"

SPEECH_PAD = 0.25              # keep this much air around speech (s)
SILENCE_DB = -40               # quieter than this counts as silence
SILENCE_MIN = 2.0              # only silences at least this long (s) are touched
FREEZE_MIN = 2.0               # screen unchanged this long (s) counts as frozen

IDLE_KEEP = 0.6                # silent + frozen screen: shrink to this (s)
BUSY_KEEP_MAX = 4.0            # silent + screen moving, but shorter than this (s): keep at 1x
                               # (dragging a ball, panning to the next Excalidraw frame)
BUSY_TARGET = 6.0              # silent + screen moving (agent working): squeeze to about this (s)
BUSY_MIN_SPEED = 2.0
BUSY_MAX_SPEED = 20.0

# --- Output -----------------------------------------------------------------
OUT_W, OUT_H, FPS = 1920, 1080, 30   # 1080p gets YouTube's higher-bitrate stream
VIDEO_BITRATE = "6M"
LOUDNESS = -14                        # LUFS, YouTube's reference level
TRUE_PEAK = -1.5
