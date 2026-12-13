extends SceneTree
## Проверка шаблона без окна: сцена грузится, HUD, панель и подпись на месте,
## панель не шире своего контейнера. Печатает JSON и выходит с кодом 0 или 1.
##
## Запуск:
##   godot --headless --path . --script res://scripts/check.gd

var _frames := 0


func _initialize() -> void:
	var packed := load("res://scenes/main.tscn") as PackedScene
	if packed == null:
		print(JSON.stringify({"ok": false, "error": "main.tscn not loaded"}))
		quit(1)
		return
	root.add_child(packed.instantiate())


func _process(_delta: float) -> bool:
	_frames += 1
	if _frames < 2:
		return false

	var hud := root.find_child("HUD", true, false)
	var canvas := root.find_child("Root", true, false) as Control
	var bar := root.find_child("TopBar", true, false) as Control
	var title := root.find_child("Title", true, false) as Label

	var canvas_size := canvas.size if canvas != null else Vector2.ZERO
	var bar_fits := bar != null and canvas != null and bar.size.x <= canvas_size.x + 1.0
	var has_title := title != null and title.text.length() > 0

	var report := {
		"ok": hud != null and bar != null and bar_fits and has_title,
		"hud": hud != null,
		"top_bar": bar != null,
		"bar_fits": bar_fits,
		"bar_width": bar.size.x if bar != null else 0.0,
		"canvas": [canvas_size.x, canvas_size.y],
		"title": title.text if title != null else "",
	}
	print(JSON.stringify(report))
	quit(0 if report.ok else 1)
	return true
