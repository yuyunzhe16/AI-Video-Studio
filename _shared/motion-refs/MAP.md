# 动效参考索引（`_shared/motion-refs/MAP.md`）

> `MAP.md` 是动效检索的唯一默认入口。先从本期内容的真实对象、关系与动作出发，需要技法参考时再按语义查本表。不要默认照搬单一参考页的暗场卡片套路。
> 所有本地路径相对本文件所在目录。配方卡末尾列有示例源码，帧数、频次和风格是原案例参数，可随当期内容调整。

**HyperFrames 素材来源**　[HeyGen / hyperframes-launches](https://github.com/heygen-com/hyperframes-launches) · [本地参考版本 d7ac350](https://github.com/heygen-com/hyperframes-launches/tree/d7ac35069d74a3a437780579b3b7fe2f3eeace5f)

这里的源码用来研究动作、构图和节奏。20 组 [HyperFrames 参考](./hyperframes-launches/) 保留时间线、设计说明与主要实现，第三方原片、字体、标志文件和部分示例运行依赖未随附。按需查上游，使用自己的素材。其余库见[来源与许可](../../THIRD_PARTY.md)。

自建场景可直接引入本地 `/studio-kit/vendor/three.module.min.js`。首装出图请用[光路接力](studio-antippt-reference/README.md)。制作时优先使用 `studio-kit`，不要依赖参考模板的第三方服务、音频或 CDN。

---

## 0. 构图、运镜与节奏参考

[空白起手页](../studio-kit/starter.html)通过 `/studio-kit/` 加载[字体与样式](../studio-kit/studio.css)，可按需从 [motion.js](../studio-kit/motion.js) 导入动效函数。舞台默认使用主题纯色底，无渐变、暗角或网格。需要网格时显式添加 `.with-grid`。

| 案例 | 可借鉴的做法 | 源码路径 |
| :--- | :--- | :--- |
| **空白画布** | `window.renderFrame(f)` 按当前帧计算画面，可异步等待素材解码 | `../studio-kit/starter.html` |
| **暖白切暗场 + 光路接力运镜参考** | 暖白场景急推至暗场 → 沿 3D 光路跟移 → 拉远呈现读数 | `studio-antippt-reference/scene.html` |
| **画面焦点与节奏** | 利用明暗和局部高光引导视线，按信息量安排落定时间，近景保留纹理细节 | `video-shotcraft/references/visual-notes.md` |
| **全片能量曲线骨架** | 低开定场 → 单主角立传 → 高低交替爬升 + 呼吸字卡 → 峰值收场 | `video-shotcraft/references/sequences/promo-energy-arc.md` |
| **迪士尼 12 原则工程化** | 消除代码动画僵硬/轻飘/机械感（预备、挤压、跟随、慢入慢出） | `vibe-motion-skills/disney-animation-rule-skill/EFFECT.md` |
| **半调点阵衔接** | 半调点阵跨镜延续，背景比前景提前 0.1s 开始转场 | `hyperframes-launches/inspector-launch/DESIGN.md` |
| **高对比留白与逐句动作** | 纸墨高对比、字间留白、每句都有明确单点视觉动作的脚本参考 | `hyperframes-launches/hyperframes-launch/STORYBOARD.md` |

---

## 1. 开场钩子与定场（Opening & Hook）

| 动效名称 | 能量 | 核心动作骨架与适用语境（具身热点 / 破题） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **文字镂空穿入实拍** | 中高 | 超粗大标题镂空透出平移画面，停一拍字形 46× 冲入溢出、实拍接管全屏 | `video-shotcraft/references/shots/opening/text-as-mask.md` |
| **八卡公转 + 马克划词** | 中 | 8 张动态画面卡椭圆公转托底，居中标题落定后荧光马克横扫反白（适合全景案例/技术矩阵开场） | `video-shotcraft/references/shots/opening/orbit-ring-title-open.md` |
| **单主角剧场聚光** | 中 | 关灯暗场体积光扫过锁定核心对象，斜推悬浮 + 轮廓光两圈 + 3D 注记（适合单一机型/核心模块立传） | `video-shotcraft/references/shots/opening/spotlight-hero-card.md` |
| **预告片三镜速剪钩子** | 高 | 3 镜 9f 极速高能切片 + 1 拍黑场静默 → 正式破题（适合强冲突/热点开场） | `video-shotcraft/references/shots/rhythm/trailer-grammar-moves.md` |
| **升降臂细节拉升全局** | 中高 | 开场怼在单一数据/代码行特写，相机减速拉升直到整面系统铺满全幅 | `video-shotcraft/references/shots/opening/crane-rise-reveal.md` |
| **断笔悬念成字** | 低→中 | 核心关键词/论文名拆成碎笔画乱序点亮，末段落位瞬间语义成立 | `video-shotcraft/references/shots/opening/stroke-segment-build.md` |
| **星芒弹射主角卡** | 高 | 暗场十字星芒闪现，主角卡片/论文封面高速自旋弹射出镜硬定格 + 扫光 | `video-shotcraft/references/shots/opening/magician-card-flourish.md` |
| **玻璃视窗 + 暖纸解剖** | 中 | 暗底玻璃窗叠加流光视频开场，硬切进暖米网格纸技术解剖底板 | `hyperframes-launches/hyperframes-launch/compositions/glass-intro.html` |
| **工程标尺 + 大括号破题** | 中 | 精密刻度尺家具边框 + 超大 `{ }` 撑开破题，带微色散工业感 | `hyperframes-launches/k3-promo/index.html` |

---

## 2. 实拍 / 仿真舞台包装与画中画（Live Footage & Sim Wrapping）

> 在异步 `window.renderFrame(f)` 中用 `await loadVideoFrame(img, src, { frame: f })` 按需读取实拍或仿真帧，详见[工作室工具速查](../../.agents/skills/studio-tools/SKILL.md)。

| 动效名称 | 能量 | 核心动作骨架与适用语境（全屏、分屏与局部取景） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **圆角视频视窗** | 通用 | 将任意外部视频包裹成可被聚光/3D/四宫格运镜驱动的圆角卡片，支持无缝循环 | `video-shotcraft/assets/lib/ClipCard.tsx` |
| **视窗播→推全屏→叠标注** | 中 | 实拍先在舞台视窗内播 → 播到一半放大铺满全屏 → 全屏上浮现顶栏/标注 → 压暗让位结论卡 | `hyperframes-launches/claude-design-send-hyperframes-launch/STORYBOARD.md` |
| **发光视窗自底升起** | 中 | 暗场科技纹理打底，圆角微发光边框包裹实拍视窗自画底 0.45s 丝滑升入悬浮 | `hyperframes-launches/HF-heygen-stripe/compositions/aroll-rise.html` |
| **品牌色画框包裹翻色** | 中 | 粗品牌色画框包住全屏实拍/录屏；切换模式或阶段时整框同帧硬翻色兼做状态提示 | `video-shotcraft/references/shots/effects/brand-frame-snap.md` |
| **胶片齿孔多实拍横滚** | 中高 | 上下胶片齿孔轨道 + 颗粒质感，多路实拍镜头排成横向胶片带高速掠过 | `hyperframes-launches/hyperframes-launch/compositions/flex-footage.html` |
| **流动→骤停圈注→解冻** | 中高 | 实拍/演示连续播放中非线性减速定格，圈出机械臂末端/失败点解说后再解冻续播 | `video-shotcraft/references/shots/rhythm/speed-ramp-freeze.md` |
| **漫画斜格多机位劈分** | 中高 | 同一真机/仿真动作斜线咔咔劈出 3 个特写机位定格，末格斜边吃屏展开 | `video-shotcraft/references/shots/rhythm/panel-grid-moves.md` |
| **四宫格错拍并行实拍** | 高 | 2×2 四象限并行跑多路实拍/多任务测试，关键拍错开 3–6f 制造密集证明感 | `video-shotcraft/references/shots/rhythm/quad-split-parallel-scenes.md` |
| **3D 悬浮设备/视窗舞台** | 中 | 暗棚空间中悬浮高精设备/玻璃面板承载动态画面，四周留白给关键指标 | `hyperframes-launches/vfx-heygen-combined/DESIGN.md` |
| **屏摄鱼眼推镜 + 黄标** | 中高 | 桶形畸变 + 轻暗角屏摄质感，推镜聚焦核心区域并滑出高对比黄色标注 | `vibe-motion-skills/fisheye-motion/EFFECT.md` |
| **黑白旋焦→彩色扫入** | 中 | 实拍黑白起手带旋焦，强调瞬间彩色从左向右扫入点亮全画（适合高光突破） | `vibe-motion-skills/colorize/EFFECT.md` |

---

## 3. 原理图解、分层架构与信号流（Architecture & Signal Flow）

| 动效名称 | 能量 | 核心动作骨架与适用语境（VLA / ROS2 / 大小脑 / 控制闭环） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **3D 爆炸分层 + 俯冲钻入** | 高 | 系统沿 Z 轴炸开成多层透明板看清层级（感知/规划/控制），再无人机俯冲钻入其中一层 | `video-shotcraft/references/shots/camera/space-camera-moves.md` |
| **暗场飞线光路共振** | 中高 | 光束沿贝塞尔曲线在节点间传递，信号到达时对应的背景光斑同步亮起 | `video-shotcraft/references/shots/effects/glow-flyline-moves.md` |
| **多源贝塞尔汇聚中枢** | 中 | 左侧多路输入（视觉/语言/本体/力觉）沿贝塞尔轨发数据包汇入右侧统一模型 | `video-shotcraft/references/shots/ui-entrance/bezier-source-converge-merge.md` |
| **翻面中枢 + 五路光管** | 中高 | 旧架构快翻 180° 落成新中枢，多路外设/模块同帧弹现并用脉冲光管接通 | `video-shotcraft/references/shots/ui-entrance/integration-hub-map.md` |
| **蓝图扫描线逐件装配** | 中高 | 网格蓝图上激光扫描线自上而下掠过，每过一槽位对应工程模块飞入咬合（全栈技术树） | `video-shotcraft/references/shots/effects/scanline-assemble-flyin.md` |
| **竖向长画布流水线纵览** | 中 | 镜头沿竖向长画布平稳下摇，虚线电流串联 `Step1 → Step2 → Step3` 引擎管道 | `hyperframes-launches/hyperframes-launch/compositions/engine.html` |
| **输入→拆解→输出流水图** | 中 | 左侧代码/指令卡片 → 矢量箭头 → 中间分步扇面 → 右侧结果视窗（算法流程） | `hyperframes-launches/pr-to-video-launch/compositions/feature-flow.html` |
| **指令级联生长拓扑树** | 中 | 输入一条任务指令后，连线先于节点逐层向下级联长出决策树/任务拆解图 | `video-shotcraft/references/shots/interaction/canvas-materialize-moves.md` |
| **全幅数据流地景飞越** | 低→中 | 暗场多条支流线束汇入主干并附悬浮 ID 标签，浅景深低速飞越（宏观算力/数据叙事） | `video-shotcraft/references/shots/opening/dataviz-landscape-open.md` |

---

## 4. 方案对比、痛点翻转与前后反差（Comparison & Paradigm Shift）

| 动效名称 | 能量 | 核心动作骨架与适用语境（旧方案 vs 新范式 / Sim vs Real / 云 vs 端） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **物理分割拉杆对比** | 中 | 两版画面叠放，竖向拉杆先猛甩一拍再慢扫显影（抖动 vs 丝滑、旧架构 vs 新架构） | `video-shotcraft/references/shots/data/before-after-slider-scrub.md` |
| **底色翻转与换词** | 低→高 | 0.36s 内切换全场明暗，借中间的文字留空换入下一句 | `video-shotcraft/references/shots/effects/aurora-bloom-bg-flip.md` |
| **3D 翻卡：方案→实测结果** | 中高 | 一排方法卡片逐张绕 Y 轴翻 180°（侧棱扫光），背面直接翻出大号实测指标 | `video-shotcraft/references/shots/transition/card-flip-reveal.md` |
| **超大胶囊开关二选一** | 中 | 超大 segmented control 特写，光标按下白滑块 8f 切到新模式，图标弹簧替换 | `video-shotcraft/references/shots/interaction/segmented-thumb-hero.md` |
| **斜扫 / 涟漪就地换态** | 中 | 同一结构不动，斜向光刃或点击涟漪扫过之处直接切换成另一种架构/模式 | `video-shotcraft/references/shots/interaction/theme-switch-moves.md` |
| **吐槽旧痛→掀翻换新篇** | 中高 | 暖纸旧痛点页高速向上甩飞出画，露出下方高反差全新解法画布 | `hyperframes-launches/timeline-launch/compositions/act3-not-anymore.html` |
| **评论堆叠→界面演示** | 中 | 多张用户评论依次堆叠，镜头沿 Z 轴穿入后切到新方案的操作界面 | `hyperframes-launches/figma-launch/STORYBOARD.md` |

---

## 5. 硬核数据、性能榜单与实时波形（Data, Benchmarks & Telemetry）

| 动效名称 | 能量 | 核心动作骨架与适用语境（控制频率 / 成功率变化 / 延迟对比） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **活体图表三式（示波/爆轴/点阵）** | 中高 | ① 实时右端写入示波波形（力矩抖动/1kHz控制）；② 新柱爆框逼 Y 轴重标（1×→26×）；③ 点阵聚成数字 | `video-shotcraft/references/shots/data/chart-live-moves.md` |
| **机械仪表满弧自检 / 定针滚带** | 中高 | ① 指针甩满全弧回落真值；② 指针不动刻度带冲刺急刹定格大跳变（延迟/帧率/精度） | `video-shotcraft/references/shots/data/gauge-readout-moves.md` |
| **核心分数重拳砸落** | 高 | 关键 Benchmark 成绩透视急停砸入画面，附带冲击波震动周围对比项 | `video-shotcraft/references/shots/effects/slam-entrance-moves.md` |
| **表盘大弧急刹锁数字** | 高 | 9 个数字沿弧线 96° 急扫刹停，核心数字落位成标题首字（如“66 秒”“1 毫秒”），余数虚散 | `video-shotcraft/references/shots/typography/countdown-arc-scatter.md` |
| **大数递增定格** | 中 | 用缓动曲线控制数字增速，在目标值处减速停稳 | `hyperframes-launches/spacex-launch/compositions/apple-money-count.html` |
| **精密游标尺进度标尺** | 中 | 机械刻度尺游标平滑滑过目标数值并配标注（适合精度误差/毫秒延迟/进度条） | `vibe-motion-skills/ruler-progress-render/EFFECT.md` |
| **深色终端实时 K 线/曲线** | 中 | Canvas 逐帧绘制高精度深色交易/工程监控曲线与动态数值标尺 | `vibe-motion-skills/remotion-candlestick/EFFECT.md` |

---

## 6. 筛选、多路线、论文调研与岗位盘点（Lists, Papers & Careers）

> 可按论文、基准、技术路线或岗位的比较与筛选关系查阅。

| 动效名称 | 能量 | 核心动作骨架与适用语境 | 源码路径 |
| :--- | :---: | :--- | :--- |
| **长卷高速滚动 + 准星急刹** | 高→中 | 长清单/多接口高速模糊滚过，指数减速精准刹停 + 四角 L 形准星同帧咬合目标 | `video-shotcraft/references/shots/data/scroll-brake-moves.md` |
| **横向时间轴巡航急停** | 中高 | 镜头沿水平年代/版本刻度加速掠过，每格卡片弹立短停，末站急停推近（行业演进史） | `video-shotcraft/references/shots/data/timeline-travel.md` |
| **左侧文档慢滚 + 右侧逐条呈现** | 低 | 左侧论文、JD 或报告缩到 35% 缓慢滚动，右侧随口播逐条显示对应结论 | `video-shotcraft/references/shots/ui-entrance/doc-park-left-pill-deal.md` |
| **多选网格单点反黑收敛** | 中低 | 5 个路线/岗位 chip 居中亮相，选中项反黑轻弹、余项压暗退场，下方升起核心结论 | `video-shotcraft/references/shots/interaction/chip-grid-single-select-blackout.md` |
| **论文卡高频叠压堆叠** | 中高 | 深色论文/案例卡每 12f 一张斜向飞入叠压，仅顶卡清晰下层递进虚化（交代调研体量） | `video-shotcraft/references/shots/ui-entrance/research-card-stack-scroll.md` |
| **叠牌展扇抽出主角卡** | 中高 | 多张方案卡自底越落越快叠成牌摞，一键展成扇面后精准抽出核心一张 | `video-shotcraft/references/shots/ui-entrance/card-stack.md` |
| **桌面发牌甩入网格** | 高 | 暗色桌面实体牌堆环绕开局，硬加速发牌填满跑道式俯瞰网格（大量案例/数据资产） | `video-shotcraft/references/shots/ui-entrance/deck-deal-flyin.md` |
| **定焦框内角色/岗位轮换** | 中 | 四角对焦框钉在句中不动，内部头像/岗位图标竖向 spring 切换并伴角色标签同步刷新 | `video-shotcraft/references/shots/ui-entrance/avatar-bracket-carousel.md` |
| **竖向选择器吸附切换** | 中 | 居中焦点药丸静止，多场景/多工种依次穿过并按距离分级虚化、落位微呼吸 | `video-shotcraft/references/shots/interaction/picker-carousel-feature-cycle.md` |
| **压弹堆叠列表 + 计数器** | 中 | 条目自底部逐张飞上摞起，每张落地压弹整摞并驱动右上角计数器跳格 | `video-shotcraft/references/shots/ui-entrance/list-stack-press.md` |
| **卡片空中降落嵌缝亮光** | 中 | 结构化条目带 `rotateX` 降落收平，嵌入瞬间底边掠过一道强调色微光 | `video-shotcraft/references/shots/ui-entrance/row-embed.md` |
| **3D 瀑布墙 / 无限滚动墙** | 中 | 多列案例/论文/数据图在 3D 后仰墙面差速反向滚动，瞬间立出行业广度 | `video-shotcraft/references/shots/ui-entrance/page-waterfall-wall.md` |

---

## 7. 3D 空间运镜与多站点巡览（3D Space & Camera Moves）

| 动效名称 | 能量 | 核心动作骨架与适用语境 | 源码路径 |
| :--- | :---: | :--- | :--- |
| **impress.js 3D 空间站点飞行** | 中 | 多个核心模块散落 3D 空间，相机依次飞行对齐讲解，末步拉远呈现全景地图 | `video-shotcraft/references/shots/camera/basic-3d-scene.md` |
| **俯瞰→光标带路四点巡览** | 中 | 全景俯瞰后相机依次 zoom-in 四个功能区，光标点击起涟漪触发状态响应再拉回 | `video-shotcraft/references/shots/camera/cursor-flyover.md` |
| **贴面低飞 / 60° 强透视侧掠** | 中高 | 镜头贴界面表面游走或页面以 60° 侧立滑过，文字从空中带软影加速贴落 | `video-shotcraft/references/shots/camera/graze-face-tour.md` |
| **俯拍抬正 / 桌面卡阵骤降** | 中高 | 俯角抬正建立全景，或在多页卡阵上横滑巡视后骤降扎入目标页 | `video-shotcraft/references/shots/camera/overhead-camera-moves.md` |
| **三层视差滑轨横移** | 中 | 前中后 3 层按速度梯度横向滑出空间厚度，落定瞬间主角浮起 | `video-shotcraft/references/shots/camera/depth-layer-moves.md` |
| **6 帧急推点名震屏** | 高 | 全景一拍 6f 急推到目标细节，过冲回弹或撞停微震，强力聚焦视线 | `video-shotcraft/references/shots/camera/crash-zoom-punch.md` |
| **情绪运镜：子弹时间 / 拉远孤立** | 高/低 | 冻结关键动作并环绕主体，或缓慢拉远，增加主体周边的留白 | `video-shotcraft/references/shots/camera/tension-camera-moves.md` |
| **长焦纵深环绕透视** | 中 | 对平面图层做长焦推拉与环绕，利用视差呈现纵深 | `vibe-motion-skills/perspective-illusion/EFFECT.md` |

---

## 8. 代码、终端、AI 交互与工具链演示（CLI, Code & Agent）

| 动效名称 | 能量 | 核心动作骨架与适用语境（ROS2 / 推理部署 / Agent 调工具） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **三终端 3D 空间飞行执行** | 中 | 3 个 CLI 终端散落 3D 空间，相机逐站飞行 + 打字敲命令 + 日志滑出 + `● READY` | `video-shotcraft/references/shots/camera/terminal-3d.md` |
| **现代玻璃终端 + Thinking 扫光** | 中 | 遮罩展开极简 CLI 窗口，打字输入、thinking 金属扫光、工具调用状态芯片 | `hyperframes-launches/sfx-music-launch/compositions/terminal-sfx.html` |
| **暖纸 Agent 清单逐项勾销** | 中 | 暖纸高质感界面中 AI 任务清单逐条划掉完成，无缝衔接结果视图 | `hyperframes-launches/claude-paper-launch/compositions/compose-tasklist.html` |
| **按钮→输入框→实时变景变形** | 中高 | 光标点击按钮原地变形为提示词卡，输入关键词时整个背景世界实时变色响应 | `hyperframes-launches/claude-design-send-hyperframes-launch/compositions/s1-open.html` |
| **录音胶囊 64 根实时声纹** | 中 | 声纹条随语音节奏起伏滚动，说→停→提交塌缩，适合无现成 UI 时的“自然语言指令”镜 | `video-shotcraft/references/shots/interaction/voice-waveform-live.md` |
| **磨砂玻璃听写条（光退成静）** | 低 | 暖光从左向右铺满玻璃条，随文字输入逐渐退去 | `video-shotcraft/references/shots/interaction/glass-pill-dictation-typing.md` |
| **打字搜索→网格收敛→穿透** | 中 | 真实界面输入关键词，列表瞬间收敛成唯一目标卡，点击穿透进详情 | `video-shotcraft/references/shots/interaction/type-and-filter.md` |
| **间距拨盘参数实时推布局** | 中 | 参数数值跳动时元素间距与标注线实时同步推开再回弹（可视化“调参即生效”） | `video-shotcraft/references/shots/interaction/autolayout-gap-dial.md` |
| **详情卡逐字段自动抓取** | 中 | 填充光标领跑，图/标题/标签/旧值划线→新值弹跳逐字段自建，整卡微幅前推 | `video-shotcraft/references/shots/ui-entrance/product-card-progressive-assemble.md` |
| **Claude Code 风格提示词打字** | 中 | 复刻现代命令行 AI 助手输入与响应动效参考 | `vibe-motion-skills/claude-typer/EFFECT.md` |

---

## 9. HUD 扫描、瞄准标注与局部聚光（HUD, Scan & Spotlight）

| 动效名称 | 能量 | 核心动作骨架与适用语境（扫描、跟随与聚焦） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **四角 L 形准星咬合锁定** | 中高 | 4 个 L 形取景角标从画外飞入过冲回弹咬合目标，画面不停顿即可完成强指认 | `video-shotcraft/references/shots/effects/fui-hud-moves.md` |
| **扫描线逐块取景 + 机器标注** | 中 | 扫描线匀速下掠，逐块收拢四角框 + 打出等宽标注 + 顶部计数器 `00/06→06/06` | `video-shotcraft/references/shots/effects/scanline-annotate-focus.md` |
| **取景框内激光往复扫描** | 中低 | 四角括号落下，渐变尾迹扫描光带往复扫掠（表现“感知标定 / 视觉解析中”） | `video-shotcraft/references/shots/effects/scan-bracket-sweep.md` |
| **暗场聚光显影三式** | 中低 | ① 聚光扫过即亮走即暗；② 紫光贴 UI 边横摇；③ 角落径向扩张点亮全屏 | `video-shotcraft/references/shots/effects/spotlight-sweep-moves.md` |
| **描边墨线跑圈圈注** | 中 | 笔迹沿局部构件轮廓推进，闭合时轮廓短暂提亮 | `video-shotcraft/references/shots/ui-entrance/draw-svg-trace.md` |
| **摆动聚光灯扫字揭示** | 中 | 顶部真实灯罩摆动投射柔和光锥，光扫过处标题显现（暗场开章/高亮金句） | `vibe-motion-skills/light-spotlight-render/EFFECT.md` |
| **双色套印错位冲击 / 连招帧** | 高 | 落位时双色分离，抖动两次后重新套准，或配合顿帧反色 | `video-shotcraft/references/shots/effects/riso-print-hits.md` |

---

## 10. 标题、金句、章节呼吸与动态排版（Typography & Breathing）

| 动效名称 | 能量 | 核心动作骨架与适用语境 | 源码路径 |
| :--- | :---: | :--- | :--- |
| **暖纸压印呼吸字卡** | 低 | 暖纸底逐词压印 + 1 词强调色斜体 + 短划线收束（隔开高能段、章节导引） | `video-shotcraft/references/shots/typography/paper-title-card.md` |
| **极简去糊上浮揭示** | 低 | 逐词同步调整纵向位置、模糊度和透明度，文字上浮至清晰落定 | `video-shotcraft/references/shots/typography/blur-slide.md` |
| **手绘马克笔斜划关键词** | 低 | 标题落定后，宽度变化的荧光笔迹从左向右划过关键词下沿 | `video-shotcraft/references/shots/typography/marker-underline-title.md` |
| **大标题降格为左上章节标** | 低中 | 居中大标题站稳后连续缩小移至左上角变小节标签，下方顺滑长出正文/实拍 | `video-shotcraft/references/shots/typography/title-demote-to-label.md` |
| **首词占屏→缩回补齐整句** | 中高 | 核心词 2.3× 占满画面缓推，随后缩回左滑、后续词推进补齐整句再推近交棒 | `video-shotcraft/references/shots/typography/lead-word-zoom-assemble.md` |
| **空心巨字收缩 + 1 帧白热点亮** | 高 | 细描边空心词 3.2× 急缓收缩 + 旋转虚线圆，1 帧硬切白热实心定格 | `video-shotcraft/references/shots/typography/outline-word-fill.md` |
| **打字、退格与改写** | 中低 | 输入原说法 → 停顿 → 退格删除 → 在原位输入修正说法 | `video-shotcraft/references/shots/typography/typewriter-moves.md` |
| **句中 3D 滚筒 / 胶囊轮换词** | 中 | 固定句干不动，中间 3D 圆柱滚筒或自适应宽度胶囊轮换多个能力动词/岗位名 | `hyperframes-launches/HF-heygen-stripe/compositions/rotary.html` |
| **左图步进 + 右大词接力** | 中低 | 左侧画面卡步进滚一格、右侧衬线大词原位同步换动词（编辑部纪录片质感） | `video-shotcraft/references/shots/typography/word-relay-filmstrip.md` |
| **转折词横滑入场** | 中 | 暖纸背景上单个衬线转折词横向滑入，停顿后换景 | `hyperframes-launches/sfx-music-launch/compositions/boring.html` |
| **花括号弹开揭幕标题** | 中 | `{ }` 自正中带过冲向左右弹开，文字如幕布从括号内缘被拉开（工程师气质） | `video-shotcraft/references/shots/typography/brace-expand.md` |
| **3D 斜侧文档自写后撤** | 低中 | 暗场悬浮排版的长文/论文在光标后自己写出，相机从斜侧标题特写缓慢后撤成全景 | `video-shotcraft/references/shots/typography/document-typewriter-reveal.md` |
| **三利益词专属几何接力** | 中高 | 三个递进关键词各配旋转虚线圆/三环咬合/金属扫光，全程不停歇推进 | `video-shotcraft/references/shots/typography/word-relay-geometry.md` |

---

## 11. 节奏引擎、质感特效与无缝转场（Rhythm, Transitions & WebGL）

| 动效名称 | 能量 | 核心动作骨架与适用语境 | 源码路径 |
| :--- | :---: | :--- | :--- |
| **镜头交棒三式（推白/甩镜/穿窗）** | 技法 | 按能量落差选型：推进流白、whip-pan 急刹甩镜、mask-wipe 纵深穿窗 | `video-shotcraft/references/shots/transition/shot-transitions.md` |
| **无痕藏切点三式** | 技法 | 把硬切藏进前景遮挡、对撞开屏或暖色漏光的 1–3 帧里 | `video-shotcraft/references/shots/transition/transition-hidden-cut.md` |
| **进度线跨镜延伸变卡框** | 中 | 上镜进度条/坐标轴延伸出画，镜头横移跟线拐角围成下镜卡框，全程零剪接 | `video-shotcraft/references/shots/transition/line-carry-transition.md` |
| **字腔穿越换景** | 技法 | 巨型章节标题的笔画就是一扇窗，镜头直接钻进字腔完成换景 | `video-shotcraft/references/shots/transition/transition-travel.md` |
| **底边上推多章换色** | 中 | 新章节连饱和底色自底边物理顶出旧屏，清晰建立多章节节奏感 | `video-shotcraft/references/shots/transition/bottom-push-stack-wipe.md` |
| **瓦片网格连续重排变形** | 中 | 12 块卡片在规则网格/拼图/瀑布三种布局间平滑插值重组，丝滑换视角 | `video-shotcraft/references/shots/transition/mosaic-reframe.md` |
| **三连白闪裁切 / 三级跳切推近** | 高 | 同画面全景→中景→特写踩拍硬切逼近，给关键动作/真相强仪式感 | `video-shotcraft/references/shots/rhythm/beat-cut-moves.md` |
| **一拍三转一拍一变速反差** | 中高 | 先 3 帧一步的手工顿挫推进，高潮刹那切为逐帧丝滑冲刺 | `video-shotcraft/references/shots/rhythm/sakuga-timing-shift.md` |
| **WebGL 流体域扭曲溶解** | 高 | 液态 Shader 域扭曲溶解换景，适合科幻感/前沿大模型视觉转场 | `hyperframes-launches/texture-launch-video/compositions/domain-warp-dissolve.html` |
| **WebGL 液态棱镜折射高光** | 高 | 玻璃色散与液态折射标志/主视觉转场 | `hyperframes-launches/liquid-brand-refraction/compositions/liquid-pop-heygen-official.html` |
| **三维星球航线 / 克拉尼粒子** | 高 | Three.js 地球航线飞跃（行业格局/全球对比）与 3D 声沙粒子（抽象物理隐喻） | `vibe-motion-skills/threejs-earth-render/EFFECT.md` · `vibe-motion-skills/3d-chladni-render/EFFECT.md` |

---

## 12. 收尾定调与总结收束（Outro & Synthesis）

| 动效名称 | 能量 | 核心动作骨架与适用语境（升华金句 / 全片收口） | 源码路径 |
| :--- | :---: | :--- | :--- |
| **颗粒云爆裂→凝聚终极词** | 中高 | 长句先爆成沸腾颗粒云，随后急速向中心凝聚为简短有力的高亮核心词 | `video-shotcraft/references/shots/outro/grain-dissolve.md` |
| **全片元素全家福聚拢** | 峰值 | 前文讲过的各模块从四面八方飞来围住主结论/体系总览，落机位定格收官 | `video-shotcraft/references/shots/outro/outro-group-photo-launch.md` |
| **减法蒸发聚焦唯一核心** | 中 | 外围繁杂界面层层错峰蒸发，暗场只留最核心的一点滑至屏心定版 | `video-shotcraft/references/shots/outro/ui-strip-away-outro.md` |
| **大字距细骨架并行描画** | 低 | 字符同帧起笔，沿各自的笔画路径同时描完 | `video-shotcraft/references/shots/opening/letterspace-materialize.md` |
| **元素变形收束标识** | 中高 | 前文核心 UI/图标沿 Y 轴翻折撑开为最终主题标识，视觉闭环 | `video-shotcraft/references/shots/outro/ui-to-brand-morph.md` |
| **三行对向霓虹词墙 recaps** | 中高 | 三连核心关键词在微斜墙面反向横滚并轮流点亮，无旁白音乐余韵收场 | `video-shotcraft/references/shots/outro/neon-triple-marquee.md` |
| **4 套单文件可换皮发布会模板** | 参考 | `01-ui-sting` / `02-bouncy-ui` / `03-message-sting` / `04-generate-reel` 全单页纯 HTML+GSAP 连贯运镜 | `hyperframes-launches/heygen-apple-motion/README.md` |
