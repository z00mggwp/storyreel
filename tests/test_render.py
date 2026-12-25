import json
from pathlib import Path

import pytest

from storyreel import Background, RenderOptions, SilentTTS, Story, make_videos
from storyreel.ffmpeg import FFmpegError, find_ffmpeg, media_duration, run
from storyreel.render import build_command


def test_build_command_gradient_without_music():
    args = build_command(Path("v.wav"), "c.ass", Path("o.mp4"), 10.0, Background(), RenderOptions(seed=1))
    assert args[:3] == ["-f", "lavfi", "-i"]
    assert args[3].startswith("gradients=s=1080x1920:r=30")
    graph = args[args.index("-filter_complex") + 1]
    assert "ass=c.ass" in graph and "eq=brightness" not in graph
    assert "[1:a]aresample=48000,apad[a]" in graph
    assert args[args.index("-t") + 1] == "10.60"


def test_build_command_background_file_random_start_and_music():
    args = build_command(
        Path("v.mp3"), "c.ass", Path("o.mp4"), 30.0, Background(Path("bg.mp4")), RenderOptions(seed=1, music=Path("m.mp3")), bg_duration=600
    )
    ss = float(args[args.index("-ss") + 1])
    assert 0 <= ss <= 600 - 31
    assert "-stream_loop" in args  # music loops
    graph = args[args.index("-filter_complex") + 1]
    assert "sidechaincompress" in graph and "eq=brightness=-0.080" in graph


def test_build_command_short_background_loops():
    args = build_command(Path("v.mp3"), "c.ass", Path("o.mp4"), 30.0, Background(Path("bg.mp4")), RenderOptions(), bg_duration=5)
    assert args[:2] == ["-stream_loop", "-1"] and "-ss" not in args


def test_build_command_split_screen():
    args = build_command(
        Path("v.mp3"),
        "c.ass",
        Path("o.mp4"),
        10.0,
        Background(),
        RenderOptions(seed=1, music=Path("m.mp3")),
        bottom=Background(Path("low.mp4")),
        bottom_duration=600,
    )
    assert args[3].startswith("gradients=s=1080x960")
    inputs = [args[i + 1] for i, a in enumerate(args) if a == "-i"]
    assert inputs[1:] == ["v.mp3", "m.mp3", "low.mp4"]
    graph = args[args.index("-filter_complex") + 1]
    assert "[3:v]scale=1080:960" in graph and "[top][low]vstack,ass=c.ass[v]" in graph


def test_split_screen_render(tmp_path):
    """The top half comes from --bg, the lower half from the bottom folder."""
    find_ffmpeg()
    top, low = tmp_path / "top.mp4", tmp_path / "low"
    low.mkdir()
    run(["-f", "lavfi", "-i", "color=c=red:s=320x240:r=15:d=4", "-pix_fmt", "yuv420p", str(top)])
    run(["-f", "lavfi", "-i", "color=c=blue:s=320x240:r=15:d=4", "-pix_fmt", "yuv420p", str(low / "a.mp4")])
    story = Story(title="Split", body="One short sentence.")
    (video,) = make_videos(
        story,
        tmp_path / "out",
        tts=SilentTTS(wpm=400),
        background=Background(top),
        bottom=Background(low),
        render_options=RenderOptions(width=270, height=480, fps=15, preset="ultrafast", seed=1),
    )
    frame = tmp_path / "frame.rgb"
    run(["-ss", "0.5", "-i", str(video.path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", str(frame)])
    pixels = frame.read_bytes()

    def pixel(y):
        return pixels[(y * 270 + 5) * 3 : (y * 270 + 5) * 3 + 3]

    assert pixel(10)[0] > 150 and pixel(10)[2] < 100
    assert pixel(400)[2] > 150 and pixel(400)[0] < 100


def test_ffmpeg_error_is_readable(tmp_path):
    with pytest.raises(FFmpegError, match="ffmpeg failed"):
        run(["-i", str(tmp_path / "missing.mp4"), str(tmp_path / "x.mp4")])


def test_end_to_end_render_in_parts(tmp_path):
    """Full pipeline with the silent voice, a generated background and a background-video file."""
    find_ffmpeg()
    bg = tmp_path / "bg.mp4"
    run(["-f", "lavfi", "-i", "testsrc2=s=320x240:r=15:d=4", "-pix_fmt", "yuv420p", str(bg)])
    body = " ".join(f"This is sentence number {i} of a test story." for i in range(14))
    story = Story(title="A small test, with a title", hook="It started on a Tuesday.", body=body, hashtags=["test"])
    videos = make_videos(
        story,
        tmp_path / "out",
        tts=SilentTTS(wpm=400),
        background=Background(bg),
        render_options=RenderOptions(width=270, height=480, fps=15, preset="ultrafast", seed=7),
        part_seconds=20,
    )
    assert len(videos) >= 2
    for v in videos:
        assert v.path.exists() and v.path.stat().st_size > 1000
        assert abs(media_duration(v.path) - v.duration) < 0.5
        subtitles = v.path.with_suffix(".srt").read_text(encoding="utf-8")
        assert subtitles.startswith("1\n00:00:00,000 --> ")
        assert "sentence" in subtitles
        meta = json.loads(v.path.with_suffix(".json").read_text(encoding="utf-8"))
        assert meta["parts"] == len(videos)
        assert "#test" in meta["post"]["tiktok_caption"]
    assert videos[0].path.name == "a-small-test-with-a-title-part1.mp4"


def test_background_folder(tmp_path, monkeypatch):
    for name in ("b.MP4", "a.mov", "notes.txt"):
        (tmp_path / name).touch()
    (tmp_path / "nested.mp4").mkdir()
    selected = []

    def capture(audio, ass, path, duration, bg, opts):
        selected.append(bg.path.name)
        assert not bg.random_start and bg.dim == 0.2

    monkeypatch.setattr("storyreel.pipeline.render", capture)
    story = Story(title="Test", hook="Start.", body="This is a sentence for the test. " * 20)
    for _ in range(2):
        selected.clear()
        make_videos(
            story,
            tmp_path / "out",
            tts=SilentTTS(wpm=400),
            background=Background(tmp_path, random_start=False, dim=0.2),
            render_options=RenderOptions(seed=7),
            part_seconds=20,
        )
        assert selected[:2] == ["a.mov", "b.MP4"]


def test_empty_background_folder(tmp_path):
    with pytest.raises(ValueError, match="No supported video files"):
        make_videos(Story(title="Test", hook="Start.", body="Story."), tmp_path, tts=SilentTTS(), background=Background(tmp_path))


def test_picture_as_background_renders_and_ends(tmp_path):
    find_ffmpeg()
    picture = tmp_path / "bg.jpg"
    run(["-f", "lavfi", "-i", "color=c=red:s=320x240", "-frames:v", "1", str(picture)])
    (video,) = make_videos(
        Story(title="Picture", body="One short sentence."),
        tmp_path / "out",
        tts=SilentTTS(wpm=400),
        background=Background(picture),
        render_options=RenderOptions(width=270, height=480, fps=15, preset="ultrafast"),
    )
    assert abs(media_duration(video.path) - video.duration) < 0.5
