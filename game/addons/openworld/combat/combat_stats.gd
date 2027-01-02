class_name CombatStats
extends Resource
## What a fighter can take and deal. Several fighters can share one resource, because it never changes in the game.

@export_range(1.0, 1000000.0) var max_health: float = 1000.0
@export_range(0.0, 100000.0) var attack: float = 100.0
@export_range(0.0, 100000.0) var defense: float = 50.0
## Fighters of one team do not hit each other. Without a team a fighter can be hit by everyone.
@export var team: StringName = &""
## Size of the upright capsule that attacks can hit, from the feet of the body.
@export_range(0.05, 20.0) var hurt_radius: float = 0.4
@export_range(0.1, 40.0) var hurt_height: float = 1.8
