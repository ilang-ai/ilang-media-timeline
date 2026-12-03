"""Stage 2: the blueprint parses and checks, slot cues drive the timeline, the timeline reflows with the words, the cache
keys tell changed takes from unchanged ones."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import aligner, blueprint, cache, canon  # noqa: E402

BP = os.path.join(ROOT, "examples", "demo-vertical", "blueprint.ilang.md")
VARIANTS = os.path.join(ROOT, "examples", "demo-vertical", "variants.json")


def test_demo_blueprint_parses_and_checks_clean():
    bp = blueprint.parse(BP)
    assert bp.header["TYPE"] == "media_blueprint" and bp.lang == "en"
    assert set(bp.slots()) == {"hook", "tiers", "cta"}
    assert [t.id for t in bp.take_list()] == ["@TAKE_HOOK", "@TAKE_TIERS", "@TAKE_CTA", "@TAKE_BADGE", "@TAKE_VOICE"]
    assert bp.cut().gen.target == "@VID" and bp.cut().gen.path == "cut.mp4"
    assert [s.take for s in bp.shots] == ["@TAKE_HOOK", "@TAKE_TIERS", "@TAKE_CTA"] and bp.overlays[0].layer == "top"
    assert bp.voice() == "en-US-GuyNeural"
    assert blueprint.check(bp) == []
    keys = bp.resolved_keys(bp.takes["@TAKE_HOOK"])
    assert keys["asp"] == "9:16" and keys["txt"] == "Three tools, one brain." and keys["pal"].startswith("deep navy")
    words = bp.words()
    assert words[0] == ("Three", "hook") and words[3] == ("brain.", "hook") and words[4][1] == "tiers"
    assert bp.spoken_text().startswith("Three tools, one brain. Most agents")


def test_blueprint_errors_are_named():
    text = open(BP, encoding="utf-8").read()
    with pytest.raises(blueprint.BlueprintError):
        blueprint.parse_text(text.replace("from=hook to=hook", "from=intro to=hook"))
    with pytest.raises(blueprint.BlueprintError):
        blueprint.parse_text(text.replace("::FACT{take_hook|id:@TAKE_HOOK|kind:card|template:hook_banner|conf:confirmed}\n", ""))
    bad = blueprint.parse_text(text.replace("qly:high, fmt:png", "qly:ultra, color:red, fmt:png"))
    findings = blueprint.check(bad)
    assert any("color is neither" in f for f in findings) and any("qly must" in f for f in findings)


def test_variants_apply_and_only_changed_takes_change_key():
    bp = blueprint.parse(BP)
    variants = blueprint.load_variants(VARIANTS)
    a = blueprint.apply_variant(bp, variants[0])
    b = blueprint.apply_variant(bp, variants[1])
    assert a.slots()["hook"] == "One brain, every tool." and a.slots()["cta"] == bp.slots()["cta"]
    assert a.takes["@TAKE_HOOK"].gen.keys["txt"] == "One brain, every tool." and a.takes["@TAKE_HOOK"].gen.keys["sed"] == "20261203"
    assert a.takes["@TAKE_VOICE"].gen.keys["dlg"].startswith("One brain, every tool. Most agents")
    assert b.lang == "es" and b.voice() == "es-ES-AlvaroNeural" and b.slots()["hook"].startswith("Tres herramientas")

    def key(bp_, tid):
        t = bp_.takes[tid]
        return cache.content_key(t.gen.text, bp_.ref_state(t), "mode0-html-card")
    assert key(a, "@TAKE_HOOK") != key(bp, "@TAKE_HOOK")
    for tid in ("@TAKE_TIERS", "@TAKE_CTA", "@TAKE_BADGE"):
        assert key(a, tid) == key(bp, tid)                        # variant_a reuses three cards
    assert key(a, "@TAKE_VOICE") != key(bp, "@TAKE_VOICE")        # the voice speaks a new script
    assert key(b, "@TAKE_BADGE") == key(bp, "@TAKE_BADGE") and key(b, "@TAKE_TIERS") != key(bp, "@TAKE_TIERS")
    # the preset is part of the key: a changed palette changes every card
    c = blueprint.apply_variant(bp, {"id": "pal"})
    c.presets["@LOOK_DARK"].fields["pal"] = "white background"
    assert key(c, "@TAKE_BADGE") != key(bp, "@TAKE_BADGE")
    with pytest.raises(blueprint.BlueprintError):
        blueprint.apply_variant(bp, {"id": "x", "slots": {"nope": "y"}})
    # the rebuilt GEN line is still valid canon
    assert canon.check_gen(a.takes["@TAKE_HOOK"].gen) == []


def test_synthetic_timeline_reflows_with_the_words(tmp_path):
    bp = blueprint.parse(BP)
    syn = aligner.synthesize_synthetic(bp.spoken_text(), os.path.join(str(tmp_path), "voice.wav"))
    words = aligner.attach_slots(syn.words, bp.words())
    assert [w.slot for w in words[:4]] == ["hook"] * 4 and words[-1].slot == "cta"
    tl = aligner.build_timeline(syn, words, bp.shots, bp.overlays)
    assert tl["shots"][0]["start_ms"] == 0 and tl["shots"][-1]["end_ms"] == tl["duration_ms"]
    assert tl["shots"][0]["end_ms"] == tl["shots"][1]["start_ms"]            # contiguous cuts
    assert tl["overlays"][0]["start_ms"] == tl["slots"]["tiers"][0] and tl["overlays"][0]["end_ms"] == tl["slots"]["cta"][1]
    assert {k["slot"] for k in tl["karaoke"]} == {"hook", "tiers", "cta"}
    # a longer hook moves every later window: the timeline is computed, not typed
    longer = blueprint.apply_variant(bp, {"id": "long", "slots": {"hook": "One brain for every single tool you will ever open."}})
    syn2 = aligner.synthesize_synthetic(longer.spoken_text(), os.path.join(str(tmp_path), "voice2.wav"))
    tl2 = aligner.build_timeline(syn2, aligner.attach_slots(syn2.words, longer.words()), longer.shots, longer.overlays)
    assert tl2["shots"][0]["end_ms"] > tl["shots"][0]["end_ms"] and tl2["duration_ms"] > tl["duration_ms"]
    assert tl2["slots"]["tiers"][0] > tl["slots"]["tiers"][0]
    assert tl["tts_mode"] == "synthetic"
    import wave
    with wave.open(os.path.join(str(tmp_path), "voice.wav")) as wf:
        assert abs(wf.getnframes() / wf.getframerate() * 1000 - tl["duration_ms"]) < 50


def test_sidecar_aligner_reads_word_json(tmp_path):
    audio = os.path.join(str(tmp_path), "ext.mp3")
    open(audio, "wb").write(b"\x00")
    json.dump([{"text": "Three", "start_ms": 0, "end_ms": 300}, {"text": "tools", "start_ms": 320, "end_ms": 600}],
              open(audio + ".words.json", "w", encoding="utf-8"))
    syn = aligner.align_sidecar(audio)
    assert syn.tts_mode == "sidecar" and [w.text for w in syn.words] == ["Three", "tools"] and syn.duration_ms == 900
    assert aligner.align_sidecar(os.path.join(str(tmp_path), "none.mp3")) is None


def test_edge_tts_word_boundaries_when_reachable(tmp_path):
    try:
        syn = aligner.synthesize_edge("Three tools, one brain.", "en-US-GuyNeural", os.path.join(str(tmp_path), "edge.mp3"), timeout_s=40)
    except RuntimeError as e:
        pytest.skip("edge-tts not reachable here: %s" % e)
    assert syn.tts_mode == "edge-tts" and len(syn.words) == 4 and syn.words[0].text == "Three" and syn.words[1].start_ms > syn.words[0].start_ms
    assert os.path.getsize(syn.audio_path) > 1000


def test_cache_store_and_hit(tmp_path):
    c = cache.TakeCache(os.path.join(str(tmp_path), "store"))
    art = os.path.join(str(tmp_path), "a.png")
    open(art, "wb").write(b"PNGBYTES")
    k = cache.content_key("[GEN:@IMG|sbj=x]=>[Ω]", {"pal": "navy"}, "mode0-html-card")
    assert c.lookup(k) is None and c.stats.misses == 1
    c.store(k, art, {"payload": "p", "provider": "mode0-html-card"})
    out = os.path.join(str(tmp_path), "out", "a.png")
    meta = c.copy_out(k, out)
    assert open(out, "rb").read() == b"PNGBYTES" and meta["payload"] == "p" and c.stats.hits == 1
    assert cache.content_key("[GEN:@IMG|sbj=x]=>[Ω]", {"pal": "navy"}, "mode0-html-card", "imt-asset/2") != k
