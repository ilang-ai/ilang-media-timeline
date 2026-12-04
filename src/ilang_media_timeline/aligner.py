"""Word boundaries and the timeline. Every cut, overlay window and karaoke highlight is computed from the millisecond
boundaries of the spoken words, never from hard-coded seconds: edit the script or change the language and the whole
timeline.json reflows from the new words.

Synthesizers and aligners behind one interface:
- edge-tts (default, no key): the WordBoundary events of the stream are the boundaries;
- synthetic (fallback when edge-tts cannot be reached): a deterministic WAV of tone bursts, one per word, with the
  boundaries it was built from, marked tts_mode "synthetic" so nobody mistakes it for speech (DNA-2);
- a JSON sidecar <audio>.words.json next to any audio file ([{"text","start_ms","end_ms"}, ...]);
- faster-whisper when installed (optional extra), word timestamps from the audio.
"""
from __future__ import annotations

import asyncio
import io
import json
import math
import os
import re
import struct
import wave
from dataclasses import asdict, dataclass
from typing import Optional

_PUNCT = re.compile(r"[^\w']+", re.UNICODE)


@dataclass
class Word:
    index: int
    text: str
    start_ms: int
    end_ms: int
    slot: Optional[str] = None


@dataclass
class Synthesis:
    audio_path: str
    words: list
    tts_mode: str           # edge-tts | synthetic | tencent | openai | sidecar | faster-whisper
    voice: str
    duration_ms: int
    timing: str = "native"  # where the word times came from: native (the synthesizer's own boundaries) or whisper-1


def norm(w: str) -> str:
    return _PUNCT.sub("", w).lower()


# ------------------------------------------------------------------ edge-tts
async def _edge_stream(text: str, voice: str, out_path: str):
    import edge_tts
    com = edge_tts.Communicate(text, voice, boundary="WordBoundary")   # edge-tts 7 defaults to sentence boundaries
    words = []
    with io.open(out_path, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = int(round(chunk["offset"] / 10000))
                words.append((chunk["text"], start, start + int(round(chunk["duration"] / 10000))))
    return words


def synthesize_edge(text: str, voice: str, out_path: str, timeout_s: int = 90) -> Synthesis:
    """edge-tts with word boundaries; raises on any network or service failure (the caller falls back)."""
    try:
        raw = asyncio.run(asyncio.wait_for(_edge_stream(text, voice, out_path), timeout=timeout_s))
    except Exception as e:                       # noqa: BLE001 - every failure here means fall back, the reason is kept
        raise RuntimeError("edge-tts: %s: %s" % (type(e).__name__, e))
    if not raw:
        raise RuntimeError("edge-tts returned no word boundaries")
    words = [Word(i, t, s, e) for i, (t, s, e) in enumerate(raw)]
    return Synthesis(out_path, words, "edge-tts", voice, words[-1].end_ms + 300)


# ------------------------------------------------------------------ synthetic fallback
def synthesize_synthetic(text: str, out_path: str, voice: str = "synthetic", word_ms: int = 320, gap_ms: int = 90, rate: int = 16000) -> Synthesis:
    """A deterministic WAV: one tone burst per word (pitch from the word's hash), silence between. Not speech."""
    tokens = text.split()
    frames = bytearray()
    words, t = [], 200
    frames += b"\x00\x00" * int(rate * t / 1000)
    for i, w in enumerate(tokens):
        n = max(1, len(norm(w)))
        dur = int(word_ms * (0.6 + 0.1 * min(n, 8)))
        freq = 180 + (sum(ord(c) for c in w) % 220)
        for k in range(int(rate * dur / 1000)):
            env = min(1.0, k / (rate * 0.01), (int(rate * dur / 1000) - k) / (rate * 0.02))
            frames += struct.pack("<h", int(9000 * env * math.sin(2 * math.pi * freq * k / rate)))
        words.append(Word(i, w, t, t + dur))
        t += dur
        frames += b"\x00\x00" * int(rate * gap_ms / 1000)
        t += gap_ms
    frames += b"\x00\x00" * int(rate * 300 / 1000)
    t += 300
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return Synthesis(out_path, words, "synthetic", voice, t)


# ------------------------------------------------------------------ aligners for external audio
def align_sidecar(audio_path: str) -> Optional[Synthesis]:
    side = audio_path + ".words.json"
    if not os.path.exists(side):
        return None
    data = json.load(io.open(side, encoding="utf-8"))
    words = [Word(i, w["text"], int(w["start_ms"]), int(w["end_ms"])) for i, w in enumerate(data)]
    return Synthesis(audio_path, words, "sidecar", "", words[-1].end_ms + 300 if words else 0)


def align_faster_whisper(audio_path: str, language: Optional[str] = None) -> Optional[Synthesis]:
    try:
        from faster_whisper import WhisperModel      # type: ignore
    except ImportError:
        return None
    model = WhisperModel("base", compute_type="int8")
    segments, _ = model.transcribe(audio_path, word_timestamps=True, language=language)
    words, i = [], 0
    for seg in segments:
        for w in seg.words or []:
            words.append(Word(i, w.word.strip(), int(w.start * 1000), int(w.end * 1000)))
            i += 1
    return Synthesis(audio_path, words, "faster-whisper", "", words[-1].end_ms + 300 if words else 0)


# ------------------------------------------------------------------ mapping spoken words to the script's slots
def attach_slots(words: list, script_words: list) -> list:
    """Give each synthesized word the slot of the script word it speaks. Alignment is by normalized text in speaking
    order and tolerates what synthesizers do: a script token spoken in several pieces (hyphens, numbers), several script
    tokens joined into one spoken word, a punctuation-only token dropped, a token missing within a window of three. A
    spoken word that matches nothing keeps the current slot without advancing, so one odd token never shifts the slots
    after it."""
    toks = [(norm(t), slot) for t, slot in script_words]
    n = len(toks)

    def skip_empty(i):
        while i < n and toks[i][0] == "":
            i += 1
        return i

    j = skip_empty(0)        # the next script token to consume
    part = ""                # the pieces of toks[j] spoken so far, when the synthesizer split it
    out = []
    for w in words:
        target = norm(w.text)
        slot = toks[min(j, n - 1)][1] if n else None
        if not target:                                              # punctuation spoken as a pause belongs to the word before it
            out.append(Word(w.index, w.text, w.start_ms, w.end_ms, out[-1].slot if out else slot))
            continue
        matched = False
        if part and j < n:
            if toks[j][0].startswith(part + target):
                part += target
                slot = toks[j][1]
                if part == toks[j][0]:
                    part = ""
                    j = skip_empty(j + 1)
                matched = True
            else:
                part = ""
        if not matched:
            for k in range(j, min(j + 4, n)):
                tok = toks[k][0]
                if not tok:
                    continue
                if tok == target:                                   # one to one
                    slot, j, matched = toks[k][1], skip_empty(k + 1), True
                    break
                if tok.startswith(target):                          # the synthesizer split this script token
                    slot, j, part, matched = toks[k][1], k, target, True
                    break
                if target.startswith(tok):                          # the synthesizer joined script tokens k.. into one word
                    acc, kk = tok, k
                    while len(acc) < len(target) and kk + 1 < n:
                        kk += 1
                        acc += toks[kk][0]
                    if acc == target or target.startswith(acc):
                        slot, j, matched = toks[k][1], skip_empty(kk + 1), True
                        break
        out.append(Word(w.index, w.text, w.start_ms, w.end_ms, slot))
    return out


def slot_windows(words: list) -> dict:
    """slot -> [start_ms, end_ms] from the first and last word carrying it."""
    out = {}
    for w in words:
        if w.slot is None:
            continue
        s = out.setdefault(w.slot, [w.start_ms, w.end_ms])
        s[0] = min(s[0], w.start_ms)
        s[1] = max(s[1], w.end_ms)
    return out


# ------------------------------------------------------------------ the timeline
def build_timeline(syn: Synthesis, words: list, shots: list, overlays: list, tail_ms: int = 400, fps: int = 30) -> dict:
    """timeline.json: every window is read from word boundaries. The last shot runs to the end of the audio plus the
    tail; an overlay runs from the first word of its start slot to the last word of its end slot."""
    windows = slot_windows(words)
    duration = max(syn.duration_ms, (words[-1].end_ms if words else 0) + tail_ms)

    def span(item):
        if item.start_slot not in windows or item.end_slot not in windows:
            raise ValueError("slot %s or %s has no spoken word; the script cue is empty or the synthesizer merged it away" % (item.start_slot, item.end_slot))
        return windows[item.start_slot][0], windows[item.end_slot][1]

    shot_rows = []
    for n, item in enumerate(shots):
        s, e = span(item)
        shot_rows.append({"name": item.name, "take": item.take, "start_ms": s, "end_ms": e, "layer": item.layer})
    # shots are contiguous: each starts where the previous ends, the first at 0, the last at the end
    for n, row in enumerate(shot_rows):
        row["start_ms"] = 0 if n == 0 else shot_rows[n - 1]["end_ms"]
        if n == len(shot_rows) - 1:
            row["end_ms"] = duration
    overlay_rows = []
    for item in overlays:
        s, e = span(item)
        overlay_rows.append({"name": item.name, "take": item.take, "start_ms": s, "end_ms": e, "layer": item.layer, "region": item.region})
    karaoke = []
    for slot, (s, e) in windows.items():
        karaoke.append({"slot": slot, "start_ms": s, "end_ms": e, "words": [asdict(w) for w in words if w.slot == slot]})
    return {"schema": "imt-timeline/1", "tts_mode": syn.tts_mode, "voice": syn.voice, "fps": fps, "duration_ms": duration,
            "audio": os.path.basename(syn.audio_path), "words": [asdict(w) for w in words], "slots": windows,
            "shots": shot_rows, "overlays": overlay_rows, "karaoke": karaoke}


def write_timeline(tl: dict, path: str) -> None:
    io.open(path, "w", encoding="utf-8", newline="\n").write(json.dumps(tl, ensure_ascii=False, indent=1) + "\n")
