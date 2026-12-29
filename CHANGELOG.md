# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `storyreel check --json` prints one array of estimates for valid stories. Errors still go to stderr and set a nonzero exit status.
- `--replace words.txt` swaps words or phrases before voicing and captioning (abbreviations, words a platform punishes).
- Pasted posts are cleaned up: links are not read aloud, and bold, quote and heading marks and HTML entities are removed.
- Split screen: `--bg-bottom` puts a gameplay or satisfying clip (file or folder) in the lower half, with the captions on the seam.

### Fixed

- `upload-youtube` asks you to sign in again when the saved sign-in has expired, and reports a missing video before opening the browser.
- `auto` and `write` accept replies with line breaks inside the story, remove Markdown from them, and explain broken replies and unreachable servers.
- `upload-youtube` now shows how to install the YouTube extra when the Google API client is missing.
- Stories with Russian, Arabic, Hindi and other non-Latin titles get their own file names instead of all being `story.mp4`.
- A picture given to `--bg` or `--bg-bottom` made the render run without ever finishing; it is now held for the whole video.
- `--rate -5%` works with a space, `--rate 15` means `+15%`, and other values are explained before rendering.
- A very long word is shrunk to fit instead of running off both sides of the screen.
- `--voice tr-TR-...` (or another single-language voice) sets the story language when `--lang` is not given, so captions, “Part 2” lines and hashtags match the voice. A Turkish story without `--lang` gets a hint.
- A story file that is not UTF-8 or not valid JSON is reported with its name and what to do.
- `storyreel auto` keeps each written story as `<name>.story.json` instead of overwriting `story.json`.
- Reject zero or negative values for `--words-per-caption`, `--part-seconds` and `--scene-seconds`, and negative `--music-volume`.
- `storyreel make` and `storyreel demo` report a missing `--music` or `--bg` path before starting the render.
- `Hook:` and `Tags:` lines under a plain title line are no longer read aloud as part of the story.
- Story files saved by Windows editors (byte order mark, or UTF-16) are read correctly.
- Printing no longer crashes on Windows consoles and redirected output that cannot show `✓`.
- A failure (no internet, missing API key, ffmpeg error) is reported in one line; `STORYREEL_DEBUG=1` shows the traceback.
- Report invalid `--size` values during argument parsing and show the expected video dimensions format.
- `storyreel make` reports the path and exits with status 1 when its only story file is missing.
- Validate `--caption-color` and `--highlight` as six hexadecimal digits with an optional leading `#`.

### Added

- `storyreel check` estimates the length and number of parts of stories without voicing or rendering them.
- `storyreel voices --json` prints voice names, genders and locales as a JSON array.
- Add original German and Spanish sample stories for `storyreel demo`.
- `storyreel make` takes several story files or a folder; a broken story is reported and the rest still render.
- Add a [guide to background footage, music and portrait gameplay capture](docs/backgrounds.md).
- Localize multipart narration, post captions and default hashtags for Italian, Arabic and Russian.
- Emphasize `*marked*` words in video captions without reading the markers aloud.
- Add `--tts elevenlabs` for narration with word timings derived from character alignment.
- Add `--style hype` for larger, individually highlighted words that pop from 70% to full size.
- Show a short line at the top of each video throughout playback with `--top-text`.
- Pass a folder to `--bg` to pick a random clip per part. Use `--seed` for repeatable choices.
- Position burned-in captions vertically with `--caption-y` (default stays at 62% of the video height).
- Export timed SRT subtitles alongside each video, including every part of a split story.
- Animated story mode (`--images`): one picture per scene from a folder, pollinations.ai (free) or
  OpenAI, animated with zoom / pan camera moves and cross-fades timed to the narration.
- Preview an Edge voice with `storyreel voices --preview VOICE "text"` before rendering a video.

## [0.1.0] - 2026-12-21

### Added

- `storyreel make | auto | write | demo | voices | upload-youtube` command line.
- Free Edge neural voices with exact word timings; OpenAI-compatible TTS; silent mode.
- Word-by-word highlighted captions, pop-in animation, title card and progress bar (ASS subtitles).
- Automatic splitting into parts at sentence boundaries, re-planned with the measured speaking speed.
- Background video cropped to 9:16 from a random start point, or a generated animated gradient.
- Background music ducked under the narrator.
- Post text (titles, captions, hashtags) for TikTok, Instagram Reels and YouTube Shorts.
- Optional story writing with Anthropic or any OpenAI-compatible API (incl. Ollama).
- Optional YouTube upload through the official Data API (private by default).
- Localised part texts for English, Turkish, German, Spanish, French and Portuguese.

[Unreleased]: https://github.com/z00mggwp/storyreel/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/z00mggwp/storyreel/releases/tag/v0.1.0
