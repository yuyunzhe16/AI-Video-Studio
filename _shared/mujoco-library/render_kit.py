"""MuJoCo studio lighting, frame-driven cameras, projection and video export.

Load a registered model ID or an explicit XML file. The default studio palette
is lab. Background colors come from studio-kit/tokens.json.
"""
from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

import mujoco
import numpy as np
from PIL import Image, ImageDraw

__all__ = [
    "MUJOCO_LIB", "MODELS_JSON", "TOKENS_JSON", "DEFAULT_W", "DEFAULT_H", "DEFAULT_FPS",
    "STUDIO_THEMES", "resolve_model_xml", "load_studio_model", "configure_studio_textures",
    "add_pedestal", "smoothstep", "ease_out_cubic", "CameraRig", "CameraProjector",
    "SceneOverlays", "VideoPipe", "render_clip", "save_camera_check_strip", "export_telemetry",
]

MUJOCO_LIB = Path(__file__).resolve().parent
MODELS_JSON = MUJOCO_LIB / "models.json"
TOKENS_JSON = MUJOCO_LIB.parent / "studio-kit" / "tokens.json"
DEFAULT_W = 1920
DEFAULT_H = 1080
DEFAULT_FPS = 30

_TOKENS = json.loads(TOKENS_JSON.read_text(encoding="utf-8"))


def _token_bg(palette: str) -> tuple[float, float, float]:
    color = _TOKENS["themes"][palette]["bg"]
    r, g, b = bytes.fromhex(color.removeprefix("#"))
    return r / 255, g / 255, b / 255


_LAB_BG = _token_bg("lab")
_BLUEPRINT_BG = _token_bg("blueprint")

STUDIO_THEMES = {
    "lab": {
        "bg": _LAB_BG,
        "floor": (*tuple(min(1.0, c + 0.008) for c in _LAB_BG), 1.0),
        "pedestal": (0.10, 0.13, 0.18, 1.0),
        "pedestal_ring": (0.24, 0.34, 0.48, 1.0),
        "headlight": dict(diffuse=(0.45, 0.47, 0.52), ambient=(0.24, 0.26, 0.30), specular=(0.20, 0.22, 0.26)),
        "lights": [
            dict(pos=(1.6, -1.5, 2.2), dir=(-0.52, 0.48, -0.70), diffuse=(0.98, 0.90, 0.80), specular=(0.42, 0.38, 0.34)),
            dict(pos=(-1.8, 1.2, 1.6), dir=(0.68, -0.45, -0.58), diffuse=(0.30, 0.62, 0.95), specular=(0.35, 0.48, 0.65)),
            dict(pos=(0.0, 1.8, 0.8), dir=(0.0, -0.90, -0.42), diffuse=(0.24, 0.28, 0.36), specular=(0.12, 0.14, 0.18)),
        ],
    },
    "blueprint": {
        "bg": _BLUEPRINT_BG,
        "floor": (*tuple(min(1.0, c + 0.008) for c in _BLUEPRINT_BG), 1.0),
        "pedestal": (0.07, 0.12, 0.20, 1.0),
        "pedestal_ring": (0.06, 0.78, 0.95, 1.0),
        "headlight": dict(diffuse=(0.40, 0.48, 0.58), ambient=(0.22, 0.26, 0.34), specular=(0.24, 0.30, 0.36)),
        "lights": [
            dict(pos=(1.5, -1.6, 2.1), dir=(-0.50, 0.52, -0.69), diffuse=(0.95, 0.76, 0.55), specular=(0.45, 0.38, 0.30)),
            dict(pos=(-1.7, 1.1, 1.5), dir=(0.66, -0.42, -0.62), diffuse=(0.12, 0.82, 0.98), specular=(0.38, 0.62, 0.72)),
            dict(pos=(0.0, 1.6, 0.9), dir=(0.0, -0.88, -0.46), diffuse=(0.18, 0.28, 0.42), specular=(0.14, 0.20, 0.28)),
        ],
    },
    "editorial": {
        "bg": _token_bg("editorial"),
        "solid_sky": True,
        "floor_specular": 0.01,
        "floor_reflectance": 0.0,
        "floor": (0.81, 0.80, 0.775, 1.0),
        "pedestal": (0.69, 0.67, 0.63, 1.0),
        "pedestal_ring": (0.46, 0.43, 0.38, 1.0),
        "headlight": dict(diffuse=(0.26, 0.26, 0.26), ambient=(0.36, 0.36, 0.36), specular=(0.09, 0.09, 0.09)),
        # Broad warm key, cool fill, grazing rim. Only the weaker rim casts a
        # shadow so the floor keeps a single, low-contrast silhouette.
        "lights": [
            dict(pos=(1.6, -1.5, 2.6), dir=(-0.47, 0.44, -0.76), diffuse=(0.61, 0.58, 0.54), specular=(0.24, 0.23, 0.21), castshadow=False),
            dict(pos=(-2.2, -1.0, 1.0), dir=(0.84, 0.38, -0.38), diffuse=(0.23, 0.25, 0.29), specular=(0.08, 0.09, 0.11), castshadow=False),
            dict(pos=(-0.6, 2.2, 1.1), dir=(0.24, -0.87, -0.43), diffuse=(0.32, 0.32, 0.32), specular=(0.21, 0.21, 0.20)),
        ],
    },
}
# Both daylight sets use the same matte floor and three-point lighting.
STUDIO_THEMES["board"] = {
    **STUDIO_THEMES["editorial"],
    "bg": _token_bg("board"),
}

# Recognize RH56's studio_pedestal, kit-generated parts and custom XML pedestals.
_PEDESTAL_PARTS = {
    "pedestal": "pedestal",
    "studio_pedestal": "pedestal",
    "studio_pedestal_ring": "pedestal_ring",
    "kit_pedestal": "pedestal",
    "kit_pedestal_ring": "pedestal_ring",
}


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) ** 3


def resolve_model_xml(model_id: str | Path) -> Path:
    """Resolve a manifest ID or a specific XML file, without guessing directory entries."""
    path = Path(model_id)
    if path.suffix.lower() != ".xml":
        records = json.loads(MODELS_JSON.read_text(encoding="utf-8-sig"))["models"]
        entry = next((m for m in records if m["modelId"] == str(model_id)), None)
        if entry is None:
            raise FileNotFoundError(f"Unknown MuJoCo model ID: {model_id}")
        path = MUJOCO_LIB / entry["modelId"] / entry["entryXml"]
    if not path.is_file():
        raise FileNotFoundError(f"MuJoCo XML not found: {path}")
    return path.resolve()


def configure_studio_textures(
    model: mujoco.MjModel, bg_rgb: tuple[float, float, float], *, solid_sky: bool = False,
) -> None:
    """Replace default MuJoCo skybox/checker textures with a seamless cyclorama matching bg_rgb."""
    rgb = np.asarray(bg_rgb, dtype=float)
    for i in range(model.ntex):
        skybox = model.tex_type[i] == mujoco.mjtTexture.mjTEXTURE_SKYBOX
        if not skybox:
            name = model.texture(i).name.lower()
            if name and not any(k in name for k in ("ground", "floor", "grid", "check", "plane")):
                continue

        start = model.tex_adr[i]
        h, w, nc = model.tex_height[i], model.tex_width[i], model.tex_nchannel[i]
        pixels = model.tex_data[start : start + h * w * nc].reshape(h, w, nc)
        if skybox and not solid_sky:
            # Smooth zenith-to-horizon ramp, broadcast across each row.
            u = np.arange(h) / max(1, h - 1)
            shade = 0.84 + 0.16 * u * u * (3.0 - 2.0 * u)
            pixels[..., :3] = np.clip(shade[:, None, None] * rgb * 255, 0, 255)
        else:
            pixels[..., :3] = np.rint(rgb * 255).clip(0, 255)
        if nc == 4:
            pixels[..., 3] = 255


def add_pedestal(
    worldbody,
    *,
    radius: float = 0.068,
    height: float = 0.022,
    z_top: float = 0.0,
    theme_cfg: dict | None = None,
) -> None:
    cfg = theme_cfg or STUDIO_THEMES["lab"]
    for part, r, half_height, offset in (
        ("pedestal", radius, height / 2, height / 2),
        ("pedestal_ring", radius + 0.002, 0.0018, 0.002),
    ):
        worldbody.add_geom(
            name=f"kit_{part}", type=mujoco.mjtGeom.mjGEOM_CYLINDER,
            size=[r, half_height, 0.0], pos=[0.0, 0.0, z_top - offset],
            rgba=cfg[part], contype=0, conaffinity=0,
        )


def load_studio_model(
    model_id: str | Path,
    *,
    theme: str = "lab",
    upright_hand: bool = True,
    add_pedestal_disc: bool = False,
    pedestal_radius: float = 0.068,
    width: int = DEFAULT_W,
    height: int = DEFAULT_H,
    timestep: float = 0.001,
    extra_setup: Callable[[mujoco.MjSpec], None] | None = None,
) -> tuple[mujoco.MjModel, mujoco.MjData]:
    """Compile a studio scene. Use extra_setup for intentional edits to scene bodies."""
    cfg = STUDIO_THEMES[theme]
    solid_sky = cfg.get("solid_sky", False)
    xml_path = resolve_model_xml(model_id)
    spec = mujoco.MjSpec.from_file(str(xml_path))
    spec.visual.global_.offwidth = width
    spec.visual.global_.offheight = height
    spec.option.timestep = timestep
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST

    # Preserve all scene bodies while replacing the lights with the studio rig.
    for light in list(spec.lights):
        spec.delete(light)
    for idx, light in enumerate(cfg["lights"]):
        spec.worldbody.add_light(
            name=f"kit_light_{idx}", type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL, **light,
        )

    hl = cfg["headlight"]
    spec.visual.headlight.diffuse = list(hl["diffuse"])
    spec.visual.headlight.ambient = list(hl["ambient"])
    spec.visual.headlight.specular = list(hl["specular"])

    # Ensure clean studio skybox & matte floor
    if not any(t.type == mujoco.mjtTexture.mjTEXTURE_SKYBOX for t in spec.textures):
        spec.add_texture(
            name="kit_skybox", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX,
            builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT, width=64, height=64,
            rgb1=cfg["bg"], rgb2=cfg["bg"],
        )

    floor_mat = spec.add_material(
        name="kit_studio_floor_mat", rgba=cfg["floor"], shininess=0.06,
        specular=cfg.get("floor_specular", 0.03), reflectance=cfg.get("floor_reflectance", 0.02),
    )
    spec.visual.map.fogstart = 4.5
    spec.visual.map.fogend = 14.0
    spec.visual.rgba.fog = [*cfg["bg"], 1.0]
    spec.visual.rgba.haze = [*cfg["bg"], 1.0]

    has_plane = False
    for g in spec.worldbody.geoms:
        if g.type == mujoco.mjtGeom.mjGEOM_PLANE:
            has_plane = True
            g.material = floor_mat.name
            g.rgba = list(cfg["floor"])
            if solid_sky:
                # Zero XY half-sizes draw the plane to the horizon, hiding
                # finite stage corners. MuJoCo planes already collide infinitely.
                g.size[:2] = 0.0
        elif solid_sky and g.name in _PEDESTAL_PARTS:
            g.rgba = list(cfg[_PEDESTAL_PARTS[g.name]])
    if not has_plane:
        spec.worldbody.add_geom(
            name="kit_floor", type=mujoco.mjtGeom.mjGEOM_PLANE,
            size=[0.0, 0.0, 0.01] if solid_sky else [4.0, 4.0, 0.01],
            pos=[0.0, 0.0, -0.022], material=floor_mat.name, rgba=cfg["floor"],
            contype=0, conaffinity=0,
        )

    if upright_hand and xml_path.parent == MUJOCO_LIB / "shadow_hand":
        for body in spec.bodies:
            if body.name in ("rh_forearm", "lh_forearm"):
                body.pos = [0.0, 0.0, 0.0]
                body.quat = [1.0, 0.0, 0.0, 0.0]

    if add_pedestal_disc and not any(
        _PEDESTAL_PARTS.get(g.name) == "pedestal" for g in spec.worldbody.geoms
    ):
        add_pedestal(spec.worldbody, radius=pedestal_radius, theme_cfg=cfg)

    if extra_setup is not None:
        extra_setup(spec)

    model = spec.compile()
    configure_studio_textures(model, cfg["bg"], solid_sky=solid_sky)
    data = mujoco.MjData(model)
    if model.nkey > 0:
        mujoco.mj_resetDataKeyframe(model, data, 0)
    mujoco.mj_forward(model, data)
    return model, data


@dataclass
class CameraRig:
    """Deterministic frame-driven camera rig."""
    lookat: tuple[float, float, float] = (0.0, 0.0, 0.14)
    lookat_end: tuple[float, float, float] | None = None
    distance: float = 0.55
    distance_end: float | None = None
    azimuth: float = 135.0
    azimuth_end: float | None = None
    elevation: float = -16.0
    elevation_end: float | None = None
    track_body_id: int = -1
    track_offset: tuple[float, float, float] = (0.0, 0.0, 0.0)
    ease: str = "smoothstep"

    def apply(self, cam: mujoco.MjvCamera, progress: float, data: mujoco.MjData | None = None) -> None:
        if self.ease == "ease_out":
            u = ease_out_cubic(progress)
        elif self.ease == "smoothstep":
            u = smoothstep(progress)
        else:
            u = max(0.0, min(1.0, progress))
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        la0 = np.array(self.lookat, dtype=float)
        la1 = np.array(self.lookat_end if self.lookat_end is not None else self.lookat, dtype=float)
        la = la0 + (la1 - la0) * u
        if self.track_body_id >= 0 and data is not None:
            la = data.xpos[self.track_body_id] + np.array(self.track_offset, dtype=float)
        cam.lookat[:] = la
        d1 = self.distance_end if self.distance_end is not None else self.distance
        a1 = self.azimuth_end if self.azimuth_end is not None else self.azimuth
        e1 = self.elevation_end if self.elevation_end is not None else self.elevation
        cam.distance = self.distance + (d1 - self.distance) * u
        cam.azimuth = self.azimuth + (a1 - self.azimuth) * u
        cam.elevation = self.elevation + (e1 - self.elevation) * u


class SceneOverlays:
    """Deterministic 3D in-scene MuJoCo visual overlays (arrows, halos, tendons, trajectories)."""

    @staticmethod
    def add_arrow(scene: mujoco.MjvScene, p_from, p_to, radius: float = 0.014, rgba=(1.0, 0.36, 0.08, 1.0), emission: float = 0.55) -> None:
        if scene.ngeom >= scene.maxgeom:
            return
        g = scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(g, mujoco.mjtGeom.mjGEOM_ARROW, np.ones(3), np.asarray(p_to, float), np.eye(3).ravel(), np.asarray(rgba, np.float32))
        mujoco.mjv_connector(g, mujoco.mjtGeom.mjGEOM_ARROW, float(radius), np.asarray(p_from, float), np.asarray(p_to, float))
        g.emission = float(emission)
        scene.ngeom += 1

    @staticmethod
    def add_halo(scene: mujoco.MjvScene, pos, radius: float = 0.018, rgba=(0.95, 0.45, 0.12, 0.78), emission: float = 0.75) -> None:
        if scene.ngeom >= scene.maxgeom:
            return
        g = scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(g, mujoco.mjtGeom.mjGEOM_SPHERE, np.array([radius, radius, radius], float), np.asarray(pos, float), np.eye(3).ravel(), np.asarray(rgba, np.float32))
        g.emission = float(emission)
        scene.ngeom += 1

    @staticmethod
    def add_segment(scene: mujoco.MjvScene, p0, p1, radius: float = 0.003, rgba=(0.08, 0.85, 0.78, 0.95), emission: float = 0.60) -> None:
        if scene.ngeom >= scene.maxgeom:
            return
        g = scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(g, mujoco.mjtGeom.mjGEOM_CAPSULE, np.ones(3), np.asarray(p0, float), np.eye(3).ravel(), np.asarray(rgba, np.float32))
        mujoco.mjv_connector(g, mujoco.mjtGeom.mjGEOM_CAPSULE, float(radius), np.asarray(p0, float), np.asarray(p1, float))
        g.emission = float(emission)
        scene.ngeom += 1

    @staticmethod
    def add_trajectory(scene: mujoco.MjvScene, points: Sequence, radius: float = 0.004, rgba=(0.0, 0.85, 1.0, 0.90), emission: float = 0.60) -> None:
        pts = list(points)
        for a, b in zip(pts[:-1], pts[1:]):
            if np.linalg.norm(np.asarray(b) - np.asarray(a)) > 1e-6:
                SceneOverlays.add_segment(scene, a, b, radius=radius, rgba=rgba, emission=emission)


class CameraProjector:
    """Exact OpenGL 3D->2D pixel projector matching MuJoCo's active offscreen scene camera (< 0.1 px)."""

    def __init__(self, scene: mujoco.MjvScene, width: int = DEFAULT_W, height: int = DEFAULT_H):
        self.width = int(width)
        self.height = int(height)
        c = mujoco.mjv_averageCamera(*scene.camera)
        f = np.array(c.forward, dtype=float)
        f /= max(1e-12, np.linalg.norm(f))
        right = np.cross(f, c.up)
        right /= max(1e-12, np.linalg.norm(right))
        up = np.cross(right, f)
        view = np.eye(4)
        view[:3, :3] = [right, up, -f]
        view[:3, 3] = -view[:3, :3] @ c.pos
        n, z = c.frustum_near, c.frustum_far
        bottom, top = c.frustum_bottom, c.frustum_top
        half = (top - bottom) * (self.width / self.height) / 2.0
        l, r = c.frustum_center - half, c.frustum_center + half
        proj = np.array([
            [2 * n / (r - l), 0.0, (r + l) / (r - l), 0.0],
            [0.0, 2 * n / (top - bottom), (top + bottom) / (top - bottom), 0.0],
            [0.0, 0.0, -(z + n) / (z - n), -2 * z * n / (z - n)],
            [0.0, 0.0, -1.0, 0.0],
        ])
        self.view = view
        self.proj = proj
        self.mvp = proj @ view
        self.cam_pos = c.pos.tolist()

    def project(self, point3d) -> list[float]:
        v = self.mvp @ np.r_[np.asarray(point3d, dtype=float), 1.0]
        w = v[3] if abs(v[3]) > 1e-9 else 1e-9
        return [
            round(float((1.0 + v[0] / w) * self.width / 2.0), 2),
            round(float((1.0 - v[1] / w) * self.height / 2.0), 2),
        ]

    def body_px(self, data: mujoco.MjData, body_id: int) -> list[float]:
        return self.project(data.xpos[body_id])


def export_telemetry(json_path: Path, payload: dict) -> None:
    """Write compact UTF-8 JSON, rejecting non-finite numbers."""
    content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(content + "\n", encoding="utf-8")


def _ffmpeg_exe() -> str:
    from zk_native.fonts import find_ffmpeg
    return find_ffmpeg()


class VideoPipe:
    """Atomic video encoder. RGB uses H.264, RGBA uses MOV/ProRes or WebM/VP9."""

    # Match web-render's default CRF: libx264 includes the initial QP in the PPS.
    def __init__(
        self, out_mp4: Path, width: int = DEFAULT_W, height: int = DEFAULT_H,
        fps: int = DEFAULT_FPS, crf: int = 16, *, transparent_bg: bool = False,
    ):
        self.out_mp4 = Path(out_mp4)
        self.transparent_bg = transparent_bg
        self.prores = self.transparent_bg and self.out_mp4.suffix.lower() == ".mov"
        suffix = ".mov" if self.prores else ".webm" if self.transparent_bg else ".mp4"
        self.part_mp4 = self.out_mp4.with_suffix(".part" + suffix)
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.crf = int(crf)
        self.proc = None

    def __enter__(self) -> "VideoPipe":
        self.out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            _ffmpeg_exe(),
            "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgba" if self.transparent_bg else "rgb24",
            "-s", f"{self.width}x{self.height}", "-r", str(self.fps),
            "-i", "pipe:0", "-an",
        ]
        if self.prores:
            cmd += [
                "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                "-alpha_bits", "16", "-vendor", "apl0", "-movflags", "+faststart",
            ]
        elif self.transparent_bg:
            cmd += [
                "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", str(self.crf),
                "-b:v", "0", "-auto-alt-ref", "0", "-row-mt", "1",
            ]
        else:
            # Reuse the exact studio H.264 signature from zk_native.mix so clips stream-copy seamlessly.
            from zk_native.mix import _video_encoding
            enc = _video_encoding() if self.crf == 16 else _video_encoding(crf=self.crf)
            cmd += ["-vf", "setsar=1", *enc, "-movflags", "+faststart"]
        cmd.append(str(self.part_mp4))
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        return self

    def write(self, rgb: np.ndarray) -> None:
        assert self.proc is not None and self.proc.stdin is not None
        expected = (self.height, self.width, 4 if self.transparent_bg else 3)
        if rgb.shape != expected:
            fmt = "RGBA" if self.transparent_bg else "RGB"
            raise ValueError(f"Expected {fmt} frame of shape {expected}, got {rgb.shape}")
        self.proc.stdin.write(np.ascontiguousarray(rgb, dtype=np.uint8).tobytes())

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.proc is None:
            return
        try:
            self.proc.communicate()  # Close the raw video pipe and wait for the muxer.
            if exc_type is None:
                if self.proc.returncode:
                    raise RuntimeError(f"FFmpeg encode failed (rc={self.proc.returncode}) for {self.out_mp4}")
                self.part_mp4.replace(self.out_mp4)
        finally:
            self.part_mp4.unlink(missing_ok=True)


def save_camera_check_strip(samples: list[tuple[str, np.ndarray]], out_jpg: Path, panel_w: int = 640) -> None:
    """Save a crisp 3-panel (start/mid/end) verification strip for instant visual inspection."""
    if not samples:
        return
    panels = []
    for label, rgb in samples:
        im = Image.fromarray(rgb)
        h = int(round(im.height * (panel_w / im.width)))
        im = im.resize((panel_w, h), Image.Resampling.LANCZOS)
        if im.mode == "RGBA":
            y, x = np.ogrid[:h, :panel_w]
            checks = ((x // 16 + y // 16) % 2).astype(np.uint8)
            backdrop = Image.fromarray(np.array([23, 29, 39], dtype=np.uint8) + checks[..., None] * 12)
            backdrop.paste(im, mask=im.getchannel("A"))
            im = backdrop
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, panel_w, 30], fill=(10, 14, 22))
        dr.text((12, 8), label, fill=(240, 245, 255))
        panels.append(im)
    total_w = panel_w * len(panels)
    max_h = max(p.height for p in panels)
    strip = Image.new("RGB", (total_w, max_h), (8, 10, 16))
    for i, p in enumerate(panels):
        strip.paste(p, (i * panel_w, 0))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    strip.save(out_jpg, quality=90)


_OBJ_GEOM_INT = int(mujoco.mjtObj.mjOBJ_GEOM)


def _foreground_lut(model: mujoco.MjModel) -> np.ndarray:
    """Index by geom_id + 1. Both ends are transparent sentinels for invalid IDs."""
    stage = {"kit_floor", "studio_floor", "floor", "ground", *_PEDESTAL_PARTS}
    lut = np.zeros(model.ngeom + 2, dtype=bool)
    for i in range(model.ngeom):
        if model.geom_type[i] != mujoco.mjtGeom.mjGEOM_PLANE and model.geom(i).name not in stage:
            lut[i + 1] = True
    return lut


def _render_rgba(renderer: mujoco.Renderer, rgb: np.ndarray, foreground: np.ndarray) -> np.ndarray:
    """Use the same camera and pose for the RGB and segmentation passes."""
    renderer.enable_segmentation_rendering()
    try:
        seg = renderer.render()
    finally:
        renderer.disable_segmentation_rendering()
    # MuJoCo returns (object id, object type). Background is (-1, -1) and
    # other object types can reuse geom ids, so both channels matter.
    # Cast mjOBJ_GEOM to plain int: comparing int32 array to pybind11 enum triggers slow per-pixel Python calls.
    is_geom = seg[..., 1] == _OBJ_GEOM_INT
    obj_id = seg[..., 0]
    mask = np.zeros(obj_id.shape, dtype=bool)
    if np.any(is_geom):
        idx = obj_id[is_geom]
        mask[is_geom] = foreground[np.clip(idx + 1, 0, foreground.size - 1)]
    # Feather inward only. Never bring sky or floor pixels into the silhouette.
    alpha = np.zeros(mask.shape, dtype=np.uint8)
    ys, xs = np.nonzero(mask)
    if ys.size:
        y0 = max(0, int(ys.min()) - 1)
        y1 = min(mask.shape[0], int(ys.max()) + 2)
        x0 = max(0, int(xs.min()) - 1)
        x1 = min(mask.shape[1], int(xs.max()) + 2)
        sub = mask[y0:y1, x0:x1].astype(np.uint8)
        padded = np.pad(sub, 1, mode="edge")
        neighbors = padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        alpha[y0:y1, x0:x1] = sub * (127 + 32 * neighbors)
    rgba = np.empty((*mask.shape, 4), dtype=np.uint8)
    rgba[..., :3] = rgb
    rgba[..., 3] = alpha
    return rgba


def _step_frame(model, data, t0: float, f: int, fps: int, substeps: int | None) -> None:
    if substeps is not None:
        for _ in range(substeps):
            mujoco.mj_step(model, data)
        return

    # Round the cumulative target, not each frame's step count. A coarse
    # timestep may leave two consecutive frames at the same simulation time.
    dt = float(model.opt.timestep)
    if not math.isfinite(dt) or dt <= 0 or fps <= 0:
        raise ValueError("Expected positive MuJoCo timestep and fps")
    threshold = t0 + (f + 1) / float(fps) - 0.5 * dt
    # A reset or stalled simulation must not trap a render in the step loop.
    for _ in range(math.ceil(1.0 / (fps * dt)) + 2):
        if data.time >= threshold:
            return
        mujoco.mj_step(model, data)
    raise RuntimeError(f"MuJoCo failed to advance to frame {f} (time={data.time})")


def render_clip(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    out_mp4: Path,
    *,
    frames: int,
    fps: int = DEFAULT_FPS,
    width: int = DEFAULT_W,
    height: int = DEFAULT_H,
    camera_rig: CameraRig | None = None,
    step_fn: Callable[[int, float, mujoco.MjModel, mujoco.MjData], None] | None = None,
    overlay_fn: Callable[[int, mujoco.MjvScene, mujoco.MjModel, mujoco.MjData], None] | None = None,
    telemetry_fn: Callable[[int, CameraProjector, mujoco.MjModel, mujoco.MjData], dict] | None = None,
    check_jpg: Path | None = None,
    substeps_per_frame: int | None = None,
    transparent_bg: bool = False,
) -> dict:
    """Render H.264 by default. For transparent_bg choose .mov (ProRes 4444)
    or .webm (VP9, also used for other extensions).

    By default, advance to the nearest physics step at t0 + (f + 1) / fps.
    An explicit substeps_per_frame fixes the number of steps per frame instead.
    A custom step_fn replaces stepping entirely. overlay_fn and telemetry_fn
    see the updated scene and camera before each frame is rendered.
    """
    rig = camera_rig or CameraRig()
    cam = mujoco.MjvCamera()
    opt = mujoco.MjvOption()
    opt.geomgroup[3] = 0
    t0 = float(data.time)

    sample_idxs = {0, frames // 2, frames - 1} if check_jpg is not None else ()
    samples = []
    telemetry_rows = []
    foreground_lut = _foreground_lut(model) if transparent_bg else None

    with mujoco.Renderer(model, height=height, width=width) as renderer, VideoPipe(
        out_mp4, width, height, fps, transparent_bg=transparent_bg,
    ) as pipe:
        for f in range(frames):
            u = f / max(1, frames - 1)
            if step_fn is not None:
                step_fn(f, u, model, data)
            else:
                _step_frame(model, data, t0, f, fps, substeps_per_frame)
            mujoco.mj_forward(model, data)

            rig.apply(cam, u, data)
            renderer.update_scene(data, camera=cam, scene_option=opt)
            if overlay_fn is not None:
                overlay_fn(f, renderer.scene, model, data)
            if telemetry_fn is not None:
                proj = CameraProjector(renderer.scene, width=width, height=height)
                telemetry_rows.append(telemetry_fn(f, proj, model, data))

            rgb = renderer.render()
            frame = _render_rgba(renderer, rgb, foreground_lut) if foreground_lut is not None else rgb
            pipe.write(frame)
            if f in sample_idxs:
                samples.append((f"f{f:04d} ({f/fps:.2f}s)", frame.copy()))

    if check_jpg is not None:
        save_camera_check_strip(samples, check_jpg)

    return {
        "out": str(out_mp4),
        "frames": frames,
        "fps": fps,
        "durationSec": round(frames / float(fps), 3),
        "telemetry": telemetry_rows,
    }
