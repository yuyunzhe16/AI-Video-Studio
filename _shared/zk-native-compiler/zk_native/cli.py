"""Public entry points for narration, preview, episode builds and frame edits."""
from __future__ import annotations

import argparse
from functools import partial
import json
import math
from pathlib import Path
import sys


_REMOVED_COMMANDS = {
    "mix": "使用 zk-native build 合成整期视频。",
    "peek": "使用 zk-native preview --range START:END 抽看区间。",
    "web-render": "使用 zk-native preview 检视场景，或用 zk-native build 构建整期。",
    "qa": "使用 zk-native build 执行成片 QA，或用 build --check 仅预检计划。",
}
_REMOVED_FLAGS = {
    "build": {"--qa": "build 默认执行成片 QA，去掉 --qa 即可。",
              "--only": "去掉 --only，build 会复用未变化的场景缓存。"},
    "preview": {"--clip": "将场景名作为位置参数传给 zk-native preview。",
                "--port": "去掉 --port，预览服务会自动选择端口。",
                "--crf": "去掉 --crf，区间预览自动设置编码质量。"},
    "tts": {"--text": "将正文保存为稿件并使用 --script 指定路径。",
            "--auth": "去掉 --auth，使用工作室配音凭据配置。",
            "--project": "使用 --script 指定稿件路径，按需指定 --out-dir。",
            "--single-call": "去掉 --single-call，配音工具会自动处理分段。",
            "--keep-markdown": "去掉 --keep-markdown，配音工具会自动处理 Markdown。",
            "--voice-env": "去掉 --voice-env，使用工作室配音凭据配置。"},
    "splice": {"--audio": "去掉 --audio，splice 使用原片音轨。"},
}


def _cli_error(code, message, fix, **details):
    error = {"ok": False, "stage": "cli", "code": code, "error": message, "fix": fix, **details}
    print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
    sys.exit(2)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        _cli_error("CLI_ARGUMENT_ERROR", message, f"运行 {self.prog} --help 查看可用参数。")


def _reject_removed(argv):
    if not argv:
        return
    command = argv[0]
    if command in _REMOVED_COMMANDS:
        _cli_error("CLI_REMOVED_COMMAND", f"子命令 {command} 已移除。", _REMOVED_COMMANDS[command], field=command)
    flags = _REMOVED_FLAGS.get(command, {})
    for token in argv[1:]:
        if token == "--":
            break
        flag = token.partition("=")[0]
        if flag in flags:
            _cli_error("CLI_REMOVED_FLAG", f"{command} 参数 {flag} 已移除。", flags[flag], field=flag)


def _build_summary(result):
    ok = result["ok"]
    mix, qa = result.get("mix") or {}, result.get("qa")
    report = result.get("qaReport")
    warnings = result.get("allWarnings", result.get("warnings", []))
    fields = ("index", "html", "output", "frames", "cached", "elapsedSec", "warnings", "missingAssets")
    summary = {
        "ok": ok, "stage": result.get("stage", "build"), "plan": result.get("plan"),
        "output": mix.get("output") if ok else None, "frames": result.get("frames", result.get("totalFrames")),
        "durationSec": result.get("durationSec", mix.get("durationSec")),
        "contactSheet": mix.get("contactSheet") if ok else None,
        "renderers": result.get("renderers", []),
        "warningCounts": result.get("warningCounts"), "warnings": warnings,
        "qa": None if qa is None else {
            "ok": qa["ok"], "report": report, "audio": qa.get("audio"),
            "warnings": qa.get("warnings", []), "errors": qa.get("errors", []),
            "decodeErrors": qa.get("decodeErrors", []),
        },
        "stateFile": result.get("stateFile"), "elapsedSec": result.get("elapsedSec"),
    }
    for key in ("renderedClips", "covers"):
        summary[key] = [{k: item[k] for k in fields if k in item} for item in result.get(key, [])]
    if not ok:
        for key in ("code", "error", "issues", "truncatedCount", "qaReport"):
            if key in result:
                summary[key] = result[key]
    return summary


def _json_ready(value):
    # A verbose preflight may include non-finite invalid input, paths and planned cut frames.
    if isinstance(value, dict):
        return {k: _json_ready(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_ready(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, set):
        return sorted(value)
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def _preview(a):
    from .preview import preview, still

    clip = a.clip
    if clip and (a.html or a.video):
        raise ValueError("A plan clip cannot be combined with --html or --video")
    if a.video and (a.workers is not None or a.no_subtitles):
        raise ValueError("--video cannot use --workers or --no-subtitles")
    if a.frames is not None and a.frames.count(":") != 1:
        raise ValueError("--frames expects START:END. Use --total-frames N for interactive preview.")
    interval = any(x is not None for x in (a.video, a.range, a.frames, a.pad))
    if interval or a.frame is not None:
        if a.once or any(x is not None for x in (a.audio, a.audio_offset, a.total_frames)):
            raise ValueError("--once, --audio, --audio-offset and --total-frames require interactive preview")
    if interval:
        if any(x is not None for x in (a.html, a.frame, a.fps, a.height)):
            raise ValueError("Interval preview cannot use --html, --frame, --fps or --height")
        if (a.pad is not None) != bool(clip):
            raise ValueError("Use clip with --pad, or choose a global --range / --frames interval")
        from .peek import peek
        out = a.out if a.out is not None else a.plan.parent / "work/peek.mp4"
        return peek(out, plan_path=None if a.video else a.plan, video=a.video,
                    range_sec=a.range, frames=a.frames, clip=clip, pad=a.pad or 0.0,
                    width=960 if a.width is None else a.width, workers=a.workers, no_subtitles=a.no_subtitles)
    if a.workers is not None or a.no_subtitles:
        raise ValueError("--workers and --no-subtitles require a plan interval")
    scene = dict(plan_path=None if a.html else a.plan, clip=clip, fps=a.fps, width=a.width, height=a.height)
    if a.frame is not None:
        return still(a.html, frame=a.frame, out=a.out, **scene)
    if a.out:
        raise ValueError("--out requires --frame or an interval")
    return preview(a.html, **scene, frames=a.total_frames, once=a.once,
                   audio_path=a.audio, audio_offset=a.audio_offset)


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    _reject_removed(argv)
    parser = partial(_Parser, allow_abbrev=False)
    p = parser(prog="zk-native")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=parser)

    t = sub.add_parser("tts", help="Synthesize narration and aligned subtitles")
    t.add_argument("--script", dest="script_path", type=Path, default=Path("口播稿.md"), help="Default: %(default)s")
    t.add_argument("--out-dir", type=Path, help="Default: audio/ beside the script")
    t.add_argument("--voice", choices=("liufei", "dayi", "qinqienv"), help="Default: voice in the nearest account.json")
    t.add_argument("--direction")
    t.add_argument("--speed", type=float, help="Speech speed multiplier")
    t.add_argument("--pronunciation", type=Path)
    t.add_argument("--no-tighten", dest="tighten", action="store_false", default=None)

    v = sub.add_parser("preview", help="Inspect a scene interactively, capture a PNG or render an interval")
    v.add_argument("clip", nargs="?", help="Plan scene stem, output name, index or cover")
    source = v.add_mutually_exclusive_group()
    source.add_argument("--plan", type=Path, default=Path("plan.json"), help="Default: %(default)s")
    source.add_argument("--html", type=Path)
    source.add_argument("--video", type=Path)
    span = v.add_mutually_exclusive_group()
    span.add_argument("--frame", type=int, help="Capture one local frame as PNG")
    span.add_argument("--range", metavar="START:END", help="Global seconds, exclusive end")
    span.add_argument("--frames", metavar="START:END", help="Global frames, exclusive end")
    span.add_argument("--pad", type=float, help="Render clip with this many seconds on each side")
    span.add_argument("--total-frames", type=int, help="Interactive timeline length")
    v.add_argument("--once", action="store_true", help="Check the interactive server, then exit")
    v.add_argument("--audio", type=Path)
    v.add_argument("--audio-offset", type=float, help="Audio seconds at scene frame zero")
    v.add_argument("--width", type=int, help="Interval default 960, 0 keeps source width")
    v.add_argument("--height", type=int)
    v.add_argument("--fps", type=int)
    v.add_argument("--out", type=Path, help="Interval default: work/peek.mp4 beside the plan")
    v.add_argument("--workers", type=int)
    v.add_argument("--no-subtitles", action="store_true")

    b = sub.add_parser("build", help="Render, mix and check the whole episode")
    b.add_argument("--plan", dest="plan_path", type=Path, default=Path("plan.json"), help="Default: %(default)s")
    b.add_argument("--no-qa", dest="run_qa", action="store_false", help="Skip final video QA")
    b.add_argument("--check", dest="check_only", action="store_true", help="Validate without rendering or writing")
    b.add_argument("--verbose", action="store_true", help="Print the complete result")
    b.add_argument("--force", action="store_true", help="Ignore the scene and cover cache")
    b.add_argument("--out", dest="out_mp4", type=Path)
    b.add_argument("--workers", type=int, help="Override worker count for all scenes")

    s = sub.add_parser("splice", help="Replace or cut half-open frame intervals in a master")
    s.add_argument("--base", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--replace", action="append", metavar="START:END=PATCH_PATH")
    s.add_argument("--cut", action="append", metavar="START:END")
    s.add_argument("--verify", action="store_true")

    args = p.parse_args(argv)
    if getattr(args, "workers", None) is not None and args.workers < 1:
        p.error("--workers must be a positive integer")
    cmd = vars(args).pop("cmd")
    try:
        if cmd == "tts":
            from .tts import synthesize
            if args.out_dir is None:
                args.out_dir = args.script_path.parent / "audio"
            res = synthesize(**vars(args))
        elif cmd == "preview":
            res = _preview(args)
        elif cmd == "build":
            from .build import build_episode
            verbose = vars(args).pop("verbose")
            res = build_episode(**vars(args))
            if not verbose:
                if args.check_only:
                    res = {k: v for k, v in res.items() if k != "resolvedPlan"}
                else:
                    res = _build_summary(res)
        else:
            from .splice import splice_video
            res = splice_video(**vars(args))
        print(json.dumps(_json_ready(res), ensure_ascii=False, indent=2, allow_nan=False))
        if res.get("ok") is False:
            sys.exit(1)
    except Exception as exc:
        code = getattr(exc, "code", None) or f"{cmd.upper()}_ERROR"
        print(json.dumps({"ok": False, "stage": cmd, "code": code, "error": str(exc)},
                         ensure_ascii=False), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
