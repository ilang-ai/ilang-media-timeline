"""Stage 4: the series document has the MEDIA-CHAIN 1.2 shape and passes the gate; verdicts are the owner's words and
never change; a rejection yields a reading that the next verdict settles; evolve proposes key moves, records the lesson,
and refuses (M6) a proposal that repeats a recorded logical error. The render here uses the synthetic voice and the
Pillow cards so the test needs no network; FFmpeg is required (skipped without it)."""
import io
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import blueprint, canon, chain, compositor, engine, series  # noqa: E402

BP = os.path.join(ROOT, "examples", "demo-vertical", "blueprint.ilang.md")
SPEC = os.environ.get("IMT_SPEC", os.path.join(os.path.dirname(ROOT), "ilang-spec"))


def _spec():
    if not os.path.isfile(os.path.join(SPEC, "ilang_grammar_validator.py")):
        pytest.skip("no ilang-spec checkout at %s" % SPEC)
    return SPEC


def _ffmpeg():
    try:
        compositor.ffmpeg(); compositor.ffprobe()
    except compositor.ToolMissing as e:
        pytest.skip(str(e))


def test_series_document_shape_and_verdict_rules(tmp_path):
    spec = _spec()
    bp = blueprint.parse(BP)
    folder = os.path.join(str(tmp_path), "series", "T-001")
    os.makedirs(folder)
    S = series.Series.open_or_create(folder, "T-001", engine.preset_lines(bp), "a clip")
    from PIL import Image
    Image.new("RGBA", (8, 8), (1, 2, 3, 255)).save(os.path.join(folder, "v1a-hook.png"))
    j = canon.judge(bp.judge_vector, bp.judge_conf, bp.judge_reason)
    gen = canon.format_gen("@IMG", {"ref": "@LOOK_DARK", "sbj": "opening card", "txt": "Hi", "sed": "1"}, "series/T-001/v1a-hook.png")
    chain.seal(os.path.join(folder, "v1a-hook.png"), chain.payload_bytes(gen, j.lines()))
    S.versions.append(series.Version("v1a", "take", "v1a-hook.png", gen, j, compositor.probe(os.path.join(folder, "v1a-hook.png")), take_id="@TAKE_HOOK"))
    cut_file = os.path.join(folder, "v1-cut.mp4")
    io.open(cut_file, "wb").write(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32)
    gen_cut = canon.format_gen("@VID", {"ref": "@LOOK_DARK", "sbj": "the clip", "dur": "3", "fps": "30", "sed": "1"}, "series/T-001/v1-cut.mp4")
    chain.seal(cut_file, chain.payload_bytes(gen_cut, j.lines()), prefer_c2pa=False)
    S.versions.append(series.Version("v1", "cut", "v1-cut.mp4", gen_cut, j, {"fmt": "mp4"}, parents=["v1a"], timeline_file="timeline_v1.json"))
    S.save()
    text = io.open(S.doc_path, encoding="utf-8", newline="").read()
    assert "\r" not in text and text.split("\n")[1].startswith("[TYPE:media_chain_series][ID:T-001]")
    assert "::STATE{@CREDIT, author:iLang Inc." in text and "::STATE{@LOOK_DARK" in text
    assert "::FACT{v1a_payload|file:v1a-hook.png|assertion:ai.ilang.chain|conf:confirmed}" in text
    assert "::FACT{v1_parents|takes:v1a|timeline:timeline_v1.json|by:agent|conf:confirmed}" in text
    assert '::DECIDE{@OWNER}{what:pending|why:"pending"|context:v1_' in text
    code, out = S.gate(spec)
    assert code == 0, out                                                  # strict grammar + check_series on a pending series
    # the owner's words, as typed; a second verdict on the same version is refused
    S.verdict("v1", "rejected", "Opening hook is too slow and caption contrast is weak")
    with pytest.raises(series.SeriesError):
        S.verdict("v1", "approved", "changed my mind")
    with pytest.raises(series.SeriesError):
        S.verdict("v1a", "approved", 'no "quotes" please')
    v1 = S.get("v1")
    assert v1.reading and v1.reading.startswith("the_rejection_followed_the_owner's_words") and "pal" in v1.reading and "sed" in v1.reading
    S.save()
    text = io.open(S.doc_path, encoding="utf-8").read()
    assert '::DECIDE{@OWNER}{what:rejected|why:"Opening hook is too slow and caption contrast is weak"|context:v1_' in text
    assert "::FACT{reading_v1|value:" in text
    assert S.gate(spec)[0] == 0
    # a reloaded series is the same series
    S2 = series.Series.load(folder)
    assert S2.get("v1").why == "Opening hook is too slow and caption contrast is weak" and S2.get("v1a").payload() == S.get("v1a").payload()
    rows = S2.inspect()
    assert all(r["ok"] for r in rows) and rows[1]["how"].startswith("XMP sidecar")


def test_full_evolution_cycle_with_dna3_block(tmp_path):
    spec = _spec()
    _ffmpeg()
    root = str(tmp_path / "series")
    cache_root = str(tmp_path / "cache")
    r1 = engine.render(BP, "E-001", root=root, spec=spec, tts="synthetic", cards="pillow", cache_root=cache_root)
    assert r1.gate_exit == 0, r1.gate_output
    assert r1.cut_version == "v1" and r1.delivered["size"] == "1080x1920" and r1.delivered["audio"] == "yes"
    assert len(r1.take_versions) == 5 and r1.cache["cache_misses"] == 5 and r1.cache["cache_hits"] == 0
    folder = os.path.join(root, "E-001")
    S = series.Series.load(folder)
    S.verdict("v1", "rejected", "Opening hook is too slow and caption contrast is weak")
    S.save()
    ev = engine.evolve(folder, BP)
    assert ev["mode"] == "M3" and set(ev["moves"]) >= {"dlg", "txt", "pal", "sed"}, ev
    assert os.path.isfile(ev["proposal"]) and os.path.isfile(os.path.join(folder, "dna3_lessons.jsonl"))
    lesson = json.loads(io.open(os.path.join(folder, "dna3_lessons.jsonl"), encoding="utf-8").read().splitlines()[0])
    assert lesson["version"] == "v1" and "too slow" in lesson["owner_words"] and lesson["logic"].startswith("assumed that")
    # the proposal is valid canon and keeps the series' shape
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(spec, "ilang_grammar_validator.py"), "--lint", ev["proposal"], "--strict"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-500:]
    nb = blueprint.parse(ev["proposal"])
    assert nb.takes["@TAKE_HOOK"].gen.keys["sed"] == "20261204" and "high contrast" in nb.takes["@TAKE_HOOK"].gen.keys["pal"]
    assert nb.presets["@LOOK_DARK"].fields["pal"] == blueprint.parse(BP).presets["@LOOK_DARK"].fields["pal"]   # what moves goes on the line, the preset stays
    assert len(nb.slots()["hook"].split()) <= 5
    # DNA-3: the same failed logic proposed again is blocked at aut = 0.29 -> M6
    ledger = series.Ledger(os.path.join(folder, "dna3_lessons.jsonl"))
    repeat = ledger.repeats(engine._logic_keys(S, S.get("v1")))
    assert repeat is not None
    vec, mode = series.route_repeat(S.get("v1").judge.vector)
    assert mode == "M6" and vec["aut"] == 0.29
    assert ledger.repeats(engine._logic_keys_from_blueprint(nb)) is None       # the proposal itself is new
    # render v2 from the proposal: the badge and tiers cards are reused, the deltas are written
    r2 = engine.render(ev["proposal"], "E-001", root=root, spec=spec, tts="synthetic", cards="pillow", cache_root=cache_root)
    assert r2.gate_exit == 0, r2.gate_output
    assert r2.cut_version == "v2" and r2.cache["cache_misses"] >= 1       # the owner's words moved the grade of every card: all re-rendered, honestly
    S = series.Series.load(folder)
    v2 = S.get("v2")
    assert v2.delta_keys[0] == "v1" and "take_hook.txt=" in v2.delta_keys[1] and "sed=" in v2.delta_keys[2]
    assert v2.delta_dims == ("v1", "none", "none")
    text = io.open(S.doc_path, encoding="utf-8").read()
    assert "::FACT{delta_v1_v2_keys|from:" in text and "::FACT{delta_v1_v2_dims|from:none|to:none|" in text
    assert text.count("_payload|file:") >= 7                                  # v1: 5 takes + cut; v2: at least the new takes + cut
    S.verdict("v2", "approved", "Faster opening and crisp contrast, ship it")
    S.save()
    text = io.open(S.doc_path, encoding="utf-8").read()
    assert "::FACT{settle_v1|reading:reading_v1|by:the_verdict_on_v2|value:held|conf:confirmed}" in text
    assert S.gate(spec)[0] == 0
    rows = S.inspect()
    assert all(r["ok"] for r in rows), [r for r in rows if not r["ok"]]
    assert engine.evolve(folder, BP)["mode"] == "M1"
