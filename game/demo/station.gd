class_name DemoStation
extends Node3D
## One area of the main scene that shows a feature. Every scene in [code]demo/stations/[/code] with this
## script at its root appears in the game by itself, in the order of the file names.
##
## The player arrives from +Z. Keep everything within [constant SIZE], around the origin at ground level.

const SIZE: float = 28.0

## Shown on the sign and in the list of features.
@export var title: String = ""
## What can be tried here, in one line.
@export var description: String = ""
## More controls for the help, such as "Space in the air: glide".
@export var controls: PackedStringArray = []


## Override to connect the station with the game, such as to register its entities.
## Runs before the first tick. The hero carries its [CharacterMotor] as the child "Motor".
func setup(_world: SimWorld, _hero: CharacterBody3D) -> void:
	pass
