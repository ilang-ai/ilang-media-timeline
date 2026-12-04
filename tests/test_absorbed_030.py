"""0.3.0: RULE facts (a claim line with a source and a locator for every number the clip says or shows), RULE opening
(the first shot is the hook; the first word within one second), the {{shown|spoken}} respelling (captions show one form,
the voice says the other, one word in the timeline), and the contact sheet beside the series root."""
import io
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import aligner, blueprint, canon, compositor, engine, series, sheet  # noqa: E402

BP = os.path.join(ROOT, "examples", "demo-vertical", "blueprint.ilang.md")
SPEC = os.environ.get("IMT_SPEC", os.path.join(os.path.dirname(ROOT), "ilang-spec"))
VEC = canon.parse_vector("int=0.90,cap=0.90,csq=0.90,rel=0.90,cer=0.90,aut=0.90,rev=0.90,evd=0.90,sov=0.90,ine=0.90,ext=0.90")


def _text(script: str, extra: str = "", first_shot_slot: str = "hook") -> str:
    base = io.open(BP, encoding="utf-8", newline="").read()
    base = base.replace(base[base.index('::FACT{script|'):base.index("\n", base.index('::FACT{script|'))],
                        '::FACT{script|lang:en|voice:@VOICE_EN|value:"%s"|conf:confirmed}' % script)
    base = base.replace("hook: take=@TAKE_HOOK from=hook to=hook", "hook: take=@TAKE_HOOK from=%s to=%s" % (first_shot_slot, first_shot_slot))
    if extra:
        base = base.replace("::LIST{@TRACK_SHOTS}", extra + "\n::LIST{@TRACK_SHOTS}")
    blueprint.parse_text(base)                                 # the text parses before a test reads anything from it
    return base


def _bp(script: str, extra: str = "", first_shot_slot: str = "hook") -> blueprint.Blueprint:
    bp = blueprint.parse_text(_text(script, extra, first_shot_slot))
    return blueprint.apply_variant(bp, {"id": "sync"})      # the voice take's dlg follows the script, as a variant render does


SCRIPT = "@{hook}Three tools, one brain.@{/hook} @{tiers}Most agents forget you.@{/tiers} @{cta}{{iLang|i lang}} keeps your memory in your hands.@{/cta}"


def test_respelling_shows_one_form_and_says_the_other():
    bp = _bp(SCRIPT)
    assert "i lang keeps" in bp.spoken_text() and "{{" not in bp.spoken_text()
    assert "iLang keeps" in bp.shown_text() and bp.slots_shown()["cta"].startswith("iLang keeps")
    assert bp.slots()["cta"].startswith("{{iLang|i lang}}")                       # a proposal keeps the respelling as written
    toks = bp.tokens()
    cta = [t for t in toks if t[1] == "cta"]
    assert cta[0] == ("iLang", "cta", "i lang") and cta[1] == ("keeps", "cta", None)
    assert bp.words()[len(toks) - len(cta)] == ("iLang", "cta")
    assert not [f for f in blueprint.check(bp) if "dlg" in f]                      # the voice take says the spoken form


def test_attach_slots_merges_the_pieces_of_a_respelled_token(tmp_path):
    bp = _bp(SCRIPT)
    syn = aligner.synthesize_synthetic(bp.spoken_text(), os.path.join(str(tmp_path), "v.wav"))
    spoken = [w.text for w in syn.words]
    assert "i" in spoken and "lang" in spoken                                     # the synthesizer spoke two pieces
    words = aligner.attach_slots(syn.words, bp.tokens())
    merged = [w for w in words if w.text == "iLang"]
    assert len(merged) == 1 and merged[0].slot == "cta"
    i, lang = [w for w in syn.words if w.text == "i"][0], [w for w in syn.words if w.text == "lang"][0]
    assert merged[0].start_ms == i.start_ms and merged[0].end_ms == lang.end_ms    # one word from the first piece to the last
    assert len(words) == len(syn.words) - 1
    plain = aligner.attach_slots(syn.words, bp.words())                           # pairs still work: no merge, every piece a word
    assert len(plain) == len(syn.words) and all(w.slot for w in plain if w.text in ("i", "lang"))
    tl = aligner.build_timeline(syn, words, bp.shots, bp.overlays)
    assert any(w["text"] == "iLang" for line in tl["karaoke"] for w in line["words"])


def test_facts_rule_wants_a_source_and_a_locator_for_every_number():
    bp = _bp("@{hook}57.8% stayed, 12.8% left.@{/hook} @{tiers}One point each.@{/tiers} @{cta}iLang.@{/cta}")
    f = blueprint.check(bp)
    assert any("'57.8%'" in x and "fact without a source" in x for x in f) and any("'12.8%'" in x for x in f)
    claims = ('::FACT{claim_stay|says:"57.8% stayed past the first swipe"|source:"the platform retention report"|locator:"episode 3, first-second column"|conf:confirmed}\n'
              '::FACT{claim_leave|says:"12.8% left"|source:"the same report"|locator:"episode 1"|conf:confirmed}')
    bp2 = _bp("@{hook}57.8% stayed, 12.8% left.@{/hook} @{tiers}One point each.@{/tiers} @{cta}iLang.@{/cta}", claims)
    assert len(bp2.claims) == 2 and bp2.claims[0]["locator"] == "episode 3, first-second column"
    assert not [x for x in blueprint.check(bp2) if "fact" in x or "claim" in x]
    bp3 = _bp("@{hook}57.8% stayed.@{/hook} @{tiers}One point each.@{/tiers} @{cta}iLang.@{/cta}", claims.replace('|locator:"episode 1"', '|locator:""'))
    f3 = blueprint.check(bp3)
    assert any("claim_leave: source and locator are both required" in x for x in f3)
    assert any("claim_leave says" in x and "stale" in x for x in f3)              # 12.8% is claimed but no longer said
    assert blueprint.fact_tokens("in 2026-12-04 at 10:00, 1,819 people, 57.8%, v2") == ["2026-12-04", "10:00", "1,819", "57.8%", "2"]
    assert blueprint.fact_tokens("三个工具，一个大脑") == []                         # a numeral in words is a word


def test_numbers_on_cards_need_a_claim_too():
    bp = _bp(SCRIPT)
    bp = blueprint.apply_variant(bp, {"id": "n", "takes": {"@TAKE_HOOK": {"txt": "3 tools"}}})
    assert any("'3'" in x for x in blueprint.check(bp))


def test_opening_rule_in_the_blueprint_and_at_render_time():
    bp = _bp(SCRIPT, first_shot_slot="tiers")
    assert any("the opening shot hook starts at slot tiers" in x and "RULE opening" in x for x in blueprint.check(bp))
    assert not [x for x in blueprint.check(_bp(SCRIPT)) if "opening" in x]
    late = [aligner.Word(0, "Three", 1200, 1500, "hook"), aligner.Word(1, "tools", 1500, 1800, "hook")]
    msg = aligner.opening_late(late)
    assert msg and "1200 ms" in msg and "'Three'" in msg and "RULE opening" in msg
    assert aligner.opening_late([aligner.Word(0, "Three", 900, 1200, "hook")]) is None
    assert aligner.opening_late([]) is None


def test_the_series_document_carries_the_claims(tmp_path):
    S = series.Series.open_or_create(str(tmp_path / "T-030"), "T-030", [], "x")
    v1 = series.Version("v1", "cut", "v1-cut.mp4", "[GEN:@VID|sbj=x]=>[WRIT:@LOCAL|path=series/T-030/v1-cut.mp4]", canon.judge(VEC, 0.86, "t"), {"fmt": "mp4"},
                        claims=[{"name": "stay", "says": "57.8% stayed", "source": "the platform report (2026)", "locator": "episode 3, table 2"}])
    S.versions.append(v1)
    doc = S.render_document()
    assert "::FACT{v1_claim_stay|says:57.8%_stayed|source:the_platform_report_(2026)|locator:episode_3,_table_2|by:author|conf:confirmed}" in doc
    S.save()
    again = series.Series.load(str(tmp_path / "T-030"))
    assert again.get("v1").claims[0]["locator"] == "episode 3, table 2"
    assert series.claim_name("first second!") == "first_second"
    if os.path.isfile(os.path.join(SPEC, "ilang_grammar_validator.py")):
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SPEC, "ilang_grammar_validator.py"), "--lint", S.doc_path, "--strict"],
                           capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout[-600:]


def test_shorten_hook_keeps_a_respelling_whole():
    assert engine.shorten_hook("{{iLang|i lang}} keeps your memory in your hands today") == "{{iLang|i lang}} keeps your memory."


def test_contact_sheet_frames_name_the_slot_and_the_word():
    tl = {"duration_ms": 5000, "slots": {"hook": [100, 2000], "cta": [2000, 4600]}, "shots": [{"name": "hook", "start_ms": 0, "end_ms": 2000}, {"name": "cta", "start_ms": 2000, "end_ms": 5000}],
          "overlays": [{"name": "badge", "start_ms": 2000, "end_ms": 4600}], "words": [{"text": "Three", "start_ms": 100, "end_ms": 600}, {"text": "iLang", "start_ms": 2000, "end_ms": 2600}]}
    times = sheet.frame_times(tl, 2000)
    assert times == [0, 100, 2000, 4000, 4600, 4800]
    assert sheet._at(tl, 150) == ("hook", "Three", "hook") and sheet._at(tl, 2100) == ("cta", "iLang", "cta") and sheet._at(tl, 4700) == ("", "", "cta")
    assert sheet._timecode(65432) == "01:05.432"


def test_contact_sheet_of_a_rendered_cut(tmp_path):
    try:
        compositor.ffmpeg(); compositor.ffprobe()
    except compositor.ToolMissing as e:
        pytest.skip(str(e))
    root = str(tmp_path / "series")
    r = engine.render(BP, "SHEET-001", root=root, tts="synthetic", cards="pillow", cache_root=str(tmp_path / "cache"))
    assert r.first_word_ms <= aligner.OPENING_MS and r.claims == 0
    rec = json.load(io.open(os.path.join(r.folder, "render_v1.json"), encoding="utf-8"))
    assert rec["first_word_ms"] == r.first_word_ms and rec["claims"] == 0
    out = sheet.contact_sheet(r.folder)
    assert out["version"] == "v1" and out["count"] >= 4 and os.path.isfile(out["sheet"]) and os.path.isfile(out["index"])
    assert os.path.normcase(os.path.dirname(out["sheet"])) == os.path.normcase(os.path.join(str(tmp_path), "review", "SHEET-001"))
    assert sorted(f for f in os.listdir(r.folder) if f.endswith(".png") and "sheet" in f) == []       # nothing lands in the series folder
    idx = json.load(io.open(out["index"], encoding="utf-8"))
    assert idx["frames"][0]["ms"] == 0 and any(f["slot"] == "hook" for f in idx["frames"])
    from PIL import Image
    assert Image.open(out["sheet"]).size[0] > 270


def test_pillow_cards_wrap_mixed_scripts_by_columns_and_keep_closing_marks():
    from ilang_media_timeline import providers

    def cols(s):
        return sum(2 if providers.has_cjk(c) else 1 for c in s)

    lines = providers._wrap("iLang 把记忆放在你手里。", 12)       # "iLang 把记忆放在你手里。"
    assert len(lines) >= 2 and all(cols(l) <= 13 for l in lines) and not any(l[0] == "。" for l in lines)
    assert "".join(lines).replace(" ", "") == "iLang把记忆放在你手里。"      # nothing lost
    lines = providers._wrap("三个工具，一个大脑。", 16)              # "三个工具，一个大脑。"
    assert lines[-1].endswith("。") and not any(l.startswith(("。", "，")) for l in lines)
    assert providers._wrap("three tools one brain", 10) == ["three", "tools one", "brain"]                 # the Latin path is unchanged


# ---------------------------------------------------------------- regressions of the 2026-12-04 review (wf_e4e59e2b-272)
def test_a_respelling_is_its_own_token_after_a_bracket_a_quote_or_inside_cjk():
    for script, shown, spoken in (("@{hook}Try ({{iLang|i lang}}) today.@{/hook} @{tiers}One.@{/tiers} @{cta}Go.@{/cta}", "iLang", "i lang"),
                                  ("@{hook}Say '{{iLang|i lang}}' once.@{/hook} @{tiers}One.@{/tiers} @{cta}Go.@{/cta}", "iLang", "i lang"),
                                  ("@{hook}¿{{iLang|i lang}} te recuerda?@{/hook} @{tiers}Uno.@{/tiers} @{cta}Ya.@{/cta}", "iLang", "i lang")):
        bp = _bp(script)
        assert (shown, "hook", spoken) in bp.tokens(), bp.tokens()
        assert not any("{" in w or "}" in w for w, _ in bp.words())
    zh = _bp("@{hook}用{{iLang|艾朗}}记住你。@{/hook} @{tiers}一。@{/tiers} @{cta}好。@{/cta}")
    assert zh.tokens()[:3] == [("用", "hook", None), ("iLang", "hook", "艾朗"), ("记住你。", "hook", None)]
    words = [aligner.Word(0, "用", 0, 100), aligner.Word(1, "艾朗", 100, 300), aligner.Word(2, "记住", 300, 500), aligner.Word(3, "你", 500, 600)]
    out = aligner.attach_slots(words, zh.tokens())
    assert [w.text for w in out] == ["用", "iLang", "记住", "你"] and out[1].start_ms == 100 and out[1].end_ms == 300


def test_a_malformed_respelling_is_a_finding():
    bp = _bp("@{hook}Three tools.@{/hook} @{tiers}One.@{/tiers} @{cta}{{iLang}} remembers.@{/cta}")
    assert any("not a respelling" in f for f in blueprint.check(bp))


def test_facts_compare_whole_tokens_not_substrings():
    claim = '::FACT{claim_year|says:"launched in 2026"|source:"the launch post"|locator:"first line"|conf:confirmed}'
    bp = _bp("@{hook}Version 2 launched in 2026.@{/hook} @{tiers}One.@{/tiers} @{cta}Go.@{/cta}", claim)
    assert any("fact without a source: '2'" in f for f in blueprint.check(bp))
    stale = '::FACT{claim_three|says:"3 tools"|source:"the product page"|locator:"header"|conf:confirmed}\n' + claim
    bp2 = _bp("@{hook}Three tools, launched in 2026.@{/hook} @{tiers}One.@{/tiers} @{cta}Go.@{/cta}", stale)
    assert any("claim_three says" in f and "stale" in f for f in blueprint.check(bp2))
    assert blueprint.fact_tokens("３个工具") == []                     # a full-width digit is not an ASCII number


def test_a_placeholder_is_not_a_source():
    line = '::FACT{claim_x|says:"57.8%"|source:"<the primary record>"|locator:"<page, table or timestamp>"|conf:confirmed}'
    bp = _bp("@{hook}57.8% stayed.@{/hook} @{tiers}One.@{/tiers} @{cta}Go.@{/cta}", line)
    assert any("claim_x: source and locator are both required" in f for f in blueprint.check(bp))


def test_the_spoken_half_and_a_printed_sbj_are_said_too():
    bp = _bp("@{hook}Three tools.@{/hook} @{tiers}{{thirty percent|30%}} stay.@{/tiers} @{cta}Go.@{/cta}")
    assert any("'30%'" in f for f in blueprint.check(bp))
    bp2 = blueprint.apply_variant(_bp(SCRIPT), {"id": "s", "takes": {"@TAKE_HOOK": {"sbj": "episode 3 opener"}}})
    assert any("'3'" in f for f in blueprint.check(bp2))
    from ilang_media_timeline import providers
    assert providers.template_prints("hook_banner", "sbj") and not providers.template_prints("badge", "sbj")


def test_a_claim_value_never_starts_an_entity(tmp_path):
    S = series.Series.open_or_create(str(tmp_path / "T-031"), "T-031", [], "x")
    S.versions.append(series.Version("v1", "cut", "v1-cut.mp4", "[GEN:@VID|sbj=x]=>[WRIT:@LOCAL|path=series/T-031/v1-cut.mp4]", canon.judge(VEC, 0.86, "t"),
                                     {"fmt": "mp4"}, claims=[{"name": "post", "says": "57.8% stayed", "source": "@someone on X", "locator": "post of 2026-12-01"}]))
    doc = S.render_document()
    assert "source:at_someone_on_X" in doc and "|source:@" not in doc
    S.save()
    if os.path.isfile(os.path.join(SPEC, "ilang_grammar_validator.py")):
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SPEC, "ilang_grammar_validator.py"), "--lint", S.doc_path, "--strict"],
                           capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout[-600:]


def test_a_proposal_shows_the_shown_form_and_drops_the_claims_it_no_longer_says(tmp_path):
    bp = _bp("@{hook}{{iLang|i lang}} keeps your memory in your hands today, friend.@{/hook} @{tiers}One.@{/tiers} @{cta}Go.@{/cta}")
    nb, moves, _ = engine.propose(bp, "too slow")
    hook_take = next(s.take for s in bp.shots if s.start_slot == "hook")
    assert "{{" not in nb.takes[hook_take].gen.keys["txt"] and nb.takes[hook_take].gen.keys["txt"].startswith("iLang keeps")
    claims = ('::FACT{claim_stay|says:"57.8% stayed"|source:"the report"|locator:"table 2"|conf:confirmed}\n'
              '::FACT{claim_leave|says:"12.8% left"|source:"the report"|locator:"table 3"|conf:confirmed}')
    text = _text("@{hook}57.8% stayed, 12.8% left.@{/hook} @{tiers}One point each.@{/tiers} @{cta}Go.@{/cta}", claims)
    bp2 = blueprint.apply_variant(blueprint.parse_text(text), {"id": "sync"})
    assert not [f for f in blueprint.check(bp2) if "fact" in f or "claim" in f]
    nb2, moves2, _ = engine.propose(bp2, "too slow")
    assert [c["name"] for c in nb2.claims] == ["stay"] and "claim_leave" in moves2["claims"]
    out = engine.write_blueprint(nb2, text, str(tmp_path / "v2.ilang.md"))
    written = io.open(out, encoding="utf-8").read()
    assert "claim_stay" in written and "claim_leave" not in written
    again = blueprint.apply_variant(blueprint.parse(out), {"id": "sync"})
    assert not [f for f in blueprint.check(again) if "fact" in f or "claim" in f]


def test_bgm_assembles(tmp_path):
    try:
        compositor.ffmpeg(); compositor.ffprobe()
    except compositor.ToolMissing as e:
        pytest.skip(str(e))
    bgm = aligner.synthesize_synthetic("la la la la la la la la la la la la la la la la la la la la", str(tmp_path / "bgm.wav")).audio_path
    r = engine.render(BP, "BGM-001", root=str(tmp_path / "series"), tts="synthetic", cards="pillow", cache_root=str(tmp_path / "cache"), bgm=bgm)
    assert r.delivered.get("audio") == "yes" and r.delivered.get("acodec") == "aac"
