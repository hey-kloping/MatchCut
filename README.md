<h1 align="center">
  <a href="https://raw.githubusercontent.com/hey-kloping/MatchCut/media/climbing.mp4"><img src="https://raw.githubusercontent.com/hey-kloping/MatchCut/media/climbing.gif" alt="MatchCut · Four climbers land, turn, drop and reach. Each movement continues in a different scene." width="804"></a>
</h1>
<p align="center">
  <a href="https://raw.githubusercontent.com/hey-kloping/MatchCut/media/climbing.mp4"><b>Watch with sound</b></a> · 17 seconds · 1080 × 1920 ·
  <a href="https://github.com/hey-kloping/MatchCut/blob/media/climbing.en.vtt">Captions</a> ·
  <a href="https://github.com/hey-kloping/MatchCut/blob/media/CREDITS.md">Credits</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

**MatchCut** is a video editing skill for coding agents. Give your agent two clips and a movement to follow. It can line up a landing across shots, keep the person moving while the background changes on the beat, and deliver the film with an editable timeline.

In the first clip, the climber misses a hold. Watch his palm. By the time he looks up, the gym is gone.

<p align="center">
  <a href="#install-matchcut">Install</a> · <a href="#four-cuts-on-the-wall">Watch the cuts</a> ·
  <a href="examples/climbing">Try the edit</a> · <a href="docs/guide.md">Field guide</a> · <a href="README.zh-CN.md">中文指南</a>
</p>

## Install MatchCut

Choose one method. For the standalone skill, run this in your terminal.

```sh
npx skills add hey-kloping/MatchCut --skill matchcut
```

Or copy [skills/matchcut](skills/matchcut) into your agent's skills directory. The [release](https://github.com/hey-kloping/MatchCut/releases/latest) includes the same folder as a ZIP and a `.skill` archive. Pick one and keep the folder intact.

### Codex and Claude Code plugins

**Codex CLI** · In your terminal

```sh
codex plugin marketplace add hey-kloping/MatchCut
codex plugin add matchcut@matchcut
```

**Claude Code** · In a Claude Code session

```text
/plugin marketplace add hey-kloping/MatchCut
/plugin install matchcut@matchcut
```

### Render locally

The guides work with an existing editor. The bundled renderer uses Python 3.10+, FFmpeg 5.1+ with libx264 and AAC, and ffprobe. From a checkout on macOS or Linux, run the following to test your setup. See [setup and Windows notes](skills/matchcut/README.md) for the installed skill.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r skills/matchcut/requirements.txt
python skills/matchcut/tests/smoke.py
```

[Person matting](skills/matchcut/references/segmentation.md) and [4K restoration](skills/matchcut/references/super-resolution.md) have separate optional dependencies. The base install needs no model weights or GPU.

## Four cuts on the wall

Each link opens a portrait excerpt from a finished 4K climbing edit. The four studies use a new percussion track with the same cue at frame 78. The previews contain rapid cuts and flashes.

| Watch | Follow this detail | Why the cut works |
| --- | --- | --- |
| [01 · Spider-Man](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/01-contact.mp4) | Palm on the mat | The incoming hand is already under load. The viewer sees one landing. |
| [02 · Iron Man](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/02-turn.mp4) | Back of the neck | Comic panels enter behind the climber. The armor takes over the turn before the face appears. |
| [03 · Thor](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/03-drop.mp4) | Downward movement | The hand releases before the change of scene. The incoming shot has room to finish the fall. |
| [04 · Captain America](https://raw.githubusercontent.com/hey-kloping/MatchCut/media/04-reach.mp4) | Extended arm | The arm leads the eye into the shield. The rim and center reveal different pictures. |

**Try the turn.** In the [climbing study](examples/climbing), compare the two shoulder positions, inspect the actual transition frame by frame and move the impact sound by two frames. You can [rank the marked candidates](examples/climbing/turn.json) without downloading a video.

```sh
python skills/matchcut/scripts/rank.py examples/climbing/turn.json
```

## Try a brief

> Use $matchcut to carry my landing into the second clip. Keep the jump at normal speed. Show me three seconds with one impact, then give me the two closest alternatives with their frame numbers.

> Keep the actor walking through the next eight beats. Cut the background on the snare, turn the window on the hi-hat and let the prop pass in front. Give the last panel enough time for the hand to close.

> Finish my four approved portrait edits in 4K. Use lighter restoration on the one already enhanced. Keep the edit and audio intact. Show me the same-frame crops and verification reports.

## Inside MatchCut

| Editing question | Tools and decisions |
| --- | --- |
| Which shot should follow this one? | [Mark landmarks, compare motion and fit a crop](skills/matchcut/references/ranking.md) |
| What can I speed up? | [Protect the burst, label the speed and finish a phrase](skills/matchcut/references/phrasing.md) |
| How do I change the scene behind a person? | [Person and prop mattes, edge repair and independent layers](skills/matchcut/references/layers.md) |
| How can a mask lead into another shot? | [Moving apertures and continuous action](skills/matchcut/references/windows.md) |
| How do I make the timing editable? | [Frame-based JSON, separate sound and picture tracks](skills/matchcut/references/render.md) |
| Can I reuse a 10-bit master? | [SDR re-editing, working copies and color limits](skills/matchcut/references/normalization.md) |
| How do I check a 4K export? | [Real-ESRGAN, local detail, packet timing and color checks](skills/matchcut/references/super-resolution.md) |

## Contributing

Start with [the agent instructions](skills/matchcut/SKILL.md). Run `python evals/check.py` to test a clean installation, render a test cut and check the package. Use `--pack dist` to save the exact archives tested. See [release checks](docs/releasing.md) and the [changelog](CHANGELOG.md). For a bug report, include the command, versions and a minimal plan with private details removed.

## License

[MIT](LICENSE) covers the code and documentation. [The climbing edits and third-party imagery](https://github.com/hey-kloping/MatchCut/blob/media/CREDITS.md) are separate from the skill. Models and dependencies have their own terms. Bring media you have permission to use.
