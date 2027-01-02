extends SimEntity
## Counts its ticks.

var count: int = 0


func _step(_command: EntityCommand, _delta: float) -> void:
	count += 1


func _export_state() -> Dictionary:
	return {"count": count}


func _restore_state(state: Dictionary) -> void:
	count = int(state["count"])
