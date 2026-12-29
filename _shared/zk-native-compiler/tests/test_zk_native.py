"""Offline regression tests. Fixtures and rendered media live under this checkout."""
import io
import json
import os
from pathlib import Path
import socket
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener

import numpy as np

from zk_native import mix, preview, tts, web_motion
from zk_native.qa import qa_video

if __package__:
    from ._support import ROOT, Workspace, ff, movie, needs_mock_chrome, probe, run_cli, tone
else:
    from _support import ROOT, Workspace, ff, movie, needs_mock_chrome, probe, run_cli, tone


class SpeechTests(Workspace):
    def setUp(self):
        super().setUp()
        self.env = {}
        self.enterContext(patch.object(tts, "LOCAL_VOICE_CFG", self.folder / "absent.local.json"))
        self.enterContext(patch.object(tts, "os", SimpleNamespace(environ=self.env)))
        self.enterContext(patch.object(Path, "home", return_value=self.folder))
        self.enterContext(patch.object(tts, "urlopen", side_effect=AssertionError("Network forbidden")))
        self.fake = self.folder / "dummy.env"
        self.fake.write_text("DOUBAO_APP_ID=dummy\nDOUBAO_ACCESS_TOKEN=fake\n")
        self.env["AI_VIDEO_VOICE_ENV"] = str(self.fake)

    def test_shared_voice_defaults(self):
        for name in ("liufei", "dayi"):
            settings, _ = tts._load_creds(name)
            self.assertNotIn("direction", settings)
            self.assertNotIn("model", settings)
            self.assertNotIn("voices", settings)
        settings, _ = tts._load_creds("qinqienv")
        self.assertEqual(settings, {**tts._load_creds("liufei")[0], "direction": tts._QINQIENV_DIRECTION})
        self.assertEqual((settings["sampleRate"], settings["speed"], settings["volume"],
                          settings["tighten"]), (24000, 1.2, 1.1, True))

    def test_voice_precedence(self):
        shared = Path("shared.json").resolve()
        shared.write_text(json.dumps({"authMode": "legacy", "direction": "general", "sampleRate": 8000,
                                      "voices": {"qinqienv": {"direction": "shared voice", "speed": 1.22}}}))
        self.enterContext(patch.object(tts, "LOCAL_VOICE_CFG", shared))
        settings, _ = tts._load_creds("qinqienv")
        self.assertEqual((settings["direction"], settings["sampleRate"]), ("shared voice", 8000))
        Path("voice.local.json").write_text(json.dumps({
            "direction": "project", "speed": 1.24,
            "voices": {"qinqienv": {"direction": "project voice", "tighten": False}}}))
        settings, creds = tts._load_creds("qinqienv")
        self.assertEqual((settings["direction"], settings["speed"], settings["tighten"]),
                         ("shared voice", 1.22, True))
        self.assertEqual((creds["mode"], creds["app"], creds["speaker"]),
                         ("legacy", "dummy", tts.PRESET_SPEAKERS["qinqienv"]))
        self.assertEqual(tts._load_creds("dayi")[0]["direction"], "general")

    def test_external_file_order_and_process_override(self):
        shared = self.folder / "settings.json"
        self.enterContext(patch.object(tts, "LOCAL_VOICE_CFG", shared))
        shared.write_text(json.dumps({"envFile": "config.env", "authMode": "api-key"}))
        home = self.folder / ".ai-video-studio"
        home.mkdir()
        (home / "voice.env").write_text("DOUBAO_API_KEY=home-test")
        self.env.clear()
        self.assertEqual(tts._load_creds("liufei")[1]["key"], "home-test")
        Path("config.env").write_text("DOUBAO_API_KEY=config-test")
        self.assertEqual(tts._load_creds("liufei")[1]["key"], "home-test")
        self.fake.write_text("DOUBAO_API_KEY=env-test")
        self.env["AI_VIDEO_VOICE_ENV"] = str(self.fake)
        self.assertEqual(tts._load_creds("liufei")[1]["key"], "env-test")
        self.env["DOUBAO_API_KEY"] = "process-test"
        self.assertEqual(tts._load_creds("liufei")[1]["key"], "process-test")

    def test_markdown_and_preservation(self):
        raw = """---
title: 内部
---
# **bold** [Qwen3-8B](https://example.invalid/a_(b))
<!--skip
this-->
> __π1.0__ 和 *0.63*
***
- _text_ ~~hello~~ `code`
+ 再见
* foo_bar_baz"""
        expected = ["bold Qwen3-8B", "π1.0 和 0.63", "text hello code\n再见\nfoo_bar_baz"]
        for suffix in (".md", ".MARKDOWN"):
            path = Path("script" + suffix)
            path.write_text(raw, encoding="utf-8")
            self.assertEqual([b["text"] for b in tts.load_script_blocks(path)], expected)
        self.assertEqual(tts.load_script_blocks(text="**plain**")[0]["text"], "**plain**")
        Path("script.txt").write_text("**unchanged**")
        self.assertEqual(tts.load_script_blocks(Path("script.txt"))[0]["text"], "**unchanged**")

    def test_utf8_chunking_and_cues(self):
        spoken = "第一句。第二句！" + "数" * 23 + "π1.0"
        blocks = tts.load_script_blocks(text=spoken, max_bytes=12)
        self.assertTrue(all(len(b["text"].encode()) <= 12 for b in blocks))
        self.assertEqual("".join(b["text"] for b in blocks), spoken)
        self.assertEqual(blocks[0]["text"], "第一句。")
        words = [{"w": s, "s": i / 10, "e": (i + 1) / 10}
                 for i, s in enumerate(["你好", "Qwen", "3", "-", "8B", "。", "继续"])]
        cues = tts.build_cues_from_words(words, fps=30, max_chars=4)
        self.assertEqual([c["text"] for c in cues], ["你好", "Qwen3-8B", "继续"])
        self.assertEqual((cues[1]["sf"], cues[1]["ef"]), (3, 18))

    def test_tighten_remaps_pcm_and_word_times(self):
        pcm = np.repeat([0, 12000, 0, 12000, 0], [100, 200, 600, 200, 100]).astype("<i2")
        words = [{"w": "A", "s": .1, "e": .3}, {"w": "B", "s": .9, "e": 1.1}]
        def tighten(boundaries):
            return tts._tighten_pcm(pcm.tobytes(), 1000, 1, 2, words, boundaries)
        # Intra-block pause is preserved; only leading/trailing silence is trimmed.
        intra_data, intra_words, intra_dur = tighten([])
        self.assertAlmostEqual(intra_dur, len(intra_data) / 2000)
        self.assertAlmostEqual(intra_dur, 1.06, places=2)
        self.assertAlmostEqual(intra_words[0]["s"], .03)
        self.assertAlmostEqual(intra_words[1]["s"] - intra_words[0]["e"], .6, places=2)
        # Inter-block seam silence > 0.48s is compressed to ~0.36s.
        seam_data, seam_words, seam_dur = tighten([.6])
        self.assertAlmostEqual(seam_dur, len(seam_data) / 2000)
        self.assertLess(seam_dur, .9)
        self.assertAlmostEqual(seam_words[0]["s"], .03)
        self.assertTrue(seam_words[0]["e"] < seam_words[1]["s"] < seam_words[1]["e"] <= seam_dur)
        self.assertEqual(np.count_nonzero(np.frombuffer(seam_data, "<i2")), 400)

    def test_chunk_byte_count_and_explicit_overrides(self):
        text = "中文测试。" * 280
        path = Path("script.md")
        path.write_text("# " + text, encoding="utf-8")
        result = dict(pcm=bytes(48000), duration=1, sr=24000, ch=1, sw=2,
                      words=[{"w": "中", "s": 0, "e": .25}])
        with patch.object(tts, "_call_block", return_value=result) as call:
            summary = run_cli("tts", "--script", path, "--out-dir", "out", "--voice", "qinqienv",
                              "--direction", "cli", "--speed", 1.15)
            self.assertEqual(summary["inputUtf8Bytes"], len(text.encode()))
            self.assertEqual(summary["calls"], call.call_count)
            self.assertGreater(call.call_count, 1)
            for request in call.call_args_list:
                block, defaults, _ = request.args
                self.assertLessEqual(len(block["text"].encode()), 880)
                self.assertEqual((defaults["direction"], defaults["speed"]), ("cli", 1.15))

    def test_http_error_does_not_retry_bad_request(self):
        error = HTTPError("offline", 400, "private details", {}, None)
        with patch.object(tts, "_call_block", side_effect=error) as call:
            with self.assertRaisesRegex(RuntimeError, "HTTP 400") as caught:
                tts.synthesize("out", text="文字", voice="liufei")
            call.assert_called_once()
            self.assertNotIn("private details", str(caught.exception))

    def test_explicit_args_win_over_preset_and_api_error_is_sanitized(self):
        script = Path("script.md")
        script.write_text("hello")
        response = io.BytesIO(b'{"event":"error","error":{"code":123,"message":"input too long: omitted details"}}')
        with patch.object(tts, "urlopen", return_value=response) as request:
            with self.assertRaisesRegex(RuntimeError, "code 123") as caught:
                tts.synthesize("out", script_path=script, voice="qinqienv", direction="explicit", speed=1.0)
        self.assertNotIn("omitted details", str(caught.exception))
        settings = json.loads(request.call_args.args[0].data)["voice_settings"]
        self.assertEqual(settings["instructions"], ["explicit"])
        self.assertEqual(settings["speed"], 1.0)


class MixTests(Workspace):
    def setUp(self):
        super().setUp()
        self.plan = Path("nested/plan.json")
        self.plan.parent.mkdir()
        self.config = dict(width=320, height=180, fps=30, clips=["source.mp4"])

    def save_plan(self, **values):
        self.plan.write_text(json.dumps({**self.config, **values}), encoding="utf-8")

    def test_plan_subtitles_sheet_and_burn_in(self):
        movie("nested/source.mp4", pattern="testsrc2")
        self.save_plan(subtitles="titles.srt", contactSheet="preview.jpg")
        Path("nested/titles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nSAMPLE\n")
        result = mix.mix_video("master.mp4", plan_path=self.plan)
        self.assertEqual(result["output"], str(self.folder / "master.mp4"))
        self.assertEqual(result["contactSheet"], str(self.folder / "nested/preview.jpg"))
        self.assertTrue(Path(result["contactSheet"]).read_bytes().startswith(b"\xff\xd8"))
        self.assertFalse(Path("preview.jpg").exists())
        self.assertEqual(len(probe("master.mp4")), 1)
        def frames(path):
            raw = ff("-i", path, "-vf", "select='eq(n,10)+eq(n,40)',format=gray",
                     "-fps_mode", "passthrough", "-f", "rawvideo", "-")
            return np.frombuffer(raw, dtype=np.uint8).reshape(2, 180, 320).astype(float)
        diff = np.abs(frames("master.mp4") - frames("nested/source.mp4"))
        self.assertGreater((diff[0, 105:165, :] > 50).sum(), 150)
        self.assertLess((diff[1, 105:165, :] > 50).sum(), 30)

    def test_missing_subtitles_before_ffmpeg(self):
        movie("nested/source.mp4", duration=.5)
        self.save_plan(subtitles="missing.srt")
        with patch.object(mix, "find_ffmpeg", side_effect=AssertionError("FFmpeg called")):
            with self.assertRaisesRegex(FileNotFoundError, r"nested.*missing.srt"):
                mix.mix_video("out.mp4", plan_path=self.plan)

    def test_plan_sources_all_audible_without_vo(self):
        movie("nested/source.mp4", audio=True)
        tone("nested/fx.wav", 500)
        self.save_plan(clips=[{"path": "source.mp4", "audioVolumeDb": -6}],
                       sfx=[{"path": "fx.wav", "at": .5, "volumeDb": -7}])
        result = mix.mix_video("mix.mp4", plan_path=self.plan)
        self.assertIsNone(result["voDurationSec"])
        self.assertNotIn("audioStats", result)
        audio = probe("mix.mp4")[1]
        self.assertEqual((audio["channels"], audio["sample_rate"]), (2, "48000"))
        self.assertAlmostEqual(float(audio["duration"]), 2, delta=.03)
        raw = ff("-i", "mix.mp4", "-vn", "-ac", 1, "-ar", 48000, "-f", "f32le", "-")
        samples = np.frombuffer(raw, dtype="<f4")
        spectrum = np.abs(np.fft.rfft(samples[36000:84000])) / 48000
        for hz in (500, 1000):
            self.assertGreater(spectrum[hz], .004, hz)
        early = np.abs(np.fft.rfft(samples[:12000])) / 12000
        self.assertLess(early[125], .001)

    def test_independent_plan_audio_branches(self):
        movie("nested/source.mp4", audio=True)
        tone("nested/sound.wav", 400)
        for options, hz in (({"sfx": [{"path": "sound.wav"}]}, 400), ({"vo": "sound.wav"}, 400),
                            ({"clips": [{"path": "source.mp4", "audioVolumeDb": -10}]}, 1000)):
            with self.subTest(options=options):
                self.save_plan(**options)
                mix.mix_video("out.mp4", plan_path=self.plan)
                pcm = ff("-i", "out.mp4", "-vn", "-ac", 1, "-ar", 48000, "-f", "f32le", "-")
                samples = np.frombuffer(pcm, dtype="<f4")[12000:60000]
                self.assertEqual(np.abs(np.fft.rfft(samples)).argmax(), hz)

    def test_vo_tail_does_not_shift_plan_clock(self):
        movie("nested/source.mp4")
        tone("nested/vo.wav", 500, 2.2)
        Path("nested/captions.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nVoice\n")
        self.save_plan(vo="vo.wav", subtitles="captions.srt", contactSheet="sheet.jpg")
        result = mix.mix_video("out.mp4", plan_path=self.plan)
        self.assertEqual(result["contactSheet"], str(self.folder / "nested/sheet.jpg"))
        self.assertAlmostEqual(result["durationSec"], 2.0, delta=.04)
        self.assertEqual(probe("out.mp4")[0]["nb_frames"], "60")
        tone("nested/vo.wav", 500, 2.5)
        with self.assertRaisesRegex(ValueError, "shorter than VO"):
            mix.mix_video("invalid.mp4", plan_path=self.plan)
        self.assertFalse(Path("invalid.mp4").exists())

    def test_copy_compatibility_and_normalization(self):
        for name, preset in (("fast", "fast"), ("veryfast", "veryfast"), ("other", "medium")):
            movie(f"nested/{name}.mp4", duration=1, preset=preset)
        movie("nested/level.mp4", duration=1, extra=("-level:v", "3.1"))
        reference = mix._clip_stream(Path("nested/fast.mp4"))
        self.assertEqual(mix._ready_duration(Path("nested/fast.mp4"), 320, 180, 30), 1)
        self.assertEqual(reference["time_base"], "1/90000")
        for name in ("veryfast", "level", "other", "fast"):
            with self.subTest(second=name):
                candidate = mix._clip_stream(Path(f"nested/{name}.mp4"))
                self.assertEqual(mix._signature(reference) == mix._signature(candidate), name == "fast")
                self.save_plan(clips=["fast.mp4", f"{name}.mp4"])
                with patch.object(mix, "_run_ff", wraps=mix._run_ff) as calls:
                    mix.mix_video("out.mp4", plan_path=self.plan)
                self.assertEqual(any("libx264" in c.args[0] for c in calls.call_args_list), name != "fast")
                out = probe("out.mp4")[0]
                self.assertEqual((out["time_base"], out["nb_frames"]), ("1/90000", "60"))
                ff("-xerror", "-i", "out.mp4", "-f", "null", "-")


class QualityTests(Workspace):
    def test_normal_clip_and_report(self):
        movie("clean.mp4", audio=True)
        report = qa_video("clean.mp4", out="reports/result.json")
        self.assertEqual(report, json.loads(Path("reports/result.json").read_text(encoding="utf-8")))
        self.assertNotIn("contactSheet", report)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["decodeErrors"], [])
        self.assertEqual(report["streams"], {
            "width": 320, "height": 180, "fps": 30, "nbFrames": 60,
            "videoDurationSec": 2, "audioDurationSec": 2, "avDiffSec": 0,
            "videoCodec": "h264", "pixFmt": "yuv420p", "colorSpace": "bt709",
            "audioCodec": "aac", "sampleRate": 48000, "channels": 1,
        })
        audio = report["audio"]
        self.assertAlmostEqual(audio["integratedLufs"], -14, delta=.6)
        self.assertTrue(-13 < audio["truePeakDbtp"] < -5)
        self.assertIsNotNone(audio["loudnessRangeLu"])
        self.assertLess(audio["meanVolumeDb"], audio["maxVolumeDb"])
        strict = qa_video("clean.mp4", target_lufs=-20, lufs_tol=.1, max_tp=-20)
        self.assertTrue(strict["ok"])
        self.assertIn("LUFS", str(strict["warnings"]))
        self.assertIn("True peak", str(strict["warnings"]))

    def test_black_white_flash_and_freeze(self):
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=3",
           "-vf", "drawbox=color=black:t=fill:enable='between(n,12,29)',drawbox=color=white:t=fill:enable='eq(n,45)'",
           "-c:v", "libx264", "flash.mp4")
        report = qa_video("flash.mp4", black_dur=.3, freeze_dur=.35, luma_jump=50, white_luma=240)
        self.assertTrue(report["ok"], report)
        self.assertIsNone(report["audio"])
        self.assertAlmostEqual(report["blackSegments"][0]["durationSec"], .6, places=2)
        self.assertAlmostEqual(report["freezeSegments"][-1]["endSec"], 3, places=2)
        self.assertEqual([e["frame"] for e in report["whiteFrames"]], [45])
        self.assertEqual(report["whiteFrames"][0]["timeSec"], 1.5)
        self.assertEqual([e["frame"] for e in report["lumaSpikes"]], [12, 30, 45, 46])
        self.assertLess(report["lumaSpikes"][-1]["delta"], -100)
        self.assertGreaterEqual(len(report["warnings"]), 4)

    def test_bounded_white_events_and_av_warning(self):
        ff("-f", "lavfi", "-i", "color=white:s=320x180:r=30:d=3", "-f", "lavfi", "-i",
           "sine=duration=1", "-c:v", "libx264", "-c:a", "aac", "white.mp4")
        report = qa_video("white.mp4")
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["whiteFrames"]), 50)
        self.assertIn("90", str(report["warnings"]))
        self.assertGreater(report["streams"]["avDiffSec"], .15)
        self.assertIn("duration difference", str(report["warnings"]))

    def test_corrupt_file_and_output_collision(self):
        Path("broken.mp4").write_bytes(b"bad media")
        result = qa_video("broken.mp4", out="broken.json")
        self.assertFalse(result["ok"])
        self.assertTrue(result["decodeErrors"])
        self.assertTrue(result["warnings"])
        with self.assertRaises(ValueError):
            qa_video("broken.mp4", out="broken.mp4")
        self.assertEqual(Path("broken.mp4").read_bytes(), b"bad media")

    def test_decoder_errors_with_intact_metadata(self):
        movie("damaged.mp4", duration=1)
        path = Path("damaged.mp4")
        data = bytearray(path.read_bytes())
        offset = data.index(b"mdat") + 4
        data[offset:offset + 1024] = bytes(1024)
        path.write_bytes(data)
        report = qa_video(path)
        self.assertEqual(report["streams"]["width"], 320)
        self.assertFalse(report["ok"])
        self.assertTrue(report["decodeErrors"])


class PreviewTests(Workspace):
    def setUp(self):
        super().setUp()
        self.project = self.folder / "project"
        self.scene = self.project / "scenes" / "测试 scene.html"
        self.scene.parent.mkdir(parents=True)
        self.scene.write_text("<script>window.renderFrame = f => f</script>")
        self.kit = self.folder / "kit"
        self.kit.mkdir()
        self.enterContext(patch.object(web_motion, "STUDIO_KIT_DIR", self.kit))
        self.local = build_opener(ProxyHandler({}))

    def test_cli_once_checks_both_pages_and_closes_socket(self):
        tone("sound.wav", 500, .3)
        movie(self.project / "clip.mp4", duration=.3)
        (self.kit / "index.html").write_text("kit")
        request = self.local.open

        def check_routes(url, **kwargs):
            if url.endswith("/__studio__/"):
                base = url.removesuffix("/__studio__/")
                for route, prefix in (("/studio-kit/", b"kit"), ("/__audio__", b"RIFF"),
                                      ("/video-frame?src=clip.mp4&t=0", b"\xff\xd8"),
                                      ("/video-frame?src=clip.mp4&t=0&fmt=png", b"\x89PNG")):
                    with request(base + route, **kwargs) as response:
                        self.assertEqual(response.status, 200)
                        self.assertTrue(response.read().startswith(prefix))
            return request(url, **kwargs)

        with patch.object(preview.webbrowser, "open") as launch, \
             patch.object(preview, "build_opener", return_value=self.local), \
             patch.object(self.local, "open", side_effect=check_routes) as opened:
            result = run_cli("preview", "--html", self.scene, "--once", "--audio", "sound.wav",
                             "--width", 320, "--height", 180, "--fps", 25, "--total-frames", 50)
        launch.assert_not_called()
        self.assertEqual([call.args[0] for call in opened.call_args_list], [result["url"], result["sceneUrl"]])
        base = f'http://127.0.0.1:{result["port"]}'
        self.assertEqual(result, {"ok": True, "port": result["port"], "url": base + "/__studio__/",
                                  "sceneUrl": base + "/" + quote(self.scene.name),
                                  "frames": 50, "fps": 25, "width": 320, "height": 180, "audioOffset": 0.0})
        with socket.socket() as sock:
            sock.settimeout(1)
            self.assertNotEqual(sock.connect_ex(("127.0.0.1", result["port"])), 0)

    def test_studio_controls_and_shared_mounts_audio_seek(self):
        tone("sound.wav", 750)
        for path in ("kit/index.html", "kit/util.mjs", "project/root.txt", "project/scenes/local.txt",
                     "kit/font.woff2", "kit/ref.svg"):
            Path(path).write_text(path)
        with patch.object(web_motion, "MOTION_REFS_DIR", self.kit), \
             preview.preview_server(self.scene, font_dir=self.kit, audio_path="sound.wav") as (info, _):
            base = info["url"].split("/__studio__")[0]
            def read(route):
                with self.local.open(base + route, timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    return r.read()
            html = read("/__studio__/").decode("utf-8")
            for part in ('type="range"', "requestAnimationFrame", "renderFrame", "Space", "shiftKey",
                         "ArrowLeft", "ArrowRight", 'src="/__audio__"', 'id="reload"', 'id="thirds"',
                         'id="portrait"', 'id="safe"', '"frames":180', '"fps":30', '"width":1920', '"height":1080',
                         "/studio-kit/tokens.json", "safeZones"):
                self.assertIn(part, html)
            self.assertNotIn("https://", html)
            subprocess.run(["node", ROOT / "tests/check_preview.mjs"], input=html,
                           encoding="utf-8", check=True)
            self.assertEqual(read("/"), self.scene.read_bytes())
            for url, path in {"/studio-kit/": "kit/index.html", "/studio-kit/util.mjs": "kit/util.mjs",
                              "/fonts/font.woff2": "kit/font.woff2", "/motion-refs/ref.svg": "kit/ref.svg",
                              "/project/root.txt": "project/root.txt", "/local.txt": "project/scenes/local.txt",
                              "/__audio__": "sound.wav"}.items():
                self.assertEqual(read(url), Path(path).read_bytes())
            req = Request(base + "/__audio__", headers={"Range": "bytes=128-191"})
            with self.local.open(req, timeout=3) as r:
                self.assertEqual(r.status, 206)
                self.assertEqual(r.read(), Path("sound.wav").read_bytes()[128:192])

    def test_real_frame_decode_equivalent_times_and_containment(self):
        movie(self.project / "a b.mp4", duration=1)
        movie(self.scene.parent / "local.mp4", duration=1)
        movie("outside.mp4", duration=.2)
        before = set(self.folder.rglob("*"))
        with preview.preview_server(self.scene) as (info, _):
            base = info["url"].split("/__studio__")[0]
            with self.local.open(info["url"], timeout=3) as ui:
                subprocess.run(["node", ROOT / "tests/check_preview.mjs"], input=ui.read(), check=True)
            def get(route):
                with self.local.open(base + route, timeout=8) as r:
                    return r.headers["Content-Type"], r.read()
            def frame(**params):
                return get("/video-frame?" + urlencode(params))
            kind, jpg = frame(src="a b.mp4", f=6, fps=30)
            self.assertEqual(kind, "image/jpeg")
            self.assertTrue(jpg.startswith(b"\xff\xd8"))
            self.assertEqual(frame(src="a b.mp4", t=.2)[1], jpg)
            self.assertNotEqual(frame(src="a b.mp4", t=.5)[1], jpg)
            kind, png = frame(src="local.mp4", t=0, fmt="png")
            self.assertEqual(kind, "image/png")
            self.assertTrue(png.startswith(b"\x89PNG"))
            for src in ("../outside.mp4", r"..\outside.mp4", str(self.folder / "outside.mp4"),
                        "scenes/../a b.mp4", "/project/../outside.mp4", "file:///outside.mp4"):
                with self.subTest(src=src), self.assertRaises(HTTPError) as e:
                    frame(src=src, t=0)
                self.assertEqual(e.exception.code, 404)
            for query in ({"fps": 0}, {"f": -1}, {"t": "nan"}, {"t": -1}, {"fmt": "svg"}):
                with self.assertRaises(HTTPError) as e:
                    frame(src="local.mp4", **query)
                self.assertEqual(e.exception.code, 400)
            for route in ("/__audio__", "/project/%2e%2e/outside.mp4", "/studio-kit/..%5coutside.mp4"):
                with self.assertRaises(HTTPError) as e:
                    get(route)
                self.assertEqual(e.exception.code, 404)
        self.assertEqual(set(self.folder.rglob("*")), before)


class WebTests(Workspace):
    def setUp(self):
        super().setUp()
        self.scene = Path("page.html")
        self.scene.write_text("""<body><script>
        window.renderFrame = f => {document.body.style.background = f % 2 ? 'blue' : 'red'};
        </script></body>""")
        self.opts = dict(project_root=self.folder, width=320, height=180, workers=1)
        self.cdp_log = self.mock_chrome() if needs_mock_chrome() else None

    def test_preview_still_png_and_default_path(self):
        for out, extra in (("work/preview_page_f3.png", []), ("capture.PNG", ["--out", "capture.PNG"])):
            result = run_cli("preview", "--html", self.scene, "--frame", 3, "--width", 320, "--height", 180, *extra)
            self.assertTrue(result["still"])
            self.assertEqual(result["renderer"]["backend"], "chromium")
            self.assertTrue(result["renderer"]["product"])
            self.assertEqual(Path(result["output"]), self.folder / out)
            self.assertTrue(Path(result["output"]).read_bytes().startswith(b"\x89PNG"))
            self.assertEqual(probe(result["output"])[0]["width"], 320)

    def test_unverified_output_cannot_replace_a_verified_frame(self):
        out = Path("frame.png")
        out.write_bytes(b"previous")
        def run(args, *, input, env, **kwargs):
            self.assertNotIn("NODE_OPTIONS", env)
            Path(json.loads(input)["outPath"]).write_bytes(data)
            return SimpleNamespace(returncode=0, stdout=json.dumps(stats))
        with patch.dict(os.environ, {"NODE_OPTIONS": "--import=unrelated"}), patch.object(subprocess, "run", run):
            for data, stats in [(b"new", {}), (b"", dict(renderer=self.renderer, frames=1)),
                                (b"new", dict(renderer=self.renderer, frames=2))]:
                with self.assertRaisesRegex(RuntimeError, "Chromium"):
                    web_motion.render_web_scene(self.scene, out, **self.opts)
                self.assertEqual(out.read_bytes(), b"previous")
                self.assertFalse(list(self.folder.glob(".zk-*")))

    def test_video_six_frames_and_python_default(self):
        result = web_motion.render_web_scene(self.scene, "video.mp4", frames=6, workers=2, width=320,
                                              height=180, project_root=self.folder)
        self.assertEqual(result["frames"], 6)
        self.assertEqual(result["captureFormat"], "jpeg")
        stream = probe("video.mp4")[0]
        self.assertEqual((stream["nb_frames"], stream["time_base"]), ("6", "1/90000"))
        raw = ff("-i", "video.mp4", "-vf", "scale=1:1,format=rgb24", "-f", "rawvideo", "-")
        self.assertEqual(np.frombuffer(raw, np.uint8).reshape(-1, 3).argmax(axis=1).tolist(), [0, 2] * 3)
        web_motion.render_web_scene(self.scene, "single.mp4", **self.opts)
        self.assertEqual(probe("single.mp4")[0]["nb_frames"], "1")

    def test_single_browser_distinct_tabs_capture_modes(self):
        log = self.cdp_log or self.mock_chrome()
        kit = self.folder / "kit"
        kit.mkdir()
        (kit / "sample.txt").write_text("mounted")
        self.enterContext(patch.object(web_motion, "STUDIO_KIT_DIR", kit))
        movie("clip.mp4", duration=.4)
        self.scene.write_text("""<script>
        window.renderFrame = async f => {
          const asset = await fetch('/studio-kit/sample.txt');
          const frame = await fetch('/video-frame?src=clip.mp4&f=2&fps=30');
          const bytes = new Uint8Array(await frame.arrayBuffer());
          if (await asset.text() !== 'mounted' || !frame.ok || bytes[0] !== 255 || bytes[1] !== 216)
            throw Error('failed scene asset or JPEG frame');
          document.body.style.background = f % 2 ? 'blue' : 'red';
        };
        </script>""")
        def values(name):
            return [e["value"] for e in events if e["event"] == name]

        for fmt in ("jpeg", "png"):
            log.write_text("")
            result = web_motion.render_web_scene(self.scene, "video.mp4", frames=8, workers=4,
                                                  width=320, height=180, project_root=self.folder,
                                                  capture_format=fmt)
            events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(values("launch")), 1)
            self.assertEqual(len(set(values("page"))), 4)
            self.assertEqual(values("close"), ["/devtools/browser/mock"])
            self.assertEqual(values("capture"), [fmt] * 8)
            self.assertEqual(len(values("decode")), 1, "coalesce concurrent requests and cache subsequent hits")
            self.assertEqual(result["captureFormat"], fmt)
            self.assertEqual(result["workers"], 4)
            self.assertEqual(result["missingAssets"], [])
            stream = probe("video.mp4")[0]
            self.assertEqual([stream.get(k) for k in ("codec_name", "pix_fmt", "time_base", "nb_frames",
                                                       "color_space", "color_transfer", "color_primaries")],
                             ["h264", "yuv420p", "1/90000", "8", "bt709", "bt709", "bt709"])
            self.assertFalse(list(self.folder.glob("zk-web-render-*")))
        with patch.dict(os.environ, {"ZK_CDP_RETRY": "1"}):
            log.write_text("")
            retry = web_motion.render_web_scene(self.scene, "retry.png", **self.opts)
            self.assertEqual(retry["renderer"], dict(self.renderer, launch="swiftshader"))
            events = [json.loads(line) for line in log.read_text().splitlines()]
            self.assertEqual(len(values("launch")), 2)
            self.assertEqual(len(values("close")), 1)

    def test_missing_and_malformed_assets(self):
        self.scene.write_text('<body><img src="missing.png"><img src="bad%ZZ.png">'
                              '<script>window.renderFrame=f=>{document.body.style.background="blue"}</script>')
        with self.assertRaisesRegex(RuntimeError, "Missing local asset.*missing.png") as caught:
            web_motion.render_web_scene(self.scene, "error.png", **self.opts)
        self.assertNotIn("--allow-missing", str(caught.exception))
        self.assertFalse(Path("error.png").exists())
        result = web_motion.render_web_scene(self.scene, "allowed.png", allow_missing=True, **self.opts)
        self.assertEqual(result["missingAssets"], ["/bad%ZZ.png", "/missing.png"])

    def test_async_exception_in_still_and_video(self):
        self.scene.write_text("""<body><script>
        window.renderFrame = f => {
          document.body.style.background = 'blue';
          if (f === 2) setTimeout(() => { throw new Error('fixture async failure') }, 0);
        };
        </script></body>""")
        for out in ("error.png", "error.mp4"):
            with self.assertRaisesRegex(RuntimeError, r"renderFrame\(2\).*fixture async failure"):
                web_motion.render_web_scene(self.scene, out, frame=2, frames=6, **self.opts)
            self.assertFalse(Path(out).exists())

if __name__ == "__main__":
    unittest.main()
