"""Offline integration test. No user media, network, GPU or installed skill required."""

import json
import subprocess as sp
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def run(script, *args, fail=False):
    cmd = [sys.executable, str(ROOT / script), *map(str, args)]
    r = sp.run(cmd, text=True, capture_output=True, timeout=120)
    if (r.returncode != 0) != fail or "Traceback" in r.stderr:
        raise RuntimeError(f"{script} exited {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def rgb(path):
    data = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vf",
            "scale=90:160",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    return np.frombuffer(data, "u1").reshape(-1, 160, 90, 3).astype("f")


def test(d):
    # Plain test signals only. The suite never ships or opens any personal footage.
    d.mkdir()
    for index, name in enumerate(("a", "b", "foreground", "strip")):
        cmd = ["ffmpeg", "-v", "error", "-f", "rawvideo", "-s", "180x320",
               "-pix_fmt", "rgb24", "-r", "30", "-i", "-", "-c:v", "libx264",
               "-crf", "12", "-pix_fmt", "yuv420p", str(d / (name + ".mp4"))]
        x = np.arange(180)
        levels = np.array([35, 197, 115, 70])
        # Moving greyscale bars distinguish adjacent input frames without artwork.
        bars = levels[index] + 36 * (((x + 4 * np.arange(76)[:, None]) % 71) < 32)
        sp.run(cmd, input=np.broadcast_to(bars[:, None, :, None], (76, 320, 180, 3))
               .astype("u1").tobytes(), check=True)
    samples = np.zeros(4 * 48000, dtype="<i2")
    samples[38400:38912] = np.random.default_rng(4).integers(-14000, 14000, 512)
    with wave.open(str(d / "pulse.wav"), "wb") as wav:
        wav.setparams((1, 2, 48000, 0, "NONE", ""))
        wav.writeframes(samples.tobytes())
    (d / "edit.json").write_text(json.dumps({
        "size": [180, 320], "fps": "30",
        "shots": [{"file": "a.mp4", "frames": 24},
                  {"file": "b.mp4", "frames": 72},
                  {"file": "a.mp4", "start": 0.8, "frames": 24}],
        "audio": [{"file": "pulse.wav", "at": 0, "frames": 120}]
    }), encoding="utf-8")
    edit = d / "edit.json"
    render = "scripts/render.py"
    out = d / "mix.mp4"
    run(render, edit, "--check")
    run(render, edit, "--out", out)
    original = out.read_bytes()
    run(render, edit, "--out", out, fail=True)
    assert original == out.read_bytes()
    frames = rgb(out)
    assert len(frames) == 120
    # The action resumes at the exact next source frame after the interruption.
    first_source = rgb(d / "a.mp4")
    for i, j in [(0, 0), (23, 23), (96, 24), (119, 47)]:
        assert np.abs(frames[i] - first_source[j]).mean() < 4
    report = d / "hits.json"
    run("scripts/rhythm.py", out, "--start", 0.2, "--duration", 3.6, "--reference", "--out", report)
    data = json.loads(report.read_text())
    assert data["reference"]["frame_count"] == 108
    assert any(abs(c["frame"] - 18) <= 1 for c in data["reference"]["cuts"])
    assert any(abs(p["frame"] - 18) <= 1 for p in data["candidates"])
    # Use the onset in an excerpt starting 6 frames into the finished movie.
    score = d / "score.json"
    score.write_text(
        json.dumps([dict(name="match", layer="front", near=18, action="replace background")]),
        encoding="utf-8",
    )
    run("scripts/cues.py", report, score, "--at", 6, "--out", d / "cues.json")
    match = json.loads((d / "cues.json").read_text())["cues"]["match"]
    assert abs(match["frame"] - 24) <= 1 and match["hit"]
    # Extract and recombine a real video foreground over a changing background.
    src = d / "foreground.mp4"
    args = ["--start", 0.4, "--frames", 6, "--fps", 30]
    run("scripts/extract.py", src, *args, "--out", d / "rgb")
    run("scripts/extract.py", src, *args, "--out", d / "rgb", fail=True)
    run("scripts/extract.py", src, "--frames", 99, "--fps", 30, "--out", d / "short", fail=True)
    assert not (d / "short").exists()
    masks = d / "masks"
    masks.mkdir()
    for frame in (d / "rgb").glob("*.png"):
        with Image.open(frame) as im:
            mask = Image.new("L", im.size)
            mask.paste(255, (0, 0, im.width // 2, im.height))
            mask.save(masks / frame.name)
    run("scripts/mattes.py", "--frames", d / "rgb", "--masks", masks, "--out", d / "key")
    layered = dict(
        size=[180, 320],
        fps=30,
        shots=[dict(file="a.mp4", frames=3), dict(file="b.mp4", frames=3)],
        layers=[
            dict(file="strip.mp4", at=0, frames=6, rect=[0, 0.8, 1, 1]),
            dict(sequence="key/rgba", at=0, frames=6),
        ],
    )
    layered_file = d / "layered.json"
    layered_file.write_text(json.dumps(layered), encoding="utf-8")
    run(render, layered_file, "--out", d / "layers.mp4")
    result = rgb(d / "layers.mp4")
    assert np.abs(result[:, :, :42] - rgb(src)[12:18, :, :42]).mean() < 5
    assert np.abs(result[:3, :120, 48:] - first_source[:3, :120, 48:]).mean() < 5
    assert np.abs(result[3:, :120, 48:] - rgb(d / "b.mp4")[:3, :120, 48:]).mean() < 5
    # Hold two cutout samples while the independent window rotates onto its side.
    # The right side still comes from the base, not a stretched copy of the cutout.
    half = Image.new("L", (90, 160))
    half.paste(255, (0, 0, 45, 160))
    half.save(d / "half.png")
    layered["layers"] = [
        dict(sequence="key/rgba", at=0, frames=6, frame_map=[0, 0, 1, 2, 3, 3],
             mask=dict(file="half.png", keys=[dict(frame=5, angle=90)]))
    ]
    layered_file.write_text(json.dumps(layered), encoding="utf-8")
    run(render, layered_file, "--out", d / "window.mp4")
    rotated = rgb(d / "window.mp4")
    front = rgb(src)
    assert np.abs(rotated[0, :, :40] - front[12, :, :40]).mean() < 5
    # At 90 degrees the 90-pixel width spans y=35..124. The half-mask
    # covers y=35..79, with the second shot visible both above and below.
    assert np.abs(rotated[-1, :30, 8:40] - rgb(d / "b.mp4")[2, :30, 8:40]).mean() < 5
    assert np.abs(rotated[-1, 40:74, 8:40] - front[15, 40:74, 8:40]).mean() < 5
    assert np.abs(rotated[-1, 86:, 8:40] - rgb(d / "b.mp4")[2, 86:, 8:40]).mean() < 5
    sheet = d / "pairs.jpg"
    run(
        "scripts/inspect_frames.py",
        out,
        "--start",
        0.7,
        "--compare",
        d / "a.mp4",
        "--duration",
        0.2,
        "--fps",
        30,
        "--out",
        sheet,
    )
    with Image.open(sheet) as im:
        im.verify()
    fit = json.loads(
        run(
            "scripts/align.py",
            "--size",
            100,
            200,
            "--source-size",
            100,
            200,
            "--pair",
            0.3,
            0.3,
            0.4,
            0.4,
            "--pair",
            0.7,
            0.7,
            0.6,
            0.6,
        )
    )
    assert fit["shot_fields"]["zoom"] == [2, 2] and fit["rms_px"] == 0
    # Adjacent picks on either side of the same presentation boundary.
    cfg = {
        "size": [180, 320],
        "fps": "30",
        "shots": [{"file": "foreground.mp4", "start": s, "frames": 2} for s in [0.433, 0.433333]],
    }
    test_file = d / "test.json"
    test_file.write_text(json.dumps(cfg), encoding="utf-8")
    run(render, test_file, "--out", d / "picks.mp4")
    source = rgb(d / "foreground.mp4")
    chosen = rgb(d / "picks.mp4")
    assert [int(np.abs(source - frame).mean((1, 2, 3)).argmin()) for frame in chosen] == [
        12,
        13,
        13,
        14,
    ]
    # Exercise overlays, both moving transitions, stills, stereo mix and fractional fps.
    Image.new("RGBA", (24, 24), (240, 30, 30, 245)).save(d / "panel.png")
    cfg["fps"] = "48000/1001"
    cfg["shots"] = [
        {"file": "panel.png", "frames": 4},
        {
            "file": "a.mp4",
            "frames": 8,
            "wipe": {"kind": "diagonal", "frames": 2},
            "panel": {"file": "panel.png", "rect": [0, 0, 1, 0.2]},
        },
        {
            "file": "b.mp4",
            "frames": 8,
            "wipe": {"kind": "outside-in", "frames": 3},
            "end_focus": [0.4, 0.55],
            "zoom": [1.1, 1.23],
        },
    ]
    cfg["audio"] = [
        {"file": "pulse.wav", "frames": 20, "at": 0},
        {"file": "pulse.wav", "start": 0.2, "frames": 8, "at": 6, "gain_db": -6},
    ]
    test_file.write_text(json.dumps(cfg), encoding="utf-8")
    run(render, test_file, "--out", d / "wipe.mp4")
    q = rgb(d / "wipe.mp4")
    assert len(q) == 20 and q[9, 10, 40, 0] > 180 and q[9, 10, 40, 2] < 70
    cfg["shots"][1]["start"] = 7
    test_file.write_text(json.dumps(cfg), encoding="utf-8")
    run(render, test_file, "--out", d / "invalid.mp4", fail=True)
    assert not (d / "invalid.mp4").exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp) / "sample 01")
    print("MatchCut integration checks passed.")
