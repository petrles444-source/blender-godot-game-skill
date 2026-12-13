"""Measure evaluated skinned meshes of one armature in world coordinates. Read only."""
import argparse
import json
import sys

import bpy


def measure(scene, meshes, frame):
    scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    low = [float("inf")] * 3
    high = [float("-inf")] * 3
    count = 0
    for obj in meshes:
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        try:
            world = evaluated.matrix_world
            for vertex in mesh.vertices:
                point = world @ vertex.co
                for axis, value in enumerate(point):
                    low[axis] = min(low[axis], value)
                    high[axis] = max(high[axis], value)
                count += 1
        finally:
            evaluated.to_mesh_clear()
    if not count:
        raise ValueError("No vertices")
    return {"frame": frame, "vertices": count, "minimum": low, "maximum": high, "height": high[2]-low[2]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", required=True)
    parser.add_argument("--meshes", nargs="+")
    parser.add_argument("--frames", type=int, nargs="+")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    objects = bpy.context.view_layer.objects
    rig = objects.get(args.rig)
    if rig is None or rig.type != "ARMATURE":
        raise ValueError(f"Unknown armature {args.rig}")
    bound = {o.name: o for o in objects if o.type == "MESH" and o.find_armature() == rig}
    names = list(dict.fromkeys(args.meshes or bound))
    if not names or set(names) - bound.keys():
        raise ValueError(f"Select bound body meshes from {list(bound)}")
    scene = bpy.context.scene
    original = scene.frame_current
    subframe = scene.frame_subframe
    try:
        samples = [measure(scene, [bound[n] for n in names], f) for f in args.frames or [original]]
    finally:
        scene.frame_set(original, subframe=subframe)
    result = {"ok": True, "rig": args.rig, "meshes": names, "unit_system": scene.unit_settings.system,
              "scale_length": scene.unit_settings.scale_length, "samples": samples}
    print("@@JSON@@" + json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
