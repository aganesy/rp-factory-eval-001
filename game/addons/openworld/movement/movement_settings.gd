class_name MovementSettings
extends Resource
## How a character moves. Save one as a file to share it between characters.

@export_group("Ground")
@export_range(0.0, 30.0, 0.1, "or_greater", "suffix:m/s") var walk_speed: float = 4.5
@export_range(0.0, 30.0, 0.1, "or_greater", "suffix:m/s") var sprint_speed: float = 8.0
@export_range(0.0, 200.0, 0.5, "or_greater", "suffix:m/s²") var acceleration: float = 45.0
## How fast the character turns toward its direction.
@export_range(0.0, 1440.0, 1.0, "or_greater", "radians_as_degrees") var turn_speed: float = deg_to_rad(720.0)
## Highest step that it walks up without a jump.
@export_range(0.0, 1.0, 0.01, "or_greater", "suffix:m") var step_height: float = 0.35
## Steeper ground counts as a wall.
@export_range(0.0, 90.0, 1.0, "radians_as_degrees") var max_slope: float = deg_to_rad(46.0)

## Cost in stamina per second of sprinting.
@export_range(0.0, 200.0, 0.5, "or_greater") var sprint_cost: float = 12.0

@export_group("Air")
@export_range(0.0, 10.0, 0.05, "or_greater", "suffix:m") var jump_height: float = 1.4
@export_range(0.1, 100.0, 0.1, "or_greater", "suffix:m/s²") var gravity: float = 24.0
@export_range(0.0, 200.0, 0.1, "or_greater", "suffix:m/s") var max_fall_speed: float = 40.0
@export_range(0.0, 200.0, 0.5, "or_greater", "suffix:m/s²") var air_acceleration: float = 14.0
## A jump still works this long after the character has walked over an edge.
@export_range(0.0, 1.0, 0.01, "suffix:s") var late_jump_time: float = 0.1
## A jump pressed this long before the landing is made on landing.
@export_range(0.0, 1.0, 0.01, "suffix:s") var early_jump_time: float = 0.1
