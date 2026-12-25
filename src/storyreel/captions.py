"""Word-by-word "karaoke" captions, title card and progress bar as an ASS subtitle file."""

from __future__ import annotations

from dataclasses import dataclass, field

from .timing import Word

#: width of an average bold capital, as a share of the font size (on the generous side)
_CHAR_WIDTH = 0.62


@dataclass
class CaptionStyle:
    font: str = "Arial"
    size: int = 96
    color: str = "FFFFFF"  # RRGGBB
    highlight: str = "FFE400"  # RRGGBB, the word being spoken
    outline: int = 7
    shadow: int = 3
    uppercase: bool = True
    max_words: int = 3
    max_chars: int = 15
    #: vertical position of the caption centre, as a fraction of the height
    y: float = 0.62
    pop: bool = True
    title_size: int = 62
    progress_bar: bool = True
    progress_color: str = "FFE400"
    top_text: str = ""
    pop_start: int = 82  # percentage of the final caption size


CAPTION_PRESETS = {
    "default": CaptionStyle(),
    "hype": CaptionStyle(size=120, max_words=1, pop_start=70),
}


@dataclass
class Chunk:
    words: list[Word] = field(default_factory=list)

    @property
    def start(self) -> float:
        return self.words[0].start

    @property
    def end(self) -> float:
        return self.words[-1].end


def chunk_words(words: list[Word], max_words: int = 3, max_chars: int = 18, max_gap: float = 0.6) -> list[Chunk]:
    """Groups words into short caption chunks; a sentence end or a pause always starts a new chunk."""
    chunks: list[Chunk] = []
    cur = Chunk()
    for w in words:
        if cur.words:
            chars = sum(len(x.text) + 1 for x in cur.words) + len(w.text)
            prev = cur.words[-1]
            if (
                len(cur.words) >= max_words
                or chars > max_chars
                or prev.text[-1:] in ".!?…"
                or (prev.text[-1:] in ",;:" and len(cur.words) >= 2)
                or w.start - prev.end > max_gap
            ):
                chunks.append(cur)
                cur = Chunk()
        cur.words.append(w)
    if cur.words:
        chunks.append(cur)
    return chunks


def upper(text: str, lang: str = "en") -> str:
    if lang.startswith(("tr", "az")):
        text = text.replace("i", "İ").replace("ı", "I")
    return text.upper()


def _ass_color(rgb: str, alpha: str = "00") -> str:
    rgb = rgb.lstrip("#")
    return f"&H{alpha}{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _srt_time(ms: int) -> str:
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def build_srt(words: list[Word], *, title_words: list[Word] | None = None, style: CaptionStyle | None = None) -> str:
    """Keep the spoken title separate so it cannot shift the body caption breaks."""
    st = style or CaptionStyle()
    chunks = chunk_words(title_words or [], st.max_words, st.max_chars)
    chunks.extend(chunk_words(words, st.max_words, st.max_chars))
    cues = []
    for index, chunk in enumerate(chunks, 1):
        start = max(0, round(chunk.start * 1000))
        end = max(start + 1, round(chunk.end * 1000))
        text = " ".join(word.text for word in chunk.words)
        cues.append(f"{index}\n{_srt_time(start)} --> {_srt_time(end)}\n{text}\n")
    return "\n".join(cues)


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def build_ass(
    words: list[Word],
    *,
    width: int = 1080,
    height: int = 1920,
    duration: float,
    style: CaptionStyle | None = None,
    title: str = "",
    title_until: float = 0.0,
    lang: str = "en",
) -> str:
    """Builds the subtitle file.

    ``words`` are the spoken words to caption (the title's own words should be left out: the
    title card is shown instead until ``title_until`` seconds).
    """
    st = style or CaptionStyle()
    scale = height / 1920
    size = round(st.size * scale)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{st.font},{size},{_ass_color(st.color)},{_ass_color(st.highlight)},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{round(st.outline * scale)},{round(st.shadow * scale)},5,{round(60 * scale)},{round(60 * scale)},0,1
Style: Title,{st.font},{round(st.title_size * scale)},&H00141414,&H00141414,&H00FFFFFF,&H00FFFFFF,-1,0,0,0,100,100,0,0,3,{round(28 * scale)},0,5,{round(90 * scale)},{round(90 * scale)},0,1
Style: Bar,{st.font},10,{_ass_color(st.progress_color)},{_ass_color(st.progress_color)},&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
"""
    top_text = " ".join(st.top_text.splitlines()).strip()
    if top_text and duration > 0:
        margin = round(60 * scale)
        header += (
            f"Style: TopText,{st.font},{round(52 * scale)},{_ass_color(st.color)},{_ass_color(st.color)},"
            f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{round(5 * scale)},0,8,{margin},{margin},{round(120 * scale)},1\n"
        )
    header += """
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    cx, cy = width // 2, round(height * st.y)
    hl = _ass_color(st.highlight)
    base = _ass_color(st.color)
    red = _ass_color("FF3333")

    if top_text and duration > 0:
        events.append(f"Dialogue: 3,{_ts(0)},{_ts(duration)},TopText,,0,0,0,,{_esc(top_text)}")

    if title and title_until > 0:
        t = _esc(title)
        events.append(
            f"Dialogue: 2,{_ts(0)},{_ts(title_until)},Title,,0,0,0,,"
            f"{{\\an5\\pos({cx},{round(height * 0.42)})\\fad(0,150)\\fscx90\\fscy90\\t(0,120,\\fscx100\\fscy100)}}{t}"
        )

    pop = f"\\fscx{st.pop_start}\\fscy{st.pop_start}\\t(0,90,\\fscx100\\fscy100)"
    chunks = chunk_words(words, st.max_words, st.max_chars)
    for i, ch in enumerate(chunks):
        nxt = chunks[i + 1].start if i + 1 < len(chunks) else duration
        # keep the caption on screen through short pauses so the screen never flashes empty
        chunk_end = nxt if nxt - ch.end < 1.5 else ch.end + 0.3
        texts = [_esc(upper(w.text, lang) if st.uppercase else w.text) for w in ch.words]
        # Lines only wrap at spaces, so a single very long word has to be made smaller to stay on screen.
        longest = max(len(t) * (1.15 if w.emphasized else 1.0) for t, w in zip(texts, ch.words, strict=True))
        fitted = min(size, int((width - 2 * round(60 * scale)) / (longest * _CHAR_WIDTH)))
        resize = f"\\fs{fitted}" if fitted < size else ""
        for j, w in enumerate(ch.words):
            start = w.start if j else ch.start
            end = ch.words[j + 1].start if j + 1 < len(ch.words) else chunk_end
            if end <= start:
                continue
            parts = []
            for k, t in enumerate(texts):
                if ch.words[k].emphasized:
                    t = f"{{\\c{red}\\fs{round(fitted * 1.15)}}}{t}{{\\c{base}\\fs{fitted}}}"
                elif k == j:
                    t = f"{{\\c{hl}}}{t}{{\\c{base}}}"
                parts.append(t)
            anim = pop if st.pop and j == 0 else ""
            events.append(f"Dialogue: 1,{_ts(start)},{_ts(end)},Caption,,0,0,0,,{{\\an5\\pos({cx},{cy}){anim}{resize}}}{' '.join(parts)}")

    if st.progress_bar and duration > 0:
        bar_h = max(6, round(12 * scale))
        y0 = height - bar_h
        ms = int(duration * 1000)
        events.append(
            f"Dialogue: 0,{_ts(0)},{_ts(duration)},Bar,,0,0,0,,"
            f"{{\\an7\\pos(0,0)\\clip(0,{y0},0,{height})\\t(0,{ms},\\clip(0,{y0},{width},{height}))\\p1}}"
            f"m 0 {y0} l {width} {y0} l {width} {height} l 0 {height}{{\\p0}}"
        )
    return header + "\n".join(events) + "\n"
