extends GameTestCase
## Camera, its bindings and the playable test area.

const AREA: PackedScene = preload("res://demo/movement.tscn")


func after_each() -> void:
	for action: StringName in [&"look_left", &"look_right", &"look_up", &"look_down", &"move_forward"]:
		Input.action_release(action)


func test_follows_the_target_at_the_configured_distance_and_height() -> void:
	var target: Node3D = add(Node3D.new()) as Node3D
	var camera: OrbitCamera = make(target)
	await ticks(3)
	target.global_position = Vector3(5, 2, -3)
	await ticks(90)
	near(camera.global_position.distance_to(Vector3(5, 2 + camera.settings.height, -3)), 0.0, 0.02)
	near(camera.camera().global_position.distance_to(camera.global_position), camera.settings.distance, 0.05)


func test_stops_in_front_of_a_wall() -> void:
	var target: Node3D = add(Node3D.new()) as Node3D
	var wall: DemoBlock = DemoBlock.new()
	wall.size = Vector3(20, 20, 1)
	wall.position = Vector3(0, 0, 2.5)
	add(wall)
	var camera: OrbitCamera = make(target)
	camera.look = Vector2.ZERO
	camera.turn(Vector2.ZERO)
	await ticks(5)
	check(camera.camera().global_position.z < 2.0, "camera at %s" % camera.camera().global_position)
	check(camera.camera().global_position.z > 1.0, "camera at %s" % camera.camera().global_position)


func test_target_does_not_push_the_camera_forward() -> void:
	var body: StaticBody3D = StaticBody3D.new()
	var holder: CollisionShape3D = CollisionShape3D.new()
	holder.shape = SphereShape3D.new()
	holder.position = Vector3(0, 2.0, 2.5)  # In the way of the camera, like a cape or a large weapon.
	body.add_child(holder)
	add(body)
	var camera: OrbitCamera = make(body)
	await ticks(5)
	near(camera.camera().global_position.distance_to(camera.global_position), camera.settings.distance, 0.05)


func test_pitch_stays_in_its_limits_and_the_source_gets_the_view() -> void:
	var camera: OrbitCamera = make(add(Node3D.new()) as Node3D)
	var source: PlayerCommandSource = PlayerCommandSource.new()
	camera.source = source
	equal(source.look, camera.look)
	camera.turn(Vector2(1.0, 10.0))
	near(camera.look.y, camera.settings.highest_pitch)
	camera.turn(Vector2(0.0, -20.0))
	near(camera.look.y, camera.settings.lowest_pitch)
	near(camera.look.x, 1.0)
	equal(source.look, camera.look)


func test_stick_turns_the_view_and_can_be_inverted() -> void:
	var camera: OrbitCamera = make(add(Node3D.new()) as Node3D)
	await ticks(1)
	var before: Vector2 = camera.look
	Input.action_press(&"look_right")
	Input.action_press(&"look_up")
	await ticks(10)
	check(camera.look.x < before.x, "right turns to the right")
	check(camera.look.y > before.y, "up looks up")
	camera.settings.invert_y = true
	before = camera.look
	await ticks(5)
	check(camera.look.y < before.y, "inverted")


func test_look_has_keyboard_and_gamepad_bindings() -> void:
	PlayerCommandSource.add_missing_actions()
	for action: StringName in [&"look_left", &"look_right", &"look_up", &"look_down"]:
		var kinds: Array[String] = []
		for event: InputEvent in InputMap.action_get_events(action):
			kinds.append(event.get_class())
		check("InputEventKey" in kinds and "InputEventJoypadMotion" in kinds, "%s: %s" % [action, kinds])


func test_area_can_be_played() -> void:
	var area: Node = add(AREA.instantiate())
	var hero: CharacterBody3D = area.get_node("Hero") as CharacterBody3D
	await ticks(20)
	Input.action_press(&"move_forward")
	await ticks(150)
	near(hero.global_position.y, 2.0, 0.05, "on top of the steps")
	var camera: OrbitCamera = area.get_node("Camera") as OrbitCamera
	check(camera.global_position.distance_to(hero.global_position) < 3.0, "camera follows")


func make(target: Node3D) -> OrbitCamera:
	var camera: OrbitCamera = OrbitCamera.new()
	camera.settings = CameraSettings.new()
	camera.target = target
	add(camera)
	return camera
