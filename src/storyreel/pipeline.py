"""Story -> one or more finished videos with post text."""

from __future__ import annotations

import json
import random
import re
import tempfile
import unicodedata
from dataclasses import asdict, dataclass, field, replace
from difflib import SequenceMatcher
from pathlib import Path

from .captions import CaptionStyle, build_ass, build_srt
from .platforms import PLATFORMS, post_text, text_for
from .render import Background, RenderOptions, render
from .scenes import DEFAULT_VISUAL_STYLE, ImageSource, plan_scenes, render_scenes, scene_prompt
from .story import Story, sentences, split_parts, wpm_for
from .tts import TTS, EdgeTTS, Speech


@dataclass
class Video:
    path: Path
    part: int
    parts: int
    duration: float
    post: dict[str, str] = field(default_factory=dict)


def slugify(text: str, max_len: int = 48) -> str:
    """A file name from a title: Latin letters lose their accents, other scripts are kept as they are."""
    kept: list[str] = []
    latin = False
    for char in unicodedata.normalize("NFKD", text.replace("ı", "i").replace("İ", "I")):
        mark = unicodedata.category(char).startswith("M")
        if mark and latin:
            continue
        if not mark:
            latin = char.isascii()
        kept.append(char if mark or char.isalnum() else "-")
    text = re.sub(r"-+", "-", unicodedata.normalize("NFC", "".join(kept))).strip("-").lower()
    return text[:max_len].rstrip("-") or "story"


def _part_text(story: Story, body: str, i: int, n: int, t: dict) -> str:
    spoken_title = story.title if i == 1 else f"{story.title}. {t['part'].format(n=i)}."
    intro = (story.hook + " ") if (i == 1 and story.hook) else ""
    outro = (" " + t["outro"].format(next=i + 1)) if i < n else ""
    return f"{spoken_title}\n{intro}{body}{outro}"


_EMPHASIS = re.compile(r"(?<![\w*])\*([^\s*]+)\*(?![\w*])")


def _plan(story: Story, tts: TTS, seconds: float, tmp: Path, t: dict, on_progress) -> list[Speech]:  # type: ignore[no-untyped-def]
    """Splits and voices the story. If a voiced part is too long, re-splits with the measured speed."""
    wpm = wpm_for(story.lang)
    speeches: list[Speech] = []
    for attempt in range(3):
        bodies = split_parts(story.body, seconds, wpm=wpm)
        n = len(bodies)
        speeches = []
        too_long = False
        for i, body in enumerate(bodies, start=1):
            if on_progress:
                on_progress(f"part {i}/{n}: voice")
            text = _part_text(story, body, i, n, t)
            spoken = _EMPHASIS.sub(r"\1", text)
            sp = tts.synthesize(spoken, tmp / f"voice{attempt}-{i}")
            if spoken != text:
                # Match occurrences, even when the voice skips a token.
                original, clean = text.split(), spoken.split()
                matches = SequenceMatcher(None, clean, [w.text for w in sp.words], autojunk=False)
                for src, dst, length in matches.get_matching_blocks():
                    for offset in range(length):
                        if original[src + offset] != clean[src + offset]:
                            sp.words[dst + offset].emphasized = True
            speeches.append(sp)
            if sp.duration > seconds * 1.08 and len(sentences(body)) > 1 and attempt < 2:
                measured = len(text.split()) / sp.duration * 60
                wpm = max(60, int(min(wpm, measured) * 0.95))
                too_long = True
                break
        if not too_long:
            break
    return speeches


def _clips(bg: Background) -> list[Path]:
    """The clips to choose from when a background is a folder; empty when it is a file or a gradient."""
    if bg.path is None or not Path(bg.path).is_dir():
        return []
    extensions = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi"}
    clips = sorted(p for p in Path(bg.path).iterdir() if p.suffix.lower() in extensions and p.is_file())
    if not clips:
        raise ValueError(f"No supported video files in background folder: {bg.path}")
    return clips


def make_videos(
    story: Story,
    out_dir: str | Path = "out",
    *,
    platform: str = "all",
    tts: TTS | None = None,
    background: Background | None = None,
    bottom: Background | None = None,
    render_options: RenderOptions | None = None,
    style: CaptionStyle | None = None,
    part_seconds: float | None = None,
    images: ImageSource | None = None,
    visual_style: str = DEFAULT_VISUAL_STYLE,
    scene_seconds: float = 5.0,
    on_progress=None,  # type: ignore[no-untyped-def]
) -> list[Video]:
    """Renders the story into ready-to-post vertical videos (split into parts if it is long).

    With ``images`` (a folder or an image generator) the background is an animation: one picture per
    scene of about ``scene_seconds``, with slow zoom / pan moves and cross-fades, instead of ``background``.

    With ``bottom`` (a video file or a folder of clips) the screen is split: the background or the
    animation on top, this clip below.

    Writes each MP4 with matching SRT subtitles and JSON post metadata to ``out_dir``.
    """
    if platform not in PLATFORMS:
        raise ValueError(f"Unknown platform {platform!r}: use one of {', '.join(PLATFORMS)}")
    tts = tts or EdgeTTS(lang=story.lang)
    bg = background or Background()
    clips = _clips(bg)
    bottom_clips = _clips(bottom) if bottom else []
    opts = render_options or RenderOptions()
    seconds = part_seconds or PLATFORMS[platform].part_seconds
    t = text_for(story.lang)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    story = replace(story, title=_EMPHASIS.sub(r"\1", story.title))
    slug = slugify(story.title)
    videos: list[Video] = []
    image_index = 0
    with tempfile.TemporaryDirectory(prefix="storyreel-") as tmp:
        speeches = _plan(story, tts, seconds, Path(tmp), t, on_progress)
        n = len(speeches)
        for i, speech in enumerate(speeches, start=1):
            spoken_title = story.title if i == 1 else f"{story.title}. {t['part'].format(n=i)}."
            n_title = len(spoken_title.split())
            title_words, words = speech.words[:n_title], speech.words[n_title:]
            title_until = (title_words[-1].end + 0.2) if title_words else 0.0
            card = story.title + (f" ({t['part'].format(n=i)})" if n > 1 else "")
            ass = build_ass(
                words,
                width=opts.width,
                height=opts.height,
                duration=speech.duration + opts.tail,
                style=style,
                title=card,
                title_until=title_until,
                lang=story.lang,
            )
            path = out / f"{slug}-part{i}.mp4" if n > 1 else out / f"{slug}.mp4"
            part_opts = RenderOptions(**{**opts.__dict__, "seed": None if opts.seed is None else opts.seed + i})
            part_bg = replace(bg, path=random.Random(part_opts.seed).choice(clips)) if clips else bg
            if images is not None:
                scenes = plan_scenes(speech.words, speech.duration + opts.tail, target=scene_seconds)
                pics = []
                for k, sc in enumerate(scenes):
                    if on_progress:
                        on_progress(f"part {i}/{n}: image {k + 1}/{len(scenes)}")
                    pics.append(images.image(image_index, scene_prompt(sc, story.title, visual_style), Path(tmp) / f"img{i}-{k}"))
                    image_index += 1
                if on_progress:
                    on_progress(f"part {i}/{n}: animate {len(scenes)} scenes")
                anim = render_scenes(
                    pics,
                    scenes,
                    Path(tmp) / f"scenes{i}.mp4",
                    width=opts.width,
                    height=opts.height // 4 * 2 if bottom else opts.height,
                    fps=opts.fps,
                    seed=part_opts.seed,
                )
                part_bg = Background(anim, random_start=False, dim=0.1)
            if on_progress:
                on_progress(f"part {i}/{n}: render")
            part_bottom = replace(bottom, path=random.Random(part_opts.seed).choice(bottom_clips)) if bottom_clips else bottom
            render(speech.audio, ass, path, speech.duration, part_bg, part_opts, **({"bottom": part_bottom} if part_bottom else {}))
            path.with_suffix(".srt").write_text(build_srt(words, title_words=title_words, style=style), encoding="utf-8")
            post = post_text(story.title, story.hashtags, story.lang, i, n, platform)
            video = Video(path, i, n, round(speech.duration + opts.tail, 2), post)
            path.with_suffix(".json").write_text(
                json.dumps({**asdict(video), "path": str(path)}, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            videos.append(video)
    return videos
