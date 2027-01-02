extends GameTestCase
## Switches characters with the same commands as a player.

const SWITCH_1: int = EntityCommand.Action.SWITCH_1
const SWITCH_2: int = EntityCommand.Action.SWITCH_2
const SWITCH_3: int = EntityCommand.Action.SWITCH_3
const ATTACK: int = EntityCommand.Action.ATTACK
const SKILL: int = EntityCommand.Action.SKILL
const DODGE: int = EntityCommand.Action.DODGE
const JUMP: int = EntityCommand.Action.JUMP
const FORWARD: Vector2 = Vector2(0, -1)

var world: SimWorld
var arena: CombatArena
var party: PartyFighter
var events: Array[String] = []


func before_each() -> void:
	var ground: DemoBlock = DemoBlock.new()
	ground.size = Vector3(80, 1, 80)
	ground.position.y = -0.5
	add(ground)
	world = add(SimWorld.new()) as SimWorld
	arena = CombatArena.new()
	party = spawn(&"hero")
	await play(5)
	events.clear()


func test_switch_keeps_position_facing_and_motion() -> void:
	await play(30, Vector2(1, 0), EntityCommand.Action.SPRINT)
	var before: Dictionary = party.export_state()
	await play(1, Vector2(1, 0), EntityCommand.Action.SPRINT | SWITCH_2)
	equal(party.active, 1)
	near(party.velocity.x, party.settings.sprint_speed)
	near(party.body().global_position.x - float(before["position"][0]), party.settings.sprint_speed / 60.0, 0.001)
	equal([party.heading, String(party.state)], [before["heading"], before["state"]])
	equal(events, ["switched 0 1"] as Array[String])


func test_next_switch_waits_for_the_cooldown() -> void:
	await play(1, Vector2.ZERO, SWITCH_2)
	await play(20)
	await play(1, Vector2.ZERO, SWITCH_3)
	equal(party.active, 1, "too early")
	await play(38)
	await play(40, Vector2.ZERO, SWITCH_3)
	equal(party.active, 2)
	party.switch_cooldown = 0.0
	await play(1)
	await play(1, Vector2.ZERO, SWITCH_3)
	equal([party.active, party.switch_cooldown], [2, 0.0], "a switch to the same character")
	await play(5, Vector2.ZERO, EntityCommand.Action.SWITCH_4)
	equal(party.active, 2, "there is no fourth character")


func test_each_character_keeps_its_health_and_cooldown() -> void:
	party.combat.lose_health(300.0, &"trap", &"trap")
	await play(1, Vector2.ZERO, SKILL)
	await play(60)
	var left: float = party.combat.skill_cooldown
	await play(1, Vector2.ZERO, SWITCH_2)
	equal([party.combat.health, party.combat.skill_cooldown, party.combat.stats], [200.0, 0.0, party.members[1].stats])
	await play(60)
	near(party.skill_cooldown_of(0), left - 61.0 / 60.0, 0.001, "goes on off the field")
	await play(1, Vector2.ZERO, SWITCH_1)
	equal(party.combat.health, 700.0)
	near(party.combat.skill_cooldown, left - 62.0 / 60.0)


func test_stamina_is_shared() -> void:
	await play(30, FORWARD, EntityCommand.Action.SPRINT)
	var left: float = party.stamina.value
	await play(1, Vector2.ZERO, SWITCH_2)
	equal(party.stamina.value, left)
	check(left < party.stamina.maximum)


func test_switch_ends_an_attack_and_a_held_button_starts_none() -> void:
	await play(5, Vector2.ZERO, ATTACK)
	equal(party.combat.act, CombatComponent.Act.ATTACK)
	await play(3, Vector2.ZERO, ATTACK | SWITCH_2)
	equal([party.active, party.combat.act, party.state], [1, CombatComponent.Act.NONE, &"ground"])
	await play(1)
	await play(1, Vector2.ZERO, ATTACK)
	equal(party.combat.current_attack(), party.members[1].combo[0])


func test_switch_is_refused_during_a_dodge() -> void:
	await play(1, FORWARD, DODGE)
	await play(1, FORWARD, SWITCH_2)
	equal([party.active, party.combat.act], [0, CombatComponent.Act.DODGE])
	await play(30)
	await play(1, FORWARD, SWITCH_2)
	equal(party.active, 1)


func test_switch_does_not_break_a_hold() -> void:
	party.combat.elements.hold = 0.5
	await play(5, Vector2.ZERO, SWITCH_2)
	equal(party.active, 0)
	await play(30)
	await play(1, Vector2.ZERO, SWITCH_2)
	equal(party.active, 1)


func test_press_during_the_cooldown_is_not_kept() -> void:
	party.switch_cooldown = 0.2
	await play(30, Vector2.ZERO, SWITCH_2)
	equal(party.active, 0)


func test_loaded_defeat_is_not_reported_again() -> void:
	for i: int in 3:
		party.combat.lose_health(INF, &"trap", &"trap")
		await play(1)
	var saved: Dictionary = party.export_state()
	party.body().free()
	events.clear()
	party = spawn(&"hero")
	party.restore_state(saved)
	await play(3)
	equal(events.size(), 0)


func test_switch_while_falling_gliding_and_climbing_goes_on_there() -> void:
	await play(1, FORWARD, JUMP)
	await play(5, FORWARD)
	var rise: float = party.velocity.y
	await play(1, FORWARD, SWITCH_2)
	equal([party.active, party.state], [1, &"air"])
	near(party.velocity.y, rise - party.settings.gravity / 60.0, 0.001)
	party.switch_cooldown = 0.0
	party.body().global_position.y += 5.0
	await play(1, FORWARD, JUMP)
	equal(party.state, &"glide")
	await play(1, FORWARD, SWITCH_1)
	await play(5, FORWARD)
	equal([party.active, party.state], [0, &"glide"])
	await play(1, FORWARD, JUMP)
	await play(60, FORWARD)
	var wall: DemoBlock = DemoBlock.new()
	wall.size = Vector3(4, 10, 2)
	wall.position = party.body().global_position + Vector3(0, 0, -5)
	add(wall)
	while party.state != &"climb":
		await play(1, FORWARD)
	await play(20, FORWARD)
	party.switch_cooldown = 0.0
	var height: float = party.body().global_position.y
	await play(1, FORWARD, SWITCH_3)
	await play(10, FORWARD)
	equal([party.active, party.state], [2, &"climb"])
	check(party.body().global_position.y > height + 0.3)


func test_defeated_character_is_replaced_at_once_and_cannot_return() -> void:
	await play(1, Vector2.ZERO, SWITCH_2)
	party.combat.elements.hold = 5.0
	party.combat.lose_health(INF, &"trap", &"trap")
	await play(1, FORWARD)
	equal([party.active, party.state], [2, &"ground"], "the next one, without waiting")
	check(party.velocity.length() > 0.0, "can move at once")
	party.switch_cooldown = 0.0
	await play(1, Vector2.ZERO, SWITCH_2)
	equal(party.active, 2, "a defeated one was selected")
	party.heal(1, 50.0)
	await play(1)
	await play(1, Vector2.ZERO, SWITCH_2)
	equal([party.active, party.combat.health], [1, 50.0])


func test_defeated_party_is_reported_once_until_someone_is_healed() -> void:
	for i: int in 3:
		party.combat.lose_health(INF, &"trap", &"trap")
		await play(1)
	await play(20, FORWARD, SWITCH_2)
	equal(events.count("party_defeated"), 1)
	equal([party.state, party.velocity.length()], [&"fight", 0.0])
	party.heal(1, 100.0)
	await play(2)
	equal([party.active, party.combat.health], [1, 100.0])
	party.combat.lose_health(INF, &"trap", &"trap")
	await play(5)
	equal(events.count("party_defeated"), 2)


func test_hits_reach_the_character_in_the_field() -> void:
	arena.add(party.combat)
	var enemy: PartyFighter = spawn(&"enemy", Vector3(0, 0, -1.2))
	enemy.combat.stats = CombatStats.new()
	arena.add(enemy.combat)
	await play(1, Vector2.ZERO, SWITCH_2)
	check(enemy.combat.receive(party.combat, party.skill) > 0.0)
	check(party.combat.receive(enemy.combat, party.skill) > 0.0)
	check(party.health_of(1) < 200.0)
	equal(party.health_of(0), 1000.0)


func test_saved_party_continues_the_same_way() -> void:
	for tick: int in 150:
		var twin: PartyFighter = spawn(&"twin", Vector3(20, 0, 20))
		twin.body().add_collision_exception_with(party.body())
		party.body().add_collision_exception_with(twin.body())
		twin.restore_state(JSON.parse_string(JSON.stringify(party.export_state(), "", true, true)))
		var actions: int = {5: SKILL, 50: SWITCH_2, 60: ATTACK, 70: DODGE, 120: SWITCH_3}.get(tick, 0)
		if tick == 100:
			for fighter: PartyFighter in [party, twin]:
				fighter.combat.lose_health(INF, &"trap", &"trap")
		await play(1, FORWARD if tick < 30 else Vector2.ZERO, actions)
		for key: String in ["party", "combat", "state"]:
			equal(rounded(twin.export_state()[key]), rounded(party.export_state()[key]), "tick %d" % tick)
		twin.body().free()
	equal(party.active, 2)


## A number can change in its last digits on the way through JSON.
func rounded(value: Variant) -> Variant:
	if value is float:
		return snappedf(value, 0.000001)
	if value is Array:
		return (value as Array).map(rounded)
	if value is Dictionary:
		var made: Dictionary = {}
		for key: Variant in value:
			made[key] = rounded(value[key])
		return made
	return value


func test_more_than_four_members_are_cut() -> void:
	var made: PartyFighter = spawn(&"crowd", Vector3(9, 0, 9), 6)
	equal(made.members.size(), 4)
	check(made.can_switch_to(3) and not made.can_switch_to(4) and not made.can_switch_to(-1))


func test_display_and_figure_follow_the_party() -> void:
	var bar: PartyBar = add(PartyBar.new())
	var figure: PartyFigure = add(PartyFigure.new())
	for member: PartyMember in party.members:
		var shape: Node3D = Node3D.new()
		shape.name = member.title
		member.figure = PackedScene.new()
		member.figure.pack(shape)
		shape.free()
	bar.party = party
	figure.party = party
	await play(1, Vector2.ZERO, SWITCH_2)
	party.combat.lose_health(50.0, &"trap", &"trap")
	await play(3)
	equal(figure.get_children().map(func(node: Node) -> String: return node.name), ["Two"])
	equal((bar.get_child(2) as Label).text, "> 2 Two")
	equal([(bar.get_child(3) as ProgressBar).value, (bar.get_child(3) as ProgressBar).max_value], [150.0, 200.0])
	equal((bar.get_child(0) as Label).text, "1 One")
	var fill: StyleBoxFlat = bar.get_child(3).get_theme_stylebox(&"fill") as StyleBoxFlat
	equal(fill.bg_color, bar.health_colour)
	party.combat.lose_health(100.0, &"trap", &"trap")
	await play(3)
	equal(fill.bg_color, bar.low_colour)
	equal((bar.get_child(1).get_theme_stylebox(&"fill") as StyleBoxFlat).bg_color, bar.health_colour, "only one is hurt")


func test_demo_hero_loses_and_regains_its_party() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	await ticks(3)
	var hero: PartyFighter = main.get_node("Hero/Motor")
	hero.body().global_position = (main.get_node("Party/Thorns") as Node3D).global_position + Vector3(0, 0.05, 0)
	for i: int in 60 * 20:
		if hero.combat.is_defeated() and hero.active == 3:
			break
		await ticks(1)
	equal([0, 1, 2, 3].map(hero.health_of), [0.0, 0.0, 0.0, 0.0])
	hero.body().global_position = (main.get_node("Party/Spring") as Node3D).global_position + Vector3(0, 0.05, 0)
	await ticks(60 * 5)
	for place: int in 4:
		equal(hero.health_of(place), hero.members[place].stats.max_health)


func spawn(id: StringName, where: Vector3 = Vector3.ZERO, size: int = 3) -> PartyFighter:
	var body: CharacterBody3D = CharacterBody3D.new()
	var holder: CollisionShape3D = CollisionShape3D.new()
	var shape: CylinderShape3D = CylinderShape3D.new()
	shape.height = 1.8
	shape.radius = 0.35
	holder.shape = shape
	holder.position.y = 0.9
	body.add_child(holder)
	var made: PartyFighter = PartyFighter.new()
	made.id = id
	made.settings = MovementSettings.new()
	for place: int in size:
		var member: PartyMember = PartyMember.new()
		member.title = ["One", "Two", "Three", "Four", "Five", "Six"][place]
		member.stats = CombatStats.new()
		member.stats.max_health = [1000.0, 200.0, 500.0, 1.0, 1.0, 1.0][place]
		member.combo = [AttackData.new()]
		member.skill = AttackData.new()
		member.skill.cooldown = 5.0
		member.dodge = DodgeData.new()
		made.members.append(member)
	made.stamina = Stamina.new()
	made.add_child(made.stamina)
	made.add_state(ClimbState.new(ClimbSettings.new()))
	made.add_state(GlideState.new())
	body.add_child(made)
	body.position = where
	add(body)
	made.happened.connect(func(event: StringName, data: Dictionary) -> void:
		if event == &"switched":
			events.append("switched %d %d" % [data["from"], data["to"]])
		elif event == &"party_defeated":
			events.append("party_defeated"))
	check(world.register(made))
	return made


## Gives the same command to every character for some ticks.
func play(count_of_ticks: int, move: Vector2 = Vector2.ZERO, actions: int = 0) -> void:
	var commands: Array[EntityCommand] = []
	for i: int in count_of_ticks:
		commands.append(EntityCommand.create(move, actions))
	for id: StringName in world.ids():
		world.set_source(id, ScriptedCommandSource.new(commands, world.tick))
	var until: int = world.tick + count_of_ticks
	while world.tick < until:
		await world.ticked
