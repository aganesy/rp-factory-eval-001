extends GameTestCase
## The third-person camera and its bindings.


func after_each() -> void:
	for action: StringName in [&"look_left", &"look_right", &"look_up", &"look_down"]:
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


func test_turning_and_following_do_not_depend_on_the_frame_rate() -> void:
	var results: Array[Vector2] = []
	for frames: int in [6, 60]:
		var target: Node3D = add(Node3D.new()) as Node3D
		var camera: OrbitCamera = make(target)
		await ticks(3)
		camera.set_process(false)
		target.global_position.x = 4.0
		target.reset_physics_interpolation()
		Input.action_press(&"look_right")
		for i: int in frames:
			camera._process(0.2 / frames)
		Input.action_release(&"look_right")
		results.append(Vector2(camera.look.x, camera.global_position.x))
	check(results[0].x < -0.1 and results[0].y > 0.5 and results[0].y < 3.99, "nothing to compare: %s" % results[0])
	near(results[0].distance_to(results[1]), 0.0, 0.001, "%s and %s" % results)


func test_mouse_does_not_turn_the_view_while_it_is_free() -> void:
	# A game without a display cannot capture the mouse, so the other case needs a window.
	var camera: OrbitCamera = make(add(Node3D.new()) as Node3D)
	var motion: InputEventMouseMotion = InputEventMouseMotion.new()
	motion.screen_relative = Vector2(100, 0)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	camera._unhandled_input(motion)
	equal(camera.look.x, 0.0)


func test_new_target_is_shown_at_once() -> void:
	var camera: OrbitCamera = make(add(Node3D.new()) as Node3D)
	await ticks(3)
	var other: Node3D = add(Node3D.new()) as Node3D
	other.position = Vector3(50, 0, 0)
	other.reset_physics_interpolation()
	camera.target = other
	camera._process(0.001)
	near(camera.global_position.x, 50.0)


func test_changed_settings_apply() -> void:
	var wall: DemoBlock = DemoBlock.new()
	wall.size = Vector3(20, 20, 1)
	wall.position = Vector3(0, 0, 2.5)
	wall.collision_layer = 2
	add(wall)
	var camera: OrbitCamera = make(add(Node3D.new()) as Node3D)
	camera.turn(Vector2(0, 0.0 - camera.look.y))
	camera.settings = camera.settings.duplicate() as CameraSettings
	camera.settings.field_of_view = 50.0
	camera.settings.collision_mask = 1
	camera.apply_settings()
	await ticks(5)
	equal(camera.camera().fov, 50.0)
	check(camera.camera().global_position.z > 3.0, "a wall on another layer stops it")
	camera.settings.collision_mask = 2
	camera.apply_settings()
	await ticks(5)
	check(camera.camera().global_position.z < 2.0, "the wall does not stop it")


func test_look_has_keyboard_and_gamepad_bindings() -> void:
	PlayerCommandSource.add_missing_actions()
	for action: StringName in [&"look_left", &"look_right", &"look_up", &"look_down"]:
		var kinds: Array[String] = []
		for event: InputEvent in InputMap.action_get_events(action):
			kinds.append(event.get_class())
		check("InputEventKey" in kinds and "InputEventJoypadMotion" in kinds, "%s: %s" % [action, kinds])


func make(target: Node3D) -> OrbitCamera:
	var camera: OrbitCamera = OrbitCamera.new()
	camera.settings = CameraSettings.new()
	camera.target = target
	add(camera)
	return camera
