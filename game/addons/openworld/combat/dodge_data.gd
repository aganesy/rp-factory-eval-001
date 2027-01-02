class_name DodgeData
extends Resource
## A quick move that attacks cannot hit at its beginning. Times are in seconds.

@export_range(0.01, 5.0) var duration: float = 0.4
@export_range(0.0, 5.0) var invulnerable: float = 0.25
@export_range(0.0, 100.0) var speed: float = 10.0
@export_range(0.0, 1000.0) var stamina_cost: float = 20.0
