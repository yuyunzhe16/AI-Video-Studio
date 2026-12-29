"""Read-only plan checks, shared subtitle parsing and build publication contracts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event
from unittest.mock import patch

from zk_native import build, mix, preflight, qa, tts, web_motion
from zk_native.timeline import resolve_plan_timeline

if __package__:
    from ._support import Workspace, run_cli
else:
    from _support import Workspace, run_cli


class PreflightTests(Workspace):
    def setUp(self):
        super().setUp()
        self.plan = Path("plan.json")
        self.clip = {"html": "scene.html", "frames": 30}
        Path("scene.html").write_text("<body></body>")

    def write_plan(self, **fields):
        data = {"clips": [self.clip], **fields}
        self.plan.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def check(self, **fields):
        self.write_plan(**fields)
        return preflight.preflight_plan(self.plan, check_tools=False)

    def assert_issue(self, result, code):
        self.assertFalse(result["ok"])
        self.assertEqual(result["stage"], "preflight")
        self.assertTrue(result["error"])
        self.assertIn(code, [issue["code"] for issue in result["issues"]])
        issue = next(i for i in result["issues"] if i["code"] == code)
        self.assertEqual(issue["severity"], "error")
        self.assertTrue(issue["message"] and issue["file"] and issue["fix"])
        return issue

    def test_build_check_and_failed_gate_never_render_or_write(self):
        self.write_plan(cover={"html": "scene.html"}, contactSheet="sheet.png")
        before = set(self.folder.rglob("*"))
        with patch.object(build, "render_web_scene") as render, patch.object(build, "mix_video") as mux:
            result = run_cli("build", "--check")
            self.assertTrue(result["ok"])
            self.assertEqual((result["stage"], result["clips"], result["covers"], result["totalFrames"]),
                             ("preflight", 1, 1, 30))
            self.assertEqual(set(self.folder.rglob("*")), before)
            self.write_plan(qa={"contactSheet": "sheet.png"})
            result = build.build_episode(run_qa=False, force=True)
            self.assert_issue(result, "PLAN_FIELD_MOVED")
            self.assertEqual((result["renderedClips"], result["covers"], result["mix"], result["qa"]),
                             ([], [], None, None))
            render.assert_not_called()
            mux.assert_not_called()
        self.assertEqual(set(self.folder.rglob("*")), before)

    def test_json_root_types_and_cover_only_plan(self):
        for source, code in (("{", "PLAN_INVALID_JSON"), ("[]", "PLAN_INVALID_ROOT"), ("{}", "PLAN_NO_CLIPS")):
            with self.subTest(source=source):
                self.plan.write_text(source)
                self.assert_issue(preflight.preflight_plan(self.plan, check_tools=False), code)
                with self.assertRaises(ValueError):
                    resolve_plan_timeline(self.plan)
        self.assert_issue(self.check(clips=[], cover={"html": "scene.html"}), "PLAN_NO_CLIPS")
        self.assertEqual(len(resolve_plan_timeline(self.plan)["covers"]), 1)
        for fields in ({"clips": {}}, {"qa": []}, {"workers": True}, {"crf": 0},
                       {"clips": [{**self.clip, "allowMissing": "false"}]},
                       {"cover": {"html": "scene.html", "allowMissing": 1}},
                       {"clips": [{**self.clip, "path": "second.mp4"}]},
                       {"clips": [{**self.clip, "captureFormat": "webp"}]},
                       {"clips": [{**self.clip, "workers": 1.5}]}, {"cover": {"html": "scene.html", "crf": True}}):
            with self.subTest(fields=fields):
                self.assert_issue(self.check(**fields), "PLAN_INVALID_FIELD")
                with self.assertRaises(ValueError):
                    resolve_plan_timeline(self.plan)

    def test_moved_field_reports_exact_line_and_unknown_fields_are_warnings(self):
        result = self.check(contactSheet="sheet.png", qa={"contactSheet": "legacy.png"})
        issue = self.assert_issue(result, "PLAN_FIELD_MOVED")
        self.assertEqual((issue["field"], issue["expected"]), ("qa.contactSheet", "contactSheet"))
        self.assertIn("legacy.png", self.plan.read_text(encoding="utf-8").splitlines()[issue["line"] - 1])
        self.assertEqual(issue["fix"], "将 qa.contactSheet 移至 plan.json 顶层 contactSheet。")
        result = self.check(unused=True, qa={"extra": 1})
        self.assertTrue(result["ok"])
        self.assertEqual({(i["field"], i["code"], i["severity"]) for i in result["warningIssues"]},
                         {(field, "PLAN_UNKNOWN_FIELD", "warning") for field in ("unused", "qa.extra")})
        self.assertEqual(result["warnings"], [i["message"] for i in result["warningIssues"]])

    def test_declared_assets_and_ass_dialogue(self):
        Path("empty.wav").touch()
        result = self.check(clips=[{"html": "absent.html", "frames": 30}], vo="empty.wav",
                            cover={"html": "absent-cover.html"}, sfx=[{"path": "missing.wav"}])
        self.assertEqual({i["field"] for i in result["issues"] if i["code"] == "ASSET_MISSING"},
                         {"clips[0].html", "cover.html", "sfx[0].path"})
        self.assertEqual(self.assert_issue(result, "ASSET_EMPTY")["field"], "vo")
        with patch("zk_native.timeline.probe") as probe:
            self.assert_issue(self.check(clips=["missing.mp4"]), "ASSET_MISSING")
            probe.assert_not_called()
        subs = Path("subtitle.ass")
        subs.write_text("[Events]\n; Dialogue: commented")
        self.assert_issue(self.check(subtitles=subs.name), "ASS_EMPTY")
        subs.write_text("[Events]\nDialogue: 0,0:00:00.00,0:00:00.90,Default,,0,0,0,,OK")
        self.assertTrue(self.check(subtitles=subs.name)["ok"])
        Path("empty.srt").touch()
        result = self.check(subtitles="empty.srt")
        self.assert_issue(result, "ASSET_EMPTY")
        self.assert_issue(result, "SRT_EMPTY")

    def test_output_collisions_and_work_cache_inputs(self):
        for fields in ({"out": "scene.html"}, {"out": "build-state.json"}, {"contactSheet": "work/qa.json"},
                       {"cover": {"html": "scene.html", "out": "work/scene.mp4"}},
                       {"clips": [{**self.clip, "out": "a.mp4"}, {**self.clip, "out": "a.mp4"}]},
                       {"qa": {"out": "work/.build-cache/scene.json"}},
                       {"qa": {"out": self.folder.anchor}}, {"out": "work/qa.failed.json"},
                       {"qa": {"out": "plan.json"}}):
            with self.subTest(fields=fields):
                self.assert_issue(self.check(**fields), "PATH_COLLISION")
        self.write_plan()
        self.assert_issue(preflight.preflight_plan(self.plan, out_mp4="scene.html", check_tools=False),
                          "PATH_COLLISION")
        self.write_plan(out="accepted.mp4", clips=[{**self.clip, "out": "accepted.mp4"}])
        self.assert_issue(preflight.preflight_plan(self.plan, out_mp4="v2.mp4", check_tools=False), "PATH_COLLISION")
        Path("cache").mkdir()
        Path("cache/input.png").write_bytes(b"picture")
        for fields in ({"clips": ["cache/input.png"]}, {"overlays": [{"path": "cache/input.png"}]},
                       {"sfx": [{"path": "cache/input.png"}]}, {"vo": "cache/input.png"},
                       {"subtitles": "cache/input.png"}):
            with self.subTest(fields=fields):
                self.assert_issue(self.check(workDir="cache", **fields), "ASSET_IN_WORKDIR")

    def test_plan_and_preview_preserve_storyboard_and_word_timing(self):
        Path("audio").mkdir()
        Path("audio/vo.wav").write_bytes(b"vo")
        for name in ("视觉编排表.md", "audio/vo-align.txt"):
            with self.subTest(file=name):
                Path(name).write_bytes(b"original")
                self.assert_issue(self.check(qa={"out": name}), "PATH_COLLISION")
                self.write_plan()
                plan = resolve_plan_timeline(self.plan)
                self.assertIn(Path(name).resolve(), preflight.protected_plan_paths(plan, self.plan))

    def test_html_must_share_the_plan_frame_clock(self):
        result = self.check(clips=[{**self.clip, "fps": 24}])
        self.assertEqual(self.assert_issue(result, "PLAN_INVALID_FIELD")["field"], "clips[0].fps")
        with self.assertRaisesRegex(ValueError, "fps"):
            resolve_plan_timeline(self.plan)
        self.assertTrue(self.check(fps=24, clips=[{**self.clip, "fps": 24}])["ok"])

    def test_decoded_frames_are_checked_even_without_narration(self):
        self.write_plan(vo=None, subtitles=None)
        plan = resolve_plan_timeline(self.plan)
        self.assertIsNone(qa.frame_error(plan, 30))
        self.assertIn("decoded=29", qa.frame_error(plan, 29))

    def test_narrated_episode_defaults_and_explicit_opt_out(self):
        Path("口播稿.md").write_text("正文", encoding="utf-8")
        self.assert_issue(self.check(), "MISSING_DEFAULT_VO")
        self.assertTrue(self.check(vo=None)["ok"])
        Path("audio").mkdir()
        Path("audio/vo.wav").write_bytes(b"vo")
        result = self.check()
        self.assert_issue(result, "MISSING_TIMESTAMPS")
        self.assert_issue(result, "MISSING_DEFAULT_SUBTITLES")
        Path("audio/timestamps.json").write_text('{"fps":30,"totalFrames":30}')
        self.assertTrue(self.check(subtitles=None)["ok"])
        Path("audio/subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\n正文", encoding="utf-8")
        plan = self.check()["resolvedPlan"]
        self.assertFalse(plan["explicitVo"] or plan["explicitSubtitles"])
        self.assertNotIn("vo", plan["rawPlan"])
        self.assertTrue(plan["vo"] and plan["subtitles"])

    def test_timestamps_closure_fps_and_fingerprints(self):
        script, voice, ts = Path("口播稿.md"), Path("narration.wav"), Path("timestamps.json")
        script.write_bytes("# 标题\r\n\r\n正文。\r\n".encode())
        voice.write_bytes(b"original narration")
        fields = dict(vo=voice.name, subtitles=None)
        ts.write_text("{")
        self.assert_issue(self.check(**fields), "TIMESTAMPS_INVALID")
        for incomplete in ({}, {"totalFrames": 30}, {"fps": 30}):
            ts.write_text(json.dumps(incomplete))
            self.assert_issue(self.check(**fields), "TIMESTAMPS_INVALID")
        ts.write_text('{"fps":24,"totalFrames":35}')
        result = self.check(**fields)
        self.assert_issue(result, "TIMESTAMPS_FPS_MISMATCH")
        issue = self.assert_issue(result, "TIMELINE_MISMATCH")
        self.assertEqual((issue["expectedFrames"], issue["actualFrames"], issue["deltaFrames"]), (35, 30, -5))
        self.assertIn("fps", qa.frame_error(resolve_plan_timeline(self.plan)))
        digest = hashlib.sha256(tts.read_script(script).replace("\r\n", "\n").strip().encode()).hexdigest()
        ts.write_text(json.dumps({"fps": 30, "totalFrames": 30, "scriptSha256": digest,
                                  "audioSha256": hashlib.sha256(voice.read_bytes()).hexdigest()}))
        self.assertEqual(self.check(**fields)["warnings"], [])
        script.write_text("稿件已经修改。", encoding="utf-8")
        voice.write_bytes(b"changed")
        result = self.check(**fields)
        self.assertTrue(result["ok"])
        self.assertEqual({i["code"] for i in result["warningIssues"]},
                         {"SCRIPT_AUDIO_MISMATCH", "AUDIO_HASH_MISMATCH"})

    def test_bad_subtitles_block_both_preflight_and_ass_conversion(self):
        srt, ass = Path("test.srt"), Path("test.ass")
        good = "1\n00:00:00,000 --> 00:00:00,500\n正文"
        for text, code in (("\n", "SRT_EMPTY"), (good + "\n\n2\n残缺", "SRT_BAD_BLOCK"),
                           ("1\n00:00:00,000 --> 00:00:00,300", "SRT_BAD_BLOCK"),
                           (good.replace("00:00:00,000", "bad"), "SRT_BAD_TIMESTAMP"),
                           (good.replace("00:00:00,000", "00:60:00,000"), "SRT_BAD_TIMESTAMP"),
                           (good.replace("00:00:00,500", "00:00:60,500"), "SRT_BAD_TIMESTAMP"),
                           (good.replace(",000", ",600"), "SRT_NONPOSITIVE_DURATION"),
                           (good + "\n\n2\n00:00:00,498 --> 00:00:00,800\n后句", "SRT_OVERLAP"),
                           (good.replace("00:00:00,500", "00:00:01,151"), "SRT_EXCEEDS_TIMELINE")):
            with self.subTest(text=text, code=code):
                srt.write_text(text, encoding="utf-8")
                issue = self.assert_issue(self.check(subtitles=srt.name), code)
                self.assertGreater(issue["line"], 0)
                with self.assertRaises(ValueError) as raised:
                    mix._srt_to_ass(srt, ass, 320, 180, total_duration_sec=1)
                self.assertEqual(str(raised.exception), issue["message"])
                self.assertFalse(ass.exists())

    def test_subtitle_soft_limits_multiline_and_rounding(self):
        srt = Path("test.srt")
        srt.write_text("1\n00:00:00,0 --> 00:00:00.10\n好\n\n2\n00:00:00,099 --> 00:03:13,067\n，开头\n"
                       + "长" * 23, encoding="utf-8-sig")
        result = self.check(clips=[{**self.clip, "frames": 5792}], subtitles=srt.name)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual({i["code"] for i in result["warningIssues"]},
                         {"SRT_SINGLE_CHAR", "SRT_OVERLONG", "SRT_VERY_SHORT", "SRT_LEADING_PUNCT"})
        cues, errors, _ = preflight.parse_srt(srt, total_duration_sec=5792 / 30)
        self.assertFalse(errors)
        self.assertEqual(cues[0], {"index": 1, "startSec": 0.0, "endSec": 0.1, "startAss": "0:00:00.00",
                                   "endAss": "0:00:00.10", "text": "好"})
        self.assertEqual(cues[1]["endSec"], 193.067)
        mix._srt_to_ass(srt, Path("test.ass"), 320, 180)
        self.assertIn(r"开头\N长", Path("test.ass").read_text(encoding="utf-8-sig"))

    def test_parameter_limits_and_warning_thresholds(self):
        Path("source.bin").write_bytes(b"media")
        for group, key, value in (("sfx", "at", -1), ("sfx", "at", float("inf")), ("sfx", "volumeDb", float("nan")),
                                  ("overlays", "start", -1), ("overlays", "opacity", 1.01), ("overlays", "fadeIn", -1),
                                  ("overlays", "fadeOut", -1), ("overlays", "duration", 0),
                                  ("overlays", "width", True), ("overlays", "height", 1.5)):
            with self.subTest(group=group, key=key, value=value):
                result = self.check(**{group: [{"path": "source.bin", key: value}]})
                self.assertEqual(self.assert_issue(result, "PLAN_INVALID_FIELD")["field"], f"{group}[0].{key}")
        result = self.check(sfx=[{"path": "source.bin", "volumeDb": v} for v in (-6, -5.9)],
                            cover={"html": "scene.html", "width": 800, "height": 800})
        self.assertTrue(result["ok"])
        self.assertEqual({i["code"] for i in result["warningIssues"]}, {"SFX_HIGH_VOLUME", "COVER_ASPECT_NON_3_4"})
        self.assertEqual(len(result["warnings"]), 2)

    def test_external_assets_legacy_sfx_and_folding(self):
        legacy = "../_SHARED/Motion-Refs/VIDEO-Shotcraft/template/public/AUDIO/"
        result = self.check(sfx=[{"path": f"{legacy}{i}.wav"} for i in range(33)])
        issue = self.assert_issue(result, "ASSET_LEGACY_SFX")
        self.assertEqual((len(result["issues"]), issue["count"]), (1, 33))
        self.assertTrue(1 <= len(issue["examples"]) <= 3)
        self.assertIn("ATTRIBUTION.md", issue["fix"])
        issue = self.assert_issue(self.check(sfx=[{"path": "../_shared/sfx/hit.wav"}]), "ASSET_OUTSIDE_EPISODE")
        self.assertIn("sources/sfx/", issue["fix"])
        for fields in ({"clips": [{"html": "../scene.html", "frames": 1}]}, {"clips": ["../still.png"]},
                       {"cover": {"html": "../cover.html"}}, {"overlays": [{"path": "../overlay.png"}]},
                       {"vo": "../vo.wav"}, {"subtitles": "../subs.srt"}):
            with self.subTest(fields=fields):
                self.assert_issue(self.check(**fields), "ASSET_OUTSIDE_EPISODE")

    def test_tool_requirements_and_error_limit(self):
        with patch.object(preflight, "find_ffmpeg", side_effect=FileNotFoundError), \
             patch.object(preflight, "find_ffprobe", return_value=None), \
             patch.object(preflight, "find_chrome", side_effect=RuntimeError), \
             patch.object(preflight.shutil, "which", return_value=None):
            self.assertTrue(self.check()["ok"])
            result = preflight.preflight_plan(self.plan)
            self.assertEqual({i["field"] for i in result["issues"] if i["code"] == "TOOL_MISSING"},
                             {"ffmpeg", "ffprobe", "node", "chrome"})
            Path("still.png").write_bytes(b"image")
            self.write_plan(clips=["still.png"])
            self.assertEqual({i["field"] for i in preflight.preflight_plan(self.plan)["issues"]}, {"ffmpeg", "ffprobe"})
        result = self.check(sfx=[{"path": "still.png", "at": -1} for _ in range(17)])
        self.assertEqual((len(result["issues"]), result["truncatedCount"]), (12, 5))

    def test_node_diagnostic_drops_source_excerpt_and_stack(self):
        error = "Error: Missing local asset(s): /project/photo.png"
        log = f"file:///renderer.mjs:97\n   throw new Error(message);\n   ^\n\n{error}\n    at render\nNode.js v22"
        self.assertEqual(web_motion._render_error(log), error)
        self.assertEqual(web_motion._render_error("node:events:99\nPage crashed\n    at render"), "Page crashed")


class PublicationTests(Workspace):
    """Exercise the real lock, cache and publish operations without invoking encoders."""

    def setUp(self):
        super().setUp()
        self.plan = Path("plan.json")
        self.master = self.folder / "交付/v1.mp4"
        self.cover = self.master.with_name("front.png")
        self.sheet = self.folder / "work/sheet.jpg"
        self.report = self.folder / "work/qa.json"
        self.lock = self.folder / "work/.zk-build.lock"
        self.state = self.folder / "build-state.json"
        self.config = {
            "clips": [{"html": "scene.html", "frames": 30, "allowMissing": True}],
            "cover": {"html": "cover.html", "out": "交付/front.png", "allowMissing": True},
            "contactSheet": "work/sheet.jpg",
        }
        self.plan.write_text(json.dumps(self.config), encoding="utf-8")
        for html in ("scene.html", "cover.html"):
            Path(html).write_text("<body>original</body>")
        self.content = b"first"
        self.missing = []
        self.render = self.enterContext(patch.object(build, "render_web_scene", side_effect=self.render_scene))
        self.mux = self.enterContext(patch.object(build, "mix_video", side_effect=self.assemble))
        self.qa = self.enterContext(patch.object(build, "qa_video", side_effect=self.inspect))

    def render_scene(self, html, dest, **options):
        self.assertIs(options["allow_missing"], True)
        if options.get("still"):
            self.assertEqual(dest.parent, self.cover.parent)
            self.assertRegex(dest.name, r"^\.zk-cover-.+\.png$")
        dest.write_bytes(self.content + html.name.encode())
        return {"renderer": self.renderer, "missingAssets": self.missing, "warnings": ["render warning"]}

    def assemble(self, dest, *, plan):
        sheet = Path(plan["contactSheet"])
        self.assertEqual(sheet.parent, self.sheet.parent)
        self.assertRegex(sheet.name, r"^\.zk-sheet-.+\.jpg$")
        sheet.write_bytes(self.content + b" sheet")
        dest.write_bytes(self.content)
        return {"output": str(dest), "contactSheet": str(sheet), "warnings": ["mix warning"]}

    def inspect(self, dest, *, plan):
        self.assertEqual(plan["contactSheet"], str(self.sheet))
        return {"ok": True, "video": str(dest), "warnings": ["qa warning"],
                "audio": {"integratedLufs": -14.1, "truePeakDbtp": -1.2, "maxVolumeDb": -3.2}}

    def assert_clean(self):
        self.assertEqual(list(self.folder.rglob(".zk-*")), [])

    def test_replaced_cover_and_clip_do_not_inherit_renderer_record(self):
        first = build.build_episode()
        for key, other in (("covers", "renderedClips"), ("renderedClips", "covers")):
            dest = Path(first[key][0]["output"])
            dest.write_bytes(b"x" * dest.stat().st_size)
            result = build.build_episode()
            self.assertFalse(result[key][0]["cached"])
            self.assertTrue(result[other][0]["cached"])
        with patch.object(self, "renderer", dict(self.renderer, launch="swiftshader")):
            retry = build.build_episode(force=True)
            self.assertEqual(retry["renderers"], [self.renderer])
        default = build.build_episode()
        self.assertFalse(any(r["cached"] for r in default["covers"] + default["renderedClips"]))

    def test_missing_assets_invalidate_both_old_stamps_and_never_create_new_ones(self):
        self.assertTrue(build.build_episode()["ok"])
        stamps = list(Path("work/.build-cache").glob("*.json"))
        self.assertEqual(len(stamps), 2)
        self.missing = ["/project/sources/missing.png"]
        for force in (True, False):
            result = build.build_episode(force=force, run_qa=False)
            self.assertTrue(result["ok"])
            for record in result["renderedClips"] + result["covers"]:
                self.assertFalse(record["cached"])
                self.assertEqual(record["missingAssets"], self.missing)
                self.assertIn(self.missing[0], str(record["warnings"]))
            self.assertIn(self.missing[0], str(result["warnings"]))
            self.assertFalse(any(stamp.exists() for stamp in stamps))
        self.missing = []
        self.assertTrue(build.build_episode()["ok"])
        self.assertTrue(all(stamp.exists() for stamp in stamps))
        self.assertTrue(build.build_episode()["covers"][0]["cached"])
        self.assert_clean()

    def test_failed_qa_keeps_previous_set_and_cover_stamp_then_retries(self):
        first = build.build_episode()
        self.assertEqual(first["mix"]["contactSheet"], str(self.sheet))
        self.assertEqual(first["qaReport"], str(self.report))
        stamp = next(Path("work/.build-cache").glob("cover_*.json"))
        before = {p: p.read_bytes() for p in (self.master, self.cover, self.sheet, self.report, self.state, stamp)}
        self.content = b"changed"
        Path("cover.html").write_text("<body>changed</body>")
        failure = {"ok": False, "warnings": ["qa warning"], "errors": ["wrong frame count"]}
        for mode in ("default", "swiftshader"):
            with self.subTest(mode=mode), patch.object(build, "qa_video", return_value=failure), \
                    patch.object(self, "renderer", dict(self.renderer, launch=mode)):
                result = build.build_episode()
                self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertFalse(result["ok"])
        self.assertEqual(result["stage"], "build")
        self.assertEqual(result["qaReport"], str(self.report.with_name("qa.failed.json")))
        self.assertEqual(json.loads(Path(result["qaReport"]).read_text(encoding="utf-8")), failure)
        self.assert_clean()
        retry = build.build_episode()
        self.assertFalse(retry["covers"][0]["cached"])
        self.assertEqual(self.cover.read_bytes(), b"changedcover.html")
        self.assertEqual(self.master.read_bytes(), self.content)
        self.assertEqual(self.sheet.read_bytes(), b"changed sheet")
        self.assertNotEqual(stamp.read_bytes(), before[stamp])
        self.assert_clean()

    def test_state_preserves_acceptance_but_review_follows_candidate_and_hash(self):
        Path("口播稿.md").write_text("# **正文**\n", encoding="utf-8")
        Path("audio").mkdir()
        Path("audio/vo.wav").write_bytes(b"voice")
        Path("audio/timestamps.json").write_text('{"fps":30,"totalFrames":30}')
        self.plan.write_text(json.dumps(dict(self.config, subtitles=None, extra=True)))
        result = build.build_episode()
        self.assertEqual(result["warningCounts"], {"preflight": 1, "render": 2, "mix": 1, "qa": 1})
        self.assertEqual(result["allWarnings"], result["preflightWarnings"] + result["warnings"]
                         + ["mix warning", "qa warning"])
        self.assertEqual(result["stateFile"], str(self.state))
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(datetime.fromisoformat(state["updatedAt"]).utcoffset(), timedelta(0))
        self.assertEqual((state["version"], state["plan"], state["frames"], state["durationSec"]), (1, "plan.json", 30, 1))
        self.assertEqual(state["planSha256"], hashlib.sha256(self.plan.read_bytes()).hexdigest())
        self.assertEqual(state["scriptSha256"], hashlib.sha256(tts.read_script(Path("口播稿.md")).encode()).hexdigest())
        self.assertEqual(state["audioSha256"], hashlib.sha256(b"voice").hexdigest())
        self.assertEqual(state["candidateSha256"], hashlib.sha256(self.content).hexdigest())
        self.assertEqual(state["covers"], ["交付/front.png"])
        self.assertEqual(state["qa"]["status"], "passed")
        self.assertEqual(state["qa"]["report"], "work/qa.json")
        self.assertEqual(state["qa"]["audio"], {"integratedLufs": -14.1, "truePeakDbtp": -1.2})
        self.assertEqual(state["qa"]["warningDetails"], result["allWarnings"])
        self.assertEqual(state["qa"]["warnings"], len(result["allWarnings"]))
        self.assertEqual(state["humanReview"], "pending")
        for changed, name, expected in ((False, "v1", "reviewed"), (True, "v1", "pending"), (False, "v2", "pending")):
            with self.subTest(content_changed=changed, version=name):
                state.update(acceptedVersion="v0", archive={"ready": False}, humanReview="reviewed")
                self.state.write_text(json.dumps(state), encoding="utf-8")
                if changed:
                    self.content = b"revision"
                self.assertTrue(build.build_episode(out_mp4=f"交付/{name}.mp4", run_qa=False)["ok"])
                state = json.loads(self.state.read_text(encoding="utf-8"))
                self.assertEqual((state["acceptedVersion"], state["archive"]), ("v0", {"ready": False}))
                self.assertEqual((state["humanReview"], state["candidate"]), (expected, f"交付/{name}.mp4"))
                self.assertEqual((state["qa"]["status"], state["qa"]["report"]), ("skipped", None))
        self.assert_clean()

    def test_publication_error_rolls_back_prior_replacements_and_new_files(self):
        self.assertTrue(build.build_episode()["ok"])
        stamp = next(Path("work/.build-cache").glob("cover_*.json"))
        before = {p: p.read_bytes() for p in (self.master, self.cover, self.sheet, self.report, self.state, stamp)}
        self.content = b"replacement"
        Path("cover.html").write_text("<body>revision</body>")
        replace = Path.replace

        def deny_state_write(src, dest):
            if dest == self.state:
                raise PermissionError("sharing violation")
            return replace(src, dest)

        for out, missing in ((None, []), ("交付/v2.mp4", ["missing.png"])):
            with self.subTest(out=out), patch.object(Path, "replace", deny_state_write), \
                    patch.object(self, "missing", missing):
                with self.assertRaisesRegex(PermissionError, "sharing violation"):
                    build.build_episode(out_mp4=out)
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertFalse(Path("交付/v2.mp4").exists())
                self.assert_clean()

    def test_live_lock_rejects_concurrent_build_and_releases_after_success(self):
        started, resume = Event(), Event()

        def hold(dest, *, plan):
            started.set()
            self.assertTrue(resume.wait(10))
            return self.assemble(dest, plan=plan)

        self.mux.side_effect = hold
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(build.build_episode)
            try:
                self.assertTrue(started.wait(10))
                self.assertEqual(int(self.lock.read_text()), os.getpid())
                self.assertTrue(build.build_episode(check_only=True)["ok"])
                second = build.build_episode()
                self.assertFalse(second["ok"])
                self.assertEqual(second["issues"][0]["code"], "BUILD_LOCKED")
                self.assertEqual(int(self.lock.read_text()), os.getpid())
                self.assertEqual(self.mux.call_count, 1)
            finally:
                resume.set()
            self.assertTrue(first.result(timeout=10)["ok"])
        self.assert_clean()
        work = self.lock.parent.resolve()
        self.assertEqual(work, self.folder / "work")
        shutil.rmtree(work)

    def test_dead_pid_reclaimed_and_exceptions_leave_no_lock_or_temporaries(self):
        self.lock.parent.mkdir()
        with subprocess.Popen([sys.executable, "-B", "-c", "input()"], stdin=subprocess.PIPE) as child:
            self.lock.write_text(str(child.pid))
            try:
                self.assertEqual(build.build_episode()["code"], "BUILD_LOCKED")
                self.render.assert_not_called()
            finally:
                child.stdin.write(b"\n")
                child.stdin.close()
            child.wait(timeout=10)
        self.qa.side_effect = RuntimeError("interrupted")
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            build.build_episode()
        self.assert_clean()
        self.assertFalse(any(p.exists() for p in (self.master, self.cover, self.sheet, self.report, self.state)))
        self.assertFalse(list(Path("work/.build-cache").glob("cover_*.json")))
        self.assertTrue(build.build_episode(run_qa=False)["ok"])
        self.assert_clean()
