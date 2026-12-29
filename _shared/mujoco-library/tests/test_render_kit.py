"""Studio contracts. Use the real MuJoCo solver and cameras without an OpenGL window."""
import inspect
import json
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

import mujoco
import numpy as np

TESTS = Path(__file__).resolve().parent
LIB = TESTS.parent
sys.path.insert(0, str(LIB))
import render_kit as kit
sys.path.pop(0)

TOKENS = json.loads(kit.TOKENS_JSON.read_text(encoding="utf-8"))
MODELS = json.loads((LIB / "models.json").read_text(encoding="utf-8-sig"))["models"]
MODEL_IDS = {"franka_emika_panda", "unitree_go2", "unitree_g1", "shadow_hand", "inspire_rh56"}
THEMES = {"editorial", "lab", "board", "blueprint"}
MJCF = """<mujoco>
  <option timestep="0.001" gravity="0 0 0"/>
  <worldbody>
    <geom type="plane" size="1 1 .01"/>
    <body name="cube" pos="0 0 .14"><freejoint/><geom type="box" size=".04 .04 .04"/></body>
    <body name="box_toy" pos=".2 0 .14"><geom type="sphere" size=".02"/></body>
  </worldbody>
</mujoco>"""


@contextmanager
def temporary_file(suffix):
    with NamedTemporaryFile(dir=TESTS, suffix=suffix, delete_on_close=False) as handle:
        handle.close()  # Windows must allow MuJoCo to reopen and VideoPipe to replace it.
        yield Path(handle.name)


class StudioModelTests(unittest.TestCase):
    def test_manifest_matches_disk_and_entry_points(self):
        directories = {
            p.name for p in LIB.iterdir() if p.is_dir()
            and p.name not in {"tests", "__pycache__"}
            and not p.name.endswith(".egg-info") and not p.name.startswith(".")
        }
        self.assertEqual(directories, MODEL_IDS)
        self.assertCountEqual([m["modelId"] for m in MODELS], MODEL_IDS)
        for row in MODELS:
            name = row["modelId"]
            with self.subTest(model=name):
                xml = LIB / name / row["entryXml"]
                self.assertTrue(xml.is_file())
                self.assertEqual(xml.suffix, ".xml")
                self.assertEqual(kit.resolve_model_xml(name), xml)
                self.assertEqual(kit.resolve_model_xml(xml), xml)

    def test_real_models_load_with_props_and_one_pedestal(self):
        for row in MODELS:
            name = row["modelId"]
            with self.subTest(model=name):
                model, data = kit.load_studio_model(name, add_pedestal_disc=True)
                self.assertEqual((model.nbody, model.njnt), (row["nbody"], row["njnt"]))
                self.assertTrue(np.isfinite(data.qpos).all())
                self.assertEqual(model.nlight, 3)
                geoms = [model.geom(i).name for i in range(model.ngeom)]
                self.assertEqual(sum(g.endswith("pedestal") for g in geoms), 1)
                if name == "shadow_hand":
                    self.assertGreater(model.body("object").id, 0)
                    np.testing.assert_allclose(model.body("rh_forearm").quat, [1, 0, 0, 0])

    def test_explicit_xml_preserves_bodies_and_rejects_directory_guessing(self):
        with temporary_file(".xml") as xml:
            xml.write_text(MJCF, encoding="utf-8")
            model, _ = kit.load_studio_model(xml, theme="editorial")
            self.assertEqual([model.body(i).name for i in range(1, model.nbody)], ["cube", "box_toy"])
            for invalid in (LIB / "unitree_go2", "unknown_id", xml.with_name("missing.xml"), kit.MODELS_JSON):
                with self.subTest(invalid=invalid), self.assertRaises(FileNotFoundError):
                    kit.resolve_model_xml(invalid)

    def test_four_theme_backgrounds_match_tokens(self):
        self.assertEqual(set(kit.STUDIO_THEMES), THEMES)
        for theme, cfg in kit.STUDIO_THEMES.items():
            color = TOKENS["themes"][theme]["bg"]
            expected = tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
            self.assertEqual(cfg["bg"], expected, theme)
        self.assertEqual(inspect.signature(kit.load_studio_model).parameters["theme"].default, "lab")
        with self.assertRaises(KeyError):
            kit.load_studio_model("shadow_hand", theme="unknown")


class RenderClipTests(unittest.TestCase):
    def setUp(self):
        self.model = mujoco.MjModel.from_xml_string(MJCF)
        self.data = mujoco.MjData(self.model)
        mujoco.mj_forward(self.model, self.data)
        renderer = self.enterContext(patch.object(mujoco, "Renderer"))
        self.renderer = renderer.return_value.__enter__.return_value
        self.rgb = np.full((6, 8, 3), 128, dtype=np.uint8)
        self.renderer.render.return_value = self.rgb
        self.pipe = self.enterContext(patch.object(kit, "VideoPipe", autospec=True))
        self.write = self.pipe.return_value.__enter__.return_value.write

    def render(self, frames, **kwargs):
        return kit.render_clip(self.model, self.data, TESTS / "mock.webm", frames=frames,
                               fps=30, width=8, height=6, **kwargs)

    def test_render_clip_signature_and_result(self):
        params = inspect.signature(kit.render_clip).parameters
        for name in ("post_grade", "measure_luma", "compute_sha256"):
            self.assertNotIn(name, params)
        self.assertEqual(set(self.render(1)), {"out", "frames", "fps", "durationSec", "telemetry"})

    def test_cumulative_time_at_30_fps(self):
        times = []
        result = self.render(300, overlay_fn=lambda f, scene, m, d: times.append(d.time))
        self.assertEqual(self.write.call_count, 300)
        self.assertEqual(result["durationSec"], 10.0)
        self.assertAlmostEqual(self.data.time, 10.0, places=10)
        np.testing.assert_allclose(times, np.arange(1, 301) / 30, rtol=0, atol=0.0005)

    def test_nonzero_start_and_explicit_substeps(self):
        self.data.time = 1.125
        self.render(3, substeps_per_frame=None)
        self.assertAlmostEqual(self.data.time, 1.225)
        self.render(5, substeps_per_frame=7)
        self.assertAlmostEqual(self.data.time, 1.260)
        self.render(2, substeps_per_frame=0)
        self.assertAlmostEqual(self.data.time, 1.260)

    def test_camera_interpolation_and_tracking(self):
        self.assertNotIn("mode", inspect.signature(kit.CameraRig).parameters)
        camera = mujoco.MjvCamera()
        rig = kit.CameraRig(lookat=(0, 0, 0), lookat_end=(1, 2, 3), distance=1, distance_end=3,
                            azimuth=10, azimuth_end=90, elevation=-30, elevation_end=10)
        rig.apply(camera, 0.25)
        u = 0.15625  # smoothstep(1/4)
        np.testing.assert_allclose(camera.lookat, np.array([1, 2, 3]) * u)
        self.assertAlmostEqual(camera.distance, 1 + 2 * u)
        self.assertAlmostEqual(camera.azimuth, 10 + 80 * u)
        self.assertAlmostEqual(camera.elevation, -30 + 40 * u)
        rig.track_body_id = self.model.body("cube").id
        rig.track_offset = (0.1, 0.2, -0.04)
        rig.apply(camera, 1, self.data)
        np.testing.assert_allclose(camera.lookat, [0.1, 0.2, 0.1])

    def test_hooks_real_projection_and_json_telemetry(self):
        scene = self.renderer.scene = mujoco.MjvScene(self.model, maxgeom=32)
        events = []

        def update(data, camera, scene_option):
            mujoco.mjv_updateScene(self.model, data, scene_option, None, camera,
                                   mujoco.mjtCatBit.mjCAT_ALL, scene)

        def step(f, u, model, data):
            events.append(("step", f))
            data.qpos[0] = 0.1 * u

        def overlay(f, scene, model, data):
            events.append(("overlay", f))
            count = scene.ngeom
            kit.SceneOverlays.add_halo(scene, data.xpos[1])
            self.assertEqual(scene.ngeom, count + 1)

        def telemetry(f, projector, model, data):
            events.append(("telemetry", f))
            self.assertLess(projector.project([0, 0, 0.24])[1], 3)
            return {"f": f, "像素": projector.body_px(data, model.body("cube").id)}

        self.renderer.update_scene.side_effect = update
        rig = kit.CameraRig(azimuth=90, elevation=0)
        result = self.render(2, camera_rig=rig, step_fn=step, overlay_fn=overlay, telemetry_fn=telemetry)
        self.assertEqual(events, [(hook, f) for f in (0, 1) for hook in ("step", "overlay", "telemetry")])
        self.assertEqual(self.data.time, 0.0)
        self.assertEqual(result["telemetry"][0]["像素"], [4, 3])
        self.assertGreater(result["telemetry"][1]["像素"][0], 4)
        with temporary_file(".json") as target:
            kit.export_telemetry(target, result)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), result)
            with self.assertRaises(ValueError):
                kit.export_telemetry(target, {"bad": float("nan")})

    def test_transparent_background_keeps_only_foreground_geoms(self):
        seg = np.full((6, 8, 2), -1, dtype=np.int32)
        geom = int(mujoco.mjtObj.mjOBJ_GEOM)
        seg[1:5, 2:6] = [1, geom]
        seg[0, 0] = [0, geom]  # floor
        seg[0, 1] = [1, int(mujoco.mjtObj.mjOBJ_SITE)]
        self.renderer.render.side_effect = [self.rgb, seg]
        self.render(1, transparent_bg=True)
        self.assertTrue(self.pipe.call_args.kwargs["transparent_bg"])
        self.renderer.disable_segmentation_rendering.assert_called_once()
        frame = self.write.call_args.args[0]
        self.assertEqual(frame.shape, (6, 8, 4))
        np.testing.assert_array_equal(frame[..., :3], self.rgb)
        np.testing.assert_array_equal(frame[..., 3] > 0, (seg[..., 0] == 1) & (seg[..., 1] == geom))
        self.assertEqual(frame[2, 3, 3], 255)
        self.assertLess(frame[1, 2, 3], 255)


class EncoderTests(unittest.TestCase):
    def test_rgb_mp4_uses_studio_encoding_and_replaces_atomically(self):
        from zk_native import mix

        with (temporary_file(".mp4") as out,
              patch.object(kit, "_ffmpeg_exe", return_value="ffmpeg"),
              patch.object(kit.subprocess, "Popen") as popen,
              patch.object(mix, "_video_encoding", wraps=mix._video_encoding) as encoding):
            out.write_bytes(b"original")
            popen.return_value.returncode = 0
            with kit.VideoPipe(out, 8, 6, transparent_bg=False) as pipe:
                encoding.assert_called_once_with()
                cmd = popen.call_args.args[0]
                formats = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "-pix_fmt"]
                self.assertEqual(formats, ["rgb24", "yuv420p"])
                self.assertEqual(cmd[cmd.index("-c:v") + 1], "libx264")
                self.assertEqual(cmd[cmd.index("-s") + 1], "8x6")
                self.assertEqual(cmd[-1], str(out.with_suffix(".part.mp4")))
                for shape in ((6, 8, 4), (8, 6, 3)):
                    with self.subTest(shape=shape), self.assertRaisesRegex(ValueError, "Expected RGB frame"):
                        pipe.write(np.zeros(shape, dtype=np.uint8))
                frame = np.arange(6 * 8 * 3, dtype=np.uint8).reshape(6, 8, 3)
                pipe.write(frame)
                popen.return_value.stdin.write.assert_called_once_with(frame.tobytes())
                pipe.part_mp4.write_bytes(b"encoded")
                self.assertEqual(out.read_bytes(), b"original")
            self.assertEqual(out.read_bytes(), b"encoded")
            self.assertFalse(pipe.part_mp4.exists())

    def test_rgb_encode_failure_preserves_previous_output(self):
        with (temporary_file(".mp4") as out,
              patch.object(kit, "_ffmpeg_exe", return_value="ffmpeg"),
              patch.object(kit.subprocess, "Popen") as popen):
            out.write_bytes(b"original")
            popen.return_value.returncode = 1
            with self.assertRaisesRegex(RuntimeError, "FFmpeg encode failed"):
                with kit.VideoPipe(out, 8, 6, crf=20) as pipe:
                    cmd = popen.call_args.args[0]
                    self.assertEqual(cmd[cmd.index("-crf") + 1], "20")
                    pipe.part_mp4.write_bytes(b"incomplete")
            self.assertEqual(out.read_bytes(), b"original")
            self.assertFalse(pipe.part_mp4.exists())

    def test_transparency_uses_one_flag_and_vp9_or_prores(self):
        for api in (kit.VideoPipe, kit.render_clip):
            params = inspect.signature(api).parameters
            self.assertNotIn("alpha", params)
            self.assertIs(params["transparent_bg"].default, False)
        for ext, codec, fmt in ((".webm", "libvpx-vp9", "yuva420p"), (".mov", "prores_ks", "yuva444p10le")):
            with self.subTest(ext=ext), temporary_file(ext) as out:
                with (patch.object(kit, "_ffmpeg_exe", return_value="ffmpeg"),
                      patch.object(kit.subprocess, "Popen") as popen):
                    popen.return_value.returncode = 0
                    with kit.VideoPipe(out, 8, 6, transparent_bg=True) as pipe:
                        cmd = popen.call_args.args[0]
                        self.assertEqual(cmd[cmd.index("-c:v") + 1], codec)
                        formats = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "-pix_fmt"]
                        self.assertEqual(formats, ["rgba", fmt])
                        with self.assertRaises(ValueError):
                            pipe.write(np.zeros((6, 8, 3), dtype=np.uint8))
                        pipe.part_mp4.write_bytes(b"encoded")
                    self.assertEqual(out.read_bytes(), b"encoded")
