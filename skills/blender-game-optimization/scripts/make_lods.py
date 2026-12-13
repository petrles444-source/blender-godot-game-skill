"""Create review copies of explicitly named static meshes using Decimate Collapse.

Usage:
  blender -b source.blend -P make_lods.py -- --objects Crate --ratios 0.9 --save review.blend
  Python: make_lods.run(objects=["Crate"], ratios=[0.9])
"""

import sys
from math import isfinite
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).parent))
import _bpyx as bx


def run(objects=None, ratios=None, symmetry=False, collection="LOD Review", **options):
    if options.get("do_cleanup") or options.get("rename"):
        raise ValueError("This tool only creates review copies; source cleanup and rename are disabled.")
    if not objects or isinstance(objects, str):
        raise ValueError("Provide explicit mesh names with --objects.")
    if not ratios or any(not isfinite(ratio) or not 0 < ratio < 1 for ratio in ratios):
        raise ValueError("Provide explicit ratios strictly between zero and one with --ratios.")

    sources = [bpy.data.objects[name] for name in dict.fromkeys(objects)]
    for source in sources:
        if source.type != "MESH" or source.name not in bpy.context.view_layer.objects:
            raise ValueError(f"{source.name} must be a mesh in the active view layer.")
        if source.mode != "OBJECT":
            raise ValueError(f"Switch {source.name} to Object Mode first.")
        if source.data.shape_keys or any(mod.type == "ARMATURE" for mod in source.modifiers):
            raise ValueError(f"{source.name} is not a static mesh.")

    graph = bpy.context.evaluated_depsgraph_get()
    review = bpy.data.collections.new(collection)
    bpy.context.scene.collection.children.link(review)
    results = {}
    for source in sources:
        baseline = bx.mesh_tris(source)
        variants = []
        for index, ratio in enumerate(ratios, start=1):
            mesh = bpy.data.meshes.new_from_object(
                source.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph
            )
            copy = source.copy()
            copy.data = mesh
            copy.name = f"{source.name}_LOD{index}"
            mesh.name = copy.name
            copy.modifiers.clear()
            review.objects.link(copy)

            modifier = copy.modifiers.new("Decimate", "DECIMATE")
            modifier.ratio = ratio
            modifier.use_symmetry = symmetry
            modifier.use_collapse_triangulate = True
            with bpy.context.temp_override(
                object=copy, active_object=copy, selected_editable_objects=[copy]
            ):
                if bpy.ops.object.modifier_apply(modifier=modifier.name) != {"FINISHED"}:
                    raise RuntimeError(f"Decimate did not complete for {copy.name}.")
            copy.hide_set(True)
            copy.hide_render = True
            variants.append({"object": copy.name, "triangles": bx.mesh_tris(copy, evaluated=False)})
        results[source.name] = {"baseline_triangles": baseline, "variants": variants}
    return {"ok": True, "collection": review.name, "lods": results}


if __name__ == "__main__":
    parser = bx.parser(__doc__)
    parser.add_argument("--objects", nargs="+", required=True, help="exact source object names")
    parser.add_argument("--ratios", nargs="+", type=float, required=True)
    parser.add_argument("--symmetry", action="store_true")
    parser.add_argument("--collection", default="LOD Review")
    parser.add_argument("--save", help="save a copy to a new .blend path")
    args = parser.parse_args(bx.argv())
    if args.save:
        output = Path(bpy.path.abspath(args.save)).resolve()
        if output.suffix.lower() != ".blend" or output.exists():
            parser.error("--save must point to a new .blend file.")
    bx.cli(run, parser)