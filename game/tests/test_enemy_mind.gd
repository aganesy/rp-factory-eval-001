extends GameTestCase
## The decisions of an enemy, on a flat plane with walls that only this test knows.

const DELTA: float = 1.0 / 60.0
const SPEED: float = 4.0

var _mind: EnemyMind
var _view: EnemyView
var _walls: Array[Rect2]
var _attacks: int
var _states: Array[EnemyMind.State]


func before_each() -> void:
	_use(EnemySettings.new())


func test_it_patrols_near_its_home_and_rests_in_between() -> void:
	var farthest: float = 0.0
	for i: int in 60 * 40:
		_tick()
		farthest = maxf(farthest, _view.position.length())
	check(_states.count(EnemyMind.State.PATROL) >= 3, str(_states))
	check(_states.count(EnemyMind.State.REST) >= 3, str(_states))
	check(farthest > 1.0 and farthest <= _mind.settings.patrol_distance + 0.1, "walked %.1f m away" % farthest)


func test_patrol_ends_at_an_obstacle() -> void:
	_walls = [Rect2(-50, -1, 100, 0.5), Rect2(-50, 1, 100, 0.5), Rect2(-1, -50, 0.5, 100), Rect2(1, -50, 0.5, 100)]
	_run(40.0)
	check(_states.count(EnemyMind.State.PATROL) >= 3, str(_states))


func test_it_sees_ahead_hears_close_by_and_not_through_walls() -> void:
	for case: Array in [[Vector3(0, 0, -10), true, true], [Vector3(0, 0, -15), true, false], [Vector3(0, 0, 10), true, false],
			[Vector3(0, 0, 2), true, true], [Vector3(0, 0, -10), false, false], [Vector3(0, 0, 2), false, false]]:
		_use(EnemySettings.new())
		_target(case[0])
		_view.clear_sight = case[1]
		_tick()
		equal(_mind.state == EnemyMind.State.CHASE, case[2], str(case))


func test_it_chases_stops_and_attacks_with_pauses() -> void:
	_target(Vector3(0, 0, -10))
	_run(2.5)
	equal(_attacks, 1)
	near(_view.position.distance_to(_view.target), 2.0, 0.1)
	_run(3.0)
	equal(_attacks, 3)


func test_it_stands_still_while_it_attacks_and_aims_only_at_first() -> void:
	_target(Vector3(0, 0, -3))
	_tick()
	_target(Vector3(3, 0, 0))
	for case: Array in [[0.1, -PI / 2], [0.5, _view.yaw]]:
		_view.attack_time = case[0]
		var command: EntityCommand = _mind.decide(_view, DELTA)
		equal(command.actions, 0)
		check(command.move.length() < 0.1, "it walks")
		near(command.look.x, case[1], 0.05, "%.1f s after the start" % case[0])


func test_pause_begins_after_the_attack() -> void:
	_target(Vector3(0, 0, -1.5))
	_tick()
	equal(_attacks, 1)
	_view.attack_time = 0.0
	_run(5.0)
	_view.attack_time = -1.0
	_run(_mind.settings.attack_pause - 0.1)
	equal(_attacks, 1, "too early")
	_run(0.2)
	equal(_attacks, 2)


func test_it_turns_to_a_target_beside_it_without_walking() -> void:
	_target(Vector3(0, 0, -1.5))
	_tick()
	_target(Vector3(1.5, 0, 0))
	_run(0.5)
	near(_view.yaw, -PI / 2, 0.06)
	check(_view.position.length() < 0.15, "it walked to %s" % _view.position)


func test_ranged_enemy_keeps_its_distance() -> void:
	var settings: EnemySettings = EnemySettings.new()
	settings.attack_distance = 9.0
	settings.retreat_distance = 5.0
	_use(settings)
	_target(Vector3(0, 0, -3))
	_run(4.0)
	near(_view.position.distance_to(_view.target), 5.0, 0.1)
	check(_attacks >= 2, "only %d attacks" % _attacks)


func test_it_follows_an_equally_fast_target_up_to_its_border_and_goes_home() -> void:
	_target(Vector3(0, 0, -6))
	var farthest: float = 0.0
	for i: int in 60 * 20:
		_view.target += Vector3.FORWARD * SPEED * DELTA
		_tick()
		farthest = maxf(farthest, _view.position.length())
	near(farthest, _mind.settings.home_distance, 0.2)
	check(_view.position.length() < 6.0, "it is still %.1f m away" % _view.position.length())
	equal(_states.slice(0, 3), [EnemyMind.State.CHASE, EnemyMind.State.RETURN, EnemyMind.State.REST] as Array[EnemyMind.State])


func test_it_looks_where_it_last_saw_the_target_and_then_forgets_it() -> void:
	_target(Vector3(0, 0, -8))
	_tick()
	_view.clear_sight = false
	_view.target = Vector3(50, 0, 50)
	_run(2.8)
	equal(_mind.state, EnemyMind.State.CHASE)
	near(_view.position.z, -7.4, 0.2)
	_run(0.5)
	equal(_mind.state, EnemyMind.State.RETURN)


func test_it_walks_around_a_wall() -> void:
	_walls = [Rect2(-3, -5, 6, 1)]
	_target(Vector3(0, 0, -10))
	_run(15.0)
	check(_attacks > 0, "it is at %s" % _view.position)


func test_it_gives_up_a_target_that_it_cannot_reach() -> void:
	_walls = [Rect2(-50, -5, 100, 1)]
	_target(Vector3(0, 0, -10))
	_run(40.0)
	check(EnemyMind.State.RETURN in _states, str(_states))
	check(not _mind.lost)


func test_it_reports_a_blocked_way_home() -> void:
	_target(Vector3(0, 0, -10))
	_run(1.5)
	_view.has_target = false
	_walls = [Rect2(-50, -3, 100, 1)]
	_run(5.0)
	equal(_mind.state, EnemyMind.State.RETURN)
	check(not _mind.lost)
	_run(20.0)
	check(_mind.lost)
	_view.position = _mind.home
	_mind.rest()
	check(not _mind.lost)
	equal(_mind.state, EnemyMind.State.REST)


func test_hit_from_behind_is_answered() -> void:
	_target(Vector3(0, 0, 9))
	_tick()
	equal(_mind.state, EnemyMind.State.REST)
	_mind.notice(_view.target, _view.position)
	_run(4.0)
	check(_attacks > 0)


func test_target_at_the_border_does_not_make_it_turn_back_and_forth() -> void:
	var settings: EnemySettings = EnemySettings.new()
	settings.sight_angle = 360.0
	_use(settings)
	_target(Vector3(0, 0, -6))
	while _mind.state != EnemyMind.State.RETURN:
		_view.target += Vector3.FORWARD * SPEED * DELTA
		_tick()
	_states.clear()
	_mind.notice(_view.target, _view.position)
	_run(3.0)
	equal(_states, [] as Array[EnemyMind.State])
	near(_view.position.length(), _mind.settings.home_distance - 3.0 * SPEED, 0.3)


func test_target_cannot_escape_by_running_around_it() -> void:
	_target(Vector3(0, 0, -6))
	_tick()
	_target(_view.position + Vector3(0, 0, 8))
	_run(4.0)
	check(_attacks > 0)


func test_it_walks_around_a_wall_on_its_way_home() -> void:
	_target(Vector3(0, 0, -10))
	_run(2.0)
	_view.has_target = false
	_walls = [Rect2(-3, -5, 6, 1)]
	_run(16.0)
	check(EnemyMind.State.REST in _states, "it is at %s" % _view.position)


func test_it_finds_either_end_of_a_wide_wall() -> void:
	for start: float in [-7.0, -53.0]:
		_use(EnemySettings.new())
		_walls = [Rect2(start, -5, 60, 1)]
		_target(Vector3(0, 0, -10))
		_run(30.0)
		check(_attacks > 0, "wall from %s: it is at %s" % [start, _view.position])


func test_it_passes_many_obstacles_on_a_long_way() -> void:
	var settings: EnemySettings = EnemySettings.new()
	settings.sight_distance = 60.0
	settings.home_distance = 60.0
	_use(settings)
	for i: int in 7:
		_walls.append(Rect2(-2 if i % 2 else -38, -3.0 - 3.0 * i, 40, 1))
	_target(Vector3(0, 0, -24))
	_run(60.0)
	check(_attacks > 0, "it is at %s" % _view.position)
	check(EnemyMind.State.RETURN not in _states, str(_states))


func test_saving_and_loading_at_any_time_changes_nothing() -> void:
	# It passes the first wall at once. At the second one it needs several attempts.
	for wall: Rect2 in [Rect2(-3, -5, 6, 1), Rect2(-7, -5, 60, 1)]:
		var results: Array[Array] = []
		for reload: bool in [false, true]:
			_use(EnemySettings.new())
			_walls = [wall]
			var path: Array[Vector3] = []
			for i: int in 60 * 50:
				_view.has_target = i > 1200 and i < 2900
				_view.target = Vector3(0, 0, -10)
				if reload and i % 7 == 0:
					var saved: String = JSON.stringify(_mind.export_state(), "", true, true)
					_mind = EnemyMind.new(_mind.settings, Vector3.ONE)
					_mind.restore_state(JSON.parse_string(saved))
				_tick()
				path.append(_view.position)
			results.append(path)
		check(results[0] == results[1], "the enemy took another way at %s" % wall)
		check(results[0][2899].z < -6.0, "it did not pass %s" % wall)


func _use(settings: EnemySettings) -> void:
	_mind = EnemyMind.new(settings, Vector3.ZERO, 7)
	_view = EnemyView.new()
	_walls = []
	_attacks = 0
	_states = []
	_mind.state_changed.connect(func(state: EnemyMind.State) -> void: _states.append(state))


func _target(position: Vector3) -> void:
	_view.has_target = true
	_view.target = position


func _run(seconds: float) -> void:
	for i: int in roundi(seconds / DELTA):
		_tick()


func _tick() -> void:
	_move(_mind.decide(_view, DELTA))


func _move(command: EntityCommand) -> void:
	_attacks += int(command.holds(EntityCommand.Action.ATTACK))
	if command.move != Vector2.ZERO:
		_view.yaw = command.look.x
	var step: Vector3 = Vector3(command.move.x, 0, command.move.y).rotated(Vector3.UP, command.look.x) * SPEED * DELTA
	# Slide along walls like a body.
	for part: Vector3 in [Vector3(step.x, 0, 0), Vector3(0, 0, step.z)]:
		var next: Vector3 = _view.position + part
		if not _walls.any(func(wall: Rect2) -> bool: return wall.has_point(Vector2(next.x, next.z))):
			_view.position = next
