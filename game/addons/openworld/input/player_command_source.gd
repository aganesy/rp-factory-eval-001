class_name PlayerCommandSource
extends CommandSource
## Turns keyboard, mouse and gamepad into commands. Gameplay code never reads [Input] itself.

const ACTIONS: Dictionary[StringName, int] = {
	&"jump": EntityCommand.Action.JUMP,
	&"sprint": EntityCommand.Action.SPRINT,
	&"attack": EntityCommand.Action.ATTACK,
	&"skill": EntityCommand.Action.SKILL,
	&"burst": EntityCommand.Action.BURST,
	&"interact": EntityCommand.Action.INTERACT,
	&"dodge": EntityCommand.Action.DODGE,
	&"switch_1": EntityCommand.Action.SWITCH_1,
	&"switch_2": EntityCommand.Action.SWITCH_2,
	&"switch_3": EntityCommand.Action.SWITCH_3,
	&"switch_4": EntityCommand.Action.SWITCH_4,
}
const KEYS: Dictionary[StringName, Key] = {
	&"move_left": KEY_A,
	&"move_right": KEY_D,
	&"move_forward": KEY_W,
	&"move_back": KEY_S,
	&"jump": KEY_SPACE,
	&"sprint": KEY_SHIFT,
	&"skill": KEY_E,
	&"burst": KEY_Q,
	&"interact": KEY_F,
	&"switch_1": KEY_1,
	&"switch_2": KEY_2,
	&"switch_3": KEY_3,
	&"switch_4": KEY_4,
	&"look_left": KEY_LEFT,
	&"look_right": KEY_RIGHT,
	&"look_up": KEY_UP,
	&"look_down": KEY_DOWN,
}
const MOUSE: Dictionary[StringName, MouseButton] = {&"attack": MOUSE_BUTTON_LEFT, &"dodge": MOUSE_BUTTON_RIGHT}
const PAD: Dictionary[StringName, JoyButton] = {
	&"jump": JOY_BUTTON_A,
	&"sprint": JOY_BUTTON_RIGHT_SHOULDER,
	&"attack": JOY_BUTTON_X,
	&"skill": JOY_BUTTON_LEFT_SHOULDER,
	&"burst": JOY_BUTTON_Y,
	&"interact": JOY_BUTTON_B,
	&"switch_1": JOY_BUTTON_DPAD_UP,
	&"switch_2": JOY_BUTTON_DPAD_RIGHT,
	&"switch_3": JOY_BUTTON_DPAD_DOWN,
	&"switch_4": JOY_BUTTON_DPAD_LEFT,
	&"dodge": JOY_BUTTON_LEFT_STICK,
}
const STICK: Dictionary[StringName, Vector2i] = {
	&"move_left": Vector2i(JOY_AXIS_LEFT_X, -1),
	&"move_right": Vector2i(JOY_AXIS_LEFT_X, 1),
	&"move_forward": Vector2i(JOY_AXIS_LEFT_Y, -1),
	&"move_back": Vector2i(JOY_AXIS_LEFT_Y, 1),
	&"look_left": Vector2i(JOY_AXIS_RIGHT_X, -1),
	&"look_right": Vector2i(JOY_AXIS_RIGHT_X, 1),
	&"look_up": Vector2i(JOY_AXIS_RIGHT_Y, -1),
	&"look_down": Vector2i(JOY_AXIS_RIGHT_Y, 1),
}

## View direction, set by the camera. The command carries it into the simulation.
var look: Vector2 = Vector2.ZERO

var _ignored: Dictionary[StringName, bool] = {}
var _ignores_next: bool = false


func _init() -> void:
	add_missing_actions()


func sample(_entity: SimEntity, _tick: int) -> EntityCommand:
	var actions: int = 0
	for action: StringName in ACTIONS:
		# A tap can begin and end between two ticks. Then only the second call sees it.
		if not Input.is_action_pressed(action) and not Input.is_action_just_pressed(action):
			_ignored.erase(action)
		elif _ignores_next or _ignored.has(action):
			_ignored[action] = true
		else:
			actions |= ACTIONS[action]
	_ignores_next = false
	return EntityCommand.create(
			Input.get_vector(&"move_left", &"move_right", &"move_forward", &"move_back"), actions, look)


## Buttons that are down in the next tick do nothing until they are released. Call it when a menu closes
## and when a scene starts, because the button that led there is often also one of the game.
func ignore_pressed() -> void:
	_ignores_next = true


## Adds default bindings. Actions that the project already defines stay as they are.
static func add_missing_actions() -> void:
	var events: Dictionary[StringName, Array] = {}
	for action: StringName in KEYS:
		var key: InputEventKey = InputEventKey.new()
		key.physical_keycode = KEYS[action]  # The same place on every keyboard layout.
		events.get_or_add(action, []).append(key)
	for action: StringName in MOUSE:
		var click: InputEventMouseButton = InputEventMouseButton.new()
		click.button_index = MOUSE[action]
		events.get_or_add(action, []).append(click)
	for action: StringName in PAD:
		var press: InputEventJoypadButton = InputEventJoypadButton.new()
		press.button_index = PAD[action]
		events.get_or_add(action, []).append(press)
	for action: StringName in STICK:
		var tilt: InputEventJoypadMotion = InputEventJoypadMotion.new()
		tilt.axis = STICK[action].x as JoyAxis
		tilt.axis_value = STICK[action].y
		events.get_or_add(action, []).append(tilt)
	for action: StringName in events:
		if InputMap.has_action(action):
			continue
		InputMap.add_action(action, 0.2)
		for event: InputEvent in events[action]:
			event.device = -1  # Any device.
			InputMap.action_add_event(action, event)
