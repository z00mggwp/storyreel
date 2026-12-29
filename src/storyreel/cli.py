"""Command line: ``storyreel make | check | auto | write | demo | voices | upload-youtube``."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__
from .captions import CAPTION_PRESETS, CaptionStyle
from .pipeline import Video, make_videos, slugify
from .platforms import PLATFORMS
from .render import Background, RenderOptions
from .scenes import DEFAULT_VISUAL_STYLE, get_images
from .story import Story, apply_replacements, load_replacements, load_story, split_parts, wpm_for
from .tts import get_tts


def _speaking_rate(value: str) -> str:
    match = re.fullmatch(r"([+-]?)(\d+)%?", value.strip())
    if not match:
        raise argparse.ArgumentTypeError("expected a percentage such as +15% or -5%")
    return f"{match.group(1) or '+'}{match.group(2)}%"


def _joined_rate(argv: list[str]) -> list[str]:
    """``--rate -5%`` becomes ``--rate=-5%``: argparse would read ``-5%`` as another option."""
    out: list[str] = []
    for arg in argv:
        if out and out[-1] == "--rate" and re.fullmatch(r"-\d+%?", arg):
            out[-1] = f"--rate={arg}"
        else:
            out.append(arg)
    return out


def _voice_language(voice: str | None) -> str | None:
    """``tr-TR-EmelNeural`` speaks Turkish. A multilingual voice says nothing about the story's language."""
    match = re.match(r"([a-z]{2,3})-[A-Z]{2}-", voice or "")
    return match.group(1) if match and "Multilingual" not in voice else None  # type: ignore[operator]


def _caption_position(value: str) -> float:
    message = "expected a fraction between 0 and 1"
    try:
        y = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if not 0.0 <= y <= 1.0:
        raise argparse.ArgumentTypeError(message)
    return y


def _video_size(value: str) -> tuple[int, int]:
    message = "expected WIDTHxHEIGHT with positive dimensions, e.g. 1080x1920"
    try:
        width, height = (int(part) for part in value.lower().split("x"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError(message)
    return width, height


def _positive_int(value: str) -> int:
    message = "expected a whole number greater than 0"
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if number <= 0:
        raise argparse.ArgumentTypeError(message)
    return number


def _positive_float(value: str) -> float:
    message = "expected a number greater than 0"
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError(message)
    return number


def _non_negative_float(value: str) -> float:
    message = "expected a number 0 or greater"
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError(message)
    return number


def _caption_color(value: str) -> str:
    if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", value):
        raise argparse.ArgumentTypeError("expected six hexadecimal digits (RRGGBB), optionally prefixed by #")
    return value


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--lang", default=None, help="story language: en, tr, de, es, fr, pt ... (default: en)")
    p.add_argument("--bg", default=None, help="background video or folder (random clip per part). Default: animated gradient")
    p.add_argument(
        "--bg-bottom",
        default=None,
        help="split screen: a video or folder for the lower half (gameplay, satisfying clips); --bg or --images fills the top",
    )
    p.add_argument("--replace", default=None, metavar="FILE", help=REPLACE_HELP)
    p.add_argument("--music", default=None, help="background music file; it is ducked under the voice")
    p.add_argument("--music-volume", type=_non_negative_float, default=0.16)
    p.add_argument("--tts", default="edge", choices=["edge", "elevenlabs", "openai", "silent"], help="voice engine (default: edge, free)")
    p.add_argument("--voice", default=None, help="ElevenLabs voice ID or Edge voice name, see `storyreel voices --lang tr`")
    p.add_argument("--rate", type=_speaking_rate, default="+8%", help="speaking speed for edge voices, e.g. +15%%")
    p.add_argument("--platform", default="all", choices=list(PLATFORMS), help="length and post-text preset")
    p.add_argument("--part-seconds", type=_positive_float, default=None, help="max length of one part (default per platform)")
    p.add_argument("--out", default="out", help="output folder")
    p.add_argument("--size", type=_video_size, default="1080x1920", help="video size WIDTHxHEIGHT")
    p.add_argument("--font", default="Arial")
    p.add_argument("--caption-color", type=_caption_color, default="FFFFFF", help="caption colour (RRGGBB)")
    p.add_argument("--highlight", type=_caption_color, default="FFE400", help="colour of the word being spoken (RRGGBB)")
    p.add_argument(
        "--caption-y",
        type=_caption_position,
        default=None,
        help=f"caption centre as a fraction of the video height from the top (0 to 1; default: {CaptionStyle.y}, 0.5 with --bg-bottom)",
    )
    p.add_argument("--top-text", default="", help="show a short line at the top throughout each video")
    p.add_argument("--style", choices=CAPTION_PRESETS, default="default", help="caption preset (hype: one large word at a time)")
    p.add_argument("--words-per-caption", type=_positive_int, help="override the preset's word count")
    p.add_argument("--no-upper", action="store_true", help="keep caption casing")
    p.add_argument("--no-progress-bar", action="store_true")
    p.add_argument(
        "--images",
        default=None,
        help="animated scenes instead of a background video: a folder of pictures, or generate them with openai / pollinations (free)",
    )
    p.add_argument("--visual-style", default=None, help="style added to every image prompt, e.g. 'pixar style 3d animation'")
    p.add_argument("--scene-seconds", type=_positive_float, default=5.0, help="about how long each picture stays on screen")
    p.add_argument("--seed", type=int, default=None, help="make background choices reproducible")


REPLACE_HELP = "word list, one 'word = replacement' per line, applied to speech and captions (e.g. AITA = am I the jerk)"


def _replacements(a: argparse.Namespace) -> list[tuple[str, str]]:
    return load_replacements(a.replace) if a.replace else []


STORY_EXTENSIONS = {".txt", ".md", ".json"}


def _story_files(paths: list[str]) -> list[Path]:
    """Expands folders into the story files inside them, in name order."""
    files: list[Path] = []
    for p in map(Path, paths):
        if not p.is_dir():
            files.append(p)
            continue
        found = sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in STORY_EXTENSIONS)
        if not found:
            raise SystemExit(f"storyreel: no story files (.txt, .md, .json) in {p}")
        files.extend(found)
    return files


def _check_media_paths(a: argparse.Namespace) -> bool:
    """Report a missing --music, --bg, --bg-bottom or --replace path before any voicing or rendering starts."""
    if a.music and not Path(a.music).is_file():
        print(f"storyreel: --music file not found: {a.music}", file=sys.stderr)
        return False
    if a.replace and not Path(a.replace).is_file():
        print(f"storyreel: --replace file not found: {a.replace}", file=sys.stderr)
        return False
    for flag, value in (("--bg", a.bg), ("--bg-bottom", a.bg_bottom)):
        if value and not Path(value).exists():
            print(f"storyreel: {flag} path not found: {value}", file=sys.stderr)
            return False
    return True


def _make(a: argparse.Namespace) -> int:
    """Renders every story; a broken one is reported and the rest still render."""
    if not _check_media_paths(a):
        return 1
    files = _story_files(a.story)
    pairs = _replacements(a)  # read once, so a mistake in the list stops before any rendering
    if len(files) == 1:
        path = files[0]
        try:
            story = apply_replacements(load_story(path, lang=a.lang or "en"), pairs)
        except FileNotFoundError:
            print(f"storyreel: no such story file: {path}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"storyreel: {path}: {exc}", file=sys.stderr)
            return 1
        _render(story, a)
        return 0
    failed: list[Path] = []
    titles: dict[str, Path] = {}
    for n, path in enumerate(files, start=1):
        print(f"[{n}/{len(files)}] {path}", file=sys.stderr)
        try:
            story = apply_replacements(load_story(path, lang=a.lang or "en"), pairs)
            name = slugify(story.title)
            if name in titles:
                raise ValueError(f"same title as {titles[name]}, its videos would be overwritten")
            titles[name] = path
            _render(story, a)
        except Exception as exc:  # one bad story must not stop an overnight batch
            print(f"✗ {path}: {exc}", file=sys.stderr)
            failed.append(path)
    if failed:
        print(f"{len(failed)} of {len(files)} stories failed: {', '.join(map(str, failed))}", file=sys.stderr)
    return 1 if failed else 0


def _check(a: argparse.Namespace) -> int:
    """Shows how long each story will run and how many parts it makes, without voicing or rendering."""
    seconds = a.part_seconds or PLATFORMS[a.platform].part_seconds
    failed = 0
    estimates = []
    titles: dict[str, Path] = {}
    pairs = _replacements(a)
    for path in _story_files(a.story):
        try:
            story = apply_replacements(load_story(path, lang=a.lang or "en"), pairs)
            name = slugify(story.title)
            if name in titles:
                raise ValueError(f"same title as {titles[name]}, its videos would be overwritten")
            titles[name] = path
        except Exception as exc:  # report every broken story, not only the first
            print(f"✗ {path}: {exc}", file=sys.stderr)
            failed += 1
            continue
        # The default voice speaks 8% faster than the measured words per minute.
        wpm = round(wpm_for(story.lang) * 1.08)
        parts = len(split_parts(story.body, seconds, wpm=wpm))
        if a.json:
            estimates.append({"path": str(path), "words": story.words, "seconds": story.estimated_seconds(wpm), "parts": parts})
            continue
        print(
            f"✓ {path}: {story.words} words, about {story.estimated_seconds(wpm):.0f}s, "
            f"{parts} part{'' if parts == 1 else 's'} of up to {seconds:.0f}s"
        )
    if a.json:
        print(json.dumps(estimates))
    return 1 if failed else 0


def _render(story: Story, a: argparse.Namespace) -> list[Video]:
    # Letters only Turkish (and Azerbaijani) use: without --lang the voice and the capitals would be English.
    if not a.lang and story.lang == "en" and len(re.findall("[ğĞıİ]", story.body)) >= 3:
        print("storyreel: this story looks Turkish; add --lang tr for a Turkish voice and captions", file=sys.stderr)
    w, h = a.size
    preset = CAPTION_PRESETS[a.style]
    style = replace(
        preset,
        font=a.font,
        color=a.caption_color,
        highlight=a.highlight,
        progress_color=a.highlight,
        uppercase=not a.no_upper,
        y=a.caption_y if a.caption_y is not None else (0.5 if a.bg_bottom else preset.y),
        top_text=a.top_text,
        max_words=preset.max_words if a.words_per_caption is None else a.words_per_caption,
        progress_bar=not a.no_progress_bar,
    )
    videos = make_videos(
        story,
        a.out,
        platform=a.platform,
        tts=get_tts(a.tts, voice=a.voice, lang=story.lang, rate=a.rate),
        background=Background(Path(a.bg) if a.bg else None),
        bottom=Background(Path(a.bg_bottom)) if a.bg_bottom else None,
        render_options=RenderOptions(width=w, height=h, music=Path(a.music) if a.music else None, music_volume=a.music_volume, seed=a.seed),
        style=style,
        part_seconds=a.part_seconds,
        images=get_images(a.images, a.seed) if a.images else None,
        visual_style=a.visual_style or DEFAULT_VISUAL_STYLE,
        scene_seconds=a.scene_seconds,
        on_progress=lambda msg: print(f"  {msg}", file=sys.stderr),
    )
    for v in videos:
        print(f"✓ {v.path}  ({v.duration:.0f}s, part {v.part}/{v.parts})")
    first = videos[0].post
    key = next((k for k in first if k.endswith("_caption")), None)
    if key:
        print(f"\nCaption ({key.split('_')[0]}):\n{first[key]}")
    print("\nPost texts for every platform are next to each video as .json")
    return videos


def _explain(exc: Exception) -> str:
    """One readable line for a failure, with a way forward when the voice service cannot be reached."""
    message = str(exc).strip() or type(exc).__name__
    if type(exc).__module__.split(".")[0] in ("aiohttp", "edge_tts"):
        message = f"the free voice service did not answer ({message}). Check your internet connection, or try --tts silent."
    return message


def entry(argv: list[str] | None = None) -> int:
    """What the ``storyreel`` command runs: ``main`` with failures put into words."""
    # A Windows console or a redirected log may not be able to print "✓"; that must not end the run.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        return main(argv)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        if os.environ.get("STORYREEL_DEBUG"):
            raise
        print(f"storyreel: {_explain(exc)}\n(set STORYREEL_DEBUG=1 for the full traceback)", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="storyreel", description="Turn stories into viral-style vertical videos for TikTok, Reels and Shorts."
    )
    ap.add_argument("--version", action="version", version=f"storyreel {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("make", help="make videos from story files (.txt / .md / .json)")
    p.add_argument("story", nargs="+", help="one or more story files, or folders of them")
    _common(p)

    p = sub.add_parser("check", help="estimate length and part count of stories without rendering")
    p.add_argument("--json", action="store_true", help="print story estimates as one JSON array")
    p.add_argument("story", nargs="+", help="one or more story files, or folders of them")
    p.add_argument("--lang", default=None, help="story language (default: en)")
    p.add_argument("--platform", default="all", choices=list(PLATFORMS))
    p.add_argument("--part-seconds", type=_positive_float, default=None, help="max length of one part (default per platform)")
    p.add_argument("--replace", default=None, metavar="FILE", help=REPLACE_HELP)

    p = sub.add_parser("auto", help="let an LLM write an original story about TOPIC, then make the videos")
    p.add_argument("topic")
    p.add_argument("--words", type=int, default=220)
    p.add_argument("--model", default=None)
    p.add_argument("--provider", default=None, choices=["anthropic", "openai"])
    _common(p)

    p = sub.add_parser("write", help="only write a story with an LLM and save it as JSON")
    p.add_argument("topic")
    p.add_argument("--lang", default="en")
    p.add_argument("--words", type=int, default=220)
    p.add_argument("--model", default=None)
    p.add_argument("--provider", default=None, choices=["anthropic", "openai"])
    p.add_argument("-o", "--output", default=None, help="file to write (default: print)")

    p = sub.add_parser("demo", help="render a built-in sample story (no files needed)")
    _common(p)

    p = sub.add_parser("voices", help="list or preview Edge TTS voices")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--preview", nargs=2, metavar=("VOICE", "TEXT"), help="save a spoken sample to preview.mp3")
    mode.add_argument("--json", action="store_true", help="print the voice list as JSON")
    p.add_argument("--lang", default=None, help="filter by language, e.g. tr or en-US")

    p = sub.add_parser("upload-youtube", help="upload a rendered video to YouTube (private by default)")
    p.add_argument("video")
    p.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    p.add_argument("--client-secret", default="client_secret.json")

    a = ap.parse_args(_joined_rate(sys.argv[1:] if argv is None else argv))

    if a.cmd is None:  # a first run with no arguments: show what there is
        ap.print_help()
        print("\nStart here: storyreel demo")
        return 0
    if a.cmd != "voices" and getattr(a, "voice", None) and not a.lang:
        a.lang = _voice_language(a.voice)
    if a.cmd == "make":
        return _make(a)
    elif a.cmd == "check":
        return _check(a)
    elif a.cmd == "demo":
        from .samples import SAMPLES

        if not _check_media_paths(a):
            return 1
        _render(apply_replacements(SAMPLES.get(a.lang or "en", SAMPLES["en"]), _replacements(a)), a)
    elif a.cmd in ("auto", "write"):
        from .llm import write_story

        pairs = _replacements(a) if a.cmd == "auto" else []
        story = write_story(a.topic, lang=a.lang or "en", words=a.words, provider=a.provider, model=a.model)
        story = apply_replacements(story, pairs)
        data = json.dumps(
            {"title": story.title, "hook": story.hook, "story": story.body, "hashtags": story.hashtags, "lang": story.lang},
            ensure_ascii=False,
            indent=2,
        )
        if a.cmd == "write":
            if a.output:
                Path(a.output).write_text(data, encoding="utf-8")
                print(f"✓ {a.output}")
            else:
                print(data)
        else:
            Path(a.out).mkdir(parents=True, exist_ok=True)
            print(f"Story: {story.title}", file=sys.stderr)
            videos = _render(story, a)
            # Named after the story, so the next one does not overwrite it.
            videos[0].path.with_name(f"{slugify(story.title)}.story.json").write_text(data, encoding="utf-8")
    elif a.cmd == "voices":
        from tempfile import TemporaryDirectory

        from .tts import EdgeTTS, list_voices

        if a.preview:
            voice, text = a.preview
            target = Path("preview.mp3")
            # Edge streams to disk, so a failed request must not truncate the previous sample.
            with TemporaryDirectory(dir=target.parent) as folder:
                sample = Path(folder) / target.name
                EdgeTTS(voice=voice).synthesize(text, sample)
                sample.replace(target)
            print(f"Saved {target}")
            return 0

        voices = list_voices(a.lang)
        if a.json:
            print(json.dumps([{"name": v["ShortName"], "gender": v["Gender"], "locale": v["Locale"]} for v in voices]))
            return 0
        for v in voices:
            print(f"{v['ShortName']:40} {v['Gender']:7} {v['Locale']}")
        if voices:
            print(f'Example: storyreel voices --preview {voices[0]["ShortName"]} "Once upon a time..."')
        else:
            print("No matching voices found.")
    elif a.cmd == "upload-youtube":
        from .youtube import upload

        meta_path = Path(a.video).with_suffix(".json")
        post = json.loads(meta_path.read_text(encoding="utf-8"))["post"] if meta_path.exists() else {}
        title = post.get("shorts_title") or Path(a.video).stem
        url = upload(
            a.video,
            title,
            post.get("shorts_caption", ""),
            [t.lstrip("#") for t in post.get("hashtags", "").split()],
            a.privacy,
            a.client_secret,
        )
        print(f"✓ uploaded ({a.privacy}): {url}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(entry())
