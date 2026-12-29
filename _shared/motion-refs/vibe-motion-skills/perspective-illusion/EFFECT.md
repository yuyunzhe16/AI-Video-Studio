# 长焦压缩与空间展开
远处的路灯、货架和行人先叠成一张平面插画，镜头推进时，同一处街景逐渐展开纵深。

保持焦平面的取景宽度 W，水平视场角从约 2° 展开到 25°–90°，相机距离随之变为 `W / (2 × tan(fov / 2))`。转角镜头可偏航 18°–35°，先用 4° 长焦压平，再用 25°–45° 还原层次。

在长焦停留时，让 3–6 个重复物体沿视线方向换位。随后切向侧面，整排物体就变成一条斜线。约 10 秒的循环里，首尾回到同一视角，W 与视场角在对数空间插值。

颜色、法线和深度、无光底色、投影遮罩分层合成。排线锚定在世界坐标，云层随观察方向采样。原场景的 `window.render(ms)` 以毫秒定位画面。

[日景](https://github.com/vibe-motion/skills/tree/main/perspective-illusion) · [街角](https://github.com/vibe-motion/skills/tree/main/perspective-illusion) · [货架](https://github.com/vibe-motion/skills/tree/main/perspective-illusion) · [写实市场](https://github.com/vibe-motion/skills/tree/main/perspective-illusion) · [雨夜](https://github.com/vibe-motion/skills/tree/main/perspective-illusion) · [夜景和人群技巧](reference.md) · [预览](https://github.com/vibe-motion/skills/tree/main/perspective-illusion)
