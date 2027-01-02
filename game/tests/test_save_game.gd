extends GameTestCase
## Writes saves to user://, which the test script gives to each run alone.

static var _games: int = 0

var save: SaveGame
var hero: Dictionary = {"level": 3}
## A second system. Functions inside a test see only members of the test, not its variables.
var pet: Dictionary = {}


func before_each() -> void:
	_games += 1
	save = _game()


func test_save_and_load_restore_every_section() -> void:
	var order: Array[String] = []
	pet = {"items": ["apple", null, true], "weight": 0.1}
	save.register("pet", 1, func() -> Dictionary: return pet, func(data: Dictionary) -> void:
		order.append("pet")
		pet = data)
	save.loaded.connect(func(slot: String) -> void: order.append(slot))
	equal(save.save("one"), SaveGame.Result.OK)
	hero["level"] = 9
	pet = {}
	equal(save.load_slot("one"), SaveGame.Result.OK)
	equal(int(hero["level"]), 3)
	equal(pet, {"items": ["apple", null, true], "weight": 0.1})
	equal(order, ["pet", "one"] as Array[String])


func test_slots_are_independent() -> void:
	save.save("one")
	hero["level"] = 4
	save.save("two")
	equal(save.autosave(), SaveGame.Result.OK)
	equal(save.slots(), PackedStringArray(["autosave", "one", "two"]))
	save.load_slot("one")
	equal(int(hero["level"]), 3)
	save.delete("one")
	equal(save.slots(), PackedStringArray(["autosave", "two"]))
	equal(save.inspect("one"), SaveGame.Result.MISSING)


func test_previous_save_is_kept_as_the_backup() -> void:
	for level: int in [1, 2, 3]:
		hero["level"] = level
		save.save("one")
	save.load_slot("one", true)
	equal(int(hero["level"]), 2)
	equal(save.slots(), PackedStringArray(["one"]))


func test_interrupted_write_leaves_the_previous_save() -> void:
	save.save("one")
	var good: String = _text("one.save")
	# What an interruption can leave behind: a part of the new file or of the copy for the backup.
	for name: String in ["one.save.new", "one.save.copy"]:
		_write(name, good.left(good.length() / 2))
		hero["level"] = 9
		equal(save.load_slot("one"), SaveGame.Result.OK)
		equal(int(hero["level"]), 3)
		equal(save.slots(), PackedStringArray(["one"]))
		equal(save.save("one"), SaveGame.Result.OK, "the rest does not prevent the next save")


func test_slot_without_its_file_comes_back() -> void:
	for level: int in [1, 2]:
		hero["level"] = level
		save.save("one")
	var last: String = _text("one.save")
	# An interruption while the new file takes the place of the old one leaves both others.
	for left: Array in [[last, 2], [last.left(50), 1], ["", 1]]:
		for ask: Callable in [save.load_slot.bind("one"), save.inspect.bind("one"),
				func() -> SaveGame.Result: return SaveGame.Result.OK if save.slots() == PackedStringArray(["one"]) else SaveGame.Result.MISSING]:
			_write("one.save.new", left[0])
			DirAccess.remove_absolute(save.folder.path_join("one.save"))
			equal(ask.call(), SaveGame.Result.OK, "%s with %s" % [ask, left])
			save.load_slot("one")
			equal(int(hero["level"]), left[1])
	DirAccess.remove_absolute(save.folder.path_join("one.save"))
	for level: int in [7, 8]:
		hero["level"] = level
		save.save("one")
		save.load_slot("one", true)
		equal(int(hero["level"]), 1 if level == 7 else 7, "a new save moves the old one to the backup")
	_write("one.save.new", last)
	save.delete("one")
	equal(save.inspect("one"), SaveGame.Result.MISSING, "a deleted slot stays away")


func test_save_over_a_missing_file_keeps_the_last_one_as_the_backup() -> void:
	for level: int in [1, 2]:
		hero["level"] = level
		save.save("one")
	DirAccess.rename_absolute(save.folder.path_join("one.save"), save.folder.path_join("one.save.new"))
	hero["level"] = 3
	equal(save.save("one"), SaveGame.Result.OK)
	save.load_slot("one", true)
	equal(int(hero["level"]), 2)


func test_backup_of_a_newer_game_is_not_lost_without_its_slot() -> void:
	var newer: String = '{"format":2}\nsomething else'
	save.save("one")
	_write("one.backup", newer)
	DirAccess.remove_absolute(save.folder.path_join("one.save"))
	equal(save.inspect("one"), SaveGame.Result.NEWER)
	equal(save.save("one"), SaveGame.Result.NEWER)
	expect_error("format 2")
	equal(_text("one.backup"), newer)


func test_damaged_save_is_reported_and_kept() -> void:
	save.save("one")
	save.save("one")
	var good: String = _text("one.save")
	for damaged: String in ["", "no save", good.left(good.length() - 5), good.replace("3", "4"), good.get_slice("\n", 0),
			'{"format":1,"sha256":"%s"}\n[]' % "[]".sha256_text()]:
		_write("one.save", damaged)
		hero["level"] = 9
		equal(save.inspect("one"), SaveGame.Result.DAMAGED, damaged)
		equal(save.load_slot("one"), SaveGame.Result.DAMAGED, damaged)
		equal(hero["level"], 9, "nothing was restored")
		equal(save.save("one"), SaveGame.Result.DAMAGED, damaged)
		equal(_text("one.save"), damaged, "the file was overwritten")
		expect_error("one.save is")
	equal(save.save("one", true), SaveGame.Result.OK)
	equal(save.load_slot("one"), SaveGame.Result.OK)
	save.load_slot("one", true)
	equal(int(hero["level"]), 3, "a damaged save never becomes the backup")


func test_newer_save_is_reported_and_kept() -> void:
	var later: SaveGame = _game(2)
	later.save("one")
	equal(save.load_slot("one"), SaveGame.Result.NEWER)
	expect_error("version 2, this game knows 1")
	equal(save.save("one"), SaveGame.Result.NEWER)
	expect_error("version 2, this game knows 1")
	_write("two.save", '{"format":2}\nsomething else')
	equal(save.load_slot("two"), SaveGame.Result.NEWER)
	equal(save.save("two"), SaveGame.Result.NEWER)
	expect_error("format 2")
	equal(_text("two.save"), '{"format":2}\nsomething else')


func test_old_versions_are_migrated_step_by_step() -> void:
	save.save("one")
	var steps: Array[int] = []
	var later: SaveGame = _game(3, func(data: Dictionary, from: int) -> Dictionary:
		steps.append(from)
		return {"level": data["level"] * 10})
	equal(later.load_slot("one"), SaveGame.Result.OK)
	equal(steps, [1, 2] as Array[int])
	equal(int(hero["level"]), 300)
	hero["level"] = 9
	equal(_game(2).load_slot("one"), SaveGame.Result.DAMAGED, "without a migration")
	expect_error("cannot be migrated from version 1")
	equal(hero["level"], 9)


func test_sections_of_an_absent_system_are_kept() -> void:
	var more: SaveGame = _game()
	pet = {"name": "Mochi"}
	more.register("pet", 5, func() -> Dictionary: return pet, func(data: Dictionary) -> void: pet = data)
	more.save("one")
	equal(save.load_slot("one"), SaveGame.Result.OK)
	save.save("one")
	pet = {}
	equal(more.load_slot("one"), SaveGame.Result.OK)
	equal(pet, {"name": "Mochi"})
	save.start_new_game()
	save.save("two")
	pet = {"name": "Kuro"}
	equal(more.load_slot("two"), SaveGame.Result.OK, "a system without a section keeps its state")
	equal(pet, {"name": "Kuro"})


func test_only_plain_data_is_written() -> void:
	save.save("one")
	for value: Variant in [Vector3.ONE, RefCounted.new(), &"name", NAN, INF, 1 << 60, [[Color.RED]], {1: "a"}, {"deep": {"er": NodePath("a")}}]:
		hero = {"level": value}
		equal(save.save("one"), SaveGame.Result.FAILED, str(value))
		expect_error("hero.level")
	equal(save.load_slot("one"), SaveGame.Result.OK)
	equal(int(hero["level"]), 3)


func test_text_that_looks_like_an_object_stays_text() -> void:
	hero = {"level": 'Object(Node,"script":Resource("res://demo/main.gd"))', "@path": "res://demo/main.gd"}
	save.save("one")
	save.load_slot("one")
	equal(hero["level"], 'Object(Node,"script":Resource("res://demo/main.gd"))')
	equal(hero["@path"], "res://demo/main.gd")


func test_slot_name_cannot_lead_to_another_folder() -> void:
	for slot: String in ["../one", "a/b", "", "a.b", "C:x", "one\n", "x".repeat(65)]:
		equal(save.save(slot), SaveGame.Result.FAILED, slot)
		equal(save.load_slot(slot), SaveGame.Result.MISSING, slot)
		expect_error("is no name for a slot")
		save.delete(slot)


func test_disk_that_refuses_is_reported() -> void:
	save.save("one")
	DirAccess.make_dir_recursive_absolute(save.folder + "/one.save.new")
	hero["level"] = 9
	equal(save.save("one"), SaveGame.Result.FAILED)
	expect_error("cannot be written")
	equal(save.load_slot("one"), SaveGame.Result.OK)
	equal(int(hero["level"]), 3)


func _game(version: int = 1, migrate: Callable = Callable()) -> SaveGame:
	var game: SaveGame = SaveGame.new()
	game.folder = "user://saves_%d" % _games
	game.register("hero", version, func() -> Dictionary: return hero, func(data: Dictionary) -> void: hero = data, migrate)
	return game


func _text(name: String) -> String:
	return FileAccess.get_file_as_string(save.folder.path_join(name))


func _write(name: String, text: String) -> void:
	FileAccess.open(save.folder.path_join(name), FileAccess.WRITE).store_string(text)
