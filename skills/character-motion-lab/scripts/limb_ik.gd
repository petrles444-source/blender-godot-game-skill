extends RefCounted
## Godot 4.6+. Call after the skeleton and both markers have entered the tree.
## Markers are external goals, never children of the driven limb.
static func attach(rig: Skeleton3D, names: PackedStringArray, goal: Node3D, pole: Node3D, weight := 1.0) -> TwoBoneIK3D:
    if names.size() != 3 or not is_instance_valid(rig) or not is_instance_valid(goal) or not is_instance_valid(pole):
        return null
    if not rig.is_inside_tree() or not goal.is_inside_tree() or not pole.is_inside_tree():
        return null
    if rig.get_tree() != goal.get_tree() or rig.get_tree() != pole.get_tree():
        return null
    var ids := PackedInt32Array()
    for label in names:
        var bone := rig.find_bone(label)
        if bone < 0 or (not ids.is_empty() and rig.get_bone_parent(bone) != ids[-1]):
            return null
        ids.append(bone)
    var a := rig.global_transform * rig.get_bone_global_pose(ids[0]).origin
    var axis := goal.global_position-a
    if not axis.is_finite() or not pole.global_position.is_finite() or not is_finite(weight):
        return null
    if axis.is_zero_approx() or axis.normalized().cross(pole.global_position-a).length() < 0.00001:
        return null
    var tag := "MotionIK_" + str(ids[0])
    if rig.has_node(NodePath(tag)):
        return null
    var solver := TwoBoneIK3D.new()
    solver.name = tag
    solver.active = false
    rig.add_child(solver)
    solver.set_setting_count(1)
    solver.set_root_bone(0, ids[0])
    solver.set_middle_bone(0, ids[1])
    solver.set_end_bone(0, ids[2])
    solver.set_extend_end_bone(0, false)
    solver.set_target_node(0, solver.get_path_to(goal))
    solver.set_pole_node(0, solver.get_path_to(pole))
    solver.influence = clampf(weight, 0.0, 1.0)
    solver.active = true
    return solver
