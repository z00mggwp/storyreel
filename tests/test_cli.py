import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from storyreel.cli import entry, main
from storyreel.pipeline import Video
from storyreel.story import Story, load_story, parse_story


@pytest.mark.parametrize("value", ["big", "1080", "1080x", "1080x1920x2", "0x480", "-1x480"])
def test_cli_rejects_invalid_video_size(value, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["make", "unused-story.txt", f"--size={value}"])

    assert exc.value.code == 2
    assert "argument --size: expected WIDTHxHEIGHT" in capsys.readouterr().err


def test_cli_reports_missing_single_story(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["make", "missing.txt"]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "storyreel: no such story file: missing.txt\n"


@pytest.mark.parametrize(("flag", "message"), [("--music", "file not found"), ("--bg", "path not found")])
def test_make_reports_missing_media_path(tmp_path, monkeypatch, capsys, flag, message):
    story = tmp_path / "story.txt"
    story.write_text("Title\nOne sentence.", encoding="utf-8")
    missing = tmp_path / "missing.mp3"
    seen = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, args: seen.append(args))

    assert main(["make", str(story), flag, str(missing)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"storyreel: {flag} {message}: {missing}\n"
    assert seen == []


def test_demo_reports_missing_media_path(tmp_path, capsys):
    missing = tmp_path / "missing.mp3"
    assert main(["demo", "--music", str(missing)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"storyreel: --music file not found: {missing}\n"


def test_bg_accepts_a_file_or_folder(tmp_path, monkeypatch):
    folder = tmp_path / "clips"
    folder.mkdir()
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"")
    seen = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, args: seen.append(args.bg))

    assert main(["demo", "--bg", str(folder)]) == 0
    assert main(["demo", "--bg", str(clip)]) == 0
    assert seen == [str(folder), str(clip)]


@pytest.mark.parametrize("flag", ["--caption-color", "--highlight"])
@pytest.mark.parametrize("value", ["ABC", "1234567", "red", "##FFFFFF", "FFFFFG"])
def test_cli_rejects_invalid_caption_colors(flag, value, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["make", "unused-story.txt", flag, value])

    assert exc.value.code == 2
    assert f"argument {flag}: expected six hexadecimal digits" in capsys.readouterr().err


def test_cli_accepts_six_digit_caption_colors(tmp_path, monkeypatch):
    path = tmp_path / "story.txt"
    path.write_text("Sample title\n\nThis is a sample story.", encoding="utf-8")
    seen = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, args: seen.append((args.caption_color, args.highlight)))

    assert main(["make", str(path), "--caption-color", "#12aB34", "--highlight", "FEc876"]) == 0
    assert seen == [("#12aB34", "FEc876")]


@pytest.mark.parametrize(("language", "title"), [("de", "Der Karton im Treppenhaus"), ("es", "La caja de la escalera")])
def test_demo_selects_localized_story(language, title, monkeypatch):
    rendered = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, args: rendered.append(story))

    assert main(["demo", "--lang", language, "--tts", "silent"]) == 0
    (story,) = rendered
    assert story.title == title
    assert story.lang == language
    assert story.hook and story.body and story.hashtags


@pytest.mark.parametrize(("caption_args", "y"), [([], 298), (["--caption-y", "0.5"], 240)])
def test_cli_caption_y_positions_burned_in_captions(tmp_path, monkeypatch, caption_args, y):
    story = tmp_path / "story.txt"
    story.write_text("A small title\n\nSome spoken words.", encoding="utf-8")
    subtitle_scripts = []

    def capture(audio, ass, path, duration, background, options):
        subtitle_scripts.append(ass)

    monkeypatch.setattr("storyreel.pipeline.render", capture)

    assert main(["make", str(story), "--tts", "silent", "--size", "270x480", "--out", str(tmp_path / "out"), *caption_args]) == 0
    (ass,) = subtitle_scripts
    assert any(",Caption," in line and rf"\pos(135,{y})" in line for line in ass.splitlines())
    assert any(",Title," in line and r"\pos(135,202)" in line for line in ass.splitlines())
    assert Path(tmp_path / "out" / "a-small-title.srt").exists()


@pytest.mark.parametrize("value", ["-0.1", "1.1", "nan", "inf", "center"])
def test_cli_rejects_invalid_caption_y(value, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["make", "unused-story.txt", f"--caption-y={value}"])

    assert exc.value.code == 2
    assert "argument --caption-y: expected a fraction between 0 and 1" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("args", "flag", "message"),
    [
        (["--words-per-caption=0"], "--words-per-caption", "expected a whole number greater than 0"),
        (["--words-per-caption=-1"], "--words-per-caption", "expected a whole number greater than 0"),
        (["--part-seconds=0"], "--part-seconds", "expected a number greater than 0"),
        (["--part-seconds=-5"], "--part-seconds", "expected a number greater than 0"),
        (["--scene-seconds=0"], "--scene-seconds", "expected a number greater than 0"),
        (["--scene-seconds=-1"], "--scene-seconds", "expected a number greater than 0"),
        (["--music-volume=-1"], "--music-volume", "expected a number 0 or greater"),
    ],
)
def test_cli_rejects_invalid_numeric_options(args, flag, message, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["make", "unused-story.txt", *args])

    assert exc.value.code == 2
    assert f"argument {flag}: {message}" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["0", "-5"])
def test_check_rejects_non_positive_part_seconds(value, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["check", "unused-story.txt", f"--part-seconds={value}"])

    assert exc.value.code == 2
    assert "argument --part-seconds: expected a number greater than 0" in capsys.readouterr().err


def test_cli_allows_zero_music_volume(monkeypatch):
    seen = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, args: seen.append(args.music_volume))

    assert main(["demo", "--music-volume", "0"]) == 0
    assert seen == [0.0]


@pytest.mark.parametrize("subcommand", ["make", "auto", "demo"])
def test_render_commands_document_caption_y(subcommand, capsys):
    with pytest.raises(SystemExit) as exc:
        main([subcommand, "--help"])

    assert exc.value.code == 0
    assert "--caption-y" in capsys.readouterr().out


def test_check_estimates_parts_and_reports_broken_stories(tmp_path, capsys):
    (tmp_path / "long.txt").write_text("Long one\n" + "This sentence has exactly six words. " * 100, encoding="utf-8")
    (tmp_path / "empty.txt").write_text("Only a title", encoding="utf-8")

    assert main(["check", str(tmp_path)]) == 1
    out = capsys.readouterr()
    assert "600 words" in out.out and "parts of up to 58s" in out.out
    assert "empty.txt" in out.err
    assert not (tmp_path / "out").exists()


def test_check_json_reports_all_stories_in_order(tmp_path, capsys):
    short = tmp_path / "a.txt"
    long = tmp_path / "b.txt"
    long.write_text("Long\n" + "This sentence has exactly six words. " * 100, encoding="utf-8")
    short.write_text("Short\nOne small sentence.", encoding="utf-8")

    assert main(["check", str(tmp_path), "--json", "--part-seconds", "30"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    first, second = json.loads(captured.out)
    assert first == {"path": str(short), "words": 3, "seconds": pytest.approx(3 / 173 * 60), "parts": 1}
    assert second["path"] == str(long)
    assert second["words"] == 600
    assert second["parts"] > 1


def test_check_json_keeps_errors_on_stderr(tmp_path, capsys):
    broken = tmp_path / "broken.txt"
    broken.write_text("Only a title", encoding="utf-8")
    good = tmp_path / "good.txt"
    good.write_text("A story\nA short sentence.", encoding="utf-8")

    assert main(["check", str(broken), str(good), "--json"]) == 1
    captured = capsys.readouterr()
    assert [row["path"] for row in json.loads(captured.out)] == [str(good)]
    assert "broken.txt" in captured.err

    assert main(["check", str(broken), "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == []


def test_check_succeeds_for_a_good_story(tmp_path, capsys):
    story = tmp_path / "s.txt"
    story.write_text("Short\nOne small sentence.", encoding="utf-8")

    assert main(["check", str(story), "--part-seconds", "30"]) == 0
    assert "1 part of up to 30s" in capsys.readouterr().out


def test_failures_are_one_line_instead_of_a_traceback(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("STORYREEL_DEBUG", raising=False)
    story = tmp_path / "s.txt"
    story.write_text("Title\nOne sentence.", encoding="utf-8")

    assert entry(["make", str(story), "--tts", "openai", "--out", str(tmp_path / "out")]) == 1
    assert "storyreel: Set OPENAI_API_KEY" in capsys.readouterr().err


def test_output_survives_a_console_without_unicode(tmp_path):
    story = tmp_path / "s.txt"
    story.write_text("Title\nOne sentence.", encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    done = subprocess.run([sys.executable, "-m", "storyreel", "check", str(story)], env=env, capture_output=True)

    assert done.returncode == 0, done.stderr
    assert b"words" in done.stdout


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_story_files_saved_on_windows_are_read(tmp_path, encoding):
    story = tmp_path / "s.json"
    story.write_text('{"title": "Başlık", "story": "Bir cümle."}', encoding=encoding)

    assert load_story(story).title == "Başlık"


def test_hook_and_tags_under_a_plain_title_are_not_read_aloud():
    story = parse_story("My title\nHook: Wait for it.\nTags: a b\n\nThe story. Hook: stays here.")

    assert (story.title, story.hook, story.hashtags) == ("My title", "Wait for it.", ["a", "b"])
    assert story.body == "The story. Hook: stays here."


def test_make_applies_the_word_list(tmp_path, monkeypatch):
    story, words = tmp_path / "s.txt", tmp_path / "words.txt"
    story.write_text("AITA?\n\nAITA for leaving.", encoding="utf-8")
    words.write_text("AITA = am I wrong", encoding="utf-8")
    seen = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, args: seen.append(story))

    assert main(["make", str(story), "--replace", str(words)]) == 0
    assert (seen[0].title, seen[0].body) == ("am I wrong?", "am I wrong for leaving.")
    assert main(["make", str(story), "--replace", str(tmp_path / "none.txt")]) == 1


def test_no_arguments_shows_help(capsys):
    assert main([]) == 0
    assert "storyreel demo" in capsys.readouterr().out


@pytest.mark.parametrize(("args", "rate"), [(["--rate", "-5%"], "-5%"), (["--rate=15"], "+15%"), (["--rate", "+0%"], "+0%")])
def test_rate_forms(args, rate, monkeypatch):
    seen = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, a: seen.append(a.rate))

    assert main(["demo", *args]) == 0
    assert seen == [rate]


def test_rate_that_is_not_a_percentage_is_explained(capsys):
    with pytest.raises(SystemExit):
        main(["demo", "--rate", "fast"])
    assert "expected a percentage" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [("ansi.txt", "Başlık\n\nŞu kapı.".encode("cp1254"), "UTF-8"), ("bad.json", b'{"title": "a",}', "not valid JSON, line 1")],
)
def test_unreadable_story_names_the_file_and_the_fix(tmp_path, capsys, name, content, message):
    path = tmp_path / name
    path.write_bytes(content)

    assert main(["make", str(path)]) == 1
    error = capsys.readouterr().err
    assert name in error and message in error


def test_auto_keeps_every_story(tmp_path, monkeypatch):
    titles = iter(["First one", "Second one"])
    monkeypatch.setattr("storyreel.llm.write_story", lambda *a, **k: Story(title=next(titles), body="Body."))
    monkeypatch.setattr("storyreel.cli._render", lambda story, a: [Video(tmp_path / "v.mp4", 1, 1, 1.0)])

    for topic in ("a", "b"):
        assert main(["auto", topic, "--out", str(tmp_path)]) == 0

    assert sorted(p.name for p in tmp_path.glob("*.story.json")) == ["first-one.story.json", "second-one.story.json"]


@pytest.mark.parametrize(
    ("voice", "lang"), [("tr-TR-EmelNeural", "tr"), ("de-DE-KatjaNeural", "de"), ("de-DE-FlorianMultilingualNeural", "en"), ("onyx", "en")]
)
def test_the_voice_sets_the_language_when_lang_is_not_given(tmp_path, monkeypatch, voice, lang):
    story = tmp_path / "s.txt"
    story.write_text("Title\n\nBody.", encoding="utf-8")
    seen = []
    monkeypatch.setattr("storyreel.cli._render", lambda story, a: seen.append(story.lang))

    assert main(["make", str(story), "--voice", voice]) == 0
    assert seen == [lang]


@pytest.mark.parametrize(("extra", "hinted"), [([], True), (["--lang", "en"], False)])
def test_a_turkish_story_without_lang_gets_a_hint(tmp_path, capsys, extra, hinted):
    story = tmp_path / "s.txt"
    story.write_text("Kapı\n\nAğır kapı yavaşça açıldı.", encoding="utf-8")

    assert main(["make", str(story), "--tts", "silent", "--size", "90x160", "--out", str(tmp_path / "out"), *extra]) == 0
    assert ("--lang tr" in capsys.readouterr().err) is hinted


def test_upload_youtube_missing_extra(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("STORYREEL_DEBUG", raising=False)
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", None)

    assert entry(["upload-youtube", str(tmp_path / "clip.mp4")]) == 1
    assert 'pip install "storyreel[youtube] @ git+https://github.com/z00mggwp/storyreel"' in capsys.readouterr().err
