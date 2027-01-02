class_name DemoPauseMenu
extends Control
## Stops the game and offers to save, to load or to leave. Works with keyboard, mouse and gamepad.

@export var adventure: DemoAdventure

@onready var _resume: Button = $Box/Resume
@onready var _load: Button = $Box/Load
@onready var _again: Button = $Box/Again
@onready var _again_text: String = _again.text

## True after the first press of the button that deletes the progress.
var _asks: bool = false
## True after the player has seen that the progress cannot be saved.
var _knows: bool = false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	hide()
	_resume.pressed.connect(close)
	($Box/Save as Button).pressed.connect(func() -> void:
		adventure.save_game()
		_load.disabled = not adventure.has_save())
	_load.pressed.connect(func() -> void:
		if adventure.load_game():
			close())
	_again.pressed.connect(func() -> void:
		if _asks or not adventure.has_save():
			adventure.start_again()
		else:
			_ask(true))
	_again.focus_exited.connect(_ask.bind(false))
	($Box/Leave as Button).pressed.connect(
			_leave.bind(func() -> void: get_tree().change_scene_to_file(DemoAdventure.MAIN)))
	($Box/Quit as Button).pressed.connect(_leave.bind(func() -> void: get_tree().quit()))


func _exit_tree() -> void:
	get_tree().paused = false


func open() -> void:
	get_tree().paused = true
	_knows = false
	_load.disabled = not adventure.has_save()
	show()
	_resume.grab_focus()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func close() -> void:
	hide()
	adventure.controls.ignore_pressed()
	get_tree().paused = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


## Saves first. If that fails, only the second press leaves.
func _leave(way_out: Callable) -> void:
	if adventure.save_quietly() or _knows:
		way_out.call()
		return
	_knows = true
	adventure.show_message("Not saved: %s. Press again to leave" % adventure.saves.error)


## The first press only asks. Anything else than a second press takes the question back.
func _ask(asks: bool) -> void:
	_asks = asks
	_again.text = "Delete the progress? Press again" if asks else _again_text


func _unhandled_input(event: InputEvent) -> void:
	var key: InputEventKey = event as InputEventKey
	var button: InputEventJoypadButton = event as InputEventJoypadButton
	if visible and event.is_action_pressed(&"ui_cancel"):
		get_viewport().set_input_as_handled()
		close()
	elif (key and key.pressed and not key.echo and key.keycode == KEY_ESCAPE) \
			or (button and button.pressed and button.button_index == JOY_BUTTON_START):
		get_viewport().set_input_as_handled()
		if visible:
			close()
		else:
			open()
