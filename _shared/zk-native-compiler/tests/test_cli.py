"""Regression coverage for the four public commands and unambiguous preview modes."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

from zk_native import cli

if __package__:
    from ._support import Workspace, run_cli
else:
    from _support import Workspace, run_cli


class CommandTests(Workspace):
    def test_public_commands_and_defaults(self):
        with patch("zk_native.tts.synthesize", return_value={}) as synth:
            run_cli("tts")
            options = synth.call_args.kwargs
            self.assertEqual((options["script_path"], options["out_dir"]), (Path("口播稿.md"), Path("audio")))
            for key in ("voice", "speed", "tighten"):
                self.assertIsNone(options[key])
            run_cli("tts", "--speed", "1.2", "--no-tighten")
            self.assertEqual([synth.call_args.kwargs[k] for k in ("speed", "tighten")], [1.2, False])
        with patch("zk_native.build.build_episode", return_value={"ok": True}) as build:
            run_cli("build")
            build.assert_called_once_with(plan_path=Path("plan.json"), run_qa=True, force=False,
                                          workers=None, out_mp4=None, check_only=False)
            run_cli("build", "--force", "--no-qa", "--workers", 5, "--out", "交付/v2.mp4")
            build.assert_called_with(plan_path=Path("plan.json"), run_qa=False, force=True,
                                     workers=5, out_mp4=Path("交付/v2.mp4"), check_only=False)

    def test_removed_commands_and_flags_have_structured_fixes(self):
        for args in (["mix"], ["peek"], ["web-render"], ["qa"], ["build", "--only", "x"],
                     ["build", "--qa"], ["tts", "--text", "x"], ["tts", "--auth", "legacy"],
                     ["tts", "--project", "."], ["tts", "--single-call"], ["tts", "--keep-markdown"],
                     ["tts", "--voice-env", "x"], ["preview", "--port", "0"], ["preview", "--crf", "26"],
                     ["preview", "--clip", "act2"], ["preview", "--clip=act2"],
                     ["splice", "--base", "x", "--out", "y", "--audio", "z"]):
            with self.subTest(args=args), redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit) as error:
                cli.main(args)
            self.assertEqual(error.exception.code, 2)
            result = json.loads(stderr.getvalue())
            self.assertFalse(result["ok"])
            self.assertEqual(result["stage"], "cli")
            self.assertEqual(result["code"], "CLI_REMOVED_COMMAND" if len(args) == 1 else "CLI_REMOVED_FLAG")
            self.assertIn(result["field"], [arg.partition("=")[0] for arg in args])
            self.assertTrue(result["error"] and result["fix"])

    def test_argument_failures_are_json(self):
        for args in ([], ["bogus"], ["splice"], ["build", "--workers", "0"], ["build", "--verb"],
                     ["tts", "--speed", "fast"], ["preview", "--frame", "1", "--range", "1:2"]):
            with self.subTest(args=args), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as exc:
                cli.main(args)
            self.assertEqual(exc.exception.code, 2)
            result = json.loads(err.getvalue())
            self.assertEqual((result["ok"], result["stage"], result["code"]), (False, "cli", "CLI_ARGUMENT_ERROR"))
            self.assertTrue(result["error"] and result["fix"])

    def test_build_check_and_verbose_routing(self):
        pf = {"ok": True, "stage": "preflight", "issues": [], "warnings": ["提示"],
              "resolvedPlan": {"timestampsPath": Path("timestamps.json"), "plannedCutFrames": {9, 3},
                               "rawPlan": {"sfx": [{"at": float("inf")}]}}}
        with patch("zk_native.build.build_episode", return_value=pf) as build:
            checked = run_cli("build", "--check", "--plan", "sub/plan.json")
            self.assertTrue(build.call_args.kwargs["check_only"])
            self.assertEqual(build.call_args.kwargs["plan_path"], Path("sub/plan.json"))
            self.assertEqual(checked, {k: v for k, v in pf.items() if k != "resolvedPlan"})
            verbose = run_cli("build", "--check", "--verbose")
            self.assertEqual(verbose["resolvedPlan"], {"timestampsPath": "timestamps.json", "plannedCutFrames": [3, 9],
                                                       "rawPlan": {"sfx": [{"at": "inf"}]}})
            self.assertNotIn("verbose", build.call_args.kwargs)

    def test_build_summary_includes_all_warning_sources_and_verbose_keeps_detail(self):
        raw = {"ok": True, "stage": "build", "plan": "plan.json", "frames": 30, "elapsedSec": 3,
               "renderedClips": [{"index": 0, "cached": True, "warnings": []}], "covers": [],
               "warnings": ["render"], "preflightWarnings": ["preflight"],
               "allWarnings": ["preflight", "render", "mix", "qa"],
               "warningCounts": {"preflight": 1, "render": 1, "mix": 1, "qa": 1},
               "mix": {"output": "v1.mp4", "timeline": [{"index": 0}], "warnings": ["mix"],
                       "durationSec": 1, "contactSheet": "sheet.jpg"},
               "qaReport": "qa.json", "qa": {"ok": True, "warnings": ["qa"], "lumaSpikes": [{"frame": 14}]},
               "stateFile": "build-state.json"}
        with patch("zk_native.build.build_episode", return_value=raw) as build:
            summary = run_cli("build")
            self.assertNotIn("mix", summary)
            self.assertNotIn("lumaSpikes", summary["qa"])
            self.assertEqual(summary["qa"]["report"], "qa.json")
            self.assertEqual(summary["qa"]["warnings"], ["qa"])
            self.assertEqual(summary["warnings"], raw["allWarnings"])
            self.assertEqual(summary["warningCounts"], raw["warningCounts"])
            self.assertEqual(summary["renderedClips"], raw["renderedClips"])
            self.assertEqual((summary["output"], summary["contactSheet"]), ("v1.mp4", "sheet.jpg"))
            self.assertEqual(run_cli("build", "--verbose"), raw)
            self.assertNotIn("verbose", build.call_args.kwargs)

    def test_failed_build_summary_keeps_diagnostics_and_hides_unpublished_files(self):
        cases = [
            {"stage": "preflight", "issues": [{"code": "ASSET_MISSING"}], "truncatedCount": 2},
            {"stage": "build", "code": "BUILD_LOCKED", "issues": [{"code": "BUILD_LOCKED"}]},
            {"stage": "build", "qaReport": "qa.failed.json", "qa": {"ok": False, "decodeErrors": ["decode"]},
             "mix": {"output": ".zk-candidate-test.mp4", "contactSheet": ".zk-sheet-test.jpg"}},
        ]
        for failure in cases:
            raw = {"ok": False, "error": "failed", **failure}
            with self.subTest(failure=failure), patch("zk_native.build.build_episode", return_value=raw), \
                    redirect_stdout(StringIO()) as stdout, self.assertRaises(SystemExit) as exc:
                cli.main(["build"])
            self.assertEqual(exc.exception.code, 1)
            summary = json.loads(stdout.getvalue())
            self.assertIsNone(summary["output"])
            self.assertIsNone(summary["contactSheet"])
            for key in raw.keys() - {"qa", "mix"}:
                self.assertEqual(summary[key], raw[key])
            if "qa" in raw:
                self.assertEqual(summary["qa"]["report"], raw["qaReport"])
                self.assertEqual(summary["qa"]["decodeErrors"], ["decode"])

    def test_omitted_outputs_follow_inputs_but_explicit_paths_stay_cwd_relative(self):
        with patch("zk_native.tts.synthesize", return_value={}) as synth:
            run_cli("tts", "--script", "sub/口播稿.md")
            self.assertEqual(synth.call_args.kwargs["out_dir"], Path("sub/audio"))
            run_cli("tts", "--script", "sub/口播稿.md", "--out-dir", "audio")
            self.assertEqual(synth.call_args.kwargs["out_dir"], Path("audio"))
        with patch("zk_native.peek.peek", return_value={}) as peek:
            run_cli("preview", "--plan", "sub/plan.json", "--range", "0:1")
            self.assertEqual(peek.call_args.args[0], Path("sub/work/peek.mp4"))
            run_cli("preview", "--plan", "sub/plan.json", "--range", "0:1", "--out", "work/peek.mp4")
            self.assertEqual(peek.call_args.args[0], Path("work/peek.mp4"))
        with patch("zk_native.build.build_episode", return_value={"ok": True}) as build:
            run_cli("build", "--plan", "sub/plan.json", "--out", "v2.mp4")
            self.assertEqual(build.call_args.kwargs["out_mp4"], Path("v2.mp4"))

    def test_still_and_interval_protect_all_episode_paths_before_rendering(self):
        root = Path("sub")
        root.mkdir()
        config = {"clips": [{"html": "a.html", "out": "work/a.mp4", "frames": 30}, {"path": "media.png"}],
                  "cover": {"html": "cover.html", "out": "cover.png"}, "vo": "vo.wav", "subtitles": "sub.srt",
                  "sfx": [{"path": "fx.wav"}], "overlays": [{"path": "mark.png"}], "out": "master.mp4",
                  "qa": {"out": "report.json"}, "contactSheet": "sheet.png"}
        (root / "plan.json").write_text(json.dumps(config))
        with patch("zk_native.preview.web_motion.render_web_scene") as render, patch("zk_native.peek._prepare") as prepare:
            for target in ("plan.json", "a.html", "work/a.mp4", "media.png", "cover.html", "cover.png", "vo.wav",
                           "sub.srt", "fx.wav", "mark.png", "master.mp4", "report.json", "sheet.png", "build-state.json"):
                for mode in (["--frame", "0"], ["--range", "0:1"]):
                    with self.subTest(target=target, mode=mode), redirect_stderr(StringIO()) as err, \
                            self.assertRaises(SystemExit) as exc:
                        cli.main(["preview", "--plan", "sub/plan.json", *mode, "--out", str(root / target)])
                    self.assertEqual(exc.exception.code, 1)
                    self.assertIn("must not replace", json.loads(err.getvalue())["error"])
            render.assert_not_called()
            prepare.assert_not_called()

    def test_interactive_plan_and_explicit_html(self):
        for name in ("a", "act2"):
            Path(f"{name}.html").write_text("<script>window.renderFrame = f => f</script>")
        Path("plan.json").write_text(json.dumps({"fps": 25, "width": 640, "height": 360, "clips": [
            {"html": "a.html", "frames": 123}, {"html": "act2.html", "frames": 456}]}))
        info = run_cli("preview", "act2", "--once")
        self.assertEqual([info[k] for k in ("frames", "fps", "audioOffset", "width", "height")],
                         [456, 25, 123 / 25, 640, 360])
        info = run_cli("preview", "act2", "--once", "--total-frames", 10)
        self.assertEqual((info["frames"], info["audioOffset"]), (10, 123 / 25))
        info = run_cli("preview", "--html", "a.html", "--once", "--total-frames", 300)
        self.assertEqual((info["frames"], info["audioOffset"]), (300, 0.0))

    def test_single_png_uses_local_frame_and_cover_geometry(self):
        self.mock_chrome(colors=("red",), formats=("png",))
        for name, frame in (("act2", 320), ("front", 0), ("poster", 2)):
            Path(f"{name}.html").write_text(
                f"<script>window.renderFrame=f=>document.body.style.background=f==={frame}?'red':'bad'</script>")
        Path("plan.json").write_text(json.dumps({"width": 320, "height": 180, "clips": [
            {"html": "act2.html", "frames": 321}], "cover": [
            {"html": "front.html"}, {"html": "poster.html", "width": 800, "height": 800}]}))
        info = run_cli("preview", "act2", "--frame", 320)
        self.assertEqual((info["startFrame"], info["frames"], info["width"]), (320, 1, 320))
        self.assertEqual(Path("work/preview_act2_f320.png").read_bytes(), Path("red.png").read_bytes())
        info = run_cli("preview", "cover", "--frame", 0)
        self.assertEqual((info["width"], info["height"]), (1080, 1440))
        info = run_cli("preview", "poster", "--frame", 2)
        self.assertEqual((info["width"], info["height"]), (800, 800))
        info = run_cli("preview", "--html", "front.html", "--frame", 0, "--out", "still.png",
                       "--fps", 24, "--width", 640, "--height", 360)
        self.assertEqual((info["fps"], info["width"], info["height"]), (24, 640, 360))
        self.assertEqual(Path("still.png").read_bytes(), Path("red.png").read_bytes())

    def test_interval_routing(self):
        with patch("zk_native.peek.peek", return_value={}) as peek:
            run_cli("preview", "--frames", "2820:3060")
            peek.assert_called_once_with(Path("work/peek.mp4"), plan_path=Path("plan.json"), video=None,
                                         range_sec=None, frames="2820:3060", clip=None, pad=0, width=960,
                                         workers=None, no_subtitles=False)
            run_cli("preview", "act2", "--pad", 0, "--no-subtitles", "--workers", 2, "--width", 0)
            self.assertEqual([peek.call_args.kwargs[k] for k in ("clip", "pad", "no_subtitles", "workers", "width")],
                             ["act2", 0, True, 2, 0])
            run_cli("preview", "--video", "交付/v1.mp4", "--range", "94:102")
            self.assertIsNone(peek.call_args.kwargs["plan_path"])
            self.assertEqual(peek.call_args.kwargs["video"], Path("交付/v1.mp4"))
            self.assertEqual(peek.call_args.kwargs["range_sec"], "94:102")
            run_cli("preview", "--video", "交付/v1.mp4")
            self.assertIsNone(peek.call_args.kwargs["range_sec"])

    def test_video_rejects_plan_only_flags_before_probing(self):
        for args in (["--workers", "2"], ["--no-subtitles"]):
            with self.subTest(args=args), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as exc:
                cli.main(["preview", "--video", "missing.mp4", "--range", "1:2", *args])
            self.assertEqual(exc.exception.code, 1)
            result = json.loads(err.getvalue())
            self.assertEqual((result["ok"], result["stage"]), (False, "preview"))
            self.assertTrue(result["code"])
            message = result["error"]
            self.assertIn("--video", message)
            self.assertIn(args[0], message)

    def test_ambiguous_modes_fail_before_rendering(self):
        for options in ("--html a.html --frames 300", "act2 --frames 300", "--frame -1", "--frame 2 --range 1:2",
                        "--frame 2 --video x.mp4", "--frames 2:3 --html x.html", "--pad 1",
                        "--frame 1 --once", "--range 1:2 --audio vo.wav", "--html x.html --frames -2",
                        "--video x.mp4 --plan plan.json", "--frames 1:2 --total-frames 300",
                        "--frames 1:2 act2", "--out x.mp4", "--fram 100"):
            with self.subTest(options=options), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as exc:
                cli.main(["preview", *options.split()])
            self.assertNotEqual(exc.exception.code, 0)
            self.assertNotIn("No such file", err.getvalue())
