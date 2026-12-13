"""Measure planted ankle tracks and pelvis travel in Blender world coordinates."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def measure(samples, windows, floor):
    rows = []
    by_frame = {s["frame"]: s for s in samples}
    for side, start, end in windows:
        if side not in ("Left", "Right") or end <= start:
            raise ValueError("Use Left/Right and an increasing frame range")
        items = [by_frame[n] for n in range(start, end+1)]
        times = [s["seconds"] for s in items]
        track = [s["xyz"][side+"Foot"] for s in items]
        mean_t = sum(times)/len(times)
        var_t = sum((t-mean_t)**2 for t in times)
        if var_t <= 0:
            raise ValueError("No elapsed time")
        slope = [sum((t-mean_t)*v[i] for t, v in zip(times, track, strict=True))/var_t for i in range(2)]
        anchor = [median(v[i] for v in track) for i in range(3)]
        heights = [s["sole_z"][side] for s in items]
        delta = floor-median(heights)
        anchor[2] += delta
        rows.append({"side": side, "frames": [start, end], "anchor_xyz": anchor,
                     "floor_correction_z": delta, "sole_z_range": [min(heights), max(heights)],
                     "horizontal_drift": max(math.dist(v[:2], track[0][:2]) for v in track),
                     "ankle_z_range": max(v[2] for v in track)-min(v[2] for v in track),
                     "extra_world_velocity_xy": [-v for v in slope],
                     "residual_with_velocity": max(math.hypot(*[v[i]-track[0][i]-slope[i]*(t-times[0])
                                                                for i in range(2)])
                                                   for v, t in zip(track, times, strict=True))})
    span = samples[-1]["seconds"]-samples[0]["seconds"]
    displacement = [samples[-1]["xyz"]["Hips"][i]-samples[0]["xyz"]["Hips"][i] for i in range(2)]
    lowest = [min(s["sole_z"].values()) for s in samples]
    return {"duration": span, "hips_xy_change": displacement, "hips_mean_xy_velocity": [v/span for v in displacement],
            "lowest_sole_range": [min(lowest), max(lowest)], "contacts": rows,
            "constant_vertical_offset_hint": median(r["floor_correction_z"] for r in rows) if rows else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--floor", type=float, default=0.0)
    parser.add_argument("--stance", action="append", nargs=3, default=[])
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    data = json.loads((args.job/"motion.json").read_text(encoding="utf8"))
    samples = data.get("samples", [])
    if not samples or not samples[0].get("sole_z"):
        parser.error("Use a job baked with --soles")
    windows = [(side, int(a), int(b)) for side, a, b in args.stance]
    result = measure(samples, windows, args.floor)
    value = json.dumps(result, indent=2, allow_nan=False)
    if args.save:
        with args.save.open("x", encoding="utf8") as file:
            file.write(value)
    print(value)


if __name__ == "__main__":
    main()
