# AI 短视频工作流

> **版权声明｜未经许可，禁止商用。** 本项目的原创代码、文档和模板等内容由 ring2236 及相应贡献者享有著作权。未经相应著作权人事先许可，禁止将上述内容全部或部分用于商业用途，包括付费分发、集成到商业产品中或用于提供收费服务。第三方内容的权利归各自权利人所有。

用一份镜头表，把文案、口播、相册和产品素材剪成可审、可改的短片。包含中文 Agent Skill、三个本地工具和一个可直接打开的离线审片页。

**方法来自数字生命卡兹克的公众号文章及其评论区。** 原文署名为 tashi、Chiyo、卡兹克。这里独立整理了制作方法，补写相册剪辑、可执行脚本与审片工具。[微信原文入口](https://mp.weixin.qq.com/s/XkgIQf1z6OR-Ggl42WWLhQ) · [原文、评论观点与外部项目的逐项归属](skills/ai-short-video/references/sources.md)

[阅读 Skill](skills/ai-short-video/SKILL.md) · [拿一份镜头表](skills/ai-short-video/assets/shots.csv) · [使用本地工具](skills/ai-short-video/references/tools.md) · [下载仓库 ZIP](https://github.com/ring2236/ai-short-video-skill/archive/refs/heads/main.zip)

## 先试一条

下载 ZIP 后解压，把 `skills/ai-short-video` 文件夹整体放进你的 Agent 所用的技能目录，保留其中的 `SKILL.md`、脚本和参考资料。也可以在新的工作目录克隆此仓库，再让 Agent 直接阅读入口文件。

```sh
git clone https://github.com/ring2236/ai-short-video-skill.git
cd ai-short-video-skill/skills/ai-short-video
python3 scripts/timeline.py assets/shots.csv --fps 30 --out ../test-v01
```

这条命令只需 Python 3.9+。它会把五个虚构镜头编成一份 12 秒的审片表和三条 SRT 字幕。编目与照片预演的可选依赖见[工具说明](skills/ai-short-video/references/tools.md)。

### 用相册做回忆短片

> 用 $ai-short-video 把我指定的照片目录剪成一分钟横片。先找反复出现的动作和物件，给开头找一个能在结尾回应的画面。保留有动作变化的连拍，用音乐和少量字串起来。只在本地处理，交付能播放的 MP4。

### 做产品解说

> 用 $ai-short-video 读取这段口播、三张界面截图和操作录屏。保留有用的停顿，把精确操作拆成可编辑组件，实测结果直接用录屏。先核对一个完整操作，再渲染全片。交付视频、字幕和待核事项。

### 改片

> 用 $ai-short-video 检查这个版本和审片意见，先处理事实与隐私，再调节奏。只改标记的区域，列出各项的新时间码与复查结果。

## 为什么这样剪

| 制作阶段 | 要作出的判断 | 拿到什么 |
| --- | --- | --- |
| [脚本](skills/ai-short-video/references/story.md) | 这句话靠人的表情、实拍、氛围还是精确演示传递 | 一句主题、开头与结尾、分镜和缺口 |
| [粗剪与素材](skills/ai-short-video/references/media.md) | 什么时候该留白，哪些片段真的支持这句话 | 粗剪节奏、原始时间与节目时间、带编号素材表 |
| [生成画面与代码动效](skills/ai-short-video/references/motion.md) | 质感能否独立制作，哪些关系必须准确控制 | 样帧、可编辑状态、动作和时间表 |
| [精剪与验收](skills/ai-short-video/references/finish.md) | 切点、字幕和声音是否抢了画面的重点 | 成片、修改记录和来源说明 |

## 本地工具

| 工具 | 用途 |
| --- | --- |
| [catalog.py](skills/ai-short-video/scripts/catalog.py) | 读取照片文件夹、ZIP，按拍摄时间生成索引与编号缩略图。视频和录音仅登记文件 |
| [timeline.py](skills/ai-short-video/scripts/timeline.py) | 检查主轨的空隙、重叠、无效引用和字幕时间，生成 Markdown 与 SRT |
| [roughcut.py](skills/ai-short-video/scripts/roughcut.py) | 用选择好的照片和一条可选音轨生成横屏或竖屏节奏预览 |
| [review.html](skills/ai-short-video/assets/review.html) | 下载到本地打开，按 I / O 设时段，拖动画框，导出 Markdown 或可重新导入的 JSON |

审片页在浏览器内读取用户选择的文件。离开页面前请导出记录。索引、缩略图、修改单和原始工程可能涉及隐私，保存在仓库外。此仓库只含通用工具和虚构示例。

## 复核和引用

在仓库根目录运行 `python3 -m unittest discover -s tests -v`。安装 Pillow 可运行照片测试，FFmpeg 可用时一并测试预演。外部工具或模型按实际环境选取，无需绑定特定服务。

分享制作方法请保留原作者与评论区来源。原文推荐的 [Vincentwei1021/mg-styles-15](https://github.com/Vincentwei1021/mg-styles-15) 仅作为动效参考。本仓库不含其源码、文章全文、原作者内部 Skill 或他人原片。具体项目中的音乐、照片、字体与引文需另核使用条件。
