# 比较候选镜头

[English](../ranking.md) · [转肩案例标注](https://github.com/hey-kloping/MatchCut/blob/main/examples/climbing/turn.json)

在两个镜头里按相同顺序标出至少两个对应点，例如后脑、左肩、右肩。坐标从转正后画面的左上角开始，横纵轴分别除以宽高。两次测量间隔要等长，例如两边均取 48000/1001 fps 视频的 6 帧。避免把后加的推镜算进人物运动。

- 顶层 `size` 是成片尺寸，`previous` 与 `target` 是出镜构图内先后两帧的坐标。可用 `phase` 指定下一镜的动作阶段。
- `candidates` 数组里的每个候选都有唯一的 `name`、素材 `size`、需要时匹配的 `phase`、入点 `points` 和随后等时间间隔的 `following`。水平镜像时写 `flip: true`，仍传未镜像的坐标。
- 将标注文件另存到本地，在技能目录执行 `python scripts/rank.py turn.json --out picks.json`。查看排序和 `rejected` 里的淘汰原因。

[构图工具](../../scripts/align.py)先求铺满画面的等比缩放和平移，再计算对应点位置、位移两项均方根误差。两者之和除以画布对角线并乘 100 得到 `cost`，越小越接近。若 `edge_clamped` 为真或单点误差大，排名第一也应复核。试改前镜取景或另选入点。把 `shot_fields` 合并到[剪辑清单](render.md)，原速检查。工具依赖提供的标注，角色身份和动作含义需自行判断。
