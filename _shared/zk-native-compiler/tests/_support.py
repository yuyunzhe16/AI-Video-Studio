"""Offline fixtures shared by the compiler's unittest suite."""
from contextlib import chdir, redirect_stdout
from functools import cache
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

from zk_native import cli
from zk_native.fonts import find_ffmpeg, find_ffprobe


ROOT = Path(__file__).resolve().parents[1]
MOCK_CHROME = (ROOT / "tests/mock_chrome.mjs").as_uri()


@cache
def needs_mock_chrome():
    """Only substitute the CDP fixture when the OS denies Node child-process pipes."""
    check = "console.log(require('node:child_process').spawnSync(process.execPath,['-v']).error?.code)"
    return subprocess.check_output(["node", "-e", check], text=True).strip() == "EPERM"


def run_cli(*args):
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        cli.main(list(map(str, args)))
    return json.loads(stdout.getvalue())


def ff(*args):
    return subprocess.run([find_ffmpeg(), "-v", "error", "-y", *map(str, args)],
                          check=True, stdout=subprocess.PIPE).stdout


def probe(path):
    return json.loads(subprocess.check_output([find_ffprobe(), "-v", "error", "-show_streams",
                                               "-of", "json", str(path)]))["streams"]


def movie(path, *, audio=False, pattern="testsrc2", duration=2, preset="fast", extra=()):
    src = f"{pattern}=size=320x180:rate=30:duration={duration}"
    inputs = ["-f", "lavfi", "-i", src]
    if audio:
        inputs += ["-f", "lavfi", "-i", f"sine=frequency=1000:sample_rate=48000:duration={duration}",
                   "-af", "volume=7dB", "-c:a", "aac"]
    ff(*inputs, "-c:v", "libx264", "-preset", preset, "-crf", 16, "-pix_fmt", "yuv420p",
       "-video_track_timescale", 90000, "-colorspace", "bt709", "-color_primaries", "bt709",
       "-color_trc", "bt709", "-color_range", "tv", *extra, path)


def tone(path, frequency, duration=2):
    ff("-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=48000:duration={duration}", path)


class Workspace(unittest.TestCase):
    renderer = {"backend": "chromium", "product": "Chrome/test", "launch": "default"}

    def setUp(self):
        self.folder = ROOT / "tests" / ("run-" + uuid4().hex)
        self.folder.mkdir()
        self.addCleanup(shutil.rmtree, self.folder)
        self.enterContext(chdir(self.folder))
        self.enterContext(patch.dict(os.environ, {k: str(self.folder) for k in ("TEMP", "TMP", "TMPDIR")}))
        self.enterContext(patch("tempfile.tempdir", str(self.folder)))

    def mock_chrome(self, *, colors=("red", "blue"), formats=("jpg", "png")):
        """Serve screenshots for mock_chrome.mjs and record CDP events in the workspace."""
        log = self.folder / "cdp.jsonl"
        self.enterContext(patch.dict(os.environ, {"ZK_CDP_TEST_LOG": str(log)}))
        self.enterContext(patch("zk_native.web_motion._RUNNER", ROOT / "tests/mock_render.mjs"))
        for color in colors:
            for ext in formats:
                ff("-f", "lavfi", "-i", f"color={color}:size=320x180", "-frames:v", 1, f"{color}.{ext}")
        return log
