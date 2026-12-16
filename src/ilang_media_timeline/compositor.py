"""The compositor: word-highlighted ASS karaoke captions from the timeline, the FFmpeg assembly of background, shot and
overlay tracks, loudnorm-normalised voice and optional ducked music into an H.264 yuv420p AAC MP4, and the ffprobe
and Pillow readers that fill the vN_delivered FACT from the file, never from the request."""
from __future__ import annotations

import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Optional

from . import providers


class ToolMissing(Exception):
    pass


# ------------------------------------------------------------------ tools
def _find(name: str) -> Optional[str]:
    env = os.environ.get("IMT_" + name.upper())
    if env and os.path.isfile(env):
        return env
    p = shutil.which(name)
    if p:
        return p
    local = os.environ.get("LOCALAPPDATA", "")
    for c in sorted(glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "ffmpeg-*", "bin", name + ".exe")), reverse=True):
        return c
    return None


def ffmpeg() -> str:
    p = _find("ffmpeg")
    if not p:
        raise ToolMissing("ffmpeg is not on PATH (set IMT_FFMPEG or install it; winget install Gyan.FFmpeg)")
    return p


def ffprobe() -> str:
    p = _find("ffprobe")
    if not p:
        raise ToolMissing("ffprobe is not on PATH (set IMT_FFPROBE or install FFmpeg)")
    return p


def tools_report() -> dict:
    return {"ffmpeg": _find("ffmpeg"), "ffprobe": _find("ffprobe"), "c2patool": shutil.which("c2patool"), "playwright": providers.playwright_available()}


# ------------------------------------------------------------------ ASS karaoke
def _ass_time(ms: int) -> str:
    cs = int(round(ms / 10))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return "%d:%02d:%02d.%02d" % (h, m, s, c)


def caption_font(timeline: dict) -> str:
    """Arial, or a CJK family the platform ships when any caption word is CJK (libass falls back by family name)."""
    if any(providers.has_cjk(w.get("text", "")) for w in timeline.get("words", [])):
        return {"win32": "Microsoft YaHei", "darwin": "PingFang SC"}.get(sys.platform, "Noto Sans CJK SC")
    return "Arial"


CAPTION_FONT_FILES = {"Arial": ("C:/Windows/Fonts/arial.ttf", "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf",
                                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),      # Liberation Sans: Arial's metrics
                      "Microsoft YaHei": ("C:/Windows/Fonts/msyh.ttc",), "PingFang SC": ("/System/Library/Fonts/PingFang.ttc",),
                      "Noto Sans CJK SC": ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc")}


def caption_font_file(family: str) -> Optional[str]:
    """The file of the caption family on this machine, to measure with; None measures by columns and says so."""
    return next((p for p in CAPTION_FONT_FILES.get(family, ()) if os.path.isfile(p)), None)


def caption_size(height: int) -> int:
    return max(28, int(height * 0.036))


def _margin(width: int) -> int:
    return int(width * providers.SAFE)


def _cols(text: str) -> float:
    """Columns of a run as the wrap counts them: a CJK glyph one em, anything else 0.6; one rule for the wrap and the check."""
    return sum(1.0 if providers.has_cjk(c) else 0.6 for c in text)


def _max_cols(width: int, size: int) -> int:
    return max(6, int((width - 2 * _margin(width)) / size))     # CJK glyphs are about one em wide: wrap by hand, libass cannot break a run without spaces


def karaoke_runs(words: list, max_cols: Optional[int]) -> list:
    """(text, start_ms, end_ms, break_before) for one karaoke line: the words in order, each with its own time. With
    max_cols (a line with CJK), a run longer than the line is split between its glyphs into column-sized pieces that
    share its duration by columns (CJK breaks between glyphs; it has no spaces to break at), and a piece that would pass
    the column count starts a new line. Without max_cols nothing splits or breaks: libass wraps Latin between words.
    One function feeds the ASS text and the visibility check, so the two cannot drift."""
    runs, col = [], 0.0
    for w in words:
        text = w["text"]
        sep = "" if providers.has_cjk(text) else " "          # CJK runs on without spaces between its words
        pieces = [text]
        if max_cols and _cols(text) > max_cols:
            pieces, cur, c = [], "", 0.0
            for ch in text:
                if cur and c + _cols(ch) > max_cols:
                    pieces.append(cur)
                    cur, c = "", 0.0
                cur += ch
                c += _cols(ch)
            if cur:
                pieces.append(cur)
        total, t, dur = _cols(text) or 1.0, w["start_ms"], w["end_ms"] - w["start_ms"]
        for k, piece in enumerate(pieces):
            last = k == len(pieces) - 1
            cols = _cols(piece) + (0.3 if sep and last else 0)
            brk = bool(max_cols) and col > 0 and col + cols > max_cols
            col = cols if brk else col + cols
            end = w["end_ms"] if last else t + int(round(dur * _cols(piece) / total))
            runs.append((piece + (sep if last else ""), t, end, brk))
            t = end
    return runs


def caption_lines(words: list, width: int, size: int, measure=None) -> list:
    """The lines libass will show for one karaoke line. A line with CJK breaks where ass_karaoke writes \\N (the runs of
    karaoke_runs, by columns); a line without breaks between words once the measured width passes the usable width,
    which is what WrapStyle 0 does give or take its balancing, which never adds a line. measure(text) -> pixels; None
    counts columns times size."""
    usable = width - 2 * _margin(width)
    px = measure or (lambda t: _cols(t) * size)
    lines, cur = [], []
    if any(providers.has_cjk(w["text"]) for w in words):
        for text, _, _, brk in karaoke_runs(words, _max_cols(width, size)):
            if brk:
                lines.append("".join(cur).rstrip())
                cur = []
            cur.append(text)
        if cur:
            lines.append("".join(cur).rstrip())
        return lines
    for w in words:
        if cur and px(" ".join(cur + [w["text"]])) > usable:
            lines.append(" ".join(cur))
            cur = [w["text"]]
        else:
            cur.append(w["text"])
    if cur:
        lines.append(" ".join(cur))
    return lines


def caption_fit(timeline: dict, width: int, height: int, font: Optional[str] = None, size: Optional[int] = None) -> tuple:
    """RULE visible for the captions: (problem or None, report). Every karaoke line, wrapped as libass will wrap it, fits
    the usable width, and its block of lines stays in the bottom third the style declares (MarginV, a line height per
    line). Widths and the line height come from the caption font's file when this machine has it, else from columns
    and 1.2 em; the report says which. The first line that does not fit is named with its slot, lines and pixels."""
    size = size or caption_size(height)
    font = font or caption_font(timeline)
    usable = width - 2 * _margin(width)
    path = caption_font_file(font)
    measure, line_h, how = None, int(size * 1.2), "columns"
    if path:
        from PIL import ImageFont
        f = ImageFont.truetype(path, size)
        measure = f.getlength
        asc, desc = f.getmetrics()
        line_h, how = asc + desc, os.path.basename(path)
    room = height // 3 - int(height * 0.12)
    report = {"measured_with": how, "font": font, "size": size, "line_height": line_h, "room": room, "usable": usable, "lines_max": 0}
    for line in timeline.get("karaoke", []):
        words = line.get("words") or []
        if not words:
            continue
        lines = caption_lines(words, width, size, measure)
        report["lines_max"] = max(report["lines_max"], len(lines))
        for l in lines:
            wd = int(round(measure(l) if measure else _cols(l) * size))
            if wd > usable:
                return ("the caption %r in slot %s is %d px wide at %s %d px (measured with %s); the usable width is %d of the %dx%d frame (RULE visible): "
                        "a shorter word, or a larger rsl" % (providers.short_text(l), line.get("slot", "?"), wd, font, size, how, usable, width, height), report)
        if len(lines) * line_h > room:
            return ("the caption of slot %s wraps to %d lines, %d px at %s %d px (measured with %s); the bottom third holds %d px of the %dx%d frame "
                    "(RULE visible): a shorter sentence in the slot, or a larger rsl" % (line.get("slot", "?"), len(lines), len(lines) * line_h, font, size, how, room, width, height), report)
    return None, report


def ass_karaoke(timeline: dict, width: int, height: int, pal: str = "", font: str = "Arial", size: Optional[int] = None) -> str:
    """One Dialogue per karaoke line (one per slot), each word a \\k span of its own duration in centiseconds.
    Sung words take PrimaryColour (the accent), unsung SecondaryColour (white); bottom third, centred."""
    p = providers.palette(pal)
    def bgr(hexcol):
        return ("&H00%s%s%s" % (hexcol[5:7], hexcol[3:5], hexcol[1:3])).upper()
    size = size or caption_size(height)
    out = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: %d" % width, "PlayResY: %d" % height, "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
           "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           "Style: Karaoke,%s,%d,%s,%s,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,%d,%d,%d,1" % (font, size, bgr(p["accent"]), bgr(p["fg"]), _margin(width), _margin(width), int(height * 0.12)),
           "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    max_cols = _max_cols(width, size)
    for line in timeline.get("karaoke", []):
        words = line["words"]
        if not words:
            continue
        start, end = line["start_ms"], line["end_ms"]
        cjk_line = any(providers.has_cjk(w["text"]) for w in words)
        parts, t = [], start
        for text, s_ms, e_ms, brk in karaoke_runs(words, max_cols if cjk_line else None):
            lead = s_ms - t
            if lead > 0:
                parts.append("{\\k%d}" % int(round(lead / 10)))
            if brk:
                parts.append("\\N")
            parts.append("{\\k%d}%s" % (max(1, int(round((e_ms - s_ms) / 10))), text.replace("{", "(").replace("}", ")")))
            t = e_ms
        out.append("Dialogue: 0,%s,%s,Karaoke,,0,0,0,,%s" % (_ass_time(start), _ass_time(end), "".join(parts).rstrip()))
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ background
def background_png(path: str, width: int, height: int, pal: str = "") -> str:
    from PIL import Image
    p = providers.palette(pal)
    bg = tuple(int(p["bg"][i:i + 2], 16) for i in (1, 3, 5))
    Image.new("RGB", (width, height), bg).save(path)
    return path


# ------------------------------------------------------------------ assembly
_BND_NUM = re.compile(r"^([0-9]+(?:\.[0-9]+)?)(px)?$")


def parse_bnd(value, frame: tuple) -> tuple:
    """bnd:[x1,y1,x2,y2] of SPEC-v4.2 §4.5.3 to pixels of the frame: normalised 0.00-1.00 scaled to width or height,
    or absolute Npx as written. The value may be the raw body string or a list."""
    parts = [str(x).strip() for x in value] if isinstance(value, (list, tuple)) else [x.strip() for x in str(value).strip().strip("[]").split(",")]
    if len(parts) != 4:
        raise ValueError("bnd is four values x1,y1,x2,y2: %r" % (value,))
    out = []
    for i, part in enumerate(parts):
        m = _BND_NUM.match(part)
        if not m:
            raise ValueError("bnd value %r is neither normalised nor Npx" % part)
        v = float(m.group(1))
        out.append(int(round(v)) if m.group(2) else int(round(v * frame[i % 2])))
    if not (out[0] < out[2] and out[1] < out[3]):
        raise ValueError("bnd needs x1 < x2 and y1 < y2: %r" % (value,))
    return tuple(out)


def overlay_position(item: dict, size: tuple, frame: tuple, region_bnd=None) -> tuple:
    """x,y of an overlay: the region's bnd top-left in frame pixels when a region is named, else the top-right corner
    with a 40 px margin for layer top, the frame origin otherwise."""
    w, h = size
    fw, fh = frame
    if region_bnd:
        x1, y1, _, _ = parse_bnd(region_bnd, frame)
        return x1, y1
    if item.get("layer") == "top":
        return fw - w - 40, 40
    return 0, 0


def assemble(timeline: dict, takes: dict, voice_path: str, out_path: str, width: int, height: int, fps: int, pal: str = "",
             bgm_path: Optional[str] = None, regions: Optional[dict] = None, work_dir: Optional[str] = None) -> dict:
    """Build the MP4. takes: take id -> PNG path for every shot and overlay named in the timeline. Returns the ffmpeg
    command and the caption file path. Raises ToolMissing without ffmpeg (nothing is faked)."""
    from PIL import Image
    ff = ffmpeg()
    work = os.path.abspath(work_dir or os.path.dirname(os.path.abspath(out_path)))
    os.makedirs(work, exist_ok=True)
    dur_s = timeline["duration_ms"] / 1000.0
    bg = background_png(os.path.join(work, "_bg.png"), width, height, pal)
    ass_path = os.path.join(work, "_captions.ass")
    io.open(ass_path, "w", encoding="utf-8", newline="\n").write(ass_karaoke(timeline, width, height, pal, font=caption_font(timeline)))
    inputs = ["-loop", "1", "-framerate", str(fps), "-t", "%.3f" % dur_s, "-i", bg]
    layers = []
    idx = 1
    for row in timeline["shots"] + timeline["overlays"]:
        png = os.path.abspath(takes[row["take"]])              # ffmpeg runs in work: every input is absolute
        inputs += ["-loop", "1", "-framerate", str(fps), "-t", "%.3f" % dur_s, "-i", png]
        size = Image.open(png).size
        is_overlay = row in timeline["overlays"]
        bnd = None
        if is_overlay and regions:
            r = regions.get(row.get("region") or "")
            bnd = r.get("bnd") if r else None
        x, y = overlay_position(row, size, (width, height), bnd) if is_overlay else (0, 0)
        layers.append((idx, row["start_ms"] / 1000.0, row["end_ms"] / 1000.0, x, y))
        idx += 1
    inputs += ["-i", os.path.abspath(voice_path)]
    a_voice = idx
    idx += 1
    if bgm_path:
        inputs += ["-stream_loop", "-1", "-i", os.path.abspath(bgm_path)]
        a_bgm = idx
    chain = ["[0:v]format=rgba[v0]"]
    last = "v0"
    for n, (i, s, e, x, y) in enumerate(layers):
        chain.append("[%d:v]format=rgba[l%d]" % (i, n))
        chain.append("[%s][l%d]overlay=%d:%d:enable='between(t,%.3f,%.3f)'[v%d]" % (last, n, x, y, s, e, n + 1))
        last = "v%d" % (n + 1)
    chain.append("[%s]ass=%s,format=yuv420p[vout]" % (last, os.path.basename(ass_path)))
    chain.append("[%d:a]loudnorm=I=-16:TP=-1.5:LRA=11[voice]" % a_voice)
    if bgm_path:
        chain.append("[%d:a]volume=0.35[music]" % a_bgm)
        chain.append("[voice]asplit=2[vmix][vkey]")                 # one labelled stream feeds one filter: the key and the mix each get a copy
        chain.append("[music][vkey]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[ducked]")
        chain.append("[ducked][vmix]amix=inputs=2:duration=first:normalize=0[aout]")
    else:
        chain.append("[voice]anull[aout]")
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error"] + inputs + ["-filter_complex", ";".join(chain), "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(fps), "-c:a", "aac", "-b:a", "160k", "-t", "%.3f" % dur_s,
           "-movflags", "+faststart", os.path.abspath(out_path)]
    r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + (r.stderr or r.stdout).strip()[-800:])
    return {"command": cmd, "captions": ass_path, "background": bg}


# ------------------------------------------------------------------ what was delivered
def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with io.open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def probe(path: str) -> dict:
    """fmt, size WxH, dur seconds or none, fps or none, audio yes/no, sha256: read from the file (ffprobe, Pillow)."""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    out = {"fmt": ext, "size": "none", "dur": "none", "fps": "none", "audio": "no", "sha256": sha256_file(path), "bytes": os.path.getsize(path)}
    if ext in ("png", "jpg", "jpeg", "webp"):
        from PIL import Image
        w, h = Image.open(path).size
        out["size"] = "%dx%d" % (w, h)
        return out
    fp = _find("ffprobe")
    if not fp:
        return out
    r = subprocess.run([fp, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode != 0:
        return out
    doc = json.loads(r.stdout)
    fmt = doc.get("format", {})
    if fmt.get("duration"):
        out["dur"] = "%.3f" % float(fmt["duration"])
    for s in doc.get("streams", []):
        if s.get("codec_type") == "video":
            out["size"] = "%sx%s" % (s.get("width"), s.get("height"))
            num, _, den = str(s.get("avg_frame_rate", "0/1")).partition("/")
            try:
                out["fps"] = str(int(round(float(num) / float(den or 1))))
            except (ValueError, ZeroDivisionError):
                pass
            out["vcodec"] = s.get("codec_name")
            out["pix_fmt"] = s.get("pix_fmt")
        elif s.get("codec_type") == "audio":
            out["audio"] = "yes"
            out["acodec"] = s.get("codec_name")
    return out
