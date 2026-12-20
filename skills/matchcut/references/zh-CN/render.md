# 本地工具和剪辑清单

[English](../render.md) · [中文说明](../../README.zh-CN.md)

Python 3.10+，NumPy、Pillow 见 `requirements.txt`。需要带 libx264 和 AAC 的 FFmpeg 5.1+ 与 ffprobe。命令从技能根目录运行。安装后把脚本路径换成该目录下的绝对路径，输入和输出留在项目中。用不同的输出名保留各次试剪。建议一次只分析选中的几秒到几十秒。

## 1. 找帧

```sh
python scripts/inspect_frames.py real.mov --start 7 --duration 2 --fps 6 --out overview.jpg
python scripts/inspect_frames.py real.mov --start 8.4 --duration 0.4 --fps 30 \
  --compare movie.mp4 --other-start 12.2 --out pairs.jpg
```

每格标注采样时间和实际源帧的显示时间，均为秒。将斜杠后的源时间完整复制到清单的 start，保留六位小数。以 30 fps 为例，第 13 帧从 0.433333 秒开始，0.433 秒仍在上一帧。双片模式按相对时间配对，A 左 B 右。VFR 可能重复取到同一帧。粗看动作后再用输出帧率复核。用原图确定坐标，去掉播放器控件与缩略图外的留白。预览图过大时分段。

## 2. 对应点估算

多个候选镜头可用[候选排序](ranking.md)按姿势和位移比较，再逐个调整。先确定 A 最后画面的最终构图，再在 B 的原始画面找对应点。例如眼睛、支撑手、另一侧肩。按转正后的宽高分别归一化，左上为 (0,0)，右下为 (1,1)。每个 `--pair` 依次传 A 输出横纵坐标、B 原图横纵坐标，至少两组，尽量分散。

```sh
python scripts/align.py --size 1080 1920 --source-size 1920 1080 \
  --pair .5 .3 .5 .31 --pair .5 .6 .5 .56 --pair .34 .6 .4578125 .56
```

将结果的 `shot_fields` 合入 B 镜头。求解只用平移和等比缩放，保留四周不露边。`rms_px` 与 `errors_px` 表示实际构图误差。视差、透视和摆动无法靠平移消除。`edge_clamped` 表示被画边约束，`unconstrained_zoom` 小于 1 表示理想裁切比铺满画布还宽。先尝试换源帧或略微调整 A。`pixels_per_source_pixel` 超过 1 表示需要放大。加 `--flip` 可试水平镜像，仍输入镜像前的点。含文字、左右手含义或明显光向时慎用。

## 3. 声音与参考片

先定乐句长度时，用 [phrase.py](../../scripts/phrase.py) 计算固定速度下每拍的起点、细分位置和整组结束边界。它需要已经听准的 BPM 和首拍。再用下列工具检查声音瞬态。参见[完整乐句与弱起](phrasing.md#先定乐句再分细拍)。

```sh
python scripts/rhythm.py track.wav --start 6.53 --duration 3 --fps 48000/1001 --out hits.json
python scripts/rhythm.py reference.mp4 --duration 9 --fps 30 --reference --out style.json
```

`candidates` 中的 `time_s` 与 `frame` 相对选段起点，`source_s` 是源时间。`band` 标记低、中、高频段，`level` 和 `strength` 表示段内相对强度。音乐从时间线帧 M 插入，则候选帧是 M 加 `frame`。按听感选少数点，按相邻边界作差写入镜头 `frames`。每个点取自音频瞬态，不能直接当作小节强拍。约 40 ms 内的峰会合并，首尾约 25 ms 易漏，分析时给两端留余量。

`--reference` 增加 `reference.cuts`、每秒切数、镜头帧长和中位数。正的 `cut_minus_onset_frames` 表示画面晚于最近的音频候选。闪光、甩镜、漫画格变化可能产生假切点，相似背景可能漏检。用接触表复核。无声视频可只分析画面。

## 4. 生成时间线

以下片段从攀岩者转肩接入目标镜头，再回到实拍的下一帧。将下方 UTF-8 JSON 另存为 `edit.json`，用自己的素材替换路径和入点。攀岩实拍 `real.mov` 需带有现场声音。独立短片只在混剪高潮收尾时，删掉最后一个实拍镜头和对应现场声。

```json
{
  "size": [1080, 1920],
  "fps": "30",
  "shots": [
    {"file":"real.mov", "start":8.0, "frames":18, "label":"approach"},
    {"file":"movie.mp4", "start":12.4, "frames":15, "focus":[0.46,0.5], "zoom":[1.05,1.12]},
    {"file":"detail.jpg", "frames":4, "zoom":[1,1.08]},
    {"file":"movie.mp4", "start":16.5, "frames":17, "panel":{"file":"ink.png","rect":[0,0,1,0.24]}},
    {"file":"real.mov", "start":8.6, "frames":18, "wipe":{"kind":"diagonal","frames":2}}
  ],
  "audio": [
    {"file":"real.mov", "start":8, "at":0, "frames":18, "fade_out":0.025},
    {"file":"track.wav", "start":6.53, "at":18, "frames":36, "gain_db":-6, "fade_out":0.08},
    {"file":"real.mov", "start":8.5, "at":51, "frames":21, "fade_in":0.08}
  ]
}
```

- `size` 是输出宽高，均为偶数。`fps` 支持精确分数。时间线从第 0 帧开始。`start` 一律为源文件的秒数，缺省 0。`frames` 是正整数，包含起点、不含终点。相对 `file` 从 JSON 所在目录解析。先检查输入路径和素材可信度。
- `shots` 依次相接，视频默认按原速采样。图片支持 PNG、JPEG、WebP、BMP 的静帧。素材不足则报错。10 位 SDR 在合成时转换为 8 位 RGB。源为 HDR 时先单独做好 SDR 映射。选取视频与音频的第一条对应流，遇到多机位或内嵌封面先提取所需流。
- 视频镜头可设 `speed`，取值 1–16，默认 1。局部输出帧 i 采样源秒数 `start + i × speed / fps`。`frames` 始终指输出帧数。加速镜头可设 `fast_forward: true`，叠加滚动横纹与实际数字倍率。它要求 `speed > 1`，默认关闭。效果在底片、静态画格与擦除合成后应用，再叠独立图层。音频和独立图层按自己的时间线播放。见[原速与快进示例](phrasing.md#锁定原速段)。
- `focus` 和可选的 `end_focus` 指定源画面起止跟踪点，随镜头线性变化。`anchor` 指定输出画面希望它落下的位置，默认都在中心。坐标已考虑 `flip`。镜头以等比例铺满为 1 倍，`zoom` 指定首尾倍数，范围 1–16。边缘会限制实际构图。
- 默认硬切。`wipe` 写在**入镜**上，支持 `diagonal` 斜切和 `outside-in` 外围先换，后者可给 `center` 归一化中心。使用 1–12 帧，且不超过入镜长度。前一镜要多留 `wipe.frames × 前镜倍率 / fps` 秒素材，过渡期间两镜都在运动，总帧数不变。
- `panel` 将静图居中裁到归一化输出矩形 `[左,上,右,下]`，保留透明度，只在该镜头持续。
- 顶层可选 `layers` 在所有底片和擦除之上按数组顺序叠加。每层有自己的 `at`、`frames` 和局部 `keys`，能跨越多个镜头。视频画格、人物 RGBA 序列、蒙版开合、音乐事件与完整命令见[多图层实作](layers.md)。用 [`mask` 及其局部关键帧](windows.md#窗口清单) 控制异形窗口，用 [`frame_map`](windows.md#把落地接完整) 对已经分割的 RGBA 帧重排时间。
- **音频独立铺轨**。缺省无声，镜头原声也要写进 `audio`。`at` 为时间线起始帧，`gain_db` 为相对增益，`fade_in` 与 `fade_out` 是秒。音轨必须填写 `at` 和 `frames`，增益和淡入淡出时间默认都为 0。允许重叠，全曲和拟音可独立铺放，不能超出视频。以 48 kHz 立体声混音，按绝对帧边界换算采样，峰值超过 0.89 时等比降低全轨。仍需试听响度和编码后的峰值。

## 5. 校验和输出

```sh
python scripts/render.py edit.json --check
python scripts/render.py edit.json --out cut-v1.mp4
python scripts/inspect_frames.py cut-v1.mp4 --start 0.48 --duration 0.4 --fps 30 --out join.jpg
```

`--check` 校验字段、文件、流类型、序列编号、图层区间与关键帧，列出镜头和图层起止帧，打印的末帧包含在区间内。渲染时才验证实际可解码长度、帧率、总帧数和音频时长，完整解码成功后保存 8 位 SDR H.264 MP4。输出目录须已存在。预览可用相同宽高比的小尺寸。全片从原始素材重新输出，避免反复转码。复杂调色、轮廓跟踪、字幕和旁白合成可交给项目已有工具。需要把定稿统一到 4K 时，进入[成片超分与验收](super-resolution.md)，直接从每条已认可的母版生成独立文件。
