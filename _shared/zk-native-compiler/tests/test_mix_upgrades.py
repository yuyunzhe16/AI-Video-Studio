"""End-to-end FFmpeg checks for layered video and overlapping clip clocks."""
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

from zk_native import build, mix, peek

if __package__:
    from ._support import Workspace, ff, movie, probe, tone
else:
    from _support import Workspace, ff, movie, probe, tone


def solid(path, color, duration=1, *, audio=False):
    inputs = ["-f", "lavfi", "-i", f"color={color}:s=320x180:r=30:d={duration}"]
    if audio:
        inputs += ["-f", "lavfi", "-i", f"sine=f=700:r=48000:d={duration}", "-c:a", "aac"]
    ff(*inputs, "-c:v", "libx264", "-preset", "fast", "-video_track_timescale", 90000,
       "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
       "-color_range", "tv", path)


def rgb(path):
    data = ff("-xerror", "-i", path, "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    return np.frombuffer(data, np.uint8).reshape(-1, 180, 320, 3)


class MixUpgrades(Workspace):
    def setUp(self):
        super().setUp()
        self.plan = Path("nested/plan.json")
        self.plan.parent.mkdir()

    def save(self, clips, **options):
        self.plan.write_text(json.dumps(dict(width=320, height=180, fps=30, clips=clips, **options)))

    def test_repeated_sfx_probes_once_and_keeps_overlapping_tails(self):
        fx = Path("nested/click.wav")
        plan = {"vo": None, "clips": [], "sfx": [
            {"path": fx, "at": 1}, {"path": fx.resolve(), "at": 9.5}, {"path": fx, "at": 9.75},
        ]}
        with patch.object(mix, "probe", return_value={"format": {"duration": "1"}}) as probe_fx:
            inputs, graph, _ = mix._audio_graph(plan, self.folder, 0, (10, 12), [])
        probe_fx.assert_called_once_with(fx)
        self.assertEqual(inputs.count("-i"), 2)
        self.assertIn("amix=inputs=2", graph[-1])

    def test_contact_sheet_seeks_each_tile_in_row_order(self):
        # A distinct luma per frame makes both the seek and the tile order observable.
        ff("-f", "lavfi", "-i", "nullsrc=s=160x90:d=2:r=30,geq=lum='16+3*N':cb=128:cr=128",
           "-c:v", "libx264", "-crf", 0, "ramp.mp4")
        clips = [{"startSec": i / 2, "durationSec": 0.5} for i in range(4)]
        mix._render_contact_sheet(Path("ramp.mp4"), Path("sheet.jpg"), 2, 2, 2, clips)
        centers = ff("-i", "sheet.jpg", "-vf", "scale=2:2:flags=neighbor:in_range=full:out_range=full",
                     "-pix_fmt", "gray", "-f", "rawvideo", "-")
        # At 55% of each clip the first eligible frames are 9, 24, 39 and 54.
        expected = np.array([9, 24, 39, 54]) * 3 * 255 / 219
        np.testing.assert_allclose(np.frombuffer(centers, np.uint8), expected, atol=2)

    def test_alpha_layers_scale_timing_and_fades(self):
        solid("nested/base.mp4", "black", 2)
        ff("-f", "lavfi", "-i", "color=red@0.5:s=32x32,format=rgba", "-frames:v", 1, "nested/red.png")
        ff("-f", "lavfi", "-i", "color=blue@0.5:s=48x48:r=30:d=0.6,format=yuva444p10le",
           "-f", "lavfi", "-i", "sine=d=0.6", "-c:a", "pcm_s16le",
           "-c:v", "prores_ks", "-profile:v", 4, "nested/blue.mov")
        ff("-f", "lavfi", "-i", "color=lime@0.5:s=48x48:r=30:d=0.6,format=yuva420p",
           "-c:v", "libvpx-vp9", "-lossless", 1, "nested/green.webm")
        self.save(["base.mp4"], overlays=[
            {"path": "red.png", "start": 0.2, "duration": 1.4, "x": 10, "y": 10,
             "width": 64, "height": None, "opacity": 0.5, "fadeIn": 0.4, "fadeOut": 0.4},
            {"path": "blue.mov", "start": 0.6, "duration": None, "x": 50, "y": 50},
            {"path": "green.webm", "start": 0.6, "x": 112, "y": 96},
        ])
        mix.mix_video("master.mp4", plan_path=self.plan)
        self.assertEqual(len(probe("master.mp4")), 1, "overlay audio must stay out of the mix")
        frames = rgb("master.mp4")
        self.assertEqual(len(frames), 60)
        self.assertLess(frames[3].max(), 10)
        np.testing.assert_allclose(frames[24, 64, 28], [64, 0, 0], atol=12)
        np.testing.assert_allclose(frames[24, 60, 60], [32, 0, 128], atol=15)
        np.testing.assert_allclose(frames[24, 116, 128], [0, 128, 0], atol=15)
        for frame in (12, 42):
            np.testing.assert_allclose(frames[frame, 24, 24], [32, 0, 0], atol=12)
        self.assertLess(frames[42, 90:, :].max(), 10)
        self.assertLess(frames[51].max(), 10)

    def test_excerpt_matches_master_vo_sfx_offset_clip_and_transition(self):
        solid("nested/a.mp4", "red", 1)
        solid("nested/b.mp4", "blue", 1, audio=True)
        tone("nested/voice.wav", 410, 1.6)
        tone("nested/fx.wav", 890, 0.45)
        self.save([{"path": "a.mp4", "frames": 30},
                   {"path": "b.mp4", "frames": 30, "transition": {"type": "fade", "frames": 12},
                    "audioOffsetSec": -0.35, "audioVolumeDb": -7}], vo="voice.wav",
                  sfx=[{"path": "fx.wav", "at": 0.58, "volumeDb": -9}])
        built = build.build_episode(self.plan, out_mp4="master.mp4")
        self.assertTrue(built["ok"], built)

        def samples(path):
            return np.frombuffer(ff("-i", path, "-vn", "-ar", 48000, "-ac", 1, "-f", "f32le", "-"), "<f4")

        master = samples("master.mp4")
        pixels = rgb("master.mp4")
        for first, stop in [(9, 17), (22, 41), (33, 47)]:
            with self.subTest(first=first):
                result = peek.peek("part.mp4", plan_path=self.plan, frames=f"{first}:{stop}", width=0)
                self.assertTrue(result["ok"])
                np.testing.assert_allclose(rgb("part.mp4")[:, 90, 160], pixels[first:stop, 90, 160], atol=8)
                # Discard one AAC packet at each boundary, then compare sample-aligned waveforms.
                expected = master[first * 1600 + 1024:stop * 1600 - 1024]
                actual = samples("part.mp4")[1024:1024 + len(expected)]
                self.assertGreater(np.corrcoef(expected, actual)[0, 1], 0.995)
                self.assertLess(np.linalg.norm(actual - expected) / np.linalg.norm(expected), 0.06)

    def test_mixed_cuts_transition_chain_and_j_l_audio(self):
        solid("nested/red.mp4", "red")
        solid("nested/blue.mp4", "blue", audio=True)
        ff("-f", "lavfi", "-i", "color=white:s=32x32", "-frames:v", 1, "nested/logo.png")
        self.save([
            "red.mp4",
            {"path": "blue.mp4", "transition": {"type": "fade", "duration": 0.4},
             "audioVolumeDb": -6, "audioOffsetSec": -0.3},
            "red.mp4",
            {"path": "blue.mp4", "transition": {"type": "wipeleft", "duration": 0.2},
             "audioVolumeDb": -6, "audioOffsetSec": 0.3},
            "red.mp4",
        ], overlays=[{"path": "logo.png", "start": 0.7, "duration": 0.4}])
        result = mix.mix_video("master.mp4", plan_path=self.plan)
        self.assertEqual([(c["startSec"], c["endSec"]) for c in result["timeline"]],
                         [(0, 1), (0.6, 1.6), (1.6, 2.6), (2.4, 3.4), (3.4, 4.4)])
        self.assertEqual(result["videoDurationSec"], 4.4)
        frames = rgb("master.mp4")
        self.assertEqual(len(frames), 132)
        self.assertGreater(frames[24, 16, 16].min(), 240)
        np.testing.assert_allclose(frames[24, 90, 160], [128, 0, 128], atol=18)
        self.assertEqual(frames[47, 90, 160].argmax(), 2)
        self.assertEqual(frames[48, 90, 160].argmax(), 0)
        self.assertEqual({frames[75, 90, x].argmax() for x in (40, 280)}, {0, 2})
        samples = np.frombuffer(ff("-i", "master.mp4", "-vn", "-ac", 1, "-ar", 48000,
                                   "-f", "f32le", "-"), dtype="<f4")
        for t in (0.1, 1.45, 2.52, 3.85):
            self.assertLess(np.abs(samples[int(t * 48000):int((t + 0.08) * 48000)]).max(), 0.001)
        for t in (0.45, 1.05, 2.92, 3.48):
            self.assertGreater(np.abs(samples[int(t * 48000):int((t + 0.08) * 48000)]).max(), 0.01)

    def test_each_overlap_is_an_integer_frame_count(self):
        movie("nested/clip.mp4", duration=1)
        self.save(["clip.mp4", *[
            {"path": "clip.mp4", "transition": {"type": kind, "duration": 0.25}}
            for kind in ("wiperight", "slideleft", "dissolve", "fade")
        ]])
        result = mix.mix_video("out.mp4", plan_path=self.plan)
        self.assertEqual([round(c["startSec"] * 30) for c in result["timeline"]], [0, 22, 44, 66, 88])
        self.assertEqual(result["videoDurationSec"], 118 / 30)
        self.assertEqual(len(rgb("out.mp4")), 118)

    def test_large_j_cut_clamps_to_zero_on_integer_clock(self):
        solid("nested/red.mp4", "red")
        solid("nested/blue.mp4", "blue", audio=True)
        self.save([
            "red.mp4", {"path": "blue.mp4", "audioOffsetSec": -2, "audioVolumeDb": -6,
                        "transition": {"type": "fade", "duration": 0.25}},
        ])
        result = mix.mix_video("out.mp4", plan_path=self.plan)
        self.assertEqual(result["videoDurationSec"], 52 / 30)
        video, audio = probe("out.mp4")
        self.assertLessEqual(abs(float(video["duration"]) - float(audio["duration"])), 1 / 30)
        self.assertEqual([video[k] for k in ("color_space", "color_transfer", "color_primaries")],
                         ["bt709"] * 3)
        samples = np.frombuffer(ff("-i", "out.mp4", "-vn", "-ac", 1, "-ar", 48000,
                                   "-f", "f32le", "-"), dtype="<f4")
        self.assertGreater(np.abs(samples[9600:14400]).max(), 0.01)
        self.assertLess(np.abs(samples[57600:62400]).max(), 0.001)

    def test_bad_graph_inputs_do_not_replace_output_or_leak_scratch(self):
        movie("nested/clip.mp4", duration=1)
        out = Path("master.mp4")
        out.write_bytes(b"keep")
        for options in ({"overlays": {}}, {"overlays": [{"path": "clip.mp4", "opacity": 2}]},
                        {"overlays": [{"path": "clip.mp4", "width": 0}]},
                        {"clips": ["clip.mp4", {"path": "clip.mp4", "transition": {"type": "bad"}}]},
                        {"clips": ["clip.mp4", {"path": "clip.mp4", "transition":
                                                 {"type": "fade", "duration": 1.1}}]}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.save(**{"clips": ["clip.mp4"], **options})
                mix.mix_video(out, plan_path=self.plan)
            self.assertEqual(out.read_bytes(), b"keep")
            self.assertFalse(list(Path.cwd().glob("zk-mix-*")))
