# 串行延迟图解 · 光路接力与拉远运镜

[场景源码](./scene.html) 共 524 帧，30 fps，约 17.5 秒。暖白开场急推到暗场后，镜头跟随画面上传和指令返回，最后拉远展示累计等待时间。可重点看 `window.renderFrame(f)` 如何用当前帧同时驱动镜头、SVG 光路和 Canvas 时间带。隐藏元素也按帧更新，方便来回拖动检查。

## 单独检视

在单期目录打开 PowerShell。以下命令直接读取参考页，抓拍结果保存到当前目录的 `work/`。

```powershell
$shared = (Resolve-Path '../../../_shared').Path
$zk = Join-Path $shared 'zk-native-compiler/zk-native.cmd'
$scene = Join-Path $shared 'motion-refs/studio-antippt-reference/scene.html'
& $zk preview --html $scene --total-frames 524 --fps 30
& $zk preview --html $scene --frame 180 --out work/relay-180.png
```

第一条预览命令打开交互时间轴，可在第 0 到 523 帧之间跳转。结束交互预览后运行第二条命令，抓取首次上传画面的单帧 PNG。

## 编入单期

把参考页复制到本期 `src/relay.html`，按本期配音调整镜头和帧数。原页自带示范字幕，使用本期统一字幕时移除页内字幕及其渲染逻辑，避免叠字。

将下面的片段对象加入本期 [`plan.json` 的 `clips` 数组](../../../.agents/skills/studio-tools/SKILL.md)，示例帧数对应原场景。

```json
{ "html": "src/relay.html", "frames": 524 }
```

在单期目录用场景名检视。确认全片帧数与配音对齐后，由 `zk-native build` 按计划完成渲染、混音、字幕和质检。

```powershell
& $zk preview relay
& $zk preview relay --frame 180
& $zk build --plan plan.json
```
