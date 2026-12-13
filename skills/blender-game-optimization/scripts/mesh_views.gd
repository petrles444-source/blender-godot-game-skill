extends SceneTree

var models: Array[Node3D] = []
var view: SubViewport

func _initialize() -> void:
    test.call_deferred()

func test() -> void:
    var args := OS.get_cmdline_user_args()
    var folder := args[0]
    var pixels := int(args[1])
    var review_px := int(args[2]) if args.size() > 2 else 0
    var tile := maxi(128, review_px + 32)
    var sheet := Image.create_empty(tile*4, tile*4, false, Image.FORMAT_RGBA8) if review_px > 0 else null
    if sheet:
        sheet.fill(Color8(72,79,87))
        for row in 4:
            for col in 4:
                var shade := Color8(205,211,217) if (row+col/2)%2 == 0 else Color8(43,50,59)
                sheet.fill_rect(Rect2i(col*tile+1,row*tile+1,tile-2,tile-2),shade)
    view = SubViewport.new()
    view.size = Vector2i(pixels,pixels)
    view.own_world_3d = true
    view.transparent_bg = true
    view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    root.add_child(view)
    var bounds := AABB()
    var first := true
    for label in ["control", "trial"]:
        var doc := GLTFDocument.new()
        var state := GLTFState.new()
        if doc.append_from_file(folder.path_join(label+".glb"), state) != OK:
            quit(1)
            return
        var model := doc.generate_scene(state, 30, false, false) as Node3D
        if not model:
            quit(1)
            return
        view.add_child(model)
        models.append(model)
        model.hide()
        var tris := 0
        for node in model.find_children("*", "MeshInstance3D", true, false):
            var obj := node as MeshInstance3D
            if not obj.mesh:
                continue
            if label == "control":
                var box := obj.global_transform * obj.get_aabb()
                bounds = box if first else bounds.merge(box)
                first = false
            for i in obj.mesh.get_surface_count():
                tris += obj.mesh.surface_get_arrays(i)[Mesh.ARRAY_INDEX].size() / 3
        print("MEASURE ",label," ",tris)
    if first or bounds.size.length() <= 0:
        quit(1)
        return
    var camera := Camera3D.new()
    view.add_child(camera)
    camera.current = true
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    var radius := bounds.size.length()
    camera.near = radius*0.002
    camera.far = radius*6
    var env := Environment.new()
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color.WHITE
    env.ambient_light_energy = 0.58
    if args.size() > 3 and args[3] == "1":
        env.background_mode = Environment.BG_SKY
        env.sky = Sky.new()
        var sky := ProceduralSkyMaterial.new()
        sky.sky_top_color = Color(0.35,0.44,0.60)
        sky.sky_horizon_color = Color(0.99,0.99,0.99)
        sky.ground_horizon_color = Color(0.88,0.88,0.88)
        sky.ground_bottom_color = Color(0.12,0.13,0.14)
        env.sky.sky_material = sky
        env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
    camera.environment = env
    for wait_index in 6:
        await RenderingServer.frame_post_draw
    var key := DirectionalLight3D.new()
    view.add_child(key)
    key.rotation_degrees = Vector3(-41,-32,0)
    key.light_energy = 1.3
    for j in 8:
        var dir: Vector3 = [Vector3.RIGHT,Vector3.LEFT,Vector3.BACK,Vector3.FORWARD,Vector3.UP,
            Vector3.DOWN,Vector3(1,0.55,0.7),Vector3(-1,0.3,-1)][j]
        var center := bounds.get_center()
        camera.look_at_from_position(center+dir.normalized()*radius*2.0,center,
            Vector3.BACK if j in [4,5] else Vector3.UP)
        var projected := camera.global_transform.affine_inverse() * bounds
        camera.size = maxf(projected.size.x,projected.size.y)*1.07
        view.size = Vector2i(pixels,pixels)
        var span := 0
        for i in 2:
            models[1-i].hide()
            models[i].show()
            await RenderingServer.frame_post_draw
            var image := view.get_texture().get_image()
            if i == 0 and review_px > 0:
                var used := image.get_used_rect()
                span = maxi(used.size.x, used.size.y)
            if image.save_png(folder.path_join("v%d_%d.png" % [j,i])) != OK:
                quit(1)
                return
        if sheet:
            if span == 0:
                quit(1)
                return
            # Re-render at the intended screen coverage. Keep the same camera for both assets.
            view.size = Vector2i(tile,tile)
            camera.size *= float(span)*tile/(float(pixels)*review_px)
            for i in 2:
                models[1-i].hide()
                models[i].show()
                await RenderingServer.frame_post_draw
                var shot := view.get_texture().get_image()
                shot.convert(Image.FORMAT_RGBA8)
                var origin := Vector2i((2*(j%2)+i)*tile, (j/2)*tile)
                sheet.blend_rect(shot,Rect2i(0,0,tile,tile),origin)
                if shot.save_png(folder.path_join("screen%d_%d.png" % [j,i])) != OK:
                    quit(1)
                    return
    if sheet and sheet.save_png(folder.path_join("review.png")) != OK:
        quit(1)
        return
    print("MESH_VIEWS_PASS")
    quit(0)
