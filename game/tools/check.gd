extends SceneTree
## Loads the files after `--`, or every script, scene and resource of the project without any.
## Exits with 1 if one of them is broken. Runs no test.

const Errors: GDScript = preload("res://tools/errors.gd")
const TYPES: PackedStringArray = ["gd", "tscn", "tres", "gdshader"]


func _initialize() -> void:
	var errors: Errors = Errors.new()
	OS.add_logger(errors)
	var files: PackedStringArray = OS.get_cmdline_user_args()
	if files.is_empty():
		files = find("res://")
	var broken: int = 0
	for file: String in files:
		var resource: Resource = load(file)
		var found: PackedStringArray = errors.take()
		if resource == null or not found.is_empty():
			broken += 1
			print("BROKEN ", file)
			for message: String in found:
				print("  ", message)
	OS.remove_logger(errors)
	print("%d files checked, %d broken" % [files.size(), broken])
	quit(1 if broken or files.is_empty() else 0)


static func find(folder: String) -> PackedStringArray:
	var files: PackedStringArray = []
	for name: String in DirAccess.get_files_at(folder):
		if name.get_extension() in TYPES:
			files.append(folder.path_join(name))
	for name: String in DirAccess.get_directories_at(folder):
		if not name.begins_with("."):
			files.append_array(find(folder.path_join(name)))
	return files
