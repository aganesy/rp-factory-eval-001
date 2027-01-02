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
			var wanted: Vector3 = motor.direction(command)
			if wanted.is_zero_approx():
				_face_opponent(motor as Fighter)
			motor.turn_to(wanted, delta)
	if motor.grounded:
		motor.walk(delta)
	else:
		motor.fall(delta)
	return not combat.moves_freely()


## Turns at once, because a short warning leaves no time for a turn from behind.
func _face_opponent(fighter: Fighter) -> void:
	var arena: CombatArena = fighter.combat.arena
	var opponent: CombatComponent = arena.closest_opponent(fighter.combat, fighter.aim_distance) if arena else null
	if opponent:
		var way: Vector3 = opponent.body.global_position - fighter.body().global_position
		fighter.turn_to(Vector3(way.x, 0.0, way.z), INF)


func _combat(motor: CharacterMotor) -> CombatComponent:
	return (motor as Fighter).combat
