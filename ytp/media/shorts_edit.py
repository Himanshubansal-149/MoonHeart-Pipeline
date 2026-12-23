"""Vertical Short editor: footage scenes + on-screen text + word-by-word captions + voice over music.

A scene says which clip to use, which part, how to frame it ("globe": a square around a centred planet on
a starfield; "fill": a 9:16 crop that fills the screen), its effects, and its on-screen text.
Everything is rendered with FFmpeg (bundled with imageio-ffmpeg) and Pillow; nothing else is needed.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .audio import ffmpeg

W, H, FPS = 1080, 1920, 30
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FONT = "C:/Windows/Fonts/seguibl.ttf"          # Segoe UI Black: the heavy Shorts look
EMOJI = "C:/Windows/Fonts/seguiemj.ttf"
YELLOW, WHITE = (255, 212, 0, 255), (255, 255, 255, 255)
GLOBE_Y = 400                                   # top of the 1080x1080 planet area


@dataclass
class Scene:
    start_s: float
    end_s: float
    clip: Path
    src_start: float = 0.0
    speed: float = 1.0
    frame: str = "globe"                        # "globe" | "fill"
    crop: tuple[int, int, int, int] | None = None   # x, y, w, h in source pixels
    zoom: tuple[float, float] = (1.0, 1.08)     # zoom at scene start -> end
    effects: list[str] = field(default_factory=list)   # extra FFmpeg filters ({D} = scene seconds)
    flash_in: bool = False                      # white flash on the cut
    text: str = ""
    loop: bool = False                          # the clip is shorter than the scene: loop it

    @property
    def dur(self) -> float:
        return round(self.end_s - self.start_s, 3)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    if cmd and "-nostdin" not in cmd:
        cmd = [cmd[0], "-nostdin", *cmd[1:]]               # FFmpeg can hang on Windows waiting for console input
    p = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, timeout=1800, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {p.stderr[-1500:]}")


# ---------------------------------------------------------------- stills
def starfield(path: Path, seed: int = 3) -> Path:
    rng = np.random.default_rng(seed)
    img = np.zeros((H, W, 3), np.float32)
    n = 900
    ys, xs = rng.integers(0, H, n), rng.integers(0, W, n)
    b = rng.power(6, n) * 0.9
    tint = rng.choice([[1, 1, 1], [0.8, 0.9, 1], [1, 0.95, 0.85]], n)
    for y, x, v, c in zip(ys, xs, b, tint):
        img[y, x] = np.array(c) * v
        if v > 0.75:                                   # a few bigger, glowing stars
            img[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = np.maximum(img[max(0, y - 1):y + 2, max(0, x - 1):x + 2],
                                                                       np.array(c) * v * 0.45)
    Image.fromarray((img.clip(0, 1) * 255).astype(np.uint8)).save(path)
    return path


def starfield_behind_globe(star: Path, zoom: float) -> Path:
    """The starfield with a dark disc where the planet sits, so stars never show through its night side."""
    r = int(W / 2 / 1.15 * zoom * 0.97)          # globe_box adds a 15% margin around the planet
    out = star.with_name(f"{star.stem}_globe{r}.png")
    if not out.exists():
        img = Image.open(star).convert("RGB")
        ImageDraw.Draw(img).ellipse((W // 2 - r, GLOBE_Y + W // 2 - r, W // 2 + r, GLOBE_Y + W // 2 + r), fill=(0, 0, 0))
        img.save(out)
    return out


def _is_emoji(ch: str) -> bool:
    o = ord(ch)
    return o >= 0x2190 and not (0x3000 <= o <= 0x9FFF) or o in (0xFE0F, 0x200D)


TEXT_MARGIN = 70        # the headline never comes closer than this to the left or right edge


def _runs(text: str) -> list[tuple[str, bool]]:
    runs: list[tuple[str, bool]] = []                  # (text, is_emoji)
    for ch in text:
        e = _is_emoji(ch)
        if runs and runs[-1][1] == e:
            runs[-1] = (runs[-1][0] + ch, e)
        else:
            runs.append((ch, e))
    return runs


def _fonts(size: int):
    return ImageFont.truetype(FONT, size), ImageFont.truetype(EMOJI, int(size * 0.86))


def text_width(text: str, size: int) -> float:
    font, emo = _fonts(size)
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    return sum(d.textlength(t, font=emo if e else font) for t, e in _runs(text)) + 2 * max(6, size // 12)


def fit_headline(text: str, size: int = 96) -> tuple[list[str], int]:
    """The lines and font size that keep the headline inside the screen: shrink first, then two lines."""
    room = W - 2 * TEXT_MARGIN
    for s in range(size, 63, -4):
        if text_width(text, s) <= room:
            return [text], s
    words = text.split(" ")
    splits = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))] or [(text, "")]
    for s in range(size, 39, -4):
        ok = [sp for sp in splits if max(text_width(x, s) for x in sp if x) <= room]
        if ok:
            best = min(ok, key=lambda sp: abs(text_width(sp[0], s) - text_width(sp[1], s)))
            return [x for x in best if x], s
    return [x for x in splits[len(splits) // 2] if x], 40


def text_card(text: str, path: Path, size: int = 96) -> Path:
    """Big headline: UPPERCASE words in yellow, others white, black outline, colour emoji. Always fits the screen."""
    lines, size = fit_headline(text, size)
    font, emo = _fonts(size)
    step = int(size * 1.2)
    img = Image.new("RGBA", (W, int(size * 2.2) + step * (len(lines) - 1)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        runs = _runs(line)
        widths = [d.textlength(t, font=emo if e else font) for t, e in runs]
        x = (W - sum(widths)) / 2
        y = int(size * 0.45) + i * step
        for (t, e), w in zip(runs, widths):
            if e:
                d.text((x, y + size * 0.08), t, font=emo, embedded_color=True)
            else:
                cx = x
                for word in t.split(" "):
                    col = YELLOW if word.isupper() and len(word) > 1 else WHITE
                    d.text((cx, y), word, font=font, fill=col, stroke_width=max(6, size // 12),
                           stroke_fill=(0, 0, 0, 255))
                    cx += d.textlength(word + " ", font=font)
            x += w
    img.save(path)
    return path


# ---------------------------------------------------------------- captions
def _ass_time(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def captions_ass(lines: list[dict], path: Path, y: int = 1380, size: int = 84, per_chunk: int = 3) -> Path:
    """Word-by-word captions: chunks of up to 3 words, the spoken word in yellow with a little pop."""
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Segoe UI Black,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,7,3,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    allw = [w for ln in lines for w in ln["words"]]
    nxt = {id(w): (allw[k + 1]["start_s"] if k + 1 < len(allw) else 1e9) for k, w in enumerate(allw)}
    for ln in lines:
        words = ln["words"]
        for c in range(0, len(words), per_chunk):
            chunk = words[c:c + per_chunk]
            for i, w in enumerate(chunk):
                start = w["start_s"]
                end = chunk[i + 1]["start_s"] if i + 1 < len(chunk) else min(w["end_s"] + 0.12, nxt[id(w)] - 0.01)
                parts = []
                for j, o in enumerate(chunk):
                    t = o["w"].upper().replace("{", "(").replace("}", ")")
                    parts.append(r"{\c&H00D4FF&\t(0,80,\fscx112\fscy112)\t(80,160,\fscx100\fscy100)}" + t + r"{\c&HFFFFFF&}"
                                 if j == i else t)
                ev.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,{{\\pos({W // 2},{y})}}"
                          + " ".join(parts))
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------- measuring clips
def black_spans(clip: Path) -> list[tuple[float, float]]:
    """Where the clip itself is (nearly) black, e.g. a fade in from black: shots should not start there."""
    try:
        r = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-i", str(clip), "-vf",
                            "blackdetect=d=0.1:pix_th=0.10", "-an", "-f", "null", "-"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return []
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)]


def probe(clip: Path) -> tuple[int, int, float]:
    """(width, height, seconds) of a video file."""
    import re
    p = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-i", str(clip)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120, creationflags=NO_WINDOW)
    size = re.search(r"Video:.*?(\d{3,5})x(\d{3,5})", p.stderr)
    dur = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", p.stderr)
    if not size or not dur:
        raise RuntimeError(f"cannot read {clip.name}")
    return int(size.group(1)), int(size.group(2)), int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3))


def gray_frame(clip: Path, at: float, width: int = 480) -> np.ndarray:
    p = subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-ss", f"{at}", "-i", str(clip), "-frames:v", "1",
                        "-vf", f"scale={width}:-2,format=gray", "-f", "rawvideo", "-"], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=120, creationflags=NO_WINDOW)
    a = np.frombuffer(p.stdout, np.uint8)
    if a.size < width * 10:
        raise RuntimeError(f"cannot read a frame of {clip.name} at {at:g} s")
    return a.reshape(-1, width)


def globe_box(a: np.ndarray, src_w: int, src_h: int, margin: float = 1.15) -> tuple[int, int, int, int] | None:
    """Square crop around one bright object on a dark background, or None when the frame is not like that."""
    lit = a > 18
    share = lit.mean()
    if not 0.03 < share < 0.6:                     # nothing there, or no dark background around it
        return None
    ys, xs = np.nonzero(lit)
    k = src_w / a.shape[1]
    x0, x1, y0, y1 = (np.percentile(xs, 1), np.percentile(xs, 99), np.percentile(ys, 1), np.percentile(ys, 99))
    if (x1 - x0) > 0.97 * a.shape[1] and (y1 - y0) > 0.97 * a.shape[0]:
        return None                                # bright stuff everywhere: not one object
    d = int(min(max(x1 - x0, y1 - y0) * k * margin, src_h))
    cx, cy = (x0 + x1) / 2 * k, (y0 + y1) / 2 * k
    return (int(np.clip(cx - d / 2, 0, src_w - d)), int(np.clip(cy - d / 2, 0, src_h - d)), d, d)


def fill_box(a: np.ndarray, src_w: int, src_h: int) -> tuple[int, int, int, int]:
    """A 9:16 crop centred on where the picture is brightest (what the eye goes to)."""
    w = min(src_w, int(round(src_h * 9 / 16)) // 2 * 2)
    col = a.astype(np.float32).mean(axis=0)
    k = src_w / a.shape[1]
    cx = (col * np.arange(col.size)).sum() / max(col.sum(), 1e-6) * k if col.sum() > 0 else src_w / 2
    cx = 0.6 * cx + 0.4 * src_w / 2                # lean towards the centre: a safe, steady frame
    return (int(np.clip(cx - w / 2, 0, src_w - w)), 0, w, src_h)


# ---------------------------------------------------------------- scenes
def render_scene(sc: Scene, star: Path, out: Path, card: Path | None = None) -> Path:
    D = sc.dur
    src_len = D * sc.speed + 0.2
    z0, z1 = sc.zoom
    if sc.frame == "globe":
        side = 1200
        x, y, w, h = sc.crop
        frame = (f"crop={w}:{h}:{x}:{y},scale={side}:{side},"
                 f"zoompan=z='{z0}+({z1}-{z0})*on/{max(1, int(D * FPS))}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                 f":d=1:s=1080x1080:fps={FPS}")
    else:
        x, y, w, h = sc.crop
        frame = (f"crop={w}:{h}:{x}:{y},scale=1240:2204,"
                 f"zoompan=z='{z0}+({z1}-{z0})*on/{max(1, int(D * FPS))}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                 f":d=1:s={W}x{H}:fps={FPS}")
    fx = [e.format(D=D) for e in sc.effects]
    if sc.flash_in:
        fx.append("fade=in:st=0:d=0.14:color=white")
    chain = f"[0:v]setpts=(PTS-STARTPTS)/{sc.speed},fps={FPS},{frame}" + "".join("," + f for f in fx) + "[v]"
    if sc.frame == "globe":
        graph = (chain + f";[1:v]scale={W}:{H},format=gbrp[bg];"
                 f"[v]format=gbrp,pad={W}:{H}:0:{GLOBE_Y}:black[vp];"
                 f"[bg][vp]blend=all_mode=lighten,format=yuv420p[base]")
    else:
        graph = chain.replace("[v]", ",format=yuv420p[base]")
    extra = []
    if card is not None:                       # the scene's headline, popped in at its start
        extra = ["-loop", "1", "-t", f"{D}", "-i", str(card)]
        graph += ";[2:v]format=rgba,fade=in:st=0:d=0.15:alpha=1[c];[base][c]overlay=0:150,format=yuv420p[o]"
    else:
        graph = graph.replace("[base]", "[o]")
    looped = ["-stream_loop", "-1"] if sc.loop else []
    if sc.frame == "globe":
        star = starfield_behind_globe(star, min(z0, z1))
    cmd = [ffmpeg(), "-v", "error", "-y", *looped, "-ss", f"{sc.src_start}", "-t", f"{src_len}", "-i", str(sc.clip),
           "-loop", "1", "-t", f"{D}", "-i", str(star), *extra, "-filter_complex", graph, "-map", "[o]",
           "-t", f"{D}", "-r", str(FPS), "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "16", str(out)]
    run(cmd)
    return out


def voice_only(picture: Path, voice: Path, out: Path, total: float) -> Path:
    """The same picture with only the voice (no music): the owner adds a licensed song in the YouTube app."""
    aud = f"[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0,loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:{total}[aout]"
    run([ffmpeg(), "-v", "error", "-y", "-i", str(picture), "-i", str(voice), "-filter_complex", aud,
         "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", "-t", f"{total}", str(out)])
    return out


def assemble(scenes: list[Scene], voice: Path, music: Path, lines: list[dict], work: Path, out: Path,
             music_gain_db: float = -9.0) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    star = starfield(work / "stars.png")
    parts = []
    for i, sc in enumerate(scenes):
        card = text_card(sc.text, work / f"card{i:02d}.png") if sc.text else None
        parts.append(render_scene(sc, star, work / f"scene{i:02d}.mp4", card))
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    run([ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4"],
        cwd=work)
    captions_ass(lines, work / "captions.ass")
    vid = "[0:v]subtitles=captions.ass:fontsdir=fonts[vout]"
    fonts = work / "fonts"
    fonts.mkdir(exist_ok=True)
    for f in (FONT,):
        dst = fonts / Path(f).name
        if not dst.exists():
            dst.write_bytes(Path(f).read_bytes())
    total = scenes[-1].end_s
    aud = (f"[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0,loudnorm=I=-15:TP=-2:LRA=9,asplit=2[v1][vkey];"
           f"[1:a]aresample=48000,highpass=f=30,volume={music_gain_db}dB[m];"
           f"[m][vkey]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=350[mduck];"
           f"[v1][mduck]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:{total}[aout]")
    # three simple passes (one big graph with many looped images and two audio inputs can stall FFmpeg)
    run([ffmpeg(), "-v", "error", "-y", "-i", "joined.mp4", "-filter_complex", vid, "-map", "[vout]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an",
         "-t", f"{total}", "picture.mp4"], cwd=work)
    run([ffmpeg(), "-v", "error", "-y", "-i", str(voice.resolve()), "-i", str(music.resolve()),
         "-filter_complex", aud, "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "sound.m4a"],
        cwd=work)
    run([ffmpeg(), "-v", "error", "-y", "-i", "picture.mp4", "-i", "sound.m4a", "-map", "0:v", "-map", "1:a",
         "-c", "copy", "-movflags", "+faststart", "-t", f"{total}", str(out.resolve())], cwd=work)
    (work / "edit.json").write_text(json.dumps([{**sc.__dict__, "clip": str(sc.clip)} for sc in scenes], indent=1,
                                               default=str), encoding="utf-8")
    return out
