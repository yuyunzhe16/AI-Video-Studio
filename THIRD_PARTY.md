# 来源与许可

项目的[自有部分](LICENSE.md)和第三方内容分别保留各自的许可。使用模板时，先核对本期实际用到的文字、图像、模型、声音和字体。

## 舞台与机器人

| 组件 | 随附文件 | 来源和改动 |
| --- | --- | --- |
| Three.js | [MIT](_shared/studio-kit/vendor/THREE-LICENSE.txt) | [Three.js](https://github.com/mrdoob/three.js) 的本地 ES 模块 |
| Franka Emika Panda | [Apache-2.0](_shared/mujoco-library/franka_emika_panda/LICENSE) | [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/main/franka_emika_panda) 的模型与网格 |
| Unitree Go2 | [BSD-3-Clause](_shared/mujoco-library/unitree_go2/LICENSE) | [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/main/unitree_go2) |
| Unitree G1 | [BSD-3-Clause](_shared/mujoco-library/unitree_g1/LICENSE) | [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/main/unitree_g1) |
| Shadow Hand | [Apache-2.0](_shared/mujoco-library/shadow_hand/LICENSE) | [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/main/shadow_hand) |
| Inspire RH56 | [MIT](_shared/mujoco-library/inspire_rh56/LICENSE) | Omkar Chandrakant Kshirsagar 的 RH56 MJCF 与网格 |

[模型清单](_shared/mujoco-library/models.json)列出本地入口。工作室选取所需场景和网格，灯光、相机、背景与透明输出由 [render_kit.py](_shared/mujoco-library/render_kit.py) 控制。模型用于画面制作，仿真结果不能作为实机性能证明。

## 字体

[字体目录](_shared/fonts/)保留原始二进制文件和版权元数据。对应的 SIL Open Font License 1.1 文本取自 [Google Fonts](https://github.com/google/fonts/tree/main/ofl)，原文件中的署名随字体保留。

| 文件 | 文件内的版权信息 | 许可 |
| --- | --- | --- |
| InstrumentSerif-400.ttf | Copyright 2022 The Instrument Serif Project Authors | [OFL](_shared/fonts/OFL-instrumentserif.txt) |
| Inter-VF.ttf | Copyright 2016 The Inter Project Authors | [OFL](_shared/fonts/OFL-inter.txt) |
| JetBrainsMono-400.ttf、JetBrainsMono-600.ttf | Copyright 2020 The JetBrains Mono Project Authors | [OFL](_shared/fonts/OFL-jetbrainsmono.txt) |
| NotoSansSC-VF.ttf、NotoSansSC-Bold.otf | © 2014–2021 Adobe，VF 文件保留字体名 Source | [OFL](_shared/fonts/OFL-notosanssc.txt) |
| NotoSerifSC-VF.ttf | © 2017–2024 Adobe | [OFL](_shared/fonts/OFL-notoserifsc.txt) |

## 动效与声音

- [HyperFrames Launches](https://github.com/heygen-com/hyperframes-launches/tree/d7ac35069d74a3a437780579b3b7fe2f3eeace5f) 选取时间线、分镜、样式和实现代码。保留 [LICENSE](_shared/motion-refs/hyperframes-launches/LICENSE) 与 [NOTICE](_shared/motion-refs/hyperframes-launches/NOTICE)。摘编版移除了素材和本机路径，并在部分示例中替换了图形和联系信息。上游媒体、商标、外部软件及字体的权利另计。
- [Video Shotcraft](https://github.com/Vincentwei1021/video-shotcraft/tree/16e66b021d9d33096c06a45afcfe5615e581dc72) 的[镜头配方和演示代码](_shared/motion-refs/video-shotcraft/README.md)依照其 [Apache-2.0](_shared/motion-refs/video-shotcraft/LICENSE) 保留署名。摘编版精简了示例资源并替换示例标志。原模板的音频清单仅用于溯源。实际运行上游 Remotion 工程需另查其许可。
- [Vibe Motion](https://github.com/vibe-motion/skills) 相关的 [17 份本地技法笔记](_shared/motion-refs/vibe-motion-skills/README.md)在需要上游模板和预览时提供链接。保留有独立许可的线帘实现及[署名](_shared/motion-refs/vibe-motion-skills/printed-curtain-render/assets/printed-curtain-template/NOTICE.txt)，衍生代码遵循 CC BY-SA 4.0。p5.js 运行库需另行配置。
- [工作室音效表](_shared/sfx/ATTRIBUTION.md)列出随附的 17 个音效。目录不含外部原声库或背景音乐。

## 外部运行环境

Python、Node.js、FFmpeg、浏览器、MuJoCo 引擎及可选 Blender 环境由使用者在本地配置，相关软件沿用各自许可。在线语音合成需由使用者开通服务并确认有权提交相关内容。
