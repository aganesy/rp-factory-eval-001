class_name SimWorld
extends Node
## Owns the tick. Collects one command per entity, then steps all entities in the order of their IDs.

signal ticked(tick: int)

## Ticks since the start of the game. Part of the saved state.
var tick: int = 0
## Tests and replays switch this off and call [method advance] themselves.
var automatic: bool = true

var _entities: Dictionary[StringName, SimEntity] = {}
var _sources: Dictionary[StringName, CommandSource] = {}
## The sorted IDs. Empty until they are needed after a change.
var _order: Array[StringName] = []


func _physics_process(delta: float) -> void:
	if automatic:
		advance(delta)


## Adds an entity. Without a source it does nothing. Returns false if its ID is empty or taken.
## A freed entity leaves the world by itself.
func register(entity: SimEntity, source: CommandSource = null) -> bool:
	if entity.id.is_empty() or find_entity(entity.id):
		push_warning("SimWorld: an entity needs a unique ID, got '%s'" % entity.id)
		return false
	_entities[entity.id] = entity
	_order.clear()
	set_source(entity.id, source)
	return true


func unregister(id: StringName) -> void:
	_entities.erase(id)
	_sources.erase(id)
	_order.clear()


## Hands an entity to a player, an AI or a script.
func set_source(id: StringName, source: CommandSource) -> void:
	_sources[id] = source if source else CommandSource.new()


## Returns null for an unknown ID.
func find_entity(id: StringName) -> SimEntity:
	# Every AI asks in every tick, so this looks at one entity only.
	if is_instance_valid(_entities.get(id)):
		return _entities[id]
	return null


## Returns all IDs in the order in which the entities are stepped.
func ids() -> Array[StringName]:
	_forget_freed()
	if _order.is_empty():
		_order = _entities.keys()
		# StringName compares by address, which differs between runs.
		_order.sort_custom(func(a: StringName, b: StringName) -> bool: return String(a) < String(b))
	return _order.duplicate()


## Runs one tick.
func advance(delta: float) -> void:
	var order: Array[StringName] = ids()
	var commands: Dictionary[StringName, EntityCommand] = {}
	# Every decision sees the same state, whatever the order.
	for id: StringName in order:
		commands[id] = _sources[id].sample(_entities[id], tick)
	for id: StringName in order:
		# An earlier entity may have removed this one.
		if is_instance_valid(_entities.get(id)):
			_entities[id].step(commands[id], delta)
	tick += 1
	ticked.emit(tick)


func export_state() -> Dictionary:
	var states: Dictionary = {}
	for id: StringName in ids():
		states[String(id)] = _entities[id].export_state()
	return {"tick": tick, "entities": states}


## Restores the entities that exist and leaves others alone. Returns the IDs in [param state] without
## an entity, so the caller can spawn them and restore again.
func restore_state(state: Dictionary) -> Array[StringName]:
	_forget_freed()
	var missing: Array[StringName] = []
	tick = int(state["tick"])
	for key: String in state["entities"]:
		var id: StringName = StringName(key)
		if _entities.has(id):
			_entities[id].restore_state(state["entities"][key])
		else:
			missing.append(id)
	return missing


func _forget_freed() -> void:
	for id: StringName in _entities.keys():
		if not is_instance_valid(_entities[id]):
			unregister(id)
