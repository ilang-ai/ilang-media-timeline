"""Media-Chain 1.2 seals: the payload bytes, the PNG text chunk, the XMP sidecar, the c2patool assertion, and
reading a chain back out of a file the way the dataset gate (tools/check_series.py) reads it.

The payload is the GEN line, a line feed, the four JUDGE lines, a line feed, UTF-8, no carriage return anywhere
(MEDIA-CHAIN 1.2 RULE seal). Where it goes:
- a PNG nobody has signed: an iTXt chunk with keyword ai.ilang.chain, uncompressed, placed before the first IDAT;
- a JPEG, MP4 or other C2PA carrier nobody has signed, when c2patool is on PATH: one assertion labelled ai.ilang.chain
  with a data field chain holding the payload;
- otherwise a sidecar <file>.xmp beside the file whose bytes contain the payload verbatim. The envelope this engine
  writes is the one MEDIA-CHAIN-MOTHER 1.2 describes: x:xmpmeta, rdf:RDF, rdf:Description with xmlns:ilang bound to
  https://ilang.ai/media-chain/, ilang:chain holding the payload in a CDATA section, ilang:file holding the sha256 of
  the file as it came. The gate reads the payload out of the sidecar and ignores the envelope.
Standard library only.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import zlib
from dataclasses import dataclass
from typing import Optional

LABEL = b"ai.ilang.chain"
LABEL_STR = "ai.ilang.chain"
XMP_NS = "https://ilang.ai/media-chain/"
PNG_SIG = b"\x89PNG\r\n\x1a\n"
CDATA_END = "]]>"


class ChainError(Exception):
    """A seal could not be written or read back as the gate reads it."""


# ------------------------------------------------------------------ payload
def payload_bytes(gen_line: str, judge_lines: list[str]) -> bytes:
    """The exact chain bytes: GEN line, LF, four JUDGE lines joined by LF, LF. Refuses a carriage return."""
    if len(judge_lines) != 4 or judge_lines[0].strip() != "::JUDGE{v5.0}":
        raise ChainError("the judgment is four lines starting with ::JUDGE{v5.0}")
    text = gen_line + "\n" + "\n".join(judge_lines) + "\n"
    if "\r" in text:
        raise ChainError("a carriage return in the payload; the chain is written with LF only")
    return text.encode("utf-8")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with io.open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------------------------ PNG text chunk
def _chunk(ctype: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)


def png_chunks(data: bytes):
    """Yield (type, data) for every chunk of a PNG; raises ChainError when the bytes are not a PNG."""
    if data[:8] != PNG_SIG:
        raise ChainError("not a PNG")
    i = 8
    while i + 8 <= len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]
        t = data[i + 4:i + 8]
        yield t, data[i + 8:i + 8 + n]
        i += 12 + n
        if t == b"IEND":
            break


def png_write_chain(png: bytes, payload: bytes) -> bytes:
    """Return the PNG with one uncompressed iTXt chunk keyword ai.ilang.chain inserted before the first IDAT.
    An existing ai.ilang.chain text chunk is removed first, so a take sealed twice carries one chain."""
    out = [PNG_SIG]
    inserted = False
    itxt = LABEL + b"\x00" + b"\x00" + b"\x00" + b"\x00" + b"\x00" + payload   # keyword, comp flag 0, method 0, lang "", translated ""
    for t, d in png_chunks(png):
        if t in (b"iTXt", b"tEXt", b"zTXt") and d.split(b"\x00", 1)[0] == LABEL:
            continue
        if t == b"IDAT" and not inserted:
            out.append(_chunk(b"iTXt", itxt))
            inserted = True
        out.append(_chunk(t, d))
    if not inserted:
        raise ChainError("the PNG has no IDAT chunk")
    return b"".join(out)


def png_read_chain(png: bytes) -> Optional[bytes]:
    """The payload in the first text chunk keyed ai.ilang.chain (iTXt, tEXt or zTXt), as the gate reads it."""
    for t, d in png_chunks(png):
        if t == b"tEXt":
            kw, _, txt = d.partition(b"\x00")
            if kw == LABEL:
                return txt
        elif t == b"zTXt":
            kw, _, rest = d.partition(b"\x00")
            if kw == LABEL:
                try:
                    return zlib.decompress(rest[1:])
                except zlib.error:
                    return None
        elif t == b"iTXt":
            kw, _, rest = d.partition(b"\x00")
            if kw != LABEL or len(rest) < 2:
                continue
            comp, rest = rest[0], rest[2:]
            _, _, rest = rest.partition(b"\x00")
            _, _, txt = rest.partition(b"\x00")
            if comp:
                try:
                    txt = zlib.decompress(txt)
                except zlib.error:
                    return None
            return txt
    return None


# ------------------------------------------------------------------ XMP sidecar
def xmp_sidecar_text(payload: bytes, file_sha256: str) -> str:
    text = payload.decode("utf-8")
    if CDATA_END in text:
        raise ChainError("the payload holds ']]>' and cannot be sealed in a CDATA section; change the quoted value before generating")
    return ("<?xpacket begin=\"﻿\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>\n"
            "<x:xmpmeta xmlns:x=\"adobe:ns:meta/\">\n"
            " <rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\">\n"
            "  <rdf:Description xmlns:ilang=\"" + XMP_NS + "\">\n"
            "   <ilang:chain><![CDATA[" + text + "]]></ilang:chain>\n"
            "   <ilang:file>" + file_sha256 + "</ilang:file>\n"
            "  </rdf:Description>\n"
            " </rdf:RDF>\n"
            "</x:xmpmeta>\n"
            "<?xpacket end=\"w\"?>\n")


def xmp_write(path: str, payload: bytes) -> str:
    """Write <path>.xmp beside the file, bound to the file's sha256 as it is now. Returns the sidecar path."""
    sidecar = path + ".xmp"
    text = xmp_sidecar_text(payload, sha256_file(path))        # built first: a refused payload leaves no empty sidecar behind
    io.open(sidecar, "w", encoding="utf-8", newline="\n").write(text)
    return sidecar


_CDATA = re.compile(r"<ilang:chain><!\[CDATA\[(.*?)\]\]></ilang:chain>", re.S)
_FILE = re.compile(r"<ilang:file>([0-9a-f]{64})</ilang:file>")


def xmp_read(path: str) -> tuple[Optional[bytes], Optional[str]]:
    """(payload bytes, file sha256) from <path>.xmp, or (None, None) when there is no sidecar or no chain in it."""
    sidecar = path + ".xmp"
    if not os.path.exists(sidecar):
        return None, None
    text = io.open(sidecar, encoding="utf-8", newline="").read()
    m = _CDATA.search(text)
    f = _FILE.search(text)
    return (m.group(1).encode("utf-8") if m else None), (f.group(1) if f else None)


# ------------------------------------------------------------------ c2patool
def c2patool_path() -> Optional[str]:
    return shutil.which("c2patool")


def c2pa_manifest(payload: bytes) -> dict:
    """The manifest definition c2patool -m takes: one assertion labelled ai.ilang.chain, data.chain the payload."""
    return {"claim_generator": "ilang-media-timeline", "assertions": [{"label": LABEL_STR, "data": {"chain": payload.decode("utf-8")}}]}


def c2pa_write(path: str, payload: bytes, out_path: Optional[str] = None) -> str:
    tool = c2patool_path()
    if not tool:
        raise ChainError("c2patool is not on PATH")
    out_path = out_path or path
    manifest = path + ".c2pa.json"
    io.open(manifest, "w", encoding="utf-8", newline="\n").write(json.dumps(c2pa_manifest(payload), ensure_ascii=False, indent=1))
    tmp = out_path + ".sealed"
    r = subprocess.run([tool, path, "-m", manifest, "-o", tmp, "-f"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode != 0:
        raise ChainError("c2patool: " + (r.stderr or r.stdout).strip()[:300])
    os.replace(tmp, out_path)
    return out_path


def chain_from_c2pa_json(doc) -> tuple[Optional[bytes], Optional[str]]:
    """The gate's reading of a c2patool report: a label field starting with ai.ilang.chain and data (c2patool to 0.27),
    or an assertion store keyed by label (0.29.0 --detailed). First match wins."""
    found = []

    def walk(o):
        if isinstance(o, dict):
            label = o.get("label")
            if isinstance(label, str) and label.startswith(LABEL_STR) and "data" in o:
                found.append(o["data"])
            for k, v in o.items():
                if isinstance(k, str) and k.startswith(LABEL_STR):
                    found.append(v["data"] if isinstance(v, dict) and "data" in v else v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(doc)
    if not found:
        return None, "no assertion labelled ai.ilang.chain"
    d = found[0]
    if isinstance(d, str):
        return d.encode("utf-8"), None
    if isinstance(d, dict) and isinstance(d.get("chain"), str):
        return d["chain"].encode("utf-8"), None
    return json.dumps(d, ensure_ascii=False).encode("utf-8"), None


def c2pa_read(path: str) -> tuple[Optional[bytes], Optional[str]]:
    tool = c2patool_path()
    if not tool:
        return None, "c2patool not on PATH"
    try:
        r = subprocess.run([tool, path, "--detailed"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "c2patool: %s" % e
    if r.returncode != 0:
        return None, "c2patool: " + (r.stderr or r.stdout).strip()[:200]
    try:
        return chain_from_c2pa_json(json.loads(r.stdout))
    except ValueError:
        return None, "c2patool: output is not JSON"


# ------------------------------------------------------------------ seal and read back
@dataclass
class ReadBack:
    chain: Optional[bytes]
    how: str
    reason: Optional[str]
    file_sha256_bound: Optional[str] = None   # the sha256 an XMP sidecar names, when read from one


def read_chain(path: str) -> ReadBack:
    """Read the chain the way the gate does: PNG text chunk first, then the XMP sidecar, then a C2PA assertion."""
    data = io.open(path, "rb").read()
    is_png = data[:8] == PNG_SIG
    if is_png:
        txt = png_read_chain(data)
        if txt is not None:
            return ReadBack(txt, "PNG text chunk ai.ilang.chain", None)
    payload, bound = xmp_read(path)
    if os.path.exists(path + ".xmp"):
        if payload is None:
            return ReadBack(None, "XMP sidecar", "the sidecar holds no ilang:chain CDATA section")
        return ReadBack(payload, "XMP sidecar " + os.path.basename(path) + ".xmp", None, bound)
    chain, why = c2pa_read(path)
    if chain is not None:
        return ReadBack(chain, "C2PA assertion ai.ilang.chain", None)
    if is_png:
        return ReadBack(None, "PNG", "no text chunk ai.ilang.chain in the PNG and no sidecar")
    return ReadBack(None, "file", "no sidecar and no C2PA assertion (%s)" % why)


def seal(path: str, payload: bytes, prefer_c2pa: bool = True) -> ReadBack:
    """Seal one file and read the chain back; raises ChainError unless the read-back equals the payload byte for byte.
    PNG: text chunk inside the file. Other formats: c2patool when present and wanted, else the XMP sidecar."""
    data = io.open(path, "rb").read()
    if data[:8] == PNG_SIG:
        io.open(path, "wb").write(png_write_chain(data, payload))
    elif prefer_c2pa and c2patool_path():
        c2pa_write(path, payload)
    else:
        xmp_write(path, payload)
    back = read_chain(path)
    if back.chain != payload:
        raise ChainError("read-back differs from the payload (%s): %s" % (back.how, back.reason or "%d vs %d bytes" % (len(back.chain or b""), len(payload))))
    if back.file_sha256_bound and back.file_sha256_bound != sha256_file(path):
        raise ChainError("the sidecar names a different file sha256")
    return back


def verify(path: str, payload: bytes) -> ReadBack:
    """Read back and compare; returns the ReadBack with reason set when it does not match."""
    back = read_chain(path)
    if back.chain is None:
        return back
    if back.chain != payload:
        return ReadBack(back.chain, back.how, "the chain in the file (%d bytes) is not the payload (%d bytes)" % (len(back.chain), len(payload)), back.file_sha256_bound)
    if back.file_sha256_bound and back.file_sha256_bound != sha256_file(path):
        return ReadBack(back.chain, back.how, "the sidecar is bound to a different file sha256", back.file_sha256_bound)
    return back
