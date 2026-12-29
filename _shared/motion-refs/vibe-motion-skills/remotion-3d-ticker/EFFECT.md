# 透视照片墙
多列照片以不同速度上下滚动，画面两端渐隐，倾斜的排列形成纵深。

每列放两份相同内容，以 `(frame % N) / N` 求本轮进度，N 为该列周期帧数。向上从 0% 移到 −50%，向下反向运动。循环位移等于一整组内容与间隔的总高度。

原组件使用 1000 px 透视距离、X 轴旋转 20°、整体放大 1.2 倍。列宽 400 px，间距 30 px，上下各有 200 px 渐隐遮罩。`durationInSeconds` 控制单列周期，`direction` 取 1 向下、−1 向上。

[预览](https://github.com/vibe-motion/skills/tree/main/remotion-3d-ticker) · [滚动与遮罩实现](https://github.com/vibe-motion/skills/tree/main/remotion-3d-ticker)
