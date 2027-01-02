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
	var sprints: bool = command.holds(EntityCommand.Action.SPRINT)
	var direction: Vector3 = motor.direction(command)
	motor.steer(direction * (motor.settings.sprint_speed if sprints else motor.settings.walk_speed),
			motor.settings.acceleration, delta)
	motor.turn_to(direction, delta)
	motor.walk(delta)
	return motor.grounded
