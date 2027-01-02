class_name MovementState
extends RefCounted
## One way to move, such as on the ground, in the air or on a wall. See [CharacterMotor].
##
## A state keeps no reference to the character. What it remembers between ticks goes into
## [method _export_state], because a game can be saved in the middle of it.


## Unique among the states of a character. Saves refer to it.
func _name() -> StringName:
	return &""


## Of two states that can start, the higher one wins. It also interrupts a lower one.
func _priority() -> int:
	return 0


## Returns true if the character should change to this state now. Changes nothing.
func _can_start(_motor: CharacterMotor, _command: EntityCommand) -> bool:
	return false


func _enter(_motor: CharacterMotor, _previous: StringName) -> void:
	pass


func _exit(_motor: CharacterMotor, _next: StringName) -> void:
	pass


## Moves the character for one tick. Returns false when the state is over. The best state
## that can start then follows in the next tick.
func _step(_motor: CharacterMotor, _command: EntityCommand, _delta: float) -> bool:
	return false


func _export_state() -> Dictionary:
	return {}


func _restore_state(_state: Dictionary) -> void:
	pass
