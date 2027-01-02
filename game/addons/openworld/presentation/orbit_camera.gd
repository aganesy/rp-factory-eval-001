class_name OrbitCamera
extends Node3D
## Third-person camera. Follows [member target], turns with mouse, right stick or arrow keys and stays in
## front of walls. Gives its direction to [member source], so that commands are relative to the view.

@export var settings: CameraSettings = CameraSettings.new()
@export var target: Node3D:
	set(value):
		target = value
		_placed = false

var source: PlayerCommandSource:
	set(value):
		source = value
		if source:
			source.look = look
## Yaw in x and pitch in y, in radians.
var look: Vector2 = Vector2(0.0, deg_to_rad(-15.0))

var _arm: SpringArm3D = SpringArm3D.new()
var _camera: Camera3D = Camera3D.new()
var _placed: bool = false


func _ready() -> void:
	PlayerCommandSource.add_missing_actions()
	# It moves in every frame by itself.
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	top_level = true
	add_child(_arm)
	_arm.add_child(_camera)
	_arm.shape = SphereShape3D.new()
	_arm.margin = 0.01
	apply_settings()
	turn(Vector2.ZERO)


func camera() -> Camera3D:
	return _camera


func turn(by: Vector2) -> void:
	look.x = wrapf(look.x + by.x, -PI, PI)
	look.y = clampf(look.y + by.y, settings.lowest_pitch, settings.highest_pitch)
	rotation = Vector3(look.y, look.x, 0.0)
	if source:
		source.look = look


## Call this after a change of [member settings] during the game.
func apply_settings() -> void:
	(_arm.shape as SphereShape3D).radius = settings.radius
	_arm.spring_length = settings.distance
	_arm.collision_mask = settings.collision_mask
	_camera.fov = settings.field_of_view


func _unhandled_input(event: InputEvent) -> void:
	var motion: InputEventMouseMotion = event as InputEventMouseMotion
	if motion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_turn_by_input(-motion.screen_relative * settings.mouse_sensitivity)


func _process(delta: float) -> void:
	var stick: Vector2 = Input.get_vector(&"look_left", &"look_right", &"look_up", &"look_down")
	if stick != Vector2.ZERO:
		_turn_by_input(-stick * settings.stick_speed * delta)
	if is_instance_valid(target):
		_follow(delta)


func _turn_by_input(by: Vector2) -> void:
	turn(Vector2(by.x, -by.y if settings.invert_y else by.y))


func _follow(delta: float) -> void:
	var goal: Vector3 = target.get_global_transform_interpolated().origin + Vector3.UP * settings.height
	if not _placed or settings.follow_speed <= 0.0:
		global_position = goal
		_placed = true
		if target is CollisionObject3D:
			_arm.clear_excluded_objects()
			_arm.add_excluded_object((target as CollisionObject3D).get_rid())
	else:
		# The same path at any frame rate.
		global_position = global_position.lerp(goal, 1.0 - exp(-settings.follow_speed * delta))
