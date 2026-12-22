"""End-to-end tests on synthetic recordings: ffmpeg, espeak-ng and whisper.cpp. A few minutes.

  python3 -m unittest discover -s episodes/tests -p 'test_integration.py' -v

Keeps its files in $EPISODES_TEST_DIR (default: a temporary folder, deleted afterwards).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EPISODES = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EPISODES))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline import config, edit, media, package  # noqa: E402
import clips  # noqa: E402

TOOLS = all(shutil.which(t) for t in ("ffmpeg", "ffprobe", "espeak-ng")) and config.WHISPER_BIN.exists()
GOLDEN = Path.home() / "tools/pipeline-test"        # the setup used before these features
R = config.RETAKE_CHAPTER
FRAME = 1 / 30

INTRO = ("Welcome to this short test episode about a small coding agent. "
         "We will look at three sections, and each one is long enough for a chapter.")
SETUP_KEEP = ("This is the final take of the setup section. We install the tools, "
              "open the editor, and check that everything starts without errors.")
ENDING = ("That is the end of the test episode. Thank you for watching, "
          "and see you again in the next one.")

PADDING = ("Every chapter has to run for at least ten seconds, "
           "so this sentence makes sure that it does.")


@unittest.skipUnless(TOOLS, "needs ffmpeg, espeak-ng and whisper.cpp")
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keep = os.environ.get("EPISODES_TEST_DIR")
        cls.root = Path(keep or tempfile.mkdtemp(prefix="episodes-test-"))
        cls.keep = bool(keep)
        cls.root.mkdir(parents=True, exist_ok=True)
        cls.env = {**os.environ, "EPISODES_DIR": str(cls.root / "videos")}

    @classmethod
    def tearDownClass(cls):
        if not cls.keep:
            shutil.rmtree(cls.root, ignore_errors=True)

    def produce(self, *args):
        res = subprocess.run([sys.executable, str(EPISODES / "produce.py"), *map(str, args)],
                             capture_output=True, text=True, env=self.env)
        if res.returncode:
            self.fail(f"produce.py {' '.join(map(str, args))} failed:\n{res.stdout}\n{res.stderr}")
        return res.stdout

    def work(self, name):
        return self.root / "videos/work" / name

    def clip(self, name, pieces):
        out = self.root / "clips" / f"{name}.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        if not out.exists():
            clips.make_clip(out, pieces, self.root / "tmp" / name)
        return out

    # 1 + 2 ---------------------------------------------------------------------------
    def test_1_2_section_retakes(self):
        raw = self.clip("retakes", [
            ("say", "Hello, this opening is wrong and gets thrown away."), ("retake",),
            ("say", INTRO + " " + PADDING),
            ("chapter", "Setup"),
            ("say", "First broken take of the setup section, with a mistake."), ("retake",),
            ("say", "Second broken take, also wrong, so it goes away too."), ("retake",),
            ("say", SETUP_KEEP + " " + PADDING),
            ("chapter", "Ending"), ("say", ENDING)])
        self.produce(raw, "--name", "retakes", "--until", "edit")
        w = self.work("retakes")
        tl = json.loads((w / "timeline.json").read_text())
        chs = media.chapters(raw)
        retakes = [c["start"] for c in chs if c["title"] == R]
        setup = next(c["start"] for c in chs if c["title"] == "Setup")

        # 2: the retake before any chapter removes from 0:00
        self.assertEqual(tl["section_retakes"][0]["start"], 0.0)
        self.assertAlmostEqual(tl["section_retakes"][0]["end"], retakes[0], places=2)
        # 1: two retakes in one chapter both reach back to its start; the last take is kept
        self.assertEqual([r["chapter"] for r in tl["section_retakes"][1:]], ["Setup", "Setup"])
        for r, end in zip(tl["section_retakes"][1:], retakes[1:]):
            self.assertAlmostEqual(r["start"], setup, places=2)
            self.assertAlmostEqual(r["end"], end, places=2)

        kept = " ".join(x["w"] for x in package.final_words(
            json.loads((w / "words.json").read_text()), tl)).lower()
        for gone in ("thrown away", "broken", "also wrong"):
            self.assertNotIn(gone, kept)
        self.assertIn("the setup section. we install the tools", kept)

        out = package.chapters(raw, tl)
        self.assertEqual([c["title"] for c in out], ["", "Setup", "Ending"])
        first_kept, ok = edit.map_time(tl, retakes[-1])
        self.assertTrue(ok)
        self.assertAlmostEqual(out[1]["start"], first_kept, places=3)

        report = (w / "edit-report.txt").read_text()
        self.assertIn("Section retakes removed (3):", report)

    # 3 + 4 ---------------------------------------------------------------------------
    def test_3_4_parts_and_replace(self):
        parts = [self.clip("01-introduction", [("say", INTRO)]),
                 self.clip("02-setup", [("say", SETUP_KEEP), ("chapter", "Inside setup"),
                                        ("say", "A second chapter inside the setup part.")]),
                 self.clip("03-ending", [("say", ENDING)])]
        out = self.produce("parts", "--parts", *parts, "--until", "transcribe")
        w = self.work("parts")
        src = w / "source.mp4"
        durs = [media.duration(p) for p in parts]
        self.assertAlmostEqual(media.duration(src), sum(durs), delta=FRAME)
        info = json.loads((w / "assemble.json").read_text())
        self.assertFalse(info["reencoded"])
        chs = media.chapters(src)
        self.assertEqual([c["title"] for c in chs],
                         ["introduction", "setup", "Inside setup", "ending"])
        for c, start in zip([chs[0], chs[1], chs[3]], [0, durs[0], durs[0] + durs[1]]):
            self.assertAlmostEqual(c["start"], start, delta=FRAME)
        self.assertEqual(out.count("transcribing"), 3)
        ws = json.loads((w / "words.json").read_text())
        ending = [x for x in ws if "watching" in x["w"].lower()]
        self.assertTrue(ending and ending[0]["t0"] > durs[0] + durs[1])

        # 4: replace part 2: only it is transcribed again
        new = self.clip("02-setup-v2", [("say", "The new setup take, recorded the next day. "
                                                "It replaces the old one completely.")])
        out = self.produce("parts", "--replace-part", "2", new, "--until", "transcribe")
        self.assertIn("part 1 (01-introduction.mp4): cache hit", out)
        self.assertIn("part 2 (02-setup-v2.mp4): transcribing", out)
        self.assertIn("part 3 (03-ending.mp4): cache hit", out)
        self.assertEqual(json.loads((w / "parts.json").read_text())["parts"][1], str(new))
        self.assertAlmostEqual(media.duration(src), durs[0] + media.duration(new) + durs[2],
                               delta=FRAME)
        said = " ".join(x["w"] for x in json.loads((w / "words.json").read_text())).lower()
        self.assertIn("recorded the next day", said)

    # 5 -------------------------------------------------------------------------------
    def test_5_script_coverage(self):
        md = self.root / "script.md"
        md.write_text(
            "# Test script\n\n> Runtime: 1 minute\n\n" + INTRO + "\n\n## The garden\n\n"
            "The garden has twelve green apple trees. *(Excalidraw: draw the trees)*\n"
            "Every morning the farmer waters them by hand. "
            "Yellow birds sing loudly on the wooden fence.\n\n"
            "```\nnot = spoken\n```\n\n## Scenes\n\nNot spoken.\n")
        raw = self.clip("script", [
            ("say", INTRO), ("chapter", ""),
            ("say", "The garden has twelve green apple trees. "
                    "Yellow birds sing loudly on the wooden fence.")])
        self.produce(raw, "--name", "script", "--script", md, "--until", "edit")
        report = (self.work("script") / "edit-report.txt").read_text()
        self.assertIn("Script coverage (script.md):", report)
        skipped = [ln.strip() for ln in report.splitlines() if "skipped:" in ln]
        self.assertEqual(skipped, ['skipped: "Every morning the farmer waters them by hand."'])

    # 6 -------------------------------------------------------------------------------
    def test_6_short_pan_normal_speed_long_run_squeezed(self):
        raw = self.clip("motion", [("say", "Now watch the ball move into the bag."),
                                   ("busy", 3.0),
                                   ("say", "Now the agent works for a while."),
                                   ("busy", 30.0),
                                   ("say", "And it is done.")])
        a = {"silences": media.silences(raw, config.SILENCE_DB, config.SILENCE_MIN),
             "freezes": media.freezes(raw, config.FREEZE_MIN)}
        tl = edit.build_timeline(media.duration(raw), [], a["silences"], a["freezes"])
        short = [s for s, e in a["silences"] if e - s < 10]
        long_ = [(s, e) for s, e in a["silences"] if e - s > 25]
        self.assertTrue(short and long_, a["silences"])
        at = lambda t: next(g for g in tl["segments"] if g["start"] <= t <= g["end"])  # noqa: E731
        self.assertEqual(at(short[0] + 1.0)["speed"], 1.0)
        self.assertGreater(at((long_[0][0] + long_[0][1]) / 2)["speed"], 1.0)

    # 7 -------------------------------------------------------------------------------
    @unittest.skipUnless((GOLDEN / "videos/work/test/timeline.json").exists(),
                         "needs the earlier synthetic run in ~/tools/pipeline-test")
    def test_7_single_file_regression(self):
        self.produce(GOLDEN / "synthetic.mp4", "--name", "regression", "--until", "edit")
        self.assertEqual((self.work("regression") / "timeline.json").read_text(),
                         (GOLDEN / "videos/work/test/timeline.json").read_text())


if __name__ == "__main__":
    unittest.main()
