"""0.2.0: Mode 1 voices (tencent, openai) without a network, the auto chain, the Chinese demo, CJK fonts and wrapping.
Live calls run only with IMT_LIVE=1 and the vendor's key in the environment."""
import base64
import io
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import aligner, blueprint, compositor, engine, providers, series, voices  # noqa: E402

BP_EN = os.path.join(ROOT, "examples", "demo-vertical", "blueprint.ilang.md")
BP_ZH = os.path.join(ROOT, "examples", "demo-vertical-zh", "blueprint.ilang.md")
SPEC = os.environ.get("IMT_SPEC", os.path.join(os.path.dirname(ROOT), "ilang-spec"))
HAS_SPEC = os.path.isfile(os.path.join(SPEC, "ilang_grammar_validator.py"))

TENCENT_OK = {"Response": {"RequestId": "r1", "SessionId": "s", "Audio": base64.b64encode(b"ID3fake-mp3-bytes").decode(),
                           "Subtitles": [{"Text": "三", "BeginTime": 250, "EndTime": 580}, {"Text": "个", "BeginTime": 580, "EndTime": 730},
                                         {"Text": "，", "BeginTime": 730, "EndTime": 900, "Phoneme": "PPP"}, {"Text": "一", "BeginTime": 900, "EndTime": 1100},
                                         {"Text": "", "BeginTime": 1100, "EndTime": 1400, "Phoneme": "SIL"}]}}
TENCENT_ERR = {"Response": {"RequestId": "r2", "Error": {"Code": "UnsupportedOperation.PkgExhausted", "Message": "The resource pack allowance has been exhausted, please check your resource pack."}}}
WHISPER_OK = {"text": "Three tools, one brain.", "duration": 2.4,
              "words": [{"word": "Three", "start": 0.0, "end": 0.44}, {"word": "tools", "start": 0.44, "end": 0.94}, {"word": "one", "start": 1.58, "end": 1.8}, {"word": "brain", "start": 1.8, "end": 2.16}]}


def test_tencent_subtitles_become_words_and_the_voice_resolves(tmp_path, monkeypatch):
    monkeypatch.setenv("TENCENTCLOUD_SECRET_ID", "AKIDtest")
    monkeypatch.setenv("TENCENTCLOUD_SECRET_KEY", "testkey")
    seen = {}

    def http(url, data, headers):
        seen["url"], seen["payload"], seen["headers"] = url, json.loads(data.decode("utf-8")), headers
        return 200, json.dumps(TENCENT_OK).encode("utf-8")
    syn, note = voices.synthesize_tencent("三个，一", "zh-CN-XiaoxiaoNeural", str(tmp_path / "v.mp3"), lang="zh", http=http)
    assert seen["url"] == "https://tts.tencentcloudapi.com" and seen["payload"]["EnableSubtitle"] is True and seen["payload"]["VoiceType"] == 101001
    assert seen["headers"]["Authorization"].startswith("TC3-HMAC-SHA256 Credential=AKIDtest/") and "testkey" not in json.dumps(seen["headers"])
    assert [w.text for w in syn.words] == ["三", "个，", "一"] and syn.words[0].start_ms == 250 and syn.words[1].end_ms == 900 and syn.words[-1].end_ms == 1100
    assert syn.tts_mode == "tencent" and syn.timing == "native" and syn.voice == "101001" and syn.duration_ms == 1700
    assert "101001 used" in note and io.open(str(tmp_path / "v.mp3"), "rb").read() == b"ID3fake-mp3-bytes"
    assert voices.tencent_voice("101050", "zh") == ("101050", "") and voices.tencent_voice("", "en")[0] == "101050"


def test_tencent_errors_are_verbatim_and_keys_come_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.delenv("TENCENTCLOUD_SECRET_ID", raising=False)
    monkeypatch.delenv("TENCENTCLOUD_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError) as e:
        voices.synthesize_tencent("x", "", str(tmp_path / "v.mp3"), http=lambda *a: (200, b"{}"))
    assert "TENCENTCLOUD_SECRET_ID" in str(e.value)
    monkeypatch.setenv("TENCENTCLOUD_SECRET_ID", "a")
    monkeypatch.setenv("TENCENTCLOUD_SECRET_KEY", "b")
    with pytest.raises(RuntimeError) as e:
        voices.synthesize_tencent("x", "", str(tmp_path / "v.mp3"), http=lambda *a: (200, json.dumps(TENCENT_ERR).encode()))
    assert "UnsupportedOperation.PkgExhausted" in str(e.value) and "resource pack allowance has been exhausted" in str(e.value)
    assert not os.path.exists(str(tmp_path / "v.mp3"))


def test_openai_speech_plus_whisper_words(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    calls = []

    def http(url, data, headers):
        calls.append((url, headers.get("Content-Type", "")))
        if url.endswith("/audio/speech"):
            assert json.loads(data.decode())["voice"] == "alloy"
            return 200, b"ID3fake-openai-mp3"
        assert b"whisper-1" in data and b"ID3fake-openai-mp3" in data and headers["Content-Type"].startswith("multipart/form-data")
        return 200, json.dumps(WHISPER_OK).encode()
    syn, note = voices.synthesize_openai("Three tools, one brain.", "en-US-GuyNeural", str(tmp_path / "v.mp3"), http=http)
    assert [c[0].split("/")[-1] for c in calls] == ["speech", "transcriptions"]
    assert [w.text for w in syn.words] == ["Three", "tools", "one", "brain"] and syn.words[1].start_ms == 440
    assert syn.tts_mode == "openai" and syn.timing == "whisper-1" and syn.voice == "alloy" and syn.duration_ms == 2700
    assert "alloy used" in note
    with pytest.raises(RuntimeError) as e:
        voices.synthesize_openai("x", "nova", str(tmp_path / "w.mp3"), http=lambda *a: (401, b'{"error": {"message": "Incorrect API key provided"}}'))
    assert "HTTP 401" in str(e.value) and "Incorrect API key" in str(e.value)


def test_provider_ids_edge_voice_and_expected_mode(monkeypatch):
    assert voices.provider_id("edge-tts") == "mode0-edge-tts" and voices.provider_id("synthetic") == "mode0-synthetic"
    assert voices.provider_id("tencent") == "mode1-tencent-tts" and voices.provider_id("openai") == "mode1-openai-tts"
    assert voices.edge_voice("en-US-GuyNeural", "zh") == ("en-US-GuyNeural", "")
    assert voices.edge_voice("101001", "zh") == ("zh-CN-XiaoxiaoNeural", "voice '101001' is not an edge-tts voice name; zh-CN-XiaoxiaoNeural used")
    assert voices.edge_voice("", "es")[0] == "es-ES-AlvaroNeural"
    for k in ("TENCENTCLOUD_SECRET_ID", "TENCENTCLOUD_SECRET_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert engine.expected_tts_mode("auto") == "edge-tts" and engine.expected_tts_mode("edge") == "edge-tts" and engine.expected_tts_mode("tencent") == "tencent"
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert engine.expected_tts_mode("auto") == "openai"
    monkeypatch.setenv("TENCENTCLOUD_SECRET_ID", "a")
    monkeypatch.setenv("TENCENTCLOUD_SECRET_KEY", "b")
    assert engine.expected_tts_mode("auto") == "tencent"


def test_speak_auto_steps_down_and_says_so_while_a_named_provider_never_falls_back(tmp_path, monkeypatch):
    bp = blueprint.parse(BP_EN)
    monkeypatch.setenv("TENCENTCLOUD_SECRET_ID", "a")
    monkeypatch.setenv("TENCENTCLOUD_SECRET_KEY", "b")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def tencent_down(*a, **k):
        raise RuntimeError("tencent: UnsupportedOperation.PkgExhausted: exhausted (RequestId x)")
    monkeypatch.setattr(voices, "synthesize_tencent", tencent_down)
    fake = aligner.Synthesis(str(tmp_path / "v.mp3"), [aligner.Word(0, "Three", 0, 300)], "edge-tts", "en-US-GuyNeural", 600)
    monkeypatch.setattr(aligner, "synthesize_edge", lambda text, voice, out: fake)
    syn, note = engine.speak(bp, str(tmp_path), "auto", "voice")
    assert syn.tts_mode == "edge-tts" and note.startswith("tencent unavailable (tencent: UnsupportedOperation.PkgExhausted")
    with pytest.raises(engine.EngineError) as e:
        engine.speak(bp, str(tmp_path), "tencent", "voice")
    assert "PkgExhausted" in str(e.value)
    # every vendor and edge down: the synthetic track, every step named
    monkeypatch.setattr(aligner, "synthesize_edge", lambda text, voice, out: (_ for _ in ()).throw(RuntimeError("edge-tts: no network")))
    syn, note = engine.speak(bp, str(tmp_path), "auto", "voice")
    assert syn.tts_mode == "synthetic" and "tencent unavailable" in note and "edge-tts unavailable" in note and note.endswith("tts_mode synthetic")


def test_chinese_demo_checks_and_aligns_per_character(tmp_path):
    bp = blueprint.parse(BP_ZH)
    assert bp.lang == "zh" and blueprint.check(bp) == []
    if HAS_SPEC:
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SPEC, "ilang_grammar_validator.py"), "--lint", BP_ZH, "--strict"], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout[-400:]
    # spoken per character, as Tencent returns it: every character lands in its slot
    spoken = [c for c in bp.spoken_text() if c.strip()]
    words = [aligner.Word(i, c, i * 100, i * 100 + 90) for i, c in enumerate(spoken)]
    out = aligner.attach_slots(words, bp.words())
    by_slot = {}
    for w in out:
        by_slot.setdefault(w.slot, []).append(w.text)
    assert "".join(by_slot["hook"]) == "三个工具，一个大脑。" and "".join(by_slot["cta"]) == "iLang把记忆放在你手里。"
    assert "".join(by_slot["tiers"]).startswith("大多数智能体") and "".join(by_slot["tiers"]).endswith("记住你。")
    tl = aligner.build_timeline(aligner.Synthesis("v.mp3", out, "tencent", "101001", spoken.__len__() * 100 + 300, "native"), out, bp.shots, bp.overlays)
    assert [s["name"] for s in tl["shots"]] == ["hook", "tiers", "cta"] and tl["shots"][1]["start_ms"] == tl["shots"][0]["end_ms"]
    assert compositor.caption_font(tl) in ("Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC")
    assert compositor.caption_font({"words": [{"text": "Three"}]}) == "Arial"


def test_cjk_wrapping_and_font_and_packaged_zh_demo():
    assert providers._wrap("三个工具，一个大脑。大多数智能体在窗口一关就把你忘了。", 18) == ["三个工具，一个大脑。", "大多数智能体在窗口一关", "就把你忘了。"][:3] or len(providers._wrap("三个工具，一个大脑。大多数智能体在窗口一关就把你忘了。", 18)) == 3
    assert providers._wrap("Three tools, one brain.", 18) == ["Three tools, one", "brain."]
    assert providers.has_cjk("iLang 把记忆放在你手里。") and not providers.has_cjk("iLang keeps it")
    if providers.cjk_font_file():
        f = providers._font(40, "三个工具")
        assert "truetype" in type(f).__module__.lower() or f.__class__.__name__ == "FreeTypeFont"
    for f in os.listdir(os.path.join(ROOT, "examples", "demo-vertical-zh")):
        assert io.open(os.path.join(ROOT, "examples", "demo-vertical-zh", f), "rb").read() == io.open(os.path.join(providers.DEMOS["zh"], f), "rb").read(), f


def test_init_demo_zh_and_voice_fact_timing(tmp_path):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "ilang_media_timeline.cli", "init", str(tmp_path / "d"), "--id", "Z-1", "--demo", "zh"],
                       capture_output=True, text=True, env=env, cwd=ROOT, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    t = io.open(os.path.join(str(tmp_path), "d", "blueprint.ilang.md"), encoding="utf-8").read()
    assert "[ID:Z-1]" in t and "[LANG:zh]" in t and "DEMO-VERTICAL-ZH-001" not in t
    S = series.Series.open_or_create(str(tmp_path / "T-020"), "T-020", [], "x")
    j = engine.canon.judge(engine.canon.parse_vector("int=0.90,cap=0.90,csq=0.90,rel=0.90,cer=0.90,aut=0.90,rev=0.90,evd=0.90,sov=0.90,ine=0.90,ext=0.90"), 0.86, "t")
    S.versions.append(series.Version("v1a", "take", "v1a-voice.mp3", "[GEN:@AUD|dlg=x]=>[WRIT:@LOCAL|path=p]", j, {}, take_id="@TAKE_VOICE", tts="openai", timing="whisper-1"))
    S.versions.append(series.Version("v1b", "take", "v1b-voice.mp3", "[GEN:@AUD|dlg=y]=>[WRIT:@LOCAL|path=q]", j, {}, take_id="@TAKE_VOICE", tts="tencent", timing="native"))
    doc = S.render_document()
    assert "::FACT{v1a_voice|tts:openai|timing:whisper-1|by:agent|conf:confirmed}" in doc
    assert "::FACT{v1b_voice|tts:tencent|by:agent|conf:confirmed}" in doc
    S.save()
    assert series.Series.load(str(tmp_path / "T-020")).get("v1a").timing == "whisper-1"


@pytest.mark.skipif(os.environ.get("IMT_LIVE") != "1" or not voices.keys_present("tencent"), reason="live Tencent call: IMT_LIVE=1 and the keys")
def test_live_tencent_renders_the_chinese_demo(tmp_path):
    r = engine.render(BP_ZH, "LIVE-ZH-001", root=str(tmp_path / "series"), tts="tencent", cards="pillow", cache_root=str(tmp_path / "cache"),
                      spec=SPEC if HAS_SPEC else None)
    assert r.tts_mode == "tencent" and r.tts_timing == "native" and r.duration_ms > 5000 and r.gate_exit in (None, 0), r.gate_output


@pytest.mark.skipif(os.environ.get("IMT_LIVE") != "1" or not voices.keys_present("openai"), reason="live OpenAI call: IMT_LIVE=1 and the key")
def test_live_openai_renders_the_english_demo(tmp_path):
    r = engine.render(BP_EN, "LIVE-EN-001", root=str(tmp_path / "series"), tts="openai", cards="pillow", cache_root=str(tmp_path / "cache"),
                      spec=SPEC if HAS_SPEC else None)
    assert r.tts_mode == "openai" and r.tts_timing == "whisper-1" and r.duration_ms > 5000 and r.gate_exit in (None, 0), r.gate_output


def test_cjk_karaoke_wraps_by_hand_and_keeps_punctuation():
    chars = "大多数智能体在窗口一关就把你忘了。有的记得一次会话。只有一个在你自己存记忆的地方记住你。"
    words = [{"index": i, "text": c, "start_ms": i * 100, "end_ms": i * 100 + 90, "slot": "tiers"} for i, c in enumerate(chars)]
    tl = {"karaoke": [{"slot": "tiers", "start_ms": 0, "end_ms": len(chars) * 100, "words": words}], "words": words}
    ass = compositor.ass_karaoke(tl, 1080, 1920, "", font="Microsoft YaHei")
    dialogue = [l for l in ass.splitlines() if l.startswith("Dialogue:")][0]
    assert "\\N" in dialogue and dialogue.count("\\N") >= 2 and "}。" in dialogue and "} " not in dialogue.split(",,0,0,0,,")[1]
    en = [{"index": i, "text": w, "start_ms": i * 300, "end_ms": i * 300 + 250, "slot": "hook"} for i, w in enumerate("Three tools, one brain.".split())]
    ass_en = compositor.ass_karaoke({"karaoke": [{"slot": "hook", "start_ms": 0, "end_ms": 1200, "words": en}], "words": en}, 1080, 1920, "")
    assert "\\N" not in ass_en and "tools, " in ass_en

