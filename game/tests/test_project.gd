extends GameTestCase
## Rules for the whole project.


func test_main_scene_starts() -> void:
	var path: String = ProjectSettings.get_setting("application/run/main_scene")
	var scene: PackedScene = load(path) as PackedScene
	check(scene != null, "main scene is missing")
	var main: Node = add(scene.instantiate())
	await ticks(2)
	check(main.is_inside_tree())


func test_addon_is_enabled() -> void:
	var enabled: PackedStringArray = ProjectSettings.get_setting("editor_plugins/enabled")
	check("res://addons/openworld/plugin.cfg" in enabled)


func test_addon_does_not_depend_on_the_rest_of_the_project() -> void:
	var files: PackedStringArray = _files("res://addons/openworld")
	check("res://addons/openworld/plugin.gd" in files, "the addon was not searched")
	for file: String in files:
		if file.get_extension() in ["gd", "tscn", "tres", "gdshader", "cfg"]:
			var text: String = FileAccess.get_file_as_string(file)
			for other: String in ["res://demo", "res://tests", "res://tools"]:
				check(not other in text, "%s refers to %s" % [file, other])


func _files(folder: String) -> PackedStringArray:
	var files: PackedStringArray = []
	for name: String in DirAccess.get_files_at(folder):
		files.append(folder.path_join(name))
	for name: String in DirAccess.get_directories_at(folder):
		files.append_array(_files(folder.path_join(name)))
	return files
