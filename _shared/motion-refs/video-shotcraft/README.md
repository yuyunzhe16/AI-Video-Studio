# Video Shotcraft 动效参考

摘编自 [Vincentwei1021/video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft/tree/16e66b021d9d33096c06a45afcfe5615e581dc72)。AI Video Studio 摘编版保留镜头设计、动效源码和参数笔记，精简上游工程及说明，移除外部图片和媒体。演示中的品牌图案改用几何图形。缺少纹理、音频或浏览器依赖的示例用于读源码。

- [镜头配方](references/shots/)和[参考实现](demos/README.md)可按动作或场景查阅。[调参记录](shot-polish/notes/)展示了部分镜头的修改思路。
- [构图与节奏](references/visual-notes.md)、[Ink Press 分镜](template/TEMPLATE.md)和[音效设计](references/sound-design.md)均为案例。
- [镜头来源](references/shots/ATTRIBUTION.md)和下方许可记录可用于追溯素材。

## License

- Code and docs: [Apache-2.0](LICENSE).
- Freesound audio: each file under its recorded license; retain the project manifest and publish required CC BY credits.
- BGM: see [ATTRIBUTION.md](assets/audio/ATTRIBUTION.md). Historical template audio: see [template credits](template/public/audio/ATTRIBUTION.md).
- [Remotion](https://www.remotion.dev/) has its own
  [license](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md): free for individuals and small
  teams, companies may need a paid license.

## Acknowledgements

Many recipes were distilled by studying the motion language of outstanding official product films, including
promos from **ClickUp, Perplexity, Slack, Notion, Figma, Framer, Bear, Raycast, Pitch, Miro, Superhuman and
Loom**. The cards document techniques (timing, easing, choreography) re-implemented from scratch; no footage,
artwork or brand assets from these films are included. All trademarks belong to their owners, and none of these
companies are affiliated with or endorse this project.

The Freesound sourcing workflow was inspired by **[vibe-motion/sound](https://github.com/vibe-motion/sound)**.
Thanks to its authors for sharing the approach of selecting sounds by source descriptions, duration,
download counts, rating counts and licenses. Video Shotcraft's search/download CLI is independently implemented.

Thanks also to **[Remotion](https://www.remotion.dev/)**, which powers every demo and template here;
**[Freesound](https://freesound.org)** and its contributors for project SFX;
**[Mixkit](https://mixkit.co/)** for BGM and historical template audio; the game-feel
and animation communities whose published principles inform several cards; and **Claude Code**, with which this
library was built, iterated and QA'd using the same workflow the skill teaches.
