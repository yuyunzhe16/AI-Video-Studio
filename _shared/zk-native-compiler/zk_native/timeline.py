"""Resolve every plan-relative path and place clips on a single integer clock."""
from __future__ import annotations

import json
import math
from pathlib import Path

from .probe import number_or_none, probe, stream_info

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_TRANSITIONS = {"fade", "wipeleft", "wiperight", "slideleft", "dissolve"}


def number(value, field: str) -> float:
    if (result := number_or_none(value)) is None:
        raise ValueError(f"Invalid {field}")
    return result


def frame_at(seconds: float, fps: float) -> int:
    return math.floor(seconds * fps + 0.5 + 1e-9)


def _positive(value, key):
    if type(value) is not int or value < 1:
        raise ValueError(f"Expected positive integer {key}")
    return value


def _render_options(spec: dict, prefix: str = "") -> None:
    if prefix and "allowMissing" in spec and type(spec["allowMissing"]) is not bool:
        raise ValueError(f"{prefix}allowMissing must be a boolean")
    if "captureFormat" in spec and spec["captureFormat"] not in ("jpeg", "png"):
        raise ValueError(f'{prefix}captureFormat must be "jpeg" or "png"')
    for key in ("workers", "crf", "width", "height", "fps"):
        if key in spec:
            _positive(spec[key], prefix + key)


def resolve_plan_timeline(plan_path: Path | str = "plan.json") -> dict:
    path = Path(plan_path).resolve(strict=True)
    return resolve_timeline_data(path, json.loads(path.read_text(encoding="utf-8-sig")))


def resolve_timeline_data(path: Path, raw_plan: dict) -> dict:
    """Resolve a single plan snapshot, retaining the original fields for diagnostics."""
    if not isinstance(raw_plan, dict):
        raise ValueError("plan.json root must be an object")
    plan = raw_plan.copy()
    root = path.parent
    raw_clips = plan.get("clips", [])
    if not isinstance(raw_clips, list):
        raise ValueError("clips must be an array")
    qa = plan.get("qa", {})
    if not isinstance(qa, dict):
        raise ValueError("qa must be an object")
    _render_options(plan)

    def absolute(p, field, *, optional=False):
        if optional and p is None:
            return None
        if not isinstance(p, (str, Path)) or not str(p).strip():
            raise ValueError(f"{field} must be a nonempty path")
        return str((root / p).resolve())

    fps = plan.get("fps", 30)
    work = Path(absolute(plan.get("workDir", "work"), "workDir"))
    clips, used, end = [], set(), 0
    for i, raw in enumerate(raw_clips):
        if not isinstance(raw, (str, dict)):
            raise ValueError(f"clips[{i}] must be a path or an object")
        spec = {"path": raw} if isinstance(raw, str) else raw.copy()
        if ("html" in spec) == ("path" in spec):
            raise ValueError(f"clips[{i}] must specify exactly one of 'html' or 'path' (二选一)")
        _render_options(spec, f"clips[{i}].")
        if spec.get("speed", 1) != 1:
            raise ValueError(f"clips[{i}].speed is unsupported. Use /video-frame in the scene for variable speed.")
        html = absolute(spec["html"], f"clips[{i}].html") if "html" in spec else None
        if html:
            if spec.get("fps", fps) != fps:
                raise ValueError(f"clips[{i}].fps 必须与全片 fps={fps} 一致，去掉分幕 fps 即可。")
            dest = absolute(spec.get("out"), f"clips[{i}].out", optional=True)
            if dest is None:
                dest = str(work / f"{Path(html).stem}.mp4")
                if Path(dest) in used:
                    dest = str(work / f"{Path(html).stem}_{i:02d}.mp4")
            used.add(Path(dest))
        else:
            dest = absolute(spec["path"], f"clips[{i}].path")
        frames = spec.get("frames")
        if frames is None and not html:
            duration = spec.get("duration")
            if duration is None:
                duration = (3 if Path(dest).suffix.lower() in IMAGE_EXTS else
                            stream_info(probe(Path(dest)))["videoDurationSec"] - number(spec.get("start", 0), "start"))
            frames = frame_at(number(duration, "duration"), fps)
        frames = _positive(frames, f"clips[{i}].frames")
        tr = spec.get("transition")
        if tr is not None:
            if (not clips or not isinstance(tr, dict) or not isinstance(tr.get("type"), str)
                    or tr["type"] not in _TRANSITIONS):
                raise ValueError(f"Invalid clips[{i}].transition")
            overlap = (_positive(tr["frames"], "transition.frames") if "frames" in tr else
                       frame_at(number(tr.get("duration", 0.25), "transition.duration"), fps))
            if not 0 < overlap <= min(frames, clips[-1]["frames"]):
                raise ValueError(f"Invalid transition duration for clip[{i}]")
            tr = {**tr, "frames": overlap, "duration": overlap / fps}
            end -= overlap
        start, end = end, end + frames
        clips.append(dict(index=i, clipSpec=spec, isHtml=bool(html), htmlPath=html, path=dest,
                          stem=Path(html or dest).stem, frames=frames, startFrame=start, endFrame=end,
                          startSec=start / fps, endSec=end / fps, durationSec=frames / fps, transition=tr))
    raw_covers = plan.get("cover", [])
    if not isinstance(raw_covers, (list, dict)):
        raise ValueError("cover must be an object or an array")
    covers = []
    single = isinstance(raw_covers, dict)
    for i, spec in enumerate([raw_covers] if single else raw_covers):
        field = "cover" if single else f"cover[{i}]"
        if not isinstance(spec, dict):
            raise ValueError(f"{field} must be an object")
        _render_options(spec, field + ".")
        default_out = "交付/封面.png" if not i else f"交付/封面_{i+1}.png"
        covers.append({"width": 1080, "height": 1440, "frame": 0, **spec,
                       "html": absolute(spec.get("html"), field + ".html"),
                       "out": absolute(spec.get("out", default_out), field + ".out")})
    if not clips and not covers:
        raise ValueError("plan.json must define clips or a cover")
    voice = absolute(plan.get("vo", "audio/vo.wav"), "vo", optional=True)
    captions = root / "audio/subtitles.srt"
    plan["vo"] = voice if "vo" in plan or Path(voice).is_file() else None
    plan["subtitles"] = absolute(plan.get("subtitles", captions if captions.is_file() else None),
                                 "subtitles", optional=True)
    for key in ("overlays", "sfx"):
        items = plan.get(key, [])
        if not isinstance(items, list) or any(not isinstance(s, dict) or not s.get("path") for s in items):
            raise ValueError(f"Expected an array of {key} with paths")
        plan[key] = [{**s, "path": absolute(s["path"], f"{key}[{i}].path")} for i, s in enumerate(items)]
    return dict(plan, root=str(root), workDir=str(work), out=absolute(plan.get("out", "交付/v1.mp4"), "out"),
                explicitVo="vo" in raw_plan, explicitSubtitles="subtitles" in raw_plan, rawPlan=raw_plan,
                width=plan.get("width", 1920), height=plan.get("height", 1080),
                timestampsPath=Path(voice).with_name("timestamps.json") if voice else None,
                contactSheet=absolute(plan.get("contactSheet"), "contactSheet", optional=True),
                qaOut=absolute(qa.get("out") or work / "qa.json", "qa.out"), covers=covers, fps=fps, clips=clips,
                totalDurationSec=end / fps, totalFrames=end, plannedCutFrames={c["startFrame"] for c in clips[1:]})


def select_clip(timeline: dict, selector=None, *, html_only=False) -> dict:
    clips = [c for c in timeline["clips"] if not html_only or c["isHtml"]]
    if selector is None and clips:
        return clips[0]
    matches = [c for c in clips if str(selector) in (c["stem"], Path(c["path"]).name)]
    if not matches:
        matches = [c for c in clips if str(c["index"]) == str(selector)]
    if len(matches) != 1:
        raise ValueError(f"Unknown or ambiguous clip {selector!r}. Use a zero-based clip index.")
    return matches[0]
