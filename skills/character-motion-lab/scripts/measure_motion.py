"""Report measurements in Blender world units. Optional, rig-specific contact thresholds."""
import math
from itertools import pairwise

import bpy
import numpy as np


def foot_indices(meshes, bones):
    selected = {}
    for side in ("Left", "Right"):
        roles = {bones[k].name for k in (side+"Foot", side+"ToeBase", side+"Toe_End") if k in bones}
        selected[side] = []
        for obj in meshes:
            groups = {g.index for g in obj.vertex_groups if g.name in roles}
            if not groups:
                continue
            indices = [v.index for v in obj.data.vertices if sum(
                w.weight for w in v.groups if w.group in groups) >= 0.5]
            if indices:
                selected[side].append((obj, np.array(indices)))
        if not selected[side]:
            raise ValueError(f"No foot vertices matching {side}. Check mesh weights and mapping.")
    return selected


def soles(selection):
    graph = bpy.context.evaluated_depsgraph_get()
    cached = {}
    result = {}
    for side, pairs in selection.items():
        minimum = math.inf
        for obj, indices in pairs:
            if obj not in cached:
                evaluated = obj.evaluated_get(graph)
                mesh = evaluated.to_mesh()
                try:
                    if len(mesh.vertices) != len(obj.data.vertices):
                        raise ValueError("Topology changed. Cannot use original vertex IDs")
                    xyz = np.empty(len(mesh.vertices)*3, dtype=np.float32)
                    mesh.vertices.foreach_get("co", xyz)
                    row = np.asarray(evaluated.matrix_world[2], dtype=np.float32)
                    cached[obj] = xyz.reshape(-1, 3) @ row[:3] + row[3]
                finally:
                    evaluated.to_mesh_clear()
            minimum = min(minimum, float(cached[obj][indices].min()))
        result[side] = minimum
    return result


def distance(p, a, b):
    d = b-a
    t = min(1.0, max(0.0, (p-a).dot(d)/max(d.length_squared, 1e-12)))
    return (p-a-t*d).length


def record(sample, world, selection):
    if selection:
        sample["sole_z"] = soles(selection)
    sample["wrist_to_thigh_axis"] = {
        side: distance(world[side+"Hand"].translation, world[side+"UpLeg"].translation,
                       world[side+"Leg"].translation) for side in ("Left", "Right")
    }


def summarize(samples):
    summary = {}
    for name in ("sole_z", "wrist_to_thigh_axis", "bend_deg"):
        for role in samples[0].get(name, {}):
            values = [(s[name][role], s["frame"]) for s in samples]
            summary[f"{role}_{name}"] = {"min_value_frame": min(values), "max_value_frame": max(values)}
    summary["max_step_distance_frame_role"] = max(
        (math.dist(a["xyz"][k], b["xyz"][k]), b["frame"], k)
        for a, b in pairwise(samples) for k in a["xyz"])
    summary["max_pin_residual"] = max((p["measured_error"] for s in samples
        for p in s["pins"].values() if "measured_error" in p), default=None)
    return summary
