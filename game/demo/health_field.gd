class_name HealthField
extends SimEntity
## Hurts the character in the field, or heals the whole party, while it stands on the [DemoBlock] above.

## Health per second. Negative values hurt.
@export var per_second: float = -400.0

var party: PartyFighter


func _step(_command: EntityCommand, delta: float) -> void:
	if not is_instance_valid(party):
		return
	var ground: DemoBlock = get_parent() as DemoBlock
	var at: Vector3 = ground.to_local(party.body().global_position)
	if absf(at.x) > ground.size.x / 2.0 or absf(at.z) > ground.size.z / 2.0 or absf(at.y) > ground.size.y / 2.0 + 0.2:
		return
	if per_second < 0.0:
		party.combat.lose_health(-per_second * delta, id, &"thorns")
	else:
		for place: int in party.members.size():
			party.heal(place, per_second * delta)
