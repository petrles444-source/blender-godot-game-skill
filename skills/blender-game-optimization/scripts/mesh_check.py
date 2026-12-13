"""Compare two index sets in the same vertex domain. Exact position grouping is analytical only."""
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components


def ids(positions):
    # glTF often splits vertices at UV islands and hard normals. Never weld the exported mesh.
    xyz = np.ascontiguousarray(positions + np.float32(0))
    key = xyz.view(np.dtype((np.void, xyz.dtype.itemsize*3))).ravel()
    _, inverse, counts = np.unique(key, return_inverse=True, return_counts=True)
    ref = inverse.ravel().astype(np.uint32)
    return ref, counts[ref] > 1


def edges(tri):
    a = tri.ravel()
    b = tri[:, [1, 2, 0]].ravel()
    codes = np.minimum(a, b).astype(np.uint64)
    codes <<= 32
    codes |= np.maximum(a, b)
    order = np.argsort(codes, kind="stable")
    values, start, counts = np.unique(codes[order], return_index=True, return_counts=True)
    pairs = start[counts == 2]
    direction = (a < b)[order]
    flipped = int(np.count_nonzero(direction[pairs] == direction[pairs+1]))
    return values, values[counts == 1], values[counts > 2], flipped


def endpoints(codes):
    return np.concatenate(((codes >> 32).astype(np.uint32), codes.astype(np.uint32)))


def parts(codes, count, used):
    src = (codes >> 32).astype(np.int32)
    dest = codes.astype(np.int32)
    graph = csr_matrix((np.ones(len(src), dtype=np.int8), (src, dest)), shape=(count, count))
    labels = connected_components(graph, directed=False, return_labels=True)[1]
    return np.unique(labels[used], return_counts=True)


def topology(xyz, tri, uv, remap):
    if not len(tri) or tri.dtype != np.uint32 or tri.max() >= len(xyz):
        raise ValueError("Invalid triangle list")
    raw, seams, complex_raw, raw_flips = edges(tri)
    raw_count = len(raw)
    del raw
    mapped = remap[tri]
    codes, border, multi, flips = edges(mapped)
    used = np.unique(mapped)
    components, counts = parts(codes, int(remap.max())+1, used)
    area_zero = uv_bad = 0
    area = 0.0
    for start in range(0, len(tri), 65536):
        batch = tri[start:start+65536]
        a, b, c = xyz[batch.T].astype(np.float64)
        areas = np.linalg.norm(np.cross(b-a, c-a), axis=1)*0.5
        area_zero += int((areas == 0).sum())
        area += float(areas.sum())
        if uv is not None:
            p, q, r = uv[batch.T].astype(np.float64)
            u, v = q-p, r-p
            uv_bad += int(((u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0]) == 0).sum())
    report = {"triangles": len(tri), "unused_vertices": len(xyz)-len(np.unique(tri)),
              "raw_edges": raw_count, "raw_boundary": len(seams), "raw_multi": len(complex_raw),
              "raw_winding": raw_flips, "boundary": len(border), "multi": len(multi),
              "winding": flips, "components": len(components), "tiny_components_le_8_vertices": int((counts <= 8).sum()),
              "euler": len(used)-len(codes)+len(tri), "surface_area": area, "zero_area": area_zero,
              "zero_uv_area": uv_bad if uv is not None else None,
              "min": xyz[tri.ravel()].min(axis=0).tolist(), "max": xyz[tri.ravel()].max(axis=0).tolist()}
    return report, (seams, complex_raw, border, multi)


def compare(original, revised, tol):
    a, ea = original
    b, eb = revised
    reasons = []
    for label, src, dest in zip(("raw_boundary", "raw_multi", "boundary", "multi"), ea, eb, strict=True):
        if not np.array_equal(src, dest):
            reasons.append(f"changed_edge_set:{label}")
    for key in ("components", "euler", "tiny_components_le_8_vertices"):
        if b[key] != a[key]:
            reasons.append(f"changed:{key}")
    for key in ("winding", "raw_winding", "zero_area", "zero_uv_area"):
        if a[key] is not None and b[key] > a[key]:
            reasons.append(f"increased:{key}")
    if a["min"] != b["min"] or a["max"] != b["max"]:
        reasons.append("changed_extents")
    if a["surface_area"] <= 0 or abs(b["surface_area"]/a["surface_area"]-1) > tol:
        reasons.append("area_drift")
    if b["triangles"] >= a["triangles"]:
        reasons.append("no_gain")
    return reasons


def local_guard(xyz, tri, idx, base, revised, lock, remap=None, uv=None):
    # Protect a one-ring around specific new broken edges or collapsed faces. Retry from original.
    bad = []
    for a, b in zip(base[1][:2], revised[1][:2], strict=True):
        bad.append(endpoints(np.setxor1d(a, b, assume_unique=True)))
    if remap is not None:
        for a, b in zip(base[1][2:], revised[1][2:], strict=True):
            if not np.array_equal(a, b):
                changed = endpoints(np.setxor1d(a, b, assume_unique=True))
                bad.append(np.flatnonzero(np.isin(remap, changed)))
    if uv is not None and revised[0]["zero_uv_area"] > base[0]["zero_uv_area"]:
        for start in range(0, len(idx), 65536):
            batch = idx[start:start+65536]
            p, q, r = uv[batch.T].astype(np.float64)
            a, b = q-p, r-p
            bad.append(batch[a[:, 0]*b[:, 1] == a[:, 1]*b[:, 0]].ravel())
    if revised[0]["zero_area"] > base[0]["zero_area"]:
        for start in range(0, len(idx), 65536):
            batch = idx[start:start+65536]
            p, q, r = xyz[batch.T].astype(np.float64)
            bad.append(batch[np.all(np.cross(q-p, r-p) == 0, axis=1)].ravel())
    region = np.zeros(len(lock), dtype=bool)
    region[np.concatenate(bad)] = True
    if not region.any():
        return 0
    before = int(lock.sum())
    for triangles in (idx, tri):
        lock[triangles[region[triangles].any(axis=1)].ravel()] = 1
    return int(lock.sum())-before


def locks(xyz, duplicate, raw, tri):
    mask = duplicate.astype(np.uint8)
    for feature in raw[:2]:
        mask[endpoints(feature)] = 1
    used = np.unique(tri)
    for f in (np.argmin, np.argmax):
        mask[used[f(xyz[used], axis=0)]] = 1
    return mask
