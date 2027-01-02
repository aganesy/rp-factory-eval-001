class_name DemoPauseMenu
extends Control
## Stops the game and offers to save, to load or to leave. Works with keyboard, mouse and gamepad.

@export var adventure: DemoAdventure

@onready var _resume: Button = $Box/Resume
@onready var _load: Button = $Box/Load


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
	($Box/Again as Button).pressed.connect(func() -> void: adventure.start_again())
	($Box/Leave as Button).pressed.connect(func() -> void: get_tree().change_scene_to_file(DemoAdventure.MAIN))
	($Box/Quit as Button).pressed.connect(func() -> void: get_tree().quit())


func _exit_tree() -> void:
	get_tree().paused = false


func open() -> void:
	get_tree().paused = true
	_load.disabled = not adventure.has_save()
	show()
	_resume.grab_focus()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func close() -> void:
	hide()
	adventure.controls.ignore_pressed()
	get_tree().paused = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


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
