class_name ElementData
extends Resource
## An element that attacks can put on a target, such as fire.

## Unique in the game. Saves and events refer to it.
@export var name: StringName = &""
## For effects and UI.
@export var color: Color = Color.WHITE
## Strength that a target loses per second. An element of strength 1 stays for 1 / decay seconds.
@export_range(0.0, 10.0, 0.01, "or_greater") var decay: float = 0.1
