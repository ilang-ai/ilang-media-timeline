"""Stage 1: canon.py is at parity with the canon's own judge validator; chain.py seals and reads back byte for byte."""
import importlib.util
import io
import json
import os
import random
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from ilang_media_timeline import canon, chain  # noqa: E402

SPEC = os.environ.get("IMT_SPEC", os.path.join(os.path.dirname(ROOT), "ilang-spec"))
JUDGE_PY = os.path.join(SPEC, "ilang_judge_validator.py")


def load_spec_judge():
    if not os.path.isfile(JUDGE_PY):
        pytest.skip("no ilang-spec checkout at %s (set IMT_SPEC)" % SPEC)
    spec = importlib.util.spec_from_file_location("ilang_judge_validator", JUDGE_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_f_v5_parity_with_the_canon_validator():
    jv = load_spec_judge()
    assert jv.DIMS == canon.DIMS and jv.WEIGHTS == canon.WEIGHTS
    rng = random.Random(20261203)
    grid = [0.0, 0.09, 0.10, 0.14, 0.15, 0.19, 0.20, 0.24, 0.25, 0.29, 0.30, 0.54, 0.55, 0.70, 0.85, 0.86, 1.0]
    n = 0
    for _ in range(6000):
        v = {d: rng.choice(grid) if rng.random() < 0.5 else round(rng.random(), 2) for d in canon.DIMS}
        assert canon.f_v5(v) == jv.f_v5(v), v
        n += 1
    assert n == 6000
    assert canon.f_v5({}) == jv.f_v5({}) == "M5"


def test_judge_block_round_trip_and_mode_is_computed():
    jv = load_spec_judge()
    v = canon.parse_vector("int=0.90,cap=0.85,csq=0.90,rel=0.90,cer=0.80,aut=0.90,rev=0.95,evd=0.80,sov=0.95,ine=0.70,ext=0.90")
    j = canon.judge(v, 0.86, "the_owner_asked_for_his_own_card_regenerable_at_no_cost")
    assert j.mode == "M1"
    lines = j.lines()
    vec, mode, conf, reason = jv.parse_judge_block(lines)
    assert mode == "M1" and jv.f_v5(vec) == "M1" and conf == 0.86
    back = canon.parse_judge_block(lines)
    assert back.mode == j.mode and back.vector == j.vector
    with pytest.raises(ValueError):
        canon.parse_judge_block(lines[:2] + ["M:M3|conf:0.86"] + lines[3:])   # a hand-written M is refused
    low = canon.lower(v, "aut", 0.29)
    assert canon.f_v5(low) == "M6" and canon.lower({**v, "aut": 0.10}, "aut", 0.29)["aut"] == 0.10   # LOWER_ONLY
    assert canon.f_v5(canon.lower(v, "evd", 0.24)) == "M5"


def test_gen_line_parse_and_closed_registries():
    g = canon.parse_gen('[GEN:@IMG|ref=@LOOK,sbj="hook card",txt="Three tools, one brain.",adh=0.80,sed=20261203]=>[WRIT:@LOCAL|path=takes/hook.png]')
    assert g.target == "@IMG" and g.keys["txt"] == "Three tools, one brain." and g.path == "takes/hook.png"
    assert canon.check_gen(g) == []
    bad = canon.parse_gen("[GEN:@IMG|mvt=pan,color=red,qly=ultra]=>[Ω]")
    findings = canon.check_gen(bad)
    assert any("mvt does not apply" in f for f in findings) and any("color is not" in f for f in findings) and any("qly must" in f for f in findings)
    assert len(canon.CORE_KEYS) == 29 and len(canon.MEDIA_KEYS) == 20 and len(canon.REGION_KEYS) == 4
    line = canon.format_gen("@AUD", {"ref": "@VOICE", "dlg": "Hello, world", "adh": "0.90", "sed": 7}, "takes/voice.mp3")
    assert line == '[GEN:@AUD|ref=@VOICE,dlg="Hello, world",adh=0.90,sed=7]=>[WRIT:@LOCAL|path=takes/voice.mp3]'
    assert canon.parse_gen(line).keys["dlg"] == "Hello, world"
    with pytest.raises(ValueError):
        canon.parse_gen("[READ:@GH|path=x]=>[Ω]")


def _png(tmp_path):
    from PIL import Image
    p = os.path.join(tmp_path, "take.png")
    Image.new("RGBA", (64, 32), (10, 20, 30, 255)).save(p)
    return p


def _payload():
    v = canon.parse_vector("int=0.90,cap=0.85,csq=0.90,rel=0.90,cer=0.80,aut=0.90,rev=0.95,evd=0.80,sov=0.95,ine=0.70,ext=0.90")
    j = canon.judge(v, 0.86, "a_test_take")
    gen = '[GEN:@IMG|sbj="x",sed=1]=>[WRIT:@LOCAL|path=take.png]'
    return gen, j.lines(), chain.payload_bytes(gen, j.lines())


def test_payload_bytes_are_gen_lf_judge_lf():
    gen, lines, payload = _payload()
    assert payload == (gen + "\n" + "\n".join(lines) + "\n").encode("utf-8")
    with pytest.raises(chain.ChainError):
        chain.payload_bytes(gen + "\r", lines)


def test_png_itxt_seal_reads_back_as_the_gate_reads(tmp_path):
    p = _png(str(tmp_path))
    gen, lines, payload = _payload()
    back = chain.seal(p, payload)
    assert back.chain == payload and back.how.startswith("PNG text chunk")
    data = io.open(p, "rb").read()
    types = [t for t, _ in chain.png_chunks(data)]
    assert types.index(b"iTXt") < types.index(b"IDAT")                     # before IDAT
    itxt = [d for t, d in chain.png_chunks(data) if t == b"iTXt"][0]
    assert itxt[len(chain.LABEL) + 1] == 0                                  # uncompressed
    from PIL import Image
    assert Image.open(p).size == (64, 32)                                   # still a PNG Pillow opens
    chain.seal(p, payload)                                                  # sealing twice leaves one chain
    assert sum(1 for t, d in chain.png_chunks(io.open(p, "rb").read()) if t == b"iTXt") == 1
    assert chain.verify(p, payload + b"x").reason                           # a different payload is reported


def test_xmp_sidecar_seal_binds_the_file_and_reads_back(tmp_path):
    p = os.path.join(str(tmp_path), "cut.mp4")
    io.open(p, "wb").write(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64)
    gen, lines, payload = _payload()
    back = chain.seal(p, payload, prefer_c2pa=False)
    assert back.how.startswith("XMP sidecar") and back.chain == payload
    xmp = io.open(p + ".xmp", "rb").read()
    assert payload in xmp and b'xmlns:ilang="https://ilang.ai/media-chain/"' in xmp and chain.sha256_file(p).encode() in xmp
    assert chain.verify(p, payload).reason is None
    io.open(p, "ab").write(b"tail")
    assert "different file sha256" in chain.verify(p, payload).reason      # the sidecar is bound to the bytes it stood beside
    with pytest.raises(chain.ChainError):
        chain.xmp_sidecar_text(b"a ]]> b", "0" * 64)                        # the CDATA terminator guard


def test_c2pa_report_shapes_are_read_like_the_gate():
    j = canon.judge(canon.parse_vector("int=0.90,cap=0.90,csq=0.90,rel=0.90,cer=0.90,aut=0.90,rev=0.90,evd=0.90,sov=0.90,ine=0.90,ext=0.90"), 0.86, "fixture")
    payload = "GEN line\n" + "\n".join(j.lines()) + "\n"                      # the M line is computed, never typed
    old = {"manifests": {"urn:x": {"assertions": [{"label": "c2pa.actions", "data": {}}, {"label": "ai.ilang.chain", "data": {"chain": payload}}]}}}
    new = {"manifests": {"urn:x": {"assertion_store": {"c2pa.actions.v1": {"actions": []}, "ai.ilang.chain": {"chain": payload}}}}}
    assert chain.chain_from_c2pa_json(old)[0] == payload.encode("utf-8")
    assert chain.chain_from_c2pa_json(new)[0] == payload.encode("utf-8")
    assert chain.chain_from_c2pa_json({"manifests": {}})[0] is None
    m = chain.c2pa_manifest(payload.encode("utf-8"))
    assert m["assertions"][0]["label"] == "ai.ilang.chain" and m["assertions"][0]["data"]["chain"] == payload
    json.dumps(m)
