"""Test a clean install offline and optionally save the exact archive tested."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

NAME = "matchcut"
SOURCE = Path(__file__).resolve().parents[1] / "skills" / NAME
GUIDES = "editing layers normalization phrasing ranking render segmentation super-resolution windows"
FILES = {
    ".gitignore", "LICENSE", "README.md", "README.zh-CN.md", "SKILL.md", "agents/openai.yaml",
    "requirements.txt", "requirements-sr.txt", "requirements-seg.txt", "scripts/vision_matte.swift",
    "tests/smoke.py", "references/workflow.zh-CN.md",
    *(f"references/{lang}{n}.md" for n in GUIDES.split() for lang in ("", "zh-CN/")),
    *(f"scripts/{n}.py" for n in (
        "align cues extract inspect_frames mattes normalize phrase rank render rhythm segment "
        "speedfx sr_audit sr_frame sr_models upscale"
    ).split()),
    *(f"tests/test_{n}.py" for n in (
        "cues layers mattes normalize phrase rank segment speed sr_audit sr_models upscale"
    ).split()),
}
SKIP = {".venv", ".venv-sr", "__pycache__", ".pytest_cache", ".ruff_cache", ".DS_Store"}
PRIVATE = re.compile(
    r"/(?:Users|home|var/folders)/|[A-Z]:[\\/]Users[\\/]|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?:github_pat_|gh[pousr]_|sk-)[\w-]{18,}|https?://[^/\s]+:[^/\s]+@",
    re.I,
)


def verify_repo():
    root = SOURCE.parents[1]
    if not (SOURCE / "SKILL.md").read_text(encoding="utf-8").startswith(
        f"---\nname: {NAME}\ndescription: "
    ):
        raise SystemExit("Check the skill frontmatter")
    version = None
    for folder in ("", ".claude-plugin"):
        plugin = json.loads((root / folder / "plugin.json").read_text(encoding="utf-8"))
        version = version or plugin["version"]
        if plugin["name"] != NAME or plugin["version"] != version:
            raise SystemExit("Plugin manifests differ")
    for folder in (".agents/plugins", ".claude-plugin"):
        market = json.loads((root / folder / "marketplace.json").read_text(encoding="utf-8"))
        if market["name"] != NAME or market["plugins"][0]["name"] != NAME:
            raise SystemExit("Check the marketplace name")
    for file in [*SOURCE.rglob("*.md"), root / "README.md", root / "README.zh-CN.md",
                 *root.glob("docs/*.md"), *root.glob("examples/*/*.md")]:
        doc = file.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^ )]+)\)", doc):
            path = target.split("#")[0]
            if path and "://" not in path and not (file.parent / path).exists():
                raise SystemExit(f"Missing link in {file.name}: {target}")


def build():
    verify_repo()
    if SOURCE.is_symlink() or SOURCE.parent.is_symlink():
        raise SystemExit("Expected a local skill directory")
    seen = set()
    for root, dirs, files in os.walk(SOURCE):
        dirs[:] = sorted(set(dirs) - SKIP)
        for name in [*dirs, *sorted(set(files) - SKIP)]:
            path = Path(root) / name
            rel = path.relative_to(SOURCE).as_posix()
            if path.is_symlink():
                raise SystemExit(f"Symlink in skill: {rel}")
            if name in files:
                if rel not in FILES or not path.is_file():
                    raise SystemExit(f"Unexpected file in skill: {rel}")
                seen.add(rel)
    if FILES - seen:
        raise SystemExit(f"Missing files: {sorted(FILES - seen)}")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for rel in sorted(FILES):
            data = (SOURCE / rel).read_bytes()
            if b"\0" in data or PRIVATE.search(data.decode("utf-8")):
                raise SystemExit(f"Check binary or private content: {rel}")
            entry = zipfile.ZipInfo(f"{NAME}/{rel}")  # Fixed timestamp and stored bytes.
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    return buffer.getvalue()


def check(data):
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONOPTIMIZE", "MATCH_CUT_SR_WEIGHTS"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(tmp)
        for args in (["-m", "unittest", "discover", "-s", "tests"], ["tests/smoke.py"]):
            subprocess.run([sys.executable, *args], cwd=Path(tmp) / NAME, env=env, check=True)


def pack(dest, data):
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise SystemExit("Choose an empty output directory")
    digest = hashlib.sha256(data).hexdigest()
    names = [f"{NAME}.zip", f"{NAME}.skill"]
    for name in names:
        (dest / name).write_bytes(data)
    sums = "".join(f"{digest}  {name}\n" for name in names)
    (dest / "SHA256SUMS").write_bytes(sums.encode("ascii"))
    print(sums, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, metavar="DIR", help="write to a new or empty directory")
    args = parser.parse_args()
    payload = build()
    check(payload)
    if args.pack:
        pack(args.pack, payload)
