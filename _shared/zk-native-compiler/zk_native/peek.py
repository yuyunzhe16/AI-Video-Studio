"""Render only uncached scene ranges, then use the master compositor."""
from __future__ import annotations

import math
from pathlib import Path
from time import perf_counter

from . import build, mix
from .fonts import find_ffmpeg
from .preflight import cache_stamp, protected_plan_paths
from .probe import probe, stream_info
from .timeline import frame_at, number, resolve_plan_timeline, select_clip
from .web_motion import render_web_scene

_PREVIEW_CRF = 26


def _window(plan, fps, total, range_sec, frames, clip, pad):
    if not any(v is not None for v in (range_sec, frames, clip)) and not plan and not pad:
        return 0.0, total
    if sum(v is not None for v in (range_sec, frames, clip)) != 1:
        raise ValueError("Choose exactly one of --range, --frames or clip")
    if pad < 0 or not math.isfinite(pad) or (pad and clip is None):
        raise ValueError("--pad requires a clip and a nonnegative duration")
    if clip is not None:
        if not plan:
            raise ValueError("A clip requires a plan")
        entry = select_clip(plan, clip)
        start, end = entry["startSec"] - pad, entry["endSec"] + pad
    else:
        try:
            if frames is not None:
                if not fps:
                    raise ValueError("Unknown fps")
                start, end = (int(v) / fps for v in frames.split(":"))
            else:
                start, end = (number(v, "time") for v in range_sec.split(":"))
        except (ValueError, OverflowError):
            raise ValueError("Expected START:END in seconds or integer frames") from None
    start, end = max(0.0, start), min(total, end)
    if plan:
        start, end = frame_at(start, fps) / fps, frame_at(end, fps) / fps
    if start >= end:
        raise ValueError("Empty interval after clamping to the timeline")
    return start, end


def _prepare(plan, first, stop, tmp, workers):
    used, rendered, renderers = [], [], []
    for c in plan["clips"]:
        left, right = max(first, c["startFrame"]), min(stop, c["endFrame"])
        if left >= right:
            continue
        used.append(c["stem"])
        if not c["isHtml"]:
            continue
        html, src = Path(c["htmlPath"]), Path(c["path"])
        opts, digest = build._scene_options(plan, c["clipSpec"], Path(plan["root"]), html, workers)
        stamp = cache_stamp(plan, src)
        renderer = build._cached_renderer(stamp, src, digest)
        if renderer is None:
            start, end = left - c["startFrame"], right - c["startFrame"]
            src = tmp / f"scene_{c['index']}.mp4"
            stats = render_web_scene(html, src, **opts, start_frame=start, end_frame=end)
            renderer = stats["renderer"]
            c.update(path=str(src), renderStartFrame=start)
            rendered.append(dict(index=c["index"], stem=c["stem"], startFrame=start, endFrame=end))
        if renderer not in renderers:
            renderers.append(renderer)
    return {"clipsUsed": used, "renderedRanges": rendered, "renderers": renderers}


def peek(out="work/peek.mp4", *, plan_path=None, video=None, range_sec=None, frames=None, clip=None,
         pad=0.0, width=960, preset="fast", workers=None, no_subtitles=False) -> dict:
    t0 = perf_counter()
    if plan_path is not None and video is not None:
        raise ValueError("Choose either --plan or --video")
    if width < 0 or width % 2:
        raise ValueError("Expected an even nonnegative width")
    out = Path(out).resolve()
    src = Path(video or plan_path or "plan.json").resolve(strict=True)
    plan = None if video else resolve_plan_timeline(src)
    protected = protected_plan_paths(plan, src) if plan else {src}
    if out in protected:
        raise ValueError("Peek output must not replace a source, full scene or master")
    info = plan or stream_info(probe(src))
    fps = info["fps"]
    total = info["totalDurationSec"] if plan else info["videoDurationSec"]
    start, end = _window(plan, fps, total, range_sec, frames, clip, pad)
    out.parent.mkdir(parents=True, exist_ok=True)
    details = {}
    with mix._scratch_dir(out.parent, "zk-peek-") as tmp:
        if plan:
            span = frame_at(start, fps), frame_at(end, fps)
            details = _prepare(plan, *span, tmp, workers)
            result = mix.mix_video(out, plan=plan, window=span, width=width, crf=_PREVIEW_CRF, no_subtitles=no_subtitles)
        else:
            candidate = tmp / "peek.mp4"
            scale = ["-vf", f"scale={width}:-2"] if width else []
            mix._run_ff([find_ffmpeg(), "-y", "-v", "error", "-ss", f"{start:.9f}", "-i", str(src),
                         "-map", "0:V:0", "-map", "0:a:0?", *scale, "-t", f"{end-start:.9f}",
                         "-c:v", "libx264", "-crf", str(_PREVIEW_CRF), "-preset", preset, "-pix_fmt", "yuv420p",
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(candidate)], "peek")
            result = stream_info(probe(candidate))
            if not result["width"] or not result["videoDurationSec"]:
                raise ValueError("No usable video in requested interval")
            candidate.replace(out)
    return {"ok": True, "mode": "plan" if plan else "video", "output": str(out),
            "rangeSec": [start, end], "durationSec": result["videoDurationSec"],
            "width": result["width"], "height": result["height"], **details,
            "elapsedSec": round(perf_counter() - t0, 3)}
