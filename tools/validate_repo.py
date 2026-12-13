"""Validate skill metadata, local Markdown links, JSON data, and Python syntax."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
REQUIRED_SKILL_FILES = ("SKILL.md", "LICENSE")
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
REFERENCE_LINK = re.compile(r"^\s*\[[^\]]+\]:\s*(\S+)", re.MULTILINE)


def fail(errors: list[str], path: Path, message: str) -> None:
    errors.append(f"{path.relative_to(ROOT).as_posix()}: {message}")


def parse_skill_header(path: Path, errors: list[str]) -> tuple[str, str] | None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        fail(errors, path, "missing YAML frontmatter opener")
        return None
    end = text.find("\n---\n", 4)
    if end < 0:
        fail(errors, path, "missing YAML frontmatter closer")
        return None
    try:
        fields = yaml.safe_load(text[4:end])
    except yaml.YAMLError as exc:
        fail(errors, path, f"invalid YAML frontmatter: {exc}")
        return None
    if not isinstance(fields, dict):
        fail(errors, path, "frontmatter must be a YAML mapping")
        return None
    name = fields.get("name")
    description = fields.get("description")
    name = name.strip() if isinstance(name, str) else ""
    description = description.strip() if isinstance(description, str) else ""
    if not name:
        fail(errors, path, "frontmatter requires a non-empty name")
    if not description:
        fail(errors, path, "frontmatter requires a non-empty description")
    return name, description


def markdown_targets(text: str) -> list[str]:
    targets = [match.group(1).strip() for match in MARKDOWN_LINK.finditer(text)]
    targets.extend(match.group(1).strip() for match in REFERENCE_LINK.finditer(text))
    return targets


def check_markdown_links(path: Path, errors: list[str]) -> int:
    text = path.read_text(encoding="utf-8")
    checked = 0
    for raw_target in markdown_targets(text):
        target = raw_target.strip("<>").split()[0]
        parsed = urlsplit(target)
        if parsed.scheme or target.startswith("//") or not parsed.path:
            continue
        decoded_path = unquote(parsed.path)
        candidate = (path.parent / decoded_path).resolve()
        try:
            candidate.relative_to(ROOT)
        except ValueError:
            fail(errors, path, f"link escapes repository: {raw_target}")
            continue
        checked += 1
        if not candidate.exists():
            fail(errors, path, f"broken local link: {raw_target}")
    return checked


def main() -> int:
    errors: list[str] = []
    skill_dirs = sorted(path for path in SKILLS.iterdir() if path.is_dir())
    if not skill_dirs:
        errors.append("skills/: no skill directories found")

    names: dict[str, Path] = {}
    for skill_dir in skill_dirs:
        for required in REQUIRED_SKILL_FILES:
            if not (skill_dir / required).is_file():
                fail(errors, skill_dir, f"missing required file {required}")
        skill_file = skill_dir / "SKILL.md"
        if skill_file.is_file():
            header = parse_skill_header(skill_file, errors)
            if header is not None:
                name, _description = header
                if name != skill_dir.name:
                    fail(errors, skill_file, f"name {name!r} must match folder {skill_dir.name!r}")
                if name in names:
                    fail(errors, skill_file, f"duplicate skill name also used by {names[name].relative_to(ROOT)}")
                names[name] = skill_file

    markdown_files = sorted(ROOT.rglob("*.md"))
    markdown_files = [path for path in markdown_files if ".git" not in path.parts and ".godot" not in path.parts]
    checked_links = sum(check_markdown_links(path, errors) for path in markdown_files)

    json_files = sorted(path for path in ROOT.rglob("*.json") if ".git" not in path.parts and ".godot" not in path.parts)
    for path in json_files:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            fail(errors, path, f"invalid JSON: {exc}")

    python_files = sorted(path for path in ROOT.rglob("*.py") if ".git" not in path.parts and ".godot" not in path.parts)
    for path in python_files:
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeError, SyntaxError) as exc:
            fail(errors, path, f"Python syntax error: {exc}")

    workflow_dir = ROOT / ".github/workflows"
    workflow_files = sorted(workflow_dir.glob("*.yml")) + sorted(workflow_dir.glob("*.yaml"))
    if not workflow_files:
        errors.append(".github/workflows/: no workflow files found")
    for path in workflow_files:
        try:
            workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            fail(errors, path, f"invalid workflow YAML: {exc}")
            continue
        if not isinstance(workflow, dict):
            fail(errors, path, "workflow root must be a mapping")
            continue
        triggers = workflow.get("on", {})
        required_triggers = {"push", "pull_request", "workflow_dispatch"}
        if not isinstance(triggers, dict) or not required_triggers.issubset(triggers):
            fail(errors, path, "workflow must define push, pull_request, and workflow_dispatch triggers")
        permissions = workflow.get("permissions", {})
        if not isinstance(permissions, dict) or permissions.get("contents") != "read":
            fail(errors, path, "workflow must restrict contents permission to read")
        jobs = workflow.get("jobs", {})
        if not isinstance(jobs, dict) or not {"static", "engine-smoke", "bundle"}.issubset(jobs):
            fail(errors, path, "workflow must define static, engine-smoke, and bundle jobs")

    if errors:
        for error in errors:
            print(f"FAIL {error}")
        print(f"VALIDATION_FAILED errors={len(errors)}")
        return 1

    print(
        "VALIDATION_OK "
        f"skills={len(skill_dirs)} markdown={len(markdown_files)} "
        f"local_links={checked_links} json={len(json_files)} python={len(python_files)} "
        f"workflows={len(workflow_files)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
