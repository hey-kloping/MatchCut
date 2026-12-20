# MatchCut · 动作匹配剪辑

[English](README.md) · [完整剪辑工作流](references/workflow.zh-CN.md) · [四条攀岩案例](https://github.com/hey-kloping/MatchCut/tree/main/examples/climbing)

先找到手掌受力、转肩或松手下坠的瞬间，再让下一镜接着做完这个动作。保留人物的连续运动，把细拍交给背景、道具和蒙版。

> 用 $matchcut 把我的下坠接到第二段素材。起跳保持原速，完整保留落地过程，先出 3 秒有声小样。

## 安装和测试

将整个 matchcut 文件夹放进 Agent 的技能目录。在技能目录执行以下命令，实际项目素材与输出另存。需要 Python 3.10+ 和 FFmpeg 5.1+，包含 ffprobe、libx264、AAC。Windows 可直接使用虚拟环境内的 Python。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python tests/smoke.py
```

集成测试仅在临时目录生成测试信号。首次试剪可以看[攀岩案例的切点和命令](https://github.com/hey-kloping/MatchCut/tree/main/examples/climbing)。案例在独立媒体分支，剪辑脚本使用本地文件。

| 想做的事 | 指南 |
| --- | --- |
| 根据姿态选镜 | [动作匹配](references/zh-CN/editing.md) · [候选排序](references/zh-CN/ranking.md) |
| 压缩等待，完整播完一组节拍 | [动作与乐句](references/zh-CN/phrasing.md) |
| 分离人物和道具 | [跨平台人像分割](references/zh-CN/segmentation.md) · [macOS Vision 与修边](references/zh-CN/layers.md) |
| 复杂蒙版与跨镜动作 | [让窗内画面、轮廓、前景独立运动](references/zh-CN/windows.md) |
| 制作可修改的时间线 | [JSON 清单和工具命令](references/zh-CN/render.md) |
| 处理不符合要求的 SDR 素材 | [生成标准化工作副本](references/zh-CN/normalization.md) |

## 批量 4K 超分

先锁定剪辑。输入为转正的 1080×1920 或 1920×1080、方形像素、8 位 BT.709 有限范围 SDR 恒定帧率定稿，无声或单条 AAC。重剪可读取 10 位 SDR，合成阶段为 8 位 RGB。HDR 需先在支持色彩管理的工具中完成色调映射。

预检与复验使用基础环境。生成成片请按[模型准备与验收](references/zh-CN/super-resolution.md)安装独立环境和 `requirements-sr.txt`，把核对过的权重放进 `weights/`，准备支持 10 位 HEVC 的编码器。

```sh
python scripts/upscale.py input/route.mp4 --out-dir work/4K --check
python scripts/upscale.py input/route.mp4 --out-dir work/4K --weights weights
python scripts/sr_audit.py input/route.mp4 work/4K/route-4K.mp4
```

可一次传入多个视频。交付前检查时间戳、音轨与同帧裁切。超分输出不复制源文件元数据和章节，公开前仍须检查画面与声音。

执行 `python -m unittest discover -s tests` 运行单测。超分环境中将 `MATCH_CUT_SR_WEIGHTS` 指向权重目录可额外验证模型。代码和文档使用 [MIT 许可](LICENSE)。模型和媒体素材另行取得，遵循各自许可。
