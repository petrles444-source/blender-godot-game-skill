extends RefCounted
## Pure measurements in Godot world space. Invoke on an active scene in a physics tick.

static func facing(origin: Vector3, front: Vector3, target: Vector3) -> Dictionary:
    var direction := target - origin
    direction.y = 0.0
    front.y = 0.0
    if not front.is_finite() or not direction.is_finite() or front.is_zero_approx() or direction.is_zero_approx():
        return {"error": "undefined_horizontal_direction"}
    var yaw := front.signed_angle_to(direction, Vector3.UP)
    return {"yaw_rad": yaw, "error_deg": absf(rad_to_deg(yaw)), "distance_xz": direction.length()}


static func contact(world: World3D, sole: Vector3, mask: int, skip: Array[RID], reach := 1.0,
        expected_support: CollisionObject3D = null) -> Dictionary:
    if world == null or not sole.is_finite() or not is_finite(reach) or reach <= 0.0 or mask == 0:
        return {"error": "bad_ground_query"}
    var offset := Vector3.UP * reach
    var ray_from := sole + offset
    var ray_to := sole - offset
    var ray := PhysicsRayQueryParameters3D.create(ray_from, ray_to, mask, skip)
    var hit := world.direct_space_state.intersect_ray(ray)
    if hit.is_empty():
        return {"error": "no_ground"}
    var normal: Vector3 = hit.normal
    var collider: Object = hit.collider
    var result := {"gap_y": sole.y - hit.position.y, "surface_y": hit.position.y,
            "slope_deg": rad_to_deg(normal.angle_to(Vector3.UP)), "collider": str(collider),
            "collider_path": str(collider.get_path()) if collider is Node else "",
            "ray_from": [ray_from.x, ray_from.y, ray_from.z],
            "ray_to": [ray_to.x, ray_to.y, ray_to.z],
            "hit_position": [hit.position.x, hit.position.y, hit.position.z]}
    if expected_support != null:
        result["expected_support"] = str(expected_support.get_path())
        result["support_matches"] = hit.collider == expected_support
    return result


static func shot(camera: Camera3D, point: Vector3, mask: int, skip: Array[RID]) -> Dictionary:
    if not is_instance_valid(camera) or not camera.is_inside_tree() or not point.is_finite():
        return {"error": "bad_camera_or_marker"}
    if camera.is_position_behind(point) or not camera.is_position_in_frustum(point):
        return {"in_frame": false}
    var pixel := camera.unproject_position(point)
    var start := camera.project_ray_origin(pixel)
    var result := {"in_frame": true, "pixel": [pixel.x, pixel.y], "camera_path": str(camera.get_path()),
            "camera_is_current": camera.get_viewport().get_camera_3d() == camera,
            "viewport_path": str(camera.get_viewport().get_path()),
            "viewport_size": [camera.get_viewport().size.x, camera.get_viewport().size.y]}
    if mask != 0 and not start.is_equal_approx(point):
        var ray := PhysicsRayQueryParameters3D.create(start, point, mask, skip)
        ray.hit_from_inside = true
        var hit := camera.get_world_3d().direct_space_state.intersect_ray(ray)
        result["blocked"] = not hit.is_empty()
        if not hit.is_empty():
            result["blocker"] = str(hit.collider)
    return result


static func transition(previous: Vector3, current: Vector3, seconds: float, speed_limit: float,
        before: Dictionary, after: Dictionary) -> Dictionary:
    if not previous.is_finite() or not current.is_finite() or not is_finite(seconds) or seconds <= 0.0 or not is_finite(speed_limit) or speed_limit < 0:
        return {"error": "bad_interval"}
    if not before.has("in_frame") or not after.has("in_frame"):
        return {"error": "missing_projection"}
    var speed := previous.distance_to(current) / seconds
    var visible_risk: bool = before.in_frame or after.in_frame
    return {"speed": speed, "over_limit": speed > speed_limit,
            "check_cut": speed > speed_limit and visible_risk}


static func framing(camera: Camera3D, markers: PackedVector3Array) -> Dictionary:
    if markers.size() < 2 or not is_instance_valid(camera) or not camera.is_inside_tree():
        return {"error": "need_active_camera_and_markers"}
    var rect := Rect2()
    var first := true
    for point in markers:
        if not point.is_finite() or not camera.is_position_in_frustum(point):
            return {"error": "clipped_or_invalid"}
        var pixel := camera.unproject_position(point)
        rect = Rect2(pixel, Vector2.ZERO) if first else rect.expand(pixel)
        first = false
    return {"width_px": rect.size.x, "height_px": rect.size.y,
            "span_px": ceilf(maxf(rect.size.x, rect.size.y)),
            "camera_path": str(camera.get_path()),
            "camera_is_current": camera.get_viewport().get_camera_3d() == camera,
            "viewport_path": str(camera.get_viewport().get_path()),
            "viewport_size": [camera.get_viewport().size.x, camera.get_viewport().size.y]}
