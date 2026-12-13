extends Node3D
## Адаптивный шаблон сцены: 3D-мир + HUD на якорях.
##
## Что менять при адаптации:
##   _build_world() — камера, свет, геометрия;
##   _build_hud()   — панели, якоря, отступы;
##   _layout()      — что пересчитывается при изменении размера окна.
## Шаблон ничего не удаляет в проекте пользователя: это отдельный файл.

const MARGIN := 16.0
const BAR_HEIGHT := 64.0


func _ready() -> void:
	_build_world()
	_build_hud()
	get_viewport().size_changed.connect(_layout)


func _build_world() -> void:
	var camera := Camera3D.new()
	camera.name = "Camera3D"
	camera.position = Vector3(0.0, 1.8, 4.5)
	add_child(camera)
	camera.look_at(Vector3(0.0, 0.9, 0.0))

	var sun := DirectionalLight3D.new()
	sun.name = "Sun"
	sun.rotation_degrees = Vector3(-50.0, -30.0, 0.0)
	sun.shadow_enabled = true
	add_child(sun)

	var ground := MeshInstance3D.new()
	ground.name = "Ground"
	var plane := PlaneMesh.new()
	plane.size = Vector2(24.0, 24.0)
	ground.mesh = plane
	add_child(ground)

	var target := MeshInstance3D.new()
	target.name = "Target"
	target.mesh = BoxMesh.new()
	target.position = Vector3(0.0, 0.5, 0.0)
	add_child(target)


func _build_hud() -> void:
	var layer := CanvasLayer.new()
	layer.name = "HUD"
	add_child(layer)

	var root := Control.new()
	root.name = "Root"
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(root)
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

	var bar := PanelContainer.new()
	bar.name = "TopBar"
	root.add_child(bar)
	bar.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	bar.offset_left = MARGIN
	bar.offset_right = -MARGIN
	bar.offset_top = MARGIN
	bar.offset_bottom = MARGIN + BAR_HEIGHT

	var title := Label.new()
	title.name = "Title"
	title.text = "Blender + Godot Game Skill"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	bar.add_child(title)

	var size_label := Label.new()
	size_label.name = "Size"
	root.add_child(size_label)
	size_label.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
	size_label.offset_left = -240.0
	size_label.offset_top = -(MARGIN + 24.0)
	size_label.offset_right = -MARGIN
	size_label.offset_bottom = -MARGIN

	_layout()


func _layout() -> void:
	var viewport_size := get_viewport().get_visible_rect().size
	var size_label := get_node_or_null("HUD/Root/Size") as Label
	if size_label != null:
		size_label.text = "%d × %d" % [int(viewport_size.x), int(viewport_size.y)]
