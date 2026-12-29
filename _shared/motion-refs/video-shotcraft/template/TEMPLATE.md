# Ink Press 分镜参考

- 规格：1920×1080 @ 30fps，1085 帧（36.2s），SFX-only（无 BGM 版）
- 风格：纸墨琥珀（纸底 `#f2eee6`，墨字，衬线大标题，琥珀强调色）

## 一、片子结构（src/aifl/Main.tsx 的 AIFL_SHOTS）

能量骨架：品牌开场（低）→ 功能段×3 与字卡呼吸位交替（中高/低）→
结尾组装推到全片峰值。两处 wordmark 时刻（开场、收尾）落定后 hold 满 1s。

| # | 帧区间 | 时长 | 场景文件 | 内容 | 对应镜头卡 |
|---|--------|------|----------|------|-----------|
| 1 | 0–220 | 7.3s | live/SceneOpen.tsx | 墨线描画+字标压印开场 → dashboard 全景 → 聚光主角卡（悬浮+光束扫+归位） | brand-ink-open / spotlight-hero-card |
| 2 | 220–275 | 1.8s | PaperTitleCard.tsx | 字卡①"All your team's research, one place to go." | paper-title-card |
| 3 | 275–465 | 6.3s | live/SceneFlyIn.tsx | 牌堆特写环绕 → 发牌飞入网格 → 滚动 → 搜索打字 → 筛选 → 点击推近 | deck-deal-flyin / type-and-filter |
| 4 | 465–565 | 3.3s | live/SceneDetail.tsx | 详情页宏观特写，行元素逐条嵌入 | row-embed |
| 5 | 565–620 | 1.8s | PaperTitleCard.tsx | 字卡②"Paper Radar…"（含 DigitRoll 数字子标） | paper-title-card |
| 6 | 620–725 | 3.5s | live/ScenePapers.tsx | 论文雷达列表堆叠压入 + 计数器落定 | list-stack-press |
| 7 | 725–775 | 1.7s | PaperTitleCard.tsx | 字卡③"Every project, linked to your weekly report." | paper-title-card |
| 8 | 775–885 | 3.7s | live/SceneWbr.tsx | 周报页"自己写自己"打字机揭示 + 历史周报逐条 pop 入侧栏 | document-typewriter-reveal |
| 9 | 885–940 | 1.8s | PaperTitleCard.tsx | 字卡④"The whole team, on the same page." | paper-title-card |
| 10 | 940–1085 | 4.8s | live/SceneOutroLive.tsx | 虚焦 → 元素合影组装 → 铅印字标砸落（riser→impact→sparkle）→ 1s hold | outro-group-photo-launch |

`Main.tsx` 中的叠加层

- **TITLE_CARDS**：四张字卡的文案表（`*词*` = 琥珀斜体强调词，`parseWords` 解析），
  card2 带副标 + 滚动数字
- **CAPTIONS**：底部通栏解说字幕 6 条（绝对帧号表），压在功能段上，字卡/outro 段不加
- **FLASH_CUTS / FlashCut**：暖白闪转场 4 处，`from = 切点 − 5`，两侧各 5f 跨骑接缝
- **SFX 钉帧表**：30+ 条 `{from, src, volume}`，逐条注释对应画面动作；
  keyboard 长样本按语境用 Sequence duration 截断（`sfxDuration`：24f/44f）

## 二、共用地基组件

| 文件 | 作用 | 关键点 |
|------|------|--------|
| live/Scene*.tsx · PaperTitleCard · Caption | 每个场景导出 `*_DEFAULTS`（文案 / 字号 / 色板），并以带默认值的 props 读取 | 换产品时优先改 DEFAULTS 而不是散落的字面量；色值是原 oklch 令牌的 sRGB 渲染值（墨 #13110f · 琥珀 #955905 · 灰墨 #65635f · 深琥珀 #ae6700） |
| live/PageCam.tsx | 2.5D 页面相机——一切"真实页面"镜头的地基 | 整页截图 + 关键帧 `{frame,cx,cy,zoom,rotX/Y/Z,persp}` 插值运镜；children 按页面 CSS px 定位（与 layout.json 同坐标系）；**3D 模式用 CSS `zoom` 做布局级放大**（transform scale 会先降采样再放大导致文字糊）；可选 dof 顶部渐变糊带 |
| PaperTitleCard.tsx | 字卡呼吸位 | 衬线大字逐词入场，accent 词琥珀色；可挂 DigitRoll 数字子标 |
| FlashCut.tsx | 暖白闪转场 | 只盖硬切两侧 10f，不当装饰光效 |
| Caption.tsx | 底部通栏解说 | 等宽小字+字距，入出场各带轻推 |
| DigitRoll.tsx | 里程表数字滚动 | 逐位滚动落定 |
| live-layout.json | 页面元素坐标表 | 每元素 `{x,y,w,h}`（整页 CSS px 坐标系）+ 每页 pageH；场景代码 import 它决定飞行目标位/遮罩位置 |

## 三、素材清单（public/）

- `textures/live/*.png` — 整页 2x 截图（projects-full / detail-full / papers-full /
  wbr-full）、元素切片（card1–10、paper1–5、float-*、nav）、空板
  （projects-empty）、高清特写卡（card4-hires，4x 单独截）
- `audio/*.mp3` — 本片用到的 11 个 SFX（历史固定依赖，来源与未核实项见 `public/audio/ATTRIBUTION.md`）

> 注意：本模板的截图素材来自一个内部研究管理工具（数据为虚构演示数据）。
> 对外分发成片前，务必整套替换为目标产品自己的截图。
