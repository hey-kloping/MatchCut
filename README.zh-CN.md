<h1 align="center">
  <a href="https://raw.githubusercontent.com/hey-kloping/MatchCut/media/climbing.mp4"><img src="https://raw.githubusercontent.com/hey-kloping/MatchCut/media/climbing.gif" alt="MatchCut · 落地、转肩、下坠、伸手，四条攀岩路线同时切入电影镜头" width="804"></a>
</h1>
<p align="center">
  <a href="https://raw.githubusercontent.com/hey-kloping/MatchCut/media/climbing.mp4"><b>观看有声串剪</b></a> · 17 秒 · 1080 × 1920 ·
  <a href="https://github.com/hey-kloping/MatchCut/blob/media/climbing.zh-CN.vtt">中文字幕</a> ·
  <a href="https://github.com/hey-kloping/MatchCut/blob/media/CREDITS.md">素材说明</a> · <a href="README.md">English</a>
</p>

**MatchCut** 是一个给编程智能体使用的视频剪辑技能。给它两段素材，告诉它观众应该跟住哪个动作。它能对齐两镜的姿态，把人物分出来，让背景、道具和蒙版各自跟着音乐变化，最后交付视频和可修改的时间线。

第一条路线里，攀岩者失手掉了下来。盯住撑地的手掌。等他抬起头，攀岩馆已经消失了。

<p align="center">
  <a href="#安装">安装</a> · <a href="#四个动作四个剪点">观看案例</a> · <a href="examples/climbing">动手试剪</a> · <a href="skills/matchcut/references/workflow.zh-CN.md">完整工作流</a>
</p>

## 安装

任选一种方式。单独安装 Skill 可以在终端执行

```sh
npx skills add hey-kloping/MatchCut --skill matchcut
```

也可以把 [skills/matchcut](skills/matchcut) 整个文件夹复制到智能体的技能目录，或者从 [Release](https://github.com/hey-kloping/MatchCut/releases/latest) 下载 ZIP 或 `.skill`。两种归档内容相同，保留完整目录。

### Codex 和 Claude Code 插件

在终端使用 Codex CLI

```sh
codex plugin marketplace add hey-kloping/MatchCut
codex plugin add matchcut@matchcut
```

在 Claude Code 会话中逐条执行

```text
/plugin marketplace add hey-kloping/MatchCut
/plugin install matchcut@matchcut
```

### 本地渲染

可以直接沿用自己的剪辑环境。内置工具需要 Python 3.10+、FFmpeg 5.1+、ffprobe、libx264 和 AAC。在 macOS 或 Linux 上克隆仓库后，从仓库根目录执行以下命令。单独安装技能的用户可看[运行说明](skills/matchcut/README.zh-CN.md)。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r skills/matchcut/requirements.txt
python skills/matchcut/tests/smoke.py
```

基础剪辑不需要 GPU。[跨平台人像分割](skills/matchcut/references/zh-CN/segmentation.md)和 [4K 超分](skills/matchcut/references/zh-CN/super-resolution.md)可按需安装，模型权重单独取得。

## 四个动作，四个剪点

四段竖屏预览截自攀岩 4K 定稿。为方便比较，重新制作了节奏音轨，把每段的第 78 帧对齐到同一个重音。画面包含快速切换与闪光。

| 观看片段 | 盯住哪里 | 剪辑思路 |
| --- | --- | --- |
| [01 · 蜘蛛侠](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/01-contact.mp4) | 撑地的手掌 | 下一镜直接承接手掌受力和抬头，全程只落地一次。 |
| [02 · 钢铁侠](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/02-turn.mp4) | 后颈和肩膀 | 漫画先在背后展开，等装甲接过转肩动作，再露出正面。 |
| [03 · 雷神](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/03-drop.mp4) | 松手后的下坠 | 先让观众看到重心下降，给下一镜留足从空中到触地的时间。 |
| [04 · 美国队长](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/04-reach.mp4) | 向外伸的手臂 | 沿着手臂把视线引向盾牌，盾面和外环分别换景。 |

在[攀岩案例](examples/climbing)里可以逐帧查看接缝，把撞击声推迟两帧做对照。也可以直接对[转肩标注](examples/climbing/turn.json)进行候选排序，无需下载视频。

```sh
python skills/matchcut/scripts/rank.py examples/climbing/turn.json
```

## 可以这样提要求

> 用 $matchcut 把我落地的动作接到第二段素材。保留起跳到站稳的原速，手掌只触地一次。先做三秒小样，给我另外两个候选入点的帧号。

> 前景保留连续八拍的行走和怒吼。军鼓换背景，踩镲转动窗口，道具从人前掠过。最后一格要等到手握住道具再离开。

> 把四条竖屏定稿分别超分到 4K。之前已经修复过的那条降低强度。保留剪点和音轨，交付同帧局部对照与验收报告。

## 剪辑指南

| 要解决的问题 | 工具与方法 |
| --- | --- |
| 下一镜怎么选 | [动作匹配](skills/matchcut/references/zh-CN/editing.md) · [姿态和运动方向排序](skills/matchcut/references/zh-CN/ranking.md) |
| 哪里能快进，哪里必须保留原速 | [爆发动作、倍率标识和完整乐句](skills/matchcut/references/zh-CN/phrasing.md) |
| 怎样只换人物身后的画面 | [抠像、修边和多层独立运动](skills/matchcut/references/zh-CN/layers.md) |
| 怎样让蒙版过渡到下一镜 | [异形窗口和跨镜动作](skills/matchcut/references/zh-CN/windows.md) |
| 如何修改时间线 | [逐帧清单与音画分轨](skills/matchcut/references/zh-CN/render.md) |
| 如何重剪 10 位素材 | [SDR 工作副本与色彩限制](skills/matchcut/references/zh-CN/normalization.md) |
| 如何检查 4K 导出 | [Real-ESRGAN、局部细节、音画与色带检测](skills/matchcut/references/zh-CN/super-resolution.md) |

## 参与开发

运行 `python evals/check.py`，在临时目录检验安装、渲染与打包。追加 `--pack dist` 可保存刚刚测试过的归档。参见[发布检查](docs/releasing.md)和[更新记录](CHANGELOG.md)。提交问题时请附命令、环境版本和脱敏后的最小复现清单。

## 许可

代码和文档使用 [MIT 许可](LICENSE)。[攀岩案例和其中的第三方画面](https://github.com/hey-kloping/MatchCut/blob/media/CREDITS.md)另行管理。模型和依赖保留各自的使用条件。制作新片时请使用有权使用的素材。
