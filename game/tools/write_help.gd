extends SceneTree
## Writes the help text of the main scene to a file, for the release notes. Used by export.sh.


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var scene: PackedScene = load(ProjectSettings.get_setting("application/run/main_scene")) as PackedScene
	var main: Node = scene.instantiate()
	root.add_child(main)
	var file: FileAccess = FileAccess.open(OS.get_cmdline_user_args()[0], FileAccess.WRITE)
	file.store_string((main.get_node("Help/Text") as Label).text + "\n")
	file.close()
	quit()
