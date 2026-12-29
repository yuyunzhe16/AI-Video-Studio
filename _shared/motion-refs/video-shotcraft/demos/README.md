# 镜头参考实现

[配方卡](../references/shots/)末尾列出实现位置。示例多以 30 fps、1920×1080 设计，时值、节奏和画面可依内容调整。部分运镜借用 Remotion 的 CameraMotionBlur，其他示例按速度计算方向模糊。

## 共享组件

- `_fixtures/Brand.tsx` — video-shotcraft 品牌件：「镜刻」标志 `<ShotcraftMark>`（可分段描出）、字标
  `<ShotcraftWordmark>`、品牌色 `BRAND`、宣传文案库 `PITCH`（规范见 `assets/brand/BRAND.md`）。仅依赖 react。
- `_fixtures/Look.tsx` — 第二轮的视觉系统：8 套调色板 `LOOKS`（暗场 midnight / aurora / ember / graphite / lime，
  亮场 paper / porcelain / sand）、字号阶梯 `TYPE` 与 `type()`、带主光/余光/地平线光带/暗角/颗粒的
  舞台 `<Stage>`、透视网格地面 `<GridFloor>`、确定性浮尘 `<Dust>`、单次扫光 `<Sheen>`、
  逐字/词/行揭示 `<TextReveal>`、`stagger` / `springAt` / `glow`。第二版 demo 都 import 它；依赖 `./Polish`。
- `_fixtures/Polish.tsx` — 质感工具件：贝塞尔缓动 `EASE` / `ramp` / `mix` / `velocity`、按速度的方向性模糊
  `SpeedBlur`、`softShadow` / `hairline` / `surface` 材质 helper、`Grain` / `Vignette` / `Backdrop`。仅依赖 remotion + react。
- `_fixtures/Fixtures.tsx` — 假 UI 场景件（FakeDashboard / Card / TitleBlock / G 调色板），侧栏/顶栏是
  video-shotcraft 标志与名字（依赖 `./Brand`）。第一版 / 原版落版的 demo 里有二十来个在用。
- `_fixtures/Motion.tsx` — 480×270 设计坐标的 `DesignStage` + E 缓动表 / seg / lerp / rand / useT。
  原版 / 第一版落版的 Motion 系 demo 在用（fracture、bezier-source-converge-merge、radial-wave 等十几个）。
- `_fixtures/PageCam2D.tsx` — 2.5D 页面相机（与 template 的 PageCam 同款坐标数学，self-contained）。
  spotlight-hero-card / type-and-filter / row-embed / list-stack-press / outro-group-photo-launch 在用。
- `_textures/` — 真实页面截图与 `live-layout.json`。用到 `staticFile('textures/live/xxx.png')` 的 demo
  （crash-zoom-punch 两式 / depth-layer-moves / shot-transitions 急刹甩镜 / speed-ramp-freeze 定格标注 /
  spotlight-hero-card / type-and-filter / deck-deal-flyin / row-embed / list-stack-press /
  document-typewriter-reveal / page-waterfall-wall / outro-group-photo-launch）要求把 `_textures/` 下的同名文件
  复制到你项目的 `public/textures/live/`。截图代表"产品既有页面"；页头站名已改成
  video-shotcraft 标志 + 字标（周报页标题为 Shotcraft Weekly），其余页面内容未动。

字体：只用系统字体栈（SF / Helvetica Neue / Iowan Old Style / Avenir Next Condensed / Futura 等 macOS 自带字），
不依赖 `@remotion/google-fonts`。少数 demo 按本机 SF Pro 实测写死了字宽 / 字心坐标（如 letter-drop-physics、
letterform-zoom、beat-step-list-theme-cycle、pill-chip-slot-cycle-handled），换字体或字号要按注释重测；
可变字重动画（font-weight-pump）依赖系统可变字体，没有时退化为阶梯字重。

## 视频卡片

`assets/lib/ClipCard.tsx` 将视频置于可缩放的圆角卡片内，支持片段交叉淡化循环。

```tsx
import { ClipCard } from './assets/lib/ClipCard';

// 素材放 public/clips/demo.mp4；素材短于镜头时传 loopDurationInFrames 开启
// 交叉淡化循环（OffthreadVideo 无 loop prop，播完会冻结）
<ClipCard src="clips/demo.mp4" size={560} caption="AI generated"
  loopDurationInFrames={60} durationInFrames={120} />
```

| 参数 | 默认 | 说明 |
|------|------|------|
| `src` | 必填 | public/ 下视频路径（staticFile 解析） |
| `caption` / `captionSize` | 无 / 17 | 卡片下方 mono 副行；小卡片/远机位 captionSize 提到 ≥32px（Q11） |
| `size` / `radius` | 560 / 20 | 卡片边长（方形素材）/ 圆角 |
| `muted` | true | `false` 时循环交叉淡化音频互补，不叠双全量音轨 |
| `startFrom` | 0 | 从视频第几帧开始播（修剪） |
| `loopDurationInFrames` | 无 | 视频可播放长度（合成帧）→ 开启循环 |
| `loopCrossfadeInFrames` | 8 | 循环层重叠淡化帧数 |
| `durationInFrames` | Composition 时长 | 包围 shot 时长——**务必传**，否则短 shot 嵌长工程会生成不可见层 |

已知坑：
- `durationInFrames` 不传时层数按 Composition 总时长算（短 shot 长工程问题）。
- `startFrom` ≥ 可播放长度、或 step < crossfade 时自动回退单层播放（不循环）。
- 循环素材建议 30fps、方形（运镜骨架按方形卡片标定）。

参考 demo：`demos/ui-entrance/clipcard-looping/ClipCardLooping.tsx`
（回归三场景：muted=false 循环、startFrom>0+循环、短 Sequence 长 Composition）。
