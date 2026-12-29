# 鱼眼推镜与屏摄纹理
镜头朝目标区域推进，弯曲的扫描线与固定屏幕纹理相叠，形成轻微的摩尔纹。

聚焦点用原图上的 0–1 坐标表示，Y 轴向下。`focusFrom` 和 `focusTo` 定义移动路径。以焦点为原点，半径为 r 的采样偏移为 `p × (1 + strength × r²) / zoom`。

原例的 `strength` 为 1.6，`zoom` 为 2。摩尔纹强度 0.28、频率系数 900、角度 0°。暗角强度 0.85、半径 0.72、柔度 0.45。中心区域畸变较小，适合留给需要读清的内容。

[预览](https://github.com/vibe-motion/skills/tree/main/fisheye-motion) · [原项目](https://github.com/vibe-motion/fisheye-motion) 中的 WebGL 核心位于 `src/lib/FisheyeRenderer.js`。
