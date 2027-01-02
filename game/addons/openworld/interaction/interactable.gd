class_name Interactable
extends SimEntity
## Something that a character uses once with the interact button, such as a chest. Its parent is the place.
##
## It is saved like any entity, also while its chunk is away. Event: [code]used[/code].

## Largest distance to the character.
@export_range(0.1, 20.0, 0.1, "suffix:m") var reach: float = 2.0
## It is locked until the enemies of these places are defeated.
@export var guards: Array[SpawnPoint] = []

## The character that can use it, usually that of the player.
var actor: CharacterMotor
var is_used: bool = false


func is_locked() -> bool:
	return guards.any(func(guard: SpawnPoint) -> bool: return not guard.fighter.combat.is_defeated())


func in_reach() -> bool:
	return (is_instance_valid(actor) and actor.body().is_inside_tree() and actor.is_free()
			and actor.body().global_position.distance_to((get_parent() as Node3D).global_position) <= reach)


func _step(_command: EntityCommand, _delta: float) -> void:
	if not is_used and in_reach() and actor.just_pressed(EntityCommand.Action.INTERACT) and not is_locked():
		is_used = true
		happened.emit(&"used", {})


func _export_state() -> Dictionary:
	return {"used": is_used}


func _restore_state(data: Dictionary) -> void:
	is_used = data["used"]
