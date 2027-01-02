@tool
class_name Updraft
extends Node3D
## An upright column of rising air that lifts gliding characters. Its origin is the middle of its base.
##
## It is no [Area3D], because an area reports a character only some ticks after a saved game was loaded.

const GROUP: StringName = &"openworld_updrafts"

@export_range(0.1, 200.0, 0.1, "or_greater", "suffix:m") var radius: float = 3.0
@export_range(0.1, 1000.0, 0.1, "or_greater", "suffix:m") var height: float = 20.0
@export_range(0.0, 100.0, 0.1, "or_greater", "suffix:m/s") var speed: float = 6.0


func _init() -> void:
	add_to_group(GROUP)


func holds(point: Vector3) -> bool:
	var way: Vector3 = point - global_position
	return way.y >= 0.0 and way.y <= height and Vector2(way.x, way.z).length() <= radius


## Speed of the strongest updraft at a point, or zero.
static func speed_at(tree: SceneTree, point: Vector3) -> float:
	var strongest: float = 0.0
	for node: Node in tree.get_nodes_in_group(GROUP):
		var updraft: Updraft = node as Updraft
		if updraft and updraft.holds(point):
			strongest = maxf(strongest, updraft.speed)
	return strongest
