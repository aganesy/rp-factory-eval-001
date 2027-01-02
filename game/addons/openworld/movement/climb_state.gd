class_name ClimbState
extends MovementState
## Climbs surfaces that are too steep to walk on, and over their top edge.
##
## Walking or flying against a wall takes hold of it. Toward the wall is up, away from it is down. Jump leaps
## up, interact lets go. Without stamina the character falls.

## Put a body into this group if it cannot be climbed. Bodies that move an entity never can.
const BLOCKED_GROUP: StringName = &"not_climbable"
## A surface may lean over by this angle from the horizontal plane, in radians. Beyond it is a ceiling.
const MAX_ANGLE: float = PI * 2.0 / 3.0
## On the ground the body must touch the wall. Otherwise the next steps of a stair would count as one.
const TOUCH: float = 0.05
## Distance that the body keeps from the wall.
const GAP: float = 0.03
## Height above the ground at which it goes over the edge, which is rarely even. Then it settles down.
const CLEARANCE: float = 0.15
## Heights at which the body looks for a wall, as parts of its own.
const CHEST: float = 0.6
const KNEE: float = 0.25

var settings: ClimbSettings

var _normal: Vector3 = Vector3.ZERO
var _jump_left: float = 0.0
var _let_go: bool = false
## Points that remain on the way over the edge.
var _way: PackedVector3Array = []


func _init(p_settings: ClimbSettings = ClimbSettings.new()) -> void:
	settings = p_settings


func _name() -> StringName:
	return &"climb"


func _priority() -> int:
	return 10


func _can_start(motor: CharacterMotor, command: EntityCommand) -> bool:
	if not motor.is_free() or motor.stamina and not motor.stamina.available():
		return false
	if _let_go and not motor.grounded and (motor.state == _name() or motor.time_in_state < settings.let_go_time):
		return false
	var wall: Dictionary = _wall_ahead(motor, command)
	# Beside the edge of a wall a slanted look still meets it, but there is nothing to hold on to.
	return not wall.is_empty() and not _wall(motor, Vector3.ZERO, -_flat(wall["normal"])).is_empty()


func _enter(motor: CharacterMotor, _previous: StringName) -> void:
	_jump_left = 0.0
	_let_go = false
	_way.clear()
	_normal = Vector3.ZERO
	motor.velocity = Vector3.ZERO
	motor.grounded = false


func _step(motor: CharacterMotor, command: EntityCommand, delta: float) -> bool:
	if not motor.is_free():
		return false  # Defeated on the wall.
	if not _way.is_empty():
		return _go_over(motor, delta)
	var wall: Dictionary = _wall_ahead(motor, command) if _normal.is_zero_approx() else _wall(motor, Vector3.ZERO, -_flat(_normal))
	if wall.is_empty():
		_normal = Vector3.ZERO  # If it takes hold again at once, it looks for another wall.
		return false
	if motor.just_pressed(EntityCommand.Action.INTERACT):
		_let_go = true
		return false
	_normal = wall["normal"]
	motor.turn_to(-_flat(_normal), delta)
	if motor.wants_jump() and _jump_left <= 0.0:
		motor.use_jump()
		if motor.stamina == null or motor.stamina.pay(settings.jump_cost):
			_jump_left = settings.jump_time
			motor.happened.emit(&"wall_jumped", {})
	var right: Vector3 = Vector3.UP.cross(_normal).normalized()
	var wanted: Vector2 = _wanted(motor.direction(command), right) * settings.speed
	var climbs: bool = not wanted.is_zero_approx()
	if _jump_left > 0.0:
		wanted.y = maxf(wanted.y, settings.jump_speed * _jump_left / settings.jump_time)
		_jump_left -= delta
		# A rounding remainder must not add a tick.
		if _jump_left < delta * 0.01:
			_jump_left = 0.0
	if wanted.x != 0.0:
		var side: Vector3 = right * signf(wanted.x)
		var corner: Dictionary = _wall(motor, Vector3.ZERO, side)
		if not corner.is_empty():
			# Between two walls, each one leads to the other. The one that the way points at more decides.
			var way_in: Vector3 = motor.direction(command)
			if way_in.dot(-_flat(corner["normal"])) > way_in.dot(-_flat(_normal)):
				_normal = corner["normal"]
				return true
			wanted.x = 0.0
		elif _wall(motor, side * absf(wanted.x) * delta, -_flat(_normal)).is_empty():
			wanted.x = 0.0
	if wanted.y > 0.0 and _is_near_top(motor):
		_way = _find_way_over(motor)
		if not _way.is_empty():
			return _go_over(motor, delta)
		# Without room on top, the way up ends where the chest would pass the edge.
		if _wall(motor, Vector3.UP * wanted.y * delta, -_flat(_normal), [CHEST]).is_empty():
			wanted.y = 0.0
			_jump_left = 0.0
	# Keep the distance to the wall, also on one that leans or curves.
	var pull: float = clampf((float(wall["gap"]) - GAP) / delta, -settings.speed, settings.speed)
	motor.velocity = right * wanted.x + _normal.cross(right) * wanted.y - _flat(_normal) * pull
	var start: Vector3 = motor.body().global_position
	motor.move(delta, false)
	# Only the way that it really makes costs something, and the one of a jump is paid already.
	var way: float = (motor.body().global_position - start).slide(_normal).length() if climbs else 0.0
	return _spend(motor, minf(way / settings.speed, delta) * settings.climb_cost) and not motor.grounded


func _exit(motor: CharacterMotor, _next: StringName) -> void:
	_way.clear()
	_jump_left = 0.0
	# The pull toward the wall must not become a push.
	motor.velocity = Vector3.ZERO


func _export_state() -> Dictionary:
	var way: Array = []
	for point: Vector3 in _way:
		way.append(_to_data(point))
	return {"normal": _to_data(_normal), "jump_left": _jump_left, "let_go": _let_go, "way": way}


func _restore_state(state: Dictionary) -> void:
	_normal = _from_data(state["normal"])
	_jump_left = state["jump_left"]
	_let_go = state["let_go"]
	_way.clear()
	for point: Array in state["way"]:
		_way.append(_from_data(point))


## Sideways and up along the wall, for a direction in the world.
func _wanted(direction: Vector3, right: Vector3) -> Vector2:
	return Vector2(direction.dot(right), direction.dot(-_flat(_normal)))


## Returns false if the character is too tired to hold on.
func _spend(motor: CharacterMotor, amount: float) -> bool:
	if motor.stamina == null:
		return true
	motor.stamina.hold()
	return motor.stamina.drain(amount)


func _go_over(motor: CharacterMotor, delta: float) -> bool:
	if motor.stamina:
		motor.stamina.hold()
	# The way was checked with the shape of the body, so it does not slide along the edge.
	var body: CharacterBody3D = motor.body()
	body.global_position = body.global_position.move_toward(_way[0], settings.vault_speed * delta)
	if body.global_position.is_equal_approx(_way[0]):
		_way.remove_at(0)
	if _way.is_empty():
		motor.velocity = Vector3.ZERO
		motor.move(delta, true)
		return false
	return true


func _is_near_top(motor: CharacterMotor) -> bool:
	var head: Vector3 = motor.body().global_position + Vector3.UP * settings.height
	var ahead: float = settings.radius + settings.reach * 2.0 + maxf(_lean(_normal), 0.0) * settings.height
	return _ray(motor, head, head - _flat(_normal) * ahead).is_empty()


## Returns the points over the edge, or none without ground or room on top.
func _find_way_over(motor: CharacterMotor) -> PackedVector3Array:
	var nearest: float = settings.radius + GAP
	var farthest: float = nearest + settings.reach + maxf(_lean(_normal), 0.0) * settings.height
	# A thin wall carries the character only right behind its edge, and a slope has its edge further away.
	var distance: float = nearest + 0.05
	while distance <= farthest:
		var way: PackedVector3Array = _way_to(motor, distance)
		if not way.is_empty():
			# Better not to stand right on the edge.
			var further: PackedVector3Array = _way_to(motor, distance + settings.reach)
			return way if further.is_empty() else further
		distance += 0.1
	return []


## Returns the way up and then forward to the ground at this distance, or none if something is in the way.
func _way_to(motor: CharacterMotor, distance: float) -> PackedVector3Array:
	var body: CharacterBody3D = motor.body()
	var start: Vector3 = body.global_position
	var above: Vector3 = start - _flat(_normal) * distance + Vector3.UP * (settings.height + 0.1)
	var ground: Dictionary = _ray(motor, above, above + Vector3.DOWN * settings.height)
	if ground.is_empty() or (ground["normal"] as Vector3).angle_to(Vector3.UP) > motor.settings.max_slope:
		return []
	var top: Vector3 = ground["position"] + Vector3.UP * CLEARANCE
	# Below an overhang the way up leads along the wall, away from the ground on top.
	var lifted: Vector3 = start + (Vector3.UP + _flat(_normal) * maxf(-_lean(_normal), 0.0)) * (top.y - start.y)
	var from: Transform3D = body.global_transform
	if body.test_move(from, lifted - start) or body.test_move(from.translated(lifted - start), top - lifted):
		return []
	return [lifted, top]


func _wall_ahead(motor: CharacterMotor, command: EntityCommand) -> Dictionary:
	var direction: Vector3 = motor.direction(command)
	if direction.length() < 0.1:
		return {}
	direction = direction.normalized()
	var wall: Dictionary = _wall(motor, Vector3.ZERO, direction)
	return _wall_in_corner(motor, direction) if wall.is_empty() and motor.grounded else wall


## On the ground a slanted way leads along a wall. In a corner it ends, where the look ahead meets no wall close
## enough to touch. Then the body must touch the walls on both sides.
func _wall_in_corner(motor: CharacterMotor, direction: Vector3) -> Dictionary:
	var start: Vector3 = motor.body().global_position + Vector3.UP * settings.height * CHEST
	var hit: Dictionary = _ray(motor, start, start + direction * (settings.radius * 2.0 + TOUCH))
	var along: Vector3 = _flat(direction.slide(hit["normal"])) if hit else Vector3.ZERO
	if along.is_zero_approx() or _wall(motor, Vector3.ZERO, along).is_empty():
		return {}
	return _wall(motor, Vector3.ZERO, -_flat(hit["normal"]))


## Returns the climbable wall in this direction at the height of the chest, or of the knees for a low one.
## Its gap is the free way to the nearest point of the body, which is the foot or the head if the wall leans.
func _wall(motor: CharacterMotor, offset: Vector3, direction: Vector3, parts: Array[float] = [CHEST, KNEE]) -> Dictionary:
	for part: float in parts:
		var start: Vector3 = motor.body().global_position + offset + Vector3.UP * settings.height * part
		var hit: Dictionary = _ray(motor, start, start + direction * (settings.radius + settings.reach + settings.height))
		if hit.is_empty():
			continue
		var lean: float = _lean(hit["normal"])
		var nearer: float = settings.height * (lean * part if lean > 0.0 else -lean * (1.0 - part))
		var gap: float = start.distance_to(hit["position"]) - nearer - settings.radius
		if gap > (TOUCH if motor.grounded else settings.reach):
			continue
		var angle: float = (hit["normal"] as Vector3).angle_to(Vector3.UP)
		if angle <= motor.settings.max_slope or angle > MAX_ANGLE or not _is_climbable(hit["collider"]):
			return {}
		return {"normal": hit["normal"], "gap": gap}
	return {}


## Characters, loose objects and bodies with an entity of their own are no walls.
static func _is_climbable(collider: Node) -> bool:
	if collider.is_in_group(BLOCKED_GROUP) or collider is CharacterBody3D or collider is RigidBody3D:
		return false
	for child: Node in collider.get_children():
		if child is SimEntity:
			return false
	return true


func _ray(motor: CharacterMotor, from: Vector3, to: Vector3) -> Dictionary:
	var body: CharacterBody3D = motor.body()
	var query: PhysicsRayQueryParameters3D = PhysicsRayQueryParameters3D.create(from, to, body.collision_mask, [body.get_rid()])
	return body.get_world_3d().direct_space_state.intersect_ray(query)


## How far a surface moves away per metre of height. Negative for an overhang.
static func _lean(normal: Vector3) -> float:
	return normal.y / maxf(Vector2(normal.x, normal.z).length(), 0.01)


static func _flat(vector: Vector3) -> Vector3:
	return Vector3(vector.x, 0.0, vector.z).normalized()


static func _to_data(vector: Vector3) -> Array:
	return [vector.x, vector.y, vector.z]


static func _from_data(data: Array) -> Vector3:
	return Vector3(data[0], data[1], data[2])
