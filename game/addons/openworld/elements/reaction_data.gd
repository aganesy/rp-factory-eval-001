class_name ReactionData
extends Resource
## What happens when a second element meets one that is already on the target.
## The effects can be combined. Damage is a part of the attack value of the attacker, as in [AttackData].

## Unique in the game. Events and the damage that it causes carry this name.
@export var name: StringName = &""
## The element on the target.
@export var present: ElementData
## The element that arrives.
@export var arriving: ElementData
## Whether the two can also come in the other order.
@export var either_order: bool = true
## Strength of the present element that one unit of the arriving one uses up.
@export_range(0.01, 100.0, 0.01) var consumption: float = 1.0

@export_group("Hit")
## Multiplies the damage of the hit that caused the reaction.
@export_range(0.0, 100.0, 0.05) var multiplier: float = 1.0

@export_group("Area")
## Hits every opponent of the attacker around the target, and the target itself. Zero is no area.
@export_range(0.0, 100.0, 0.1, "suffix:m") var area_radius: float = 0.0
@export_range(0.0, 100.0, 0.05) var area_damage: float = 0.0
## Element that the area puts on the others. They can react to it, each at most once per attack.
@export var area_element: ElementData
@export_range(0.0, 100.0, 0.05) var area_strength: float = 1.0

@export_group("Over time")
## Damage of each pulse. The first one comes after one interval.
@export_range(0.0, 100.0, 0.01) var pulse_damage: float = 0.0
@export_range(0.05, 60.0, 0.05, "suffix:s") var pulse_interval: float = 0.5
@export_range(0, 1000) var pulses: int = 0

@export_group("Hold")
## The target cannot move or act for this long.
@export_range(0.0, 60.0, 0.1, "suffix:s") var hold_time: float = 0.0


func fits(on_target: StringName, arrives: StringName) -> bool:
	if present == null or arriving == null:
		return false
	return (present.name == on_target and arriving.name == arrives
			or either_order and present.name == arrives and arriving.name == on_target)
