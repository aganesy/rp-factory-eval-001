class_name AirState
extends MovementState
## Falls and steers a little. Also covers the way up of a jump.


func _name() -> StringName:
	return &"air"


func _can_start(motor: CharacterMotor, _command: EntityCommand) -> bool:
	return not motor.grounded


func _step(motor: CharacterMotor, command: EntityCommand, delta: float) -> bool:
	if motor.wants_jump() and motor.can_jump_late():
		motor.jump()
	var direction: Vector3 = motor.direction(command)
	# Keeps the speed of a sprint, but does not reach it from a standing jump.
	var speed: float = maxf(motor.settings.walk_speed, Vector2(motor.velocity.x, motor.velocity.z).length())
	if not direction.is_zero_approx():
		motor.steer(direction * speed, motor.settings.air_acceleration, delta)
	motor.turn_to(direction, delta)
	motor.fall(delta)
	return not motor.grounded
