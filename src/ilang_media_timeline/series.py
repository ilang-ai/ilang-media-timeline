"""The series document of MEDIA-CHAIN 1.2 (MEDIA-CHAIN-MOTHER 1.2 RULE shape, words, dice; tools/check_series.py), the
owner's verdicts in the owner's words, the readings that verdicts settle, and the DNA-3 ledger that keeps the same
logical error from being proposed twice.

One folder series/<ID>/ holds exactly one <ID>.ilang.md, every artifact as a plain file name, timeline_vN.json per cut,
and dna3_lessons.jsonl. Versions: the cut vN; the takes a cut was made from are versions of their own, vNa, vNb, ...
(MC-CX-001: a cut names the takes it was cut from, each a version with its own chain). Nothing written is edited later
except the one word "pending" of a DECIDE, which the owner's words replace.
"""
from __future__ import annotations

import datetime as _dt
import io
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Optional

from . import canon, chain

CREDIT = "::STATE{@CREDIT, author:iLang Inc., page:https://ilang.ai/media-chain/, doi:10.5281/zenodo.24269385, license:MIT}"
OWNER = "::STATE{@OWNER, kind:person, role:owner_of_the_artifacts}"
T_LINE = "  T:the_two_texts_that_follow_are_the_payload_byte_for_byte"
PAYLOAD_RE = re.compile(r"^::FACT\{(?P<v>[A-Za-z0-9]+)_payload\|file:(?P<file>[^|}]+)\|assertion:ai\.ilang\.chain(?:\|[^}]*)?\}\s*$")
DECIDE_RE = re.compile(r'^::DECIDE\{@OWNER\}\{what:(?P<what>[a-z]+)\|why:"(?P<why>.*)"\|context:(?P<v>[A-Za-z0-9]+)_(?P<date>\d{4}-\d{2}-\d{2})\}\s*$')


class SeriesError(Exception):
    pass


def today() -> str:
    return _dt.date.today().isoformat()


def take_letters(n: int) -> str:
    """a, b, ... z, aa, ab, ...: the n-th take letter (0-based), so a cut may have more than 26 takes."""
    letters = "abcdefghijklmnopqrstuvwxyz"
    out = ""
    n += 1
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = letters[r] + out
    return out


def claim_name(name: str) -> str:
    """A claim's name in the FACT alphabet: letters, digits and underscores."""
    return re.sub(r"[^A-Za-z0-9_]+", "_", str(name)).strip("_") or "x"


def claim_value(s) -> str:
    """A claim field in the FACT alphabet: plain(), with an @ written as 'at ' so a handle (@someone) is not read as an entity."""
    return plain(str(s).replace("@", "at "))


def plain(s) -> str:
    """A FACT field value in the demo's manner: no quotes, no pipes, spaces as underscores."""
    return re.sub(r"\s+", "_", str(s).replace('"', "").replace("|", "/").replace("}", ")").replace("{", "(")).strip("_") or "none"


@dataclass
class Version:
    id: str                              # v1, v1a ...
    kind: str                            # take | cut
    file: str                            # plain file name in the folder
    gen_line: str                        # the sealed GEN line, path=series/<ID>/<file>
    judge: canon.Judge
    delivered: dict
    what: str = "pending"
    why: str = "pending"
    date: str = field(default_factory=today)
    parents: list = field(default_factory=list)     # cut: the take version ids it was cut from
    timeline_file: Optional[str] = None
    delta_keys: Optional[tuple] = None   # (prev_id, from, to)
    delta_dims: Optional[tuple] = None
    reading: Optional[str] = None
    settle: Optional[tuple] = None       # (reading_of, by, value)
    take_id: Optional[str] = None        # the blueprint take id (@TAKE_HOOK) for a take version
    cache: Optional[str] = None          # hit | miss | reused:<version>
    key: Optional[str] = None            # the content key of the take (cache.content_key)
    tts: Optional[str] = None            # voice take: edge-tts | synthetic (the record says what the audio is)
    blueprint: Optional[str] = None      # cut: the blueprint file it was rendered from (evolve starts there)
    variant: Optional[dict] = None       # cut: the fanout variant applied to that file, when there was one
    earlier: list = field(default_factory=list)   # (what, why) of every earlier answer on this version (pending with a change), kept as typed
    timing: Optional[str] = None         # voice take: where the word times came from (native | whisper-1)
    claims: list = field(default_factory=list)   # cut: the blueprint's claim lines (name, says, source, locator), written into the document (RULE facts)

    def payload(self) -> bytes:
        return chain.payload_bytes(self.gen_line, self.judge.lines())


@dataclass
class Series:
    folder: str
    id: str
    presets: list                        # ::STATE lines copied from the blueprint
    artifact: str
    versions: list = field(default_factory=list)
    opened: str = field(default_factory=today)
    read_path: Optional[str] = None      # the folder as the sealed WRIT paths name it (root/ID/), written on the READ line

    # ------------------------------------------------ lookup
    def writ_prefix(self) -> str:
        return (self.read_path or "series/%s/" % self.id).rstrip("/")

    @property
    def doc_path(self) -> str:
        return os.path.join(self.folder, self.id + ".ilang.md")

    def get(self, vid: str) -> Optional[Version]:
        return next((v for v in self.versions if v.id == vid), None)

    def cuts(self) -> list:
        return [v for v in self.versions if v.kind == "cut"]

    def next_cut_number(self) -> int:
        return len(self.cuts()) + 1

    def next_take_id(self, n: int) -> str:
        """v1a, v1b, ... : the takes of cut n in the order they were made."""
        prefix = "v%d" % n
        used = sum(1 for v in self.versions if v.kind == "take" and v.id.startswith(prefix) and v.id[len(prefix):].isalpha())
        return prefix + take_letters(used)

    def version_with_key(self, key: str) -> Optional[Version]:
        return next((v for v in self.versions if v.key == key and v.kind == "take"), None)

    # ------------------------------------------------ writing
    def render_document(self) -> str:
        L = ["::ILANG::v5.0",
             "[TYPE:media_chain_series][ID:%s][VERSION:1.0][DATE:%s][LANG:en]" % (self.id, self.opened),
             "[FROM:@OWNER][TO:@AGENT][STATUS:active]", OWNER]
        L += self.presets
        L.append(CREDIT)
        L.append("::FACT{series|artifact:%s|versions:%d|cuts:%d|payload_per_version:the_GEN_line_then_the_JUDGE_block_verbatim|takes_are_versions_of_their_own:MC-CX-001|conf:confirmed}"
                 % (plain(self.artifact), len(self.versions), len(self.cuts())))
        for v in self.versions:
            L.append("")
            L.append("::FACT{%s_payload|file:%s|assertion:ai.ilang.chain|conf:confirmed}" % (v.id, v.file))
            L.append(T_LINE)
            L.append(v.gen_line)
            L += v.judge.lines()
            d = v.delivered
            L.append("::FACT{%s_delivered|fmt:%s|size:%s|dur:%s|fps:%s|audio:%s|sha256:%s|by:agent|conf:confirmed}"
                     % (v.id, d.get("fmt", "none"), d.get("size", "none"), d.get("dur", "none"), d.get("fps", "none"), d.get("audio", "no"), d.get("sha256", "none")))
            if v.kind == "cut":
                L.append("::FACT{%s_parents|takes:%s|timeline:%s|by:agent|conf:confirmed}" % (v.id, ";".join(v.parents) or "none", v.timeline_file or "none"))
                for c in v.claims:                   # RULE facts: what the cut says or shows as a number, and the record that settles it
                    L.append("::FACT{%s_claim_%s|says:%s|source:%s|locator:%s|by:author|conf:confirmed}"
                             % (v.id, claim_name(c.get("name", "")), claim_value(c.get("says", "")), claim_value(c.get("source", "")), claim_value(c.get("locator", ""))))
            if v.tts:
                L.append("::FACT{%s_voice|tts:%s%s%s|by:agent|conf:confirmed}" % (v.id, plain(v.tts), "|note:a_tone_track_not_speech" if v.tts == "synthetic" else "",
                                                                             ("|timing:" + plain(v.timing)) if v.timing and v.timing != "native" else ""))
            if v.delta_keys:
                L.append("::FACT{delta_%s_%s_keys|from:%s|to:%s|by:agent|conf:confirmed}" % (v.delta_keys[0], v.id, v.delta_keys[1], v.delta_keys[2]))
                L.append("::FACT{delta_%s_%s_dims|from:%s|to:%s|by:agent|conf:confirmed}" % (v.delta_dims[0], v.id, v.delta_dims[1], v.delta_dims[2]))
            for w, y in v.earlier:
                L.append('::DECIDE{@OWNER}{what:%s|why:"%s"|context:%s_%s}' % (w, y.replace('"', "'"), v.id, v.date))
            L.append('::DECIDE{@OWNER}{what:%s|why:"%s"|context:%s_%s}' % (v.what, v.why.replace('"', "'"), v.id, v.date))
            if v.settle:
                L.append("::FACT{settle_%s|reading:reading_%s|by:the_verdict_on_%s|value:%s|conf:confirmed}" % (v.settle[0], v.settle[0], v.id, v.settle[2]))
            if v.reading:
                L.append("::FACT{reading_%s|value:%s|by:agent|conf:tentative}" % (v.id, v.reading))
        done = ";".join("%s_%s" % (v.id, v.what) for v in self.cuts()) or "none"
        pend = [v.id for v in self.versions if v.what == "pending"]
        L.append("")
        L.append("::PROGRESS{date:%s|done:%s|next:%s|unverified:%s}" % (today(), done, ("the_owner_decides_" + "_".join(pend)) if pend else "none", "none"))
        L.append("[READ:@LOCAL|path=%s/]=>[CHEK|whr=chain_read_back]=>[CHEK|whr=grammar_strict_and_f_v5]=>[LOG|whr=delta]=>[Ω]" % self.writ_prefix())
        L.append("::ILANG::v5.0")
        return "\n".join(L) + "\n"

    def save(self) -> str:
        os.makedirs(self.folder, exist_ok=True)
        text = self.render_document()
        if "\r" in text:
            raise SeriesError("carriage return in the series document")
        io.open(self.doc_path, "w", encoding="utf-8", newline="\n").write(text)
        io.open(os.path.join(self.folder, "_series.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(self.to_json(), ensure_ascii=False, indent=1) + "\n")
        return self.doc_path

    # ------------------------------------------------ state file (the document is the record; this is the engine's index)
    def to_json(self) -> dict:
        return {"schema": "imt-series/1", "id": self.id, "artifact": self.artifact, "opened": self.opened, "presets": self.presets, "read_path": self.read_path,
                "versions": [{"id": v.id, "kind": v.kind, "file": v.file, "gen_line": v.gen_line, "judge": v.judge.lines(), "delivered": v.delivered,
                              "what": v.what, "why": v.why, "date": v.date, "parents": v.parents, "timeline_file": v.timeline_file,
                              "delta_keys": v.delta_keys, "delta_dims": v.delta_dims, "reading": v.reading, "settle": v.settle,
                              "take_id": v.take_id, "cache": v.cache, "key": v.key, "tts": v.tts, "blueprint": v.blueprint, "variant": v.variant,
                              "earlier": [list(x) for x in v.earlier], "timing": v.timing, "claims": v.claims}
                             for v in self.versions]}

    @classmethod
    def load(cls, folder: str) -> "Series":
        p = os.path.join(folder, "_series.json")
        if not os.path.isfile(p):
            raise SeriesError("no series index %s" % p)
        try:
            d = json.load(io.open(p, encoding="utf-8"))
            return cls._from_json(folder, d)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise SeriesError("the series index %s is not readable (%s: %s); the document is the record, the index is rebuilt by a render" % (p, type(e).__name__, e))

    @classmethod
    def _from_json(cls, folder: str, d: dict) -> "Series":
        s = cls(folder, d["id"], d["presets"], d["artifact"], [], d["opened"], d.get("read_path"))
        for v in d["versions"]:
            j = canon.parse_judge_block(v["judge"])
            s.versions.append(Version(v["id"], v["kind"], v["file"], v["gen_line"], j, v["delivered"], v["what"], v["why"], v["date"], v["parents"],
                                      v["timeline_file"], tuple(v["delta_keys"]) if v["delta_keys"] else None, tuple(v["delta_dims"]) if v["delta_dims"] else None,
                                      v["reading"], tuple(v["settle"]) if v["settle"] else None, v.get("take_id"), v.get("cache"), v.get("key"),
                                      v.get("tts"), v.get("blueprint"), v.get("variant"), [tuple(x) for x in (v.get("earlier") or [])],
                                      timing=v.get("timing"), claims=v.get("claims") or []))
        return s

    @classmethod
    def open_or_create(cls, folder: str, series_id: str, presets: list, artifact: str) -> "Series":
        if os.path.isfile(os.path.join(folder, "_series.json")):
            return cls.load(folder)
        if not re.match(r"^[A-Za-z0-9-]+$", series_id):
            raise SeriesError("a series ID is letters, digits and hyphens (MEDIA-CHAIN-MOTHER 1.2 RULE shape: the folder name)")
        return cls(folder, series_id, presets, artifact)

    # ------------------------------------------------ verdicts
    def verdict(self, vid: str, what: str, why: str) -> Version:
        """The owner's answer on a version: what is approved, rejected or pending; why is the owner's words as typed
        (MOTHER RULE words). A version answered approved or rejected is never changed (BOUNDARY); a pending version may
        be answered, pending with a change included (MOTHER step 6). The answer replaces the word pending and nothing
        else: the context date of the DECIDE stays the date the version was made, and when the owner already asked for a
        change on the version, that DECIDE line stays and the new answer is written as the next DECIDE line."""
        v = self.get(vid)
        if v is None:
            raise SeriesError("no version %s" % vid)
        if what not in ("approved", "rejected", "pending"):
            raise SeriesError("what is approved, rejected or pending")
        if v.what != "pending":
            raise SeriesError("%s already carries the owner's verdict (%s); a verdict is never changed" % (vid, v.what))
        if not why.strip() or '"' in why or "|" in why or "\n" in why or "\r" in why:
            raise SeriesError("why is the owner's words on one line; a double quote or a vertical bar cannot be written inside the DECIDE, ask the owner to retype")
        if v.why != "pending":                      # the owner already asked for a change on this version: that answer stands, this one follows it
            v.earlier.append((v.what, v.why))
        v.what, v.why = what, why.strip()
        if v.kind == "cut":
            prev = self.previous_cut(v)
            settled = {c.settle[0] for c in self.cuts() if c.settle}
            if prev is not None and prev.reading and prev.id not in settled and what in ("approved", "rejected"):
                v.settle = (prev.id, "the_verdict_on_" + v.id, "held" if what == "approved" else "failed")
            changed = what == "rejected" or (what == "pending" and v.why != "pending")
            if changed and v.reading is None:
                lead = "the rejection followed the owner's words: " if what == "rejected" else "the owner asked for a change before deciding: "
                v.reading = plain(lead + why) + ";next_moves:" + ",".join(propose_moves(why).keys())
        return v

    def previous_cut(self, v: Version) -> Optional[Version]:
        cuts = self.cuts()
        i = next((k for k, c in enumerate(cuts) if c.id == v.id), None)
        return cuts[i - 1] if i else None

    # ------------------------------------------------ gates
    def gate(self, spec: str) -> tuple[int, str]:
        """Grammar strict on the document, then check_series.py (the dataset gate, the copy shipped in this package, byte for byte
        tools/check_series.py of the repository) on this folder; (exit code, output)."""
        out = []
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(spec, "ilang_grammar_validator.py"), "--lint", self.doc_path, "--strict"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out.append(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip())
        if r.returncode != 0:
            return r.returncode, "\n".join(out)
        gate = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_series.py")   # the dataset gate, shipped inside the package
        root = os.path.dirname(os.path.dirname(os.path.abspath(self.folder)))
        rel = os.path.relpath(os.path.abspath(self.folder), root)
        r2 = subprocess.run([sys.executable, "-X", "utf8", gate, "--spec", spec, "--root", root, "--only", rel],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        out.append((r2.stdout + r2.stderr).strip())
        return r2.returncode, "\n".join(out)

    def inspect(self) -> list:
        """Read every payload file's chain back and compare with the document's payload, byte for byte."""
        rows = []
        for v in self.versions:
            path = os.path.join(self.folder, v.file)
            if not os.path.isfile(path):
                rows.append({"version": v.id, "file": v.file, "ok": False, "how": "missing", "reason": "file not in the folder"})
                continue
            back = chain.verify(path, v.payload())
            named = canon.parse_gen(v.gen_line).path
            path_ok = named == "%s/%s" % (self.writ_prefix(), v.file)      # the WRIT path the chain names is this file in this folder
            rows.append({"version": v.id, "file": v.file, "ok": back.chain == v.payload() and back.reason is None and path_ok, "how": back.how,
                         "reason": back.reason if path_ok else "the sealed WRIT path %s does not name %s" % (named, v.file),
                         "bytes": len(v.payload()), "sha256": chain.sha256_file(path)})
        return rows


# ------------------------------------------------------------------ deltas
def key_delta(prev_keys: dict, new_keys: dict) -> tuple[str, str]:
    """from and to for delta_vM_vN_keys: every key whose value moved, in the order of the new line."""
    frm, to = [], []
    for k in list(new_keys) + [k for k in prev_keys if k not in new_keys]:
        a, b = prev_keys.get(k), new_keys.get(k)
        if a != b:
            frm.append("%s=%s" % (k, plain(a) if a is not None else "absent"))
            to.append("%s=%s" % (k, plain(b) if b is not None else "absent"))
    return (";".join(frm) or "none"), (";".join(to) or "none")


def dim_delta(prev: canon.Judge, new: canon.Judge) -> tuple[str, str]:
    frm, to = [], []
    for d in canon.DIMS:
        if prev.vector[d] != new.vector[d]:
            frm.append("%s=%.2f" % (d, prev.vector[d]))
            to.append("%s=%.2f" % (d, new.vector[d]))
    if prev.mode != new.mode:
        frm.append("M=" + prev.mode)
        to.append("M=" + new.mode)
    return (";".join(frm) or "none"), (";".join(to) or "none")


# ------------------------------------------------------------------ DNA-3: proposals and the ledger
# The owner's words name what moved; this table maps words to the v4.1 keys a next version moves. It is a lookup, not a
# judgment: the proposal is shown as one sentence and the owner's go runs it (MEDIA-CHAIN RULE dice, quiet).
MOVES = [
    (("slow", "drag", "long", "boring", "pace", "慢", "拖", "长"), {"dlg": "shorter opening hook", "txt": "shorter hook card text"}),
    (("contrast", "weak", "faint", "hard to read", "readab", "legib", "对比", "看不清", "淡"), {"pal": "higher contrast grade"}),
    (("color", "colour", "palette", "颜色", "色"), {"pal": "another grade"}),
    (("loud", "quiet", "volume", "voice", "音", "声"), {"sfx": "voice level and mix"}),
    (("fast", "rushed", "快", "赶"), {"dur": "longer hold on each card"}),
    (("text", "typo", "word", "copy", "字", "文案"), {"txt": "the words on the card"}),
]


def propose_moves(why: str) -> dict:
    """key -> what moves, from the owner's words; sed always moves (BOUNDARY: never the same GEN line twice)."""
    low = why.lower()
    moves = {}
    for words, keys in MOVES:
        if any(w in low for w in words):
            moves.update(keys)
    moves["sed"] = "a new seed"
    return moves


def logic_sentence(why: str, keys_tried: dict, version: str) -> str:
    """The one-sentence logic a rejected version rested on: what was assumed, read against the owner's words."""
    tried = ",".join("%s=%s" % (k, keys_tried[k]) for k in sorted(keys_tried))
    return "assumed that a cut with %s would be accepted; the owner said: %s (%s)" % (tried, why.strip(), version)


class Ledger:
    """dna3_lessons.jsonl: one line per mistake found, its logic in one sentence and the keys it rested on."""

    def __init__(self, path: str):
        self.path = path

    def rows(self) -> list:
        if not os.path.isfile(self.path):
            return []
        return [json.loads(l) for l in io.open(self.path, encoding="utf-8") if l.strip()]

    def record_failure(self, series_id: str, version: str, stage: str, error: str) -> dict:
        """A failed render or a broken gate is a lesson too (RULE dna3_no_repeat): one line, no keys, never a repeat match."""
        row = {"date": today(), "series": series_id, "version": version, "kind": "failed_" + stage, "owner_words": "",
               "keys_tried": {}, "logic": "the %s failed before the owner saw anything: %s" % (stage, " ".join(error.split())[:300])}
        with io.open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    def record(self, series_id: str, version: str, why: str, keys_tried: dict) -> dict:
        row = {"date": today(), "series": series_id, "version": version, "owner_words": why.strip(),
               "keys_tried": {k: str(v) for k, v in sorted(keys_tried.items())}, "logic": logic_sentence(why, keys_tried, version)}
        with io.open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    def repeats(self, keys_proposed: dict) -> Optional[dict]:
        """The recorded row whose keys_tried the proposal repeats (the same values for every key the record names, read as
        meaning: the seed does not count, the words and the grade do); None when the proposal is new."""
        prop = {k: str(v) for k, v in keys_proposed.items() if k != "sed"}
        for row in self.rows():
            tried = {k: v for k, v in row["keys_tried"].items() if k != "sed"}
            if tried and all(prop.get(k) == v for k, v in tried.items()):
                return row
        return None


def route_unanswered(vector: dict) -> tuple[dict, str]:
    """MODULE::ROUTING, unknown dimension: the owner has not answered, so the verdict is unknown: cer = 0.29 -> f_v5 (STEP-2)."""
    v = canon.lower(vector, "cer", 0.29)
    return v, canon.f_v5(v)


def route_awaiting_owner(vector: dict) -> tuple[dict, str]:
    """The engine's own row, not one MODULE::ROUTING lists: a proposal the owner has not confirmed carries no authority to
    run, so aut is lowered to the canon's BELOW_GATE of the STEP-5 gate (0.55 - 0.01 = 0.54) and f_v5 computes the mode,
    which caps M1/M2 to M3 unless an earlier step holds."""
    v = canon.lower(vector, "aut", 0.54)
    return v, canon.f_v5(v)


def route_repeat(vector: dict) -> tuple[dict, str]:
    """DNA-3 CHECK: a proposal that repeats a recorded logical error has no authority: aut = min(aut, 0.29) -> f_v5."""
    v = canon.lower(vector, "aut", 0.29)
    return v, canon.f_v5(v)
