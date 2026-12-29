# AI Video Studio

把一篇确认过的口播稿交给能读写本地文件、运行命令的 AI 助手。它根据真实配音安排镜头，编写可逐帧编辑的动画，完成预览、混音、字幕、封面和成片检查。

**从当前目录打开整个项目。** 保留 `.agents/` 和 `_shared/`，让 AI 直接读取文件。无需全局安装 Skill。

## 第一次使用

把下面这段发给你的 AI 助手。

> 请先读根目录 AGENTS.md、我的账号/AGENTS.md 和 .agents/skills/studio-tools/SKILL.md。按首次配置说明，在当前项目内独立配置运行环境，验证中文字体、实际渲染和机器人模型加载。列出已通过的检查及仍缺的条件。暂时不要调用付费服务。

建议从 Windows 和 PowerShell 开始。需要 Python 3.12、Node.js 22+、Chrome 或 Edge、带字幕滤镜的 FFmpeg 和 ffprobe。Python 依赖见 [requirements.txt](_shared/requirements.txt)。下载物不含运行环境、配音密钥或个人项目。支持本机已有工具，AI 也可以按需装到项目内。

## 制作第一期

1. 在 [我的账号/AGENTS.md](我的账号/AGENTS.md) 里写清受众和视觉偏好。想换音色时修改 [account.json](我的账号/account.json) 的 `voice`，可选 `liufei`、`dayi`、`qinqienv`。
2. 自动配音使用火山引擎。参考[凭据模板](_shared/zk-native-compiler/voice.env.example)，把自己的凭据填到项目外的 `~/.ai-video-studio/voice.env`。仅在调用配音时需要，服务可能收费，稿件会发给配音服务。不要把凭据发到聊天或放进项目。
3. 向 AI 提交已经确认的口播稿。也可以先让 AI 起草，定稿后再做视频。

> 使用「我的账号」，按工作室流程制作一期视频。保留以下确认稿原文，按配音设计镜头。先预览最难讲清的一段，再完成正片、封面、标题和简介。口播稿如下……

完整工程在 `我的账号/制作中/期号-片名/`，正片与封面在本期 `交付/`。收到成片后，可以直接告诉 AI 要调整哪句口播对应的画面。确认完成后再归档。

## 想改哪一部分

| 目标 | 从这里开始 |
| --- | --- |
| 了解每一步怎么做 | [通用工作流程](AGENTS.md) · [AI 工具说明](.agents/skills/studio-tools/SKILL.md) |
| 改字形、配色或动态效果 | [HTML 起点](_shared/studio-kit/starter.html) · [主题色](_shared/studio-kit/tokens.json) · [动画函数](_shared/studio-kit/motion.js) |
| 研究镜头和转场 | [动效索引](_shared/motion-refs/MAP.md) · [音效表](_shared/sfx/ATTRIBUTION.md) |
| 制作机器人仿真画面 | [5 套模型](_shared/mujoco-library/models.json) · [渲染工具](_shared/mujoco-library/render_kit.py) |
| 调整配音、渲染或质检 | [制作工具源码](_shared/zk-native-compiler/zk_native/) |

固定工程、音频和字体后，画面按帧计算。更换 AI、重新配音或重新分镜都可能改变结果。浏览器、渲染驱动和编码器也可能带来差异。

新增账号时复制空白模板并修改目录名，避免提交私人稿件、客户文件或账号配置。

## 许可

项目自有代码、工作流程、文档、通用模板和 17 个自产音效采用 [MIT 许可](LICENSE.md)。机器人模型、字体、第三方动效参考和其他组件保留各自的[来源与许可](THIRD_PARTY.md)。
