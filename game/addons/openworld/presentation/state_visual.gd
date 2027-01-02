class_name StateVisual
extends MeshInstance3D
## A model that is visible only while a character is in one state, such as a glider. Only observes.

@export var motor: CharacterMotor
@export var state: StringName = &""


func _process(_delta: float) -> void:
	visible = motor != null and motor.state == state
