#!/usr/bin/env python3
"""Run the acceptance of ILANG-MEDIA-TIMELINE-ENGINE-BOOK (RUBRIC A1-A9) with real commands and write
acceptance-report.json: every exit code, the measured metrics, the artifact paths. Nothing here fakes a result:
a missing tool leaves its items failed and named.

  python tools/acceptance.py --spec ../ilang-spec [--series-id demo-vertical-001] [--tts auto|synthetic] [--cards playwright|pillow]
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(cmd, cwd=ROOT, timeout=1800):
    t0 = time.time()
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return {"cmd": " ".join(cmd), "exit": r.returncode, "seconds": round(time.time() - t0, 1),
            "stdout_tail": r.stdout.strip()[-1500:], "stderr_tail": r.stderr.strip()[-800:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--series-id", default="demo-vertical-001")
    ap.add_argument("--tts", default="auto")
    ap.add_argument("--cards", default="playwright")
    ap.add_argument("--fresh", action="store_true", help="remove series/<ID>* and the cache first")
    a = ap.parse_args()
    spec = os.path.abspath(a.spec)
    sid = a.series_id
    imt = [PY, "-X", "utf8", "-m", "ilang_media_timeline.cli"]
    env_note = {"python": sys.version.split()[0]}
    if a.fresh:
        for d in [os.path.join(ROOT, "series", n) for n in os.listdir(os.path.join(ROOT, "series"))] if os.path.isdir(os.path.join(ROOT, "series")) else []:
            if os.path.basename(d).startswith(sid):
                shutil.rmtree(d, ignore_errors=True)
        shutil.rmtree(os.path.join(ROOT, ".imt-cache"), ignore_errors=True)
    bp = os.path.join("examples", "demo-vertical", "blueprint.ilang.md")
    variants = os.path.join("examples", "demo-vertical", "variants.json")
    series_dir = os.path.join("series", sid)
    R = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "spec": spec, "tts": a.tts, "cards": a.cards, "items": {}}
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    os.environ["PYTHONPATH"] = os.path.join(ROOT, "src")

    # A1 license
    R["items"]["A1"] = {"exit": 0 if os.path.isfile(os.path.join(ROOT, "LICENSE")) and "MIT License" in io.open(os.path.join(ROOT, "LICENSE"), encoding="utf-8").read() else 1,
                        "cmd": "LICENSE exists and is MIT"}
    # A2 tests
    R["items"]["A2"] = run([PY, "-m", "pytest", "-q"])
    # check (not a rubric item, the book's ACCEPTANCE step 1)
    R["items"]["check"] = run(imt + ["check", bp, "--spec", spec])
    # A3 render v1
    R["items"]["A3"] = run(imt + ["render", bp, "--series-id", sid, "--spec", spec, "--tts", a.tts, "--cards", a.cards, "--json"])
    try:
        R["items"]["A3"]["record"] = json.loads(R["items"]["A3"]["stdout_tail"]) if R["items"]["A3"]["stdout_tail"].startswith("{") else None
    except ValueError:
        R["items"]["A3"]["record"] = None
    if R["items"]["A3"]["record"] is None and R["items"]["A3"]["exit"] == 0:
        rec_path = os.path.join(ROOT, series_dir, "render_v1.json")
        R["items"]["A3"]["record"] = json.load(io.open(rec_path, encoding="utf-8")) if os.path.isfile(rec_path) else None
    # A4 fanout
    R["items"]["A4"] = run(imt + ["fanout", bp, "--variants", variants, "--series-id", sid, "--spec", spec, "--tts", a.tts, "--cards", a.cards])
    fan = {}
    for vid in ("variant_a", "variant_b"):
        p = os.path.join(ROOT, "series", "%s-%s" % (sid, vid), "render_v1.json")
        tl = os.path.join(ROOT, "series", "%s-%s" % (sid, vid), "timeline_v1.json")
        if os.path.isfile(p):
            d = json.load(io.open(p, encoding="utf-8"))
            fan[vid] = {"cache_hits": d["cache"]["cache_hits"], "cache_misses": d["cache"]["cache_misses"], "tts_mode": d["tts_mode"],
                        "duration_ms": json.load(io.open(tl, encoding="utf-8"))["duration_ms"] if os.path.isfile(tl) else None}
    base_tl = os.path.join(ROOT, series_dir, "timeline_v1.json")
    fan["master_duration_ms"] = json.load(io.open(base_tl, encoding="utf-8"))["duration_ms"] if os.path.isfile(base_tl) else None
    R["items"]["A4"]["metrics"] = fan
    ok4 = R["items"]["A4"]["exit"] == 0 and all(v.get("cache_hits", 0) >= 1 for k, v in fan.items() if k.startswith("variant")) \
        and len({fan.get(k, {}).get("duration_ms") for k in ("variant_a", "variant_b")} | {fan["master_duration_ms"]}) == 3
    R["items"]["A4"]["pass"] = ok4
    # A5 inspect (master and both variants)
    R["items"]["A5"] = run(imt + ["inspect", series_dir])
    for vid in ("variant_a", "variant_b"):
        R["items"]["A5_" + vid] = run(imt + ["inspect", os.path.join("series", "%s-%s" % (sid, vid))])
    # ACCEPTANCE step 5: verdict, evolve, render v2, verdict v2
    R["items"]["verdict_v1"] = run(imt + ["verdict", series_dir, "--version", "v1", "--status", "rejected", "--why", "Opening hook is too slow and caption contrast is weak"])
    R["items"]["evolve"] = run(imt + ["evolve", series_dir, "--blueprint", bp, "--json"])
    ev = json.loads(R["items"]["evolve"]["stdout_tail"]) if R["items"]["evolve"]["stdout_tail"].startswith("{") else {}
    R["items"]["evolve"]["record"] = ev
    if ev.get("proposal"):
        R["items"]["render_v2"] = run(imt + ["render", ev["proposal"], "--series-id", sid, "--spec", spec, "--tts", a.tts, "--cards", a.cards])
        R["items"]["verdict_v2"] = run(imt + ["verdict", series_dir, "--version", "v2", "--status", "approved", "--why", "Faster opening and crisp contrast, ship it"])
    # the DNA-3 block: a second evolve on a re-rejected identical logic -> M6, shown through the library (no third render)
    code = ("import sys,os,json;sys.path.insert(0,%r);from ilang_media_timeline import series,engine;"
            "S=series.Series.load(%r);L=series.Ledger(os.path.join(%r,'dna3_lessons.jsonl'));"
            "rep=L.repeats(engine._logic_keys(S,S.get('v1')));vec,mode=series.route_repeat(S.get('v1').judge.vector);"
            "print(json.dumps({'repeat_found':bool(rep),'mode':mode,'aut':vec['aut']}))") % (os.path.join(ROOT, "src"), os.path.join(ROOT, series_dir), os.path.join(ROOT, series_dir))
    R["items"]["dna3_block"] = run([PY, "-X", "utf8", "-c", code])
    # A6
    R["items"]["A6"] = run([PY, "-m", "pytest", "-q", "tests/test_series_and_evolve.py"])
    # A7 grammar on the series document
    R["items"]["A7"] = run([PY, "-X", "utf8", os.path.join(spec, "ilang_grammar_validator.py"), "--lint", os.path.join(series_dir, sid + ".ilang.md"), "--strict"])
    # A8 judge selftest
    R["items"]["A8"] = run([PY, "-X", "utf8", os.path.join(spec, "ilang_judge_validator.py"), "--selftest"])
    # A9 gate
    R["items"]["A9"] = run([PY, "-X", "utf8", os.path.join("tools", "check_series.py"), "--spec", spec, "--only", series_dir])
    R["items"]["A9_variants"] = run([PY, "-X", "utf8", os.path.join("tools", "check_series.py"), "--spec", spec,
                                     "--only", os.path.join("series", sid + "-variant_a"), "--only", os.path.join("series", sid + "-variant_b")])
    R["items"]["gate_cmd"] = run(imt + ["gate", series_dir, "--spec", spec])
    rubric = {k: R["items"][k].get("pass", R["items"][k]["exit"] == 0) for k in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9")}
    R["rubric"] = rubric
    R["all_pass"] = all(rubric.values())
    R["tools"] = env_note
    out = os.path.join(ROOT, "acceptance-report.json")
    io.open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(R, ensure_ascii=False, indent=1) + "\n")
    for k, v in rubric.items():
        print("%s %s" % (k, "PASS" if v else "FAIL"))
    print("report:", out)
    return 0 if R["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
