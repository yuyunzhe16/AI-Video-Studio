# 三维地球航线
地球转动露出目的地，弧线沿飞行方向展开，把两个城市连接起来。

上游示例从杭州飞往巴黎，路线参数位于原项目的 `src/routeConfig.js`。球面朝向、航线长度和飞行位置共用帧号，场景通过 `window.__SCENE_3D_EXPORT__.setFrame(frame)` 定位。

基础画布为 2048 × 1152，双倍采样为 4096 × 2304。原预览以 30 fps 缩至 448 px 宽，适合观察飞线与地球旋转的相对速度。

[预览](https://github.com/vibe-motion/skills/tree/main/threejs-earth-render) · [原项目 vibe-motion/threejs-earth](https://github.com/vibe-motion/threejs-earth)
