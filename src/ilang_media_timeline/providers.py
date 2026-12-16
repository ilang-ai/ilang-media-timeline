"""Providers behind the GEN line.

Mode 0, local, no key: graphic cards rendered from the HTML templates in templates/ through Playwright Chromium, a
bounded pool of min(4, cpu_count) workers each holding its own browser and closed in a finally; transparent RGBA PNG at
the take's rsl. When Playwright is not installed the Pillow renderer draws the same card more plainly and says so.

Mode 1, BYOK: a JSON manifest names external image, video or voice providers; the key comes from the environment
(${ENV:NAME}) and is never written anywhere. The core (blueprint, cache, chain, series) never depends on any vendor.
"""
from __future__ import annotations

import base64
import html
import io
import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates")                 # shipped inside the package (a wheel install keeps them)
DEMO = os.path.join(HERE, "demo", "demo-vertical")
DEMOS = {"en": DEMO, "zh": os.path.join(HERE, "demo", "demo-vertical-zh")}
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")
CJK_FONT_FILES = ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf", "/System/Library/Fonts/PingFang.ttc",
                  "/System/Library/Fonts/STHeiti Light.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                  "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                  "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf")


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text or ""))


def cjk_font_file():
    """The first installed font file that draws CJK text, or None (then Pillow's default font draws boxes and the note says so)."""
    return next((p for p in CJK_FONT_FILES if os.path.isfile(p)), None)            # the runnable demo, the same bytes as examples/demo-vertical
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
SAFE = 0.06                 # RULE visible: the safe area is the frame inset by this fraction of its shorter side; the caption margins use the same number


class NotVisible(Exception):
    """RULE visible: text the blueprint shows must land whole inside the safe area of the frame. A card whose text does
    not is refused, never cropped, shrunk or cut short; the sentence names the template, the text and where it fell."""


def safe_box(w: int, h: int) -> tuple:
    m = int(round(min(w, h) * SAFE))
    return (m, m, w - m, h - m)


def check_visible(template: str, boxes: list, w: int, h: int) -> None:
    """boxes: (text, x1, y1, x2, y2) of every text run the card draws, in frame pixels. Raises NotVisible for the first
    run outside the safe area (a run wider than its box counts by its painted width, not by the box)."""
    x1, y1, x2, y2 = safe_box(w, h)
    for text, a, b, c, d in boxes:
        if a < x1 or b < y1 or c > x2 or d > y2:
            raise NotVisible("the card %s shows %r at x=%d..%d, y=%d..%d, outside the safe area x=%d..%d, y=%d..%d of the %dx%d frame (RULE visible): "
                             "shorter copy, fewer items, or a larger rsl; nothing is cropped, shrunk or cut short"
                             % (template, short_text(text), a, c, b, d, x1, x2, y1, y2, w, h))


def short_text(text, n: int = 60) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1] + "\u2026"


_TEXT_BOXES_JS = """() => {
  const out = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const r = e.getBoundingClientRect();
    out.push({text: e.textContent.trim().slice(0, 80), x1: r.left, y1: r.top,
              x2: Math.max(r.right, r.left + e.scrollWidth), y2: Math.max(r.bottom, r.top + e.scrollHeight)});
  }
  return out;
}"""       # every element with text of its own: its box, widened to what it paints past the box (a word that could not wrap)


# ------------------------------------------------------------------ palette and template variables
def palette(pal: str) -> dict:
    """bg and accent from the pal string: the first two hex colours, else navy and amber."""
    hexes = _HEX.findall(pal or "")
    return {"bg": hexes[0] if hexes else "#0b1a33", "accent": hexes[1] if len(hexes) > 1 else "#f2b134", "fg": "#ffffff"}


def size_of(keys: dict, default=(1080, 1920)) -> tuple[int, int]:
    rsl = str(keys.get("rsl", ""))
    m = re.match(r"^(\d+)x(\d+)$", rsl)
    return (int(m.group(1)), int(m.group(2))) if m else default


def template_vars(keys: dict, meta: dict) -> dict:
    p = palette(keys.get("pal", ""))
    items = [s.strip() for s in str(meta.get("items", "")).split(";") if s.strip()]
    v = {"txt": html.escape(str(keys.get("txt", ""))), "bg": p["bg"], "accent": p["accent"], "fg": p["fg"],
         "sbj": html.escape(str(keys.get("sbj", ""))), "mdm": html.escape(str(keys.get("mdm", "")))}
    for i in range(1, 7):
        v["item%d" % i] = html.escape(items[i - 1]) if len(items) >= i else ""
    v["items_html"] = "".join("<li><span class=\"n\">%d</span><span>%s</span></li>" % (i + 1, html.escape(t)) for i, t in enumerate(items))
    return v


def template_prints(template_name: str, key: str) -> bool:
    """True when the card template prints {{key}} on the card (so a number in that key is shown in the clip)."""
    path = os.path.join(TEMPLATES, template_name + ".html")
    try:
        return ("{{%s}}" % key) in io.open(path, encoding="utf-8").read()
    except OSError:
        return False


def template_sha256(template_name: str) -> str:
    """The sha256 of the template file: part of a card's content key, so a changed template never yields a stale hit."""
    import hashlib
    path = os.path.join(TEMPLATES, template_name + ".html")
    if not os.path.isfile(path):
        raise FileNotFoundError("no template %s in %s" % (template_name, TEMPLATES))
    return hashlib.sha256(io.open(path, "rb").read()).hexdigest()


def render_html(template_name: str, vars_: dict) -> str:
    path = os.path.join(TEMPLATES, template_name + ".html")
    if not os.path.isfile(path):
        raise FileNotFoundError("no template %s in %s" % (template_name, TEMPLATES))
    t = io.open(path, encoding="utf-8").read()
    return re.sub(r"\{\{(\w+)\}\}", lambda m: vars_.get(m.group(1), ""), t)


# ------------------------------------------------------------------ Mode 0 card renderers
@dataclass
class CardJob:
    out_path: str
    template: str
    keys: dict                         # resolved GEN keys (preset behind the line)
    meta: dict = field(default_factory=dict)

    @property
    def size(self) -> tuple[int, int]:
        return size_of(self.keys)


def pool_size() -> int:
    return max(1, min(4, os.cpu_count() or 1))


def playwright_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except ImportError:
        return False


def _render_one_playwright(job: CardJob) -> str:
    from playwright.sync_api import sync_playwright
    w, h = job.size
    html_text = render_html(job.template, template_vars(job.keys, job.meta))
    os.makedirs(os.path.dirname(job.out_path) or ".", exist_ok=True)
    pw = sync_playwright().start()
    browser = None
    try:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        page.set_content(html_text, wait_until="load")
        boxes = page.evaluate(_TEXT_BOXES_JS)
        check_visible(job.template, [(b["text"], b["x1"], b["y1"], b["x2"], b["y2"]) for b in boxes], w, h)   # before any PNG exists
        page.screenshot(path=job.out_path, omit_background=True, full_page=False, type="png")
    finally:
        if browser is not None:
            browser.close()
        pw.stop()
    from PIL import Image
    im = Image.open(job.out_path)
    if im.mode != "RGBA":                 # Chromium drops the alpha channel of a fully opaque page; every take is RGBA
        im.convert("RGBA").save(job.out_path)
    return job.out_path


def render_cards_playwright(jobs: list, workers: Optional[int] = None) -> list:
    """Render every job with a bounded pool; each worker owns its browser and closes it (no runaway processes)."""
    n = min(workers or pool_size(), max(1, len(jobs)))
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(_render_one_playwright, jobs))


def render_card_pillow(job: CardJob) -> str:
    """The fallback card: flat background, title text, items as lines; RGBA PNG at the take's size."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = job.size
    v = template_vars(job.keys, job.meta)
    bg = tuple(int(v["bg"][i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    accent = tuple(int(v["accent"][i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    im = Image.new("RGBA", (w, h), bg if job.template != "badge" else (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    title = html.unescape(v["txt"])
    size = max(24, int(min(w, h) / 12))
    all_text = title + " " + str(job.meta.get("items", ""))
    font = _font(size, all_text)
    small = _font(max(18, size * 2 // 3), all_text)
    boxes = []                                        # (text, x1, y1, x2, y2) of every run drawn, for RULE visible
    if job.template == "badge":
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 4, fill=accent)
        d.text((w // 2, h // 2), title, fill=(0, 0, 0, 255), font=small, anchor="mm")
        boxes.append((title,) + d.textbbox((w // 2, h // 2), title, font=small, anchor="mm"))
    else:
        d.rectangle([0, int(h * 0.42), int(w * 0.18), int(h * 0.42) + 10], fill=accent)
        y = int(h * 0.45)
        for line in _wrap(title, 18):
            d.text((int(w * 0.08), y), line, fill=(255, 255, 255, 255), font=font)
            boxes.append((line,) + d.textbbox((int(w * 0.08), y), line, font=font))
            y += int(size * 1.3)
        items = [s.strip() for s in str(job.meta.get("items", "")).split(";") if s.strip()]
        yy, step = y + 20, max(18, size * 2 // 3)
        for i, it in enumerate(items):                    # an item wraps by columns as the HTML card's row does; never one long line
            for line in _wrap("%d  %s" % (i + 1, it), 27):
                d.text((int(w * 0.08), yy), line, fill=accent, font=small)
                boxes.append((line,) + d.textbbox((int(w * 0.08), yy), line, font=small))
                yy += int(step * 1.3)
            yy += int(step * 0.5)
    check_visible(job.template, boxes, w, h)          # refused before any PNG exists
    os.makedirs(os.path.dirname(job.out_path) or ".", exist_ok=True)
    im.save(job.out_path)
    return job.out_path


def _font(size: int, text: str):
    from PIL import ImageFont
    if has_cjk(text):
        p = cjk_font_file()
        if p:
            return ImageFont.truetype(p, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                                 # Pillow < 10.1
        return ImageFont.load_default()


_NO_LINE_START = "。，、！？；：」』）】》〉…·,.!?;:)]"   # closing marks never start a line
_NO_LINE_END = "「『（【《〈([“"                                                                  # opening marks never end one


def _wrap(text: str, width: int) -> list:
    if has_cjk(text):                                   # wrap by columns: a CJK glyph is two, anything else one; a space may be crossed,
        lines, cur, col = [], "", 0                     # a closing mark stays with the line before it, an opening mark goes with the next
        for ch in text.strip():
            w = 2 if has_cjk(ch) else 1
            if cur and col + w > width and ch not in _NO_LINE_START and cur[-1] not in _NO_LINE_END:
                lines.append(cur.rstrip())
                cur, col = "", 0
                if ch == " ":
                    continue
            cur += ch
            col += w
        if cur.strip():
            lines.append(cur.rstrip())
        return lines or [""]
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines or [""]


def render_cards(jobs: list, prefer: str = "playwright") -> tuple[list, str, str]:
    """(paths, provider id, note). Playwright when present and asked for; the Pillow fallback otherwise, or when the
    Playwright package is there but its browser is not, and the note says so (nothing is presented as the HTML card)."""
    if prefer == "playwright" and playwright_available():
        try:
            return render_cards_playwright(jobs), "mode0-html-card", ""
        except NotVisible:                                               # a refusal is not a missing browser: no fallback renders it
            raise
        except Exception as e:                                           # noqa: BLE001 - a missing browser is the usual cause
            note = "playwright could not render (%s); the Pillow card stands in" % " ".join(str(e).split())[:160]
            return [render_card_pillow(j) for j in jobs], "mode0-pillow-card", note
    note = "" if prefer == "pillow" else "playwright is not installed; the Pillow card stands in"
    return [render_card_pillow(j) for j in jobs], "mode0-pillow-card", note


# ------------------------------------------------------------------ Mode 1: BYOK adapters
_ENV = re.compile(r"\$\{ENV:([A-Z0-9_]+)\}")


class ProviderError(Exception):
    pass


@dataclass
class Provider:
    id: str
    kind: str                 # image | video | voice
    endpoint: str
    method: str = "POST"
    headers: dict = field(default_factory=dict)
    body: dict = field(default_factory=dict)        # JSON with {{key}} placeholders filled from the GEN keys
    response: dict = field(default_factory=dict)    # {"path": "data.0.b64_json", "encoding": "base64"} or {"path": "data.0.url", "encoding": "url"}

    def resolved_headers(self) -> dict:
        out = {}
        for k, v in self.headers.items():
            def sub(m):
                name = m.group(1)
                if name not in os.environ:
                    raise ProviderError("provider %s needs environment variable %s" % (self.id, name))
                return os.environ[name]
            out[k] = _ENV.sub(sub, v)
        return out

    def filled_body(self, keys: dict) -> dict:
        def fill(o):
            if isinstance(o, str):
                return re.sub(r"\{\{(\w+)\}\}", lambda m: str(keys.get(m.group(1), "")), o)
            if isinstance(o, dict):
                return {k: fill(v) for k, v in o.items()}
            if isinstance(o, list):
                return [fill(v) for v in o]
            return o
        return fill(self.body)


def load_providers(manifest_path: str) -> dict:
    data = json.load(io.open(manifest_path, encoding="utf-8"))
    out = {}
    for p in data.get("providers", []):
        prov = Provider(p["id"], p["kind"], p["endpoint"], p.get("method", "POST"), p.get("headers", {}), p.get("body", {}), p.get("response", {}))
        out[prov.id] = prov
    return out


def _dig(obj, path: str):
    for part in path.split("."):
        if isinstance(obj, list):
            obj = obj[int(part)]
        else:
            obj = obj[part]
    return obj


def call_provider(prov: Provider, keys: dict, out_path: str, timeout: int = 180) -> str:
    """Call the external provider with the GEN keys and write the artifact; nothing of the headers is logged."""
    body = json.dumps(prov.filled_body(keys)).encode("utf-8")
    req = urllib.request.Request(prov.endpoint, data=body if prov.method != "GET" else None, method=prov.method,
                                 headers={"Content-Type": "application/json", **prov.resolved_headers()})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        payload = r.read()
    enc = prov.response.get("encoding", "base64")
    if enc == "binary":
        data = payload
    else:
        doc = json.loads(payload.decode("utf-8"))
        value = _dig(doc, prov.response["path"])
        if enc == "base64":
            data = base64.b64decode(value)
        elif enc == "url":
            with urllib.request.urlopen(value, timeout=timeout) as r2:
                data = r2.read()
        else:
            raise ProviderError("unknown response encoding %s" % enc)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    io.open(out_path, "wb").write(data)
    return out_path
