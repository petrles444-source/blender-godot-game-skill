extends SceneTree
## Build a standalone metric graybox. X width, Y up, entry in +Z wall.
var room := Node3D.new()
var paint := StandardMaterial3D.new()
var ground := StandardMaterial3D.new()


func add_part(parent: Node, child: Node, label: String) -> void:
    child.name = label
    parent.add_child(child)
    child.owner = room


func block(label: String, size: Vector3, pos: Vector3, material: Material) -> void:
    var body := StaticBody3D.new()
    add_part(room, body, label)
    body.position = pos
    var visual := MeshInstance3D.new()
    var mesh := BoxMesh.new()
    mesh.size = size
    mesh.material = material
    visual.mesh = mesh
    add_part(body, visual, "Visual")
    var shape := BoxShape3D.new()
    shape.size = size
    var collider := CollisionShape3D.new()
    collider.shape = shape
    add_part(body, collider, "Collision")


func marker(label: String, pos: Vector3, yaw := 0.0) -> void:
    var anchor := Marker3D.new()
    add_part(room, anchor, label)
    anchor.position = pos
    anchor.rotation.y = yaw


func _initialize() -> void:
    build.call_deferred()


func build() -> void:
    root.add_child(room)
    room.name = "RoomPrototype"
    var args := OS.get_cmdline_user_args()
    if args.size() != 6:
        printerr("Expected absolute new.tscn width depth height door_width door_height")
        quit(1)
        return
    var path := args[0]
    if not path.is_absolute_path() or not path.ends_with(".tscn") or FileAccess.file_exists(path):
        printerr("Choose a new absolute scene path")
        quit(1)
        return
    for i in range(1, 6):
        if not args[i].is_valid_float() or not is_finite(args[i].to_float()) or args[i].to_float() <= 0.0:
            printerr("Invalid dimension")
            quit(1)
            return
    var w := args[1].to_float()
    var d := args[2].to_float()
    var h := args[3].to_float()
    var dw := args[4].to_float()
    var dh := args[5].to_float()
    if dw >= w - 0.1 or dh >= h - 0.05 or minf(w, d) < 2.0 or dh < 1.8:
        printerr("Check room and door clearance")
        quit(1)
        return
    var t := 0.15
    paint.albedo_color = Color(0.52, 0.57, 0.62)
    ground.albedo_color = Color(0.24, 0.29, 0.33)
    block("Floor", Vector3(w+2*t,t,d+2*t), Vector3(0,-t/2,0), ground)
    block("Ceiling", Vector3(w+2*t,t,d+2*t), Vector3(0,h+t/2,0), paint)
    block("Back", Vector3(w,h,t), Vector3(0,h/2,-(d+t)/2), paint)
    for sign_x in [-1.0, 1.0]:
        var side := "Left" if sign_x < 0 else "Right"
        block(side, Vector3(t,h,d+2*t), Vector3(sign_x*(w+t)/2,h/2,0), paint)
        block("Entry"+side, Vector3((w-dw)/2,h,t), Vector3(sign_x*(w+dw)/4,h/2,(d+t)/2), paint)
    block("Lintel", Vector3(dw,h-dh,t), Vector3(0,(h+dh)/2,(d+t)/2), paint)
    marker("Entry", Vector3(0,0,d/2))
    marker("ActorA", Vector3(0,0,minf(d/4,1.1)))
    marker("ActorB", Vector3(0,0,-minf(d/4,1.1)), PI)
    marker("CameraMark", Vector3(-w*0.4,1.55,d*0.3))
    var lamp := OmniLight3D.new()
    add_part(room, lamp, "PreviewLight")
    lamp.position = Vector3(0,h-0.18,0)
    lamp.omni_range = Vector3(w,h,d).length()
    lamp.light_energy = 3.0
    var packed := PackedScene.new()
    if packed.pack(room) != OK or ResourceSaver.save(packed, path) != OK:
        printerr("Cannot save scene")
        quit(1)
        return
    room.free()
    var saved := ResourceLoader.load(path, "PackedScene", ResourceLoader.CACHE_MODE_IGNORE) as PackedScene
    if not saved:
        quit(1)
        return
    var instance := saved.instantiate()
    root.add_child(instance)
    await physics_frame
    await physics_frame
    var space := root.world_3d.direct_space_state
    var mid := Vector3(0,dh/2,d/2)
    var side_point := mid + Vector3.RIGHT*(w+dw)/4
    var entry_hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(mid+Vector3.BACK*0.4,mid+Vector3.FORWARD*0.4))
    var wall_hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(side_point+Vector3.BACK*0.4,side_point+Vector3.FORWARD*0.4))
    var foot_hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3.UP,Vector3.DOWN))
    if not entry_hit.is_empty() or wall_hit.is_empty() or foot_hit.is_empty() or absf(foot_hit.position.y)>0.001:
        printerr("Check saved collision geometry")
        quit(1)
        return
    print("ROOM_PASS ", path)
    quit(0)
