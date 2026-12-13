"""Static GLB. Isolate shared data, simplify selected parts or measure texture costs."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path

import glb_io as glb
import mesh_lab as lab
import numpy as np
import psutil


def texture_inventory(doc, info):
    roles = {i: set() for i in range(len(info["images"]))}
    for material in doc.get("materials", []):
        for group in (material, material.get("pbrMetallicRoughness", {})):
            for name, value in group.items():
                if name.endswith("Texture") and isinstance(value, dict) and "index" in value:
                    tex = doc["textures"][value["index"]]
                    for source in [tex, *tex.get("extensions", {}).values()]:
                        if "source" in source:
                            roles[source["source"]].add(name)
    hashes = {}
    for row in info["images"]:
        row["roles"] = sorted(roles[row["index"]])
        row["same_bytes_as"] = hashes.get(row["sha256"])
        hashes.setdefault(row["sha256"], row["index"])
        if "size" in row:
            w, h = row["size"]
            total = 0
            while True:
                total += 4*w*h
                if max(w, h) == 1:
                    break
                w, h = max(1, w//2), max(1, h//2)
            row["rgba8_mips_bytes"] = total
    info["textures_by_bytes"] = [t["index"] for t in sorted(info["images"], key=lambda t: -t["bytes"])]
    info["image_fraction"] = info["image_bytes"]/info["size"]


def isolate(doc, buffers):
    """Make one independent accessor per use. Preserve original image payloads."""
    if lab.risks(doc) or any(t.get("extensions") for t in doc.get("nodes", [])):
        raise ValueError("Animation, collision, skin or node extension. Inspect separately")
    accepted = {"EXT_meshopt_compression", "KHR_mesh_quantization", "KHR_texture_transform", "EXT_texture_webp"}
    if any(n not in accepted and not n.startswith("KHR_materials_")
           for n in doc.get("extensionsUsed", []) + doc.get("extensionsRequired", [])):
        raise ValueError("Unsupported extension")
    out = copy.deepcopy(doc)
    out.update(bufferViews=[], accessors=[])
    data = []

    def store(raw, **params):
        out["bufferViews"].append({"buffer": 0, "byteLength": len(raw), **params})
        data.append(raw)
        return len(data)-1

    def split(index, vertex):
        spec = doc["accessors"][index]
        if spec.get("extensions") or spec.get("sparse"):
            raise ValueError("Unsupported accessor")
        arr = glb.array(doc, buffers, index)
        if vertex:
            arr = np.ascontiguousarray(arr, dtype="<f4")
        elif arr.dtype.kind != "u" or spec["type"] != "SCALAR":
            raise ValueError("Expected unsigned indices")
        vi = store(arr.tobytes(), target=34962 if vertex else 34963)
        item = copy.deepcopy(spec)
        item.update(bufferView=vi, byteOffset=0, min=arr.min(axis=0).tolist(), max=arr.max(axis=0).tolist())
        if vertex:
            item["componentType"] = 5126
            item.pop("normalized", None)
        out["accessors"].append(item)
        return len(out["accessors"])-1

    for img in out.get("images", []):
        img["bufferView"] = store(buffers[img["bufferView"]])
    for m, mesh in enumerate(out["meshes"]):
        for i, part in enumerate(mesh["primitives"]):
            key = f"{m}:{i}"
            _, attr, xyz, tri = lab.primitive(doc, buffers, key)
            if not len(tri) or tri.max() >= len(xyz):
                raise ValueError("Invalid indices")
            lab.weights(attr)
            part["attributes"] = {name: split(index, True) for name, index in part["attributes"].items()}
            part["indices"] = split(part["indices"], False)
            _, other, _, idx = lab.primitive(out, data, key)
            if not np.array_equal(idx, tri) or any(not np.array_equal(v, other[k]) for k, v in attr.items()):
                raise ValueError("Attribute round trip failed "+key)
    for name in ("extensionsUsed", "extensionsRequired"):
        if name in out:
            out[name] = [v for v in out[name] if v not in ("EXT_meshopt_compression", "KHR_mesh_quantization")]
            if not out[name]:
                del out[name]
    return out, data


def write_pair(path, doc, buffers, key):
    expected = lab.primitive(doc, buffers, key)[3]
    glb.pack(doc, buffers, path)
    return lab.verify(path, doc, buffers, key, expected)


def run(args, info):
    doc, blob, sha = glb.read(args.model)
    info.update(glb.inventory(doc, blob), sha256=sha, source=str(args.model.resolve()),
                size=args.model.stat().st_size, static_risks=lab.risks(doc))
    texture_inventory(doc, info)
    print("SOURCE", info["triangles"], "triangles; images", round(100*info["image_fraction"], 1), "%")
    if not args.recipe and not args.unpack:
        info.update(status="INVENTORY")
        return
    plan = json.loads(args.recipe.read_text(encoding="utf-8-sig")) if args.recipe else {}
    keys = [row["key"] for row in info["primitives"]]
    if not keys or not isinstance(plan, dict) or set(plan)-set(keys) or (args.recipe and not plan):
        raise ValueError("Use exact mesh:primitive keys and a non-empty recipe")
    for item in plan.values():
        if not isinstance(item, list) or len(item) != 2 or not all(type(v) in (float, int) and 0 < v < 1 for v in item):
            raise ValueError("Expected [ratio, error] between zero and one")
    estimate = 512*1024**2 + info["triangles"]*720 + info["size"]*4
    if info["triangles"] > args.max_triangles or estimate > psutil.virtual_memory().available*0.55:
        raise ValueError("Check memory and total --max-triangles")
    if any(n.get("extensions") for g in ("meshes", "images") for n in doc.get(g, [])):
        raise ValueError("Check mesh or image extensions before reorganizing")
    if doc.get("extensions"):
        raise ValueError("Check root extensions before reorganizing")
    doc, data = isolate(doc, glb.decode(doc, blob))
    control = args.out/"control.glb"
    info.update(control_sha256=write_pair(control, doc, data, keys[0]),
                control_bytes=control.stat().st_size, recipe=plan, parts=[])
    if not plan:
        info["status"] = "UNPACKED"
        return
    total = info["triangles"]
    for key, (ratio, error) in plan.items():
        part, attr, xyz, tri = lab.primitive(doc, data, key)
        row = {}
        info["parts"].append(row)
        params = argparse.Namespace(key=key, ratio=ratio, error=error, area_limit=0.003)
        idx = lab.simplify(params, row, attr, xyz, tri)
        if row["reasons"]:
            row.update(status="KEPT_ORIGINAL", applied_triangles=len(tri))
            continue
        idx, selected = lab.compact(doc, data, part, idx)
        for k, value in lab.primitive_attributes(doc, data, part).items():
            if not np.array_equal(attr[k][selected], value):
                raise ValueError("Compaction altered "+k)
        doc, data = lab.replace_indices(doc, data, part, idx)
        total -= len(tri)-len(idx)
        row.update(status="TRIAL", applied_triangles=len(idx))
    info["trial_triangles"] = total
    if total >= info["triangles"]:
        info.update(status="REJECTED", reasons=["no_gain"])
        return
    path = args.out/"trial.glb"
    info.update(trial_sha256=write_pair(path, doc, data, keys[0]), trial_bytes=path.stat().st_size,
                status="NEEDS_VISUAL_REVIEW")
    lab.inspect_views(args, info)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--recipe", type=Path)
    mode.add_argument("--unpack", action="store_true")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--studio", action="store_true")
    parser.add_argument("--pixels", type=int, default=640, choices=(384, 640, 1024))
    parser.add_argument("--review-px", type=int)
    parser.add_argument("--max-triangles", type=int, default=600000)
    args = parser.parse_args()
    if args.review_px is not None and not 16 <= args.review_px <= 512:
        parser.error("Use 16..512")
    args.render = args.render or args.studio or args.review_px is not None
    if args.render and not args.recipe:
        parser.error("Render needs a recipe")
    if os.name == "nt":
        process = psutil.Process()
        process.cpu_affinity(process.cpu_affinity()[:2])
        process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    args.out.mkdir(parents=True, exist_ok=False)
    info = {"status": "INCOMPLETE"}
    try:
        run(args, info)
        with args.model.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != info["sha256"]:
                raise ValueError("Input changed")
    except Exception as exc:
        info.update(status="INCOMPLETE", reason=str(exc))
        raise
    finally:
        lab.save(args.out/"report.json", info)
        print(info["status"], info.get("trial_triangles"), args.out)
    if info["status"] in ("REJECTED", "AWAITING_HUMAN"):
        raise SystemExit(3 if info["status"] == "AWAITING_HUMAN" else 1)


if __name__ == "__main__":
    main()
