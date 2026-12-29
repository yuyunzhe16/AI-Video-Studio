"""Volcengine V3 narration, native word timings and single-line subtitles."""
from __future__ import annotations

import base64
from bisect import bisect_left
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
from time import perf_counter, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4
import wave

import numpy as np

from .publish import publish_files

ENDPOINT = "https://voice.cn-beijing.volces.com/api/v3/text-to-speech/{speaker}/streaming"
LOCAL_VOICE_CFG = Path(__file__).resolve().parents[1] / "voice.local.json"
DEFAULT_PRONUNCIATION = Path(__file__).resolve().parents[1] / "pronunciation.json"
if not DEFAULT_PRONUNCIATION.is_file():
    DEFAULT_PRONUNCIATION = Path(sys.prefix) / "share" / "zk-native-compiler" / "pronunciation.json"
PRESET_SPEAKERS = {
    "liufei": "multi_male_liufei2_v3_uranus_bigtts",
    "dayi": "multi_male_dayi_v3_uranus_bigtts",
    "qinqienv": "multi_female_qinqienv_v3_uranus_bigtts",
}
_QINQIENV_DIRECTION = (
    "像和熟悉的朋友分享经验一样，亲切自然，语气随内容变化。"
    "在语义完整处自然停顿，避免念稿感和播音腔。"
)
PRESET_DEFAULTS: dict[str, dict] = {
    "qinqienv": {"direction": _QINQIENV_DIRECTION},
}
_ENV_FIELDS = {
    "DOUBAO_APP_ID", "DOUBAO_ACCESS_TOKEN", "DOUBAO_ACCESS_KEY", "DOUBAO_API_KEY", "DOUBAO_AUTH_MODE",
}


def _parse_env(text: str) -> dict[str, str]:
    vals: dict[str, str] = {}
    for raw in text.lstrip("\ufeff").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$", line)
        if not m or m.group(1) not in _ENV_FIELDS:
            continue
        val = m.group(2).strip()
        val = val[1:-1] if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"') else val.split("#", 1)[0].strip()
        if val:
            vals[m.group(1)] = val
    return vals


def infer_voice(script_path: Path | None = None) -> str:
    """Look up the nearest account configuration for the script, regardless of folder name."""
    start = Path(script_path).resolve().parent if script_path else Path.cwd()
    for folder in (start, *start.parents):
        file = folder / "account.json"
        if file.is_file():
            try:
                data = json.loads(file.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{file} JSON 格式错误，第 {exc.lineno} 行。") from exc
            name = data.get("voice") if isinstance(data, dict) else None
            if not isinstance(name, str) or name not in PRESET_SPEAKERS:
                raise ValueError(f"{file} 的 voice 请选用 {', '.join(PRESET_SPEAKERS)}，或传入 --voice。")
            return name
        if (folder / "_shared/zk-native-compiler").is_dir():
            break
    raise ValueError("未找到账号的 account.json，请配置 voice 或显式传入 --voice。")


def _load_creds(voice: str) -> tuple[dict, dict]:
    speaker = PRESET_SPEAKERS.get(voice)
    if not speaker:
        raise ValueError(f"Unsupported voice: {voice}")
    cfg = json.loads(LOCAL_VOICE_CFG.read_text(encoding="utf-8-sig")) if LOCAL_VOICE_CFG.is_file() else {}
    preset = cfg.pop("voices", {}).get(voice, {})
    defaults = {"sampleRate": 24000, "speed": 1.2, "volume": 1.1, "tighten": True}
    for layer in (cfg, PRESET_DEFAULTS.get(voice, {}), preset):
        defaults.update({k: v for k, v in layer.items() if v is not None})
    path = Path(os.environ.get("AI_VIDEO_VOICE_ENV") or Path.home() / ".ai-video-studio/voice.env").expanduser()
    env = _parse_env(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    env.update({k: v for k in _ENV_FIELDS if (v := os.environ.get(k, "").strip())})
    token = env.get("DOUBAO_ACCESS_TOKEN") or env.get("DOUBAO_ACCESS_KEY")
    api_key = env.get("DOUBAO_API_KEY")
    mode = env.get("DOUBAO_AUTH_MODE") or (defaults.get("authMode") if api_key and token else None)
    mode = mode or ("api-key" if api_key else "legacy")
    if mode not in ("api-key", "legacy"):
        raise ValueError("Expected DOUBAO_AUTH_MODE api-key or legacy")
    key = api_key if mode == "api-key" else token
    app = env.get("DOUBAO_APP_ID") if mode == "legacy" else None
    if not key or (mode == "legacy" and not app):
        raise RuntimeError("Incomplete Volcengine credentials (no values logged).")
    return defaults, {"mode": mode, "speaker": speaker, "key": key, "app": app}


_MARKDOWN_LINK = re.compile(r"\[([^\[\]\n]+)\]\((?:[^()\n]|\([^()\n]*\))*\)")
# Seed TTS 3.0 HTTP inline tags (both fidelity modes), plus the studio's pause/whisper aliases.
# https://docs.volcengine.com/docs/doubao-voice/audio-emotion-tag-inline-best-practices
_VOICE_TAG = re.compile(
    r"\[(?i:开心|兴奋|无聊|伤心|心理痛苦|生气|紧张|恐惧|恐慌|惊讶|厌恶|好奇|疑惑|自信|命令|恳求|安抚|讽刺|"
    r"边笑边说|边哭边说|失望|无望|急切无助|挫败|担心|尴尬|愧疚|若有所思|冷漠|同情|严肃|"
    r"音高很低|音高低|音高高|音高很高|语速很慢|慢速|快速|语速很快|极低音量|低音量|高音量|极高音量|"
    r"耳语|轻柔发声|大喊|咕哝|无力|疲惫|疼痛中说话|边喘气边说|声音颤抖|结巴|急促|"
    r"笑声|轻笑|咯咯笑|呜咽|哭声|抽泣|嚎哭|尖叫|轻蔑哼声|吸气|深吸气|倒吸气|呼气|急促呼气|"
    r"叹气|喘息|喘鸣|清嗓|咳嗽|闷哼|呻吟|抽鼻子|打喷嚏|咂嘴|啧舌|打哈欠|失控狂笑|吞咽|"
    r"懊恼|害怕|惊慌|急切|嘟囔|哭着说|声音发抖|嗤笑|急呼气|急喘|喘鸣声|清嗓子|咳嗽声|痛哼|吸鼻子|喷嚏声|"
    r"happy|excited|bored|sad|distressed|angry|nervous|fearful|panicked|surprised|disgusted|curious|puzzled|"
    r"confident|commanding|pleading|reassuring|sarcastic|laughing|crying|disappointed|hopeless|desperate|"
    r"frustrated|worried|embarrassed|guilty|thoughtful|indifferent|sympathetic|serious|"
    r"(?:very )?(?:(?:low|high) pitch|slow|fast|quiet|loud)|whispering|soft|shouting|muttering|weak|tired|"
    r"in pain|panting|trembling|stammering|hurried|laughs|chuckles|giggles|whimpers|cries|sobs|wails|screams|"
    r"scoffs|inhales|inhales deeply|gasps|exhales|exhales sharply|sighs|pants|wheezing|clears throat|coughs|"
    r"grunts|groans|sniffs|sneezes|smacks lips|clicks tongue|yawns|laughing hysterically|swallows|"
    r"sobbing|desperately|nervously|stammers|停顿|pause|whisper)\](?!\()"
)
_BRACKET_TEXT = re.compile(r"\[([^\[\]\r\n]+)\](?!\()")


def _mask_voice_tags(text: str) -> str:
    """Ignore controls without moving pronunciation spans or source positions."""
    return _VOICE_TAG.sub(lambda m: " " * len(m[0]), text)


def strip_markdown_for_tts(text: str) -> str:
    """Remove common script markup without joining spoken paragraphs."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    text = re.sub(r"\A---[ \t]*\n.*?^---[ \t]*$", "", text, count=1, flags=re.M | re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"^[ \t]*(?:>[ \t]?)+", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*#{1,6}[ \t]+", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*[-*_]{3,}[ \t]*$", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*[-*+][ \t]+", "", text, flags=re.M)
    text = _MARKDOWN_LINK.sub(r"\1", text)
    text = re.sub(r"(\*\*|__|~~|\x60|\*)(?=\S)(.+?)(?<!\s)\1", r"\2", text)
    text = re.sub(r"(?<![a-zA-Z0-9])_(?=\S)(.+?)(?<!\s)_(?![a-zA-Z0-9])", r"\1", text)
    return re.sub(r"\n(?:[ \t]*\n)+", "\n\n", text).strip()


def _pronunciation_map(script_path: Path | None, pronunciation: Path | dict | None) -> dict[str, str]:
    mapping = {}

    def merge(source: Path | dict) -> None:
        layer = source if isinstance(source, dict) else json.loads(Path(source).read_text(encoding="utf-8-sig"))
        if not isinstance(layer, dict) or any(
            not isinstance(value, str) or not value.strip() for pair in layer.items() for value in pair
        ):
            raise ValueError("Pronunciation dictionary must be a JSON object mapping non-empty strings to strings.")
        mapping.update(layer)

    if DEFAULT_PRONUNCIATION.is_file():
        merge(DEFAULT_PRONUNCIATION)
    root = Path(script_path).parent if script_path else Path.cwd()
    if (path := root / "pronunciation.json").is_file():
        merge(path)
    if pronunciation is not None:
        merge(pronunciation)
    return mapping


def _pronunciation_pattern(mapping: dict[str, str]) -> re.Pattern | None:
    # Chinese prose commonly touches English terms without spaces. A Unicode
    # \b would also suppress valid matches in strings such as “学习VLA模型”.
    terms = []
    for key in sorted(mapping, key=len, reverse=True):
        left = r"(?<![A-Za-z0-9_])" if key[0].isalnum() else ""
        right = r"(?![A-Za-z0-9_])" if key[-1].isalnum() else ""
        if key[-1].isdigit():
            right += r"(?!\.\d)"  # π1 must not silently change π1.2.
        terms.append(left + re.escape(key) + right)
    # Consume a control as a whole, even if the dictionary also contains its name.
    return re.compile(rf"(?P<tag>{_VOICE_TAG.pattern})|" + "|".join(terms)) if terms else None


# Offsets refer to the actual text sent to TTS. Recording occurrences, rather
# than inverting the dictionary, preserves homophones and literal spoken forms.
_Edit = tuple[int, int, str]


def _pronounce(text: str, mapping: dict[str, str], pattern: re.Pattern | None) -> tuple[str, list[_Edit]]:
    edits = []
    shift = 0

    def replace(match: re.Match) -> str:
        nonlocal shift
        key = match.group()
        if match.lastgroup == "tag":
            return key
        spoken = mapping[key]
        if spoken != key:
            start = match.start() + shift
            edits.append((start, start + len(spoken), key))
            shift += len(spoken) - len(key)
        return spoken

    return (pattern.sub(replace, text) if pattern else text), edits


def _chunks(text: str, edits: list[_Edit], max_bytes: int):
    """Split after expansion, keeping pronunciations and controls atomic."""
    if len(text.encode("utf-8")) <= max_bytes:
        yield text, edits
        return
    protected = {start: end for start, end, _ in edits}
    protected.update((m.start(), m.end()) for m in _BRACKET_TEXT.finditer(text)
                     if _VOICE_TAG.fullmatch(m[0]) or len(m[0].encode("utf-8")) <= max_bytes)
    start = edit_idx = 0
    while start < len(text):
        pos = sentence_end = start
        size = 0
        while pos < len(text):
            end = protected.get(pos, pos + 1)
            size += len(text[pos:end].encode("utf-8"))
            if size > max_bytes:
                break
            pos = end
            if text[end - 1] in "。！？!?；;\n":
                sentence_end = end
        if pos == start:
            raise ValueError(f"A character, control tag or pronunciation exceeds the {max_bytes}-byte TTS block limit.")
        if pos < len(text) and sentence_end > start:
            pos = sentence_end
        raw = text[start:pos]
        left = start + len(raw) - len(raw.lstrip())
        chunk = raw.strip()
        local = []
        while edit_idx < len(edits) and edits[edit_idx][0] < pos:
            a, b, key = edits[edit_idx]
            local.append((max(0, a - left), min(len(chunk), b - left), key))
            edit_idx += 1
        if chunk:
            yield chunk, local
        start = pos


def _normalized(text: str) -> tuple[list[str], list[int]]:
    offsets = [i for i, ch in enumerate(text) if ch.isalnum()]
    return [text[i].casefold() for i in offsets], offsets


def _aligned_edits(spoken: str, actual: str, edits: list[_Edit]) -> list[_Edit]:
    """Match only recorded spans, allowing TTS to omit spaces or punctuation."""
    if actual == spoken:
        return edits

    src, src_pos = _normalized(spoken)
    dst, dst_pos = _normalized(actual)
    matches = [(0, 0, len(src))] if src == dst else SequenceMatcher(None, src, dst, autojunk=False).get_matching_blocks()
    result = []
    i = 0
    for start, end, key in edits:
        a, b = bisect_left(src_pos, start), bisect_left(src_pos, end)
        while i < len(matches) and matches[i][0] + matches[i][2] <= a:
            i += 1
        if i == len(matches):
            break
        x, y, n = matches[i]
        if x <= a < b <= x + n:
            result.append((dst_pos[a + y - x], dst_pos[b - 1 + y - x] + 1, key))
    return result


def _restore_author_ascii(words: list[dict], reference: str) -> list[dict]:
    """Restore ASCII spacing, casing and brackets only for aligned words."""
    actual = "".join(w["w"] for w in words)
    if not words or not reference or actual == reference:
        return words

    ref_norm, ref_pos = _normalized(reference)
    act_norm, act_pos = _normalized(actual)
    matches = SequenceMatcher(None, ref_norm, act_norm, autojunk=False).get_matching_blocks()
    act_to_ref = {act_pos[ax + k]: ref_pos[rx + k] for rx, ax, n in matches for k in range(n)}
    # Keep the native word timings when a tokenizer omits the delimiters.
    brackets = {}
    if "[" in reference:
        terms = [(m.start(), m.end(), m[0]) for m in _BRACKET_TEXT.finditer(reference)]
        for a, b, _ in _aligned_edits(reference, actual, terms):
            if actual[a - 1:a] == "(" and actual[b:b + 1] == ")":
                brackets[a - 1], brackets[b] = "[", "]"
            elif actual[a - 1:a] != "[" and actual[b:b + 1] != "]":
                brackets[a] = "[" + reference[act_to_ref[a]]
                brackets[b - 1] = brackets.get(b - 1, reference[act_to_ref[b - 1]]) + "]"

    out, pos, prev_end, prev_tail = [], 0, None, ""
    for w in words:
        chars = list(w["w"])
        mapped = []
        for j, ch in enumerate(chars):
            if (r := act_to_ref.get(pos + j)) is not None:
                mapped.append(r)
                if ch.isascii() and ch.isalpha():
                    chars[j] = reference[r]
            if pos + j in brackets:
                chars[j] = brackets[pos + j]
        restored = "".join(chars)
        if (mapped and prev_end is not None and not out[-1]["w"].endswith(" ")
                and prev_tail.isascii() and prev_tail.isalnum()
                and restored[0].isascii() and restored[0].isalnum()
                and any(ch.isspace() for ch in reference[prev_end + 1:mapped[0]])):
            restored = " " + restored
        out.append({**w, "w": restored})
        if mapped:
            prev_end = mapped[-1]
        prev_tail = restored.rstrip()[-1:] or prev_tail
        pos += len(chars)
    return out


def _author_from_edits(spoken: str, edits: list[_Edit]) -> str:
    parts, cur = [], 0
    for start, end, key in edits:
        parts.extend((spoken[cur:start], key))
        cur = end
    return "".join(parts) + spoken[cur:]


def _caption_words(words: list[dict], spoken: str, edits: list[_Edit]) -> list[dict]:
    """Fold pronunciation replacements back to canonical spelling and preserve ASCII spacing/casing."""
    author = _VOICE_TAG.sub("", _author_from_edits(spoken, edits))
    actual = "".join(w["w"] for w in words)
    if not edits and "[" not in actual:
        return _restore_author_ascii(words, author)
    chars = list(actual)
    # V3 omits controls from alignment. Also tolerate a literal echo across tokens.
    for tag in _VOICE_TAG.finditer(actual):
        chars[tag.start():tag.end()] = [""] * len(tag[0])
    inside = set()
    for start, end, key in _aligned_edits(_mask_voice_tags(spoken), _mask_voice_tags(actual), edits):
        chars[start:end] = [key] + [""] * (end - start - 1)
        inside.update(range(start + 1, end))
    result = []
    pos = 0
    for word in words:
        end = pos + len(word["w"])
        text = "".join(chars[pos:end])
        if pos in inside:
            result[-1]["w"] += text
            result[-1]["e"] = word["e"]
        elif text:
            result.append({**word, "w": text})
        pos = end
    return _restore_author_ascii(result, author)


def read_script(script_path: Path) -> str:
    path = Path(script_path)
    if path.suffix.lower() not in (".md", ".markdown", ".txt", ""):
        raise ValueError("Expected a Markdown or plain text script (.md, .markdown, .txt).")
    raw = path.read_text(encoding="utf-8-sig").strip()
    return strip_markdown_for_tts(raw) if path.suffix.lower() in (".md", ".markdown") else raw


def script_sha256(script_text: str) -> str:
    """Normalized SHA-256 of script text (after read_script / markdown stripping)."""
    normalized = script_text.replace("\r\n", "\n").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def load_script_blocks(script_path: Path | None = None, text: str | None = None,
                       max_bytes: int = 880, *, mapping: dict[str, str] | None = None) -> list[dict]:
    """Expand each paragraph once and split the actual request, preserving local edit offsets."""
    text = text.strip() if text is not None else read_script(script_path or Path("口播稿.md"))
    if not text:
        raise ValueError("No non-empty text blocks found to synthesize.")
    mapping = mapping or {}
    pattern = _pronunciation_pattern(mapping)
    blocks = []
    for para in re.split(r"\n\s*\n+", text):
        spoken, edits = _pronounce(para.strip(), mapping, pattern)
        blocks.extend({"text": chunk, "edits": local} for chunk, local in _chunks(spoken, edits, max_bytes))
    return blocks


def _wav_pcm(raw: bytes) -> tuple[bytes, int, int, int]:
    """Read PCM using actual bytes for the unbounded RIFF/data sizes in streaming WAV."""
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise EOFError("invalid WAV header")
    riff_size = struct.unpack_from("<I", raw, 4)[0]
    streaming = riff_size in (0, 0xFFFFFFFF)
    end = len(raw) if streaming else riff_size + 8
    if end > len(raw):
        raise EOFError("truncated WAV stream")
    pos = 12
    fmt = None
    while pos + 8 <= end:
        name, size = struct.unpack_from("<4sI", raw, pos)
        pos += 8
        if name == b"data" and (size == 0xFFFFFFFF or (streaming and size == 0)):
            size = end - pos
        if pos + size > end:
            raise EOFError("truncated WAV chunk")
        if name == b"fmt ":
            if size < 16:
                raise EOFError("truncated WAV format")
            encoding, ch, sr, _, _, bits = struct.unpack_from("<HHIIHH", raw, pos)
            if encoding != 1 or not ch or not sr or bits != 16:
                raise ValueError("Expected uncompressed 16-bit PCM WAV")
            fmt = sr, ch, bits // 8
        elif name == b"data":
            if fmt is None:
                raise EOFError("WAV data before format")
            return raw[pos:pos + size], *fmt
        pos += size + (size & 1)  # RIFF pads odd-sized chunks to a word boundary.
    raise EOFError("missing WAV data")


def _extract_pcm(chunks: list[bytes]) -> tuple[bytes, int, int, int]:
    raw = b"".join(chunks)
    if not raw:
        raise EOFError("empty audio stream")
    # For unbounded streams only split at event boundaries, never scan PCM samples for RIFF.
    boundaries = []
    offset = 0
    for chunk in chunks:
        if offset and chunk[:4] == b"RIFF" and chunk[8:12] == b"WAVE":
            boundaries.append(offset)
        offset += len(chunk)
    boundaries.append(len(raw))
    parts = []
    fmt = None
    start = 0
    while start < len(raw):
        if start + 12 > len(raw):
            raise EOFError("truncated WAV header")
        size = struct.unpack_from("<I", raw, start + 4)[0]
        end = boundaries[bisect_left(boundaries, start + 1)] if size in (0, 0xFFFFFFFF) else start + 8 + size
        pcm, sr, ch, sw = _wav_pcm(raw[start:end])
        if fmt is not None and fmt != (sr, ch, sw):
            raise ValueError("Inconsistent PCM formats within a TTS block")
        fmt = sr, ch, sw
        parts.append(pcm)
        start = end
    return b"".join(parts), *fmt


def parse_ndjson_stream(raw_text: str | Iterable[bytes]) -> dict:
    """Read Volcengine 3.0 NDJSON stream lines as they arrive, or parse a captured string."""
    audio_chunks: list[bytes] = []
    words: list[dict] = []
    lines = raw_text.lstrip("\ufeff").splitlines() if isinstance(raw_text, str) else raw_text
    for line in lines:
        if not line.strip():
            continue
        obj = json.loads(line)
        event = obj.get("event")
        if event == "ready":
            continue
        if event == "final":
            if obj.get("is_final", True):
                break
            continue
        if event == "error":
            error = obj.get("error") or {}
            raise RuntimeError(f"Volcengine TTS error code {error.get('code')}")
        if event == "audio":
            audio_chunks.append(base64.b64decode(obj["audio"]))
            continue
        if event != "alignment":
            continue
        items = obj.get("words")
        if isinstance(items, list):
            for w in items:
                txt = w.get("word") or w.get("text") or w.get("w") or ""
                s = w.get("startTime", w.get("start_time", w.get("s")))
                e = w.get("endTime", w.get("end_time", w.get("e")))
                if txt and s is not None and e is not None:
                    words.append({"w": str(txt), "s": float(s), "e": float(e)})
    else:
        raise EOFError("TTS stream ended before final event")
    pcm, sr, ch, sw = _extract_pcm(audio_chunks)
    dur = len(pcm) / max(1, sr * ch * sw)
    for w in words:
        w["s"] = round(max(0.0, min(dur, w["s"])), 4)
        w["e"] = round(max(w["s"], min(dur, w["e"])), 4)
    return {"pcm": pcm, "sr": sr, "ch": ch, "sw": sw, "duration": dur, "words": words}


def _call_block(blk: dict, defaults: dict, creds: dict) -> dict:
    headers = {"Content-Type": "application/json", "X-Api-Request-Id": str(uuid4())}
    if creds["mode"] == "legacy":
        headers["X-Api-App-Id"], headers["X-Api-Access-Key"] = creds["app"], creds["key"]
    else:
        headers["X-Api-Key"] = creds["key"]

    settings = {
        "speed": float(defaults["speed"]),
        "volume": round(max(0.1, float(defaults["volume"])), 3),
    }
    direction = defaults.get("direction")
    if direction:
        if not isinstance(direction, str):
            raise ValueError("Expected a text direction for Volcengine TTS")
        settings["instructions"] = [direction]
    body = {
        "text": blk["text"], "model_id": "doubao-seed-tts-3.0",
        "output_format": {"format": "wav", "sample_rate": int(defaults["sampleRate"])},
        "voice_settings": settings, "enable_subtitle": True,
    }
    # With inline tags enabled the service discards unknown [...] text. For a
    # mixed block use equal-byte parentheses around literal terms only.
    text = blk["text"]
    if _BRACKET_TEXT.search(_mask_voice_tags(text)):
        if _VOICE_TAG.search(text):
            body["text"] = _BRACKET_TEXT.sub(lambda m: m[0] if _VOICE_TAG.fullmatch(m[0]) else f"({m[1]})", text)
        else:
            body["enable_inline_tag"] = False
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(ENDPOINT.format(speaker=creds["speaker"]), data=payload, headers=headers, method="POST")
    with urlopen(req, timeout=90.0) as resp:
        return parse_ndjson_stream(resp)


def _tighten_pcm(pcm: bytes, sr: int, ch: int, sw: int, words: list[dict], boundary_sec: list[float]) -> tuple[bytes, list[dict], float]:
    if sw != 2:
        raise ValueError("Expected 16-bit PCM samples")
    frame_bytes = ch * sw
    total = len(pcm) // frame_bytes
    if total == 0:
        return pcm, words, 0.0
    arr = np.frombuffer(pcm[: total * frame_bytes], dtype="<i2").reshape(total, ch)
    norm = arr.astype(np.float32) / 32768.0
    win = max(1, int(round(0.01 * sr)))
    thresh = 10.0 ** (-42.0 / 20.0)
    silent = [bool(np.all(np.sqrt(np.mean(norm[i : i + win] ** 2, axis=0)) < thresh)) for i in range(0, total, win)]

    runs, i = [], 0
    while i < len(silent):
        if not silent[i]:
            i += 1
            continue
        s = i
        while i < len(silent) and silent[i]:
            i += 1
        runs.append((s * win, min(total, i * win)))

    b_samp = [int(round(b * sr)) for b in boundary_sec]
    cuts = []
    for r0, r1 in runs:
        dur = (r1 - r0) / sr
        if r0 == 0 and dur > 0.06:
            cuts.append((0, max(0, r1 - int(0.03 * sr))))
        elif r1 >= total and dur > 0.06:
            cuts.append((min(total, r0 + int(0.03 * sr)), total))
        elif dur > 0.48 and any(r0 - int(0.15 * sr) <= b <= r1 + int(0.15 * sr) for b in b_samp):
            k = int(round(0.36 * sr))
            c0, c1 = r0 + k // 2, r1 - (k - k // 2)
            if c1 > c0:
                cuts.append((c0, c1))

    keeps, pos = [], 0
    for c0, c1 in sorted(cuts):
        if c0 > pos:
            keeps.append((pos, c0))
        pos = max(pos, c1)
    if pos < total:
        keeps.append((pos, total))
    keeps = keeps or [(0, total)]

    fade = max(1, int(round(0.01 * sr)))
    overlaps = [0 if idx == 0 else min(fade, (s1 - s0) // 2, (keeps[idx - 1][1] - keeps[idx - 1][0]) // 2) for idx, (s0, s1) in enumerate(keeps)]
    out_arr = np.empty((sum((s1 - s0) - ov for (s0, s1), ov in zip(keeps, overlaps)), ch), dtype="<i2")
    cur = 0
    for idx, ((s0, s1), ov) in enumerate(zip(keeps, overlaps)):
        if ov > 0:
            p1 = keeps[idx - 1][1]
            w_in = (0.5 - 0.5 * np.cos(math.pi * (np.arange(ov) + 1.0) / (ov + 1.0)))[:, None]
            out_arr[cur - ov : cur] = np.clip(np.round((norm[p1 - ov : p1] * (1.0 - w_in) + norm[s0 : s0 + ov] * w_in) * 32767.0), -32768, 32767).astype("<i2")
        out_arr[cur : cur + (s1 - s0) - ov] = arr[s0 + ov : s1]
        cur += (s1 - s0) - ov

    def map_s(idx_s: int) -> int:
        c = 0
        for idx, ((s0, s1), ov) in enumerate(zip(keeps, overlaps)):
            start_out = c - ov
            if idx_s <= s0:
                return max(0, start_out)
            if idx_s <= s1:
                return max(0, start_out + (idx_s - s0))
            c += (s1 - s0) - ov
        return c

    out_dur = len(out_arr) / sr
    proj = []
    for w in words:
        s_out = map_s(int(round(w["s"] * sr))) / sr
        e_out = max(s_out + 0.01, min(out_dur, map_s(int(round(w["e"] * sr))) / sr))
        proj.append({**w, "s": round(min(s_out, e_out), 4), "e": round(e_out, 4)})
    return out_arr.tobytes(), proj, out_dur


def _visual_len(txt: str) -> float:
    return sum(0.55 if ord(ch) < 128 else 1.0 for ch in txt)


_OPEN_PUNCT = set("“‘（《【([")
_CLOSE_ATTACH = set("%°℃×”’）》】)].,:;!?，。！？；、：—")
_HARD_END_RE = re.compile(r"[。！？!?；;][”’）》】)\]]*$")
_SOFT_END_RE = re.compile(r"[，,、：:—][”’）》】)\]]*$")
_UNIT_SINGLE = "万亿千百兆分厘毫微纳个天岁倍成年月号点项条种次步款家人元帧层"
_MEASUREMENT = re.compile(
    r"\d[ \t]*(?:[万亿千百太吉兆分厘毫微纳皮飞]?(?:赫兹|帕斯卡|牛顿|欧姆|[米秒克升瓦伏安赫帕牛欧])|"
    rf"[万亿千百][行人元项]|分钟|小时|[{_UNIT_SINGLE}]|"
    r"(?:da|[TGMkhdcmµμunpf])?(?:Hz|Pa|[msgLAVWNFJΩ])(?![A-Za-z]))"
)
_PRE_BREAK_CHARS = set("在把被让给对从向以和与及或但而却就也都还再又才会能要是有用靠按往将使令比像")
_NO_TRAIL_CHARS = set("的地得在把被让给对从向和与及或很最更太不没非正再已将每各一两三四五六七八九十这那")
_ASCII_TOKEN_CHAR = re.compile(r"^[A-Za-z0-9µμΩ._%+:/-]$")


def _group_atomic_words(words: list[dict]) -> list[list[dict]]:
    """Keep contiguous Latin/numeric/model/unit tokens and attached quotes/punctuation indivisible."""
    if not words:
        return []
    groups: list[list[dict]] = []
    pending_open: list[dict] = []
    # The aligner may return "5 kHz" as one token, two tokens or five.
    text = "".join(w["w"] for w in words)
    unit_boundaries = {i for m in _MEASUREMENT.finditer(text) for i in range(m.start() + 1, m.end())}
    end = 0
    for w in words:
        cur = w["w"]
        start, end = end, end + len(cur)
        cur_head = cur.lstrip()
        if not cur_head:
            if groups:
                groups[-1].append(w)
            else:
                pending_open.append(w)
            continue
        if len(cur_head) == 1 and cur_head in _OPEN_PUNCT:
            pending_open.append(w)
            continue
        if pending_open:
            groups.append([*pending_open, w])
            pending_open = []
            continue
        if not groups:
            groups.append([w])
            continue
        prev_text = "".join(x["w"] for x in groups[-1])
        gap = w["s"] - groups[-1][-1]["e"]
        if gap > 0.45:
            groups.append([w])
            continue
        prev_tail = prev_text.rstrip()
        if cur_head[0] in _CLOSE_ATTACH or (start in unit_boundaries and gap < 0.40):
            groups[-1].append(w)
            continue
        if prev_tail and _ASCII_TOKEN_CHAR.match(prev_tail[-1]) and _ASCII_TOKEN_CHAR.match(cur_head[0]):
            has_space = (prev_text != prev_tail) or (cur != cur_head)
            if not has_space or (cur_head[0].isdigit() and len(prev_tail) <= 8):
                groups[-1].append(w)
                continue
        groups.append([w])
    if pending_open:
        if groups:
            groups[-1].extend(pending_open)
        else:
            groups.append(pending_open)
    return groups


def _split_long_clause(groups: list[list[dict]], max_chars: int) -> list[list[list[dict]]]:
    """Balanced dynamic-programming split for an overlong clause without breaking Chinese words."""
    texts = ["".join(w["w"] for w in g) for g in groups]
    lens = [_visual_len(t) for t in texts]
    total = sum(lens)
    if total <= max_chars or len(groups) <= 1:
        return [groups]

    # Prefix sums of visual lengths
    prefix = [0.0]
    for ln in lens:
        prefix.append(prefix[-1] + ln)

    n = len(groups)
    k = max(2, int(math.ceil(total / max_chars)))
    target = total / k

    def boundary_cost(idx: int) -> float:
        """Lower is better for splitting right BEFORE groups[idx]."""
        prev_t = texts[idx - 1].rstrip()
        next_t = texts[idx].lstrip()
        if not prev_t or not next_t:
            return 0.0
        cost = 0.0
        gap = groups[idx][0]["s"] - groups[idx - 1][-1]["e"]
        if gap >= 0.12:
            cost -= 6.5
        elif gap >= 0.05:
            cost -= 3.2
        if _SOFT_END_RE.search(prev_t):
            cost -= 10.0
        prev_ch = prev_t[-1]
        next_ch = next_t[0]
        if prev_ch in _NO_TRAIL_CHARS:
            cost += 4.5
        # Never sever a 2-char Chinese token right before an enumeration comma (e.g. "北|京、上海")
        if next_t.endswith("、") and len(next_t) == 2:
            cost += 14.0
        if next_ch in _PRE_BREAK_CHARS:
            cost -= 3.2
        if prev_ch in "的了着过中里上下后前时":
            cost += 1.5 if prev_ch == "的" else -1.5
        if prev_ch in _OPEN_PUNCT or next_ch in _CLOSE_ATTACH:
            cost += 12.0
        prev_ascii = prev_ch.isascii() and prev_ch.isalnum()
        next_ascii = next_ch.isascii() and next_ch.isalnum()
        if prev_ascii != next_ascii:
            cost -= 2.2
        elif prev_ascii and next_ascii:
            # Prefer breaking at an actual space between English words rather than glued tokens
            if not texts[idx].startswith(" ") and not texts[idx - 1].endswith(" "):
                cost += 12.0
            else:
                cost -= 1.8
        return cost

    # DP: dp[lines][i] = min cost to split groups[:i] into `lines` cues
    INF = 1e12
    dp = [[INF] * (n + 1) for _ in range(k + 1)]
    back = [[-1] * (n + 1) for _ in range(k + 1)]
    dp[0][0] = 0.0

    for line_no in range(1, k + 1):
        for i in range(line_no, n + 1):
            for j in range(line_no - 1, i):
                if dp[line_no - 1][j] >= INF:
                    continue
                seg_len = prefix[i] - prefix[j]
                seg_pen = ((seg_len - target) ** 2) * 0.45
                if seg_len > max_chars:
                    seg_pen += 25.0 + (seg_len - max_chars) * 12.0
                if seg_len < min(3.5, max_chars * 0.45) and (i - j) < n:
                    seg_pen += 14.0
                b_cost = boundary_cost(j) if j > 0 else 0.0
                cand = dp[line_no - 1][j] + seg_pen + b_cost
                if cand < dp[line_no][i]:
                    dp[line_no][i] = cand
                    back[line_no][i] = j

    # Fallback if k lines still overflowed a single huge token or found no path
    if dp[k][n] >= INF:
        return [groups]
    cuts: list[int] = []
    cur = n
    for line_no in range(k, 0, -1):
        prev = back[line_no][cur]
        cuts.append(prev)
        cur = prev
    cuts.reverse()
    cuts.append(n)
    return [groups[a:b] for a, b in zip(cuts[:-1], cuts[1:]) if b > a]


def _timed_words(words: list[dict], fps: int) -> list[dict]:
    return [{**w, "sf": round(w["s"] * fps), "ef": round(w["e"] * fps)} for w in words]


def build_cues_from_words(words: list[dict], fps: int = 30, max_chars: int = 20, total_dur: float | None = None) -> list[dict]:
    """Group native Volcengine words into balanced, clause-aware single-line subtitle cues."""
    atomic = _group_atomic_words(words)
    if not atomic:
        return []

    # 1) Split into hard sentences strictly on sentence punctuation or true multi-beat silence (> 0.85s).
    # Shorter mid-phrase TTS pauses (0.35-0.85s) often occur before numbers ("超过...98%") or from
    # tokenizer jitter ("在北...京") and must stay inside the sentence for clause-aware splitting.
    sentences: list[list[list[dict]]] = []
    cur_sent: list[list[dict]] = []
    for grp in atomic:
        if cur_sent and (grp[0]["s"] - cur_sent[-1][-1]["e"]) > 0.85:
            sentences.append(cur_sent)
            cur_sent = []
        cur_sent.append(grp)
        tail = "".join(w["w"] for w in grp).rstrip()
        if _HARD_END_RE.search(tail):
            sentences.append(cur_sent)
            cur_sent = []
    if cur_sent:
        sentences.append(cur_sent)

    # 2) Within each sentence, split at soft punctuation/pauses when long, merge tiny fragments, then DP-split overlong clauses
    cue_groups: list[list[list[dict]]] = []
    for sent in sentences:
        texts = ["".join(w["w"] for w in g) for g in sent]
        lengths = list(map(_visual_len, texts))
        sent_len, committed = sum(lengths), 0.0
        clauses: list[list[list[dict]]] = []
        buf: list[list[dict]] = []
        buf_len = 0.0
        for idx, grp in enumerate(sent):
            next_gap = (sent[idx + 1][0]["s"] - grp[-1]["e"]) if idx + 1 < len(sent) else 0.0
            buf.append(grp)
            buf_len += lengths[idx]
            tail = texts[idx].rstrip()
            is_colon_dash = bool(re.search(r"[：:—][”’）》】)\]]*$", tail))
            is_comma = bool(re.search(r"[，,][”’）》】)\]]*$", tail))
            remaining = sent_len - committed - buf_len
            if idx + 1 == len(sent) or buf_len < 5.0:
                continue
            # A pause alone must not strand a function word or split “北|京、”.
            next_txt = texts[idx + 1].strip()
            pause = (next_gap > 0.35 and remaining >= 4.0 and (not tail or tail[-1] not in _NO_TRAIL_CHARS)
                     and not (next_txt.endswith("、") and len(next_txt) == 2))
            if (pause or (is_colon_dash and remaining >= 4.0)
                    or (is_comma and (sent_len > max_chars or (buf_len >= 9.0 and remaining >= 5.0)))):
                clauses.append(buf)
                committed = sum(lengths[:idx + 1])
                buf, buf_len = [], 0.0
        if buf:
            clauses.append(buf)

        # Merge tiny trailing/leading fragments (< 4 visual chars) within the same sentence when safe
        merged: list[list[list[dict]]] = []
        for cl in clauses:
            cl_len = sum(_visual_len("".join(w["w"] for w in g)) for g in cl)
            if merged and cl_len < min(4.0, max_chars * 0.5):
                prev_len = sum(_visual_len("".join(w["w"] for w in g)) for g in merged[-1])
                gap = cl[0][0]["s"] - merged[-1][-1][-1]["e"]
                if gap < 0.45 and prev_len + cl_len <= max_chars:
                    merged[-1].extend(cl)
                    continue
            merged.append(cl)

        for cl in merged:
            cue_groups.extend(_split_long_clause(cl, max_chars))

    # 3) Materialize clean cues
    cues: list[dict] = []
    for cl in cue_groups:
        flat_words = [w for g in cl for w in g]
        raw_txt = "".join(w["w"] for w in flat_words).strip()
        clean_txt = re.sub(r"[，,。；;、：:—]+$", "", raw_txt).strip()
        clean_txt = re.sub(r"^[，,。；;、：:]+", "", clean_txt).strip()
        if not clean_txt:
            clean_txt = raw_txt
        s, e = flat_words[0]["s"], flat_words[-1]["e"]
        cues.append({
            "index": len(cues),
            "s": round(s, 4),
            "e": round(e, 4),
            "sf": int(round(s * fps)),
            "ef": max(int(round(s * fps)) + 1, int(round(e * fps))),
            "text": clean_txt,
            "words": _timed_words(flat_words, fps),
        })

    # 4) Bound display by the next cue. Punctuation can overlap its first word.
    for i, c in enumerate(cues):
        next_s = cues[i + 1]["s"] if (i + 1 < len(cues)) else None
        if next_s is not None and next_s <= c["s"]:
            raise ValueError(f"字幕 {i + 1} 与下一条的起点无法区分，请核对配音时间轴。")
        last_w = c["words"][-1]
        end = c["e"]
        if re.search(r"[A-Za-z0-9]", last_w["w"]) and (last_w["e"] - last_w["s"]) <= 0.055:
            next_bound = (next_s - 0.06) if next_s is not None else (
                (total_dur - 0.03) if total_dur is not None else (last_w["s"] + 0.65)
            )
            end = max(end, min(next_bound, last_w["s"] + 1.20))
        elif next_s is not None and (next_s - c["e"]) > 0.04:
            end = min(end + 0.14, next_s - 0.02)
        elif next_s is None and total_dur is not None and (total_dur - c["e"]) > 0.05:
            end = min(end + 0.18, total_dur)
        c["e"] = round(min(end, next_s) if next_s is not None else end, 4)
        c["ef"] = max(c["sf"] + 1, round(c["e"] * fps))
    return cues


def _subtitle_warnings(cues: list[dict], max_chars: int = 20) -> list[str]:
    warnings: list[str] = []
    for c in cues:
        vlen = _visual_len(c["text"])
        if vlen < 2.0:
            warnings.append(f"cue[{c['index']}] very short ({c['text']!r})")
        elif vlen > max_chars + 2.5:
            warnings.append(f"cue[{c['index']}] overlong ({vlen:.1f} chars: {c['text']!r})")
    return warnings


def _subtitle_text(source: Path | str | list[dict]) -> str:
    if not isinstance(source, (str, Path)):
        return "".join(c["text"] if isinstance(c, dict) else c for c in source)
    path = Path(source)
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".ass":
        lines = [s.split(",", 9)[-1] for s in raw.splitlines() if s.startswith("Dialogue:")]
        return re.sub(r"\{[^}]*\}|\\[Nnh]", "", "".join(lines))
    # Exclude cue numbers and times while retaining numeric, multiline captions.
    body = "".join(b.partition("-->")[2].partition("\n")[2] for b in re.split(r"\n[ \t]*\n", raw))
    return re.sub(r"<[^>\n]+>", "", body)


def diff_script_vs_subtitles(script_text: str, srt_path_or_cues: Path | str | list[dict]) -> list[str]:
    """Report missing passages with 1-based source positions. Never infer timings."""
    # Most callers already read Markdown through read_script. For raw Markdown
    # retain link labels, never URLs, and preserve the original character indices.
    reference = _MARKDOWN_LINK.sub(lambda m: (" " + m[1]).ljust(len(m[0])), _mask_voice_tags(script_text))
    src, pos = _normalized(reference)
    dst, _ = _normalized(_subtitle_text(srt_path_or_cues))
    if src == dst:
        return []
    # A missing [ROS2] matters even when it is shorter than the passage threshold.
    terms = [(bisect_left(pos, m.start()), bisect_left(pos, m.end())) for m in _BRACKET_TEXT.finditer(reference)]
    breaks = {0, len(src)}
    for m in re.finditer(r"[。！？!?；;\n]|\.(?!\d)", reference):
        breaks.add(bisect_left(pos, m.start()))
    warnings = []
    for tag, a, b, _, _ in SequenceMatcher(None, src, dst, autojunk=False).get_opcodes():
        if tag not in ("delete", "replace"):
            continue
        if b - a >= 10 or (tag == "delete" and a in breaks and b in breaks) or any(a <= i < j <= b for i, j in terms):
            start, end = pos[a], pos[b - 1] + 1
            excerpt = script_text[start:min(end, start + 48)]
            warnings.append(f"字幕疑似漏段，原稿第 {start + 1}–{end} 字（{b - a} 个有效字符）「{excerpt}」")
    return warnings


def _fmt_srt(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def synthesize(out_dir: Path | str, *, script_path: Path | None = None, text: str | None = None,
               voice: str | None = None, fps: int = 30, workers: int | None = None,
               tighten: bool | None = None, speed: float | None = None, direction: str | None = None,
               pronunciation: Path | dict | None = None) -> dict:
    t0 = perf_counter()
    if text is None and script_path is None:
        script_path = Path("口播稿.md")
    voice = voice or infer_voice(script_path)
    script_text = text if text is not None else read_script(script_path)
    mapping = _pronunciation_map(script_path, pronunciation)
    blocks = load_script_blocks(text=script_text, mapping=mapping)
    if speed is not None and (not math.isfinite(speed) or speed <= 0):
        raise ValueError("--speed must be a positive multiplier, e.g. 1.2")
    defaults, creds = _load_creds(voice)
    options = {"direction": direction, "speed": speed, "tighten": tighten}
    defaults.update({k: v for k, v in options.items() if v is not None})
    use_tighten = bool(defaults.get("tighten", True))

    def synthesize_block(pair: tuple[int, dict]) -> dict:
        idx, block = pair
        for attempt in range(3):
            try:
                result = _call_block(block, defaults, creds)
                if not result["pcm"] or result["duration"] <= 0:
                    raise EOFError("empty audio")
                if not any(w["w"].strip() and 0 <= w["s"] < w["e"] <= result["duration"] + 0.0001
                           for w in result["words"]):
                    raise EOFError("no usable word timestamps")
                return result
            except HTTPError as exc:
                reason = f"HTTP {exc.code}"
                if exc.code not in (429, 500, 502, 503, 504):
                    break
            except (URLError, TimeoutError):
                reason = "network error"
            except EOFError as exc:
                reason = str(exc)
            if attempt < 2:
                sleep(2 ** attempt)
        raise RuntimeError(f"Volcengine TTS block {idx + 1}: {reason}")

    with ThreadPoolExecutor(max_workers=max(1, min(workers or 4, len(blocks)))) as pool:
        results = list(pool.map(synthesize_block, enumerate(blocks)))

    sr, ch, sw = results[0]["sr"], results[0]["ch"], results[0]["sw"]
    pcm_all, all_words, boundaries = [], [], []
    offset = 0.0
    for i, r in enumerate(results, 1):
        fmt = (r["sr"], r["ch"], r["sw"])
        if fmt != (sr, ch, sw):
            raise ValueError(f"TTS block {i}: PCM format {fmt} differs from block 1 {(sr, ch, sw)} (rate, channels, sample width)")
        pcm_all.append(r["pcm"])
        for w in r["words"]:
            all_words.append({"w": w["w"], "s": round(w["s"] + offset, 4), "e": round(w["e"] + offset, 4)})
        offset += r["duration"]
        boundaries.append(offset)

    pcm = b"".join(pcm_all)
    dur = offset
    if use_tighten:
        pcm, all_words, dur = _tighten_pcm(pcm, sr, ch, sw, all_words, boundaries[:-1])

    # Keep native word timings intact in the top-level words array. The cue
    # view maps the same time spans back to the author's original spelling.
    caption_words = []
    offset_words = 0
    for block, result in zip(blocks, results):
        stop = offset_words + len(result["words"])
        caption_words.extend(_caption_words(all_words[offset_words:stop], block["text"], block["edits"]))
        offset_words = stop
    cues = build_cues_from_words(caption_words, fps=fps, total_dur=dur)
    total_frames = max(1, int(math.ceil(dur * fps)))
    subtitle_warnings = _subtitle_warnings(cues) + diff_script_vs_subtitles(script_text, cues)
    script_hash = script_sha256(script_text)

    ts_payload = {
        "voice": voice,
        "fps": fps,
        "durationSec": round(dur, 4),
        "totalFrames": total_frames,
        "tightened": use_tighten,
        "cues": cues,
        "words": _timed_words(all_words, fps),
        "scriptSha256": script_hash,
        "subtitleWarnings": subtitle_warnings,
    }

    # Readable frame-accurate timeline for quick scene & beat alignment
    align_lines = [f"# VO Timeline | voice={voice} | duration={dur:.2f}s | {total_frames}f @ {fps}fps\n"]
    for c in cues:
        w_str = " ".join(f"{w['w']}@{w['sf']}" for w in c["words"])
        align_lines.append(f"[{c['index']:02d}] f{c['sf']}-f{c['ef']} ({c['s']:.2f}s-{c['e']:.2f}s) | {c['text']}\n     {w_str}\n")
    align_text = "".join(align_lines)
    srt_text = "\n".join(f"{i + 1}\n{_fmt_srt(c['s'])} --> {_fmt_srt(c['e'])}\n{c['text']}\n"
                         for i, c in enumerate(cues))

    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    wav_path = out / "vo.wav"
    align_path = out / "vo-align.txt"
    srt_path = out / "subtitles.srt"
    ts_path = out / "timestamps.json"
    prefix = f".zk-tts-{uuid4().hex}-"
    targets = (wav_path, align_path, srt_path, ts_path)
    staged = [out / (prefix + path.name) for path in targets]
    staged_wav, staged_align, staged_srt, staged_ts = staged
    try:
        with io.BytesIO() as wav_buffer:
            with wave.open(wav_buffer, "wb") as wf:
                wf.setnchannels(ch)
                wf.setsampwidth(sw)
                wf.setframerate(sr)
                wf.writeframes(pcm)
            staged_wav.write_bytes(wav_buffer.getvalue())
        staged_align.write_text(align_text, encoding="utf-8")
        staged_srt.write_text(srt_text, encoding="utf-8")
        audio_hash = hashlib.sha256(staged_wav.read_bytes()).hexdigest()
        ts_payload["audioSha256"] = audio_hash
        staged_ts.write_text(json.dumps(ts_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        # Publish the marker last and preserve the previous batch if any file is locked.
        publish_files(list(zip(staged, targets, strict=True)))
    finally:
        for path in staged:
            path.unlink(missing_ok=True)

    return {
        "vo": str(wav_path),
        "timestamps": str(ts_path),
        "alignTxt": str(align_path),
        "srt": str(srt_path),
        "durationSec": round(dur, 3),
        "totalFrames": total_frames,
        "sampleRate": sr,
        "calls": len(blocks),
        "inputUtf8Bytes": sum(len(block["text"].encode("utf-8")) for block in blocks),
        "pronunciationApplied": sum(len(block["edits"]) for block in blocks),
        "wordCount": len(all_words),
        "cueCount": len(cues),
        "subtitleWarnings": subtitle_warnings,
        "scriptSha256": script_hash,
        "audioSha256": audio_hash,
        "elapsedSec": round(perf_counter() - t0, 3),
    }
