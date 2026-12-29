"""Parallel headless Chrome renderer for HTML5/CSS3/3D/WebGL/Canvas scenes and still covers."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from time import perf_counter
from uuid import uuid4

from .fonts import MOTION_REFS_DIR, STUDIO_KIT_DIR, find_chrome, find_ffmpeg, find_font_dir

_RUNNER = Path(__file__).resolve().parent / "assets" / "web_render.mjs"
STILL_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def valid_renderer(value):
    return (isinstance(value, dict) and value.get("backend") == "chromium"
            and isinstance(value.get("product"), str) and bool(value["product"].strip())
            and value.get("launch") in ("default", "swiftshader"))


def _render_error(stderr: str) -> str:
    """Node prints a source excerpt and caret before the actual exception."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    for line in lines:
        if re.match(r"^\w*Error(?: \[[^\]]+\])?:\s*\S", line):
            return line
    return next((line for line in lines
                 if not line.startswith(("at ", "file://", "node:", "Node.js v", "^", "throw "))),
                "Renderer exited without a diagnostic")


def scene_config(html_path, *, frames, fps, width, height, font_dir, project_root=None):
    """Use identical scene paths and mounts in the editor and the renderer."""
    src = Path(html_path).resolve(strict=True)
    if not src.is_file():
        raise ValueError("Expected a scene HTML file")
    if min(frames, fps, width, height) < 1:
        raise ValueError("frames, fps, width and height must be positive")
    fonts = find_font_dir(font_dir)
    project = Path(project_root).resolve() if project_root else src.parent.parent
    return {
        "htmlPath": str(src), "frames": int(frames), "fps": int(fps),
        "width": int(width), "height": int(height),
        "ffmpegPath": find_ffmpeg(), "fontDir": str(fonts) if fonts else "",
        "motionRefsDir": str(MOTION_REFS_DIR), "studioKitDir": str(STUDIO_KIT_DIR),
        "projectDir": str(project) if project.is_dir() else "",
    }


def render_web_scene(
    html_path: Path | str,
    out_path: Path | str,
    *,
    frames: int = 1,
    start_frame: int = 0,
    end_frame: int | None = None,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    workers: int = 4,
    crf: int = 16,
    preset: str = "fast",
    font_dir: Path | str | None = None,
    project_root: Path | str | None = None,
    still: bool = False,
    frame: int = 0,
    allow_missing: bool = False,
    capture_format: str = "jpeg",
) -> dict:
    t0 = perf_counter()
    if capture_format not in ("png", "jpeg"):
        raise ValueError("capture_format must be png or jpeg")
    if type(allow_missing) is not bool:
        raise ValueError("allowMissing must be a boolean")
    out = Path(out_path).resolve()
    is_still = still or out.suffix.lower() in STILL_EXTENSIONS
    if is_still and (start_frame != 0 or end_frame is not None):
        raise ValueError("Use --frame for stills, not a frame range")
    frames = max(1, int(frames)) if is_still else int(frames)
    if end_frame is None:
        end_frame = frames
    if not (isinstance(start_frame, int) and isinstance(end_frame, int)
            and 0 <= start_frame < end_frame <= frames):
        raise ValueError("Expected integer frames with 0 <= start_frame < end_frame <= frames")
    node_bin = shutil.which("node")
    if not node_bin:
        raise RuntimeError("Node.js (>=22) required for scene rendering")

    staged = out.with_name(f".zk-render-{uuid4().hex}{out.suffix}")
    cfg = {
        **scene_config(html_path, frames=frames, fps=fps, width=width, height=height,
                       font_dir=font_dir, project_root=project_root),
        "outPath": str(staged),
        "still": bool(is_still),
        "stillFrame": int(frame),
        "startFrame": start_frame,
        "endFrame": end_frame,
        "captureFormat": capture_format,
        "workers": int(workers),
        "crf": int(crf),
        "preset": str(preset),
        "chromePath": find_chrome(),
        "allowMissing": allow_missing,
    }

    # Only the studio runner controls module loading in the rendering subprocess.
    env = os.environ.copy()
    env.pop("NODE_OPTIONS", None)
    try:
        proc = subprocess.run([node_bin, str(_RUNNER)], env=env, input=json.dumps(cfg),
                              capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            reason = _render_error((proc.stderr or "").strip() or proc.stdout or "")
            raise RuntimeError(f"Scene rendering failed ({proc.returncode}): {reason}")
        try:
            stats = json.loads(proc.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError) as exc:
            raise RuntimeError("缺少有效的 Chromium 渲染记录。") from exc
        if not isinstance(stats, dict) or not valid_renderer(stats.get("renderer")):
            raise RuntimeError("无法确认 Chromium 出图，请检查标准渲染入口。")
        if (stats.get("frames") != (1 if is_still else end_frame - start_frame)
                or not staged.is_file() or not staged.stat().st_size):
            raise RuntimeError(f"Chromium 输出为空或帧数不符：{html_path}")
        staged.replace(out)
    finally:
        staged.unlink(missing_ok=True)

    return {
        "html": cfg["htmlPath"],
        "output": str(out),
        "still": bool(is_still),
        "width": int(width),
        "height": int(height),
        "fps": int(fps),
        **stats,
        "elapsedSec": round(perf_counter() - t0, 3),
    }
