extends GameTestCase
## A character that walks and fights, and the combat station of the main scene.

const MAIN: PackedScene = preload("res://demo/main.tscn")
const ATTACK: int = EntityCommand.Action.ATTACK
const SKILL: int = EntityCommand.Action.SKILL
const DODGE: int = EntityCommand.Action.DODGE
const FORWARD: Vector2 = Vector2(0, -1)

var station: Node
var world: SimWorld
var hero: Fighter
var target: TrainingTarget


func before_each() -> void:
	var main: Node = add(MAIN.instantiate())
	station = main.get_node("Combat")
	world = main.get_node("World") as SimWorld
	hero = main.get_node("Hero/Motor") as Fighter
	target = station.get_node("Targets/First/Entity") as TrainingTarget
	hero.body().global_position = target.combat.body.global_position + Vector3(0, 0, 4)
	await play([0, 0, 0, 0, 0])
	check(hero.grounded)


func after_each() -> void:
	Input.action_release(&"attack")


func test_attack_stops_the_walk_and_then_gives_it_back() -> void:
	await play(wait(20), FORWARD)
	await play([ATTACK] + wait(10), FORWARD)
	equal(hero.state, &"fight")
	near(hero.velocity.length(), 0.0)
	await play(wait(40), FORWARD)
	equal(hero.state, &"ground")
	near(hero.velocity.length(), hero.settings.walk_speed, 0.05)


func test_attack_can_be_aimed_during_its_warning_only() -> void:
	await play([ATTACK, 0, 0], Vector2(1, 0))
	check(hero.heading < -0.4, "heading %f" % hero.heading)
	await play(wait(5), Vector2(1, 0))
	var aimed: float = hero.heading
	await play(wait(5), Vector2(-1, 0))
	near(hero.heading, aimed)


func test_attack_without_a_direction_turns_to_the_closest_opponent() -> void:
	await stand_beside_target()
	hero.heading = PI / 2.0  # The target is behind it.
	await play([ATTACK] + wait(30))
	check(hits() == 1, "the attack went elsewhere, heading %f" % hero.heading)


func test_held_direction_decides_over_the_closest_opponent() -> void:
	await stand_beside_target()
	await play([ATTACK] + wait(30), FORWARD)
	equal(hits(), 0)
	near(hero.heading, 0.0)


func test_attack_does_not_turn_without_the_setting_or_an_opponent_near() -> void:
	for distance: float in [0.0, 1.0]:
		hero.aim_distance = distance
		await stand_beside_target()
		await play([ATTACK] + wait(30))
		equal(hits(), 0, "distance %f" % distance)
		near(hero.heading, 0.0)


func test_attack_and_dodge_start_only_on_the_ground() -> void:
	await play([EntityCommand.Action.JUMP, 0, 0, 0, 0, ATTACK, 0, DODGE, SKILL])
	equal([hero.state, hero.combat.act, hero.combat.skill_cooldown], [&"air", CombatComponent.Act.NONE, 0.0])


func test_dodge_moves_the_character_in_the_wanted_direction() -> void:
	var start: Vector3 = hero.body().global_position
	await play([DODGE] + wait(12), Vector2(1, 0))
	near(angle_difference(hero.heading, -PI / 2), 0.0, 0.01, "looks along the dodge")
	await play(wait(18), Vector2(1, 0))
	var way: Vector3 = hero.body().global_position - start
	check(way.x > hero.dodge.speed * hero.dodge.duration * 0.9, "moved %s" % way)
	near(way.z, 0.0, 0.01)


func test_dodge_over_an_edge_falls() -> void:
	hero.body().global_position = Vector3(74.0, 0.0, 0.0)
	await play([DODGE] + wait(12), Vector2(1, 0))
	check(hero.body().global_position.y < -0.05)
	await play(wait(20))
	equal(hero.state, &"air")


## Takes over like climbing would.
class Hang:
	extends MovementState

	func _name() -> StringName:
		return &"hang"

	func _priority() -> int:
		return 20

	func _can_start(_motor: CharacterMotor, command: EntityCommand) -> bool:
		return command.holds(EntityCommand.Action.INTERACT)

	func _step(_motor: CharacterMotor, command: EntityCommand, _delta: float) -> bool:
		return command.holds(EntityCommand.Action.INTERACT)


func test_better_state_ends_an_attack_but_not_the_cooldown() -> void:
	hero.add_state(Hang.new())
	await play([SKILL, 0, 0])
	var hold: int = EntityCommand.Action.INTERACT
	await play([hold, hold, hold | ATTACK, hold])
	equal([hero.state, hero.combat.act], [&"hang", CombatComponent.Act.NONE])
	near(hero.combat.skill_cooldown, hero.skill.cooldown - 6.0 / 60.0)


func test_defeated_character_stays_down_until_it_is_healed() -> void:
	var party: PartyFighter = hero as PartyFighter
	party.members = party.members.slice(0, 1)  # Nobody takes over.
	hero.combat.lose_health(5000.0, &"trap", &"spikes")
	await play(wait(10), FORWARD)
	equal(hero.state, &"fight")
	near(hero.velocity.length(), 0.0)
	hero.combat.heal(1.0)
	await play(wait(10), FORWARD)
	equal(hero.state, &"ground")


func test_saved_character_continues_its_combo() -> void:
	await play(wait(45), FORWARD)
	await play([ATTACK, 0, ATTACK, 0, 0, 0, 0, 0])
	var saved: Dictionary = JSON.parse_string(JSON.stringify(world.export_state(), "", true, true))
	await play(wait(30))
	var health: float = target.combat.health
	var place: Vector3 = hero.body().global_position
	equal(hero.combat.combo_index, 1)
	world.restore_state(saved)
	check(target.combat.health > health)
	await play(wait(30))
	near(target.combat.health, health)
	check(hero.body().global_position.distance_to(place) < 0.002)


func test_player_defeats_no_target_but_sees_the_damage() -> void:
	await play(wait(45), FORWARD)
	world.set_source(&"hero", PlayerCommandSource.new())
	Input.action_press(&"attack")
	await ticks(12)
	var numbers: Node = station.get_node("DamageNumbers")
	equal(numbers.get_child_count(), 1)
	equal((numbers.get_child(0) as Label3D).text, "53")
	check(target.combat.health < target.combat.stats.max_health)
	await ticks(60)
	equal(numbers.get_child_count(), 0, "numbers disappear")
	await ticks(140)
	equal(target.combat.health, target.combat.stats.max_health, "the target recovers")


func test_attack_area_is_visible_only_before_and_during_the_hit() -> void:
	var shown: AttackArea = station.find_children("*", "AttackArea", false, false)[0] as AttackArea
	# They move in every frame. With interpolation they would start at their last place.
	for node: Node in [shown, station.get_node("DamageNumbers")]:
		check(not node.is_physics_interpolated(), node.name)
	check(not shown.visible)
	await play([ATTACK, 0, 0])
	check(shown.visible)
	equal((shown.material_override as StandardMaterial3D).albedo_color, shown.warning_colour)
	near(shown.global_position.distance_to(hero.body().global_position + hero.combo[0].hit_offset), 0.0, 0.01)
	await play(wait(5))
	equal((shown.material_override as StandardMaterial3D).albedo_color, shown.active_colour)
	await play(wait(8))
	check(not shown.visible)
	await play(wait(20))
	await play([SKILL, 0, 0])
	check(shown.visible)
	near(shown.get_aabb().size.x * shown.scale.x, hero.skill.hit_radius * 2.0, 0.01, "as wide as the hit")


## The hero looks to -z and the target is at its right. At its left the next one would be as close.
func stand_beside_target() -> void:
	hero.body().global_position = target.combat.body.global_position + Vector3(-1.5, 0, 0)
	hero.heading = 0.0
	target.combat.health = target.combat.stats.max_health
	await play(wait(5))


func hits() -> int:
	return int(target.combat.health < target.combat.stats.max_health)


func wait(count: int) -> Array:
	var found: Array = []
	found.resize(count)
	found.fill(0)
	return found


## The hero does these actions, one per tick, while it holds the stick.
func play(actions: Array, move: Vector2 = Vector2.ZERO) -> void:
	var commands: Array[EntityCommand] = []
	for action: int in actions:
		commands.append(EntityCommand.create(move, action))
	world.set_source(&"hero", ScriptedCommandSource.new(commands, world.tick))
	var until: int = world.tick + actions.size()
	while world.tick < until:
		await world.ticked
