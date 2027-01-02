extends GameTestCase
## The elements station in the main scene.


func test_hero_charges_attacks_on_pads_and_causes_a_reaction() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var hero: CharacterBody3D = main.get_node("Hero") as CharacterBody3D
	var station: Node3D = main.find_child("Elements", true, false) as Node3D
	check(station != null, "the station is missing")
	await ticks(5)
	var body: Node3D = station.get_node("Targets/Middle") as Node3D
	var target: SimEntity = body.get_node("Entity") as SimEntity
	var reactions: Array[String] = []
	target.happened.connect(func(event: StringName, data: Dictionary) -> void:
		if event == &"reacted":
			reactions.append(data["reaction"]))
	for pad: String in ["Ember", "Tide"]:
		hero.global_position = (station.get_node("Pads/" + pad) as Node3D).global_position
		await ticks(5)
		hero.global_position = body.global_position + Vector3(0, 0, 1.3)
		await ticks(5)
		Input.action_press(&"attack")
		await ticks(3)
		Input.action_release(&"attack")
		await ticks(60)
	equal(reactions, ["steamburst"] as Array[String])
	check((load("res://demo/combat/slash_1.tres") as AttackData).element == null, "the shared file changed")


func test_held_hero_neither_walks_nor_jumps_until_released() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var fighter: Fighter = main.get_node("Hero/Motor") as Fighter
	var world: SimWorld = main.get_node("World") as SimWorld
	await ticks(5)
	fighter.combat.elements.hold = 0.5
	var start: Vector3 = fighter.body().global_position
	var commands: Array[EntityCommand] = []
	for i: int in 60:
		commands.append(EntityCommand.create(Vector2(0, -1), EntityCommand.Action.JUMP if i in range(5, 10) else 0))
	world.set_source(fighter.id, ScriptedCommandSource.new(commands, world.tick))
	await ticks(25)
	check(fighter.body().global_position.distance_to(start) < 0.01, "moved to %s" % fighter.body().global_position)
	await ticks(30)
	check(fighter.body().global_position.distance_to(start) > 1.0, "still held")


func test_button_pressed_during_a_hold_does_nothing_at_its_end() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var fighter: Fighter = main.get_node("Hero/Motor") as Fighter
	var world: SimWorld = main.get_node("World") as SimWorld
	var events: Array[StringName] = []
	fighter.happened.connect(func(event: StringName, _data: Dictionary) -> void:
		if event in [&"released", &"jumped", &"glider_opened"]:
			events.append(event))
	for height: float in [0.0, 60.0]:
		world.set_source(fighter.id, null)
		fighter.body().global_position = Vector3(0, height, 0)
		await ticks(15)
		events.clear()
		fighter.combat.elements.hold = 0.5
		var commands: Array[EntityCommand] = []
		for i: int in 60:
			# Down during the hold and long after it, then a new press.
			commands.append(EntityCommand.create(Vector2.ZERO, EntityCommand.Action.JUMP if i >= 10 and i != 50 else 0))
		world.set_source(fighter.id, ScriptedCommandSource.new(commands, world.tick))
		await ticks(50)
		equal(events, [&"released"] as Array[StringName], "from a height of %d" % height)
		await ticks(8)
		equal(events.slice(1), [&"glider_opened" if height > 0.0 else &"jumped"] as Array[StringName])


func test_hold_also_stops_a_state_that_outranks_the_fight() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var fighter: Fighter = main.get_node("Hero/Motor") as Fighter
	var world: SimWorld = main.get_node("World") as SimWorld
	fighter.add_state(Drift.new())
	var commands: Array[EntityCommand] = []
	for i: int in 60:
		commands.append(EntityCommand.create(Vector2(0, -1)))
	world.set_source(fighter.id, ScriptedCommandSource.new(commands, world.tick))
	await ticks(10)
	equal(fighter.state, &"drift")
	fighter.combat.elements.hold = 0.5
	await ticks(2)
	var start: Vector3 = fighter.body().global_position
	await ticks(20)
	check(fighter.body().global_position.distance_to(start) < 0.01, "moved to %s" % fighter.body().global_position)


## Moves like climbing, with a higher priority than the fight.
class Drift:
	extends MovementState

	func _name() -> StringName:
		return &"drift"

	func _priority() -> int:
		return 20

	func _can_start(_motor: CharacterMotor, _command: EntityCommand) -> bool:
		return true

	func _step(motor: CharacterMotor, command: EntityCommand, delta: float) -> bool:
		motor.velocity = motor.direction(command)
		motor.move(delta, false)
		return true
