"""The contact sheet: the frames of a cut at the moments the timeline names (the start, every slot, every shot and overlay
edge, every N ms, the end), tiled with their timecode, slot and the word being spoken, so that a person can give a verdict
in one look and a second model can report on the cut without playing it. Written beside the series root under
review/<ID>/, never inside the series folder (MEDIA-CHAIN-MOTHER 1.2 RULE shape: the folder holds the versions and one
document)."""
from __future__ import annotations

import io
import json
import os
import subprocess
from typing import Optional

from . import compositor, providers, series


def review_dir(series_folder: str, series_id: str) -> str:
    """review/<ID>/ beside the series root, as proposals/<ID>/ is."""
    root = os.path.dirname(os.path.abspath(series_folder.rstrip("/" + os.sep)))
    return os.path.join(os.path.dirname(root), "review", series_id)


def frame_times(tl: dict, every_ms: int = 2000) -> list:
    """The moments worth a frame: 0, every slot start, every shot start, every overlay start and end, every every_ms,
    and the last frame; each once, in order."""
    dur = int(tl.get("duration_ms", 0))
    times = {0}
    for s, e in (tl.get("slots") or {}).values():
        times.add(int(s))
    for row in tl.get("shots") or []:
        times.add(int(row["start_ms"]))
    for row in tl.get("overlays") or []:
        times.add(int(row["start_ms"]))
        times.add(int(row["end_ms"]))
    if every_ms > 0:
        times.update(range(0, dur, every_ms))
    if dur > 400:
        times.add(dur - 200)                       # the end: a frame the video stream still has (the audio tail may outlast it)
    return sorted(t for t in times if 0 <= t < max(dur, 1))


def _grab(ff: str, video: str, t: int, png: str, thumb_w: int) -> bool:
    r = subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-ss", "%.3f" % (t / 1000.0), "-i", video, "-frames:v", "1",
                        "-vf", "scale=%d:-2" % thumb_w, png], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0 and os.path.isfile(png)


def _at(tl: dict, t: int) -> tuple:
    """(slot, word, shot) at t ms."""
    slot = next((name for name, (s, e) in (tl.get("slots") or {}).items() if s <= t < e), "")
    word = next((w["text"] for w in tl.get("words") or [] if w["start_ms"] <= t < w["end_ms"]), "")
    shot = next((row["name"] for row in tl.get("shots") or [] if row["start_ms"] <= t < row["end_ms"]), "")
    return slot, word, shot


def _timecode(ms: int) -> str:
    s, m = divmod(ms, 1000)[0], ms % 1000
    return "%02d:%02d.%03d" % (s // 60, s % 60, m)


def contact_sheet(series_folder: str, version: Optional[str] = None, out_dir: Optional[str] = None, every_ms: int = 2000,
                  cols: int = 4, thumb_w: int = 270) -> dict:
    """Extract the frames with FFmpeg and tile them with Pillow. Returns {"sheet", "index", "version", "frames": [...]}.
    Raises ToolMissing without ffmpeg (nothing is faked)."""
    from PIL import Image, ImageDraw
    S = series.Series.load(series_folder)
    cut = S.get(version) if version else (S.cuts()[-1] if S.cuts() else None)
    if cut is None or cut.kind != "cut":
        raise series.SeriesError("no cut %s in the series" % (version or ""))
    tl = json.load(io.open(os.path.join(series_folder, cut.timeline_file), encoding="utf-8"))
    video = os.path.join(series_folder, cut.file)
    ff = compositor.ffmpeg()
    out_dir = out_dir or review_dir(series_folder, S.id)
    frames_dir = os.path.join(out_dir, "%s-frames" % cut.id)
    os.makedirs(frames_dir, exist_ok=True)
    frames, missing = [], []
    for n, t in enumerate(frame_times(tl, every_ms)):
        png = os.path.join(frames_dir, "%03d-%06d.png" % (n, t))
        got = _grab(ff, video, t, png, thumb_w) or (t > 300 and _grab(ff, video, t - 300, png, thumb_w))   # a last frame past the video stream: step back once
        if not got:
            missing.append(t)                                   # said in the index, never faked
            continue
        slot, word, shot = _at(tl, t)
        frames.append({"n": n, "ms": t, "timecode": _timecode(t), "slot": slot, "word": word, "shot": shot, "file": os.path.basename(png)})
    if not frames:
        raise RuntimeError("ffmpeg read no frame of %s" % video)
    thumbs = [Image.open(os.path.join(frames_dir, f["file"])).convert("RGB") for f in frames]
    tw, th = thumbs[0].size
    label_h = 44
    rows = (len(thumbs) + cols - 1) // cols
    pad = 10
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + label_h + pad) + pad), "#111111")
    draw = ImageDraw.Draw(sheet)
    sample = "".join(f["word"] for f in frames) + "slot"
    font = providers._font(15, sample)
    for i, (im, f) in enumerate(zip(thumbs, frames)):
        x = pad + (i % cols) * (tw + pad)
        y = pad + (i // cols) * (th + label_h + pad)
        sheet.paste(im, (x, y))
        line1 = "%s  %s" % (f["timecode"], f["slot"] or "-")
        line2 = (f["word"] or "") + (("  [%s]" % f["shot"]) if f["shot"] else "")
        draw.text((x, y + th + 4), line1[:40], fill="#f2b134", font=font)
        draw.text((x, y + th + 24), line2[:40], fill="#ffffff", font=font)
    sheet_path = os.path.join(out_dir, "%s-sheet.png" % cut.id)
    sheet.save(sheet_path)
    index = {"schema": "imt-sheet/1", "series": S.id, "version": cut.id, "cut": cut.file, "timeline": cut.timeline_file, "duration_ms": tl.get("duration_ms"),
             "every_ms": every_ms, "sheet": os.path.basename(sheet_path), "frames_dir": os.path.basename(frames_dir), "frames": frames, "missing_ms": missing}
    index_path = os.path.join(out_dir, "%s-sheet.json" % cut.id)
    io.open(index_path, "w", encoding="utf-8", newline="\n").write(json.dumps(index, ensure_ascii=False, indent=1) + "\n")
    return {"sheet": sheet_path, "index": index_path, "version": cut.id, "frames": frames, "count": len(frames), "missing_ms": missing}
