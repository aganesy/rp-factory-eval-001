class_name SaveGame
extends RefCounted
## Writes and reads save slots. Each system registers a section with a version of its own.
##
## A file holds JSON only, so loading one never creates scripts or objects. Its first line has a
## checksum of the rest. A write goes to a second file first and then replaces the slot in one step,
## so an interruption leaves the previous save as it was.

enum Result {
	OK,
	MISSING,  ## There is no such save.
	DAMAGED,  ## The file is incomplete or changed, or a system cannot read its section.
	NEWER,  ## A later version of the game wrote it.
	FAILED,  ## The disk refused, or a system exported something that is no plain data.
}

signal saved(slot: String)
signal loaded(slot: String)

const FORMAT: int = 1
const AUTOSAVE: String = "autosave"

var folder: String = "user://saves"
## What went wrong in the last call, for the log and for support. Empty after a success.
var error: String = ""

var _sections: Dictionary[String, Dictionary] = {}
## Sections of the loaded save that no system claimed. The next save keeps them.
var _unclaimed: Dictionary = {}


## Adds a system. [param export] returns plain data and [param restore] gets it back.
## [param migrate] turns (data, from_version) into the data of the next version, and runs once per step.
func register(name: String, version: int, export: Callable, restore: Callable, migrate: Callable = Callable()) -> void:
	assert(version > 0 and not _sections.has(name), "a section needs a name of its own and a version from 1")
	_sections[name] = {"version": version, "export": export, "restore": restore, "migrate": migrate}


## Adds the sections of the world: every entity in [param world] and, with a [param streamer], all
## chunks that have been present. When loading, the ground at the saved position of [param player]
## is there before any entity returns. Entities that the game spawns itself must exist before loading.
func register_world(world: SimWorld, player: StringName, streamer: WorldStreamer = null) -> void:
	if streamer:
		register("chunks", 1, streamer.export_state, streamer.restore_state)
	register("world", 1, world.export_state, func(state: Dictionary) -> void:
		var at: Variant = state["entities"].get(String(player), {}).get("position")
		if streamer and at:
			streamer.ensure_ground(Vector3(at[0], at[1], at[2]))
		world.restore_state(state))


## Writes all sections to a slot and keeps the previous save as its backup. A damaged or newer save is
## left alone unless [param replace] is set, which is for a player who has agreed to lose it.
func save(slot: String, replace: bool = false) -> Result:
	error = ""
	if not _is_slot(slot):
		return _fail(Result.FAILED, "'%s' is no name for a slot" % slot)
	_recover(slot)
	var previous: Dictionary = _examine(_path(slot))
	if previous["result"] in [Result.DAMAGED, Result.NEWER] and not replace:
		return _fail(previous["result"], "the slot holds a save that cannot be read: " + previous["error"])
	var sections: Dictionary = _unclaimed.duplicate(true)
	for name: String in _sections:
		var data: Variant = _sections[name]["export"].call()
		var problem: String = _not_plain(data, name)
		if problem:
			return _fail(Result.FAILED, problem)
		sections[name] = {"version": _sections[name]["version"], "data": data}
	var body: String = JSON.stringify({"sections": sections}, "", true, true)
	var header: String = JSON.stringify({"format": FORMAT, "sha256": body.sha256_text()})
	if DirAccess.make_dir_recursive_absolute(folder) != OK:
		return _fail(Result.FAILED, "the folder %s cannot be created" % folder)
	var fresh: String = _path(slot) + ".new"
	if not _write(fresh, header + "\n" + body) or _read(fresh)["result"] != Result.OK:
		DirAccess.remove_absolute(fresh)
		return _fail(Result.FAILED, "%s cannot be written" % fresh)
	# Only a good save becomes the backup. Each rename replaces its target in one step.
	if previous["result"] == Result.OK:
		var copy: String = _path(slot) + ".copy"
		if DirAccess.copy_absolute(_path(slot), copy) != OK or DirAccess.rename_absolute(copy, _path(slot, true)) != OK:
			return _fail(Result.FAILED, "the backup of %s cannot be written" % slot)
	if DirAccess.rename_absolute(fresh, _path(slot)) != OK:
		return _fail(Result.FAILED, "%s cannot be replaced" % _path(slot))
	saved.emit(slot)
	return Result.OK


## Restores all sections in the order of their registration. Nothing is restored if any part of the
## save cannot be read. A system without a section in the save keeps its present state.
func load_slot(slot: String, from_backup: bool = false) -> Result:
	error = ""
	if not _is_slot(slot):
		return _fail(Result.MISSING, "'%s' is no name for a slot" % slot)
	_recover(slot)
	var file: Dictionary = _examine(_path(slot, from_backup))
	if file["result"] != Result.OK:
		return _fail(file["result"], file["error"])
	var sections: Dictionary = file["sections"]
	var ready: Dictionary[String, Variant] = {}
	for name: String in _sections:
		if not sections.has(name):
			continue
		var version: int = int(sections[name]["version"])
		var data: Variant = sections[name]["data"]
		for step: int in range(version, _sections[name]["version"]):
			var migrate: Callable = _sections[name]["migrate"]
			data = migrate.call(data, step) if migrate.is_valid() else null
			if data == null:
				return _fail(Result.DAMAGED, "section %s cannot be migrated from version %d" % [name, step])
		ready[name] = data
	_unclaimed.clear()
	for name: String in sections:
		if not _sections.has(name):
			_unclaimed[name] = sections[name]
	for name: String in _sections:
		if ready.has(name):
			_sections[name]["restore"].call(ready[name])
	loaded.emit(slot)
	return Result.OK


## Forgets the sections that only the previous game had. Call it when a new game starts.
func start_new_game() -> void:
	_unclaimed.clear()


## Saves to a slot of its own. Call it at checkpoints, or connect it to a signal.
func autosave() -> Result:
	return save(AUTOSAVE)


func slots() -> PackedStringArray:
	var found: PackedStringArray = []
	if not DirAccess.dir_exists_absolute(folder):
		return found
	for name: String in DirAccess.get_files_at(folder):
		if _is_slot(name.get_slice(".", 0)):
			_recover(name.get_slice(".", 0))
	for name: String in DirAccess.get_files_at(folder):
		if name.get_extension() == "save":
			found.append(name.get_basename())
	return found


## Says whether a slot can be loaded, without loading it.
func inspect(slot: String, backup: bool = false) -> Result:
	if not _is_slot(slot):
		return Result.MISSING
	_recover(slot)
	return _examine(_path(slot, backup))["result"]


func delete(slot: String) -> void:
	if _is_slot(slot):
		# The slot goes last. Without it, the others would bring it back.
		for path: String in [_path(slot) + ".new", _path(slot, true), _path(slot)]:
			if FileAccess.file_exists(path):
				DirAccess.remove_absolute(path)


## Brings back a slot whose file is gone, as an interruption can leave it: where a rename cannot replace
## a file, the old one is removed first. Then the new one is complete, or else the backup is the last save.
func _recover(slot: String) -> void:
	if FileAccess.file_exists(_path(slot)):
		return
	var fresh: String = _path(slot) + ".new"
	if _read(fresh)["result"] == Result.OK:
		DirAccess.rename_absolute(fresh, _path(slot))
	elif _read(_path(slot, true))["result"] in [Result.OK, Result.NEWER]:
		var copy: String = _path(slot) + ".copy"
		if DirAccess.copy_absolute(_path(slot, true), copy) == OK:
			DirAccess.rename_absolute(copy, _path(slot))


## Reads a file and compares its sections with the systems of this game.
func _examine(path: String) -> Dictionary:
	var file: Dictionary = _read(path)
	for name: String in file.get("sections", {}):
		var version: int = int(file["sections"][name]["version"])
		if _sections.has(name) and version > _sections[name]["version"]:
			return {"result": Result.NEWER, "error": "section %s of %s has version %d, this game knows %d" % [
					name, path, version, _sections[name]["version"]]}
	return file


func _path(slot: String, backup: bool = false) -> String:
	return folder.path_join(slot + (".backup" if backup else ".save"))


## A name becomes part of a path, so it may hold nothing that has a meaning there.
static func _is_slot(slot: String) -> bool:
	return RegEx.create_from_string("^[A-Za-z0-9_-]{1,64}\\z").search(slot) != null


func _fail(result: Result, message: String) -> Result:
	error = message
	push_error("SaveGame: " + message)
	return result


static func _write(path: String, text: String) -> bool:
	var file: FileAccess = FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return false
	var written: bool = file.store_string(text)
	file.flush()
	written = written and file.get_error() == OK
	file.close()
	return written


static func _read(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {"result": Result.MISSING, "error": "%s does not exist" % path}
	var bytes: PackedByteArray = FileAccess.get_file_as_bytes(path)
	var end: int = bytes.find(10)
	var header: Variant = _parse(bytes.slice(0, maxi(end, 0)))
	if not header is Dictionary or not header.get("format") is float:
		return {"result": Result.DAMAGED, "error": "%s is no save" % path}
	if header["format"] > FORMAT:
		return {"result": Result.NEWER, "error": "%s has format %d, this game knows %d" % [path, header["format"], FORMAT]}
	var body: PackedByteArray = bytes.slice(end + 1)
	var content: Variant = _parse(body) if _hash(body) == header.get("sha256") else null
	if not content is Dictionary or not _has_sections(content):
		return {"result": Result.DAMAGED, "error": "%s is damaged" % path}
	return {"result": Result.OK, "error": "", "sections": content["sections"]}


static func _parse(bytes: PackedByteArray) -> Variant:
	var json: JSON = JSON.new()  # Unlike JSON.parse_string, this reports nothing to the log.
	return json.data if json.parse(bytes.get_string_from_utf8()) == OK else null


static func _hash(bytes: PackedByteArray) -> String:
	var context: HashingContext = HashingContext.new()
	context.start(HashingContext.HASH_SHA256)
	if not bytes.is_empty():
		context.update(bytes)
	return context.finish().hex_encode()


static func _has_sections(content: Dictionary) -> bool:
	if not content.get("sections") is Dictionary:
		return false
	for name: Variant in content["sections"]:
		var section: Variant = content["sections"][name]
		if not section is Dictionary or not section.get("version") is float or not section.has("data"):
			return false
	return true


## Returns where a value holds something that JSON would change, or an empty text.
static func _not_plain(value: Variant, place: String) -> String:
	match typeof(value):
		TYPE_NIL, TYPE_BOOL, TYPE_STRING:
			return ""
		TYPE_INT:
			return "" if absi(value) <= 1 << 53 else "%s holds an integer that JSON rounds" % place
		TYPE_FLOAT:
			return "" if is_finite(value) else "%s holds no finite number" % place
		TYPE_ARRAY:
			for i: int in value.size():
				var problem: String = _not_plain(value[i], "%s[%d]" % [place, i])
				if problem:
					return problem
			return ""
		TYPE_DICTIONARY:
			for key: Variant in value:
				if not key is String:
					return "%s has the key %s, which is no text" % [place, key]
				var problem: String = _not_plain(value[key], "%s.%s" % [place, key])
				if problem:
					return problem
			return ""
	return "%s holds a %s, which is no plain data" % [place, type_string(typeof(value))]
