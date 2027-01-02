extends GameTestCase
## Attacks, skills, dodges and damage of addons/openworld/combat/.

const DELTA: float = 1.0 / 60.0
const ATTACK: int = EntityCommand.Action.ATTACK
const SKILL: int = EntityCommand.Action.SKILL
const DODGE: int = EntityCommand.Action.DODGE


## Stands still and fights.
class Dummy:
	extends SimEntity

	var body: Node3D = Node3D.new()
	var combat: CombatComponent
	var events: Array[String] = []
	var hits: Array[Dictionary] = []

	func _init(p_id: StringName, place: Vector3, team: StringName) -> void:
		id = p_id
		body.position = place
		add_child(body)
		var stats: CombatStats = CombatStats.new()
		stats.team = team
		combat = CombatComponent.new(self, body, stats)
		happened.connect(_note)

	func _note(event: StringName, data: Dictionary) -> void:
		events.append(String(event))
		if event == &"hit":
			hits.append(data)

	func _step(command: EntityCommand, delta: float) -> void:
		combat.step(command, command.move, delta)

	func _export_state() -> Dictionary:
		return combat.export_state()

	func _restore_state(state: Dictionary) -> void:
		combat.restore_state(state)


var _world: SimWorld
var _arena: CombatArena
var _hero: Dummy
var _target: Dummy


func before_each() -> void:
	_world = add(SimWorld.new()) as SimWorld
	_world.automatic = false
	_arena = CombatArena.new()
	_hero = _fighter(&"hero", Vector3.ZERO, &"party")
	_hero.combat.combo = [_attack(&"first", 1.0), _attack(&"second", 2.0)] as Array[AttackData]
	_hero.combat.dodge = DodgeData.new()
	_target = _fighter(&"target", Vector3(0, 0, -1.5), &"monsters")


func test_attack_hits_only_in_its_active_time_and_only_once() -> void:
	_play([ATTACK])
	check(_hero.combat.is_warning())
	_play([0, 0, 0, 0, 0])
	equal(_target.combat.health, 1000.0, "before the active time")
	_play([0])
	check(not _hero.combat.is_warning())
	# 100 attack against 50 defense.
	near(_target.combat.health, 1000.0 - 100.0 * 100.0 / 150.0)
	_play(_wait(30))
	equal(_hero.hits.size(), 1)
	equal(_hero.hits[0]["target"], "target")
	check(_hero.combat.moves_freely())


func test_short_active_time_still_hits_with_long_ticks() -> void:
	_hero.combat.combo[0].active = 0.001
	_play([ATTACK, 0, 0, 0, 0], 0.07)
	equal(_hero.hits.size(), 1)


func test_presses_chain_into_a_combo_that_starts_again() -> void:
	_play([ATTACK])
	for i: int in 2:
		_play([0, ATTACK])
		_play(_wait(17))
	_play(_wait(60))
	equal(_hero.hits.map(func(hit: Dictionary) -> String: return hit["attack"]), ["first", "second", "first"])
	near(_hero.hits[1]["amount"], 2.0 * (_hero.hits[0]["amount"] as float))


func test_held_button_is_one_press() -> void:
	_play(_wait(90, ATTACK))
	equal(_hero.hits.size(), 1)


func test_own_team_and_self_are_hit_only_if_the_attack_says_so() -> void:
	var friend: Dummy = _fighter(&"friend", Vector3(0.3, 0, -1.5), &"party")
	_play([ATTACK])
	_play(_wait(40))
	equal([friend.combat.health, _hero.combat.health], [1000.0, 1000.0])
	check(_target.combat.health < 1000.0)
	_hero.combat.combo[0].hits_own_team = true
	_play([ATTACK])
	_play(_wait(40))
	check(friend.combat.health < 1000.0)
	equal(_hero.combat.health, 1000.0)


func test_hit_area_follows_the_direction_and_the_height() -> void:
	for place: Array in [[Vector3(0, 0, -1.5), true], [Vector3(0, 0, 1.5), false], [Vector3(0, 0, -3.5), false],
			[Vector3(0, 2.5, -1.5), false], [Vector3(0, -2.5, -1.5), false], [Vector3(0, 1.0, -1.5), true]]:
		_target.body.position = place[0]
		_target.combat.health = 1000.0
		_play([ATTACK])
		_play(_wait(40))
		equal(_target.combat.health < 1000.0, place[1], str(place[0]))
	_hero.body.rotation.y = PI
	_target.body.position = Vector3(0, 0, 1.5)
	_target.combat.health = 1000.0
	_play([ATTACK])
	_play(_wait(40))
	check(_target.combat.health < 1000.0, "the turned fighter missed")


func test_skill_waits_for_its_cooldown() -> void:
	_hero.combat.skill = _attack(&"blast", 3.0)
	_hero.combat.skill.cooldown = 2.0
	_play([SKILL])
	near(_hero.combat.skill_cooldown, 2.0)
	_play(_wait(60))
	_play([SKILL])
	_play(_wait(57))
	equal(_hero.hits.size(), 1)
	_play(_wait(2))
	_play([SKILL])
	_play(_wait(30))
	equal(_hero.hits.size(), 2)


func test_loading_does_not_end_the_cooldown() -> void:
	_hero.combat.skill = _attack(&"blast", 3.0)
	_hero.combat.skill.cooldown = 2.0
	_play([SKILL] + _wait(60))
	var saved: Dictionary = JSON.parse_string(JSON.stringify(_world.export_state(), "", true, true))
	_hero.combat.skill_cooldown = 0.0
	_world.restore_state(saved)
	_play([0, SKILL] + _wait(30))
	equal(_hero.hits.size(), 1)


func test_dodge_avoids_a_hit_at_its_start_but_not_at_its_end() -> void:
	# The attack of the hero lands 6 ticks after its start, in tick 6.
	for wait: int in [3, 0]:
		_target.combat.dodge = DodgeData.new()
		_target.combat.dodge.invulnerable = 0.08
		_target.combat.health = 1000.0
		_hero.combat.combo[0].active = 0.0001
		_world.set_source(&"target", ScriptedCommandSource.new(_commands(_wait(wait) + [DODGE]), _world.tick))
		_play([ATTACK])
		_play(_wait(40))
		equal(_target.combat.health == 1000.0, wait == 3, "dodge after %d ticks" % wait)
	check("dodged" in _target.events)


func test_dodge_moves_and_costs_stamina() -> void:
	var purse: Dictionary[String, float] = {"stamina": 30.0}
	_hero.combat.spend_stamina = func(cost: float) -> bool:
		if purse["stamina"] < cost:
			return false
		purse["stamina"] -= cost
		return true
	_world.set_source(&"hero", ScriptedCommandSource.new([EntityCommand.create(Vector2(0.5, 0), DODGE)] as Array[EntityCommand], _world.tick))
	_world.advance(DELTA)
	equal(_hero.combat.dodge_velocity(), Vector2(10, 0))
	check(not _hero.combat.moves_freely())
	_play(_wait(30))
	equal([_hero.combat.dodge_velocity(), purse["stamina"]], [Vector2.ZERO, 10.0])
	_play([DODGE])
	equal(_hero.combat.act, CombatComponent.Act.NONE, "dodged without stamina")
	# Nor does it shorten the pause after an attack.
	_play([ATTACK])
	_play(_wait(13))
	_play([DODGE])
	equal(_hero.combat.act, CombatComponent.Act.ATTACK)
	purse["stamina"] = 20.0
	_play([0, DODGE])
	equal(_hero.combat.act, CombatComponent.Act.DODGE)
	check(_hero.combat.dodge_velocity().is_equal_approx(Vector2(0, 10)), "a dodge without a direction goes back")


func test_defeat_is_reported_once_and_ends_the_fight() -> void:
	_target.combat.health = 50.0
	_target.combat.combo = [_attack(&"bite", 1.0)] as Array[AttackData]
	_world.set_source(&"target", ScriptedCommandSource.new(_commands([ATTACK]), _world.tick))
	_play([ATTACK, 0, ATTACK])
	_play(_wait(60))
	equal(_target.combat.health, 0.0)
	equal(_target.events.count("defeated"), 1)
	equal([_hero.hits.size(), _target.hits.size()], [1, 0])
	check(not _target.combat.moves_freely())
	_target.combat.heal(5000.0)
	equal(_target.combat.health, 1000.0)
	check(_target.combat.moves_freely())


func test_burning_cannot_defeat_twice() -> void:
	_target.combat.health = 5.0
	for i: int in 3:
		_target.combat.lose_health(4.0, &"hero", &"fire")
	equal(_target.events, ["damaged", "damaged", "defeated"] as Array[String])


func test_attack_cannot_be_dodged_away_before_it_ends() -> void:
	_play([ATTACK, 0, 0, DODGE, 0, 0, 0, 0, DODGE, 0])
	equal(_hero.combat.act, CombatComponent.Act.ATTACK)
	equal(_hero.hits.size(), 1)


func test_fighters_without_a_team_hit_each_other() -> void:
	_hero.combat.stats.team = &""
	_target.combat.stats.team = &""
	_play([ATTACK])
	_play(_wait(10))
	equal(_hero.hits.size(), 1)


func test_small_hit_area_reaches_every_height_of_the_target() -> void:
	_hero.combat.combo[0].hit_radius = 0.05
	for height: float in [0.05, 0.9, 1.75]:
		_hero.combat.combo[0].hit_offset = Vector3(0, height, -1.5)
		_play([ATTACK])
		_play(_wait(30))
	equal(_hero.hits.size(), 3)


func test_fighter_outside_the_tree_is_not_hit_but_stays_in_the_arena() -> void:
	var body: Node3D = _target.combat.body
	var parent: Node = body.get_parent()
	parent.remove_child(body)
	_play([ATTACK])
	_play(_wait(40))
	equal(_hero.hits.size(), 0)
	parent.add_child(body)
	_play([ATTACK])
	_play(_wait(10))
	equal(_hero.hits.size(), 1)


func test_several_targets_are_hit_in_the_order_of_their_ids() -> void:
	for id: StringName in [&"zed", &"ann", &"mia"]:
		_fighter(id, Vector3(0, 0, -1.4), &"monsters")
	_play([ATTACK])
	_play(_wait(10))
	equal(_hero.hits.map(func(hit: Dictionary) -> String: return hit["target"]), ["ann", "mia", "target", "zed"])


func test_button_held_while_loading_is_no_new_press() -> void:
	_play(_wait(30, ATTACK))
	var saved: Dictionary = _world.export_state()
	before_each()
	_world.restore_state(saved)
	_play(_wait(10, ATTACK))
	equal(_hero.hits.size(), 0)


func test_formula_can_be_replaced() -> void:
	_arena.formula = Flat.new()
	_play([ATTACK])
	_play(_wait(10))
	equal(_target.combat.health, 993.0)


class Flat:
	extends DamageFormula

	func compute(_attacker: CombatStats, _target: CombatStats, _attack: AttackData) -> float:
		return 7.0


func test_freed_fighter_leaves_the_arena() -> void:
	_target.free()
	_play([ATTACK])
	_play(_wait(40))
	equal(_hero.hits.size(), 0)
	equal(_arena.fighters().size(), 1)


func test_saved_fight_continues_like_the_original() -> void:
	_hero.combat.skill = _attack(&"blast", 3.0)
	_hero.combat.skill.cooldown = 1.0
	var presses: Array = [ATTACK, 0, ATTACK] + _wait(40) + [SKILL] + _wait(12) + [DODGE] + _wait(50) + [SKILL] + _wait(30)
	# During the first attack, its second hit, the skill, the dodge and a cooldown.
	for stop: int in [5, 8, 30, 48, 60, 80]:
		before_each()
		_hero.combat.skill = _attack(&"blast", 3.0)
		_hero.combat.skill.cooldown = 1.0
		_play(presses.slice(0, stop))
		var saved: String = JSON.stringify(_world.export_state(), "", true, true)
		_play(presses.slice(stop))
		var expected: String = JSON.stringify(_world.export_state(), "", true, true)
		equal(_hero.hits.size(), 4, "hits of the original")
		before_each()
		_hero.combat.skill = _attack(&"blast", 3.0)
		_hero.combat.skill.cooldown = 1.0
		_world.restore_state(JSON.parse_string(saved))
		_play(presses.slice(stop))
		equal(JSON.stringify(_world.export_state(), "", true, true), expected, "saved after %d ticks" % stop)


func _fighter(id: StringName, place: Vector3, team: StringName) -> Dummy:
	var fighter: Dummy = Dummy.new(id, place, team)
	_world.add_child(fighter)
	_world.register(fighter)
	_arena.add(fighter.combat)
	return fighter


## Hits from the 6th to the 11th tick after its start and ends after the 18th.
func _attack(name: StringName, damage: float) -> AttackData:
	var attack: AttackData = AttackData.new()
	attack.name = name
	attack.damage = damage
	attack.startup = 0.1
	attack.active = 0.1
	attack.recovery = 0.1
	return attack


func _wait(count: int, actions: int = 0) -> Array[int]:
	var found: Array[int] = []
	found.resize(count)
	found.fill(actions)
	return found


func _commands(actions: Array) -> Array[EntityCommand]:
	var found: Array[EntityCommand] = []
	for action: int in actions:
		found.append(EntityCommand.create(Vector2.ZERO, action))
	return found


## The hero does these actions, one per tick.
func _play(actions: Array, delta: float = DELTA) -> void:
	_world.set_source(&"hero", ScriptedCommandSource.new(_commands(actions), _world.tick))
	for i: int in actions.size():
		_world.advance(delta)
