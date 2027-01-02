class_name SpawnPoint
extends SimEntity
## Creates an enemy at the place of its parent, and again some time after its defeat.
##
## The enemy exists from the start and is only reset for its return. Saving and streaming therefore
## treat it like any other entity. Its entities get the ID of this one plus the name of their node.
## Event: [code]spawned[/code] when the enemy is back.

## Has a body at its root with a [Fighter] and usually an [EnemyBrain] below it.
@export var enemy: PackedScene
## Seconds from the defeat to the return. With 0 the enemy stays away.
@export_range(0.0, 3600.0, 0.5, "or_greater", "suffix:s") var respawn_time: float = 20.0
## Seconds in which a defeated enemy can still be seen.
@export_range(0.0, 60.0, 0.1, "suffix:s") var remains_time: float = 1.0

var body: CollisionObject3D
var fighter: Fighter

## Seconds since the defeat.
var _gone: float = 0.0
var _initial: Dictionary[SimEntity, Dictionary] = {}
var _layer: int = 0


func _ready() -> void:
	body = enemy.instantiate() as CollisionObject3D
	for entity: SimEntity in body.find_children("*", "SimEntity", true, false):
		entity.id = StringName("%s/%s" % [id, entity.name])
	# This node has no place of its own, so the enemy starts with that of the parent.
	body.transform = (get_parent() as Node3D).global_transform.orthonormalized()
	_layer = body.collision_layer
	add_child(body)
	fighter = body.find_children("*", "Fighter", false, false)[0]
	fighter.heading = body.rotation.y
	for entity: SimEntity in body.find_children("*", "SimEntity", true, false):
		_initial[entity] = entity.export_state()


func _step(_command: EntityCommand, delta: float) -> void:
	if fighter.combat.is_defeated():
		_gone += delta
		if respawn_time > 0.0 and _gone >= respawn_time:
			_gone = 0.0
			for entity: SimEntity in _initial:
				entity.restore_state(_initial[entity])
			happened.emit(&"spawned", {})
	_update()


func _update() -> void:
	var lives: bool = not fighter.combat.is_defeated()
	body.collision_layer = _layer if lives else 0
	body.visible = lives or _gone < remains_time


func _export_state() -> Dictionary:
	return {"gone": _gone}


func _restore_state(data: Dictionary) -> void:
	_gone = data["gone"]
