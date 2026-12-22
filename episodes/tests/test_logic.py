"""Fast tests of the editing rules: no ffmpeg, no whisper.

  python3 -m unittest discover -s episodes/tests -p 'test_logic.py'
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

EPISODES = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EPISODES))
from pipeline import assemble, config, edit, package, script  # noqa: E402

R = config.RETAKE_CHAPTER
SCRIPT_EP01 = EPISODES.parent / "docs/youtube/episode-01-deterministic-random-probabilistic.md"


def words(*spans):
    """words(("hello world.", 1.0, 2.0), ...) -> whisper-style words spread over each span."""
    out = []
    for text, t0, t1 in spans:
        ws = text.split()
        step = (t1 - t0) / len(ws)
        out += [{"t0": t0 + i * step, "t1": t0 + (i + 1) * step, "w": w} for i, w in enumerate(ws)]
    return out


class SectionRetakes(unittest.TestCase):
    def test_two_retakes_in_one_chapter_keep_only_the_last_take(self):
        chs = [{"start": 0.0, "title": "Start"}, {"start": 20.0, "title": "Setup"},
               {"start": 30.0, "title": R}, {"start": 42.0, "title": R},
               {"start": 70.0, "title": "Ending"}]
        ws = words(("Intro words here.", 1, 18), ("first bad take.", 21, 28),
                   ("second bad take.", 31, 40), ("the good take.", 43, 68), ("bye now.", 71, 85))
        tl = edit.build_timeline(90.0, ws, [], [], chs)
        self.assertEqual(tl["section_retakes"], [
            {"start": 20.0, "end": 30.0, "chapter": "Setup"},
            {"start": 20.0, "end": 42.0, "chapter": "Setup"}])
        kept = " ".join(w["w"] for w in package.final_words(ws, tl))
        self.assertNotIn("bad", kept)
        self.assertIn("the good take.", kept)

        with mock.patch.object(package.media, "chapters", return_value=chs):
            out = package.chapters("raw.mp4", tl)
        self.assertEqual([c["title"] for c in out], ["", "Setup", "Ending"])
        first_kept, kept_flag = edit.map_time(tl, 42.0)
        self.assertTrue(kept_flag)
        self.assertAlmostEqual(out[1]["start"], first_kept)
        self.assertAlmostEqual(out[1]["start"], 20.0)        # 0-20 kept, 20-42 removed

    def test_retake_before_any_chapter_removes_from_zero(self):
        chs = [{"start": 6.0, "title": R}, {"start": 30.0, "title": "Next"}]
        tl = edit.build_timeline(60.0, [], [], [], chs)
        self.assertEqual(tl["section_retakes"], [{"start": 0.0, "end": 6.0, "chapter": ""}])
        self.assertEqual(tl["segments"][0]["start"], 6.0)

    def test_report_lists_section_retakes(self):
        tl = edit.build_timeline(60.0, [], [], [], [{"start": 10.0, "title": "Setup"},
                                                     {"start": 25.0, "title": R}])
        text = edit.report(tl)
        self.assertIn("Section retakes removed (1):", text)
        self.assertIn('00:10-00:25  section "Setup"', text)

    def test_no_markers_no_new_key(self):
        tl = edit.build_timeline(60.0, [], [], [], [{"start": 0.0, "title": "Start"}])
        self.assertNotIn("section_retakes", tl)


class Chapters(unittest.TestCase):
    def test_names_order_presenter_then_script_then_unnamed(self):
        chs = [{"start": 0.0, "title": "Start"}, {"start": 20.0, "title": "My name"},
               {"start": 40.0, "title": ""}, {"start": 60.0, "title": "Chapter 4"}]
        tl = edit.build_timeline(90.0, [], [], [], chs)
        with mock.patch.object(package.media, "chapters", return_value=chs):
            out = package.chapters("raw.mp4", tl, [None, "Script A", "Script B"])
        self.assertEqual([c["title"] for c in out], ["", "My name", "Script B", ""])

    def test_retake_markers_are_not_chapters(self):
        chs = [{"start": 0.0, "title": "A"}, {"start": 30.0, "title": R},
               {"start": 50.0, "title": "B"}, {"start": 80.0, "title": "C"}]
        tl = edit.build_timeline(100.0, [], [], [], chs)
        with mock.patch.object(package.media, "chapters", return_value=chs):
            out = package.chapters("raw.mp4", tl)
        self.assertEqual([c["title"] for c in out], ["A", "B", "C"])


class BusyKeep(unittest.TestCase):
    def test_short_silent_motion_stays_at_normal_speed(self):
        # silent 10-13 s (a pan) and 20-50 s (an agent working); screen never frozen
        tl = edit.build_timeline(60.0, [], [(10.0, 13.0), (20.0, 50.0)], [], None)
        speeds = {(g["start"], g["end"]): g["speed"] for g in tl["segments"]}
        self.assertTrue(all(sp == 1.0 for (s, e), sp in speeds.items() if s < 15))
        fast = [g for g in tl["segments"] if g["speed"] > 1]
        self.assertEqual(len(fast), 1)
        self.assertGreater(fast[0]["end"] - fast[0]["start"], 25)


class Script(unittest.TestCase):
    def test_episode_01_only_spoken_text(self):
        secs = script.parse(SCRIPT_EP01)
        self.assertEqual([s["title"] for s in secs],
                         [None, "Deterministic", "Random", "Probability",
                          "What does this have to do with coding?"])
        text = " ".join(" ".join(s["sentences"]) for s in secs)
        for gone in ("Excalidraw", "print(a)", "Runtime", "Episode 1", "US Mint", "───"):
            self.assertNotIn(gone, text)
        self.assertIn("We eat ___.", text)              # a blockquote in the body is spoken
        self.assertEqual(secs[-1]["sentences"][-1], "Allah Hafez.")

    def test_coverage_lists_exactly_the_skipped_sentence(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "s.md"
            md.write_text("# T\n\n> meta\n\nHello there. Welcome in.\n\n## One\n\n"
                          "The cat sat on the mat. *(Excalidraw: draw cat)* The dog ran far away.\n"
                          "Birds can fly very high.\n\n```\ncode here\n```\n\n## Scenes\n\nnot spoken.\n")
            secs = script.parse(md)
            spoken = [["Hello", "there.", "Welcome", "in."],
                      ["The", "cat", "sat", "on", "the", "mat.", "Birds", "can", "fly", "very", "high."]]
            res = script.coverage(secs, spoken)
            self.assertEqual(res[0]["skipped"], [])
            self.assertEqual(res[1]["skipped"], ["The dog ran far away."])
            self.assertIn('skipped: "The dog ran far away."', script.report(md, secs, spoken))

    def test_count_mismatch_warns(self):
        secs = [{"title": None, "sentences": ["a b."]}, {"title": "X", "sentences": ["c d."]}]
        self.assertIn("! 2 script sections but 1 chapters", script.report("s.md", secs, [["a", "b"]]))

    def test_spoken_by_chapter_skips_removed_words(self):
        chs = [{"start": 10.0, "title": "One"}, {"start": 15.0, "title": R}]
        ws = words(("intro text.", 1, 9), ("bad take.", 10.5, 14), ("good take.", 16, 20))
        tl = edit.build_timeline(30.0, ws, [], [], chs)
        self.assertEqual(script.spoken_by_chapter(ws, chs, tl),
                         [["intro", "text."], ["good", "take."]])


class Assemble(unittest.TestCase):
    def test_part_titles(self):
        self.assertEqual(assemble.part_title(Path("03-probability.mp4")), "probability")
        self.assertEqual(assemble.part_title(Path("02_the_bag.mp4")), "the bag")
        self.assertTrue(package.UNNAMED.match(assemble.part_title(Path("2026-12-21 10-15-03.mp4"))))


if __name__ == "__main__":
    unittest.main()
