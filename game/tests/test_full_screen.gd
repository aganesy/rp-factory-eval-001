extends GameTestCase
## The window of the demo. Without a display it cannot change, so this tests what leads to a change.


func test_f11_is_used_up_in_every_scene_and_in_the_pause() -> void:
	tree.paused = true
	var passed: Array[int] = []
	var listener: Listener = Listener.new()
	listener.process_mode = Node.PROCESS_MODE_ALWAYS
	listener.passed = passed
	add(listener)
	for code: Key in [KEY_F11, KEY_F12]:
		var event: InputEventKey = InputEventKey.new()
		event.keycode = code
		event.pressed = true
		tree.root.push_input(event)
	tree.paused = false
	equal(passed, [KEY_F12] as Array[int])


func test_full_screen_and_window_follow_each_other() -> void:
	equal(DemoFullScreen.after(Window.MODE_MAXIMIZED), Window.MODE_FULLSCREEN)
	equal(DemoFullScreen.after(Window.MODE_WINDOWED), Window.MODE_FULLSCREEN)
	equal(DemoFullScreen.after(Window.MODE_FULLSCREEN), Window.MODE_MAXIMIZED)


func test_window_fits_a_small_laptop() -> void:
	equal(ProjectSettings.get_setting("display/window/size/mode"), DisplayServer.WINDOW_MODE_MAXIMIZED)
	check(ProjectSettings.get_setting("display/window/size/window_width_override") <= 1366)
	check(ProjectSettings.get_setting("display/window/size/window_height_override") <= 768)


class Listener:
	extends Node
	var passed: Array[int]

	func _unhandled_input(event: InputEvent) -> void:
		passed.append((event as InputEventKey).keycode)
