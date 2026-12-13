# Notices and provenance

This repository is released under the MIT License (see [LICENSE](LICENSE)). Files that
carry their own `LICENSE` inside a skill directory are released under the same MIT terms
for that skill.

## Skills

| Skill | Origin |
|---|---|
| `blender-core`, `blender-export-pipelines`, `blender-game-optimization`, `blender-pbr-materials` | Author metadata `blender-agent-skills`, versions 1.2.0–1.4.0 as recorded in each `SKILL.md`. Method, wording, scripts and thresholds written for this repository. |
| `blender-plaginy`, `character-motion-lab`, `godot-4-api-pitfalls`, `godot-verify` | Original work for this repository. Release under MIT by the authors. |
| `godot-lighting-environment` | See `skills/godot-lighting-environment/PROVENANCE.md`. Method follows "Why 3D Games Look Bad in Godot" (Coding Quests, 2026-10-23); no text, code or images from that video are reproduced. API facts taken from the Godot 4.7.2 class reference and the `godotengine/godot` repository at tag `4.7-stable`. |

## Third-party assets referenced, not redistributed

| Asset | License | Where it is referenced |
|---|---|---|
| Kenney *Fantasy Town Kit* | CC0 1.0 | `godot-lighting-environment` validation scene |
| "wooden Barrel" by jrybalov (Sketchfab) | CC-BY-4.0 | `godot-lighting-environment` validation scene |
| Tripo-generated GLB fixtures | produced by the authors | `blender-game-optimization` |

No third-party model, texture or audio file is included in this repository. Where a
skill mentions such an asset, it names the source and expects the user to obtain it
under its own license.

## Tools

- Blender is a trademark of the Blender Foundation. Godot is a trademark of the Godot
  Engine contributors. This repository is not affiliated with or endorsed by either.
- `glTF`, `FBX`, `Mixamo`, `Unity`, `Unreal`, `Roblox` are named only to describe
  interchange formats and target engines.

## Documentation

`README.md`, `README.en.md`, `AGENTS.ru.md`, `AGENTS.md` and the templates in
`templates/` were written for this repository. Numbers quoted in them were measured on
Blender 5.2 and Godot 4.7.2 on 2026-12-13 and are reproducible with the commands given.
