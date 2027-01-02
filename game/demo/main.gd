extends Node3D
## The playable main scene. It loads each station by itself, so features can be added without a change here.

const STATIONS: String = "res://demo/stations"
const CONTROLS: PackedStringArray = [
	"WASD / left stick: move",
	"Shift / RB: sprint",
	"Space / A: jump",
	"Mouse / arrows / right stick: look",
]
## The hero returns to the start from below this height.
const LOWEST: float = -20.0
const LARGEST_FONT: int = 20
const SMALLEST_FONT: int = 12
## Ticks that a defeated hero lies there before the next try.
const REST: int = 150

var stations: Array[DemoStation] = []
## Everything that can be hit in this scene. Stations reach it through the hero.
var arena: CombatArena = CombatArena.new()

var _start: Vector3
var _down: int = 0

@onready var world: SimWorld = $World
@onready var hero: CharacterBody3D = $Hero
@onready var camera: OrbitCamera = $Camera
@onready var help: Label = $Help/Text


func _ready() -> void:
	_start = hero.position
	var source: PlayerCommandSource = PlayerCommandSource.new()
	source.ignore_pressed()
	world.register(motor(), source)
	arena.add(motor().combat)
	camera.source = source
	camera.target = hero
	_load_stations()
	_write_help()
	world.ticked.connect(_on_ticked)
	# A first click would also be an attack.
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func motor() -> Fighter:
	return hero.get_node("Motor") as Fighter


## Cells of a grid around the start, which stays free. The first is straight ahead.
static func cell(index: int) -> Vector2i:
	var ring: int = 1
	while index >= 8 * ring:
		index -= 8 * ring
		ring += 1
	var cells: Array[Vector2i] = []
	for x: int in range(-ring, ring + 1):
		for y: int in range(-ring, ring + 1):
			if maxi(absi(x), absi(y)) == ring:
				cells.append(Vector2i(x, y))
	# From the front to the back, and from the middle to the sides.
	cells.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		return [a.y, absi(a.x), a.x] < [b.y, absi(b.x), b.x])
	return cells[index]


func _load_stations() -> void:
	# Unlike DirAccess, this also finds the scenes of an exported game.
	var files: PackedStringArray = ResourceLoader.list_directory(STATIONS)
	files.sort()
	for file: String in files:
		if file.get_extension() != "tscn":
			continue
		var scene: PackedScene = load(STATIONS.path_join(file)) as PackedScene
		var node: Node = scene.instantiate() if scene else null
		var station: DemoStation = node as DemoStation
		if station == null:
			push_error("%s needs the script station.gd at its root" % file)
			if node:
				node.free()
			continue
		var at: Vector2i = cell(stations.size())
		station.position = Vector3(at.x, 0.0, at.y) * DemoStation.SIZE
		stations.append(station)
		add_child(station)
		station.add_child(_sign(station.title))
		station.setup(world, hero)


func _sign(text: String) -> Label3D:
	var label: Label3D = Label3D.new()
	label.text = text
	label.font_size = 160
	label.outline_size = 32
	label.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
	label.position = Vector3(-4.0, 3.0, DemoStation.SIZE * 0.5 - 2.0)
	return label


func _write_help() -> void:
	var lines: PackedStringArray = ["CONTROLS"]
	lines.append_array(CONTROLS)
	for station: DemoStation in stations:
		lines.append_array(station.controls)
	lines.append_array(["Esc: release the mouse, click: use it again", "F1: hide this text, F10: quit, F11: full screen", "", "FEATURES SO FAR"])
	for station: DemoStation in stations:
		lines.append("%s: %s" % [station.title, station.description])
	help.text = "\n".join(lines)
	_fit_help()


## Each station adds lines. Makes the font smaller until all of them are on the screen.
func _fit_help() -> void:
	var space: float = help.get_viewport_rect().size.y - help.position.y * 2.0
	var font_size: int = LARGEST_FONT
	help.add_theme_font_size_override(&"font_size", font_size)
	while help.get_minimum_size().y > space and font_size > SMALLEST_FONT:
		font_size -= 1
		help.add_theme_font_size_override(&"font_size", font_size)


## Brings back a hero that has left the area or was defeated. Runs within the tick, like all changes of the
## game state.
func _on_ticked(_tick: int) -> void:
	var combat: CombatComponent = motor().combat
	_down = _down + 1 if combat.is_defeated() else 0
	if _down < REST and hero.global_position.y >= LOWEST:
		return
	if _down >= REST:
		_heal_all()
	hero.global_position = _start
	hero.reset_physics_interpolation()
	motor().velocity = Vector3.ZERO


func _heal_all() -> void:
	var party: PartyFighter = motor() as PartyFighter
	if party == null:
		motor().combat.heal(motor().combat.stats.max_health)
		return
	for place: int in party.members.size():
		party.heal(place, party.members[place].stats.max_health)


func _unhandled_input(event: InputEvent) -> void:
	var key: InputEventKey = event as InputEventKey
	if key and key.pressed and not key.echo:
		match key.keycode:
			KEY_ESCAPE:
				Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
			KEY_F1:
				help.visible = not help.visible
			KEY_F10:
				get_tree().quit()
	elif event is InputEventMouseButton and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
