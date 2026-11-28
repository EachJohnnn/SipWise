"""Package the Git working tree, including new source files, for course hand-off."""

import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "dist" / "SipWise-source.zip"


def main():
    tracked = subprocess.check_output(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            "README.md",
            ".gitignore",
            "SipWise.code-workspace",
            ".vscode/settings.json",
            "backend",
            "frontend",
            "docs",
            "AGENTS.md",
            "tools/ui-ux-pro-max",
            "scripts",
        ],
        cwd=ROOT,
    )
    OUTPUT.parent.mkdir(exist_ok=True)
    with NamedTemporaryFile(dir=OUTPUT.parent, suffix=".tmp", delete=False) as temp:
        staging = Path(temp.name)
    try:
        with ZipFile(staging, "w", compression=ZIP_DEFLATED) as archive:
            for entry in sorted(set(tracked.decode().split("\0")) - {""}):
                path = ROOT / entry
                if path.is_file() and not path.is_symlink():
                    archive.write(path, "SipWise/" + entry)
        staging.replace(OUTPUT)
    finally:
        staging.unlink(missing_ok=True)
    print(OUTPUT)


if __name__ == "__main__":
    main()
