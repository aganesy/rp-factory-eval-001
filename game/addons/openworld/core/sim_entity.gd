class_name SimEntity
extends Node
## One thing with game state. Only [SimWorld] calls [method step], once per physics tick.
##
## Subclasses override the methods with an underscore. Visuals, audio and UI connect to
## [signal happened] or read the state, and never change it.

## Something that presentation may show, such as a hit or a landing.
signal happened(event: StringName, data: Dictionary)

## Never changes and is unique in the world. Saves and, later, other machines refer to it.
@export var id: StringName


func step(command: EntityCommand, delta: float) -> void:
	_step(command, delta)


## Plain data only: numbers, strings, booleans, arrays and dictionaries.
func export_state() -> Dictionary:
	return _export_state()


func restore_state(state: Dictionary) -> void:
	_restore_state(state)


func _step(_command: EntityCommand, _delta: float) -> void:
	pass


func _export_state() -> Dictionary:
	return {}


func _restore_state(_state: Dictionary) -> void:
	pass
