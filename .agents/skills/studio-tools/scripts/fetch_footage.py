"""Minimal video footage fetcher (yt-dlp + direct HTTP MP4 download + basic media probe)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlparse
from urllib.request import Request, urlopen

# Resolve tools from this checkout even when the compiler is not installed.
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "_shared" / "zk-native-compiler"))
from zk_native.fonts import find_ffmpeg
from zk_native.probe import probe, stream_info


def _probe_media(path: Path) -> dict:
    info = {"path": str(path)}
    try:
        media = stream_info(probe(path))
    except (OSError, RuntimeError, ValueError):
        return info  # A successful download is still usable if ffprobe is unavailable.
    if media["width"] and media["height"]:
        info.update(width=media["width"], height=media["height"])
    if media["fps"]:
        info["fps"] = round(media["fps"], 2)
    if media["videoDurationSec"]:
        info["durationSec"] = round(media["videoDurationSec"], 3)
    return info


def _slug(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff_-]+", "_", text or "").strip("_")
    return (re.sub(r"_+", "_", s)[:max_len] or "clip").strip("_")


def _yt_dlp(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-B", "-m", "yt_dlp", "--no-warnings", "--no-playlist"]
    try:
        cmd += ["--ffmpeg-location", str(Path(find_ffmpeg()).resolve().parent)]
    except RuntimeError:
        pass  # Search and single-stream downloads can run without ffmpeg.
    return subprocess.run(cmd + args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def cmd_search(query: str, limit: int) -> None:
    target = query if re.match(r"^[a-z]+search\d*:", query, re.I) else f"ytsearch{limit}:{query}"
    res = _yt_dlp(["--dump-json", "--flat-playlist", target], timeout=90)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip()[:400])
    out = []
    for line in res.stdout.splitlines():
        if line.strip().startswith("{"):
            d = json.loads(line)
            out.append({
                "title": d.get("title"),
                "url": d.get("webpage_url") or d.get("url"),
                "uploader": d.get("uploader") or d.get("channel"),
                "durationSec": d.get("duration"),
            })
    print(json.dumps({"query": target, "results": out[:limit]}, ensure_ascii=False, indent=2))


def fetch_url(url: str, out_dir: Path, *, name: str = "", max_height: int = 1080, referer: str = "") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    parsed = urlparse(url)
    ext = Path(parsed.path).suffix.lower()
    if ext in (".mp4", ".mov", ".webm", ".mkv"):
        stem = _slug(name or Path(parsed.path).stem)
        dest = out_dir / f"{stem}{ext}"
        headers = {"User-Agent": "Mozilla/5.0"}
        if referer:
            headers["Referer"] = referer
        req = Request(url, headers=headers)
        with urlopen(req, timeout=120) as resp, dest.open("wb") as fh:
            shutil.copyfileobj(resp, fh)
        return dest

    stem = _slug(name) if name else "%(title).44B"
    tpl = str(out_dir / f"{stem}.%(ext)s")
    fmt = f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/b[height<={max_height}][ext=mp4]/bv*[height<={max_height}]+ba/best"
    extra = ["--referer", referer] if referer else []
    res = _yt_dlp([*extra, "-f", fmt, "--merge-output-format", "mp4", "-o", tpl, "--print", "after_move:filepath", url])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip()[:500])
    lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError(f"yt-dlp finished without returning an output path for {url}")
    return Path(lines[-1])


def main() -> None:
    p = argparse.ArgumentParser(description="Fetch video footage via direct URL or yt-dlp.")
    p.add_argument("--search", help="Search query (e.g. 'unitree g1 demo')")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--url", action="append", default=[], help="Video URL (direct MP4 or page URL)")
    p.add_argument("--out-dir", type=Path, default=Path("sources"))
    p.add_argument("--name", default="", help="Optional output filename stem")
    p.add_argument("--max-height", type=int, default=1080)
    p.add_argument("--referer", default="", help="Optional HTTP Referer header")
    args = p.parse_args()

    if args.search:
        cmd_search(args.search, args.limit)
        return
    if not args.url:
        p.error("Provide --search or --url")
    saved = [
        _probe_media(fetch_url(u, args.out_dir, name=args.name if len(args.url) == 1 else "", max_height=args.max_height, referer=args.referer))
        for u in args.url
    ]
    print(json.dumps({"downloaded": saved}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
