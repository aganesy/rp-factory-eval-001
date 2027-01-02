class_name EntityCommand
extends RefCounted
## What an entity wants to do in one physics tick. Players, AI and tests produce the same data.

enum Action {
	JUMP = 1, SPRINT = 2, ATTACK = 4, SKILL = 8, BURST = 16, INTERACT = 32, DODGE = 64,
	SWITCH_1 = 128, SWITCH_2 = 256, SWITCH_3 = 512, SWITCH_4 = 1024,
}

## Direction on the ground relative to the view. Its length is at most 1.
var move: Vector2 = Vector2.ZERO:
	set(value):
		move = value.limit_length(1.0) if value.is_finite() else Vector2.ZERO
## View direction in radians: yaw in x and pitch in y.
var look: Vector2 = Vector2.ZERO:
	set(value):
		look = value if value.is_finite() else Vector2.ZERO
## Actions held in this tick, as a sum of [enum Action] values.
var actions: int = 0


static func create(p_move: Vector2 = Vector2.ZERO, p_actions: int = 0,
		p_look: Vector2 = Vector2.ZERO) -> EntityCommand:
	var command: EntityCommand = EntityCommand.new()
	command.move = p_move
	command.actions = p_actions
	command.look = p_look
	return command


func holds(action: Action) -> bool:
	return actions & action != 0


func to_data() -> Dictionary:
	return {"move": [move.x, move.y], "look": [look.x, look.y], "actions": actions}


static func from_data(data: Dictionary) -> EntityCommand:
	var m: Array = data["move"]
	var l: Array = data["look"]
	return create(Vector2(m[0], m[1]), int(data["actions"]), Vector2(l[0], l[1]))
