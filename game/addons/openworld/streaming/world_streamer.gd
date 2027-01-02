class_name WorldStreamer
extends Node3D
## Keeps the chunks around a focus point in the tree.
##
## Chunks load in the background and join the tree a few per tick, nearest first. Only the ground next
## to the focus is never left to chance: if it is not there yet, the game waits for it.
## The [SimEntity] nodes of a chunk join [member world] and keep their state while the chunk is away.

## The chunk is in the tree, with the saved state of its entities. An AI can take them over here.
signal chunk_loaded(key: Vector2i, chunk: Node3D)
## The chunk is about to leave the tree. The state of its entities is already saved.
signal chunk_unloading(key: Vector2i, chunk: Node3D)
## The chunk stays empty. It is tried again after the focus has been out of its reach.
signal chunk_failed(key: Vector2i, path: String)

@export var manifest: WorldManifest
## Usually the player. Without it, call [method update] or [method ensure_ground] instead.
@export var focus: Node3D
@export var world: SimWorld
## Chunks up to this many steps away from that of the focus are loaded, also diagonally.
@export_range(1, 16) var load_radius: int = 2
## Chunks further away are unloaded. It is at least one more than [member load_radius], so that
## moving back and forth on a border reloads nothing.
@export_range(2, 17) var unload_radius: int = 3
## The most chunks that join, and the most that leave, in one tick.
@export_range(1, 16) var changes_per_tick: int = 1
## The ground within this many metres of the focus is always present. It must exceed the size of the
## player plus the longest way in one tick.
@export_range(0.0, 64.0) var ground_margin: float = 4.0
## Without it, chunks join at the same ticks on every computer, as replays need, but loading can stutter.
@export var background: bool = true

var _chunks: Dictionary[Vector2i, Node3D] = {}
var _broken: Dictionary[Vector2i, bool] = {}
## Loads in progress and finished ones, by path, since several chunks can share a scene.
var _requested: Dictionary[String, bool] = {}
var _scenes: Dictionary[String, PackedScene] = {}
## The entities with which each present chunk started. The values can be freed objects.
var _members: Dictionary[Vector2i, Dictionary] = {}
## State by chunk and entity ID. An entity that is gone for good has null.
var _states: Dictionary[Vector2i, Dictionary] = {}


func _init() -> void:
	# The ground must be there before SimWorld moves anything in the same tick.
	process_physics_priority = -100


func _physics_process(_delta: float) -> void:
	if is_instance_valid(focus):
		update(focus.global_position)


func _exit_tree() -> void:
	for path: String in _requested:
		ResourceLoader.load_threaded_get(path)  # A load cannot be cancelled, only awaited.
	_requested.clear()
	_scenes.clear()


## Does the work of one tick for a focus at this global position.
func update(at: Vector3) -> void:
	if manifest == null:
		return
	at = to_local(at)
	ensure_ground(to_global(at))
	var centre: Vector2i = manifest.key_at(at)
	_unload_far(centre)
	var reach: Vector2i = Vector2i(load_radius, load_radius)
	var wanted: Array[Vector2i] = []
	for key: Vector2i in manifest.keys_between(centre - reach, centre + reach):
		if not _chunks.has(key) and not _broken.has(key):
			wanted.append(key)
	wanted.sort_custom(func(a: Vector2i, b: Vector2i) -> bool: return _before(a, b, at))
	_drop_unwanted(wanted)
	var changes: int = 0
	for key: Vector2i in wanted:
		var path: String = manifest.chunks[key]
		if changes < changes_per_tick and _is_ready(key, path):
			_add(key, _take(path))
			changes += 1


## Loads the ground around a global position at once, before something is placed there, such as after
## a teleport or from a save. Returns false if there is none at this position.
func ensure_ground(at: Vector3) -> bool:
	if manifest == null:
		return false
	at = to_local(at)
	for key: Vector2i in manifest.keys_near(at, ground_margin):
		if not _chunks.has(key) and not _broken.has(key):
			var path: String = manifest.chunks[key]
			if _exists(key, path):
				_add(key, _take(path))
	return _chunks.has(manifest.key_at(at))


## Returns null if the chunk is not in the tree.
func find_chunk(key: Vector2i) -> Node3D:
	return _chunks.get(key)


func loaded_keys() -> Array[Vector2i]:
	return _chunks.keys()


## Returns the state of the entities of all chunks that were ever present, as plain data.
func export_state() -> Dictionary:
	for key: Vector2i in _chunks:
		_remember(key)
	var chunks: Dictionary = {}
	for key: Vector2i in _states:
		chunks["%d,%d" % [key.x, key.y]] = _states[key].duplicate(true)
	return {"chunks": chunks}


## Replaces the state of all entities in chunks. The present chunks leave at once and load again with
## the new state, so call [method ensure_ground] before placing the player.
func restore_state(state: Dictionary) -> void:
	for key: Vector2i in _chunks.keys():
		_remove(key)
	_states.clear()
	for name_of_key: String in state["chunks"]:
		var parts: PackedStringArray = name_of_key.split(",")
		_states[Vector2i(int(parts[0]), int(parts[1]))] = state["chunks"][name_of_key].duplicate(true)


func _before(a: Vector2i, b: Vector2i, at: Vector3) -> bool:
	var first: float = manifest.centre_of(a).distance_squared_to(Vector3(at.x, 0.0, at.z))
	var second: float = manifest.centre_of(b).distance_squared_to(Vector3(at.x, 0.0, at.z))
	return a < b if is_equal_approx(first, second) else first < second


func _unload_far(centre: Vector2i) -> void:
	var limit: int = maxi(unload_radius, load_radius + 1)
	var far: Array[Vector2i] = []
	for key: Vector2i in _chunks:
		if _steps(key, centre) > limit:
			far.append(key)
	far.sort_custom(func(a: Vector2i, b: Vector2i) -> bool: return _steps(a, centre) > _steps(b, centre))
	for key: Vector2i in far.slice(0, changes_per_tick):
		_remember(key)
		_remove(key)
	for key: Vector2i in _broken.keys():
		if _steps(key, centre) > limit:
			_broken.erase(key)


static func _steps(a: Vector2i, b: Vector2i) -> int:
	return maxi(absi(a.x - b.x), absi(a.y - b.y))


## Starts the load of a chunk if necessary, and tells whether it can join now.
func _is_ready(key: Vector2i, path: String) -> bool:
	if _scenes.has(path):
		return true
	if not _requested.has(path):
		if not _exists(key, path):
			return false
		if not background:
			return true
		if ResourceLoader.load_threaded_request(path, "PackedScene") != OK:
			_fail(key, "the load cannot start")
			return false
		_requested[path] = true
	return ResourceLoader.load_threaded_get_status(path) != ResourceLoader.THREAD_LOAD_IN_PROGRESS


func _exists(key: Vector2i, path: String) -> bool:
	if _scenes.has(path) or _requested.has(path) or ResourceLoader.exists(path):
		return true
	_fail(key, "the file is missing")
	return false


## Returns the scene of a chunk, if necessary after waiting for it, or null for a broken file.
func _take(path: String) -> PackedScene:
	if _requested.has(path):
		_requested.erase(path)
		_scenes[path] = ResourceLoader.load_threaded_get(path) as PackedScene
	elif not _scenes.has(path):
		_scenes[path] = load(path) as PackedScene
	return _scenes[path]


## Forgets loads that the focus has left behind, and scenes whose chunks are all present.
func _drop_unwanted(wanted: Array[Vector2i]) -> void:
	var paths: Dictionary[String, bool] = {}
	for key: Vector2i in wanted:
		paths[manifest.chunks[key]] = true
	for path: String in _requested.keys():
		if not paths.has(path) and ResourceLoader.load_threaded_get_status(path) != ResourceLoader.THREAD_LOAD_IN_PROGRESS:
			_requested.erase(path)
			ResourceLoader.load_threaded_get(path)
	for path: String in _scenes.keys():
		if not paths.has(path):
			_scenes.erase(path)


func _add(key: Vector2i, scene: PackedScene) -> void:
	var node: Node = scene.instantiate() if scene and scene.can_instantiate() else null
	var chunk: Node3D = node as Node3D
	if node and chunk == null:
		node.free()
		_fail(key, "the root of the scene is no Node3D")
		return
	if chunk == null:
		_fail(key, "the file is broken")
		return
	chunk.name = "Chunk_%d_%d" % [key.x, key.y]
	chunk.position = manifest.centre_of(key)
	add_child(chunk)
	_chunks[key] = chunk
	_members[key] = {}
	var states: Dictionary = _states.get(key, {})
	for found: Variant in chunk.find_children("*", "SimEntity", true, false):
		if not is_instance_valid(found):
			continue  # It was part of an entity that is gone for good.
		var entity: SimEntity = found
		var id: String = String(entity.id)
		if states.has(id) and states[id] == null:
			_body_or_entity(entity, chunk).free()
			continue
		if world and not world.register(entity):
			continue  # SimWorld has reported the ID.
		_members[key][id] = entity
		if states.has(id):
			entity.restore_state(states[id])
	chunk_loaded.emit(key, chunk)


## The body that an entity moves is useless without it, and would stand there as an empty shell.
static func _body_or_entity(entity: SimEntity, chunk: Node3D) -> Node:
	var parent: Node = entity.get_parent()
	return parent if parent is PhysicsBody3D and parent != chunk else entity


func _fail(key: Vector2i, reason: String) -> void:
	_broken[key] = true
	var path: String = manifest.chunks[key]
	push_error("WorldStreamer: chunk %s stays empty, %s: %s" % [key, reason, path])
	chunk_failed.emit(key, path)


func _remember(key: Vector2i) -> void:
	var states: Dictionary = {}
	for id: String in _members[key]:
		var entity: Variant = _members[key][id]
		# One that was freed or has moved to another parent must not appear a second time.
		var stays: bool = is_instance_valid(entity) and not entity.is_queued_for_deletion() and _chunks[key].is_ancestor_of(entity)
		states[id] = entity.export_state() if stays else null
	# An entity that was removed during an earlier visit is no member any more.
	for id: String in _states.get(key, {}):
		if not states.has(id):
			states[id] = _states[key][id]
	_states[key] = states


func _remove(key: Vector2i) -> void:
	var chunk: Node3D = _chunks[key]
	chunk_unloading.emit(key, chunk)
	for id: String in _members[key]:
		var entity: Variant = _members[key][id]
		if world and is_instance_valid(entity) and chunk.is_ancestor_of(entity):
			world.unregister(StringName(id))
	_members.erase(key)
	_chunks.erase(key)
	remove_child(chunk)
	chunk.queue_free()
