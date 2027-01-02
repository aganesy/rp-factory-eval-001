extends DemoStation
## Saves and loads the whole main scene. The plate keeps its count in the save.

const SLOT: String = "demo"
## Seconds until a message fades.
const MESSAGE_TIME: float = 3.0

var saves: SaveGame = SaveGame.new()

@onready var _plate: StepPlate = $Plate/Counter
# On the screen, because the keys work everywhere and not only at this station.
@onready var _message: Label = $Hud/Message

var _fade: Tween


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
			_show("Saved" if done == SaveGame.Result.OK else "Not saved: " + saves.error)
		KEY_F9:
			if saves.inspect(SLOT) == SaveGame.Result.MISSING:
				_show("Nothing saved yet")
				return
			var done: SaveGame.Result = saves.load_slot(SLOT)
			_show("Loaded" if done == SaveGame.Result.OK else "Not loaded: " + saves.error)


func _show(text: String) -> void:
	if _fade:
		_fade.kill()
	_message.text = text
	_message.modulate.a = 1.0
	_fade = create_tween()
	_fade.tween_interval(MESSAGE_TIME)
	_fade.tween_property(_message, ^"modulate:a", 0.0, 0.5)
