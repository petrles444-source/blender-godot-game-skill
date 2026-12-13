"""Eight paired, fixed orthographic Godot renders. Compare alpha masks and visible RGB."""
import importlib.util
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import label

HERE = Path(__file__).parent


def evaluate(folder, pixels, review_px=0, studio=False):
    helper = HERE.parents[1]/"character-motion-lab/scripts/run.py"
    spec = importlib.util.spec_from_file_location("motion_runtime", helper)
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    binary = runtime.executable("GODOT_BIN", "godot", Path.home()/"Desktop/godot", "Godot*win64_console.exe")
    if binary.lower().endswith("_console.exe") and Path(binary[:-12]+".exe").is_file():
        binary = binary[:-12]+".exe"
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp)/"project.godot").write_text("config_version=5\n[threading]\nworker_pool/max_threads=2\n")
        metrics = runtime.run([binary, "--path", tmp, "--rendering-method", "gl_compatibility",
                               "--max-fps", "20", "--resolution", "400x280", "--single-threaded-scene",
                               "--script", str(HERE/"mesh_views.gd"), "--", str(folder.resolve()), str(pixels), str(review_px), str(int(studio))],
                              "MESH_VIEWS_PASS", 120, tmp, 2)
    rows, flags = [], []
    for i in range(8):
        a, b = [np.asarray(Image.open(folder/f"v{i}_{k}.png").convert("RGBA"), dtype=np.int16) for k in (0, 1)]
        m, n = a[:, :, 3] > 127, b[:, :, 3] > 127
        if not (m & n).any():
            flags.append(f"view_{i}:empty_or_transparent")
            continue
        union = int((m | n).sum())
        delta = np.abs(a[:, :, :3]-b[:, :, :3])
        diff = m ^ n
        labels, _ = label(diff)
        largest = int(np.bincount(labels.ravel())[1:].max(initial=0))
        mae = float(delta[m & n].mean())
        ratio = float(diff.sum()/union)
        changed = float(((delta.max(axis=2) > 40) & m & n).sum()/union)
        rows.append({"view": i, "mask_xor": ratio, "largest_patch_px": largest,
                     "rgb_mae": mae, "strong_rgb_change": changed})
        if ratio > 0.002 or largest > max(6, pixels//50) or mae > 2.0 or changed > 0.005:
            flags.append(f"view_{i}:inspect")
        heat = np.clip(delta*4, 0, 255).astype(np.uint8)
        heat[m & ~n] = [255, 0, 64]
        heat[n & ~m] = [0, 255, 255]
        heat[~(n | m)] = 0
        Image.fromarray(heat).save(folder/f"v{i}_diff.png")
    screen = []
    if review_px:
        for i in range(8):
            pair = []
            for k in (0, 1):
                with Image.open(folder/f"screen{i}_{k}.png") as file:
                    image = np.asarray(file.convert("RGBA"), dtype=np.int16)
                mask = image[:, :, 3] > 127
                y, x = np.where(mask)
                if not x.size or min(x.min(), y.min()) == 0 or max(x.max(), y.max()) >= len(mask)-1:
                    raise ValueError(f"Screen view {i} empty or clipped. Review in the game camera")
                pair.append((mask, int(max(np.ptp(x), np.ptp(y)))+1, image[:, :, :3]))
            (m, size, a), (n, other, b) = pair
            screen.append({"view": i, "control_px": size, "trial_px": other,
                           "lost_pixels": int((m & ~n).sum()), "added_pixels": int((n & ~m).sum()),
                           "strong_rgb_pixels": int(((np.abs(a-b).max(axis=2) > 40) & m & n).sum())})
    return {"studio": studio, "visual_flags": flags, "pixels": pixels, "views": rows, "engine": metrics, "screen": screen}
