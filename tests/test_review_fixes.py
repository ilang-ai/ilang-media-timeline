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


# ------------------------------------------------------------------ round 2: the six partially fixed items

def test_judge_reason_and_take_reason_refuse_cdata_terminator():
    with pytest.raises(ValueError):
        canon.judge(VEC, 0.86, "fine ]]> words")
    bp = blueprint.parse(BP)
    bad = copy.deepcopy(bp)
    bad.takes["@TAKE_HOOK"].meta["reason"] = "a ]]> b"
    assert any("reason holds ]]>" in f for f in blueprint.check(bad))


def test_render_result_and_fanout_lines_state_the_seal():
    import dataclasses
    assert "chain" in [f.name for f in dataclasses.fields(engine.RenderResult)]
    from ilang_media_timeline import cli
    assert "unsigned" in cli.chain_sentence({"c2patool": False, "cut": "xmp-sidecar"})
    assert "C2PA" in cli.chain_sentence({"c2patool": True, "cut": "xmp-sidecar"})
    assert "MC-CX-001" in cli.chain_sentence({})


def test_read_line_follows_the_root_and_inspect_reads_the_writ_path_back(tmp_path):
    S = series.Series.open_or_create(str(tmp_path / "T-005"), "T-005", [], "x")
    assert "[READ:@LOCAL|path=series/T-005/]" in S.render_document()
    S.read_path = "C:/elsewhere/out/T-005/"
    assert "[READ:@LOCAL|path=C:/elsewhere/out/T-005/]" in S.render_document()
    S.save()
    assert series.Series.load(str(tmp_path / "T-005")).read_path == "C:/elsewhere/out/T-005/"
    # a version whose sealed WRIT path names another folder is read back as not ok
    p = tmp_path / "T-005" / "v1-cut.mp4"
    p.write_bytes(b"not a video")
    v = series.Version("v1", "cut", "v1-cut.mp4", "[GEN:@VID|sbj=x]=>[WRIT:@LOCAL|path=series/OTHER/v1-cut.mp4]", canon.judge(VEC, 0.86, "t"), {"fmt": "mp4"})
    chain.seal(str(p), v.payload(), prefer_c2pa=False)
    S.versions.append(v)
    row = S.inspect()[0]
    assert row["ok"] is False and "does not name" in row["reason"]
    v.gen_line = "[GEN:@VID|sbj=x]=>[WRIT:@LOCAL|path=C:/elsewhere/out/T-005/v1-cut.mp4]"
    chain.seal(str(p), v.payload(), prefer_c2pa=False)
    assert S.inspect()[0]["ok"] is True


def test_evolve_refuses_a_blueprint_the_cut_was_not_rendered_from(tmp_path):
    bp = blueprint.parse(BP)
    folder = str(tmp_path / "series" / "T-006")
    S = series.Series.open_or_create(folder, "T-006", [], "x")
    keys = dict(bp.cut().gen.keys)
    keys["sbj"] = "a different subject"
    line = canon.format_gen("@VID", keys, "series/T-006/v1-cut.mp4")
    cut = series.Version("v1", "cut", "v1-cut.mp4", line, canon.judge(VEC, 0.86, "t"), {"fmt": "mp4"}, take_id=bp.cut().id, blueprint=BP)
    S.versions.append(cut)
    S.verdict("v1", "rejected", "too slow")
    S.save()
    with pytest.raises(engine.EngineError) as e:
        engine.evolve(folder)
    assert "sealed GEN keys differ" in str(e.value) and "sbj" in str(e.value)
    # the same cut with its variant recorded evolves: the variant is re-applied before the comparison
    S.get("v1").variant = {"id": "other", "takes": {bp.cut().id: {"sbj": "a different subject"}}}
    S.save()
    S2 = series.Series.load(folder)
    assert S2.get("v1").variant["id"] == "other"
    r = engine.evolve(folder)
    assert r["mode"] == "M3" and os.path.isfile(r["proposal"])
    assert engine.sealed_drift(S2, S2.get("v1"), blueprint.apply_variant(bp, S2.get("v1").variant)) == []


def test_card_key_follows_the_renderer_that_ran_and_the_voice_note_follows_this_run(tmp_path, monkeypatch):
    """A Playwright request that falls back to Pillow stores the PNGs under the Pillow key; a synthetic voice served from
    the cache carries this run's note, not the note of the run that stored it."""
    root, cache_root = str(tmp_path / "series"), str(tmp_path / "cache")
    bp = blueprint.parse(BP)
    monkeypatch.setattr(providers, "playwright_available", lambda: True)
    real = providers.render_cards

    def pillow_only(jobs, prefer="playwright"):
        paths, provider_id, _ = real(jobs, prefer="pillow")
        return paths, provider_id, "browser missing in the test; Pillow drew the cards"
    monkeypatch.setattr(providers, "render_cards", pillow_only)
    r1 = engine.render(BP, "K-001", root=root, tts="synthetic", cards="playwright", cache_root=cache_root)
    assert r1.card_provider == "mode0-pillow-card" and "Pillow drew" in r1.card_note and "Pillow" not in r1.tts_note
    S = series.Series.load(os.path.join(root, "K-001"))
    for v in S.versions:
        if v.kind == "take" and v.take_id in bp.takes and bp.takes[v.take_id].kind == "card":
            assert v.key == engine.card_key(bp, bp.takes[v.take_id], "mode0-pillow-card"), v.id
            assert v.key != engine.card_key(bp, bp.takes[v.take_id], "mode0-html-card")
    assert r1.tts_mode == "synthetic" and "by request" in r1.tts_note
    # poison the stored note as an auto-run fallback would have written it; a --tts synthetic run must not copy it
    import glob
    import json as _json
    for meta_path in glob.glob(os.path.join(cache_root, "*", "meta.json")):
        m = _json.load(io.open(meta_path, encoding="utf-8"))
        if m.get("tts_mode") == "synthetic":
            m["note"] = "edge-tts unavailable (stale); synthetic tone-burst audio stands in, tts_mode synthetic"
            io.open(meta_path, "w", encoding="utf-8").write(_json.dumps(m))
    r2 = engine.render(BP, "K-002", root=root, tts="synthetic", cards="pillow", cache_root=cache_root)
    assert r2.cache["cache_hits"] >= 1 and "stale" not in r2.tts_note and "by request" in r2.tts_note
    assert r2.chain == {"c2patool": bool(chain.c2patool_path()), "cut": "xmp-sidecar"}
    S2 = series.Series.load(os.path.join(root, "K-002"))
    assert S2.read_path and S2.read_path.endswith("/K-002/") and all(row["ok"] for row in S2.inspect())


# ------------------------------------------------------------------ round 2: the diff findings that survived two refuters

def test_pending_with_change_words_are_kept_and_read_as_a_change(tmp_path):
    S = series.Series.open_or_create(str(tmp_path / "T-007"), "T-007", [], "x")
    v1 = _cut("v1")
    v1.date = "2026-11-30"
    S.versions.append(v1)
    S.verdict("v1", "pending", "make the hook bluer first")
    assert S.get("v1").reading.startswith("the_owner_asked_for_a_change_before_deciding")
    S.verdict("v1", "approved", "good now")
    doc = S.render_document()
    assert '::DECIDE{@OWNER}{what:pending|why:"make the hook bluer first"|context:v1_2026-11-30}' in doc
    assert '::DECIDE{@OWNER}{what:approved|why:"good now"|context:v1_2026-11-30}' in doc
    assert doc.index('why:"make the hook bluer first"') < doc.index('why:"good now"') < doc.index("::FACT{reading_v1|")
    S.save()
    again = series.Series.load(str(tmp_path / "T-007"))
    assert again.get("v1").earlier == [("pending", "make the hook bluer first")] and again.get("v1").what == "approved"
    S2 = series.Series.open_or_create(str(tmp_path / "T-008"), "T-008", [], "x")
    S2.versions.append(_cut("v1"))
    S2.verdict("v1", "rejected", "too slow")
    assert S2.get("v1").reading.startswith("the_rejection_followed_the_owner's_words")


def test_corrupt_series_index_is_a_series_error(tmp_path):
    d = tmp_path / "T-009"
    d.mkdir()
    (d / "_series.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(series.SeriesError):
        series.Series.load(str(d))
    (d / "_series.json").write_text('{"id": "T-009"}', encoding="utf-8")
    with pytest.raises(series.SeriesError):
        series.Series.load(str(d))


def test_evolve_exit_follows_the_mode_and_failures_cover_more_types():
    import subprocess as sp
    from ilang_media_timeline import cli
    assert [cli.evolve_exit(m) for m in ("M1", "M2", "M3", "M4", "M5", "M6")] == [0, 0, 0, 0, 1, 1]
    assert all(issubclass(t, cli.FAILURES) for t in (KeyError, StopIteration, sp.TimeoutExpired, json.JSONDecodeError))


def test_every_owner_answer_enters_the_ledger_and_a_rendered_proposal_is_never_overwritten(tmp_path):
    bp = blueprint.parse(BP)
    folder = str(tmp_path / "series" / "T-010")
    S = series.Series.open_or_create(folder, "T-010", [], "x")
    S.versions.append(series.Version("v1", "cut", "v1-cut.mp4", canon.format_gen("@VID", bp.cut().gen.keys, "series/T-010/v1-cut.mp4"),
                                     canon.judge(VEC, 0.86, "t"), {"fmt": "mp4"}, take_id=bp.cut().id, blueprint=BP))
    S.verdict("v1", "pending", "hook is too slow, make it faster first")
    S.save()
    r1 = engine.evolve(folder)
    assert r1["mode"] == "M3"
    S = series.Series.load(folder)
    S.verdict("v1", "rejected", "still too slow and the contrast is weak")
    S.save()
    r2 = engine.evolve(folder)
    rows = series.Ledger(os.path.join(folder, "dna3_lessons.jsonl")).rows()
    assert [r["owner_words"] for r in rows] == ["hook is too slow, make it faster first", "still too slow and the contrast is weak"]
    # v2 rendered from the proposal: evolving v1 again must not rewrite v2's blueprint
    S = series.Series.load(folder)
    S.versions.append(series.Version("v2", "cut", "v2-cut.mp4", canon.format_gen("@VID", bp.cut().gen.keys, "series/T-010/v2-cut.mp4"),
                                     canon.judge(VEC, 0.86, "t"), {"fmt": "mp4"}, take_id=bp.cut().id, blueprint=os.path.abspath(r2["proposal"])))
    S.save()
    with pytest.raises(engine.EngineError) as e:
        engine.evolve(folder, cut_version="v1")
    assert "rendered from" in str(e.value) and "v2" in str(e.value)


def test_render_refuses_a_bad_id_before_any_folder_and_parks_a_failed_first_render(tmp_path, monkeypatch):
    root = str(tmp_path / "out" / "series")
    with pytest.raises(series.SeriesError):
        engine.render(BP, "bad_id", root=root, tts="synthetic", cards="pillow", cache_root=str(tmp_path / "cache"))
    assert not os.path.exists(os.path.join(root, "bad_id"))

    def boom(*a, **k):
        raise RuntimeError("ffmpeg stood in for a crash")
    monkeypatch.setattr(compositor, "assemble", boom)
    with pytest.raises(RuntimeError) as e:
        engine.render(BP, "P-001", root=root, tts="synthetic", cards="pillow", cache_root=str(tmp_path / "cache"))
    assert "moved to" in str(e.value)
    assert not os.path.exists(os.path.join(root, "P-001")) and os.listdir(root) == []
    parked = os.path.join(str(tmp_path / "out"), "failed", "P-001")
    rows = series.Ledger(os.path.join(parked, "dna3_lessons.jsonl")).rows()
    assert rows and rows[0]["kind"] == "failed_render" and "stood in for a crash" in rows[0]["logic"]


def test_blueprint_check_needs_a_voice_take_and_rsl_tiers_may_hold_spaces():
    bp = blueprint.parse(BP)
    bad = copy.deepcopy(bp)
    vid = next(t.id for t in bad.takes.values() if t.kind == "voice")
    del bad.takes[vid]
    assert any("no voice take" in f for f in blueprint.check(bad))
    assert not canon.check_values({"rsl": "4K UHD"}) and not canon.check_values({"rsl": "2.7K"}) and canon.check_values({"rsl": "0x10"})


def test_fanout_refuses_variants_that_share_a_folder(tmp_path):
    p = tmp_path / "variants.json"
    p.write_text(json.dumps({"variants": [{"id": "variant_a", "slots": {"hook": "A."}}, {"id": "variant-a", "slots": {"hook": "B."}}]}), encoding="utf-8")
    with pytest.raises(engine.EngineError) as e:
        engine.fanout(BP, str(p), "F-001", root=str(tmp_path / "series"), tts="synthetic", cards="pillow", cache_root=str(tmp_path / "cache"))
    assert "share the series folder" in str(e.value) and not os.path.exists(str(tmp_path / "series"))


def test_demo_variant_label_matches_the_record():
    v = blueprint.load_variants(os.path.join(ROOT, "examples", "demo-vertical", "variants.json"))
    assert "re-synthesized" in v[0]["label"] and "three unchanged cards" in v[0]["label"]


def test_the_gate_ships_inside_the_package_and_matches_the_repository_copy():
    import ilang_media_timeline
    packaged = os.path.join(os.path.dirname(ilang_media_timeline.__file__), "check_series.py")
    assert os.path.isfile(packaged)
    assert io.open(packaged, "rb").read() == io.open(os.path.join(ROOT, "tools", "check_series.py"), "rb").read()
    src = io.open(os.path.join(ROOT, "src", "ilang_media_timeline", "series.py"), encoding="utf-8").read()
    assert 'os.path.dirname(os.path.abspath(__file__)), "check_series.py"' in src and '"tools", "check_series.py"' not in src
