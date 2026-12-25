"""Builds and runs the ffmpeg command that turns narration + captions + background into a vertical video."""

from __future__ import annotations

import random
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import ffmpeg

#: a still picture given as a background is held for the whole video
PICTURE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

#: Colour sets for the generated animated background (used when no background video is given).
PALETTES = [
    ["0f0c29", "302b63", "24243e", "6a3093"],
    ["000428", "004e92", "1cb5e0", "000046"],
    ["1a2a6c", "b21f1f", "fdbb2d", "1a2a6c"],
    ["0b486b", "f56217", "3a1c71", "d76d77"],
    ["134e5e", "71b280", "0f2027", "2c5364"],
    ["42275a", "734b6d", "141e30", "243b55"],
]


@dataclass
class Background:
    """A background video file, a folder of clips, or ``None`` for a generated animated gradient."""

    path: Path | None = None
    #: start at a random point of the file, so every video looks different
    random_start: bool = True
    #: darken the background a little so captions stay readable (0 = off)
    dim: float = 0.08


@dataclass
class RenderOptions:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    crf: int = 21
    preset: str = "veryfast"
    music: Path | None = None
    music_volume: float = 0.16
    #: seconds of video after the narration ends
    tail: float = 0.6
    seed: int | None = None


def build_command(
    audio: Path,
    ass_name: str,
    out: Path,
    duration: float,
    bg: Background,
    opts: RenderOptions,
    bg_duration: float | None = None,
    bottom: Background | None = None,
    bottom_duration: float | None = None,
) -> list[str]:
    """Returns ffmpeg arguments (without the executable). ``ass_name`` is relative to the working dir.

    With ``bottom``, the screen is split: ``bg`` fills the top half and ``bottom`` the lower half.
    """
    rnd = random.Random(opts.seed)
    w, h, fps = opts.width, opts.height, opts.fps
    total = duration + opts.tail
    args: list[str] = []

    def add_clip(clip: Background, clip_duration: float | None) -> None:
        if Path(clip.path).suffix.lower() in PICTURE_EXTENSIONS:  # type: ignore[arg-type]
            args.extend(["-loop", "1", "-framerate", str(fps)])
        elif clip_duration is not None and clip_duration > total + 1:
            start = rnd.uniform(0, clip_duration - total - 0.5) if clip.random_start else 0.0
            args.extend(["-ss", f"{start:.2f}"])
        else:
            args.extend(["-stream_loop", "-1"])
        args.extend(["-i", str(clip.path)])

    # yuv420p needs even heights.
    top_h = h // 4 * 2 if bottom else h

    if bg.path is None:
        pal = rnd.choice(PALETTES)
        colors = ":".join(f"c{i}=0x{c}" for i, c in enumerate(pal))
        args += ["-f", "lavfi", "-i", f"gradients=s={w}x{top_h}:r={fps}:n={len(pal)}:{colors}:speed=0.012:seed={rnd.randint(0, 99999)}"]
    else:
        add_clip(bg, bg_duration)

    args += ["-i", str(audio)]
    if opts.music:
        args += ["-stream_loop", "-1", "-i", str(opts.music)]

    def fill(clip: Background, height: int) -> str:
        chain = [f"scale={w}:{height}:force_original_aspect_ratio=increase", f"crop={w}:{height}", "setsar=1", f"fps={fps}"]
        if clip.path is not None and clip.dim > 0:
            chain.append(f"eq=brightness={-clip.dim:.3f}")
        return ",".join(chain)

    if bottom:
        add_clip(bottom, bottom_duration)  # added last, so the audio inputs keep their numbers
        index = 3 if opts.music else 2
        graph = f"[0:v]{fill(bg, top_h)}[top];[{index}:v]{fill(bottom, h - top_h)}[low];[top][low]vstack,ass={ass_name}[v];"
    else:
        graph = f"[0:v]{fill(bg, h)},ass={ass_name}[v];"
    if opts.music:
        graph += (
            "[1:a]aresample=48000,asplit=2[voice][key];"
            f"[2:a]aresample=48000,volume={opts.music_volume}[mus];"
            "[mus][key]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[duck];"
            "[voice][duck]amix=inputs=2:duration=first:normalize=0,apad[a]"
        )
    else:
        graph += "[1:a]aresample=48000,apad[a]"

    args += [
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{total:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        opts.preset,
        "-crf",
        str(opts.crf),
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "high",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(out),
    ]
    return args


def render(
    audio: Path, ass_text: str, out: Path, duration: float, bg: Background, opts: RenderOptions, bottom: Background | None = None
) -> Path:
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    def length(clip: Background | None) -> float | None:
        if clip is None or clip.path is None or Path(clip.path).suffix.lower() in PICTURE_EXTENSIONS:
            return None
        return ffmpeg.media_duration(clip.path)

    bg_duration, bottom_duration = length(bg), length(bottom)
    work = Path(tempfile.mkdtemp(prefix="storyreel-"))
    try:
        # run inside the temp dir so the subtitle path needs no escaping (Windows drive letters, spaces)
        (work / "captions.ass").write_text(ass_text, encoding="utf-8")
        bg_abs = Background(Path(bg.path).resolve(), bg.random_start, bg.dim) if bg.path else bg
        low = Background(Path(bottom.path).resolve(), bottom.random_start, bottom.dim) if bottom and bottom.path else None
        opts_abs = RenderOptions(**{**opts.__dict__, "music": Path(opts.music).resolve() if opts.music else None})
        command = build_command(Path(audio).resolve(), "captions.ass", out, duration, bg_abs, opts_abs, bg_duration, low, bottom_duration)
        ffmpeg.run(command, cwd=work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out
