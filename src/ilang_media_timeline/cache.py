"""Content-addressed take cache. Before any provider or renderer is called the take's key is computed:
sha256(canonical GEN line + LF + resolved preset state as sorted JSON + LF + provider id + LF + asset schema version).
A hit copies the immutable artifact and its original chain metadata out of the store; the generator is not called again.
A variant that changes only one card reuses every other take and the telemetry says so."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
from dataclasses import dataclass, field

ASSET_SCHEMA_VERSION = "imt-asset/1"


def content_key(gen_line: str, ref_state: dict, provider_id: str, schema_version: str = ASSET_SCHEMA_VERSION) -> str:
    h = hashlib.sha256()
    h.update(gen_line.strip().encode("utf-8") + b"\n")
    h.update(json.dumps(ref_state, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n")
    h.update(provider_id.encode("utf-8") + b"\n")
    h.update(schema_version.encode("utf-8"))
    return h.hexdigest()


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    hit_keys: list = field(default_factory=list)
    miss_keys: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"cache_hits": self.hits, "cache_misses": self.misses, "hit_keys": self.hit_keys, "miss_keys": self.miss_keys}


class TakeCache:
    def __init__(self, root: str):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.stats = CacheStats()

    def _dir(self, key: str) -> str:
        return os.path.join(self.root, key)

    def lookup(self, key: str):
        """(artifact path, meta dict) when the key is in the store, else None; counts the hit or miss."""
        d = self._dir(key)
        meta_path = os.path.join(d, "meta.json")
        if os.path.isfile(meta_path):
            meta = json.load(io.open(meta_path, encoding="utf-8"))
            art = os.path.join(d, meta["artifact"])
            if os.path.isfile(art):
                self.stats.hits += 1
                self.stats.hit_keys.append(key)
                return art, meta
        self.stats.misses += 1
        self.stats.miss_keys.append(key)
        return None

    def peek(self, key: str):
        """(artifact path, meta dict) without counting: for reading back what this run just stored."""
        d = self._dir(key)
        meta_path = os.path.join(d, "meta.json")
        if not os.path.isfile(meta_path):
            return None
        meta = json.load(io.open(meta_path, encoding="utf-8"))
        art = os.path.join(d, meta["artifact"])
        return (art, meta) if os.path.isfile(art) else None

    def store(self, key: str, artifact_path: str, meta: dict) -> str:
        d = self._dir(key)
        os.makedirs(d, exist_ok=True)
        name = os.path.basename(artifact_path)
        dst = os.path.join(d, name)
        shutil.copyfile(artifact_path, dst)
        m = dict(meta)
        m["artifact"] = name
        m["key"] = key
        io.open(os.path.join(d, "meta.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
        return dst

    def copy_out(self, key: str, dst_path: str):
        """Copy the immutable artifact to dst_path and return its meta; None when the key is not stored."""
        got = self.lookup(key)
        if got is None:
            return None
        art, meta = got
        os.makedirs(os.path.dirname(dst_path) or ".", exist_ok=True)
        shutil.copyfile(art, dst_path)
        return meta
