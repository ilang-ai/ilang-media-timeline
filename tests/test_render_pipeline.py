"""Stage 3: Mode 0 cards render to RGBA PNGs at the take's size through the bounded Playwright pool (or the Pillow
fallback), the ASS karaoke is word-timed, FFmpeg assembles a real 9:16 H.264 AAC MP4 that ffprobe reads back, and the
BYOK adapter contract fills bodies, substitutes keys from the environment and reads the response path."""
import base64
import io
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import aligner, blueprint, compositor, providers  # noqa: E402

BP = os.path.join(ROOT, "examples", "demo-vertical", "blueprint.ilang.md")


def _jobs(bp, out_dir):
    jobs = []
    for t in bp.take_list():
        if t.kind != "card":
            continue
        jobs.append(providers.CardJob(os.path.join(out_dir, os.path.basename(t.gen.path)), t.meta["template"], bp.resolved_keys(t), t.meta))
    return jobs


def test_cards_render_rgba_at_take_size(tmp_path):
    from PIL import Image
    bp = blueprint.parse(BP)
    jobs = _jobs(bp, str(tmp_path))
    assert [os.path.basename(j.out_path) for j in jobs] == ["hook.png", "tiers.png", "cta.png", "badge.png"]
    paths, provider_id, _ = providers.render_cards(jobs)
    assert provider_id in ("mode0-html-card", "mode0-pillow-card")
    for j, p in zip(jobs, paths):
        im = Image.open(p)
        assert im.mode == "RGBA" and im.size == j.size, (p, im.mode, im.size)
    assert Image.open(paths[3]).size == (360, 120)                       # the badge's own rsl
    px = Image.open(paths[3]).getpixel((2, 2))
    assert px[3] == 0                                                     # transparent corner outside the pill
    assert providers.pool_size() <= 4
    assert providers.palette("deep navy #0b1a33 background, warm amber #f2b134 accents")["accent"] == "#f2b134"
    assert providers.palette("")["bg"] == "#0b1a33"


def test_pillow_fallback_renders_the_same_jobs(tmp_path):
    from PIL import Image
    bp = blueprint.parse(BP)
    jobs = _jobs(bp, str(tmp_path))
    paths, provider_id, _ = providers.render_cards(jobs, prefer="pillow")
    assert provider_id == "mode0-pillow-card" and all(Image.open(p).mode == "RGBA" for p in paths)


def test_ass_karaoke_is_word_timed(tmp_path):
    bp = blueprint.parse(BP)
    syn = aligner.synthesize_synthetic(bp.spoken_text(), os.path.join(str(tmp_path), "v.wav"))
    tl = aligner.build_timeline(syn, aligner.attach_slots(syn.words, bp.words()), bp.shots, bp.overlays)
    ass = compositor.ass_karaoke(tl, 1080, 1920, bp.presets["@LOOK_DARK"].fields["pal"])
    dialogues = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
    assert len(dialogues) == 3 and all("\\k" in d for d in dialogues)
    assert "PlayResX: 1080" in ass and "&H0034B1F2" in ass                # accent f2b134 as BGR
    first = dialogues[0]
    assert first.split(",")[1] == compositor._ass_time(tl["slots"]["hook"][0])
    assert compositor._ass_time(61234) == "0:01:01.23"


def test_ffmpeg_assembles_a_vertical_h264_aac_mp4(tmp_path):
    try:
        compositor.ffmpeg(); compositor.ffprobe()
    except compositor.ToolMissing as e:
        pytest.skip(str(e))
    from PIL import Image
    bp = blueprint.parse(BP)
    jobs = _jobs(bp, str(tmp_path / "takes"))
    paths, _, _ = providers.render_cards(jobs, prefer="pillow")
    takes = {j.template and t.id: p for (t, j, p) in zip([t for t in bp.take_list() if t.kind == "card"], jobs, paths)}
    syn = aligner.synthesize_synthetic(bp.spoken_text(), os.path.join(str(tmp_path), "voice.wav"))
    tl = aligner.build_timeline(syn, aligner.attach_slots(syn.words, bp.words()), bp.shots, bp.overlays)
    out = os.path.join(str(tmp_path), "cut.mp4")
    info = compositor.assemble(tl, takes, syn.audio_path, out, 1080, 1920, 30, bp.presets["@LOOK_DARK"].fields["pal"], work_dir=str(tmp_path / "work"))
    assert os.path.getsize(out) > 10000 and os.path.isfile(info["captions"])
    d = compositor.probe(out)
    assert d["fmt"] == "mp4" and d["size"] == "1080x1920" and d["fps"] == "30" and d["audio"] == "yes"
    assert d["vcodec"] == "h264" and d["pix_fmt"] == "yuv420p" and d["acodec"] == "aac"
    assert abs(float(d["dur"]) * 1000 - tl["duration_ms"]) < 400
    assert compositor.probe(paths[0])["size"] == "1080x1920"


class _Handler(BaseHTTPRequestHandler):
    seen = {}

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        _Handler.seen = {"auth": self.headers.get("Authorization"), "body": json.loads(self.rfile.read(n))}
        png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()
        out = json.dumps({"data": [{"b64_json": png}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_byok_adapter_contract(tmp_path, monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    manifest = {"providers": [{"id": "test-image", "kind": "image", "endpoint": "http://127.0.0.1:%d/v1/images" % srv.server_port,
                               "headers": {"Authorization": "Bearer ${ENV:IMT_TEST_KEY}"},
                               "body": {"prompt": "{{sbj}}, {{txt}}", "size": "{{rsl}}", "seed": "{{sed}}"},
                               "response": {"path": "data.0.b64_json", "encoding": "base64"}}]}
    mp = os.path.join(str(tmp_path), "providers.json")
    io.open(mp, "w", encoding="utf-8").write(json.dumps(manifest))
    provs = providers.load_providers(mp)
    p = provs["test-image"]
    with pytest.raises(providers.ProviderError):
        p.resolved_headers()                                             # no key in the environment: refused, never guessed
    monkeypatch.setenv("IMT_TEST_KEY", "k-123")
    out = providers.call_provider(p, {"sbj": "a card", "txt": "Hello", "rsl": "1080x1920", "sed": "7"}, os.path.join(str(tmp_path), "x.png"))
    srv.shutdown()
    assert open(out, "rb").read().startswith(b"\x89PNG") and _Handler.seen["auth"] == "Bearer k-123"
    assert _Handler.seen["body"] == {"prompt": "a card, Hello", "size": "1080x1920", "seed": "7"}
