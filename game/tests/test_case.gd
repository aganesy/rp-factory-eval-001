class_name GameTestCase
extends RefCounted
## Base of all tests. Each `test_*` method gets its own instance and may use `await`.

var tree: SceneTree
var failures: PackedStringArray = []
var checks: int = 0
## Set by the runner. Returns and forgets the errors so far.
var take_errors: Callable
var _nodes: Array[Node] = []


## Override to prepare each test.
func before_each() -> void:
	pass


## Override to clean up after each test. Nodes from `add` are freed anyway.
func after_each() -> void:
	pass


func check(condition: bool, message: String = "expected true") -> void:
	checks += 1
	if not condition:
		failures.append(message + _place())


func equal(actual: Variant, expected: Variant, message: String = "") -> void:
	# Comparing unrelated types with == is an error in GDScript.
	var same: bool = typeof(actual) == typeof(expected) and actual == expected
	check(same, "%sexpected %s, got %s" % [_prefix(message), var_to_str(expected), var_to_str(actual)])


func near(actual: float, expected: float, tolerance: float = 0.001, message: String = "") -> void:
	check(absf(actual - expected) <= tolerance,
			"%sexpected %f within %f, got %f" % [_prefix(message), expected, tolerance, actual])


## Expect an error that contains [param part] since the start of the test or the last call.
## Any other error still fails the test.
func expect_error(part: String) -> void:
	var errors: PackedStringArray = take_errors.call()
	var found: bool = false
	for error: String in errors:
		if part in error:
			found = true
		else:
			failures.append(error)
	check(found, "expected an error with '%s'" % part)


## Put a node in the tree until the end of the test.
func add(node: Node) -> Node:
	tree.root.add_child(node)
	_nodes.append(node)
	return node


## Let the physics run for some ticks.
func ticks(count: int) -> void:
	for i: int in count:
		await tree.physics_frame


func free_nodes() -> void:
	for node: Node in _nodes:
		if is_instance_valid(node):
			node.free()
	_nodes.clear()


func _prefix(message: String) -> String:
	return message + ": " if message else ""


func _place() -> String:
	for frame: Dictionary in get_stack():
		if frame["source"] != "res://tests/test_case.gd":
			return " (%s:%d)" % [frame["source"], frame["line"]]
	return ""
