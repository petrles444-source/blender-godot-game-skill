# Blender + Godot Game Skill · EN / RU

**9 agent skills and 2 adaptive templates for a Blender → Godot game pipeline.**
Verified on Blender 5.2 and Godot 4.7.2 on Windows (2026-12-13). macOS/Linux notes below are setup instructions (paths and launch), not a ready verified Mac build; not run on macOS.

[![Skills CI](https://github.com/petrles444-source/blender-godot-game-skill/actions/workflows/skills-ci.yml/badge.svg)](https://github.com/petrles444-source/blender-godot-game-skill/actions/workflows/skills-ci.yml)

[Русская версия →](README.md) · [Agent docs (EN) →](AGENTS.md) · [Документация (RU) →](AGENTS.ru.md)

Developed by:

1. **Codex GPT-6.3 Astra High** — the strongest and smartest model at the time of
   publication (the project's assessment; the skill architecture and verification
   protocol were built on it).
2. **OpenCode DeepSeek V4.1 Flash High** — the second model of the project:
   templates, documentation, measurement runs and fixes based on results.

---

## Why this exists

An asset transfer from Blender to Godot rarely breaks on the hard part. It breaks on the
boring part: scale, pivot, foot contact, units, materials after export, lighting in a
different renderer. Each such mistake costs an hour and is found by eye, not by a number.

This repository covers three things:

1. **Skills** — short instructions for an agent: what to measure before a change, how to
   verify after it, how to roll back. Not "3D tips", but sequences with commands and limits.
2. **Templates** — a working Blender scene and a Godot project that adapt by parameters
   rather than by rewriting. Both are checked by a headless script.
3. **Verification contract** — a result is proven only by a number, a frame or an exit
   code. "Looks fine" is not a result here.

What it does not provide: finished models, textures or sound; automatic store publishing;
Blender 3.x or Godot 3.x support (see [limitations](AGENTS.md#11-limitations)).

---

## Contents

| Skill | Task | Verification |
|---|---|---|
| `blender-core` | Scene, units, rig, bounds, safe bpy runs | bounds and bottom point as numbers |
| `blender-export-pipelines` | GLB/FBX, Mixamo, material transfer, export | `export_ok` and `published` in JSON |
| `blender-game-optimization` | Triangles, textures, LOD, UV and silhouette | triangle count and texture size |
| `blender-pbr-materials` | PBR maps, highlights, alpha, baking | slots and maps after import |
| `blender-plaginy` | Add-ons: operator availability, cleanup, UV | RNA check, not memory |
| `character-motion-lab` | Retargeting, gestures, IK, foot contact, GLB | per-frame sole measurement |
| `godot-4-api-pitfalls` | GDScript and Godot 4 errors after 3.x | `--check-only` and a rename table |
| `godot-lighting-environment` | Exposure, shadows, night, fog, renderers | control frame under one light |
| `godot-verify` | Scene in game: NPC, camera, cutscenes, import | evidence protocol, not a screenshot |

Templates:

- `templates/godot` — adaptive anchor-based HUD, 3D scene, headless `check.gd`.
- `templates/blender` — `build_scene.py` (height, unit scale) and `measure.py`
  (JSON: bounds, bottom point, triangles).

---

## Quick start

Windows (PowerShell) commands were verified on this machine. macOS (bash/zsh) blocks are setup instructions for paths and launch, not a verified Mac release. Linux follows the macOS variant with your local Blender/Godot paths.

### 1. Skills in OpenCode

```powershell
# Windows (PowerShell)
git clone https://github.com/petrles444-source/blender-godot-game-skill.git
cd blender-godot-game-skill
Copy-Item -Recurse .\skills\* "$env:USERPROFILE\.config\opencode\skills\"
```

```bash
# macOS / Linux
git clone https://github.com/petrles444-source/blender-godot-game-skill.git
cd blender-godot-game-skill
mkdir -p ~/.config/opencode/skills
cp -R skills/* ~/.config/opencode/skills/
```

Restart OpenCode and check that the skills are visible:

```bash
opencode api skill.list
```

### 2. Skills in Codex

```powershell
# Windows (PowerShell)
Copy-Item -Recurse .\skills\* "$env:USERPROFILE\.codex\skills\"
```

```bash
# macOS / Linux
mkdir -p ~/.codex/skills
cp -R skills/* ~/.codex/skills/
```

### 3. Godot template

Open `templates/godot` in Godot 4.3+ and press F5. Headless check:

```powershell
# Windows (PowerShell)
$godot = "C:\path\to\Godot_v4.x-stable_win64_console.exe"
& $godot --headless --path .\templates\godot --script res://scripts/check.gd
```

```bash
# macOS
godot="/Applications/Godot.app/Contents/MacOS/Godot"
"$godot" --headless --path ./templates/godot --script res://scripts/check.gd
```

Expected: JSON with `"ok": true`, exit code 0.

### 4. Blender template

```powershell
# Windows (PowerShell)
$blender = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
& $blender -b --factory-startup --python .\templates\blender\build_scene.py -- --out "$env:TEMP\scene.blend" --target-height 1.8
& $blender -b "$env:TEMP\scene.blend" --factory-startup --python .\templates\blender\measure.py
```

```bash
# macOS
blender="/Applications/Blender.app/Contents/MacOS/Blender"
"$blender" -b --factory-startup --python ./templates/blender/build_scene.py -- --out /tmp/scene.blend --target-height 1.8
"$blender" -b /tmp/scene.blend --factory-startup --python ./templates/blender/measure.py
```

Expected: an `@@JSON@@` line with `"height_m": 1.8` and `"bottom_z": 0.0`.

---

## Extension for acquiring 3D models

For sourcing assets: [3D Model Downloader on the Chrome Web Store](https://chromewebstore.google.com/detail/dgbciehalonnnehdbodnhmhkpbmllghm?utm_source=item-share-cb).
It helps save browser-accessible models from Tripo and Meshy AI pages; supported formats
include GLB, FBX, OBJ, and STL.

---

## Checks and distributable bundle

GitHub Actions checks skill metadata and workflow YAML, local Markdown links, JSON data,
and Python syntax. It then builds both templates with pinned Blender 5.2.3 and Godot 4.7.2,
checks every GDScript file, and runs the short Blender → Godot IK check. On success, the
workflow attaches a ZIP of the skills and templates to the run for 30 days. It does not
publish releases or write to the repository.

Run the same checks locally:

```powershell
python -m pip install -r requirements-ci.txt
python .\tools\validate_repo.py
ruff check --output-format=concise --no-fix --select E4,E7,E9,F,A001,A002 skills templates tools
python .\tools\engine_smoke.py --blender $blender --godot $godot --work-dir "$env:TEMP\skill-smoke"
python .\tools\build_bundle.py --out "$env:TEMP\blender-godot-game-skill.zip"
```

`build_bundle.py` creates a deterministic ZIP: identical source contents produce the same
SHA-256. The archive contains agent docs, skills, and templates; editor caches and
temporary outputs are excluded.

---

## Agent documentation

- [AGENTS.md](AGENTS.md) — skill contracts, preconditions, verification protocol,
  failure taxonomy, change procedure.
- [AGENTS.ru.md](AGENTS.ru.md) — the same in Russian.

The documentation is deliberately dry: definitions, inputs and outputs, numbers, failure
conditions. It does not paraphrase the skills; it defines when a skill is mandatory, what
counts as evidence, and what to do when a tool is missing.

---

## License and provenance

MIT — see [LICENSE](LICENSE). Parts are adapted from open MIT-licensed agent skill sets;
sources are listed in [NOTICE.md](NOTICE.md). Blender and Godot trademarks belong to their
owners; this repository is not affiliated with them.
