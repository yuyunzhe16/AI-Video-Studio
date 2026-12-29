# 程序化游鱼
鱼头沿路径转向，弯曲从身体传到尾部，形成连续的游动节奏。

复用时可把鱼身看成沿轨迹排列的短段，后段依次滞后，越靠近尾部摆幅越大。循环中让前进路线、朝向和尾摆相位同时回到起点，转弯时的节奏就能连续。

[上游预览](https://img.laosunwendao.com/skill-uploads/96d88ab6cb9a4e1ca76abd73db08d888.gif) · [原项目 vibe-motion/procedural-fish](https://github.com/vibe-motion/procedural-fish)

原项目提供透明 MOV 示例，参数文件位于上游的 `shared/project/render-presets/default.json`。
