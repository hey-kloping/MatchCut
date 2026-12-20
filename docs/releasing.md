# Release MatchCut

Use Python 3.10+ and install FFmpeg with `libx264`, AAC and `ffprobe` on your PATH.
From the repository root, set up a virtual environment once.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r skills/matchcut/requirements.txt
```

Run `python evals/check.py` for an offline check. It builds the install archive in memory,
extracts it to a temporary directory and runs the unit suite and `tests/smoke.py`.
The smoke test renders temporary test signals and checks timing, layers and audio.
Some super-resolution tests skip without optional codecs, libraries or weights.
The release check leaves local model weights out of the test environment.

## Review and package

1. Review the public diff, including README examples and media rights. Keep private footage,
   credentials, model weights and local paths out of the repository.
2. Review changes to the file list in [the checker](../evals/check.py). It rejects unlisted
   files, symlinks, binary content and common private path and token patterns.
   Run this from a fresh checkout. Keep model weights outside the release tree.
3. Choose a new or empty output directory. The command below repeats the checks and saves
   the exact archive that passed.

```sh
python evals/check.py --pack dist
cd dist
shasum -a 256 -c SHA256SUMS
cmp matchcut.zip matchcut.skill
```

On Linux, `sha256sum -c SHA256SUMS` also works. Attach both archives and `SHA256SUMS`
to the GitHub release for the tested commit. The archives are byte-identical ZIP files
with a single `matchcut/` directory. Fixed timestamps, permissions and entry
order make builds reproducible for identical source bytes. Repository-only case studies
and release tools stay outside the installed skill.
