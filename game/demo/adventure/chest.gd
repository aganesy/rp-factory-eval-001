class_name DemoChest
extends StaticBody3D
## Shows whether a chest is locked, can be opened or is open.

@onready var entity: Interactable = $Entity
@onready var _hinge: Node3D = $Hinge
@onready var _sign: Label3D = $Sign


func _process(_delta: float) -> void:
	_hinge.rotation.x = -1.9 if entity.is_used else 0.0
	_sign.visible = not entity.is_used and entity.in_reach()
	_sign.text = "Defeat the camp first" if entity.is_locked() else "F / B: open"
