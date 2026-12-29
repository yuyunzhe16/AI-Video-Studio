"""Declarative episode builder: render HTML scenes + cover incrementally, mix master, optional QA."""
from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .fonts import find_chrome
from .mix import mix_video
from .preflight import cache_stamp, file_sha256, preflight_plan, script_sha256
from .publish import publish_files
from .qa import qa_video, write_report
from .web_motion import render_web_scene, valid_renderer

_RENDERERS = tuple(Path(__file__).parent / "assets" / name for name in ("scene_server.mjs", "web_render.mjs"))


def _file_fingerprint(path: Path) -> dict:
    p = path.resolve(strict=True)
    st = p.stat()
    size = st.st_size
    if size <= 2 * 1024 * 1024:
        return {"path": str(p), "size": size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    block = 64 * 1024
    with p.open("rb") as f:
        digest = hashlib.sha256(f.read(block))
        f.seek(-block, 2)
        digest.update(f.read(block))
    return {"path": str(p), "size": size, "mtimeNs": st.st_mtime_ns, "headTailSha256": digest.hexdigest()}


def _params_hash(html_path: Path, project_root: Path, params: dict) -> str:
    inputs = {"html": str(html_path), "root": str(project_root), **params,
              "browser": _file_fingerprint(Path(find_chrome())),
              "renderers": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in _RENDERERS}}
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _cached_renderer(stamp_path: Path, out_path: Path, params_hash: str) -> dict | None:
    """Reuse only verified default launches. A retry must not silently set the next build's mode."""
    try:
        if not out_path.is_file() or out_path.stat().st_size == 0 or not stamp_path.is_file():
            return None
        saved = json.loads(stamp_path.read_text(encoding="utf-8"))
        deps = saved.get("deps")
        renderer = saved.get("renderer")
        if not valid_renderer(renderer) or renderer["launch"] != "default":
            return None
        if saved.get("paramsHash") != params_hash or saved.get("output") != str(out_path) or not deps:
            return None
        if (all(_file_fingerprint(Path(dep["path"])) == dep for dep in deps)
                and saved.get("outputSha256") == file_sha256(out_path)):
            return renderer
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _stamp_data(params_hash: str, dest: Path, output: Path, html_path: Path, stats: dict) -> dict:
    paths = {p.resolve() for p in (html_path, *map(Path, stats.get("accessedFiles", [])))}
    return {"paramsHash": params_hash, "output": str(dest), "outputSha256": file_sha256(output),
            "renderer": stats["renderer"],
            "deps": [_file_fingerprint(p) for p in sorted(paths)]}


def _scene_options(plan: dict, spec: dict, root: Path, html: Path, workers=None) -> tuple[dict, str]:
    """Full-scene render options and the existing on-disk cache signature."""
    project = (root / (spec.get("root") or ".")).resolve()
    params = {
        "frames": int(spec["frames"]), "fps": plan["fps"],
        "width": int(spec.get("width", plan["width"])),
        "height": int(spec.get("height", plan["height"])),
        "crf": int(spec.get("crf", plan.get("crf", 16))),
        "preset": str(spec.get("preset", plan.get("preset", "fast"))),
        "capture_format": str(spec.get("captureFormat", "jpeg")),
        "allow_missing": spec.get("allowMissing", False),
    }
    digest = _params_hash(html, project, params)
    params["project_root"] = project
    params["workers"] = int(workers if workers is not None else spec.get("workers", plan.get("workers", 4)))
    return params, digest


def _pid_alive(pid: int) -> bool:
    if not 0 < pid <= 0xFFFFFFFF:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # os.kill(pid, 0) terminates processes on Windows. Only request SYNCHRONIZE.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        process = kernel.OpenProcess(0x00100000, False, pid)
        if not process:
            return ctypes.get_last_error() != 87  # ERROR_INVALID_PARAMETER: no such PID
        try:
            return kernel.WaitForSingleObject(process, 0) != 0
        finally:
            kernel.CloseHandle(process)
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):
        return False
    except PermissionError:
        pass
    return True


def _acquire_lock(path: Path, stack: ExitStack) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(3):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            try:
                with path.open(encoding="ascii") as current:
                    identity = os.fstat(current.fileno())
                    owner = int(current.read().strip())
                    if _pid_alive(owner):
                        return False
                    if os.name != "nt":
                        # Serialize contenders reclaiming this inode, even across unlink.
                        import fcntl
                        fcntl.flock(current, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        if os.path.samestat(identity, path.stat()):
                            path.unlink()
                        continue
                # Windows denies unlink while the new owner holds its descriptor.
                if os.path.samestat(identity, path.stat()):
                    path.unlink()
            except FileNotFoundError:
                pass
            except (PermissionError, BlockingIOError, ValueError):
                # Another process may still be writing its PID.
                return False
            continue
        stack.callback(path.unlink, missing_ok=True)
        stack.callback(os.close, fd)
        os.write(fd, str(os.getpid()).encode("ascii"))
        return True
    return False


def _stage(stack: ExitStack, dest: Path, kind: str) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(f".zk-{kind}-{uuid4().hex}{dest.suffix}")
    stack.callback(temp.unlink, missing_ok=True)
    return temp


def _stage_json(stack, dest, data):
    staged = _stage(stack, dest, "json")
    write_report(staged, data)
    return staged


def _warning_summary(result):
    groups = {"preflight": result["preflightWarnings"], "render": result["warnings"],
              "mix": (result["mix"] or {}).get("warnings", []), "qa": (result["qa"] or {}).get("warnings", [])}
    result["warningCounts"] = {name: len(items) for name, items in groups.items()}
    result["allWarnings"] = [message for items in groups.values() for message in items]


def _build_state(path, plan_file, plan, result, target, candidate):
    root = plan_file.parent

    def relative(name):
        p = Path(name)
        return p.relative_to(root).as_posix() if p.is_relative_to(root) else str(p)

    try:
        old = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(old, dict):
            old = {}
    except (FileNotFoundError, ValueError):
        old = {}
    name, digest = relative(target), file_sha256(candidate)
    unchanged = old.get("candidate") == name and old.get("candidateSha256") == digest
    qa = result["qa"]
    audio = qa.get("audio") if qa else None
    warnings = result["allWarnings"]
    state = {
        "version": 1, "updatedAt": datetime.now(timezone.utc).isoformat(),
        "plan": relative(plan_file), "planSha256": plan["planSha256"],
        "candidate": name, "candidateSha256": digest,
        "renderers": result["renderers"],
        "covers": [relative(c["output"]) for c in result["covers"]],
        "frames": plan["totalFrames"], "durationSec": plan["totalDurationSec"],
        "qa": {"status": "passed" if qa else "skipped", "warnings": len(warnings), "warningDetails": warnings,
               "audio": {key: audio.get(key) for key in ("integratedLufs", "truePeakDbtp")} if audio else None,
               "report": relative(result["qaReport"]) if qa else None},
        "humanReview": old.get("humanReview", "pending") if unchanged else "pending",
        "acceptedVersion": old.get("acceptedVersion"), "archive": old.get("archive"),
    }
    script = root / "口播稿.md"
    if script.is_file():
        state["scriptSha256"] = script_sha256(script)
    if plan["vo"]:
        state["audioSha256"] = file_sha256(Path(plan["vo"]))
    return state


def build_episode(plan_path: Path | str = "plan.json", *, out_mp4=None, force=False,
                  run_qa=True, workers=None, check_only=False) -> dict:
    """Preflight has no side effects. Hold the episode lock through publication and cleanup."""
    t0 = perf_counter()
    plan_file = Path(plan_path).resolve()
    pf = preflight_plan(plan_file, out_mp4=out_mp4, check_tools=True)
    if check_only:
        return pf
    result = {"ok": False, "stage": "build", "plan": str(plan_file), "frames": pf["totalFrames"],
              "renderedClips": [], "covers": [], "renderers": [], "warnings": [], "preflightWarnings": pf["warnings"],
              "mix": None, "qa": None}

    def finish(**updates):
        if "allWarnings" not in result:
            _warning_summary(result)
        result.update(updates, elapsedSec=round(perf_counter() - t0, 3))
        return result

    if not pf["ok"]:
        if "truncatedCount" in pf:
            result["truncatedCount"] = pf["truncatedCount"]
        return finish(stage="preflight", error=pf["error"], issues=pf["issues"], warnings=pf["warnings"])

    plan = pf["resolvedPlan"]
    result["durationSec"] = plan["totalDurationSec"]
    lock = Path(plan["workDir"]) / ".zk-build.lock"
    with ExitStack() as stack:
        if not _acquire_lock(lock, stack):
            error = f"本期已有构建正在进行，锁文件为 {lock}。"
            issue = dict(code="BUILD_LOCKED", severity="error", file=str(lock), message=error,
                         fix="等待当前构建完成后重试。")
            return finish(code=issue["code"], error=error, issues=[issue])
        target = Path(out_mp4 or plan["out"]).resolve()
        report = Path(plan["qaOut"])
        state_path = plan_file.parent / "build-state.json"
        pending = []

        def render(html, dest, digest, options, *, cover_index=None):
            cover = cover_index is not None
            stamp = cache_stamp(plan, dest, cover_index)
            renderer = None if force else _cached_renderer(stamp, dest, digest)
            hit = renderer is not None
            stats = {}
            if not hit:
                output = _stage(stack, dest, "cover") if cover else dest
                if not cover:
                    stamp.unlink(missing_ok=True)
                stats = render_web_scene(html, output, **options)
                renderer = stats["renderer"]
                if cover:
                    pending.append((output, dest))
                if stats.get("missingAssets") or renderer["launch"] != "default":
                    if cover:
                        pending.append((None, stamp))
                else:
                    data = _stamp_data(digest, dest, output, html, stats)
                    temp = _stage_json(stack, stamp, data)
                    if cover:
                        pending.append((temp, stamp))
                    else:
                        temp.replace(stamp)
            warnings = list(stats.get("warnings", []))
            if renderer not in result["renderers"]:
                result["renderers"].append(renderer)
            entry = dict(output=str(dest), cached=hit, renderer=renderer,
                         elapsedSec=stats.get("elapsedSec", 0.0), warnings=warnings)
            if missing := stats.get("missingAssets"):
                entry["missingAssets"] = missing
                warnings.append(f"{html.name} 缺少素材，未写入缓存戳。{', '.join(map(str, missing))}")
            result["warnings"].extend(warnings)
            return entry

        for clip in plan["clips"]:
            if clip["isHtml"]:
                spec, html, dest = clip["clipSpec"], Path(clip["htmlPath"]), Path(clip["path"])
                options, digest = _scene_options(plan, spec, plan_file.parent, html, workers)
                entry = render(html, dest, digest, options)
                result["renderedClips"].append(dict(entry, index=clip["index"], html=spec["html"], frames=clip["frames"]))
        for i, cover in enumerate(plan["covers"]):
            html, dest = Path(cover["html"]), Path(cover["out"])
            project = (plan_file.parent / (cover.get("root") or ".")).resolve()
            options = dict(still=True, frame=cover["frame"], width=cover["width"], height=cover["height"],
                           fps=cover.get("fps", plan["fps"]), allow_missing=cover.get("allowMissing", False))
            digest = _params_hash(html, project, options)
            entry = render(html, dest, digest, dict(options, project_root=project), cover_index=i)
            result["covers"].append(dict(entry, html=str(html)))

        candidate = _stage(stack, target, "candidate")
        sheet = Path(plan["contactSheet"]) if plan["contactSheet"] else None
        temp_sheet = _stage(stack, sheet, "sheet") if sheet else None
        mix_plan = dict(plan, contactSheet=str(temp_sheet)) if sheet else plan
        mixed = result["mix"] = mix_video(candidate, plan=mix_plan)
        if run_qa:
            qa = result["qa"] = qa_video(candidate, plan=plan)
            if not qa.get("ok"):
                failed = report.with_name(f"{report.stem}.failed{report.suffix}") if report.exists() else report
                _stage_json(stack, failed, qa).replace(failed)
                return finish(error="QA failed with hard errors", qaReport=str(failed))
            qa["video"] = str(target)
            result["qaReport"] = str(report)
            pending.append((_stage_json(stack, report, qa), report))
        if temp_sheet and temp_sheet.is_file() and mixed.get("contactSheet", temp_sheet):
            pending.append((temp_sheet, sheet))
            mixed["contactSheet"] = str(sheet)
        elif sheet:
            mixed["contactSheet"] = None
        _warning_summary(result)
        state = _build_state(state_path, plan_file, plan, result, target, candidate)
        pending.append((_stage_json(stack, state_path, state), state_path))
        publish_files([(candidate, target), *pending])
        mixed["output"] = str(target)
        return finish(ok=True, stateFile=str(state_path))
