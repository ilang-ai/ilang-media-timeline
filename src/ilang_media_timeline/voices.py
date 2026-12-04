"""Mode 1 voices: speech from a vendor the user holds a key for, keys read from the environment and never written anywhere.

- tencent: Tencent Cloud TTS TextToVoice (2019-08-23) with EnableSubtitle, which returns the time of every spoken
  character or word, so the timeline cuts on the vendor's own boundaries (timing "native").
  Keys: TENCENTCLOUD_SECRET_ID and TENCENTCLOUD_SECRET_KEY. The voice is the VoiceType number in the blueprint's voice
  preset (sbj); a name that is not a number falls back to a default by language and the note says so.
- openai: OpenAI /v1/audio/speech (gpt-4o-mini-tts) returns no word times, so the audio is transcribed once with
  whisper-1 and its word timestamps are the boundaries (timing "whisper-1", a second paid call, said in the record).
  Key: OPENAI_API_KEY. The voice is one of OpenAI's voice names; another name falls back to alloy and the note says so.

Every function takes an optional `http` callable (url, data, headers) -> (status, body bytes) so the tests run without a
network; the default is urllib. Errors carry the vendor's own message verbatim (RULE logs_verbatim) and never the key.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import io
import json
import os
import urllib.error
import urllib.request
import uuid
from typing import Callable, Optional

from .aligner import Synthesis, Word, norm

Http = Callable[[str, bytes, dict], tuple]

TENCENT_DEFAULT_VOICE = {"zh": "101001", "en": "101050"}       # 智瑜 (zh), WeJack (en); other languages use the English default
OPENAI_VOICES = ("alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse", "marin", "cedar")
OPENAI_SPEECH_MODEL = "gpt-4o-mini-tts"
OPENAI_TRANSCRIBE_MODEL = "whisper-1"
PROVIDER_IDS = {"edge-tts": "mode0-edge-tts", "synthetic": "mode0-synthetic", "tencent": "mode1-tencent-tts", "openai": "mode1-openai-tts"}


EDGE_DEFAULT_VOICE = {"zh": "zh-CN-XiaoxiaoNeural", "en": "en-US-GuyNeural", "es": "es-ES-AlvaroNeural", "ja": "ja-JP-NanamiNeural",
                      "ko": "ko-KR-SunHiNeural", "fr": "fr-FR-DeniseNeural", "de": "de-DE-KatjaNeural", "pt": "pt-BR-FranciscaNeural", "ru": "ru-RU-SvetlanaNeural"}
_EDGE_NAME = __import__("re").compile(r"^[a-z]{2,3}-[A-Za-z]{2,4}-[A-Za-z0-9]+Neural$")


def edge_voice(voice: str, lang: str) -> tuple[str, str]:
    """(edge-tts voice name, note). A name of the edge form is used as is; anything else (a Tencent number, an OpenAI
    name, nothing) takes the default for the language and the note says so."""
    v = (voice or "").strip()
    if _EDGE_NAME.match(v):
        return v, ""
    d = EDGE_DEFAULT_VOICE.get((lang or "en").split("-")[0].lower(), EDGE_DEFAULT_VOICE["en"])
    return d, ("voice %r is not an edge-tts voice name; %s used" % (v, d)) if v else ""


def provider_id(tts_mode: str) -> str:
    return PROVIDER_IDS.get(tts_mode, "mode0-" + tts_mode)


def keys_present(provider: str) -> bool:
    if provider == "tencent":
        return bool(os.environ.get("TENCENTCLOUD_SECRET_ID") and os.environ.get("TENCENTCLOUD_SECRET_KEY"))
    if provider == "openai":
        return bool(os.environ.get("OPENAI_API_KEY"))
    return False


def _urllib_http(url: str, data: bytes, headers: dict) -> tuple:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


# ------------------------------------------------------------------ Tencent Cloud TTS
def _tc3_headers(secret_id: str, secret_key: str, service: str, host: str, version: str, action: str, payload: bytes, region: str, now: Optional[int] = None) -> dict:
    ts = int(now if now is not None else datetime.datetime.now(datetime.timezone.utc).timestamp())
    date = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d")
    ct = "application/json; charset=utf-8"
    canonical = "POST\n/\n\ncontent-type:%s\nhost:%s\nx-tc-action:%s\n\ncontent-type;host;x-tc-action\n%s" % (
        ct, host, action.lower(), hashlib.sha256(payload).hexdigest())
    scope = "%s/%s/tc3_request" % (date, service)
    to_sign = "TC3-HMAC-SHA256\n%d\n%s\n%s" % (ts, scope, hashlib.sha256(canonical.encode("utf-8")).hexdigest())
    k = hmac.new(("TC3" + secret_key).encode("utf-8"), date.encode("utf-8"), hashlib.sha256).digest()
    k = hmac.new(k, service.encode("utf-8"), hashlib.sha256).digest()
    k = hmac.new(k, b"tc3_request", hashlib.sha256).digest()
    sig = hmac.new(k, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    return {"Authorization": "TC3-HMAC-SHA256 Credential=%s/%s, SignedHeaders=content-type;host;x-tc-action, Signature=%s" % (secret_id, scope, sig),
            "Content-Type": ct, "Host": host, "X-TC-Action": action, "X-TC-Timestamp": str(ts), "X-TC-Version": version, "X-TC-Region": region}


def tencent_voice(voice: str, lang: str) -> tuple[str, str]:
    """(VoiceType as a string, note). A numeric sbj is the VoiceType; anything else takes the default for the language."""
    v = (voice or "").strip()
    if v.isdigit():
        return v, ""
    d = TENCENT_DEFAULT_VOICE.get((lang or "en").split("-")[0].lower(), TENCENT_DEFAULT_VOICE["en"])
    return d, ("voice %r is not a Tencent VoiceType number; VoiceType %s used" % (v, d)) if v else ""


def synthesize_tencent(text: str, voice: str, out_path: str, lang: str = "zh", http: Optional[Http] = None, region: str = "ap-shanghai") -> tuple[Synthesis, str]:
    """(synthesis, note). Raises RuntimeError with the vendor's message when the call fails or no key is in the environment."""
    sid, sk = os.environ.get("TENCENTCLOUD_SECRET_ID", ""), os.environ.get("TENCENTCLOUD_SECRET_KEY", "")
    if not (sid and sk):
        raise RuntimeError("tencent: TENCENTCLOUD_SECRET_ID and TENCENTCLOUD_SECRET_KEY are not both in the environment")
    vt, note = tencent_voice(voice, lang)
    payload = json.dumps({"Text": text, "SessionId": str(uuid.uuid4()), "VoiceType": int(vt), "Codec": "mp3", "EnableSubtitle": True}, ensure_ascii=False).encode("utf-8")
    host = "tts.tencentcloudapi.com"
    headers = _tc3_headers(sid, sk, "tts", host, "2019-08-23", "TextToVoice", payload, region)
    status, body = (http or _urllib_http)("https://" + host, payload, headers)
    try:
        resp = json.loads(body.decode("utf-8")).get("Response", {})
    except (ValueError, AttributeError):
        raise RuntimeError("tencent: HTTP %s, body is not the API's JSON" % status)
    if "Error" in resp:
        err = resp["Error"]
        raise RuntimeError("tencent: %s: %s (RequestId %s)" % (err.get("Code"), err.get("Message"), resp.get("RequestId")))
    audio = base64.b64decode(resp.get("Audio", ""))
    if not audio:
        raise RuntimeError("tencent: the response carries no audio (RequestId %s)" % resp.get("RequestId"))
    io.open(out_path, "wb").write(audio)
    words, end = [], 0
    for item in resp.get("Subtitles") or []:
        t = str(item.get("Text", ""))
        s, e = int(item.get("BeginTime", 0)), int(item.get("EndTime", 0))
        end = max(end, e)
        if not norm(t):                                   # punctuation (a pause) joins the word before it; the trailing silence item carries nothing
            if t.strip() and words:
                words[-1].text += t
                words[-1].end_ms = max(words[-1].end_ms, e)
            continue
        words.append(Word(len(words), t, s, e))
    if not words:
        raise RuntimeError("tencent: the response carries no subtitle times (EnableSubtitle); nothing to cut on (RequestId %s)" % resp.get("RequestId"))
    return Synthesis(out_path, words, "tencent", vt, max(end, words[-1].end_ms) + 300, "native"), note


# ------------------------------------------------------------------ OpenAI speech + whisper-1 word times
def openai_voice(voice: str) -> tuple[str, str]:
    v = (voice or "").strip().lower()
    if v in OPENAI_VOICES:
        return v, ""
    return "alloy", ("voice %r is not an OpenAI voice name; alloy used" % voice) if v else ""


def _multipart(fields: dict, file_field: str, filename: str, content: bytes, content_type: str) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out += [("--%s\r\n" % b).encode(), ('Content-Disposition: form-data; name="%s"\r\n\r\n' % k).encode(), str(v).encode("utf-8"), b"\r\n"]
    out += [("--%s\r\n" % b).encode(), ('Content-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (file_field, filename, content_type)).encode(),
            content, b"\r\n", ("--%s--\r\n" % b).encode()]
    return b"".join(out), "multipart/form-data; boundary=" + b


def synthesize_openai(text: str, voice: str, out_path: str, http: Optional[Http] = None, model: str = OPENAI_SPEECH_MODEL) -> tuple[Synthesis, str]:
    """(synthesis, note). Speech from /v1/audio/speech, word times from /v1/audio/transcriptions (whisper-1)."""
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise RuntimeError("openai: OPENAI_API_KEY is not in the environment")
    v, note = openai_voice(voice)
    auth = {"Authorization": "Bearer " + key}
    call = http or _urllib_http
    status, body = call("https://api.openai.com/v1/audio/speech", json.dumps({"model": model, "voice": v, "input": text, "response_format": "mp3"}).encode("utf-8"),
                        {**auth, "Content-Type": "application/json"})
    if status != 200:
        raise RuntimeError("openai speech: HTTP %s: %s" % (status, _openai_error(body)))
    if not body:
        raise RuntimeError("openai speech: empty audio")
    io.open(out_path, "wb").write(body)
    data, ct = _multipart({"model": OPENAI_TRANSCRIBE_MODEL, "response_format": "verbose_json", "timestamp_granularities[]": "word"}, "file", "voice.mp3", body, "audio/mpeg")
    status, tbody = call("https://api.openai.com/v1/audio/transcriptions", data, {**auth, "Content-Type": ct})
    if status != 200:
        raise RuntimeError("openai transcription: HTTP %s: %s" % (status, _openai_error(tbody)))
    d = json.loads(tbody.decode("utf-8"))
    words = [Word(i, str(w.get("word", "")).strip(), int(round(float(w["start"]) * 1000)), int(round(float(w["end"]) * 1000)))
             for i, w in enumerate(d.get("words") or []) if norm(str(w.get("word", "")))]
    if not words:
        raise RuntimeError("openai transcription: no word timestamps returned; nothing to cut on")
    dur = int(round(float(d.get("duration") or 0) * 1000)) or words[-1].end_ms
    return Synthesis(out_path, words, "openai", v, max(dur, words[-1].end_ms) + 300, OPENAI_TRANSCRIBE_MODEL), note


def _openai_error(body: bytes) -> str:
    try:
        return json.dumps(json.loads(body.decode("utf-8")).get("error", {}), ensure_ascii=False)[:300]
    except (ValueError, AttributeError):
        return body[:200].decode("utf-8", "replace")
