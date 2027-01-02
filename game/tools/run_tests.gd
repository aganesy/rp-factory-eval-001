extends SceneTree
## Runs the tests in the files after `--`, or all res://tests/test_*.gd without any.
## Exits with 1 on a failed test, any script or engine error, a broken file or no test at all.

const Errors: GDScript = preload("res://tools/errors.gd")
const FOLDER: String = "res://tests"
## Longest time for one test that waits. GAME_TEST_SECONDS changes it.
const SECONDS: float = 60.0

var _errors: Errors = Errors.new()
var _passed: int = 0
var _failed: int = 0
var _running: String = ""
var _finished: bool = false


func _initialize() -> void:
	OS.add_logger(_errors)
	_run.call_deferred()


func _run() -> void:
	# Autoloads enter the tree in the first frame.
	await process_frame
	_report("start", _errors.take())
	var files: PackedStringArray = OS.get_cmdline_user_args()
	if files.is_empty():
		files = find(FOLDER)
	for file: String in files:
		await _run_file(file)
	print("%d passed, %d failed" % [_passed, _failed])
	if _passed + _failed == 0:
		print("No tests found.")
	OS.remove_logger(_errors)
	_finished = true
	quit(0 if _failed == 0 and _passed > 0 else 1)


## A test that ends the game would skip all tests after it, and the run would still succeed.
func _finalize() -> void:
	if not _finished:
		_report(_running, ["ended the run before all tests were done"])
		quit(1)


func _run_file(file: String) -> void:
	var script: GDScript = load(file) as GDScript
	var problems: PackedStringArray = _errors.take()
	if script == null or not script.can_instantiate() or not problems.is_empty():
		_report(file, problems if problems else PackedStringArray(["cannot be loaded"]))
		return
	var names: PackedStringArray = []
	for method: Dictionary in script.get_script_method_list():
		var name: String = method["name"]
		if name.begins_with("test_") and not name in names:
			names.append(name)
	if names.is_empty():
		_report(file, ["contains no test"])
	for name: String in names:
		var test: GameTestCase = script.new() as GameTestCase
		if test == null:
			_report(file, ["does not extend GameTestCase"])
			return
		await _run_test(file.get_file() + " " + name, test, name)


func _run_test(title: String, test: GameTestCase, method: String) -> void:
	_running = title
	test.tree = self
	test.take_errors = _errors.take
	var state: Dictionary[String, bool] = {"done": false}
	_call_test(test, method, state)
	var seconds: float = SECONDS
	if OS.has_environment("GAME_TEST_SECONDS"):
		seconds = OS.get_environment("GAME_TEST_SECONDS").to_float()
	var deadline: int = Time.get_ticks_msec() + int(seconds * 1000)
	while not state["done"] and Time.get_ticks_msec() < deadline:
		await process_frame
	test.free_nodes()
	var problems: PackedStringArray = test.failures.duplicate()
	problems.append_array(_errors.take())
	if not state["done"]:
		problems.append("did not end within %s seconds" % seconds)
	elif test.checks == 0:
		problems.append("checked nothing")
	if problems.is_empty():
		_passed += 1
		print("ok   ", title)
	else:
		_report(title, problems)


func _call_test(test: GameTestCase, method: String, state: Dictionary[String, bool]) -> void:
	@warning_ignore("redundant_await")
	await test.before_each()
	await test.call(method)
	@warning_ignore("redundant_await")
	await test.after_each()
	state["done"] = true


func _report(title: String, problems: PackedStringArray) -> void:
	if problems.is_empty():
		return
	_failed += 1
	print("FAIL ", title)
	for problem: String in problems:
		print("       ", problem)


static func find(folder: String) -> PackedStringArray:
	var files: PackedStringArray = []
	for name: String in DirAccess.get_files_at(folder):
		if name.begins_with("test_") and name.ends_with(".gd") and name != "test_case.gd":
			files.append(folder.path_join(name))
	for name: String in DirAccess.get_directories_at(folder):
		files.append_array(find(folder.path_join(name)))
	return files
