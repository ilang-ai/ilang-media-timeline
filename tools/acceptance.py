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
            "stdout_tail": r.stdout.strip()[-1500:], "stderr_tail": r.stderr.strip()[-800:], "_stdout": r.stdout}


def record_of(item):
    """The JSON a --json command printed, parsed from the whole stdout (never from a tail)."""
    s = item.get("_stdout", "").strip()
    if s[:1] in ("{", "["):
        try:
            return json.loads(s)
        except ValueError:
            return None
    return None


def probe_mp4(path):
    """ffprobe readback of a delivered MP4: the streams and the container, as ffprobe reports them."""
    from ilang_media_timeline import compositor
    if not os.path.isfile(path):
        return {"exists": False}
    r = subprocess.run([compositor.ffprobe(), "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,channels:format=duration,size",
                        "-of", "json", path], capture_output=True, text=True, encoding="utf-8", errors="replace")
    d = json.loads(r.stdout or "{}")
    v = [s for s in d.get("streams", []) if s.get("codec_type") == "video"]
    a = [s for s in d.get("streams", []) if s.get("codec_type") == "audio"]
    return {"exists": True, "video": (v[0].get("codec_name"), v[0].get("pix_fmt"), "%sx%s" % (v[0].get("width"), v[0].get("height")), v[0].get("r_frame_rate")) if v else None,
            "audio": (a[0].get("codec_name"), a[0].get("channels")) if a else None,
            "duration_s": round(float(d.get("format", {}).get("duration", 0)), 3), "bytes": int(d.get("format", {}).get("size", 0))}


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
        shutil.rmtree(os.path.join(ROOT, "proposals", sid), ignore_errors=True)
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
    rec_path = os.path.join(ROOT, series_dir, "render_v1.json")
    R["items"]["A3"]["record"] = json.load(io.open(rec_path, encoding="utf-8")) if os.path.isfile(rec_path) else record_of(R["items"]["A3"])
    R["items"]["A3"]["ffprobe"] = probe_mp4(os.path.join(ROOT, series_dir, "v1-cut.mp4"))
    pr = R["items"]["A3"]["ffprobe"]
    R["items"]["A3"]["pass"] = (R["items"]["A3"]["exit"] == 0 and pr.get("exists") and pr["video"] and pr["video"][0] == "h264"
                                and pr["video"][1] == "yuv420p" and pr["video"][2] == "1080x1920" and pr["audio"] and pr["audio"][0] == "aac"
                                and pr["duration_s"] > 0)
    # A4 fanout
    R["items"]["A4"] = run(imt + ["fanout", bp, "--variants", variants, "--series-id", sid, "--spec", spec, "--tts", a.tts, "--cards", a.cards])
    fan = {}
    vfolder = lambda vid: os.path.join("series", "%s-%s" % (sid, vid.replace("_", "-")))      # engine.variant_series_id: the series alphabet
    for vid in ("variant_a", "variant_b"):
        p = os.path.join(ROOT, vfolder(vid), "render_v1.json")
        tl = os.path.join(ROOT, vfolder(vid), "timeline_v1.json")
        if os.path.isfile(p):
            d = json.load(io.open(p, encoding="utf-8"))
            fan[vid] = {"cache_hits": d["cache"]["cache_hits"], "cache_misses": d["cache"]["cache_misses"], "tts_mode": d["tts_mode"],
                        "duration_ms": json.load(io.open(tl, encoding="utf-8"))["duration_ms"] if os.path.isfile(tl) else None}
    base_tl = os.path.join(ROOT, series_dir, "timeline_v1.json")
    fan["master_duration_ms"] = json.load(io.open(base_tl, encoding="utf-8"))["duration_ms"] if os.path.isfile(base_tl) else None
    R["items"]["A4"]["metrics"] = fan
    durations = [fan.get(k, {}).get("duration_ms") for k in ("variant_a", "variant_b")] + [fan["master_duration_ms"]]
    ok4 = (R["items"]["A4"]["exit"] == 0 and "variant_a" in fan and "variant_b" in fan
           and all(v.get("cache_hits", 0) >= 1 for k, v in fan.items() if k.startswith("variant"))
           and all(d is not None and d > 0 for d in durations) and len(set(durations)) == 3)
    R["items"]["A4"]["pass"] = ok4
    # A5 inspect (master and both variants)
    R["items"]["A5"] = run(imt + ["inspect", series_dir])
    for vid in ("variant_a", "variant_b"):
        R["items"]["A5_" + vid] = run(imt + ["inspect", vfolder(vid)])
    # ACCEPTANCE step 5: verdict, evolve, render v2, verdict v2
    R["items"]["verdict_v1"] = run(imt + ["verdict", series_dir, "--version", "v1", "--status", "rejected", "--why", "Opening hook is too slow and caption contrast is weak"])
    R["items"]["evolve"] = run(imt + ["evolve", series_dir, "--blueprint", bp, "--json"])
    ev = record_of(R["items"]["evolve"]) or {}
    R["items"]["evolve"]["record"] = ev
    if ev.get("proposal"):
        R["items"]["render_v2"] = run(imt + ["render", ev["proposal"], "--series-id", sid, "--spec", spec, "--tts", a.tts, "--cards", a.cards, "--json"])
        rec2 = os.path.join(ROOT, series_dir, "render_v2.json")
        R["items"]["render_v2"]["record"] = json.load(io.open(rec2, encoding="utf-8")) if os.path.isfile(rec2) else record_of(R["items"]["render_v2"])
        R["items"]["render_v2"]["ffprobe"] = probe_mp4(os.path.join(ROOT, series_dir, "v2-cut.mp4"))
        R["items"]["verdict_v2"] = run(imt + ["verdict", series_dir, "--version", "v2", "--status", "approved", "--why", "Faster opening and crisp contrast, ship it"])
    else:
        R["items"]["render_v2"] = {"exit": 1, "cmd": "not run: evolve returned no proposal", "seconds": 0, "stdout_tail": "", "stderr_tail": ""}
    # the DNA-3 block: a second evolve on a re-rejected identical logic -> M6, shown through the library (no third render)
    code = ("import sys,os,json;sys.path.insert(0,%r);from ilang_media_timeline import series,engine;"
            "S=series.Series.load(%r);L=series.Ledger(os.path.join(%r,'dna3_lessons.jsonl'));"
            "rep=L.repeats(engine._logic_keys(S,S.get('v1')));vec,mode=series.route_repeat(S.get('v1').judge.vector);"
            "print(json.dumps({'repeat_found':bool(rep),'mode':mode,'aut':vec['aut']}));sys.exit(0 if (rep and mode=='M6' and vec['aut']==0.29) else 1)") % (os.path.join(ROOT, "src"), os.path.join(ROOT, series_dir), os.path.join(ROOT, series_dir))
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
                                     "--only", vfolder("variant_a"), "--only", vfolder("variant_b")])
    R["items"]["gate_cmd"] = run(imt + ["gate", "--spec", spec, "--series", series_dir])      # the book's literal form (ACCEPTANCE step 6)
    for v in ("variant_a", "variant_b"):
        R["items"]["A4"].setdefault("ffprobe", {})[v] = probe_mp4(os.path.join(ROOT, vfolder(v), "v1-cut.mp4"))
    # the ACCEPTANCE steps outside the rubric letters must also have run and exited 0
    steps = {k: R["items"][k]["exit"] == 0 for k in ("check", "verdict_v1", "evolve", "render_v2", "verdict_v2", "dna3_block", "A5_variant_a", "A5_variant_b", "A9_variants", "gate_cmd") if k in R["items"]}
    steps["settle_v1_held"] = "::FACT{settle_v1|reading:reading_v1|by:the_verdict_on_v2|value:held|conf:confirmed}" in         (io.open(os.path.join(ROOT, series_dir, sid + ".ilang.md"), encoding="utf-8").read() if os.path.isfile(os.path.join(ROOT, series_dir, sid + ".ilang.md")) else "")
    R["acceptance_steps"] = steps
    for it in R["items"].values():
        it.pop("_stdout", None)
    rubric = {k: R["items"][k].get("pass", R["items"][k]["exit"] == 0) for k in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9")}
    R["rubric"] = rubric
    R["all_pass"] = all(rubric.values()) and all(steps.values())
    R["tools"] = env_note
    out = os.path.join(ROOT, "acceptance-report.json")
    io.open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(R, ensure_ascii=False, indent=1) + "\n")
    for k, v in rubric.items():
        print("%s %s" % (k, "PASS" if v else "FAIL"))
    print("steps:", " ".join("%s=%s" % (k, "ok" if v else "FAIL") for k, v in steps.items()))
    print("report:", out)
    return 0 if R["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
