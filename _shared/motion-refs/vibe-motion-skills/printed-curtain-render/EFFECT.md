# 图案线帘
图案织进每根线的材质坐标，丝线受力散开时，图案跟着拉伸、折叠，再随摆动合拢。

原例在 1200 × 1600 的材质画布上排布图像和文字。40 股丝线采用 Verlet 积分模拟，股与股之间用插值补足视觉密度。图案可按完整显示、填满裁切或拉伸三种方式贴合。横向拨动时，丝线各自响应，图像边缘会自然错开。

[上游预览](https://github.com/vibe-motion/skills/tree/main/printed-curtain-render) · [线帘物理](assets/printed-curtain-template/curtain.js) · [图案映射](assets/printed-curtain-template/print.js) · [素材装配](https://github.com/vibe-motion/skills/tree/main/printed-curtain-render)

## 来源与许可

The bundled curtain engine is adapted from Jason Labbe's **Dynamic ropes 2** and remains licensed under CC BY-SA 4.0. Preserve its source attribution and share adaptations under the same license.

[原作](https://openprocessing.org/sketch/533576) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [完整署名与 p5.js 许可](assets/printed-curtain-template/NOTICE.txt)
