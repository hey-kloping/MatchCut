# 在 macOS、Windows 和 Linux 上分割人物

[English](../segmentation.md) · [中文说明](../../README.zh-CN.md)

想让攀岩者在连续跳跃的过程中换几次背景，可以先把人物分离出来。[Robust Video Matting](https://github.com/PeterL1n/RobustVideoMatting)（RVM）会参考前几帧的信息生成当前帧的蒙版，同一张蒙版里可能包含多个人。需要单独控制某个人或道具时，可用固定裁区、手绘蒙版或实例分割工具。已有灰度 PNG 序列时，可直接交给 [mattes.py](../../scripts/mattes.py)。

## 安装可选依赖

在技能根目录运行下方命令。选择支持当前系统 [ONNX Runtime CPU 版](https://onnxruntime.ai/docs/install/) 的 Python 环境。普通剪辑无需安装此依赖。

```sh
python -m pip install -r requirements-seg.txt
```

从 [RVM v1.0.0 官方发布页](https://github.com/PeterL1n/RobustVideoMatting/releases/tag/v1.0.0)下载 [rvm_mobilenetv3_fp32.onnx](https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx)，放入 `weights/`，或按实际存放位置修改下方的 `--model`。脚本离线运行，加载前会核对文件的 SHA-256 值 `88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828`。

MatchCut 提供[分割脚本](../../scripts/segment.py)，模型另行获取。RVM 的[代码采用 GPL-3.0 许可](https://github.com/PeterL1n/RobustVideoMatting#readme)。使用模型前请查阅上游条款，打包技能时排除权重。ONNX Runtime 适用[其自身的许可](https://github.com/microsoft/onnxruntime/blob/main/LICENSE)。

## 分离运动中的人物

从干净的原镜头开始，先确定人物在合成画面中的入点和出点。往前多取几帧，让模型看到动作开始前的姿态。合成时裁掉这些预备帧，来自同一镜头的背景也要同步调整。下例使用本地素材 `take.mov`、空工作目录 `work` 和 `48000/1001` fps 时间线。按实际情况替换路径和帧率。

```sh
python scripts/extract.py take.mov --start 5.1 --frames 24 --fps 48000/1001 --out work/rgb
python scripts/segment.py --frames work/rgb --model weights/rvm_mobilenetv3_fp32.onnx --out work/people
python scripts/mattes.py --frames work/rgb --masks work/people --out work/key
```

模型读取转正后的 RGB 帧，从 `000000.png` 起连续编号。分割脚本将预测的透明度保存为原尺寸灰度蒙版，保留边缘的半透明细节。`mattes.py` 用这张蒙版提取原画中的人物像素。详见 [RVM 推理说明](https://github.com/PeterL1n/RobustVideoMatting/blob/master/documentation/inference.md#onnx)。把 `work/key/rgba` 作为前景序列，单独设置起始帧和持续时间，就能让同一个动作跨过多次背景切换。

- **硬切**。可以逐镜头处理。若输入序列的第 24、65 帧分别是新镜头的首帧，传入 `--cuts 24 65`，让模型在这些帧之前清空历史。这里用的是从零开始的序列内帧号。若只在后期合成时更换人物身后的画面，分割时无需重置。
- **人物占比小**。指定 `--crop X Y W H` 并换一个输出目录。四个数依次为转正后原图中的左上角坐标、宽和高，单位为像素。裁区要容纳完整动作，输出蒙版在裁区外为纯黑。我们在一段 2160 × 3840 的攀岩画面上试过 `--crop 520 1080 1520 2320`，以减少周围岩壁的干扰。重点检查握点的手、鞋子和紧贴手臂的岩点。
- **漏检**。若整帧没有一个像素的不透明度达到 128/255，脚本会跳过该帧、清空历史并继续处理。结束时返回非零状态，在 `work/people/review.json` 中列出缺失的文件名。先用同名手绘灰度 PNG 或局部重跑得到的蒙版补齐缺帧，再运行 `mattes.py`。若人物确实出了画，就在此处分段并结束前景层。高速动作中沿用上一帧姿态会造成明显跳动。
- **验收**。先看 `work/key/proof.jpg`，再逐帧检查 `work/key/qc.json` 标出的异常，最后用反差大的底色连看完整动作。即使蒙版面积很稳定，手边也可能粘着岩点，脚上的鞋也可能消失。按[分割与修边说明](layers.md#提取分割和修边)，用 `--add` 补细节、`--subtract` 擦掉多余部分。每次重跑都换一个输出目录。
