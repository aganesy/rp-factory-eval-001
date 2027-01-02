class_name PartyFigure
extends Node3D
## Shows the figure of the character in the field. Put it at the feet of the body.

@export var party: PartyFighter

var _shown: PartyMember


func _process(_delta: float) -> void:
	if party == null or party.members.is_empty() or party.members[party.active] == _shown:
		return
	_shown = party.members[party.active]
	for old: Node in get_children():
		old.queue_free()
	if _shown.figure:
		add_child(_shown.figure.instantiate())
