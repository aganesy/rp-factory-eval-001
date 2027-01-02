class_name CombatArena
extends RefCounted
## Knows the fighters that can hit each other. One arena usually serves a whole world.

var formula: DamageFormula = DamageFormula.new()
## What elements do to each other. Without a table they stay on a target, but never react.
var reactions: ReactionTable

## Weak references, because each fighter refers to its arena.
var _fighters: Dictionary[StringName, WeakRef] = {}
## IDs of the fighters in each team, so that nobody has to look for opponents among its allies.
var _teams: Dictionary[StringName, Dictionary] = {}


func add(fighter: CombatComponent) -> void:
	remove(fighter.id())
	_fighters[fighter.id()] = weakref(fighter)
	_teams.get_or_add(fighter.stats.team, {})[fighter.id()] = true
	fighter.arena = self


func remove(id: StringName) -> void:
	_fighters.erase(id)
	for team: StringName in _teams.keys():
		if _teams[team].erase(id) and _teams[team].is_empty():
			_teams.erase(team)


## Returns null for a fighter that is not here any more.
func find(id: StringName) -> CombatComponent:
	var fighter: CombatComponent = _fighters[id].get_ref() if _fighters.has(id) else null
	return fighter if fighter and fighter.is_present() else null


## Returns the living fighter of another team that is closest to [param seeker], or null if none is within
## [param distance]. Every enemy may ask in every tick, so give large groups a team.
func closest_opponent(seeker: CombatComponent, distance: float) -> CombatComponent:
	var from: Vector3 = seeker.body.global_position
	var closest: CombatComponent = null
	var best: float = distance * distance
	for team: StringName in _teams:
		if team == seeker.stats.team and not team.is_empty():
			continue
		for id: StringName in _teams[team]:
			var fighter: CombatComponent = find(id)
			if fighter == null or fighter == seeker or fighter.is_defeated() or not fighter.body.is_inside_tree():
				continue
			var away: float = from.distance_squared_to(fighter.body.global_position)
			if away < best or away == best and (closest == null or String(id) < String(closest.id())):
				best = away
				closest = fighter
	return closest


## Returns the living fighters in the tree in the order of their IDs, so that the result never depends on
## who came first. One outside the tree, such as in a chunk that is leaving, has no position.
func fighters() -> Array[CombatComponent]:
	var ids: Array[StringName] = []
	for id: StringName in _fighters.keys():
		if find(id):
			ids.append(id)
		else:
			remove(id)
	ids.sort_custom(func(a: StringName, b: StringName) -> bool: return String(a) < String(b))
	var found: Array[CombatComponent] = []
	for id: StringName in ids:
		var fighter: CombatComponent = find(id)
		if fighter.body.is_inside_tree() and not fighter.is_defeated():
			found.append(fighter)
	return found


## Whether a ball that moves from [param from] to [param to] touches the upright capsule of [param target].
static func touches(from: Vector3, to: Vector3, radius: float, target: CombatComponent) -> bool:
	var feet: Vector3 = target.body.global_position
	var inner: float = minf(target.stats.hurt_radius, target.stats.hurt_height / 2.0)
	var nearest: PackedVector3Array = Geometry3D.get_closest_points_between_segments(from, to,
			feet + Vector3.UP * inner, feet + Vector3.UP * (target.stats.hurt_height - inner))
	return nearest[0].distance_to(nearest[1]) <= radius + target.stats.hurt_radius
