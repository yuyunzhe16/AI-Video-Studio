# 黑白旋焦转彩色
一束颜色从左向右扫过黑白画面，中心先恢复清晰，边缘的旋转模糊随后收住。

上游预览用 2 秒完成上色。视频在转场中继续运动，定格图片可在最后一帧延长停留。旋焦和横向拖影随时间衰减，终点保留一层柔光。

| 效果 | 示例参数 |
|---|---|
| 旋焦 | `angle=0.0503` 弧度，反号改变方向，`focus_scale=0.9` |
| 色彩前沿 | `front_speed=0.63`，`edge=0.24` |
| 横向模糊 | `motion=0.70`，`blur_power=1.0` |
| 柔光与光束 | `bloom=0.54`，`rays=0.29`，`softness=2.3` |
| 颜色与焦点 | `saturation=0.98`，UV 中心为 (0.5, 0.5)，Y 轴向上 |

[演示](https://github.com/vibe-motion/skills/tree/main/colorize) · [着色器实现](https://github.com/vibe-motion/skills/tree/main/colorize) · [查色表和焦点遮罩](https://github.com/vibe-motion/skills/tree/main/colorize) · [原项目](https://github.com/vibe-motion/colorize)
