# 聊天气泡接续
消息依次进入对话区，后一条出现时，前面的气泡一起让出空间。

气泡位置按已出现消息的实际高度累计。包含视频缩略图时，先为缩略图保留空间，图像出现后下方文字就不会跳动。相邻气泡的入场时间可以按消息长短错开。

上游场景 `wechat-chat-motion` 的参数包括画布宽高、帧号和帧率，原例用 30 fps 的透明 ProRes 4444 叠加。具体场景位于原项目的 `shared/features/demoMotion/`。

[预览](https://github.com/vibe-motion/skills/tree/main/wechat-2d-render) · [原项目 sxhzju/wechat-2d](https://github.com/sxhzju/wechat-2d)
