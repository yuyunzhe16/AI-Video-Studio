# 标志描边与分层显现
把标志分成主轮廓、字标和细节，沿原有线条显现，再让细节跟随主形停稳。

1.5 秒的显现可分为 300 ms 预备、750 ms 主动作、450 ms 收尾。相邻部件错开自身时长的 10%–20%，共用一条时间轴，最后回到原始矢量形状。

丝带或签名在交叉处容易提前露出另一段。按交点分割填充区，各自使用独立的描边遮罩和平头端点。沿全局缓动曲线细分各段，可以让笔尖跨越交点时保持连续速度。

[预览](https://github.com/vibe-motion/skills/tree/main/pixel2motion) · [轮廓提取](https://github.com/vibe-motion/skills/tree/main/pixel2motion) · [中心线拟合](https://github.com/vibe-motion/skills/tree/main/pixel2motion) · [SVG 动画](https://github.com/vibe-motion/skills/tree/main/pixel2motion) · [交互展示](https://github.com/vibe-motion/skills/tree/main/pixel2motion)

[线条交叉与显现](references/reveal-patterns.md) · [丝带拟合](references/ribbon-fitting.md) · [节奏参数](references/motion-personality.md) · [动作设计](references/twelve-principles-for-logos.md) · [展示页面结构](references/html-delivery-template.md)
