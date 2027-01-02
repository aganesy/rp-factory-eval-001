extends Node3D
## Small area to try walking, jumping and the camera. Click to use the mouse, Esc releases it.

@onready var _world: SimWorld = $World
@onready var _hero: CharacterBody3D = $Hero
@onready var _camera: OrbitCamera = $Camera


func _ready() -> void:
	var source: PlayerCommandSource = PlayerCommandSource.new()
	_world.register(_hero.get_node("Motor") as CharacterMotor, source)
	_camera.source = source
	_camera.target = _hero


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	elif event is InputEventMouseButton and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
