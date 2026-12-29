# 产品演示的节奏曲线

Ink Press 是一支 1085 帧的产品演示样例。镜头由静入动，功能演示和短字卡交替，结尾聚合已出现的元素。下表列出这支样片的编排，其他题材可调整顺序或省去字卡。

| 阶段 | 画面与节奏 | 相关镜头 |
|---|---|---|
| 开场 | 墨线描出字标，停留后交给产品全景 | brand-ink-open |
| 聚焦 | 降低页面亮度，推近一张卡片，扫光后回到原位 | spotlight-hero-card |
| 展开 | 发牌、堆叠与搜索、阅读交替，字卡留出换气时间 | deck-deal-flyin、type-and-filter、list-stack-press、row-embed、document-typewriter-reveal |
| 收场 | 从不同方向聚合前文元素，让品牌字标落在中心 | outro-group-photo-launch |

[分镜表](../../template/TEMPLATE.md)给出各段帧区间，实际时序见 [Main.tsx](../../template/src/aifl/Main.tsx) 中的 `AIFL_SHOTS`。
