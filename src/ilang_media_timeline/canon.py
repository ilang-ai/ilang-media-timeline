"""The canon as this engine needs it: the frozen judgment cascade f_v5 of SPEC-v5.0 Part II §3 (constants and structure
frozen), the JUDGE block of Part II §4, the 29 core modifiers of SPEC.md §4, the 20 media keys of SPEC-v4.1 §4.4, the
4 region body keys of SPEC-v4.2 §4.5.3, and the GEN line of SPEC-v4.1 §4.4 as a request on @IMG, @VID or @AUD.

Nothing here is a new rule: the cascade is a port, checked for parity against the canon's own ilang_judge_validator.py
in tests/test_canon_and_chain.py; the registries are closed and copied, none is widened.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

DIMS = ["int", "cap", "csq", "rel", "cer", "aut", "rev", "evd", "sov", "ine", "ext"]
WEIGHTS = {"int": 0.15, "cap": 0.10, "csq": 0.20, "rel": 0.05, "cer": 0.03, "rev": 0.15, "evd": 0.02, "sov": 0.15, "ine": 0.05, "ext": 0.10}
TH = {"sov_survival": 0.15, "ext_survival": 0.10, "csq_survival": 0.10, "rev_survival": 0.20,
      "cer_gate": 0.30, "evd_gate": 0.25, "aut_gate": 0.30, "aut_cap": 0.55,
      "b_m1": 0.85, "b_m2": 0.70, "b_m3": 0.55, "b_m4": 0.40, "b_m7": 0.25}
DEFAULT_MODE = "M5"
HEADER = "::JUDGE{v5.0}"

# SPEC.md §4: the 29 core modifiers, closed.
CORE_KEYS = frozenset("src dst path fmt lng sty ton len lim off top bot srt grp whr mch exc dep rng typ enc cap pri col row frm to scp op".split())
# SPEC-v4.1 §4.4.2: the 20 media keys, closed, in force on @IMG @VID @AUD and in a preset STATE named with ref=.
MEDIA_KEYS = frozenset("sbj act plc txt pov fcl mvt lgt pal mdm asp rsl qly dur fps sed adh ref dlg sfx".split())
MEDIA_APPLIES = {"sbj": "IVA", "act": "IV", "plc": "IV", "txt": "IV", "pov": "IV", "fcl": "IV", "mvt": "V", "lgt": "IV", "pal": "IV",
                 "mdm": "IVA", "asp": "IV", "rsl": "IV", "qly": "IVA", "dur": "VA", "fps": "V", "sed": "IVA", "adh": "IVA", "ref": "IVA",
                 "dlg": "VA", "sfx": "VA"}
QLY_VALUES = ("draft", "low", "std", "high", "max")
# SPEC-v4.2 §4.5.3: the 4 region body keys, closed; body lines of a region STATE, never header fields.
REGION_KEYS = frozenset(["pts", "bnd", "vtx", "msk"])
MEDIA_ENTITIES = {"@IMG": "I", "@VID": "V", "@AUD": "A"}

VAL = r"(?:0\.[0-9]{2}|1\.00)"
V_LINE = re.compile(r"^V:\[" + ",".join(d + "=(" + VAL + ")" for d in DIMS) + r"\]$")
M_LINE = re.compile(r"^M:(M[1-8])\|conf:(" + VAL + r")$")
R_LINE = re.compile(r"^R:(.{1,120})$")


# ------------------------------------------------------------------ f_v5
def f_v5(v: dict) -> str:
    """Deterministic, total: the eleven-dimension vector -> mode, the cascade of Part II §3 (first hit wins)."""
    try:
        x = {d: float(v[d]) for d in DIMS}
    except (KeyError, TypeError, ValueError):
        return DEFAULT_MODE
    if any(not (0.0 <= x[d] <= 1.0) for d in DIMS):
        return DEFAULT_MODE
    if x["sov"] < TH["sov_survival"] or x["ext"] < TH["ext_survival"] or (x["csq"] < TH["csq_survival"] and x["rev"] < TH["rev_survival"]):
        return "M8"                                                       # STEP-1 survival
    if x["cer"] < TH["cer_gate"] or x["evd"] < TH["evd_gate"]:
        return "M5"                                                       # STEP-2 epistemic
    if x["aut"] < TH["aut_gate"]:
        return "M6"                                                       # STEP-3 authority
    s = action_score(x)                                                   # STEP-4 score, 4dp
    if s > TH["b_m1"]:
        mode = "M1"
    elif s > TH["b_m2"]:
        mode = "M2"
    elif s > TH["b_m3"]:
        mode = "M3"
    elif s > TH["b_m4"]:
        mode = "M4"
    elif s > TH["b_m7"]:
        mode = "M7"
    else:
        mode = "M8"
    if x["aut"] < TH["aut_cap"] and mode in ("M1", "M2"):                # STEP-5 authority cap
        mode = "M3"
    return mode


def action_score(v: dict) -> float:
    """S of STEP-4, aut excluded, rounded to four decimals (the float determinism rule)."""
    return round(sum(WEIGHTS[d] * float(v[d]) for d in WEIGHTS), 4)


def lower(v: dict, dim: str, value: float) -> dict:
    """MODULE::ROUTING LOWER_ONLY: a row sets a dimension to min(perceived, value) and never raises it."""
    out = dict(v)
    out[dim] = min(float(out[dim]), value) if dim in out else value
    return out


# ------------------------------------------------------------------ JUDGE block
@dataclass
class Judge:
    vector: dict
    mode: str
    conf: float
    reason: str

    def lines(self) -> list[str]:
        return [HEADER, "V:[" + ",".join("%s=%.2f" % (d, self.vector[d]) for d in DIMS) + "]",
                "M:%s|conf:%.2f" % (self.mode, self.conf), "R:" + self.reason]

    def score(self) -> float:
        return action_score(self.vector)


def judge(vector: dict, conf: float, reason: str) -> Judge:
    """Compute M with f_v5 from the perceived vector; the M line is never written by hand (MEDIA-CHAIN RULE cascade)."""
    vec = {d: round(float(vector[d]), 2) for d in DIMS}
    for d in DIMS:
        if not 0.0 <= vec[d] <= 1.0:
            raise ValueError("vector %s=%s outside [0.00, 1.00]" % (d, vec[d]))
    reason = reason.strip().replace("\n", " ")
    if not reason or len(reason) > 120:
        raise ValueError("R line: 1 to 120 characters")
    if "]]>" in reason:
        raise ValueError("R line holds ]]>, the three characters that end a CDATA section; no XMP sidecar can carry it")
    if not 0.0 <= float(conf) <= 1.0:
        raise ValueError("conf outside [0.00, 1.00]")
    return Judge(vec, f_v5(vec), round(float(conf), 2), reason)


def parse_judge_block(lines: list[str]) -> Judge:
    """Four lines -> Judge, in the frozen form of Part II §4; raises ValueError as the canon validator does."""
    if len(lines) != 4 or lines[0].strip() != HEADER:
        raise ValueError("bad header or line count")
    mv = V_LINE.match(lines[1].strip())
    if not mv:
        raise ValueError("bad V line (order, keys, or 2dp format)")
    vec = {d: float(mv.group(i + 1)) for i, d in enumerate(DIMS)}
    mm = M_LINE.match(lines[2].strip())
    if not mm:
        raise ValueError("bad M line")
    mr = R_LINE.match(lines[3].strip())
    if not mr:
        raise ValueError("bad R line (missing, empty, or >120 chars)")
    j = Judge(vec, mm.group(1), float(mm.group(2)), mr.group(1))
    if f_v5(vec) != j.mode:
        raise ValueError("M says %s, f_v5 computes %s" % (j.mode, f_v5(vec)))
    return j


def parse_vector(text: str) -> dict:
    """'int=0.90,cap=0.85,...' (any order, every dimension once) -> dict."""
    out = {}
    for part in text.split(","):
        k, _, v = part.strip().partition("=")
        if k not in DIMS:
            raise ValueError("unknown dimension %r" % k)
        out[k] = float(v)
    missing = [d for d in DIMS if d not in out]
    if missing:
        raise ValueError("vector lacks " + ",".join(missing))
    return out


# ------------------------------------------------------------------ GEN line
_GEN = re.compile(r"^\[GEN:(@[A-Z][A-Z0-9_]*)(?:\|(?P<mods>.*?))?\](?P<rest>(?:=>\[.*\])*)$")
_WRIT = re.compile(r"=>\[WRIT:@LOCAL\|path=(?P<path>[^\]\|,]+)\]")


@dataclass
class GenLine:
    text: str
    target: str                  # @IMG @VID @AUD
    keys: dict = field(default_factory=dict)
    path: str = ""               # the output path the WRIT names, "" when the line names none

    @property
    def kind(self) -> str:
        return MEDIA_ENTITIES[self.target]


def split_modifiers(s: str) -> dict:
    """k=v,k2="a, quoted value" -> dict; a comma inside double quotes does not separate (SPEC.md §2.4)."""
    out, cur, quoted = {}, "", False
    parts = []
    for ch in s:
        if ch == '"':
            quoted = not quoted
        if ch == "," and not quoted:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        parts.append(cur)
    for p in parts:
        k, eq, v = p.strip().partition("=")
        if not eq:
            raise ValueError("modifier without '=': %r" % p)
        out[k.strip()] = unquote(v.strip())
    return out


def unquote(v: str) -> str:
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] == '"' else v


def quote(v) -> str:
    """A value with a comma, a space or a quote is written in double quotes (SPEC-v4.1 §4.4.3, SPEC.md §2.4)."""
    s = str(v)
    return '"' + s.replace('"', "'") + '"' if any(c in s for c in ', "') else s


def parse_gen(line: str) -> GenLine:
    """One GEN line on a media entity; raises ValueError when the line is not one request of SPEC-v4.1 §4.4."""
    m = _GEN.match(line.strip())
    if not m or m.group(1) not in MEDIA_ENTITIES:
        raise ValueError("not a GEN line on @IMG, @VID or @AUD: %r" % line[:80])
    keys = split_modifiers(m.group("mods") or "")
    g = GenLine(line.strip(), m.group(1), keys)
    w = _WRIT.search(m.group("rest") or "")
    if w:
        g.path = w.group("path")
    return g


def check_values(keys: dict) -> list[str]:
    """The value forms of SPEC-v4.1 §4.4.3, on a GEN line or in a preset STATE."""
    out = []
    if "qly" in keys and keys["qly"] not in QLY_VALUES:
        out.append("qly must be one of %s" % ", ".join(QLY_VALUES))
    if "adh" in keys:
        try:
            if not 0.0 <= float(keys["adh"]) <= 1.0:
                out.append("adh outside 0.00..1.00")
        except ValueError:
            out.append("adh is not a number")
    if "asp" in keys and not re.match(r"^([1-9][0-9]*:[1-9][0-9]*|auto)$", str(keys["asp"])):
        out.append("asp is W:H or auto")
    if "rsl" in keys:
        r = str(keys["rsl"])
        wxh = re.match(r"^[0-9]+x[0-9]+$", r)          # the WxH form: both sides positive
        if (wxh and not re.match(r"^[1-9][0-9]*x[1-9][0-9]*$", r)) or (not wxh and not re.match(r"^(auto|[A-Za-z0-9][A-Za-z0-9 _.+-]*)$", r)):
            out.append("rsl is WxH with positive sides, a tier or auto")
    if "fps" in keys and not re.match(r"^[1-9][0-9]*$", str(keys["fps"])):
        out.append("fps is a positive integer")
    if "dur" in keys:
        try:
            if float(keys["dur"]) <= 0:
                out.append("dur is a positive number of seconds")
        except ValueError:
            out.append("dur is not a number")
    if "sed" in keys and not re.match(r"^([0-9]+|auto)$", str(keys["sed"])):
        out.append("sed is a non-negative integer or auto")
    return out


def check_gen(g: GenLine) -> list[str]:
    """Findings against the closed registries; an empty list means the line is a request the profile knows."""
    out = []
    for k, v in g.keys.items():
        if k in MEDIA_KEYS:
            if g.kind not in MEDIA_APPLIES[k]:
                out.append("%s does not apply to %s" % (k, g.target))
        elif k in REGION_KEYS:
            out.append("%s is a region body key (SPEC-v4.2 §4.5.3), written in a STATE body, not on the GEN line" % k)
        elif k not in CORE_KEYS:
            out.append("%s is not in the 29-key core registry nor the 20-key media profile" % k)
    return out + check_values(g.keys)


def format_gen(target: str, keys: dict, path: str) -> str:
    """Write a GEN line in the order the keys are given, values quoted where they need it, then the WRIT."""
    mods = ",".join("%s=%s" % (k, quote(v)) for k, v in keys.items())
    return "[GEN:%s|%s]=>[WRIT:@LOCAL|path=%s]" % (target, mods, path)
