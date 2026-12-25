import json
import re
import unicodedata

import pytest

from storyreel.captions import CAPTION_PRESETS, CaptionStyle, build_ass, build_srt, chunk_words, upper
from storyreel.llm import parse_json_reply
from storyreel.pipeline import slugify
from storyreel.platforms import post_text, text_for
from storyreel.story import Story, apply_replacements, load_replacements, parse_story, sentences, split_parts
from storyreel.timing import Word, align, estimate


def W(text, s, e):
    return Word(text, s, e)


# ---------------------------------------------------------------- story


def test_parse_plain_text_first_line_is_title():
    s = parse_story("My title\n\nFirst sentence. Second one.")
    assert s.title == "My title"
    assert s.body == "First sentence. Second one."


def test_parse_headers_and_markdown():
    s = parse_story("Başlık: Gece\nKanca: Kapı çaldı.\nEtiketler: #korku, gece\n\nHikaye burada.", lang="tr")
    assert (s.title, s.hook, s.hashtags, s.body) == ("Gece", "Kapı çaldı.", ["korku", "gece"], "Hikaye burada.")
    assert parse_story("# Hello\nBody.").title == "Hello"


def test_parse_json():
    s = parse_story(json.dumps({"title": "T", "hook": "H", "story": "B.", "hashtags": ["#a", "a", "b"]}))
    assert (s.title, s.hook, s.body, s.hashtags) == ("T", "H", "B.", ["a", "b"])


def test_parse_empty_raises():
    with pytest.raises(ValueError):
        parse_story("Only a title")


def test_sentences_split_on_punctuation_and_quotes():
    assert sentences('He said "stop." Then? Yes! Done…  ok') == ['He said "stop."', "Then?", "Yes!", "Done…", "ok"]


def test_split_parts_keeps_short_story_whole():
    assert split_parts("One. Two. Three.", 60) == ["One. Two. Three."]


def test_split_parts_balances_and_respects_sentences():
    body = " ".join(f"Sentence number {i} has exactly seven words." for i in range(60))  # 420 words
    parts = split_parts(body, 60, wpm=160)  # budget: (60 - 6) s at 160 wpm = 144 words
    assert len(parts) == 3
    assert all(p.endswith(".") for p in parts)
    sizes = [len(p.split()) for p in parts]
    assert max(sizes) <= 144
    assert max(sizes) - min(sizes) <= 14
    assert " ".join(parts) == body


# ---------------------------------------------------------------- timing


def test_align_restores_punctuation_and_case():
    spoken = [W("hello", 0, 0.3), W("world", 0.3, 0.6), W("its", 0.8, 1.0), W("me", 1.0, 1.2)]
    out = align("Hello, world! It's me.", spoken)
    assert [w.text for w in out] == ["Hello,", "world!", "It's", "me."]
    assert out[2].start == 0.8


def test_align_merges_split_tokens_and_skips_unspoken():
    spoken = [W("it", 0, 0.2), W("costs", 0.2, 0.5), W("3", 0.5, 0.7), W("5", 0.7, 0.9), W("dollars", 0.9, 1.3)]
    out = align("It costs 3.5 — dollars", spoken)
    assert [(w.text, w.end) for w in out] == [("It", 0.2), ("costs", 0.5), ("3.5", 0.9), ("dollars", 1.3)]


def test_align_unknown_words_keep_tts_text():
    out = align("Hello there", [W("hello", 0, 1), W("um", 1, 1.2), W("there", 1.2, 1.5)])
    assert [w.text for w in out] == ["Hello", "um", "there"]


def test_estimate_is_monotonic_with_pauses():
    ws = estimate("Hi. This is a longer sentence, with a comma.")
    assert all(a.end <= b.start for a, b in zip(ws, ws[1:], strict=False))
    assert ws[1].start - ws[0].end >= 0.3  # pause after "Hi."


# ---------------------------------------------------------------- captions


def test_chunk_words_breaks_on_size_punctuation_and_pause():
    ws = estimate("one two three four. five six")
    ws[-1].start += 2  # long pause before "six"
    chunks = [" ".join(w.text for w in c.words) for c in chunk_words(ws, max_words=3, max_chars=30)]
    assert chunks == ["one two three", "four.", "five", "six"]


def test_turkish_uppercase():
    assert upper("istanbul ılık", "tr") == "İSTANBUL ILIK"
    assert upper("istanbul", "en") == "ISTANBUL"


def test_build_ass_highlights_each_word_and_draws_title_and_bar():
    ws = [W("hello", 1.0, 1.4), W("big", 1.4, 1.7), W("world.", 1.7, 2.2)]
    ass = build_ass(ws, duration=3.0, title="My {title}", title_until=1.0, style=CaptionStyle(highlight="FF0000", max_chars=20))
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    lines = [ln for ln in ass.splitlines() if ln.startswith("Dialogue: 1")]
    assert len(lines) == 3
    assert "{\\c&H000000FF&}" not in ass  # colour format check below
    assert "{\\c&H000000FF}HELLO{\\c&H00FFFFFF} BIG WORLD." in lines[0]
    assert "HELLO {\\c&H000000FF}BIG{\\c&H00FFFFFF} WORLD." in lines[1]
    assert lines[0].startswith("Dialogue: 1,0:00:01.00,0:00:01.40")
    assert "My (title)" in ass  # braces escaped
    assert "Dialogue: 2,0:00:00.00,0:00:01.00,Title" in ass
    assert "\\clip(0,1908,0,1920)\\t(0,3000,\\clip(0,1908,1080,1920))" in ass


def test_hype_highlights_and_pops_each_word_separately():
    words = [W("one", 0, 0.4), W("two", 0.4, 0.8)]
    style = CAPTION_PRESETS["hype"]
    ass = build_ass(words, duration=1, style=style)
    assert "Style: Caption,Arial,120," in ass
    first, second = [line for line in ass.splitlines() if line.startswith("Dialogue: 1,")]
    assert r"{\c&H0000E4FF}ONE" in first and "TWO" not in first
    assert r"{\c&H0000E4FF}TWO" in second and "ONE" not in second
    for line in (first, second):
        assert r"\fscx70\fscy70\t(0,90,\fscx100\fscy100)" in line
    assert build_srt(words, style=style).count("-->") == 2
    assert build_srt(words).count("-->") == 1
    assert build_ass(words, duration=1, style=CAPTION_PRESETS["default"]) == build_ass(words, duration=1)


def test_top_text_spans_the_video_and_escapes_ass_markup():
    style = CaptionStyle(top_text="Wait {here}\r\nfor \\N 😳", font="Verdana")
    ass = build_ass([], width=540, height=960, duration=3.25, style=style)
    assert "Style: TopText,Verdana,26," in ass
    assert ",8,30,30,60,1\n" in ass
    assert [line for line in ass.splitlines() if ",TopText," in line] == [
        "Dialogue: 3,0:00:00.00,0:00:03.25,TopText,,0,0,0,,Wait (here) for /N 😳"
    ]


def test_top_text_is_optional():
    assert "TopText" not in build_ass([], duration=1)
    assert "TopText" not in build_ass([], duration=1, style=CaptionStyle(top_text="  "))
    assert "TopText" not in build_ass([], duration=0, style=CaptionStyle(top_text="Wait"))


def test_build_ass_scales_to_size_and_options():
    ass = build_ass([W("a", 0, 1)], width=540, height=960, duration=1, style=CaptionStyle(uppercase=False, progress_bar=False))
    assert "Style: Caption,Arial,48," in ass
    assert "Bar,,0" not in ass
    assert "}a" in ass


# ---------------------------------------------------------------- platforms / misc


def test_post_text_per_platform():
    p = post_text("A very good story", ["#Wholesome", "storytime"], "en", 1, 2, "all")
    assert p["tiktok_caption"].startswith("A very good story (Part 1)\nFollow for part 2")
    assert "#Wholesome #storytime #story #fyp" in p["tiktok_caption"]
    assert p["shorts_title"] == "A very good story (Part 1) #shorts"
    assert "reels_caption" in p
    only = post_text("T", [], "tr", 2, 2, "tiktok")
    assert set(only) == {"tiktok_caption", "hashtags"}
    assert "takip" not in only["tiktok_caption"]  # last part has no "follow for next"


def test_localized_multipart_posts_and_outros():
    cases = [
        ("it-IT", "Parte", "Seguimi per la parte 2", "La parte 2 è sul mio profilo.", "#storie"),
        ("ar-EG", "الجزء", "تابعني لمشاهدة الجزء 2", "الجزء 2 على صفحتي الشخصية.", "#قصص"),
        ("ru-RU", "Часть", "Подпишись, чтобы увидеть часть 2", "Часть 2 у меня в профиле.", "#истории"),
    ]
    for lang, label, follow, outro, tag in cases:
        first = post_text("T", [], lang, 1, 2, "all")
        assert first["shorts_title"] == f"T ({label} 1) #shorts"
        assert first["tiktok_caption"].startswith(f"T ({label} 1)\n{follow} 👀")
        assert tag in first["hashtags"].split()
        assert text_for(lang)["outro"].format(next=2) == outro
        last = post_text("T", [], lang, 2, 2, "reels")
        assert last["reels_caption"].startswith(f"T ({label} 2)\n\n#")


def test_shorts_title_is_limited():
    assert len(post_text("x" * 300, [], "en", 1, 1, "shorts")["shorts_title"]) <= 100


def test_slugify():
    assert slugify("Komşum her sabah İstanbul'da!") == "komsum-her-sabah-istanbul-da"
    assert slugify("!!!") == "story"


def test_parse_json_reply_tolerates_fences():
    assert parse_json_reply('Sure!\n```json\n{"title": "x"}\n```') == {"title": "x"}


def test_pasted_post_marks_and_links_are_not_read():
    story = parse_story(
        "# AITA?\n\n> My sister sent https://example.com/a?x=1. See [this post](https://example.com/p) "
        "(www.example.com) &amp; **tell me**.\n\nSay *never* again, 2*3 = 6, snake__case stays."
    )
    assert story.title == "AITA?"
    assert story.body == "My sister sent. See this post & tell me.\n\nSay *never* again, 2*3 = 6, snake__case stays."


def test_story_that_is_only_a_link_is_empty():
    with pytest.raises(ValueError, match="empty"):
        parse_story("Title\n\nhttps://example.com/only")


def test_replacements_swap_whole_words_once(tmp_path):
    words = tmp_path / "words.txt"
    words.write_text("# comment\n\nAITA = am I the jerk\njerk = fool\nkill = unalive\n", encoding="utf-8")
    story = apply_replacements(Story(title="aita?", hook="Jerk.", body="I could kill. Good skills."), load_replacements(words))
    assert (story.title, story.hook, story.body) == ("am I the jerk?", "fool.", "I could unalive. Good skills.")


def test_replacement_line_without_equals_is_reported(tmp_path):
    words = tmp_path / "words.txt"
    words.write_text("AITA\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        load_replacements(words)


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("Çığlık: İz!", "ciglik-iz"),
        ("Сосед оставлял записки", "сосед-оставлял-записки"),
        ("الجار الغريب", "الجار-الغريب"),
        ("पड़ोसी का नोट", "पड़ोसी-का-नोट"),
        ("???", "story"),
    ],
)
def test_file_names_keep_non_latin_titles(title, slug):
    assert slugify(title) == unicodedata.normalize("NFC", slug)


def test_a_very_long_word_is_shrunk_to_fit():
    words = [Word("Donaudampfschifffahrtsgesellschaft", 0, 1), Word("short.", 2, 3)]
    events = [line for line in build_ass(words, duration=3).splitlines() if line.startswith("Dialogue: 1,")]
    assert "\\fs45}" in events[0]
    assert not re.search(r"\\\\fs\d", events[1])
