"""Read-only validation shared by build, preview and subtitle conversion."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import shutil

from . import tts
from .fonts import find_chrome, find_ffmpeg, find_ffprobe
from .timeline import IMAGE_EXTS, resolve_timeline_data


_TIMESTAMP = re.compile(r"^(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{1,3})$")
_TOP_LEVEL = set("width height fps workers crf preset lufs out workDir vo subtitles "
                 "contactSheet cover clips overlays sfx qa".split())
_LEGACY_AUDIO = "/_shared/motion-refs/video-shotcraft/template/public/audio/"


def _issue(code, file, message, fix, *, severity="error", **details):
    return dict(code=code, severity=severity, file=str(file), message=message, fix=fix,
                **{k: v for k, v in details.items() if v is not None})


def _milliseconds(value: str) -> int:
    match = _TIMESTAMP.fullmatch(value)
    if not match:
        raise ValueError(value)
    h, m, s, fraction = match.groups()
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(fraction.ljust(3, "0"))


def _ass_time(ms: int) -> str:
    hours, remainder = divmod(round(ms / 10), 360000)
    minutes, remainder = divmod(remainder, 6000)
    seconds, cs = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{cs:02d}"


def parse_srt(srt_path: Path, *, total_duration_sec: float | None = None,
              fps: int = 30) -> tuple[list[dict], list[dict], list[dict]]:
    """Keep millisecond comparisons exact, rounding only the final ASS timestamps."""
    cues, errors, warnings = [], [], []
    try:
        lines = srt_path.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeError:
        errors.append(_issue("SRT_BAD_BLOCK", srt_path, "字幕不是有效的 UTF-8 文本。", "将字幕另存为 UTF-8。"))
        lines = []
    previous_end = None
    number = pos = 0
    while pos < len(lines):
        if not lines[pos].strip():
            pos += 1
            continue
        first = pos
        while pos < len(lines) and lines[pos].strip():
            pos += 1
        block = [line.strip() for line in lines[first:pos]]
        number += 1
        numbered = block[0].isdecimal()
        offset = int(numbered)
        line = first + offset + 1
        if (len(block) < offset + 2 or "-->" not in block[offset]
                or any(re.match(r"\d+:\d+:\d+.*-->", text) for text in block[offset + 1:])):
            errors.append(_issue("SRT_BAD_BLOCK", srt_path, f"第 {number} 块字幕缺少完整时间行或正文。",
                                 "每块保留一行起止时间和至少一行正文，块间留空行。", line=first + 1))
            continue
        try:
            index = int(block[0]) if numbered else number
            start, end = (_milliseconds(t.strip()) for t in block[offset].split("-->", 1))
        except (ValueError, OverflowError):
            errors.append(_issue("SRT_BAD_TIMESTAMP", srt_path, f"第 {number} 块字幕时间格式无效。",
                                 "时间请用 HH:MM:SS,mmm，分钟和秒须在 00–59 之间。",
                                 line=line, actual=block[offset]))
            continue
        if end <= start:
            errors.append(_issue("SRT_NONPOSITIVE_DURATION", srt_path, f"字幕 {index} 结束时间未晚于开始时间。",
                                 "将结束时间移到开始时间之后。", line=line, actual=block[offset]))
            continue
        if previous_end is not None and start < previous_end - 1:
            errors.append(_issue("SRT_OVERLAP", srt_path, f"字幕 {index} 与前一条重叠。",
                                 "调整相邻字幕的起止时间。", line=line, actual=start / 1000,
                                 expected=previous_end / 1000))
        previous_end = end
        if total_duration_sec is not None and end / 1000 > total_duration_sec + max(0.15, 1 / fps):
            errors.append(_issue("SRT_EXCEEDS_TIMELINE", srt_path, f"字幕 {index} 超出片尾。",
                                 "核对字幕版本、分幕帧数和片尾时间。", line=line,
                                 actual=end / 1000, expected=total_duration_sec))
        text = "\n".join(block[offset + 1:])
        cues.append(dict(index=index, startSec=start / 1000, endSec=end / 1000,
                         startAss=_ass_time(start), endAss=_ass_time(end), text=text))
        length = tts._visual_len(text.replace("\n", ""))
        for matched, code, message, fix in (
            (length < 2, "SRT_SINGLE_CHAR", "正文过短", "检查是否需要与邻句合并。"),
            (length > 22.5, "SRT_OVERLONG", "正文过长", "可在语义停顿处拆分。"),
            (end - start < 150, "SRT_VERY_SHORT", "显示不足 0.15 秒", "适当延长显示时间。"),
            (text[0] in "，。！？、；：）》】", "SRT_LEADING_PUNCT", "以标点开头", "检查标点与前句的归属。"),
        ):
            if matched:
                warnings.append(_issue(code, srt_path, f"字幕 {index} {message}。", fix,
                                       severity="warning", line=line + 1))
    if not cues:
        errors.append(_issue("SRT_EMPTY", srt_path, "没有有效的字幕。", "重新生成字幕或显式关闭字幕。", line=1))
    return cues, errors, warnings


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def script_sha256(path: Path) -> str:
    return tts.script_sha256(tts.read_script(path))


def _cover_key(plan, i):
    return "cover" if isinstance(plan.get("cover"), dict) else f"cover[{i}]"


def _inputs(plan):
    for i, clip in enumerate(plan["clips"]):
        key = "html" if clip["isHtml"] else "path"
        yield f"clips[{i}].{key}", Path(clip["htmlPath"] or clip["path"])
    for i, cover in enumerate(plan["covers"]):
        yield f"{_cover_key(plan, i)}.html", Path(cover["html"])
    for key in ("sfx", "overlays"):
        for i, item in enumerate(plan[key]):
            yield f"{key}[{i}].path", Path(item["path"])
    for key in ("vo", "subtitles"):
        if plan[key]:
            yield key, Path(plan[key])


def cache_stamp(plan, dest: Path, cover_index=None) -> Path:
    key = dest.stem if cover_index is None else f"cover_{cover_index}_{dest.stem}"
    return Path(plan["workDir"]) / ".build-cache" / f"{key}.json"


def _outputs(plan, plan_file, target):
    report = Path(plan["qaOut"])
    yield "out", target
    yield "qa.out", report
    if report.name:
        yield "qa.failed", report.with_name(f"{report.stem}.failed{report.suffix}")
    yield "build-state.json", plan_file.parent / "build-state.json"
    yield "workDir.lock", Path(plan["workDir"]) / ".zk-build.lock"
    if plan["contactSheet"]:
        yield "contactSheet", Path(plan["contactSheet"])
    for i, clip in enumerate(plan["clips"]):
        if clip["isHtml"]:
            dest = Path(clip["path"])
            yield f"clips[{i}].out", dest
            yield f"clips[{i}].cache", cache_stamp(plan, dest)
    for i, cover in enumerate(plan["covers"]):
        dest = Path(cover["out"])
        yield f"{_cover_key(plan, i)}.out", dest
        yield f"{_cover_key(plan, i)}.cache", cache_stamp(plan, dest, i)


def _source_paths(plan, plan_file):
    paths = {plan_file: "plan"}
    for name in ("口播稿.md", "视觉编排表.md"):
        paths[(plan_file.parent / name).resolve()] = name
    if plan["timestampsPath"]:
        for name in ("timestamps.json", "vo-align.txt"):
            paths[plan["timestampsPath"].with_name(name).resolve()] = name
    paths.update((path, field) for field, path in _inputs(plan))
    return paths


def protected_plan_paths(plan: dict, plan_file: Path) -> set[Path]:
    plan_file = plan_file.resolve()
    paths = set(_source_paths(plan, plan_file))
    paths.update(path.resolve() for _, path in _outputs(plan, plan_file, Path(plan["out"])))
    return paths


def _field_lines(source, raw):
    """JSON object order matches key tokens in the source, including repeated array fields."""
    def keys(obj, prefix):
        if isinstance(obj, dict):
            for key, value in obj.items():
                name = f"{prefix}.{key}" if prefix else key
                yield name
                yield from keys(value, name)
        elif isinstance(obj, list):
            for i, value in enumerate(obj):
                yield from keys(value, f"{prefix}[{i}]")

    tokens = (m for m in re.finditer(r'"(?:[^"\\]|\\.)*"(?:\s*:)?', source) if m.group(0).endswith(":"))
    result = {}
    last, line = 0, 1
    for name, token in zip(keys(raw, ""), tokens):
        line += source.count("\n", last, token.start())
        last = token.start()
        result[name] = line
    return result


def _fold_assets(issues):
    groups = Counter((i["code"], i["fix"]) for i in issues if i["code"].startswith("ASSET_"))
    folded = {}
    result = []
    for issue in issues:
        key = issue["code"], issue["fix"]
        if groups[key] > 3:
            if key not in folded:
                folded[key] = dict(issue, count=groups[key], examples=[])
                result.append(folded[key])
            examples = folded[key]["examples"]
            if len(examples) < 3:
                examples.append({"field": issue["field"], "path": issue["actual"]})
        else:
            result.append(issue)
    return result


class _Checks:
    def __init__(self, path):
        self.file = path
        self.root = path.parent
        self.lines = {}
        self.errors = []
        self.warnings = []

    def add(self, code, field, message, fix, *, warning=False, file=None, line=None, **details):
        if file is None:
            line = line or self.lines.get(field) or self.lines.get(re.split(r"[.\[]", field)[0])
        items = self.warnings if warning else self.errors
        items.append(_issue(code, file or self.file, message, fix, field=field, line=line,
                            severity="warning" if warning else "error", **details))

    def result(self, plan=None):
        errors = _fold_assets(self.errors)
        result = dict(ok=not errors, stage="preflight", plan=str(self.file),
                      totalFrames=plan and plan["totalFrames"], clips=len(plan["clips"]) if plan else 0,
                      covers=len(plan["covers"]) if plan else 0, error=errors[0]["message"] if errors else None,
                      issues=errors[:12], warnings=[w["message"] for w in self.warnings],
                      warningIssues=self.warnings, resolvedPlan=plan)
        if len(errors) > 12:
            result["truncatedCount"] = len(errors) - 12
        return result

    def fields(self, raw):
        for prefix, obj, allowed in (("", raw, _TOP_LEVEL), ("qa.", raw.get("qa"), {"out"})):
            if not isinstance(obj, dict):
                continue
            for name in obj:
                field = prefix + name
                if field == "qa.contactSheet":
                    self.add("PLAN_FIELD_MOVED", field, "qa.contactSheet 已移至计划顶层。",
                             "将 qa.contactSheet 移至 plan.json 顶层 contactSheet。", expected="contactSheet")
                elif name not in allowed:
                    self.add("PLAN_UNKNOWN_FIELD", field, f"未识别的字段 {field}。", "检查字段拼写或移除此项。",
                             warning=True)

    def asset(self, field, path, work):
        normalized = "/" + path.as_posix().replace("\\", "/").casefold().strip("/") + "/"
        if _LEGACY_AUDIO in normalized:
            code, message = "ASSET_LEGACY_SFX", "已淘汰的旧模板音效库含来源待核验条目。"
            fix = "改用 _shared/sfx/，按 ATTRIBUTION.md 核对授权后复制到本期 sources/sfx/。"
        elif "/_shared/sfx/" in normalized:
            code, message = "ASSET_OUTSIDE_EPISODE", "不能直接引用共享音效库。"
            fix = "将选用音效复制到本期 sources/sfx/ 并改写相对路径。"
        elif not path.is_relative_to(self.root):
            code, message = "ASSET_OUTSIDE_EPISODE", "素材路径超出本期目录。"
            fix = "将素材复制到本期 sources/ 或 audio/ 并改写相对路径。"
        elif not field.endswith(".html") and path.is_relative_to(work):
            code, message = "ASSET_IN_WORKDIR", "持久素材位于工作缓存目录。"
            fix = "work/ 只放可再生缓存，请将持久素材放入 sources/ 或 audio/，HTML 场景用 html 字段声明。"
        elif not path.is_file():
            code, message, fix = "ASSET_MISSING", "素材文件不存在。", "检查文件路径并补齐素材。"
        elif not path.stat().st_size:
            code, message, fix = "ASSET_EMPTY", "素材文件为空。", "请重新生成或替换空文件。"
        else:
            return True
        self.add(code, field, f"{field} {message} {path}", fix, actual=str(path))
        return False

    def paths(self, plan, target):
        work = Path(plan["workDir"])
        used = _source_paths(plan, self.file)
        if target != Path(plan["out"]):
            used[Path(plan["out"])] = "plan.out"
        valid = {field for field, path in _inputs(plan) if self.asset(field, path, work)}
        for field, path in _outputs(plan, self.file, target):
            path = path.resolve()
            if path in used or path.is_dir() or not path.name:
                self.add("PATH_COLLISION", field, f"{field} 与 {used.get(path, '已有目录')} 路径冲突。",
                         "为素材、分幕、正片、封面、接触表和报告分别指定不同文件。", actual=str(path))
            used[path] = field
        return valid

    def narration(self, plan, valid):
        script = self.root / "口播稿.md"
        ts = plan["timestampsPath"]
        if script.is_file():
            if not plan["explicitVo"] and not plan["vo"]:
                self.add("MISSING_DEFAULT_VO", "vo", "口播工程缺少默认配音 audio/vo.wav。",
                         '运行 zk-native tts 生成配音，或无旁白期次在 plan.json 显式写 "vo": null。')
            if plan["vo"] and not ts.is_file():
                self.add("MISSING_TIMESTAMPS", "vo", f"配音缺少时间戳文件 {ts}。",
                         "运行 zk-native tts 重新生成配音与 timestamps.json。")
            if plan["vo"] and not plan["explicitSubtitles"] and not plan["subtitles"]:
                self.add("MISSING_DEFAULT_SUBTITLES", "subtitles", "口播工程缺少默认字幕 audio/subtitles.srt。",
                         '运行 zk-native tts 生成字幕，或无需字幕时在 plan.json 显式写 "subtitles": null。')
        if not ts or not ts.is_file() or not ts.resolve().is_relative_to(self.root):
            return
        fix = "运行 zk-native tts 重新生成配音与 timestamps.json。"
        try:
            data = json.loads(ts.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("timestamps.json 必须为对象")
            if script.is_file():
                missing = {"fps", "totalFrames"} - data.keys()
                if missing:
                    raise ValueError("口播时间轴缺少 " + ", ".join(sorted(missing)))
        except (OSError, ValueError) as exc:
            self.add("TIMESTAMPS_INVALID", "timestamps", f"时间戳文件无效。{exc}", fix, file=ts,
                     line=getattr(exc, "lineno", None))
            return
        if "fps" in data and (type(data["fps"]) is not int or data["fps"] != plan["fps"]):
            self.add("TIMESTAMPS_FPS_MISMATCH", "fps", f"时间戳 fps={data['fps']}，计划 fps={plan['fps']}。",
                     "统一配音时间戳和计划的帧率。", expected=data["fps"], actual=plan["fps"])
        if "totalFrames" in data:
            expected, actual = data["totalFrames"], plan["totalFrames"]
            if type(expected) is not int:
                self.add("TIMESTAMPS_INVALID", "totalFrames", "totalFrames 必须为整数。", fix, file=ts)
            elif expected != actual:
                self.add("TIMELINE_MISMATCH", "clips", f"时间戳 totalFrames={expected}，扣除转场后为 {actual} 帧。",
                         "检查分幕帧数之和减去转场重叠帧数是否等于时间戳 totalFrames。",
                         expectedFrames=expected, actualFrames=actual, deltaFrames=actual - expected)
        if "scriptSha256" in data and script.is_file() and script_sha256(script) != data["scriptSha256"]:
            self.add("SCRIPT_AUDIO_MISMATCH", "scriptSha256", "口播稿与配音时的稿件指纹不一致。",
                     "核对口播稿改动，确认是否需要重新配音。", file=ts, warning=True)
        if "audioSha256" in data and "vo" in valid and file_sha256(Path(plan["vo"])) != data["audioSha256"]:
            self.add("AUDIO_HASH_MISMATCH", "audioSha256", "配音与时间戳中的音频指纹不一致。",
                     "核对配音文件与时间戳是否为同一版本。", file=ts, warning=True)

    def subtitles(self, plan):
        path = Path(plan["subtitles"])
        if path.suffix.lower() == ".srt":
            _, errors, warnings = parse_srt(path, total_duration_sec=plan["totalDurationSec"], fps=plan["fps"])
            self.errors.extend(errors)
            self.warnings.extend(warnings)
        elif path.suffix.lower() == ".ass":
            with path.open(encoding="utf-8-sig", errors="replace") as stream:
                if not any(line.lstrip().startswith("Dialogue:") for line in stream):
                    self.add("ASS_EMPTY", "subtitles", "ASS 中没有 Dialogue: 字幕行。",
                             "补齐字幕事件或显式关闭字幕。", file=path)

    def parameters(self, plan):
        rules = {
            "at": ("非负数", lambda v: v >= 0), "volumeDb": ("有限数", lambda v: True),
            "start": ("非负数", lambda v: v >= 0), "fadeIn": ("非负数", lambda v: v >= 0),
            "fadeOut": ("非负数", lambda v: v >= 0), "opacity": ("0 到 1 之间的数", lambda v: 0 <= v <= 1),
            "duration": ("正数", lambda v: v > 0), "width": ("正整数", lambda v: type(v) is int and v > 0),
            "height": ("正整数", lambda v: type(v) is int and v > 0),
        }
        for group, keys in (("sfx", ("at", "volumeDb")),
                            ("overlays", ("start", "fadeIn", "fadeOut", "opacity", "duration", "width", "height"))):
            for i, item in enumerate(plan[group]):
                for key in keys:
                    if key not in item:
                        continue
                    field, value = f"{group}[{i}].{key}", item[key]
                    expected, test = rules[key]
                    finite = type(value) is int or (type(value) is float and math.isfinite(value))
                    if not finite or not test(value):
                        self.add("PLAN_INVALID_FIELD", field, f"{field} 必须是{expected}。",
                                 f"将 {field} 改为{expected}。", actual=value if finite else str(value), expected=expected)
                    elif key == "volumeDb" and value > -6:
                        self.add("SFX_HIGH_VOLUME", field, f"{field} 为 {value} dB，高于 -6 dB。",
                                 "抽听混音，确认音效没有盖过口播。", warning=True, actual=value)
        for i, cover in enumerate(plan["covers"]):
            if abs(cover["width"] / cover["height"] - 0.75) > 0.02:
                self.add("COVER_ASPECT_NON_3_4", _cover_key(plan, i), f"第 {i + 1} 张封面宽高比偏离 3:4。",
                         "确认封面尺寸，通常使用 1080 × 1440。", warning=True)

    def tools(self, html):
        tools = {"ffmpeg": find_ffmpeg, "ffprobe": find_ffprobe}
        if html:
            tools.update(node=lambda: shutil.which("node"), chrome=find_chrome)
        for name, find in tools.items():
            try:
                if find():
                    continue
            except (OSError, RuntimeError):
                pass
            self.add("TOOL_MISSING", name, f"未找到 {name}。", f"安装 {name} 并检查可执行文件路径。")


def preflight_plan(plan_path: Path | str, *, out_mp4: Path | str | None = None,
                   check_tools: bool = True) -> dict:
    path = Path(plan_path).resolve()
    checks = _Checks(path)
    try:
        payload = path.read_bytes()
        source = payload.decode("utf-8-sig")
        raw = json.loads(source)
    except (OSError, ValueError) as exc:
        checks.add("PLAN_INVALID_JSON", "plan", f"无法读取计划 JSON。{exc}", "检查计划路径、UTF-8 编码和 JSON 语法。",
                   line=getattr(exc, "lineno", None))
        return checks.result()
    if not isinstance(raw, dict):
        checks.add("PLAN_INVALID_ROOT", "plan", "计划根节点必须是 JSON 对象。", "请使用对象作为计划根节点。", line=1)
        return checks.result()
    checks.lines = _field_lines(source, raw)
    checks.fields(raw)
    clips = raw.get("clips", [])
    if clips == []:
        checks.add("PLAN_NO_CLIPS", "clips", "构建正片至少需要一个分幕。", "在 clips 数组中添加分幕。")
        if not raw.get("cover"):
            return checks.result()
    try:
        # Resolve implicit video durations only after checking their files. A missing or
        # external input must not reach ffprobe and surface as an unrelated codec error.
        if isinstance(clips, list) and isinstance(raw.get("workDir", "work"), str):
            work = (path.parent / raw.get("workDir", "work")).resolve()
            unavailable = False
            for i, spec in enumerate(clips):
                item = {"path": spec} if isinstance(spec, str) else spec
                if (isinstance(item, dict) and "html" not in item and isinstance(item.get("path"), str)
                        and item["path"] and item.get("frames") is None and item.get("duration") is None):
                    media = (path.parent / item["path"]).resolve()
                    if media.suffix.lower() not in IMAGE_EXTS:
                        unavailable |= not checks.asset(f"clips[{i}].path", media, work)
            if unavailable:
                return checks.result()
        plan = resolve_timeline_data(path, raw)
        plan["planSha256"] = hashlib.sha256(payload).hexdigest()
    except (ValueError, TypeError, OSError, RuntimeError, OverflowError) as exc:
        message = str(exc)
        field = next((k for k in sorted(checks.lines, key=len, reverse=True) if k in message), "plan")
        if "ffprobe not found" in message.lower():
            checks.add("TOOL_MISSING", "ffprobe", message, "安装 ffprobe 并检查可执行文件路径。")
        else:
            checks.add("PLAN_INVALID_FIELD", field, message, f"检查 {field} 的类型、取值和必填字段。")
        return checks.result()
    valid = checks.paths(plan, Path(out_mp4 or plan["out"]).resolve())
    checks.narration(plan, valid)
    if "subtitles" in valid or any(i["code"] == "ASSET_EMPTY" and i.get("field") == "subtitles"
                                   for i in checks.errors):
        checks.subtitles(plan)
    checks.parameters(plan)
    if check_tools:
        checks.tools(plan["covers"] or any(c["isHtml"] for c in plan["clips"]))
    return checks.result(plan)
