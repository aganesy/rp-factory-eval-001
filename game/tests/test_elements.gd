extends GameTestCase
## Elements and reactions of addons/openworld/elements/, and the sample set of the demo.

const DELTA: float = 1.0 / 60.0
const HIT: float = 100.0 * 100.0 / 150.0  # 100 attack against 50 defense.


## Stands still and can be hit.
class Dummy:
	extends SimEntity

	var body: Node3D = Node3D.new()
	var combat: CombatComponent
	var events: Array[String] = []

	func _init(own_id: StringName, place: Vector3, team: StringName) -> void:
		id = own_id
		body.position = place
		add_child(body)
		var stats: CombatStats = CombatStats.new()
		stats.team = team
		stats.max_health = 100000.0
		combat = CombatComponent.new(self, body, stats)
		happened.connect(func(event: StringName, data: Dictionary) -> void:
			events.append(" ".join([event, data.get("reaction", data.get("cause", data.get("element", "")))]).strip_edges()))

	func _step(command: EntityCommand, delta: float) -> void:
		combat.step(command, command.move, delta)

	func _export_state() -> Dictionary:
		return combat.export_state()

	func _restore_state(state: Dictionary) -> void:
		combat.restore_state(state)


var world: SimWorld
var arena: CombatArena
var hero: Dummy
var target: Dummy
var fire: ElementData = element(&"fire")
var water: ElementData = element(&"water")
var ice: ElementData = element(&"ice")


func before_each() -> void:
	world = add(SimWorld.new()) as SimWorld
	world.automatic = false
	arena = CombatArena.new()
	arena.reactions = ReactionTable.new()
	hero = fighter(&"hero", Vector3.ZERO, &"party")
	target = fighter(&"target", Vector3(0, 0, -2), &"monsters")


func test_element_stays_decays_and_is_renewed_without_adding_up() -> void:
	strike(target, fire, 1.0)
	near(target.combat.elements.strength(&"fire"), 1.0)
	play(150)
	near(target.combat.elements.strength(&"fire"), 0.75)
	strike(target, fire, 0.5)
	near(target.combat.elements.strength(&"fire"), 0.75, 0.001, "a weak one does not replace a strong one")
	strike(target, fire, 1.0)
	near(target.combat.elements.strength(&"fire"), 1.0, 0.001, "renewed")
	play(599)
	equal(target.combat.elements.names(), [&"fire"] as Array[StringName])
	play(2)
	check(target.combat.elements.names().is_empty())


func test_reaction_multiplies_the_hit_and_uses_up_the_element() -> void:
	reaction(&"steam", fire, water).multiplier = 2.0
	strike(target, fire)
	near(lost(), HIT)
	strike(target, water)
	near(lost(), HIT * 2.0)
	check(target.combat.elements.names().is_empty(), "the second element must not stay")
	equal(target.events, ["element_applied fire", "damaged hit", "element_applied water", "reacted steam", "damaged hit"])
	strike(target, water)
	near(lost(), HIT)


func test_order_matters_only_if_configured() -> void:
	var steam: ReactionData = reaction(&"steam", fire, water)
	strike(target, water)
	strike(target, fire)
	check("reacted steam" in target.events)
	target.events.clear()
	steam.either_order = false
	strike(target, water)
	strike(target, fire)
	check(not "reacted steam" in target.events)
	equal(target.combat.elements.names(), [&"water", &"fire"] as Array[StringName])


func test_weak_element_leaves_the_rest_of_a_strong_one() -> void:
	reaction(&"steam", fire, water).consumption = 0.5
	strike(target, fire, 2.0)
	strike(target, water, 1.0)
	near(target.combat.elements.strength(&"fire"), 1.5)
	equal(target.combat.elements.names(), [&"fire"] as Array[StringName])
	strike(target, water, 10.0)
	check(target.combat.elements.names().is_empty())


func test_arriving_element_reacts_with_the_oldest_first_until_it_is_used_up() -> void:
	reaction(&"steam", fire, water)
	reaction(&"freeze", ice, water)
	strike(target, ice)
	strike(target, fire)
	target.events.clear()
	strike(target, water, 1.0)
	equal(target.events, ["element_applied water", "reacted freeze", "damaged hit"])
	equal(target.combat.elements.names(), [&"fire"] as Array[StringName])
	strike(target, ice)
	target.events.clear()
	strike(target, water, 2.0)
	equal(target.events, ["element_applied water", "reacted steam", "reacted freeze", "damaged hit"])


func test_simultaneous_hits_count_in_the_order_of_the_attacker_ids() -> void:
	reaction(&"steam", fire, water).multiplier = 3.0
	for order: Array in [[&"a", &"b"], [&"b", &"a"]]:
		var made: Dictionary[StringName, Dummy] = {}
		for name: StringName in order:
			made[name] = fighter(name, Vector3.ZERO, &"party")
			made[name].combat.combo = [attack(fire if name == &"a" else water, 1.0)] as Array[AttackData]
		target.events.clear()
		var commands: Array[EntityCommand] = [EntityCommand.create(Vector2.ZERO, EntityCommand.Action.ATTACK)]
		for name: StringName in order:
			world.set_source(name, ScriptedCommandSource.new(commands, world.tick))
		play(30)
		equal(target.events, ["element_applied fire", "damaged hit", "element_applied water", "reacted steam", "damaged hit"])
		for name: StringName in order:
			arena.remove(name)
			made[name].free()


func test_area_hits_opponents_around_the_target_once() -> void:
	var blast: ReactionData = reaction(&"blast", fire, water)
	blast.area_radius = 3.0
	blast.area_damage = 0.5
	var near_one: Dummy = fighter(&"near", Vector3(2, 0, -2), &"monsters")
	var far_one: Dummy = fighter(&"far", Vector3(9, 0, -2), &"monsters")
	var friend: Dummy = fighter(&"friend", Vector3(1, 0, -2), &"party")
	strike(target, fire)
	lost()
	strike(target, water)
	near(lost(), HIT * 1.5)
	equal([near_one.events, far_one.events, friend.events, hero.events], [["damaged blast"], [], [], []])


func test_spreading_reactions_end_after_one_for_each_target() -> void:
	# Fire and water call for each other without an end.
	for pair: Array in [[fire, water, fire], [water, fire, water]]:
		var spread: ReactionData = reaction(StringName("spread_%s" % pair[1].name), pair[0], pair[1])
		spread.either_order = false
		spread.area_radius = 100.0
		spread.area_damage = 0.1
		spread.area_element = pair[2]
		spread.area_strength = 5.0
	var crowd: Array[Dummy] = [target]
	for i: int in 9:
		crowd.append(fighter(StringName("m%d" % i), Vector3(i, 0, -4), &"monsters"))
	for i: int in crowd.size():
		strike(crowd[i], fire if i % 2 == 0 else water)
		crowd[i].events.clear()
	strike(target, water)
	var total: int = 0
	for one: Dummy in crowd:
		var reacted: int = one.events.filter(func(event: String) -> bool: return event.begins_with("reacted")).size()
		check(reacted <= 1, "%s reacted %d times" % [one.id, reacted])
		total += reacted
	check(total > 2, "nothing spread")


func test_one_attack_on_a_group_makes_each_fighter_react_once() -> void:
	# The third one comes into reach while the attack still strikes, after a saved game was loaded.
	var near_one: Dummy = fighter(&"near", target.body.position + Vector3(0.5, 0, 0), &"wild")
	var late: Dummy = fighter(&"late", target.body.position + Vector3(0, 0, -3), &"wild")
	var group: Array[Dummy] = [target, near_one, late]
	var ember: ElementData = element(&"ember")
	var gale: ElementData = element(&"gale")
	var wildfire: ReactionData = reaction(&"wildfire", ember, gale)
	wildfire.area_radius = 5.0
	wildfire.area_element = gale
	arena.reactions = ReactionTable.new()
	arena.reactions.reactions = [wildfire] as Array[ReactionData]
	for dummy: Dummy in group:
		dummy.combat.elements.apply(ember, 5.0, null)
	var swing: AttackData = attack(gale, 1.0)
	swing.active = 0.2
	hero.combat.combo = [swing] as Array[AttackData]
	var press: EntityCommand = EntityCommand.create(Vector2.ZERO, EntityCommand.Action.ATTACK)
	world.set_source(&"hero", ScriptedCommandSource.new([press] as Array[EntityCommand], world.tick))
	while not "reacted wildfire" in target.events:
		play(1)
		check(world.tick < 100, "no reaction")
		if world.tick >= 100:
			return
	world.restore_state(JSON.parse_string(JSON.stringify(world.export_state(), "", true, true)))
	late.body.position = target.body.position
	play(30)
	for dummy: Dummy in group:
		equal(dummy.events.count("reacted wildfire"), 1, String(dummy.id))
	check("damaged %s" % swing.name in late.events, "the late one was not hit")
	check(not hero.combat.export_state()["reacted"], "the next attack starts again")


func test_damage_over_time_pulses_and_restarts_without_adding_up() -> void:
	var burn: ReactionData = reaction(&"burn", fire, water)
	burn.pulse_damage = 0.1
	burn.pulse_interval = 0.5
	burn.pulses = 3
	strike(target, fire)
	strike(target, water)
	lost()
	play(29)
	near(lost(), 0.0)
	play(1)
	near(lost(), HIT * 0.1)
	strike(target, fire)
	strike(target, water)
	lost()
	play(300)
	near(lost(), HIT * 0.3)
	strike(target, fire)
	strike(target, water)
	hero.combat.stats.attack = 10.0
	strike(target, fire)
	strike(target, water)
	lost()
	play(300)
	near(lost(), HIT * 0.3, 0.001, "a weak attacker must not lower the damage")


func test_fighter_defeated_by_damage_over_time_starts_nothing_in_that_tick() -> void:
	var burn: ReactionData = reaction(&"burn", fire, water)
	burn.pulse_damage = 0.1
	burn.pulse_interval = 0.5
	burn.pulses = 1
	target.combat.combo = [attack(null, 0.0)]
	strike(target, fire)
	strike(target, water)
	play(29)
	target.combat.health = 1.0
	world.set_source(target.id, ScriptedCommandSource.new([EntityCommand.create(Vector2.ZERO, EntityCommand.Action.ATTACK)], world.tick))
	play(1)
	check(target.combat.is_defeated(), "the pulse did not come in this tick")
	equal(target.combat.act, CombatComponent.Act.NONE)
	# Nothing may go on after it is brought back.
	target.combat.heal(1000.0)
	play(1)
	equal(target.combat.act, CombatComponent.Act.NONE)


func test_two_reactions_to_one_hit_multiply_each_other() -> void:
	reaction(&"steam", fire, water).multiplier = 1.5
	reaction(&"freeze", ice, water).multiplier = 2.0
	strike(target, fire)
	strike(target, ice)
	lost()
	strike(target, water, 2.0)
	near(lost(), HIT * 3.0)


func test_hold_stops_attacks_and_ends() -> void:
	reaction(&"freeze", ice, water).hold_time = 0.5
	target.combat.combo = [attack(null, 1.0)] as Array[AttackData]
	var commands: Array[EntityCommand] = []
	for i: int in 200:
		commands.append(EntityCommand.create(Vector2.ZERO, EntityCommand.Action.ATTACK if i % 2 == 0 else 0))
	world.set_source(&"target", ScriptedCommandSource.new(commands, world.tick))
	play(2)
	equal(target.combat.act, CombatComponent.Act.ATTACK)
	strike(target, ice)
	strike(target, water)
	equal([target.combat.act, target.combat.moves_freely()], [CombatComponent.Act.NONE, false])
	play(29)
	equal(target.combat.act, CombatComponent.Act.NONE)
	check(not "released" in target.events)
	play(3)
	check("released" in target.events)
	equal(target.combat.act, CombatComponent.Act.ATTACK)


func test_shorter_hold_does_not_cut_a_longer_one() -> void:
	reaction(&"freeze", ice, water).hold_time = 1.0
	reaction(&"stun", ice, fire).hold_time = 0.1
	strike(target, ice)
	strike(target, water)
	strike(target, ice)
	strike(target, fire)
	play(30)
	check(target.combat.elements.is_held())


func test_defeat_and_dodge_leave_no_element() -> void:
	target.combat.health = 1.0
	strike(target, fire)
	check(target.combat.is_defeated() and target.combat.elements.names().is_empty())
	var other: Dummy = fighter(&"other", Vector3.ZERO, &"monsters")
	other.combat.dodge = DodgeData.new()
	var commands: Array[EntityCommand] = [EntityCommand.create(Vector2.ZERO, EntityCommand.Action.DODGE)]
	world.set_source(&"other", ScriptedCommandSource.new(commands, world.tick))
	play(1)
	check(other.combat.is_invulnerable())
	strike(other, fire)
	check(other.combat.elements.names().is_empty())


func test_saved_state_continues_like_the_original() -> void:
	var all: ReactionData = reaction(&"all", fire, water)
	all.pulse_damage = 0.1
	all.pulses = 5
	all.hold_time = 1.0
	all.consumption = 0.3
	strike(target, ice, 0.9)
	strike(target, fire)
	strike(target, water)
	play(40)
	var twin: Dummy = fighter(&"twin", Vector3(50, 0, 0), &"monsters")
	twin.restore_state(JSON.parse_string(JSON.stringify(target.export_state(), "", true, true)))
	for i: int in 200:
		play(1)
		equal(twin.export_state(), target.export_state(), "tick %d" % i)
	strike(twin, water)
	check("reacted all" in twin.events, "the restored element reacts")


func test_sample_set_has_working_reactions_of_every_kind() -> void:
	arena.reactions = load("res://demo/elements/reactions.tres") as ReactionTable
	var names: Dictionary[StringName, bool] = {}
	var kinds: Array[bool] = [false, false, false, false]
	for sample: ReactionData in arena.reactions.reactions:
		names[sample.present.name] = true
		names[sample.arriving.name] = true
		kinds[0] = kinds[0] or sample.multiplier != 1.0
		kinds[1] = kinds[1] or sample.area_radius > 0.0 and sample.area_damage > 0.0
		kinds[2] = kinds[2] or sample.pulses > 0 and sample.pulse_damage > 0.0
		kinds[3] = kinds[3] or sample.hold_time > 0.0
		var one: Dummy = fighter(StringName("for_%s" % sample.name), Vector3(100, 0, 0), &"monsters")
		strike(one, sample.present)
		strike(one, sample.arriving)
		check("reacted %s" % sample.name in one.events, "%s: %s" % [sample.name, one.events])
		arena.remove(one.id)
	check(names.size() >= 4 and arena.reactions.reactions.size() >= 4)
	equal(kinds, [true, true, true, true] as Array[bool])


func element(name: StringName) -> ElementData:
	var made: ElementData = ElementData.new()
	made.name = name
	return made


func reaction(name: StringName, present: ElementData, arriving: ElementData) -> ReactionData:
	var made: ReactionData = ReactionData.new()
	made.name = name
	made.present = present
	made.arriving = arriving
	arena.reactions.reactions.append(made)
	return made


func attack(with: ElementData, strength: float) -> AttackData:
	var made: AttackData = AttackData.new()
	made.name = &"hit"
	made.hit_radius = 2.0
	made.element = with
	made.element_strength = strength
	return made


func strike(on: Dummy, with: ElementData, strength: float = 1.0) -> void:
	on.combat.receive(hero.combat, attack(with, strength))


func fighter(id: StringName, place: Vector3, team: StringName) -> Dummy:
	var made: Dummy = Dummy.new(id, place, team)
	add(made)
	check(world.register(made))
	arena.add(made.combat)
	return made


func play(ticks_to_play: int) -> void:
	for i: int in ticks_to_play:
		world.advance(DELTA)


## Health that the target has lost since the last call.
func lost() -> float:
	var amount: float = target.combat.stats.max_health - target.combat.health
	target.combat.health = target.combat.stats.max_health
	return amount
