"""Regressions for the defects the 2026-12-03 review pass confirmed: canon value forms, ASCII digits in JUDGE lines, the
series alphabet, verdict words and dates, settle on the third cut, take letters past z, slot alignment under dropped or
split tokens, bnd parsing, the card content key, the CDATA guard, the packaged demo, computed evolve modes, CLI flags."""
import copy
import io
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import aligner, blueprint, canon, chain, compositor, engine, providers, series  # noqa: E402

BP = os.path.join(ROOT, "examples", "demo-vertical", "blueprint.ilang.md")
SPEC = os.environ.get("IMT_SPEC", os.path.join(os.path.dirname(ROOT), "ilang-spec"))
VEC = canon.parse_vector("int=0.90,cap=0.90,csq=0.90,rel=0.90,cer=0.90,aut=0.90,rev=0.90,evd=0.90,sov=0.90,ine=0.90,ext=0.90")


def _cut(vid: str) -> series.Version:
    return series.Version(vid, "cut", vid + "-cut.mp4", "[GEN:@VID|sbj=x]=>[WRIT:@LOCAL|path=series/T/%s-cut.mp4]" % vid,
                          canon.judge(VEC, 0.86, "t"), {"fmt": "mp4"})


def test_canon_value_forms_follow_spec_v41():
    assert canon.check_values({"fps": "0"}) and not canon.check_values({"fps": "30"})            # a positive integer
    assert not canon.check_values({"rsl": "4K"}) and not canon.check_values({"rsl": "1080x1920"})  # a tier string is open
    assert canon.check_values({"rsl": "0x10"})
    assert canon.check_values({"asp": "0:9"}) and not canon.check_values({"asp": "9:16"})
    assert canon.check_values({"sed": "none"}) and not canon.check_values({"sed": "auto"}) and not canon.check_values({"sed": "7"})


def test_judge_block_digits_are_ascii_like_the_validator():
    lines = canon.judge(VEC, 0.86, "x").lines()
    assert canon.parse_judge_block(lines).mode == "M1"
    with pytest.raises(ValueError):
        canon.parse_judge_block([lines[0], lines[1].replace("int=0.90", "int=0.９０"), lines[2], lines[3]])
    with pytest.raises(ValueError):
        canon.parse_judge_block([lines[0], lines[1], lines[2].replace("0.86", "0.٨٧"), lines[3]])


def test_series_id_alphabet_and_variant_ids(tmp_path):
    with pytest.raises(series.SeriesError):
        series.Series.open_or_create(str(tmp_path / "a_b"), "a_b", [], "x")
    assert engine.variant_series_id("demo-vertical-001", "variant_a") == "demo-vertical-001-variant-a"
    assert engine.variant_series_id("X", "es ES") == "X-es-ES"


def test_verdict_words_pending_with_change_and_untouched_date(tmp_path):
    S = series.Series.open_or_create(str(tmp_path / "T-002"), "T-002", [], "x")
    v1 = _cut("v1")
    v1.date = "2026-11-30"
    S.versions.append(v1)
    with pytest.raises(series.SeriesError):
        S.verdict("v1", "rejected", "a | b")                       # a vertical bar cannot live inside the DECIDE body
    S.verdict("v1", "pending", "make the hook bluer first")         # MOTHER step 6: pending with a change
    assert S.get("v1").reading is not None and S.get("v1").what == "pending"
    S.verdict("v1", "approved", "good now")                         # still answerable: pending is not a final verdict
    assert S.get("v1").what == "approved" and S.get("v1").date == "2026-11-30"
    with pytest.raises(series.SeriesError):
        S.verdict("v1", "rejected", "changed my mind")
    assert 'why:"good now"|context:v1_2026-11-30}' in S.render_document()   # the answer replaced the word, not the date


def test_settle_reaches_the_third_cut(tmp_path):
    S = series.Series.open_or_create(str(tmp_path / "T-003"), "T-003", [], "x")
    for vid in ("v1", "v2", "v3"):
        S.versions.append(_cut(vid))
    S.verdict("v1", "rejected", "too slow")
    S.verdict("v2", "rejected", "still slow")
    assert S.get("v2").settle == ("v1", "the_verdict_on_v2", "failed")
    S.verdict("v3", "approved", "good")
    assert S.get("v3").settle == ("v2", "the_verdict_on_v3", "held")
    text = S.render_document()
    assert "::FACT{settle_v1|" in text and "::FACT{settle_v2|" in text


def test_take_letters_beyond_z():
    assert series.take_letters(0) == "a" and series.take_letters(25) == "z"
    assert series.take_letters(26) == "aa" and series.take_letters(27) == "ab" and series.take_letters(52) == "ba"


def test_attach_slots_survives_dropped_and_split_tokens():
    script = [("Three", "hook"), ("tools,", "hook"), ("—", None), ("one", "hook"), ("brain.", "hook"),
              ("Most", "body"), ("agents", "body"), ("forget", "body"), ("state-of-the-art", "body"), ("memory", "cta")]
    spoken = ["Three", "tools", "one", "brain", "Most", "agents", "forget", "state", "of", "the", "art", "memory"]
    words = [aligner.Word(i, w, i * 100, i * 100 + 90) for i, w in enumerate(spoken)]
    out = aligner.attach_slots(words, script)
    assert [w.slot for w in out] == ["hook"] * 4 + ["body"] * 7 + ["cta"]
    # the synthesizer joins two script tokens into one spoken word
    joined = aligner.attach_slots([aligner.Word(0, "Threetools", 0, 90), aligner.Word(1, "one", 100, 190)], script[:4])
    assert [w.slot for w in joined] == ["hook", "hook"]


def test_parse_bnd_and_overlay_position():
    assert compositor.parse_bnd("[0.00,0.00,1.00,0.45]", (1080, 1920)) == (0, 0, 1080, 864)
    assert compositor.parse_bnd("[0px,100px,540px,300px]", (1080, 1920)) == (0, 100, 540, 300)
    assert compositor.overlay_position({"layer": "top"}, (360, 120), (1080, 1920), "[0.50,0.10,1.00,0.20]") == (540, 192)
    assert compositor.overlay_position({"layer": "top"}, (360, 120), (1080, 1920)) == (1080 - 360 - 40, 40)
    with pytest.raises(ValueError):
        compositor.parse_bnd("[1,2,3]", (10, 10))
    with pytest.raises(ValueError):
        compositor.parse_bnd("[0.5,0.5,0.2,0.9]", (10, 10))


def test_card_key_covers_template_and_items(monkeypatch):
    bp = blueprint.parse(BP)
    t = bp.takes["@TAKE_TIERS"]
    k1 = engine.card_key(bp, t, "mode0-html-card")
    t2 = copy.deepcopy(t)
    t2.meta["items"] = str(t.meta.get("items", "")) + ";another line"
    assert engine.card_key(bp, t2, "mode0-html-card") != k1
    monkeypatch.setattr(providers, "template_sha256", lambda name: "0" * 64)
    assert engine.card_key(bp, t, "mode0-html-card") != k1               # a changed template never serves the old PNG


def test_xmp_refused_payload_leaves_no_sidecar(tmp_path):
    p = tmp_path / "a.bin"
    p.write_bytes(b"x")
    with pytest.raises(chain.ChainError):
        chain.xmp_write(str(p), b"a ]]> b")
    assert not os.path.exists(str(p) + ".xmp")


def test_blueprint_check_refuses_cdata_terminator_and_dlg_drift():
    bp = blueprint.parse(BP)
    assert blueprint.check(bp) == []
    v = next(t for t in bp.takes.values() if t.kind == "voice")
    bad = copy.deepcopy(bp)
    bad.takes[v.id].gen = canon.parse_gen(canon.format_gen(v.gen.target, {**v.gen.keys, "dlg": "other words"}, v.gen.path))
    assert any("dlg is not the script" in f for f in blueprint.check(bad))
    bad2 = copy.deepcopy(bp)
    h = bad2.takes["@TAKE_HOOK"]
    h.gen = canon.parse_gen(canon.format_gen(h.gen.target, {**h.gen.keys, "txt": "a ]]> b"}, h.gen.path))
    assert any("]]>" in f for f in blueprint.check(bad2))


def test_packaged_demo_and_templates_match_the_repo_copies():
    for f in os.listdir(os.path.join(ROOT, "examples", "demo-vertical")):
        a = io.open(os.path.join(ROOT, "examples", "demo-vertical", f), "rb").read()
        b = io.open(os.path.join(providers.DEMO, f), "rb").read()
        assert a == b, f
    assert os.path.isfile(os.path.join(providers.TEMPLATES, "hook_banner.html"))
    assert not os.path.isdir(os.path.join(ROOT, "templates"))


def test_evolve_modes_are_computed_and_takes_refused(tmp_path):
    folder = str(tmp_path / "series" / "T-004")
    S = series.Series.open_or_create(folder, "T-004", [], "x")
    S.versions.append(series.Version("v1a", "take", "v1a-hook.png", "[GEN:@IMG|sbj=x]=>[WRIT:@LOCAL|path=p]", canon.judge(VEC, 0.86, "t"), {}, take_id="@TAKE_HOOK"))
    S.versions.append(_cut("v1"))
    S.save()
    r = engine.evolve(folder)
    assert r["mode"] == "M5" and r["vector"]["cer"] == 0.29                # unanswered: the unknown row of MODULE::ROUTING, through f_v5
    with pytest.raises(engine.EngineError):
        engine.evolve(folder, cut_version="v1a")                           # a take has no verdict of its own to evolve from
    S.verdict("v1", "approved", "ok")
    S.save()
    assert engine.evolve(folder)["mode"] == canon.f_v5(VEC)
    vec, mode = series.route_awaiting_owner(VEC)
    assert mode == "M3" and vec["aut"] == 0.54                             # below the STEP-5 gate by 0.01 (BELOW_GATE)
    assert engine.proposals_dir(folder, "T-004") == os.path.join(str(tmp_path), "proposals", "T-004")


def test_failed_render_rows_never_count_as_repeats(tmp_path):
    L = series.Ledger(str(tmp_path / "l.jsonl"))
    L.record_failure("T", "v1", "render", "RuntimeError: ffmpeg failed")
    assert L.rows()[0]["kind"] == "failed_render" and L.repeats({"txt": "x", "pal": "y"}) is None


def test_cli_json_both_positions_and_gate_series_option(tmp_path):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    imt = [sys.executable, "-X", "utf8", "-m", "ilang_media_timeline.cli"]
    r = subprocess.run(imt + ["init", str(tmp_path / "d"), "--id", "X-1", "--json"], capture_output=True, text=True, env=env, cwd=ROOT)
    assert r.returncode == 0 and json.loads(r.stdout)["dir"]
    r = subprocess.run(imt + ["--json", "init", str(tmp_path / "d2"), "--id", "X-2"], capture_output=True, text=True, env=env, cwd=ROOT)
    assert r.returncode == 0 and "[ID:X-2]" in io.open(os.path.join(str(tmp_path), "d2", "blueprint.ilang.md"), encoding="utf-8").read()
    if os.path.isfile(os.path.join(SPEC, "ilang_grammar_validator.py")):
        r = subprocess.run(imt + ["gate", "--spec", SPEC, "--series", str(tmp_path / "nope")], capture_output=True, text=True, env=env, cwd=ROOT)
        assert r.returncode == 2 and "no series index" in r.stderr
