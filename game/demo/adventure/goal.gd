class_name DemoGoal
extends SimEntity
## Counts the opened chests of the whole map, also of chunks that are away.
## Events: [code]progressed[/code] and [code]completed[/code].

@export var chests: int = 2

var opened: Array[String] = []


## Connect this to the event of a chest.
func note(event: StringName, _data: Dictionary, chest: StringName) -> void:
	if event != &"used" or String(chest) in opened:
		return
	opened.append(String(chest))
	happened.emit(&"completed" if opened.size() == chests else &"progressed", {})


func _export_state() -> Dictionary:
	return {"opened": opened.duplicate()}


func _restore_state(data: Dictionary) -> void:
	opened.assign(data["opened"])
