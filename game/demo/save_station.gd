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
var _may_replace: bool = false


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
			_save()
		KEY_F9:
			_load()


## A save that cannot be read is replaced only if the player asks again.
func _save() -> void:
	var result: SaveGame.Result = saves.save(SLOT, _may_replace)
	_may_replace = result in [SaveGame.Result.DAMAGED, SaveGame.Result.NEWER]
	if _may_replace:
		_show("The present save cannot be read. Save again to replace it")
	else:
		_show("Saved" if result == SaveGame.Result.OK else "Not saved: " + saves.error)


## In place of a damaged save it loads the one before. A newer one is only reported.
func _load() -> void:
	if saves.inspect(SLOT) == SaveGame.Result.MISSING:
		_show("Nothing saved yet")
		return
	var result: SaveGame.Result = saves.load_slot(SLOT)
	_may_replace = result == SaveGame.Result.DAMAGED and saves.inspect(SLOT, true) == SaveGame.Result.OK
	if _may_replace:
		saves.load_slot(SLOT, true)
		_show("The last save is damaged. Loaded the one before")
	else:
		_show("Loaded" if result == SaveGame.Result.OK else "Not loaded: " + saves.error)


func _show(text: String) -> void:
	if _fade:
		_fade.kill()
	_message.text = text
	_message.modulate.a = 1.0
	_fade = create_tween()
	_fade.tween_interval(MESSAGE_TIME)
	_fade.tween_property(_message, ^"modulate:a", 0.0, 0.5)
