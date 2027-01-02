class_name GlideSettings
extends Resource
## How a character glides. Save one as a file to share it between characters.

## The glider opens only with at least this much free air below the feet.
@export_range(0.0, 50.0, 0.1, "or_greater", "suffix:m") var open_height: float = 2.0
@export_range(0.0, 50.0, 0.1, "or_greater", "suffix:m/s") var fall_speed: float = 1.8
@export_range(0.0, 50.0, 0.1, "or_greater", "suffix:m/s") var speed: float = 8.0
## How fast the character reaches its speed in the direction of the command.
@export_range(0.0, 200.0, 0.5, "or_greater", "suffix:m/s²") var acceleration: float = 10.0
## How fast the glider brakes a fall, and how fast an updraft takes effect.
@export_range(0.0, 200.0, 0.5, "or_greater", "suffix:m/s²") var lift: float = 40.0
@export_range(0.0, 1000.0, 0.1, "or_greater", "suffix:per s") var stamina_cost: float = 6.0
