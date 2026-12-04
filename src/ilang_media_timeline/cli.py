"""imt: the command line of ilang-media-timeline.

  imt init <dir> --id <ID>                      a blueprint folder from the demo, with a new ID
  imt check <blueprint.ilang.md>                grammar strict (canon validator), closed keys, slots, tracks, judge
  imt render <blueprint> --series-id <ID>       speak, cut on the words, render, seal, write the series, gate
      --tts auto|tencent|openai|edge|synthetic    auto: a vendor whose key is in the environment, else edge-tts, else synthetic
  imt fanout <blueprint> --variants v.json --series-id <ID>
  imt inspect <series folder>                   read every chain back, byte for byte
  imt verdict <series folder> --version v1 --status rejected --why "..."
  imt evolve <series folder> --blueprint <blueprint>
  imt gate <series folder> --spec <ilang-spec checkout>
Every command exits 0 on success and prints what it did; --json prints the record instead.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

from . import blueprint, chain, compositor, engine, series, sheet

FAILURES = (engine.EngineError, compositor.ToolMissing, series.SeriesError, chain.ChainError, blueprint.BlueprintError, RuntimeError, ValueError, OSError,
            KeyError, StopIteration, subprocess.TimeoutExpired)


def evolve_exit(mode: str) -> int:
    """0 when evolve did its work (M1-M4: a proposal written or an approved series left open), 1 when it could not
    (M5 nothing answered to evolve from, M6 the proposal repeats a recorded error)."""
    return 0 if mode not in ("M5", "M6") else 1

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def default_spec() -> str:
    return os.environ.get("IMT_SPEC") or os.path.join(os.path.dirname(ROOT), "ilang-spec")


def need_spec(spec: str) -> str:
    for f in ("ilang_grammar_validator.py", "ilang_judge_validator.py"):
        if not os.path.isfile(os.path.join(spec, f)):
            sys.exit("--spec: %s not found in %s (a read-only checkout of ilang-ai/ilang-spec; set IMT_SPEC)" % (f, spec))
    return spec


def emit(args, record: dict, text: str) -> None:
    print(json.dumps(record, ensure_ascii=False, indent=1) if args.json else text)


def cmd_init(a):
    from . import providers
    src = providers.DEMOS[getattr(a, "demo", "en")]
    os.makedirs(a.dir, exist_ok=True)
    for f in ("blueprint.ilang.md", "variants.json"):
        shutil.copyfile(os.path.join(src, f), os.path.join(a.dir, f))
    p = os.path.join(a.dir, "blueprint.ilang.md")
    text = re.sub(r"\[ID:[^\]]+\]", "[ID:%s]" % a.id, open(p, encoding="utf-8").read(), count=1)
    open(p, "w", encoding="utf-8", newline="\n").write(text)
    emit(a, {"dir": a.dir, "files": ["blueprint.ilang.md", "variants.json"]}, "blueprint folder %s (edit blueprint.ilang.md; imt check it)" % a.dir)
    return 0


def cmd_check(a):
    spec = need_spec(a.spec)
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(spec, "ilang_grammar_validator.py"), "--lint", a.blueprint, "--strict"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    grammar = [l for l in r.stdout.splitlines() if l.strip()][-1] if r.stdout.strip() else r.stderr.strip()
    try:
        bp = blueprint.parse(a.blueprint)
        findings = blueprint.check(bp)
        from . import canon
        j = canon.judge(bp.judge_vector, bp.judge_conf, bp.judge_reason)
        judge = "judge_default: f_v5 -> %s, S=%.2f; claims: %d" % (j.mode, j.score(), len(bp.claims))
    except Exception as e:                           # noqa: BLE001 - every parse failure is a finding
        findings, judge = [str(e)], "judge: not computed"
    ok = r.returncode == 0 and not findings
    emit(a, {"grammar_exit": r.returncode, "grammar": grammar, "findings": findings, "judge": judge, "ok": ok},
         "\n".join(["grammar strict: " + grammar, judge] + (["  " + f for f in findings] or ["blueprint checks: 0 findings"])))
    return 0 if ok else 1


def cmd_render(a):
    spec = need_spec(a.spec) if a.spec else None
    try:
        r = engine.render(a.blueprint, a.series_id, root=a.root, spec=spec, tts=a.tts, cards=a.cards, cache_root=a.cache, bgm=a.bgm)
    except FAILURES as e:
        print("render failed: %s" % e, file=sys.stderr)
        return 2
    lines = ["%s/%s: %s, %d ms, tts %s%s, cards %s%s, cache hits %d misses %d, %.1fs" % (
        r.folder, r.cut_file, r.cut_version, r.duration_ms, r.tts_mode + ("" if r.tts_timing == "native" else " (word times by %s)" % r.tts_timing),
        (" (%s)" % r.tts_note) if r.tts_note else "", r.card_provider,
        (" (%s)" % r.card_note) if r.card_note else "", r.cache["cache_hits"], r.cache["cache_misses"], r.seconds)]
    lines += ["  %s %s %s %s" % (t["version"], t["take"], t["file"], t["cache"]) for t in r.take_versions]
    lines.append("  delivered: %s" % json.dumps(r.delivered))
    lines.append("  chain: %s" % chain_sentence(r.chain))
    lines.append("  opening: first word at %d ms; claims: %d" % (r.first_word_ms, r.claims))
    if r.gate_exit is not None:
        lines.append("  gate exit %d: %s" % (r.gate_exit, r.gate_output.replace("\n", " | ")))
    emit(a, r.as_dict(), "\n".join(lines))
    return 0 if (r.gate_exit in (None, 0)) else 1


def chain_sentence(info: dict) -> str:
    """One line that says how the chains were sealed, from the render's own record."""
    return "%s; the cut's chain is its XMP sidecar (MC-CX-001)" % (
        "c2patool present, audio chains are C2PA assertions" if info.get("c2patool") else "c2patool absent, so audio chains are XMP sidecars, unsigned")


def cmd_fanout(a):
    spec = need_spec(a.spec) if a.spec else None
    try:
        rs = engine.fanout(a.blueprint, a.variants, a.series_id, root=a.root, spec=spec, tts=a.tts, cards=a.cards, cache_root=a.cache, bgm=a.bgm)
    except FAILURES as e:
        print("fanout failed: %s" % e, file=sys.stderr)
        return 2
    lines = []
    for r in rs:
        lines.append("%s: %s %d ms, tts %s%s, cards %s%s, cache hits %d misses %d, gate %s; chain: %s" % (
            r.series_id, r.cut_file, r.duration_ms, r.tts_mode, (" (%s)" % r.tts_note) if r.tts_note else "", r.card_provider,
            (" (%s)" % r.card_note) if r.card_note else "", r.cache["cache_hits"], r.cache["cache_misses"],
            "n/a" if r.gate_exit is None else r.gate_exit, chain_sentence(r.chain)))
    emit(a, [r.as_dict() for r in rs], "\n".join(lines))
    return 0 if all(r.gate_exit in (None, 0) for r in rs) else 1


def cmd_inspect(a):
    try:
        S = series.Series.load(a.series)
    except series.SeriesError as e:
        print("inspect failed: %s" % e, file=sys.stderr)
        return 2
    rows = S.inspect()
    ok = all(r["ok"] for r in rows)
    emit(a, {"series": S.id, "rows": rows, "ok": ok},
         "\n".join("%s %s %s %s%s" % ("ok  " if r["ok"] else "FAIL", r["version"], r["file"], r["how"], (": " + r["reason"]) if r.get("reason") else "") for r in rows)
         + "\n%d of %d chains read back byte for byte" % (sum(r["ok"] for r in rows), len(rows)))
    return 0 if ok else 1


def cmd_verdict(a):
    try:
        S = series.Series.load(a.series)
        v = S.verdict(a.version, a.status, a.why)
    except series.SeriesError as e:
        print("verdict refused: %s" % e, file=sys.stderr)
        return 2
    S.save()
    extra = (" settle_%s=%s" % (v.settle[0], v.settle[2])) if v.settle else ""
    emit(a, {"version": v.id, "what": v.what, "why": v.why, "settle": v.settle, "reading": v.reading}, "%s %s: %s%s" % (v.id, v.what, v.why, extra))
    return 0


def cmd_evolve(a):
    try:
        r = engine.evolve(a.series, a.blueprint, a.version)
    except FAILURES as e:
        print("evolve failed: %s" % e, file=sys.stderr)
        return 2
    emit(a, r, "%s: %s%s" % (r["mode"], r["sentence"], ("\n  next: " + r["run"]) if r.get("run") else ""))
    return evolve_exit(r["mode"])


def cmd_gate(a):
    spec = need_spec(a.spec)
    folder = a.series or a.series_opt
    if not folder:
        sys.exit("imt gate <series folder> [--spec X]  (or --series <folder>, the form of the book)")
    try:
        S = series.Series.load(folder)
    except series.SeriesError as e:
        print("gate failed: %s" % e, file=sys.stderr)
        return 2
    code, out = S.gate(spec)
    emit(a, {"exit": code, "output": out}, out)
    return code


def cmd_sheet(a):
    try:
        r = sheet.contact_sheet(a.series, a.version, a.out, a.every)
    except FAILURES as e:
        print("sheet failed: %s" % e, file=sys.stderr)
        return 2
    lines = ["%s: %d frames -> %s (index %s)" % (r["version"], r["count"], r["sheet"], r["index"])]
    lines += ["  %s %s %s%s" % (f["timecode"], f["slot"] or "-", f["word"], (" [%s]" % f["shot"]) if f["shot"] else "") for f in r["frames"]]
    emit(a, r, "\n".join(lines))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="imt", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print the record as JSON")
    common = argparse.ArgumentParser(add_help=False)                       # --json is accepted before or after the command
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print the record as JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    _add = sub.add_parser
    sub.add_parser = lambda name, **kw: _add(name, parents=[common], **kw)
    p = sub.add_parser("init"); p.add_argument("dir"); p.add_argument("--id", required=True)
    p.add_argument("--demo", choices=["en", "zh"], default="en", help="which demo blueprint to start from"); p.set_defaults(fn=cmd_init)
    p = sub.add_parser("check"); p.add_argument("blueprint"); p.add_argument("--spec", default=default_spec()); p.set_defaults(fn=cmd_check)
    for name, fn in (("render", cmd_render), ("fanout", cmd_fanout)):
        p = sub.add_parser(name); p.add_argument("blueprint"); p.add_argument("--series-id", required=True); p.add_argument("--root", default="series")
        p.add_argument("--spec", default=default_spec()); p.add_argument("--tts", choices=["auto", "tencent", "openai", "edge", "synthetic"], default="auto",
                                                              help="auto: a vendor whose key is in the environment (tencent, then openai), else edge-tts, else synthetic")
        p.add_argument("--cards", choices=["playwright", "pillow"], default="playwright"); p.add_argument("--cache", default=engine.DEFAULT_CACHE)
        p.add_argument("--bgm", default=None)
        if name == "fanout":
            p.add_argument("--variants", required=True)
        p.set_defaults(fn=fn)
    p = sub.add_parser("inspect"); p.add_argument("series"); p.set_defaults(fn=cmd_inspect)
    p = sub.add_parser("verdict"); p.add_argument("series"); p.add_argument("--version", required=True); p.add_argument("--status", required=True, choices=["approved", "rejected", "pending"])
    p.add_argument("--why", required=True); p.set_defaults(fn=cmd_verdict)
    p = sub.add_parser("evolve"); p.add_argument("series"); p.add_argument("--blueprint", default=None, help="default: the blueprint the cut was rendered from")
    p.add_argument("--version", default=None); p.set_defaults(fn=cmd_evolve)
    p = sub.add_parser("gate"); p.add_argument("series", nargs="?", default=None); p.add_argument("--series", dest="series_opt", default=None)
    p.add_argument("--spec", default=default_spec()); p.set_defaults(fn=cmd_gate)
    p = sub.add_parser("sheet"); p.add_argument("series"); p.add_argument("--version", default=None, help="default: the latest cut")
    p.add_argument("--every", type=int, default=2000, help="a frame every N ms besides the slot, shot and overlay edges")
    p.add_argument("--out", default=None, help="default: review/<ID>/ beside the series root"); p.set_defaults(fn=cmd_sheet)
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):                 # the owner's words print on any console; a saved verdict never reports a failure
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
