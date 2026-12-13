"""Blender background job. Sample a Mixamo-compatible motion, bake onto a textured GLB."""
import argparse
import json
import math
import re
import sys
from itertools import pairwise
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from limb_geometry import blend_weight, solve, unit
from measure_motion import foot_indices, record, summarize

CHAINS = {side+kind: [side+k for k in names] for side in ("Left", "Right")
          for kind, names in (("Arm", ("Arm", "ForeArm", "Hand")), ("Leg", ("UpLeg", "Leg", "Foot")))}
AXES = {p: q for group in CHAINS.values() for p, q in pairwise(group)}
REQUIRED = {"Hips", "Head", *(n for seq in CHAINS.values() for n in seq)}


def read_asset(path):
    existing = set(bpy.data.objects)
    if path.suffix.lower() == ".fbx":
        with path.open("rb") as f:
            binary = f.read(18).startswith(b"Kaydara FBX Binary")
        if not binary and "fbx_import" in dir(bpy.ops.wm):
            bpy.ops.wm.fbx_import(filepath=str(path), use_anim=True)
        else:
            bpy.ops.import_scene.fbx(filepath=str(path), automatic_bone_orientation=False)
    elif path.suffix.lower() == ".glb":
        bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=True)
    else:
        raise ValueError("Expected FBX or GLB")
    objects = set(bpy.data.objects)-existing
    rigs = [o for o in objects if o.type == "ARMATURE"]
    if len(rigs) != 1:
        raise ValueError(f"{path.name}: expected one armature, found {len(rigs)}")
    rig = rigs[0]
    meshes = [o for o in objects if o.type == "MESH" and o.find_armature() == rig]
    return rig, meshes


def bones(rig, overrides):
    found = {}
    for bone in rig.pose.bones:
        name = overrides.get(bone.name, re.sub(r"^mixamorig\d*[:_]?", "", bone.name, flags=re.IGNORECASE))
        if name in found:
            raise ValueError(f"Ambiguous mapping to {name}")
        found[name] = bone
    return found


def matrices(rig, mapped, rest=False):
    return {k: rig.matrix_world @ (b.bone.matrix_local if rest else b.matrix) for k, b in mapped.items()}


def lateral(rest):
    d = rest["LeftArm"].translation-rest["RightArm"].translation
    return unit(Vector((d.x, d.y, 0)))


def angle(a, b):
    return math.degrees(unit(a).angle(unit(b)))


def arr(v):
    return [round(f, 7) for f in v]


def get_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--recipe", type=Path)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--soles", action="store_true")
    parser.add_argument("--blend", action="store_true")
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--max-frames", type=int, default=300)
    return parser.parse_args(sys.argv[sys.argv.index("--")+1:])


def validate(config, first, last):
    unknown = config.keys()-{"source_map", "target_map", "pins", "scale", "offset", "max_error", "export_tolerance", "angle_tolerance_deg", "gestures"}
    if unknown:
        raise ValueError(f"Unknown settings {unknown}")
    for key in ("max_error", "export_tolerance", "angle_tolerance_deg"):
        if key in config and (not math.isfinite(config[key]) or config[key] < 0):
            raise ValueError(f"Bad tolerance {key}")
    for role, keys in config.get("gestures", {}).items():
        if not keys or any(len(row) != 4 or not all(math.isfinite(x) for x in row) for row in keys):
            raise ValueError(f"{role}: expected [frame, rx, ry, rz] in degrees")
        if any(a[0] >= b[0] for a, b in pairwise(keys)):
            raise ValueError(f"{role}: frames must increase")
    for pin in config.get("pins", []):
        if pin.keys()-{"chain", "start", "end", "fade", "target", "pole", "aim", "marker"}:
            raise ValueError("Unexpected pin settings")
        if pin["chain"] not in CHAINS or not first <= pin["start"] <= pin["end"] <= last or pin["fade"] < 0:
            raise ValueError(f"Invalid pin {pin}")
        if ("aim" in pin) != ("marker" in pin):
            raise ValueError("Specify aim and marker together")
        for key in ({"target", "pole", "aim"} & pin.keys()):
            if len(pin[key]) != 3 or not all(math.isfinite(x) for x in pin[key]):
                raise ValueError("Expected finite xyz coordinates")


def check_rig(rig):
    axes = rig.matrix_world.to_3x3()
    scale = rig.matrix_world.to_scale()
    if min(scale) <= 0 or max(scale)/min(scale) > 1.0001 or axes.determinant() <= 0:
        raise ValueError("Need a right-handed uniformly scaled rig")
    if any(b.constraints for b in rig.pose.bones):
        raise ValueError("Constrained target needs a separate deform rig")


def gesture(keys, frame):
    # Rotation vector in Blender world axes. Smooth shortest arc per segment.
    def rotation(row):
        axis = Vector(row[1:])
        return Quaternion(axis.normalized(), math.radians(axis.length)) if axis.length else Quaternion()
    if frame <= keys[0][0]:
        return rotation(keys[0])
    for a, b in pairwise(keys):
        if frame <= b[0]:
            t = (frame-a[0])/(b[0]-a[0])
            return rotation(a).slerp(rotation(b), t*t*(3-2*t))
    return rotation(keys[-1])


def solve_frame(src, src_rest, dst_rest, align, factor, offset, order, parents, frame, config):
    pos, rot, delta = {}, {}, {}
    for name in order:
        parent = parents[name]
        ref = dst_rest[name]
        if parent is None:
            pos[name] = ref.translation+offset+factor*(align @ (src[name].translation-src_rest[name].translation))
            parent_delta = Quaternion()
        else:
            parent_delta = delta[parent]
            pos[name] = pos[parent]+parent_delta @ (ref.translation-dst_rest[parent].translation)
        if name in src and "Hand" not in name:
            change = align @ src[name].to_quaternion() @ src_rest[name].to_quaternion().inverted() @ align.inverted()
            if name in AXES:
                end = AXES[name]
                guess = change @ (dst_rest[end].translation-ref.translation)
                goal = align @ (src[end].translation-src[name].translation)
                change = unit(guess).rotation_difference(unit(goal)) @ change
        elif name in src and parent in src:
            # Wrist/fingers follow their new parent with the source relative motion.
            rel = src[parent].to_quaternion().inverted() @ src[name].to_quaternion()
            ref_rel = src_rest[parent].to_quaternion().inverted() @ src_rest[name].to_quaternion()
            basis = dst_rest[parent].to_quaternion()
            conversion = basis.inverted() @ align @ src_rest[parent].to_quaternion()
            motion = conversion @ rel @ ref_rel.inverted() @ conversion.inverted()
            change = parent_delta @ basis @ motion @ basis.inverted()
        else:
            change = parent_delta
        delta[name] = change.normalized()
        rot[name] = delta[name] @ ref.to_quaternion()

    # Carry every additive parent correction to its descendants.
    corrections = {}
    gestures = config.get("gestures", {})
    for name in order:
        parent = parents[name]
        extra = corrections.get(parent, Quaternion())
        if name in gestures:
            extra = gesture(gestures[name], frame) @ extra
        corrections[name] = extra
        if parent:
            pos[name] = pos[parent] + corrections[parent] @ (
                delta[parent] @ (dst_rest[name].translation-dst_rest[parent].translation))
        rot[name] = extra @ rot[name]
    errors = {}
    for pin in config.get("pins", []):
        weight = blend_weight(frame, pin["start"], pin["end"], pin["fade"])
        if not weight:
            continue
        chain = pin["chain"]
        if chain in errors:
            raise ValueError("Overlapping pins on one limb")
        root, mid, end = CHAINS[chain]
        a, b, c = pos[root], pos[mid], pos[end]
        goal = Vector(pin["target"])
        elbow, reached = solve(a, b, c, goal, Vector(pin["pole"]))
        q1 = (b-a).rotation_difference(elbow-a)
        q2 = (c-b).rotation_difference(reached-elbow)
        rot[root] = rot[root].slerp(q1 @ rot[root], weight)
        rot[mid] = rot[mid].slerp(q2 @ rot[mid], weight)
        if "aim" in pin:
            marker = pin["marker"]
            if parents.get(marker) != end:
                raise ValueError(f"{marker} must be a direct child of {end}")
            axis = pos[marker]-c
            swing = unit(axis).rotation_difference(unit(Vector(pin["aim"])))
            turn = Quaternion().slerp(swing, weight)
            affected = {end}
            for role in order:
                if parents[role] in affected:
                    affected.add(role)
            for role in affected:
                rot[role] = turn @ rot[role]
        errors[chain] = {"weight": weight, "reach_error": (reached-goal).length}
    return rot, pos["Hips"], errors


def apply_keys(rig, dst, order, parents, rot, hips, previous, frame):
    rig_q = rig.matrix_world.to_quaternion()
    for name in order:
        bone = dst[name]
        parent = parents[name]
        rest = bone.bone.matrix_local
        if parent is None:
            local = rest.to_quaternion().inverted() @ rig_q.inverted() @ rot[name]
            bone.location = rest.inverted() @ (rig.matrix_world.inverted() @ hips)
            bone.keyframe_insert("location", frame=frame)
        else:
            rel = dst[parent].bone.matrix_local.to_quaternion().inverted() @ rest.to_quaternion()
            local = rel.inverted() @ rot[parent].inverted() @ rot[name]
        local.normalize()
        if name in previous and previous[name].dot(local) < 0:
            local.negate()
        previous[name] = local
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion = local
        bone.keyframe_insert("rotation_quaternion", frame=frame)

def bake(args, target, meshes, dst, source, src, cfg):
    scene = bpy.context.scene
    action = source and source.animation_data and source.animation_data.action
    if (source and not action) or not meshes:
        raise ValueError("Need one active source action and a skinned target")
    if target.animation_data and (target.animation_data.action or target.animation_data.nla_tracks):
        raise ValueError("Use a neutral target without active action or NLA")
    if not source and (args.end is None or not cfg.get("gestures") and not cfg.get("pins")):
        raise ValueError("Authoring requires --end and gestures or pins in the recipe")
    if not source:
        scene.render.fps = 30
        scene.render.fps_base = 1.0
    limits = tuple(action.frame_range) if action else (1, args.end)
    first = args.start if args.start is not None else round(limits[0])
    last = args.end if args.end is not None else round(limits[1])
    if not (limits[0]-0.01 <= first < last <= limits[1]+0.01):
        raise ValueError(f"Outside clip {limits}")
    if cfg.get("gestures", {}).keys()-dst.keys():
        raise ValueError("Unmapped gesture role")
    if last-first+1 > args.max_frames:
        raise ValueError("Use --start/--end for a short segment first, or set --max-frames")
    validate(cfg, first, last)
    scene.frame_set(first)
    check_rig(target)
    for mapping in (dst, src):
        if REQUIRED-mapping.keys():
            raise ValueError(f"Missing roles: {REQUIRED-mapping.keys()}")
        for p, q in AXES.items():
            if mapping[q].parent != mapping[p]:
                raise ValueError(f"{p} -> {q}: indirect chain needs custom mapping")
    order = sorted(dst, key=lambda n: len(dst[n].parent_recursive))
    reverse = {b.name: name for name, b in dst.items()}
    parents = {k: reverse[b.parent.name] if b.parent else None for k, b in dst.items()}
    if [n for n in order if not parents[n]] != ["Hips"]:
        raise ValueError("Target needs one Hips root")
    dr = matrices(target, dst, True)
    sr = matrices(source, src, True) if source else dr
    axis = Vector((0, 0, 1))
    align = Quaternion(axis, math.atan2(axis.dot(lateral(sr).cross(lateral(dr))), lateral(sr).dot(lateral(dr))))
    def leg_length(rest):
        return sum((rest[AXES[n]].translation-rest[n].translation).length for n in ("LeftUpLeg", "LeftLeg"))
    factor = cfg.get("scale", leg_length(dr)/leg_length(sr))
    offset = Vector(cfg.get("offset", [0, 0, 0]))
    if not math.isfinite(factor) or factor <= 0 or len(offset) != 3 or not all(math.isfinite(x) for x in offset):
        raise ValueError("Invalid scale or offset")
    fps = scene.render.fps/scene.render.fps_base
    samples, prev = [], {}
    selection = foot_indices(meshes, dst) if args.soles else None
    scene.frame_start = 0
    scene.frame_end = last-first
    for frame in range(first, last+1):
        scene.frame_set(frame)
        motion = matrices(source, src) if source else sr
        rot, hips, errors = solve_frame(motion, sr, dr, align, factor, offset, order, parents, frame, cfg)
        apply_keys(target, dst, order, parents, rot, hips, prev, frame-first)
        bpy.context.view_layer.update()
        actual = matrices(target, dst)
        for pin in cfg.get("pins", []):
            key = pin["chain"]
            if key in errors and pin["start"] <= frame <= pin["end"]:
                residual = (actual[CHAINS[key][2]].translation-Vector(pin["target"])).length
                errors[key]["measured_error"] = residual
                if residual > cfg.get("max_error", math.inf):
                    raise ValueError(f"{key} frame {frame} residual {residual}")
        observed = REQUIRED | set(cfg.get("gestures", {})) | {pin["marker"] for pin in cfg.get("pins", []) if "marker" in pin}
        coords = {k: arr(actual[k].translation) for k in sorted(observed)}
        bends = {
            key: round(
                angle(
                    actual[joint].translation - actual[start].translation,
                    actual[end].translation - actual[joint].translation,
                ),
                4,
            )
            for key, (start, joint, end) in CHAINS.items()
        }
        quats = {k: arr(actual[k].to_quaternion()) for k in sorted(observed)}
        samples.append({"wxyz": quats, "frame": frame, "seconds": (frame-first)/fps, "xyz": coords,
                        "bend_deg": bends, "pins": errors})
        record(samples[-1], actual, selection)
    target.animation_data.action.name = "MotionLab"
    scene.frame_set(0)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in [target, *meshes]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = target
    if args.blend:
        for obj in bpy.context.scene.objects:
            if obj not in meshes and obj != target:
                obj.hide_set(True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.out/"review.blend"), copy=True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(args.out/"motion.glb"), use_selection=True, export_format="GLB",
        export_apply=False, export_animation_mode="ACTIVE_ACTIONS", export_skins=True,
        export_force_sampling=True, export_frame_range=True, export_frame_step=1)
    if "FINISHED" not in result:
        raise RuntimeError("Export failed")
    return {"summary": summarize(samples), "fps": fps, "samples": samples, "scale": factor, "offset": arr(offset),
            "axis_rotation_deg": math.degrees(align.angle), "recipe": cfg}


def main():
    args = get_args()
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("Use a fresh background Blender process without an open file")
    cfg = json.loads(args.recipe.read_text(encoding="utf-8-sig")) if args.recipe else {}
    args.out.mkdir(parents=True, exist_ok=False)
    target, meshes = read_asset(args.target)
    dst = bones(target, cfg.get("target_map", {}))
    for obj in bpy.context.scene.objects:
        if obj != target and obj not in meshes:
            obj.hide_render = True
            obj.hide_set(True)
    report = {"blender": bpy.app.version_string, "target": args.target.name,
              "roles": {k: b.name for k, b in dst.items()}, "meshes": [m.name for m in meshes]}
    def rig_profile(rig, mapped):
        rest = matrices(rig, mapped, True)
        return {key: {"parent": bone.parent.name if bone.parent else None,
                      "rest_xyz": arr(rest[key].translation),
                      "rest_wxyz": arr(rest[key].to_quaternion())}
                for key, bone in mapped.items()}
    report.update(target_rig=rig_profile(target, dst), missing=sorted(REQUIRED-dst.keys()))
    if args.source:
        before = set(bpy.data.objects)
        source, source_meshes = read_asset(args.source)
        for obj in set(bpy.data.objects)-before:
            obj.hide_render = True
        src = bones(source, cfg.get("source_map", {}))
        clip = source.animation_data and source.animation_data.action
        report.update(source=args.source.name, source_roles=list(src), unmapped=sorted(dst.keys()-src.keys()),
                      source_bones={k: b.name for k, b in src.items()}, source_rig=rig_profile(source, src),
                      source_meshes=[m.name for m in source_meshes], source_action=clip.name if clip else None,
                      missing=sorted(REQUIRED-(src.keys() & dst.keys())),
                      source_range=list(clip.frame_range) if clip else None)
        if not args.inspect:
            report.update(bake(args, target, meshes, dst, source, src, cfg))
    elif not args.inspect:
        report.update(bake(args, target, meshes, dst, None, dst, cfg))
    output = args.out/"motion.json"
    output.write_text(json.dumps(report, allow_nan=False, ensure_ascii=False, indent=1), encoding="utf-8")
    print("MOTION_REPORT", output, len(report.get("samples", [])))


if __name__ == "__main__":
    main()
