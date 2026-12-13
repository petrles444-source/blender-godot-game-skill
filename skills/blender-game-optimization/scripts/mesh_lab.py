"""Offline GLB screening. Always inspect first. No command replaces a project asset."""
import argparse
import copy
import hashlib
import json
import os
import tempfile
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"

import glb_io as glb
import numpy as np
import psutil
from mesh_check import compare, ids, local_guard, locks, topology


def save(path, data):
    with path.open("x", encoding="utf8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)


def primitive_attributes(doc, views, part):
    return {k: glb.array(doc, views, v) for k, v in part["attributes"].items()}


def primitive(doc, views, key):
    i, j = map(int, key.split(":"))
    p = doc["meshes"][i]["primitives"][j]
    if p.get("mode", 4) != 4 or "indices" not in p or p.get("extensions"):
        raise ValueError("Select indexed triangles without primitive extensions")
    attr = {k: glb.array(doc, views, v) for k, v in p["attributes"].items()}
    xyz = attr["POSITION"].astype(np.float32, copy=False)
    idx = glb.array(doc, views, p["indices"])
    if idx.dtype.kind != "u" or idx.size % 3 or any(len(a) != len(xyz) for a in attr.values()):
        raise ValueError("Check primitive data")
    return p, attr, xyz, idx.astype(np.uint32).reshape(-1, 3)


def risks(doc):
    issues = []
    for key in ("skins", "animations", "cameras"):
        if doc.get(key):
            issues.append(key)
    for mesh in doc["meshes"]:
        for part in mesh["primitives"]:
            if part.get("targets") or any(k.startswith(("JOINTS", "WEIGHTS")) for k in part["attributes"]):
                issues.append("deformation")
    for node in doc.get("nodes", []):
        if "skin" in node:
            issues.append("skin")
        if "mesh" in node and node.get("name", "").lower().endswith(("-col", "-convcol", "-colonly", "-convcolonly")):
            issues.append("collision")
    return sorted(set(issues))


def weights(attr):
    parts, importance = [], []
    for k, value in attr.items():
        if k == "POSITION":
            continue
        if k.startswith("TEXCOORD"):
            factor = 1.0
        elif k in ("NORMAL", "TANGENT"):
            factor = 0.35
        elif k.startswith("COLOR"):
            factor = 0.5
        else:
            raise ValueError("Unsupported static attribute "+k)
        parts.append(value)
        importance.extend([factor]*value.shape[1])
    if not parts or len(importance) > 32:
        raise ValueError("Need normals or UV, up to 32 attribute channels")
    return np.column_stack(parts).astype(np.float32), importance


def reduce(xyz, attr, tri, lock, ratio, error):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        attrs, importance = weights(attr)
        save(folder/"request.json", {"count": max(1, int(len(tri)*ratio))*3,
                                    "error": error, "weights": importance})
        for name, value in (("xyz", xyz), ("tri", tri), ("lock", lock), ("attrs", attrs)):
            value.tofile(folder/name)
        glb.bridge(folder, "reduce")
        return (np.fromfile(folder/"reduced", dtype="<u4").reshape(-1, 3),
                json.loads((folder/"cost").read_text()))


def replace_indices(doc, views, part, indices):
    acc = part["indices"]
    info = doc["accessors"][acc]
    vi = info["bufferView"]
    if (sum(p.get("indices") == acc for m in doc["meshes"] for p in m["primitives"]) != 1
            or sum(v.get("bufferView") == vi for v in doc["accessors"]) != 1
            or any(t.get("bufferView") == vi for t in doc.get("images", []))
            or info.get("byteOffset", 0) or "byteStride" in doc["bufferViews"][vi]
            or info["type"] != "SCALAR" or info["count"] * np.dtype(glb.DTYPE[info["componentType"]]).itemsize != len(views[vi])):
        raise ValueError("Shared or interleaved index data. Isolate the chosen surface")
    out = copy.deepcopy(doc)
    buffers = list(views)
    target = out["accessors"][acc]
    target.update(count=indices.size, min=[int(indices.min())], max=[int(indices.max())])
    buffers[vi] = indices.astype(glb.DTYPE[target["componentType"]]).tobytes()
    return out, buffers


def compact(doc, views, part, indices):
    """Stable subsetting only for exclusive vertex buffers. Never touch shared or skinned data."""
    selected, back = np.unique(indices.ravel(), return_inverse=True)
    pointers = [index for mesh in doc["meshes"] for p in mesh["primitives"]
                for index in [*p["attributes"].values(), p.get("indices")]]
    if any(n.get("extensions") for n in doc.get("nodes", [])):
        raise ValueError("Check node extensions before compacting")
    for idx in part["attributes"].values():
        info = doc["accessors"][idx]
        vi = info["bufferView"]
        if (pointers.count(idx) != 1 or sum(v.get("bufferView") == vi for v in doc["accessors"]) != 1
                or any(t.get("bufferView") == vi for t in doc.get("images", [])) or info.get("byteOffset", 0)):
            raise ValueError("Shared vertex data. Use the index-only workflow")
        view = doc["bufferViews"][vi]
        step = view.get("byteStride", glb.WIDTH[info["type"]] * np.dtype(glb.DTYPE[info["componentType"]]).itemsize)
        if step*info["count"] != len(views[vi]):
            raise ValueError("Unexpected stride. Use the index-only workflow")
        raw = np.frombuffer(views[vi], dtype=np.uint8).reshape(-1, step)
        views[vi] = raw[selected].tobytes()
        info["count"] = len(selected)
        for key, op in (("min", np.min), ("max", np.max)):
            if key in info:
                raw_values = np.ndarray((len(selected), glb.WIDTH[info["type"]]), dtype=glb.DTYPE[info["componentType"]],
                                        buffer=views[vi], strides=(step, np.dtype(glb.DTYPE[info["componentType"]]).itemsize))
                info[key] = op(raw_values, axis=0).tolist()
    return back.reshape(-1, 3).astype(np.uint32), selected


def verify(path, before, views, key, expected):
    after, blob, sha = glb.read(path)
    buffers = glb.decode(after, blob)
    for tag in ("materials", "images", "nodes", "meshes", "scenes", "skins", "animations", "textures", "accessors"):
        if before.get(tag) != after.get(tag):
            raise ValueError("Changed "+tag)
    if any(glb.digest(a) != glb.digest(b) for a, b in zip(buffers, views, strict=True)):
        raise ValueError("Payload mismatch")
    if not np.array_equal(primitive(after, buffers, key)[3], expected):
        raise ValueError("Index round-trip failed")
    return sha


def textured_uv_channels(doc, part, attr):
    """Return UV sets referenced by this primitive's material texture infos."""
    material_index = part.get("material")
    if material_index is None or material_index >= len(doc.get("materials", [])):
        return {}
    material = doc["materials"][material_index]
    channels = {}

    def visit(value, key=""):
        if isinstance(value, dict):
            if "index" in value and key.endswith("Texture"):
                tex_coord = value.get("texCoord", 0)
                transform = value.get("extensions", {}).get("KHR_texture_transform", {})
                tex_coord = transform.get("texCoord", tex_coord)
                name = f"TEXCOORD_{tex_coord}"
                if name in attr:
                    channels[name] = attr[name]
            for child_key, child in value.items():
                visit(child, child_key)
        elif isinstance(value, list):
            for child in value:
                visit(child, key)

    visit(material)
    return channels


def simplify(args, record, attr, xyz, tri, uv_channels):
    record["checked_uv_channels"] = sorted(uv_channels)
    remap, duplicate = ids(xyz)
    base = topology(xyz, tri, attr.get("TEXCOORD_0"), remap)
    lock = locks(xyz, duplicate, base[1], tri)
    record.update(key=args.key, before=base[0], locked=int(lock.sum()), status="ANALYZED")
    print("BASE", base[0], "locked", int(lock.sum()))
    if args.ratio is None:
        return
    record.update(ratio=args.ratio, error_limit=args.error, area_limit=args.area_limit)
    record["attempts"] = []
    budget = 4 if len(tri) <= 150000 else 2
    for attempt in range(budget):
        idx, cost = reduce(xyz, attr, tri, lock, args.ratio, args.error)
        revised = topology(xyz, idx, attr.get("TEXCOORD_0"), remap)
        reasons = compare(base, revised, args.area_limit)
        for channel, uv in uv_channels.items():
            if channel == "TEXCOORD_0":
                continue
            channel_base = topology(xyz, tri, uv, remap)
            channel_trial = topology(xyz, idx, uv, remap)
            if channel_trial[0]["zero_uv_area"] > channel_base[0]["zero_uv_area"]:
                reasons.append(f"increased:zero_uv_area:{channel}")
        used = np.unique(tri)
        if np.setdiff1d(used[lock[used] > 0], np.unique(idx)).size:
            reasons.append("lost_protected_vertex")
        record["attempts"].append({"locked": int(lock.sum()), "triangles": len(idx), "reasons": reasons})
        if not reasons or attempt + 1 == budget:
            break
        if not local_guard(xyz, tri, idx, base, revised, lock, remap, attr.get("TEXCOORD_0")):
            break
    record.update(after=revised[0], estimated_error=cost, reasons=reasons)
    print("TRIAL", len(idx), "error", cost, "issues", reasons)
    return idx


def inspect_views(args, record):
    if args.render:
        from mesh_views import evaluate
        record.update(evaluate(args.out, args.pixels, args.review_px, args.studio))
        if args.review_px:
            if len(record["views"]) != 8 or len(record["screen"]) != 8:
                raise ValueError("Incomplete paired views")
            record.update(status="AWAITING_HUMAN", review_px=args.review_px,
                          sheet_sha256=glb.digest((args.out/"review.png").read_bytes()),
                          automatic_result="REJECTED" if record.get("reasons") or record["visual_flags"] else "NEEDS_VISUAL_REVIEW")
        elif record["visual_flags"]:
            record["status"] = "REJECTED"


def run(args, record):
    doc, blob, sha = glb.read(args.model)
    record.update(glb.inventory(doc, blob), sha256=sha, source=str(args.model.resolve()),
                  size=args.model.stat().st_size, static_risks=risks(doc))
    print("SOURCE", record["triangles"], "triangles", record["image_bytes"], "image bytes")
    if args.key is None:
        record["status"] = "INVENTORY"
        return
    row = next((p for p in record["primitives"] if p["key"] == args.key), None)
    if not row or not row["triangles"]:
        raise ValueError("Use a triangle key from the inventory")
    estimate = 512*1024**2 + row["triangles"]*720 + record["size"]*4
    if row["triangles"] > args.max_triangles or estimate > psutil.virtual_memory().available*0.55:
        raise ValueError("Inventory saved. Isolate a primitive or review RAM before raising --max-triangles")
    if args.ratio and any(name not in ("EXT_meshopt_compression", "KHR_mesh_quantization",
                                       "KHR_texture_transform", "KHR_texture_basisu", "EXT_texture_webp")
                          and not name.startswith("KHR_materials_") for name in record["extensions"] + doc.get("extensionsRequired", [])):
        raise ValueError("Check unsupported extensions before rewriting buffers")
    if args.ratio and record["static_risks"]:
        raise ValueError("Use rig/animation workflow or isolate a static part")
    views = glb.decode(doc, blob)
    part, attr, xyz, tri = primitive(doc, views, args.key)
    idx = simplify(args, record, attr, xyz, tri, textured_uv_channels(doc, part, attr))
    if idx is None:
        return
    reasons = record["reasons"]
    if reasons and (not args.review_px or "no_gain" in reasons):
        record["status"] = "REJECTED"
        return
    doc, views = glb.compatible(doc, views)
    for k, value in primitive(doc, views, args.key)[1].items():
        if not np.array_equal(value, attr[k]):
            raise ValueError("Changed decoded attribute "+k)
    if args.render:
        glb.pack(doc, views, args.out/"control.glb")
    if args.compact:
        idx, selected = compact(doc, views, part, idx)
        for k, value in primitive_attributes(doc, views, part).items():
            if not np.array_equal(value, attr[k][selected]):
                raise ValueError("Compaction altered "+k)
        record["compacted_vertices"] = len(selected)
    modified, buffers = replace_indices(doc, views, part, idx)
    trial = args.out/"trial.glb"
    glb.pack(modified, buffers, trial)
    record.update(trial_sha256=verify(trial, modified, buffers, args.key, idx),
                  trial_bytes=trial.stat().st_size, status="NEEDS_VISUAL_REVIEW")
    inspect_views(args, record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--key", help="mesh:primitive, e.g. 0:0")
    parser.add_argument("--ratio", type=float)
    parser.add_argument("--error", type=float, default=0.001)
    parser.add_argument("--area-limit", type=float, default=0.003)
    parser.add_argument("--max-triangles", type=int, default=600000)
    parser.add_argument("--studio", action="store_true", help="Sky reflections for painted metal")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--pixels", type=int, default=640, choices=(384, 640, 1024))
    parser.add_argument("--review-px", type=int, help="Paired Godot review at intended projected size (16..512 px)")
    args = parser.parse_args()
    if args.review_px is not None:
        if not 16 <= args.review_px <= 512:
            parser.error("Choose a projected dimension from 16 to 512 pixels")
        args.render = True
    if args.ratio is not None and (not args.key or not 0 < args.ratio < 1):
        parser.error("--ratio requires --key and 0 < ratio < 1")
    if args.studio:
        args.render = True
    if (args.render or args.compact) and args.ratio is None or not 0 < args.error < 1 or not 0 <= args.area_limit <= 1:
        parser.error("Check limits. --render needs a trial")
    if os.name == "nt":
        process = psutil.Process()
        process.cpu_affinity(process.cpu_affinity()[:2])
        process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    args.out.mkdir(parents=True, exist_ok=False)
    record = {"status": "INCOMPLETE"}
    try:
        run(args, record)
    except Exception as exc:
        record.update(status="INCOMPLETE", reason=str(exc))
        raise
    finally:
        if "sha256" in record:
            with args.model.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != record["sha256"]:
                    record.update(status="INCOMPLETE", reason="Source changed during run")
        save(args.out/"report.json", record)
        print(record["status"], args.out/"report.json")
    if record["status"] in ("REJECTED", "INCOMPLETE"):
        raise SystemExit(1)
    if record["status"] == "AWAITING_HUMAN":
        print("Review only. Hold until the user judges the pair:", args.out/"review.png")
        raise SystemExit(3)


if __name__ == "__main__":
    main()
