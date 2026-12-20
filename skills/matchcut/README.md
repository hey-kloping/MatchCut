# MatchCut

[简体中文](README.zh-CN.md) · [Agent instructions](SKILL.md) · [Four climbing edits](https://github.com/hey-kloping/MatchCut/tree/main/examples/climbing)

Use your own footage to continue a movement across two scenes. Mark the frame where the hand takes the weight, the shoulder turns or the climber releases. Build the transition there. Keep one foreground action intact while the background changes on the offbeats.

> Use $matchcut to match my drop to the second clip. Keep the jump at normal speed, play the full landing and show me a three-second test before extending the montage.

## Set up the local tools

Keep this folder intact in your agent's skills directory. Run commands from here with your own input paths and a fresh output folder. Use Python 3.10+ and FFmpeg 5.1+ with ffprobe, libx264 and AAC. On Windows use the virtual environment's Python executable directly or activate it with PowerShell.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python tests/smoke.py
```

The integration test uses disposable test signals. Use [the climbing cut map](https://github.com/hey-kloping/MatchCut/tree/main/examples/climbing) to inspect a real seam. The example videos live on a separate branch. All editing scripts work with local files.

| Stage | Start here |
| --- | --- |
| Find two frames that match | [Shot selection](references/editing.md) · [Rank your marked candidates](references/ranking.md) |
| Shorten waits and finish a phrase | [Action timing and music](references/phrasing.md) |
| Isolate the actor | [Cross-platform RVM](references/segmentation.md) · [macOS Vision and mask repair](references/layers.md) |
| Animate the background | [Moving windows and compositing](references/windows.md) |
| Render an editable JSON plan | [Plan format and commands](references/render.md) |
| Prepare other SDR inputs | [Create an optional working copy](references/normalization.md) |

## Finish in 4K

Start with a locked 1080×1920 or 1920×1080 8-bit limited-range BT.709 constant-rate master, upright with square pixels and zero or one AAC track. The renderer can read 10-bit SDR and composites in 8-bit RGB. Treat HDR separately in a color-managed workflow. Read [model setup and quality checks](references/super-resolution.md) before generating output. Use a separate environment with `requirements-sr.txt`, verified weights in `weights/` and a 10-bit HEVC encoder. The preflight and audit only need the base environment.

```sh
python scripts/upscale.py input/route.mp4 --out-dir work/4K --check
python scripts/upscale.py input/route.mp4 --out-dir work/4K --weights weights
python scripts/sr_audit.py input/route.mp4 work/4K/route-4K.mp4
```

Pass multiple files to process a batch. Verify timing, audio and same-frame crops before delivery. Source metadata and chapters are dropped during restoration. The output can still contain visible or audible personal information.

Run `python -m unittest discover -s tests` for regression tests. Set `MATCH_CUT_SR_WEIGHTS` in the optional SR environment to include model tests. [MIT](LICENSE) covers the code and documentation. Obtain models and media separately under their own terms.
