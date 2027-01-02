extends GameTestCase
## The main scene as the player gets it.

const MAIN: PackedScene = preload("res://demo/main.tscn")

var main: Node
var hero: CharacterBody3D


func before_each() -> void:
	main = add(MAIN.instantiate())
	hero = main.get_node("Hero") as CharacterBody3D
	await ticks(10)


func after_each() -> void:
	Input.action_release(&"move_forward")
	Input.action_release(&"sprint")


func test_player_runs_up_the_steps_to_the_high_platform() -> void:
	var camera: OrbitCamera = main.get_node("Camera") as OrbitCamera
	near(hero.global_position.y, 0.0, 0.02)
	Input.action_press(&"move_forward")
	Input.action_press(&"sprint")
	for i: int in 60 * 8:
		if hero.global_position.z < -35.0:
			break
		await ticks(1)
	Input.action_release(&"move_forward")
	await ticks(20)
	near(hero.global_position.y, 7.0, 0.05, "height at %s" % hero.global_position)
	check(camera.global_position.distance_to(hero.global_position) < 3.0, "the camera did not follow")


func test_help_shows_controls_and_every_station() -> void:
	var text: String = (main.get_node("Help/Text") as Label).text
	for part: String in ["WASD", "Space", "sprint", "F10: quit"]:
		check(part in text, part)
	var files: int = 0
	for file: String in DirAccess.get_files_at("res://demo/stations"):
		files += int(file.get_extension() == "tscn")
	var stations: Array[DemoStation] = main.get("stations")
	equal(stations.size(), files)
	check(files > 0)
	for station: DemoStation in stations:
		check(station.title != "" and station.description != "", station.name)
		check("%s: %s" % [station.title, station.description] in text, station.title)
		for line: String in station.controls:
			check(line in text, line)


func test_help_leaves_the_middle_of_the_screen_free_however_many_features_there_are() -> void:
	# Without a display the window has another shape.
	var screen: SubViewport = SubViewport.new()
	screen.size = Vector2i(1920, 1080)
	add(screen)
	var shown: Node = MAIN.instantiate()
	screen.add_child(shown)
	var help: Label = shown.get_node("Help/Text") as Label
	for features: int in [0, 10]:
		for i: int in features:
			help.text += "\nFeature %d: something to try that needs a description of two lines on the screen" % i
		shown.call("_fit_help")
		await ticks(2)
		var area: Rect2 = help.get_global_rect()
		check(area.end.x < 1920 * 0.4 and area.end.y < 1080, "%d more features cover %s" % [features, area])


func test_stations_stay_in_their_own_area_and_leave_the_start_free() -> void:
	var half: float = DemoStation.SIZE * 0.5
	for station: DemoStation in main.get("stations"):
		for block: DemoBlock in station.find_children("*", "DemoBlock", true, false):
			var box: AABB = station.global_transform.affine_inverse() * block.global_transform * AABB(-block.size / 2, block.size)
			check(box.position.x >= -half and box.position.z >= -half and box.end.x <= half and box.end.z <= half,
					"%s/%s leaves the area: %s" % [station.name, block.name, box])


func test_every_station_gets_its_own_cell() -> void:
	var used: Dictionary[Vector2i, bool] = {Vector2i.ZERO: true}
	for index: int in 24:
		var cell: Vector2i = main.call("cell", index)
		check(not used.has(cell), "cell %s twice" % cell)
		check(maxi(absi(cell.x), absi(cell.y)) <= 2, "cell %s lies outside the ground" % cell)
		used[cell] = true
	equal(main.call("cell", 0), Vector2i(0, -1))


func test_hero_returns_after_a_fall_from_the_world() -> void:
	var landings: Array[float] = []
	(hero.get_node("Motor") as CharacterMotor).happened.connect(func(event: StringName, data: Dictionary) -> void:
		if event == &"landed":
			landings.append(data["speed"]))
	hero.global_position = Vector3(500, 0, 0)
	await ticks(60 * 3)
	check(landings.all(func(speed: float) -> bool: return speed < 2.0), "landed with %s m/s" % [landings])
	check(Vector2(hero.global_position.x, hero.global_position.z).length() < 10.0, "hero at %s" % hero.global_position)
	near(hero.global_position.y, 0.0, 0.02)


func test_defeated_hero_tries_again_from_the_start() -> void:
	var fighter: PartyFighter = hero.get_node("Motor") as PartyFighter
	var start: Vector3 = hero.global_position
	hero.global_position += Vector3(6, 0, 0)
	for place: int in fighter.members.size():
		equal(fighter.active, place, "the next one enters")
		fighter.combat.lose_health(INF, &"test", &"test")
		await ticks(2)
	check(hero.global_position.distance_to(start) > 5.0, "one defeat is not the end")
	await ticks(60)
	check(fighter.combat.is_defeated(), "the defeat must be visible for a moment")
	await ticks(120)
	for place: int in fighter.members.size():
		equal(fighter.health_of(place), fighter.members[place].stats.max_health, fighter.members[place].title)
	check(hero.global_position.distance_to(start) < 0.05, "hero at %s" % hero.global_position)
	Input.action_press(&"move_forward")
	await ticks(30)
	check(hero.global_position.distance_to(start) > 1.0, "cannot walk")
