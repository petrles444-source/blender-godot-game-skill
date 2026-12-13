# Agent documentation · Blender + Godot Game Skill

Document version: 1.0 (2026-12-13). Verified on Blender 5.2 and Godot 4.7.2.
Russian version: [AGENTS.ru.md](AGENTS.ru.md).

This document is addressed to the executor — a human or an agent — who applies the
skills in this repository to a real project. It does not paraphrase the skills and does
not replace them. It sets the frame: when a skill is mandatory, what counts as evidence,
what to do when a tool is missing, and how to roll a change back.

---

## 1. Purpose

The repository closes the gap between two states of an asset: "built in Blender" and
"works in Godot". The gap almost always runs through measurable quantities — scale,
pivot, foot bottom point, scene units, triangle count, texture size, exposure. Errors in
these quantities are invisible in source code and are not caught by a compiler, but they
are visible in the frame and they cost time.

Hence three parts of the repository and their functions:

| Part | Function | Shape |
|---|---|---|
| `skills/` | Drive work to a verifiable result | 9 directories, 27 `references/` files, 36 scripts |
| `templates/` | Provide a starting point that adapts by parameters | 2 directories, 2 headless checks |
| This document | Define application and acceptance rules | contract, protocol, taxonomy |

The repository contains no models, textures or sound. It does not publish builds to
stores and does not replace an artistic decision: a skill verifies that a decision is
implemented as declared, not that the decision is good.

---

## 2. Definitions

**Skill** — a directory with a `SKILL.md` file that has a YAML header (`name`,
`description`) and a body: a preamble with the order of actions, then sections by symptom.
A skill is loaded by an agent as a unit of knowledge and is invoked by `name`.

**Skill contract** — five elements without which a skill is not functional: input (what
must be known before starting), sequence (what to do and in which order), threshold (the
number at which the result is accepted), verification (the command producing that number),
and rollback (how to restore the previous state).

**Evidence** — an observable result: a number from a measurement, JSON from a script, a
process exit code, a saved frame from a known camera, a line in an engine log. A claim
without one of these carriers is not evidence.

**Adaptive template** — a project or script that changes behaviour through parameters and
does not require rewriting for the task. A template must have a check that exits with
code 0 or 1.

**Threshold** — a numeric acceptance boundary stated in the skill. Example: the sole
bottom point is not lower than 0.02 m and not higher than 0.05 m above the floor plane
on a support frame.

---

## 3. Skill contract

Every directory in `skills/` has the same layout:

```
skills/<name>/
  SKILL.md          # header + preamble + sections
  LICENSE           # MIT
  references/*.md   # symptom-oriented deep dives, read selectively
  scripts/*         # executable checks and operations
  examples/*        # JSON recipes (where applicable)
```

Rules that all nine skills follow:

1. **The preamble sets the order.** It answers "what to establish before a change", not
   "what Blender is". It is always read in full.
2. **The body is organised by symptom.** A section opens with an observable sign ("the
   character floats above the floor"), not with a tool name.
3. **`references/` is read selectively.** A file is opened when the symptom matches.
   Reading all files at once is neither required nor encouraged: that is context cost.
4. **A script prints data, not judgement.** The format is an `@@JSON@@ {...}` line or
   plain JSON. The executor decides from numbers.
5. **A destructive operation requires a copy.** Editing a `.blend`, overwriting a GLB or
   deleting objects happens on a copy; the copy path is named in the command.
6. **Rollback is written in the skill.** For a file — a dated copy next to it; for a
   scene — `--factory-startup` and a repeat run of the build script.

Measured body sizes (characters, header excluded) as of 2026-12-13:

| Skill | Body | `references` | Scripts |
|---|---:|---:|---:|
| `blender-core` | 4,227 | 3 | 5 |
| `blender-export-pipelines` | 5,087 | 5 | 2 |
| `blender-game-optimization` | 5,180 | 7 | 11 |
| `blender-pbr-materials` | 8,033 | 1 | 2 |
| `blender-plaginy` | 4,284 | 0 | 0 |
| `character-motion-lab` | 5,001 | 3 | 11 |
| `godot-4-api-pitfalls` | 13,284 | 1 | 0 |
| `godot-lighting-environment` | 2,773 | 3 | 1 |
| `godot-verify` | 3,084 | 4 | 4 |

The body budget is 10,000 characters per skill. Exceeding it is allowed only for API
mapping tables, where shortening increases the risk of error (`godot-4-api-pitfalls`).

---

## 4. Skill registry

### 4.1. `blender-core`

- **Input:** path to a `.blend` or GLB, rig name, target character height in metres,
  scene units (`scale_length`).
- **Operations:** environment and version report (`scripts/env_report.py`), bounds and
  bottom point from evaluated meshes (`scripts/rig_bounds.py`), safe bpy runs without
  script auto-execution (`scripts/run_in_blender.py`).
- **Output:** JSON with bounds, bottom point, triangle count, units.
- **Acceptance:** `bottom_z` is 0 within 0.01 m; height falls into the target interval;
  scene units match the engine's expectation.
- **Typical failure:** the character "floats" because the pivot sits at the centre of
  mass, not because of scale. Sign: `bottom_z > 0` with a correct height.

### 4.2. `blender-export-pipelines`

- **Input:** a copy of the `.blend`, a set of objects or a collection, target engine
  (`godot`, `unity`, `unreal`, `roblox`, web), required clips.
- **Operations:** GLB/FBX export with an explicit preset (`scripts/export_asset.py`),
  material transfer onto an animated skeleton, Mixamo discrepancy analysis.
- **Output:** the file plus JSON `{"export_ok": …, "published": …, "skins": …, "clips": […]}`.
- **Acceptance:** `export_ok` is true; `skins` equals 1 for a humanoid; clip durations
  match the source; no empty materials in the new file.
- **Typical failure:** textures were lost when exporting an FBX from Mixamo. The fix is
  to transfer materials from the textured GLB by matching UVs and slots, not to re-export.

### 4.3. `blender-game-optimization`

- **Input:** asset folder, triangle and texture-memory budget, part list.
- **Operations:** primitive and map inventory (`scripts/asset_lab.py`), mesh statistics
  (`scripts/mesh_stats.py`), review views (`scripts/mesh_views.py`), LOD drafts
  (`scripts/make_lods.py`), review decision (`scripts/review_decision.py`).
- **Output:** per-primitive JSON (vertices, triangles, materials, morphs) and a decision
  `pack / fix / split / drop`.
- **Acceptance:** total triangles within budget; silhouette and UV unchanged in the
  reviewed area; part areas changed by no more than the stated percentage.
- **Typical failure:** eyeballed simplification destroys UV seams. Sign: the seam count
  grows after Collapse while geometry is otherwise unchanged.

### 4.4. `blender-pbr-materials`

- **Input:** map set (albedo, roughness, metallic, normal, AO), material name, objects.
- **Operations:** build a material from maps detected by filename
  (`scripts/build_pbr_material.py`), check PBR values, handle alpha and baking.
- **Output:** the material in the scene plus a report on slots and detected maps.
- **Acceptance:** all expected maps found; `metallic` and `roughness` not swapped; alpha
  mode matches the engine; the look is judged under the correct view transform.
- **Typical failure:** the material looks different in the engine because of a different
  view transform and a different map set, not because of the shader itself.

### 4.5. `blender-plaginy`

- **Input:** add-on name, required operation (`uv`, `cleanup`, `modeling`).
- **Operations:** check operator availability through RNA, install an extension with
  `blender --command extension install`, diagnose conflicts.
- **Output:** the operator `identifier`, or an explicit "this operator does not exist in
  this profile".
- **Acceptance:** the operator is callable, not merely importable; the add-on version
  matches the Blender version.
- **Typical failure:** a script references an add-on absent from the profile. The check is
  `get_rna_type()`, not `import`.

### 4.6. `character-motion-lab`

- **Input:** target model (GLB), motion source (FBX or GLB), frame range, gesture recipe
  (JSON in `examples/`).
- **Operations:** hierarchy inspection (`scripts/run.py --inspect`), retargeting, IK
  (`scripts/limb_ik.gd`), per-frame sole measurement (`--soles`), control frame rendering
  (`--render`), result verification (`--verify`).
- **Output:** a model copy with the clip, per-frame JSON (sole bottom, gaze deviation,
  elbow angles), video and frames.
- **Acceptance:** the support sole stays within tolerance on support frames; the elbow is
  not inverted; body and head agree when turning to a partner; `--verify` returns 0.
- **Typical failure:** the clip transferred but the character drifts across the floor.
  The cause is root scale or differing source and target units, not retargeting itself.

### 4.7. `godot-4-api-pitfalls`

- **Input:** a `.gd` file, engine version, error text.
- **Operations:** map Godot 3 → Godot 4 calls using `references/renames.md`, check with
  the parser (`godot --check-only`), analyse the log.
- **Output:** the fixed file plus a list of replacements the parser does not catch.
- **Acceptance:** `--check-only` reports no errors; replacements applied deliberately,
  not mechanically; places where the parser stays silent are checked (dynamic receiver,
  string signals).
- **Typical failure:** `--check-only` passes but the scene crashes at runtime because of
  a `get_node` on a stale path or a string `emit_signal`.

### 4.8. `godot-lighting-environment`

- **Input:** scene, renderer (Forward+, Mobile, Compatibility), lighting task (day, night,
  interior), target frame.
- **Operations:** configure environment and light for the task
  (`scripts/lighting_preset.gd` as a set of examples, not a ready preset), take a control
  frame under a single source.
- **Output:** modified scene resources plus before/after frames from the same camera.
- **Acceptance:** with the sun disabled the scene stays readable; shadows are contact
  shadows; exposure does not clip light materials; renderer differences are accounted for.
- **Typical failure:** the scene looks flat because of tone mapping and missing contact
  shadows, not because of light intensity.

### 4.9. `godot-verify`

- **Input:** Godot project, scene, claim under test (NPC gaze, foot support, camera,
  cutscene, import, scene transition).
- **Operations:** project scan (`scripts/project_scan.py`), stand scene with an opening
  (`scripts/room_builder.gd`), pose and frame measurement (`scripts/stage_probe.gd`),
  claim run (`scripts/stage_test.gd`).
- **Output:** per-claim JSON with coordinates, angles and an exit code.
- **Acceptance:** every claim has a "measured / threshold" pair; the frame is taken from
  the active camera; the check reproduces on a repeated run.
- **Typical failure:** "works" is confirmed by an editor screenshot instead of an in-game
  frame. An editor frame does not show what the player sees.

---

## 5. Environment preconditions

The skills were verified on Windows (PowerShell 5.1/7). macOS (bash/zsh) and Linux material in this repository is setup guidance (paths and launch), not a ready verified Mac build. Numbers in this document were measured on Windows.

| Component | Requirement | Check |
|---|---|---|
| Blender | 5.2, path known | `& $blender --version` |
| Godot | 4.3+, console build for automation | `& $godot --version` |
| Python | 3.10+ for scripts outside Blender | `python --version` |
| Node.js | only for `mesh_ops.mjs` and `package.json` in optimization | `node --version` |
| Shell | PowerShell 5.1+ (Windows) or bash/zsh (macOS/Linux) | `$PSVersionTable.PSVersion` / `echo $SHELL` |

Launch rules that must not be broken:

1. **Blender runs with `-b --factory-startup`.** `--factory-startup` excludes user
   add-ons and preferences; `-b` excludes the window. For scripts that modify a file,
   add `--disable-autoexec` and `--python-exit-code 1` so a Python error becomes a
   non-zero exit code instead of a silent continuation.
2. **Skill arguments are separated by `--`.** Everything after `--` is read by the
   script's `argparse`; everything before belongs to Blender.
3. **Godot is checked with the console build.** `--headless` requires a console build;
   the GUI build on Windows prints to a separate window and breaks automation.
4. **The working directory is the skill directory.** Scripts resolve `scripts/`
   relative to the current directory; running from elsewhere yields "file not found".
5. **Encoding.** `.py` — UTF-8 without BOM; `.gd` — UTF-8; `.ps1` with non-ASCII text —
   BOM only, otherwise PowerShell 5.1 reads it as ANSI and corrupts the text.

External MCP servers (Blender MCP, Godot MCP) are **not required** by these skills.
If they exist in the environment and are disabled, that is not an error: all checks run
through the command line and headless launches.

---

## 6. Verification protocol

Every claim in a report belongs to one of four levels. The level is stated explicitly,
because "verified" without a level is not information.

| Level | Carrier | Proves | Does not prove |
|---|---|---|---|
| **E0** | file exists, text read | that code is written | that code works |
| **E1** | syntax, linter, `--check-only` | that code parses | that behaviour is correct |
| **E2** | run, JSON, exit code | that the operation ran and was measured | that the result is good |
| **E3** | in-game frame from a known camera, control render | that the result is visible to the player | that it holds under load |

Working order:

1. **Measure before.** Obtain numbers for the current state. Without them "better" cannot
   be tested.
2. **Copy.** For a file — `<name>.bak-YYYY-MM-DD` next to it; for a scene — a new `.blend`
   or `--factory-startup` with a rebuild.
3. **Change.** One cause, one change. Several changes at once make rollback and causal
   conclusions impossible.
4. **Measure after.** With the same command as before. A different command is a different
   measurement.
5. **Compare with the threshold.** The threshold comes from the skill, not from the
   moment.
6. **Report.** What was done, why, how it was verified, how to roll back. Numbers come
   from output, not from memory.

Forbidden: closing a task with "looks fine"; treating exit code 0 as visual acceptance;
treating an editor screenshot as E3 evidence.

---

## 7. Failure taxonomy

A failure belongs to one category; the category determines what to read next.

| Code | Category | Sign | First step |
|---|---|---|---|
| **F1** | Environment | command not found, wrong version, empty path | `env_report.py`, `--version`, `--which` |
| **F2** | Units and scale | object too large or small, floats or sinks | bounds and `bottom_z` as numbers |
| **F3** | Asset data | materials, UVs, skins, clips lost | count of `skins`, slots, durations |
| **F4** | Engine code | parser error, stale call, string signal | `--check-only`, rename table |
| **F5** | Look | flat, dark, clipped, no contact | control frame under a single light |
| **F6** | Process | change without a copy, two causes in one change, no rollback | stop, restore the copy |

Separation rule: **a symptom is not a cause.** "The character floats" is symptom F2; the
cause may be the pivot, the parent, scene units, or the mesh itself. A cause is
established by measurement, not by guess.

---

## 8. Templates

### 8.1. `templates/blender`

**`build_scene.py`** builds a minimal scene: a 24 × 24 m floor, a target cube of a given
height, an eye-level camera, a shadow-casting sun. The scene is disposable; no add-ons
are needed.

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
& $blender -b --factory-startup --python .\templates\blender\build_scene.py -- `
    --out "$env:TEMP\scene.blend" --target-height 1.8 --unit-scale 1.0 --name GameSkill
```

Parameters: `--out` (required), `--target-height` (m, default 1.8), `--unit-scale`
(default 1.0), `--name` (collection name).

**`measure.py`** prints JSON from evaluated meshes — with modifiers, not from the object's
`bound_box`:

```powershell
& $blender -b "$env:TEMP\scene.blend" --factory-startup --python .\templates\blender\measure.py
```

Measured output on the default scene (2026-12-13, Blender 5.2):

```json
{"meshes": 2, "objects": ["Ground", "Target"], "triangles": 14,
 "min": [-12.0, -12.0, 0.0], "max": [12.0, 12.0, 1.8],
 "size": [24.0, 24.0, 1.8], "bottom_z": 0.0, "height_m": 1.8, "unit_scale": 1.0}
```

Keys are stable: `meshes`, `objects`, `triangles`, `min`, `max`, `size`, `bottom_z`,
`height_m`, `unit_scale`. With no meshes — `{"error": …}` and exit code 1.

### 8.2. `templates/godot`

`project.godot` sets Forward+, a 1280 × 720 window and `canvas_items` stretch.
`scenes/main.tscn` is a single `Node3D` with `scripts/main.gd`. The script builds the 3D
world (camera, sun, floor, cube) and an anchor-based HUD: a `PRESET_TOP_WIDE` bar with
16 px margins, a size label in the bottom-right corner, recomputed on `size_changed`.

Adaptation points are marked in comments: `_build_world()`, `_build_hud()`, `_layout()`.
The template deletes nothing in the user's project: these are separate files.

Headless check:

```powershell
godot --headless --path . --import                      # once, creates .godot/
godot --headless --path . --script res://scripts/check.gd
```

Measured output (2026-12-13, Godot 4.7.2):

```json
{"bar_fits":true,"bar_width":1248,"canvas":[1280,1280],"hud":true,"ok":true,
 "title":"Blender + Godot Game Skill","top_bar":true}
```

`bar_width` = 1248 = 1280 − 2 × 16 — a testable equality, not decoration. Exit code 0
when `ok: true`, otherwise 1. The `.godot/` directory is an import cache and is not
committed (see `.gitignore`).

---

## 9. Change procedure for a skill

The order is mandatory for any change in `skills/` and `templates/`.

1. **Reproduce.** Run the current check and save its output. Without it a change cannot
   be evaluated.
2. **Assign a failure category** from section 7. A change without a category is a guess.
3. **Copy the file** with a date in the name next to the original.
4. **Change one cause.** Wording, threshold or command — not all at once.
5. **Run the gate:** Python syntax (`python -m py_compile`), `ruff`, encoding check, no
   non-ASCII identifiers, a docstring on every script.
6. **Run the skill check** (E1/E2) and compare with step 1 using the same numbers.
7. **Record in the report:** path, cause, number before and after, rollback command.

Rollback is one operation: restore the file from the copy next to it. If the change
touched a scene, rollback is a rebuild from `build_scene.py`. If a skill was deleted
entirely, restore the directory from repository history.

Forbidden: editing someone else's skill "to taste" without an F1–F6 category; deleting a
`references/` file that the body links to; changing a threshold without recording why.

---

## 10. Metrics and budgets

| Metric | Budget | How it is measured |
|---|---|---|
| `SKILL.md` body | ≤ 10,000 characters | `len(body)` without the header |
| `references/` per skill | 1–7 | file count |
| Template headless check | ≤ 30 s | `Measure-Command` around the run |
| Lines in a `references/` file | ≤ 300 | `wc -l` |
| Broken relative links | 0 | every link resolved against the filesystem |
| Scripts without a docstring | 0 | `ast` on the first statement |

Current state as of 2026-12-13: 9 skills, 27 `references/` files, 36 scripts, bodies from
2,773 to 13,284 characters, `templates/godot` checked in 1–2 s, `templates/blender` in
6–9 s (Blender startup dominates).

Metrics are not a goal. They exist to make degradation visible: a growing body usually
means paraphrase instead of a reference, a growing file count means duplicated analysis.

---

## 11. Limitations

1. **Versions.** Verified on Blender 5.2 and Godot 4.7.2. Blender 4.x and Godot 3.x are
   unsupported: some operators and properties differ, some are absent.
2. **Platform.** Working verification was done on Windows (PowerShell). macOS (bash/zsh) and Linux notes are setup instructions (Blender/Godot paths, temp dirs, shell). This is setup guidance, not confirmed Mac compatibility.
3. **Content.** The repository contains no models, textures or sound and is not an art
   guide. Checks evaluate conformance to what is declared, not taste.
4. **Engines beyond Godot.** The `references/` material for Unity, Unreal and Roblox
   describes transfer but is not verified in this repository: there is no check for it.
5. **Product publishing.** Uploading the game to stores and releasing game builds are
   out of scope. This repository uses CI only to validate skills and templates; a
   successful run attaches a reproducible ZIP as a temporary workflow artifact. CI does
   not write to branches, create releases, or publish the game.
6. **Threshold accuracy.** Thresholds (for example 0.02–0.05 m for the sole) are working
   values from practice, not physical constants. They depend on scene scale and style.
7. **Not verified on a clean machine.** All numbers come from the authors' machine. A
   clean install without Python, a console Godot build or Blender needs manual setup per
   section 5.
8. **Performance.** The HUD template is verified at two resolutions (1280 × 720 and
   headless 64 × 64 default). Behaviour on mobile screens was not measured.

---

## 12. Glossary and references

- **bpy** — the Python module inside Blender; it does not import outside Blender.
- **Headless** — running without a window: `blender -b`, `godot --headless`.
- **Pivot** — the point an object rotates around; an offset pivot produces a "floating"
  character at a correct scale.
- **Retargeting** — transferring motion from one skeleton to another.
- **LOD** — level of detail; here, simplified mesh copies for distant views.
- **UV seam** — a unwrap boundary; simplification across a seam produces a visible gap.
- **View transform** — output colour transform (Filmic, AgX, Standard); changing it
  changes the material's appearance without changing its parameters.
- **SDFGI** — Godot global illumination on SDF; expensive and renderer-specific.

External sources used in preparation: the official Blender and Godot documentation for
the matching branch, the Godot 4.7.2 class reference (`--doctool` dump), the Kenney
catalogue (CC0) for the validation scene. The full list is in [NOTICE.md](NOTICE.md).
Blender and Godot trademarks belong to their owners; this repository is not affiliated
with them.

---

## 13. Repository validation and bundle

Local static audit:

```powershell
python -m pip install -r requirements-ci.txt
python tools\validate_repo.py
ruff check --output-format=concise --no-fix --select E4,E7,E9,F,A001,A002 skills templates tools
```

`validate_repo.py` parses skill YAML frontmatter, checks for `SKILL.md` and `LICENSE`,
folder/name agreement, non-empty `name` and `description`, relative Markdown links, JSON,
Python syntax via `ast`, and required GitHub workflow triggers/permissions/jobs. It checks
structure, not instruction quality.

Engine smoke:

```powershell
python tools\engine_smoke.py --blender $blender --godot $godot --work-dir "$env:TEMP\skill-smoke"
python skills\character-motion-lab\scripts\run.py --self-test --threads 2 --timeout 120
```

Smoke builds a temporary Blender scene, checks its 1.8 m height and `bottom_z=0`, imports
the Godot project, parses all `.gd` files with `--check-only`, and runs its HUD check. The
IK self-test checks deterministic geometry on test rigs. These checks prove execution
and numeric invariants (E2), not visual
acceptance of a production character, scene, or animation (E3).

`tools/build_bundle.py --out <path.zip>` packages only agent documentation, `skills/`, and
`templates/`. File order, metadata, and archive timestamps are fixed; the uncompressed ZIP
produces a reproducible hash for identical source files. Caches, temporary files, and links
outside the repository are excluded or rejected.

Workflow `.github/workflows/skills-ci.yml` runs for pushes to `main`, pull requests, and
manual dispatch. It uses `contents: read`, downloads pinned Blender 5.2.3/Godot 4.7.2, and
stores the ZIP as an artifact for 30 days. It does not commit, create releases, or publish
the game. Until the workflow runs on GitHub, local checks do not prove a successful remote
run.
