"""Frame and audio measurements on locally synthesized splice inputs."""
from fractions import Fraction
from pathlib import Path

import numpy as np

from zk_native import splice

if __package__:
    from ._support import Workspace, ff, probe, run_cli, tone
else:
    from _support import Workspace, ff, probe, run_cli, tone


def _master(audio=True, fps="30"):
    # Unique luma per frame lets us check every boundary after lossy re-encoding.
    inputs = ["-f", "lavfi", "-i", f"nullsrc=size=96x54:r={fps}:d=2,geq=lum='N*3+20':cb=128:cr=128"]
    if audio:
        # The high tone occupies exactly the interval removed by the main cut.
        inputs += ["-f", "lavfi", "-i",
                   "aevalsrc='if(lt(t,0.5),0.3*sin(2*PI*500*t),"
                   "if(lt(t,1),0.3*sin(2*PI*4000*t),0.3*sin(2*PI*1000*t)))':s=48000:d=2",
                   "-c:a", "aac"]
    ff(*inputs, "-c:v", "libx264", "-crf", 0, "master.mp4")


def _luma(path):
    raw = ff("-i", path, "-vf", "extractplanes=y", "-f", "rawvideo", "-")
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, 96 * 54).mean(axis=1)


def _audio(path):
    return np.frombuffer(ff("-i", path, "-map", "0:a", "-f", "f32le", "-"), dtype="<f4")


def _tone_level(segment, frequency):
    phase = np.arange(len(segment)) * (-2j * np.pi * frequency / 48000)
    return abs(np.mean(segment * np.exp(phase)))


class SpliceTests(Workspace):
    def test_output_cannot_replace_any_patch(self):
        _master()
        patch = Path("补丁=a b.mp4")
        patch.write_bytes(b"keep patch")
        with self.assertRaisesRegex(ValueError, "--out.*--replace"):
            splice.splice_video("master.mp4", patch, replace=["0:3=master.mp4", f"7:9={patch.resolve()}"])
        self.assertEqual(patch.read_bytes(), b"keep patch")

    def test_replace_exact_frames_preserves_encoded_audio_and_master(self):
        _master()
        original = Path("master.mp4").read_bytes()
        filename = Path("补丁=a b.mp4").resolve()
        ff("-f", "lavfi", "-i", "color=white:size=64x64:r=24:d=0.25", filename)
        result = run_cli("splice", "--base", "master.mp4", "--out", "candidate.mp4",
                         "--replace", f"59:60={filename}", "--replace", f"5:17={filename}",
                         "--replace", f"0:1={filename}", "--verify")
        self.assertTrue(result["ok"] and result["verified"])
        self.assertEqual((result["baseFrames"], result["outputFrames"], result["audioMode"]), (60, 60, "copy"))
        self.assertEqual([op["start"] for op in result["operations"]], [0, 5, 59])
        self.assertTrue(any("extended" in msg for msg in result["warnings"]))
        self.assertEqual(Path("master.mp4").read_bytes(), original)
        expected = _luma("master.mp4")
        expected[5:17] = expected[0] = expected[59] = 235
        np.testing.assert_allclose(_luma("candidate.mp4"), expected, atol=1.2)
        video = probe("candidate.mp4")[0]
        self.assertEqual([video[k] for k in ("codec_name", "width", "height", "avg_frame_rate",
                                             "sample_aspect_ratio", "pix_fmt", "time_base",
                                             "color_space", "color_primaries", "color_transfer")],
                         ["h264", 96, 54, "30/1", "1:1", "yuv420p", "1/90000", "bt709", "bt709", "bt709"])
        audio_bytes = [ff("-i", p, "-map", "0:a", "-c:a", "copy", "-f", "adts", "-")
                       for p in ("master.mp4", "candidate.mp4")]
        self.assertTrue(audio_bytes[0])
        self.assertEqual(*audio_bytes)

    def test_cut_crossfades_only_retained_tones_and_keeps_sync(self):
        _master()
        result = run_cli("splice", "--base", "master.mp4", "--out", "candidate.mp4",
                         "--cut", "15:30", "--verify")
        self.assertTrue(result["verified"])
        self.assertEqual((result["audioMode"], result["outputFrames"]), ("crossfade", 45))
        np.testing.assert_allclose(_luma("candidate.mp4"), np.delete(_luma("master.mp4"), np.s_[15:30]), atol=1.2)
        for stream in probe("candidate.mp4"):
            self.assertAlmostEqual(float(stream["duration"]), 1.5, delta=0.001)
        audio = _audio("candidate.mp4")
        # Both retained tones span the join, including the last 6 ms of the
        # old interval and the first 6 ms of the new one. No deleted tone.
        for start in (24000 - 288, 24000):
            chunk = audio[start:start + 288]
            self.assertGreater(_tone_level(chunk, 500), 0.035)
            self.assertGreater(_tone_level(chunk, 1000), 0.035)
            self.assertLess(_tone_level(chunk, 4000), 0.015)
        self.assertLess(_tone_level(audio[22848:23424], 1000), 0.01)
        self.assertLess(_tone_level(audio[24576:25152], 500), 0.01)

    def test_multiple_cuts_and_replacement_at_fractional_rate(self):
        _master(fps="30000/1001")
        ff("-f", "lavfi", "-i", "color=white:size=96x54:r=30:d=1", "white.mp4")
        result = run_cli("splice", "--base", "master.mp4", "--out", "combined.mp4",
                         "--cut", "32:38", "--cut", "0:3", "--cut", "8:17",
                         "--replace", "17:19=white.mp4", "--cut", "52:60", "--verify")
        self.assertEqual(result["outputFrames"], 34)
        original = _luma("master.mp4")
        expected = np.r_[original[3:8], [235, 235], original[19:32], original[38:52]]
        np.testing.assert_allclose(_luma("combined.mp4"), expected, atol=1.2)
        video, audio = probe("combined.mp4")
        self.assertEqual(Fraction(video["avg_frame_rate"]), Fraction(30000, 1001))
        self.assertAlmostEqual(float(audio["duration"]), 34 * 1001 / 30000, delta=0.001)

    def test_silent_video_and_empty_edits(self):
        _master(audio=False)
        result = splice.splice_video("master.mp4", "silent.mp4", cut=["1:60"], verify=True)
        self.assertEqual((result["outputFrames"], result["audioMode"]), (1, "none"))
        self.assertEqual(len(probe("silent.mp4")), 1)
        with self.assertRaisesRegex(ValueError, "--replace or --cut"):
            splice.splice_video("master.mp4", "noop.mp4")
        self.assertFalse(Path("noop.mp4").exists())

    def test_repeated_splices_at_23976_preserve_the_nominal_clock(self):
        _master(fps="24000/1001")
        # 33 frames at this rate gives non-integral 90 kHz PTS and a rounded
        # final packet duration. The second edit must keep the original rate.
        first = splice.splice_video("master.mp4", "first.mp4", cut=["10:20", "20:25"], verify=True)
        self.assertEqual(first["outputFrames"], 33)
        second = splice.splice_video("first.mp4", "second.mp4", cut=["0:4"], verify=True)
        self.assertEqual((second["outputFrames"], second["audioMode"]), (29, "trim"))
        video, audio = probe("second.mp4")
        self.assertEqual(video["r_frame_rate"], "24000/1001")
        self.assertAlmostEqual(float(audio["duration"]), 29 * 1001 / 24000, delta=.001)

    def test_invalid_edits_and_failed_verification_preserve_existing_output(self):
        _master()
        output = Path("existing.mp4")
        output.write_bytes(b"old output")
        with self.assertRaisesRegex(ValueError, "differ"):
            splice.splice_video("master.mp4", Path(".") / "master.mp4", cut=["0:1"])
        for options in ({"cut": ["0:60"]}, {"cut": ["-1:3"]}, {"cut": ["45:61"]},
                        {"cut": ["40:40"]}, {"replace": ["4:12"]}, {"cut": ["10:20=bad"]},
                        {"cut": ["2:5", "4:6"]}, {"cut": ["4:6"], "replace": ["5:8=x.mp4"]}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                splice.splice_video("master.mp4", output, **options)
        tone("short.wav", 200, duration=0.2)
        ff("-i", "master.mp4", "-i", "short.wav", "-map", "0:v", "-map", "1:a",
           "-c:v", "copy", "-c:a", "aac", "misaligned.mp4")
        with self.assertRaisesRegex(RuntimeError, "A/V duration mismatch"):
            splice.splice_video("misaligned.mp4", output, replace=["0:6=master.mp4"], verify=True)
        self.assertEqual(output.read_bytes(), b"old output")
        self.assertEqual(list(self.folder.glob("zk-splice-*")), [])
