"""Create a deterministic distributable ZIP containing skills and templates."""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (
    ".gitattributes",
    "AGENTS.md",
    "AGENTS.ru.md",
    "LICENSE",
    "NOTICE.md",
    "README.en.md",
    "README.md",
    "skills",
    "templates",
)
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
EXCLUDED_DIRS = {".godot", ".ruff_cache", "__pycache__", "node_modules", ".idea", ".vscode"}
EXCLUDED_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}


def collect_files() -> list[tuple[Path, str]]:
    entries: list[tuple[Path, str]] = []
    for item in INCLUDE:
        source = ROOT / item
        if not source.exists():
            raise FileNotFoundError(f"required bundle input is missing: {item}")
        paths = [source] if source.is_file() else sorted(path for path in source.rglob("*") if path.is_file())
        for path in paths:
            relative = path.relative_to(ROOT)
            if any(part in EXCLUDED_DIRS for part in relative.parts):
                continue
            if path.name.casefold() in EXCLUDED_NAMES or path.suffix.casefold() in {".pyc", ".blend1", ".tmp"}:
                continue
            if ".bak" in path.name.casefold():
                continue
            if path.is_symlink():
                raise ValueError(f"symlinks are not allowed in bundle: {path.relative_to(ROOT)}")
            resolved = path.resolve()
            resolved.relative_to(ROOT)
            arcname = path.relative_to(ROOT).as_posix()
            entries.append((path, arcname))
    return sorted(entries, key=lambda entry: entry[1].casefold())


def build(output: Path) -> int:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files = collect_files()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for source, arcname in files:
            info = zipfile.ZipInfo(arcname, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = (0o100644 & 0xFFFF) << 16
            archive.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_STORED)
    print(f"BUNDLE_OK files={len(files)} bytes={output.stat().st_size} path={output}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="output ZIP path")
    args = parser.parse_args()
    try:
        return build(args.out)
    except (OSError, ValueError) as exc:
        print(f"BUNDLE_FAILED {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
