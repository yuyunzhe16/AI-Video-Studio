"""Shared path discovery for fonts, motion-refs, ffmpeg, and Chrome."""
from __future__ import annotations

import os
from pathlib import Path
import shutil

SHARED_ROOT = Path(__file__).resolve().parents[2]
MOTION_REFS_DIR = SHARED_ROOT / "motion-refs"
STUDIO_KIT_DIR = SHARED_ROOT / "studio-kit"

_CHROME_CANDIDATES = (
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)


def find_font_dir(override: Path | str | None = None) -> Path | None:
    for directory in (override, os.getenv("ZK_FONT_DIR"), SHARED_ROOT / "fonts"):
        if directory and Path(directory).is_dir():
            return Path(directory).resolve()
    return None


def _find_tool(name: str, *candidates: Path, aliases: tuple[str, ...] = ()) -> str:
    variable = f"ZK_{name.upper()}_BIN"
    for path in (os.getenv(variable), *candidates):
        if path and Path(path).is_file():
            return str(path)
    for command in (name, *aliases):
        if found := shutil.which(command):
            return found
    raise RuntimeError(f"{name} not found; set {variable}")


def find_ffmpeg() -> str:
    return _find_tool("ffmpeg", SHARED_ROOT / "bin" / "ffmpeg.exe")


def find_ffprobe() -> str:
    return _find_tool("ffprobe", SHARED_ROOT / "bin" / "ffprobe.exe")


def find_chrome() -> str:
    return _find_tool("chrome", *_CHROME_CANDIDATES, aliases=("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge"))
