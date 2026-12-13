"""Export objects/collections with engine presets, then verify the file.

Presets: roblox (FBX), roblox_gltf, unity (FBX), unity_skeletal, unreal (FBX), unreal_skeletal,
godot (GLB), web (GLB + meshopt + WebP), gltf (plain GLB), usd (USDZ/USD).
Selection: --objects (children included) or --collection; default = selected/visible meshes+armatures.
--batch exports each top-level object to its own file at the world origin.
Usage:
  blender -b f.blend -P export_asset.py -- --preset unreal --objects SM_Crate --out //export/SM_Crate.fbx
      [--collection Export] [--batch] [--no-anim] [--draco] [--set key=value ...]
  MCP: import export_asset; print(export_asset.run(preset="godot", objects=["Hero"], out="//export/Hero.glb"))
GLB results include a parsed summary (meshes, materials, images, animations, skins, extensions).
"""
import json
import os
import struct
import sys
import tempfile

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

FBX_BASE = dict(use_selection=True, object_types={"MESH", "ARMATURE", "EMPTY"}, use_mesh_modifiers=True,
                mesh_smooth_type="FACE", add_leaf_bones=False, use_armature_deform_only=True,
                armature_nodetype="NULL", use_triangles=True, use_tspace=True, use_custom_props=False,
                bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0, path_mode="AUTO")
GLTF_BASE = dict(use_selection=True, export_format="GLB", export_yup=True, export_apply=True,
                 export_texcoords=True, export_normals=True, export_tangents=False,
                 export_materials="EXPORT", export_image_format="AUTO", export_animations=True,
                 export_animation_mode="ACTIONS", export_skins=True, export_morph=True,
                 export_influence_nb=4, export_def_bones=True, export_leaf_bone=False,
                 export_extras=False, export_cameras=False, export_lights=False)

PRESETS = {
    # Roblox: FBX Unit Scale imports at the same scale (Creator Hub); embed textures; no leaf bones
    "roblox": ("fbx", dict(apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True,
                           use_tspace=False)),
    "roblox_gltf": ("gltf", dict(export_influence_nb=4)),
    # Unity: FBX All + Apply Transform -> scale 1, no -90 X rotation on import
    "unity": ("fbx", dict(apply_scale_options="FBX_SCALE_ALL", bake_space_transform=True,
                          axis_forward="-Z", axis_up="Y")),
    "unity_skeletal": ("fbx", dict(apply_scale_options="FBX_SCALE_ALL", bake_space_transform=False,
                                   axis_forward="-Z", axis_up="Y")),
    # Unreal: unit scale in the FBX header (no 100x root scale); smoothing groups; deform bones only
    "unreal": ("fbx", dict(apply_scale_options="FBX_SCALE_UNITS", axis_forward="-Z", axis_up="Y")),
    "unreal_skeletal": ("fbx", dict(apply_scale_options="FBX_SCALE_UNITS", axis_forward="-Z", axis_up="Y",
                                    primary_bone_axis="Y", secondary_bone_axis="X")),
    "godot": ("gltf", dict(export_extras=True)),
    "web": ("gltf", dict(export_image_format="WEBP", export_image_quality=85,
                         export_meshopt_compression_enable=True)),
    "gltf": ("gltf", {}),
    "usd": ("usd", dict(selected_objects_only=True, export_materials=True, generate_preview_surface=True,
                        export_armatures=True, only_deform_bones=True, export_shapekeys=True,
                        export_textures_mode="NEW", relative_paths=True, convert_orientation=False)),
}
EXT = {"fbx": ".fbx", "gltf": ".glb", "usd": ".usdz"}


def glb_summary(path):
    """Parse the JSON chunk of a .glb (no import needed)."""
    with open(path, "rb") as f:
        magic, _, _ = struct.unpack("<4sII", f.read(12))
        if magic != b"glTF":
            return {"error": "not a GLB"}
        clen, ctype = struct.unpack("<II", f.read(8))
        doc = json.loads(f.read(clen))
    tris = 0
    for m in doc.get("meshes", []):
        for p in m.get("primitives", []):
            acc = doc["accessors"][p["indices"]] if "indices" in p else None
            tris += (acc["count"] // 3) if acc else 0
    return {k: len(doc.get(k, [])) for k in ("nodes", "meshes", "materials", "images", "animations", "skins")} | {
        "tris": tris, "extensions": doc.get("extensionsUsed", []),
        "animation_names": [a.get("name") for a in doc.get("animations", [])][:20]}


def _gather(objects, collection):
    if collection:
        col = bpy.data.collections[collection]
        return [o for o in col.all_objects if o.type in {"MESH", "ARMATURE", "EMPTY", "CURVE"}]
    obs = bx.objects(objects, types=("MESH", "ARMATURE", "EMPTY"))
    out = []
    for o in obs:
        out.append(o)
        out += [c for c in o.children_recursive if c.type in {"MESH", "ARMATURE", "EMPTY"}]
        if o.parent and o.parent.type == "ARMATURE":
            out.append(o.parent)
    return list(dict.fromkeys(out))


def _export(fmt, path, kw):
    if fmt == "fbx":
        return bpy.ops.export_scene.fbx(filepath=path, **kw)
    if fmt == "gltf":
        return bpy.ops.export_scene.gltf(filepath=path, **kw)
    return bpy.ops.wm.usd_export(filepath=path, **kw)


def _coerce(v):
    for t in (int, float):
        try:
            return t(v)
        except ValueError:
            pass
    return {"true": True, "false": False}.get(v.lower(), v)


def _animated(o):
    """True if exporting o could carry animation (keys, NLA, drivers, constraints, shape-key anim, rigs)."""
    ad = o.animation_data
    sk = getattr(o.data, "shape_keys", None)
    return (o.type == "ARMATURE" or bool(o.constraints) or bool(ad and (ad.action or ad.nla_tracks or ad.drivers))
            or bool(sk and sk.animation_data))


def _batch_name(name, ext):
    """Return a safe single-file name for a batch root, rejecting path-like names."""
    invalid = set('<>:"/\\|?*')
    if not name or name in {".", ".."} or any(ch in invalid or ord(ch) < 32 for ch in name):
        raise ValueError(f"unsafe batch root name: {name!r}")
    if name.endswith((".", " ")):
        raise ValueError(f"batch root name cannot end in a dot or space: {name!r}")
    if name.split(".", 1)[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                                         *(f"LPT{i}" for i in range(1, 10))}:
        raise ValueError(f"reserved Windows batch root name: {name!r}")
    return name + ext


def _publish(staged, destination, overwrite):
    """Publish one completed file without an implicit overwrite."""
    if overwrite:
        os.replace(staged, destination)
        return
    # Hard-link creation is atomic and fails if another process created destination meanwhile.
    # Staging is deliberately created beside the destination so both paths share a volume.
    os.link(staged, destination)


def _publish_batch(files, overwrite):
    """Publish a staged batch; roll back this run's publications if one fails."""
    published = []
    backups = []
    try:
        for staged, destination in files:
            backup = None
            if overwrite and os.path.exists(destination):
                fd, backup = tempfile.mkstemp(prefix=".export-backup-", dir=os.path.dirname(destination))
                os.close(fd)
                os.unlink(backup)
                os.replace(destination, backup)
                backups.append((backup, destination))
            _publish(staged, destination, overwrite)
            published.append(destination)
    except Exception:
        for destination in reversed(published):
            if os.path.exists(destination):
                os.unlink(destination)
        for backup, destination in reversed(backups):
            if os.path.exists(backup):
                os.replace(backup, destination)
        raise
    for backup, _ in backups:
        if os.path.exists(backup):
            os.unlink(backup)


def run(preset="gltf", objects=None, collection=None, out="", batch=False, no_anim=False,
        draco=False, set=None, overwrite=False, **_):  # noqa: A002
    bx.object_mode()
    fmt, extra = PRESETS[preset]
    kw = dict(FBX_BASE if fmt == "fbx" else GLTF_BASE if fmt == "gltf" else {})
    kw.update(extra)
    if no_anim:
        kw.update({"bake_anim": False} if fmt == "fbx" else {"export_animations": False} if fmt == "gltf"
                  else {"export_animation": False})
    if draco and fmt == "gltf":
        kw.update(export_draco_mesh_compression_enable=True, export_meshopt_compression_enable=False)
    for item in set or []:
        k, v = item.split("=", 1)
        kw[k] = _coerce(v)
    obs = _gather(objects, collection)
    if not obs:
        raise ValueError("nothing to export")
    warn = [f"{o.name}: unapplied scale {tuple(round(s, 3) for s in o.scale)}" for o in obs
            if o.type == "MESH" and any(abs(s - 1) > 1e-4 for s in o.scale)]
    warn += [f"{o.name}: n-gons present; tangents need tris/quads" for o in obs
             if o.type == "MESH" and fmt == "fbx" and kw.get("use_tspace") and not kw.get("use_triangles")
             and any(len(p.vertices) > 4 for p in o.data.polygons)]
    # glTF single-armature mode adds EVERY armature action in the file, even ones driving other rigs
    # (e.g. the Rigify control rig's clip baked onto GAME_*): it lands as a bogus extra clip.
    if fmt == "gltf" and kw.get("export_animations") and "export_anim_single_armature" not in kw:
        names = {o.name for o in obs}
        foreign = []
        for a in bpy.data.actions:
            users = [u.name for s in a.slots if s.target_id_type == "OBJECT" for u in s.users()]
            if users and not names.intersection(users):
                foreign.append(a.name)
        if foreign:
            kw["export_anim_single_armature"] = False
            warn.append(f"skipped actions that animate non-exported objects: {foreign[:10]}; only the "
                        "exported objects' active action + NLA strips are exported (bake_action adds strips)")
    out = bpy.path.abspath(out) if out else os.path.join(
        os.path.dirname(bpy.data.filepath) or os.getcwd(), "export", f"{obs[0].name}{EXT[fmt]}")
    if fmt == "usd" and not out.endswith((".usd", ".usda", ".usdc", ".usdz")):
        out += ".usdz"
    output_dir = os.path.dirname(out) or os.getcwd()
    jobs = []
    if batch:
        roots = [o for o in obs if o.parent is None or o.parent not in obs]
        if not roots:
            raise ValueError("batch export found no independent roots")
        names = [_batch_name(root.name, EXT[fmt]) for root in roots]
        if len({name.casefold() for name in names}) != len(names):
            raise ValueError("batch roots produce duplicate output names (case-insensitive)")
        for r in roots:
            members = [r] + [c for c in r.children_recursive if c in obs]
            jobs.append((os.path.join(output_dir, _batch_name(r.name, EXT[fmt])), members, r))
    else:
        jobs.append((out, obs, None))
    destinations = [path for path, _, _ in jobs]
    if len({os.path.normcase(os.path.abspath(path)).casefold() for path in destinations}) != len(destinations):
        raise ValueError("export jobs resolve to duplicate output paths")
    os.makedirs(output_dir, exist_ok=True)
    conflicts = [path for path in destinations if os.path.exists(path)]
    if conflicts and not overwrite:
        raise FileExistsError("export refused to replace existing output(s): " + ", ".join(conflicts))

    files = []
    with tempfile.TemporaryDirectory(prefix=".export-stage-", dir=output_dir) as stage_dir:
        staged_jobs = []
        for index, (path, members, root) in enumerate(jobs):
            staged_path = os.path.join(stage_dir, f"{index:04d}{EXT[fmt]}")
            bx.select_only(members, active=members[0])
            loc = None
            if root is not None:
                loc = root.location.copy()
                root.location = Vector()
            jkw = kw
            if fmt == "fbx" and kw.get("bake_anim") and not any(_animated(m) for m in members):
                jkw = dict(kw, bake_anim=False)  # static props: no baked transform "take" in the FBX
            try:
                res = _export(fmt, staged_path, jkw)
            finally:
                if loc is not None:
                    root.location = loc
            ok = res == {"FINISHED"} and os.path.isfile(staged_path)
            rec = {"file": path, "ok": False, "export_ok": ok, "published": False,
                   "kb": round(os.path.getsize(staged_path) / 1024, 1) if ok else 0,
                   "objects": [m.name for m in members]}
            if staged_path.endswith(".glb") and ok:
                rec["summary"] = glb_summary(staged_path)
            files.append(rec)
            if ok:
                staged_jobs.append((staged_path, path))
        if all(record["export_ok"] for record in files):
            _publish_batch(staged_jobs, overwrite)
            for record in files:
                record["ok"] = True
                record["published"] = True
    return {"ok": bool(files) and all(f["published"] for f in files), "preset": preset, "format": fmt, "files": files,
            "warnings": warn}


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__), save=False)
    p.add_argument("--preset", default="gltf", choices=list(PRESETS))
    p.add_argument("--collection", default=None)
    p.add_argument("--out", default="")
    p.add_argument("--batch", action="store_true")
    p.add_argument("--no-anim", action="store_true")
    p.add_argument("--draco", action="store_true")
    p.add_argument("--overwrite", action="store_true", help="explicitly replace existing output files")
    p.add_argument("--set", nargs="*", default=None, help="extra exporter kwargs key=value")
    bx.cli(run, p)
