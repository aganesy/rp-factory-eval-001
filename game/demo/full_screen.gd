class_name DemoFullScreen
extends Node
## Changes between the window and the full screen with F11, in every scene and also in the pause.


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS


func _input(event: InputEvent) -> void:
	var key: InputEventKey = event as InputEventKey
	if key == null or not key.pressed or key.echo or key.keycode != KEY_F11:
		return
	get_viewport().set_input_as_handled()
	get_window().mode = after(get_window().mode)


static func after(mode: Window.Mode) -> Window.Mode:
	return Window.MODE_MAXIMIZED if mode == Window.MODE_FULLSCREEN else Window.MODE_FULLSCREEN
