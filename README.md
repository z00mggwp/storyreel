# storyreel

[![CI](https://github.com/z00mggwp/storyreel/actions/workflows/ci.yml/badge.svg)](https://github.com/z00mggwp/storyreel/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

**Turn a story into ready-to-post vertical videos for TikTok, Instagram Reels and YouTube Shorts — with one command.**

Natural AI voice, word-by-word highlighted captions, a title card, a progress bar, your background
video, background music that ducks under the voice, automatic *Part 1 / Part 2* splitting, and a
caption + hashtags file for every platform. Free voices, no API key, no video editor.

<p align="center">
  <img src="docs/demo.webp" width="270" alt="A vertical video made by storyreel: a title card, then captions that highlight each word, and a progress bar">
  <br>
  <sub>The first 9 seconds of <code>storyreel demo</code>, shown without sound. No video file, editor or API key was used.</sub>
</p>

Title card, captions, then the progress bar running to the end:

![storyreel output: title card, word-by-word captions, progress bar](docs/preview.jpg)

You need Python 3.10 or newer and git. If `pip` says `externally-managed-environment` (Ubuntu, Debian,
Homebrew), use `pipx install git+https://github.com/z00mggwp/storyreel`. If Windows does not find
`storyreel`, run `py -m storyreel` instead.

```bash
pip install git+https://github.com/z00mggwp/storyreel
storyreel demo                      # renders a sample story into ./out — nothing else needed
storyreel make my-story.txt --bg minecraft-parkour.mp4 --music lofi.mp3
storyreel make my-story.txt --bg subway.mp4 --bg-bottom parkour.mp4   # split screen
storyreel auto "a babysitter finds a door that wasn't there yesterday" --lang en   # LLM writes it
```

## Features

- 🎙️ **Free, natural voices** in 70+ languages (Microsoft Edge neural voices, no key needed), or OpenAI and ElevenLabs TTS
- 💬 **Viral-style captions**: big bold words, the spoken word highlighted, pop-in animation,
  exact word timing from the voice engine — no Whisper, no GPU
- 🪪 **Title card** while the title is read, **progress bar** that keeps people watching
- ✂️ **Automatic parts**: long stories are split at sentence boundaries into *Part 1, 2, 3…* that fit
  the platform, each ending with "Part 2 is on my profile"
- 🎨 **Animated story mode**: one picture per scene — your own, or AI-generated (free option) —
  brought to life with slow zoom and pan camera moves and cross-fades, timed to the narration
- 🎮 **Any background**: your gameplay / satisfying / nature clip is cropped to 9:16 and starts at a
  random point each time, so no two videos look the same. No clip? An animated gradient is generated
- 🪓 **Split screen**: a gameplay or satisfying clip in the lower half with `--bg-bottom`, captions on the seam
- 🎵 **Music ducking**: background music gets quieter whenever the narrator speaks
- 📝 **Post text**: title, caption and hashtags for TikTok, Reels and Shorts saved next to every video
- 🤖 **Optional LLM writer**: OpenAI, or any OpenAI-compatible server (Ollama, Groq, OpenRouter…)
- ⬆️ **Optional YouTube upload** through the official API (private by default)
- 🌍 **Multilingual**: English, Turkish (correct `İ/ı` capitalisation), German, Spanish, French, Portuguese…
- 📦 ffmpeg is bundled through `imageio-ffmpeg` — `pip install` is the whole setup

## Story file

Plain text — the first line is the title:

```text
My neighbor kept leaving notes on my door. Then I read the last one.

For three weeks, someone left a yellow sticky note on my door every single morning.
The first one just said: your plant needs water...
```

Optional headers: `Title:`, `Hook:` (spoken right after the title), `Tags:`. JSON works too:
`{"title": "...", "hook": "...", "story": "...", "hashtags": ["..."]}`.

You can paste a post as it is: links are not read aloud (a `[label](link)` keeps its label), and bold,
quote and heading marks and HTML entities such as `&amp;` are cleaned up.

To change how words are said, give `--replace words.txt`:

```text
# word = replacement, whole words, any letter case
AITA = am I the jerk
TIFU = today I messed up
```

Wrap a single word in asterisks in the hook or body (`I would *never* do that.`) to show it in red
and 15% larger in the video captions. Speech, title cards and SRT subtitles omit the markers.

## Commands

```bash
storyreel make STORY.txt [options]     # story file -> videos
storyreel make stories/ [options]      # every .txt / .md / .json in a folder
storyreel check stories/               # estimated length and part count, no rendering
storyreel check stories/ --json        # one array of {path, words, seconds, parts}; errors go to stderr
storyreel auto "TOPIC" [options]       # LLM writes an original story -> videos
storyreel write "TOPIC" -o story.json  # only write the story, to edit it first
storyreel demo [--lang tr|de|es]       # built-in sample story (English by default)
storyreel voices --lang en             # list voices
storyreel voices --lang en --json      # list voices as JSON
storyreel voices --preview en-US-AvaMultilingualNeural "Once upon a time..."  # replaces preview.mp3 on success
storyreel upload-youtube out/video.mp4 # upload (private) with title/description from the .json
```

| Option | Default | |
| --- | --- | --- |
| `--lang` | `en` | story language (`tr`, `de`, `es`, `fr`, `pt`, …) — picks a native voice |
| `--voice` | per language | e.g. `en-US-AvaMultilingualNeural`, `tr-TR-EmelNeural` |
| `--rate` | `+8%` | speaking speed; storytime videos usually sound best at `+5%`…`+15%` |
| `--bg` | gradient | video file, a still picture, or a folder of clips (MP4, M4V, MOV, MKV, WebM, AVI). Use `--bg clips/ --seed 42` to repeat the random choices for each part. |
| `--bg-bottom` | off | split screen: a video or folder for the lower half (gameplay, satisfying clips). `--bg` or `--images` fills the top half and the captions sit on the seam |
| `--replace` | – | word list, one `word = replacement` per line, for both speech and captions: spell out `AITA`, or swap words a platform punishes |
| `--images` | – | animated scenes: a folder, `pollinations` (free) or `openai` |
| `--visual-style`, `--scene-seconds` | cinematic illustration, `5` | look of generated pictures, time per picture |
| `--music`, `--music-volume` | – , `0.16` | background music, ducked under the voice |
| `--platform` | `all` | `tiktok`, `reels`, `shorts` or `all` (58 s parts that fit everywhere) |
| `--part-seconds` | per platform | max length of one part |
| `--highlight`, `--caption-color`, `--font` | `FFE400`, `FFFFFF`, `Arial` | caption look |
| `--caption-y` | `0.62` | vertical centre of burned-in captions, as a fraction of the video height from the top (0 to 1; `0.5` is the middle) |
| `--top-text` | off | Show a short line above the story for the whole of each part, e.g. `--top-text "Wait for the end 😳"`. It stays out of the narration and SRT subtitles. |
| `--style` | `default` | Use `--style hype` for one highlighted word at a time, larger type (120 at 1920 px tall) and a stronger pop. |
| `--words-per-caption` | `3` (hype uses `1`) | Override the preset’s word count for both burned-in captions and SRT cues. |
| `--no-upper`, `--no-progress-bar` | | |
| `--size` | `1080x1920` | |
| `--tts` | `edge` | `edge` (free), `elevenlabs` (requires `--voice` and `ELEVENLABS_API_KEY`), `openai` (needs `OPENAI_API_KEY`), `silent` (captions only) |

Each video includes a UTF-8 `.srt` file with the same base name (for example, `title-part1.srt`).
Upload it separately for selectable subtitles. It includes the spoken title and one cue per caption chunk,
with the original casing and punctuation.

Output per part: `title-part1.mp4` (H.264/AAC, 1080×1920, 30 fps, fast-start) and `title-part1.json`:

```json
{
  "part": 1, "parts": 2, "duration": 42.1,
  "post": {
    "tiktok_caption": "My neighbor kept leaving notes... (Part 1)\nFollow for part 2 👀\n\n#storytime #wholesome ...",
    "shorts_title": "My neighbor kept leaving notes on my door. Then I read the last one. (Part 1) #shorts",
    "reels_caption": "...", "shorts_caption": "...", "hashtags": "#storytime #wholesome ..."
  }
}
```

### ElevenLabs narration

Set `ELEVENLABS_API_KEY` in your environment and replace `VOICE_ID` with an ElevenLabs voice ID:

```bash
storyreel make story.txt --tts elevenlabs --voice VOICE_ID
```

This sends the narration to ElevenLabs and can use paid credits. Captions use the original character
timings returned with the audio. Use `--tts silent` for offline previews.

## Animated stories

Instead of a background clip, show the story: the narration is cut into scenes of about
`--scene-seconds` (at sentence ends), every scene gets a picture, and each picture is animated with a
different slow camera move (zoom in, zoom out, pan) and cross-faded into the next.

```bash
# your own pictures, used in name order
storyreel make story.txt --images ./pictures/

# AI pictures, free (pollinations.ai; ~1 image per 45 s without a key, set POLLINATIONS_API_KEY for no waiting)
storyreel make story.txt --images pollinations --visual-style "pixar style 3d animation, warm lighting"

# AI pictures with OpenAI (OPENAI_API_KEY)
storyreel auto "a robot who is afraid of the dark" --images openai --visual-style "studio ghibli inspired watercolor"
```

`--visual-style` is added to every picture prompt so the scenes look like one film. The scene text is
sent to the image service you choose. In Python: `make_videos(..., images=FolderImages("pics"))`.

## Let an LLM write the story

```bash
export OPENAI_API_KEY=...
storyreel auto "my roommate has been paying my rent without telling me" --words 250

# free & local with Ollama
export OPENAI_BASE_URL=http://localhost:11434/v1 STORYREEL_MODEL=llama3.1
storyreel auto "a lighthouse keeper receives a letter from 1952" --lang en
```

The prompt asks for an original, fictional story with a strong first-sentence hook and a twist.
Read it before posting — you are the author.

## Python API

```python
from pathlib import Path
from storyreel import Story, make_videos, EdgeTTS, Background, RenderOptions, CaptionStyle

story = Story(title="I found my own name in a 1970s yearbook", body="It was my grandma's attic...", lang="en")
videos = make_videos(
    story,
    "out",
    platform="tiktok",
    tts=EdgeTTS(voice="en-US-AndrewMultilingualNeural", rate="+10%"),
    background=Background(Path("gameplay.mp4")),
    render_options=RenderOptions(music=Path("music.mp3")),
    style=CaptionStyle(highlight="00E5FF", max_words=2),
)
for v in videos:
    print(v.path, v.duration, v.post["tiktok_caption"])
```

## YouTube upload (optional)

```bash
pip install "storyreel[youtube] @ git+https://github.com/z00mggwp/storyreel"
storyreel upload-youtube out/my-story-part1.mp4 --privacy private
```

Create an OAuth client (type *Desktop app*) in Google Cloud Console with the YouTube Data API v3
enabled and save it as `client_secret.json`. The first run opens a browser to sign in. Videos are
uploaded as **private** and marked as containing synthetic media; review them in YouTube Studio
and publish. TikTok and Instagram only allow API posting for approved apps, so for those upload
the `.mp4` and paste the caption from the `.json`.

## Doing it right

- **Use your own stories, or an LLM-written original.** Reposting other people's posts (e.g. Reddit)
  or copyrighted text is not OK and gets accounts struck.
- **Use backgrounds and music you have the rights to** — your own gameplay recordings, royalty-free
  libraries (Pexels, Pixabay), or the music library inside each app.
  See [Background video and music](docs/backgrounds.md) for licensing notes and a portrait recording guide.
- **Label AI content** where the platform asks you to (TikTok, YouTube and Instagram all have a toggle).
- Platforms reduce reach for mass-produced, repetitive uploads. A few good stories beat a hundred
  generic ones — the tool makes the editing fast, the story still has to be good.

## How it works

1. The story is split into parts by sentence, using the measured speaking speed of the voice.
2. The voice engine returns audio **and** the time of every word; words are re-aligned to your text
   to keep punctuation.
3. Captions, title card and progress bar are written as an ASS subtitle file.
4. One ffmpeg pass crops the background to 9:16, burns the subtitles, mixes and ducks the audio.

## Contributing

New caption styles, languages, voice engines and platform presets are very welcome — see
[CONTRIBUTING.md](CONTRIBUTING.md) and the [good first issues](https://github.com/z00mggwp/storyreel/labels/good%20first%20issue).

## Thanks

- [@AAD0098](https://github.com/AAD0098): SRT export, caption highlighting and presets, voice preview, top text, ElevenLabs narration, localization and docs
- [@ShahadatTest](https://github.com/ShahadatTest): input validation, clearer errors, JSON output for `voices`, German and Spanish demo stories
- [@osamaPY](https://github.com/osamaPY): missing `--music` and `--bg` files are reported before rendering, and invalid numbers are rejected
- [@GodBoii](https://github.com/GodBoii): caption position option
- [@Ayushsingh0002](https://github.com/Ayushsingh0002): seeded background clip selection, install hint for YouTube upload
- [@MakaBaka67](https://github.com/MakaBaka67): JSON output for `check`

## License

MIT. The sample stories in `storyreel/samples.py` were written for this project and are free to use.
