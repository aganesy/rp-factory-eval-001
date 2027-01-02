extends GameTestCase
## Plays the small game on the streamed map from the gate to the last chest.

const SCENE: PackedScene = preload("res://demo/adventure/adventure.tscn")
const MAIN: PackedScene = preload("res://demo/main.tscn")
const ATTACK: int = EntityCommand.Action.ATTACK
const INTERACT: int = EntityCommand.Action.INTERACT
const JUMP: int = EntityCommand.Action.JUMP

var game: DemoAdventure
var bot: Bot
var _folder: String


class Bot:
	extends CommandSource
	var goal: Vector3 = Vector3.INF
	var actions: int = 0
	## Presses the button in every second tick instead of holding it.
	var taps: bool = false
	var _last: Vector3
	## Ticks without a step forward. From [constant PATIENCE] on, it walks sideways around what is in the way.
	var _stuck: int = 0
	const PATIENCE: int = 30
	const DETOUR: int = 45

	func sample(entity: SimEntity, tick: int) -> EntityCommand:
		var place: Vector3 = (entity as CharacterMotor).body().global_position
		var way: Vector3 = (goal - place) * Vector3(1, 0, 1)
		var walks: bool = goal.is_finite() and way.length() > 0.3
		var look: Vector2 = Vector2(atan2(-way.x, -way.z), 0.0) if walks else Vector2.ZERO
		if not walks or actions:
			_stuck = 0
		elif _stuck >= PATIENCE or place.distance_to(_last) < 0.02:
			_stuck = (_stuck + 1) % (PATIENCE + DETOUR)
		else:
			_stuck = 0
		_last = place
		if _stuck >= PATIENCE:
			look.x += PI / 2
		return EntityCommand.create(Vector2.UP if walks else Vector2.ZERO, 0 if taps and tick % 2 else actions, look)


func before_each() -> void:
	_folder = "user://adventure_%d" % Time.get_ticks_usec()
	await start()


func after_each() -> void:
	tree.paused = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	for file: String in DirAccess.get_files_at(_folder) if DirAccess.dir_exists_absolute(_folder) else PackedStringArray():
		DirAccess.remove_absolute(_folder.path_join(file))
	DirAccess.remove_absolute(_folder)


func test_gate_in_the_main_scene_leads_to_the_adventure() -> void:
	game.free()
	var main: Node = add(MAIN.instantiate())
	var hero: Node3D = main.get_node("Hero") as Node3D
	await ticks(5)
	for station: DemoStation in main.get("stations"):
		if station.title == "Adventure":
			hero.global_position = station.global_position + Vector3(0, 0, 5)
	await ticks(5)
	Input.action_press(&"interact")
	await ticks(3)
	Input.action_release(&"interact")
	await ticks(5)
	check(tree.current_scene is DemoAdventure, "no adventure")
	tree.unload_current_scene()
	await ticks(2)


func test_camp_is_cleared_the_chest_opened_and_the_game_continued() -> void:
	check(game.streamer.find_chunk(Vector2i(-2, 0)) == null, "the camp is loaded from the start")
	await walk(Vector3(-40, 0, 5), 20.0)
	await walk(Vector3(-82, 0, 2), 20.0)
	check(game.streamer.find_chunk(Vector2i(1, 0)) == null, "the east is still loaded")
	var chest: DemoChest = game.streamer.find_chunk(Vector2i(-2, 0)).get_node("Chest") as DemoChest
	await fight()
	check(not chest.entity.is_locked())
	await walk(chest.global_position + Vector3(0, 0, 1.5), 15.0)
	await press(INTERACT)
	equal(game.goal.opened, ["wood_chest"] as Array[String])
	# The chest saved the game by itself.
	var place: Vector3 = game.hero.global_position
	var health: float = game.party.combat.health
	game.free()
	await start()
	check(game.hero.global_position.distance_to(place) < 0.1, "the hero is at %s" % game.hero.global_position)
	near(game.party.combat.health, health)
	chest = game.streamer.find_chunk(Vector2i(-2, 0)).get_node("Chest") as DemoChest
	check(chest.entity.is_used, "the chest is closed again")
	equal(game.goal.opened, ["wood_chest"] as Array[String])
	check(game.world.find_entity(&"wood_camp_1/Fighter") != null)
	check((game.world.find_entity(&"wood_camp_1/Fighter") as Fighter).combat.is_defeated(), "the camp is back")


func test_cliff_leads_by_gliding_to_the_high_camp_and_its_chest() -> void:
	await walk(Vector3(8, 0, -30), 20.0)
	await walk(Vector3(8, 0, -44), 15.0)
	near(game.hero.global_position.y, 14.0, 0.1, "height at %s" % game.hero.global_position)
	await until(func() -> bool: return game.party.stamina.value == game.party.stamina.maximum, 10.0)
	await walk(Vector3(14, 0, -60), 15.0)
	var target: Vector3 = Vector3(36, 0, -84)
	bot.goal = target
	await until(func() -> bool: return game.hero.global_position.y < 13.0, 5.0)
	await press(JUMP)
	equal(game.party.state, &"glide")
	await until(func() -> bool: return game.party.grounded, 15.0)
	near(game.hero.global_position.y, 6.0, 0.1, "height at %s" % game.hero.global_position)
	var chest: DemoChest = game.streamer.find_chunk(Vector2i(1, -2)).get_node("Chest") as DemoChest
	check(chest.entity.is_locked(), "nobody guards the chest")
	await fight()
	check(not chest.entity.is_locked())
	await walk(chest.global_position + Vector3(0, 0, 1.5), 20.0)
	await press(INTERACT)
	equal(game.goal.opened, ["high_chest"] as Array[String])


func test_last_chest_completes_the_game() -> void:
	var events: Array[StringName] = []
	game.goal.happened.connect(func(event: StringName, _data: Dictionary) -> void: events.append(event))
	for chest: StringName in [&"wood_chest", &"wood_chest", &"high_chest"]:
		game.goal.note(&"used", {}, chest)
	equal(events, [&"progressed", &"completed"] as Array[StringName])


func test_each_message_stays_for_three_seconds() -> void:
	var message: Label = game.get_node("Hud/Message") as Label
	game.show_message("First")
	await ticks(150)
	game.show_message("Second")
	await ticks(170)
	equal([message.text, message.modulate.a], ["Second", 1.0])
	await ticks(80)
	near(message.modulate.a, 0.0)


func test_crown_of_a_tree_does_not_hide_the_hero() -> void:
	var tree_scene: Node = add((load("res://demo/adventure/tree.tscn") as PackedScene).instantiate())
	var leaves: BaseMaterial3D = ((tree_scene.get_node("Crown") as MeshInstance3D).mesh as PrimitiveMesh).material
	check(leaves.distance_fade_mode != BaseMaterial3D.DISTANCE_FADE_DISABLED)
	# Up to this distance from the camera nothing of it can be seen.
	check(leaves.distance_fade_min_distance >= (game.get_node("Camera") as OrbitCamera).settings.distance)
	check(leaves.distance_fade_max_distance > leaves.distance_fade_min_distance)


func test_every_chunk_loads_and_its_entities_are_unique() -> void:
	var ids: Dictionary[StringName, bool] = {}
	check(game.streamer.manifest.chunks.size() >= 16)
	var chests: int = 0
	for key: Vector2i in game.streamer.manifest.chunks:
		var chunk: Node3D = (load(game.streamer.manifest.chunks[key]) as PackedScene).instantiate() as Node3D
		for entity: SimEntity in chunk.find_children("*", "SimEntity", true, false):
			check(entity.id != &"" and not ids.has(entity.id), "%s in %s" % [entity.id, key])
			ids[entity.id] = true
			chests += int(entity is Interactable)
		chunk.free()
	equal(chests, game.goal.chests)


func test_pause_menu_stops_the_game_and_saves() -> void:
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	menu.open()
	var tick: int = game.world.tick
	await ticks(5)
	equal([game.world.tick, menu.visible], [tick, true])
	var load_button: Button = menu.get_node("Box/Load") as Button
	check(load_button.disabled, "nothing to load yet")
	(menu.get_node("Box/Save") as Button).pressed.emit()
	check(not load_button.disabled)
	load_button.pressed.emit()
	await ticks(3)
	check(not menu.visible and game.world.tick > tick, "the game does not go on")
	menu.open()
	game.free()
	check(not tree.paused, "the next scene stands still")


func test_gamepad_uses_the_menu_without_an_effect_on_the_hero() -> void:
	game.world.set_source(game.party.id, game.controls)
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	var states: Array[StringName] = []
	var acts: Array[int] = []
	game.world.ticked.connect(func(_tick: int) -> void:
		states.append(game.party.state)
		acts.append(game.controls.sample(game.party, 0).actions))
	for button: JoyButton in [JOY_BUTTON_A, JOY_BUTTON_B]:
		for held: int in [0, 1, 5]:
			await pad(JOY_BUTTON_START, 1)
			check(menu.visible, "the menu did not open")
			await pad(button, held)
			check(not menu.visible, "button %d held for %d ticks" % [button, held])
			await ticks(10)
	await pad(JOY_BUTTON_START, 1)
	await pad(JOY_BUTTON_DPAD_DOWN, 1)
	await pad(JOY_BUTTON_A, 1)
	check(menu.visible and game.has_save(), "the second entry saves")
	await pad(JOY_BUTTON_B, 1)
	check(&"air" not in states, "the hero jumped")
	equal(acts.max(), 0, "the hero used the button")
	await pad(JOY_BUTTON_A, 3)
	check(&"air" in states, "the next press does nothing")


func test_game_pauses_when_the_window_loses_the_focus() -> void:
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	tree.root.propagate_notification(Node.NOTIFICATION_APPLICATION_FOCUS_OUT)
	check(tree.paused and menu.visible)
	# An open menu stays as it is, also when the window is back.
	(menu.get_node("Box/Save") as Button).grab_focus()
	tree.root.propagate_notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
	tree.root.propagate_notification(Node.NOTIFICATION_APPLICATION_FOCUS_OUT)
	check(tree.paused and menu.visible)
	check((menu.get_node("Box/Save") as Button).has_focus())
	menu.close()


func test_game_pauses_when_the_gamepad_in_use_is_lost() -> void:
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	var press: InputEventJoypadButton = InputEventJoypadButton.new()
	press.device = 3
	press.button_index = JOY_BUTTON_BACK
	var drift: InputEventJoypadMotion = InputEventJoypadMotion.new()
	drift.device = 2
	drift.axis_value = 0.1
	for event: InputEvent in [press, drift]:
		tree.root.push_input(event)
	Input.joy_connection_changed.emit(2, false)
	Input.joy_connection_changed.emit(3, true)
	check(not tree.paused, "another gamepad")
	Input.joy_connection_changed.emit(3, false)
	check(tree.paused and menu.visible)
	menu.close()
	# Who went on with the keyboard does not need it.
	tree.root.push_input(press)
	tree.root.push_input(InputEventKey.new())
	Input.joy_connection_changed.emit(3, false)
	check(not tree.paused, "the keyboard is in use")


func test_start_again_forgets_the_progress() -> void:
	var written: Array[String] = []
	game.saves.saved.connect(func(slot: String) -> void: written.append(slot))
	game.goal.note(&"used", {}, &"wood_chest")
	await ticks(10)
	equal(written, [DemoAdventure.SLOT] as Array[String], "a chest saves once")
	game.start_again()
	check(not game.has_save())
	await ticks(3)
	check(tree.current_scene is DemoAdventure)
	equal((tree.current_scene as DemoAdventure).goal.opened, [] as Array[String])
	tree.unload_current_scene()
	await ticks(2)


func test_leaving_keeps_the_place() -> void:
	var place: Vector3 = game.hero.global_position + Vector3(4, 0, 0)
	game.hero.global_position = place
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	menu.open()
	(menu.get_node("Box/Leave") as Button).pressed.emit()
	await ticks(3)
	equal(tree.current_scene.scene_file_path, DemoAdventure.MAIN)
	tree.unload_current_scene()
	game.free()
	await start()
	check(game.hero.global_position.distance_to(place) < 0.05, "the hero is at %s" % game.hero.global_position)
	# The close button of the window.
	game.hero.global_position = place + Vector3(3, 0, 0)
	game.notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
	game.free()
	await start()
	check(game.hero.global_position.distance_to(place) > 2.9, "the hero is at %s" % game.hero.global_position)


func test_leaving_without_a_save_needs_a_second_press() -> void:
	var file: String = _folder.path_join(DemoAdventure.SLOT + ".save")
	check(game.save_game())
	FileAccess.open(file, FileAccess.WRITE).store_string('{"format": 99}\n{}')
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	# If one press were enough, Quit would end the tests.
	for way_out: String in ["Quit", "Leave"]:
		menu.open()
		(menu.get_node("Box/" + way_out) as Button).pressed.emit()
		expect_error("has format 99")
		var message: Label = game.get_node("Hud/Message") as Label
		check("Press again" in message.text)
		await ticks(1)
		check(message.size.x < 1200.0 and message.get_line_count() > 1, "%s runs off the screen" % message.size)
		await ticks(3)
		check(tree.current_scene == null, "it left at once")
	(menu.get_node("Box/Leave") as Button).pressed.emit()
	expect_error("has format 99")
	await ticks(3)
	equal(tree.current_scene.scene_file_path, DemoAdventure.MAIN)
	check("99" in FileAccess.get_file_as_string(file), "a newer save was replaced")
	tree.unload_current_scene()
	await ticks(2)


func test_menu_asks_before_it_deletes_the_progress() -> void:
	check(game.save_game())
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	var again: Button = menu.get_node("Box/Again") as Button
	var text: String = again.text
	menu.open()
	# Another entry or a closed menu takes the question back.
	for leaves: Callable in [(menu.get_node("Box/Save") as Button).grab_focus, func() -> void:
			menu.close()
			menu.open()]:
		again.grab_focus()
		again.pressed.emit()
		check(game.has_save(), "one press deleted it")
		check(again.text != text, "it does not ask")
		leaves.call()
		equal(again.text, text)
	again.grab_focus()
	again.pressed.emit()
	again.pressed.emit()
	check(not game.has_save())
	await ticks(3)
	check(tree.current_scene is DemoAdventure)
	tree.unload_current_scene()
	await ticks(2)


func test_menu_starts_again_at_once_without_a_save() -> void:
	var menu: DemoPauseMenu = game.get_node("Hud/Menu") as DemoPauseMenu
	menu.open()
	(menu.get_node("Box/Again") as Button).pressed.emit()
	await ticks(3)
	check(tree.current_scene is DemoAdventure)
	tree.unload_current_scene()
	await ticks(2)


func test_button_that_starts_again_does_not_make_the_next_hero_jump() -> void:
	var press: InputEventJoypadButton = InputEventJoypadButton.new()
	press.button_index = JOY_BUTTON_A
	press.pressed = true
	# The menu leads to the same map or to the main scene.
	for scene: String in ["res://demo/adventure/adventure.tscn", DemoAdventure.MAIN]:
		Input.parse_input_event(press)
		if is_instance_valid(game):
			game.start_again()
			game.free()
		else:
			tree.change_scene_to_file(scene)
		await ticks(10)
		equal(tree.current_scene.scene_file_path, scene)
		equal((tree.current_scene.get_node("Hero/Motor") as Fighter).state, &"ground", scene)
		var release: InputEventJoypadButton = press.duplicate()
		release.pressed = false
		Input.parse_input_event(release)
		await ticks(2)
	tree.unload_current_scene()
	await ticks(2)


func test_damaged_save_starts_a_new_game_and_stays() -> void:
	check(game.save_game())
	game.free()
	var path: String = _folder.path_join(DemoAdventure.SLOT + ".save")
	FileAccess.open(path, FileAccess.WRITE).store_string("damaged")
	await start()
	expect_error("is no save")
	equal(game.goal.opened, [] as Array[String])
	game.goal.note(&"used", {}, &"wood_chest")
	await ticks(2)
	expect_error("cannot be read")
	equal(FileAccess.get_file_as_string(path), "damaged")


func test_damaged_save_is_replaced_only_when_asked_again() -> void:
	check(game.save_game())
	var path: String = _folder.path_join(DemoAdventure.SLOT + ".save")
	FileAccess.open(path, FileAccess.WRITE).store_string("damaged")
	check(not game.save_game())
	expect_error("cannot be read")
	equal(FileAccess.get_file_as_string(path), "damaged")
	check(game.save_game())
	check(game.load_game())


func test_damaged_save_falls_back_to_the_one_before() -> void:
	var message: Label = game.get_node("Hud/Message") as Label
	var path: String = _folder.path_join(DemoAdventure.SLOT + ".save")
	var first: Vector3 = game.hero.global_position
	check(game.save_game())
	game.hero.global_position += Vector3(3, 0, 0)
	check(game.save_game())
	FileAccess.open(path, FileAccess.WRITE).store_string("damaged")
	check(game.load_game())
	expect_error("is no save")
	check(game.hero.global_position.distance_to(first) < 0.05, "hero at %s" % game.hero.global_position)
	check("damaged" in message.text, message.text)
	check(game.save_game(), "the player knows already that the save is damaged")
	check(game.load_game())
	equal(message.text, "Loaded")
	# A chest that the player opens after the fallback is saved too.
	FileAccess.open(path, FileAccess.WRITE).store_string("damaged")
	check(game.load_game())
	expect_error("is no save")
	game.goal.note(&"used", {}, &"wood_chest")
	await ticks(3)
	equal(game.saves.inspect(DemoAdventure.SLOT), SaveGame.Result.OK)


func test_save_of_a_newer_game_is_not_passed_over() -> void:
	var path: String = _folder.path_join(DemoAdventure.SLOT + ".save")
	check(game.save_game())
	check(game.save_game())
	FileAccess.open(path, FileAccess.WRITE).store_string('{"format": 99}\n{}')
	check(not game.load_game())
	expect_error("has format 99")
	check(not game.save_game(), "replaced without asking")
	expect_error("has format 99")
	# The player may save again now, but a chest may not decide that.
	game.goal.note(&"used", {}, &"wood_chest")
	await ticks(3)
	expect_error("has format 99")
	equal(game.saves.inspect(DemoAdventure.SLOT), SaveGame.Result.NEWER)


func test_chest_opens_once_for_a_near_hero_after_its_guards() -> void:
	game.streamer.ensure_ground(Vector3(-96, 0, 0))
	var chunk: Node3D = game.streamer.find_chunk(Vector2i(-2, 0))
	var chest: DemoChest = chunk.get_node("Chest") as DemoChest
	var uses: Array[StringName] = []
	chest.entity.happened.connect(func(event: StringName, _data: Dictionary) -> void: uses.append(event))
	game.hero.global_position = chest.global_position + Vector3(0, 0, 1.2)
	await ticks(2)
	await press(INTERACT)
	check(chest.entity.in_reach() and chest.entity.is_locked())
	equal(uses, [] as Array[StringName])
	for guard: SpawnPoint in chest.entity.guards:
		guard.fighter.combat.lose_health(100000.0, &"", &"")
	game.hero.global_position = chest.global_position + Vector3(0, 0, 4)
	await ticks(2)
	await press(INTERACT)
	equal(uses, [] as Array[StringName])
	game.hero.global_position = chest.global_position + Vector3(0, 0, 1.2)
	await ticks(2)
	await press(INTERACT)
	await press(INTERACT)
	equal(uses, [&"used"] as Array[StringName])


func test_chest_says_what_it_needs_and_looks_open() -> void:
	var chest: DemoChest = camp_chest()
	var sign_text: Label3D = chest.get_node("Sign") as Label3D
	var lid: Node3D = chest.get_node("Hinge") as Node3D
	await ticks(2)
	check(not sign_text.visible, "the sign shows from afar")
	game.hero.global_position = chest.global_position + Vector3(0, 0, 1.2)
	await ticks(2)
	check(sign_text.visible and "Defeat" in sign_text.text, sign_text.text)
	defeat_guards(chest)
	await ticks(2)
	check(sign_text.visible and "open" in sign_text.text, sign_text.text)
	equal(lid.rotation.x, 0.0)
	await press(INTERACT)
	check(not sign_text.visible and lid.rotation.x < -1.0, "the chest does not look open")


func test_defeated_hero_cannot_open_a_chest() -> void:
	var chest: DemoChest = camp_chest()
	defeat_guards(chest)
	game.hero.global_position = chest.global_position + Vector3(0, 0, 1.2)
	for place: int in game.party.members.size():
		game.party.combat.lose_health(INF, &"", &"")
		await ticks(2)
	check(game.party.combat.is_defeated())
	await press(INTERACT)
	check(not chest.entity.is_used)


func test_chest_is_saved_after_the_whole_tick() -> void:
	var opened_in: Array[int] = []
	var saved_in: Array[int] = []
	game.goal.happened.connect(func(_event: StringName, _data: Dictionary) -> void: opened_in.append(game.world.tick))
	game.saves.saved.connect(func(_slot: String) -> void: saved_in.append(game.world.tick))
	var chest: DemoChest = camp_chest()
	defeat_guards(chest)
	game.hero.global_position = chest.global_position + Vector3(0, 0, 1.2)
	await ticks(2)
	await press(INTERACT)
	equal([opened_in.size(), saved_in.size()], [1, 1])
	equal(saved_in[0], opened_in[0] + 1, "the save holds only a part of the tick")


func test_enemies_of_a_chunk_show_their_warning_and_their_damage() -> void:
	var enemy: Fighter = camp_chest().entity.guards[0].fighter
	var areas: Array[Node] = enemy.body().find_children("*", "AttackArea", true, false)
	equal(areas.size(), 1)
	game.hero.global_position = enemy.body().global_position + Vector3(0, 0, 2)
	await until(func() -> bool: return enemy.combat.is_warning(), 10.0)
	await ticks(1)
	check(areas.size() == 1 and (areas[0] as Node3D).visible, "the player sees no warning")
	var numbers: Node = game.get_node("DamageNumbers")
	var before: int = numbers.get_child_count()
	enemy.combat.lose_health(50.0, &"", &"")
	equal(numbers.get_child_count(), before + 1)


func test_hero_that_falls_into_the_sea_or_is_defeated_returns() -> void:
	var message: Label = game.get_node("Hud/Message") as Label
	var start_place: Vector3 = game.hero.global_position
	game.hero.global_position = Vector3(0, 0, 130)
	await ticks(120)
	check(game.hero.global_position.distance_to(start_place) < 1.0, "the hero is at %s" % game.hero.global_position)
	check("fell" in message.text, message.text)
	for place: int in game.party.members.size():
		game.party.combat.lose_health(100000.0, &"", &"")
		await ticks(2)
	check(game.party.combat.is_defeated())
	check("defeated" in message.text, message.text)
	await ticks(160)
	check(not game.party.combat.is_defeated())
	for place: int in game.party.members.size():
		equal(game.party.health_of(place), game.party.members[place].stats.max_health)


func test_springs_heal_the_party_with_its_fallen_characters() -> void:
	var found: int = 0
	for key: Vector2i in game.streamer.manifest.chunks:
		game.streamer.ensure_ground(Vector3(key.x, 0, key.y) * game.streamer.manifest.chunk_size)
		for field: HealthField in game.streamer.find_chunk(key).find_children("*", "HealthField", true, false):
			found += 1
			game.hero.global_position = Vector3.ZERO
			await ticks(2)
			var fallen: int = game.party.active
			game.party.combat.lose_health(100000.0, &"", &"")
			await ticks(2)
			equal(game.party.health_of(fallen), 0.0)
			game.hero.global_position = (field.get_parent() as Node3D).global_position + Vector3.UP * 0.1
			await ticks(300)
			for place: int in game.party.members.size():
				equal(game.party.health_of(place), game.party.members[place].stats.max_health, "%s at %s" % [place, field.id])
	equal(found, 2)


func start() -> void:
	game = SCENE.instantiate() as DemoAdventure
	game.saves.folder = _folder
	add(game)
	var place: Vector3 = game.hero.global_position / game.streamer.manifest.chunk_size
	check(game.streamer.find_chunk(Vector2i(roundi(place.x), roundi(place.z))) != null, "the hero starts without ground")
	bot = Bot.new()
	game.world.set_source(game.party.id, bot)
	await ticks(5)


func camp_chest() -> DemoChest:
	game.streamer.ensure_ground(Vector3(-96, 0, 0))
	return game.streamer.find_chunk(Vector2i(-2, 0)).get_node("Chest") as DemoChest


func defeat_guards(chest: DemoChest) -> void:
	for guard: SpawnPoint in chest.entity.guards:
		guard.fighter.combat.lose_health(INF, &"", &"")


func walk(to: Vector3, seconds: float) -> void:
	bot.goal = to
	await until(func() -> bool: return ((game.hero.global_position - to) * Vector3(1, 0, 1)).length() < 0.5, seconds)
	check(((game.hero.global_position - to) * Vector3(1, 0, 1)).length() < 0.5, "stuck at %s on the way to %s" % [game.hero.global_position, to])
	bot.goal = Vector3.INF


func press(action: int) -> void:
	bot.actions = action
	await ticks(2)
	bot.actions = 0
	await ticks(2)


## Presses a real gamepad button for some ticks. With 0 it is released in the same tick.
func pad(button: JoyButton, held: int) -> void:
	for pressed: bool in [true, false]:
		var event: InputEventJoypadButton = InputEventJoypadButton.new()
		event.button_index = button
		event.pressed = pressed
		Input.parse_input_event(event)
		if pressed and held > 0:
			await ticks(held)
	await ticks(2)


## Attacks the closest enemy until none is near.
func fight() -> void:
	bot.taps = true
	for i: int in 60 * 90:
		var enemy: CombatComponent = game.arena.closest_opponent(game.party.combat, 40.0)
		if enemy == null:
			break
		var away: float = enemy.body.global_position.distance_to(game.hero.global_position)
		bot.goal = enemy.body.global_position
		bot.actions = ATTACK | EntityCommand.Action.SKILL if away < 2.0 else 0
		await ticks(1)
	bot.taps = false
	bot.actions = 0
	check(game.arena.closest_opponent(game.party.combat, 40.0) == null, "the fight did not end")


func until(done: Callable, seconds: float) -> void:
	for i: int in int(seconds * 60):
		if done.call():
			return
		await ticks(1)
