class_name FightState
extends MovementState
## Holds a [Fighter] in place during an attack, moves it during a dodge and keeps it down after a defeat.


func _name() -> StringName:
	return &"fight"


## Above walking and falling, below climbing.
func _priority() -> int:
	return 5


func _can_start(motor: CharacterMotor, _command: EntityCommand) -> bool:
	return not _combat(motor).moves_freely()


func _exit(motor: CharacterMotor, _next: StringName) -> void:
	_combat(motor).interrupt()


func _step(motor: CharacterMotor, command: EntityCommand, delta: float) -> bool:
	var combat: CombatComponent = _combat(motor)
	var dodge: Vector2 = combat.dodge_velocity()
	if dodge != Vector2.ZERO:
		motor.velocity.x = dodge.x
		motor.velocity.z = dodge.y
		motor.turn_to(Vector3(dodge.x, 0.0, dodge.y), delta)
	else:
		motor.steer(Vector3.ZERO, motor.settings.acceleration, delta)
		# The warning is the time to aim.
		if combat.is_warning():
			motor.turn_to(motor.direction(command), delta)
	if motor.grounded:
		motor.walk(delta)
	else:
		motor.fall(delta)
	return not combat.moves_freely()


func _combat(motor: CharacterMotor) -> CombatComponent:
	return (motor as Fighter).combat
