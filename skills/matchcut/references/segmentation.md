# Person masks on macOS, Windows and Linux

Use this path when a climber, a performer or another person should keep moving while the
background changes. [Robust Video Matting](https://github.com/PeterL1n/RobustVideoMatting)
(RVM) uses information from previous frames. It can include multiple people in one matte.
For separate people or props use a crop, manual masks or an instance segmentation tool.
You can also supply your own grayscale PNGs directly to [mattes.py](../scripts/mattes.py).

## Install once

From the installed skill folder, use a Python environment with an
[ONNX Runtime CPU build](https://onnxruntime.ai/docs/install/) for your platform.
The rest of the editor works without this optional dependency.

```sh
python -m pip install -r requirements-seg.txt
```

Download [rvm_mobilenetv3_fp32.onnx](https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx)
from the [upstream v1.0.0 release](https://github.com/PeterL1n/RobustVideoMatting/releases/tag/v1.0.0).
Save it under `weights/` or adjust `--model` below. The script works offline and
checks the file before running it. The expected SHA-256 is
`88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828`.

MatchCut distributes its own [adapter](../scripts/segment.py) separately from the model.
RVM publishes its [code under GPL-3.0](https://github.com/PeterL1n/RobustVideoMatting#readme).
Review the upstream terms for your use of the model. Keep weights out of skill archives.
The [ONNX Runtime license](https://github.com/microsoft/onnxruntime/blob/main/LICENSE)
applies to that dependency.

## Cut out a moving subject

Work from the clean source shot. Decide where the body enters and leaves the composite.
Include a few lead-in frames for the model to settle, then trim those from the foreground
layer and use the same time offset for the background. These commands assume a local
`take.mov`, an empty working directory named `work` and a 48000/1001 fps timeline.
Use your own paths and frame rate.

```sh
python scripts/extract.py take.mov --start 5.1 --frames 24 --fps 48000/1001 --out work/rgb
python scripts/segment.py --frames work/rgb --model weights/rvm_mobilenetv3_fp32.onnx --out work/people
python scripts/mattes.py --frames work/rgb --masks work/people --out work/key
```

The model receives upright RGB frames numbered from `000000.png`. The adapter preserves
the input size, takes the predicted alpha as a soft mask and retains the original foreground
pixels in the cutout. See [RVM's inference guide](https://github.com/PeterL1n/RobustVideoMatting/blob/master/documentation/inference.md#onnx).
Use `work/key/rgba` for the foreground sequence. Keep the actor moving across background
cuts by giving the foreground its own start frame and duration.

- **Hard cuts.** Run once per source shot, or pass `--cuts 24 65` for an input with
  new shots beginning at local frames 24 and 65. This clears the model's memory before
  each new shot. A change behind the actor in the final composite needs no reset.
- **Small subject.** Add `--crop X Y W H` in upright source pixels and choose a new output
  directory. Leave room for the full motion. The final mask has black pixels outside the
  rectangle. In a 2160 × 3840 climbing shot we tried `--crop 520 1080 1520 2320` to exclude
  surrounding wall detail. Recheck the grip, shoes and any rocks touching the arms.
- **Misses.** If no pixel reaches 128/255 opacity, the script skips that frame, resets
  memory and processes the rest. It exits with a nonzero status and lists the gaps in
  `work/people/review.json`. Restore the missing names with hand-painted grayscale PNGs
  or masks from a cropped pass before running `mattes.py`. If the subject genuinely
  leaves the frame, split the shot and end the layer there. Holding a previous pose
  over a fast movement produces a visible jump.
- **Quality check.** View `work/key/proof.jpg`, inspect the frames flagged in
  `work/key/qc.json` and play through the movement against a contrasting background.
  Areas can look stable even when a hold sticks to a hand or a shoe disappears.
  Use [layer corrections](layers.md) to restore details with `--add` or remove them
  with `--subtract`. Use a fresh output folder for each pass.
