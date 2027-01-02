class_name Stamina
extends Node
## Endurance that sprinting, climbing and other actions share.
##
## The owner calls `advance` once in each physics tick, after the actions of that tick have spent.
## Displays only listen to the signals.

signal changed(value: float, maximum: float)
## Nothing is left. Actions that need stamina stop until `rested`.
signal exhausted
## Enough has recovered after exhaustion.
signal rested

@export_range(1.0, 1000.0, 1.0, "or_greater") var maximum: float = 100.0
## Recovery per second.
@export_range(0.0, 500.0, 0.5, "or_greater") var recovery: float = 25.0
## Seconds without spending before recovery starts.
@export_range(0.0, 10.0, 0.05, "or_greater") var recovery_delay: float = 0.8
## After exhaustion, actions stay blocked until this much has recovered.
@export_range(0.0, 1000.0, 1.0, "or_greater") var rested_at: float = 30.0

var value: float = 0.0
var is_exhausted: bool = false
var _wait: float = 0.0


func _ready() -> void:
	value = maximum
	changed.emit(value, maximum)


## Whether an action may start or go on.
func available() -> bool:
	return not is_exhausted and value > 0.0


## Spend for a lasting action, such as `cost_per_second * delta`. The last bit may cost less than asked.
## Returns false if the action has to stop.
func drain(amount: float) -> bool:
	if not available():
		return false
	if amount > 0.0:
		_wait = recovery_delay
		_set_value(value - amount)
	return not is_exhausted


## Spend for a single action, such as a jump. Without enough stamina nothing is spent.
func pay(amount: float) -> bool:
	if not available() or value < amount:
		return false
	drain(amount)
	return true


## Keeps recovery from starting, for an action that costs nothing but is no rest, such as hanging on a wall.
func hold() -> void:
	_wait = recovery_delay


func advance(delta: float) -> void:
	if _wait > 0.0:
		_wait = maxf(_wait - delta, 0.0)
	elif value < maximum:
		_set_value(value + recovery * delta)


func export_state() -> Dictionary:
	return {"value": value, "exhausted": is_exhausted, "wait": _wait}


func restore_state(state: Dictionary) -> void:
	value = clampf(float(state.get("value", maximum)), 0.0, maximum)
	is_exhausted = bool(state.get("exhausted", value <= 0.0))
	_wait = maxf(float(state.get("wait", 0.0)), 0.0)
	changed.emit(value, maximum)


func _set_value(next: float) -> void:
	value = clampf(next, 0.0, maximum)
	var was_exhausted: bool = is_exhausted
	if value <= 0.0:
		is_exhausted = true
	elif value >= minf(rested_at, maximum):
		is_exhausted = false
	# Listeners see the final state.
	changed.emit(value, maximum)
	if is_exhausted and not was_exhausted:
		exhausted.emit()
	elif was_exhausted and not is_exhausted:
		rested.emit()
