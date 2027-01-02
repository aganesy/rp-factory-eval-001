extends Logger
## Collects engine and script errors. GDScript has no exceptions, so without this
## a function that stops at an error looks like one that succeeded.

var _mutex: Mutex = Mutex.new()
var _messages: PackedStringArray = []


func _log_error(function: String, file: String, line: int, code: String, rationale: String,
		_editor_notify: bool, error_type: int, _backtraces: Array[ScriptBacktrace]) -> void:
	if error_type == ERROR_TYPE_WARNING:
		return
	var message: String = rationale if rationale else code
	# Errors can come from any thread.
	_mutex.lock()
	_messages.append("%s (%s:%d in %s)" % [message, file, line, function])
	_mutex.unlock()


## Return the errors since the last call.
func take() -> PackedStringArray:
	_mutex.lock()
	var found: PackedStringArray = _messages.duplicate()
	_messages.clear()
	_mutex.unlock()
	return found
