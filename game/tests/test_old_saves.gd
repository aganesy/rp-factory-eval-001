extends GameTestCase
## Loads saves that an earlier version of the game wrote, as a player does after an update.
##
## If a test fails here after a change of the saved data, old saves do not work any more. Read a new value with a
## default, or raise the version of the section and migrate the data, see ARCHITECTURE.md. Do not write the files
## in tests/saves again.

const SCENE: PackedScene = preload("res://demo/adventure/adventure.tscn")

var _folder: String


func before_each() -> void:
	_folder = "user://old_saves_%d" % Time.get_ticks_usec()
	DirAccess.make_dir_recursive_absolute(_folder)


func after_each() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	for file: String in DirAccess.get_files_at(_folder):
		DirAccess.remove_absolute(_folder.path_join(file))
	DirAccess.remove_absolute(_folder)


func test_demo_map_continues_at_the_first_chest() -> void:
	DirAccess.copy_absolute("res://tests/saves/first_chest.save", _folder.path_join(DemoAdventure.SLOT + ".save"))
	var game: DemoAdventure = SCENE.instantiate() as DemoAdventure
	game.saves.folder = _folder
	add(game)
	equal(game.saves.error, "")
	equal(game.goal.opened, ["wood_chest"] as Array[String])
	check(game.hero.global_position.distance_to(Vector3(-95, 0, -11.8)) < 0.1, "the hero is at %s" % game.hero.global_position)
	near(game.party.combat.health, 1000.0)
	var chest: DemoChest = game.streamer.find_chunk(Vector2i(-2, 0)).get_node("Chest") as DemoChest
	check(chest.entity.is_used, "the chest is closed again")
	for guard: SpawnPoint in chest.entity.guards:
		check(guard.fighter.combat.is_defeated(), "%s is back" % guard.fighter.id)
	await ticks(120)
	check(game.save_game(), game.saves.error)
	check(game.load_game(), game.saves.error)
	equal(game.goal.opened, ["wood_chest"] as Array[String])
