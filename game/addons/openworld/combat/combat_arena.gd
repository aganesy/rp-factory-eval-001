class_name CombatArena
extends RefCounted
## Knows the fighters that can hit each other. One arena usually serves a whole world.

var formula: DamageFormula = DamageFormula.new()
## What elements do to each other. Without a table they stay on a target, but never react.
var reactions: ReactionTable

var _fighters: Dictionary[StringName, CombatComponent] = {}


func add(fighter: CombatComponent) -> void:
	_fighters[fighter.id()] = fighter
	fighter.arena = self


func remove(id: StringName) -> void:
	_fighters.erase(id)


## Returns the living fighters in the tree in the order of their IDs, so that the result never depends on
## who came first. One outside the tree, such as in a chunk that is leaving, has no position.
func fighters() -> Array[CombatComponent]:
	var ids: Array[StringName] = []
	for id: StringName in _fighters.keys():
		if _fighters[id].is_present():
			ids.append(id)
		else:
			_fighters.erase(id)
	ids.sort_custom(func(a: StringName, b: StringName) -> bool: return String(a) < String(b))
	var found: Array[CombatComponent] = []
	for id: StringName in ids:
		if _fighters[id].body.is_inside_tree() and not _fighters[id].is_defeated():
			found.append(_fighters[id])
	return found


## Whether a ball at [param centre] touches the upright capsule of [param target].
static func touches(centre: Vector3, radius: float, target: CombatComponent) -> bool:
	var feet: Vector3 = target.body.global_position
	var inner: float = minf(target.stats.hurt_radius, target.stats.hurt_height / 2.0)
	var nearest: Vector3 = Vector3(feet.x, clampf(centre.y, feet.y + inner, feet.y + target.stats.hurt_height - inner), feet.z)
	return centre.distance_to(nearest) <= radius + target.stats.hurt_radius
