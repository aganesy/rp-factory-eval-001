class_name EnemyMind
extends RefCounted
## Decides what an enemy does. It sees only an [EnemyView] and answers with the same commands as a player.

signal state_changed(state: State)

enum State { REST, PATROL, CHASE, RETURN }

const ARRIVED: float = 0.6
## Slower than this, in meters per second, it is blocked.
const BLOCKED_SPEED: float = 0.3
## Times it tries to get around an obstacle before it gives up a target.
const ATTEMPTS: int = 4

var settings: EnemySettings
var home: Vector3
var state: State = State.REST
## True if it cannot walk home. Put it there and call [method rest].
var lost: bool = false

var _goal: Vector3
## Seconds in which it still believes to know where the target is.
var _alert: float = 0.0
## Seconds in the present state.
var _time: float = 0.0
var _pause: float = 0.0
## Movement is judged once per [member EnemySettings.stuck_time], from this place.
var _from: Vector3
var _window: float = 0.0
var _closest: float = INF
var _attempts: int = 0
## Seconds in which it walks around an obstacle, and to which side.
var _detour: float = 0.0
var _side: float = 1.0
var _rng: RandomNumberGenerator = RandomNumberGenerator.new()


func _init(p_settings: EnemySettings, p_home: Vector3, p_seed: int = 0) -> void:
	settings = p_settings
	home = p_home
	_goal = p_home
	_from = p_home
	_rng.seed = p_seed


func decide(view: EnemyView, delta: float) -> EntityCommand:
	_time += delta
	_pause = maxf(_pause - delta, 0.0)
	_detour = maxf(_detour - delta, 0.0)
	_perceive(view, delta)
	match state:
		State.PATROL:
			if _flat(view.position, _goal) < ARRIVED or _is_blocked(view, delta):
				rest()
				return _face(view, view.yaw)
			return _walk(view, 0.5)
		State.CHASE:
			return _fight(view, delta)
		State.RETURN:
			if _flat(view.position, home) < ARRIVED:
				rest()
				return _face(view, view.yaw)
			_is_blocked(view, delta)
			lost = _time > settings.return_time or home.y - view.position.y > settings.home_distance
			return _walk(view, 1.0)
	if _time > settings.rest_time and settings.patrol_distance > 0.0:
		_goal = home + Vector3.FORWARD.rotated(Vector3.UP, _rng.randf_range(0.0, TAU)) \
				* settings.patrol_distance * sqrt(_rng.randf())
		_change(State.PATROL, view.position)
	return _face(view, view.yaw)


## Call this when it is hit, so it also answers an attack from behind.
func notice(place: Vector3, own_place: Vector3) -> void:
	if state == State.RETURN:
		return
	_alert = settings.memory
	_goal = place
	if state != State.CHASE:
		_change(State.CHASE, own_place)


## It is at home and waits for the next walk or target.
func rest() -> void:
	lost = false
	_change(State.REST, home)


func export_state() -> Dictionary:
	return {"state": state, "lost": lost, "home": _plain(home), "goal": _plain(_goal), "alert": _alert,
			"time": _time, "pause": _pause, "from": _plain(_from), "window": _window,
			"closest": _closest if is_finite(_closest) else -1.0, "attempts": _attempts,
			"detour": _detour, "side": _side, "seed": str(_rng.seed), "rng": str(_rng.state)}


func restore_state(data: Dictionary) -> void:
	state = int(data["state"]) as State
	lost = data["lost"]
	home = _vector(data["home"])
	_goal = _vector(data["goal"])
	_alert = data["alert"]
	_time = data["time"]
	_pause = data["pause"]
	_from = _vector(data["from"])
	_window = data["window"]
	_closest = data["closest"] if data["closest"] >= 0.0 else INF
	_attempts = int(data["attempts"])
	_detour = data["detour"]
	_side = data["side"]
	_rng.seed = int(data["seed"])
	_rng.state = int(data["rng"])


func _perceive(view: EnemyView, delta: float) -> void:
	_alert = maxf(_alert - delta, 0.0)
	# On the way home it takes no notice. A target at the border would make it turn back and forth.
	if state == State.RETURN:
		return
	# It can also fall off the world, such as where the next part is not loaded yet.
	if home.distance_to(view.position) > settings.home_distance:
		_change(State.RETURN, view.position)
	elif _sees(view):
		# Right below or above a target that it cannot hit, it loses interest.
		if view.right_height or _flat(view.position, view.target) >= ARRIVED:
			_alert = settings.memory
		_goal = view.target
		if state != State.CHASE:
			_alert = settings.memory
			_change(State.CHASE, view.position)
	if state == State.CHASE and _alert <= 0.0:
		_change(State.RETURN, view.position)


func _sees(view: EnemyView) -> bool:
	if not view.has_target or not view.clear_sight:
		return false
	var distance: float = view.position.distance_to(view.target)
	if distance <= settings.notice_distance:
		return true
	# A target that it already follows cannot escape by running around it.
	var off: float = absf(angle_difference(view.yaw, _yaw_to(view.position, view.target)))
	return distance <= settings.sight_distance \
			and (state == State.CHASE or off <= deg_to_rad(settings.sight_angle) / 2.0)


func _fight(view: EnemyView, delta: float) -> EntityCommand:
	if view.attack_time >= 0.0:
		_start_way(view.position)
		_pause = settings.attack_pause
		var aims: bool = view.has_target and view.attack_time <= settings.aim_time
		return _face(view, _yaw_to(view.position, view.target) if aims else view.yaw)
	var distance: float = _flat(view.position, _goal)
	if _sees(view) and view.right_height and distance <= settings.attack_distance:
		_start_way(view.position)
		var yaw: float = _yaw_to(view.position, _goal)
		if _pause <= 0.0:
			_pause = settings.attack_pause
			return EntityCommand.create(_face(view, yaw).move, EntityCommand.Action.ATTACK, Vector2(yaw, 0.0))
		if distance < settings.retreat_distance:
			return EntityCommand.create(Vector2.DOWN, 0, Vector2(yaw, 0.0))
		return _face(view, yaw)
	if distance < ARRIVED:
		return _face(view, view.yaw)  # It lost the target here or cannot hit it, and waits until it forgets it.
	if _is_blocked(view, delta) and _attempts >= ATTEMPTS:
		_change(State.RETURN, view.position)
	return _walk(view, 1.0)


## True once if it hardly moved for a while. It then walks around the obstacle, on the other side each time.
func _is_blocked(view: EnemyView, delta: float) -> bool:
	_window += delta
	if _window < settings.stuck_time:
		return false
	var moved: float = _flat(view.position, _from)
	var distance: float = _flat(view.position, _goal)
	_window = 0.0
	_from = view.position
	if distance < _closest - ARRIVED:
		_closest = distance
		_attempts = 0
	if moved >= BLOCKED_SPEED * settings.stuck_time:
		return false
	_attempts += 1
	_side = -_side
	# Each attempt goes further, so it also finds the end of a wide obstacle.
	_detour = settings.stuck_time * (1 + _attempts)
	return true


func _change(next: State, place: Vector3) -> void:
	state = next
	_time = 0.0
	if next == State.RETURN:
		_goal = home
		_alert = 0.0
	_start_way(place)
	state_changed.emit(next)


func _start_way(place: Vector3) -> void:
	_from = place
	_window = 0.0
	_closest = INF
	_attempts = 0
	_detour = 0.0


func _walk(view: EnemyView, strength: float) -> EntityCommand:
	var yaw: float = _yaw_to(view.position, _goal)
	if _detour > 0.0:
		yaw += _side * PI / 2.0
	return EntityCommand.create(Vector2.UP * strength, 0, Vector2(yaw, 0.0))


## Stands and turns. A character turns to where it walks, so a turn needs a tiny step.
func _face(view: EnemyView, yaw: float) -> EntityCommand:
	var turns: bool = absf(angle_difference(view.yaw, yaw)) > 0.05
	return EntityCommand.create(Vector2.UP * 0.05 if turns else Vector2.ZERO, 0, Vector2(yaw, 0.0))


static func _flat(a: Vector3, b: Vector3) -> float:
	return Vector2(a.x - b.x, a.z - b.z).length()


static func _yaw_to(from: Vector3, to: Vector3) -> float:
	return atan2(from.x - to.x, from.z - to.z)


static func _plain(v: Vector3) -> Array:
	return [v.x, v.y, v.z]


static func _vector(data: Array) -> Vector3:
	return Vector3(data[0], data[1], data[2])
