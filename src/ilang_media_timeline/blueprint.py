"""The blueprint: one iLang document (.ilang.md) that passes the canon grammar validator in strict mode and says what
a video is. Nothing here changes the canon: presets are ::STATE declarations whose media keys SPEC-v4.1 §4.4.1 allows
in a preset named with ref=; takes are one GEN line each (SPEC-v4.1 §4.4); the spoken script is a ::FACT whose quoted
value carries the slot cues @{slot}...@{/slot}; shot and overlay tracks are ::LIST declarations (prose items, SPEC-v5.0
Part III §1.2 B6); the judgment vector of the act is a ::FACT the blueprint author perceives, and f_v5 computes M.

Shape (examples/demo-vertical/blueprint.ilang.md is the reference):
  ::STATE{@LOOK_DARK, scope:document, mdm:"flat vector graphic", pal:"...", asp:9:16, rsl:1080x1920, fps:30, qly:high, fmt:png}
  ::STATE{@VOICE_EN, scope:document, mdm:"neural tts", sbj:"en-US-GuyNeural", qly:high, fmt:mp3}
  ::FACT{script|lang:en|voice:@VOICE_EN|value:"@{hook}...@{/hook} @{body}...@{/body}"|conf:confirmed}
  ::FACT{judge_default|vector:"int=0.90,...,ext=0.90"|confidence:0.86|reason:"..."|conf:confirmed}
  ::LIST{@TRACK_SHOTS}      items: name: take=@TAKE_X from=slot to=slot
  ::LIST{@TRACK_OVERLAYS}   items: name: take=@TAKE_Y from=slot to=slot layer=top
  ::FACT{take_hook|id:@TAKE_HOOK|kind:card|template:hook_banner|conf:confirmed}  followed by its GEN line
  ::FACT{voice|id:@TAKE_VOICE|kind:voice|conf:confirmed}                           followed by its @AUD GEN line
  ::FACT{cut|id:@CUT|conf:confirmed}                                              followed by the @VID GEN line of the cut
Variants (variants.json) override slot texts, the whole script, the language, the voice and keys of named takes.
"""
from __future__ import annotations

import copy
import io
import json
import re
from dataclasses import dataclass, field
from typing import Optional

from . import canon

SLOT = re.compile(r"@\{(?P<name>[A-Za-z_][A-Za-z0-9_]*)\}(?P<text>.*?)@\{/(?P=name)\}", re.S)
_DECL = re.compile(r"^::(?P<kind>[A-Z_]+)\{(?P<head>.*)\}\s*$")
_TAG = re.compile(r"\[(?P<k>[A-Z_]+):(?P<v>[^\]]*)\]")


class BlueprintError(Exception):
    pass


def split_fields(s: str, sep: str) -> list[str]:
    """Split on sep outside double quotes."""
    out, cur, quoted = [], "", False
    for ch in s:
        if ch == '"':
            quoted = not quoted
        if ch == sep and not quoted:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [p.strip() for p in out if p.strip()]


def kv(part: str) -> tuple[str, str]:
    k, _, v = part.partition(":")
    return k.strip(), canon.unquote(v.strip())


@dataclass
class Preset:
    entity: str
    fields: dict = field(default_factory=dict)
    body: dict = field(default_factory=dict)      # region body keys (bnd, pts, vtx, msk) when the STATE is a region

    def media_fields(self) -> dict:
        return {k: v for k, v in self.fields.items() if k in canon.MEDIA_KEYS or k in canon.CORE_KEYS}


@dataclass
class Take:
    id: str                       # @TAKE_X
    name: str                     # the FACT name (take_hook)
    kind: str                     # card | voice | image | video | cut
    gen: canon.GenLine
    meta: dict = field(default_factory=dict)   # the other FACT fields: template, items, ...

    def preset_ref(self) -> Optional[str]:
        return self.gen.keys.get("ref")


@dataclass
class TrackItem:
    name: str
    take: str
    start_slot: str
    end_slot: str
    layer: str = "base"
    region: Optional[str] = None      # a ::STATE region whose bnd body key places an overlay (SPEC-v4.2 §4.5.3)


@dataclass
class Blueprint:
    path: str
    text: str
    header: dict
    presets: dict                 # entity -> Preset
    script: str                   # with slot cues
    lang: str
    voice_ref: Optional[str]
    judge_vector: dict
    judge_conf: float
    judge_reason: str
    takes: dict                   # id -> Take (the cut included under its id)
    shots: list                   # TrackItem
    overlays: list                # TrackItem
    cut_id: Optional[str]

    # -------------------------------------------------- derived
    def slots(self) -> dict:
        """slot name -> text (cues stripped)."""
        return {m.group("name"): strip_cues(m.group("text")) for m in SLOT.finditer(self.script)}

    def spoken_text(self) -> str:
        return strip_cues(self.script)

    def words(self) -> list:
        """[(word, slot name or None)] in speaking order, from the cued script."""
        out = []
        pos = 0
        for m in SLOT.finditer(self.script):
            for w in strip_cues(self.script[pos:m.start()]).split():
                out.append((w, None))
            for w in strip_cues(m.group("text")).split():
                out.append((w, m.group("name")))
            pos = m.end()
        for w in strip_cues(self.script[pos:]).split():
            out.append((w, None))
        return out

    def voice(self) -> str:
        """The TTS voice: the sbj of the voice preset, or a default by language."""
        if self.voice_ref and self.voice_ref in self.presets:
            return self.presets[self.voice_ref].fields.get("sbj", "")
        return ""

    def resolved_keys(self, take: Take) -> dict:
        """The take's keys with its preset's fields behind them (the preset never overrides a key written on the line)."""
        out = {}
        ref = take.preset_ref()
        if ref and ref in self.presets:
            out.update(self.presets[ref].media_fields())
        out.update(take.gen.keys)
        return out

    def ref_state(self, take: Take) -> dict:
        ref = take.preset_ref()
        return dict(self.presets[ref].fields) if ref and ref in self.presets else {}

    def take_list(self) -> list:
        return [t for t in self.takes.values() if t.kind != "cut"]

    def cut(self) -> Optional[Take]:
        return self.takes.get(self.cut_id) if self.cut_id else None


def strip_cues(s: str) -> str:
    return re.sub(r"@\{/?[A-Za-z_][A-Za-z0-9_]*\}", "", s).strip()


# ------------------------------------------------------------------ parsing
def parse(path: str) -> Blueprint:
    text = io.open(path, encoding="utf-8", newline="").read()
    if "\r" in text:
        raise BlueprintError("the blueprint has carriage returns; iLang documents here are LF only")
    return parse_text(text, path)


def parse_text(text: str, path: str = "<text>") -> Blueprint:
    lines = text.split("\n")
    header = {}
    presets, takes, shots, overlays = {}, {}, [], []
    script, lang, voice_ref, cut_id = "", "en", None, None
    judge_vector, judge_conf, judge_reason = None, 0.80, ""
    pending_fact = None            # the FACT that names the next GEN line
    i = 0
    while i < len(lines):
        line = lines[i]
        if i < 4 and line.startswith("["):
            for m in _TAG.finditer(line):
                header[m.group("k")] = m.group("v")
        m = _DECL.match(line)
        if m and m.group("kind") == "STATE":
            parts = split_fields(m.group("head"), ",")
            entity = parts[0]
            p = Preset(entity, dict(kv(x) for x in parts[1:]))
            j = i + 1
            while j < len(lines) and lines[j].startswith(" ") and lines[j].strip():
                k, v = kv(lines[j].strip())
                p.body[k] = v
                j += 1
            presets[entity] = p
            i = j
            continue
        if m and m.group("kind") == "FACT":
            parts = split_fields(m.group("head"), "|")
            name, fields = parts[0], dict(kv(x) for x in parts[1:])
            if name == "script":
                script = fields.get("value", "")
                lang = fields.get("lang", lang)
                voice_ref = fields.get("voice")
            elif name == "judge_default":
                judge_vector = canon.parse_vector(fields["vector"])
                judge_conf = float(fields.get("confidence", judge_conf))
                judge_reason = fields.get("reason", "")
            elif "id" in fields:
                pending_fact = (name, fields)
            i += 1
            continue
        if m and m.group("kind") == "LIST":
            entity = m.group("head").strip()
            items = []
            j = i + 1
            while j < len(lines) and lines[j].strip() and not lines[j].startswith("::") and not lines[j].startswith("["):
                items.append(parse_track_item(lines[j]))
                j += 1
            if entity.upper().endswith("SHOTS"):
                shots.extend(items)
            elif entity.upper().endswith("OVERLAYS"):
                overlays.extend(items)
            i = j
            continue
        if line.startswith("[GEN:"):
            gen = canon.parse_gen(line)
            if pending_fact is None:
                raise BlueprintError("line %d: a GEN line with no ::FACT{<name>|id:@TAKE_X|...} before it" % (i + 1))
            name, fields = pending_fact
            tid = fields["id"]
            kind = fields.get("kind") or ("cut" if name.startswith("cut") else {"I": "image", "V": "video", "A": "voice"}[gen.kind])
            if name.startswith("cut"):
                kind = "cut"
                cut_id = tid
            takes[tid] = Take(tid, name, kind, gen, {k: v for k, v in fields.items() if k not in ("id", "kind", "conf")})
            pending_fact = None
        i += 1
    if not script:
        raise BlueprintError("no ::FACT{script|...|value:\"...\"} in the blueprint")
    if judge_vector is None:
        raise BlueprintError("no ::FACT{judge_default|vector:\"...\"|...}: the vector of the act is perceived by the author, M is computed")
    for item in shots + overlays:
        if item.take not in takes:
            raise BlueprintError("track item %s names %s, which no take FACT declares" % (item.name, item.take))
    slots = {m.group("name") for m in SLOT.finditer(script)}
    for item in shots + overlays:
        for s in (item.start_slot, item.end_slot):
            if s not in slots:
                raise BlueprintError("track item %s names slot %s, which the script does not cue" % (item.name, s))
    return Blueprint(path, text, header, presets, script, lang, voice_ref, judge_vector, judge_conf, judge_reason,
                     takes, shots, overlays, cut_id)


def parse_track_item(line: str) -> TrackItem:
    """'hook: take=@TAKE_HOOK from=hook to=hook layer=top'"""
    name, _, rest = line.strip().partition(":")
    kvs = dict(p.split("=", 1) for p in rest.split() if "=" in p)
    for k in ("take", "from", "to"):
        if k not in kvs:
            raise BlueprintError("track item %r lacks %s=" % (name.strip(), k))
    return TrackItem(name.strip(), kvs["take"], kvs["from"], kvs["to"], kvs.get("layer", "base"), kvs.get("region"))


# ------------------------------------------------------------------ checks (imt check)
def check(bp: Blueprint) -> list[str]:
    """Findings beyond the grammar validator: closed registries on every GEN line and preset, slots, tracks."""
    out = []
    for t in bp.takes.values():
        for f in canon.check_gen(t.gen):
            out.append("%s: %s" % (t.id, f))
        ref = t.preset_ref()
        if ref and ref not in bp.presets:
            out.append("%s: ref=%s names no ::STATE preset" % (t.id, ref))
    for e, p in bp.presets.items():
        for k in p.fields:
            if k in ("scope", "kind", "role"):
                continue
            if k not in canon.MEDIA_KEYS and k not in canon.CORE_KEYS:
                out.append("%s: field %s is neither a media key nor a core key" % (e, k))
        for f in canon.check_values(p.media_fields()):
            out.append("%s: %s" % (e, f))
        for k in p.body:
            if k not in canon.REGION_KEYS:
                out.append("%s: body key %s is not one of the four region body keys" % (e, k))
    for t in bp.takes.values():
        for k, v in t.gen.keys.items():
            if "]]>" in str(v):
                out.append("%s: %s holds the three characters that end a CDATA section (]]>); change the value before generating (MOTHER RULE seal)" % (t.id, k))
        if "]]>" in str(t.meta.get("reason", "")):
            out.append("%s: reason holds ]]>; the R line of its JUDGE block could not be sealed, change the words" % t.id)
        if t.kind == "voice" and " ".join(str(t.gen.keys.get("dlg", "")).split()) != " ".join(bp.spoken_text().split()):
            out.append("%s: dlg is not the script (the voice speaks the script FACT; the GEN line must say the same words)" % t.id)
    for e, p in bp.presets.items():
        for k, v in list(p.fields.items()) + list(p.body.items()):
            if "]]>" in str(v):
                out.append("%s: %s holds ]]>, which no XMP sidecar can carry; change the value" % (e, k))
    if not any(t.kind == "voice" for t in bp.take_list()):
        out.append("no voice take (::FACT{voice|id:@TAKE_VOICE|kind:voice|...} with an @AUD GEN line): nothing speaks the script")
    if not bp.slots():
        out.append("the script cues no slot: nothing anchors a shot to a word")
    if not bp.shots:
        out.append("no ::LIST{@TRACK_SHOTS} items")
    if bp.cut() is None:
        out.append("no ::FACT{cut|id:@CUT|...} with a @VID GEN line for the assembled cut")
    elif bp.cut().gen.target != "@VID":
        out.append("the cut GEN line must be on @VID")
    try:
        canon.judge(bp.judge_vector, bp.judge_conf, bp.judge_reason)
    except ValueError as e:
        out.append("judge_default: %s" % e)
    return out


# ------------------------------------------------------------------ variants
def load_variants(path: str) -> list[dict]:
    data = json.load(io.open(path, encoding="utf-8"))
    variants = data.get("variants", data if isinstance(data, list) else [])
    for v in variants:
        if "id" not in v or not re.match(r"^[A-Za-z0-9_-]+$", v["id"]):
            raise BlueprintError("every variant needs an id of letters, digits, _ or -")
    return variants


def apply_variant(bp: Blueprint, variant: dict) -> Blueprint:
    """A copy of the blueprint with the variant's overrides applied: slots or whole script, lang, voice, take keys.
    A take whose GEN line changes gets the new line rebuilt in the same key order (SPEC-v4.1: the line is the request)."""
    out = copy.deepcopy(bp)
    if "script" in variant:
        out.script = variant["script"]
    for slot, text in (variant.get("slots") or {}).items():
        pat = re.compile(r"@\{%s\}.*?@\{/%s\}" % (slot, slot), re.S)
        if not pat.search(out.script):
            raise BlueprintError("variant %s overrides slot %s, which the script does not cue" % (variant["id"], slot))
        out.script = pat.sub(lambda m: "@{%s}%s@{/%s}" % (slot, text, slot), out.script, count=1)
    if "lang" in variant:
        out.lang = variant["lang"]
    if "voice" in variant and out.voice_ref and out.voice_ref in out.presets:
        out.presets[out.voice_ref].fields["sbj"] = variant["voice"]
    for tid, keys in (variant.get("takes") or {}).items():
        if tid not in out.takes:
            raise BlueprintError("variant %s overrides %s, which no take FACT declares" % (variant["id"], tid))
        t = out.takes[tid]
        merged = dict(t.gen.keys)
        merged.update({k: str(v) for k, v in keys.items()})
        t.gen = canon.parse_gen(canon.format_gen(t.gen.target, merged, t.gen.path))
    # the voice take speaks the (possibly new) script
    for t in out.takes.values():
        if t.kind == "voice":
            merged = dict(t.gen.keys)
            merged["dlg"] = out.spoken_text()
            t.gen = canon.parse_gen(canon.format_gen(t.gen.target, merged, t.gen.path))
    return out
