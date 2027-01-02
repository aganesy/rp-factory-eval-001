class_name AttackArea
extends MeshInstance3D
## Shows where the current attack of a fighter hits: pale as a warning, bright while it hits.

@export var warning_colour: Color = Color(1.0, 0.75, 0.3, 0.25)
@export var active_colour: Color = Color(1.0, 0.95, 0.7, 0.6)

var combat: CombatComponent

var _shape: CapsuleMesh = CapsuleMesh.new()
var _material: StandardMaterial3D = StandardMaterial3D.new()


func _init() -> void:
	mesh = _shape
	_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material_override = _material
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	top_level = true
	# It moves in every frame by itself.
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	visible = false


func _process(_delta: float) -> void:
	var attack: AttackData = combat.current_attack() if combat and combat.is_present() and combat.body.is_inside_tree() else null
	visible = attack != null and (combat.is_warning() or combat.is_striking())
	if visible:
		var height: float = attack.hit_length + attack.hit_radius * 2.0
		if _shape.radius != attack.hit_radius or _shape.height != height:
			_shape.radius = attack.hit_radius
			_shape.height = height
			# It may have been smaller than the new radius allows.
			_shape.radius = attack.hit_radius
		# The capsule lies along the direction of the fighter.
		var centre: Vector3 = attack.hit_offset + Vector3.FORWARD * attack.hit_length * 0.5
		global_transform = combat.body.get_global_transform_interpolated() * Transform3D(Basis(Vector3.RIGHT, PI / 2), centre)
		_material.albedo_color = warning_colour if combat.is_warning() else active_colour
