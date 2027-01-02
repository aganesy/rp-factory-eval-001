extends GameTestCase
## The exported game holds the same scenes as the project.

## Prints the properties that are set in each scene. Runs within the exported files.
const LIST: String = """extends SceneTree

func _initialize() -> void:
	for file: String in OS.get_cmdline_user_args():
		var scene: PackedScene = load(file) as PackedScene
		if scene == null:
			print("SET ", file, " is missing")
			continue
		var state: SceneState = scene.get_state()
		for node: int in state.get_node_count():
			for i: int in state.get_node_property_count(node):
				print("SET ", file, " ", state.get_node_path(node), " ", state.get_node_property_name(node, i))
	quit()
"""


func test_export_keeps_all_properties_of_all_scenes() -> void:
	var folder: DirAccess = DirAccess.create_temp("export")
	var pack: String = folder.get_current_dir().path_join("game.pck")
	_run(["--path", ProjectSettings.globalize_path("res://"), "--export-pack", "Linux", pack])
	if not FileAccess.file_exists(pack):
		check(false, "nothing was exported")
		return
	var script: String = folder.get_current_dir().path_join("list.gd")
	var file: FileAccess = FileAccess.open(script, FileAccess.WRITE)
	file.store_string(LIST)
	file.close()
	var scenes: PackedStringArray = _scenes("res://demo")
	check("res://demo/main.tscn" in scenes)
	var arguments: PackedStringArray = ["--script", script, "--"]
	arguments.append_array(scenes)
	var source: PackedStringArray = _run(PackedStringArray(["--path", ProjectSettings.globalize_path("res://")]) + arguments)
	var exported: PackedStringArray = _run(PackedStringArray(["--main-pack", pack]) + arguments)
	check(source.size() > scenes.size(), "no properties were found")
	for line: String in source:
		check(line in exported, "lost in the export: " + line)


## Returns the lines of the output that the script above has written.
func _run(arguments: PackedStringArray) -> PackedStringArray:
	var output: Array = []
	OS.execute(OS.get_executable_path(), PackedStringArray(["--headless"]) + arguments, output, true)
	var lines: PackedStringArray = []
	for line: String in String(output[0]).split("\n"):
		if line.begins_with("SET "):
			lines.append(line)
	return lines


func _scenes(folder: String) -> PackedStringArray:
	var files: PackedStringArray = []
	for name: String in DirAccess.get_files_at(folder):
		if name.get_extension() == "tscn":
			files.append(folder.path_join(name))
	for name: String in DirAccess.get_directories_at(folder):
		files.append_array(_scenes(folder.path_join(name)))
	return files
