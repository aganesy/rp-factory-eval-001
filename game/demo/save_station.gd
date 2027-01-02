extends DemoStation
## Saves and loads the whole main scene. The plate keeps its count in the save.

const SLOT: String = "demo"

var saves: SaveGame = SaveGame.new()

@onready var _plate: StepPlate = $Plate/Counter
@onready var _message: Label3D = $Message


func setup(world: SimWorld, hero: CharacterBody3D) -> void:
	_plate.visitor = hero
	world.register(_plate)
	world.ticked.connect(func(_tick: int) -> void: ($Count as Label3D).text = str(_plate.count))
	saves.register_world(world, (hero.get_node("Motor") as SimEntity).id)


func _unhandled_input(event: InputEvent) -> void:
	var key: InputEventKey = event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	match key.keycode:
		KEY_F5:
			var done: SaveGame.Result = saves.save(SLOT)
			_message.text = "Saved" if done == SaveGame.Result.OK else "Not saved: " + saves.error
		KEY_F9:
			if saves.inspect(SLOT) == SaveGame.Result.MISSING:
				_message.text = "Nothing saved yet"
				return
			var done: SaveGame.Result = saves.load_slot(SLOT)
			_message.text = "Loaded" if done == SaveGame.Result.OK else "Not loaded: " + saves.error
