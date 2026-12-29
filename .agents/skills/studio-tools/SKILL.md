---
name: studio-tools
description: AI Video Studio 的首次环境配置与视频制作。配音（tts）、检视与有声抽看（preview）、整期声明式构建（build）、按帧返修（splice）、素材下载、Three.js / MuJoCo / bpy 3D 制作时使用。
---

# 工作室工具速查

从包含 `AGENTS.md`、`.agents/` 与 `_shared/` 的项目根目录解析路径。制作规则见 [AGENTS.md](../../../AGENTS.md)。所有工具限当前项目，勿调用另一份同名安装。运行环境已通过验证时直接进入制作。

## 首次配置或换机

1. 识别操作系统，在项目内复用或创建独立环境。需要 Python 3.12、Node.js 22+、可启动的 Chrome、Edge 或 Chromium，以及同一发行版的 FFmpeg、ffprobe。优先用已有工具。缺项时由 AI 按所在平台从可信源安装，所需权限、账号或网络不可用时明确指出具体阻碍。不要打印密钥、改写其他工作室配置或全局安装本项目。
2. 在项目根目录用 PowerShell 执行以下命令。若已在单期目录，可用 `$root = (Resolve-Path '../../..').Path` 确定根目录。路径有空格时保留调用运算符 `&`。

```powershell
$root = (Get-Location).Path
$shared = Join-Path $root '_shared'
$python = Join-Path $shared '.venv/Scripts/python.exe'
$zk = Join-Path $shared 'zk-native-compiler/zk-native.cmd'
Push-Location -LiteralPath $shared
try {
    if (-not (Test-Path -LiteralPath $python)) { py -3.12 -m venv .venv }
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw '依赖安装失败' }
    & $python -m pip check
    & $zk --help
} finally { Pop-Location }
```

未安装 `py` 启动器可使用已确认版本的 Python 解释器。已有 uv 时也可从 `_shared/` 运行 `uv venv --python 3.12 .venv`（仅首次）和 `uv pip install --python .venv/Scripts/python.exe -r requirements.txt`。清单中两项本地包必须按可编辑方式安装，保留模型、字体和舞台库的相对位置。移动项目后重建本地虚拟环境。

macOS / Linux 的等价入口如下，跨平台运行需另行验证浏览器和 OpenGL。

```sh
root="$PWD"
cd "$root/_shared" || exit 1
python3.12 -m venv .venv
python="$PWD/.venv/bin/python"
"$python" -m pip install -r requirements.txt
zk="$PWD/.venv/bin/zk-native"
"$zk" --help
cd "$root" || exit 1
```

3. 检查 `node --version`。从 `_shared/` 运行 `& $python -c "from zk_native.fonts import *; print(find_ffmpeg(), find_ffprobe(), find_chrome(), find_font_dir())"`。支持 PATH 或临时指定绝对路径 `ZK_FFMPEG_BIN`、`ZK_FFPROBE_BIN`、`ZK_CHROME_BIN`、`ZK_FONT_DIR`。Windows 也可将两份 FFmpeg 可执行文件放入 `_shared/bin/`。用识别出的 FFmpeg 检查 `-encoders` 的 libx264、aac、prores_ks、libvpx-vp9 及 `-filters` 的 ass、loudnorm、ebur128、blackdetect、freezedetect、volumedetect。需要支持 libass，在生成透明 WebM 时还需 VP9 解码。字体使用随附的 `_shared/fonts/`，核对 `studio.css` 中的 6 个文件与字幕用的 `NotoSansSC-Bold.otf`。
4. 验证真实出图与模型。下面命令从根目录执行，预览结果留在临时目录。成功后查看中文、背景和连线。首个测试使用真实浏览器和字体，第二个测试加载全部 5 套模型。需要验证透明仿真时实际用 `render_clip` 输出几帧 MOV，检查前景和 alpha。无头服务器需合适的 OpenGL 环境。

```powershell
$scene = Join-Path $shared 'motion-refs/studio-antippt-reference/scene.html'
$frame = Join-Path ([IO.Path]::GetTempPath()) ("studio-" + [guid]::NewGuid() + ".png")
& $zk preview --html $scene --frame 180 --out $frame
& $python -X utf8 -B -m unittest discover -s "$shared/mujoco-library/tests" -v
# 需要完整回归时执行，使用离线配音测试数据
& $python -X utf8 -B -m unittest discover -s "$shared/zk-native-compiler/tests" -v
```

5. 单独说明可以运行的功能和未验证的功能。配置环境时不要发起计费配音。只有制作新配音才需要凭据，旧工程复用配音、字幕和时间轴。

## 在单期目录运行命令

每次新开终端都先定位本项目。从单期目录运行以下 PowerShell 初始化命令。其他平台使用上面的 `"$zk"` 入口。参数详见 `& $zk <子命令> --help`。

```powershell
$root = (Resolve-Path '../../..').Path
$shared = Join-Path $root '_shared'
$python = Join-Path $shared '.venv/Scripts/python.exe'
$zk = Join-Path $shared 'zk-native-compiler/zk-native.cmd'
```

```powershell
& $zk tts                                        # 读 口播稿.md -> audio/（火山 3.0，按账号自动选音色）
& $zk preview act2                               # 交互预览，act2 换成实际场景文件主名或从 0 起的分幕序号
& $zk preview act2 --frame 320                   # 幕内帧号 320（从 0 计），封面用 preview cover --frame 0
& $zk preview --frames 2820:3060                 # 按编排表全片帧段有声抽看，30 fps 时等价于 --range 94:102
& $zk preview act2 --pad 1                      # 连同前后各 1 秒检查接缝
& $zk preview --video 交付/v1.mp4 --range 94:102  # 已有成片低码率有声切片
& $zk build --check                              # 仅做前置门禁检查，不渲染、不落盘
& $zk build                                      # 读 plan.json 增量渲染、混音烧字幕、出封面并执行 QA
& $zk build --out 交付/v2.mp4                     # 返修另存候选版（--force 全量重渲，--workers N 覆盖并行度）
& $zk splice --base 交付/v1.mp4 --out 交付/v2.mp4 --cut 274:432 --verify   # 已有成片按帧替换/删段（视频 CRF 16 重编码，纯画面替换保留原音轨，避免多次叠加）
```

- **`tts`**：默认使用火山 Seed-TTS 3.0。命令行 `--voice` 优先，否则按稿件位置向上查找最近的 `account.json`，读取 `voice`（`liufei`、`dayi`、`qinqienv` 三选一，24 kHz、1.2× 语速、分段并发，仅压紧首尾与段间拼接静音，保留段内自然语气停顿）。凭据放 `~/.ai-video-studio/voice.env`（或 `$env:AI_VIDEO_VOICE_ENV`），模板在 [voice.env.example](../../../_shared/zk-native-compiler/voice.env.example)。配音会将稿件提交给服务方，密钥由用户在本机填写。特殊读音放本期 `pronunciation.json`。可用 `--direction` 或 3.0 内联情绪标签（如 `[叹气]`、`[sighs]`、`[happy]`）微调，字幕与漏字检查自动剥离标签。
- **`build`**：自动预检，默认开启增量缓存、原稿漏字检查与成片 QA（QA 硬失败不覆盖已有正片、封面与通过版报告）。摘要和 `build-state.json` 记录实际出图的浏览器与启动模式，缓存沿用原记录。`--check` 检查计划、声明的输入、字幕、帧数闭合和工具路径。渲染与口播对齐用 `preview` 实看。

## 最小 `plan.json` 约定

默认 `1920×1080`、30 fps、`audio/vo.wav`、`-14 LUFS`，仅覆盖默认值时填写；`cover` 支持单对象或数组；`contactSheet` 放顶层（不嵌套在 `qa` 下），无旁白或无字幕期次显式写 `"vo": null` / `"subtitles": null`：

```json
{
  "out": "交付/v1.mp4",
  "subtitles": "audio/subtitles.srt",
  "cover": { "html": "src/cover.html", "out": "交付/封面.png", "width": 1080, "height": 1440 },
  "clips": [{ "html": "src/act1.html", "frames": 970 }],
  "sfx": [{ "path": "sources/sfx/ui-toggle.mp3", "at": 5.65, "volumeDb": -16 }]
}
```

## 画面选型与 HTML 场景

先定观众要看清的动作和细节。真实产品能力优先核验实拍，原理和数据关系可用 SVG、Canvas 或 HTML。机器人和工业设备承担主镜头时，先查共享模型与同类往期的资产说明，按型号、结构、材质及运动需求选择 CAD 或其他合适模型。核对许可后把所需资产和依赖复制到本期 `sources/`，按本期镜头重做机位、光照与动作。

- 引入 `/studio-kit/studio.css`（舞台 `<main class="studio-stage editorial">` 默认纯色底，需要网格显式加 `with-grid`）与 `/studio-kit/motion.js`（确定性缓动、`spring`、`cubicBezier`、`loadVideoFrame`、`loadJson`、`renderSpriteSheet`、`renderFilmGrain`、`TOKENS`）。
- 暴露 `window.renderFrame = async function(f) { ... }`：按帧号 `f` 直接计算画面，允许跳帧与倒序；实拍/透明仿真经 `await loadVideoFrame(img, src, { frame: f })` 内存取帧。模板见 [starter.html](../../../_shared/studio-kit/starter.html)。
- **空间关系与 WebGL**：直接 `import * as THREE from "/studio-kit/vendor/three.module.min.js"`（MIT，本地离线可用，无需外网 CDN）。
- **机器人标准仿真**：`import render_kit`，5 模型（`franka_emika_panda`、`unitree_go2`、`unitree_g1`、`shadow_hand`、`inspire_rh56`）与 4 主题（`editorial`、`lab`、`board`、`blueprint`），透明输出使用 `transparent_bg=True`，MOV 用 ProRes 4444，WebM 用 VP9。主题与 CSS 类名一致，色值可从 `TOKENS.themes.lab.bg` 等路径读取（完整 API 见 [render_kit.py](../../../_shared/mujoco-library/render_kit.py)）。
- **精细材质、复杂结构与光追**：用独立环境 `_shared/.venv-bpy/` 中的 Python（Python 3.11 + `bpy 4.5.17 LTS`）离线渲染透明视频或序列帧后合入 HTML。只在需要时安装。

## 动效、音效与外部片源

- **动效检索**：唯一默认入口 [MAP.md](../../../_shared/motion-refs/MAP.md)，复杂转场/数据/运镜优先查源码再改编。
- **音效**：仅从 `_shared/sfx/`（不含 BGM）按 [ATTRIBUTION.md](../../../_shared/sfx/ATTRIBUTION.md) 核对授权后复制到本期 `sources/sfx/`，禁止直接引用 `_shared/motion-refs/` 旧模板音效库或跨工程绝对路径；定制拟音可用当前助手支持的音效能力（无网环境可用程序拟音），产出同样放本期 `sources/`。
- **外部片源下载**：`& $python "$root/.agents/skills/studio-tools/scripts/fetch_footage.py" --url "<URL>" --name "<文件名>"`（仅限有权使用的片源，`--out-dir` 默认 `sources`）。
