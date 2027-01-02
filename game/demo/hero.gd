extends CharacterBody3D
## The sample character. Adds the ways to move that its motor does not have by itself.

@export var climb: ClimbSettings = ClimbSettings.new()
@export var glide: GlideSettings = GlideSettings.new()


func _ready() -> void:
	($Motor as CharacterMotor).add_state(ClimbState.new(climb))
	($Motor as CharacterMotor).add_state(GlideState.new(glide))
