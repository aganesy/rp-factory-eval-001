class_name ClimbSettings
extends Resource
## How a character climbs. Save one as a file to share it between characters.

@export_range(0.1, 20.0, 0.1, "or_greater", "suffix:m/s") var speed: float = 2.4
## Speed upward at the start of a jump on the wall. It fades until the end of the jump.
@export_range(0.1, 30.0, 0.1, "or_greater", "suffix:m/s") var jump_speed: float = 7.0
@export_range(0.05, 2.0, 0.01, "suffix:s") var jump_time: float = 0.35
## Speed on the way over the top edge.
@export_range(0.1, 20.0, 0.1, "or_greater", "suffix:m/s") var vault_speed: float = 4.0
## After letting go in the air, the character holds on again only after this time.
@export_range(0.0, 5.0, 0.05, "suffix:s") var let_go_time: float = 0.4

@export_group("Stamina")
## Cost per second at full speed. Hanging still costs nothing, but nothing recovers either.
@export_range(0.0, 200.0, 0.5, "or_greater") var climb_cost: float = 10.0
@export_range(0.0, 200.0, 0.5, "or_greater") var jump_cost: float = 15.0

@export_group("Body")
## Size of the collision shape of the character.
@export_range(0.05, 5.0, 0.01, "or_greater", "suffix:m") var radius: float = 0.35
@export_range(0.1, 10.0, 0.01, "or_greater", "suffix:m") var height: float = 1.8
## Largest gap to a wall at which the character can take hold of it.
@export_range(0.05, 2.0, 0.01, "suffix:m") var reach: float = 0.3
