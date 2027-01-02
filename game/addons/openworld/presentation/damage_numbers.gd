class_name DamageNumbers
extends Node3D
## Shows the damage of the entities that it watches as numbers that rise and fade.

@export_range(0.1, 10.0) var seconds: float = 0.8
@export_range(0.0, 10.0) var rise: float = 0.8
@export var colour: Color = Color(1.0, 0.95, 0.8)
## Height above the feet at which a number appears.
@export_range(0.0, 20.0) var height: float = 2.3


func _init() -> void:
	# The numbers move in every frame, not in every tick.
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF


## Show the damage of [param entity] above [param body] until one of them is freed.
func watch(entity: SimEntity, body: Node3D) -> void:
	entity.happened.connect(_show.bind(body))


func _show(event: StringName, data: Dictionary, body: Node3D) -> void:
	if event != &"damaged" or not is_inside_tree() or not is_instance_valid(body):
		return
	var label: Label3D = Label3D.new()
	label.text = str(roundi(data["amount"]))
	label.modulate = colour
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	label.no_depth_test = true
	label.fixed_size = true
	label.pixel_size = 0.0012
	label.font_size = 48
	label.outline_size = 12
	add_child(label)
	label.global_position = body.global_position + Vector3.UP * height
	var tween: Tween = label.create_tween().set_parallel()
	tween.tween_property(label, "position:y", rise, seconds).as_relative().set_ease(Tween.EASE_OUT)
	tween.tween_property(label, "modulate:a", 0.0, seconds * 0.5).set_delay(seconds * 0.5)
	tween.tween_property(label, "outline_modulate:a", 0.0, seconds * 0.5).set_delay(seconds * 0.5)
	tween.chain().tween_callback(label.queue_free)
