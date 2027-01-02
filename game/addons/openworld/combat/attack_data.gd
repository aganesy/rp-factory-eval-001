class_name AttackData
extends Resource
## One attack: first a warning, then a time in which it hits, then a pause. Times are in seconds.

@export var name: StringName = &"attack"
@export_range(0.0, 10.0) var startup: float = 0.15
@export_range(0.0, 10.0) var active: float = 0.1
@export_range(0.0, 10.0) var recovery: float = 0.3
## Part of the attack value of the fighter that this attack deals. 1 is all of it.
@export_range(0.0, 100.0) var damage: float = 1.0
## Centre of the hit area, seen from the feet of the fighter. Forward is -z.
@export var hit_offset: Vector3 = Vector3(0.0, 1.0, -1.2)
@export_range(0.05, 50.0) var hit_radius: float = 1.0
## Makes the hit area this much longer toward the front, such as for a shot or a spear. Walls do not stop it.
@export_range(0.0, 100.0) var hit_length: float = 0.0
@export var hits_own_team: bool = false
## Time from the start until the attack can be used again. Normal attacks have none.
@export_range(0.0, 600.0) var cooldown: float = 0.0
## Element that a hit puts on the target, if any. See [ReactionTable].
@export var element: ElementData
@export_range(0.0, 100.0, 0.05) var element_strength: float = 1.0


func duration() -> float:
	return startup + active + recovery
