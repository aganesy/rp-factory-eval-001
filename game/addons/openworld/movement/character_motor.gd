class_name CharacterMotor
extends SimEntity
## Moves the [CharacterBody3D] that is its parent. Runs exactly one [MovementState] per tick.
##
## Climbing, gliding and others join with [method add_state]. Events: [code]state_changed[/code] with
## [code]from[/code] and [code]to[/code], [code]jumped[/code], and [code]landed[/code] with [code]speed[/code].
## Give the body a shape with a flat bottom, such as a cylinder. A capsule slides off the edges of steps.

const LONG_AGO: float = 1000.0

@export var settings: MovementSettings = MovementSettings.new()
## Limits sprinting, climbing and others. Without one they cost nothing.
@export var stamina: Stamina

## Speed and direction of the body in the world.
var velocity: Vector3 = Vector3.ZERO
## Direction that the character faces, in radians around the vertical axis. Zero looks along -Z.
var heading: float = 0.0
## True while the character stands on ground that is not too steep.
var grounded: bool = false
## Name of the current state.
var state: StringName = &""
## Seconds since the last change of the state.
var time_in_state: float = 0.0

var _states: Dictionary[StringName, MovementState] = {}
var _held: int = 0
var _pressed: int = 0
## Seconds since the last press of jump and since the character stood on the ground.
var _since_jump_press: float = LONG_AGO
var _since_ground: float = LONG_AGO


func _init() -> void:
	add_state(GroundState.new())
	add_state(AirState.new())


## Adds a way to move, or replaces the one with the same name.
func add_state(added: MovementState) -> void:
	_states[added._name()] = added


func find_state(state_name: StringName) -> MovementState:
	return _states.get(state_name)


func body() -> CharacterBody3D:
	return get_parent() as CharacterBody3D


## Whether the character can start something else. Fighters override this, because an attack holds them.
func is_free() -> bool:
	return true


## True in the one tick in which a button goes down.
func just_pressed(action: EntityCommand.Action) -> bool:
	return _pressed & action != 0


## Direction of the command on the ground, seen from the view of the player. Its length is at most 1.
func direction(command: EntityCommand) -> Vector3:
	return Vector3(command.move.x, 0.0, command.move.y).rotated(Vector3.UP, command.look.x)


## True after a press of jump that no state has used yet.
func wants_jump() -> bool:
	return _since_jump_press <= settings.early_jump_time


## True for a moment after the character has left the ground without a jump.
func can_jump_late() -> bool:
	return _since_ground <= settings.late_jump_time


## Marks the press of jump as used, so nothing else reacts to it.
func use_jump() -> void:
	_since_jump_press = LONG_AGO
	_pressed &= ~EntityCommand.Action.JUMP


func jump() -> void:
	use_jump()
	_since_ground = LONG_AGO
	grounded = false
	velocity.y = sqrt(2.0 * settings.gravity * settings.jump_height)
	happened.emit(&"jumped", {})


## Changes the horizontal velocity toward [param target].
func steer(target: Vector3, acceleration: float, delta: float) -> void:
	var flat: Vector3 = Vector3(velocity.x, 0.0, velocity.z).move_toward(target, acceleration * delta)
	velocity.x = flat.x
	velocity.z = flat.z


func turn_to(toward: Vector3, delta: float) -> void:
	if not toward.is_zero_approx():
		heading = rotate_toward(heading, atan2(-toward.x, -toward.z), settings.turn_speed * delta)


## Moves along the ground, over steps and down slopes.
func walk(delta: float) -> void:
	velocity.y = 0.0
	var climbed: bool = _climb_step(delta)
	move(delta, true)
	# Right at the edge of a step the engine does not always find the ground.
	grounded = grounded or climbed


## Moves through the air under gravity.
func fall(delta: float) -> void:
	# Half of the change before and half after the move gives the exact height of a jump at any tick rate.
	var change: float = settings.gravity * delta * 0.5
	velocity.y = maxf(velocity.y - change, -settings.max_fall_speed)
	move(delta, false)
	if not grounded:
		velocity.y = maxf(velocity.y - change, -settings.max_fall_speed)


## Moves the body by [member velocity] and slides along what it hits. With [param stick] it stays on ground
## that falls away by up to the height of a step.
func move(delta: float, stick: bool) -> void:
	var moved: CharacterBody3D = body()
	moved.floor_max_angle = settings.max_slope
	moved.floor_snap_length = settings.step_height if stick else 0.0
	# move_and_slide takes the length of the tick from the engine. This keeps manual ticks right.
	var engine_delta: float = (moved.get_physics_process_delta_time() if Engine.is_in_physics_frame()
			else moved.get_process_delta_time())
	var ratio: float = delta / engine_delta if engine_delta > 0.0 else 1.0
	moved.velocity = velocity * ratio
	var speed: float = -velocity.y
	moved.move_and_slide()
	if stick:
		# The body forgets that it stood on the ground when a saved game is loaded.
		moved.apply_floor_snap()
	velocity = moved.velocity / ratio
	var was_grounded: bool = grounded
	# On the way up, a jump can touch a slope without landing on it.
	grounded = moved.is_on_floor() and (stick or velocity.y <= 0.01)
	if grounded:
		velocity.y = 0.0
		if not was_grounded:
			happened.emit(&"landed", {"speed": speed})


func _step(command: EntityCommand, delta: float) -> void:
	_pressed = command.actions & ~_held
	_held = command.actions
	_since_jump_press = 0.0 if just_pressed(EntityCommand.Action.JUMP) else minf(_since_jump_press + delta, LONG_AGO)
	_since_ground = 0.0 if grounded else minf(_since_ground + delta, LONG_AGO)
	time_in_state = minf(time_in_state + delta, LONG_AGO)
	_choose_state(command, _states.get(state))
	var current: MovementState = _states.get(state)
	if current and not current._step(self, command, delta):
		_choose_state(command, null)
	if stamina:
		stamina.advance(delta)
	body().rotation.y = heading


## Changes to the best state that can start. It must be better than [param current], if there is one.
func _choose_state(command: EntityCommand, current: MovementState) -> void:
	var best: MovementState = current
	for candidate: MovementState in _states.values():
		if (best == null or candidate._priority() > best._priority()) and candidate._can_start(self, command):
			best = candidate
	var previous: StringName = state
	if best == null or best._name() == previous:
		return
	if _states.has(previous):
		_states[previous]._exit(self, best._name())
	state = best._name()
	time_in_state = 0.0
	best._enter(self, previous)
	happened.emit(&"state_changed", {"from": String(previous), "to": String(state)})


## Lifts the body onto a low step in its way. [CharacterBody3D] by itself only walks up slopes.
func _climb_step(delta: float) -> bool:
	var motion: Vector3 = Vector3(velocity.x, 0.0, velocity.z) * delta
	var moved: CharacterBody3D = body()
	var from: Transform3D = moved.global_transform
	var hit: KinematicCollision3D = KinematicCollision3D.new()
	if motion.is_zero_approx() or not moved.test_move(from, motion, hit) or hit.get_angle() <= settings.max_slope:
		return false
	var up: Vector3 = Vector3.UP * settings.step_height
	if moved.test_move(from, up, hit):
		up = hit.get_travel()
	# Look at least a few centimeters ahead, so that slow steps find the top as well.
	var ahead: Vector3 = motion.normalized() * maxf(motion.length(), 0.05)
	var above: Transform3D = from.translated(up)
	if moved.test_move(above, ahead) or not moved.test_move(above.translated(ahead), -up, hit):
		return false
	if hit.get_angle() > settings.max_slope:
		return false
	# Slightly higher than the step, or the body would catch on its edge.
	moved.global_position.y += minf(up.y + hit.get_travel().y + 0.01, up.y)
	return true


func _export_state() -> Dictionary:
	var at: Vector3 = body().global_position
	var states: Dictionary = {}
	for state_name: StringName in _states:
		states[String(state_name)] = _states[state_name]._export_state()
	return {
		"position": [at.x, at.y, at.z], "velocity": [velocity.x, velocity.y, velocity.z], "heading": heading,
		"grounded": grounded, "state": String(state), "states": states, "held": _held,
		"since_jump_press": _since_jump_press, "since_ground": _since_ground, "time_in_state": time_in_state,
		"stamina": stamina.export_state() if stamina else {},
	}


func _restore_state(data: Dictionary) -> void:
	var at: Array = data["position"]
	var speed: Array = data["velocity"]
	velocity = Vector3(speed[0], speed[1], speed[2])
	heading = data["heading"]
	grounded = data["grounded"]
	state = StringName(data["state"])
	_held = int(data["held"])
	_since_jump_press = data["since_jump_press"]
	_since_ground = data["since_ground"]
	time_in_state = data["time_in_state"]
	if stamina and data["stamina"]:
		stamina.restore_state(data["stamina"])
	for state_name: String in data["states"]:
		if _states.has(StringName(state_name)):
			_states[StringName(state_name)]._restore_state(data["states"][state_name])
	var moved: CharacterBody3D = body()
	moved.global_position = Vector3(at[0], at[1], at[2])
	moved.rotation.y = heading
	moved.reset_physics_interpolation()
