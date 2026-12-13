extends SceneTree
var rig: Skeleton3D
var goal: Marker3D
var pole: Marker3D
var reached := Vector3.INF
var elbow := Vector3.INF

func _initialize() -> void:
    test.call_deferred()

func sample() -> void:
    reached = rig.global_transform * rig.get_bone_global_pose(2).origin
    elbow = rig.global_transform * rig.get_bone_global_pose(1).origin

func test() -> void:
    var helper = load(get_script().resource_path.get_base_dir().path_join("limb_ik.gd"))
    rig = Skeleton3D.new()
    root.add_child(rig)
    rig.position = Vector3(3, 0, -2)
    rig.rotate_y(0.35)
    var names := PackedStringArray(["Root", "Middle", "End"])
    for i in 3:
        rig.add_bone(names[i])
        if i > 0:
            rig.set_bone_parent(i, i-1)
            rig.set_bone_rest(i, Transform3D(Basis.IDENTITY, Vector3.UP))
    rig.reset_bone_poses()
    goal = Marker3D.new()
    pole = Marker3D.new()
    root.add_child(goal)
    root.add_child(pole)
    goal.position = rig.position + Vector3(1.2, 0, 0)
    pole.position = rig.position + Vector3.UP
    var joint = helper.attach(rig, names, goal, pole)
    if not joint or helper.attach(rig, names, goal, pole) != null:
        printerr("Setup or duplicate check failed")
        quit(1)
        return
    rig.skeleton_updated.connect(sample)
    for sign_value in [1.0, -1.0]:
        pole.position = rig.position + Vector3.UP * sign_value
        reached = Vector3.INF
        for i in 4:
            await process_frame
        print("IK goal error=", reached.distance_to(goal.position), " elbow=", elbow)
        if not reached.is_finite() or reached.distance_to(goal.position) > 0.0001 or elbow.y*sign_value <= 0:
            quit(1)
            return
    var probe = load(get_script().resource_path.get_base_dir().path_join("pose_probe.gd"))
    var actor := Skeleton3D.new()
    root.add_child(actor)
    actor.position = Vector3(3, 5, -2)
    actor.rotate_y(0.82)
    actor.scale = Vector3.ONE * 1.8
    for direction in [-1, 1]:
        actor.add_bone("L" if direction < 0 else "R")
        actor.set_bone_rest(actor.get_bone_count()-1, Transform3D(Basis.IDENTITY, Vector3(0,1,direction)))
    actor.reset_bone_poses()
    var angles := [0.0, 90.0, 180.0]
    for i in 3:
        var target := actor.to_global(Vector3.RIGHT.rotated(Vector3.UP, deg_to_rad(angles[i])))
        var info: Dictionary = probe.facing(actor, "L", "R", target)
        if info.is_empty() or absf(info.error_deg-angles[i]) > 0.001 or (i == 1 and info.yaw_delta_rad < 0):
            printerr("Bad shoulder direction ", info)
            quit(1)
            return
    var deck := Node3D.new()
    root.add_child(deck)
    var anchor := deck.to_local(probe.joint(actor, "L"))
    deck.position.x += 3
    actor.position.x += 3
    if probe.drift(actor, "L", deck, anchor) > 0.00001:
        quit(1)
        return
    actor.position.x += 0.1
    if absf(probe.drift(actor, "L", deck, anchor)-0.1) > 0.00001:
        quit(1)
        return
    print("POSE_PROBE_PASS")
    print("GODOT_IK_PASS")
    quit(0)
