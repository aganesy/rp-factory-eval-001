class_name CameraSettings
extends Resource
## How an [OrbitCamera] looks at its target.

@export_range(0.0, 50.0, 0.1, "or_greater", "suffix:m") var distance: float = 5.0
## Height of the point that it looks at, above the origin of the target.
@export_range(0.0, 10.0, 0.05, "or_greater", "suffix:m") var height: float = 1.5
@export_range(-90.0, 90.0, 1.0, "radians_as_degrees") var lowest_pitch: float = deg_to_rad(-70.0)
@export_range(-90.0, 90.0, 1.0, "radians_as_degrees") var highest_pitch: float = deg_to_rad(50.0)
@export_range(1.0, 179.0, 1.0, "suffix:°") var field_of_view: float = 70.0
## Larger values follow the target more closely. Zero follows without delay.
@export_range(0.0, 60.0, 0.5, "or_greater") var follow_speed: float = 20.0

@export_group("Input")
## Turn for each pixel of mouse movement.
@export_range(0.0, 1.0, 0.01, "or_greater", "radians_as_degrees") var mouse_sensitivity: float = deg_to_rad(0.15)
## Fastest turn per second with the right stick or the arrow keys.
@export_range(0.0, 720.0, 1.0, "or_greater", "radians_as_degrees") var stick_speed: float = deg_to_rad(180.0)
@export var invert_y: bool = false

@export_group("Walls")
@export_flags_3d_physics var collision_mask: int = 1
## Distance that it keeps from walls.
@export_range(0.05, 1.0, 0.01, "suffix:m") var radius: float = 0.2
