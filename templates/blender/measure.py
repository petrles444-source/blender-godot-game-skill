"""Измеряет сцену Blender и печатает JSON: габариты, нижняя точка, треугольники.

Запуск:
    blender -b scene.blend --factory-startup --python measure.py

JSON пригоден для отчёта агента: числа, а не «выглядит нормально».
"""

import json
import sys

import bpy
from mathutils import Vector

INF = float("inf")


def measure():
    """Считает габариты по вычисленным мешам, а не по bound_box без модификаторов."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    minimum = Vector((INF, INF, INF))
    maximum = Vector((-INF, -INF, -INF))
    triangles = 0
    meshes = 0
    names = []

    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        if mesh is None:
            continue
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        meshes += 1
        names.append(obj.name)
        matrix = evaluated.matrix_world
        for vertex in mesh.vertices:
            world = matrix @ vertex.co
            minimum.x = min(minimum.x, world.x)
            minimum.y = min(minimum.y, world.y)
            minimum.z = min(minimum.z, world.z)
            maximum.x = max(maximum.x, world.x)
            maximum.y = max(maximum.y, world.y)
            maximum.z = max(maximum.z, world.z)
        evaluated.to_mesh_clear()

    if meshes == 0:
        return {"error": "в сцене нет мешей", "meshes": 0}

    size = maximum - minimum
    return {
        "meshes": meshes,
        "objects": names,
        "triangles": triangles,
        "min": [round(value, 4) for value in minimum],
        "max": [round(value, 4) for value in maximum],
        "size": [round(value, 4) for value in size],
        "bottom_z": round(minimum.z, 4),
        "height_m": round(size.z, 4),
        "unit_scale": bpy.context.scene.unit_settings.scale_length,
    }


def main():
    """Печатает одну JSON-строку, чтобы её можно было разобрать в PowerShell."""
    try:
        result = measure()
    except Exception as error:  # noqa: BLE001 - нужен любой сбой в отчёте
        result = {"error": str(error)}
    print("@@JSON@@ " + json.dumps(result, ensure_ascii=False))
    if "error" in result:
        sys.exit(1)


if __name__ == "__main__":
    main()
