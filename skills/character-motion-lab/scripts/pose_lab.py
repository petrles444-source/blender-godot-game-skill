"""Blender isolated pose round trip for a matching rig. No project writes or automatic binding."""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).parent))
from motion_bake import read_asset


def write(path, data):
    with path.open("x", encoding="utf8") as file:
        json.dump(data, file, ensure_ascii=False, allow_nan=False, indent=1)


def matrix(value):
    return [list(row) for row in value]


def signature(rig):
    raw = [(b.name, b.parent.name if b.parent else "", b.use_deform, matrix(b.matrix_local)) for b in rig.data.bones]
    return hashlib.sha256(json.dumps(sorted(raw)).encode()).hexdigest()


def weights(rig, meshes):
    deform = {b.name for b in rig.data.bones if b.use_deform}
    bound = set()
    reports = []
    for obj in meshes:
        groups = {g.index: g.name for g in obj.vertex_groups}
        missing, abnormal, over, peak, error = 0, 0, 0, 0, 0.0
        skipped = set()
        for v in obj.data.vertices:
            total = 0.0
            active = 0
            for item in v.groups:
                if item.weight <= 0:
                    continue
                name = groups.get(item.group)
                if name not in deform:
                    skipped.add(str(name))
                    continue
                bound.add(name)
                total += item.weight
                active += 1
            if not active:
                missing += 1
            elif abs(total-1) > 0.001:
                abnormal += 1
            peak = max(peak, active)
            over += int(active > 4)
            error = max(error, abs(total-1))
        reports.append({"mesh": obj.name, "vertices": len(obj.data.vertices), "unweighted": missing,
                        "sum_error_gt_0.001": abnormal, "max_sum_error": error, "over_four": over,
                        "max_influences": peak, "non_deform_groups": sorted(skipped),
                        "shape_keys": bool(obj.data.shape_keys)})
    return {"deform_count": len(deform), "unused_deform": sorted(deform-bound), "meshes": reports}


def data_for(rig):
    bpy.context.view_layer.update()
    result = {}
    for bone in rig.pose.bones:
        props = {k: v for k, v in bone.items() if isinstance(v, (int, float, bool))}
        result[bone.name] = {"basis": matrix(bone.matrix_basis), "mode": bone.rotation_mode, "props": props,
                             "pose": matrix(bone.matrix)}
    return {"rest_hash": signature(rig), "bones": result, "world": matrix(rig.matrix_world),
            "version": bpy.app.version_string, "frame": bpy.context.scene.frame_current}


def restore(rig, snapshot):
    if snapshot["rest_hash"] != signature(rig) or set(snapshot["bones"]) != set(rig.pose.bones.keys()):
        raise ValueError("Rest, names or hierarchy differ. Use retargeting")
    for bone in rig.pose.bones:
        item = snapshot["bones"][bone.name]
        for k, value in item["props"].items():
            if k not in bone or not isinstance(value, (int, float, bool)):
                raise ValueError("Missing or invalid control property")
            if bone[k] != value:
                bone[k] = value
        bone.rotation_mode = item["mode"]
        bone.matrix_basis = Matrix(item["basis"])
    bpy.context.view_layer.update()
    errors = []
    for bone in rig.pose.bones:
        ref = Matrix(snapshot["bones"][bone.name]["pose"])
        angle = ref.to_quaternion().rotation_difference(bone.matrix.to_quaternion())
        deg = math.degrees(2*math.atan2(math.hypot(angle.x, angle.y, angle.z), abs(angle.w)))
        distance = (ref.translation-bone.matrix.translation).length
        scale = (ref.to_scale()-bone.matrix.to_scale()).length
        if not all(math.isfinite(x) for x in (distance, deg, scale)):
            raise ValueError("Non-finite pose")
        errors.append((bone.name, distance, deg, scale))
    return {key: max((row[i], row[0]) for row in errors) for i, key in
            enumerate(("position", "angle_deg", "scale_error"), 1)}


def rigify_test(kind):
    if "FINISHED" not in bpy.ops.preferences.addon_enable(module="rigify"):
        raise ValueError("Rigify unavailable")
    add = getattr(bpy.ops.object, "armature_basic_"+kind+"_metarig_add")
    if "FINISHED" not in add():
        raise ValueError("Missing basic metarig")
    meta = bpy.context.active_object
    if "FINISHED" not in bpy.ops.pose.rigify_generate():
        raise ValueError("Rigify generation failed")
    rig = meta.data.rigify_target_rig
    if not rig or rig == meta or "root" not in rig.pose.bones:
        raise ValueError("No generated rig")
    rig.pose.bones["root"].location.x += 0.04
    for name in ("head", "hand_ik.L"):
        b = rig.pose.bones.get(name)
        if b:
            b.rotation_mode = "XYZ"
            b.rotation_euler.z += 0.11
    return rig, []


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--asset", type=Path)
    group.add_argument("--rigify", choices=("human", "quadruped"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--frame", type=int, default=1)
    parser.add_argument("--apply", type=Path)
    parser.add_argument("--blend", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("Use a fresh background process")
    args.out.mkdir(parents=True, exist_ok=False)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    rig, meshes = rigify_test(args.rigify) if args.rigify else read_asset(args.asset)
    bpy.context.scene.frame_set(args.frame)
    snapshot = data_for(rig) if not args.apply else json.loads(args.apply.read_text(encoding="utf8"))
    write(args.out/"pose.json", snapshot)
    report = weights(rig, meshes)
    report.update(bones=len(rig.pose.bones), widgets=sum(b.custom_shape is not None for b in rig.pose.bones),
                  rig=rig.name, space="armature", input_frame=args.frame)
    # Remove animation on this temporary copy so an Action cannot silently undo the test.
    if rig.animation_data:
        rig.animation_data.action = None
        for track in rig.animation_data.nla_tracks:
            track.mute = True
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    report["reset_distance"] = max((b.matrix.translation - Matrix(snapshot["bones"][b.name]["pose"]).translation).length
                                   for b in rig.pose.bones if b.name in snapshot["bones"]) if signature(rig) == snapshot["rest_hash"] else None
    errors = restore(rig, snapshot)
    report["restored"] = errors
    write(args.out/"check.json", report)
    print("POSE_RESULT", len(rig.pose.bones), report["reset_distance"], errors)
    if errors["angle_deg"][0] > 0.5 or max(errors["position"][0], errors["scale_error"][0]) > 0.0001:
        raise ValueError("Pose exceeds tolerance. Inspect constraints and drivers")
    if args.blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.out/"pose.blend"), copy=True)
    print("POSE_PASS")


if __name__ == "__main__":
    main()
