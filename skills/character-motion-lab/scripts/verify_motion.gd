extends SceneTree
## Read-only GLB check for a motion_bake job. Run in an isolated project.
var model: Node
var skel: Skeleton3D
var player: AnimationPlayer
var data: Dictionary
var indices: Dictionary
var folder: String
var worst := 0.0
var worst_at := ""
var snapshot := false
var angular := 0.0

func _initialize() -> void:
    run.call_deferred()

func fail(reason: String) -> void:
    printerr("MOTION_FAIL ", reason)
    quit(1)

func canonical(label: String) -> String:
    return label.to_lower().replace(":", "").replace("_", "").replace(".", "")

func finite_components(value: Variant, count: int) -> bool:
    if not value is Array or value.size() != count:
        return false
    for component in value:
        if not (component is int or component is float) or not is_finite(float(component)):
            return false
    return true

func validate_report(raw: Variant) -> String:
    if not raw is Dictionary:
        return "motion.json must contain an object"
    if not raw.get("fps") is int and not raw.get("fps") is float:
        return "fps must be numeric"
    var fps := float(raw.fps)
    if not is_finite(fps) or fps <= 0.0:
        return "fps must be finite and positive"
    var roles: Variant = raw.get("roles", {})
    if not roles is Dictionary or roles.is_empty():
        return "roles must be a non-empty object"
    for key in roles:
        if not key is String or not roles[key] is String or roles[key].is_empty():
            return "role keys and bone names must be non-empty strings"
    var samples: Variant = raw.get("samples", null)
    if not samples is Array or samples.is_empty():
        return "samples must be a non-empty array"
    if samples.size() < 2:
        return "full motion verification requires at least two samples"
    var first: Variant = samples[0]
    if not first is Dictionary:
        return "sample 0 must be an object"
    var first_xyz: Variant = first.get("xyz", {})
    var first_wxyz: Variant = first.get("wxyz", {})
    if not first_xyz is Dictionary or not first_wxyz is Dictionary:
        return "sample 0 must contain xyz and wxyz objects"
    if first_xyz.is_empty() or first_xyz.size() != first_wxyz.size():
        return "sample 0 has empty or inconsistent pose coverage"
    var tracked: Array = first_xyz.keys()
    tracked.sort()
    for key in tracked:
        if not key is String or not roles.has(key) or not first_wxyz.has(key):
            return "sample 0 contains an unmapped or incomplete role: " + str(key)
    var recipe: Variant = raw.get("recipe", {})
    if not recipe is Dictionary:
        return "recipe must be an object"
    for tolerance_key in ["export_tolerance", "angle_tolerance_deg"]:
        var tolerance: Variant = recipe.get(tolerance_key, 0.001 if tolerance_key == "export_tolerance" else 0.25)
        if not (tolerance is int or tolerance is float) or not is_finite(float(tolerance)) or float(tolerance) < 0.0:
            return "invalid tolerance: " + tolerance_key
    var previous_frame := 0
    var previous_seconds := 0.0
    for index in samples.size():
        var sample: Variant = samples[index]
        if not sample is Dictionary:
            return "sample %d must be an object" % index
        var xyz: Variant = sample.get("xyz", {})
        var wxyz: Variant = sample.get("wxyz", {})
        if not xyz is Dictionary or not wxyz is Dictionary:
            return "sample %d must contain xyz and wxyz objects" % index
        var xyz_keys: Array = xyz.keys()
        var wxyz_keys: Array = wxyz.keys()
        xyz_keys.sort()
        wxyz_keys.sort()
        if xyz_keys != tracked or wxyz_keys != tracked:
            return "sample %d pose coverage differs from sample 0" % index
        var frame_value: Variant = sample.get("frame")
        if not (frame_value is int or frame_value is float) or not is_finite(float(frame_value)) \
                or float(frame_value) != floorf(float(frame_value)):
            return "sample %d frame must be an integer" % index
        var frame := int(frame_value)
        if index > 0 and frame != previous_frame + 1:
            return "frame sequence is incomplete at sample %d" % index
        if not sample.get("seconds") is int and not sample.get("seconds") is float:
            return "sample %d seconds must be numeric" % index
        var seconds := float(sample.seconds)
        if not is_finite(seconds):
            return "sample %d seconds is not finite" % index
        if index == 0:
            if absf(seconds) > 0.000001:
                return "first sample must start at 0 seconds"
        elif absf((seconds - previous_seconds) - 1.0 / fps) > maxf(0.000001, 0.0001 / fps):
            return "time sequence is incomplete at sample %d" % index
        for key in tracked:
            if not finite_components(xyz[key], 3) or not finite_components(wxyz[key], 4):
                return "invalid pose components at sample %d role %s" % [index, key]
            var q: Array = wxyz[key]
            var norm_squared := 0.0
            for component in q:
                norm_squared += float(component) * float(component)
            if norm_squared < 1e-12:
                return "zero quaternion at sample %d role %s" % [index, key]
        previous_frame = frame
        previous_seconds = seconds
    if samples.size() * tracked.size() <= 0:
        return "no pose comparisons would be performed"
    return ""

func run() -> void:
    var args := OS.get_cmdline_user_args()
    if args.is_empty():
        fail("Expected an absolute motion job folder")
        return
    folder = args[0]
    snapshot = args.has("--render")
    var parsed = JSON.parse_string(FileAccess.get_file_as_string(folder.path_join("motion.json")))
    var validation_error := validate_report(parsed)
    if not validation_error.is_empty():
        fail("Invalid motion.json: " + validation_error)
        return
    data = parsed
    var doc := GLTFDocument.new()
    var state := GLTFState.new()
    if doc.append_from_file(folder.path_join("motion.glb"), state) != OK:
        fail("GLB import")
        return
    model = doc.generate_scene(state, float(data.fps), false, false)
    if not model:
        fail("No generated scene")
        return
    root.add_child(model)
    var rigs := model.find_children("*", "Skeleton3D", true, false)
    var players := model.find_children("*", "AnimationPlayer", true, false)
    if rigs.size() != 1 or players.size() != 1:
        fail("Expected one skeleton and one player")
        return
    skel = rigs[0]
    player = players[0]
    for key in data.samples[0].xyz:
        for i in skel.get_bone_count():
            if canonical(skel.get_bone_name(i)) == canonical(data.roles[key]):
                if indices.has(key):
                    fail("Ambiguous bone " + str(key))
                    return
                indices[key] = i
        if not indices.has(key):
            fail("Unmapped bone " + str(key))
            return
    var clips := player.get_animation_list()
    clips.erase("RESET")
    if clips.size() != 1:
        fail("Expected one clip, got " + str(clips))
        return
    var clip := player.get_animation(clips[0])
    var duration := float(data.samples[-1].seconds)
    print("MOTION_ENGINE ", Engine.get_version_info().string, " TwoBoneIK3D=", ClassDB.class_exists("TwoBoneIK3D"),
          " bones=", skel.get_bone_count(), " clip=", clips[0], " length=", clip.length)
    if absf(clip.length-duration) > 0.001:
        fail("Duration changed. Expected " + str(duration))
        return
    player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
    player.play(clips[0])
    for sample in data.samples:
        player.seek(sample.seconds, true)
        for key in indices:
            var world := skel.global_transform * skel.get_bone_global_pose(indices[key])
            var point := world.origin
            var raw: Array = sample.wxyz[key]
            var ref_rot := Quaternion(Vector3.RIGHT, -PI/2) * Quaternion(raw[1], raw[2], raw[3], raw[0]).normalized()
            var diff := ref_rot.inverse() * world.basis.orthonormalized().get_rotation_quaternion()
            var deg := rad_to_deg(2.0 * atan2(Vector3(diff.x, diff.y, diff.z).length(), absf(diff.w)))
            if not is_finite(deg):
                fail("Non-finite rotation")
                return
            angular = maxf(angular, deg)
            var xyz: Array = sample.xyz[key]
            var ref := Vector3(xyz[0], xyz[2], -xyz[1])
            var error := point.distance_to(ref)
            if not is_finite(error):
                fail("Non-finite pose")
                return
            if error > worst:
                worst = error
                worst_at = "%s frame %d" % [key, int(sample.frame)]
    print("MOTION_RESULT samples=", data.samples.size(), " joints=", indices.size(),
          " max_position_error=", worst, " at ", worst_at)
    print("MOTION_ANGLE_DEG ", angular)
    if angular > float(data.recipe.get("angle_tolerance_deg", 0.25)):
        fail("Joint angle deviation exceeds tolerance")
        return
    if worst > float(data.recipe.get("export_tolerance", 0.001)):
        fail("Joint position deviation exceeds tolerance")
        return
    if snapshot:
        if DisplayServer.get_name() == "headless":
            fail("Rendering requires a display")
            return
        if not await capture():
            return
    print("MOTION_PASS")
    quit(0)

func capture() -> bool:
    var view := SubViewport.new()
    view.size = Vector2i(640, 640)
    view.own_world_3d = true
    view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    root.add_child(view)
    model.reparent(view, false)
    var camera := Camera3D.new()
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    camera.near = 0.01
    view.add_child(camera)
    camera.current = true
    var env := Environment.new()
    env.background_mode = Environment.BG_COLOR
    env.background_color = Color(0.19, 0.22, 0.26)
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color.WHITE
    env.ambient_light_energy = 0.55
    camera.environment = env
    var light := DirectionalLight3D.new()
    view.add_child(light)
    light.rotation_degrees = Vector3(-38, 45, 0)
    light.light_energy = 1.65
    var frames := [0, int(data.samples.size()/2.0), data.samples.size()-1]
    # Fit the entire sampled trajectory, including peaks between the three still frames.
    var first: Array = data.samples[0].xyz.Hips
    var bounds := AABB(Vector3(first[0], first[2], -first[1]), Vector3.ZERO)
    for sample in data.samples:
        for xyz in sample.xyz.values():
            bounds = bounds.expand(Vector3(xyz[0], xyz[2], -xyz[1]))
    var center := bounds.get_center()
    # Rest shoulder axis, including its sign, determines the target rig's front.
    var left := skel.get_bone_global_rest(indices["LeftArm"]).origin
    var right := skel.get_bone_global_rest(indices["RightArm"]).origin
    var front := (skel.global_basis * (left-right)).cross(Vector3.UP).normalized()
    if front.is_zero_approx():
        fail("No horizontal rest shoulder axis")
        return false
    var side := front.cross(Vector3.UP)
    var up := Vector3.UP
    camera.size = maxf(0.2, bounds.size.length()*1.42)
    for j in frames:
        player.seek(data.samples[j].seconds, true)
        for pair in [["front", front+0.12*up+0.25*side], ["side", 0.25*front+0.08*up+side]]:
            var direction: Vector3 = pair[1]
            camera.look_at_from_position(center+direction*camera.size*2, center, Vector3.UP)
            await RenderingServer.frame_post_draw
            var image := view.get_texture().get_image()
            var path := folder.path_join("%s_%04d.png" % [pair[0], int(data.samples[j].frame)])
            if image.save_png(path) != OK:
                fail("Cannot write " + path)
                return false
    if OS.get_cmdline_user_args().has("--sequence"):
        var sequence_path := OS.get_cmdline_user_args()[-1]
        if DirAccess.make_dir_absolute(sequence_path) != OK:
            fail("Use a new sequence folder")
            return false
        camera.look_at_from_position(center+(front+0.12*up+0.67*side)*camera.size*2, center, Vector3.UP)
        for j in data.samples.size():
            player.seek(data.samples[j].seconds, true)
            await RenderingServer.frame_post_draw
            var frame_image := view.get_texture().get_image()
            if frame_image.save_png(sequence_path.path_join("%06d.png" % j)) != OK:
                fail("Cannot write sequence")
                return false
    return true
