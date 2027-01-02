extends DemoStation
## A gate to the small game on the streamed map.

const ADVENTURE: String = "res://demo/adventure/adventure.tscn"

@onready var _gate: Interactable = $Gate/Entity


func setup(world: SimWorld, hero: CharacterBody3D) -> void:
	_gate.actor = hero.get_node("Motor") as CharacterMotor
	_gate.happened.connect(_on_gate_happened)
	world.register(_gate)


func _process(_delta: float) -> void:
	($Gate/Sign as Label3D).visible = _gate.in_reach()


func _on_gate_happened(_event: StringName, _data: Dictionary) -> void:
	get_tree().change_scene_to_file.call_deferred(ADVENTURE)
