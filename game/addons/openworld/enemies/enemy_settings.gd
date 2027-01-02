class_name EnemySettings
extends Resource
## How one kind of enemy behaves. Distances are in meters, times in seconds.

@export_group("Perception")
## It sees a target within this distance and [member sight_angle], unless something blocks the view.
@export_range(0.0, 100.0, 0.5) var sight_distance: float = 14.0
## Full angle of the field of view in degrees.
@export_range(0.0, 360.0, 5.0) var sight_angle: float = 140.0
## It notices a target this close in any direction.
@export_range(0.0, 20.0, 0.5) var notice_distance: float = 3.0
## How long it still follows a target that it no longer sees.
@export_range(0.0, 30.0, 0.5) var memory: float = 3.0

@export_group("Territory")
## It walks between points within this distance of its home. With 0 it stands still.
@export_range(0.0, 50.0, 0.5) var patrol_distance: float = 5.0
## Rest between two walks.
@export_range(0.0, 30.0, 0.5) var rest_time: float = 2.0
## It gives up and goes home when it is this far away.
@export_range(1.0, 200.0, 1.0) var home_distance: float = 25.0
## If it hardly moves for this long, it walks around the obstacle.
@export_range(0.5, 10.0, 0.5) var stuck_time: float = 1.0
## If it is not home after this time, the way is blocked and it is put there.
@export_range(5.0, 120.0, 1.0) var return_time: float = 20.0

@export_group("Attack")
## It attacks from this distance.
@export_range(0.5, 50.0, 0.1) var attack_distance: float = 2.0
## It steps back from a target that is closer. Use this for ranged enemies.
@export_range(0.0, 50.0, 0.1) var retreat_distance: float = 0.0
## It follows the target this long after the start of an attack. A target can step aside after that.
@export_range(0.0, 10.0, 0.05) var aim_time: float = 0.3
## Rest between two attacks.
@export_range(0.0, 20.0, 0.1) var attack_pause: float = 1.5
