"""Run the Blender and Godot starter-template smoke checks with bounded threads."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSON_MARKER = re.compile(r"@@JSON@@\s*(\{.*\})")


def run(command: list[str], label: str, cwd: Path) -> str:
    print(f"RUN {label}")
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    output = result.stdout + result.stderr
    if output:
        print(output.rstrip())
    if result.returncode:
        raise RuntimeError(f"{label} exited with code {result.returncode}")
    return output


def find_json(output: str, label: str) -> dict:
    for line in output.splitlines():
        match = JSON_MARKER.search(line)
        if match:
            return json.loads(match.group(1))
    raise RuntimeError(f"{label} did not emit its @@JSON@@ report")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", required=True, help="Blender executable path")
    parser.add_argument("--godot", required=True, help="Godot console executable path")
    parser.add_argument("--work-dir", required=True, type=Path)
    args = parser.parse_args()
    work_dir = args.work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    blend_file = work_dir / "skill_template_smoke.blend"

    try:
        build_output = run(
            [
                args.blender,
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "--threads",
                "2",
                "--python-exit-code",
                "1",
                "--python",
                str(ROOT / "templates/blender/build_scene.py"),
                "--",
                "--out",
                str(blend_file),
                "--target-height",
                "1.8",
            ],
            "Blender scene build",
            ROOT,
        )
        if "@@JSON@@" not in build_output:
            raise RuntimeError("Blender build did not emit its @@JSON@@ status line")
        if not blend_file.is_file() or blend_file.stat().st_size == 0:
            raise RuntimeError("Blender exited successfully but did not create the scene file")

        measure_output = run(
            [
                args.blender,
                "-b",
                str(blend_file),
                "--factory-startup",
                "--disable-autoexec",
                "--threads",
                "2",
                "--python-exit-code",
                "1",
                "--python",
                str(ROOT / "templates/blender/measure.py"),
            ],
            "Blender scene measurement",
            ROOT,
        )
        measurement = find_json(measure_output, "Blender measurement")
        if abs(float(measurement.get("height_m", -1)) - 1.8) > 0.001:
            raise RuntimeError(f"unexpected target height: {measurement.get('height_m')}")
        if abs(float(measurement.get("bottom_z", 999)) - 0.0) > 0.001:
            raise RuntimeError(f"target is not grounded: bottom_z={measurement.get('bottom_z')}")

        godot_project = ROOT / "templates/godot"
        run(
            [args.godot, "--headless", "--path", str(godot_project), "--editor", "--import", "--quit"],
            "Godot project import",
            ROOT,
        )
        gd_scripts = sorted(ROOT.glob("skills/**/*.gd")) + sorted(ROOT.glob("templates/**/*.gd"))
        for script in gd_scripts:
            run(
                [
                    args.godot,
                    "--headless",
                    "--path",
                    str(godot_project),
                    "--check-only",
                    "--script",
                    str(script),
                ],
                f"GDScript parse: {script.relative_to(ROOT).as_posix()}",
                ROOT,
            )
        godot_output = run(
            [args.godot, "--headless", "--path", str(godot_project), "--script", "res://scripts/check.gd"],
            "Godot HUD check",
            ROOT,
        )
        godot_reports = [json.loads(line) for line in godot_output.splitlines() if line.startswith("{")]
        if not godot_reports or not godot_reports[-1].get("ok"):
            raise RuntimeError("Godot template did not report ok=true")

        print(
            "ENGINE_SMOKE_OK "
            f"blender=scene+measure godot=import+{len(gd_scripts)}_gd_scripts+hud "
            "height_m=1.8 bottom_z=0.0"
        )
        return 0
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"ENGINE_SMOKE_FAILED {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
