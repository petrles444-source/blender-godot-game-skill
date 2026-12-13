extends RefCounted
## Sample after skeleton_updated. Compare on a horizontal plane in Godot world space.
static func joint(rig: Skeleton3D, label: String) -> Vector3:
    var idx := rig.find_bone(label)
    if idx < 0:
        return Vector3.INF
    return rig.global_transform * rig.get_bone_global_pose(idx).origin

static func facing(rig: Skeleton3D, left_arm: String, right_arm: String, target: Vector3) -> Dictionary:
    var left := joint(rig, left_arm)
    var right := joint(rig, right_arm)
    if not left.is_finite() or not right.is_finite() or not target.is_finite():
        return {}
    var front := (left-right).cross(Vector3.UP)
    var to := target - (left+right)*0.5
    to.y = 0.0
    if front.is_zero_approx() or to.is_zero_approx():
        return {}
    var yaw := front.signed_angle_to(to, Vector3.UP)
    return {"yaw_delta_rad": yaw, "error_deg": absf(rad_to_deg(yaw)),
            "dot": front.normalized().dot(to.normalized())}

static func drift(rig: Skeleton3D, label: String, support: Node3D, initial_local: Vector3) -> float:
    var pos := joint(rig, label)
    if not pos.is_finite() or not initial_local.is_finite():
        return INF
    var delta := pos - support.to_global(initial_local)
    return delta.slide(support.global_basis.y.normalized()).length()
