# Four cuts on the wall

[Watch the reel](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/climbing.mp4) · [Captions](https://github.com/hey-kloping/MatchCut/blob/media/climbing.en.vtt) · [Credits](https://github.com/hey-kloping/MatchCut/blob/media/CREDITS.md) · [中文工作流](../../skills/matchcut/references/workflow.zh-CN.md)

Each cut began as a different movement on the climbing wall. Watch once without sound. Pick one body part and follow it past the moment the gym disappears. Watch again with sound and listen for the fourth beat. These excerpts include rapid flashes.

## Frame map

The edit uses the source rate of 48000/1001 frames per second. Frame numbers start at zero. Each 208-frame excerpt spans eight beats of the study track. Frame 78 marks the handoff within each clip. Some background panels cross the seam early.

| Study | Frames in the 4K edit, inclusive | Handoff in the reel | What to inspect |
| --- | ---: | --- | --- |
| [Contact](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/01-contact.mp4) | 354–561 | 78 · 1.627 s | Pause at local frame 74, then 83. The hand bears weight once. Watch the head rise by 100. |
| [Turn](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/02-turn.mp4) | 571–778 | 286 · 5.964 s | Compare the shoulders at 60 and 84. Comic panels arrive behind the back before the suit takes over. |
| [Drop](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/03-drop.mp4) | 377–584 | 494 · 10.302 s | Follow the release, the vertical streak and the overhead view. Allow the descent to complete before the hammer detail. |
| [Reach](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/04-reach.mp4) | 707–914 | 702 · 14.640 s | The outstretched arm leads into the shield. Look at the moving outer edge before the center opens. |

The clips are flattened review copies. The settings below reproduce the timing study. For an independent foreground or a different mask, start from your own clean shots using the [layer guide](../../skills/matchcut/references/layers.md).

## Compare two entrances

From a [configured checkout](../../README.md#render-locally), try the annotated shoulder turn. This step needs no video.

```sh
python skills/matchcut/scripts/rank.py examples/climbing/turn.json
```

[turn.json](turn.json) uses rough head and shoulder marks six frames apart. It compares rear views at 84 and 90. The frontal view at 150 fails the phase check. Even the closer rear view has a large residual error. Look at `unconstrained_zoom`. The armored figure fills much more of the screen. In the edit, a short push and a background change carry the viewer through this difference. The transition begins before either of these clear poses.

## Move the sound by two frames

Save [02-turn.mp4](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/02-turn.mp4) in a new `work/` folder at the repository root. Keep the filename. Run the following from the repository root using a POSIX shell.

```sh
python examples/climbing/score.py work
cp examples/climbing/turn-study.json work/on-time.json
python skills/matchcut/scripts/inspect_frames.py work/02-turn.mp4 --start 1.5015 --duration 0.25 --fps 48000/1001 --out work/turn.jpg
python skills/matchcut/scripts/render.py work/on-time.json --check
python skills/matchcut/scripts/render.py work/on-time.json --out work/on-time.mp4
cp work/on-time.json work/late.json
```

Change only the **audio** entry in `work/late.json`. Delay it by two frames and trim two from the tail so the end stays fixed.

```json
{"file": "02.wav", "start": 0, "at": 2, "frames": 206}
```

```sh
python skills/matchcut/scripts/render.py work/late.json --out work/late.mp4
```

Compare the previews around 1.627 seconds. The pictures match. The main accent now lands about 42 ms later. Open `work/turn.jpg` to see frames 72–83.

[score.py](score.py) synthesizes all four study tracks and the 17-second mix at 48 kHz. Each video frame spans 1,001 samples and each beat spans 26 frames. The cue lands at sample 78,078 of each excerpt. The track has no recorded speech or extracted soundtrack. Use fresh paths on subsequent runs.

## 中文速览

四段各 208 帧，以第 78 帧为交接点。先静音跟住手掌、后颈、下降方向和手臂。再打开声音，听每段第 4 拍的重音。上表第二列是各条原定稿的帧号，第三列是串剪中的位置。

用转肩案例试剪时，把第 2 段保存为仓库根目录下的 `work/02-turn.mp4`。按上面的命令生成节拍、逐帧对照和准时版。仅把副本中的音轨改为从第 2 帧开始、持续 206 帧，画面保持原样。比较两个版本的重音如何改变对转场的感受。
