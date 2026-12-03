#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The gate of the i-Lang/media-chain dataset. Code decides; nobody reads a submission for it.

  python tools/check_series.py --spec <ilang-spec checkout> [--root .] [--only series/<ID>] [--json out.json]
  python tools/check_series.py --spec <ilang-spec checkout> --selftest

For every folder series/<ID>/ it checks, in this order, and stops at the first failure of a series:

  1 one document    the folder holds exactly one *.ilang.md, with [TYPE:media_chain_series] in its header
  2 grammar         the document passes the canon grammar validator in strict mode (ilang_grammar_validator.py)
  3 judgment        every ::JUDGE{v5.0} block parses in the frozen form and its M line is the mode the reference f_v5
                    computes from its V line (ilang_judge_validator.py); a mode name inside R is text
  4 chain           every payload FACT (::FACT{<v>_payload|file:<name>|assertion:ai.ilang.chain|...}) names a file in
                    the folder, and the chain read from that file is byte for byte the payload the document shows:
                    the GEN line, a newline, the four JUDGE lines, a newline. The chain is read from the first of:
                    a PNG text chunk (iTXt, tEXt or zTXt) with the keyword ai.ilang.chain; a sidecar <file>.xmp that
                    contains the payload verbatim; a C2PA assertion labelled ai.ilang.chain, read with c2patool when
                    it is on PATH (JPEG, MP4 and other C2PA carriers; the label-keyed assertion store that c2patool
                    0.29.0 prints with --detailed and the label fields of earlier output are both read)
  5 verdict         every payload has a ::DECIDE{@OWNER} line with the same version in its context, what is approved,
                    rejected or pending, and why is not the placeholder of the demo series; the words are the
                    submitter's own and nothing here judges them

Exit 0 when every checked series passes, 1 otherwise. The verdict lines are the whole output; a failing series keeps
its reason verbatim. Standard library only; the two validators come from the ilang-spec checkout given with --spec.
"""
import argparse
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

LABEL = b"ai.ilang.chain"
PLACEHOLDER = "placeholder_for_the_owner's_words"
PAYLOAD_FACT = re.compile(r"^::FACT\{(?P<v>[A-Za-z0-9]+)_payload\|file:(?P<file>[^|}]+)\|assertion:ai\.ilang\.chain(?:\|[^}]*)?\}\s*$")
DECIDE = re.compile(r"^::DECIDE\{@OWNER\}\{(?P<body>.*)\}\s*$")
HEADER_TYPE = "[TYPE:media_chain_series]"


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ reading a chain out of a file
def png_text_chunks(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    i, out = 8, []
    while i + 8 <= len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]
        t = data[i + 4:i + 8]
        d = data[i + 8:i + 8 + n]
        i += 12 + n
        if t == b"tEXt":
            kw, _, txt = d.partition(b"\x00")
            out.append((kw, txt))
        elif t == b"zTXt":
            kw, _, rest = d.partition(b"\x00")
            try:
                out.append((kw, zlib.decompress(rest[1:])))
            except zlib.error:
                pass
        elif t == b"iTXt":
            kw, _, rest = d.partition(b"\x00")
            if len(rest) < 2:
                continue
            comp, rest = rest[0], rest[2:]
            _, _, rest = rest.partition(b"\x00")          # language tag
            _, _, txt = rest.partition(b"\x00")           # translated keyword
            if comp:
                try:
                    txt = zlib.decompress(txt)
                except zlib.error:
                    continue
            out.append((kw, txt))
        if t == b"IEND":
            break
    return out


def c2pa_assertion(path):
    """The data of the first C2PA assertion whose label starts with ai.ilang.chain, via c2patool; None without it."""
    tool = shutil.which("c2patool")
    if not tool:
        return None, "c2patool not on PATH"
    try:
        r = subprocess.run([tool, path, "--detailed"], capture_output=True, text=True, encoding="utf-8", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "c2patool: %s" % e
    if r.returncode != 0:
        return None, "c2patool: " + (r.stderr or r.stdout).strip()[:200]
    try:
        doc = json.loads(r.stdout)
    except ValueError:
        return None, "c2patool: output is not JSON"
    return chain_from_c2pa_json(doc)


def chain_from_c2pa_json(doc):
    """The chain bytes from a c2patool JSON report, or (None, reason). Two shapes are read: an object whose label
    field starts with ai.ilang.chain and that carries data (c2patool up to 0.27), and an assertion store keyed by
    label, where the key starts with ai.ilang.chain and the value is the assertion or its data (c2patool 0.29.0
    with --detailed). The first match wins; the data may be a string, an object with a chain string, or any JSON."""
    found = []

    def walk(o):
        if isinstance(o, dict):
            label = o.get("label")
            if isinstance(label, str) and label.startswith("ai.ilang.chain") and "data" in o:
                found.append(o["data"])
            for k, v in o.items():
                if isinstance(k, str) and k.startswith("ai.ilang.chain"):
                    found.append(v["data"] if isinstance(v, dict) and "data" in v else v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(doc)
    if not found:
        return None, "c2patool read the manifest but found no assertion labelled ai.ilang.chain"
    d = found[0]
    if isinstance(d, str):
        return d.encode("utf-8"), None
    if isinstance(d, dict) and isinstance(d.get("chain"), str):
        return d["chain"].encode("utf-8"), None
    return json.dumps(d, ensure_ascii=False).encode("utf-8"), None


def read_chain(path, payload):
    """(chain bytes or None, how it was read, reason when None)."""
    data = io.open(path, "rb").read()
    chunks = png_text_chunks(data)
    if chunks is not None:
        for kw, txt in chunks:
            if kw == LABEL:
                return txt, "PNG text chunk ai.ilang.chain", None
    sidecar = path + ".xmp"
    if os.path.exists(sidecar):
        xmp = io.open(sidecar, "rb").read()
        if payload in xmp:
            return payload, "XMP sidecar " + os.path.basename(sidecar), None
        return None, "XMP sidecar", "the sidecar %s does not contain the payload verbatim" % os.path.basename(sidecar)
    chain, why = c2pa_assertion(path)
    if chain is not None:
        return chain, "C2PA assertion ai.ilang.chain", None
    if chunks is not None:
        return None, "PNG", "no text chunk ai.ilang.chain in the PNG, no sidecar %s" % os.path.basename(sidecar)
    return None, "file", "no sidecar %s and no C2PA assertion (%s)" % (os.path.basename(sidecar), why)


# ------------------------------------------------------------------ the document
def parse_series(text):
    """[(version, file, payload_bytes, judge_lines)] and {version: decide_body}; raises ValueError."""
    lines = text.split("\n")
    payloads, decides = [], {}
    i = 0
    while i < len(lines):
        m = PAYLOAD_FACT.match(lines[i])
        if m:
            j = i + 1
            while j < len(lines) and not lines[j].startswith("[GEN:"):
                if lines[j].startswith("::") or j - i > 3:
                    raise ValueError("%s_payload: no GEN line within three lines of the FACT" % m.group("v"))
                j += 1
            if j >= len(lines):
                raise ValueError("%s_payload: no GEN line follows the FACT" % m.group("v"))
            gen = lines[j]
            judge = lines[j + 1:j + 5]
            if len(judge) != 4 or judge[0].strip() != "::JUDGE{v5.0}":
                raise ValueError("%s_payload: the GEN line is not followed by a four-line ::JUDGE{v5.0} block" % m.group("v"))
            payload = (gen + "\n" + "\n".join(judge) + "\n").encode("utf-8")
            payloads.append((m.group("v"), m.group("file").strip(), payload, judge))
            i = j + 5
            continue
        d = DECIDE.match(lines[i])
        if d:
            body = dict(kv.split(":", 1) for kv in d.group("body").split("|") if ":" in kv)
            ctx = body.get("context", "")
            v = ctx.split("_")[0] if ctx else ""
            decides[v] = body
        i += 1
    return payloads, decides


def check_series(folder, spec, strict_cmd=True):
    """verdict dict for one series folder."""
    sid = os.path.basename(folder.rstrip("/\\"))
    docs = sorted(f for f in os.listdir(folder) if f.endswith(".ilang.md"))
    if len(docs) != 1:
        return dict(series=sid, verdict="fail", step="document", reason="%d .ilang.md files in the folder, expected one" % len(docs))
    doc = os.path.join(folder, docs[0])
    text = io.open(doc, encoding="utf-8", newline="").read()
    if "\r\n" in text:
        return dict(series=sid, verdict="fail", step="document", reason="CRLF line ends; the chain is written with LF")
    if HEADER_TYPE not in text.split("\n", 3)[1] if text.count("\n") >= 1 else True:
        return dict(series=sid, verdict="fail", step="document", reason="the second line does not carry " + HEADER_TYPE)
    # 2 grammar
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(spec, "ilang_grammar_validator.py"), "--lint", doc, "--strict"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        tail = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()][-3:]
        return dict(series=sid, verdict="fail", step="grammar", reason="strict grammar: " + " | ".join(tail))
    # 3 judgment
    jv = load_module(os.path.join(spec, "ilang_judge_validator.py"), "ilang_judge_validator")
    blocks = jv.extract_blocks(text)
    if not blocks:
        return dict(series=sid, verdict="fail", step="judgment", reason="no ::JUDGE{v5.0} block in the document")
    for n, (b, nxt) in enumerate(blocks, 1):
        try:
            vec, mode, conf, _ = jv.parse_judge_block(b)
        except ValueError as e:
            return dict(series=sid, verdict="fail", step="judgment", reason="block %d: schema: %s" % (n, e))
        if jv.EXTRA_FIELD.match(nxt.strip()) and not nxt.strip().startswith("::"):
            return dict(series=sid, verdict="fail", step="judgment", reason="block %d: extra field after the R line" % n)
        ref = jv.f_v5(vec)
        if mode != ref:
            return dict(series=sid, verdict="fail", step="judgment", reason="block %d: M says %s, f_v5 computes %s" % (n, mode, ref))
    # 4 chain
    try:
        payloads, decides = parse_series(text)
    except ValueError as e:
        return dict(series=sid, verdict="fail", step="chain", reason=str(e))
    if not payloads:
        return dict(series=sid, verdict="fail", step="chain", reason="no payload FACT (::FACT{<v>_payload|file:<name>|assertion:ai.ilang.chain|...})")
    read = []
    for v, fname, payload, _ in payloads:
        if "/" in fname or "\\" in fname or fname.startswith("."):
            return dict(series=sid, verdict="fail", step="chain", reason="%s: file:%s must be a plain name inside the series folder" % (v, fname))
        path = os.path.join(folder, fname)
        if not os.path.isfile(path):
            return dict(series=sid, verdict="fail", step="chain", reason="%s: file %s is not in the folder" % (v, fname))
        chain, how, why = read_chain(path, payload)
        if chain is None:
            return dict(series=sid, verdict="fail", step="chain", reason="%s: %s: %s" % (v, fname, why))
        if chain != payload:
            return dict(series=sid, verdict="fail", step="chain", reason="%s: %s: the chain in the file (%d bytes, %s) is not the payload in the document (%d bytes)"
                        % (v, fname, len(chain), how, len(payload)))
        read.append(dict(version=v, file=fname, bytes=len(payload), read_from=how))
    # 5 verdict
    for v, fname, _, _ in payloads:
        d = decides.get(v)
        if d is None:
            return dict(series=sid, verdict="fail", step="verdict", reason="%s: no ::DECIDE{@OWNER} line with context:%s_..." % (v, v))
        what = d.get("what", "").strip()
        why = d.get("why", "").strip().strip('"')
        if what not in ("approved", "rejected", "pending"):
            return dict(series=sid, verdict="fail", step="verdict", reason="%s: what:%s is not approved, rejected or pending" % (v, what))
        if not why or why == PLACEHOLDER:
            return dict(series=sid, verdict="fail", step="verdict", reason="%s: why is empty or still the placeholder; write your own words" % v)
    return dict(series=sid, verdict="pass", document=docs[0], versions=read)


def selftest(spec):
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ex = os.path.join(here, "examples")
    tmp = tempfile.mkdtemp(prefix="media-chain-selftest-")
    results = []
    # a. the demo series as shipped: placeholder verdicts and files that are not in the folder -> fail at step chain
    a = os.path.join(tmp, "series", "A-DEMO-AS-IS"); os.makedirs(a)
    shutil.copy(os.path.join(ex, "SERIES-001.ilang.md"), a)
    results.append(("demo series as shipped fails (its files are not in the folder)", check_series(a, spec), "fail", "chain"))
    # b. the negative test: six defective blocks -> fail at step judgment
    b = os.path.join(tmp, "series", "B-BAD"); os.makedirs(b)
    bad = io.open(os.path.join(ex, "BAD-001.ilang.md"), encoding="utf-8", newline="").read()
    bad = re.sub(r"\[TYPE:[^\]]*\]", HEADER_TYPE, bad, count=1)        # headed as a series, so the blocks are reached
    io.open(os.path.join(b, "B-BAD.ilang.md"), "w", encoding="utf-8", newline="\n").write(bad)
    results.append(("BAD-001 (headed as a series) is refused at judgment", check_series(b, spec), "fail", "judgment"))
    # c. the signed demo PNG with its v1 chain inside, a one-version series with words in the verdict -> pass
    c = os.path.join(tmp, "series", "C-SIGNED-PNG"); os.makedirs(c)
    shutil.copy(os.path.join(ex, "claude-signed-with-chain-2026-11-15.png"), c)
    src = io.open(os.path.join(ex, "SERIES-001.ilang.md"), encoding="utf-8", newline="").read()
    v1 = src.index("::FACT{v1_payload"); v1_end = src.index("::FACT{v2_payload")
    block = src[v1:v1_end].replace("file:out/banner_v1.png", "file:claude-signed-with-chain-2026-11-15.png")
    block = block.replace("why:" + PLACEHOLDER, 'why:"the maintainer\'s gate test: the chain the tester wrote into this file"')
    doc = (src[:src.index("::FACT{v1_payload")] + block.rstrip("\n") + "\n\n"
           "::PROGRESS{date:2026-11-16|done:v1_checked|next:none|unverified:none}\n"
           "[READ:@LOCAL|path=out/]=>[CHEK|whr=assertion_read_back]=>[Ω]\n::ILANG::v5.0\n")
    doc = doc.replace("[ID:ILANG-MEDIA-CHAIN-DEMO-001]", "[ID:ILANG-MEDIA-CHAIN-SELFTEST-C]")
    io.open(os.path.join(c, "C-SIGNED-PNG.ilang.md"), "w", encoding="utf-8", newline="\n").write(doc)
    results.append(("signed demo PNG: chain read back equals the v1 payload, verdict in words", check_series(c, spec), "pass", None))
    # d. the same series with the mode edited inside the document -> fail at judgment (M1 -> M3 against f_v5)
    d = os.path.join(tmp, "series", "D-WRONG-MODE"); os.makedirs(d)
    shutil.copy(os.path.join(ex, "claude-signed-with-chain-2026-11-15.png"), d)
    io.open(os.path.join(d, "D.ilang.md"), "w", encoding="utf-8", newline="\n").write(doc.replace("M:M1|conf:0.86", "M:M3|conf:0.86"))
    results.append(("mode edited in the document is refused at judgment", check_series(d, spec), "fail", "judgment"))
    # e. the same series with one word of the reason changed in the document -> fail at chain (payload != chunk)
    e = os.path.join(tmp, "series", "E-EDITED-R"); os.makedirs(e)
    shutil.copy(os.path.join(ex, "claude-signed-with-chain-2026-11-15.png"), e)
    io.open(os.path.join(e, "E.ilang.md"), "w", encoding="utf-8", newline="\n").write(doc.replace("regenerable_at_no_cost", "regenerable_at_low_cost"))
    results.append(("reason edited in the document no longer matches the chain in the file", check_series(e, spec), "fail", "chain"))
    # f. the unsigned demo PNG (no chunk) -> fail at chain
    f = os.path.join(tmp, "series", "F-NO-CHAIN"); os.makedirs(f)
    shutil.copy(os.path.join(ex, "claude-signed-2026-11-15.png"), os.path.join(f, "claude-signed-with-chain-2026-11-15.png"))
    io.open(os.path.join(f, "F.ilang.md"), "w", encoding="utf-8", newline="\n").write(doc)
    results.append(("a file without a chain is refused at chain", check_series(f, spec), "fail", "chain"))
    # g. c2patool up to 0.27: assertions as a list of objects with a label field -> the chain is read
    payload = chr(10).join(["GEN line", "::JUDGE{v5.0}", "V:[...]", "M:M1|conf:0.86", "R:..."]) + chr(10)
    old_shape = {"manifests": {"urn:x": {"assertions": [{"label": "c2pa.actions", "data": {}}, {"label": "ai.ilang.chain", "data": {"chain": payload}}]}}}
    g, _ = chain_from_c2pa_json(old_shape)
    results.append(("c2patool 0.27 report (label fields) yields the chain", dict(verdict="pass" if g == payload.encode("utf-8") else "fail", step="chain", reason="read %r" % g), "pass", None))
    # h. c2patool 0.29.0 --detailed: an assertion store keyed by label -> the chain is read
    new_shape = {"manifests": {"urn:x": {"assertion_store": {"c2pa.actions.v1": {"actions": []}, "ai.ilang.chain": {"chain": payload}}}}}
    h, _ = chain_from_c2pa_json(new_shape)
    results.append(("c2patool 0.29.0 report (label-keyed store) yields the chain", dict(verdict="pass" if h == payload.encode("utf-8") else "fail", step="chain", reason="read %r" % h), "pass", None))
    ok = 0
    for name, r, want, step in results:
        good = r["verdict"] == want and (step is None or r.get("step") == step)
        ok += good
        print("%s  %s -> %s%s" % ("ok  " if good else "FAIL", name, r["verdict"], ("" if r["verdict"] == "pass" else " at %s: %s" % (r.get("step"), r.get("reason")))))
    shutil.rmtree(tmp, ignore_errors=True)
    print("selftest: %d/%d" % (ok, len(results)))
    return 0 if ok == len(results) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True, help="checkout of ilang-ai/ilang-spec (the two validators)")
    ap.add_argument("--root", default=".", help="dataset root (holds series/)")
    ap.add_argument("--only", action="append", default=[], help="series folder(s) to check, relative to --root unless absolute; default every series/<ID>")
    ap.add_argument("--json", help="write the verdicts here")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    for f in ("ilang_grammar_validator.py", "ilang_judge_validator.py"):
        if not os.path.isfile(os.path.join(a.spec, f)):
            sys.exit("--spec: %s not found in %s" % (f, a.spec))
    if a.selftest:
        sys.exit(selftest(a.spec))
    folders = [os.path.join(a.root, f) for f in a.only] or sorted(os.path.join(a.root, "series", d) for d in os.listdir(os.path.join(a.root, "series"))
                                                                   if os.path.isdir(os.path.join(a.root, "series", d)))
    out = [check_series(f, a.spec) for f in folders]
    for r in out:
        print("%s %s%s" % (r["verdict"].upper(), r["series"], "" if r["verdict"] == "pass" else ": at %s: %s" % (r["step"], r["reason"])))
    if a.json:
        io.open(a.json, "w", encoding="utf-8", newline="\n").write(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print("checked %d series: %d pass, %d fail" % (len(out), sum(r["verdict"] == "pass" for r in out), sum(r["verdict"] != "pass" for r in out)))
    sys.exit(0 if all(r["verdict"] == "pass" for r in out) else 1)


if __name__ == "__main__":
    main()
