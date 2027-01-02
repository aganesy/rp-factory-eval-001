class_name EnemyBrain
extends SimEntity
## Lets an [EnemyMind] control the [Fighter] next to this node. Both are children of the body.
##
## The mind is an entity of its own, so that it is saved like one. It looks around in one tick, and the
## fighter follows its command in the next one. Event: [code]state_changed[/code] with [code]state[/code],
## and [code]returned[/code] if it was put home because it could not walk there.

@export var settings: EnemySettings = EnemySettings.new()
## Height of the eyes, and of the point that they look at, above the feet.
@export_range(0.0, 10.0, 0.05, "or_greater", "suffix:m") var eye_height: float = 1.5
## What blocks the view. Characters never do.
@export_flags_3d_physics var sight_mask: int = 1

var mind: EnemyMind
var fighter: Fighter
## What the fighter does in the next tick.
var command: EntityCommand = EntityCommand.new()


class Source:
	extends CommandSource
	var _brain: EnemyBrain

	func _init(brain: EnemyBrain) -> void:
		_brain = brain

	func sample(_entity: SimEntity, _tick: int) -> EntityCommand:
		return _brain.command if is_instance_valid(_brain) else EntityCommand.new()


## Brings all entities below [param root] into the game and lets the brains control their fighters.
## Call it for a scene with enemies or spawn points, and in [signal WorldStreamer.chunk_loaded].
static func join(world: SimWorld, arena: CombatArena, root: Node) -> void:
	for entity: SimEntity in root.find_children("*", "SimEntity", true, false):
		if world.find_entity(entity.id) != entity:
			world.register(entity)
		if entity is Fighter:
			arena.add((entity as Fighter).combat)
	for brain: EnemyBrain in root.find_children("*", "EnemyBrain", true, false):
		world.set_source(brain.fighter.id, Source.new(brain))


func _ready() -> void:
	fighter = get_parent().find_children("*", "Fighter", false, false)[0]
	fighter.happened.connect(_on_fighter_happened)
	# The ID makes each enemy choose other ways.
	mind = EnemyMind.new(settings, body().global_position, String(id).hash())
	mind.state_changed.connect(_on_state_changed)


func body() -> CharacterBody3D:
	return get_parent() as CharacterBody3D


func _step(_command: EntityCommand, delta: float) -> void:
	if fighter.combat.is_defeated():
		command = EntityCommand.new()
		return
	command = mind.decide(look_around(), delta)
	if mind.lost:
		_go_home()


func look_around() -> EnemyView:
	var view: EnemyView = EnemyView.new()
	view.position = body().global_position
	view.yaw = fighter.heading
	if fighter.combat.current_attack():
		view.attack_time = fighter.combat.elapsed
	var target: CombatComponent = null
	if fighter.combat.arena:
		target = fighter.combat.arena.closest_opponent(fighter.combat, settings.sight_distance)
	if target:
		view.has_target = true
		view.target = target.body.global_position
		view.clear_sight = _can_see(view.position, view.target)
		view.right_height = _reaches_height_of(target)
	return view


## Whether the attack would hit the target if it stood close enough.
func _reaches_height_of(target: CombatComponent) -> bool:
	if fighter.combat.combo.is_empty():
		return true
	var attack: AttackData = fighter.combat.combo[0]
	var beside: Vector3 = target.body.global_position
	beside.y = body().global_position.y + attack.hit_offset.y
	return CombatArena.touches(beside, beside, attack.hit_radius, target)


func _can_see(from: Vector3, to: Vector3) -> bool:
	var up: Vector3 = Vector3.UP * eye_height
	var ray: PhysicsRayQueryParameters3D = PhysicsRayQueryParameters3D.create(from + up, to + up, sight_mask)
	var ignored: Array[RID] = [body().get_rid()]
	for i: int in 8:
		ray.exclude = ignored
		var hit: Dictionary = body().get_world_3d().direct_space_state.intersect_ray(ray)
		if hit.is_empty():
			return true
		if hit["collider"] is not CharacterBody3D:
			return false
		ignored.append(hit["rid"])
	return true


## The last way out if the way home is blocked.
func _go_home() -> void:
	body().global_position = mind.home
	body().reset_physics_interpolation()
	fighter.velocity = Vector3.ZERO
	mind.rest()
	command = EntityCommand.new()
	happened.emit(&"returned", {})


func _on_fighter_happened(event: StringName, data: Dictionary) -> void:
	if event == &"damaged" and fighter.combat.arena:
		var attacker: CombatComponent = fighter.combat.arena.find(StringName(data["source"]))
		if attacker and attacker.body.is_inside_tree():
			mind.notice(attacker.body.global_position, body().global_position)


func _on_state_changed(state: EnemyMind.State) -> void:
	happened.emit(&"state_changed", {"state": String(EnemyMind.State.find_key(state)).to_lower()})


func _export_state() -> Dictionary:
	return {"mind": mind.export_state(), "command": command.to_data()}


func _restore_state(data: Dictionary) -> void:
	mind.restore_state(data["mind"])
	command = EntityCommand.from_data(data["command"])
