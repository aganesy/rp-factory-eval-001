class_name GlideState
extends MovementState
## Sinks slowly through the air and steers. A press of jump opens the glider, the next one closes it.
##
## Events of the character: [code]glider_opened[/code] and [code]glider_closed[/code].

var settings: GlideSettings


func _init(own_settings: GlideSettings = null) -> void:
	settings = own_settings if own_settings else GlideSettings.new()


func _name() -> StringName:
	return &"glide"


## Above falling, below attacks and climbing.
func _priority() -> int:
	return 3


func _can_start(motor: CharacterMotor, _command: EntityCommand) -> bool:
	# Shortly after an edge, the press is a late jump.
	if motor.grounded or not motor.just_pressed(EntityCommand.Action.JUMP) or motor.can_jump_late():
		return false
	if motor.stamina and not motor.stamina.available():
		return false
	var body: CharacterBody3D = motor.body()
	return not body.test_move(body.global_transform, Vector3.DOWN * settings.open_height)


func _enter(motor: CharacterMotor, _previous: StringName) -> void:
	motor.use_jump()
	motor.happened.emit(&"glider_opened", {})


func _exit(motor: CharacterMotor, _next: StringName) -> void:
	motor.happened.emit(&"glider_closed", {})


func _step(motor: CharacterMotor, command: EntityCommand, delta: float) -> bool:
	var closes: bool = motor.just_pressed(EntityCommand.Action.JUMP)
	if closes:
		motor.use_jump()
	if closes or motor.stamina and not motor.stamina.drain(settings.stamina_cost * delta):
		motor.fall(delta)
		return false
	var direction: Vector3 = motor.direction(command)
	motor.steer(direction * settings.speed, settings.acceleration, delta)
	motor.turn_to(direction, delta)
	var updraft: float = Updraft.speed_at(motor.get_tree(), motor.body().global_position)
	motor.velocity.y = move_toward(motor.velocity.y, updraft if updraft > 0.0 else -settings.fall_speed, settings.lift * delta)
	motor.move(delta, false)
	return not motor.grounded
