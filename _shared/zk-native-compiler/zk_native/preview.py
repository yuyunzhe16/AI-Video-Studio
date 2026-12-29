"""Interactive and single-frame views of the same scene and project mounts."""
from __future__ import annotations

from contextlib import contextmanager
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import ProxyHandler, build_opener
import webbrowser

from . import web_motion
from .preflight import protected_plan_paths
from .timeline import resolve_plan_timeline, select_clip

_RUNNER = Path(__file__).resolve().parent / "assets" / "preview_server.mjs"


def _scene(html_path, plan_path, clip, *, capture=False):
    if html_path is not None:
        return Path(html_path), Path("work"), {"frames": 180, "fps": 30, "width": 1920, "height": 1080}, None
    plan = resolve_plan_timeline(plan_path or "plan.json")
    covers = plan["covers"]
    matches = [c for c in covers if clip in (Path(c["html"]).stem, Path(c["out"]).name, Path(c["out"]).stem)]
    if clip == "cover" and not matches:
        matches = covers[:1]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous cover {clip!r}. Use its output filename.")
    if matches:
        spec = matches[0]
        html, frames, audio, offset = spec["html"], 1, None, 0
    else:
        entry = select_clip(plan, clip, html_only=True)
        spec = entry["clipSpec"]
        html, frames = entry["htmlPath"], entry["frames"]
        audio, offset = plan["vo"], entry["startSec"]
    settings = {k: int(spec.get(k, plan[k])) for k in ("fps", "width", "height")}
    settings.update(frames=frames, project_root=Path(plan["root"]) / (spec.get("root") or "."))
    if capture:
        settings["allow_missing"] = spec.get("allowMissing", False)
    else:
        settings.update(audio_path=audio, audio_offset=offset)
    return Path(html), Path(plan["workDir"]), settings, plan


def still(html_path=None, *, frame, out=None, plan_path=None, clip=None, **overrides):
    if frame < 0:
        raise ValueError("--frame must be a nonnegative integer")
    html, work, settings, plan = _scene(html_path, plan_path, clip, capture=True)
    out = Path(out) if out else work / f"preview_{html.stem}_f{frame}.png"
    protected = protected_plan_paths(plan, Path(plan_path or "plan.json")) if plan else {html.resolve()}
    if out.resolve() in protected:
        raise ValueError("Preview output must not replace a plan input, scene, cover, master or report")
    if out.suffix.lower() != ".png":
        raise ValueError("--frame requires a PNG output")
    settings.update({k: v for k, v in overrides.items() if v is not None})
    return web_motion.render_web_scene(html, out, still=True, frame=frame, **settings)


@contextmanager
def preview_server(html_path: Path | str | None = None, *, plan_path=None, clip=None,
                   frames=None, fps=None, width=None, height=None, project_root=None,
                   font_dir=None, audio_path=None, audio_offset=None):
    """Keep the server alive while its parent holds the stdin pipe open."""
    html_path, _, settings, _ = _scene(html_path, plan_path, clip)
    overrides = dict(frames=frames, fps=fps, width=width, height=height,
                     project_root=project_root, audio_path=audio_path, audio_offset=audio_offset)
    settings.update({k: v for k, v in overrides.items() if v is not None})
    audio_path = settings.pop("audio_path", None)
    audio_offset = settings.pop("audio_offset", 0.0)
    if not math.isfinite(audio_offset):
        raise ValueError("--audio-offset must be finite")
    audio = Path(audio_path).resolve(strict=True) if audio_path else None
    if audio and not audio.is_file():
        raise ValueError("Expected an audio file")
    cfg = web_motion.scene_config(html_path, font_dir=font_dir, **settings)
    cfg.update(audioPath=str(audio) if audio else "", audioOffset=float(audio_offset))
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js (>=22) required for preview")
    with subprocess.Popen([node, str(_RUNNER)], text=True, encoding="utf-8",
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            proc.stdin.write(json.dumps(cfg) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("Preview server exited during startup")
            info = json.loads(line)
            if not info["ok"]:
                raise RuntimeError(info["error"])
            info.update({key: cfg[key] for key in ("frames", "fps", "width", "height", "audioOffset")})
            yield info, proc
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def preview(html_path: Path | str | None = None, *, once: bool = False, no_open: bool = False, **options) -> dict:
    with preview_server(html_path, **options) as (info, proc):
        if once:
            local = build_opener(ProxyHandler({}))
            for key in ("url", "sceneUrl"):
                with local.open(info[key], timeout=5) as response:
                    if response.status != 200:
                        raise RuntimeError(f"Preview self-check failed for {info[key]}")
                    response.read()
        else:
            print(f"Studio Preview  {info['url']}  (Ctrl+C to stop)", file=sys.stderr, flush=True)
            if not no_open:
                webbrowser.open(info["url"])
            try:
                if proc.wait():
                    raise RuntimeError("Preview server stopped unexpectedly")
            except KeyboardInterrupt:
                pass
    return info
