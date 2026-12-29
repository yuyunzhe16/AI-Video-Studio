"""Frame-indexed edits of a master MP4, staged and checked before publication."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import re
from time import perf_counter

from .fonts import find_ffmpeg, find_ffprobe
from .probe import video_streams
from .mix import _run_ff, _scratch_dir, _video_encoding


@dataclass(frozen=True)
class _Edit:
    start: int
    end: int
    patch: Path | None = None

    def describe(self) -> dict:
        info = {"type": "replace" if self.patch else "cut", "start": self.start, "end": self.end}
        if self.patch:
            info["path"] = str(self.patch)
        return info


def _parse_edits(replace: list[str] | None, cut: list[str] | None, frames: int) -> list[_Edit]:
    edits = []
    for kind, values in (("replace", replace), ("cut", cut)):
        for token in values or []:
            span, sep, patch = token.partition("=")
            match = re.fullmatch(r"([0-9]+):([0-9]+)", span)
            if not match or (kind == "replace" and not patch) or (kind == "cut" and sep):
                raise ValueError(f"Invalid --{kind} range: {token!r}")
            start, end = map(int, match.groups())
            if not 0 <= start < end <= frames:
                raise ValueError(f"Expected 0 <= START < END <= {frames}, got {span}")
            edits.append(_Edit(start, end, Path(patch).resolve() if patch else None))
    edits.sort(key=lambda e: e.start)
    if any(a.end > b.start for a, b in zip(edits, edits[1:])):
        raise ValueError("Splice ranges overlap in the base timeline")
    return edits


def _frame_count(path: Path, video: dict) -> int:
    if video.get("nb_frames"):
        return int(video["nb_frames"])
    count = _run_ff([find_ffprobe(), "-v", "error", "-select_streams", "v:0", "-count_frames",
                     "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)],
                    "count video frames")
    return int(count.stdout.strip())


def _rate(video: dict, frames: int) -> Fraction:
    # MP4 rounds the last PTS and the duration inferred from reordered DTS
    # separately. Even a perfect 23.976 fps clock can differ by 1.25 ticks.
    nominal = video.get("r_frame_rate")
    average = video.get("avg_frame_rate")
    if nominal and nominal != "0/0":
        fps = Fraction(nominal)
        if fps and (not average or average == "0/0" or
                    abs(frames / fps - frames / Fraction(average)) <= 2 * Fraction(video["time_base"])):
            return fps
    if average and average != "0/0" and Fraction(average) > 0:
        return Fraction(average)
    raise ValueError("Cannot determine base video frame rate")


def _kept(frames: int, edits: list[_Edit]) -> Iterator[_Edit]:
    """Yield unmodified frame ranges and optional patches in original coordinates."""
    cursor = 0
    for edit in edits:
        if cursor < edit.start:
            yield _Edit(cursor, edit.start)
        if edit.patch:
            yield edit
        cursor = edit.end
    if cursor < frames:
        yield _Edit(cursor, frames)


def _video_graph(parts: list[_Edit], width: int, height: int, fps: Fraction,
                 inputs: list[Path], warnings: list[str]) -> list[str]:
    graph = []
    for i, part in enumerate(parts):
        if part.patch:
            count = part.end - part.start
            patch, _ = video_streams(part.patch)
            if "duration" in patch:
                delta = round(Fraction(patch["duration"]) * fps) - count
                if delta:
                    action = "trimmed" if delta > 0 else "extended with its last frame"
                    warnings.append(f"{part.patch.name} {action} to {count} frames")
            source = (f"[{len(inputs)}:v:0]setpts=PTS-STARTPTS,fps={fps}:round=up,"
                      f"tpad=stop_mode=clone:stop={count},trim=end_frame={count},"
                      f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                      f"crop={width}:{height}")
            inputs.append(part.patch)
        else:
            source = f"[0:v:0]trim=start_frame={part.start}:end_frame={part.end}"
        graph.append(f"{source},setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}]")
    # Discard concat's microsecond timestamps. A single integer frame clock also
    # handles one-frame segments, for which concat cannot infer a last duration.
    labels = "".join(f"[v{i}]" for i in range(len(parts)))
    graph.append(f"{labels}concat=n={len(parts)}:v=1:a=0,settb={1 / fps},setpts=N,"
                 "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv[video]")
    return graph


_SAMPLE_RATE = 48000
_HALF_FADE = _SAMPLE_RATE * 12 // 1000


def _cut_audio(parts: list[_Edit], fps: Fraction) -> list[str]:
    # Round cumulative positions rather than individual durations to bound total
    # rounding error to half a sample, including on fractional frame rates.
    samples_per_frame = _SAMPLE_RATE / fps
    spans = []
    written = elapsed_frames = 0
    for part in parts:
        elapsed_frames += part.end - part.start
        end = round(elapsed_frames * samples_per_frame)
        spans.append((round(part.start * samples_per_frame), end - written))
        written = end
    n = len(spans)
    last_start, last_length = spans[-1]
    last = last_start + last_length
    graph = [f"[0:a:0]aresample={_SAMPLE_RATE}:first_pts=0,apad=whole_len={last},"
             f"asplit={n}" + "".join(f"[s{i}]" for i in range(n))]
    # Add mirrored 12 ms handles from *retained* samples to each side of a cut.
    # The 24 ms overlap then consumes only the handles, preserving lip sync and
    # preventing any sound from the deleted interval from leaking back in.
    handles = [0] + [min(_HALF_FADE, a[1] // 2, b[1] // 2)
                     for a, b in zip(spans, spans[1:])] + [0]
    for i, (start, length) in enumerate(spans):
        left, right = handles[i:i + 2]
        segment = (f"[s{i}]atrim=start_sample={start}:end_sample={start + length},"
                   "asetpts=N/SR/TB")
        if n == 1:
            return [*graph, segment + "[audio]"]
        labels = ([f"[head{i}]"] if left else []) + [f"[body{i}]"] + ([f"[tail{i}]"] if right else [])
        graph.append(f"{segment},asplit={len(labels)}" + "".join(labels))
        if left:
            graph.append(f"[head{i}]atrim=end_sample={left},areverse,asetpts=N/SR/TB[left{i}]")
            labels[0] = f"[left{i}]"
        if right:
            graph.append(f"[tail{i}]atrim=start_sample={length - right},areverse,asetpts=N/SR/TB[right{i}]")
            labels[-1] = f"[right{i}]"
        graph.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[a{i}]")
    joined = "[a0]"
    for i in range(1, n):
        target = "[audio]" if i == n - 1 else f"[join{i}]"
        graph.append(f"{joined}[a{i}]acrossfade=ns={2 * handles[i]}{target}")
        joined = target
    return graph


def _verify(path: Path, video: dict, audio: dict | None, frames: int, fps: Fraction,
            size: tuple[int, int], has_audio: bool) -> None:
    signature = {
        "codec_name": "h264", "pix_fmt": "yuv420p", "width": size[0], "height": size[1],
        "time_base": "1/90000", "start_pts": 0, "sample_aspect_ratio": "1:1",
        "color_space": "bt709", "color_primaries": "bt709", "color_transfer": "bt709",
    }
    if any(video.get(k) != v for k, v in signature.items()):
        raise RuntimeError("Splice output does not match the studio H.264 format")
    expected = frames / fps
    tick = Fraction(video["time_base"])
    if (abs(Fraction(video["duration_ts"]) * tick - expected) > 2 * tick
            or abs(frames / Fraction(video["avg_frame_rate"]) - expected) > 2 * tick):
        raise RuntimeError("Unexpected video frame rate or duration")
    # Check presentation order, independently of B-frame packet order and
    # container end rounding. Each frame must land on the nearest 90 kHz tick.
    result = _run_ff([find_ffprobe(), "-v", "error", "-select_streams", "v:0",
                      "-show_entries", "packet=pts", "-of", "csv=p=0", str(path)], "probe splice PTS")
    pts = sorted(int(line.partition(",")[0]) for line in result.stdout.splitlines() if line)
    step = 1 / (tick * fps)
    if len(pts) != frames or any(2 * abs(p * step.denominator - i * step.numerator) > step.denominator
                                 for i, p in enumerate(pts)):
        raise RuntimeError("Splice output has missing or off-clock video frames")
    if bool(audio) != has_audio:
        raise RuntimeError("Unexpected output audio stream count")
    if audio:
        start = Fraction(audio.get("start_time", "0"))
        end = start + Fraction(audio["duration"])
        if max(abs(start), abs(end - expected)) > max(1 / fps, Fraction(1024, int(audio["sample_rate"]))):
            raise RuntimeError(f"Splice A/V duration mismatch: {float(end):.4f}s vs {float(expected):.4f}s")
    result = _run_ff([find_ffmpeg(), "-v", "error", "-xerror", "-progress", "pipe:1", "-i", str(path),
                      "-map", "0:v:0", "-map", "0:a:0?", "-fps_mode", "passthrough", "-f", "null", "-"],
                     "verify splice decode")
    counts = re.findall(r"^frame=\s*(\d+)", result.stdout, re.M)
    if result.stderr.strip() or not counts or int(counts[-1]) != frames:
        raise RuntimeError(f"Could not decode exactly {frames} frames: {result.stderr.strip()}")


def splice_video(
    base: Path | str, out: Path | str, *, replace: list[str] | None = None, cut: list[str] | None = None,
    verify: bool = False,
) -> dict:
    """Apply half-open base-frame edits without changing the master in place."""
    started = perf_counter()
    base = Path(base).resolve(strict=True)
    out = Path(out).resolve()
    if base == out or (out.exists() and base.samefile(out)):
        raise ValueError("--out must differ from --base")
    source, source_audio = video_streams(base)
    frames = _frame_count(base, source)
    fps = _rate(source, frames)
    width, height = source["width"], source["height"]
    if width % 2 or height % 2:
        raise ValueError("Studio H.264 yuv420p requires even base width and height")
    edits = _parse_edits(replace, cut, frames)
    if not edits:
        raise ValueError("Provide --replace or --cut")
    for edit in edits:
        patch = edit.patch
        if patch and (patch == out or (out.exists() and patch.is_file() and patch.samefile(out))):
            raise ValueError("--out must differ from every --replace patch")
    video_parts = list(_kept(frames, edits))
    if not video_parts:
        raise ValueError("Cannot cut all frames from the master")
    expected = sum(part.end - part.start for part in video_parts)
    inputs = [base]
    warnings = []
    graph = _video_graph(video_parts, width, height, fps, inputs, warnings)
    audio_args = ["-map", "[audio]", "-c:a", "aac", "-b:a", "192k"]
    if not source_audio:
        mode, audio_args = "none", ["-an"]
    elif not cut:
        mode, audio_args = "copy", ["-map", "0:a:0", "-c:a", "copy"]
    else:
        audio_parts = list(_kept(frames, [e for e in edits if not e.patch]))
        mode = "crossfade" if len(audio_parts) > 1 else "trim"
        graph.extend(_cut_audio(audio_parts, fps))

    out.parent.mkdir(parents=True, exist_ok=True)
    with _scratch_dir(out.parent, "zk-splice-") as tmp:
        candidate = tmp / "candidate.mp4"
        # A graph file keeps long edit lists below the Windows command-line limit.
        script = tmp / "filters.txt"
        script.write_text(";\n".join(graph), encoding="utf-8")
        cmd = [find_ffmpeg(), "-v", "error", "-xerror", "-y"]
        for path in inputs:
            cmd += ["-i", str(path)]
        cmd += ["-/filter_complex", str(script), "-map", "[video]", "-r", str(fps), *_video_encoding(),
                *audio_args, "-movflags", "+faststart", str(candidate)]
        _run_ff(cmd, "splice master")
        video, track = video_streams(candidate)
        actual = _frame_count(candidate, video)
        if actual != expected:
            raise RuntimeError(f"Expected {expected} output frames, got {actual}")
        if verify:
            _verify(candidate, video, track, expected, fps, (width, height), mode != "none")
        candidate.replace(out)
    return {
        "ok": True, "base": str(base), "output": str(out), "baseFrames": frames,
        "outputFrames": actual, "operations": [e.describe() for e in edits],
        "audioMode": mode, "verified": verify, "warnings": warnings,
        "elapsedSec": round(perf_counter() - started, 3),
    }
