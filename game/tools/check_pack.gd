extends SceneTree
## Loads every chunk that a [WorldManifest] of an exported game names. Used by export.sh.
##
## A manifest holds paths as text, so neither an export nor the start of the game misses a file far from
## the start. Run it with the exported files as the main pack.

var _chunks: int = 0
var _missing: int = 0


func _initialize() -> void:
	_search("res://")
	print("%d chunks checked, %d missing" % [_chunks, _missing])
	quit(0 if _chunks > 0 and _missing == 0 else 1)


func _search(folder: String) -> void:
	# Unlike DirAccess, this also finds the resources of an exported game.
	for file: String in ResourceLoader.list_directory(folder):
		var path: String = folder.path_join(file)
		if file.ends_with("/"):
			# The export keeps its converted copies in a hidden folder.
			if not file.begins_with("."):
				_search(path)
		elif file.get_extension() in ["tres", "res"]:
			var manifest: WorldManifest = load(path) as WorldManifest
			if manifest:
				_check(manifest)


func _check(manifest: WorldManifest) -> void:
	for key: Vector2i in manifest.chunks:
		_chunks += 1
		var path: String = manifest.chunks[key]
		if not ResourceLoader.exists(path) or load(path) is not PackedScene:
			_missing += 1
			printerr("Chunk %s of %s is missing: %s" % [key, manifest.resource_path, path])
