extends SceneTree

var failures := 0

func check(ok: bool, label: String) -> void:
    if not ok:
        failures += 1
        printerr("FAIL ", label)


func _initialize() -> void:
    run_checks.call_deferred()


func run_checks() -> void:
    var probe: Script = load(get_script().resource_path.get_base_dir().path_join("stage_probe.gd"))
    var camera := Camera3D.new()
    root.add_child(camera)
    camera.position = Vector3(0, 1, 4)
    camera.current = true
    var inactive_camera := Camera3D.new()
    root.add_child(inactive_camera)
    inactive_camera.position = Vector3(0, 1, 6)
    var floor_body := StaticBody3D.new()
    var collider := CollisionShape3D.new()
    var box := BoxShape3D.new()
    box.size = Vector3(4, 0.2, 4)
    collider.shape = box
    floor_body.add_child(collider)
    root.add_child(floor_body)
    floor_body.position.y = -0.1
    await physics_frame
    await physics_frame
    var skip: Array[RID] = []
    var world := camera.get_world_3d()
    check(absf(probe.contact(world, Vector3.UP * 0.2, 1, skip).gap_y - 0.2) < 0.001, "hover")
    check(absf(probe.contact(world, Vector3.DOWN * 0.1, 1, skip).gap_y + 0.1) < 0.001, "sink")
    var shelf_body := StaticBody3D.new()
    var shelf_collider := CollisionShape3D.new()
    var shelf_shape := BoxShape3D.new()
    shelf_shape.size = Vector3(4, 0.2, 4)
    shelf_collider.shape = shelf_shape
    shelf_body.add_child(shelf_collider)
    root.add_child(shelf_body)
    shelf_body.position.y = 0.5
    await physics_frame
    var wrong_support: Dictionary = probe.contact(world, Vector3.ZERO, 1, skip, 1.0, floor_body)
    check(wrong_support.has("support_matches") and not wrong_support.support_matches
            and absf(wrong_support.gap_y + 0.6) < 0.001, "upper_collider_mismatch")
    var right_support: Dictionary = probe.contact(world, Vector3.ZERO, 1, skip, 0.2, floor_body)
    check(right_support.support_matches and absf(right_support.gap_y) < 0.001, "expected_base_support")
    check(probe.contact(world, Vector3.ZERO, 2, skip).has("error"), "missing")
    check(probe.facing(Vector3.ZERO, Vector3.BACK, Vector3.FORWARD).error_deg > 179.0, "back")
    check(probe.facing(Vector3.ZERO, Vector3.UP, Vector3.ZERO).has("error"), "undefined")
    var on: Dictionary = probe.shot(camera, Vector3.UP, 1, skip)
    var off: Dictionary = probe.shot(camera, Vector3.BACK * 8, 1, skip)
    check(on.in_frame and not on.blocked and not off.in_frame, "frustum")
    check(probe.shot(camera, Vector3.DOWN * 0.5, 1, skip).blocked, "obstacle")
    check(probe.transition(Vector3.ZERO, Vector3.ONE, 0.02, 4.0, off, on).check_cut, "cut")
    check(not probe.transition(Vector3.ZERO, Vector3.ONE, 0.02, 4.0, off, off).check_cut, "offscreen")
    var current_frame: Dictionary = probe.framing(camera, PackedVector3Array([Vector3.UP, Vector3.ZERO]))
    var inactive_frame: Dictionary = probe.framing(inactive_camera, PackedVector3Array([Vector3.UP, Vector3.ZERO]))
    check(current_frame.span_px > 0 and current_frame.camera_is_current, "active_camera_span")
    check(not inactive_frame.camera_is_current, "inactive_camera_flag")
    if failures == 0:
        print("STAGE_PROBE_PASS")
    quit(1 if failures else 0)
