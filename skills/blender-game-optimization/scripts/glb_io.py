"""Inspect embedded GLB 2.0 data. Decode meshopt views without welding or re-importing the model."""
import copy
import hashlib
import io
import json
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

DTYPE = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def bridge(folder, mode):
    subprocess.run(["node", str(Path(__file__).with_name("mesh_ops.mjs")), str(folder), mode],
                   check=True, timeout=160)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    if path.stat().st_size > 384*1024**2:
        raise ValueError("Isolate one model first (file >384 MiB)")
    data = path.read_bytes()
    magic, version, size, length, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, size, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("Need GLB 2.0")
    doc = json.loads(data[20:20+length])
    offset = 20+length
    count, kind = struct.unpack_from("<I4s", data, offset)
    if kind != b"BIN\0" or count+offset+8 != size:
        raise ValueError("Need one embedded BIN chunk")
    if any("uri" in entry for key in ("images", "buffers") for entry in doc.get(key, [])):
        raise ValueError("External resources require separate collection")
    return doc, memoryview(data)[offset+8:], digest(data)


def region(blob, view):
    offset, count = view.get("byteOffset", 0), view["byteLength"]
    if view["buffer"] != 0 or min(offset, count) < 0 or offset+count > len(blob):
        raise ValueError("Invalid buffer range")
    return blob[offset:offset+count]


def inventory(doc, blob):
    images = []
    for i, image in enumerate(doc.get("images", [])):
        data = region(blob, doc["bufferViews"][image["bufferView"]])
        row = {"index": i, "mime": image["mimeType"], "bytes": len(data), "sha256": digest(data)}
        if image["mimeType"] in ("image/png", "image/jpeg", "image/webp"):
            with Image.open(io.BytesIO(data)) as im:
                row.update(size=list(im.size), mode=im.mode)
        images.append(row)
    items = []
    for i, mesh in enumerate(doc.get("meshes", [])):
        for j, prim in enumerate(mesh["primitives"]):
            attr = prim["attributes"]
            pos = doc["accessors"][attr["POSITION"]]
            count = doc["accessors"][prim["indices"]]["count"] if "indices" in prim else pos["count"]
            items.append({"key": f"{i}:{j}", "mesh": mesh.get("name"), "vertices": pos["count"],
                              "triangles": count//3 if prim.get("mode", 4) == 4 else None,
                              "attributes": sorted(attr), "material": prim.get("material"),
                              "morphs": len(prim.get("targets", []))})
    return {"images": images, "image_bytes": sum(i["bytes"] for i in images), "primitives": items,
                "triangles": sum(i["triangles"] or 0 for i in items), "extensions": doc.get("extensionsUsed", []),
                "skins": len(doc.get("skins", [])), "clips": len(doc.get("animations", [])),
                "materials": len(doc.get("materials", [])), "nodes": len(doc.get("nodes", []))}


def decode(doc, blob):
    views = []
    specs = []
    if sum(v["byteLength"] for v in doc["bufferViews"]) > 300*1024**2:
        raise ValueError("Decoded buffers exceed 300 MiB. Isolate a prop")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for i, v in enumerate(doc["bufferViews"]):
            ext = v.get("extensions", {})
            if not ext:
                views.append(region(blob, v))
                continue
            if set(ext) != {"EXT_meshopt_compression"}:
                raise ValueError("Unsupported buffer extension")
            spec = ext["EXT_meshopt_compression"]
            if spec["count"]*spec["byteStride"] != v["byteLength"] or min(spec["count"], spec["byteStride"]) < 1:
                raise ValueError("Invalid view length")
            (folder/f"{len(specs)}.src").write_bytes(region(blob, spec))
            specs.append((i, spec))
            views.append(None)
        if specs:
            (folder/"views.json").write_text(json.dumps([s for i, s in specs]), encoding="utf8")
            bridge(folder, "decode")
            for n, (i, _) in enumerate(specs):
                views[i] = (folder/f"{n}.raw").read_bytes()
    return views


def array(doc, views, index):
    info = doc["accessors"][index]
    if "sparse" in info or "bufferView" not in info:
        raise ValueError("Sparse or missing accessor buffer")
    vi = info["bufferView"]
    dtype, width = np.dtype(DTYPE[info["componentType"]]), WIDTH[info["type"]]
    stride = doc["bufferViews"][vi].get("byteStride", dtype.itemsize*width)
    data = np.ndarray((info["count"], width), dtype=dtype, buffer=views[vi],
                      offset=info.get("byteOffset", 0), strides=(stride, dtype.itemsize))
    if info.get("normalized"):
        data = np.maximum(-1, data.astype(np.float32)/float(np.iinfo(dtype).max))
    if not np.isfinite(data).all():
        raise ValueError("Non-finite attribute")
    return data


def compatible(doc, views):
    """Expand quantized attributes to standard float accessors, keeping their decoded values."""
    if "KHR_mesh_quantization" not in doc.get("extensionsUsed", []):
        return doc, views
    out = copy.deepcopy(doc)
    buffers = list(views)
    done = set()
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            for name, idx in p["attributes"].items():
                if idx in done:
                    continue
                done.add(idx)
                a = out["accessors"][idx]
                vi = a["bufferView"]
                if a["componentType"] == 5126:
                    continue
                if name.startswith(("JOINTS", "WEIGHTS", "COLOR", "_")):
                    raise ValueError("Isolate one static surface for quantized conversion")
                values = np.ascontiguousarray(array(doc, views, idx), dtype="<f4")
                if sum(t.get("bufferView") == vi for t in doc["accessors"]) > 1:
                    vi = len(buffers)
                    out["bufferViews"].append({"buffer": 0, "target": 34962})
                    buffers.append(None)
                a.update(componentType=5126, byteOffset=0, bufferView=vi)
                a.pop("normalized", None)
                out["bufferViews"][vi].pop("byteStride", None)
                buffers[vi] = values.tobytes()
                for key, op in (("min", np.min), ("max", np.max)):
                    if key in a or name == "POSITION":
                        a[key] = op(values, axis=0).tolist()
    for k in ("extensionsUsed", "extensionsRequired"):
        if k in out:
            out[k] = [v for v in out[k] if v != "KHR_mesh_quantization"]
            if not out[k]:
                del out[k]
    return out, buffers


def pack(doc, views, path):
    result = copy.deepcopy(doc)
    for k in ("extensionsUsed", "extensionsRequired"):
        if k in result:
            result[k] = [v for v in result[k] if v != "EXT_meshopt_compression"]
            if not result[k]:
                del result[k]
    size = 0
    for v, data in zip(result["bufferViews"], views, strict=True):
        v.pop("extensions", None)
        v.update(buffer=0, byteOffset=size, byteLength=len(data))
        size += (len(data)+3) & ~3
    result["buffers"] = [{"byteLength": size}]
    meta = json.dumps(result, allow_nan=False, separators=(",", ":")).encode()
    meta += b" "*(-len(meta) % 4)
    with path.open("xb") as out:
        out.write(struct.pack("<4sIII4s", b"glTF", 2, 28+len(meta)+size, len(meta), b"JSON"))
        out.write(meta)
        out.write(struct.pack("<I4s", size, b"BIN\0"))
        for data in views:
            out.write(data)
            out.write(b"\0"*(-len(data) % 4))
