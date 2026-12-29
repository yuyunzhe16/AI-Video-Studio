"""Exercise the real renderer and scene server with an offline CDP process."""
import json
import os
from pathlib import Path
import subprocess

if __package__:
    from ._support import MOCK_CHROME, ROOT, Workspace, ff
else:
    from _support import MOCK_CHROME, ROOT, Workspace, ff


class ChromeLaunchTests(Workspace):
    def render(self, failure="", no_pipes=""):
        renderer = ROOT / "zk_native/assets/web_render.mjs"
        Path("chrome.exe").touch()  # Exercise a relative ZK_CHROME_BIN.
        log = self.folder / "launch.jsonl"
        log.write_text("")
        Path("result.png").unlink(missing_ok=True)
        env = dict(os.environ, ZK_CDP_TEST_LOG=str(log), ZK_CDP_RETRY=failure,
                   ZK_CDP_NO_PIPES=no_pipes)
        config = dict(htmlPath="scene.html", outPath="result.png", chromePath="./chrome.exe",
                      still=True, width=32, height=18)
        proc = subprocess.run(["node", "--import", MOCK_CHROME, str(renderer)],
                              input=json.dumps(config), env=env, capture_output=True,
                              text=True, encoding="utf-8", timeout=20)
        return proc, [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def test_scene_load_error_does_not_retry(self):
        Path("scene.html").write_text("<script>throw Error('invalid scene')</script>")
        proc, events = self.render()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("invalid scene", proc.stderr)
        self.assertEqual(sum(e["event"] == "launch" for e in events), 1)
        self.assertFalse(Path("result.png").exists())

    def test_gpu_exit_falls_back_to_software_in_isolated_cwd(self):
        Path("scene.html").write_text(
            "<script>window.renderFrame = f => document.body.style.background = 'blue'</script>")
        ff("-f", "lavfi", "-i", "color=blue:size=32x18", "-frames:v", 1, "blue.png")
        software = {"--disable-gpu", "--use-gl=angle", "--use-angle=swiftshader"}
        common = {"--log-level=3", "--disable-gpu-shader-disk-cache", "--disable-crash-reporter",
                  "--no-crash-upload", "--metrics-recording-only", "--window-size=32,18",
                  "--force-device-scale-factor=1", "--disable-background-timer-throttling"}
        for failure, no_pipes in (("gpu", ""), ("gpu", "1"), ("gpu-page", ""), ("exit-page", "1")):
            with self.subTest(failure=failure, no_pipes=bool(no_pipes)):
                proc, events = self.render(failure, no_pipes)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("SwiftShader", str(json.loads(proc.stdout)["warnings"]))
                self.assertEqual(sum(e["event"] == "page" for e in events), 2 if "page" in failure else 1)
                calls = [e["value"] for e in events if e["event"] == "spawn"]
                self.assertEqual(len(calls), 4 if no_pipes else 2)
                root = Path(calls[0]["cwd"])
                self.assertEqual(root.parent, self.folder)
                self.assertTrue(root.name.startswith("zk-web-render-"))
                for i, call in enumerate(calls):
                    self.assertEqual(Path(call["file"]), self.folder / "chrome.exe")
                    self.assertEqual(Path(call["cwd"]), root)
                    attempt = i // 2 if no_pipes else i
                    args = set(call["args"])
                    self.assertIn(f"--user-data-dir={root / f'profile-{attempt}'}", args)
                    self.assertTrue(common <= args)
                    self.assertEqual(args & software, software if attempt else set())
                self.assertEqual(Path("result.png").read_bytes(), Path("blue.png").read_bytes())
                self.assertFalse(Path("debug.log").exists())
                self.assertFalse(root.exists())
