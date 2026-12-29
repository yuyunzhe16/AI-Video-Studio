"""Offline video quality checks. Content warnings do not invalidate a decode."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import tempfile
from time import perf_counter
from typing import BinaryIO

import numpy as np

from .fonts import find_ffmpeg
from .probe import probe, stream_info, number_or_none
from .timeline import resolve_plan_timeline

_LIMIT = 50
_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def _audio_stats(log: str) -> dict:
    # Use the final EBU summary, never a running 100 ms reading.
    summary = log.rsplit("Summary:", 1)[-1]

    def metric(source: str, label: str, unit: str) -> float | None:
        match = re.search(rf"\b{label}:\s*({_NUMBER})\s*{unit}\b", source)
        return number_or_none(match[1]) if match else None

    return {
        "integratedLufs": metric(summary, "I", "LUFS"),
        "loudnessRangeLu": metric(summary, "LRA", "LU"),
        "truePeakDbtp": metric(summary, "Peak", "dBFS"),
        "meanVolumeDb": metric(log, "mean_volume", "dB"),
        "maxVolumeDb": metric(log, "max_volume", "dB"),
    }


def _segments(log: str, duration: float) -> tuple[list, list]:
    black, freeze = [], []
    pattern = rf"black_start:\s*({_NUMBER})\s+black_end:\s*({_NUMBER})\s+black_duration:\s*({_NUMBER})"
    for start, end, length in re.findall(pattern, log):
        black.append({"startSec": float(start), "endSec": float(end), "durationSec": float(length)})
    for key, value in re.findall(rf"freeze_(start|duration|end):\s*({_NUMBER})", log):
        if key == "start":
            freeze.append({"startSec": float(value)})
        elif freeze:
            freeze[-1][key + "Sec"] = float(value)
    for seg in freeze:
        start = seg["startSec"]
        seg.setdefault("endSec", start + seg["durationSec"] if "durationSec" in seg else max(start, duration))
        seg.setdefault("durationSec", round(seg["endSec"] - start, 6))
    return black, freeze


def frame_error(plan: dict, decoded: int | None = None) -> str | None:
    """Validate the plan before rendering and the actual decoded frame count after it."""
    if decoded is not None and decoded != plan["totalFrames"]:
        return f"Plan totalFrames={plan['totalFrames']} after transition overlaps, decoded={decoded}"
    path = plan["timestampsPath"]
    if not path or not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if type(data.get("fps")) is int and data["fps"] != plan["fps"]:
        return f"{path}: fps={data['fps']}, plan fps={plan['fps']}"
    if "totalFrames" not in data:
        return None
    expected = data["totalFrames"]
    if type(expected) is not int or plan["totalFrames"] != expected:
        return f"{path}: totalFrames={expected}, plan after transition overlaps={plan['totalFrames']}"
    return None


def _scan_luma(frames: BinaryIO, fps: float, jump: float, white: float, report: dict,
               cuts: set[int]) -> tuple[int, int, int]:
    """Stream one grayscale frame at a time, retaining bounded event samples."""
    previous = None
    count = whites = spikes = 0
    pending = None

    def record_spike(event: dict, *, planned: bool) -> None:
        nonlocal spikes
        if not planned:
            spikes += 1
        events = report["plannedCutSpikes" if planned else "lumaSpikes"]
        if len(events) < _LIMIT:
            events.append(event)

    while raw := frames.read(160 * 90):
        if len(raw) != 160 * 90:
            report["decodeErrors"].append("Incomplete grayscale frame")
            break
        mean = float(np.frombuffer(raw, dtype=np.uint8).mean())
        delta = mean - previous if previous is not None else 0.0
        event = {"frame": count, "timeSec": round(count / fps, 6) if fps else None,
                 "luma": round(mean, 3)}
        if mean >= white:
            whites += 1
            if whites <= _LIMIT:
                report["whiteFrames"].append(event)
        is_spike = previous is not None and abs(delta) >= jump
        flash = False
        if pending is not None:
            # A large reversal on the very next frame makes both edges a flash.
            prior_delta, prior_event = pending
            flash = is_spike and prior_delta * delta < 0
            record_spike(prior_event, planned=not flash)
            pending = None
        if is_spike:
            spike_ev = {**event, "delta": round(delta, 3)}
            if not flash and (count in cuts or count - 1 in cuts or count + 1 in cuts):
                pending = (delta, spike_ev)
            else:
                record_spike(spike_ev, planned=False)
        previous = mean
        count += 1
    if pending is not None:
        record_spike(pending[1], planned=True)
    return count, whites, spikes


def write_report(output: Path, report: dict) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def qa_video(
    video: Path | str, *, out: Path | str | None = None,
    plan_path: Path | str | None = None, plan: dict | None = None,
    target_lufs: float = -14.0, lufs_tol: float = 1.5, max_tp: float = -1.0,
    black_dur: float = 0.25, freeze_dur: float = 4.0, luma_jump: float = 50.0,
    white_luma: float = 248.0,
) -> dict:
    start = perf_counter()
    path = Path(video).resolve()
    output = Path(out).resolve() if out else None
    if path == output:
        raise ValueError("Video and report need separate paths")
    warnings, errors, hard_errors = [], [], []
    try:
        streams = stream_info(probe(path))
    except ValueError as exc:
        errors.append(str(exc))
        streams = stream_info({})
    if plan is None and plan_path:
        plan = resolve_plan_timeline(plan_path)
    if plan and plan["subtitles"]:
        from .tts import read_script, diff_script_vs_subtitles
        script, subtitles = Path(plan["root"]) / "口播稿.md", Path(plan["subtitles"])
        if script.is_file() and subtitles.is_file():
            warnings.extend(diff_script_vs_subtitles(read_script(script), subtitles))
    report = {
        "ok": False, "video": str(path), "streams": streams, "audio": None,
        "blackSegments": [], "freezeSegments": [], "lumaSpikes": [], "plannedCutSpikes": [],
        "whiteFrames": [], "decodeErrors": errors, "errors": hard_errors, "warnings": warnings,
    }
    duration = streams["videoDurationSec"]
    if duration <= 0:
        warnings.append("Video duration is zero or unknown")
    if (streams["avDiffSec"] or 0) > 0.15:
        warnings.append(f"Audio/video duration difference: {streams['avDiffSec']:.3f}s")
    if not (streams["width"] and streams["height"]):
        if not errors:
            errors.append("No valid video stream")
    else:
        filters = (f"blackdetect=d={black_dur}:pix_th=0.05,freezedetect=n=0.002:d={freeze_dur},"
                   "scale=160:90:flags=area,format=gray")
        cmd = [find_ffmpeg(), "-hide_banner", "-nostats", "-loglevel", "level+info",
               "-i", str(path), "-map", "0:V:0", "-vf", filters, "-fps_mode", "passthrough",
               "-f", "rawvideo", "pipe:1"]
        if streams["audioCodec"]:
            cmd += ["-map", "0:a:0", "-af", "ebur128=peak=true,volumedetect", "-f", "null", "-"]
        cuts = plan["plannedCutFrames"] if plan else set()
        # Drain raw frames incrementally. A file for FFmpeg's verbose meter log
        # avoids blocking on a full stderr pipe while reading stdout.
        with tempfile.TemporaryFile() as meter:
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=meter) as scan:
                count, whites, spikes = _scan_luma(scan.stdout, streams["fps"], luma_jump, white_luma, report, cuts)
            meter.seek(0)
            log = meter.read().decode("utf-8", errors="replace")
        errors.extend(line for line in log.splitlines()
                      if re.search(r"\[(?:error|fatal|panic)\]|error (?:while )?decoding|corrupt decoded frame", line, re.I))
        if scan.returncode and not errors:
            errors.append(f"FFmpeg decode failed (rc={scan.returncode})")
        black, freeze = _segments(log, duration)
        report.update(blackSegments=black, freezeSegments=freeze)
        if black:
            warnings.append(f"Black segments: {len(black)}")
        if freeze:
            warnings.append(f"Frozen segments: {len(freeze)}")
        if streams["audioCodec"]:
            stats = report["audio"] = _audio_stats(log)
            loudness, peak = stats["integratedLufs"], stats["truePeakDbtp"]
            if loudness is not None and abs(loudness - target_lufs) > lufs_tol:
                warnings.append(f"Integrated loudness {loudness} LUFS outside {target_lufs} ± {lufs_tol} LUFS")
            if peak is not None and peak > max_tp:
                warnings.append(f"True peak {peak} dBTP exceeds {max_tp} dBTP")
        if not count:
            errors.append(f"Luma scan failed (rc={scan.returncode}, frames={count})")
        if whites:
            warnings.append(f"Near-white frames: {whites}")
        if spikes:
            warnings.append(f"Luma spikes: {spikes}")
        streams["nbFrames"] = streams["nbFrames"] or count
        if plan and (error := frame_error(plan, count)):
            hard_errors.append(error)
        report["ok"] = bool(count and not errors and not hard_errors)
    hard_errors.extend(errors)
    if hard_errors:
        report["error"] = hard_errors[0]
    report["elapsedSec"] = round(perf_counter() - start, 3)
    if output:
        write_report(output, report)
    return report
