"""Shared FFprobe metadata. Keep the raw time base for frame-accurate edits."""
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess

from .fonts import find_ffprobe


def probe(path: Path) -> dict:
    proc = subprocess.run([find_ffprobe(), "-v", "error", "-show_streams", "-show_format",
                           "-show_data_hash", "sha256", "-of", "json", str(path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        raise ValueError(proc.stderr.strip() or f"Could not probe {path}")
    return json.loads(proc.stdout)


def tracks(data: dict) -> tuple[dict, dict]:
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), {})
    audio = next((s for s in streams if s["codec_type"] == "audio"), {})
    return video, audio


def video_streams(path: Path) -> tuple[dict, dict]:
    video, audio = tracks(probe(path))
    if not video:
        raise ValueError(f"No video stream in {path}")
    return video, audio


def number_or_none(value) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _fps(stream: dict) -> float:
    for key in ("avg_frame_rate", "r_frame_rate"):
        try:
            rate = float(Fraction(stream.get(key, "0")))
            if rate > 0:
                return rate
        except (ValueError, ZeroDivisionError):
            continue
    return 0.0


def stream_info(data: dict) -> dict:
    video, audio = tracks(data)
    vd = number_or_none(video.get("duration"))
    if vd is None and video:
        vd = number_or_none(data.get("format", {}).get("duration"))
    ad = number_or_none(audio.get("duration"))
    return {
        "width": video.get("width"), "height": video.get("height"), "fps": _fps(video),
        "nbFrames": int(number_or_none(video.get("nb_frames")) or 0),
        "videoDurationSec": vd or 0.0, "audioDurationSec": ad,
        "avDiffSec": round(abs(vd - ad), 6) if vd is not None and ad is not None else None,
        "videoCodec": video.get("codec_name"), "pixFmt": video.get("pix_fmt"),
        "colorSpace": video.get("color_space"), "audioCodec": audio.get("codec_name"),
        "sampleRate": int(audio["sample_rate"]) if audio.get("sample_rate") else None,
        "channels": audio.get("channels"),
    }
