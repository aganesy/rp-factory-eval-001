class_name GroundState
extends MovementState
## Stands, walks, sprints and jumps off.


func _name() -> StringName:
	return &"ground"


func _can_start(motor: CharacterMotor, _command: EntityCommand) -> bool:
	return motor.grounded


func _step(motor: CharacterMotor, command: EntityCommand, delta: float) -> bool:
	if motor.wants_jump():
		motor.jump()
		motor.fall(delta)
		return false
	var direction: Vector3 = motor.direction(command)
	var sprints: bool = command.holds(EntityCommand.Action.SPRINT) and not direction.is_zero_approx()
	if sprints and motor.stamina:
		sprints = motor.stamina.drain(motor.settings.sprint_cost * delta)
	motor.steer(direction * (motor.settings.sprint_speed if sprints else motor.settings.walk_speed),
			motor.settings.acceleration, delta)
	motor.turn_to(direction, delta)
	motor.walk(delta)
	return motor.grounded
