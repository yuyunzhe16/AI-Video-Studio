# 旋转唱片与滚动曲名
唱片匀速旋转，长标题在固定窗口中循环穿过，进度标记单独沿轨道前进。

原组件每 2 秒转一圈，角度为 `360 × frame / (2 × fps)`。两份相同标题并排，6 秒平移整条文字带宽度的一半。进度条以总时长为基准，原例取 10 秒，到末尾停住。

盘面以同心径向渐变表现细密纹路，边缘阴影区分唱片与底座。中心封面随唱片转动，标题与进度条留在固定坐标。

[预览](https://github.com/vibe-motion/skills/tree/main/remotion-vinyl-player) · [唱片、曲名与进度组件](https://github.com/vibe-motion/skills/tree/main/remotion-vinyl-player)
