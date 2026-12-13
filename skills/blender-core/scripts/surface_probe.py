"""Blender background only. Compare static GLB surfaces in world space, without alignment."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def read_model(path, limit, tree):
    if not bpy.app.background or path.suffix.lower() != ".glb":
        raise ValueError("Use a fresh background process and static GLB")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False):
        raise ValueError("Import failed")
    objects = list(bpy.context.scene.objects)
    if any(o.type == "ARMATURE" or o.animation_data or o.instance_type != "NONE" for o in objects):
        raise ValueError("Rig, animation or instance. Use evaluated motion tests")
    meshes = [o for o in objects if o.type == "MESH"]
    if not meshes or sum(len(o.data.loop_triangles) for o in meshes) > limit:
        raise ValueError("Empty asset or triangle budget exceeded")
    result = {}
    for obj in meshes:
        mesh = obj.data
        if mesh.shape_keys or obj.modifiers or not mesh.loop_triangles:
            raise ValueError("Expected static mesh with faces")
        raw = np.empty(len(mesh.vertices)*3, np.float32)
        mesh.vertices.foreach_get("co", raw)
        mat = np.array(obj.matrix_world)
        vertices = raw.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]
        faces = np.empty(len(mesh.loop_triangles)*3, np.int32)
        mesh.loop_triangles.foreach_get("vertices", faces)
        faces = faces.reshape(-1, 3)
        used = vertices[np.unique(faces)]
        lo, hi = used.min(axis=0), used.max(axis=0)
        origin = mat[:3, 3]
        info = {"triangles": len(faces), "low": lo.tolist(), "high": hi.tolist(), "origin": origin.tolist(),
                    "center": ((hi+lo)/2).tolist(), "lowest_world": used[used[:, 2].argmin()].tolist(),
                    "base_to_origin_z": float(origin[2]-lo[2]), "matrix": mat.tolist()}
        bvh = BVHTree.FromPolygons(vertices, faces, all_triangles=True) if tree else None
        result[obj.name] = (vertices, faces, bvh, info)
    return result


def distance(source, target, count, rng):
    v, f, _, _ = source
    p, q, r = v[f.T]
    area = np.linalg.norm(np.cross(q-p, r-p), axis=1)
    if area.sum() <= 0:
        raise ValueError("Zero surface area")
    selection = rng.choice(len(f), size=count, p=area/area.sum())
    points = (v[f[selection]]*rng.dirichlet([1, 1, 1], size=count)[:, :, None]).sum(axis=1)
    dist = np.array([target[2].find_nearest(Vector(pt))[3] for pt in points])
    return dist, points[dist.argmax()].tolist()


def summarize(dist, scale):
    return {"p95": float(np.percentile(dist, 95)), "p99": float(np.percentile(dist, 99)),
                "sampled_max": float(dist.max()), "p99_relative": float(np.percentile(dist, 99)/scale)}


def mesh_span(info):
    """Largest local dimension used to normalize one mesh's directional error."""
    return float(max(np.array(info["high"]) - np.array(info["low"])))


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("--trial", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=4000)
    parser.add_argument("--max-triangles", type=int, default=300000)
    parser.add_argument("--max-relative-p99", type=float)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.out.exists() or not 100 <= args.samples <= 50000:
        parser.error("Choose a new report and 100..50000 samples per mesh")
    if args.max_relative_p99 is not None and (not args.trial or not 0 <= args.max_relative_p99 <= 1):
        parser.error("Relative threshold needs a trial and 0..1")
    a = read_model(args.control, args.max_triangles, bool(args.trial))
    low = np.min([part[3]["low"] for part in a.values()], axis=0)
    high = np.max([part[3]["high"] for part in a.values()], axis=0)
    scale = float(max(high-low))
    if not scale:
        raise ValueError("Zero span")
    report = {"blender": bpy.app.version_string, "units": "Blender world Z up", "low": low.tolist(),
                  "high": high.tolist(), "span": scale, "control_sha256": sha(args.control),
                  "meshes": {k: v[3] for k, v in a.items()}, "flags": []}
    if args.trial:
        if len(a)*args.samples > 500000:
            raise ValueError("Reduce samples per mesh")
        b = read_model(args.trial, args.max_triangles, True)
        if a.keys() != b.keys():
            raise ValueError("Mesh names differ: "+str(a.keys() ^ b.keys()))
        report.update(trial_sha256=sha(args.trial), samples_per_direction=args.samples, seed=42)
        rng = np.random.default_rng(42)
        values = []
        for name in sorted(a):
            fwd, x = distance(a[name], b[name], args.samples, rng)
            rev, y = distance(b[name], a[name], args.samples, rng)
            dist = np.concatenate((fwd, rev))
            values.append(dist)
            metrics = summarize(dist, scale)
            control_span = mesh_span(a[name][3]) or scale
            trial_span = mesh_span(b[name][3]) or scale
            control_to_trial = summarize(fwd, control_span)
            trial_to_control = summarize(rev, trial_span)
            control_to_trial["p99_relative_global"] = summarize(fwd, scale)["p99_relative"]
            trial_to_control["p99_relative_global"] = summarize(rev, scale)["p99_relative"]
            directional = {"control_to_trial": control_to_trial, "trial_to_control": trial_to_control}
            report["meshes"][name].update(trial=b[name][3], deviation=metrics,
                                          directional_deviation=directional,
                                          peak_control=x, peak_trial=y)
            if not np.allclose(a[name][3]["matrix"], b[name][3]["matrix"], atol=1e-6, rtol=0):
                report["flags"].append("matrix:"+name)
            if args.max_relative_p99 is not None:
                for direction, values_by_direction in directional.items():
                    if values_by_direction["p99_relative_global"] > args.max_relative_p99:
                        report["flags"].append(f"deviation:{name}:{direction}")
        report["equal_mesh_weight"] = summarize(np.concatenate(values), scale)
    with args.out.open("x", encoding="utf8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2, allow_nan=False)
    print("@@JSON@@"+json.dumps({"ok": not report["flags"], "meshes": len(a), "flags": report["flags"],
                                  "summary": report.get("equal_mesh_weight"), "report": str(args.out)}))


if __name__ == "__main__":
    main()
