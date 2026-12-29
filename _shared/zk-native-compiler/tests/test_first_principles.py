"""Regression tests locking in first-principles compiler invariants."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.parse import quote
from urllib.request import ProxyHandler, build_opener

from zk_native import build, mix, peek, preview, qa, tts, web_motion
from zk_native.fonts import STUDIO_KIT_DIR, find_ffmpeg
from zk_native.timeline import resolve_plan_timeline, select_clip

if __package__:
    from ._support import Workspace, ff, movie, needs_mock_chrome, probe, run_cli, tone
else:
    from _support import Workspace, ff, movie, needs_mock_chrome, probe, run_cli, tone


class StudioKitTests(unittest.TestCase):
    def test_stage_and_palette_tokens_match_css(self):
        tokens = json.loads((STUDIO_KIT_DIR / "tokens.json").read_text(encoding="utf-8"))
        css = (STUDIO_KIT_DIR / "studio.css").read_text(encoding="utf-8")
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        self.assertRegex(css, r"@font-face\s*\{[^}]*Inter-VF\.ttf[^}]*font-weight:\s*100 900;")
        self.assertRegex(css, r"@font-face\s*\{[^}]*NotoSansSC-VF\.ttf[^}]*font-weight:\s*100 900;")
        self.assertNotIn("NotoSansSC-Bold.otf", css)
        self.assertNotRegex(css, r"\.(?:clean|studio-card|hud-reticle)\b")
        self.assertRegex(css, r"\.studio-stage\.with-grid::before\s*\{[^}]*linear-gradient")
        default_css = re.sub(r"\.studio-stage\.with-grid::before\s*\{[^}]*\}", "", css)
        self.assertNotRegex(default_css, r"gradient\(|\.studio-stage::(?:before|after)")
        self.assertRegex(default_css, r"\.studio-stage\s*\{[^}]*background(?:-color)?:\s*var\(--bg\)")
        themes = tokens["themes"]
        self.assertEqual(set(themes), {"editorial", "lab", "board", "blueprint", "desk"})
        for name, palette in themes.items():
            rule = re.search(rf"\.studio-stage\.{name}\s*\{{([^}}]+)\}}", css)
            self.assertIsNotNone(rule, name)
            styles = dict(re.findall(r"--([\w-]+):\s*([^;]+);", rule[1]))
            for key, value in palette.items():
                self.assertEqual(styles[key].lower().replace(" ", ""), value.lower().replace(" ", ""), (name, key))

    def test_starter_declares_editorial_stage_and_frame_hook(self):
        starter = (STUDIO_KIT_DIR / "starter.html").read_text(encoding="utf-8")
        self.assertIn('<main class="studio-stage editorial">', starter)
        self.assertIn("renderFrame", starter)

    def test_motion_is_deterministic_when_seeking_out_of_order(self):
        motion = (STUDIO_KIT_DIR / "motion.js").read_text(encoding="utf-8")
        self.assertNotRegex(motion, r"\b(?:mountSafeZoneOverlay|toggleSafeZone)\b")
        self.assertNotRegex(motion, r"\b(?:Math\.random|Date\.now|performance\.now|requestAnimationFrame)\s*\(")
        # Redirect the public JSON mount to the same local tokens for this offline Node test.
        motion = motion.replace("/studio-kit/tokens.json", (STUDIO_KIT_DIR / "tokens.json").as_uri())
        module = f"import {{ spring, seededRandom, TOKENS }} from 'data:text/javascript,{quote(motion)}';"
        checks = """
            import assert from 'node:assert/strict';
            assert.ok(TOKENS.themes.editorial.bg);
            const sample = frame => {
                const next = seededRandom(frame);
                return [spring(frame, 30), next(), next(), next()];
            };
            const original = sample(17);
            assert.ok(original.every(Number.isFinite));
            assert.notDeepEqual(sample(3).slice(1), original.slice(1));
            assert.deepEqual(sample(17), original);
        """
        subprocess.run(["node", "--input-type=module"], input=module + checks,
                       check=True, encoding="utf-8")


class FirstPrinciplesTests(Workspace):
    def test_tts_restores_ascii_spaces_and_avoids_midword_splits(self):
        # Simulate Volcengine stripping ASCII spaces and inserting a 0.50s mid-word pause
        words = [
            {"w": "做", "s": 0.0, "e": 0.1}, {"w": "这", "s": 0.1, "e": 0.2},
            {"w": "次", "s": 0.2, "e": 0.3}, {"w": "的", "s": 0.3, "e": 0.4},
            {"w": "Tutor", "s": 0.4, "e": 0.6}, {"w": "Intelligence", "s": 0.6, "e": 0.9},
            {"w": "团", "s": 0.9, "e": 1.0}, {"w": "队", "s": 1.0, "e": 1.1},
            {"w": "。", "s": 1.1, "e": 1.15},
        ]
        cap = tts._caption_words(words, "做这次的 Tutor Intelligence 团队。", [])
        cues = tts.build_cues_from_words(cap, fps=30)
        self.assertEqual(cues[0]["text"], "做这次的Tutor Intelligence团队")

        # 0.50s jitter between 北 and 京 must not sever 北京 or Beijing、Shanghai
        raw = list("网传国内一家头部智驾独角兽在北京、上海突发裁员。")
        t = 0.0
        jitter_words = []
        for ch in raw:
            if ch == "京":
                t += 0.50
            jitter_words.append({"w": ch, "s": round(t, 3), "e": round(t + 0.12, 3)})
            t += 0.12
        cues2 = tts.build_cues_from_words(jitter_words, fps=30, max_chars=20)
        self.assertEqual([c["text"] for c in cues2], ["网传国内一家头部智驾独角兽", "在北京、上海突发裁员"])
        self.assertEqual(tts._subtitle_warnings(cues2), [])

    def test_mix_mono_vo_hits_target_lufs_without_stereo_drop(self):
        movie("clip.mp4", duration=3)
        # Synthesize a quiet mono voice-like tone (-24 dB)
        ff("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=24000:duration=3",
           "-af", "volume=-24dB", "-ac", "1", "vo_mono.wav")
        Path("plan.json").write_text(json.dumps({"clips": ["clip.mp4"], "vo": "vo_mono.wav",
                                                 "width": 320, "height": 180, "lufs": -14.0}))
        mix.mix_video("master.mp4", plan_path="plan.json")
        report = qa.qa_video("master.mp4", target_lufs=-14.0, lufs_tol=1.0)
        self.assertTrue(report["ok"], report)
        self.assertAlmostEqual(report["audio"]["integratedLufs"], -14.0, delta=0.6)
        self.assertEqual(report["warnings"], [])

    def test_qa_warm_paper_no_false_white_and_plan_classifies_cuts(self):
        # Warm paper #FAF8F4 (desk) should NOT trip default white_luma=248
        ff("-f", "lavfi", "-i", "color=#0B0F17:s=320x180:r=30:d=1",
           "-c:v", "libx264", "-preset", "fast", "-crf", 16, "-pix_fmt", "yuv420p",
           "-video_track_timescale", 90000, "-colorspace", "bt709", "-color_primaries", "bt709",
           "-color_trc", "bt709", "-color_range", "tv", "dark.mp4")
        ff("-f", "lavfi", "-i", "color=#FAF8F4:s=320x180:r=30:d=1",
           "-c:v", "libx264", "-preset", "fast", "-crf", 16, "-pix_fmt", "yuv420p",
           "-video_track_timescale", 90000, "-colorspace", "bt709", "-color_primaries", "bt709",
           "-color_trc", "bt709", "-color_range", "tv", "paper.mp4")
        plan = Path("plan.json")
        plan.write_text(json.dumps({"width": 320, "height": 180, "fps": 30, "clips": ["dark.mp4", "paper.mp4"]}))
        mix.mix_video("master.mp4", plan_path=plan)
        rep = qa.qa_video("master.mp4", plan_path=plan)
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["whiteFrames"], [])
        self.assertEqual(rep["lumaSpikes"], [])
        self.assertEqual(len(rep["plannedCutSpikes"]), 1)
        self.assertEqual(rep["plannedCutSpikes"][0]["frame"], 30)
        self.assertEqual(rep["warnings"], [])

    def test_qa_single_frame_flash_at_cut_and_last_frame_cut(self):
        plan = Path("plan.json")
        plan.write_text(json.dumps({"fps": 30, "clips": [{"html": f"{n}.html", "frames": n} for n in (5, 6, 1)]}))
        ff("-f", "lavfi", "-i", "color=#303030:s=160x90:r=30:d=0.4",
           "-vf", "drawbox=color=#eaeaea:t=fill:enable='eq(n,5)+eq(n,11)'", "-c:v", "libx264", "flash.mp4")
        report = qa.qa_video("flash.mp4", plan_path=plan)
        self.assertTrue(report["ok"])
        self.assertEqual([e["frame"] for e in report["lumaSpikes"]], [5, 6])
        self.assertEqual([e["frame"] for e in report["plannedCutSpikes"]], [11])
        self.assertIn("Luma spikes: 2", report["warnings"])

    def test_plan_clock_matches_mix_and_qa(self):
        movie("base.mp4", duration=2)
        ff("-f", "lavfi", "-i", "color=lime:s=32x32", "-frames:v", 1, "still.png")
        plan = Path("plan.json")
        plan.write_text(json.dumps({"width": 320, "height": 180, "fps": 30, "clips": [
            {"path": "base.mp4", "frames": 30},
            {"path": "still.png", "frames": 30, "transition": {"type": "fade", "frames": 7}},
            {"path": "base.mp4", "frames": 30, "transition": {"type": "wipeleft", "duration": 0.25}},
            {"path": "still.png", "frames": 15},
        ]}))
        tl = resolve_plan_timeline(plan)
        result = mix.mix_video("out.mp4", plan_path=plan)
        self.assertEqual([(c["startFrame"], c["endFrame"]) for c in tl["clips"]],
                         [(0, 30), (23, 53), (45, 75), (75, 90)])
        self.assertEqual([c["startSec"] for c in tl["clips"]], [c["startSec"] for c in result["timeline"]])
        self.assertEqual(tl["plannedCutFrames"], {23, 45, 75})
        self.assertEqual((tl["totalDurationSec"], tl["totalFrames"]), (3, 90))
        self.assertEqual(int(probe("out.mp4")[0]["nb_frames"]), tl["totalFrames"])
        self.assertEqual(select_clip(tl, "2")["index"], 2)

    def test_timeline_defaults_and_explicit_silence(self):
        Path("audio").mkdir()
        for name in ("vo.wav", "subtitles.srt"):
            Path("audio", name).touch()
        Path("audio/timestamps.json").write_text('{"totalFrames": 20}')
        plan = Path("plan.json")
        data = {"clips": [{"html": "src/a.html", "frames": 21}]}
        plan.write_text(json.dumps(data))
        timeline = resolve_plan_timeline()
        self.assertEqual([timeline[k] for k in ("width", "height", "fps")], [1920, 1080, 30])
        self.assertEqual(timeline["rawPlan"], data)
        self.assertFalse(timeline["explicitVo"] or timeline["explicitSubtitles"])
        self.assertIsNone(timeline["contactSheet"])
        self.assertEqual(timeline["vo"], str(self.folder / "audio/vo.wav"))
        self.assertEqual(timeline["subtitles"], str(self.folder / "audio/subtitles.srt"))
        self.assertIn("totalFrames", qa.frame_error(timeline))
        plan.write_text(json.dumps(dict(data, vo=None, subtitles=None)))
        timeline = resolve_plan_timeline()
        self.assertTrue(timeline["explicitVo"] and timeline["explicitSubtitles"])
        self.assertIsNone(timeline["vo"])
        self.assertIsNone(timeline["subtitles"])
        self.assertIsNone(qa.frame_error(timeline))

    def test_plan_rejects_fractional_frames_and_unsupported_speed(self):
        for item in ({"frames": True}, {"frames": 0}, {"frames": 1.5}, {"frames": 2, "speed": 2}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                Path("plan.json").write_text(json.dumps({"clips": [{"html": "scene.html", **item}]}))
                resolve_plan_timeline()

    def test_preview_plan_offset_and_overrides(self):
        Path("src").mkdir()
        for name in ("a", "b"):
            Path(f"src/{name}.html").write_text("<script>window.renderFrame=f=>f</script>")
        tone("vo.wav", 440, 3)
        plan = Path("plan.json")
        plan.write_text(json.dumps({"width": 320, "height": 180, "fps": 30, "vo": "vo.wav", "clips": [
            {"html": "src/a.html", "frames": 60},
            {"html": "src/b.html", "frames": 25, "out": "work/custom.mp4",
             "transition": {"type": "fade", "duration": 0.25}},
        ]}))
        args = ("preview", "--plan", plan, "--once")
        info = run_cli(*args, "b")
        self.assertTrue(info["ok"] and info["sceneUrl"].endswith("/b.html"))
        self.assertEqual([info[k] for k in ("frames", "fps", "width", "height", "audioOffset")],
                         [25, 30, 320, 180, 52 / 30])
        self.assertTrue(run_cli(*args)["sceneUrl"].endswith("/a.html"))
        Path("vo.wav").rename("other.wav")
        info = run_cli(*args, "custom.mp4", "--audio", "other.wav", "--audio-offset", 0, "--total-frames", 7)
        self.assertEqual((info["audioOffset"], info["frames"]), (0, 7))

    def test_peek_cached_and_partial_html_with_shifted_subtitles(self):
        import numpy as np
        log = self.mock_chrome(formats=("jpg",))
        for name in ("red", "blue"):
            Path(f"{name}.html").write_text(
                f"""<body><script>window.renderFrame=f=>document.body.style.background='{name}';</script></body>""")
        tone("voice.wav", 440, 1.6)
        Path("captions.srt").write_text(
            "1\n00:00:00,700 --> 00:00:00,960\nVISIBLE\n\n2\n00:00:01,160 --> 00:00:01,500\nTITLE\n")
        plan = Path("plan.json")
        plan.write_text(json.dumps({"width": 320, "height": 180, "fps": 30, "workers": 1, "vo": "voice.wav",
                                    "subtitles": "captions.srt", "workDir": "cache", "clips": [
            {"html": "red.html", "frames": 30, "out": "cache/custom.mp4"},
            {"html": "blue.html", "frames": 30, "transition": {"type": "fade", "duration": 0.4}},
        ]}))
        build.build_episode(plan, run_qa=False)
        before = {p: p.read_bytes() for p in Path("cache").rglob("*") if p.is_file()}
        log.write_text("")
        Path("blue.html").write_text("""<body><script>window.renderFrame=f=>{
            if(f<6 || f>=21) throw Error("outside window");
            document.body.style.background='blue';
        };</script></body>""")
        result = run_cli("preview", "--range", "0.8:1.3", "--width", 0, "--workers", 2)
        self.assertEqual((result["ok"], result["mode"], result["clipsUsed"]), (True, "plan", ["red", "blue"]))
        self.assertEqual(result["renderedRanges"], [{"index": 1, "stem": "blue", "startFrame": 6, "endFrame": 21}])
        events = [json.loads(s)["event"] for s in log.read_text().splitlines()]
        self.assertEqual((events.count("launch"), events.count("capture")), (1, 15))
        self.assertEqual(result["rangeSec"], [0.8, 1.3])
        self.assertEqual(result["output"], str(self.folder / "work/peek.mp4"))
        video, audio = probe(result["output"])
        self.assertEqual((video["nb_frames"], audio["codec_name"]), ("15", "aac"))
        pixels = np.frombuffer(ff("-i", result["output"], "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"),
                               np.uint8).reshape(-1, 180, 320, 3)
        np.testing.assert_allclose(pixels[0, 60, 160], [128, 0, 128], atol=20)
        self.assertGreater(pixels[-1, 60, 160, 2], 220)
        self.assertEqual([pixels[i, 90:, :, 1].max() > 160 for i in (1, 8, 13)], [True, False, True])
        with patch.object(peek, "render_web_scene", side_effect=AssertionError("unexpected Chrome")):
            cached = run_cli("preview", "--plan", plan, "--frames", "3:9", "--no-subtitles", "--width", 160)
        self.assertEqual((cached["renderedRanges"], cached["width"], cached["height"]), ([], 160, 90))
        self.assertEqual({p: p.read_bytes() for p in Path("cache").rglob("*") if p.is_file()}, before)
        self.assertFalse(list(Path("work").glob("zk-peek-*")))

    def test_preview_protects_plan_sources_and_outputs(self):
        Path("scene.html").write_text("<script>window.renderFrame=f=>f</script>")
        plan = Path("plan.json")
        plan.write_text(json.dumps({"out": "master.mp4", "clips": [{"html": "scene.html", "frames": 15}]}))
        for target in ("work/scene.mp4", "master.mp4", "scene.html"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                peek.peek(target, plan_path=plan, frames="1:3")

    def test_peek_layers_ass_and_audio_crossing_window(self):
        import numpy as np
        movie("amb.mp4", audio=True, duration=1)
        ff("-f", "lavfi", "-i", "color=black:s=320x180", "-frames:v", 1, "dark.png")
        ff("-f", "lavfi", "-i", "color=lime:s=48x48", "-frames:v", 1, "mark.png")
        tone("fx.wav", 500, 0.6)
        Path("sub.srt").write_text("1\n00:00:00,800 --> 00:00:01,260\nTEST\n")
        mix._srt_to_ass(Path("sub.srt"), Path("sub.ass"), 320, 180)
        plan = Path("plan.json")
        plan.write_text(json.dumps({
            "width": 320, "height": 180, "fps": 30, "subtitles": "sub.ass",
            "clips": [{"path": "amb.mp4", "audioVolumeDb": -9, "audioOffsetSec": 0.5},
                      {"path": "dark.png", "duration": 1}],
            "sfx": [{"path": "fx.wav", "at": 0.75, "volumeDb": -8}, {"path": "later.wav", "at": 3}],
            "overlays": [{"path": "mark.png", "start": 0.5, "duration": 1, "fadeOut": 0.4},
                         {"path": "later.png", "start": 1.9}],
        }))
        result = run_cli("preview", "--plan", plan, "--frames", "30:54", "--width", 0)
        self.assertEqual(result["clipsUsed"], ["dark"])
        raw = ff("-i", result["output"], "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
        pixels = np.frombuffer(raw, np.uint8).reshape(-1, 180, 320, 3)
        self.assertGreater(pixels[1, 16, 16, 1], 220)
        self.assertAlmostEqual(int(pixels[9, 16, 16, 1]), 128, delta=18)
        self.assertLess(pixels[-1].max(), 15)
        self.assertGreater(pixels[1, 90:].max(), 150)
        self.assertLess(pixels[10, 90:].max(), 15)
        # The excerpt starts on an untagged PNG, the master on BT.709 video.
        # Their overlay colors must agree throughout the fade.
        full = json.loads(plan.read_text())
        for key in ("sfx", "overlays"):
            full[key] = full[key][:1]  # Exclude the deliberately missing off-window fixtures.
        Path("full.json").write_text(json.dumps(full))
        mix.mix_video("master.mp4", plan_path="full.json", crf=26)
        raw = ff("-i", "master.mp4", "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
        master = np.frombuffer(raw, np.uint8).reshape(-1, 180, 320, 3)
        np.testing.assert_allclose(pixels[:, 16, 16], master[30:54, 16, 16], atol=8)
        samples = np.frombuffer(ff("-i", result["output"], "-vn", "-ac", 1, "-ar", 48000,
                                   "-f", "f32le", "-"), dtype="<f4")
        early = np.abs(np.fft.rfft(samples[2400:12000])) / 9600
        late = np.abs(np.fft.rfft(samples[26400:36000])) / 9600
        for hz in (500, 1000):
            self.assertGreater(early[hz // 5], 0.004)
        self.assertLess(max(late[500 // 5], late[1000 // 5]), 0.001)
        result = run_cli("preview", "amb", "--pad", 0.1, "--width", 0)
        self.assertEqual(result["rangeSec"], [0, 1.1])
        self.assertEqual(probe(result["output"])[0]["nb_frames"], "33")

    def test_peek_video_and_atomic_failure(self):
        movie("full.mp4", audio=True, duration=1)
        result = run_cli("preview", "--video", "full.mp4", "--range", "0.2:0.7", "--out", "cut.mp4")
        self.assertEqual([result[k] for k in ("ok", "mode", "width", "height", "durationSec")],
                         [True, "video", 960, 540, 0.5])
        v, a = probe("cut.mp4")
        self.assertEqual((v["nb_frames"], a["codec_name"]), ("15", "aac"))
        result = run_cli("preview", "--video", "full.mp4", "--frames", "24:100", "--width", 0, "--out", "cut.mp4")
        self.assertEqual((result["rangeSec"], result["width"], result["height"]), ([0.8, 1.0], 320, 180))
        full = run_cli("preview", "--video", "full.mp4", "--width", 0)
        self.assertEqual((full["rangeSec"], full["durationSec"]), ([0, 1], 1))
        old = Path("cut.mp4").read_bytes()
        with patch.object(mix, "_run_ff", side_effect=RuntimeError("mux failure")), self.assertRaises(RuntimeError):
            peek.peek("cut.mp4", video="full.mp4", frames="2:8")
        self.assertEqual(Path("cut.mp4").read_bytes(), old)
        self.assertFalse(list(self.folder.glob("zk-peek-*")))

    def test_cache_fingerprint_threshold_and_missing_dependencies(self):
        asset = self.folder / "asset.bin"
        data = b"a" * (2 * 1024 * 1024)
        asset.write_bytes(data)
        self.assertEqual(build._file_fingerprint(asset), {
            "path": str(asset), "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        })
        data += b"z"
        asset.write_bytes(data)
        dep = build._file_fingerprint(asset)
        self.assertEqual(dep, {
            "path": str(asset), "size": len(data), "mtimeNs": asset.stat().st_mtime_ns,
            "headTailSha256": hashlib.sha256(data[:65536] + data[-65536:]).hexdigest(),
        })
        stamp, out = Path("stamp.json"), Path("clip.mp4")
        out.write_bytes(b"clip")
        record = {"paramsHash": "p", "output": str(out), "outputSha256": build.file_sha256(out), "deps": [dep]}
        for renderer in (None, {}, dict(self.renderer, backend="other"), dict(self.renderer, launch="swiftshader")):
            stamp.write_text(json.dumps(dict(record, renderer=renderer)))
            self.assertIsNone(build._cached_renderer(stamp, out, "p"))
        stamp.write_text(json.dumps(dict(record, renderer=self.renderer)))
        self.assertEqual(build._cached_renderer(stamp, out, "p"), self.renderer)
        self.assertIsNone(build._cached_renderer(stamp, out, "changed"))
        out.write_bytes(b"fake")
        self.assertIsNone(build._cached_renderer(stamp, out, "p"))
        out.write_bytes(b"clip")
        with asset.open("r+b") as f:
            f.seek(-1, 2)
            f.write(b"x")
        os.utime(asset, ns=(dep["mtimeNs"], dep["mtimeNs"]))
        self.assertIsNone(build._cached_renderer(stamp, out, "p"))
        asset.unlink()
        self.assertIsNone(build._cached_renderer(stamp, out, "p"))

    def test_build_cache_tracks_both_renderers_workers_and_cover(self):
        for name in ("page", "poster"):
            Path(f"{name}.html").write_text("<body></body>")
        Path("plan.json").write_text(json.dumps({
            "workers": 4, "clips": [{"html": "page.html", "frames": 15, "workers": 2,
                                      "allowMissing": True, "captureFormat": "png"}],
            "cover": {"html": "poster.html"},
        }))
        self.assertEqual({p.name for p in build._RENDERERS}, {"scene_server.mjs", "web_render.mjs"})
        renderers = tuple(Path(shutil.copy(p, self.folder)) for p in build._RENDERERS)
        self.enterContext(patch.object(build, "_RENDERERS", renderers))

        def write_file(html, dest, **kwargs):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"test")
            return {"renderer": self.renderer, "elapsedSec": 0, "warnings": [f"{html.stem} warning"]}

        def assemble(target, **kwargs):
            target.write_bytes(b"candidate")
            return {}

        def check(hit, *args):
            result = run_cli("build", "--no-qa", "--workers", 6, *args)
            self.assertTrue(result["ok"])
            self.assertIsNone(result["qa"])
            rendered = result["renderedClips"] + result["covers"]
            self.assertEqual(result["renderers"], [self.renderer])
            state = json.loads(Path("build-state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["renderers"], result["renderers"])
            self.assertEqual([c["cached"] for c in rendered], [hit, hit])
            self.assertEqual([c["warnings"] for c in rendered],
                             [[], []] if hit else [["page warning"], ["poster warning"]])
            self.assertEqual(result["warnings"], [] if hit else ["page warning", "poster warning"])
            self.assertEqual(Path(result["covers"][0]["output"]), self.folder / "交付/封面.png")
            self.assertEqual(render.call_count, 0 if hit else 2)
            if not hit:
                options = render.call_args_list[0].kwargs
                self.assertEqual((options["workers"], options["allow_missing"], options["capture_format"]),
                                 (6, True, "png"))
            render.reset_mock()

        with patch.object(build, "render_web_scene", side_effect=write_file) as render, \
             patch.object(build, "mix_video", side_effect=assemble):
            check(False)
            check(True)
            browser = self.folder / "browser.exe"
            with patch.object(build, "find_chrome", return_value=str(browser)):
                for data in (b"one", b"two"):
                    browser.write_bytes(data)
                    check(False)
                    check(True)
            check(False)
            for asset in renderers:
                with self.subTest(asset=asset.name):
                    # Preserve size and mtime so only the content hash changes.
                    stat = asset.stat()
                    asset.write_bytes(b"!" + asset.read_bytes()[1:])
                    os.utime(asset, ns=(stat.st_atime_ns, stat.st_mtime_ns))
                    check(False)
                    check(True)
            check(False, "--force", "--out", "交付/v2.mp4")
            self.assertTrue(Path("交付/v2.mp4").is_file())

    def test_frame_closure_before_render_even_without_qa_and_after_decode(self):
        Path("narration").mkdir()
        tone("narration/vo.wav", 440, 1.8)
        for name in ("a.html", "b.html"):
            Path(name).write_text("<script>window.renderFrame=f=>f</script>")
        plan = Path("plan.json")
        plan.write_text(json.dumps({
            "vo": "narration/vo.wav", "out": "master.mp4", "width": 320, "height": 180,
            "clips": [{"html": "a.html", "frames": 30},
                      {"html": "b.html", "frames": 30, "transition": {"type": "fade", "frames": 6}}],
        }))
        target = Path("master.mp4")
        movie(target, duration=1.8)
        previous = target.read_bytes()
        self.assertEqual(resolve_plan_timeline(plan)["totalFrames"], 54)
        self.assertTrue(qa.qa_video(target, plan_path=plan)["ok"])
        timestamps = Path("narration/timestamps.json")
        timestamps.write_text('{"totalFrames": 60}')
        with patch.object(build, "render_web_scene") as render, patch.object(build, "mix_video") as mux:
            for run_qa in (False, True):
                result = build.build_episode(plan, run_qa=run_qa)
                self.assertFalse(result["ok"])
                self.assertIn("totalFrames", result["error"])
                self.assertIn("54", result["error"])
                self.assertIn("60", result["error"])
            render.assert_not_called()
            mux.assert_not_called()
        self.assertEqual(target.read_bytes(), previous)
        report = qa.qa_video(target, plan_path=plan)
        self.assertFalse(report["ok"])
        self.assertIn("totalFrames", str(report["errors"]))
        timestamps.write_text('{"fps": 24, "totalFrames": 54}')
        self.assertRegex(qa.frame_error(resolve_plan_timeline(plan)), r"fps=24.*fps=30")
        timestamps.write_text('{"totalFrames": 54}')
        self.assertTrue(qa.qa_video(target, plan_path=plan)["ok"])
        movie("short.mp4", duration=1)
        short = qa.qa_video("short.mp4", plan_path=plan)
        self.assertFalse(short["ok"])
        self.assertIn("totalFrames", str(short["errors"]))

    def test_qa_checks_the_selected_srt_against_markdown(self):
        movie("source.mp4", duration=1)
        Path("audio").mkdir()
        omitted = "这一整段重要的操作流程被遗漏了"
        script = "开场。" + omitted + "。结束。"
        Path("口播稿.md").write_text("# **" + script + "**", encoding="utf-8")
        for name, content in (("subtitles", script), ("subtitles-clean", "开场，结束。")):
            Path(f"audio/{name}.srt").write_text("1\n00:00:00,000 --> 00:00:00,900\n" + content + "\n", encoding="utf-8")
        plan = Path("plan.json")
        config = {"clips": ["source.mp4"], "width": 320, "height": 180, "vo": None}
        plan.write_text(json.dumps(config))
        self.assertEqual(qa.qa_video("source.mp4", plan_path=plan)["warnings"], [])
        plan.write_text(json.dumps({**config, "subtitles": "audio/subtitles-clean.srt"}))
        result = run_cli("build")
        self.assertTrue(result["ok"])
        self.assertIn(omitted, str(result["qa"]["warnings"]))
        self.assertIn(omitted, str(result["warnings"]))
        self.assertEqual(result["warningCounts"]["qa"], len(result["qa"]["warnings"]))

    def test_build_plan_paths_ignore_cwd_decoys(self):
        episode = self.folder / "episode"
        for folder, color in ((episode, "red"), (self.folder, "blue")):
            (folder / "sources").mkdir(parents=True)
            ff("-f", "lavfi", "-i", f"color={color}:s=320x180:r=30:d=0.6",
               "-c:v", "libx264", folder / "sources/clip.mp4")
        tone(episode / "sources/tone.wav", 440, 1)
        (episode / "sources/sub.srt").write_text("1\n00:00:00,100 --> 00:00:00,800\nOK\n")
        ff("-f", "lavfi", "-i", "color=white:s=16x16", "-frames:v", 1, episode / "sources/mark.png")
        plan = episode / "plan.json"
        plan.write_text(json.dumps({
            "width": 320, "height": 180, "out": "master.mp4",
            "clips": ["sources/clip.mp4", {"path": "sources/clip.mp4", "duration": 0.4}],
            "vo": "sources/tone.wav", "subtitles": "sources/sub.srt",
            "sfx": [{"path": "sources/tone.wav"}],
            "overlays": [{"path": "sources/mark.png"}], "contactSheet": "work/sheet.jpg",
        }))
        with patch.object(mix, "_render_contact_sheet", wraps=mix._render_contact_sheet) as sheet:
            summary = run_cli("build", "--plan", "episode/plan.json")
            sheet.assert_called_once()
        self.assertNotIn("mix", summary)
        self.assertEqual(summary["output"], str(episode / "master.mp4"))
        self.assertEqual(summary["contactSheet"], str(episode / "work/sheet.jpg"))
        self.assertTrue(Path(summary["contactSheet"]).is_file())
        result = run_cli("build", "--plan", "episode/plan.json", "--verbose")["mix"]
        self.assertEqual([c["path"] for c in result["timeline"]], [str(episode / "sources/clip.mp4")] * 2)
        self.assertEqual(result["output"], summary["output"])
        self.assertEqual(result["contactSheet"], summary["contactSheet"])
        self.assertTrue(Path(result["contactSheet"]).is_file())
        self.assertFalse(Path("work/sheet.jpg").exists())
        self.assertFalse(Path("master.mp4").exists())
        rgb = ff("-i", result["output"], "-vf", "crop=64:64:128:32,scale=1:1,format=rgb24", "-f", "rawvideo", "-")
        self.assertEqual(len(rgb), 30 * 3)
        self.assertTrue(all(r > 200 and b < 40 for r, b in zip(rgb[::3], rgb[2::3])))

    def test_build_qa_hard_failure_preserves_previous_master_and_exits_nonzero(self):
        target = Path("交付/v1.mp4")
        target.parent.mkdir()
        movie(target, duration=1)
        old = target.read_bytes()
        # Damage a slice, preserving the container and packet headers for stream copy.
        damaged = bytearray(old)
        offset = damaged.index(b"mdat") + 4 + 1500
        damaged[offset:offset + 512] = bytes(512)
        Path("clip.mp4").write_bytes(damaged)
        plan = Path("plan.json")
        plan.write_text(json.dumps({"width": 320, "height": 180, "clips": ["clip.mp4"], "out": str(target)}))

        def failed_build(*options):
            proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "zk_native.cli", "build", *options],
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 1, proc.stderr)
            return json.loads(proc.stdout)

        result = failed_build()
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "QA failed with hard errors")
        self.assertTrue(result["qa"]["decodeErrors"])
        self.assertNotIn("mix", result)
        report = self.folder / "work/qa.json"
        self.assertEqual(result["qaReport"], str(report))
        self.assertEqual(result["qa"]["report"], str(report))
        first = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(first["decodeErrors"], result["qa"]["decodeErrors"])
        self.assertIn("streams", first)
        self.assertEqual(target.read_bytes(), old)
        verbose = failed_build("--verbose")
        self.assertEqual(verbose["mix"]["output"], verbose["qa"]["video"])
        self.assertEqual(json.loads(report.read_text(encoding="utf-8")), first)
        self.assertEqual(json.loads(Path("work/qa.failed.json").read_text(encoding="utf-8")), verbose["qa"])
        self.assertFalse(Path("build-state.json").exists())
        self.assertEqual(target.read_bytes(), old)
        self.assertFalse(list(target.parent.glob(".zk-candidate-*")))

        with patch.object(build, "qa_video", side_effect=RuntimeError("interrupted")):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                build.build_episode(plan, run_qa=True)
        self.assertEqual(target.read_bytes(), old)
        self.assertFalse(list(target.parent.glob(".zk-candidate-*")))

    def test_declarative_build_incremental_cache_and_rebuild_after_work_wipe(self):
        src = Path("src")
        src.mkdir()
        kit = self.folder / "kit"
        kit.mkdir()
        for name in ("studio.css", "motion.js", "tokens.json"):
            shutil.copy(STUDIO_KIT_DIR / name, kit)
        self.enterContext(patch.object(web_motion, "STUDIO_KIT_DIR", kit))
        Path("sources").mkdir()
        image = Path("sources/photo.png")
        video = Path("sources/demo.mp4")
        ff("-f", "lavfi", "-i", "color=blue:s=32x32", "-frames:v", 1, image)
        movie(video, duration=0.2)
        (src / "s1.html").write_text("""<!doctype html><html><head>
        <link rel="stylesheet" href="/studio-kit/studio.css"></head>
        <body><main class="studio-stage lab" style="width:320px;height:180px">
        <img src="/project/sources/photo.png">
        <div id="box" style="font:900 40px var(--sans);color:white">AI</div></main>
        <script type="module">
          import { TOKENS, sp, inv } from "/studio-kit/motion.js";
          window.renderFrame = f => {
            const v = sp(f, 0);
            document.getElementById("box").style.opacity = String(inv(f, 0, 4) * v + 0.1);
            document.body.dataset.bg = TOKENS.themes.lab.bg;
          };
        </script></body></html>""", encoding="utf-8")
        (src / "cover.html").write_text("""<!doctype html><html><head>
        <link rel="stylesheet" href="/studio-kit/studio.css"></head>
        <body style="margin:0;background:#F4F2EC"><img src="/project/sources/photo.png">
        <h1 style="font:900 48px var(--sans)">COVER</h1></body></html>""",
            encoding="utf-8")
        (src / "video.html").write_text("""<body><script>
          window.renderFrame = async f => {
            const response = await fetch('/video-frame?src=sources/demo.mp4&f=' + f);
            if (!response.ok) throw Error('video-frame failed');
            await response.arrayBuffer();
            document.body.style.background = 'red';
          };
        </script></body>""")
        if needs_mock_chrome():
            self.mock_chrome(colors=("red",))
            # The fixture executes classic scripts only. Keep all asset requests on the real server.
            for page in (src / "s1.html", src / "cover.html"):
                with page.open("a", encoding="utf-8") as html:
                    html.write("""<script>window.renderFrame = async f => {
                      await (await fetch('/studio-kit/studio.css')).text();
                      document.body.style.background = 'red';
                    };</script>""")
        plan = Path("plan.json")
        plan.write_text(json.dumps({
            "width": 320, "height": 180, "fps": 30, "workers": 1,
            "out": "交付/v1.mp4",
            "cover": [{"html": "src/cover.html", "out": "交付/封面.png", "width": 160, "height": 214},
                      {"html": "src/video.html", "out": "交付/video.png", "width": 160, "height": 214}],
            "clips": [{"html": "src/s1.html", "frames": 6}, {"html": "src/video.html", "frames": 2}],
        }), encoding="utf-8")

        def check_cached(result, image_hit, video_hit):
            for key in ("renderedClips", "covers"):
                self.assertEqual([r["cached"] for r in result[key]], [image_hit, video_hit], key)

        r1 = run_cli("build", "--plan", plan)
        self.assertTrue(r1["ok"])
        check_cached(r1, False, False)
        self.assertTrue(Path("交付/v1.mp4").is_file())
        self.assertTrue(Path("交付/封面.png").read_bytes().startswith(b"\x89PNG"))
        self.assertTrue(r1["qa"]["ok"])
        self.assertEqual(probe("交付/v1.mp4")[0]["nb_frames"], "8")
        self.assertNotIn("mix", r1)
        self.assertEqual(r1["output"], str(self.folder / "交付/v1.mp4"))
        self.assertEqual(r1["frames"], 8)
        report = self.folder / "work/qa.json"
        self.assertEqual(r1["qa"]["report"], str(report))
        full_qa = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(full_qa["video"], r1["output"])
        self.assertEqual(full_qa["streams"]["nbFrames"], 8)
        self.assertEqual(full_qa["warnings"], r1["qa"]["warnings"])
        self.assertEqual(r1["stateFile"], str(self.folder / "build-state.json"))
        state = json.loads(Path(r1["stateFile"]).read_text(encoding="utf-8"))
        self.assertEqual(Path(state["candidate"]), Path("交付/v1.mp4"))
        self.assertEqual(state["candidateSha256"], hashlib.sha256(Path(r1["output"]).read_bytes()).hexdigest())
        self.assertEqual((state["frames"], state["qa"]["status"], state["humanReview"]), (8, "passed", "pending"))
        self.assertFalse(list(Path("交付").glob(".zk-candidate-*")))
        stamp = json.loads(Path("work/.build-cache/s1.json").read_text(encoding="utf-8"))
        self.assertIn(str(kit / "studio.css"), [d["path"] for d in stamp["deps"]])

        check_cached(build.build_episode(plan, run_qa=False), True, True)
        ff("-f", "lavfi", "-i", "color=green:s=32x32", "-frames:v", 1, image)
        check_cached(build.build_episode(plan, run_qa=False), False, True)
        movie(video, duration=0.2, extra=("-vf", "negate"))
        check_cached(build.build_episode(plan, run_qa=False), True, False)
        with (kit / "studio.css").open("a", encoding="utf-8") as css:
            css.write("\nbody { color: navy; }")
        check_cached(build.build_episode(plan, run_qa=False), False, True)

        # Modifying HTML invalidates only the scene clip
        (src / "s1.html").write_text((src / "s1.html").read_text(encoding="utf-8") + "\n<!-- tweak -->", encoding="utf-8")
        r3 = run_cli("build", "--plan", plan, "--verbose")
        self.assertFalse(r3["renderedClips"][0]["cached"])
        self.assertTrue(r3["covers"][0]["cached"])
        self.assertEqual(r3["mix"]["output"], r1["output"])
        self.assertEqual(r3["qa"]["video"], r3["mix"]["output"])
        self.assertEqual(json.loads(report.read_text(encoding="utf-8")), r3["qa"])

        shutil.rmtree(self.folder / "work")
        rebuilt = run_cli("build", "--plan", plan)
        check_cached(rebuilt, False, False)
        self.assertTrue(rebuilt["qa"]["ok"])
        self.assertEqual(probe(rebuilt["output"])[0]["nb_frames"], "8")

    def test_video_frame_still_and_motion_share_grid(self):
        scene = Path("page.html")
        scene.write_text("<body></body>")
        movie("src.mp4", duration=1)
        local = build_opener(ProxyHandler({}))

        def sample(still):
            scene_config = web_motion.scene_config
            def config(*args, **kwargs):
                return {**scene_config(*args, **kwargs), "still": still}
            with patch.object(web_motion, "scene_config", config), \
                 preview.preview_server(scene, project_root=self.folder) as (info, _):
                base = info["url"].split("/__studio__")[0]
                def frame(query):
                    with local.open(f"{base}/video-frame?src=src.mp4&{query}", timeout=8) as r:
                        return r.read()
                # Request off-grid times before frame numbers, on a fresh server per mode.
                shots = [frame(f"t={t}") for t in (0.237, 0.411, 0.999)]
                self.assertEqual(shots, [frame(f"f={f}") for f in (7, 12, 29)])
                self.assertEqual(len(set(shots)), 3)
                # At 24 fps the same tail falls on the first frame of a new, empty bucket.
                self.assertEqual(frame("t=0.999&fps=24"), frame("f=23&fps=24"))
                return shots

        self.assertEqual(sample(True), sample(False))

    def test_web_render_local_frame_range(self):
        scene = Path("scene.html")
        scene.write_text("""<body><script>
          window.renderFrame = f => {
            if (f < 3 || f >= 8) throw Error('out of range: ' + f);
            document.body.style.background = f % 2 ? 'blue' : 'red';
          };
        </script></body>""")
        log = self.mock_chrome(formats=("jpg",))
        result = web_motion.render_web_scene(scene, "range.mp4", frames=30, start_frame=3, end_frame=8,
                                              workers=8, width=320, height=180)
        self.assertEqual([result[k] for k in ("startFrame", "endFrame", "frames", "workers")], [3, 8, 5, 5])
        self.assertEqual(sum(json.loads(s)["event"] == "capture" for s in log.read_text().splitlines()), 5)
        rgb = ff("-i", "range.mp4", "-vf", "scale=1:1,format=rgb24", "-f", "rawvideo", "-")
        self.assertEqual([r > b for r, b in zip(rgb[::3], rgb[2::3])], [False, True, False, True, False])
        for start, end in ((-1, 3), (2, 2), (5, 4), (2, 31)):
            with self.assertRaises(ValueError):
                web_motion.render_web_scene(scene, "bad.mp4", frames=30, start_frame=start, end_frame=end)

    def test_video_frame_preserves_vp9_alpha_and_falls_back_for_vp8(self):
        scene = Path("page.html")
        scene.write_text("<script>window.renderFrame=f=>f</script>")
        rgba = (b"\xff\0\0\0" * 16 + b"\0\xff\0\xff" * 16) * 16
        subprocess.run([find_ffmpeg(), "-v", "error", "-f", "rawvideo", "-s", "32x16", "-r", "30",
                        "-pix_fmt", "rgba", "-i", "-", "-c:v", "libvpx-vp9", "-auto-alt-ref", "0",
                        "-pix_fmt", "yuva420p", "alpha.webm"], input=rgba * 3, check=True)
        ff("-f", "lavfi", "-i", "color=red:s=32x16:r=30:d=0.1", "-c:v", "libvpx", "vp8.webm")
        local = build_opener(ProxyHandler({}))
        with preview.preview_server(scene, project_root=self.folder) as (info, _):
            base = info["url"].split("/__studio__")[0]
            for name, expected in (("alpha.webm", (0, 255)), ("vp8.webm", (255, 255))):
                with local.open(f"{base}/video-frame?src={name}&f=1", timeout=8) as response:
                    self.assertEqual(response.headers["Content-Type"], "image/png")
                    png = response.read()
                    self.assertTrue(png.startswith(b"\x89PNG"))
                    Path("frame.png").write_bytes(png)
                alpha = ff("-i", "frame.png", "-pix_fmt", "rgba", "-f", "rawvideo", "-")[3::4]
                self.assertEqual((min(alpha), max(alpha)), expected)

    def test_video_frame_speed_ramp_bucket_and_gif_support(self):
        project = self.folder / "proj"
        scene = project / "src" / "s.html"
        scene.parent.mkdir(parents=True)
        scene.write_text("<script>window.renderFrame=f=>f</script>")
        movie(project / "src.mp4", duration=1.0)
        ff("-f", "lavfi", "-i", "testsrc2=size=64x64:rate=10:duration=0.4", project / "anim.gif")
        local = build_opener(ProxyHandler({}))
        with preview.preview_server(scene, project_root=project) as (info, _):
            base = info["url"].split("/__studio__")[0]
            # 0.65x non-integer-grid timestamps must succeed and hit burst bucket cleanly
            for f in range(6):
                t = (f / 30.0) * 0.65
                with local.open(f"{base}/video-frame?src=src.mp4&t={t:.3f}", timeout=8) as r:
                    self.assertEqual(r.headers["Content-Type"], "image/jpeg")
                    self.assertTrue(r.read().startswith(b"\xff\xd8"))
            with local.open(f"{base}/project/anim.gif", timeout=5) as r:
                self.assertEqual(r.headers["Content-Type"], "image/gif")
            with local.open(f"{base}/video-frame?src=anim.gif&f=1&fps=10", timeout=8) as r:
                self.assertEqual(r.headers["Content-Type"], "image/png")
                self.assertTrue(r.read().startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
