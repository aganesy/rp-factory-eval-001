class_name StepPlate
extends SimEntity
## Counts how often a visitor steps onto it.

const RADIUS: float = 1.5

var visitor: Node3D
var count: int = 0

var _inside: bool = false


func _step(_command: EntityCommand, _delta: float) -> void:
	var inside: bool = visitor and (get_parent() as Node3D).global_position.distance_to(visitor.global_position) < RADIUS
	if inside and not _inside:
		count += 1
	_inside = inside


func _export_state() -> Dictionary:
	return {"count": count, "inside": _inside}


func _restore_state(state: Dictionary) -> void:
	count = int(state["count"])
	_inside = state["inside"]
