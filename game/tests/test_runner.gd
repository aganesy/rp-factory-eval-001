extends GameTestCase
## Runs the test runner and the project check on small files in a temporary folder.

const TEST: String = "extends GameTestCase\n\n\n"

var _folder: DirAccess


func before_each() -> void:
	_folder = DirAccess.create_temp("runner")


func test_passing_tests_exit_with_zero() -> void:
	var result: Dictionary = _run_tests(TEST
			+ "func test_sync() -> void:\n\tequal(1 + 1, 2)\n\n\n"
			+ "func test_async() -> void:\n\tawait ticks(2)\n\tequal(1, 1)\n")
	equal(result["code"], 0)
	check("2 passed, 0 failed" in result["output"], result["output"])


func test_failed_check_is_named_with_its_line() -> void:
	var result: Dictionary = _run_tests(TEST
			+ "func test_wrong() -> void:\n\tequal(1, 2)\n\n\nfunc test_right() -> void:\n\tequal(1, 1)\n")
	equal(result["code"], 1)
	for part: String in ["test_wrong", "expected 2, got 1", "sample.gd:5", "1 passed, 1 failed"]:
		check(part in result["output"], "%s is not in %s" % [part, result["output"]])


func test_script_error_fails_even_after_a_passed_check() -> void:
	var result: Dictionary = _run_tests(TEST
			+ "func test_stops() -> void:\n\tequal(1, 1)\n\tvar nothing: Node = null\n\tnothing.queue_free()\n")
	equal(result["code"], 1)
	check("0 passed, 1 failed" in result["output"], result["output"])


func test_only_the_expected_error_is_accepted() -> void:
	for source: Array in [
		["push_error('broken chunk')\n\texpect_error('chunk')", 0],
		["push_error('broken chunk')\n\texpect_error('save')", 1],
		["push_error('broken chunk')\n\tpush_error('other')\n\texpect_error('chunk')", 1],
		["push_error('broken chunk')\n\texpect_error('chunk')\n\tpush_error('broken chunk')", 1],
		["expect_error('chunk')", 1],
	]:
		equal(_run_tests(TEST + "func test_error() -> void:\n\t%s\n" % source[0])["code"], source[1], source[0])


func test_test_without_a_check_fails() -> void:
	var result: Dictionary = _run_tests(TEST + "func test_nothing() -> void:\n\tpass\n")
	equal(result["code"], 1)
	check("checked nothing" in result["output"], result["output"])


func test_test_that_never_ends_fails() -> void:
	OS.set_environment("GAME_TEST_SECONDS", "0.2")
	var result: Dictionary = _run_tests(TEST
			+ "signal never\n\n\nfunc test_waits() -> void:\n\tequal(1, 1)\n\tawait never\n")
	OS.unset_environment("GAME_TEST_SECONDS")
	equal(result["code"], 1)
	check("did not end" in result["output"], result["output"])


func test_test_that_ends_the_game_fails() -> void:
	var result: Dictionary = _run_tests(TEST
			+ "func test_quits() -> void:\n\tequal(1, 1)\n\ttree.quit()\n\tawait ticks(2)\n\n\n"
			+ "func test_skipped() -> void:\n\tequal(1, 1)\n")
	equal(result["code"], 1)
	check("test_quits" in result["output"] and "ended the run" in result["output"], result["output"])


func test_parse_error_fails() -> void:
	equal(_run_tests(TEST + "func test_broken() -> void:\n\tequal(1, \n")["code"], 1)


func test_file_without_tests_fails() -> void:
	var result: Dictionary = _run_tests(TEST + "func helper() -> void:\n\tpass\n")
	equal(result["code"], 1)
	check("contains no test" in result["output"], result["output"])


func test_missing_file_fails() -> void:
	equal(_run("res://tools/run_tests.gd", "missing.gd")["code"], 1)


func test_project_check_accepts_only_typed_scripts_that_parse() -> void:
	for source: Array in [["var a: int = 1\n", 0], ["var a = 1\n", 1], ["var a: int = \n", 1], ["var a: Missing\n", 1]]:
		_write("sample.gd", "extends Node\n\n" + source[0])
		equal(_run("res://tools/check.gd", "sample.gd")["code"], source[1], source[0])


func _run_tests(source: String) -> Dictionary:
	_write("sample.gd", source)
	return _run("res://tools/run_tests.gd", "sample.gd")


func _write(name: String, source: String) -> void:
	var file: FileAccess = FileAccess.open(_folder.get_current_dir().path_join(name), FileAccess.WRITE)
	file.store_string(source)
	file.close()


func _run(script: String, name: String) -> Dictionary:
	var output: Array = []
	var code: int = OS.execute(OS.get_executable_path(), ["--headless", "--path", ProjectSettings.globalize_path("res://"),
			"--script", script, "--", _folder.get_current_dir().path_join(name)], output, true)
	return {"code": code, "output": str(output[0])}
