"""0.3.2: RULE visible. Text the blueprint shows lands whole inside the safe area of the frame (the frame inset by six
per cent of its shorter side), or the render is refused: a Pillow or Playwright card whose title, items or badge text
runs past the area raises NotVisible before any PNG exists and nothing falls back to another renderer; a caption line
that wraps past the bottom third, or holds a word wider than the usable width, is refused before any version is written.
Nothing is cropped, shrunk or cut short; the refusal is a lesson in the DNA-3 ledger like any other failed render."""
import io
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import blueprint, compositor, engine, providers  # noqa: E402

BP = os.path.join(ROOT, "examples", "demo-vertical", "blueprint.ilang.md")
LONG = ("This headline keeps going far past what one card can hold and it is never cut short by anyone " * 3).strip()
WALL = ("iLang keeps your memory in your hands and never lets a single word fall off the frame " * 8).strip()


def _job(tmp_path, template, txt, items="", rsl="1080x1920"):
    return providers.CardJob(os.path.join(str(tmp_path), template + ".png"), template, {"txt": txt, "rsl": rsl, "pal": ""}, {"items": items})


def _words(texts, slot="hook"):
    out, t = [], 0
    for i, x in enumerate(texts):
        out.append({"i": i, "text": x, "start_ms": t, "end_ms": t + 300, "slot": slot})
        t += 300
    return out


def _timeline(words, slot="hook"):
    return {"karaoke": [{"slot": slot, "start_ms": words[0]["start_ms"], "end_ms": words[-1]["end_ms"], "words": words}], "words": words}


def _blueprint(tmp_path, txt=None, script=None):
    """The demo blueprint with the hook card's txt or the script (and the voice's dlg) replaced; parses before use."""
    text = io.open(BP, encoding="utf-8", newline="").read()
    if txt is not None:
        assert text.count('txt="Three tools, one brain."') == 1
        text = text.replace('txt="Three tools, one brain."', 'txt="%s"' % txt)
    if script is not None:
        start = text.index("::FACT{script|")
        text = text.replace(text[start:text.index("\n", start)], '::FACT{script|lang:en|voice:@VOICE_EN|value:"%s"|conf:confirmed}' % script)
        start = text.index("[GEN:@AUD|")
        line = text[start:text.index("\n", start)]
        spoken = blueprint.parse_text(text).spoken_text()
        text = text.replace(line, line[:line.index('dlg="') + 5] + spoken + line[line.index('",adh='):])
    bp = blueprint.parse_text(text)
    assert not blueprint.check(bp), blueprint.check(bp)
    path = os.path.join(str(tmp_path), "blueprint.ilang.md")
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)
    return path


def test_the_safe_area_is_six_percent_of_the_shorter_side():
    assert providers.safe_box(1080, 1920) == (65, 65, 1015, 1855)
    assert providers.safe_box(360, 120) == (7, 7, 353, 113)
    providers.check_visible("hook_banner", [("on the edge", 65, 65, 1015, 1855)], 1080, 1920)        # the edge is inside
    with pytest.raises(providers.NotVisible) as e:
        providers.check_visible("hook_banner", [("past the left", 10, 100, 500, 200)], 1080, 1920)
    assert "RULE visible" in str(e.value) and "hook_banner" in str(e.value) and "'past the left'" in str(e.value)
    assert "x=10..500" in str(e.value) and "safe area x=65..1015, y=65..1855" in str(e.value)


def test_a_pillow_card_past_the_safe_area_is_refused_before_any_png(tmp_path):
    job = _job(tmp_path, "hook_banner", LONG)
    with pytest.raises(providers.NotVisible) as e:
        providers.render_card_pillow(job)
    assert "RULE visible" in str(e.value) and "cut short" in str(e.value) and not os.path.exists(job.out_path)
    assert os.path.isfile(providers.render_card_pillow(_job(tmp_path, "hook_banner", "Three tools, one brain.")))


def test_pillow_items_wrap_by_columns_and_the_badge_is_checked_too(tmp_path):
    from PIL import Image
    three = "Forgets at close;Remembers one session;Remembers you, where you hold it"
    path = providers.render_card_pillow(_job(tmp_path, "ranking_or_product_card", "Who remembers you?", three))
    assert Image.open(path).size == (1080, 1920)                                                   # the demo's items fit once wrapped
    many = ";".join("an item long enough to take a line of its own and then some more %d" % i for i in range(1, 12))
    with pytest.raises(providers.NotVisible) as e:
        providers.render_card_pillow(_job(tmp_path, "ranking_or_product_card", "Who remembers you?", many))
    assert "an item" in str(e.value) and "fewer items" in str(e.value)
    with pytest.raises(providers.NotVisible):
        providers.render_card_pillow(_job(tmp_path, "badge", "a badge text far too long for the pill it sits in", rsl="360x120"))
    assert os.path.isfile(providers.render_card_pillow(_job(tmp_path, "badge", "ilang.ai", rsl="360x120")))


def test_a_playwright_card_past_the_safe_area_is_refused_and_no_fallback_renders_it(tmp_path):
    if not providers.playwright_available():
        pytest.skip("playwright is not installed")
    job = _job(tmp_path, "hook_banner", " ".join([LONG] * 3))      # the HTML card holds more lines than the Pillow card; three of these it cannot
    try:
        with pytest.raises(providers.NotVisible) as e:
            providers.render_cards([job], prefer="playwright")
    except Exception as err:                                           # noqa: BLE001 - the package without its browser
        if "Executable doesn't exist" in str(err) or "browserType.launch" in str(err):
            pytest.skip("playwright browser is not installed")
        raise
    assert "RULE visible" in str(e.value) and "hook_banner" in str(e.value) and not os.path.exists(job.out_path)
    word = _job(tmp_path, "hook_banner", "Supercalifragilisticexpialidociousandthensomemorelettersuntilnocardcouldholdit")
    with pytest.raises(providers.NotVisible) as e:                      # painted past its box: the width is what is painted
        providers.render_cards([word], prefer="playwright")
    assert "Supercali" in str(e.value)
    ok = _job(tmp_path, "hook_banner", "Three tools, one brain.")
    paths, provider, _ = providers.render_cards([ok], prefer="playwright")
    assert provider == "mode0-html-card" and os.path.isfile(paths[0])


def test_caption_lines_break_where_the_karaoke_breaks():
    size = compositor.caption_size(1920)
    cjk = _words(list("三个工具一个大脑把记忆放在你手里" * 3))
    lines = compositor.caption_lines(cjk, 1080, size)
    assert len(lines) >= 2 and "".join(lines) == "三个工具一个大脑把记忆放在你手里" * 3
    ass = compositor.ass_karaoke(_timeline(cjk), 1080, 1920, font="Microsoft YaHei")
    dialogue = [l for l in ass.splitlines() if l.startswith("Dialogue:")][0]
    assert dialogue.count("\\N") == len(lines) - 1                     # one rule for the wrap and the check
    assert compositor.caption_lines(_words("three tools one brain".split()), 1080, size) == ["three tools one brain"]
    assert compositor._cols("iLang 你") == 0.6 * 6 + 1.0


def test_caption_fit_refuses_a_block_past_the_bottom_third_and_a_word_wider_than_the_frame():
    ok, rep = compositor.caption_fit(_timeline(_words("Three tools, one brain.".split())), 1080, 1920)
    assert ok is None and rep["lines_max"] == 1 and rep["room"] == 1920 // 3 - 230 and rep["usable"] == 1080 - 2 * 64
    assert rep["measured_with"] == (os.path.basename(compositor.caption_font_file("Arial")) if compositor.caption_font_file("Arial") else "columns")
    bad, rep = compositor.caption_fit(_timeline(_words(WALL.split(), "cta"), "cta"), 1080, 1920)
    assert bad and "slot cta" in bad and "lines" in bad and "RULE visible" in bad and "bottom third" in bad and rep["lines_max"] >= 5
    bad, _ = compositor.caption_fit(_timeline(_words(["x" * 120])), 1080, 1920)
    assert bad and "px wide" in bad and "RULE visible" in bad
    ok, _ = compositor.caption_fit(_timeline(_words(list("三个工具，一个大脑。"))), 1080, 1920)
    assert ok is None


def test_render_refuses_a_card_past_the_safe_area_and_keeps_the_lesson(tmp_path):
    path = _blueprint(tmp_path, txt=LONG)
    root = os.path.join(str(tmp_path), "series")
    with pytest.raises(engine.EngineError) as e:
        engine.render(path, "VIS-001", root=root, tts="synthetic", cards="pillow", cache_root=os.path.join(str(tmp_path), "cache"))
    assert "RULE visible" in str(e.value) and "hook_banner" in str(e.value)
    assert not os.path.isdir(os.path.join(root, "VIS-001"))                                        # a first render that never reached a document leaves series/
    failed = os.path.join(str(tmp_path), "failed", "VIS-001")
    rows = [json.loads(l) for l in io.open(os.path.join(failed, "dna3_lessons.jsonl"), encoding="utf-8") if l.strip()]
    assert rows[-1]["kind"] == "failed_render" and "RULE visible" in rows[-1]["logic"]
    assert not [f for f in os.listdir(failed) if f.endswith(".png")]                             # no card was written
    cached = [f for _, _, fs in os.walk(os.path.join(str(tmp_path), "cache")) for f in fs if f.endswith(".png")]
    assert cached == []                                                                            # and none was stored


def test_render_refuses_a_caption_block_past_the_bottom_third_before_any_version(tmp_path):
    script = "@{hook}Three tools, one brain.@{/hook} @{tiers}Most agents forget you.@{/tiers} @{cta}%s@{/cta}" % WALL
    path = _blueprint(tmp_path, script=script)
    root = os.path.join(str(tmp_path), "series")
    with pytest.raises(engine.EngineError) as e:
        engine.render(path, "VIS-002", root=root, tts="synthetic", cards="pillow", cache_root=os.path.join(str(tmp_path), "cache"))
    assert "RULE visible" in str(e.value) and "slot cta" in str(e.value)
    failed = os.path.join(str(tmp_path), "failed", "VIS-002")
    assert sorted(f for f in os.listdir(failed) if not f.startswith("_")) == ["dna3_lessons.jsonl"]   # no voice file, no document


def test_a_render_that_fits_records_how_the_captions_were_measured(tmp_path):
    try:
        compositor.ffmpeg()
    except compositor.ToolMissing as e:
        pytest.skip(str(e))
    root = os.path.join(str(tmp_path), "series")
    r = engine.render(BP, "VIS-003", root=root, tts="synthetic", cards="pillow", cache_root=os.path.join(str(tmp_path), "cache"))
    assert r.visible["lines_max"] >= 1 and r.visible["measured_with"]
    rec = json.load(io.open(os.path.join(r.folder, "render_v1.json"), encoding="utf-8"))
    assert rec["visible"] == r.visible


def test_a_cjk_run_longer_than_the_line_breaks_between_glyphs_in_the_ass_and_in_the_check():
    size = compositor.caption_size(1920)
    max_cols = compositor._max_cols(1080, size)
    sentence = "大多数智能体在窗口一关就把你忘了有的记得一次会话只有一个在你自己存记忆的地方记住你"      # one synthetic "word": no spaces to break at
    words = [{"i": 0, "text": sentence, "start_ms": 200, "end_ms": 3200, "slot": "tiers"}]
    runs = compositor.karaoke_runs(words, max_cols)
    assert "".join(r[0] for r in runs) == sentence and runs[0][1] == 200 and runs[-1][2] == 3200
    assert all(r[2] > r[1] for r in runs) and all(runs[k][2] == runs[k + 1][1] for k in range(len(runs) - 1))   # the pieces share the duration, end to end
    assert sum(1 for r in runs if r[3]) == len(runs) - 1 and len(runs) == -(-len(sentence) // max_cols)
    lines = compositor.caption_lines(words, 1080, size)
    assert len(lines) == len(runs) and "".join(lines) == sentence
    ass = compositor.ass_karaoke(_timeline(words, "tiers"), 1080, 1920, font="Microsoft YaHei")
    dialogue = [l for l in ass.splitlines() if l.startswith("Dialogue:")][0]
    assert dialogue.count("\\N") == len(lines) - 1 and sum(int(x) for x in __import__("re").findall(r"\\k(\d+)", dialogue)) == 300   # 3000 ms shared by columns, in centiseconds
    ok, rep = compositor.caption_fit(_timeline(words, "tiers"), 1080, 1920)
    assert ok is None and rep["lines_max"] == len(lines)
    assert compositor.karaoke_runs([{"i": 0, "text": "x" * 120, "start_ms": 0, "end_ms": 300, "slot": "hook"}], None) == [("x" * 120 + " ", 0, 300, False)]   # Latin never splits
