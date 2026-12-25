from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from storyreel.pipeline import make_videos
from storyreel.story import parse_story
from storyreel.tts import SilentTTS


class TestEmphasis(TestCase):
    def test_only_marked_occurrence_is_styled(self):
        story = parse_story("*Title*\n\nNever *never* again.")
        voice = SilentTTS()
        with TemporaryDirectory() as out, patch("storyreel.pipeline.render") as render:
            with patch.object(voice, "synthesize", wraps=voice.synthesize) as speak:
                (video,) = make_videos(story, Path(out), tts=voice)
            self.assertEqual(speak.call_args.args[0], "Title\nNever never again.")
            self.assertNotIn("*", video.path.with_suffix(".srt").read_text())
            ass = render.call_args.args[1]
            self.assertNotIn("*", ass)
            self.assertIn(r"NEVER{\c&H00FFFFFF\fs96}", ass)
            self.assertIn(r"{\c&H0000E4FF}NEVER{\c&H00FFFFFF} {\c&H003333FF\fs110}NEVER", ass)

    def test_punctuation_and_literal_stars(self):
        story = parse_story("Title\n\nSay *yes*! Keep 2*3*4 **bold** *unfinished")
        voice = SilentTTS()
        with TemporaryDirectory() as out, patch("storyreel.pipeline.render"):
            with patch.object(voice, "synthesize", wraps=voice.synthesize) as speak:
                make_videos(story, out, tts=voice)
            self.assertEqual(speak.call_args.args[0], "Title\nSay yes! Keep 2*3*4 bold *unfinished")
