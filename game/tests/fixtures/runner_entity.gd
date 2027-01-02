extends SimEntity
## Moves its parent with gravity and a constant speed.

var velocity: Vector3 = Vector3.ZERO
var lowest: float = INF


func _step(_command: EntityCommand, delta: float) -> void:
	var body: CharacterBody3D = get_parent()
	body.velocity = Vector3(velocity.x, body.velocity.y - 30.0 * delta, velocity.z)
	body.move_and_slide()
	lowest = minf(lowest, body.global_position.y)
