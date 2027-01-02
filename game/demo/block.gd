@tool
class_name DemoBlock
extends StaticBody3D
## A solid box for test areas. Set its size and color in the inspector.

@export var size: Vector3 = Vector3.ONE:
	set(value):
		size = value
		_build()
@export var color: Color = Color(0.6, 0.62, 0.66):
	set(value):
		color = value
		_build()

var _mesh: MeshInstance3D
var _shape: CollisionShape3D


func _init() -> void:
	_mesh = MeshInstance3D.new()
	_mesh.mesh = BoxMesh.new()
	_mesh.material_override = StandardMaterial3D.new()
	_shape = CollisionShape3D.new()
	_shape.shape = BoxShape3D.new()
	add_child(_mesh, false, Node.INTERNAL_MODE_FRONT)
	add_child(_shape, false, Node.INTERNAL_MODE_FRONT)
	_build()


func _build() -> void:
	if _mesh:
		(_mesh.mesh as BoxMesh).size = size
		(_mesh.material_override as StandardMaterial3D).albedo_color = color
		(_shape.shape as BoxShape3D).size = size
