class_name HealthLabel
extends Label3D
## Shows the health of a fighter above its head while it is hurt. Add it to the body.

var combat: CombatComponent


func _init() -> void:
	billboard = BaseMaterial3D.BILLBOARD_ENABLED
	pixel_size = 0.006


func _process(_delta: float) -> void:
	visible = combat.health < combat.stats.max_health
	position.y = combat.stats.hurt_height + 0.3
	text = "%d / %d" % [ceili(combat.health), roundi(combat.stats.max_health)] if not combat.is_defeated() else "defeated"
