class_name ElementPad
extends Node3D
## A colored plate. A hero that stands on it charges the attacks with its element.

const RADIUS: float = 1.2

@export var element: ElementData


func _ready() -> void:
	var disc: CylinderMesh = CylinderMesh.new()
	disc.top_radius = RADIUS
	disc.bottom_radius = RADIUS
	disc.height = 0.06
	var paint: StandardMaterial3D = StandardMaterial3D.new()
	paint.albedo_color = element.color
	disc.material = paint
	var plate: MeshInstance3D = MeshInstance3D.new()
	plate.mesh = disc
	add_child(plate)
	var label: Label3D = Label3D.new()
	label.text = String(element.name).capitalize()
	label.modulate = element.color
	label.font_size = 64
	label.outline_size = 16
	label.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
	label.position.y = 1.0
	add_child(label)


func is_under(body: Node3D) -> bool:
	var way: Vector3 = body.global_position - global_position
	return absf(way.y) < 0.5 and Vector2(way.x, way.z).length() <= RADIUS
