class_name EnemyView
extends RefCounted
## What an enemy knows in one tick. The enemy fills it, and [EnemyMind] decides with it.

var position: Vector3 = Vector3.ZERO
## Direction it faces, in radians around the up axis. 0 looks along -Z.
var yaw: float = 0.0
## Seconds since its attack began, or -1 without an attack. It keeps its place during an attack.
var attack_time: float = -1.0
## The closest living opponent, if there is one.
var has_target: bool = false
var target: Vector3 = Vector3.ZERO
## False if something stands between the eyes and the target.
var clear_sight: bool = true
## False if the target is too high or too low for the attack, such as on a ledge or in the air.
var right_height: bool = true
