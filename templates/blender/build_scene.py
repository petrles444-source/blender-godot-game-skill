"""Собирает минимальную игровую сцену Blender: пол, куб-цель, камера, солнце.

Запуск:
    blender -b --factory-startup --python build_scene.py -- --out scene.blend --target-height 1.8

Сцена одноразовая: она не трогает открытый файл пользователя и не требует аддонов.
"""

import argparse
import sys

import bpy
from mathutils import Vector


def parse_args():
    """Читает аргументы после `--`, чтобы не мешать аргументам Blender."""
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="куда сохранить .blend")
    parser.add_argument(
        "--target-height", type=float, default=1.8, help="рост куба-цели, м"
    )
    parser.add_argument(
        "--unit-scale", type=float, default=1.0, help="scale_length сцены"
    )
    parser.add_argument("--name", default="GameSkill", help="имя коллекции")
    return parser.parse_args(argv)


def reset_scene():
    """Пустая сцена без пользовательских настроек и автозапуска скриптов."""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def add_ground(collection, name):
    """Пол 24×24 м: плоскость, на которую встаёт персонаж."""
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = name
    ground.data.name = name + "Mesh"
    for old in list(ground.users_collection):
        old.objects.unlink(ground)
    collection.objects.link(ground)
    return ground


def add_target(collection, name, height):
    """Куб высотой height: замена персонажа для проверки масштаба и света."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, height / 2.0))
    target = bpy.context.active_object
    target.name = name
    target.data.name = name + "Mesh"
    target.dimensions = (height / 2.5, height / 2.5, height)
    for old in list(target.users_collection):
        old.objects.unlink(target)
    collection.objects.link(target)
    return target


def add_camera(collection, height):
    """Камера на уровне глаз, смотрит в центр куба."""
    camera_data = bpy.data.cameras.new("GameCamera")
    camera_data.lens = 50.0
    camera = bpy.data.objects.new("GameCamera", camera_data)
    camera.location = (0.0, height * 2.2, height * 2.6)
    collection.objects.link(camera)
    direction = Vector((0.0, 0.0, height * 0.5)) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = camera
    return camera


def add_sun(collection):
    """Направленный свет с тенью: базовая проверка контакта и силуэта."""
    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = 3.0
    sun_data.angle = 0.05
    sun = bpy.data.objects.new("Sun", sun_data)
    sun.rotation_euler = (-0.9, 0.0, -0.6)
    collection.objects.link(sun)
    return sun


def main():
    """Собирает сцену и печатает итог в stdout."""
    args = parse_args()
    reset_scene()

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = args.unit_scale

    collection = bpy.data.collections.new(args.name)
    scene.collection.children.link(collection)

    add_ground(collection, "Ground")
    add_target(collection, "Target", args.target_height)
    add_camera(collection, args.target_height)
    add_sun(collection)

    bpy.ops.wm.save_as_mainfile(filepath=args.out)
    print(
        f"@@JSON@@ {args.out} | target_height={args.target_height} | unit_scale={args.unit_scale}"
    )


if __name__ == "__main__":
    main()
