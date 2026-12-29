"""Clean FFmpeg video assembly, audio mixing (-14 LUFS), crisp subtitle burn-in, and contact sheet."""
from __future__ import annotations

from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from time import perf_counter
from uuid import uuid4

from .fonts import find_ffmpeg, find_font_dir
from .probe import probe, stream_info, tracks
from .timeline import IMAGE_EXTS as _IMAGE_EXTS, number as _number, resolve_plan_timeline


def _video_encoding(preset="fast", crf=16):
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-video_track_timescale", "90000", "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-color_range", "tv"]


@contextmanager
def _scratch_dir(parent: Path, prefix: str):
    # Inherit the output directory's ACL on Windows, including sandbox permissions.
    folder = parent / f"{prefix}{uuid4().hex}"
    folder.mkdir(mode=0o777 if os.name == "nt" else 0o700)
    try:
        yield folder
    finally:
        shutil.rmtree(folder)


def _run_ff(cmd: list[str], label: str = "ffmpeg") -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout).strip().splitlines()[-15:])
        raise RuntimeError(f"{label} failed (rc={proc.returncode}):\n{tail}")
    return proc


def _probe_duration(path: Path) -> float:
    return float(probe(path).get("format", {}).get("duration") or 0)


def _esc_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _clip_stream(path: Path) -> dict:
    streams = probe(path).get("streams", [])
    return streams[0] if len(streams) == 1 else {}


def _signature(v: dict) -> tuple | None:
    # The same length and level can still hide different SPS/PPS bytes.
    keys = ("profile", "level", "has_b_frames", "extradata_size", "extradata_hash")
    return tuple(v[k] for k in keys) if all(v.get(k) is not None for k in keys) else None


def _ready_duration(path: Path | dict, w: int, h: int, fps: int) -> float:
    """Reuse a complete silent studio clip only when safe for stream-copy concat."""
    v = path if isinstance(path, dict) else _clip_stream(path)
    if _signature(v) is None:
        return 0.0
    expected = {
        "codec_name": "h264", "codec_tag_string": "avc1", "profile": "High", "has_b_frames": 2,
        "width": w, "height": h, "pix_fmt": "yuv420p", "field_order": "progressive",
        "time_base": "1/90000", "start_pts": 0, "color_range": "tv", "color_space": "bt709",
        "r_frame_rate": f"{fps}/1", "avg_frame_rate": f"{fps}/1",
    }
    if any(v.get(k) != val for k, val in expected.items()):
        return 0.0
    if v.get("sample_aspect_ratio", "1:1") not in ("1:1", "N/A"):
        return 0.0
    # Chrome screenshots can carry an ICC profile. Rotations and other transforms need rendering.
    if any(sd.get("side_data_type") != "ICC Profile" for sd in v.get("side_data_list", [])):
        return 0.0
    if any(v.get(k, "bt709") != "bt709" for k in ("color_primaries", "color_transfer")):
        return 0.0
    raw_frames = v.get("nb_frames")
    if not re.fullmatch(r"[0-9]+", str(raw_frames)):
        return 0.0
    frames = int(raw_frames)
    return frames / fps if frames and v.get("duration_ts", 0) * fps == frames * 90000 else 0.0


def _srt_to_ass(srt_path: Path, out_ass: Path, width: int, height: int, font_dir: Path | None = None,
                *, total_duration_sec: float | None = None, fps: int = 30) -> None:
    from .preflight import parse_srt
    cues, errors, _ = parse_srt(srt_path, total_duration_sec=total_duration_sec, fps=fps)
    if errors:
        raise ValueError(errors[0]["message"])
    short_side = min(width, height)
    has_noto_bold = bool(font_dir and any((font_dir / f).is_file() for f in ("NotoSansSC-Bold.otf", "NotoSansSC-Bold.ttf")))
    font_name = "Noto Sans SC" if has_noto_bold else "Microsoft YaHei"
    font_size = max(24, round(short_side * (0.056 if has_noto_bold else 0.058)))
    margin_v = max(24, round(height * 0.046))
    margin_x = max(32, round(width * 0.05))
    outline = round(max(1.8, short_side * 0.0030), 1)
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font_name},{font_size},&H00F8FAFC,&H000000FF,&H00070B10,&H88070B10,"
        f"-1,0,0,0,100,100,1.0,0,1,{outline},1.2,2,{margin_x},{margin_x},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    for cue in cues:
        txt = r"\N".join(cue["text"].splitlines()).replace("{", r"\{").replace("}", r"\}")
        events.append(f"Dialogue: 0,{cue['startAss']},{cue['endAss']},Default,,0,0,0,,{txt}")
    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8-sig")


def _normalize_vo(vo_path: Path, out_wav: Path, lufs: float = -14.0) -> None:
    ff = find_ffmpeg()
    # Upmix to stereo before both loudnorm passes so mono-to-stereo -3 dB split
    # does not skew integrated loudness to -15.5 LUFS or waste true-peak headroom.
    pre = "aformat=channel_layouts=stereo"
    # Measure the same programme for every excerpt. Short or silent windows
    # have no valid integrated loudness and must not change the voice gain.
    p1 = subprocess.run(
        [ff, "-y", "-i", str(vo_path), "-af", f"{pre},loudnorm=I={lufs}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
    d = json.loads(m.group(0)) if m else None
    if d and all(math.isfinite(float(d[k])) for k in ("input_i", "input_tp", "target_offset")):
        af = (
            f"{pre},loudnorm=I={lufs}:TP=-1.5:LRA=11:measured_I={d['input_i']}:measured_TP={d['input_tp']}"
            f":measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true"
        )
    elif d:
        af = pre
    else:
        af = f"{pre},loudnorm=I={lufs}:TP=-1.5:LRA=11"
    _run_ff([ff, "-y", "-i", str(vo_path), "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)], "loudnorm")


def _pick_contact_timestamps(dur: float, n: int, timeline: list[dict] | None) -> list[float]:
    lo = min(0.2, dur * 0.05)
    hi = max(lo, dur - 0.15)
    clamp = lambda t: max(lo, min(hi, t))
    picks: list[float] = []
    if timeline:
        anchors = [clamp(c["startSec"] + c["durationSec"] * 0.55) for c in timeline if c.get("durationSec", 0) > 0]
        if len(anchors) <= n:
            picks = sorted(anchors)
        else:
            picks = [anchors[round(i * (len(anchors) - 1) / max(1, n - 1))] for i in range(n)]
    while len(picks) < n:
        bounds = [0.0, *picks, dur]
        idx = max(range(len(bounds) - 1), key=lambda i: bounds[i + 1] - bounds[i])
        picks.append(clamp((bounds[idx] + bounds[idx + 1]) * 0.5))
        picks.sort()
    return picks


def _render_contact_sheet(
    video_path: Path,
    out_jpg: Path,
    dur: float,
    cols: int | None = None,
    rows: int | None = None,
    timeline: list[dict] | None = None,
) -> None:
    ff = find_ffmpeg()
    if dur <= 0.1:
        raise ValueError("Video too short for a contact sheet")
    if out_jpg == video_path:
        raise ValueError("Contact sheet and video need separate output paths")
    n_clips = len(timeline) if timeline else 0
    if cols is None or rows is None:
        if dur > 200.0 or n_clips > 25:
            cols, rows = 6, 6
        elif dur > 120.0 or n_clips > 16:
            cols, rows = 5, 5
        elif dur > 60.0 or n_clips > 9:
            cols, rows = 4, 4
        else:
            cols, rows = 3, 3
    tile_w = max(384, (1920 // cols) & ~1)
    n = cols * rows
    timestamps = _pick_contact_timestamps(dur, n, timeline)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out_jpg.parent, prefix="zk-cs-", suffix=out_jpg.suffix, delete=False) as f:
        staged = Path(f.name)
    try:
        with _scratch_dir(out_jpg.parent, "zk-cs-") as tmp:
            # Keep the per-frame seek and JPEG encoding. Batch one row at a time
            # to bound the number of active video decoders and command length.
            imgs = [tmp / f"f{i:02d}.jpg" for i in range(n)]
            for start in range(0, n, cols):
                cmd = [ff, "-y"]
                for ts in timestamps[start:start + cols]:
                    cmd += ["-ss", f"{ts:.3f}", "-threads", "1", "-i", str(video_path)]
                for i, img in enumerate(imgs[start:start + cols]):
                    cmd += ["-map", f"{i}:v:0", "-frames:v", "1", "-q:v", "3", str(img)]
                _run_ff(cmd, "contact-sheet row")
            inputs = [a for p in imgs for a in ("-i", str(p))]
            scales = "".join(f"[{i}:v]scale={tile_w}:-2[v{i}];" for i in range(n))
            row_exprs = "".join(f"{''.join(f'[v{r * cols + c}]' for c in range(cols))}hstack=inputs={cols}[r{r}];" for r in range(rows))
            stack = f"{''.join(f'[r{r}]' for r in range(rows))}vstack=inputs={rows}"
            _run_ff([ff, "-y", *inputs, "-filter_complex", scales + row_exprs + stack, str(staged)], "contact-sheet stack")
        if not staged.stat().st_size:
            raise RuntimeError("Empty contact sheet after rendering")
        staged.replace(out_jpg)
    finally:
        staged.unlink(missing_ok=True)


def _subtitle_filter(src: Path, tmp: Path, w: int, h: int, *, total_duration_sec: float, fps: int) -> str:
    font_dir = find_font_dir()
    fonts = f":fontsdir='{_esc_filter_path(font_dir)}'" if font_dir else ""
    if src.suffix.lower() != ".ass":
        ass = tmp / "subtitles.ass"
        _srt_to_ass(src, ass, w, h, font_dir=font_dir, total_duration_sec=total_duration_sec, fps=fps)
        src = ass
    return f"ass='{_esc_filter_path(src)}'{fonts}"


def _transition_graph(prefixes: list[str], transitions: dict[int, tuple[str, float, float]], fps: int) -> tuple[list[str], str]:
    # All normalized inputs are CFR. Reset concat's microsecond time base before
    # each xfade, and use absolute offsets so sub-frame rounding never accumulates.
    clock = f"settb=1/{fps},setpts=N"
    filters = [f"[{i}:v:0]{prefix}setsar=1,{clock},format=yuv444p[clip{i}]"
               for i, prefix in enumerate(prefixes)]
    current = "[clip0]"
    for i in range(1, len(prefixes)):
        if i in transitions:
            kind, duration, offset = transitions[i]
            join = f"xfade=transition={kind}:duration={duration:.9f}:offset={offset:.9f}"
        else:
            join = "concat=n=2:v=1:a=0"
        output = f"[join{i}]"
        filters.append(f"{current}[clip{i}]{join},{clock}{output}")
        current = output
    return filters, current


def _overlay_graph(
    overlays: list[dict], fps: int, video_duration: float,
    first_index: int, current: str, *, window: tuple[float, float],
) -> tuple[list[str], list[str], str]:
    index = first_index
    left, right = window
    inputs: list[str] = []
    filters: list[str] = []
    for i, spec in enumerate(overlays):
        label = f"overlay[{i}]"
        src = Path(spec["path"])
        image = src.suffix.lower() in _IMAGE_EXTS
        start = _number(spec.get("start", 0), f"{label}.start")
        fade_in = _number(spec.get("fadeIn", 0), f"{label}.fadeIn")
        fade_out = _number(spec.get("fadeOut", 0), f"{label}.fadeOut")
        opacity = _number(spec.get("opacity", 1), f"{label}.opacity")
        if min(start, fade_in, fade_out) < 0 or not 0 <= opacity <= 1:
            raise ValueError(f"Invalid {label} start, fades or opacity")
        duration = spec.get("duration")
        if duration is not None:
            duration = _number(duration, f"{label}.duration")
            if duration <= 0:
                raise ValueError(f"Invalid {label}.duration")
        else:
            duration = video_duration - start
        if start >= right or start + duration <= left:
            continue
        if not src.is_file():
            raise FileNotFoundError(f"Overlay not found: {src}")
        duration = min(duration, video_duration - start)
        if not image:
            # A movie may end before the requested window. Fade its actual tail.
            duration = min(duration, _probe_duration(src) or duration)
        x, y = (int(_number(spec.get(k, 0), f"{label}.{k}")) for k in ("x", "y"))
        size = []
        for key in ("width", "height"):
            value = spec.get(key)
            if value is None:
                size.append(-1)
            elif (dim := _number(value, f"{label}.{key}")) > 0 and dim.is_integer():
                size.append(int(dim))
            else:
                raise ValueError(f"Invalid {label}.{key}")
        elapsed = max(0.0, left - start)
        visible = min(duration, right - start) - elapsed
        if visible <= 0:
            continue
        if image:
            inputs += ["-loop", "1", "-framerate", str(fps)]
        elif src.suffix.lower() == ".webm":
            # FFmpeg's native VP9 decoder discards WebM's auxiliary alpha stream.
            inputs += ["-c:v", "libvpx-vp9"]
        if elapsed and not image:
            inputs += ["-ss", f"{elapsed:.9f}"]
        inputs += ["-t", f"{visible:.9f}", "-i", str(src)]
        layers = ["setpts=PTS-STARTPTS", f"fps={fps}", "format=rgba"]
        if size != [-1, -1]:
            layers += [f"scale={size[0]}:{size[1]}", "setsar=1"]
        if opacity != 1:
            layers.append(f"colorchannelmixer=aa={opacity:.9f}")
        if elapsed and (fade_in or fade_out):
            layers.append(f"setpts=PTS+{elapsed:.9f}/TB")
        if fade_in:
            layers.append(f"fade=t=in:st=0:d={fade_in:.9f}:alpha=1")
        if fade_out:
            fade_out = min(fade_out, duration)
            layers.append(f"fade=t=out:st={duration - fade_out:.9f}:d={fade_out:.9f}:alpha=1")
        start = max(0.0, start - left)
        layers += ["scale=out_color_matrix=bt709", "format=yuva444p",
                   "settb=AVTB", f"setpts=PTS-STARTPTS+{start:.9f}/TB"]
        filters.append(f"[{index}:v:0]{','.join(layers)}[layer{i}]")
        index += 1
        filters.append(
            f"{current}[layer{i}]overlay=x={x}:y={y}:format=yuv444:eof_action=pass:repeatlast=0:"
            f"enable='between(t,{start:.9f},{start + visible:.9f})'[comp{i}]"
        )
        current = f"[comp{i}]"
    return inputs, filters, current


def _concat_input(plan, tmp):
    """One demuxer, no intermediate encodes for matching, complete studio clips."""
    paths, signature = [], None
    for c in plan["clips"]:
        src = Path(c["path"])
        if c["transition"] or c["clipSpec"].get("start") or src.suffix.lower() != ".mp4":
            return None
        stream = _clip_stream(src)
        if _ready_duration(stream, plan["width"], plan["height"], plan["fps"]) != c["durationSec"]:
            return None
        if signature and _signature(stream) != signature:
            return None
        signature = _signature(stream)
        paths.append(src.as_posix().replace("'", "'\\''"))
    manifest = tmp / "concat.txt"
    manifest.write_text("\n".join(f"file '{p}'" for p in paths), encoding="utf-8")
    return ["-f", "concat", "-safe", "0", "-i", str(manifest)]


def _video_graph(plan, tmp, first, stop, width, subtitles, excerpt):
    w, h, fps = plan["width"], plan["height"], plan["fps"]
    inputs = None if excerpt else _concat_input(plan, tmp)
    graph, current = [], "[0:v:0]"
    if not inputs:
        inputs, prefixes, transitions = [], [], {}
        for c in plan["clips"]:
            left, right = max(first, c["startFrame"]), min(stop, c["endFrame"])
            if left >= right:
                continue
            i, src = len(prefixes), Path(c["path"])
            if i and (tr := c["transition"]):
                # Negative offsets continue a fade already in progress at the left edge.
                transitions[i] = tr["type"], tr["duration"], (c["startFrame"] - first) / fps
            count = right - left
            if src.suffix.lower() in _IMAGE_EXTS:
                inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{count / fps:.9f}"]
            else:
                offset = left - c["startFrame"] - c.get("renderStartFrame", 0)
                seek = _number(c["clipSpec"].get("start", 0), "start") + offset / fps
                if seek:
                    inputs += ["-ss", f"{seek:.9f}"]
            inputs += ["-i", str(src)]
            prefixes.append(f"fps={fps},trim=end_frame={count},scale={w}:{h}:force_original_aspect_ratio=increase:out_color_matrix=bt709,"
                            f"crop={w}:{h},")
        graph, current = _transition_graph(prefixes, transitions, fps)
    window = first / fps, stop / fps
    layers, filters, current = _overlay_graph(plan["overlays"], fps, plan["totalDurationSec"],
                                              inputs.count("-i"), current, window=window)
    inputs.extend(layers)
    graph.extend(filters)
    if not (graph or subtitles or width):
        return inputs, [], "0:v:0"
    final = [f"trim=end_frame={stop - first}"]
    if subtitles:
        # ASS animation and cue times refer to the episode, even in a short excerpt.
        sub = _subtitle_filter(Path(subtitles), tmp, w, h, total_duration_sec=plan["totalDurationSec"], fps=fps)
        final += [f"settb=1/{fps}", f"setpts=N+{first}", sub, "setpts=PTS-STARTPTS"]
    if width:
        final.append(f"scale={width}:-2")
    final.append("setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv")
    graph.append(f"{current}{','.join(final)}[video]")
    return inputs, graph, "[video]"


def _audio_graph(plan, tmp, first_index, window, warnings):
    """Schedule once on the episode clock. Trim *after* mixing and limiting."""
    left, right = window
    inputs, graph, labels = [], [], []
    stereo = "aresample=48000,aformat=channel_layouts=stereo"
    vo_duration = None
    durations: dict[str, float] = {}

    def duration_for(path: Path) -> float:
        key = str(path.resolve())
        if key not in durations:
            durations[key] = _probe_duration(path)
        return durations[key]

    def track(path, at=0.0, filters=(), seek=0.0):
        n = first_index + len(labels)
        if seek:
            inputs.extend(["-ss", f"{seek:.9f}"])
        inputs.extend(["-i", str(path)])
        chain = [stereo, "asetpts=PTS-STARTPTS", *filters]
        if at:
            chain.append(f"adelay={round(at * 48000)}S:all=1")
        labels.append(f"[a{n}]")
        graph.append(f"[{n}:a:0]{','.join(chain)}{labels[-1]}")

    if plan["vo"]:
        src = Path(plan["vo"])
        if not src.is_file():
            raise FileNotFoundError(f"Voice track not found: {src}")
        vo_duration = duration_for(src)
        delta = plan["totalDurationSec"] - vo_duration
        if delta < -0.35:
            raise ValueError(f"Video is shorter than VO by {-delta:.3f}s. Extend the plan.")
        if delta > 2 or delta < -1 / plan["fps"]:
            warnings.append(f"Video duration minus VO: {delta:+.3f}s")
        normalized = tmp / "vo.wav"
        _normalize_vo(src, normalized, float(plan.get("lufs", -14)))
        track(normalized)

    # J/L offsets may place sound inside the window even when the picture is outside.
    for c in plan["clips"]:
        spec, src = c["clipSpec"], Path(c["path"])
        if c["isHtml"] or spec.get("audioVolumeDb") is None or src.suffix.lower() in _IMAGE_EXTS:
            continue
        at = max(0, c["startSec"] + _number(spec.get("audioOffsetSec", 0), "audioOffsetSec"))
        duration = c["durationSec"]
        if at >= right or at + duration <= left - 0.1 or not tracks(probe(src))[1]:
            continue
        fade = min(0.12, duration / 4)
        track(src, at, [f"atrim=duration={duration:.9f}", f"afade=t=in:d={fade:.9f}",
                        f"afade=t=out:st={duration - fade:.9f}:d={fade:.9f}",
                        f"volume={float(spec['audioVolumeDb'])}dB"], float(spec.get("start", 0)))
    for fx in plan["sfx"]:
        at, src = max(0, _number(fx.get("at", 0), "sfx.at")), Path(fx["path"])
        if at >= right or (at < left - 0.1 and at + duration_for(src) <= left - 0.1):
            continue
        volume = _number(fx.get("volumeDb", -14), "volumeDb")
        if volume > -6:
            warnings.append(f"SFX '{src.name}' at {at:.2f}s has high volumeDb ({volume:+.1f} dB > -6 dB)")
        track(src, at, [f"volume={volume}dB"])
    if not labels:
        if plan["sfx"] or any(c["clipSpec"].get("audioVolumeDb") is not None for c in plan["clips"]):
            graph.append(f"anullsrc=r=48000:cl=stereo:d={right - left:.9f}[audio]")
        return inputs, graph, vo_duration
    output = "".join(labels)
    if len(labels) > 1:
        output += f"amix=inputs={len(labels)}:normalize=0,"
    output += "alimiter=limit=0.95:level=disabled:latency=1,apad,"
    graph.append(f"{output}atrim=start_sample={round(left * 48000)}:end_sample={round(right * 48000)},"
                 "asetpts=N/SR/TB[audio]")
    return inputs, graph, vo_duration


def mix_video(out_mp4: Path | str, *, plan_path="plan.json", plan=None, window=None,
              width=0, crf=None, no_subtitles=False) -> dict:
    """Encode a resolved plan, optionally restricted to a half-open frame interval."""
    t0 = perf_counter()
    if plan is None:
        plan = resolve_plan_timeline(plan_path)
    fps, out = plan["fps"], Path(out_mp4).resolve()
    first, stop = window or (0, plan["totalFrames"])
    if not 0 <= first < stop <= plan["totalFrames"]:
        raise ValueError("Empty or invalid frame interval")
    subtitles = None if no_subtitles else plan["subtitles"]
    if subtitles and not Path(subtitles).is_file():
        raise FileNotFoundError(f"Subtitles not found: {subtitles}")
    sheet = Path(plan["contactSheet"]) if not window and plan["contactSheet"] else None
    if sheet == out:
        raise ValueError("Contact sheet and video need separate output paths")
    out.parent.mkdir(parents=True, exist_ok=True)
    warnings = []
    duration = (stop - first) / fps
    with _scratch_dir(out.parent, "zk-mix-") as tmp:
        inputs, graph, video = _video_graph(plan, tmp, first, stop, width, subtitles, window is not None)
        audio, af, vo_duration = _audio_graph(plan, tmp, inputs.count("-i"), (first / fps, stop / fps), warnings)
        candidate = tmp / "master.mp4"
        cmd = [find_ffmpeg(), "-y", "-v", "error", *inputs, *audio]
        if graph or af:
            script = tmp / "filters.txt"
            script.write_text(";\n".join(graph + af), encoding="utf-8")
            cmd += ["-/filter_complex", str(script)]
        cmd += ["-map", video]
        if graph:
            quality = crf if crf is not None else plan.get("crf", 16)
            cmd += _video_encoding(plan.get("preset", "fast"), quality)
        else:
            cmd += ["-c:v", "copy"]
        if af:
            cmd += ["-map", "[audio]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
        _run_ff([*cmd, "-t", f"{duration:.9f}", "-movflags", "+faststart", str(candidate)], "final mux")
        info = stream_info(probe(candidate))
        if info["nbFrames"] != stop - first:
            raise RuntimeError(f"Expected {stop - first} frames after mux, got {info['nbFrames']}")
        candidate.replace(out)

    timeline = [{k: c[k] for k in ("index", "path", "startSec", "endSec", "durationSec")}
                for c in plan["clips"]]
    if sheet:
        try:
            _render_contact_sheet(out, sheet, duration, timeline=timeline)
        except (OSError, RuntimeError, ValueError) as exc:
            warnings.append(f"Contact sheet skipped: {exc}")
            sheet = None
    return {"output": str(out), "durationSec": info["videoDurationSec"], "videoDurationSec": duration,
            "width": info["width"], "height": info["height"], "voDurationSec": vo_duration,
            "clips": len(timeline), "timeline": timeline, "warnings": warnings,
            "contactSheet": str(sheet) if sheet else None, "elapsedSec": round(perf_counter() - t0, 3)}
