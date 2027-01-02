extends Node3D
## Small area to try attacks, the skill and the dodge. Click to use the mouse, Esc releases it.

var arena: CombatArena = CombatArena.new()

@onready var _world: SimWorld = $World
@onready var _hero: CharacterBody3D = $Hero
@onready var _camera: OrbitCamera = $Camera
@onready var _numbers: DamageNumbers = $DamageNumbers


func _ready() -> void:
	var source: PlayerCommandSource = PlayerCommandSource.new()
	var fighter: Fighter = _hero.get_node("Motor") as Fighter
	_world.register(fighter, source)
	arena.add(fighter.combat)
	_camera.source = source
	_camera.target = _hero
	var area: AttackArea = AttackArea.new()
	area.combat = fighter.combat
	add_child(area)
	for body: Node3D in $Targets.get_children():
		var target: TrainingTarget = body.get_node("Entity") as TrainingTarget
		target.id = StringName("target_" + String(body.name).to_lower())
		_world.register(target)
		arena.add(target.combat)
		_numbers.watch(target, body)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	elif event is InputEventMouseButton and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
