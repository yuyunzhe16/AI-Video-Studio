# 刻度尺进度
主刻度经过固定游标，数字随刻线同步变化，让观众看清进度、用时或精度的变化。

用同一个数值同时驱动刻度与文字。设单位刻度间距为 d，当前值为 v，第 i 条刻线的横坐标可写成 `游标位置 + (i − v) × d`。接近目标值时放慢刻度位移，最后让读数和长刻线共同停稳。

[上游预览](https://img.laosunwendao.com/skill-uploads/916118e2be5c4b33a8c16f35a3b12200.gif) · [原项目 sxhzju/ruler-progress-animator](https://github.com/sxhzju/ruler-progress-animator)

上游预设位于 `shared/project/render-presets/default.json`，原例使用透明画面叠加。
