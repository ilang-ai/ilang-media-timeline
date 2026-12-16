"""The engine: one blueprint in, one sealed cut out, every take and the cut a version in the series document.

render: parse and check the blueprint; speak the script (edge-tts, or the synthetic fallback said out loud); compute
the timeline from the word boundaries; for every card take compute the content key, reuse a stored render or render it;
copy each take into the series folder as its own version and seal its chain (PNG text chunk; c2patool for an mp3 when
present, else the XMP sidecar); assemble the cut with FFmpeg; seal the cut as its XMP sidecar always (MEDIA-CHAIN 1.2
MC-CX-001: a cut of takes is not a generator original); write the series document; run the gate when a spec is given.
fanout: render each variant into its own series folder, one cache for all, so unchanged takes are hits.
evolve: from the owner's words on a rejected cut, propose the next blueprint as explicit key moves, record the lesson,
and refuse (M6) a proposal that repeats a recorded logical error.
"""
from __future__ import annotations

import io
import json
import os
import posixpath
import re
import shutil
import time
from dataclasses import dataclass, field, asdict
from typing import Optional

from . import aligner, blueprint, cache, canon, chain, compositor, providers, series, voices

DEFAULT_CACHE = ".imt-cache"


class EngineError(Exception):
    pass


@dataclass
class RenderResult:
    series_id: str
    folder: str
    cut_version: str
    cut_file: str
    timeline_file: str
    duration_ms: int
    tts_mode: str
    tts_note: str
    card_provider: str
    take_versions: list
    cache: dict
    gate_exit: Optional[int]
    gate_output: str
    seconds: float
    delivered: dict
    chain: dict                     # {"c2patool": present?, "cut": "xmp-sidecar"}: how the chains were sealed, said in every output
    card_note: str                  # the card renderer's own note (a fallback to Pillow), apart from the voice note
    tts_timing: str                 # native (the synthesizer's own word boundaries) or whisper-1 (a transcription, said in the record)
    first_word_ms: int = 0          # RULE opening: when the first word is spoken; a render past aligner.OPENING_MS is refused before anything is written
    claims: int = 0                 # RULE facts: the claim lines the blueprint carries, each written into the series document
    visible: dict = field(default_factory=dict)   # RULE visible: how the captions were measured and the most lines a caption block took; cards are checked as they render

    def as_dict(self) -> dict:
        return asdict(self)


def preset_lines(bp: blueprint.Blueprint) -> list:
    """The ::STATE lines of the blueprint's look and voice presets, copied as written (the series keeps them as is)."""
    out = []
    for line in bp.text.split("\n"):
        if line.startswith("::STATE{") and not line.startswith("::STATE{@OWNER") and " kind:take" not in line:
            out.append(line)
    return out


def canonical_request(gen_text: str) -> str:
    """The GEN operation alone, without the WRIT that names the output path: the request is the same wherever it is saved."""
    return gen_text.split("]=>", 1)[0] + "]"


def with_path(gen: canon.GenLine, path: str) -> str:
    return canon.format_gen(gen.target, gen.keys, path)


def _judge_for(bp: blueprint.Blueprint, take: blueprint.Take) -> canon.Judge:
    vec = bp.judge_vector
    if "vector" in take.meta:
        vec = canon.parse_vector(take.meta["vector"])
    conf = float(take.meta.get("confidence", bp.judge_conf))
    reason = take.meta.get("reason", bp.judge_reason)
    return canon.judge(vec, conf, reason)


def variant_series_id(series_id: str, variant_id: str) -> str:
    """<series>-<variant>, with the variant id written in the series alphabet (letters, digits, hyphens: MOTHER RULE shape)."""
    return "%s-%s" % (series_id, re.sub(r"[^A-Za-z0-9-]+", "-", variant_id).strip("-"))


def card_key(bp: blueprint.Blueprint, t: blueprint.Take, provider: str) -> str:
    """The content key of a card: the GEN request, the resolved preset, and everything else that decides the pixels, the
    template name, its bytes and the take's FACT fields (items), under the provider id."""
    state = dict(bp.ref_state(t))
    template = t.meta.get("template", "hook_banner")
    state["_template"] = template
    state["_template_sha256"] = providers.template_sha256(template)
    state["_meta"] = {k: str(v) for k, v in sorted(t.meta.items())}
    return cache.content_key(canonical_request(t.gen.text), state, provider)


MODE1_ORDER = ("tencent", "openai")      # vendors tried under --tts auto when the environment holds their key, in this order


def expected_tts_mode(tts: str) -> str:
    """The tts_mode a request is expected to produce (the cache key is computed under it before anything is spoken)."""
    if tts == "auto":
        return next((p for p in MODE1_ORDER if voices.keys_present(p)), "edge-tts")
    return {"edge": "edge-tts"}.get(tts, tts)


def speak(bp: blueprint.Blueprint, out_dir: str, tts: str, basename: str) -> tuple[aligner.Synthesis, str]:
    """(synthesis, note). tts: auto | tencent | openai | edge | synthetic.
    auto: a vendor the environment holds a key for (tencent, then openai), then edge-tts, then the synthetic fallback;
    every step down is written into the note (DNA-2). A named provider never falls back: its failure is the error, with
    the vendor's words."""
    text, voice, lang = bp.spoken_text(), bp.voice(), bp.lang
    mp3 = os.path.join(out_dir, basename + ".mp3")

    def attempt(p: str) -> tuple[aligner.Synthesis, str]:
        if p == "tencent":
            return voices.synthesize_tencent(text, voice, mp3, lang=lang)
        if p == "openai":
            return voices.synthesize_openai(text, voice, mp3)
        if p == "edge":
            ev, note = voices.edge_voice(voice, lang)
            return aligner.synthesize_edge(text, ev, mp3), note
        return aligner.synthesize_synthetic(text, os.path.join(out_dir, basename + ".wav"), voice="synthetic"), \
            "synthetic tone-burst audio by request (--tts synthetic); not speech"

    if tts != "auto":
        try:
            return attempt(tts)
        except RuntimeError as e:
            raise EngineError(str(e))
    notes = []
    for p in [p for p in MODE1_ORDER if voices.keys_present(p)] + ["edge"]:
        try:
            syn, note = attempt(p)
            return syn, "; ".join(x for x in notes + [note] if x)
        except RuntimeError as e:
            notes.append("%s unavailable (%s)" % ("edge-tts" if p == "edge" else p, str(e)[:160]))
    syn, _ = attempt("synthetic")
    return syn, "; ".join(notes + ["synthetic tone-burst audio stands in, tts_mode synthetic"])


def render(blueprint_path: str, series_id: str, root: str = "series", spec: Optional[str] = None, variant: Optional[dict] = None,
           tts: str = "auto", cards: str = "playwright", cache_root: str = DEFAULT_CACHE, bgm: Optional[str] = None) -> RenderResult:
    t0 = time.time()
    bp = blueprint.parse(blueprint_path)
    if variant:
        bp = blueprint.apply_variant(bp, variant)
    findings = blueprint.check(bp)
    if findings:
        raise EngineError("the blueprint does not check:\n  " + "\n  ".join(findings))
    unsupported = [x for x in bp.take_list() if x.kind not in ("voice", "card", "cut")]
    if unsupported:
        raise EngineError("take%s %s %s kind:%s: imt render makes voice and card takes (Mode 0); an image or video take needs a Mode 1 "
                          "provider, which is a library contract (providers.call_provider) not yet wired into the CLI" %
                          ("s" if len(unsupported) > 1 else "", ", ".join(x.id for x in unsupported), "are" if len(unsupported) > 1 else "is", unsupported[0].kind))
    folder = os.path.join(root, series_id)
    cut_take = bp.cut()
    S = series.Series.open_or_create(folder, series_id, preset_lines(bp), cut_take.gen.keys.get("sbj", "a video"))   # a bad ID is refused before a folder exists
    first = not os.path.isfile(S.doc_path)
    os.makedirs(folder, exist_ok=True)
    n = S.next_cut_number()
    ledger = series.Ledger(os.path.join(folder, "dna3_lessons.jsonl"))
    try:
        return _render(bp, blueprint_path, S, n, folder, root, series_id, spec, tts, cards, cache_root, bgm, t0, variant)
    except Exception as e:                                               # noqa: BLE001 - every failure is a lesson (RULE dna3_no_repeat)
        ledger.record_failure(series_id, "v%d" % n, "render", "%s: %s" % (type(e).__name__, e))
        if first:                                                        # no document yet: the folder would fail the dataset gate, so it leaves series/
            parked = park_failed(folder, root, series_id)
            e.args = ("%s; the half-made folder moved to %s (its dna3_lessons.jsonl keeps the lesson)" % (e, parked),)
        raise


def park_failed(folder: str, root: str, series_id: str) -> str:
    """failed/<ID>/ beside the series root (like proposals/): where a first render that never reached a document goes,
    so that series/ holds only series the gate can read."""
    base = os.path.join(os.path.dirname(os.path.abspath(root.rstrip("/" + os.sep))), "failed")
    os.makedirs(base, exist_ok=True)
    dst, k = os.path.join(base, series_id), 2
    while os.path.exists(dst):
        dst, k = os.path.join(base, "%s-%d" % (series_id, k)), k + 1
    shutil.move(folder, dst)
    return dst


def _render(bp, blueprint_path, S, n, folder, root, series_id, spec, tts, cards, cache_root, bgm, t0, variant=None) -> RenderResult:
    cut_take = bp.cut()
    store = cache.TakeCache(cache_root)
    work = os.path.join(folder, "_work")
    os.makedirs(work, exist_ok=True)
    prefix = posixpath.join(root.replace(os.sep, "/").rstrip("/"), series_id)     # the WRIT path the chain names, as written under --root
    S.read_path = prefix + "/"
    take_versions = []
    parents = []
    take_files = {}

    # ---- the voice take
    voice_take = next((t for t in bp.take_list() if t.kind == "voice"), None)
    if voice_take is None:
        raise EngineError("no voice take (::FACT{voice|id:@TAKE_VOICE|kind:voice|...} and its @AUD GEN line)")
    req, ref = canonical_request(voice_take.gen.text), bp.ref_state(voice_take)
    provider_voice = voices.provider_id(expected_tts_mode(tts))
    vkey = cache.content_key(req, ref, provider_voice)
    hit = store.lookup(vkey)
    if hit:
        art, meta = hit
        syn = aligner.Synthesis(art, [aligner.Word(**w) for w in meta["words"]], meta["tts_mode"], meta["voice"], meta["duration_ms"], meta.get("timing", "native"))
        note = ("" if syn.tts_mode == "edge-tts" else "synthetic tone-burst audio by request (--tts synthetic); not speech" if tts == "synthetic"
                else meta.get("note", ""))      # what this run asked for, not what the run that stored it was told
    else:
        syn, note = speak(bp, work, tts, "voice")
        actual = voices.provider_id(syn.tts_mode)
        if actual != provider_voice:                 # a fallback is stored under its own name, never as the result of what was asked for
            vkey = cache.content_key(req, ref, actual)
        store.store(vkey, syn.audio_path, {"words": [asdict(w) for w in syn.words], "tts_mode": syn.tts_mode, "voice": syn.voice,
                                           "duration_ms": syn.duration_ms, "note": note, "provider": actual, "timing": syn.timing})
        syn.audio_path = store.peek(vkey)[0]
    words = aligner.attach_slots(syn.words, bp.tokens())
    late = aligner.opening_late(words)
    if late:                                                             # RULE opening: refused before any version is written
        raise EngineError(late)
    first_word_ms = words[0].start_ms if words else 0
    keys = bp.resolved_keys(cut_take)
    w, h = providers.size_of(keys)
    fps = int(keys.get("fps", 30))
    tl = aligner.build_timeline(syn, words, bp.shots, bp.overlays, fps=fps)
    unfit, visible = compositor.caption_fit(tl, w, h)
    if unfit:                                                            # RULE visible: refused before any version is written
        raise EngineError(unfit)
    reused = S.version_with_key(vkey)
    if reused:
        voice_file = reused.file
        parents.append(reused.id)
        take_versions.append({"version": reused.id, "take": voice_take.id, "file": reused.file, "cache": "reused:" + reused.id})
    else:
        vid = S.next_take_id(n)
        voice_file = "%s-voice%s" % (vid, os.path.splitext(syn.audio_path)[1])
        shutil.copyfile(syn.audio_path, os.path.join(folder, voice_file))
        j = _judge_for(bp, voice_take)
        gen_line = with_path(voice_take.gen, "%s/%s" % (prefix, voice_file))
        chain.seal(os.path.join(folder, voice_file), chain.payload_bytes(gen_line, j.lines()))
        S.versions.append(series.Version(vid, "take", voice_file, gen_line, j, compositor.probe(os.path.join(folder, voice_file)),
                                         take_id=voice_take.id, cache="hit" if hit else "miss", key=vkey, tts=syn.tts_mode, timing=syn.timing))
        parents.append(vid)
        take_versions.append({"version": vid, "take": voice_take.id, "file": voice_file, "cache": "hit" if hit else "miss"})
    tl["audio"] = voice_file
    timeline_file = "timeline_v%d.json" % n
    aligner.write_timeline(tl, os.path.join(folder, timeline_file))

    # ---- the card takes: content key first, render only on a miss
    card_takes = [t for t in bp.take_list() if t.kind == "card"]
    provider_cards = "mode0-html-card" if cards == "playwright" and providers.playwright_available() else "mode0-pillow-card"
    card_note = ""
    jobs, pending = [], []
    for t in card_takes:
        key = card_key(bp, t, provider_cards)
        reused = S.version_with_key(key)
        if reused:
            parents.append(reused.id)
            take_files[t.id] = os.path.join(folder, reused.file)
            take_versions.append({"version": reused.id, "take": t.id, "file": reused.file, "cache": "reused:" + reused.id})
            store.stats.hits += 1
            store.stats.hit_keys.append(key)
            continue
        got = store.lookup(key)
        if got is None:
            out_name = "%s-%s" % (t.id.lstrip("@").lower(), os.path.basename(t.gen.path))      # unique per take: two takes may share a file name
            jobs.append((t, key, providers.CardJob(os.path.join(work, out_name), t.meta.get("template", "hook_banner"), bp.resolved_keys(t), t.meta)))
        pending.append((t, key, got))
    if jobs:
        try:
            paths, got_provider, card_note = providers.render_cards([job for _, _, job in jobs], prefer=cards)
        except providers.NotVisible as e:                                # RULE visible: no PNG, nothing cached, no version
            raise EngineError(str(e))
        if got_provider != provider_cards:           # the fallback renderer's PNGs are stored under its own name, never as the browser's
            remap = {key: card_key(bp, t, got_provider) for t, key, _ in jobs}
            jobs = [(t, remap[key], job) for t, key, job in jobs]
            pending = [(t, remap.get(key, key), got) for t, key, got in pending]
            provider_cards = got_provider
        for (t, key, job), path in zip(jobs, paths):
            store.store(key, path, {"provider": provider_cards, "template": job.template})
    for t, key, got in pending:
        art, meta = got if got is not None else store.peek(key)
        vid = S.next_take_id(n)
        fname = "%s-%s" % (vid, os.path.basename(t.gen.path))
        dst = os.path.join(folder, fname)
        shutil.copyfile(art, dst)
        j = _judge_for(bp, t)
        gen_line = with_path(t.gen, "%s/%s" % (prefix, fname))
        chain.seal(dst, chain.payload_bytes(gen_line, j.lines()))
        S.versions.append(series.Version(vid, "take", fname, gen_line, j, compositor.probe(dst), take_id=t.id, cache="hit" if got else "miss", key=key))
        parents.append(vid)
        take_files[t.id] = dst
        take_versions.append({"version": vid, "take": t.id, "file": fname, "cache": "hit" if got else "miss"})

    # ---- the cut
    cut_id = "v%d" % n
    cut_file = "%s-cut.mp4" % cut_id
    regions = {e: p.body for e, p in bp.presets.items() if p.body}
    compositor.assemble(tl, take_files, os.path.join(folder, voice_file), os.path.join(folder, cut_file), w, h, fps,
                        keys.get("pal", ""), bgm_path=bgm, regions=regions, work_dir=work)
    j = _judge_for(bp, cut_take)
    gen_line = with_path(cut_take.gen, "%s/%s" % (prefix, cut_file))
    chain.seal(os.path.join(folder, cut_file), chain.payload_bytes(gen_line, j.lines()), prefer_c2pa=False)   # a cut's chain is its sidecar (MC-CX-001)
    delivered = compositor.probe(os.path.join(folder, cut_file))
    cut = series.Version(cut_id, "cut", cut_file, gen_line, j, delivered, parents=parents, timeline_file=timeline_file, take_id=cut_take.id,
                         blueprint=blueprint_path.replace(os.sep, "/"), variant=variant, claims=[dict(c) for c in bp.claims])
    prev = S.cuts()[-1] if S.cuts() else None
    if prev is not None:
        cut.delta_keys = (prev.id,) + series.key_delta(_cut_keys(S, prev), _cut_keys(S, cut))
        cut.delta_dims = (prev.id,) + series.dim_delta(prev.judge, cut.judge)
    S.versions.append(cut)
    S.save()
    notes = "; ".join(x for x in (note, card_note) if x)
    chain_info = {"c2patool": bool(chain.c2patool_path()), "cut": "xmp-sidecar"}
    io.open(os.path.join(folder, "render_v%d.json" % n), "w", encoding="utf-8", newline="\n").write(
        json.dumps({"cut": cut_id, "duration_ms": tl["duration_ms"], "takes": take_versions, "cache": store.stats.as_dict(), "tts_mode": syn.tts_mode,
                    "note": notes, "tts_note": note, "card_note": card_note, "cards": provider_cards, "blueprint": cut.blueprint,
                    "chain": chain_info, "tts_timing": syn.timing, "tts_voice": syn.voice, "tts_chars": len(bp.spoken_text()),
                    "first_word_ms": first_word_ms, "claims": len(bp.claims), "visible": visible},
                   ensure_ascii=False, indent=1) + "\n")
    code, out = (None, "")
    if spec:
        code, out = S.gate(spec)
    return RenderResult(series_id, folder, cut_id, cut_file, timeline_file, tl["duration_ms"], syn.tts_mode, note, provider_cards, take_versions,
                        store.stats.as_dict(), code, out, round(time.time() - t0, 1), delivered, chain_info, card_note, syn.timing,
                        first_word_ms, len(bp.claims), visible)


def _cut_keys(S: series.Series, cut: series.Version) -> dict:
    """take.key -> value for every parent take of a cut, plus the cut's own keys: what delta_vM_vN_keys compares."""
    out = {}
    for pid in cut.parents:
        v = S.get(pid)
        if v is None:
            continue
        g = canon.parse_gen(v.gen_line)
        name = (v.take_id or pid).lstrip("@").lower()
        for k, val in g.keys.items():
            out["%s.%s" % (name, k)] = val
    for k, val in canon.parse_gen(cut.gen_line).keys.items():
        out["cut.%s" % k] = val
    return out


def fanout(blueprint_path: str, variants_path: str, series_id: str, **kw) -> list:
    variants = blueprint.load_variants(variants_path)
    ids = [variant_series_id(series_id, v["id"]) for v in variants]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise EngineError("variants %s share the series folder %s once written in the series alphabet (letters, digits, hyphens); rename one"
                          % (", ".join(v["id"] for v in variants if variant_series_id(series_id, v["id"]) in dup), ", ".join(dup)))
    results = []
    for v, sid in zip(variants, ids):
        results.append(render(blueprint_path, sid, variant=v, **kw))
    return results


# ------------------------------------------------------------------ evolve (DNA-3)
_SHORTEN = re.compile(r"^((?:\S+\s+){1,4}\S+?)[,;:.!?]?(\s|$)")


def shorten_hook(text: str) -> str:
    """A shorter opening: the clause before the first comma, semicolon or colon when it has two words or more; else the
    first four words; a hook that is already that short stays."""
    m = re.match(r"^([^,;:]+)[,;:]\s+\S", text)
    if m and len(m.group(1).split()) >= 2:
        cut = m.group(1).strip()
    else:
        words = blueprint.TOKEN.findall(text)          # a {{shown|spoken}} respelling is one word
        if len(words) <= 4:
            return text
        cut = " ".join(words[:4]).rstrip(",;:")
    return cut + ("." if not cut.endswith((".", "!", "?")) else "")


def propose(bp: blueprint.Blueprint, why: str) -> tuple[blueprint.Blueprint, dict, str]:
    """The next blueprint as explicit key moves from the owner's words: (new blueprint, moves, one sentence)."""
    moves = series.propose_moves(why)
    nb = blueprint.apply_variant(bp, {"id": "proposal"})
    first_slot = next(iter(bp.slots()))
    changed = {}
    if "dlg" in moves or "txt" in moves:
        new_hook = shorten_hook(bp.slots()[first_slot])
        if new_hook != bp.slots()[first_slot]:
            nb = blueprint.apply_variant(nb, {"id": "proposal", "slots": {first_slot: new_hook}})
            changed["dlg"] = "the %s slot: %r -> %r" % (first_slot, bp.slots()[first_slot], new_hook)
            hook_take = next((s.take for s in bp.shots if s.start_slot == first_slot), None)
            if hook_take:
                card_txt = blueprint.shown_form(new_hook)          # a card shows; the respelling is for the voice only
                nb = blueprint.apply_variant(nb, {"id": "proposal", "takes": {hook_take: {"txt": card_txt}}})
                changed["txt"] = "%s txt -> %r" % (hook_take, card_txt)
    if "pal" in moves:
        # what changes between versions goes on the GEN line, what stays constant in the preset (MEDIA-CHAIN RULE keys)
        for t in list(nb.takes.values()):
            cur = nb.resolved_keys(t).get("pal")
            if cur is None or t.kind == "voice":
                continue
            if "high contrast" not in cur:
                new = cur + ", high contrast, pure white type"
                nb = blueprint.apply_variant(nb, {"id": "proposal", "takes": {t.id: {"pal": new}}})
                changed["pal"] = "pal on every visual take -> %r" % new
    # sed moves on every take whose request moved: a new run is a version, never the same GEN line twice; an unchanged
    # take is not run again at all, its stored artifact is reused (MEDIA-CHAIN RULE dice, BOUNDARY never the same line twice)
    moved = []
    for t in list(nb.takes.values()):
        if t.gen.keys == bp.takes[t.id].gen.keys and t.kind != "cut":
            continue
        sed = t.gen.keys.get("sed", "0")
        new_sed = str(int(sed) + 1) if sed.isdigit() else "1"
        nb = blueprint.apply_variant(nb, {"id": "proposal", "takes": {t.id: {"sed": new_sed}}})
        moved.append(t.id)
    changed["sed"] = "sed +1 on %s" % ", ".join(moved)
    keep = blueprint.live_claims(nb)                            # RULE facts: a claim for a number the proposal no longer says goes with it
    dropped = [c["name"] for c in nb.claims if c not in keep]
    if dropped:
        nb.claims = keep
        changed["claims"] = "dropped claim_%s (no longer said or shown)" % ", claim_".join(dropped)
    sentence = "v%s proposes: " % "next" + "; ".join("%s: %s" % (k, v) for k, v in changed.items())
    return nb, changed, sentence


def write_blueprint(nb: blueprint.Blueprint, bp_text: str, out_path: str) -> str:
    """Rewrite the blueprint text with the proposal's presets, script and GEN lines in place (every other line as it was)."""
    lines = bp_text.split("\n")
    out = []
    pending = None
    for line in lines:
        if line.startswith("::STATE{"):
            ent = blueprint.split_fields(line[len("::STATE{"):-1], ",")[0]
            if ent in nb.presets and nb.presets[ent].fields:
                p = nb.presets[ent]
                line = "::STATE{%s, %s}" % (ent, ", ".join("%s:%s" % (k, _state_val(v)) for k, v in p.fields.items()))
        elif line.startswith("::FACT{script|"):
            line = re.sub(r'value:".*?"\|conf', 'value:"%s"|conf' % nb.script.replace('"', "'"), line)
        elif line.startswith("::FACT{claim_"):
            m = re.match(r"::FACT\{claim_([^|}]+)", line)
            if m and m.group(1) not in {c["name"] for c in nb.claims}:
                continue                                        # the proposal dropped this claim (see propose)
        elif line.startswith("::FACT{") and "|id:@" in line:
            pending = re.search(r"\|id:(@[A-Z0-9_]+)", line).group(1)
        elif line.startswith("[GEN:") and pending:
            t = nb.takes.get(pending)
            if t:
                line = t.gen.text
            pending = None
        out.append(line)
    text = "\n".join(out)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    io.open(out_path, "w", encoding="utf-8", newline="\n").write(text)
    return out_path


def _state_val(v: str) -> str:
    return '"%s"' % v if any(c in v for c in ", ") else v


def evolve(series_folder: str, blueprint_path: Optional[str] = None, cut_version: Optional[str] = None) -> dict:
    """Read the owner's verdict on the latest (or named) cut. Every mode here is computed by f_v5 from the cut's perceived
    vector through MODULE::ROUTING rows, never assigned: unanswered -> cer 0.29 (unknown) -> M5; approved -> the vector
    as perceived; a proposal awaiting the owner's go -> aut below the STEP-5 gate -> M3; a proposal that repeats a
    recorded logical error -> aut 0.29 -> M6 (DNA-3). On a rejection, or a pending answer with a change, the lesson is
    written and the next blueprint proposed as key moves from the blueprint the cut was rendered from."""
    S = series.Series.load(series_folder)
    cut = S.get(cut_version) if cut_version else (S.cuts()[-1] if S.cuts() else None)
    if cut is None:
        raise EngineError("no cut in the series")
    if cut.kind != "cut":
        raise EngineError("evolve reads the owner's verdict on a cut; %s is a take (its verdict is settled by the cut it belongs to)" % cut.id)
    if cut.what == "pending" and cut.why == "pending":
        vec, mode = series.route_unanswered(cut.judge.vector)
        return {"mode": mode, "vector": vec, "sentence": "the owner has not answered %s yet; nothing to evolve from" % cut.id, "version": cut.id}
    if cut.what == "approved":
        return {"mode": canon.f_v5(cut.judge.vector), "vector": cut.judge.vector,
                "sentence": "%s is approved; the series stays open for the next ask" % cut.id, "version": cut.id}
    bp_path = blueprint_path or cut.blueprint
    if not bp_path or not os.path.isfile(bp_path):
        raise EngineError("no blueprint to evolve from: %s was rendered from %s; pass --blueprint" % (cut.id, cut.blueprint or "an unrecorded file"))
    bp = blueprint.parse(bp_path)
    if cut.variant:
        bp = blueprint.apply_variant(bp, cut.variant)
    drift = sealed_drift(S, cut, bp)
    if drift:
        raise EngineError("%s is not what %s was rendered from (sealed GEN keys differ: %s); evolve from %s%s" % (
            bp_path, cut.id, "; ".join(drift), cut.blueprint or "the file the cut was rendered from",
            " with its variant %s" % cut.variant.get("id") if cut.variant else ""))
    ledger = series.Ledger(os.path.join(series_folder, "dna3_lessons.jsonl"))
    tried = _logic_keys(S, cut)
    recorded = (next((r for r in ledger.rows() if r.get("series") == S.id and r.get("version") == cut.id and r.get("owner_words") == cut.why), None)
                or ledger.record(S.id, cut.id, cut.why, tried))          # one row per answer of the owner, in the owner's words
    nb, moves, sentence = propose(bp, cut.why)
    proposed = _logic_keys_from_blueprint(nb)
    repeat = ledger.repeats(proposed)
    if repeat:
        vec, mode = series.route_repeat(cut.judge.vector)
        return {"mode": mode, "vector": vec, "aut": vec["aut"], "sentence": "the proposal repeats a recorded logical error (%s, %s); the owner decides" % (repeat["version"], repeat["logic"]),
                "repeat_of": repeat, "version": cut.id, "lesson": recorded}
    n = int(cut.id[1:]) + 1
    out_path = os.path.join(proposals_dir(series_folder, S.id), "v%d.ilang.md" % n)
    same = lambda p: os.path.normcase(os.path.abspath(p))                 # noqa: E731
    rendered_from = next((c for c in S.cuts() if c.blueprint and same(c.blueprint) == same(out_path)), None)
    if rendered_from is not None:
        raise EngineError("%s is the blueprint %s was rendered from and stays as it is (a version's record is never edited); evolve the latest cut, %s"
                          % (_relpath(out_path), rendered_from.id, S.cuts()[-1].id))
    write_blueprint(nb, bp.text, out_path)
    vec, mode = series.route_awaiting_owner(cut.judge.vector)
    shown = _relpath(out_path)
    return {"mode": mode, "vector": vec, "sentence": sentence.replace("vnext", "v%d" % n), "moves": moves, "proposal": shown, "version": cut.id,
            "lesson": recorded, "from_blueprint": bp_path, "run": "imt render %s --series-id %s" % (shown, S.id)}


def proposals_dir(series_folder: str, series_id: str) -> str:
    """proposals/<ID>/ beside the series root: the series folder holds one .ilang.md and nothing else that ends in .ilang.md
    (MEDIA-CHAIN-MOTHER 1.2 RULE shape), so a proposed blueprint never lives inside it."""
    root = os.path.dirname(os.path.abspath(series_folder.rstrip("/" + os.sep)))
    return os.path.join(os.path.dirname(root), "proposals", series_id)


def _relpath(path: str) -> str:
    try:
        rel = os.path.relpath(path)
        return rel if not rel.startswith("..") else path
    except ValueError:
        return path


def sealed_drift(S: series.Series, cut: series.Version, bp: blueprint.Blueprint) -> list:
    """Takes whose sealed GEN keys differ from the blueprint's: a proposal starts from what was rendered, not from a file
    that has moved since (or from another file)."""
    out = []
    pairs = [(S.get(pid), None) for pid in cut.parents] + [(cut, bp.cut())]
    for v, t in pairs:
        if v is None:
            continue
        t = t or (bp.takes.get(v.take_id) if v.take_id else None)
        if t is None:
            continue
        sealed = canon.parse_gen(v.gen_line).keys
        if sealed != t.gen.keys:
            diff = sorted(k for k in set(sealed) | set(t.gen.keys) if sealed.get(k) != t.gen.keys.get(k))
            out.append("%s in %s: %s" % (t.id, v.id, ", ".join(diff)))
    return out


def _logic_keys(S: series.Series, cut: series.Version) -> dict:
    """The keys a rejected cut's logic rested on: the opening card's text and the grade of its preset, and the spoken hook."""
    keys = {}
    for pid in cut.parents:
        v = S.get(pid)
        if not v:
            continue
        g = canon.parse_gen(v.gen_line)
        if v.take_id and "HOOK" in v.take_id:
            keys["txt"] = g.keys.get("txt", "")
            if "pal" in g.keys:
                keys["pal"] = g.keys["pal"]
        if g.target == "@AUD":
            keys["dlg"] = g.keys.get("dlg", "")[:80]
    if "pal" not in keys:
        for line in S.presets:
            m = re.search(r'pal:("[^"]*"|[^,}]+)', line)
            if m:
                keys["pal"] = canon.unquote(m.group(1))
                break
    return keys


def _logic_keys_from_blueprint(bp: blueprint.Blueprint) -> dict:
    keys = {}
    hook = next((t for t in bp.take_list() if "HOOK" in t.id), None)
    if hook:
        keys["txt"] = hook.gen.keys.get("txt", "")
        keys["pal"] = bp.resolved_keys(hook).get("pal", "")
    voice = next((t for t in bp.take_list() if t.kind == "voice"), None)
    if voice:
        keys["dlg"] = voice.gen.keys.get("dlg", "")[:80]
    if "pal" not in keys:
        for p in bp.presets.values():
            if "pal" in p.fields:
                keys["pal"] = p.fields["pal"]
                break
    return keys
